"""Private, serialized succession ledger. No access to client storage or conversations."""
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess as sp
import tempfile
import uuid

CLIENTS = ('codex', 'claude')
PROFILE = {'model': 'opus', 'effort': 'high'}
MODEL = 'Claude Opus 5.6'
PLAN = re.compile(r'[A-Z][A-Z0-9-]{0,40}-[0-9]{1,10}')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def title(provider):
    require(provider in CLIENTS, 'Unknown supervisor')
    return 'Astra SUP-004 ' + provider.capitalize()


def private_dir(folder):
    info = folder.lstat()
    require(folder.resolve() == folder and stat.S_ISDIR(info.st_mode)
            and info.st_uid == os.getuid() and not info.st_mode & 0o077,
            'Expected a private supervisor folder')


def read(path):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid()
            and info.st_nlink == 1 and not info.st_mode & 0o077, 'Unsafe private record')
    return path.read_text().strip()


def binding(folder, client):
    private_dir(folder)
    require(client in CLIENTS, 'Unsupported client')
    if client == 'codex':
        return str(uuid.UUID(read(folder / 'thread')))
    settings = json.loads(read(folder / 'claude-lead.json'))
    require(isinstance(settings, dict), 'Invalid supervisor profile')
    thread = str(uuid.UUID(settings.pop('thread')))
    require(settings == PROFILE, 'Unexpected Claude profile')
    return thread


def claude_command(thread, *, new=False):
    return ['claude', '--session-id' if new else '--resume', thread, '--name', title('claude'),
            '--model', PROFILE['model'], '--effort', PROFILE['effort']]


def new_claude(folder):
    """Reserve one UUID before invoking the client. Never overwrite an earlier attempt."""
    thread = str(uuid.uuid4())
    with (folder/'claude-lead.json').open('x') as out:
        json.dump(dict(PROFILE, thread=thread), out)
        out.flush()
        os.fsync(out.fileno())
    return thread


def ledger(folder):
    path = folder / 'transfers.json'
    if not os.path.lexists(path):
        require(not (folder/'transferred').exists(), 'Missing transfer history')
        return []
    rows = json.loads(read(path))
    require(isinstance(rows, list) and rows, 'Invalid transfer ledger')
    previous = 'codex'
    used = set()
    for row in rows:
        require(row['from'] == previous and row['to'] in CLIENTS and row['to'] != previous
                and row['plan'] not in used and row['sequence'] == len(used) + 1,
                'Broken transfer history')
        previous = row['to']
        used.add(row['plan'])
    return rows


def holder(folder):
    private_dir(folder)
    rows = ledger(folder)
    current = rows[-1]['to'] if rows else 'codex'
    thread = binding(folder, current)
    if rows:
        require(rows[-1]['incoming'] == thread, 'Transferred binding changed')
    return current, thread


@contextmanager
def locked(folder):
    private_dir(folder)
    fd = os.open(folder / 'succession.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'r+b') as out:
        fcntl.flock(out, fcntl.LOCK_EX)
        yield


def require_caller(client, thread):
    # A binding check within one trusted operator account, not an OS security boundary.
    if client == 'codex':
        require(os.environ.get('CODEX_THREAD_ID') == thread, 'Not the bound Codex supervisor')
        return
    pid = os.getppid()
    while pid > 1:
        process = Path('/proc') / str(pid)
        args = (process / 'cmdline').read_bytes().split(b'\0')
        if (process.stat().st_uid == os.getuid() and
                (process/'exe').resolve() == Path(shutil.which('claude') or '/missing').resolve() and
                any(pair in ((b'--resume', thread.encode()), (b'--session-id', thread.encode()))
                    for pair in zip(args, args[1:])) and
                (process/'cwd').resolve() == Path.cwd()):
            return
        pid = int((process/'stat').read_text().rpartition(')')[2].split()[1])
    raise ValueError('Bound Claude supervisor is not visible')


def published():
    def git(*args):
        return sp.check_output(['git', *args], text=True, timeout=20).strip()
    require(git('remote', 'get-url', 'origin') in {
        'https://github.com/Sowapps/omniscenda', 'https://github.com/Sowapps/omniscenda.git',
        'git@github.com:Sowapps/omniscenda.git','ssh://git@github.com/Sowapps/omniscenda.git'},
        'Unexpected origin')
    require(git('branch', '--show-current') == 'main' and not git('status', '--porcelain'),
            'Use a clean main checkout')
    head = git('rev-parse', 'HEAD')
    require(git('ls-remote', '--exit-code', 'origin', 'refs/heads/main') == head+'\trefs/heads/main',
            'Check remote main before transferring')
    sp.run([os.sys.executable, '-IB', 'tools/dev/agents/continuity.py'], check=True, timeout=30)
    if git('rev-parse', 'HEAD') != head or git('status', '--porcelain'):
        raise ValueError('Checkout changed during verification')
    return head


def save(folder, rows):
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        path = Path(temp) / 'receipt'
        with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'w') as stream:
            json.dump(rows, stream, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(path, folder / 'transfers.json')
        fd = os.open(folder, os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


@contextmanager
def quiet_dispatch(folder):
    """Keep mission reservations out of the final read and write."""
    state = folder.parent/'state/waves'
    if state.resolve() != state:
        raise ValueError('Unexpected mission storage')
    state.mkdir(mode=0o700, parents=True, exist_ok=True)
    private_dir(state)
    with (state/'dispatch.lock').open('a') as gate:
        fcntl.flock(gate, fcntl.LOCK_EX)
        import capacity
        require(not any(capacity.occupied(path) for path in state.glob('*.mission')),
                'Reconcile active assignments first')
        yield


def transfer(folder, plan):
    require(PLAN.fullmatch(plan), 'Expected a unique plan reference')
    with locked(folder):
        current, outgoing = holder(folder)
        rows = ledger(folder)
        if rows and rows[-1]['plan'] == plan:
            return current  # Lost response after the atomic write. No second switch.
        require(not any(row['plan'] == plan for row in rows), 'Already superseded')
        require_caller(current, outgoing)
        evidence = json.loads(read(folder / (plan + '.ready.json')))
        target = next(client for client in CLIENTS if client != current)
        incoming = binding(folder, target)
        require(incoming != outgoing, 'Identical client bindings')
        expected = dict(plan=plan, sequence=len(rows)+1, outgoing=outgoing, incoming=incoming,
                        approval='GO', to=target, model=MODEL, effort='high')
        expected['from'] = current
        require(isinstance(evidence, dict) and all(evidence.get(k) == v for k,v in expected.items()),
                'Stale or incomplete approval')
        for field in ('authority', 'readiness', 'routing', 'reconciliation'):
            require(isinstance(evidence.get(field), str) and evidence[field].strip(),
                    'Missing evidence for ' + field)
        expected['revision'] = published()
        require(evidence.get('revision') == expected['revision'], 'Checkpoint changed')
        require(holder(folder) == (current, outgoing) and binding(folder, target) == incoming,
                'Binding changed during handover')
        with quiet_dispatch(folder):
            save(folder, rows + [expected])
            if not (folder/'transferred').exists():
                (folder/'transferred').touch(mode=0o600, exist_ok=False)
        return target
