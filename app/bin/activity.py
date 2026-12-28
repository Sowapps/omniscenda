"""Whether someone works on this host now. The titles are then written one at a time, and the full pace comes back by itself.

A small file of the instance names what to look at. Only the time of its last change is read, never its content, so a look costs nothing.
Without this file, as in production, nobody is waited for.
"""
import json
import os
from pathlib import Path
import time

SIGN = "activity.json"
QUIET = 1800     # Seconds without any change after which nobody works any more. The end of an answer is not the end of a conversation.
DECLARED = 5400  # Seconds for which a declared work holds where no file can tell the silence.
CLOSING = 300    # Seconds in which a conversation still changes after its rest was declared.


def read(home):
    try:
        row = json.loads((Path(home) / SIGN).read_bytes())
        return row if isinstance(row, dict) else {}
    except (OSError, ValueError):
        return {}


def declare(home, **fields):
    """`watch` names the file to look at, `works` and `rests` give the time of a declaration."""
    from knowledge_exchange import write
    row = {**read(home), **fields}
    write(Path(home) / SIGN, json.dumps({key: value for key, value in row.items() if value is not None}).encode())
    return row


def last(row):
    try:
        return os.stat(row["watch"]).st_mtime
    except (OSError, KeyError, TypeError, ValueError):
        return 0


def busy(home, now=None):
    row, now = read(home), time.time() if now is None else now
    seen, works, rests = last(row), *(row.get(key) if isinstance(row.get(key), (int, float)) else 0 for key in ("works", "rests"))
    if rests and rests >= works and seen <= rests + CLOSING:
        return False
    # Where a conversation is known its silence alone decides, so that a session that was cut never holds the pace longer.
    return now - max(seen, works) < (QUIET if seen else DECLARED)
