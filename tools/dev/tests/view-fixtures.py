"""Exercise every dynamic registered view with a test-only workflow instance."""

import time
from urllib.parse import quote


def seed(instance, views):
    paths = {v['path'] for v in views if '{id}' in v['path']}
    addresses = {}

    def call(op, **data):
        return instance.call(instance.root, op, **data)

    def bind(path, op, id, **parameters):
        values = dict(id=id, **parameters)
        assert all(isinstance(value, str) and value for value in values.values()), op
        call(op, **values)
        addresses[path] = path.format(**{key: quote(value, safe="") for key, value in values.items()})

    def source():
        article = call("R02", id="omniscenda")["article"]
        citation = call("R03", id=article["sources"][0]["citationId"])["source"]
        bind("/sources/{id}/{edition}", "R11", citation["id"], edition=citation["edition"] or "unknown")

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

    bind("/reader/history/{id}", "R07", "omniscenda")
    for action in (source, proposal, request, programme, research, policy):
        action()
    assert addresses.keys() == paths, paths.symmetric_difference(addresses)
    return addresses
