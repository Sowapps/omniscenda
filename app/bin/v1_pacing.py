"""Local, per-publisher request pacing for specialized research readers."""

from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
from math import isfinite
import os
from pathlib import Path
import stat
from struct import Struct
from time import monotonic, sleep
from uuid import UUID


APP = Path(__file__).resolve().parents[1]
MAX_DELAY = 10
UNKNOWN = -1
REFUSED = -2
IN_FLIGHT = b"!"
COMMITTED = b"="
LOCK_POLL = 0.05
STATE = Struct("!16sdb")  # Boot ID, monotonic completion time, robots delay or sentinel.


class PacingRefusal(Exception):
    """A fixed diagnostic code without request data."""


@dataclass
class Policy:
    delay: int


@lru_cache(maxsize=1)
def _boot_id():
    try:
        return UUID(Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip()).bytes
    except (OSError, ValueError) as error:
        raise PacingRefusal("pacing-clock-unavailable") from error


def _open_state(resources, host):
    directory_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    directory = os.open(APP, directory_flags)
    resources.callback(os.close, directory)
    for component in ("var", "cache", "research-pacing"):
        try:
            os.mkdir(component, 0o700, dir_fd=directory)
        except FileExistsError:
            pass
        directory = os.open(component, directory_flags, dir_fd=directory)
        resources.callback(os.close, directory)
    name = sha256(host.lower().encode("utf-8")).hexdigest()
    flags = os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK
    descriptor = os.open(name, flags, 0o600, dir_fd=directory)
    resources.callback(os.close, descriptor)
    info = os.fstat(descriptor)
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise PacingRefusal("pacing-cache-state")
    return descriptor


def _time_left(deadline):
    remaining = deadline - monotonic()
    if remaining <= 0:
        raise PacingRefusal("pacing-time-budget")
    return remaining


def _lock(descriptor, deadline):
    import fcntl

    while True:
        _time_left(deadline)
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return
        except BlockingIOError:
            sleep(min(LOCK_POLL, _time_left(deadline)))


def _write(descriptor, data, offset):
    if os.pwrite(descriptor, data, offset) != len(data):
        raise PacingRefusal("pacing-cache-write")


def _commit(descriptor, boot, completed, policy):
    # Keep the lock inode stable. Publish the completion only after all of it
    # has been written so a short write leaves the in-flight marker intact.
    _write(descriptor, STATE.pack(boot, completed, policy), 1)
    _write(descriptor, COMMITTED, 0)


def _read_state(descriptor, boot):
    data = os.pread(descriptor, STATE.size + 2, 0)
    if not data:
        return None, UNKNOWN
    marker, record = data[:1], data[1:]
    if marker == IN_FLIGHT and len(record) <= STATE.size:
        # A previous worker may have died after sending its request. Record a
        # conservative cooldown now, even if this caller cannot wait for it.
        now = monotonic()
        _commit(descriptor, boot, now, UNKNOWN)
        return now, UNKNOWN
    if marker != COMMITTED or len(record) != STATE.size:
        raise PacingRefusal("pacing-cache-state")
    previous_boot, completed, policy = STATE.unpack(record)
    if not REFUSED <= policy <= MAX_DELAY or not isfinite(completed):
        raise PacingRefusal("pacing-cache-state")
    now = monotonic()
    if previous_boot != boot:
        policy = REFUSED if policy == REFUSED else UNKNOWN
        _write(descriptor, IN_FLIGHT, 0)
        _commit(descriptor, boot, now, policy)
        return now, policy
    if not 0 <= completed <= now:
        raise PacingRefusal("pacing-cache-state")
    return completed, policy


def _wait(completed, delay, deadline):
    ready = completed + delay
    if ready >= deadline:
        raise PacingRefusal("pacing-time-budget")
    while True:
        _time_left(deadline)
        remaining = ready - monotonic()
        if remaining <= 0:
            return
        sleep(remaining)


@contextmanager
def request_window(host, deadline, *, crawl_delay=None):
    """Serialize an exchange and wait after the last one on the same host.

    A robots request has no local policy yet. Its caller may update the shared
    delay before releasing the lock. Other requests supply their parsed delay.
    """
    with ExitStack() as resources:
        _time_left(deadline)
        boot = _boot_id()
        try:
            descriptor = _open_state(resources, host)
            _lock(descriptor, deadline)
            completed, delay = _read_state(descriptor, boot)
            if crawl_delay is not None:
                if delay == REFUSED:
                    raise PacingRefusal("pacing-robots-policy-refused")
                if delay == UNKNOWN:
                    if completed is not None:
                        raise PacingRefusal("pacing-robots-policy-unknown")
                    delay = crawl_delay
            if completed is not None:
                shared_delay = MAX_DELAY if delay < 0 else delay
                _wait(completed, max(shared_delay, crawl_delay or 0), deadline)
            _time_left(deadline)
            policy = Policy(delay)
            _write(descriptor, IN_FLIGHT, 0)
        except OSError as error:
            raise PacingRefusal("pacing-cache-unavailable") from error
        try:
            yield policy
        finally:
            try:
                _commit(descriptor, boot, monotonic(), policy.delay)
            except OSError as error:
                raise PacingRefusal("pacing-cache-write") from error
