"""Verify the current FORGE evidence of a bounded title campaign without contacting a model or a remote."""
from collections import defaultdict

from acquisition_report import observation
from knowledge_exchange import Catalogue, DOSSIER, Exchange, LOCAL, REMOTE, Refused, unpack
from v1_core import Problem


def folders(exchange, tip, keys):
    """Compare every versioned file of each knowledge, independent of its directory depth."""
    selected = defaultdict(dict)
    if tip:
        for path, digest in exchange.listing(tip).items():
            match = DOSSIER.fullmatch(path)
            if match and match[1] in keys:
                if match[2] in selected[match[1]]:
                    raise Refused("Duplicate knowledge in branch")
                selected[match[1]][match[2]] = digest
    return selected


def evidence(place, row, installed, exchange, local, remote):
    key = row["article"]
    decision = observation(place, row, verify=True)
    article = installed.get(key)
    approved = bool(decision and decision["reviewer"] is True and decision["validator"] is True)
    revision = decision.get("revision")
    serving = bool(article and article.get("id") == key and revision and article["revision"] == revision)
    committed = False
    if serving and local.get(key):
        dossier = unpack(key, exchange.contents(local[key]))
        committed = not dossier.withdrawn and dossier.entry["article"] == article
    confirmed = bool(committed and local.get(key) and local[key] == remote.get(key))
    return dict(article=key, revision=revision, approval=approved, installed=serving,
                missingTurns=decision.get("missingTurns"), unavailableAttempts=decision.get("unavailableAttempts"),
                partialStages=decision.get("partialStages"),
                deliveryAttempt=decision.get("deliveryAttempt"), acquisitionSeconds=decision.get("acquisitionSeconds"),
                deliverySeconds=decision.get("deliverySeconds"),
                local=committed, remote=confirmed, verified=approved and confirmed)


def verify(place, report):
    exchange = Exchange(place / "instance")
    edition = exchange.current()
    catalogue = Catalogue(edition, exchange.origin)
    keys = {r["article"] for r in report["rows"] if r["status"] == "delivered" and r.get("article")}
    visible = {item["id"] for item in catalogue.lights() if item["id"] in keys}
    installed = {}
    if visible and catalogue.registered():
        installed = {key:catalogue.read_entry(key)["article"] for key in visible}
    elif visible:
        for name in catalogue.listed:
            article = catalogue.decoded(name)["article"]
            if article["id"] in visible:
                installed[article["id"]] = article
    mine, sent = exchange.tip(LOCAL), exchange.tip(REMOTE)
    local = folders(exchange, mine, keys)
    remote = folders(exchange, sent, keys)
    rows = []
    for row in report["rows"]:
        result = {k:row[k] for k in ("id","title","status","started","updated","seconds","tokens","reason") if k in row}
        if row["status"] == "delivered":
            try:
                result.update(evidence(place, row, installed, exchange, local, remote))
            except (OSError, KeyError, ValueError, TypeError, IndexError, Problem, Refused) as exc:
                result.update(verified=False, unavailable=type(exc).__name__)
        rows.append(result)
    if (exchange.current(), exchange.tip(LOCAL), exchange.tip(REMOTE)) != (edition, mine, sent):
        raise ValueError("Edition or branch changed during verification. Read the report again.")
    result = report.copy()
    result["queueCounts"] = result.pop("counts")
    return dict(result, rows=rows, edition=edition.name, localTip=mine, observedRemoteTip=sent,
                confirmedSubjects=len({r["article"] for r in rows if r.get("verified")}))
