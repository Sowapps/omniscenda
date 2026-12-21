"""Check the staged and delivery scope without altering a checkout."""
from pathlib import Path
import runpy

gaps = runpy.run_path(str(Path(__file__).resolve().parents[1] / "git/git-check.py"))["specification_gaps"]
code = b"app/public/office/requests.js\0"
target = b"docs/specifications/target/acquisition.md\0"
current = b"docs/specifications/current/acquisition.md\0"
assert gaps(code) == ["target", "current"]
assert gaps(code + current) == ["target"]
assert gaps(code + target) == ["current"]
assert gaps(code + target + current) == []
assert gaps(b"app/tests/example.py\0app/manual/example.md\0tools/dev/docs.py\0") == []
assert gaps(target) == []
print("PASS missing specification warnings and review-only changes")
