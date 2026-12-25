#!/usr/bin/env python3
# Adapted from SoHub scripts/dev/adp.py by Florent HAZARD, revision c9a193c.
"""Select a bound conversation. Selection never transfers the project."""
import fcntl
import hashlib
import re
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess as sp
import sys
import tempfile
import uuid

ROOT = Path(__file__).resolve().parents[3]
CLIENTS = {'codex': 'thread', 'claude': 'claude-thread'}


def git(*args):
    return sp.check_output(['git', *args], cwd=ROOT, text=True, timeout=30).strip()


def home():
    directory = ROOT/'local/supervisor'
    if (directory.resolve() != directory or not directory.is_dir()
            or directory.stat().st_uid != os.getuid() or directory.stat().st_mode & 0o077):
        raise ValueError('Restore the supervision record')
    return directory


def title(client):
    return 'Astra SUP-004 ' + client.capitalize()


def private(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError('Private file required')
    return path.read_text().strip()


def claude_settings(directory):
    # A handover profile belongs to the project, independent of review workers.
    requested = json.loads(private(directory/'claude-lead.json'))
    if (set(requested) != {'thread','model','effort'} or
            requested['model'] != 'opus' or
            requested['effort'] != 'high' or
            str(uuid.UUID(requested['thread'])) != requested['thread']):
        raise ValueError('Invalid lead settings')
    return requested


def claude_options(directory, thread):
    profile = claude_settings(directory)
    if profile['thread'] != thread:
        raise ValueError('Unrelated lead profile')
    return ['--model',profile['model'],'--effort',profile['effort'],'--autocompact','1000000']


def binding(directory, client):
    if client == 'claude':
        return claude_settings(directory)['thread']
    value = private(directory / CLIENTS[client])
    if str(uuid.UUID(value)) != value:
        raise ValueError('Invalid thread')
    return value


def holder(directory):
    value = private(directory / 'holder')
    client, _, thread = value.partition(' ')
    bound = binding(directory, client)
    # The original Codex installation predates handover receipts.
    if thread != bound:
        raise ValueError('The selected thread has changed')
    return client


def running_claude(process, thread, project, installed):
    """An upgrade can move the command symlink while the original client runs."""
    binary = (process/'exe').resolve()
    if binary == installed:
        return True
    if (binary.parent != installed.parent or binary.parent != Path.home()/'.local/share/claude/versions'
            or not re.fullmatch(r'[0-9]+[.][0-9]+[.][0-9]+', binary.name)
            or not binary.is_file() or binary.stat().st_uid != os.getuid()
            or binary.stat().st_mode & 0o022):
        return False
    state = json.loads(private(Path.home()/'.claude/sessions'/(process.name+'.json')))
    born = (process/'stat').read_text().rpartition(')')[2].split()[19]
    return (state.get('version') == binary.name and state.get('sessionId') == thread
            and state.get('pid') == int(process.name) and state.get('procStart') == born
            and state.get('cwd') == str(project) and (process/'cwd').resolve() == project)


def caller(directory, expected, *, native=True):
    if expected != holder(directory):
        raise ValueError('Not the holder')
    thread = binding(directory, expected)
    if expected == 'codex':
        if os.getenv('CODEX_THREAD_ID') != thread:
            raise ValueError('Wrong supervisor thread')
        if not native:
            return
    pid = os.getppid()
    binary = Path(shutil.which(expected) or '/missing').resolve()
    for _ in range(64):
        if pid <= 1:
            break
        process = Path('/proc', str(pid))
        if ((expected == 'codex' and (process/'exe').resolve() == binary)
                or (expected == 'claude' and running_claude(process,thread,directory.parents[1],binary))):
            args = (process/'cmdline').read_bytes().split(b'\0')
            if expected == 'codex' and b'resume' in args and args[-2] == thread.encode():
                return
            if expected == 'claude' and any(k in (b'--session-id', b'--resume', b'-r')
                    and v == thread.encode() for k,v in zip(args,args[1:])):
                return
            break
        pid = int((process/'stat').read_text().rpartition(')')[2].split()[1])
    raise ValueError('Wrong native process')


def available(directory, plan):
    if (not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9-]{0,63}', plan) or any(
            os.path.lexists(directory/(plan+suffix)) for suffix in ('.closed.json','.transferred'))):
        raise ValueError('Invalid or already completed plan')


