"""Reproduce the catalogue and instance copy comparison with synthetic data."""

from contextlib import closing
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[3]
APP = ROOT / "app"
DELIVERY = ROOT / "tools/dev/catalogue-delivery.py"
sys.path.insert(0, str(APP / "bin"))
from v1_core import Context, connect, digest
from v1_maintenance import handle as maintenance
from v1_public import snapshot

A, B, PROBE = ("article-" + letter * 24 for letter in "abc")
LOCALES = ("fr", "en")
ALIAS = "retired-echo"
REGISTRY_ID = "registry-" + digest("general")

PHP = r"""
spl_autoload_register(static function (string $class) use ($argv): void {
    if (str_starts_with($class, 'App\\PrivateV1\\')) {
        require $argv[1] . '/src/' . str_replace('\\', '/', substr($class, 4)) . '.php';
    }
});
$state = App\PrivateV1\Application::merge(
    [], json_decode(stream_get_contents(STDIN), true, 64, JSON_THROW_ON_ERROR)
);
if ($argv[2] === 'reserve') {
    App\PrivateV1\PageLibrary::reserve($state);
    echo json_encode($state['pageRegistry'], JSON_THROW_ON_ERROR);
    exit;
}
$result = [];
foreach (['fr', 'en'] as $lang) {
    $library = App\PrivateV1\PageLibrary::build($state, $lang, false);
    $registry = $library['registry'];
    $routes = [];
    foreach ($registry['bySlug'] as $slug => $id) {
        if (isset($library['pages'][$id])) {
            $routes[$slug] = ['page', $id];
        }
    }
    foreach ($registry['aliases'] as $slug => $id) {
        if (isset($library['urls'][$id])) {
            $routes[$slug] = ['alias', $id, $library['urls'][$id]];
        }
    }
    $result[$lang] = ['routes'=>$routes, 'groups'=>$registry['groups']];
}
echo json_encode($result, JSON_THROW_ON_ERROR);
"""


def reader(public, mode="read"):
    result = subprocess.run(
        ["php", "-r", PHP, str(APP), mode], input=json.dumps(public), text=True,
        stdout=subprocess.PIPE, check=True, timeout=30, cwd=ROOT,
        env={"PATH": os.defpath},
    )
    return json.loads(result.stdout)


def seed(ctx, identity, title):
    # Seed stored editorial state directly. The actual snapshot projects it.
    proposal, decision, review = (f"{kind}-{identity}" for kind in ("p", "d", "r"))
    ctx.save("review", review, {"assessment": {"findings": {
        "scope": {"verdict": "supported", "evidence": ["fixture-evidence"]},
    }}})
    ctx.save("decision", decision, {"reviewId": review, "reviewRevision": 1})
    ctx.save("proposal", proposal, {
        "status": "approved", "type": "new", "title": title, "locale": "en",
        "statement": f"Synthetic lead for {identity}.", "decisionId": decision,
        "claims": [{"id": "scope", "text": "Synthetic scope.", "evidence": ["fixture-evidence"]}],
    })
    ctx.save("article", identity, {
        "status": "visible", "proposal": proposal, "proposalRevision": 1, "decision": decision,
    })


def reserve(ctx, paths):
    previous = ctx.get("wiki_paths", REGISTRY_ID, optional=True)
    ctx.save("wiki_paths", REGISTRY_ID, {"paths": paths}, previous["revision"] if previous else 0)


def copy_candidate(work, name, baseline, source, scope, delivery):
    path = work / f"{name}.json"
    path.write_text(json.dumps(source), encoding="utf-8")
    allow = work / f"{name}-allow.json"
    allow.write_text(json.dumps(scope), encoding="utf-8")
    archive = work / f"{name}.zip"
    command = [sys.executable, "-IB", str(DELIVERY), "--snapshot", str(path),
               "--allow", str(allow), "--catalogue", str(baseline), "--output"]
    receipt = json.loads(subprocess.check_output([*command, str(archive)], cwd=ROOT, timeout=30))
    repeat = work / f"{name}-repeat.zip"
    assert json.loads(subprocess.check_output([*command, str(repeat)], cwd=ROOT, timeout=30)) == receipt
    target = work / name
    target.mkdir()
    with ZipFile(archive) as package, ZipFile(repeat) as replay:
        assert replay.namelist() == package.namelist()
        assert all(replay.read(member) == package.read(member) for member in package.namelist())
        package.extractall(target)
        _, files, entries = delivery["load_inventory"](target)
        assert set(package.namelist()) == {"knowledges.sha256", *(f"knowledges/{name}" for name in files)}
    projected = {"catalog": {key: entry["article"] for key, (_, entry) in entries.items()},
                 "catalogVersions": {key: entry["versions"] for key, (_, entry) in entries.items()}}
    assert projected["catalog"] == source["catalog"]
    assert projected["catalogVersions"] == source["catalogVersions"]
    events = [digest(event) for _, entry in entries.values() for event in entry["history"]]
    assert sorted(events) == sorted(map(digest, source["history"]))
    return target, files, projected


