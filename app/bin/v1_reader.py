"""Public reading operations and local verification of JSON reuse packages."""
import argparse
import base64
import binascii
from collections import defaultdict, deque
from datetime import date
import hashlib
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent))
from v1_core import catalogue_env, Problem, canonical, digest, require  # noqa: E402

HEX = re.compile(r"[0-9a-f]{64}")
SUBJECT = re.compile(r"[A-Za-z0-9-]{1,128}")
PACKAGE_CHECKER = Path(__file__).with_name("page-package.py")
FIELDS = {
    "R01": "id q text snapshot limit cursor",
    "R02": "id snapshot depth maxDepth",
    "R03": "id snapshot",
    "R04": "id target snapshot role direction depth bound",
    "R05": "snapshot scope targets node format schema",
    "R06": "scope date cursor",
    "R07": "id period fromDate toDate",
    "R08": "id revision",
    "R09": "id from to",
    "R10": "id revision depth",
    "R11": "id edition use intendedUse",
    "R12": "package expectedDigest",
    "R13": "id cursor",
}


def string(data, key, *, maximum=512, minimum=1):
    value = data.get(key)
    require(isinstance(value, str) and minimum <= len(value) <= maximum
            and not re.search(r"[\x00-\x1f\x7f]", value), f"Invalid {key}.")
    return value


def choice(data, key, options, default=None):
    value = data.get(key, default)
    require(value in options, f"Invalid {key}.")
    return value


def number(data, key, low, high, default=None):
    value = data.get(key, default)
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,16}", value):
        value = int(value)
    require(type(value) is int and low <= value <= high, f"Invalid {key}.")
    return value


def subject(value):
    require(isinstance(value, str) and SUBJECT.fullmatch(value), "Invalid knowledge identifier.")
    return value


def sha(value):
    require(isinstance(value, str) and HEX.fullmatch(value), "Invalid SHA-256.")
    return value


def alias(data, left, right, default=None):
    require(left not in data or right not in data or data[left] == data[right], "Conflicting parameters.")
    return data.get(left, data.get(right, default))


def iso_day(value):
    require(isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value),
            "Use an ISO date.")
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise Problem(400, "Invalid date.") from None


def bridge(ctx, lang, op, **fields):
    try:
        proc = subprocess.run(
            ["php", str(Path(__file__).with_name("history.php"))],
            input=canonical(dict(fields, lang=lang, op=op)).encode(),
            env=catalogue_env(ctx.home),
            capture_output=True, timeout=16, check=True,
        )
        envelope = json.loads(proc.stdout)
        if "result" in envelope and isinstance(envelope["result"], dict):
            return envelope["result"]
        status = envelope["status"]
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        status = 503
    raise Problem(status if status in (400, 404, 409) else 503, {
        400: "Invalid reading request.",
        404: "Reading selection unavailable.",
        409: "Reading selection changed.",
    }.get(status, "Reading projection unavailable."))


def check_snapshot(data, edition):
    if data.get("snapshot", "current") != "current":
        require(sha(data["snapshot"]) == edition, "Snapshot unavailable. Restart with the current snapshot.", 409)


def search(ctx, data, lang):
    query = alias(data, "q", "text")
    require(("id" in data) != (query is not None), "Select text or an identifier.")
    lookup = {"id": subject(data["id"])} if "id" in data else {"q": string({"q": query}, "q", minimum=0)}
    limit = number(data, "limit", 1, 50, 20)
    binding = digest([lang, lookup])
    offset = 0
    cursor_edition = None
    if "cursor" in data:
        cursor = string(data, "cursor", maximum=143).split("-")
        require(len(cursor) == 3, "Invalid search cursor.")
        cursor_edition = sha(cursor[0])
        offset = number({"cursor": cursor[2]}, "cursor", 1, 999_999_999)
    result = bridge(ctx, lang, "search", **lookup, offset=offset, limit=limit)
    binding = digest([lang, lookup, limit])
    if "comparison" in result:
        parsed = {k: v for k, v in result["comparison"].items() if k != "comparable"}
        binding = digest([lang, "comparison", parsed, limit])
    if cursor_edition is not None:
        require(sha(cursor[1]) == binding, "Invalid search cursor.")
    edition = result["edition"]
    check_snapshot(data, edition)
    require(cursor_edition is None or cursor_edition == edition, "Search snapshot changed. Restart the search.", 409)
    end = offset + len(result["hits"])
    details = {k: result[k] for k in ("comparison", "choices", "comparisonExplanations") if k in result}
    return {**details, "snapshot": edition, "hits": result["hits"], "total": result["total"],
            "next": f"{edition}-{binding}-{end}" if result["total"] > end else None}


