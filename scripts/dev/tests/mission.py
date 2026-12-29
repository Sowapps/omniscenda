"""Verify the real launcher with a temporary archive, mock client boundary and no network."""
from argparse import Namespace
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
from unittest.mock import patch

agents = Path(__file__).resolve().parents[1] / "agents"
sys.path.insert(0, str(agents))
import capacity
import coordinator
import mission
import usage

execute = runpy.run_path(str(agents / "launch-agent.py"))["execute"]
command = execute.__globals__["command"]
job = dict(issue=1, id="CHECK", type="reviewer", provider="codex", model="example",
           effort="low", brief="Examiner les entrées publiques.")
calls = []


def quota(engine, phase, issue, *, samples):
    if phase == "checkpoint":
        samples["checkpoints"] += 1
        samples["available"] += 1
    else:
        samples[phase] = [dict(minutes=300, used_percent=54, renewal=999999)]
    calls.append(phase)
    return True


def launch(argv, **kwargs):
    if argv[0] == "git":
        return real_run(argv, **kwargs)
    if argv[1:3] == ["login", "status"]:
        return subprocess.CompletedProcess(argv, 0)
    assert argv[:2] == ["client", "exec"] and "read-only" in argv
    assert "--json" in argv and "--ephemeral" in argv and not any("network_access=true" in arg for arg in argv)
    assert "approval_policy=\"never\"" in argv
    assert (kwargs["cwd"] / "app/composer.json").is_file()
    assert not (kwargs["cwd"] / "local").exists()
    assert (kwargs["cwd"] / "REVIEW/files.txt").read_text() == "app/hidden.txt\napp/image.bin\napp/new.txt\n"
    assert (kwargs["cwd"] / "app/hidden.txt").read_text() == "Whole\n"  # An attribute cannot hide a changed file.
    assert (kwargs["cwd"] / "app/caller.txt").read_text() == "Caller\n"
    assert "GIT binary patch" in (kwargs["cwd"] / "REVIEW/changes.diff").read_text()
    assert "+Added" in (kwargs["cwd"] / "REVIEW/changes.diff").read_text()
    assert "Fichiers relus" in argv[-1]
    assert "--output-last-message" in argv and not any("bwrap" in arg for arg in argv)
    report = Path(argv[argv.index("--output-last-message") + 1])
    assert report == kwargs["cwd"].parent / "REPORT.md"
    report.write_text("Review complete")
    assert capacity.report()["active"] == ["1"]
    try:
        with capacity.reserve(1):
            raise AssertionError("duplicate launch")
    except ValueError:
        pass
    calls.append("client")
    return subprocess.CompletedProcess(argv, 0)


def supervise(cmd, work, issue, seconds, checkpoint, env, *, worker_lock, usage):
    usage.update(input_tokens=32, cached_input_tokens=22, output_tokens=7,
                 reasoning_output_tokens=0, total_tokens=39, coverage='complete')
    assert worker_lock == capacity.STATE / '1.worker'
    assert issue == 1 and seconds == 900 and checkpoint()
    assert "GITHUB_TOKEN" not in env
    assert env["GIT_CEILING_DIRECTORIES"] == str(work.parent)
    return launch(cmd, cwd=work).returncode


