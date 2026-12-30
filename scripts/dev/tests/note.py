"""Disposable tests of checkpoint, rule, question, conflict and concurrent recovery."""
import concurrent.futures
import json
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tracking_fixture import fixture

with tempfile.TemporaryDirectory() as temporary:
    temp = fixture(Path(temporary))
    guides = [temp/'AGENTS.md', temp/'docs/decisions.md']
    assert not any(p.exists() for p in guides)
    def run(payload, apply=True, ok=True):
        cmd=[sys.executable,'-IB','../scripts/dev/tracking/note.py']+(['--apply'] if apply else [])
        p=subprocess.run(cmd,cwd=temp,input=json.dumps(payload),text=True,capture_output=True,timeout=20)
        assert bool(p.returncode)!=ok,(p.stdout,p.stderr)
        return p.stdout
    state=temp/'work/checkpoint.md'
    index=temp/'work/follow-up.md'
    case=dict(date="2031-01-01",heading="Overnight progress",evidence="Observation",checkpoint="Latest.")
    before=state.read_bytes()
    assert 'Preview' in run(case,False) and state.read_bytes()==before
    work = temp/'work/work-example.md'
    assert work.read_text() == 'Test work'
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        out=list(pool.map(run,[case]*4))
        assert sum('Already recorded' in s for s in out)==3
    assert work.read_text() == 'Test work'
    assert state.read_bytes().count(b'Latest checkpoint')==1
    run(dict(case,evidence="Conflict"),ok=False)
    run(dict(case,heading="../invalid"),ok=False)
    old = dict(case,heading="Rule",id="EXAMPLENOTE-12",rule="Use a real check.")
    snapshot = {p:p.read_bytes() for p in temp.rglob("*") if p.is_file()}
    run(old, False, ok=False)
    run(old, ok=False)
    assert snapshot == {p:p.read_bytes() for p in temp.rglob("*") if p.is_file()}
    (temp/"docs").mkdir()
    run(dict(case,heading="Legacy"),ok=False)
    (temp/"docs").rmdir()
    run(dict(case,heading="Question",id="EXAMPLENOTE-13",open="Check the missing view."))
    run(dict(case,heading="Existing",id="EXAMPLENOTE-13",open="Do not overwrite."),ok=False)
    assert index.read_text().count("EXAMPLENOTE-13")==2
    assert state.read_bytes().count(b'Latest checkpoint')==1
    assert not any(p.exists() for p in guides)
    assert index.read_text().count("Use a real check.") == 0
    # Simulate termination just after the evidence write. A fresh interpreter recovers the rest.
    import runpy
    module = runpy.run_path(str(temp.parent / "scripts/dev/tracking/note.py"))
    lib = module["c"]
    original = lib.publish
    def interrupt(path, data):
        original(path, data)
        if path.parent.name == "notes":
            raise KeyboardInterrupt
    lib.publish = interrupt
    interrupted = dict(case, heading="Cut", id="CUT-99", open="Recorded once")
    try:
        module["save"](interrupted, True)
    except KeyboardInterrupt:
        pass
    finally:
        lib.publish = original
    run(case, ok=False)
    assert "Recovered" in run(interrupted) and "Already" in run(interrupted)
    assert index.read_text().count("CUT-99") == 2
    # Leave an abandoned pre-rename stage as a killed process would.
    import os
    from unittest.mock import patch
    original_replace = os.replace

    def before_rename(source, target):
        if target.parent.name == "notes":
            assert source.parent == temp / "state/continuity"
            source.with_name(".stage-unfinished").write_bytes(source.read_bytes())
            raise KeyboardInterrupt
        original_replace(source, target)

    again = dict(case, heading="Before rename", id="CUT-98", open="Retry once")
    with patch.object(os, "replace", before_rename):
        try:
            module["save"](again, True)
        except KeyboardInterrupt:
            pass
    assert "Recovered" in run(again) and index.read_text().count("CUT-98") == 2
    state.write_bytes(state.read_bytes()+b'Drift')
    run(dict(case,heading="Unknown"),ok=False)
    print("PASS preview, parallel replay, collision, path, rejected rule, open item, repeat ID, checkpoint and drift")
