"""Check late optional and mandatory figure failures in reading and reuse."""
import base64
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
from contextlib import closing
from unittest.mock import patch
import zlib


PAGE = "synthetic-article"
TEXT = "Independent synthetic article text."
FAILURE = "Media utility refused the file or isolation failed."
FRAGMENT = dict(kind="region", revision=1, x=1, y=0, width=1, height=2)
PHP = r"""
spl_autoload_register(static function (string $class): void {
    $prefix = 'App\\PrivateV1\\';
    if (str_starts_with($class, $prefix)) {
        $path = 'src/PrivateV1/' . substr($class, strlen($prefix)) . '.php';
        if (is_file($path)) { require $path; }
    }
});
use App\PrivateV1\PageComposition;
use App\PrivateV1\PagePackage;
use App\PrivateV1\PageResolver;
[$id, $attachment] = json_decode(stream_get_contents(STDIN), true, flags: JSON_THROW_ON_ERROR);
$articles = [$id => ['id' => $id, 'title' => 'Synthetic article', 'lang' => 'en', 'revision' => 1, 'lead' => 'Synthetic lead', 'sections' => [], 'facts' => [], 'relations' => []]];
$catalog = [$id => ['_composition' => $attachment]];
$compositions = PageComposition::prepare($catalog, $articles, [], 'en');
$documents = [$id => $compositions[$id]['document']];
$read = PageResolver::resolve($id, $documents, $articles, [], [], 'en', false, $compositions);
$export = PageResolver::resolve($id, $documents, $articles, [], [], 'en', true, $compositions);
$export['edition'] = 'synthetic-edition';
$assets = array_column($compositions[$id]['figures'], null, 'url');
$package = PagePackage::make([$id => $export], $assets, 'en', $export['edition'], $id);
echo json_encode([$read, $package], JSON_THROW_ON_ERROR);
"""


def png(width, height):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    scanline = b"\x00" + b"\x00\xff\x00" * width
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(scanline * height)) + chunk(b"IEND", b""))


def fixture(home, ctx, assets, composition, raw):
    proof = ctx.save("evidence", "proof", dict(
        status="verified", source="Fictitious register", edition="1", locator="Clause 1",
        digest="a" * 64, custody="retained", upstream=[], authenticated=True,
        rights=dict.fromkeys(("cite", "display", "retain", "redistribute"), True),
    ))
    sha = hashlib.sha256(raw).hexdigest()
    (home / "media").mkdir(mode=0o700)
    (home / "media" / sha).write_bytes(raw)
    terms = dict(license="Synthetic license", evidence=composition.reference(proof),
                 rights=dict.fromkeys(composition.USES, True), validFrom=0, validUntil=900)
    local = ctx.save(assets.KIND, "custody", dict(
        terms, status="authorized", mime="image/png", sha256=sha, size=len(raw),
        dimensions=dict(width=2, height=2), credit={"en": "Fixture Author"}, derivedFrom=None,
    ))
    rendition = dict(terms, id="primary", source=composition.reference(local), fragments=[FRAGMENT])
    composition.handle(ctx, dict(id="asset", revision=0, reason="Synthetic selection", renditions=[rendition]))
    target = ctx.save("composition_target", "proposal", dict(
        status="authorized", purpose="article", pageId=PAGE, subjectId=PAGE,
    ))
    pin = dict(assetId="asset", revision=1, rendition="primary", sha256=sha,
               evidence=terms["evidence"], fragment=FRAGMENT)
    figure = dict(kind="figure", key="diagram", source=dict(provider="media.asset", asset_id="asset"),
                  select=dict(rendition="primary", fragment=FRAGMENT), display=dict(alt={"en": "Synthetic crop"}))
    sibling = dict(figure, key="whole", select=dict(rendition="primary"))
    paragraph = dict(key="intro", kind="paragraph", source=dict(provider="text.localized", values={"en": TEXT}))
    document = dict(schema_version=1, page_id=PAGE, revision=1, purpose="article",
                    subject=dict(provider="knowledge.record", id=PAGE),
                    title=dict(provider="text.localized", values={"en": "Synthetic article"}),
                    body=[paragraph, figure, sibling])
    row = dict(id="proposal", composition=dict(targetRevision=target["revision"], document=document,
                                               media=dict(diagram=pin, whole=dict(pin, fragment=None))))
    return row, figure


