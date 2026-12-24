"""Create, verify, and read a portable package of authorized reader articles."""

import argparse
from datetime import date
from contextlib import closing
from decimal import Decimal, InvalidOperation
import hashlib
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import re
import stat
import sys
import unicodedata
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit


FORMAT = "os-reader-package-v2"
LEGACY = "os-reader-package-v1"
LANGUAGES = ("fr", "en")
STATUSES = ("documented", "estimated", "disputed", "unknown")
MAX_BYTES = 64 * 1024 * 1024
SHA256 = re.compile(r"[0-9a-f]{64}")
INLINE_LINK = re.compile(r"\[[^\[\]\r\n]+\]\(([^()\r\n]+)\)")
OMISSIONS = ("relationsAbsent", "relationsOutsideSelection", "sourceRefsAbsent")


class PackageError(ValueError):
    pass


def unique_members(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise PackageError("Duplicate JSON member.")
        result[key] = value
    return result


def reject_constant(_value):
    raise PackageError("Non-finite JSON number.")


def decode(raw):
    try:
        document = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_members,
                              parse_float=Decimal, parse_constant=reject_constant)
        # Reject escaped lone surrogates as well as invalid UTF-8 bytes.
        json.dumps(document, ensure_ascii=False, default=str).encode("utf-8")
        return document
    except PackageError:
        raise
    except (ValueError, InvalidOperation, RecursionError):
        raise PackageError("Invalid UTF-8 JSON.") from None


def encode(value):
    if isinstance(value, dict):
        members = (f"{encode(key)}:{encode(value[key])}" for key in sorted(value))
        return "{" + ",".join(members) + "}"
    if isinstance(value, list):
        return "[" + ",".join(map(encode, value)) + "]"
    if isinstance(value, Decimal):
        number = str(value)
        # Retain the decimal type when the exponent happens to be zero.
        return number if "." in number or "E" in number else number + "E+0"
    return json.dumps(value, ensure_ascii=True, allow_nan=False)


def json_bytes(value):
    return encode(value).encode("ascii")


def digest(value):
    return hashlib.sha256(json_bytes(value)).hexdigest()


def check_object(value, fields, label):
    if not isinstance(value, dict) or value.keys() != set(fields.split()):
        raise PackageError(f"Unexpected fields in {label}.")


def check_text(obj, fields, *, nonempty=False):
    for field in fields.split():
        if not isinstance(obj[field], str) or (nonempty and not obj[field].strip()):
            raise PackageError(f"Invalid text field: {field}.")
        if field == "attribution" and not any(
            unicodedata.category(c)[0] in "LN" and ord(c) not in (0x115F, 0x1160, 0x3164, 0xFFA0)
            for c in obj[field]
        ):
            raise PackageError("Invalid attribution.")


def check_list(value, label):
    if not isinstance(value, list):
        raise PackageError(f"Expected a list for {label}.")
    return value


def check_refs(item):
    if any(not isinstance(ref, str) or not ref.strip()
           for ref in check_list(item["refs"], "refs")):
        raise PackageError("Invalid source reference.")


def check_article(article, version):
    extras = " languages" if isinstance(article, dict) and "languages" in article else ""
    credited = version == FORMAT or (isinstance(article, dict) and "attribution" in article)
    if credited:
        if not extras:
            raise PackageError("Missing language metadata.")
        extras += " attribution"
    check_object(article, "id slug title type lang revision lead sections facts sources relations" + extras,
                 "article")
    if extras:
        if credited:
            check_text(article, "attribution", nonempty=True)
        languages = article["languages"]
        check_object(languages, "title lead", "language metadata")
        for field in languages.values():
            check_object(field, "lang fallback", "field language")
            if not isinstance(field["lang"], str) or type(field["fallback"]) is not bool:
                raise PackageError("Invalid language fallback.")
    check_text(article, "id slug title type", nonempty=True)
    check_text(article, "lead")
    if article["lang"] not in LANGUAGES:
        raise PackageError("Invalid article language.")
    if type(article["revision"]) is not int or article["revision"] < 1:
        raise PackageError("Invalid article revision.")

    for section in check_list(article["sections"], "sections"):
        extra = " headingLang textLang" if extras else ""
        check_object(section, "heading text refs" + extra, "section")
        if extras:
            check_text(section, extra, nonempty=True)
        check_text(section, "heading text")
        check_refs(section)
    for fact in check_list(article["facts"], "facts"):
        hint = " presentation" if isinstance(fact, dict) and "presentation" in fact else ""
        check_object(fact, "label value status reason refs" + hint, "fact")
        if hint and fact["presentation"] not in ("year", "release"):
            raise PackageError("Invalid date presentation.")
        check_text(fact, "label reason")
        value = fact["value"]
        iso = isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value)
        if iso and version == FORMAT:
            try:
                date.fromisoformat(value)
            except ValueError:
                raise PackageError("Invalid calendar date.") from None
        if hint and (fact["status"] != "documented" or
                     (fact["presentation"] == "release" and not iso) or
                     (fact["presentation"] == "year" and (type(value) is not int or not 1000 <= value <= 9999))):
            raise PackageError("Date does not match its presentation.")
        if (fact["status"] not in STATUSES or type(value) not in (str, int, Decimal, bool, type(None))
                or (fact["status"] == "unknown") != (value is None)):
            raise PackageError("Invalid fact status or value.")
        check_refs(fact)
    for source in check_list(article["sources"], "sources"):
        check_object(source, "id title url locator" + (" attribution" if credited else ""), "source")
        if credited:
            check_text(source, "attribution", nonempty=True)
        check_text(source, "id", nonempty=True)
        check_text(source, "title url locator")
    source_ids = {source["id"] for source in article["sources"]}
    if len(source_ids) != len(article["sources"]):
        raise PackageError("Duplicate source ID within an article.")
    for relation in check_list(article["relations"], "relations"):
        check_object(relation, "kind target label" + (" type" if extras else ""), "relation")
        if extras:
            check_text(relation, "type", nonempty=True)
        check_text(relation, "kind target", nonempty=True)
        check_text(relation, "label")


