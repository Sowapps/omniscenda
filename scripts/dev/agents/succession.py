#!/usr/bin/env python3
# Adapted from SoHub scripts/dev/adp.py by Florent HAZARD, revision c9a193c.
"""Bind, open and designate the project supervisor."""
import fcntl
import hashlib
import re
import shlex
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import signal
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
    return 'ADP OS ' + client.capitalize()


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


def claude_home():
    return Path(os.getenv('CLAUDE_CONFIG_DIR') or Path.home()/'.claude')


def claude_state(process):
    """Read the client's own record. Its mode follows the umask, so only foreign writes disqualify it."""
    path = claude_home()/'sessions'/(process.name+'.json')
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o022:
        raise ValueError('Untrusted session record')
    return json.loads(path.read_text())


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
    state = claude_state(process)
    born = (process/'stat').read_text().rpartition(')')[2].split()[19]
    return (state.get('version') == binary.name and state.get('sessionId') == thread
            and state.get('pid') == int(process.name) and state.get('procStart') == born
            and state.get('cwd') == str(project) and (process/'cwd').resolve() == project)


def caller(directory, expected, *, native=True):
    if expected != holder(directory):
        raise ValueError('Not the holder')
    thread = binding(directory, expected)
    if expected == 'codex':
        # A Claude session started from Codex inherits its thread identity.
        if os.getenv('CLAUDECODE') or os.getenv('CODEX_THREAD_ID') != thread:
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


def lineage(pid):
    found = []
    while pid > 1 and len(found) < 64:
        found.append(pid)
        try:
            pid = int(Path('/proc',str(pid),'stat').read_text().rpartition(')')[2].split()[1])
        except OSError:
            break
    return found


def histories(process):
    """Name the histories a Codex process keeps open. Other descriptors can close while they are listed."""
    names = []
    for link in (process/'fd').iterdir():
        try:
            names.append(os.path.basename(os.readlink(link)))
        except FileNotFoundError:
            continue
    return [name for name in names if name.startswith('rollout-')]


def serves(process, client, thread, project):
    """Tell whether a native client serves this conversation now. None means it cannot be established."""
    args = (process/'cmdline').read_bytes().split(b'\0')
    batch = {b'exec'} if client == 'codex' else {b'-p', b'--print'}
    if Path(os.fsdecode(args[0])).name != client or batch & set(args):
        return False
    launched = thread.encode() in args
    if client == 'codex':
        try:
            names = histories(process)
        except PermissionError:
            return launched or None
        return any(thread in name for name in names) if names else launched
    try:
        state = claude_state(process)
        if state['procStart'] == (process/'stat').read_text().rpartition(')')[2].split()[19]:
            return state['sessionId'] == thread
    except (OSError, ValueError, KeyError):
        pass
    # Launch arguments alone cannot rule out a conversation changed inside the client.
    return launched or (None if (process/'cwd').resolve() == project else False)


def live(client, thread, project):
    """List the native clients already serving this conversation, however they were started."""
    found, doubtful = [], []
    for process in Path('/proc').glob('[0-9]*'):
        try:
            answer = process.stat().st_uid == os.getuid() and serves(process, client, thread, project)
        except OSError:
            continue
        if answer is not False:
            (doubtful if answer is None else found).append(int(process.name))
    if doubtful and not found:
        raise ValueError('Cannot identify the conversation of '+client+' process '+str(doubtful[0])+'. Check it first.')
    # Prefer a client in use, then the one opened last. A suspended one must not come back beside it.
    def rank(pid):
        status = fields(pid) or ['T']+['0']*19
        return status[0] != 'T', int(status[19])
    return sorted(found, key=rank, reverse=True)


def fields(pid):
    """Read the kernel status of a process, starting with its state. Empty when it is gone."""
    try:
        return Path('/proc',str(pid),'stat').read_text().rpartition(')')[2].split()
    except OSError:
        return []


def rejoin(directory, client, thread):
    """Return the command joining the open client, instead of resuming the same conversation twice."""
    clients = live(client, thread, directory.parents[1])
    if not clients:
        return None
    if set(clients) & set(lineage(os.getpid())):
        raise ValueError('This command runs inside the session it would open.')
    pid = clients[0]
    # Same terminal: the client is suspended or in the background. Bring it back.
    if fields(pid)[3:5] == fields(os.getpid())[3:5]:
        return [sys.executable,'-IB',str(ROOT/'scripts/dev/agents/foreground.py'),str(pid)]
    servers = [*Path(os.getenv('TMUX_TMPDIR') or '/tmp', 'tmux-'+str(os.getuid())).glob('*'), *directory.glob('*.sock')]
    for socket in servers:
        try:
            if not stat.S_ISSOCK(socket.lstat().st_mode) or socket.lstat().st_uid != os.getuid():
                continue
            listed = sp.run(['tmux','-S',str(socket),'list-panes','-a','-F','#{pane_pid} #{session_id} #{pane_id}'],
                            capture_output=True, text=True, timeout=5)
        except (OSError, sp.TimeoutExpired):
            continue
        panes = {int(line.split()[0]): line.split()[1:] for line in listed.stdout.splitlines()}
        shell = next((p for p in lineage(pid) if p in panes), None)
        if shell is None:
            continue
        target = panes[shell]
        # Suspended in another terminal, whose shell is waiting for a command: continue it from there.
        # Leave any scrolling mode first, or tmux would take the command as its own shortcuts.
        status = fields(pid)
        wake = (['copy-mode','-q','-t',target[1],';','send-keys','-t',target[1],'C-u',shlex.join(['bash',str(ROOT/'scripts/dev/adp.sh')]),'Enter',';']
                if status and status[0] == 'T' and status[5] == str(shell) != status[2] and prompting(shell) else [])
        # Stopped in the foreground of its own terminal: no shell reads there, so no key may be sent.
        if status and status[0] == 'T' and status[2] == status[5]:
            os.killpg(int(status[2]), signal.SIGCONT)
        here = next((panes[p] for p in lineage(os.getpid()) if p in panes), None)
        if here and here[0] == target[0]:
            return ['tmux','-S',str(socket),*wake,'select-window','-t',target[1],';','select-pane','-t',target[1]]
        os.environ.pop('TMUX', None)
        return ['tmux','-S',str(socket),*wake,'attach-session','-t',target[1]]
    raise ValueError('Session already open outside tmux'+place(pid)+'. Return to that terminal, or close it there and run this command again.')


