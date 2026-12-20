"""Private proposal composition and authorized local media metadata."""
from collections import defaultdict
from copy import deepcopy
from itertools import combinations
import math
import re
import unicodedata

from v1_core import Problem, canonical, digest, field, identifier, require
from v1_drafts import (
    evidence_right, hex_digest, proposal, require_editable, revision, save_revision,
)

PAGE_ID = r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}"
ASSET_ID = r"[a-z0-9][a-z0-9-]{0,63}"
RENDITION_ID = r"[a-z0-9][a-z0-9_-]{0,63}"
ABSENT = object()
SOURCES = {
    "knowledge.record": ("id",),
    "knowledge.field": ("field",),
    "text.localized": ("values",),
    "knowledge.related_page": ("relation", "target_id", "page_role"),
    "pages.by_id": ("page_id",),
    "pages.fragment": ("page_id", "node_key"),
    "knowledge.passage": ("text_id",),
    "knowledge.related_collection": ("relation", "target_id", "collection"),
    "pages.title_group": ("group_id",),
    "media.asset": ("asset_id",),
    "knowledge.related_media": ("relation", "direction", "asset_id"),
    "knowledge.sections": (),
    "knowledge.facts": (),
    "knowledge.timeline": (),
}
PROVIDERS = {
    "paragraph": ("text.localized", "knowledge.field", "knowledge.passage", "pages.fragment"),
    "include_page": ("knowledge.related_page", "pages.by_id", "pages.fragment"),
    "list": ("knowledge.related_collection", "pages.title_group"),
    "figure": ("media.asset", "knowledge.related_media"),
    "sections": ("knowledge.sections",),
    "facts": ("knowledge.facts",),
    "timeline": ("knowledge.timeline",),
}
CONTAINERS = {"section": "heading", "layout": "display"}
EXTENSIONS = ("extensions", "required_features")
USES = ("display", "download", "transform", "redistribute")
MEDIA = {
    "image/png": ("width", "height"),
    "image/jpeg": ("width", "height"),
    "application/pdf": ("pages",),
    "audio/wav": ("duration_ms",),
    "audio/mpeg": ("duration_ms",),
    "video/mp4": ("width", "height", "duration_ms"),
}
COORDINATES = {"region": ("x", "y", "width", "height"),
               "page": ("number",), "time": ("start_ms", "end_ms")}


def shape(value, required, optional=(), *, path="Input"):
    require(isinstance(value, dict) and set(required) <= value.keys()
            and value.keys() <= set(required) | set(optional), f"{path}: invalid members.")
    return value


def sequence(value, maximum, path):
    require(isinstance(value, list) and 0 < len(value) <= maximum,
            f"{path}: expected a nonempty bounded list.")
    return value


def choose(value, choices, path):
    require(isinstance(value, str) and value in choices, f"{path}: invalid choice.")
    return value


def name(value, path, pattern=PAGE_ID):
    require(isinstance(value, str) and re.fullmatch(pattern, value), f"{path}: invalid ID.")
    return value


def integer(value, path, minimum=1):
    require(type(value) is int and minimum <= value < 2**63, f"{path}: invalid integer.")
    return value


def byte_count(value):
    try:
        return len(value.encode("utf-8"))
    except UnicodeEncodeError:
        require(False, "Invalid UTF-8 text.")


def budget(document):
    stack = [(document, 0)]
    values = size = 0
    while stack:
        value, depth = stack.pop()
        values += 1
        require(values <= 16384 and depth <= 40, "Page value budget exceeded.")
        if isinstance(value, dict):
            require(len(value) + len(stack) + values <= 16384, "Page value budget exceeded.")
            for key, child in value.items():
                require(isinstance(key, str), "Expected a JSON member name.")
                length = byte_count(key)
                require(length <= 128, "Page member name too long.")
                size += length
                stack.append((child, depth + 1))
        elif isinstance(value, list):
            require(len(value) + len(stack) + values <= 16384, "Page value budget exceeded.")
            stack.extend((child, depth + 1) for child in value)
        elif isinstance(value, str):
            size += byte_count(value)
        else:
            require(value is None or type(value) is bool
                    or (type(value) is int and -(2**63) <= value < 2**63)
                    or (type(value) is float and math.isfinite(value)), "Invalid JSON value.")
        require(size <= 262144, "Page text budget exceeded.")


