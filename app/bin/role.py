"""Run receive and reply in a private Linux mailbox with Bubblewrap.

The trusted caller selects the mailbox by setting the working directory and
provides a trusted installation of this script, exchange.py, storage_path.py, Bubblewrap and
system Python. Run the parent with a trusted Python startup environment
(python3 -I -S -B also disables user startup customization).

Only the exchange child is confined. The parent starts with the caller's
filesystem, environment and privileges and relays stdout and stderr. This
does not confine the caller, a role agent running alongside it, or other
processes under the same host account. Give roles a separately confined
session. Keep the mailbox dedicated to the role and free of keys and other
roles' data. The operating system owner controls its contents and mounts.
"""

import argparse
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import time


MAILBOX = Path("/mailbox")
CLIENT = Path("/client")
DIRECTORY = os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW
ANSWER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\.json")
LOAD_CLIENT = (
    "import os; "
    "os.closerange(3, os.sysconf('SC_OPEN_MAX')); "
    "import runpy; "
    "runpy.run_path('/client/role.py')['run_exchange']()"
)


def private_directory(fd):
    info = os.fstat(fd)
    if info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise ValueError("Expected an owner-only mailbox directory.")


def read_document(path, limit=None):
    """Read only regular, single-link documents reached through the mailbox."""
    import json
    import exchange

    if limit is None:
        limit = exchange.MAX_DOCUMENT
    relative = path.relative_to(MAILBOX) if path.is_absolute() else path
    parts = relative.parts
    if len(parts) == 1 and ANSWER.fullmatch(parts[0]):
        folder = MAILBOX
    elif len(parts) == 2 and parts[0] in ("inbox", "outbox") and ANSWER.fullmatch(parts[1]):
        folder = MAILBOX / parts[0]
    else:
        raise ValueError("Expected a mailbox JSON file.")

    folder_fd = os.open(folder, DIRECTORY)
    try:
        private_directory(folder_fd)
        document_fd = os.open(parts[-1], os.O_PATH | os.O_NOFOLLOW, dir_fd=folder_fd)
    finally:
        os.close(folder_fd)
    try:
        info = os.fstat(document_fd)
        if len(parts) == 2 and stat.S_ISREG(info.st_mode) and info.st_nlink == 2:
            # exchange.publish links its temporary file before unlinking it.
            deadline = time.monotonic() + 0.1
            while info.st_nlink == 2 and time.monotonic() < deadline:
                time.sleep(0.01)
                info = os.fstat(document_fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > limit:
            raise ValueError("Expected a bounded, single-link regular file.")
        # Reopen the checked inode through the sandbox's private procfs.
        with open(f"/proc/self/fd/{document_fd}", "rb") as handle:
            data = handle.read(limit + 1)
        if len(data) > limit or os.fstat(document_fd).st_nlink != 1:
            raise ValueError("Document changed or exceeded its size limit.")
    finally:
        os.close(document_fd)
    return json.loads(data.decode(), object_pairs_hook=exchange.unique)


def run_exchange():
    with open("/proc/self/mountinfo", "rb") as mounts:
        if any(line.split()[4].startswith(b"/mailbox/") for line in mounts):
            print("The role mailbox must have no nested mounts.", file=sys.stderr)
            raise SystemExit(1)

    sys.path.insert(0, str(CLIENT))
    import exchange

    # Keep exchange's CLI, polling, retirement and atomic publication logic.
    exchange.read = read_document
    try:
        exchange.main()
    except (OSError, ValueError, KeyError, TypeError, RecursionError) as error:
        print(f"Mailbox exchange refused ({type(error).__name__}).", file=sys.stderr)
        raise SystemExit(1) from None


def sandbox_command(mailbox_fd, operation):
    # Match the system Python and library layout on supported Linux hosts.
    loaders = {
        "x86_64": ("x86_64-linux-gnu", "/lib64/ld-linux-x86-64.so.2"),
        "aarch64": ("aarch64-linux-gnu", "/lib/ld-linux-aarch64.so.1"),
    }
    if os.uname().machine not in loaders:
        raise ValueError("Unsupported system Python runtime layout.")
    architecture, loader = loaders[os.uname().machine]
    version = f"{sys.version_info.major}.{sys.version_info.minor}"
    interpreter = f"/usr/bin/python{version}"
    standard_library = f"/usr/lib/python{version}"
    libraries = f"/lib/{architecture}"
    installation = Path(__file__).resolve().parent
    return [
        "/usr/bin/bwrap", "--unshare-all", "--unshare-user", "--disable-userns",
        "--cap-drop", "ALL", "--clearenv", "--new-session", "--die-with-parent",
        "--bind-fd", str(mailbox_fd), str(MAILBOX),
        "--ro-bind", interpreter, interpreter,
        "--ro-bind", standard_library, standard_library,
        "--ro-bind", libraries, libraries,
        "--ro-bind", loader, loader,
        "--ro-bind", str(installation / "role.py"), str(CLIENT / "role.py"),
        "--ro-bind", str(installation / "exchange.py"), str(CLIENT / "exchange.py"),
        "--ro-bind", str(installation / "storage_path.py"), str(CLIENT / "storage_path.py"),
        "--proc", "/proc", "--remount-ro", "/", "--chdir", str(MAILBOX),
        "--", interpreter, "-I", "-S", "-B", "-c", LOAD_CLIENT, *operation,
    ]


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from storage_path import storage_path

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    receive = commands.add_parser("receive")
    receive.add_argument("--wait", type=int, default=60)
    reply = commands.add_parser("reply")
    reply.add_argument("answer")
    args = parser.parse_args()
    if args.command == "receive":
        if not 0 <= args.wait <= 600:
            receive.error("Wait must be between 0 and 600 seconds.")
        operation = ["receive", "--wait", str(args.wait)]
    else:
        if not ANSWER.fullmatch(args.answer):
            reply.error("Expected a JSON basename in the mailbox root.")
        operation = ["reply", args.answer]

    try:
        mailbox = storage_path(Path.cwd())
        mailbox_fd = os.open(mailbox, DIRECTORY)
        try:
            private_directory(mailbox_fd)
            result = subprocess.run(
                sandbox_command(mailbox_fd, operation), env={}, pass_fds=(mailbox_fd,),
                stdin=subprocess.DEVNULL, capture_output=True, check=False,
            )
        finally:
            os.close(mailbox_fd)
    except (OSError, ValueError) as error:
        print(f"Cannot start isolated role exchange: {error}", file=sys.stderr)
        return 1
    sys.stdout.buffer.write(result.stdout)
    sys.stderr.buffer.write(result.stderr)
    return result.returncode if result.returncode >= 0 else 128 - result.returncode


if __name__ == "__main__":
    sys.exit(main())
