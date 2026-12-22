"""Rehearse private reservations with the existing synthetic PHP reader fixture."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from copy import deepcopy
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory

fixture = runpy.run_path(str(Path(__file__).with_name("catalogue-paths.py")))
ROOT, A, B, PROBE, ALIAS, LOCALES = (fixture[key] for key in
                                      ("ROOT", "A", "B", "PROBE", "ALIAS", "LOCALES"))
reader, seed, reserve, snapshot = (fixture[key] for key in ("reader", "seed", "reserve", "snapshot"))
delivery = runpy.run_path(str(fixture["DELIVERY"]))
encode, sha = delivery["encode"], delivery["sha"]
ROUTES = ROOT / "tools/dev/catalogue-routes.py"


def trial(work, name, public, baseline, allow):
    target, _, distribution = fixture["copy_candidate"](work, name, baseline, public, allow, delivery)
    source = work / f"{name}.json"
    sidecar = work / f"{name}.routes"
    replay = work / f"{name}.replay"
    original = source.read_bytes()
    manifest = (target / "knowledges.sha256").read_bytes()
    inventory_files = delivery["load_inventory"](target)[1]

    def invoke(action, *, side=sidecar, out=replay, snap=source, cat=target,
               snapshot_pin=None, inventory_pin=sha(manifest), error=None):
        cmd = [sys.executable, "-IB", str(ROUTES), action, "--catalogue", str(cat),
               "--snapshot", str(snap), "--snapshot-sha256", snapshot_pin or sha(original),
               "--inventory-sha256", inventory_pin, "--sidecar", str(side)]
        if action == "restore":
            cmd.extend(["--output", str(out)])
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if error:
            assert result.returncode == 2 and error in result.stderr and not result.stdout, result
            return
        assert result.returncode == 0, result
        return json.loads(result.stdout)["sidecarSha256"]

    with ThreadPoolExecutor(max_workers=2) as pool:
        captures = list(pool.map(invoke, ("capture", "capture")))
    digest = captures[0]
    assert captures == [digest, digest]
    saved = sidecar.read_bytes()
    inode = sidecar.stat().st_ino
    assert invoke("capture") == invoke("verify") == digest == sha(saved)
    assert sidecar.stat().st_ino == inode and sidecar.stat().st_mode & 0o777 == 0o600
    assert json.loads(saved)["reservedPaths"] == public["reservedPaths"]
    assert invoke("restore") == digest
    replay_inode = replay.stat().st_ino
    assert invoke("restore") == digest and replay.stat().st_ino == replay_inode
    restored = json.loads(replay.read_bytes())
    assert restored == public
    expected = reader(public)
    assert reader(restored) == expected
    assert reader(distribution) != expected

    invoke("restore", side=work / "missing", error="failed while")
    invoke("verify", snapshot_pin="0" * 64, error="Snapshot pin mismatch")
    invoke("verify", inventory_pin="0" * 64, error="Inventory pin mismatch")
    invoke("capture", side=target / "private.json", error="Keep the sidecar separate")
    invoke("restore", out=sidecar, error="overlap the sidecar")
    invoke("restore", out=source, error="overlap the snapshot")
    collision = work / f"{name}.collision"
    collision.write_bytes(b"existing")
    invoke("capture", side=collision, error="different contents")
    invoke("restore", out=collision, error="different contents")
    assert collision.read_bytes() == b"existing"

    mixed = work / f"{name}.changed"
    for change, error in (
        (lambda doc: doc["reservedPaths"].clear(), "Incomplete or unknown reservation locales"),
        (lambda doc: doc["reservedPaths"]["fr"]["aliases"].update(echo=B), "Conflicting path claims"),
        (lambda doc: doc["catalog"][A].update(lead="Divergent"), "records differ"),
        (lambda doc: doc["localArticleIds"].append(A), "Invalid local article identities"),
    ):
        changed = deepcopy(public)
        change(changed)
        mixed.write_bytes(encode(changed))
        invoke("capture", snap=mixed, snapshot_pin=sha(mixed.read_bytes()), side=collision, error=error)

    # A new exact snapshot pin alone cannot renew an earlier sidecar.
    mixed.write_bytes(original + b"\n")
    invoke("verify", snap=mixed, snapshot_pin=sha(mixed.read_bytes()), error="corrupt or does not match")
    mixed.write_bytes(b'{"catalog": {}, "catalog": {}}')
    invoke("verify", snap=mixed, snapshot_pin=sha(mixed.read_bytes()), error="Duplicate JSON key")
    missing_output = work / f"{name}.missing-output"
    sidecar.write_bytes(saved[:-1])
    invoke("restore", out=missing_output, error="corrupt or does not match")
    assert not missing_output.exists()
    sidecar.write_bytes(saved)
    sidecar.chmod(0o644)
    invoke("verify", error="owner-only")
    sidecar.chmod(0o600)
    symlink = work / f"{name}.link"
    symlink.symlink_to(sidecar)
    invoke("verify", side=symlink, error="failed while")
    article = target / "knowledges" / f"{A}.json"
    article.write_bytes(inventory_files[article.name] + b"\n")
    invoke("verify", error="Repository inventory mismatch")
    updated_manifest = delivery["inventory"]({**inventory_files, article.name: article.read_bytes()})
    manifest_file = target / "knowledges.sha256"
    manifest_file.write_bytes(updated_manifest)
    invoke("verify", error="Inventory pin mismatch")
    invoke("verify", inventory_pin=sha(updated_manifest), error="corrupt or does not match")
    article.write_bytes(inventory_files[article.name])
    manifest_file.write_bytes(manifest)
    assert invoke("verify") == digest
    assert source.read_bytes() == original and (target / "knowledges.sha256").read_bytes() == manifest
    assert delivery["load_inventory"](target)[1] == inventory_files
    return target, inventory_files, expected, reader(distribution)


def exercise(work):
    home = work / "source"
    home.mkdir()
    with closing(fixture["connect"](home)) as db:
        Context = fixture["Context"]
        fixture["maintenance"](Context(db, home, {"id": "local", "kind": "operator"}, "O23"),
                               {"action": "install"})
        ctx = Context(db, home, {"id": "fixture"}, "fixture", now=1767225600)
        ctx.save("evidence", "fixture-evidence", {
            "authenticated": True, "rights": {"cite": True, "display": True},
            "humanRights": {}, "custody": "reference", "source": "Synthetic specification",
            "edition": "Fixture", "locator": "Section 1", "upstream": [],
        })
        seed(ctx, A, "Echo")
        reserve(ctx, reader(snapshot(home), "reserve"))
        baseline = work / "baseline"
        (baseline / "knowledges").mkdir(parents=True)
        initial = snapshot(home)
        entry = {"article": initial["catalog"][A], "versions": [], "history": initial["history"]}
        files = {f"{A}.json": encode(entry)}
        (baseline / "knowledges" / f"{A}.json").write_bytes(files[f"{A}.json"])
        (baseline / "knowledges.sha256").write_bytes(delivery["inventory"](files))

        seed(ctx, B, "Echo")
        paths = reader(snapshot(home), "reserve")
        for locale in LOCALES:
            paths[locale]["aliases"] = {"old-echo": A, ALIAS: B}
        reserve(ctx, paths)
        before = (home / "application.sqlite").read_bytes()
        active, active_files, restored, distribution = trial(
            work, "active", snapshot(home), baseline, {B: {"action": "upsert", "expected": None}})
        assert (home / "application.sqlite").read_bytes() == before
        for locale in LOCALES:
            assert restored[locale]["routes"]["echo"] == ["page", A]
            assert distribution[locale]["routes"]["echo"][1] in distribution[locale]["groups"]
            group, = restored[locale]["groups"].values()
            assert set(group["members"]) == {A, B}
            assert restored[locale]["routes"]["old-echo"] == ["alias", A, f"/{locale}/wiki/echo"]

        withdrawn = ctx.get("article", B)
        ctx.save("article", B, dict(withdrawn, status="hidden"), withdrawn["revision"])
        seed(ctx, PROBE, "Retired Echo")
        reserve(ctx, reader(snapshot(home), "reserve"))
        before = (home / "application.sqlite").read_bytes()
        _, _, restored, distribution = trial(work, "withdrawn", snapshot(home), active, {
            B: {"action": "withdraw", "expected": sha(active_files[f"{B}.json"])},
            PROBE: {"action": "upsert", "expected": None},
        })
        for locale in LOCALES:
            assert ALIAS not in restored[locale]["routes"]
            assert paths[locale]["byId"][B] not in restored[locale]["routes"]
            assert distribution[locale]["routes"][ALIAS] == ["page", PROBE]
            assert not restored[locale]["groups"]
        assert (home / "application.sqlite").read_bytes() == before
        assert delivery["load_inventory"](baseline)[1] == files
        assert delivery["load_inventory"](active)[1] == active_files


if __name__ == "__main__":
    os.umask(0o077)
    with TemporaryDirectory(prefix="omniscenda-routes-", dir="/tmp") as directory:
        exercise(Path(directory))
    print("Bilingual active and withdrawn routes, exact bindings, refusals and replay verified.")