def localized(value, maximum, path):
    shape(value, (), ("fr", "en"), path=path)
    require(value, f"{path}: supply localized text.")
    for lang, content in value.items():
        require(isinstance(content, str) and byte_count(content) <= maximum
                and any(not ch.isspace() and unicodedata.category(ch) != "Cf" for ch in content)
                and not re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]|</?[a-z][^>]*>|<![^>]*>|<\?",
                                  content, re.I | re.ASCII), f"{path}.{lang}: invalid plain text.")


def extensions(value, path):
    require("required_features" not in value or value["required_features"] == [],
            f"{path}: unsupported required feature.")
    if "extensions" in value:
        items = value["extensions"]
        require(isinstance(items, dict) and items and all(
            len(key) <= 64 and re.fullmatch(r"[a-z][a-z0-9_-]*(?:\.[a-z][a-z0-9_-]*)+", key)
            for key in items), f"{path}: expected namespaced extension keys.")


def source(value, options, has_subject, path, fields=("title", "lead")):
    kind = choose(value.get("provider") if isinstance(value, dict) else None, options, path)
    require(has_subject or not kind.startswith("knowledge."), f"{path}: subject binding required.")
    shape(value, ("provider", *SOURCES[kind]), path=path)
    enums = {"field": fields, "direction": ("incoming", "outgoing"),
             "page_role": ("article",), "collection": ("releases",)}
    for key in SOURCES[kind]:
        member = f"{path}.{key}"
        if key == "values":
            localized(value[key], 512 if path == "$.title" else 16384, member)
        elif key in enums:
            choose(value[key], enums[key], member)
        else:
            name(value[key], member)
    return kind


def selection_list(value, options, path):
    seen = set()
    for entry in sequence(value, len(options), path):
        choose(entry, options, path)
        require(entry not in seen, f"{path}: duplicate choice.")
        seen.add(entry)
    return seen


def fragment_shape(value, path):
    kind = choose(value.get("kind") if isinstance(value, dict) else None, COORDINATES, path)
    shape(value, ("kind", "revision", *COORDINATES[kind]), path=path)
    integer(value["revision"], path)
    for key in COORDINATES[kind]:
        integer(value[key], f"{path}.{key}", 0 if key in ("x", "y", "start_ms") else 1)
    if kind == "time":
        require(value["end_ms"] > value["start_ms"], f"{path}: end must follow start.")
    return kind


def selection(value, kind, provider, path):
    if kind == "include_page" and provider != "pages.fragment":
        shape(value, ("parts",), path=path)
        selection_list(value["parts"], ("title", "body"), path)
    elif kind == "list":
        shape(value, ("fields",), ("order",), path=path)
        options = ("title", "qualifier", "context") if provider == "pages.title_group" else (
            "release_date", "title", "record_type")
        fields = selection_list(value["fields"], options, path)
        if "order" in value:
            for item in sequence(value["order"], len(fields), path):
                shape(item, ("field", "direction"), path=path)
                fields.remove(choose(item["field"], fields, path))
                choose(item["direction"], ("ascending", "descending"), path)
    elif kind == "figure":
        shape(value, ("rendition",), ("fragment",), path=path)
        name(value["rendition"], path)
        if "fragment" in value:
            fragment_shape(value["fragment"], path)
    else:
        require(False, f"{path}: unsupported selection.")


def leaf(node, kind, has_subject, path):
    provider = source(node["source"], PROVIDERS[kind], has_subject, f"{path}.source")
    require("required" not in node or type(node["required"]) is bool, f"{path}: invalid required flag.")
    if "select" in node:
        selection(node["select"], kind, provider, f"{path}.select")
    if kind == "figure":
        require("select" in node and "display" in node, f"{path}: figure needs selection and display.")
    if "display" not in node:
        return
    allowed = {
        "include_page": ("heading", "original_link"),
        "list": ("heading", "link_each") if provider == "pages.title_group" else (
            "heading", "scope_note", "original_link", "link_each"),
        "figure": ("role", "alt", "caption"),
    }.get(kind, () if kind == "paragraph" else ("heading",))
    display = shape(node["display"], (), allowed, path=f"{path}.display")
    require(display, f"{path}: empty display.")
    for key, value in display.items():
        if key == "heading":
            if value != "source_title" or kind not in ("include_page", "list"):
                localized(value, 512, f"{path}.display.heading")
        elif key in ("alt", "caption"):
            localized(value, 2048, f"{path}.display.{key}")
        elif key == "role":
            choose(value, ("informative", "decorative"), path)
        else:
            require(type(value) is bool, f"{path}.display.{key}: expected a boolean.")
    if kind == "figure":
        require(("alt" in display) != (display.get("role") == "decorative"),
                f"{path}: informative figures need alt text, decorative figures omit it.")


