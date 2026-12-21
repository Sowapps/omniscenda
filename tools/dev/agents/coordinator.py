"""One private tmux server for one bounded native Codex batch client."""
import fcntl
import json
from pathlib import Path
import shutil
import socket as net
import subprocess as sp
import sys
import tempfile
import time


def worker(result, seconds, command):
    # The client remains bounded even if the monitoring process disappears.
    try:
        code = sp.run(command, stdin=sp.DEVNULL, timeout=seconds).returncode
    except sp.TimeoutExpired:
        code = 124
    result.write_text(str(code))
    return code


def supervise(command, work, issue, seconds, checkpoint, env, interval=30, *, worker_lock=None):
    if not 1 <= seconds <= 3600:
        raise ValueError('Expected a bounded client runtime')
    folder = Path(tempfile.mkdtemp(prefix='os-wave-', dir='/tmp'))
    result = folder/'exit'
    socket = str(folder/'socket')
    name = f'os-{issue}'
    tmux = ['tmux','-S',socket,'-f','/dev/null']
    env = {k:v for k,v in env.items() if k not in ('TMUX','TMUX_PANE','TMUX_TMPDIR')}

    def control(*args):
        return sp.run([*tmux,*args], cwd=work, env=env, stdin=sp.DEVNULL,
                      capture_output=True, timeout=5)
    deadline = time.monotonic()+seconds+8
    next_check = time.monotonic()+min(1, interval)
    try:
        # Long UTF-8 assignments can exceed tmux's command message limit.
        # The private worker consumes argv once, without a shell or tmux parsing it.
        args = folder/'argv.json'
        with args.open('x', encoding='utf-8') as stream:
            json.dump(list(map(str, command)), stream)
        start = control('new-session','-d','-s',name,sys.executable,'-IB',
                        str(Path(__file__).resolve()),str(result),str(seconds),str(worker_lock or ""))
        if start.returncode:
            raise RuntimeError('Cannot start the private tmux session')
        while True:
            live = control('has-session','-t','='+name)
            if live.returncode:
                if not result.is_file():
                    raise RuntimeError('Session ended without a client status')
                code = int(result.read_text())
                return code if code >= 0 else 128-code
            now = time.monotonic()
            if now >= deadline:
                raise sp.TimeoutExpired(['tmux',name],seconds)
            if now >= next_check:
                if not checkpoint():
                    raise RuntimeError('Quota checkpoint unavailable or exhausted')
                next_check = time.monotonic()+interval
            time.sleep(0.25)
    finally:
        close_session(control, name, socket)
        shutil.rmtree(folder)


def stopped(socket):
    # tmux can leave a stale socket after its last session has ended.
    with net.socket(net.AF_UNIX) as probe:
        probe.settimeout(0.2)
        try:
            probe.connect(socket)
        except (ConnectionRefusedError, FileNotFoundError):
            return True
        except OSError:
            pass
    return False


def close_session(control, name, socket):
    for _ in range(2):
        if stopped(socket):
            return
        try:
            control('kill-session','-t','='+name)
        except (OSError, sp.TimeoutExpired):
            pass
        # A successful command can precede shutdown. Confirm it independently.
        for _ in range(10):
            time.sleep(0.05)
            if stopped(socket):
                return
    # Leave the private socket reachable for manual recovery.
    raise RuntimeError(f'Cannot verify shutdown of {name} at {socket}')


if __name__ == '__main__':
    # Keep a liveness signal independent of the supervising process.
    if sys.argv[3]:
        guard = Path(sys.argv[3]).open('a')
        fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
    result = Path(sys.argv[1])
    args = result.with_name('argv.json')
    command = json.loads(args.read_text(encoding='utf-8'))
    args.unlink()
    sys.exit(worker(result, int(sys.argv[2]), command))
