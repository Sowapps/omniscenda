#!/usr/bin/env python3
"""Back up and recover a private V1 instance locally."""

import argparse
import ctypes
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path
from zipfile import ZIP_STORED, BadZipFile, ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from storage_path import instance_path, storage_path


PRIVATE_CLI = Path(__file__).resolve().with_name("private.php")
FORMAT = "os-private-recovery/1"
MANIFEST = "manifest.json"
SNAPSHOT = "snapshot.json"


class RecoveryError(Exception):
    pass


def new_path(path):
    if path.exists() or path.is_symlink():
        raise RecoveryError("Destination already exists. Choose a new path.")


def sync_directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def publish_instance(stage, home):
    stage = instance_path(stage)
    home = instance_path(home, new=True)
    # A plain rename can overwrite an empty directory created by another restore.
    at_fdcwd = -100
    rename_noreplace = 1
    try:
        rename = ctypes.CDLL(None, use_errno=True).renameat2
    except AttributeError as exc:
        raise RecoveryError("Restore requires Linux renameat2 with no-replace support.") from exc
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    if rename(at_fdcwd, os.fsencode(stage), at_fdcwd, os.fsencode(home), rename_noreplace) != 0:
        errno = ctypes.get_errno()
        raise OSError(errno, os.strerror(errno))


def php(home, *args, body=None):
    result = subprocess.run(
        ["php", str(PRIVATE_CLI), *map(str, args)],
        input=json.dumps(body) if body is not None else "",
        text=True,
        capture_output=True,
        env=dict(os.environ, OS_PRIVATE_HOME=str(home)),
    )
    if result.returncode:
        raise RecoveryError(f"Private PHP command failed ({args[0]}). Check the runtime and instance.")
    return result.stdout


def sha256(stream):
    return hashlib.file_digest(stream, "sha256").hexdigest()


def read_archive(path, target):
    # Hold a single file descriptor through verification and staging.
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise RecoveryError("Archive must be a regular file.")
        with ZipFile(stream) as archive:
            members = archive.infolist()
            if sorted(member.filename for member in members) != [MANIFEST, SNAPSHOT] or any(
                member.compress_type != ZIP_STORED for member in members
            ):
                raise RecoveryError("Unexpected archive members or compression.")
            if archive.getinfo(MANIFEST).file_size > 4096:
                raise RecoveryError("Invalid archive manifest.")
            manifest = json.loads(archive.read(MANIFEST))
            with target.open("x+b") as output, archive.open(SNAPSHOT) as snapshot:
                shutil.copyfileobj(snapshot, output)
                size = output.tell()
                output.seek(0)
                if manifest != snapshot_manifest(size, sha256(output)):
                    raise RecoveryError("Archive manifest verification failed.")


def snapshot_manifest(size, digest):
    return {"format": FORMAT, "member": SNAPSHOT, "bytes": size, "sha256": digest}


def backup(home, archive):
    home = instance_path(home)
    archive = storage_path(archive, relative=True)
    new_path(archive)
    if archive.is_relative_to(home):
        raise RecoveryError("Use a private source directory and place the archive outside it.")
    sync_directory(archive.parent)
    with tempfile.TemporaryDirectory(prefix=".os-backup-", dir=archive.parent) as work:
        work = Path(work)
        snapshot = work / SNAPSHOT
        php(home, "backup", snapshot)
        with snapshot.open("rb") as stream:
            manifest = snapshot_manifest(snapshot.stat().st_size, sha256(stream))
        pending = work / "archive.zip"
        with pending.open("xb") as stream:
            with ZipFile(stream, "w") as package:
                package.writestr(MANIFEST, json.dumps(manifest) + "\n")
                package.write(snapshot, SNAPSHOT)
            stream.flush()
            os.fsync(stream.fileno())
        read_archive(pending, work / "verified.json")
        os.link(pending, archive)
        confirm_publication(archive.parent)


def pause_open_missions(home):
    key = home / "keys" / "founder.key"
    view = json.loads(php(home, "call", "list", key, body={}))
    version = view["version"]
    paused = 0
    for mission in view["missions"]:
        if mission["status"] != "open":
            continue
        response = json.loads(php(home, "call", "pause", key, body={
            "id": mission["id"],
            "version": version,
            "requestId": str(uuid.uuid4()),
            "reason": "Recovery: review the restored state before resuming this acquisition.",
        }))
        version = response["version"]
        paused += 1
    return paused


def confirm_publication(parent):
    try:
        sync_directory(parent)
    except OSError as exc:
        raise RecoveryError("Destination published but durability is uncertain. Check it before retrying.") from exc


def restore(home, archive):
    home = instance_path(home, new=True)
    archive = storage_path(archive, relative=True)
    new_path(home)
    sync_directory(home.parent)
    with tempfile.TemporaryDirectory(prefix=".os-restore-", dir=home.parent) as work:
        work = Path(work)
        snapshot = work / SNAPSHOT
        read_archive(archive, snapshot)
        instance = work / "instance"
        php(instance, "init")
        php(instance, "restore", snapshot)
        paused = pause_open_missions(instance)
        sync_directory(instance / "keys")
        sync_directory(instance)
        publish_instance(instance, home)
        confirm_publication(home.parent)
    return paused


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["backup", "restore"])
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        if args.command == "backup":
            backup(os.environ.get("OS_PRIVATE_HOME"), args.archive)
            print("Backup verified and written.")
        else:
            paused = restore(os.environ.get("OS_PRIVATE_HOME"), args.archive)
            print(f"Private instance restored with fresh founder access. Acquisitions paused: {paused}.")
    except (RecoveryError, OSError, BadZipFile, ValueError) as exc:
        message = exc.strerror if isinstance(exc, OSError) else str(exc)
        print(f"Recovery failed: {message}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
