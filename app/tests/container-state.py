"""Exercise backup and inert recovery on a stopped, disposable Compose fixture."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bin"))
from v1_maintenance import LEGACY, SCHEMAS, describe_file, legacy_state


def console(operation, payload, *, reject=False):
    result = subprocess.run(
        ["php", "bin/console", operation], text=True, timeout=60, capture_output=True,
        input=json.dumps(payload),
    )
    if reject:
        if result.returncode != 1 or "Backup digest differs." not in result.stderr:
            raise RuntimeError(f"{operation} did not reject the invalid digest as expected")
        return
    if result.returncode:
        raise RuntimeError(f"{operation} failed with status {result.returncode}")
    return json.loads(result.stdout)


def exercise():
    if os.environ.get("OS_PUBLIC_ORIGIN") != "https://wiki.example.invalid":
        raise RuntimeError("Only for an isolated rehearsal")
    home = Path(os.environ["OS_PRIVATE_HOME"])
    if home.stat().st_uid != os.geteuid() or home.stat().st_mode & 0o777 != 0o700:
        raise RuntimeError("Unexpected instance ownership or mode")
    with tempfile.TemporaryDirectory() as folder:
        archive = str(Path(folder) / "backup.zip")
        preview = Path(folder) / "preview"
        receipt = console("backup:create", {"scope": "instance", "destination": archive})
        proof = {"backup": archive, "sha256": receipt["sha256"]}
        if not console("backup:verify", proof)["verified"]:
            raise RuntimeError("Backup verification failed")
        bad = ("1" if proof["sha256"][0] == "0" else "0") + proof["sha256"][1:]
        console("backup:verify", dict(proof, sha256=bad), reject=True)
        result = console("backup:restore", dict(
            proof, target=str(preview), restricted=True, authority="container-rehearsal",
        ))
        members = receipt["manifest"]["members"]
        if set(members) != set(SCHEMAS) or result["manifest"] != receipt["manifest"]:
            raise RuntimeError("Restore manifest differs")
        for name, metadata in members.items():
            if describe_file(preview / (name + ".snapshot")) != metadata:
                raise RuntimeError(f"Incorrect restored snapshot for {name}")
        state = legacy_state((preview / (LEGACY + ".snapshot")).read_bytes())
        if "omniscenda" not in state["catalog"]:
            raise RuntimeError("Restored catalogue lacks the project article")
        if (result["status"] != "restricted" or not (preview / "RECONCILIATION.json").is_file()
                or (preview / "keys").exists()):
            raise RuntimeError("Unexpected recovery preview")
    print("PASS backup, digest rejection and restricted offline restore")


if __name__ == "__main__":
    exercise()
