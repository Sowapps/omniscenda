"""Run a single interactive FORGE measurement while the acquisition service stays paused."""
from contextlib import contextmanager
import os
from pathlib import Path
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "scripts/dev"), str(ROOT / "scripts/dev/agents")]
import knowledges as forge
import heavy
import host_room

SCRATCH = Path("/dev/shm")
RESERVE = 512 * 1024 * 1024
HEADROOM_MIB = 2048


def confirm(group, size):
    if not sys.stdin.isatty() or not sys.stdout.isatty() or os.environ.get("CI"):
        raise SystemExit("Manual terminal confirmation required.")
    code = secrets.token_hex(3)
    print(f"FORGE {group}, {size or 'current edition'}. Acquisitions must remain paused.")
    if input(f"Type {code} to measure this group once: ").strip() != code:
        raise SystemExit("Measurement cancelled.")


def location():
    if (socket.gethostname() != "forge" or os.environ.get("OS_KNOWLEDGE_ORIGIN", "forge") != "forge"
            or any(os.environ.get(key) for key in ("OS_PRIVATE_HOME", "OS_KNOWLEDGE_HOME", "HOSTING_DATA",
                                                     "OS_PUBLIC_ORIGIN", "OS_KNOWLEDGE_REMOTE"))):
        raise SystemExit("Use the FORGE checkout outside any hosted instance.")
    knowledge = forge.APP / "var/knowledge"
    for path in (forge.HOME, knowledge, knowledge / "editions", knowledge / "repository", SCRATCH):
        if not path.is_dir() or path.resolve() != path:
            raise SystemExit("Expected local FORGE directories.")
    if (knowledge / "current").is_symlink():
        raise SystemExit("Unexpected edition pointer.")
    if not heavy.inside():
        raise SystemExit("Use the project's exclusive heavy work launcher.")


@contextmanager
def quiet_service():
    import knowledge_service
    import v1_titles
    with forge.paused():
        service = knowledge_service.Service(forge.HOME)
        with service.alone("both"):
            if v1_titles.last_sign(forge.HOME).get("stopped") is not True:
                raise SystemExit("Unconfirmed service stop.")
            if service.store(lambda ctx: any(v1_titles.active(ctx, ("running",))), readonly=True):
                raise SystemExit("An acquisition is still running.")
            yield


def capacity():
    if not heavy.inside():
        raise SystemExit("Lost the exclusive launch.")
    reason = host_room.refusal(1)
    if (reason or host_room.waiting() is None or host_room.memory() < HEADROOM_MIB
            or shutil.disk_usage(SCRATCH).free < RESERVE):
        raise SystemExit("Measurement stopped: " + (reason or "insufficient or unknown capacity"))


def supervise(command, env, check_interruption):
    """Own the whole process group, including the disposable HTTP server and Git children."""
    capacity()
    check_interruption()
    process = subprocess.Popen(command, env=env, start_new_session=True, stdin=subprocess.DEVNULL)
    try:
        while True:
            check_interruption()
            try:
                code = process.wait(timeout=.2)
            except subprocess.TimeoutExpired:
                capacity()
            else:
                return code
    finally:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait()


def run(args, command):
    interrupted = False

    def cancel(*_):
        # A signal can arrive while Popen is still acquiring the child PID.
        # Let the supervisor finish taking ownership before unwinding.
        nonlocal interrupted
        interrupted = True

    def check_interruption():
        if interrupted:
            raise SystemExit("Measurement interrupted.")

    location()
    confirm(args.only, args.knowledges)
    os.umask(0o077)
    for signum in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(signum, cancel)
    with quiet_service():
        capacity()
        with tempfile.TemporaryDirectory(prefix="os-operations-", dir=SCRATCH) as tmp:
            env = dict(PATH=os.environ["PATH"], HOME=tmp, TMPDIR=tmp, LANG="C.UTF-8",
                       GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1")
            if supervise(command(tmp, args), env, check_interruption):
                raise SystemExit("Measurement did not finish successfully.")
            count = int((Path(tmp) / "count").read_text())
    check_interruption()
    return count