def require_owner(record, native=True):
    directory = home()
    if directory is None:
        raise ValueError('Set the supervision root first')
    available(directory, record['plan'])
    caller(directory, record['holder'], native=native)
    current = json.loads(private(directory / 'active.json'))
    for field in ('plan', 'base', 'version', 'approval', 'scope', 'holder', 'evidence'):
        if current[field] != record[field]:
            raise ValueError('Divergent plan')


@contextmanager
def locked(directory):
    if directory != ROOT/'local/supervisor':
        raise ValueError('Use the primary checkout')
    with os.fdopen(os.open(directory/'handover.lock', os.O_RDWR | os.O_CREAT |
                          os.O_NOFOLLOW, 0o600), 'r+b') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def activate(directory, plan):
    with locked(directory):
        available(directory, plan)
        source = directory/(plan+'.pending.json')
        record = json.loads(private(source))
        caller(directory,record['holder'])
        if (record['plan'] != plan or record['approval'] != 'GO' or not record['evidence'].strip()
                or not record['scope'] or record['base'] != git('rev-parse','HEAD')):
            raise ValueError('Unverified plan')
        # Link exclusively so a concurrent or unrelated approval cannot be replaced.
        os.link(source, directory/'active.json', follow_symlinks=False)
        source.unlink()


def inventory(folder, create=False):
    if git('diff','--cached','--name-only'):
        raise ValueError('Reconcile staged changes before transfer')
    if create:
        folder.mkdir(mode=0o700)
    if folder.resolve() != folder or folder.stat().st_mode & 0o077:
        raise ValueError('Unsafe backup')
    entries = {}
    paths = os.fsdecode(sp.check_output(['git','ls-files','--modified','--others',
                                         '--exclude-standard','-z'], cwd=ROOT))
    for index,name in enumerate(sorted(set(paths.split(chr(0))) - {''})):
        source = ROOT/name
        if not source.is_file() or source.resolve() != source or source.stat().st_uid != os.getuid():
            raise ValueError('Reconcile deleted or indirect work')
        data = source.read_bytes()
        dest = folder/str(index)
        if create:
            with dest.open('xb') as out:
                out.write(data)
        if dest.is_symlink() or dest.read_bytes() != data:
            raise ValueError('Local work changed')
        entries[name] = [index, hashlib.sha256(data).hexdigest(), stat.S_IMODE(source.stat().st_mode)]
    manifest = folder/'manifest.json'
    if create:
        with manifest.open('x') as out:
            json.dump(entries,out,indent=2)
    if entries != json.loads(private(manifest)):
        raise ValueError('Inventory mismatch')
    return len(entries)


def snapshot(directory,plan):
    with locked(directory):
        record = json.loads(private(directory/'active.json'))
        require_owner(record)
        if record['plan'] != plan or 'handover' not in record['scope']:
            raise ValueError('No matching transfer')
        print('Protected working files:', inventory(directory/(plan+'.files'),create=True))


