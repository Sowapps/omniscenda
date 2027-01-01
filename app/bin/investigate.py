"""Commission or resume research for one new subject or pinned edition."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from storage_path import instance_path
from v1_campaign import LocalAPI, REQUIRED, identities, call, check_subject
from v1_core import Problem, canonical, digest, identifier, require
from v1_investigation import Investigation, private_json, read_private, public_status
from v1_study_renewal import GRANT_EXTRAS, grant_expiry, renew
import v1_research as research


def prepare(home, commission):
    """Provision only a fresh, separate instance. Do not repurpose an existing installation."""
    import install
    marker = home / "commission.json"
    if home.exists():
        require(marker.is_file() and read_private(marker)["commission"] == commission,
                "Existing instance needs reconciliation.", 409)
        return
    from recovery import publish_instance
    from repository import sync_directory
    import tempfile
    with tempfile.TemporaryDirectory(prefix=".os-study-", dir=home.parent) as work:
        staged = Path(work) / "instance"
        require(install.initialize(install.preflight(), staged), "Concurrent installation.", 409)
        provision(staged, commission)
        sync_directory(staged / "keys")
        sync_directory(staged)
        try:
            publish_instance(staged, home)
        except FileExistsError:
            require(marker.is_file() and read_private(marker)["commission"] == commission,
                    "Concurrent installation.", 409)
        sync_directory(home.parent)


def provision(home, commission):
    """Prepare all roles before making the instance visible under its commission path."""
    marker = home / "commission.json"
    admin = LocalAPI(home, home / "keys" / "founder.key")
    expiry = int(time.time()) + 6*3600
    controllers = {}
    for role, extra in GRANT_EXTRAS.items():
        key = secrets.token_hex(32)
        options = (dict(kind="agent", editorialRole=role) if role != "worker" else
                   dict(kind="service", controller=controllers["author"]))
        row = call(admin, "general", "O03", identityRef="study-"+role,
                   fingerprint=hashlib.sha256(key.encode()).hexdigest(), **options)
        controllers[role] = row["id"]
        call(admin, "general", "O07", principal=row["id"], actions=sorted(REQUIRED.get(role, set()) | extra),
             ceiling=100, expires=expiry)
        with (home / "keys" / (role+".key")).open("x") as stream:
            stream.write(key)
            stream.flush()
            os.fsync(stream.fileno())
    call(admin, "general", "O11", id="study", revision=0, reason="One approved research commission",
         rules=[dict(id="acquire", match={"kind": "acquisition"}, outcome="allow")])
    revisions = {}
    for role in ("author", "reviewer", "validator"):
        review = call(admin, "general", "G02", id=role)
        registered = call(admin, "general", "G03", id=role, revision=review["revision"],
                          comparisonDigest=review["comparisonDigest"], reason="Pinned research role")
        revisions[role] = registered["role"]["revision"]
    private_json(marker, dict(commission=commission, roles=revisions, expires=expiry))


def authorize(home, commission, *, audit=False):
    record = read_private(home / "commission.json")
    require(record["commission"] == commission, "Different research mandate.", 403)
    team = {role: LocalAPI(home, home / "keys" / (role+".key")) for role in REQUIRED}
    target = commission["target"]
    plan = dict(topic=commission["title"], enrich=target if target["revision"] else None)

    effective = dict(record)

    def check(ctx):
        expires = grant_expiry(ctx, record)
        require(time.time() < expires, "Commission expired.", 403)
        if not audit:
            check_subject(ctx, plan)
        effective["expires"] = expires

    team["author"]("O01", {}, precondition=check)
    identities(team, "general")
    return team, effective


def main():
    # An accepted text is not lost because the host is busy while it is published.
    os.environ.setdefault("OS_CATALOGUE_SECONDS", "60")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "audit", "inspect-failure", "reconcile", "request-research", "index", "references", "check-search", "amend", "renew", "prospect", "recheck", "settle", "repair", "prepare-evidence", "blind", "study", "run", "preview-composition", "compose", "preview-agent", "check-agent", "agent", "status", "metrics", "diagnose", "handoff"])
    parser.add_argument("--home", required=True, type=Path)
    parser.add_argument("--id", required=True, help="Commission ID for revision 0, article ID otherwise.")
    parser.add_argument("--revision", required=True, type=int, help="0 for a new subject, positive for enrichment.")
    parser.add_argument("--title", required=True)
    parser.add_argument("--budget", required=True, type=int)
    parser.add_argument("--editorial-budget", type=int, default=0,
                        help="Separate total allowance for independent opinions and corrections.")
    parser.add_argument("--replace-attempt", help="Explicitly replace one unresolved editorial attempt, or any of them.")
    parser.add_argument("--dossier", type=Path, help="Stopped private study of the same clinical subject, used as leads.")
    parser.add_argument("--clinical", action="store_true", help="Apply the clinical rules to a medical article, new or published.")
    parser.add_argument("--recover", type=Path, help="Private list of statements lost since an earlier edition, to bring back.")
    parser.add_argument("--completion-reason", help="Reason recorded on the published edition to complete.")
    parser.add_argument("--meaning", help="Which subject the title means, in one sentence.")
    parser.add_argument("--cover", help="One thing that readers asked for, to explain among the rest.")
    parser.add_argument("--outline", action="store_true", help="Use the private discovery outline for the first draft.")
    parser.add_argument("--deadline", type=int, help="Stop live editorial work at this epoch second.")
    parser.add_argument("--tokens", type=int, help="Stop live editorial work before this total volume.")
    parser.add_argument("--authorized-total", type=int)
    parser.add_argument("--authorization", help="Owner decision reference. Renew reads HOME/renewals/REFERENCE.json.")
    parser.add_argument("--review-original", action="store_true", help="Authorize review of the OS-authored article")
    parser.add_argument("--outbox", type=Path)
    parser.add_argument("--receipts", type=Path)
    parser.add_argument("--source")
    args = parser.parse_args()
    execute(args)


def execute(args):
    require(args.authorized_total is None or args.action == "amend",
            "Budget changes need a separate explicit amendment.")
    require(args.authorization is None or args.action in ("amend", "renew"),
            "Authorization is only accepted for amend or renew.")
    os.umask(0o077)
    home = instance_path(args.home, new=args.action == "prepare")
    commission = dict(target=dict(id=identifier(args.id), revision=args.revision), title=args.title, limit=args.budget)
    require(1 <= args.budget <= 1000 and args.revision >= 0, "Invalid commission.")
    require(args.revision or not args.review_original, "A creation commission has no original edition.")
    if args.action == "renew":
        print(canonical(renew(home, commission, args.authorization)))
        return
    single_creation = args.budget == 1 and not args.revision
    budget = getattr(args, "editorial_budget", 0)
    require(0 <= budget <= 1000, "Invalid editorial budget.")
    require(not budget or (args.budget == 1 and (args.action in ("agent", "audit")
            or (args.action == "run" and single_creation))), "Editorial allowance outside live research.")
    replacement = getattr(args, "replace_attempt", None)
    require(not replacement or budget, "Replacement requires an editorial allowance.")
    if args.action in ("audit", "agent", "run") and args.budget == 1:
        from v1_study_incidents import monitor
        with monitor(home, args.action) as incident:
            return dispatch(args, home, commission, single_creation, budget, replacement, incident)
    return dispatch(args, home, commission, single_creation, budget, replacement, {})


def allow(study, args, replacement):
    """The owner's allowance for this run. The library lets every role use the pages opened once by OS."""
    from v1_agent_research import Library
    study.replace_attempt = replacement
    study.deadline, study.tokens = getattr(args, "deadline", None), getattr(args, "tokens", None)
    require(study.tokens is None or study.tokens > 0, "Invalid token allowance.")
    study.library = Library()
    study.allowance_notice = lambda warning: print("ALLOWANCE " + canonical(warning), file=sys.stderr, flush=True)