def prompting(pid):
    """Tell whether a shell is editing a command line. A question asked by a script keeps the terminal canonical."""
    import termios
    try:
        if Path('/proc',str(pid),'comm').read_text().strip() not in ('bash','zsh','fish'):
            return False
        fd = os.open('/proc/'+str(pid)+'/fd/0', os.O_RDONLY | os.O_NOCTTY | os.O_NONBLOCK)
        try:
            return not termios.tcgetattr(fd)[3] & termios.ICANON
        finally:
            os.close(fd)
    except (OSError, termios.error):
        return False


def place(pid):
    """Name the terminal of a process, so the operator never has to search for it."""
    try:
        name = os.readlink('/proc/'+str(pid)+'/fd/0')
    except OSError:
        name = ''
    since = sp.run(['ps','-o','lstart=','-p',str(pid)], capture_output=True, text=True, env=dict(os.environ, LC_ALL='C')).stdout.strip()
    return ((' in terminal '+name.removeprefix('/dev/') if name.startswith(('/dev/pts/','/dev/tty')) else '')
            + ' (process '+str(pid)+(', opened '+since if since else '')+')')


def claude_command(directory, thread):
    """Resume a saved conversation or start the reserved one under the same ID."""
    if any((claude_home()/'projects').glob('*/'+thread+'.jsonl')):
        start = ['--resume',thread]
    else:
        # A conversation that took a planned transfer or received a prompt was saved. Never replace a lost one with an empty copy.
        used = [*map(private, directory.glob('*.closed.json'))]
        prompts = claude_home()/'history.jsonl'
        if prompts.exists():
            used += re.findall(r'"sessionId": ?"([^"]+)"', prompts.read_text(errors='replace'))
        if any(thread in text for text in used):
            raise ValueError('Saved conversation missing. Restore it before opening this client.')
        start = ['--session-id',thread]
    # A resumed conversation can still carry an earlier name.
    # Keep the terminal's own scrollback, whatever the account prefers elsewhere.
    return ['claude', *start, '--name', title('claude'), '--settings', '{"tui":"default"}', *claude_options(directory,thread)]


def operator_shell():
    if os.getenv('CLAUDECODE') or os.getenv('CODEX_THREAD_ID'):
        raise ValueError('Only the operator can name another holder, from a shell outside Claude and Codex.')


def designate(directory, old, new):
    """Naming a client is the operator's decision to make it the holder. Call under the handover lock."""
    operator_shell()
    if holder(directory) != old:
        raise ValueError('State changed')
    try:
        import capacity
        running = len(capacity.report()['active'])
    except (ImportError, OSError, ValueError, KeyError, IndexError, StopIteration):
        running = None  # Information only. It must never stop the operator's decision halfway.
    record = dict(running=running, time=datetime.now(timezone.utc).isoformat(timespec='seconds'), old=old, new=new,
                  thread=binding(directory,new), revision=git('rev-parse','HEAD'),
                  branch=git('branch','--show-current'), changes=len(git('status','--porcelain').splitlines()))
    fd = os.open(directory/'holders.jsonl', os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'a') as log:
        print(json.dumps(record), file=log)
        log.flush()
        os.fsync(log.fileno())
    replace_holder(directory, new, record['thread'])
    if record['changes'] or record['running'] != 0:
        print('Left for the new holder:', record['changes'], 'uncommitted files,',
              'unknown' if record['running'] is None else record['running'], 'running assignments')


def replace_holder(directory, client, thread):
    with tempfile.NamedTemporaryFile(dir=directory, mode='w', delete=False) as out:
        pending = Path(out.name)
        try:
            out.write(client+' '+thread+'\n')
            out.flush()
            os.fsync(out.fileno())
            os.replace(pending, directory/'holder')
        finally:
            pending.unlink(missing_ok=True)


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
        sp.run([sys.executable,'-IB',ROOT/'scripts/dev/agents/continuity.py'],check=True,cwd=ROOT)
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
