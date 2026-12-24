"""Path boundary for application storage and explicitly supplied private files."""

import os
from pathlib import Path
import stat


APP = Path(__file__).resolve().parents[1]
OPERATOR_LOCAL = APP.parent / "local"


def storage_path(value, *, relative=False):
    """Validate before resolving or opening anything under the supplied path."""
    path = Path(value) if value else None
    if path is not None and relative:
        path = Path.cwd() / path
    if path is None or path.anchor != "/" or ".." in path.parts or "\0" in str(path):
        raise ValueError("Use an absolute storage path without parent traversal.")
    if path.is_relative_to(OPERATOR_LOCAL):
        raise ValueError("The operator workspace is reserved. Use separate application storage.")

    current = Path(path.anchor)
    for component in path.parts[1:]:
        current /= component
        try:
            info = current.lstat()
        except FileNotFoundError:
            break
        if stat.S_ISLNK(info.st_mode):
            raise ValueError("Use a storage path without symbolic links.")
    return path


def instance_path(value, *, new=False):
    if not value:
        raise ValueError("Set OS_PRIVATE_HOME or provide an explicit instance path.")
    home = storage_path(value)
    if (OPERATOR_LOCAL.is_relative_to(home)
            or any(home.is_relative_to(APP / name) for name in ("public", "web", "var/cache"))):
        raise ValueError("Choose a private instance outside reserved directories.")
    if not new and not home.is_dir():
        raise ValueError("The private instance directory must already exist.")
    return home


def sqlite_path(path):
    """SQLite can open sidecar files itself. Check their paths before opening the database."""
    for suffix in ("", "-journal", "-wal", "-shm"):
        storage_path(path.with_name(path.name + suffix))
    return path