def layout(display, path):
    shape(display, ("flow",), ("count", "min_width_em", "gap"), path=path)
    mode = choose(display["flow"], ("stack", "columns", "gallery"), path)
    require(mode != "stack" or not {"count", "min_width_em"} & display.keys(),
            f"{path}: stack has no column sizing.")
    if "count" in display:
        count = display["count"]
        require(count == "auto" or (type(count) is int and 1 <= count <= 12), f"{path}: invalid count.")
    if "min_width_em" in display:
        width = display["min_width_em"]
        require(type(width) in (float, int) and 8 <= width <= 80, f"{path}: invalid column width.")
    if "gap" in display:
        choose(display["gap"], ("none", "small", "normal", "large"), path)


def walk(nodes):
    for node in nodes:
        yield node
        yield from walk(node.get("children", ()))


def validate_document(document):
    """Validate the V1 authoring tree, including typed but unbound media fragments."""
    budget(document)
    shape(document, ("schema_version", "page_id", "revision", "purpose", "title", "body"),
          ("subject", "template", *EXTENSIONS), path="$")
    require(type(document["schema_version"]) is int and document["schema_version"] == 1,
            "Unsupported page schema.")
    name(document["page_id"], "$.page_id")
    integer(document["revision"], "$.revision")
    purpose = choose(document["purpose"], ("article", "guide", "disambiguation", "date", "year"), "$.purpose")
    has_subject = "subject" in document
    require(purpose != "article" or has_subject, "$.subject: article needs a subject.")
    require(not has_subject or purpose not in ("guide", "disambiguation"), "$.subject: omit subject.")
    if has_subject:
        source(document["subject"], ("knowledge.record",), True, "$.subject")
    if "template" in document:
        template = shape(document["template"], ("id", "version"), path="$.template")
        name(template["id"], "$.template.id")
        integer(template["version"], "$.template.version")
    extensions(document, "$")
    source(document["title"], ("text.localized", "knowledge.field"), has_subject, "$.title", ("title",))

    keys = set()

    def nodes(items, path, depth):
        require(depth <= 12, f"{path}: node nesting limit exceeded.")
        for index, node in enumerate(sequence(items, 64, path)):
            here = f"{path}[{index}]"
            kind = choose(node.get("kind") if isinstance(node, dict) else None,
                          (*PROVIDERS, *CONTAINERS, "separator"), here)
            base = ("key", "kind")
            if kind in CONTAINERS:
                shape(node, (*base, "children", CONTAINERS[kind]), EXTENSIONS, path=here)
            elif kind in PROVIDERS:
                shape(node, (*base, "source"), (*EXTENSIONS, "select", "display", "required"), path=here)
            else:
                shape(node, base, EXTENSIONS, path=here)
            key = name(node["key"], f"{here}.key")
            require(key not in keys and len(keys) < 512, f"{here}: duplicate node key or node limit exceeded.")
            keys.add(key)
            extensions(node, here)
            if kind == "section":
                localized(node["heading"], 512, f"{here}.heading")
            if kind == "layout":
                layout(node["display"], f"{here}.display")
            if kind in CONTAINERS:
                nodes(node["children"], f"{here}.children", depth + 1)
            if kind in PROVIDERS:
                leaf(node, kind, has_subject, here)

    nodes(document["body"], "$.body", 1)
    return document


def same(left, right):
    if left is ABSENT or right is ABSENT:
        return left is right
    return canonical(left) == canonical(right)


def merge_value(base, local, incoming, path, conflicts):
    if same(local, incoming) or same(incoming, base):
        return local
    if same(local, base):
        return incoming
    if all(isinstance(value, dict) for value in (base, local, incoming)):
        result = {}
        for key in sorted(base.keys() | local.keys() | incoming.keys()):
            value = merge_value(base.get(key, ABSENT), local.get(key, ABSENT),
                                incoming.get(key, ABSENT), (*path, key), conflicts)
            if value is not ABSENT:
                result[key] = value
        return result
    conflicts.append(list(path))
    return local


