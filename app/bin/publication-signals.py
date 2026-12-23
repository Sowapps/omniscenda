"""List current publication decisions for the owner of the private OS instance."""
import argparse
from contextlib import closing
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from v1_core import Context, Problem, canonical, connect
from v1_decisions import controlling, enriched_display, produced_article
from v1_legacy import KIND, project as project_delta
from v1_public import project


def completed_effects(ctx, decision):
    targets = set()
    for key in decision.get("effectIds", []):
        effect = ctx.get("notice", key, optional=True)
        if (not effect or effect["kind"] != "decision-effect" or effect["status"] != "completed"
                or effect["decisionId"] != decision["id"] or effect["subjectKind"] != "proposal"
                or effect["subjectId"] != decision["subjectId"]
                or effect["subjectRevision"] != decision["appliedRevision"] or effect["target"] in targets):
            return False
        targets.add(effect["target"])
    return targets == {"subject", "wiki"}


def candidates(ctx):
    for _, article in ctx.scan("article"):
        yield article, False
    for _, head in ctx.scan(KIND):
        display = enriched_display(head)
        if display:
            yield display, True


def current_signals(ctx):
    for article, installed in candidates(ctx):
        key = article.get("decision")
        decision = ctx.get("decision", key, optional=True) if key else None
        if (not decision or decision["kind"] != "proposal" or decision["status"] != "applied"
                or decision["outcome"] != "approve" or not produced_article(ctx, decision, article)):
            continue
        proposal = ctx.get("proposal", decision["subjectId"], optional=True)
        if (not proposal or proposal["status"] != "approved" or proposal["revision"] != decision["appliedRevision"]
                or proposal.get("decisionId") != key or controlling(ctx, "proposal", proposal) != key):
            continue
        binding = ctx.get("articleBinding", proposal["id"], optional=True)
        if not binding or binding.get("article") != article["id"] or not completed_effects(ctx, decision):
            continue
        if bool(binding.get("legacy")) != installed or (installed and not proposal.get("enrichment")):
            continue
        withdrawn = proposal["type"] == "withdrawal"
        if withdrawn:
            if article["status"] != "hidden":
                continue
        elif (project_delta if installed else project)(ctx, article) is None:
            continue
        yield {"decisionId": key, "article": {"id": article["id"], "revision": article["revision"]},
               "withdrawn": withdrawn}


def read_signals(home):
    with closing(connect(home, readonly=True)) as db:
        db.execute("BEGIN")
        # Repository delivery reads the common catalogue. Other domains stay private.
        ctx = Context(db, home, {"id": "local"}, "publication:signals", domain="general")
        return {"items": list(current_signals(ctx))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", required=True, type=Path, help="Absolute path to the owner-only instance directory")
    args = parser.parse_args()
    try:
        print(canonical(read_signals(args.home)))
    except Problem as error:
        sys.exit(str(error))
    except (OSError, sqlite3.Error):
        sys.exit("Cannot read the private application store.")


if __name__ == "__main__":
    main()
