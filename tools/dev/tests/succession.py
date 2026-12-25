"""Offline adversarial and round-trip checks. No real session or provider files."""
from concurrent.futures import ThreadPoolExecutor
import json
import fcntl
import os
from pathlib import Path
import shutil
import sys
import tempfile
from unittest.mock import patch
import uuid

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'tools/dev/agents'))
import succession as s
import continuity


def rejected(function, *args):
    try:
        function(*args)
    except (ValueError, OSError):
        return
    raise AssertionError('Expected rejection')


def write(path, data):
    path.write_text(json.dumps(data))
    path.chmod(0o600)


def proof(folder, plan, target):
    current, outgoing = s.holder(folder)
    row = dict(plan=plan, sequence=len(s.ledger(folder))+1, outgoing=outgoing,
               incoming=s.binding(folder, target), approval='GO', to=target, model=s.MODEL,
               effort='high', revision='a'*40, authority='test approval', readiness='test response',
               routing='test notification', reconciliation='test work inventory')
    row['from'] = current
    path = folder / (plan+'.ready.json')
    write(path, row)
    return path, row


def exercise(folder):
    os.umask(0o077)
    thread = str(uuid.uuid4())
    (folder/'thread').write_text(thread)
    os.environ['CODEX_THREAD_ID'] = thread
    assert s.holder(folder) == ('codex', thread)
    other = s.new_claude(folder)
    rejected(s.new_claude, folder)
    assert s.claude_command(other, new=True)[1] == '--session-id'
    assert s.claude_command(other) == ['claude', '--resume', other, '--name', 'Astra SUP-004 Claude',
                                      '--model', 'opus', '--effort', 'high']
    assert s.title('codex') == 'Astra SUP-004 Codex'
    rejected(s.transfer, folder, '../TEST-01')
    rejected(s.transfer, folder, 'TEST-01')
    path, row = proof(folder, 'TEST-01', 'claude')
    with patch.object(s, 'published', return_value='a'*40):
        for field in row:
            write(path, {**row, field: None})
            rejected(s.transfer, folder, 'TEST-01')
        write(path, row)
        with patch.dict(os.environ, CODEX_THREAD_ID='unbound'):
            rejected(s.transfer, folder, 'TEST-01')
        missions = folder.parent/'state/waves'
        missions.mkdir(mode=0o700, parents=True)
        with (missions/'1.mission').open('w') as active:
            fcntl.flock(active,fcntl.LOCK_EX)
            rejected(s.transfer, folder, 'TEST-01')
        with patch.object(s.os, 'replace', side_effect=OSError('disk error')):
            rejected(s.transfer, folder, 'TEST-01')
        assert s.holder(folder) == ('codex', thread)
        with ThreadPoolExecutor(4) as pool:
            assert list(pool.map(lambda _:s.transfer(folder,'TEST-01'), range(4))) == ['claude']*4
        assert s.holder(folder) == ('claude', other) and len(s.ledger(folder)) == 1
        rejected(s.require_caller, *s.holder(folder))
        proof(folder, 'TEST-02', 'codex')
        rejected(s.transfer, folder, 'TEST-02')
        with patch.object(s, 'require_caller') as caller:
            assert s.transfer(folder,'TEST-02') == 'codex'
            caller.assert_called_once_with('claude',other)
        rejected(s.transfer, folder, 'TEST-01')
        assert s.holder(folder) == ('codex',thread)
        proof(folder, 'TEST-03', 'claude')
        assert s.transfer(folder, 'TEST-03') == 'claude'
        assert len(s.ledger(folder)) == 3
        profile = folder/'claude-lead.json'
        write(profile, dict(s.PROFILE, thread=str(uuid.uuid4())))
        rejected(s.holder, folder)
        write(profile, dict(s.PROFILE, effort='low',thread=other))
        rejected(s.holder, folder)
        profile.unlink()
        profile.symlink_to(folder/'thread')
        rejected(s.holder, folder)
        (folder/'transfers.json').unlink()
        rejected(s.holder, folder)


with tempfile.TemporaryDirectory() as name:
    root = Path(name)
    folder = root/'local/supervisor'
    folder.mkdir(mode=0o700,parents=True)
    exercise(folder)
    shutil.copytree(ROOT/'notes',root/'notes')
    for target in ('AGENTS.md','CLAUDE.md','tools/dev/agents/initial.md','docs/governance/README.md'):
        path = root/target
        path.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy(ROOT/target,path)
    index = root/'notes/README.md'
    index.write_text(index.read_text().replace('current checkpoint', 'stale checkpoint'))
    rejected(continuity.check, root)
    continuity.check(ROOT)
print('PASS serialized transfer, lost reply, failed write, stale proof, tampering, reverse and forward')