def index_tree(document):
    entries = {}
    orders = {}

    def visit(nodes, parent):
        orders[parent] = {node["key"]: i for i, node in enumerate(nodes)}
        for node in nodes:
            key = node["key"]
            entries[key] = {"parent": parent,
                            "node": {k: v for k, v in node.items() if k != "children"}}
            if "children" in node:
                visit(node["children"], key)

    visit(document["body"], None)
    return entries, orders


def merge_order(members, orders, parent, conflicts):
    positions = [order.get(parent, {}) for order in orders]
    followers = {key: set() for key in members}
    degrees = dict.fromkeys(members, 0)
    for left, right in combinations(sorted(members), 2):
        before = [p[left] < p[right] if left in p and right in p else None for p in positions]
        base, local, incoming = before
        if local is None or local == base:
            selected = incoming if incoming is not None else local
        elif incoming is None or incoming in (base, local):
            selected = local
        else:
            conflicts.append(["order", parent, left, right])
            return []
        if selected is not None:
            first, last = (left, right) if selected else (right, left)
            followers[first].add(last)
            degrees[last] += 1
    ready = sorted(key for key in members if not degrees[key])
    result = []
    while ready:
        key = ready.pop(0)
        result.append(key)
        for following in followers[key]:
            degrees[following] -= 1
            if not degrees[following]:
                ready.append(following)
        ready.sort()
    if len(result) != len(members):
        conflicts.append(["order", parent])
    return result


def merge_documents(base, local, incoming):
    """Three-way merge with global node keys and separate sibling-order constraints."""
    for document in (base, local, incoming):
        validate_document(document)
    require(base["page_id"] == local["page_id"] == incoming["page_id"], "Template page identity changed.")
    indexed = [index_tree(document) for document in (base, local, incoming)]
    entries, orders = zip(*indexed)
    conflicts = []
    nodes = {}
    for key in sorted(set().union(*entries)):
        original, edited, replacement = (index.get(key, ABSENT) for index in entries)
        # Reordering a removed node is also a local edit.
        if original is not ABSENT and ((edited is ABSENT) != (replacement is ABSENT)):
            survivor, order = (replacement, orders[2]) if edited is ABSENT else (edited, orders[1])
            parent = original["parent"]
            old_positions = orders[0][parent]
            new_positions = order.get(parent, {})
            if survivor["parent"] == parent and any(
                (old_positions[key] < old_positions[other]) != (new_positions[key] < new_positions[other])
                for other in (old_positions.keys() & new_positions.keys()) - {key}
            ):
                conflicts.append(["body", key, "order"])
        merged = merge_value(original, edited, replacement, ("body", key), conflicts)
        if merged is not ABSENT:
            nodes[key] = merged
    headers = [{k: v for k, v in doc.items() if k not in ("revision", "template", "body")}
               for doc in (base, local, incoming)]
    result = dict(merge_value(*headers, (), conflicts), revision=local["revision"] + 1)
    if "template" in incoming:
        result["template"] = incoming["template"]
    children = defaultdict(list)
    for key, entry in nodes.items():
        parent = entry["parent"]
        if parent is not None and (parent not in nodes or nodes[parent]["node"]["kind"] not in CONTAINERS):
            conflicts.append(["body", key, "parent"])
        children[parent].append(key)
    if conflicts:
        return None, conflicts

    built = set()

    def assemble(parent, depth):
        if depth > 12:
            conflicts.append(["body", parent, "depth"])
            return []
        result = []
        for key in merge_order(children[parent], orders, parent, conflicts):
            built.add(key)
            node = dict(nodes[key]["node"])
            if node["kind"] in CONTAINERS:
                node["children"] = assemble(key, depth + 1)
            result.append(node)
        return result

    result["body"] = assemble(None, 1)
    if not conflicts and len(built) != len(nodes):
        conflicts.append(["body", "unreachableNodes"])
    if conflicts:
        return None, conflicts
    # Individually valid changes can form an invalid document together.
    try:
        validate_document(result)
    except Problem as error:
        return None, [["document", str(error)]]
    return result, []


def pointer(value, label):
    shape(value, ("id", "revision"), path=label)
    return {"id": identifier(value["id"]), "revision": integer(value["revision"], label)}


def reference(row):
    return {"id": row["id"], "revision": row["revision"]}


def interval(row):
    start = integer(row["validFrom"], "validFrom", 0)
    end = row["validUntil"]
    require(end is None or integer(end, "validUntil") > start, "Invalid media validity interval.")
    return start, end