def compare(work, name, ctx, public, candidate):
    def operation(op, **data):
        return maintenance(Context(ctx.db, ctx.home, {"id": "local", "kind": "operator"}, op), data)

    source_bytes = (ctx.home / "application.sqlite").read_bytes()
    backup = work / f"{name}-instance.zip"
    receipt = operation("O24", scope="instance", destination=str(backup))
    binding = {"backup": str(backup), "sha256": receipt["sha256"]}
    assert operation("O25", **binding)["verified"]
    preview = work / f"{name}-preview"
    restored = operation("O26", **binding, target=str(preview), restricted=True, authority="fixture")
    assert restored["status"] == "restricted"
    assert not (preview / "application.sqlite").exists()

    # Inspect the inert SQLite member through the read-only snapshot function.
    inspection = work / f"{name}-inspection"
    inspection.mkdir()
    shutil.copyfile(preview / "application.sqlite.snapshot", inspection / "application.sqlite")
    recovered = snapshot(inspection)
    assert recovered == public
    assert (ctx.home / "application.sqlite").read_bytes() == source_bytes

    live = reader(public)
    assert reader(recovered) == live
    assert reader(dict(candidate, reservedPaths=public["reservedPaths"])) == live
    copied = reader(candidate)
    counts, differences = {}, {}
    for locale in LOCALES:
        before, after = live[locale]["routes"], copied[locale]["routes"]
        counts[locale] = {
            field: len(public["reservedPaths"][locale][field]) for field in ("byId", "aliases", "groups")
        }
        differences[locale] = {
            slug: [before.get(slug), after.get(slug)] for slug in sorted(before.keys() | after.keys())
            if before.get(slug) != after.get(slug)
        }
    print(json.dumps({"phase": name, "stored_per_locale": counts,
                      "source_to_catalogue_route_differences": differences,
                      "instance_snapshot_and_routes_equal": True}, sort_keys=True))
    return live, copied


def exercise(work):
    delivery = runpy.run_path(str(DELIVERY))
    home = work / "source"
    home.mkdir()
    with closing(connect(home)) as db:
        maintenance(Context(db, home, {"id": "local", "kind": "operator"}, "O23"), {"action": "install"})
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
        files = {f"{A}.json": delivery["encode"](entry)}
        for name, content in files.items():
            (baseline / "knowledges" / name).write_bytes(content)
        (baseline / "knowledges.sha256").write_bytes(delivery["inventory"](files))

        seed(ctx, B, "Echo")
        paths = reader(snapshot(home), "reserve")
        for locale in LOCALES:
            paths[locale]["aliases"] = {"old-echo": A, ALIAS: B}
        reserve(ctx, paths)
        public = snapshot(home)
        active, files_before, candidate = copy_candidate(
            work, "active", baseline, public, {B: {"action": "upsert", "expected": None}}, delivery
        )
        live, copied = compare(work, "active", ctx, public, candidate)
        for locale in LOCALES:
            assert live[locale]["routes"]["echo"] == ["page", A]
            assert copied[locale]["routes"]["echo"][1] in copied[locale]["groups"]
            assert live[locale]["routes"]["old-echo"] == ["alias", A, f"/{locale}/wiki/echo"]
            assert live[locale]["routes"][ALIAS][:2] == ["alias", B]
            assert not {"old-echo", ALIAS} & copied[locale]["routes"].keys()
            group, = live[locale]["groups"].values()
            assert set(group["members"]) == {A, B}

        withdrawn = ctx.get("article", B)
        ctx.save("article", B, dict(withdrawn, status="hidden"), withdrawn["revision"])
        seed(ctx, PROBE, "Retired Echo")
        reserve(ctx, reader(snapshot(home), "reserve"))
        public = snapshot(home)
        before_copy = (home / "application.sqlite").read_bytes()
        scope = {
            B: {"action": "withdraw", "expected": delivery["sha"](files_before[f"{B}.json"])},
            PROBE: {"action": "upsert", "expected": None},
        }
        _, _, candidate = copy_candidate(work, "withdrawn", active, public, scope, delivery)
        live, copied = compare(work, "withdrawn", ctx, public, candidate)
        for locale in LOCALES:
            prior = public["reservedPaths"][locale]
            assert prior["aliases"][ALIAS] == B and prior["byId"][B] == paths[locale]["byId"][B]
            assert B in public["localArticleIds"] and B not in public["catalog"]
            assert not live[locale]["groups"] and not copied[locale]["groups"]
            assert paths[locale]["byId"][B] not in live[locale]["routes"]
            assert ALIAS not in live[locale]["routes"]
            assert copied[locale]["routes"][ALIAS] == ["page", PROBE]
            assert live[locale]["routes"]["old-echo"] == ["alias", A, f"/{locale}/wiki/echo"]
            assert "old-echo" not in copied[locale]["routes"]
        assert (home / "application.sqlite").read_bytes() == before_copy
        assert delivery["load_inventory"](active)[1] == files_before
        assert delivery["load_inventory"](baseline)[1] == files


if __name__ == "__main__":
    os.umask(0o077)
    with TemporaryDirectory(prefix="omniscenda-check-paths-", dir="/tmp") as directory:
        exercise(Path(directory))
