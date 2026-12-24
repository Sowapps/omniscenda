"""Local acquisition exchange. Neither agent credentials nor shell commands cross it."""
import argparse
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from storage_path import storage_path

MAX_DOCUMENT = 262144
ID = re.compile(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "Duplicate field.")
    return result


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True,
                      separators=(",", ":")).encode()


def directory(path, create=False):
    path = storage_path(path)
    if create:
        path.mkdir(mode=0o700, exist_ok=True)
    s = path.lstat()
    require(stat.S_ISDIR(s.st_mode) and s.st_uid == os.geteuid()
            and s.st_mode & 0o077 == 0, "Expected an owner-only directory.")
    return path


def read(path, limit=MAX_DOCUMENT):
    path = storage_path(path, relative=True)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        s = os.fstat(fd)
        require(stat.S_ISREG(s.st_mode) and s.st_size <= limit, "Expected a bounded regular file.")
        with os.fdopen(fd, 'rb', closefd=False) as handle:
            data = handle.read(limit + 1)
        require(len(data) <= limit, "File too large.")
        return json.loads(data.decode(), object_pairs_hook=unique)
    finally:
        os.close(fd)


def publish(path, value, *, replace=False):
    body = encode(value)
    require(len(body) <= MAX_DOCUMENT, "Document too large.")
    folder = directory(path.parent)
    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as out:
        try:
            out.write(body)
            out.flush()
            os.fsync(out.fileno())
            if replace:
                os.replace(out.name, path)
            else:
                try:
                    os.link(out.name, path)
                except FileExistsError:
                    require(read(path) == value, "Conflicting delivery.")
        finally:
            Path(out.name).unlink(missing_ok=True)
    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def folders(path):
    directory(path)
    return directory(path/'inbox', True), directory(path/'outbox', True)


def receive(path, seconds):
    inbox, outbox = folders(path)
    deadline = time.monotonic() + seconds
    heartbeat = 0
    while True:
        if time.monotonic() >= heartbeat:
            publish(outbox / ".activity", {}, replace=True)
            heartbeat = time.monotonic() + 8
        for request in sorted(inbox.glob("*.json")):
            if (ID.fullmatch(request.stem) and not (outbox/request.name).exists()
                    and not (inbox/(".retired-" + request.stem)).exists()):
                job = read(request)
                require(job["job"] == request.stem, "Wrong job.")
                return job
        if time.monotonic() >= deadline:
            return {"status": "idle"}
        time.sleep(0.5)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["receive", "reply"])
    parser.add_argument("answer", type=Path, nargs="?")
    parser.add_argument("--wait", type=int, default=60)
    args = parser.parse_args()
    require(0 <= args.wait <= 600, "Wait must be between 0 and 600 seconds.")
    root = storage_path(Path.cwd())
    if args.command == "receive":
        result = receive(root, args.wait)
    else:
        require(args.answer is not None, "Provide the answer file.")
        response = read(args.answer)
        job = response["job"]
        require(ID.fullmatch(job), "Invalid job.")
        inbox, outbox = folders(root)
        require(not (inbox/(".retired-" + job)).exists(), "Request retired.")
        request = read(inbox/(job + ".json"))
        require(request["job"] == job, "Missing request.")
        publish(outbox/(job + ".json"), response)
        publish(outbox / ".activity", {}, replace=True)
        result = {"job": job, "status": "delivered"}
    print(encode(result).decode())


if __name__ == "__main__":
    main()