def grant_active(row, now):
    start, end = interval(row)
    return start <= now and (end is None or now < end)


def rights(value):
    shape(value, USES, path="Media rights")
    require(all(type(flag) is bool for flag in value.values()), "Invalid media right.")
    return value


def license_metadata(ctx, ref, use=None):
    item = ctx.get("evidence", ref["id"])
    checked = ctx.get("evidence", ref["id"], ref["revision"])
    require(evidence_right(checked, "cite", ctx.now)
            and all(item.get(key) == checked.get(key) for key in ("digest", "source", "edition", "locator"))
            and evidence_right(item, "cite", ctx.now), "Media rights evidence unavailable.", 409)
    if use in ("display", "redistribute"):
        require(evidence_right(checked, use, ctx.now) and evidence_right(item, use, ctx.now),
                "Media evidence does not authorize this use.", 409)
    return item


def local_source(ctx, ref):
    current = ctx.get("composition_media_source", ref["id"])
    pinned = ctx.get("composition_media_source", ref["id"], ref["revision"])
    identity = ("mime", "sha256", "size", "dimensions", "license", "evidence", "derivedFrom", "credit")
    require(current["status"] == pinned["status"] == "authorized"
            and all(current.get(key) == pinned.get(key) for key in identity)
            and grant_active(current, ctx.now) and grant_active(pinned, ctx.now),
            "Authorized local rendition unavailable.", 409)
    return pinned, current


def rendition_record(ctx, raw, next_revision):
    shape(raw, ("id", "source", "license", "evidence", "rights", "validFrom", "validUntil"),
          ("derivedFrom", "fragments"))
    key = name(raw["id"], "Rendition", RENDITION_ID)
    source_ref = pointer(raw["source"], "Local rendition reference")
    pinned, current = local_source(ctx, source_ref)
    mime = choose(pinned["mime"], MEDIA, "Media type")
    dimensions = shape(pinned["dimensions"], MEDIA[mime], path="Rendition dimensions")
    for dimension, value in dimensions.items():
        integer(value, dimension)
    evidence = pointer(raw["evidence"], "Rights evidence")
    license_id = field(raw, "license", 256)
    require(pinned["evidence"] == evidence and pinned["license"] == license_id,
            "License and proof must match the authorized source.", 409)
    license_metadata(ctx, evidence)
    localized(pinned["credit"], 2048, "Media credit")
    declared = rights(raw["rights"])
    from v1_assets import source_chain
    source_chain(ctx, source_ref, {use for use, granted in declared.items() if granted})
    require(all(not flag or (rights(pinned["rights"])[use] and rights(current["rights"])[use])
                for use, flag in declared.items()), "Rights exceed the source grant.", 403)
    start, end = interval(raw)
    for source_grant in (pinned, current):
        lower, upper = interval(source_grant)
        require(start >= lower and (upper is None or (end is not None and end <= upper)),
                "Validity exceeds the source grant.", 403)
    parent = None
    if "derivedFrom" in raw:
        base = shape(raw["derivedFrom"], ("id", "revision", "rendition"), path="Media parent")
        parent = {**pointer({k: base[k] for k in ("id", "revision")}, "Media parent"),
                  "rendition": name(base["rendition"], "Parent rendition", RENDITION_ID)}
        from v1_assets import check_rendition
        upstream = check_rendition(ctx, parent["id"], parent["revision"], parent["rendition"], ("transform",))
        require(upstream["source"] == pinned.get("derivedFrom"), "Derivative lineage does not match local custody.", 409)
    else:
        require(pinned.get("derivedFrom") is None, "A derivative needs its exact parent.", 409)
    record = {"source": source_ref, "mime": mime, "sha256": hex_digest(pinned["sha256"]),
              "size": integer(pinned["size"], "Rendition size"), "dimensions": dimensions,
              "credit": pinned["credit"], "license": license_id, "evidence": evidence,
              "rights": declared, "validFrom": start, "validUntil": end, "derivedFrom": parent}
    fragments = raw.get("fragments", [])
    require(isinstance(fragments, list) and len(fragments) <= 64, "Invalid media fragments.")
    if fragments:
        require(declared["display"] and declared["transform"], "Fragments need display and transform rights.", 403)
        license_metadata(ctx, evidence, "display")
    seen = set()
    for fragment in fragments:
        fragment_shape(fragment, "Declared fragment")
        require(fragment["revision"] == next_revision, "Fragment targets a different edition revision.", 409)
        check_bounds(fragment, record)
        fingerprint = canonical(fragment)
        require(fingerprint not in seen, "Duplicate media fragment.")
        seen.add(fingerprint)
    return key, dict(record, fragments=fragments)


