"""Verify progress transitions on disposable repository data only."""
from pathlib import Path
import subprocess as sp
import sys
import tempfile

DEV = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as folder:
    root = Path(folder)
    tool = root / "tools/dev/progress.py"
    tool.parent.mkdir(parents=True)
    tool.write_bytes((DEV / "progress.py").read_bytes())
    for name in ("target", "current"):
        path = root / "docs/specifications" / name / "progress.md"
        path.parent.mkdir(parents=True)
        path.write_text("Version in progress: 1.0.0\n\n| ID | Domain | Title | Version | Source |\n| --- | --- | --- | --- | --- |\n")
    (root / "proof.md").write_text("Example")
    (root / "other.md").write_text("Other")
    for args in (["init", "-q"], ["add", "proof.md", "other.md", "docs"], ["-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "base"], ["update-ref", "refs/remotes/origin/main", "HEAD"]):
        sp.run(["git", *args], cwd=root, check=True, timeout=10)

    def invoke(*args, ok=True):
        result = sp.run([sys.executable, "-IB", tool, *args], cwd=root, capture_output=True, text=True, timeout=10)
        assert (result.returncode == 0) == ok, (args, result.stderr)
        return result.stdout

    for attempt in range(2):
        assert "0 faits + 1" in invoke("add", "Reading", "Scope", "proof.md")
    invoke("add", "Reading", "Scope", "missing.md", ok=False)
    invoke("add", "Reading", "Other", "../unknown", ok=False)
    invoke("plan", "1.1.0", "T01")
    invoke("next", "1.1.0")
    todo = root / "docs/specifications/target/progress.md"
    invoke("add", "Reading", "Additional scope", "other.md")
    pending = todo.read_bytes()
    for attempt in range(3):
        assert "1 faits + 1" in invoke("done", "T01", "proof.md")
        if not attempt:
            todo.write_bytes(pending)  # interrupted after the current list was written
            other = root / "other.md"
            other.unlink()
            other.symlink_to("local/unrelated")
            before = [f.read_bytes() for f in (todo, path)]
            invoke("done", "T01", "proof.md", ok=False)
            assert before == [f.read_bytes() for f in (todo, path)]
            other.unlink()
            other.write_text("Other")
    assert "1 faits + 1" in invoke("--preview")
    assert "1 faits + 1" not in invoke()
    # Freeze this delivered tree, then substitute a private symlink only in the working copy.
    for args in (["add", "docs"], ["-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "deliver"], ["update-ref", "refs/remotes/origin/main", "HEAD"]):
        sp.run(["git", *args], cwd=root, check=True, timeout=10)
    (root / "proof.md").unlink()
    (root / "proof.md").symlink_to("local/unrelated")
    assert "1 faits + 1" in invoke()
    invoke("--preview", ok=False)
    with path.open("a") as out:
        out.write("malformed\n")
    invoke("--preview", ok=False)
    todo.parent.rename(root / "absent")
    assert "1 faits + 1" in invoke()
print("PASS add, plan, working version, idempotent delivery, bad proof and malformed list")
