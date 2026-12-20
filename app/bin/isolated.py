"""Operator-side launcher for a single delegated role, never the founder.

Only mount the chosen credential. Run from a trusted supervisor session.
The role may access the loopback API. Network isolation is not provided.
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("role", choices=("author", "reviewer", "validator"))
    parser.add_argument("command", nargs=argparse.REMAINDER,
                        help="Interpreter and isolated client command, e.g. php /acquire.php /role.key")
    args = parser.parse_args()
    if not args.command:
        parser.error("Supply the client command.")
    platform = Path(__file__).resolve().parents[1]
    home = Path(os.environ.get("OS_PRIVATE_HOME", platform.parent / "local/private-v1"))
    credential = home / "keys" / (args.role + ".key")
    if not credential.is_file() or credential.is_symlink() or credential.stat().st_mode & 0o077:
        parser.error("Expected a private role key.")
    # No host home, environment, inherited descriptors, PID namespace or filesystem.
    cmd = ["bwrap", "--unshare-all", "--share-net", "--die-with-parent", "--new-session",
           "--clearenv", "--setenv", "PATH", "/usr/bin:/bin", "--setenv", "LANG", "C.UTF-8",
           "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin",
           "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib64", "/lib64",
           "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
           "--ro-bind", "/etc/php", "/etc/php",
           "--symlink", str(Path("/usr/bin/php").resolve()), "/etc/alternatives/php",
           "--ro-bind", str(platform / "bin/acquire.php"), "/acquire.php",
           "--ro-bind", str(credential), "/role.key", "--chdir", "/tmp", "--", *args.command]
    return subprocess.run(cmd, close_fds=True).returncode


if __name__ == "__main__":
    sys.exit(main())