def rendition_for_use(ctx, asset, version, rendition, uses):
    """Return one exact authorized rendition and recheck all ancestor grants."""
    selected = None
    for _ in range(32):
        current = ctx.get("media_edition", asset)
        pinned = ctx.get("media_edition", asset, version)
        entry = pinned["renditions"].get(rendition)
        latest = current["renditions"].get(rendition)
        require(entry is not None and latest is not None, "Media rendition unavailable.", 409)
        before, now = local_source(ctx, entry["source"])
        require(latest["evidence"] == entry["evidence"] and latest["license"] == entry["license"],
                "Media rendition grant changed.", 409)
        grants = (entry, latest, before, now)
        require(all(grant_active(grant, ctx.now) and all(grant["rights"].get(use) is True for use in uses)
                    for grant in grants), "Media use is restricted or expired.", 409)
        for use in uses:
            license_metadata(ctx, entry["evidence"], use)
        if selected is None:
            selected = entry
        parent = entry["derivedFrom"]
        if parent is None:
            return selected
        asset, version, rendition = parent["id"], parent["revision"], parent["rendition"]
        uses = tuple(sorted(set(uses) | {"transform"}))
    require(False, "Media lineage exceeds its review limit.", 409)


def register_media(ctx, data):
    shape(data, ("id", "revision", "renditions", "reason"))
    key = name(data["id"], "Media asset", ASSET_ID)
    expected = integer(data["revision"], "Media edition revision", 0)
    reason = field(data, "reason")
    old = ctx.get("media_edition", key, optional=True)
    require(old is None or old["owner"] == ctx.user, "Record unavailable.", 404)
    require(expected == (old["revision"] if old else 0), "Revision conflict.", 409)
    renditions = {}
    for raw in sequence(data["renditions"], 32, "Renditions"):
        label, record = rendition_record(ctx, raw, expected + 1)
        require(label not in renditions, "Duplicate rendition ID.")
        renditions[label] = record
    row = ctx.save("media_edition", key, {"renditions": renditions, "reason": reason}, expected)
    return media_metadata(row)


def media_metadata(row):
    return {"id": row["id"], "revision": row["revision"], "reason": row["reason"],
            "renditions": {key: {k: v for k, v in entry.items() if k != "source"}
                           for key, entry in row["renditions"].items()}}


def show_media(ctx, data):
    shape(data, ("id",), ("revision",))
    key = name(data["id"], "Media asset", ASSET_ID)
    selected = revision(data.get("revision"), optional=True)
    row = ctx.get("media_edition", key, selected)
    return media_metadata(row)


def check_bounds(fragment, rendition):
    dimensions = rendition["dimensions"]
    kind = fragment["kind"]
    if kind == "region":
        bounded = {"width", "height"} <= dimensions.keys() and (
            fragment["x"] + fragment["width"] <= dimensions["width"]
            and fragment["y"] + fragment["height"] <= dimensions["height"])
    elif kind == "page":
        bounded = fragment["number"] <= dimensions.get("pages", 0)
    else:
        bounded = fragment["end_ms"] <= dimensions.get("duration_ms", 0)
    require(bounded, "Media fragment is unsupported or outside rendition bounds.", 409)


def check_media_edge(node, target, asset, version):
    source = node["source"]
    if source["provider"] == "knowledge.related_media":
        edge = {"assetId": asset, "revision": version, "relation": source["relation"],
                "direction": source["direction"]}
        require(target.get("mediaRelations", []).count(edge) == 1,
                "Related media needs one evidenced edge for this rendition revision.", 409)


