# Supervisor succession and recovery

See the [supervisor launcher](../scripts/dev/agents/README.md) for client controls and [instance administration](../docs/guides/administration.md) to verify the successor's actual access.

## Authority and transfer

The operator approves scope and authorizes every transfer. Naming a client in the [launcher](../scripts/dev/agents/README.md) is that authorization. One supervisor owns
the project at a time. Quota loss, a missing session or access to a checkout
never promotes a successor.

1. First follow the [read-only preflight](#read-only-preflight). Publish a clean checkpoint covering decisions, assignments, paused campaigns,
   knowledge versions, editorial reviews, incidents and next actions.
2. Have the incoming supervisor explain that state without conversation history.
   Check its private records, quota and [operator route](../docs/governance/supervision.md#communication).
3. Record one durable transition. On failure, the previous holder remains. If
   ownership is unclear, dispatch nothing until the operator settles it.

Keep client conversations separate and never replay a transcript. A transfer
changes no permission, editorial responsibility, application provider or budget.

## Read-only preflight

From outside the supervising conversation, `bash scripts/dev/adp.sh --status` identifies the designated holder without opening a client. From within that conversation verify the current binding with `bash scripts/dev/adp.sh --check-holder`. If it fails, do not act. A status line alone never grants authority. Inspect the active register and original approval, expiry, replacement, cancellation, holder, version and revision. If a GO predates a replacement or stop, reject it even on the same revision. If current authority is unknown, stop at inventory. The transfer command alone cannot detect an expired or superseded mandate. Never run `--open` as a diagnostic.

Ordinary launcher startup may resume the acquisition service when `app/var/forge-os/instance` exists without the adjacent `stopped` marker and no worker holds its lock. Check file presence, the existing service and private campaign evidence read-only. Missing markers grant no authority. Do not start a client, call resume or change a marker for this check. See [outstanding guards](backlog.md).

## Editorial independence

Supervision confers no editorial vote. The supervisor cannot supply a missing
review or final approval. After corrections, new independent votes apply only to
the corrected edition. Until final approval, retain the previous published edition and the unresolved objection.

## Campaigns and knowledge

The application owns acquisition, source selection, writing, review, corrections and validation. A supervisor commissions only approved work through OS. Never draft a result, seed a benchmark or replace a missing vote. A supervisor change does not change application clients. Agents may complete the editorial cycle without a human vote. Preserve the independence of writer, reviewer and validator and the edition each assessed.

Use the [investigation manual](../app/manual/investigate.md#diagnosing-stalled-work) and the [operating contract](../docs/specifications/current/acquisition.md). Read status for the existing commission on the authorized instance. Match campaign, title, stable ID, base edition, current attempt, objections, pending votes, locks, charges, next scheduled run and delivery receipts. Check both incident recipients separately. Never manufacture a wake-up or replay a missed schedule. A technical fault must be visible to operator and supervisor. Treat a reviewer objection as work for the writer. Compare vetted sources for coverage as well as reliability. Verify that every supported statement survives revision.

Check the [catalogue](../knowledges/README.md) against the reviewed record, history and generated Markdown. Check relations and assets separately. Reconcile applied, committed, remotely preserved, merged and deployed states independently. A public checkout cannot recover private queues, identities, uploads or an installed instance.

## Resuming work

Reconcile existing work before dispatching anything.

| Situation | Action |
| --- | --- |
| Paused campaign | Confirm its commission, knowledge version, remaining budget and pending reviews. Preserve the allocation. A pause is not permission to resume. |
| Finished mission | Compare the receipt, lock, report and exact diff. A successful exit is not approval. |
| Codex mission without final supervisor status | Run `python3 -B scripts/dev/agents/launch-wave.py reconcile NUMBER`. |
| Interrupted Claude mission | No reconciliation command is documented. Inspect the available evidence including provider usage, lock and terminal report. Escalate unresolved effects. |
| Missing terminal receipt | Treat completion as unproven. Keep the debit and do not retry automatically. |
| Known failed mission | Verify the digest, evidence, work directory and absence of external effects before using `--retry-failed`. |

## Budgets and duplicates

Track campaign budgets separately from mission limits. Carry forward settled
charges and unresolved debits, and deduct each settled request once. A renewed
quota window does not increase an approved budget. That requires an authorized
amendment. Unknown Codex quota permits approved work, but never extra credits.
Enabled or unverified Claude overage billing blocks dispatch.

Reuse the original item identifier and check for existing subjects before
dispatch. After a lost receipt, confirm the original effect instead of repeating
the request.

## Approvals

Carry an approval forward only with its private evidence and exact scope, digest
or edition. Changed content needs fresh approval. A digest identifies what was
reviewed. Only the operator's mandate confers authority.

## Loss of private state

1. Stop dispatch and look for the original `local/` state. Do not launch
   `adp.sh` to recover it. A first call creates a new thread.
2. Restore public decisions, specifications and delivered revisions from Git.
   Mark approvals, debits and active assignments without evidence as unknown.
3. Check for surviving sessions, locks and external effects. Never recreate a
   missing receipt from memory.
4. Ask the operator to confirm ownership, budgets and approvals before resuming.

See [governance](../docs/governance/README.md),
[acquisition scenarios](../docs/governance/acquisition.md) and
[mission recovery](../scripts/dev/agents/README.md).
