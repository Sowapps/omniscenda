"""A package read from its file gives the very answer of a package held in memory, and refuses the same faults. No private instance, no network."""
import base64
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import random
import resource
import subprocess as sp
import sys
import tempfile
import unittest

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / "bin"))
import large_json
import v1_reader
from v1_core import Problem

checker = v1_reader.checker()


def package(count=40, media=True):
    """A whole edition in the form of a real export, with quotes, escapes and one image."""
    image = b"\x89PNG" + bytes(range(256))
    entry = dict(asset_id="a", revision=1, url="/media/a", mime="image/png", size=len(image), sha256=hashlib.sha256(image).hexdigest(), base64=base64.b64encode(image).decode())
    pages = []
    for n in range(count):
        body = [dict(key="introduction", kind="paragraph", text=f'Un « lac » n° {n}, dit "le \\ grand" {{[]}} :\n\t{n / 7}', lang="fr", refs=["s1"]),
                dict(key="facts", kind="facts", items=[dict(title="Altitude", value=n * 1.5, refs=["s1"]), dict(title="Date", value=None, status="unknown")], children=[dict(key="deep", kind="section", heading="É\u2028")])]
        credits = []
        if media and n == 3:
            body.append(dict(key="figure", kind="figure", media=dict(asset_id="a", revision=1, url="/media/a", mime="image/png", alt="", caption="", credit="Auteur", languages=dict(alt=None, caption=None, credit="fr"))))
            credits = ["Auteur"]
        pages.append(dict(id=f"page-{n}", title=f"Page {n}", lang="fr", subject_id=None, revision=1, body=body, credits=credits, edition="e", parents=[dict(id="page-0", title="Page 0", anchor="deep")], technical=None,
                          sources=[dict(id="s1", title="Une source", url="https://a.example", locator="", attribution="Une source")]))
    made = dict(schema_version=2, lang="fr", edition="e", selection=dict(scope="edition", page_id=None, node_path=[]), pages=pages, media=[entry] if media else [],
                omissions=[dict(page_id="page-5", node_key="deep", reason="media_unavailable")] if count > 5 else [])
    return sealed(made)


def sealed(made):
    fields = {key: made[key] for key in ("schema_version", "lang", "edition", "selection", "pages", "media", "omissions")}
    return fields | dict(manifest=dict(pages=[dict(id=p["id"], revision=p["revision"], source_ids=[s["id"] for s in p["sources"]]) for p in made["pages"]],
                                       media=[{key: m[key] for key in ("url", "size", "sha256")} for m in made["media"]], sha256=checker.checksum(fields)))


def read(text):
    with tempfile.TemporaryFile() as given:
        given.write(text if isinstance(text, bytes) else text.encode())
        given.flush()
        out = io.StringIO()
        v1_reader.verify_file(given, out)
        return json.loads(out.getvalue())


