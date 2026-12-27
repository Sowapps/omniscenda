"""Start or reuse the private PHP server from an initialized instance on Linux."""

import argparse
import errno
import fcntl
import json
import os
from pathlib import Path
import shutil
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from storage_path import instance_path, storage_path
from v1_core import catalogue_env


_HOST = os.environ.get('OS_PRIVATE_LOOPBACK') or '127.0.0.1'
_PAGES = os.environ.get('OS_PAGE_MODE') or 'pages'


def authority(port):
    return f'[::1]:{port}' if _HOST == '::1' else f'127.0.0.1:{port}'

def configured_port():
    raw = os.environ.get('OS_PRIVATE_PORT') or '18090'
    if not (raw.isascii() and raw.isdecimal() and len(raw) in (4, 5)
            and raw[0] != '0' and 1024 <= int(raw) <= 65535):
        raise ValueError('OS_PRIVATE_PORT must be a decimal port between 1024 and 65535.')
    return int(raw)


_PORT = configured_port()
_MODE = os.environ.get('OS_READER_MODE', 'public')
_SUBMISSIONS = 'open' if os.environ.get('OS_SUBMISSIONS', 'open') == 'open' else 'closed'
_START_TIMEOUT = 3.0
_LOCK_TIMEOUT = 4.0
_POLL_INTERVAL = 0.05

# EOF cancels a launch if the caller exits before recording the PID.
_LAUNCH = """
import os
import sys

if os.read(0, 1) != b"1":
    sys.exit(1)
with open(os.devnull, "rb") as null:
    os.dup2(null.fileno(), 0)
os.execv(sys.argv[1], sys.argv[1:])
"""


def _private_file(path: Path, flags: int) -> int:
    fd = os.open(path, flags | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    info = os.fstat(fd)
    if (stat.S_ISREG(info.st_mode) and info.st_uid == os.geteuid()
            and not info.st_mode & 0o077 and info.st_nlink == 1):
        return fd
    os.close(fd)
    raise RuntimeError(f"Unsafe runtime file: {path.name}")


def _lock(fd: int) -> None:
    deadline = time.monotonic() + _LOCK_TIMEOUT
    while True:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except BlockingIOError:
            if time.monotonic() >= deadline:
                raise RuntimeError("Private server startup is locked.") from None
            time.sleep(_POLL_INTERVAL)


def _read_record(path: Path) -> dict | None:
    try:
        fd = _private_file(path, os.O_RDONLY)
    except FileNotFoundError:
        return None
    with os.fdopen(fd, "rb") as record:
        try:
            data = json.loads(record.read(1024))
        except ValueError:
            raise RuntimeError("Invalid private server PID record.") from None
    if (not isinstance(data, dict) or type(data.get("pid")) is not int
            or data["pid"] <= 0 or data["pid"] > 2**31 - 1
            or type(data.get("start")) is not int or data["start"] < 0
            or not isinstance(data.get("boot"), str)):
        raise RuntimeError("Invalid private server PID record.")
    return data


def _write_record(path: Path, data: dict) -> None:
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     prefix=".runtime-pid-", delete_on_close=False) as record:
        json.dump(data, record)
        record.flush()
        os.fsync(record.fileno())
        os.replace(record.name, path)


def _start_time(pid: int) -> int | None:
    try:
        fields = Path(f"/proc/{pid}/stat").read_bytes().rsplit(b")", 1)[1].split()
    except FileNotFoundError:
        return None
    if fields[0] in (b"Z", b"X"):
        return None
    return int(fields[19])


def _listeners() -> list[tuple[str, str]]:
    listeners = []
    for table in ("tcp", "tcp6"):
        try:
            with Path(f"/proc/net/{table}").open(encoding="ascii") as entries:
                next(entries)
                for entry in entries:
                    fields = entry.split()
                    address, port = fields[1].split(":")
                    if fields[3] == "0A" and int(port, 16) == _PORT:
                        listeners.append((address, fields[9]))
        except FileNotFoundError:
            if table == "tcp":
                raise
    return listeners