real_run = subprocess.run
with tempfile.TemporaryDirectory() as tmp, \
        patch.object(capacity, "STATE", Path(tmp) / "waves"), \
        patch.object(capacity, "RESERVE", 0), \
        patch.dict(execute.__globals__, resolve=lambda args: [job], quota=quota), \
        patch.object(coordinator, "supervise", supervise), \
        patch.dict(execute.__globals__["role"], check_model=lambda job: None), \
        patch.dict(command.__globals__, options=lambda *args: []), \
        patch("shutil.which", return_value="client"), patch.object(subprocess, "run", launch):
    fixture = Path(tmp) / 'repository'
    (fixture / 'app').mkdir(parents=True)
    (fixture / 'app/composer.json').write_text('{}')
    (fixture / 'app/caller.txt').write_text('Caller\n')
    (fixture / '.gitattributes').write_text('app/hidden.txt export-ignore\napp/caller.txt export-ignore\n')

    def git(*argv):
        return real_run(['git', '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.org',
                         '-c', 'commit.gpgsign=false', '-c', 'core.hooksPath=/dev/null', *argv],
                        cwd=fixture, env={'PATH': '/usr/bin:/bin', 'HOME': tmp,
                                          'GIT_CONFIG_NOSYSTEM': '1'},
                        capture_output=True, check=True, text=True).stdout.strip()

    git('init', '--template=')
    git('add', '.')
    git('commit', '-m', 'Fixture')
    job['against'] = git('rev-parse', 'HEAD')
    (fixture / 'app/new.txt').write_text('Added\n')
    (fixture / 'app/image.bin').write_bytes(bytes(range(256)))
    (fixture / 'app/hidden.txt').write_text('Whole\n')
    git('add', '.')
    git('commit', '-m', 'Change')
    job['base'] = git('rev-parse', 'HEAD')
    execute.__globals__['ROOT'] = fixture
    assert mission.validate(dict(repository=mission.PRODUCT, missions=[job])) == [job]
    for wrong in ('HEAD', job['base']):
        try:
            mission.validate(dict(repository=mission.PRODUCT, missions=[dict(job, against=wrong)]))
            raise AssertionError('accepted an unusable start')
        except ValueError as exc:
            assert 'starts from' in str(exc)
    try:
        mission.validate(dict(repository=mission.PRODUCT, missions=[dict(job, provider='claude', public_context='A part')]))
        raise AssertionError('a reviewer without a checkout received a whole change')
    except ValueError as exc:
        assert 'starts from' in str(exc)
    args = Namespace(issue=1, approved=mission.sha(job), interactive=False, retry_failed=False)
    assert execute(args) == 0
    assert calls == ["before", "checkpoint", "client", "after"]
    assert capacity.report()["active"] == []
    assert (capacity.STATE / "1/REPORT.md").read_text() == "Review complete"
    row = json.loads((capacity.STATE / "1/status.json").read_text())
    sample = usage.summarize(capacity.STATE)["attempts"][0]
    assert sample['brief_bytes'] == len(job['brief'].encode())
    assert sample['account']['checkpoints'] == 1 and sample['account']['after'][0]['used_percent'] == 54
    assert row["state"] == "exited" and row["report_bytes"] == 15
    assert row["usage"]["total_tokens"] == 39 and row["elapsed_ms"] >= 0
    assert row["usage"]["context_reset_events"] is None and row["items"] == []
    try:
        execute(args)
        raise AssertionError("delivered work replayed")
    except ValueError as exc:
        assert "Existing delivery" in str(exc)
    assert calls.count("client") == 1
    # A review that follows another one receives the corrections apart and answers for them only.
    (fixture / 'app/new.txt').write_text('Corrected\n')
    git('add', '.')
    git('commit', '-m', 'Correct')
    follow = dict(job, since=job['base'], after=1, base=git('rev-parse', 'HEAD'), issue=9, id='NEXT')
    assert mission.validate(dict(repository=mission.PRODUCT, missions=[follow])) == [follow]
    work = Path(tmp) / 'follow'
    work.mkdir()
    execute.__globals__['checkout'](follow['base'], work)
    execute.__globals__['difference'](follow, work)
    assert (work / 'REVIEW/files.txt').read_text() == 'app/new.txt\n'
    assert '-Added' in (work / 'REVIEW/corrections.diff').read_text() and '+Corrected' in (work / 'REVIEW/changes.diff').read_text()
    assert 'celle-ci en est la suite' in command(follow, work, False)[-1] and 'celle-ci en est la suite' not in command(job, work, False)[-1]
    for wrong in (dict(after=9), dict(since=follow['base']), dict(after=None)):
        try:
            mission.validate(dict(repository=mission.PRODUCT, missions=[dict(follow, **wrong)]))
            raise AssertionError('accepted a review that follows nothing')
        except ValueError as exc:
            assert 'names it' in str(exc)
    # An empty successful exit cannot reuse an old report as proof.
    job.update(issue=3, items=["opaque"])
    args.issue, args.approved = 3, mission.sha(job)
    with patch.object(coordinator, "supervise", return_value=0):
        for retry in (False, True):
            args.retry_failed = retry
            if retry:
                (capacity.STATE / "3/REPORT.md").write_text("stale")
            try:
                execute(args)
                raise AssertionError("accepted missing report")
            except ValueError as exc:
                assert "without a report" in str(exc)
    assert not (capacity.STATE / "3/REPORT.md").exists()
    assert len(list((capacity.STATE / "3").glob("failed-*/REPORT.md"))) == 1
    args.retry_failed = False
    data = usage.summarize(capacity.STATE, item="opaque")
    assert data["by_item"]["opaque"]["retries"] == 1
    assert data["totals"]["samples"]["elapsed_ms"] == 2
    assert data["totals"]["sums"]["total_tokens"] is None
    job.update(issue=4)
    args.issue, args.approved = 4, mission.sha(job)
    with patch.object(coordinator, "supervise", return_value=-15):
        assert execute(args) == -15
    assert json.loads((capacity.STATE / "4/status.json").read_text())["state"] == "interrupted"
    job.update(issue=5)
    args.issue, args.approved = 5, mission.sha(job)

    def invalid_report(*_, **kwargs):
        (capacity.STATE / "5/REPORT.md").write_bytes(bytes([255]))
        return 0

    with patch.object(coordinator, "supervise", invalid_report):
        try:
            execute(args)
            raise AssertionError("invalid report")
        except UnicodeDecodeError:
            pass
    assert json.loads((capacity.STATE / "5/status.json").read_text())["state"] == "failed"
print("PASS clean archive, reviewer, quota, lock, receipt and replay protection")
