"""Dispatch commit identity and message checks."""
from pathlib import Path
import subprocess
import sys

here = Path(__file__).resolve().parent
subprocess.run([sys.executable, "-IB", here / "git-check.py", "message", sys.argv[1]], check=True)