def _owns_listener(home: Path, script: Path, php: Path, pid: int,
                   listeners: list[tuple[str, str]]) -> bool:
    if len(listeners) != 1:
        return False
    address, inode = listeners[0]
    loopback = f"{int.from_bytes(socket.inet_aton('127.0.0.1'), sys.byteorder):08X}"
    if _HOST == '::1':
        loopback = '0' * 24 + f"{int.from_bytes(bytes([0, 0, 0, 1]), sys.byteorder):08X}"
    if address != loopback:
        return False
    proc = Path(f"/proc/{pid}")
    try:
        if proc.stat().st_uid != os.geteuid() or not (proc / "exe").samefile(php):
            return False
        command = (proc / "cmdline").read_bytes().rstrip(b"\0").split(b"\0")
        expected = ["-d", "display_errors=0", "-d", "post_max_size=300K",
                    "-S", authority(_PORT), "-t", str(script.parent.parent / "public/workspace"),
                    str(script)]
        if command[1:] != [os.fsencode(arg) for arg in expected]:
            return False
        environ = (proc / "environ").read_bytes().split(b"\0")
        if b"OS_PRIVATE_HOME=" + os.fsencode(home) not in environ:
            return False
        mode = next((entry for entry in environ if entry.startswith(b'OS_READER_MODE=')), b'OS_READER_MODE=public')
        if mode != b'OS_READER_MODE=' + os.fsencode(_MODE):
            raise RuntimeError("Running reader mode differs. Check the existing instance before restarting.")
        submissions = next((item for item in environ if item.startswith(b'OS_SUBMISSIONS=')), b'OS_SUBMISSIONS=open')
        if submissions != b'OS_SUBMISSIONS=' + os.fsencode(_SUBMISSIONS):
            raise RuntimeError("Running submission policy differs. Check the existing instance before restarting.")
        pages = next((entry for entry in environ if entry.startswith(b'OS_PAGE_MODE=')), b'OS_PAGE_MODE=pages')
        if pages != b'OS_PAGE_MODE=' + os.fsencode(_PAGES):
            raise RuntimeError("Page mode mismatch. Check the existing instance before restarting.")
        for descriptor in (proc / "fd").iterdir():
            try:
                if os.readlink(descriptor) == f"socket:[{inode}]":
                    return True
            except FileNotFoundError:
                continue
    except (FileNotFoundError, ProcessLookupError, PermissionError):
        return False
    return False


def _await_ready(home: Path, script: Path, php: Path, record: dict) -> bool:
    """Return false when the tracked process has exited."""
    pid = record["pid"]
    deadline = time.monotonic() + _START_TIMEOUT
    while _start_time(pid) == record["start"]:
        listeners = _listeners()
        if listeners:
            if not _owns_listener(home, script, php, pid, listeners):
                raise RuntimeError("Unknown listener on the private server port.")
            try:
                connection = socket.create_connection((_HOST, _PORT), timeout=0.15)
            except OSError:
                pass
            else:
                connection.close()
                if _start_time(pid) == record["start"] and _listeners() == listeners:
                    return True
        if time.monotonic() >= deadline:
            raise RuntimeError("Private server did not become ready. See runtime.log.")
        time.sleep(_POLL_INTERVAL)
    return False


def _start(home: Path, script: Path, php: Path, state_path: Path, boot: str) -> dict:
    fd = _private_file(home / "runtime.log", os.O_WRONLY | os.O_CREAT | os.O_APPEND)
    with os.fdopen(fd, "ab") as log:
        process = subprocess.Popen(
            [sys.executable, "-I", "-B", "-c", _LAUNCH, str(php), "bin/private.php", "serve"],
            cwd=script.parent.parent,
            env=catalogue_env(home) | {"PATH": os.defpath, "OS_PRIVATE_PORT": str(_PORT), "OS_READER_MODE": _MODE,
                 "OS_PRIVATE_LOOPBACK": _HOST, "OS_PAGE_MODE": _PAGES, "OS_SUBMISSIONS": _SUBMISSIONS},
            stdin=subprocess.PIPE, stdout=log, stderr=log, start_new_session=True, umask=0o077,
        )
    with process.stdin as gate:
        threading.Thread(target=process.wait, daemon=True).start()
        start = _start_time(process.pid)
        if start is None:
            raise RuntimeError("Private server launcher exited. See runtime.log.")
        record = {"boot": boot, "pid": process.pid, "start": start}
        _write_record(state_path, record)
        gate.write(b"1")
    return record


def ensure_server(home: Path) -> dict:
    """Return the startup status and PID, or raise if ownership cannot be established.

    The instance must already be initialized. A manually started server without
    a matching runtime record is refused. The lock and log live in the instance.
    """
    home = instance_path(home)
    if _HOST not in ('127.0.0.1', '::1') or _PAGES not in ('pages', 'legacy'):
        raise RuntimeError('Invalid private loopback or page mode.')
    if _MODE not in ('public', 'restricted'):
        raise RuntimeError('Use public or restricted for OS_READER_MODE.')
    info = home.stat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise RuntimeError("The private instance must be owned by the caller and private.")
    for name in ("data", "keys"):
        if not storage_path(home / name).is_dir():
            raise RuntimeError("The private instance must be initialized before startup.")
    script = Path(__file__).resolve().with_name("private.php")
    if not script.is_file():
        raise RuntimeError("The private PHP entry point is unavailable.")
    executable = shutil.which("php")
    if executable is None:
        raise RuntimeError("PHP is unavailable.")
    php = Path(executable).resolve(strict=True)
    boot = Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip()
    state_path = home / "runtime.pid.json"

    with os.fdopen(_private_file(home / "runtime.lock", os.O_RDWR | os.O_CREAT), "rb") as lock:
        _lock(lock.fileno())
        record = _read_record(state_path)
        if record and record["boot"] == boot and _await_ready(home, script, php, record):
            return {"status": "reused", "pid": record["pid"]}
        if _listeners():
            raise RuntimeError("Unknown listener on the private server port.")
        record = _start(home, script, php, state_path, boot)
        if not _await_ready(home, script, php, record):
            raise RuntimeError("Private server exited during startup. See runtime.log.")
        return {"status": "started", "pid": record["pid"]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("home", type=Path, help="initialized private instance directory")
    args = parser.parse_args()
    try:
        result = ensure_server(args.home)
    except (OSError, RuntimeError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
