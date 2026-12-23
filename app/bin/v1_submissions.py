"""Deployment policy for external submissions by human accounts."""
import os

from v1_core import require


SUBMISSION_ACTIONS = frozenset({
    "A19", "A22",                      # Knowledge requests and clarifications.
    "P01", "P03", "P06", "P07", "P08",  # Measurements and contribution drafts.
    "P10", "P12",                      # Evidence intake and draft attachments.
    "L02", "L03",                      # Relation edits and related requests.
    "C02", "C03", "C07",               # Composition, media editions and attachments.
    "D10",                             # Objections submitted for adjudication.
})


def blocked_actions(ctx):
    if os.getenv("OS_SUBMISSIONS", "open") == "open" or ctx.admin:
        return frozenset()
    if ctx.actor.get("kind") in {"agent", "service", "operator"}:
        return frozenset()
    # A10 already grants access to the internal acquisition workflow, which
    # can register evidence before it files a result using that evidence.
    if "A10" in ctx.actor.get("actions", ()):
        return SUBMISSION_ACTIONS - {"P10"}
    return SUBMISSION_ACTIONS


def require_submission(ctx, data):
    # Preserve a requester's ability to withdraw a request or archive a receipt.
    if ctx.op == "A22" and data.get("action") in ("withdraw", "archive"):
        return
    if ctx.op in SUBMISSION_ACTIONS:
        require(ctx.op not in blocked_actions(ctx), "Submissions are closed.", 403)
