"""Resolve visual example addresses from the disposable workflow instance."""

import time
from string import Formatter
from urllib.parse import quote, urlencode


def seed(instance, views):
    from v1_core import Problem

    paths = {view["path"] for view in views}
    addresses = {}

    def call(op, **data):
        return instance.call(instance.root, op, **data)

    def bind(path, op, id, *, query=None, **parameters):
        values = dict(id=id, **parameters)
        fields = {field for _, field, _, _ in Formatter().parse(path) if field is not None}
        assert fields == values.keys(), path
        assert all(isinstance(value, str) and value for value in values.values()), op
        call(op, **values)
        address = path.format(**{key: quote(value, safe="") for key, value in values.items()})
        if query:
            address += "?" + urlencode(query)
        if path in paths:
            addresses[path] = address

    def source():
        article = call("R02", id="omniscenda")["article"]
        citation = call("R03", id=article["sources"][0]["citationId"])["source"]
        key = dict(id=citation["id"], edition=citation["edition"] or "unknown")
        bind("/sources/{id}/{edition}", "R11", **key)
        if "/admin/sources" in paths:
            call("S01", **key)
            addresses["/admin/sources"] = "/admin/sources?" + urlencode(key)

    def proposal():
        draft = call("P03", statement="The fictional North Dome houses a teaching telescope.")
        for path, op in (("/contribute/{id}/relations", "L01"), ("/contribute/{id}/composition", "C01"),
                         ("/contribute/{id}/edit", "P05"), ("/contribute/{id}", "P05")):
            bind(path, op, draft["id"])

    def request():
        receipt = call("A19", text="What is the aperture of the fictional North Dome telescope?", locale="en")
        bind("/requests/{id}", "A21", receipt["id"])

    def programme():
        receipt = call("A01", topic="Fictional North Dome catalogue", scope="Inventory a teaching telescope",
                       sources=[], recurrence="once", timeZone="UTC", deadline=int(time.time()) + 86400,
                       provider="synthetic", execution="manual", limits={"budget": 1, "perRun": 1})
        bind("/admin/acquisitions/{id}", "A03", receipt["plan"]["id"])
        bind("/admin/reviews/{id}", "D03", receipt["review"]["id"])

    def research():
        author = instance.account("visual-author", ["A10", "P10"])
        evidence = instance.evidence(author)
        bind("/admin/evidence/{id}", "P11", evidence)
        claims = [dict(id="dome-telescope", kind="attribution", evidence=[evidence],
                       text="The fictional observatory register lists a teaching telescope.")]
        receipt = instance.call(author, "A10", origin="Fictional North Dome register", edition="Edition 1",
                                accessBasis=evidence, claims=claims, gaps=[], locale="en")
        result = receipt["result"]
        bind("/admin/results/{id}", "A11", result["id"])
        reviewer = instance.account("visual-reviewer", ["D02", "D03", "D04", "P11"])
        submitted = dict(reviewId=receipt["review"]["id"], revision=result["revision"])
        applied = instance.decide(reviewer, submitted, "result", result["id"], claims)
        bind("/admin/decisions/{id}", "D09", applied["decision"]["id"])

    def policy():
        id = "visual-policy"
        rule = {"id": "hold-unreviewed", "match": {"status": "pending"}, "outcome": "hold"}
        call("O11", id=id, revision=0, rules=[rule], reason="Synthetic visual qualification policy")
        bind("/admin/policies/{id}", "O09", id)

    def history():
        bind("/reader/history/{id}", "R07", "omniscenda", query={"revision": 1})

    for path in ("/explore/", "/exports/"):
        if path in paths:
            addresses[path] = path + "?" + urlencode({"id": "omniscenda"})
    for action in (history, source, proposal, request, programme, research, policy):
        try:
            action()
        except (Problem, LookupError):
            # Keep preparing independent cases. The matrix will report missing
            # addresses or missing content without persisting exception data.
            print("Incomplete visual fixture:", action.__name__, flush=True)
    # Keep unmatched registrations in the browser payload. Its index records the
    # missing example alongside the successful ones and the run exits nonzero.
    return addresses