def media_bindings(ctx, document, target, previous, requested):
    require(isinstance(requested, dict) and len(requested) <= 512, "Invalid media revision pins.")
    bindings = {}
    for node in walk(document["body"]):
        if node["kind"] != "figure":
            continue
        key = node["key"]
        source = node["source"]
        asset = name(source["asset_id"], "Media asset", ASSET_ID)
        select = node["select"]
        rendition = name(select["rendition"], "Rendition", RENDITION_ID)
        fragment = select.get("fragment")
        prior = previous.get(key)
        supplied = requested.get(key)
        if key in requested:
            integer(supplied, "Pinned media revision")
        if fragment:
            version = fragment["revision"]
            require(supplied is None or supplied == version, "Conflicting media revision pins.")
        elif supplied is not None:
            version = supplied
        elif prior and (prior["assetId"], prior["rendition"]) == (asset, rendition):
            version = prior["revision"]
        else:
            version = ctx.get("media_edition", asset)["revision"]
        check_media_edge(node, target, asset, version)
        uses = ("display", "transform") if fragment else ("display",)
        from v1_assets import check_rendition
        entry = check_rendition(ctx, asset, version, rendition, uses)
        if fragment:
            check_bounds(fragment, entry)
        if node["display"].get("role") == "decorative":
            require(entry["mime"].startswith("image/"), "Decorative figures require an image.")
        bindings[key] = {"assetId": asset, "revision": version, "rendition": rendition,
                         "sha256": entry["sha256"], "evidence": entry["evidence"], "fragment": fragment}
    require(requested.keys() <= bindings.keys(), "Media revision pin has no figure.")
    return bindings


def verified_target(ctx, row):
    target = ctx.get("composition_target", row["id"])
    require(target["status"] == "authorized" and target.get("proposalBase") == row.get("base")
            and target.get("proposalTarget") == row.get("target"),
            "Composition target is unavailable or the proposal target changed.", 409)
    return target


def check_target(document, target):
    require(document["page_id"] == target["pageId"]
            and document["purpose"] == target["purpose"]
            and document.get("subject", {}).get("id") == target.get("subjectId"),
            "The composition does not match the proposal target.", 409)


def materialize_template(ctx, template, page):
    row = ctx.get("composition_template", template["id"], template["version"])
    require(row["status"] == "authorized", "Template version is unavailable.", 409)
    result = dict(row["document"], page_id=page["page_id"], revision=page["revision"], template=template)
    require(result["purpose"] == page["purpose"], "Template purpose changed.", 409)
    result.pop("subject", None)
    if "subject" in page:
        result["subject"] = page["subject"]
    return validate_document(result)


def page_dependencies(document):
    refs = set()
    for node in walk(document["body"]):
        source = node.get("source", {})
        provider = source.get("provider")
        if provider in ("pages.by_id", "pages.fragment"):
            refs.add((provider, source["page_id"], source.get("node_key", "")))
        if provider == "knowledge.related_page":
            refs.add((provider, source["target_id"], source["relation"]))
    return sorted(map(list, refs))


def current_document(row, target):
    attachment = row.get("composition")
    return attachment["document"] if attachment else target.get("document")


def show_composition(ctx, data):
    shape(data, ("id",), ("revision",))
    row = proposal(ctx, data)
    require(row["owner"] == ctx.user, "Record unavailable.", 404)
    selected = revision(data.get("revision"), optional=True)
    view = ctx.get("proposal", row["id"], selected) if selected else row
    target = ctx.get("composition_target", row["id"], optional=True)
    if target or view.get("composition"):
        target = verified_target(ctx, row)
    elif selected is None and row["type"] in ("new","correction","source","relation"):
        from v1_pages import target_for
        target = target_for(ctx,row)
    return {"proposalId": row["id"], "revision": view["revision"], "currentRevision": row["revision"],
            "status": view["status"], "composition": view.get("composition"),
            "baseline": target.get("document") if target and selected is None and not view.get("composition") else None}


def build_candidate(ctx, data, row, target):
    previous = current_document(row, target)
    if previous:
        validate_document(previous)
        check_target(previous, target)
    if "templateVersion" in data:
        require(previous and "template" in previous, "A templated current page is required.", 409)
        template = previous["template"]
        next_version = integer(data["templateVersion"], "Template version")
        require(next_version > template["version"], "Choose a newer template revision.", 409)
        base = materialize_template(ctx, template, previous)
        incoming = materialize_template(ctx, dict(template, version=next_version), previous)
        return merge_documents(base, previous, incoming)
    document = validate_document(data["document"])
    expected = previous["revision"] + 1 if previous else 1
    require(document["revision"] == expected, "Page revision conflict.", 409)
    if previous and ("template" in previous or row.get("composition")):
        require(document.get("template") == previous.get("template"), "Use a template update.", 409)
    elif "template" in document:
        materialize_template(ctx, document["template"], document)
    return document, []