def recovery(directory, old, new, plan):
    """The operator can replace only the missing outgoing caller at a real console."""
    if (not sys.stdin.isatty() or not sys.stdout.isatty() or os.getenv('CODEX_THREAD_ID')
            or os.getenv('CLAUDECODE') or holder(directory) != old):
        raise ValueError('Use the operator console after stopping the old client')
    with (directory/(old+'.interactive.lock')).open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    phrase = 'RECOVER '+plan+' '+new
    print('Verify the old client has stopped. Confirm the mandate, handover and new client.')
    if input('Confirm with '+phrase+': ') != phrase:
        raise ValueError('Recovery cancelled')
    closed = directory/(plan+'.closed.json')
    if not os.path.lexists(closed):
        # A quota interruption may precede the outgoing client's final paperwork.
        available(directory,plan)
        if os.path.lexists(directory/'active.json') or git('status','--porcelain'):
            raise ValueError('Reconcile active work and local changes first')
        head = git('rev-parse','HEAD')
        git('cat-file','-e','HEAD:notes/handover/'+plan+'.md')
        if git('symbolic-ref','--short','HEAD') != 'main' or git('ls-remote','origin','refs/heads/main') != head+'\trefs/heads/main':
            raise ValueError('Reconcile publication first')
        print('Published revision',head,'· only after independent review, Opus 5.6 high and routing checks')
        refs = {field:input('Private reference, no secrets ('+field+'): ').strip()
                for field in ('evidence','readiness','routing','independent')}
        if not all(refs.values()) or input('Approve these references with GO: ') != 'GO':
            raise ValueError('Missing operator evidence')
        record = dict(plan=plan, holder=old, transferTo=new, approval='GO', scope=['handover'],
                      sourceThread=binding(directory,old),targetThread=binding(directory,new),
                      verified=head,review=dict(revision=head,independent=refs.pop('independent')),
                      model='Claude Opus 5.6',effort='high',**refs)
        folder = directory/(plan+'.files')
        inventory(folder,create=not os.path.lexists(folder))
        with closed.open('x') as out:
            json.dump(record,out)


def transfer(directory, old, new, plan, *, recover=False):
    if directory != ROOT/'local/supervisor' or {old,new} != set(CLIENTS) or not re.fullmatch(r'[A-Z][A-Z0-9-]{0,62}', plan):
        raise ValueError('Invalid transfer')
    # Serialize role changes. The active plan must have been archived already.
    import capacity
    with locked(directory), capacity.dispatch_lock():
        if os.path.lexists(directory/(plan+'.transferred')):
            raise ValueError('Reconcile the existing transfer receipt first')
        if recover:
            recovery(directory, old, new, plan)
        else:
            caller(directory, old)
        binding(directory, new)
        record = json.loads(private(directory / (plan+'.closed.json')))
        head = git('rev-parse', 'HEAD')
        if (os.path.lexists(directory/'active.json') or record['plan'] != plan
                or record['approval'] != 'GO' or record['holder'] != old
                or record['transferTo'] != new or 'handover' not in record['scope']
                or record['verified'] != head or record['review']['revision'] != head
                or not record['evidence'].strip() or not record['readiness'].strip()
                or not record['review']['independent'].strip() or record['targetThread'] == record['sourceThread']
                or record['targetThread'] != binding(directory, new) or git('symbolic-ref', '--short', 'HEAD') != 'main'
                or git('ls-remote', 'origin', 'refs/heads/main') != head+'\trefs/heads/main'):
            raise ValueError('Unverified transfer')
        if (record['sourceThread'] != binding(directory, old) or not record['routing'].strip()
                or record['model'] != 'Claude Opus 5.6' or record['effort'] != 'high'):
            raise ValueError('Verify client readiness and routing')
        git('cat-file', '-e', 'HEAD:notes/handover/'+plan+'.md')
        sp.run([sys.executable,'-IB',ROOT/'tools/dev/agents/continuity.py'],check=True,cwd=ROOT)
        if capacity.report()['active']:
            raise ValueError('Remaining engineering assignments')
        inventory(directory/(plan+'.files'))
        pending = None
        try:
            with tempfile.NamedTemporaryFile(dir=directory, mode='w', delete=False) as out:
                pending = Path(out.name)
                out.write(new+' '+record['targetThread']+'\n')
                out.flush()
                os.fsync(out.fileno())
            if (holder(directory) != old or os.path.lexists(directory/'active.json')
                    or git('rev-parse','HEAD') != head or binding(directory, new) != record['targetThread']):
                raise ValueError('State changed')
            # A crash after reservation requires reconciliation, never a blind replay.
            with (directory/(plan+'.transferred')).open('x') as receipt:
                receipt.write(head+'\n'+('operator' if recover else old)+'\n')
                receipt.flush()
                os.fsync(receipt.fileno())
            os.replace(pending,directory/'holder')
        finally:
            if pending is not None:
                pending.unlink(missing_ok=True)
        print('Holder:', title(holder(directory)))