def continue_clinical(study, args):
    """Bind the clinical rules and the leads before the first draft. They never change afterwards."""
    path = getattr(args, "dossier", None)
    if path is None and not getattr(args, "clinical", False):
        require("clinical" not in study.state, "Resume with the clinical rules of this study.", 409)
        return
    from storage_path import storage_path
    from v1_clinical import continuation, standing
    require(path is None or not args.revision, "A stopped study creates a new article. A published one has no dossier.", 409)
    binding = standing() if path is None else continuation(read_private(storage_path(path)), args.title)
    if not study.state["turns"] and "clinical" not in study.state:
        study.save(clinical=binding)
    require(study.state.get("clinical") == binding, "Different clinical dossier.", 409)


def recover_statements(study, args):
    """Bind the statements to bring back before the first draft. They never change afterwards."""
    path = getattr(args, "recover", None)
    if path is None:
        require("recover" not in study.state, "Resume with the statements to recover of this study.", 409)
        return
    from storage_path import storage_path
    from v1_recovery_leads import binding
    require(args.revision, "Only a published subject has lost statements.", 409)
    rows = binding(read_private(storage_path(path)))
    if not study.state["turns"] and "recover" not in study.state:
        study.save(recover=rows)
    require(study.state.get("recover") == rows, "Different statements to recover.", 409)


