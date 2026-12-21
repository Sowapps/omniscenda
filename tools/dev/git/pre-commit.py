"""Dispatch pre-commit checks against the index."""
from pathlib import Path
import subprocess
import sys

here = Path(__file__).resolve().parent
subprocess.run([sys.executable, "-IB", here / "git-check.py", "staged"], check=True)