def index_articles(articles, version=FORMAT):
    by_id = {}
    for article in check_list(articles, "articles"):
        check_article(article, version)
        if article["id"] in by_id:
            raise PackageError("Duplicate article ID in the language projection.")
        by_id[article["id"]] = article
    return by_id


def base_address(origin):
    url = urlsplit(origin)
    if (url.scheme != "http" or url.hostname not in ("127.0.0.1", "::1")
            or not url.port or url.path or url.query or url.fragment
            or url.username is not None or url.password is not None):
        raise PackageError("Use an HTTP origin with a numeric loopback address and explicit port.")
    return url.hostname, url.port


def fetch_projection(address, language):
    with closing(HTTPConnection(*address, timeout=5)) as connection:
        connection.request("GET", f"/api/reader/package?lang={language}", headers={
            "Accept": "application/json", "Cache-Control": "no-cache",
        })
        with connection.getresponse() as response:
            if response.status != 200:
                raise PackageError(f"Package endpoint returned HTTP {response.status}.")
            length = response.getheader("Content-Length")
            if length is not None:
                if not length.isdecimal():
                    raise PackageError("Package projection has an invalid HTTP content length.")
                length = int(length)
                if length > MAX_BYTES:
                    raise PackageError("Package projection exceeds the size limit.")
            raw = response.read(MAX_BYTES + 1)
            if length is not None and length != len(raw):
                raise PackageError("Package projection has an inconsistent HTTP content length.")
    if len(raw) > MAX_BYTES:
        raise PackageError("Package projection exceeds the size limit.")
    projection = decode(raw)
    check_object(projection, "lang articles", "package projection")
    if projection["lang"] != language:
        raise PackageError("Package projection language differs from the request.")
    return projection


def strip_unavailable_links(text, targets):
    # A line break also prevents adjoining text from forming a new link token.
    return INLINE_LINK.sub(lambda match: match[0] if match[1] in targets else "\n", text)


def retain_dependencies(article, authorized_ids, selected_ids):
    omitted = dict.fromkeys(OMISSIONS, 0)
    source_ids = {source["id"] for source in article["sources"]}
    relations = []
    for relation in article["relations"]:
        target = relation["target"]
        if target in selected_ids:
            relations.append(relation)
        elif target in authorized_ids:
            omitted["relationsOutsideSelection"] += 1
        else:
            omitted["relationsAbsent"] += 1
    targets = {relation["target"] for relation in relations}
    retained = {**article, "relations": relations,
                "lead": strip_unavailable_links(article["lead"], targets)}
    for field in ("sections", "facts"):
        retained[field] = []
        for item in article[field]:
            missing = sum(ref not in source_ids for ref in item["refs"])
            if missing:
                omitted["sourceRefsAbsent"] += missing
                continue
            entry = item
            if field == "sections":
                entry = {**item, "text": strip_unavailable_links(item["text"], targets)}
            retained[field].append(entry)
    return retained, omitted