def dispatch(args, home, commission, single_creation, budget, replacement, incident):
    from v1_investigation import live_status
    if args.action == "audit":
        require(single_creation and budget, "Audit needs a dedicated published creation and editorial allowance.")
        team, config = authorize(home, commission, audit=True)
        with Investigation(home, **commission) as study:
            study.authorize = lambda: authorize(home, commission, audit=True)
            require(study.state["phase"] == "published" and study.state.get("agentReceipt"),
                    "Only a published autonomous creation is eligible.", 409)
            from v1_editorial import cycle
            allow(study, args, replacement)
            cycle(study, team, config, budget, existing=True)
            incident["reason"] = study.state["editorial"].get("reason")
            print(canonical(public_status(study.state, local=True)))
        return
    if (single_creation and args.action in ("run", "agent")) or (args.action == "agent" and budget):
        # A published title is already admitted. Close a recorded approval if a cut
        # separated the published outcome from its local editorial receipt.
        previous = live_status(home, commission)
        if previous and previous["phase"] == "published" and previous.get("liveResearch"):
            if args.action == "agent" and budget and previous.get("editorial", {}).get("status") == "approved":
                from v1_agent_research import verified
                from v1_editorial import approvals, finish, manuscript
                with Investigation(home, **commission) as study:
                    require(study.state["phase"] == "published" and verified(study),
                            "Published study receipt changed.", 409)
                    approvals(study.state, manuscript(study.state))
                    if study.state["editorial"]["status"] == "approved":
                        finish(study, study.state["outcome"])
                    previous = public_status(study.state, local=True)
            print(canonical(previous))
            return
    if args.action in ("status", "metrics", "diagnose"):
        status = live_status(home, commission, metrics=args.action == "metrics",
                             diagnose=args.action == "diagnose")
        require(status is not None, "No research commission.", 404)
        print(canonical(status))
        return
    if args.action == "prepare":
        prepare(home, commission)
    if args.action not in ("status", "handoff"):
        team, config = authorize(home, commission)
    with Investigation(home, **commission) as study:
        study.authorize = lambda: authorize(home, commission)
        if args.action in ("inspect-failure", "reconcile"):
            from v1_study_recovery import reconcile
            print(canonical(reconcile(study, apply=args.action == "reconcile")))
            return
        if args.action == "amend":
            actor = LocalAPI(home, home / "keys" / "founder.key")("O01", {})
            require(actor.get("founder") is True and actor["id"] == "founder", "Founder required.", 403)
            study.amend(args.authorization, args.authorized_total)
        elif args.action == "references":
            from v1_library import follow_references
            print(canonical(follow_references(study)))
        elif args.action == "index":
            from v1_library import index
            print(canonical(index(study)))
        elif args.action in ("prospect", "check-search"):
            print(canonical(research.prospect(study, check=args.action == "check-search")))
        elif args.action == "recheck":
            previous = study.state.get("assessment", {})
            legacy = previous and not previous.get("reviewScope")
            require(study.state["phase"] == "held" and (study.state.get("blocked") == "changed" or legacy)
                    and not study.state.get("plan") and study.remaining() >= 4, "No eligible reassessment.", 409)
            if legacy and previous not in study.state.get("priorAssessments", []):
                study.save(priorAssessments=study.state.get("priorAssessments", []) + [previous])
            research.assess(study)
        elif args.action == "settle":
            research.settle(study)
        elif args.action == "prepare-evidence":
            if not study.state.get("awaitingEditorial"):
                research.consolidate(study, evidence_only=True)
        elif args.action in ("request-research", "repair"):
            if args.action == "request-research" or study.state.get("plan"):
                from v1_study_recovery import request_research
                request_research(study, team)
            if args.action == "repair":
                research.consolidate(study)
        elif (args.action in ("preview-agent", "check-agent", "agent")
              or (args.action == "run" and single_creation
                  and study.state["domain"] == "general" and not study.state.get("brief")
                  and not study.state.get("budgetAmendments"))):
            from v1_agent_research import acquire
            allow(study, args, replacement)
            continue_clinical(study, args)
            recover_statements(study, args)
            reason = getattr(args, "completion_reason", None)
            if reason is not None:
                require(args.revision and 0 < len(reason) <= 200, "Invalid completion reason.")
                if not study.state["turns"] and "completionReason" not in study.state:
                    study.save(completionReason=reason)
            require(study.state.get("completionReason") == reason, "Different completion reason.", 409)
            meaning = getattr(args, "meaning", None)
            if meaning is not None:
                require(0 < len(meaning) <= 300, "Invalid meaning.")
                if not study.state["turns"] and "meaning" not in study.state:
                    study.save(meaning=meaning)
            require(study.state.get("meaning") == meaning, "Different subject.", 409)
            cover = getattr(args, "cover", None)
            require(cover is None or 0 < len(cover) <= 500, "Invalid point to cover.")
            if cover and not study.state["turns"] and "cover" not in study.state:
                study.save(cover=cover)  # A text already begun keeps what it was asked.
            outline = read_private(home / "outline.json") if getattr(args, "outline", False) else None
            if outline is not None and not study.state["turns"] and "outline" not in study.state:
                require(isinstance(outline, dict) and len(canonical(outline)) <= 20000, "Invalid discovery outline.")
                study.save(outline=outline)
            require(study.state.get("outline") == outline, "Different discovery outline.", 409)
            require(not args.revision or args.review_original, "Confirm the current original.", 403)
            receipt = acquire(study, team, config, preview=args.action == "preview-agent",
                              check=args.action == "check-agent", editorial_budget=budget)
            incident["reason"] = study.state.get("editorial", {}).get("reason")
            if args.action in ("preview-agent", "check-agent"):
                print(canonical(receipt))
        elif args.action in ("preview-composition", "compose"):
            from v1_note_composition import compose
            require(args.review_original and args.revision, "Confirm the current original.", 403)
            receipt = compose(study, team, config, preview=args.action == "preview-composition")
            if args.action == "preview-composition":
                print(canonical(receipt))
        elif args.action == "blind":
            research.blind(study)
        elif args.action in ("study", "run"):
            from v1_study_campaign import publish, incumbent
            require(study.state["phase"] in ("research", "review"), "Review prior outcome first.", 409)
            if args.action == "run" and args.revision:
                require(args.review_original, "Confirm rights to review this original edition.", 403)
                current = digest(incumbent(team, commission))
                require(current == study.state.get("authorizedOriginal", current), "Edition changed.", 409)
                study.save(authorizedOriginal=current)
            if study.state["phase"] == "research":
                research.research(study)
            while study.state["phase"] == "review" and args.action == "run":
                publish(study, team, config)
                if (study.state.get("blocked") != "further-research" or study.remaining() < 5
                        or not research.consolidate(study)):
                    break
        elif args.action == "handoff":
            from v1_campaign import deliver
            from storage_path import storage_path
            require(study.state["phase"] == "published" and not study.state.get("export")
                    and args.source and args.outbox and args.receipts, "Unconfirmed or repeated transfer.", 409)
            study.save(export=deliver(home, study.state["outcome"], args.source,
                                      storage_path(args.outbox), storage_path(args.receipts)))
        print(canonical(public_status(study.state, local=True)))


if __name__ == "__main__":
    import signal
    # A stop closes the model client, which runs in its own session, before this process ends.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit("Stopped."))
    try:
        main()
    except subprocess.TimeoutExpired:
        sys.exit("The host is too busy, try again later.")
    except (RuntimeError, Problem, ValueError, OSError) as exc:
        sys.exit(str(exc) if isinstance(exc, (Problem, RuntimeError)) else type(exc).__name__)
