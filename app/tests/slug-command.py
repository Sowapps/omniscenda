"""Exercise the administrator CLI in an isolated synthetic instance, including stale plans."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

app = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(prefix="os-slug-", dir="/tmp") as directory:
    lab = Path(directory)
    lab.rmdir()  # The lab command creates its own folder and refuses reuse.
    env = {"PATH": os.defpath, "OS_SLUG_LAB": str(lab)}

    def run(*args, data=None, error=None):
        result = subprocess.run(["php", "tests/slug-lab.php", *args], cwd=app, env=env,
                                text=True, capture_output=True, input=json.dumps(data, ensure_ascii=False))
        if error is not None:
            assert result.returncode != 0 and error in result.stderr, result.stderr
            return
        assert result.returncode == 0 and not result.stderr, result.stderr
        if args[0] != "init":
            return json.loads(result.stdout)

    run("init")
    draft = json.loads((app / "manual/slug-types.json").read_text())
    receipt = run("types", "check", data=draft)["receipt"]
    run("types", "save", receipt, data=draft)
    assert run("types", "list")["active"] == 0
    operation = {"action": "activate", "revision": 1, "reason": "Enable the test type"}
    change = {"action": "correct", "id": "one", "lang": "fr", "reason": "Alternate", "slug": "one-first"}
    stale = run("plan", data=change)["receipt"]
    for request in [operation, change, dict(change, slug="one-second")]:
        result = run("plan", data=request)
        run("commit", result["receipt"], data=request)
        run("commit", stale, data=change, error="Stale")
    assert run("types", "list")["active"] == 1
    assert len(run("log")["operations"]) == 3
    before = run("log")
    paths = run("paths")
    assert paths["fr"]["primary"] == {"one-second": "one"}
    assert paths["fr"]["aliases"]["one-first"] == "one"
    assert run("log") == before
    for target in ["one-first", "athena-divinite-hellas", "athéna"]:
        result = run("reverse")
        assert result["changes"]["fr"][0]["target"] == target
        run("rollback", result["receipt"])
        view = run("paths")
        assert view["fr"]["primary"] == {target: "one"}
        for slug in {"athéna", "athena-divinite-hellas", "one-first", "one-second"} - {target}:
            assert view["fr"]["aliases"][slug] == "one"
        if target != "athéna":
            assert view["en"] == paths["en"]
    assert run("types", "list")["active"] == 0 and not run("log")["undo"]
    draft = json.loads((app / "manual/slug-definitions.json").read_text())
    draft["base"] = 1
    receipt = run("types", "check", data=draft)["receipt"]
    run("types", "save", receipt, data=draft)
    assert run("types", "show", "2")["types"] == draft["types"]
    data = lab / "instance/data"
    data.chmod(0o770)
    run("paths", error="owner")
    run("types", "list", error="owner")
print("Checked CLI activation, two corrections, three reversals, stale writes and shared directory refusal.")
