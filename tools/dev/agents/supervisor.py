"""Start a new Omniscenda supervisor once and pin the resulting local conversation."""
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--status', action='store_true', help='Check binding without invoking a client')
    args = parser.parse_args()
    root = Path.cwd()
    if not (root/'app/composer.json').is_file() or json.loads(
            (root/'app/composer.json').read_text())['name'] != 'sowapps/omniscenda':
        raise ValueError('Run the installed tools/dev/adp.sh from an Omniscenda checkout.')
    folder = root/'local'/'supervisor'
    if folder.resolve() != folder:
        raise ValueError('Unexpected supervisor directory.')
    path = folder/'thread'
    if path.is_symlink():
        raise ValueError('Unsafe conversation reference.')
    if args.status:
        if path.exists():
            uuid.UUID(path.read_text().strip())
            print('Configured')
        else:
            print('First launch pending')
        return
    os.umask(0o077)
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    if folder.stat().st_uid != os.getuid() or folder.stat().st_mode & 0o077 or path.is_symlink():
        raise ValueError('Expected a private supervisor folder.')
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise ValueError('Run the supervisor in an interactive terminal.')
    resume = ['codex','resume',*options('resume'),*SUPERVISOR_EFFORT,*display(),'--sandbox','workspace-write']
    # Serialize only the initial binding. The interactive client receives no lock.
    if not path.exists():
        fd = os.open(folder/'initialize.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, 'r+b') as guard:
            fcntl.flock(guard, fcntl.LOCK_EX)
            if not path.exists():
                if sp.run(['codex','login','status'],capture_output=True,timeout=10).returncode:
                    raise ValueError('Sign in to Codex on this host first.')
                first(folder)
    thread = str(uuid.UUID(path.read_text().strip()))
    print('Ouverture de la conversation interactive…', flush=True)
    return interactive([*resume,thread])


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (ValueError, KeyError, OSError, sp.SubprocessError) as error:
        sys.exit(str(error))
