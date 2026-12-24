"""Verify the bundled article through the installer and the public reading projection."""
import json
import os
import sqlite3
from pathlib import Path
import subprocess
import sys
import tempfile

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / "bin"))
from install import initialize, preflight
from v1_core import Context
from v1_legacy import read_origin


def main():
    os.umask(0o077)
    with tempfile.TemporaryDirectory() as work:
        home = Path(work) / "instance"
        php = preflight()
        subprocess.run([php, "-d", "zend.assertions=1", "-d", "assert.exception=1",
                        APP / "tests/bundled-holds.php"], cwd=APP, check=True, timeout=15)

        subprocess.run([php, APP / "tests/bundled-illustrations.php"], cwd=APP, check=True, timeout=30)

        def run(*args):
            return json.loads(subprocess.check_output(
                [php, *args], env=dict(PATH=os.defpath, OS_PRIVATE_HOME=str(home)),
                cwd=APP, timeout=15))

        assert initialize(php, home)
        # Like an existing installation, the persistent project state contains
        # only the seeded article. The checked-out data joins it on each edition.
        state = home / "data/state.json"
        before = state.read_bytes()
        files = sorted((APP / "catalogue/knowledges").glob("*.json"))
        records = [json.loads(path.read_bytes()) for path in files]
        bundled = {row["article"]["id"]: row["article"] for row in records}
        assert len(bundled) == len(files) >= 80
        assert set(json.loads(json.loads(before)["payload"])["catalog"]) == {"omniscenda"}
        for lang, heading in (("fr", "Le nom du projet"), ("en", "The project name")):
            view = run("bin/catalogue.php", lang, "read")
            assert view == run("bin/catalogue.php", lang, "read")
            articles = {a["id"]: a for a in view["articles"]}
            assert len(articles) == len(view["articles"]) == len(bundled) + 1
            assert len({a["url"] for a in articles.values()}) == len(articles)
            for key, row in bundled.items():
                current = articles[key]
                assert current["revision"] == row["revision"]
                assert current["lead"] == row["lead"]
                assert len(current["sources"]) == len(row["sources"])
                # Reading also exposes reverse links for related subjects.
                targets = {r["target"] for r in row["relations"]}
                targets.update(k for k, item in bundled.items()
                               if any(r["target"] == key for r in item["relations"]))
                assert {r["target"] for r in current["relations"]} == targets
            article = articles["omniscenda"]
            assert article["url"] == f"/{lang}/wiki/omniscenda"
            assert article["languages"]["title"] == {"lang": lang, "fallback": False}
            assert article["sections"][0]["heading"] == heading
            assert article["facts"][0]["value"] == "OS"
            assert len(article["sources"]) == 5
            def allowed(row):
                policy = row["policy"]
                return not policy["revoked"] and all(policy[use] for use in ("read", "reference", "export"))

            expected = {key for key, row in bundled.items()
                        if allowed(row) and all(allowed(source) for source in row["sources"])}
            exported = run("bin/catalogue.php", lang, "export")["articles"]
            assert expected and expected < bundled.keys()
            assert len(exported) == len(expected)
            assert {row["id"] for row in exported} == expected
            for row in exported:
                original = articles[row["id"]]
                for field in ("revision", "lead", "sections", "sources"):
                    assert row[field] == original[field], (row["id"], field)
        assert state.read_bytes() == before
        # A local withdrawal must invalidate a warm cache even when no native
        # article can be returned by the public projection.
        with sqlite3.connect(home / "application.sqlite") as db:
            ctx = Context(db, home, {"id": "test"}, "D13")
            key = next(k for k, row in bundled.items() if row["title"].startswith("Denali"))
            assert read_origin(ctx, key)["revision"] == bundled[key]["revision"]
            ctx.save("article", key, {"status": "hidden"}, 0)
        after = run("bin/catalogue.php", "en", "read")
        assert after["edition"] != view["edition"]
        assert {a["id"] for a in after["articles"]} == set(articles) - {key}
        assert run("bin/private.php", "project", home / "keys/founder.key")["status"] == "preserved"
        assert state.read_bytes() == before
        print("Project, bundled knowledge, references, replay, withdrawal and export scope passed.")


if __name__ == "__main__":
    main()
