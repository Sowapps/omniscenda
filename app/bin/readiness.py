"""Private V1 readiness on Linux and WSL. Every inspection is read-only."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import socket
import stat
import subprocess
import sys
import time
from zipfile import BadZipFile, ZIP_STORED, ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from storage_path import instance_path, storage_path

MIB = 1024 ** 2
DOCUMENT_LIMIT = 16 * MIB
PLATFORM = Path(__file__).resolve().parents[1]
ROLES = ("author", "reviewer", "validator")
PHP_EXTENSIONS = ("ctype", "filter", "iconv", "intl", "json", "mbstring", "pcntl", "posix", "sodium")
LIMITS = (
    "Point-in-time inventory under the caller's OS account. No launch, requests, "
    "process discovery, credential reads, hook execution, provider calls or quota checks.",
    "Free Linux memory and filesystem headroom are observations, not a workload test. "
    "WSL Windows-side capacity, container memory limits and filesystem durability are unchecked.",
    "Store schema and backup checks are bounded to 16 MiB. No migration, restore, "
    "semantic state validation or reconciliation of later restrictions is performed.",
    "Listener ownership is local procfs evidence. HTTP, grants, worker throughput, "
    "release qualification and unattended service remain unverified.",
)


def check(name, status, message, **observed):
    return {"check": name, "status": status, "message": message, **observed}


def bounded_file(stream, limit):
    value = stream.read(limit + 1)
    if len(value) > limit:
        raise ValueError("read limit exceeded")
    return value


def regular_file(path, private=False):
    """Refuse symlinks, special files and, for private inputs, shared files."""
    path = storage_path(path)
    stream = os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb")
    info = os.fstat(stream.fileno())
    if not stat.S_ISREG(info.st_mode) or (
        private and (info.st_uid != os.geteuid() or info.st_mode & 0o077 or info.st_nlink != 1)
    ):
        stream.close()
        raise ValueError("unsafe file")
    return stream


def read_json(path, limit, private=False):
    with regular_file(path, private) as stream:
        return json.loads(bounded_file(stream, limit)), os.fstat(stream.fileno())


def command(argv, cwd):
    # Keep external diagnostics private and accept only small probe responses.
    env = {"PATH": os.defpath}
    result = subprocess.run(argv, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, env=env, timeout=3, check=False)
    if len(result.stdout) > 16 * 1024:
        raise ValueError("external probe output too large")
    return result.returncode, result.stdout


def runtime_checks(platform):
    python_ok = sys.platform == "linux" and sys.maxsize > 2**32 and sys.version_info >= (3, 12)
    yield check("python", "ok" if python_ok else "blocked", "Requires 64-bit Linux and Python 3.12+.",
                version=list(sys.version_info[:3]))
    php = shutil.which("php")
    try:
        if php is None:
            raise OSError
        status, output = command([php, "-d", "display_errors=0", "bin/private.php", "runtime"], platform)
        if status:
            raise ValueError
        version, width, modules, pcntl, posix, export = json.loads(output)
        missing = sorted(set(PHP_EXTENSIONS) - {module.lower() for module in modules})
        usable = type(version) is int and version >= 80401 and width == 8 and pcntl is True and posix is True
        yield check("php", "ok" if usable and not missing else "blocked",
                    "Requires 64-bit PHP CLI 8.4.1+ from the pinned Composer lock and private CLI functions.",
                    version_id=version if type(version) is int else None, missing_extensions=missing)
        yield check("optional_export", "info" if export is True else "warning",
                    "Linux export depends on FFI and proc_open. Only their presence was checked.")
    except (OSError, ValueError, TypeError, AttributeError, RecursionError, subprocess.SubprocessError):
        yield check("php", "blocked", "PHP executable absent or CLI capability probe failed.")

    try:
        lock, _ = read_json(platform / "composer.lock", MIB)
        installed, _ = read_json(platform / "vendor/composer/installed.json", MIB)
        versions = {row["name"]: row["version"] for row in installed["packages"]}
        expected = lock["packages"]
        if not isinstance(expected, list) or not expected:
            raise ValueError
        mismatches = sum(versions.get(row["name"]) != row["version"] for row in expected)
        autoload = (platform / "vendor/autoload.php").is_file()
        yield check("dependencies", "ok" if autoload and not mismatches else "blocked",
                    "Composer runtime package metadata compared with the lock; vendor code was not loaded.",
                    autoload_present=autoload, locked_packages=len(expected), version_mismatches=mismatches)
    except (OSError, KeyError, TypeError, ValueError, RecursionError):
        yield check("dependencies", "blocked", "Locked or installed Composer metadata is unavailable or invalid.")


def private_directory(path):
    path = storage_path(path)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise ValueError("unsafe private directory")


def capacity(home, args):
    try:
        release = Path("/proc/sys/kernel/osrelease").read_text(encoding="ascii").lower()
        system = "wsl" if "microsoft" in release or "wsl" in release else "linux"
        meminfo = Path("/proc/meminfo").read_text(encoding="ascii").splitlines()
        memory = int(next(row.split()[1] for row in meminfo if row.startswith("MemAvailable:"))) // 1024
        cpus = len(os.sched_getaffinity(0))
        load = os.getloadavg()[0]
        yield check("host_capacity", "warning" if memory < args.min_memory_mib or load >= cpus else "ok",
                    "Compares Linux MemAvailable with the requested floor and 1-minute load with CPU affinity.",
                    system=system, memory_available_mib=memory, memory_floor_mib=args.min_memory_mib,
                    load_1m=load, cpu_affinity_count=cpus)
    except (OSError, ValueError, AttributeError, StopIteration, IndexError):
        yield check("host_capacity", "warning", "Linux resource counters are unavailable.")

    try:
        data = storage_path(home / "data")
        target = next(path for path in (data, home, home.parent) if path.is_dir())
        fs = os.statvfs(target)
        free = fs.f_bavail * fs.f_frsize // MIB
        inodes = fs.f_favail if fs.f_files else None
        writable = os.access(target, os.W_OK | os.X_OK) and not (fs.f_flag & os.ST_RDONLY)
        status = "blocked" if not writable or free < args.min_disk_mib or inodes == 0 else "ok"
        yield check("disk_capacity", status,
                    "Available storage and access flags for data, the instance, or its parent.",
                    location="data" if target == data else "home" if target == home else "parent",
                    free_mib=free, floor_mib=args.min_disk_mib, free_inodes=inodes, writable=writable)
    except (OSError, AttributeError, StopIteration):
        yield check("disk_capacity", "blocked", "Filesystem capacity could not be established.")


def store_schema(raw):
    record = json.loads(raw)
    if not isinstance(record, dict) or type(record.get("version")) is not int:
        raise ValueError("invalid state header")
    if record["version"] != 1:
        return False
    payload = record.get("payload")
    if set(record) != {"version", "payload", "sha256"} or not isinstance(payload, str):
        raise ValueError("invalid state envelope")
    digest = hashlib.sha256(("1\n" + payload).encode()).hexdigest()
    if digest != record["sha256"] or not isinstance(json.loads(payload), (dict, list)):
        raise ValueError("invalid state integrity")
    return True


def storage(home, platform):
    try:
        private_directory(home)
        private_directory(home / "data")
        private_directory(home / "keys")
    except FileNotFoundError:
        yield check("storage", "blocked", "Instance, data or keys directory is missing.")
        return False
    except (OSError, ValueError):
        yield check("storage", "blocked", "Instance directories must be private, owned and accessible.")
        return False

    staged = os.path.lexists(home / "data/.state.json.pending")
    yield check("storage", "warning" if staged else "ok",
                "Private directories verified; a staging file may reflect an active or interrupted write.",
                pending_state_write=staged)
    tool = (platform.parent / "tools/dev/checks/page-migrate.py").is_file()
    try:
        with regular_file(home / "data/state.json", private=True) as stream:
            supported = store_schema(bounded_file(stream, DOCUMENT_LIMIT))
        yield check("migration", "ok" if supported else "blocked",
                    "Store envelope matches schema 1." if supported else "Store schema needs separate review.",
                    page_parity_tool_present=tool)
    except FileNotFoundError:
        yield check("migration", "warning", "No stored state yet. Schema and migration history are unobserved.",
                    page_parity_tool_present=tool)
    except (OSError, ValueError, RecursionError):
        yield check("migration", "blocked", "Stored state is unsafe, unreadable, invalid or above the read limit.",
                    page_parity_tool_present=tool)
    return True


def backup(path, max_age_hours):
    if path is None:
        return check("backup", "warning", "Backup availability is unobserved. Supply one explicit recovery archive.")
    try:
        with regular_file(path, private=True) as stream:
            info = os.fstat(stream.fileno())
            if info.st_size > DOCUMENT_LIMIT:
                raise ValueError
            with ZipFile(stream) as archive:
                members = archive.infolist()
                if (sorted(member.filename for member in members) != ["manifest.json", "snapshot.json"]
                        or any(member.compress_type != ZIP_STORED for member in members)
                        or archive.getinfo("manifest.json").file_size > 4096
                        or archive.getinfo("snapshot.json").file_size > DOCUMENT_LIMIT):
                    raise ValueError
                with archive.open("manifest.json") as receipt, archive.open("snapshot.json") as snapshot:
                    manifest = json.loads(bounded_file(receipt, 4096))
                    raw = bounded_file(snapshot, DOCUMENT_LIMIT)
                expected = {"format": "os-private-recovery/1", "member": "snapshot.json",
                            "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
                if manifest != expected or not store_schema(raw):
                    raise ValueError
        age = (time.time() - info.st_mtime) / 3600
        return check("backup", "ok" if 0 <= age <= max_age_hours else "warning",
                     "Archive manifest, snapshot digest and schema verified; age is the file mtime.",
                     age_hours=round(age, 2), age_ceiling_hours=max_age_hours)
    except (OSError, BadZipFile, RuntimeError, NotImplementedError, ValueError, RecursionError, EOFError):
        return check("backup", "blocked",
                     "Supplied archive is missing, unsafe, invalid, incompatible or above the read limit.")


def pid_start(proc):
    fields = (proc / "stat").read_bytes().rsplit(b")", 1)[1].split()
    if fields[0] in (b"Z", b"X"):
        raise ValueError("process exited")
    return int(fields[19])


def owns_loopback(proc, address, port):
    # Inspect the recorded process only and filter the kernel tables to one port.
    # An unexpected additional listener makes this inventory inconclusive.
    family = socket.AF_INET6 if address == "::1" else socket.AF_INET
    packed = socket.inet_pton(family, address)
    encoded = "".join(f"{int.from_bytes(packed[i:i + 4], sys.byteorder):08X}"
                      for i in range(0, len(packed), 4))
    listeners = []
    for table in ("tcp", "tcp6"):
        try:
            with (proc / "net" / table).open(encoding="ascii") as entries:
                next(entries)
                for entry in entries:
                    fields = entry.split()
                    local, observed_port = fields[1].split(":")
                    if observed_port == f"{port:04X}" and fields[3] == "0A":
                        listeners.append((table, local, fields[9]))
        except FileNotFoundError:
            if table == "tcp":
                raise
    if len(listeners) != 1:
        return False
    table, local, inode = listeners[0]
    if table != ("tcp6" if family == socket.AF_INET6 else "tcp") or local != encoded:
        return False
    for descriptor in (proc / "fd").iterdir():
        try:
            if os.readlink(descriptor) == f"socket:[{inode}]":
                return True
        except FileNotFoundError:
            continue
    return False


def proc_bytes(proc, name, limit):
    with (proc / name).open("rb") as stream:
        return bounded_file(stream, limit).split(b"\0")


def service(home, platform, address, port):
    try:
        record, _ = read_json(home / "runtime.pid.json", 1024, private=True)
    except FileNotFoundError:
        return check("service", "warning", "No managed runtime record. Service availability is unobserved.")
    except (OSError, ValueError, RecursionError):
        return check("service", "blocked", "The managed runtime record is unsafe or unreadable.")

    try:
        pid = record["pid"]
        if type(pid) is not int or not 1 <= pid <= 2**31 - 1 or type(record["start"]) is not int:
            raise ValueError
        proc = Path("/proc") / str(pid)
        boot = Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip()
        if record["boot"] != boot or proc.stat().st_uid != os.geteuid() or record["start"] != pid_start(proc):
            raise ValueError
        authority = f"[::1]:{port}" if address == "::1" else f"127.0.0.1:{port}"
        args = proc_bytes(proc, "cmdline", 8192)
        expected = ["-S", authority, "-t", str(platform / "public/workspace"),
                    str(platform / "bin/private.php")]
        if not args or args[-1] != b"" or args[-6:-1] != [os.fsencode(item) for item in expected]:
            raise ValueError
        php = shutil.which("php")
        if not php or not (proc / "exe").samefile(php):
            raise ValueError
        env = proc_bytes(proc, "environ", 128 * 1024)
        legacy = b"OS_PAGE_MODE=legacy" in env
        pages = [item for item in env if item.startswith(b"OS_PAGE_MODE=")]
        if (b"OS_PRIVATE_HOME=" + os.fsencode(home) not in env
                or pages not in ([], [b"OS_PAGE_MODE="], [b"OS_PAGE_MODE=legacy"], [b"OS_PAGE_MODE=pages"])):
            raise ValueError
        if not owns_loopback(proc, address, port) or pid_start(proc) != record["start"]:
            raise ValueError
        return check("service", "ok", "Managed PHP process owns the configured loopback listener.",
                     port=port, page_mode="legacy" if legacy else "pages")
    except (OSError, ValueError, AttributeError, KeyError, IndexError, TypeError, StopIteration):
        return check("service", "blocked", "Could not attribute the listener to the recorded private instance.",
                     port=port)


def worker(home, max_age):
    try:
        private_directory(home / "dispatch")
        record, info = read_json(home / "dispatch/readiness.json", 4096, private=True)
        if not isinstance(record, dict) or any(type(record.get(key)) is not bool for key in ("dispatcher", *ROLES)):
            raise ValueError
        age = time.time() - info.st_mtime
        active = record["dispatcher"] and 0 <= age <= max_age
        return check("worker", "ok" if active and all(record[role] for role in ROLES) else "warning",
                     "Dispatch readiness file and role heartbeat flags; no job or role was contacted.",
                     receipt_age_seconds=round(age, 1), receipt_age_ceiling_seconds=max_age,
                     dispatch_recent=active, recent_roles=sum(active and record[role] for role in ROLES))
    except FileNotFoundError:
        try:
            standalone = storage_path(home / "research/lock").is_file()
        except (OSError, ValueError):
            standalone = False
        return check("worker", "warning" if standalone else "info",
                     "No dispatch receipt. A standalone worker lock file alone cannot establish activity.",
                     standalone_lock_file_present=standalone)
    except (OSError, ValueError, RecursionError):
        return check("worker", "warning", "Dispatch readiness receipt is unsafe, unreadable or invalid.")


def standalone_worker(home, platform, pid):
    proc = Path("/proc") / str(pid)
    try:
        start = pid_start(proc)
        if proc.stat().st_uid != os.geteuid():
            raise ValueError
        args = proc_bytes(proc, "cmdline", 8192)[:-1]
        script = platform / "bin/worker.py"
        spellings = (os.fsencode(script), b"bin/worker.py", b"./bin/worker.py")
        index = next(i for i, value in enumerate(args) if value in spellings)
        if (index == 0 or args[index + 1] != b"run"
                or (args[index] != spellings[0] and not (proc / "cwd").samefile(platform))):
            raise ValueError
        flags = args[index + 2:]
        homes = [flag.split(b"=", 1)[1] for flag in flags if flag.startswith(b"--home=")]
        homes.extend(flags[i + 1] for i, flag in enumerate(flags) if flag == b"--home")
        if not homes:
            homes = [entry.split(b"=", 1)[1] for entry in proc_bytes(proc, "environ", 128 * 1024)
                     if entry.startswith(b"OS_PRIVATE_HOME=")]
        if homes != [os.fsencode(home)] or pid_start(proc) != start:
            raise ValueError
        draining = os.path.lexists(home / "research/drain")
        return check("standalone_worker", "warning" if draining else "ok",
                     "Explicit worker process matches this instance; no worker operation was invoked.",
                     drain_marker_present=draining)
    except (OSError, ValueError, IndexError, StopIteration):
        return check("standalone_worker", "warning", "The supplied PID does not establish worker activity.")


def integer(text):
    if not re.fullmatch(r"[0-9]{1,9}", text):
        raise argparse.ArgumentTypeError("expected an unsigned decimal integer of at most nine digits")
    return int(text)


def inventory(home, platform, args):
    yield from runtime_checks(platform)
    yield from capacity(home, args)
    if (yield from storage(home, platform)):
        yield service(home, platform, args.loopback, args.port)
        yield worker(home, args.worker_max_age_seconds)
        if args.worker_pid is not None:
            yield standalone_worker(home, platform, args.worker_pid)
    yield backup(args.backup, args.backup_max_age_hours)


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="Exit codes: 0 ready, 1 attention, 2 blocked or invalid invocation. " + " ".join(LIMITS),
    )
    parser.add_argument("--home", type=Path, default=os.environ.get("OS_PRIVATE_HOME"),
                        help="absolute canonical instance path, or OS_PRIVATE_HOME")
    parser.add_argument("--platform", type=Path, default=PLATFORM,
                        help="platform root, defaults to the parent of bin/")
    parser.add_argument("--loopback", choices=("127.0.0.1", "::1"),
                        default=os.environ.get("OS_PRIVATE_LOOPBACK") or "127.0.0.1")
    parser.add_argument("--port", type=integer, default=os.environ.get("OS_PRIVATE_PORT") or "18090")
    parser.add_argument("--backup", type=Path, help="explicit private recovery ZIP to verify")
    parser.add_argument("--backup-max-age-hours", type=integer, default=24,
                        help="mtime alert threshold for the supplied archive (default 24)")
    parser.add_argument("--worker-max-age-seconds", type=integer, default=10,
                        help="dispatch receipt age threshold (default 10)")
    parser.add_argument("--worker-pid", type=integer, help="inspect one operator-supplied standalone worker PID")
    parser.add_argument("--min-memory-mib", type=integer, default=2048,
                        help="MemAvailable alert floor (default 2048)")
    parser.add_argument("--min-disk-mib", type=integer, default=1024,
                        help="available storage floor (default 1024)")
    parser.add_argument("--json", action="store_true", help="emit structured JSON")
    args = parser.parse_args()
    if args.home is None:
        parser.error("set --home or OS_PRIVATE_HOME")
    if args.loopback not in ("127.0.0.1", "::1") or not 1024 <= args.port <= 65535:
        parser.error("use IPv4 or IPv6 loopback and a port from 1024 to 65535")
    if args.worker_pid == 0:
        parser.error("use a positive worker PID")
    try:
        platform = storage_path(args.platform, relative=True)
        home = instance_path(args.home, new=True)
        if home.is_relative_to(platform / "public"):
            parser.error("use an instance path outside the platform public tree")
        if args.backup:
            args.backup = storage_path(args.backup, relative=True)
    except (OSError, ValueError) as error:
        parser.error(str(error))

    checks = list(inventory(home, platform, args))
    statuses = {row["status"] for row in checks}
    code = 2 if "blocked" in statuses else 1 if "warning" in statuses else 0
    summary = ("ready", "attention", "blocked")[code]
    observed_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if args.json:
        print(json.dumps({"format": "os-private-readiness/1", "observed_at": observed_at,
                          "result": summary, "checks": checks, "limits": LIMITS}, indent=2))
    else:
        print(f"Private V1 readiness: {summary} ({observed_at})")
        for row in checks:
            print(f"  {row['status'].upper():7} {row['check']}: {row['message']}")
            details = {key: value for key, value in row.items() if key not in {"check", "status", "message"}}
            if details:
                print("          " + json.dumps(details, sort_keys=True))
        print("Limits:")
        for limit in LIMITS:
            print(f"  {limit}")
    return code


if __name__ == "__main__":
    sys.exit(main())
