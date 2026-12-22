"""One private tmux server for one bounded native Codex batch client."""
import fcntl
import json
from pathlib import Path
import shutil
import signal
import socket as net
import subprocess as sp
import sys
import tempfile
import time


def worker(result, seconds, command, measure=False, *, attempt=None):
    # The client remains bounded even if the monitoring process disappears.
    if measure:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import telemetry
        cancelled = result.with_name("cancel")
        stopping = False

        def stop(*_):
            nonlocal stopping
            stopping = True

        for sig in (signal.SIGHUP, signal.SIGTERM, signal.SIGINT):
            signal.signal(sig, stop)
        code, summary = telemetry.run(command, seconds, lambda: stopping or cancelled.exists())
        if attempt is not None:
            import recovery
            recovery.seal(attempt, int(attempt.parent.name), str(result.with_name("socket")),
                          code, summary)
        tmp = result.with_name("pending")
        tmp.write_text(json.dumps({"code": code, "usage": summary}))
        tmp.replace(result)
        return code
    try:
        code = sp.run(command, stdin=sp.DEVNULL, timeout=seconds).returncode
    except sp.TimeoutExpired:
        code = 124
    result.write_text(str(code))
    return code


def supervise(command, work, issue, seconds, checkpoint, env, interval=30, *, worker_lock=None, usage=None):
    if not 1 <= seconds <= 3600:
        raise ValueError('Expected a bounded client runtime')
    attempt = None
    if usage is not None and worker_lock is not None:
        lock = Path(worker_lock)
        # The batch launcher passes the private mission work and lock paths.
        delivery = lock.parent/str(issue)
        if Path(work) == delivery/'work' and lock == lock.parent/f'{issue}.worker':
            import recovery
            attempt = recovery.begin(delivery, issue)
    folder = Path(tempfile.mkdtemp(prefix='os-wave-', dir='/tmp'))
    result = folder/'exit'
    socket = str(folder/'socket')
    name = f'os-{issue}'
    tmux = ['tmux','-S',socket,'-f','/dev/null']
    env = {k:v for k,v in env.items() if k not in ('TMUX','TMUX_PANE','TMUX_TMPDIR')}

    def control(*args):
        return sp.run([*tmux,*args], cwd=work, env=env, stdin=sp.DEVNULL,
                      capture_output=True, timeout=5)
    def read_result():
        if usage is None:
            code = int(result.read_text())
            return code if code >= 0 else 128-code
        import telemetry
        row = json.loads(result.read_text())
        summary = row["usage"]
        for key in (*telemetry.FIELDS, "observed_compactions"):
            usage[key] = telemetry.count(summary.get(key))
        if summary.get("coverage") in ("complete", "partial", "unavailable"):
            usage["coverage"] = summary["coverage"]
        return int(row["code"])

    deadline = time.monotonic()+seconds+8
    next_check = time.monotonic()+min(1, interval)
    try:
        # Long UTF-8 assignments can exceed tmux's command message limit.
        # The private worker consumes argv once, without a shell or tmux parsing it.
        args = folder/'argv.json'
        with args.open('x', encoding='utf-8') as stream:
            json.dump(list(map(str, command)), stream)
        start = control('new-session','-d','-s',name,sys.executable,'-IB',
                        str(Path(__file__).resolve()),str(result),str(seconds),str(worker_lock or ""),
                        "measure" if usage is not None else "plain", str(attempt or ""))
        if start.returncode:
            raise RuntimeError('Cannot start the private tmux session')
        while True:
            live = control('has-session','-t','='+name)
            if live.returncode:
                if not result.is_file():
                    raise RuntimeError('Session ended without a client status')
                return read_result()
            now = time.monotonic()
            if now >= deadline:
                raise sp.TimeoutExpired(['tmux',name],seconds)
            if now >= next_check:
                if not checkpoint():
                    raise RuntimeError('Quota checkpoint unavailable or exhausted')
                next_check = time.monotonic()+interval
            time.sleep(0.25)
    finally:
        if usage is not None and not result.exists() and not stopped(socket):
            (folder/'cancel').touch()
            for _ in range(40):
                if result.exists() or stopped(socket):
                    break
                time.sleep(0.05)
        close_session(control, name, socket)
        try:
            # The worker may finish while the supervisor is checking quota.
            if usage is not None and result.is_file():
                read_result()
        finally:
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
    attempt = Path(sys.argv[5]) if len(sys.argv) > 5 and sys.argv[5] else None
    sys.exit(worker(result, int(sys.argv[2]), command, sys.argv[4] == 'measure', attempt=attempt))