class LargePackage(unittest.TestCase):
    def test_the_same_answer_from_a_file(self):
        for made in (package(), package(1, False), package(9)):
            for indent in (None, 2):
                request = dict(package=made, expectedDigest=made["manifest"]["sha256"].upper())
                self.assertEqual(read(json.dumps(request, indent=indent, ensure_ascii=bool(indent))), v1_reader.verify(deepcopy(request)))
        for form in (dict(), dict(ensure_ascii=False), dict(indent=1)):
            self.assertEqual(read(json.dumps(dict(package=json.dumps(package(), **form)), ensure_ascii=not form)), v1_reader.verify(dict(package=package())))  # A package given as a text.
        # The form of a whole export of the application, then a selection of two pages.
        pages = [sealed(dict(package(4), selection=dict(scope="page", page_id=f"page-{n}", node_path=[]), pages=package(4)["pages"][n:n + 1], media=[], omissions=[])) for n in (0, 1)]
        for members in ([package()], pages):
            export = dict(version=1, edition="e", lang="fr", packages=members)
            export["sha256"] = v1_reader.digest(export)
            answer = read(json.dumps(dict(package=export, expectedDigest=export["sha256"])))
            self.assertEqual(answer, v1_reader.verify(dict(package=deepcopy(export))))
            self.assertEqual(len(answer["reports"]), len(members))
            for wrong in (dict(export, lang="en"), dict(export, packages=members * 17), dict(export, sha256="0" * 64), dict(export, packages=[])):
                with self.assertRaises((Problem, ValueError)):
                    read(json.dumps(dict(package=wrong)))

    def test_the_same_refusals(self):
        whole = package()

        def broken(change, seal=False):
            made = deepcopy(whole)
            change(made)
            return dict(package=sealed(made) if seal else made)
        cases = [broken(lambda p: p["pages"][7].update(title="Autre")), broken(lambda p: p["pages"].pop()), broken(lambda p: p["pages"][7].update(sources=[]), True),
                 broken(lambda p: p["pages"][7].update(id="page-6"), True), broken(lambda p: p["media"][0].update(size=3), True), broken(lambda p: p.update(omissions=[dict(page_id="page-5", node_key="absent", reason="media_unavailable")]), True),
                 broken(lambda p: p.update(omissions=[dict(page_id="page-3", node_key="figure", reason="media_unavailable")]), True), broken(lambda p: p.update(omissions=p["omissions"] * 2), True),
                 broken(lambda p: p["pages"][9].update(extra=1), True), broken(lambda p: p["pages"][3]["body"].pop(), True), dict(package=whole, expectedDigest="0" * 64), dict(package=whole, expectedDigest="x"), broken(lambda p: p.pop("media"))]
        for number, request in enumerate(cases):
            with self.assertRaises(Problem) as one:
                v1_reader.verify(deepcopy(request))
            with self.assertRaises(Problem, msg=str(number)) as other:
                read(json.dumps(request))
            self.assertEqual(str(one.exception), str(other.exception), number)

    def test_a_file_goes_through_the_doors_of_a_request(self):
        from types import SimpleNamespace
        made = package(2, False)
        for fields in (dict(lang="xx", language="fr"), dict(lang="xx"), dict(language="de"), dict(other=1), dict(lang=3), dict(lang="fr", language="fr"), dict(lang="EN-gb")):
            request, answers = dict(package=made, **fields), []
            for ask in (lambda: v1_reader.handle(SimpleNamespace(op="R12"), deepcopy(request)), lambda: read(json.dumps(request))):
                try:
                    answers.append(ask())
                except Problem as error:
                    answers.append(str(error))
            self.assertEqual(answers[0], answers[1], fields)

    def test_the_console_takes_a_pipe_and_the_inventory_leaves_page_by_page(self):
        made = package(7)
        for text, code in ((json.dumps(dict(package=made)), 0), (json.dumps(dict(package=made, expectedDigest="0" * 64)), 1), ("{", 1), ("", 1)):
            done = sp.run(["php", str(APP / "bin/console"), "export:verify"], input=text, capture_output=True, text=True)
            self.assertEqual(done.returncode, code, done.stderr)
            answer = json.loads(done.stderr if code else done.stdout)
            self.assertEqual(answer if not code else list(answer), v1_reader.verify(dict(package=deepcopy(made))) if not code else ["error"])
        with tempfile.TemporaryDirectory() as folder:
            for one in (made, sealed(dict(made, pages=[], media=[], omissions=[]))):
                Path(folder, "package.json").write_text(json.dumps(one))
                done = sp.run([sys.executable, "-IB", str(APP / "bin/page-package.py"), folder + "/package.json", "--inventory"], capture_output=True, text=True, check=True)
                self.assertEqual(done.stdout, json.dumps(checker.inventory(deepcopy(one)), indent=2) + "\n")

    def test_a_damaged_document_is_refused(self):
        text = json.dumps(dict(package=package(6)))
        damaged = [text[:-1], text[:-40], text + "x", text.replace('"pages": [', '"pages": [,', 1), text.replace("}, {", "} {", 1), text.replace('"lang": "fr"', '"lang": "fr", "lang": "fr"', 1), text.replace("null", "nul", 1),
                   text.replace('"revision": 1', '"revision": NaN', 1), "", "[]", "{}", '{"package": 1}', "{\"package\"", text.replace('"schema_version": 2', '"schema_version": 2, "pages": []', 1), text.encode()[:300] + b"\xff" + text.encode()[301:]]
        for number, document in enumerate(damaged):
            with self.assertRaises((Problem, ValueError), msg=str(number)):
                read(document)

    def test_random_documents_are_cut_as_json_reads_them(self):
        rng = random.Random(5)

        def value(depth=0):
            kind = rng.randrange(7 if depth < 3 else 5)
            if kind > 4:
                return [value(depth + 1) for _ in range(rng.randint(0, 3))] if kind == 5 else {str(n): value(depth + 1) for n in range(rng.randint(0, 3))}
            return [rng.random() * 10 ** rng.randint(-9, 9), rng.randint(-9, 9 ** 9), "".join(rng.choices('ab"\\/{}[],:é\u2028😀\n', k=rng.randint(0, 9))), None, True][kind]
        for _ in range(300):
            document = dict(a=value(), pages=[value() for _ in range(rng.randint(0, 4))], b=dict(media=[value()], c=value()))
            with tempfile.TemporaryFile() as given:
                given.write(json.dumps(document, ensure_ascii=rng.random() < .5, indent=rng.choice((None, 1))).encode())
                given.flush()
                found = large_json.Reader(given).document(inner=("b",), arrays=("pages", "media"))
                self.assertEqual(dict(found, pages=list(found["pages"]), b=dict(found["b"], media=list(found["b"]["media"]))), document)

    def test_the_memory_does_not_follow_the_package(self):
        made = package(2, False)
        page, large = made["pages"][1], dict(made, pages=[])
        text = "Un passage assez long pour peser. " * 1500
        for n in range(900):
            large["pages"].append(dict(page, id=f"page-{n}", parents=[], body=[dict(key="introduction", kind="paragraph", text=text + str(n), refs=["s1"])]))
        large["omissions"] = []
        with tempfile.TemporaryDirectory() as folder:
            path, plain = Path(folder, "request.json"), Path(folder, "package.json")
            large = sealed(large)
            plain.write_text(json.dumps(large))
            size = plain.stat().st_size >> 20
            self.assertGreater(size, 40)
            code = "import resource, subprocess, sys; subprocess.run([sys.executable, '-IB', *sys.argv[2:]], stdin=open(sys.argv[1]), stdout=subprocess.DEVNULL, check=True); print(resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss // 1024)"
            for request, command in ((dict(package=large), ["v1_reader.py", "--verify"]), (dict(package=json.dumps(large)), ["v1_reader.py", "--verify"]), (None, ["page-package.py", str(plain)]), (None, ["page-package.py", str(plain), "--render"]), (None, ["page-package.py", str(plain), "--inventory"])):
                path.write_text(json.dumps(request))
                used = int(sp.run([sys.executable, "-c", code, str(path), str(APP / "bin" / command[0]), *command[1:]], capture_output=True, text=True, check=True).stdout)
                self.assertLess(used, 60, f"{used} MiB for a package of {size} MiB: {command}")


if __name__ == "__main__":
    unittest.main()
