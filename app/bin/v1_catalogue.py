"""Reuse the visitor's read projection, without the operator catalogue. A text is read when it is used."""
import json
from pathlib import Path
import subprocess

from v1_core import catalogue_env, Problem, installed_reading


class Article(dict):
    """A published knowledge as readers see it: its title at once, the rest when it is asked."""

    def __init__(self, row, load):
        super().__init__(row)
        self._load = load

    def _whole(self):
        load, self._load = self._load, None
        for key, value in (load(self["id"]) if load else {}).items():
            self.setdefault(key, value)

    def __or__(self, other):
        """The same knowledge with other fields. Its text still waits."""
        return Article({**self, **other}, self._load)

    def __missing__(self, key):
        if self._load is None:
            raise KeyError(key)
        self._whole()
        return self[key]

    def get(self, key, default=None):
        if key not in self:
            self._whole()
        return super().get(key, default)


def titles(ctx, locale):
    """The same catalogue by its titles. The text of a knowledge is read when it is used."""
    listed, opened = catalogue(ctx, locale, "names"), {}

    def load(identity):
        if identity not in opened:
            found = catalogue(ctx, locale, "read", identity)
            if found["edition"] != listed["edition"] or len(found["articles"]) != 1:
                raise Problem(503, "Reading projection changed. Retry the request.")
            opened[identity] = found["articles"][0]
        return opened[identity]
    return dict(listed, articles=[Article(row, load) for row in listed["articles"]])


def catalogue(ctx, locale, what="read", identity=None):
    lang = locale.lower().split("-")[0].split("_")[0]
    if lang not in ("fr", "en"):
        lang = "fr"
    def read(seconds):
        proc = subprocess.run(["php", str(Path(__file__).with_name("catalogue.php")),
                               lang, what, *([identity] if identity else [])],
                              env=catalogue_env(ctx.home),
                              stdin=subprocess.DEVNULL, capture_output=True, timeout=seconds, check=True)
        return json.loads(proc.stdout)
    try:
        return installed_reading(read)
    except (OSError, ValueError, subprocess.SubprocessError):
        raise Problem(503, "Reading projection unavailable.") from None
