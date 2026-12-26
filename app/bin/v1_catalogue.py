"""Reuse the visitor's read or export projection, without the operator catalogue."""
import json
import os
from pathlib import Path
import subprocess

from v1_core import Problem, catalogue_seconds


def catalogue(ctx, locale, *, export=False):
    lang = locale.lower().split("-")[0].split("_")[0]
    if lang not in ("fr", "en"):
        lang = "fr"
    try:
        proc = subprocess.run(["php", str(Path(__file__).with_name("catalogue.php")),
                               lang, "export" if export else "read"],
                              env={"OS_PRIVATE_HOME": str(ctx.home), "PATH": os.environ["PATH"]},
                              stdin=subprocess.DEVNULL, capture_output=True, timeout=catalogue_seconds(), check=True)
        return json.loads(proc.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        raise Problem(503, "Reading projection unavailable.") from None