def article_index(view):
    return {article["id"]: article for article in view["articles"]}


def citation_key(article, revision, source_id):
    key = f"{article}:{revision}:{quote(source_id, safe='')}"
    if re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", key):
        return key
    return "citation-" + hashlib.sha256(key.encode()).hexdigest()


def walk(view, start, direction, role, depth, bound):
    index = article_index(view)
    require(start in index, "Article unavailable.", 404)
    neighbours = defaultdict(list)
    for edge in view["edges"]:
        if role and edge["kind"] != role:
            continue
        if direction != "in":
            neighbours[edge["source"]].append((edge["target"], edge))
        if direction != "out":
            neighbours[edge["target"]].append((edge["source"], edge))

    reached = {start: 0}
    pending = deque([start])
    edges = {}
    limited = False
    while pending:
        source = pending.popleft()
        for target, edge in neighbours[source]:
            if target == source:
                continue
            if target not in reached:
                if reached[source] == depth or len(reached) == bound:
                    limited = True
                    continue
                reached[target] = reached[source] + 1
                pending.append(target)
            key = edge["source"], edge["kind"], edge["target"]
            # The edge budget is independent of possible duplicate paths.
            if key not in edges and len(edges) == bound * 4:
                limited = True
                continue
            edges.setdefault(key, edge)
    nodes = [
        {key: index[identifier][key] for key in ("id", "title", "type", "revision")} | {"depth": level}
        for identifier, level in reached.items()
    ]
    return {"snapshot": view["edition"], "nodes": nodes, "edges": list(edges.values()), "limited": limited}


def show(ctx, data, lang):
    target = subject(data.get("id"))
    depth = number({"depth": alias(data, "depth", "maxDepth", 0)}, "depth", 0, 3)
    view = bridge(ctx, lang, "article", id=target)
    check_snapshot(data, view["edition"])
    article = view["article"]
    require(article is not None, "Article unavailable.", 404)
    article = dict(article, sources=[
        dict(ref, citationId=citation_key(target, article["revision"], ref["id"]))
        for ref in article["sources"]
    ])
    result = {"snapshot": view["edition"], "article": article, "revision": article["revision"],
              "coverage": "visible-fields", "stub": not (article["sections"] or article["facts"])}
    if depth:
        current = bridge(ctx, lang, "graph")
        check_snapshot({"snapshot": view["edition"]}, current["edition"])
        result["context"] = walk(current, target, "both", None, depth, 50)
    return result


def traverse(ctx, data, lang):
    target = subject(alias(data, "id", "target"))
    depth = number(data, "depth", 0, 6, 1)
    bound = number(data, "bound", 1, 100, 30)
    direction = choice(data, "direction", ("in", "out", "both"), "both")
    role = string(data, "role", maximum=64) if "role" in data else None
    view = bridge(ctx, lang, "graph")
    check_snapshot(data, view["edition"])
    return walk(view, target, direction, role, depth, bound)


def snapshots(ctx, data, lang):
    scope = choice(data, "scope", ("current", "general"), "general")
    selected = iso_day(data["date"]) if "date" in data else None
    view = bridge(ctx, lang, "timeline" if scope == "general" else "edition")
    edition = view["edition"]
    entries = [] if selected else [{"id": edition, "lang": lang, "current": True}]
    for day, revisions in sorted(view.get("days", {}).items(), reverse=True):
        if selected and selected.isoformat() != day:
            continue
        entries.append({"id": digest([lang, day, revisions]), "date": day, "lang": lang,
                        "current": False, "revisions": revisions})
    signature = digest([scope, lang, data.get("date"), edition, entries])
    start = 0
    if "cursor" in data:
        token = string(data, "cursor").split("-")
        require(len(token) == 2 and token[0] == signature, "Snapshot list changed.", 409)
        start = number({"offset": token[1]}, "offset", 1, len(entries)-1)
    return {"scope": scope, "items": entries[start:start+20],
            "default": edition if not selected else None, "dateCoverage": "recorded",
            "next": f"{signature}-{start+20}" if start+20 < len(entries) else None}


