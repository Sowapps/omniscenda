"""Exercise the application repository against a fresh private instance."""
import json
from pathlib import Path
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "bin"))
from v1_core import Context, Problem, connect

operations = json.loads((root / "config/operations.json").read_text())
assert len(operations) == len(set(row["command"] for row in operations.values())) == 96
assert len(set(row["route"] for row in operations.values() if row["route"])) == 90
with tempfile.TemporaryDirectory() as home:
    db = connect(home)
    db.execute("BEGIN IMMEDIATE")
    context = Context(db, home, {"id": "ana"}, "P03", "arts")
    first = context.save("proposal", "song", {"status": "draft", "owner": "forged"})
    assert first["owner"] == "ana"
    context.save("proposal", "song", {"status": "pending"}, 1)
    assert context.get("proposal", "song", 1) == first
    other = Context(db, home, {"id": "ana"}, "P05", "science")
    assert other.get("proposal", "song", optional=True) is None
    assert not other.page("proposal", {})["items"]
    try:
        context.save("proposal", "song", {}, 1)
    except Problem as conflict:
        assert conflict.status == 409
    else:
        raise AssertionError("A stale revision replaced a later submission")
    db.commit()
    db.close()
    db = connect(home)
    assert Context(db, home, {"id": "ana"}, "P05", "arts").get("proposal", "song")["revision"] == 2
    db.close()
print("Operation catalogue and private revision history passed.")
