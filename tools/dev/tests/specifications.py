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
assert gaps(b"scripts/dev/agents/launch-agent.py\0") == ["target", "current"]
assert gaps(b"scripts/dev/agents/README.md\0") == []
for directory in (b"knowledge/", b"knowledges/", b"corpus/"):
    assert gaps(directory + b"content.md\0") == ["target", "current"]
    assert gaps(directory + b"x.json\0") == ["target", "current"]
print("PASS same-commit specifications and review-only changes")