def revision_value(data, key):
    return number(data, key, 1, 9_999_999_999_999_999)


def history(ctx, data, lang):
    target = subject(data.get("id"))
    if ctx.op == "R07":
        period = data.get("period", {})
        if isinstance(period, str):
            require(bool(re.fullmatch(r"[0-9-]{10}/[0-9-]{10}", period)), "Invalid period.")
            period = dict(zip(("fromDate", "toDate"), period.split("/")))
        require(isinstance(period, dict) and period.keys() <= {"fromDate", "toDate"}, "Invalid period.")
        require(not (period.keys() & data.keys()), "Send one form of the date range.")
        lower = period.get("fromDate", data.get("fromDate"))
        upper = period.get("toDate", data.get("toDate"))
        start = iso_day(lower) if lower is not None else date.min
        end = iso_day(upper) if upper is not None else date.max
        require(start <= end, "Invalid period.")
        raw = bridge(ctx, lang, "history", id=target)
        items = []
        undated = False
        for revision in raw["revisions"]:
            at = raw["dates"].get(str(revision))
            undated = undated or not at
            if (lower is None and upper is None) or (at and start <= iso_day(at[:10]) <= end):
                items.append({"revision": revision, "at": at, "decisionLinks": []})
        return {"id": target, "current": raw["current"], "revisions": items,
                "dateCoverageIncomplete": undated}
    if ctx.op == "R08":
        revision = revision_value(data, "revision")
        raw = bridge(ctx, lang, "history", id=target, **{"from": revision, "to": revision})
        return {"id": target, "revision": revision, "article": raw["article"], "coverage": "visible-fields"}
    if ctx.op == "R09":
        raw = bridge(ctx, lang, "history", id=target, **{"from": revision_value(data, "from"),
                                                       "to": revision_value(data, "to")})
        return {key: raw[key] for key in ("id", "from", "to", "changes", "comparisonOmitted")}

    depth = number(data, "depth", 0, 6, 1)
    request = {"to": revision_value(data, "revision"), "toHead": True} if "revision" in data else {}
    raw = bridge(ctx, lang, "history", id=target, **request)
    result = {key: raw[key] for key in ("id", "from", "to", "impactIncomplete")}
    result["views"] = raw["impact"] if depth else []
    if depth:
        graph = bridge(ctx, lang, "graph")
        affected = walk(graph, target, "in", None, depth, 100)
        result["currentDependants"] = affected["nodes"][1:]
        head = article_index(graph)[target]["revision"]
        require(head == raw["current"], "Reading selection changed. Retry the request.", 409)
        result["impactIncomplete"] |= affected["limited"] or raw["from"] is None or depth > 1
    return result


def citation(ctx, data, lang):
    target = string(data, "id", maximum=512)
    # Do not silently substitute the current citation for a historical snapshot.
    edition = bridge(ctx, lang, "edition")["edition"]
    check_snapshot(data, edition)
    result = bridge(ctx, lang, "citation", id=target)
    require(bridge(ctx, lang, "edition")["edition"] == edition, "Reading selection changed. Retry the request.", 409)
    return dict(result, snapshot=edition)


def source(ctx, data, lang):
    target = sha(data.get("id"))
    edition = string(data, "edition")
    if edition != "unknown":
        sha(edition)
    use = choice({"use": alias(data, "use", "intendedUse", "read")}, "use",
                 ("read", "reference", "quote", "export"))
    result = bridge(ctx, lang, "source", id=target)
    require((result["edition"] or "unknown") == edition, "Source edition unavailable.", 404)
    return dict(result, intendedUse=use, useAllowed=use in result["uses"])


def export_selection(data):
    scope = choice(data, "scope", ("edition", "selection"), "selection")
    if scope == "edition":
        require("targets" not in data and "node" not in data, "A full edition has no target selector.")
        return [None], None
    targets = data.get("targets")
    require(isinstance(targets, list) and 1 <= len(targets) <= 16, "Select 1–16 distinct targets.")
    targets = [subject(target) for target in targets]
    require(len(set(targets)) == len(targets), "Select distinct targets.")
    if "node" not in data:
        return targets, None
    require(len(targets) == 1, "An extract requires one target.")
    return targets, string(data, "node")