def resolve(app, home, projection, omitted, crop, raw):
    result = subprocess.run(
        ["php", "-r", PHP], cwd=app, input=json.dumps([PAGE, projection]), text=True,
        stdout=subprocess.PIPE, check=True, timeout=15,
        env={"PATH": os.defpath, "HOME": str(home), "LC_ALL": "C"},
    )
    read, package = json.loads(result.stdout)
    keys = ["intro", "whole"] if omitted else ["intro", "diagram", "whole"]
    exported, = package["pages"]
    for page in (read, exported):
        assert [node["key"] for node in page["body"]] == keys, page
        assert page["body"][0]["text"] == TEXT, page
    assert projection["omissions"] == ([{"key": "diagram"}] if omitted else []), projection
    assert set(projection["media"]) == set(keys[1:]), projection
    raw_digest = hashlib.sha256(raw).hexdigest()
    crop_digest = hashlib.sha256(crop).hexdigest()
    assert {item["sha256"] for item in package["media"]} == (
        {raw_digest} if omitted else {raw_digest, crop_digest}
    ), package["media"]
    assert {base64.b64decode(item["base64"], validate=True) for item in package["media"]} == (
        {raw} if omitted else {raw, crop}
    ), package["media"]
    assert projection["media"]["whole"]["sha256"] == raw_digest
    if not omitted:
        assert projection["media"]["diagram"]["sha256"] == crop_digest


def exercise(app, home):
    import v1_assets as assets
    import v1_composition as composition
    import v1_pages as pages
    from v1_core import Context, Problem, connect

    crop, raw = png(1, 2), png(2, 2)
    with closing(connect(home)) as db:
        ctx = Context(db, home, {"id": "curator", "kind": "human"}, "C03", "general", 100)
        db.execute("BEGIN IMMEDIATE")
        row, figure = fixture(home, ctx, assets, composition, raw)
        db.commit()
        ctx = Context(db, home, {"id": "synthetic-reader"}, "R02", "general", 100)

        cases = [
            ("optional healthy", False, False, False),
            ("optional failure", False, True, False),
            ("mandatory healthy", True, False, False),
            ("mandatory failure", True, True, True),
            ("default required failure", None, True, True),
        ]
        for label, required, failing, denied in cases:
            if required is None:
                figure.pop("required", None)
            else:
                figure["required"] = required

            def converter(tool, args, data, deadline):
                assert tool == "ffmpeg" and "format=rgba,crop=1:2:1:0:exact=1" in args
                assert data == raw
                if failing:
                    raise Problem(409, FAILURE)
                return crop

            db.execute("BEGIN")
            try:
                for for_export in (False, True):
                    reviewed = composition.reviewed_composition(
                        ctx, row, for_export=for_export, allow_optional_omissions=True,
                        require_current_impact=False,
                    )
                    assert set(reviewed["media"]) == {"whole", "diagram"} and not reviewed["omissions"]
                with patch.object(assets, "media_tool", side_effect=converter) as tool, \
                        patch.object(assets, "probe", return_value={"width": 1, "height": 2}) as probe:
                    projection = None
                    try:
                        projection = pages.project(ctx, row)
                    except Problem as error:
                        assert denied and (error.status, str(error)) == (409, FAILURE), (label, error)
                    else:
                        assert not denied, label
                    tool.assert_called_once()
                    assert probe.call_count == (0 if failing else 1)
                if denied:
                    assert projection is None
                    print(f"{label}: shared read/reuse projection refused (409)")
                else:
                    resolve(app, home, projection, failing, crop, raw)
                    result = ("article and whole sibling retained, crop omitted" if failing
                              else "article and both figures retained")
                    print(f"{label}: reader and page package verified ({result})")
                if failing and required is False:
                    with patch.object(assets, "media_tool", side_effect=converter) as tool:
                        try:
                            assets.projected_assets(ctx, reviewed, for_export=True)
                        except Problem as error:
                            assert (error.status, str(error)) == (409, FAILURE), error
                        else:
                            raise AssertionError("Strict asset projection accepted the failed conversion")
                        tool.assert_called_once()
                    print("strict asset projection: optional conversion failure refused (409)")
            finally:
                db.rollback()


def main():
    app = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(app / "bin"))
    sys.dont_write_bytecode = True
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix="media-fixture-", dir="/tmp") as name:
        exercise(app, Path(name))


if __name__ == "__main__":
    main()
