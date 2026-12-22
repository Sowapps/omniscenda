"""Private evidence for a Codex batch whose supervisor may disappear."""
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import stat
import tempfile

from mission import require, sha
from telemetry import unique_object


def sync_directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


@contextmanager
def regular(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid(),
                f'Expected an owned regular file at {path.name}')
        yield stream


def private(path):
    info = path.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid()
            and not info.st_mode & 0o077, f'Expected a private directory at {path.name}')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    with regular(path) as stream:
        return stream.read()


def record_bytes(row):
    return (json.dumps(row, sort_keys=True) + '\n').encode()


def publish(path, row):
    """Make a complete record visible atomically, retaining any existing record."""
    data = record_bytes(row)
    try:
        existing = read(path)
    except FileNotFoundError:
        pass
    else:
        require(existing == data, f'Conflicting {path.name} already exists')
        sync_directory(path.parent)
        return
    fd, pending = tempfile.mkstemp(prefix='.pending-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.link(pending, path)
        except FileExistsError:
            require(read(path) == data, f'Conflicting {path.name} already exists')
        sync_directory(path.parent)
    finally:
        os.unlink(pending)


def identity(attempt, issue):
    private(attempt)
    folder = attempt.parent
    raw = read(attempt/'running.json')
    status = json.loads(raw)
    job = json.loads(read(folder/'mandate.json'))
    require(isinstance(job, dict) and isinstance(status, dict), 'Invalid mandate or status')
    require(job.get('provider') == 'codex' and type(job.get('issue')) is int
            and job['issue'] == issue
            and isinstance(job.get('id'), str), 'Expected the local Codex mandate')
    expected = dict(issue=issue, mission=job['id'], fingerprint=sha(job))
    require(all(status.get(key) == value for key, value in expected.items())
            and status.get('state') == 'running' and 'exit_code' in status
            and status['exit_code'] is None,
            'Running status does not match the mandate fingerprint')
    return expected | {'running_sha256': digest(raw), 'attempt': attempt.name}, job


def begin(folder, issue):
    private(folder.parent)
    private(folder)
    require(not os.path.lexists(folder/'REPORT.md'), 'Expected a fresh Codex report path')
    # Preserve the specific status inode, even across a retry with identical JSON.
    attempt = Path(tempfile.mkdtemp(prefix='codex-attempt-', dir=folder))
    status = folder/'status.json'
    with regular(status) as stream:
        os.link(status, attempt/'running.json', follow_symlinks=False)
        identity(attempt, issue)
        os.fsync(stream.fileno())
    with regular(folder/'mandate.json') as stream:
        os.fsync(stream.fileno())
    sync_directory(attempt)
    sync_directory(folder)
    sync_directory(folder.parent)
    return attempt


def report_evidence(folder, *, durable=False):
    try:
        with regular(folder/'REPORT.md') as stream:
            data = stream.read()
            if durable:
                os.fsync(stream.fileno())
    except FileNotFoundError:
        return None
    try:
        usable = bool(data.decode('utf-8').strip())
    except UnicodeDecodeError:
        usable = False
    return dict(sha256=digest(data), bytes=len(data), usable=usable)


def seal(attempt, issue, socket, code, usage):
    evidence, _ = identity(attempt, issue)
    report = report_evidence(attempt.parent, durable=True)
    sync_directory(attempt.parent)
    payload = evidence | dict(
        version=1, socket=socket, exit_code=code, usage=usage, report=report,
        time=datetime.now(timezone.utc).isoformat(timespec='seconds'))
    publish(attempt/'terminal.json', payload | {'seal_sha256': sha(payload)})


@contextmanager
def idle(path, label):
    with regular(path) as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError(f'{label} is still active') from None
        yield


def current_attempt(folder):
    status = (folder/'status.json').lstat()
    require(stat.S_ISREG(status.st_mode), 'Expected a regular supervisor status')
    matches = []
    for attempt in folder.glob('codex-attempt-*'):
        private(attempt)
        try:
            running = (attempt/'running.json').lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISREG(running.st_mode) and os.path.samestat(status, running):
            matches.append(attempt)
    require(len(matches) == 1, 'No unique recovery attempt for the current supervisor status')
    return matches[0]


@contextmanager
def current_terminal(state, issue):
    require(type(issue) is int and issue > 0, 'Expected a positive issue number')
    folder = state/str(issue)
    private(state)
    private(folder)
    with idle(state/f'{issue}.mission', 'Supervisor'):
        attempt = current_attempt(folder)
        # A worker may still be starting. Avoid taking its lock before it has sealed.
        try:
            raw = read(attempt/'terminal.json')
        except FileNotFoundError:
            raise ValueError('No terminal receipt for the current attempt') from None
        with idle(state/f'{issue}.worker', 'Worker'):
            yield attempt, raw


def pending_digest(path, job, receipt, client_state, report):
    try:
        with regular(path) as stream:
            raw = stream.read()
    except FileNotFoundError:
        return None
    error = 'Supervisor receipt is pending and is incomplete or conflicts with the terminal receipt'
    try:
        expected = dict(issue=receipt['issue'], mission=receipt['mission'],
                        fingerprint=receipt['fingerprint'], state=client_state,
                        exit_code=receipt['exit_code'], items=job.get('items', []),
                        usage=receipt['usage'], report_bytes=report['bytes'] if report else None)
        row = json.loads(raw.decode('utf-8'), object_pairs_hook=unique_object)
        require(raw.endswith(b'\n') and isinstance(row, dict), error)
        # JSON encoding distinguishes booleans and floats from integer counters.
        require(record_bytes({key: row[key] for key in expected}) == record_bytes(expected), error)
        time = datetime.fromisoformat(row['time'])
        account = row['account']
        brief = job.get('brief')
        require(time.tzinfo is not None and time >= datetime.fromisoformat(receipt['time'])
                and type(row['elapsed_ms']) is int and row['elapsed_ms'] >= 0
                and isinstance(brief, str) and type(row['brief_bytes']) is int
                and row['brief_bytes'] == len(brief.encode())
                and isinstance(account, dict) and {'before', 'after', 'checkpoints', 'available'} <= account.keys()
                and all(account[key] is None or isinstance(account[key], list) for key in ('before', 'after'))
                and all(type(account[key]) is int for key in ('checkpoints', 'available'))
                and 0 <= account['available'] <= account['checkpoints'], error)
        json.dumps(row, allow_nan=False)
    except (ValueError, KeyError, TypeError, RecursionError):
        raise ValueError(error) from None
    return digest(raw)


def verified_result(attempt, issue, raw, stopped):
    receipt = json.loads(raw)
    evidence, job = identity(attempt, issue)
    require(isinstance(receipt, dict) and type(receipt.get('version')) is int
            and receipt['version'] == 1
            and all(receipt.get(key) == value for key, value in evidence.items()),
            'Terminal receipt does not match the mandate and attempt')
    payload = {key: value for key, value in receipt.items() if key != 'seal_sha256'}
    require(receipt.get('seal_sha256') == sha(payload), 'Terminal receipt checksum differs')
    socket = receipt.get('socket')
    require(isinstance(socket, str) and re.fullmatch(r'/tmp/os-wave-[a-z0-9_]+/socket', socket)
            and stopped(socket), 'Cannot verify private session shutdown')
    code = receipt.get('exit_code')
    require(type(code) is int and -signal.NSIG < code <= 255, 'Invalid client exit code')
    report = report_evidence(attempt.parent)
    require('report' in receipt and receipt['report'] == report,
            'Report differs from the terminal receipt')
    require(code != 0 or (report and report['usable']),
            'Successful client exit requires a nonblank UTF-8 report')
    client_state = 'exited' if code == 0 else (
        'interrupted' if code == 124 or code < 0 else 'failed')
    recovered = dict(receipt, client_state=client_state, terminal_sha256=digest(raw))
    pending = pending_digest(attempt.parent/'pending', job, receipt, client_state, report)
    if pending is not None:
        recovered['pending_sha256'] = pending
    return recovered


def reconcile(state, issue, stopped):
    with current_terminal(state, issue) as (attempt, raw):
        recovered = verified_result(attempt, issue, raw, stopped)
        publish(attempt/'reconciled.json', recovered)
        return recovered


def reconciled_state(state, issue, status, stopped):
    """Return the verified client outcome for the status snapshot, without writing."""
    try:
        with current_terminal(state, issue) as (attempt, raw):
            existing = read(attempt/'reconciled.json')
            if status == read(attempt/'running.json'):
                recovered = verified_result(attempt, issue, raw, stopped)
                if existing == record_bytes(recovered):
                    return recovered['client_state']
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        pass
    return None