class Written:
    """An answer whose pages stand on the disk. Its bytes are those of its canonical form."""

    def __init__(self, before, pages, after):
        self.before, self.pages, self.after = before, pages, after

    def write(self, out):
        out.write(self.before)
        self.pages.seek(0)
        shutil.copyfileobj(self.pages, out)
        out.write(self.after)


def whole(ctx, data, lang, schema):
    """Export the whole edition with one page in memory at a time."""
    pages = tempfile.TemporaryFile()
    proc = subprocess.Popen(["php", str(Path(__file__).with_name("history.php"))], env=catalogue_env(ctx.home),
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    late = threading.Timer(60, proc.kill)
    late.start()
    head, tail = None, None
    try:
        with proc:
            proc.stdin.write(canonical(dict(op="export", lang=lang, targets=[None], schema=schema)).encode())
            proc.stdin.close()
            for line in proc.stdout:
                if line.startswith(b'{"status"'):
                    status = json.loads(line)["status"]
                    require(status not in (404, 409), "Reading selection changed." if status == 409 else "Reading selection unavailable.", status)
                    break
                if head is None:
                    head = json.loads(line + b"]}")
                    check_snapshot(data, head["edition"])
                elif line.startswith(b"],"):
                    tail = json.loads(b"{" + line[2:])
                else:
                    pages.write((b"," if pages.tell() else b"") + canonical(json.loads(line.lstrip(b","))).encode())
    except (OSError, ValueError, KeyError):
        tail = None
    finally:
        late.cancel()
    if proc.returncode or tail is None:
        raise Problem(503, "Reading projection unavailable.")
    package = {name: value for name, value in (head | tail).items() if name != "pages"}
    # The members of the canonical form stand in the order of their names.
    before = (canonical({"edition": head["edition"], "lang": lang})[:-1] + ',"packages":['
              + canonical({name: value for name, value in package.items() if name < "pages"})[:-1] + ',"pages":[').encode()
    after = ("]," + canonical({name: value for name, value in package.items() if name > "pages"})[1:] + "],").encode()
    seal = hashlib.sha256(before)
    pages.seek(0)
    while piece := pages.read(1 << 20):
        seal.update(piece)
    seal.update(after + b'"version":1}')
    answer = receipted(head["edition"], [{"id": None, "sha256": tail["manifest"]["sha256"]}], lang, schema)
    return Written(canonical(answer)[:-1].encode() + b',"package":' + before, pages, after + f'"sha256":"{seal.hexdigest()}","version":1}}}}'.encode())


def receipted(edition, members, lang, schema):
    receipt = {"edition": edition, "members": members, "lang": lang, "schema": schema}
    cursor = base64.urlsafe_b64encode(canonical(receipt).encode()).decode().rstrip("=")
    return {"id": digest(receipt), "cursor": cursor}


def export(ctx, data, lang):
    targets, node = export_selection(data)
    choice(data, "format", ("json",), "json")
    schema = number(data, "schema", 2, 3, 3)
    if targets == [None]:
        return whole(ctx, data, lang, schema)
    selection = {"targets": targets, "schema": schema}
    if node is not None:
        selection["node"] = node
    raw = bridge(ctx, lang, "export", **selection)
    check_snapshot(data, raw["edition"])
    package = {"version": 1, "edition": raw["edition"], "lang": lang, "packages": raw["packages"]}
    package["sha256"] = digest(package)
    members = []
    for current in raw["packages"]:
        selected = current["selection"]
        member = {"id": selected["page_id"], "sha256": current["manifest"]["sha256"], "revision": current["pages"][0]["revision"]}
        if selected["node_path"]:
            member["node"] = "/".join(selected["node_path"])
        members.append(member)
    return receipted(raw["edition"], members, lang, schema) | {"package": package}


def verified_document(value):
    def pairs(items):
        result = {}
        for key, item in items:
            require(key not in result, "Duplicate package field.")
            result[key] = item
        return result

    if isinstance(value, str):
        value = json.loads(value, object_pairs_hook=pairs, parse_constant=lambda _: require(False, "Invalid number."))
    require(isinstance(value, dict), "Send a JSON package object or its exact JSON text.")
    return value


def checker():
    loader = SourceFileLoader("os_page_package", str(PACKAGE_CHECKER))
    verifier = module_from_spec(spec_from_loader(loader.name, loader))
    try:
        loader.exec_module(verifier)
    except OSError:
        raise Problem(503, "Offline package checker unavailable.") from None
    return verifier


class Kept:
    """The rows of a long list, written one after the other in a file of the disk."""

    def __init__(self):
        self.file, self.count = tempfile.TemporaryFile("w+", encoding="utf-8"), 0

    def append(self, row):
        self.file.write(("," if self.count else "") + canonical(row))
        self.count += 1


def seal(value):
    """The digest of `canonical`, taken piece by piece when a part of the value stays in its file."""
    found = hashlib.sha256()

    def add(value):
        if isinstance(value, dict) and value:
            for n, key in enumerate(sorted(value)):
                found.update((("," if n else "{") + canonical(key) + ":").encode())
                add(value[key])
            found.update(b"}")
        elif type(value).__name__ == "Members" or isinstance(value, list) and value and isinstance(value[0], dict):
            found.update(b"[")
            for n, row in enumerate(value):
                found.update(b"," if n else b"")
                add(row)
            found.update(b"]")
        else:
            found.update(canonical(value).encode())
    add(value)
    return found.hexdigest()


def proved(data, rows=lambda: None):
    """Check a request with its package. `rows` gives the place of the page rows of each member, a list when there is none."""
    verifier = checker()
    try:
        package = verified_document(data.get("package"))
        expected = sha(data["expectedDigest"].lower()) if isinstance(data.get("expectedDigest"), str) else None
        require("expectedDigest" not in data or expected is not None, "Invalid expected digest.")
        if "version" not in package:
            report = verifier.inventory(package, expected_digest=expected, pages=rows())
            return {"valid": True, "sha256": report["manifest_sha256"], "reports": [report]}
        require(package.keys() == {"version", "edition", "lang", "packages", "sha256"}
                and type(package["version"]) is int and package["version"] == 1, "Unknown export package.")
        members = package["packages"]
        require(isinstance(members, list) and 1 <= len(members) <= 16, "Invalid selection inventory.")
        actual = seal({key: value for key, value in package.items() if key != "sha256"})
        require(package["sha256"] == actual and (expected is None or actual == expected), "Export digest mismatch.")
        reports = [verifier.inventory(member, pages=rows()) for member in members]
        selected = set()
        for report in reports:
            require(report["edition"] == package["edition"] and report["lang"] == package["lang"],
                    "Mixed editions or languages.")
            member = report["selection"]
            require(member["page_id"] not in selected and (len(members) == 1 or member["scope"] == "page"),
                    "Invalid selection inventory.")
            selected.add(member["page_id"])
    except ValueError as error:
        raise Problem(400, f"Package verification failed. {error}") from None
    except (KeyError, TypeError, AttributeError, OverflowError, RecursionError):
        raise Problem(400, "Invalid package, evidence inventory or digest.") from None
    return {"valid": True, "sha256": actual, "reports": reports}


def verify(data):
    return proved(data)


def verify_file(source, out):
    """The same answer as `verify` for a request on the disk. A package is read one page at a time, whatever its size."""
    from large_json import Reader
    data, kept = Reader(source).document(inner=("package", "packages"), arrays=("pages", "media"), texts=("package",)), []
    require(isinstance(data, dict), "Send a JSON object.")
    language_of("R12", data)

    def rows():
        kept.append(Kept())
        return kept[-1]
    try:
        answer = proved(data, rows)
        for n, report in enumerate(answer["reports"]):
            report["pages"] = f"\0pages {n}"
        rest = canonical(answer)
        for n, one in enumerate(kept):
            head, rest = rest.split(canonical(f"\0pages {n}"))
            out.write(head + "[")
            one.file.seek(0)
            shutil.copyfileobj(one.file, out)
            out.write("]")
        out.write(rest + "\n")
    finally:
        for one in kept:
            one.file.close()


def notices(ctx, data, lang):
    export_id = sha(data.get("id"))
    token = string(data, "cursor", maximum=6000)
    require(re.fullmatch(r"[A-Za-z0-9_-]+", token), "Invalid export cursor.")
    try:
        receipt = json.loads(base64.b64decode(token + "=" * (-len(token) % 4), altchars=b"-_", validate=True))
        require(isinstance(receipt, dict) and receipt.keys() == {"edition", "members", "lang", "schema"},
                "Invalid export cursor.")
        require(digest(receipt) == export_id, "Invalid export cursor.")
        edition = sha(receipt["edition"])
        schema = number(receipt, "schema", 2, 3)
        members = receipt["members"]
        require(isinstance(members, list) and 1 <= len(members) <= 16, "Invalid export cursor.")
        require(lang == receipt["lang"], "Use the language of the original export.")
        selected = []
        for member in members:
            require(isinstance(member, dict) and member.keys() <= {"id", "node", "revision", "sha256"}
                    and {"id", "sha256"} <= member.keys(),
                    "Invalid export cursor.")
            previous_digest = sha(member["sha256"])
            if member["id"] is None:
                require(len(members) == 1 and member.keys() == {"id", "sha256"}, "Invalid export cursor.")
                selected.append((None, {}, previous_digest))
                continue
            target = subject(member["id"])
            params = {"edition": edition, "schema": str(schema)}
            revision = revision_value(member, "revision")
            params["revision"] = str(revision)
            if "node" in member:
                require(len(members) == 1, "Invalid export cursor.")
                params["node"] = string(member, "node")
            selected.append((target, params, previous_digest))
        require(len({target for target, _, _ in selected}) == len(selected), "Invalid export cursor.")
    except (ValueError, TypeError, KeyError, binascii.Error, RecursionError):
        raise Problem(400, "Invalid export cursor.") from None

    entries = bridge(ctx, lang, "notices", members=[
        {"id": target, "parameters": params, "sha256": previous_digest}
        for target, params, previous_digest in selected
    ], schema=schema)["notices"]
    return {"id": export_id, "notices": entries, "next": None}


def language_of(op, data):
    """The language of a request, once its fields are those of the operation."""
    lang = alias(data, "lang", "language", "fr")
    require(isinstance(lang, str) and re.fullmatch(r"(?:fr|en)(?:-(?:[a-z]{2}|[0-9]{3}))?", lang.lower()),
            "Invalid reading language.")
    require(data.keys() <= set(FIELDS[op].split()) | {"lang", "language"}, "Unknown reading field.")
    return lang.lower()


def handle(ctx, data):
    if ctx.op not in FIELDS:
        raise Problem(404, "Reading operation unavailable.")
    require(isinstance(data, dict), "Send a JSON object.")
    data = dict(data)
    lang = language_of(ctx.op, data)
    if ctx.op == "R12":
        return verify(data)
    require(getattr(ctx, "public", True) or getattr(ctx, "authorized_read", False), "Public reading disabled.", 403)
    # The legacy visitor catalogue is shared. It has no trusted per-domain assignment.
    require(ctx.domain == "general", "Reading scope unavailable.", 404)
    operations = {"R01": search, "R02": show, "R03": citation, "R04": traverse, "R05": export,
                  "R06": snapshots, "R07": history, "R08": history, "R09": history, "R10": history,
                  "R11": source, "R13": notices}
    return operations[ctx.op](ctx, data, lang)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Verify an R12 JSON request from standard input.")
    parser.add_argument("--verify", action="store_true", required=True)
    parser.add_argument("--console", action="store_true", help="Give a refusal as the console does, in JSON.")
    args = parser.parse_args()
    try:
        with tempfile.TemporaryFile() as given:
            shutil.copyfileobj(sys.stdin.buffer, given)
            given.flush()
            require(given.tell(), "Send a JSON object.")
            verify_file(given, sys.stdout)
    except (Problem, ValueError, RecursionError) as error:
        # The words of a fault of the document itself are those of the console, whatever broke it.
        print(canonical({"error": str(error) if isinstance(error, Problem) else "Invalid JSON."}) if args.console else str(error), file=sys.stderr)
        sys.exit(1)
