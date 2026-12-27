"""Plan an offline delivery and optionally write a complete repository inventory ZIP.

The application owns this code, so that every instance can use it: app/bin/catalogue_delivery.py. This is its development command.
"""
from pathlib import Path
import runpy

globals().update({name: value for name, value in runpy.run_path(
    str(Path(__file__).resolve().parents[2] / "app/bin/catalogue_delivery.py")).items() if not name.startswith("__")})

if __name__ == "__main__":
    raise SystemExit(main())
