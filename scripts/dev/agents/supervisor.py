"""Resume the designated Omniscenda supervisor without copying conversations."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import runpy
import subprocess as sp
import sys
import tempfile
import threading
import uuid

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import succession
options = runpy.run_path(str(OPS/'codex-options.py'))['options']
SUPERVISOR_EFFORT = ('-c', 'model_reasoning_effort="high"')


def display():
    """Apply the operator's interface preferences to this interactive client only."""
    return ['--no-alt-screen', '-c', 'tui.fullscreen_transcript=false',
            '-c', 'tui.status_line=["current-dir","git-branch","model-with-reasoning","context-used","five-hour-limit","weekly-limit"]',
            '-c', 'tui.status_line_use_colors=true']


def progress(done):
    elapsed = 0
    while not done.wait(30):
        elapsed += 30
        print(f'Initialisation en cours depuis {elapsed} s. En attente de Codex.', flush=True)


def bind(folder, value):
    thread = str(uuid.UUID(value))
    path = folder / 'thread'
    if path.exists():
        if path.read_text().strip() != thread:
            raise ValueError('Another conversation is already pinned.')
        return
    with tempfile.TemporaryDirectory(dir=folder) as scratch:
        staged = Path(scratch) / 'thread'
        with staged.open('x') as out:
            print(thread, file=out)
            out.flush()
            os.fsync(out.fileno())
        os.link(staged, path)


def first(folder):
    prompt = (OPS/'initial.md').read_text().replace('{ops}', str(OPS))
    print('Omniscenda · initialisation de la conversation de pilotage…', flush=True)
    with sp.Popen(['codex','exec','--json',*options('exec'),*SUPERVISOR_EFFORT,'--sandbox','read-only',prompt],
                  stdin=sp.DEVNULL, stdout=sp.PIPE, text=True) as proc:
        done = threading.Event()
        heartbeat = threading.Thread(target=progress, args=(done,), daemon=True)
        heartbeat.start()
        try:
            for line in proc.stdout:
                event = json.loads(line)
                if event.get('type') == 'thread.started':
                    bind(folder, event['thread_id'])
                    print('Conversation enregistrée. Diagnostic initial en lecture seule.', flush=True)
                if event.get('type') == 'item.completed' and event['item'].get('type') == 'command_execution':
                    print('Commande de diagnostic terminée · ' + str(event['item'].get('status','')), flush=True)
                if event.get('type') == 'item.completed' and event['item'].get('type') == 'agent_message':
                    print(event['item']['text'], flush=True)
                if event.get('type') in ('error','turn.failed'):
                    print(event.get('message') or event.get('error'), file=sys.stderr)
        except BaseException:
            proc.terminate()
            raise
        finally:
            done.set()
            heartbeat.join()
    if not (folder/'thread').exists():
        raise ValueError('No conversation returned. Check client access before retrying.')
    if proc.returncode:
        raise ValueError('Initialization incomplete. The next launch will resume the recorded conversation.')


def interactive(command):
    os.execvp(command[0], command)


def transfer_evidence(folder):
    return (any(os.path.lexists(folder/name) for name in ('claude-thread','claude-lead.json','active.json'))
            or any(folder.glob('*.transferred')) or any(folder.glob('*.closed.json')))


def initial_holder(folder):
    """Finish an interrupted first launch or migrate a sole legacy Codex binding."""
    if os.path.lexists(folder/'holder'):
        return
    if transfer_evidence(folder):
        raise ValueError('Reconcile the missing holder with transfer evidence first.')
    thread = succession.binding(folder, 'codex')
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        staged = Path(temp)/'holder'
        with staged.open('x') as out:
            print('codex', thread, file=out)
            out.flush()
            os.fsync(out.fileno())
        os.link(staged, folder/'holder')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--status', action='store_true', help='Identify the holder without invoking a client')
    action.add_argument('--check-holder', action='store_true', help='Check the current client binding')
    action.add_argument('--open', metavar='PLAN')
    action.add_argument('--snapshot', metavar='PLAN')
    action.add_argument('--transfer', nargs=3, metavar=('OLD','NEW','PLAN'))
    action.add_argument('--recover', nargs=3, metavar=('OLD','NEW','PLAN'))
    action.add_argument('client', nargs='?', choices=succession.CLIENTS,
                        help='Open this client and make it the holder. Without a name, open the current holder')
    args = parser.parse_args()
    root = Path.cwd()
    if not (root/'app/composer.json').is_file() or json.loads(
            (root/'app/composer.json').read_text())['name'] != 'sowapps/omniscenda':
        raise ValueError('Run the installed scripts/dev/adp.sh from an Omniscenda checkout.')
    folder = root/'local'/'supervisor'
    if folder.resolve() != folder:
        raise ValueError('Unexpected supervisor directory.')
    path = folder/'thread'
    if path.is_symlink():
        raise ValueError('Unsafe conversation reference.')
    os.umask(0o077)
    if args.open:
        return succession.activate(succession.home(), args.open)
    if args.snapshot:
        return succession.snapshot(succession.home(), args.snapshot)
    if args.transfer or args.recover:
        return succession.transfer(succession.home(), *(args.transfer or args.recover),
                                   recover=bool(args.recover))
    configured = path.exists() or os.path.lexists(folder/'holder') or transfer_evidence(folder)
    if args.status or args.check_holder:
        if not configured and args.status:
            print('First launch pending')
            return
        if args.status and not os.path.lexists(folder/'holder'):
            print('Binding present. Reconcile holder before acting.')
            return
        client = succession.holder(succession.home())
        if args.check_holder:
            succession.caller(folder, client, native=False)
        print('Holder:', succession.title(client))
        return
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    if folder.stat().st_uid != os.getuid() or folder.stat().st_mode & 0o077 or path.is_symlink():
        raise ValueError('Expected a private supervisor folder.')
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise ValueError('Run the supervisor in an interactive terminal.')
    with succession.locked(succession.home()):
        if not configured and not path.exists():
            if args.client == 'claude':
                raise ValueError('Recover the existing binding first')
            if sp.run(['codex','login','status'],capture_output=True,timeout=10).returncode:
                raise ValueError('Sign in to Codex on this host first.')
            first(folder)
        initial_holder(folder)
        current = succession.holder(folder)
        client = args.client or current
        thread = succession.binding(folder, client)
        if client != current:
            succession.operator_shell()
        command = succession.rejoin(folder, client, thread)
        if command is None:
            fd = os.open(folder/(client+'.interactive.lock'), os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW, 0o600)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:
                raise ValueError('Session already open. Rejoin the existing terminal.') from None
            os.set_inheritable(fd, True)
            command = (succession.claude_command(folder, thread) if client == 'claude' else
                       ['codex','resume',*options('resume'),*SUPERVISOR_EFFORT,*display(),
                        '--sandbox','workspace-write', thread])
        # The client can be opened. Only now does naming it change the holder.
        if client != current:
            succession.designate(folder, current, client)
            print('New holder:', succession.title(client), flush=True)
        else:
            print(succession.title(client), flush=True)
        for inherited in ('CLAUDECODE', *(('CODEX_THREAD_ID', 'NO_COLOR') if client == 'claude' else ())):
            os.environ.pop(inherited, None)
    return interactive(command)


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (ValueError, KeyError, TypeError, AttributeError, OSError, EOFError, sp.SubprocessError) as error:
        sys.exit(str(error))
