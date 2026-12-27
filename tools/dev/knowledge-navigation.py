"""Render Markdown navigation for the reference catalogue from validated records.

The application owns this code, so that every instance can use it: app/bin/catalogue_navigation.py. This is its development command.
"""
from pathlib import Path
import runpy

globals().update({name: value for name, value in runpy.run_path(
    str(Path(__file__).resolve().parents[2] / "app/bin/catalogue_navigation.py")).items() if not name.startswith("__")})
