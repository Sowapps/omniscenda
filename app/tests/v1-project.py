"""Verify the bundled article through the installer and the public reading projection."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / "bin"))
from install import initialize, preflight


def main():
    os.umask(0o077)
    with tempfile.TemporaryDirectory() as work:
        home = Path(work) / "instance"
        php = preflight()

        def run(*args):
            return json.loads(subprocess.check_output(
                [php, *args], env=dict(PATH=os.defpath, OS_PRIVATE_HOME=str(home)),
                cwd=APP, timeout=15))

        assert initialize(php, home)
        for lang, heading in (("fr", "Le nom du projet"), ("en", "The project name")):
            article, = run("bin/catalogue.php", lang, "read")["articles"]
            assert article["url"] == f"/{lang}/wiki/omniscenda"
            assert article["languages"]["title"] == {"lang": lang, "fallback": False}
            assert article["sections"][0]["heading"] == heading
            assert article["facts"][0]["value"] == "OS"
            assert len(article["sources"]) == 5
            assert not run("bin/catalogue.php", lang, "export")["articles"]
        state = home / "data/state.json"
        before = state.read_bytes()
        assert run("bin/private.php", "project", home / "keys/founder.key")["status"] == "preserved"
        assert state.read_bytes() == before
        print("Bilingual article, source references, export scope and replay passed.")


if __name__ == "__main__":
    main()