def build_package(projection, ids):
    authorized = index_articles(projection["articles"])
    selected = set(authorized) if not ids else set(ids)
    if ids and len(selected) != len(ids):
        raise PackageError("Select each article ID at most once.")
    if not selected <= authorized.keys():
        raise PackageError("One or more selected IDs are unavailable in the export projection.")

    articles = []
    inventory = {}
    for article_id in sorted(selected):
        article, omitted = retain_dependencies(authorized[article_id], authorized.keys(), selected)
        articles.append(article)
        inventory[article_id] = {"sha256": digest(article), "omitted": omitted}
    payload = {"format": FORMAT, "lang": projection["lang"],
               "selection": "partial" if ids else "full", "articles": articles, "inventory": inventory}
    return {**payload, "sha256": digest(payload)}


def write_new_file(path, data):
    staged = None
    try:
        with NamedTemporaryFile(dir=path.parent, prefix=".os-package-", delete=False) as stream:
            staged = Path(stream.name)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(staged, path)
    except FileExistsError:
        raise PackageError("Output file already exists.") from None
    finally:
        if staged is not None:
            staged.unlink()


def create(args):
    address = base_address(args.origin)
    projection = fetch_projection(address, args.lang)
    package = build_package(projection, args.id)
    data = json_bytes(package) + b"\n"
    if len(data) > MAX_BYTES:
        raise PackageError("Generated package exceeds the size limit.")
    current = fetch_projection(address, args.lang)
    if digest(current) != digest(projection):
        raise PackageError("Authorized projection changed during export. No package was published.")
    write_new_file(args.output, data)


def verify(path, expected):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NONBLOCK), "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise PackageError("Package must be a regular file.")
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise PackageError("Package exceeds the size limit.")
    if expected is not None and hashlib.sha256(raw).hexdigest() != expected:
        raise PackageError("File SHA-256 differs from the expected digest.")

    package = decode(raw)
    check_object(package, "format lang selection articles inventory sha256", "package")
    if (package["format"] not in (FORMAT, LEGACY) or package["lang"] not in LANGUAGES
            or package["selection"] not in ("full", "partial")):
        raise PackageError("Unsupported package format, language, or selection.")
    checksum = package.pop("sha256")
    if digest(package) != checksum:
        raise PackageError("Package SHA-256 mismatch.")

    articles = index_articles(package["articles"], package["format"])
    if package["format"] == LEGACY:
        print("Legacy v1 archive may lack explicit attribution. Review terms before reuse.", file=sys.stderr)
    inventory = package["inventory"]
    full = package["selection"] == "full"
    if (not isinstance(inventory, dict) or inventory.keys() != articles.keys()
            or list(articles) != sorted(articles) or (not full and not articles)):
        raise PackageError("Article IDs and inventory do not agree with the selection.")
    for article_id, article in articles.items():
        entry = inventory[article_id]
        check_object(entry, "sha256 omitted", "inventory entry")
        check_object(entry["omitted"], " ".join(OMISSIONS), "omission counts")
        if any(type(count) is not int or count < 0 for count in entry["omitted"].values()):
            raise PackageError("Invalid omission count.")
        if full and entry["omitted"]["relationsOutsideSelection"]:
            raise PackageError("A full package cannot have relations outside the selection.")
        if entry["sha256"] != digest(article):
            raise PackageError("Article SHA-256 mismatch.")
        retained, _ = retain_dependencies(article, articles, articles)
        if retained != article:
            raise PackageError("Package contains references to unavailable dependencies.")
    return package


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from storage_path import storage_path

    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    creation = commands.add_parser("create", allow_abbrev=False, help="export from the isolated reader")
    creation.add_argument("--origin", required=True, help="HTTP loopback origin with a port")
    creation.add_argument("--lang", required=True, choices=LANGUAGES)
    creation.add_argument("--id", action="append", help="select an article ID (repeatable)")
    creation.add_argument("output", type=Path)
    for name in ("verify", "restore"):
        command = commands.add_parser(name, allow_abbrev=False)
        command.add_argument("package", type=Path)
        command.add_argument("--expect-sha256", help="trusted file SHA-256 in lowercase hex")

    args = parser.parse_args()
    try:
        if args.command == "create":
            args.output = storage_path(args.output, relative=True)
            create(args)
        else:
            if args.expect_sha256 is not None and not SHA256.fullmatch(args.expect_sha256):
                raise PackageError("Expected SHA-256 must contain 64 lowercase hex digits.")
            package = verify(storage_path(args.package, relative=True), args.expect_sha256)
            if args.command == "restore":
                projection = {"lang": package["lang"], "articles": package["articles"]}
                sys.stdout.buffer.write(json_bytes(projection) + b"\n")
            else:
                print(f"Verified {len(package['articles'])} article(s).")
    except PackageError as exc:
        print(f"package: {exc}", file=sys.stderr)
        return 1
    except (OSError, HTTPException, ValueError, RecursionError):
        print("package: Could not complete the operation with the supplied input.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
