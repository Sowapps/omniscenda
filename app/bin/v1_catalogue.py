"""Reuse the visitor's read or export projection, without the operator catalogue."""
import json
import os
from pathlib import Path
import subprocess

from v1_core import Problem, installed_reading


def catalogue(ctx, locale, *, export=False):
    lang = locale.lower().split("-")[0].split("_")[0]
    if lang not in ("fr", "en"):
        lang = "fr"
    def read(seconds):
        proc = subprocess.run(["php", str(Path(__file__).with_name("catalogue.php")),
                               lang, "export" if export else "read"],
                              env={"OS_PRIVATE_HOME": str(ctx.home), "PATH": os.environ["PATH"]},
                              stdin=subprocess.DEVNULL, capture_output=True, timeout=seconds, check=True)
        return json.loads(proc.stdout)
    try:
        return installed_reading(read)
    except (OSError, ValueError, subprocess.SubprocessError):
        raise Problem(503, "Reading projection unavailable.") from None
