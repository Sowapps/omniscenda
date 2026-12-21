"""Read exact titles with path separators through safe localized wiki routes."""
from pathlib import Path
import runpy
import tempfile
from urllib.parse import urlsplit


reader = runpy.run_path(str(Path(__file__).with_name("v1-reader.py")))
article, store = reader["article"], reader["store"]
invoke, web_get = reader["invoke"], reader["web_get"]


def exercise(home):
    (home / "data").mkdir(mode=0o700)
    (home / "keys").mkdir(mode=0o700)
    key = home / "keys/founder.key"
    key.write_text("a" * 64, encoding="ascii")
    key.chmod(0o600)
    original = article("legacy", "HTTP 3")
    subjects = [original, article("standard", "HTTP/3"), article("syntax", "HTTP/1.1"),
                article("mark", "///"), article("reserved", "2026/12/21")]
    claims = {"byId": {"legacy": "http-3"}}
    store(home, {"catalog": {a["id"]: a for a in subjects}, "pageRegistry": {"fr": claims, "en": claims}})
    for language in ("fr-ca", "en-gb"):
        routes = set()
        for item in subjects:
            hit, = invoke(home, "R01", {"id": item["id"], "lang": language})["hits"]
            path = urlsplit(hit["url"]).path
            assert path.startswith("/" + language[:2] + "/wiki/") and path.count("/") == 3, hit
            assert hit["title"] == item["title"] and path not in routes
            assert not path.endswith("/2026-12-21") and "%2f" not in path.lower()
            if item is original:
                assert path.endswith("/http-3")
            routes.add(path)
            assert item["title"] in web_get(home, hit["url"])
            assert item["title"] in web_get(home, path + "/technical?lang=" + language)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        exercise(Path(directory))
    print("Bilingual article paths preserve titles, prior claims and reserved dates.")
