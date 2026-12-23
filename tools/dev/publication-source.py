"""Read a private handoff using its independently confirmed source and SHA-256."""
from contextlib import contextmanager
from copy import deepcopy
import os
from pathlib import Path
import runpy
import stat
import time
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
C = runpy.run_path(str(HERE / "campaign.py"))
D = C["DELIVERY"]
require = D["require"]
H = runpy.run_path(str(HERE.parents[1] / "app/bin/publication-handoff.py"))
from reuse import open_directory


def read_private(path):
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOCTTY
    with open_directory(path.parent) as directory:
        with os.fdopen(os.open(path.name, flags, dir_fd=directory), "rb") as stream:
            before = os.fstat(stream.fileno())
            require(stat.S_ISREG(before.st_mode) and before.st_nlink == 1
                    and before.st_uid == os.geteuid() and not before.st_mode & 0o077,
                    "Expected an owner-only regular handoff file.")
            limit = H["MAX_BYTES"]
            require(before.st_size <= limit, "Handoff exceeds the size limit.")
            raw = stream.read(limit + 1)
            after = os.fstat(stream.fileno())
    require(len(raw) == before.st_size
            and (before.st_size, before.st_mtime_ns, before.st_ctime_ns)
            == (after.st_size, after.st_mtime_ns, after.st_ctime_ns),
            "Handoff changed during read.")
    return raw


def validate_scope(packet):
    projection, events, decisions = (packet[key] for key in ("projection", "events", "decisions"))
    history = D["projection"](projection)
    subjects = projection["localArticleIds"]
    require(subjects and len(subjects) == len(set(subjects))
            and all(D["matches"](D["ARTICLE_ID"], key) for key in subjects)
            and not projection["legacyOverlays"] and not projection["reservedPaths"]
            and isinstance(events, list) and isinstance(decisions, dict),
            "Invalid handoff scope.")
    seen, keys = set(), set()
    withdrawals = packet["withdrawals"]
    require(isinstance(withdrawals, dict) and withdrawals.keys() == set(subjects) - projection["catalog"].keys()
            and all(D["matches"](D["HASH"], v) for v in withdrawals.values()), "Invalid withdrawal scope or binding.")
    for event in events:
        require(event.keys() == {"decisionId", "article", "withdrawn"}
                and event["article"].keys() == {"id", "revision"}
                and type(event["withdrawn"]) is bool, "Invalid publication signal.")
        identity = event["article"]["id"]
        key = event["decisionId"]
        require(identity in subjects and identity not in seen and key in decisions and key not in keys,
                "Unexpected or repeated handoff subject or decision.")
        seen.add(identity)
        keys.add(key)
        decision = decisions[key]
        require(decision == H["minimal_decision"](decision), "Unexpected decision fields.")
        revision = event["article"]["revision"]
        if not event["withdrawn"]:
            D["entry_revisions"](D["projected_entry"](projection, history, identity), identity)
        permit = dict(action="withdraw" if event["withdrawn"] else "upsert",
                      revision=revision, decision=key, digest=C["revision_digest"](projection, identity),
                      expected=None, group=None, omittedRevisions=[])
        C["confirm"](identity, permit, decision, projection)
    require(seen == set(subjects) and keys == decisions.keys(), "Incomplete or excessive handoff scope.")


class Handoff:
    """Provide the publication-sync Instance interface for a fixed source receipt."""

    def __init__(self, path: Path, digest: str, source: str):
        require(D["matches"](D["HASH"], digest), "An independent SHA-256 is required.")
        try:
            H["identifier"](source)
        except H["Problem"]:
            raise ValueError("An independent source identifier is required.") from None
        self.home = Path(path).absolute()
        self._digest = digest
        packet = D["decode"](self._read())
        require(isinstance(packet, dict) and packet.keys() == {
            "version", "source", "issuedAt", "expiresAt", "projection", "events", "decisions", "withdrawals"
        } and type(packet["version"]) is int and packet["version"] == H["VERSION"]
            and packet["source"] == source, "Unexpected handoff format or source.")
        self._issued, self._expires = packet["issuedAt"], packet["expiresAt"]
        require(type(self._issued) is int and type(self._expires) is int
                and 0 < self._expires - self._issued <= H["VALID_SECONDS"], "Invalid handoff validity.")
        self._check_time()
        try:
            validate_scope(packet)
        except (AttributeError, KeyError, TypeError, RecursionError):
            raise ValueError("Invalid handoff payload.") from None
        self._check_time()
        self._packet = packet
        self.lock = SimpleNamespace(in_transaction=False)

    def _read(self):
        try:
            raw = read_private(self.home)
        except OSError:
            raise ValueError("Cannot read the private handoff file.") from None
        require(D["sha"](raw) == self._digest, "Handoff SHA-256 mismatch.")
        return raw

    def _check_time(self):
        require(self._issued <= time.time() < self._expires, "Handoff is expired or not yet valid.")

    def _verify(self):
        self._read()
        self._check_time()

    @contextmanager
    def reserve(self):
        self._verify()
        try:
            yield
        finally:
            self.lock.in_transaction = False

    def guard_promotion(self):
        self._verify()
        # Enter the synchronizer's final projection checks. This file receipt
        # cannot reserve the remote producer's SQLite writer.
        self.lock.in_transaction = True

    def events(self):
        self._verify()
        return deepcopy(self._packet["events"])

    def projection(self):
        self._verify()
        return deepcopy(self._packet["projection"])

    def predecessor(self, article):
        self._verify()
        return self._packet["withdrawals"][article["id"]]

    def decision(self, key):
        self._verify()
        require(key in self._packet["decisions"], "Decision is outside the handoff scope.")
        return deepcopy(self._packet["decisions"][key])