def edit_composition(ctx, data):
    shape(data, ("id", "revision", "action", "reason"),
          ("document", "templateVersion", "mediaRevisions", "previewDigest"))
    require(("document" in data) != ("templateVersion" in data), "Supply a document or template update.")
    action = choose(data["action"], ("preview", "apply"), "Composition action")
    require((action == "apply") == ("previewDigest" in data), "Apply requires a matching preview digest.")
    reason = field(data, "reason")
    row = proposal(ctx, data, mutation=True)
    require_editable(row)
    from v1_pages import target_for, install_target
    target = (verified_target(ctx,row) if ctx.get("composition_target",row["id"],optional=True)
              else target_for(ctx,row))
    document, conflicts = build_candidate(ctx, data, row, target)
    result = {"proposalId": row["id"], "revision": row["revision"], "conflicts": conflicts,
              "applied": False}
    if conflicts:
        require(action == "preview", "Template merge has unresolved conflicts.", 409)
        return result
    check_target(document, target)
    prior = row.get("composition") or {}
    media = media_bindings(ctx, document, target, prior.get("media", {}), data.get("mediaRevisions", {}))
    impact = {
        "parents": target["parents"],
        "urls": target["urls"],
        "exportScopes": target["exportScopes"],
        "dependenciesBefore": page_dependencies(current_document(row, target) or {"body": []}),
        "dependenciesAfter": page_dependencies(document),
        "mediaBefore": prior.get("media", {}),
        "mediaAfter": media,
    }
    attachment = {"document": document, "media": media, "targetRevision": target["revision"],
                  "impact": impact, "reason": reason}
    preview_digest = digest([ctx.domain, ctx.user, row["id"], row["revision"], attachment])
    result.update(composition=attachment, previewDigest=preview_digest)
    if action == "apply":
        require(hex_digest(data["previewDigest"]) == preview_digest, "Preview no longer matches.", 409)
        install_target(ctx,row,target)
        updated = save_revision(ctx, row, {"composition": dict(attachment, previewDigest=preview_digest),
                                           "reason": reason})
        result.update(applied=True, revision=updated["revision"])
    return result


def reviewed_composition(ctx, row, *, for_export=False, allow_optional_omissions=False,
                         require_current_impact=True):
    """Check a frozen proposal composition for decision, read or export integration."""
    attachment = row.get("composition")
    if attachment is None:
        return None
    target = verified_target(ctx, row)
    if require_current_impact:
        require(target["revision"] == attachment["targetRevision"], "Composition impact changed.", 409)
    document = validate_document(attachment["document"])
    check_target(document, target)
    figures = {node["key"]: node for node in walk(document["body"]) if node["kind"] == "figure"}
    require(figures.keys() == attachment["media"].keys(), "Media bindings do not match the document.", 409)
    selections = {}
    omissions = []
    for key, node in figures.items():
        pin = attachment["media"][key]
        select = node["select"]
        require(pin["assetId"] == node["source"]["asset_id"] and pin["rendition"] == select["rendition"]
                and pin["fragment"] == select.get("fragment")
                and (not pin["fragment"] or pin["revision"] == pin["fragment"]["revision"]),
                "Reviewed media selection does not match the document.", 409)
        uses = ["display"]
        if for_export:
            uses.extend(("download", "redistribute"))
        if pin["fragment"]:
            uses.append("transform")
        try:
            check_media_edge(node, target, pin["assetId"], pin["revision"])
            from v1_assets import check_rendition
            item = check_rendition(ctx, pin["assetId"], pin["revision"], pin["rendition"], uses)
            require(item["sha256"] == pin["sha256"] and item["evidence"] == pin["evidence"],
                    "Reviewed media binding changed.", 409)
            if pin["fragment"]:
                check_bounds(pin["fragment"], item)
        except Problem as error:
            if not allow_optional_omissions or node.get("required", True):
                raise
            omissions.append({"key": key, "reason": str(error)})
        else:
            selections[key] = {**pin, "mime": item["mime"], "dimensions": item["dimensions"],
                               "credit": item["credit"], "license": item["license"],
                               "source": item["source"]}
    return {"document": deepcopy(document), "media": selections, "omissions": omissions}


def handle(ctx, data):
    if ctx.op in ("C02", "C03"):
        require(ctx.db.in_transaction, "Composition operations require the API transaction.", 503)
    return {"C01": show_composition, "C02": edit_composition,
            "C03": register_media, "C04": show_media}[ctx.op](ctx, data)
