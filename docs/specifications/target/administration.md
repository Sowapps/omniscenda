# Remote administration of an OS instance

The [operator decision](../../decisions/README.md#remote-administration) applies to the FORGE and production separately. The designated project supervisor (ADP) needs versioned tools that use authenticated OS APIs. The supervisor must be able to operate the named instance from the FORGE, check the result after reconnecting and report any missing authority. Accepting this capability grants no access.

## Identify the supervisor remotely

The [installed lookup and client](../current/access.md#supervisor-identity-and-limits) now implement the check on configured instances. The following criteria remain to be verified on each actual installation, including production after separate authorization. A FORGE rehearsal never certifies an unprovisioned account.

**Operator outcome.** On a new session or handover, determine whether the expected supervisor account exists on each instance, whether the current credential works and which actions are available. Answer those three questions separately. Make this a read-only operation.

Start with [existing account operations](../../../app/manual/accounts.md) and [supervision](../../../app/manual/campaign.md#supervision). The current identity and grants are available through `GET /v1/me` and `GET /v1/grants`. The directory at `GET /v1/actors` is reserved to the founder. Current supervisor grants cover programmes and title acquisitions. A browser inspection session is read-only. Hosting access and an OS identity have separate authority.

| Situation | Required result |
|---|---|
| An authenticated response matches the expected instance and supervisor | Report identity, account status, effective permissions by domain, limits and expiry. Identify missing permissions for the requested operation. |
| The account is active but a grant was revoked | Report the missing action. Keep the account and do not retry the action under another identity. |
| The key is missing or rejected | Report authentication unavailable or refused. Verify account existence independently when authorized. A 401 alone cannot establish absence. |
| An authorized account check finds a suspended, expired or unkeyed account | Identify the condition and the permitted recovery path. Preserve the existing account and its history. |
| An authorized check confirms absence | Report the missing account on this instance. Never register one as a side effect of inspection. |
| The instance is unreachable, gives an incomplete answer, or identifies a different instance or actor | Report the mismatch or unknown state. Prevent a write to the wrong destination. |

The [bound lookup](../../guides/administration.md#check-access-before-acting) is implemented. Verify provisioning, rotation and recovery on the intended installations, including after a restore. Keep keys, fingerprints and session material out of reports and Git. Do not expose a public account lookup, give the supervisor the founder credential or weaken protected human decisions.

## Operate the instance

The [per-instance controls](../current/exchange.md#settings) now include one manual receive that preserves the pause. Confirm the worker acknowledgment on each installation separately. The production relay and the application's own exchange worker must be distinguished.

**Operator outcomes.** Inspect the shared agenda, workers, capacity and incidents. Control authorized work across creators within the granted scope. Use the [programme requirements](acquisition.md#production-operation) for scheduling and editorial boundaries. Obtain diagnostics and recent errors for this project on demand. Distinguish application state from hosting telemetry. Make missing evidence explicit.

For knowledge exchange, show the configured source, actual edition, received revision, last successful transfer, pending changes and conflicts. Request an immediate synchronization, disable automatic exchange and re-enable it independently of the acquisition queue. Report work already in flight. A restart must preserve the chosen automatic mode. A scheduled check while disabled must not import changes. Define how a deliberate one-time synchronization behaves while paused before implementation. Follow the [exchange rules](exchange.md) for admission, withdrawals and competing revisions.

## Diagnose failures and prepare recovery

The [application diagnostics](../current/access.md#supervisor-identity-and-limits) and existing programme controls are exercised separately from hosting. Remaining production work includes provisioning, decoder observation, correlation with host errors and recovery authority.

**Required outcome.** From the supervisor tools, inspect the installed versions and component health, request recent project errors and see whether the scheduler, writer, exchange and decoder are working. Include time of observation, last success, unavailable signals and the affected instance. A successful public page alone cannot establish worker health. An empty error list with no telemetry must be distinguishable from a healthy observation period.

**Proposed controls.** Use bounded time ranges, redaction and least-privilege queries for a single project. Correlate an interrupted action with its receipt and later outcome. Before a destructive recovery, identify the latest verified backup, its coverage and missing state. Preview an isolated restore and check withdrawals, unsent work, outstanding quota, grants and session invalidation. Identify who can authorize the switch and undo it. Preserve a safe copy if verification fails. Remote backup creation, restoration and emergency account management need explicit authority decisions.

## Select and restore versions independently

**Operator outcomes.** Show the deployed code revision and the active knowledge edition separately. For either, select a tag, commit or branch, inspect what would change, request deployment and return to a previous version. Verify what actually became active. A code rollback must preserve the selected knowledge edition and a knowledge rollback must leave the code unchanged.

**Acceptance conditions.** Resolve a moving reference to an exact revision before approval. A changed reference must never silently change the approved revision. Check compatibility, current restrictions and outstanding local work before switching. Never reintroduce withdrawn material through rollback. Preserve the last working pair on failure and report a safe recovery path. Keep a deliberate knowledge rollback from being immediately undone by the automatic exchange.

The [isolated adapter](../current/exchange.md#independent-version-selection) exercises both components. The production integration remains open. Code delivery is a hosting operation subject to operator approval. Production never replaces its own running code. Distinguish a request, an approval, a completed deployment and a verified running revision. If the host accepts only tags, report the limitation for other references. Confirm authenticated host handoff, backups, compatibility, running-process verification and rollback on that installation separately.

## Evidence before claiming autonomy

Verify the designated supervisor on the server before any programme command or replay. An unrelated supervisor with a valid grant is not the designated operator. Reject remote supervisor writes even if both the instance header and local configuration are lost. Measure the exact readable inventory after the test addition as well as on a stationary catalogue. Rehearse on isolated, consistent copies of the active edition without importing live receipts or private metadata.

Exercise the [lost push safeguards](../current/exchange.md#independent-version-selection) during a hosted source migration. Reconcile any earlier unconfirmed push under its original installation before cutover. A read after a lost response can establish commit presence at the configured address, never attribute the push to an installation. Distinct installations require distinct provisioned identifiers. At handoff verify that the local command and service use the same binding and that both service reports and H03 distinguish observations from acknowledgements.

Verify the [manifest and origin checks](../current/exchange.md#independent-version-selection) again on hosted volumes, including a copied knowledge root and changed remote.

Repeat the [recovery and inventory checks](../current/exchange.md#independent-version-selection) during production qualification with actual host backups, the hosted source, and signals emitted after recovery.

During host integration repeat the [instance copy, source and backup checks](../current/exchange.md#independent-version-selection) alongside verification of the mounted knowledge root, release slots and subscription windows at the admission ceiling.

Verify the [missing-edition refusal](../current/exchange.md#independent-version-selection) on the hosted volume. A release must never replace a missing pin or bring back a withdrawn record.

Verify the [pinned startup checks](../current/exchange.md#independent-version-selection) with every production image change. A different bundled catalogue must leave the selected edition and inventory unchanged until explicit resumption.

For production, retain the [interrupted deployment controls](../current/exchange.md#independent-version-selection) during a cut between the reader pointer and its metadata.

Repeat the [offline pinning and executing API checks](../current/exchange.md#independent-version-selection) during host integration. Preserve the selected edition across restarts and reject stale workers despite an up-to-date web root.

Retain the [isolated host guarantees](../current/exchange.md#independent-version-selection) during production integration. Require running handler evidence on every serving process in a replicated installation.

Repeat the [destination and live serving checks](../current/exchange.md#independent-version-selection) during production qualification. Confirm scheduler observation independently of the writer, including the production host's own timers.

The v1.7.0 candidate is qualified on two isolated FORGE instances. A dedicated service identity, independently provisioned and revocable, may inspect only the configured supervisor reference in one domain. Account inspection cannot register actors or obtain their credentials. A change of client keeps the same project identity. Missing authority or a mismatched instance must fail closed.

An authorized one-time receive while paused leaves the schedule paused. A completed switch to an older edition pins that selection until explicit resumption. An exchange in progress must be distinguished from pending and completed requests. The delivery adapter runs outside the web process. Exercise it with disposable releases and a private knowledge remote, including incompatible revisions and a host that only accepts tags. No production authorization follows from a successful rehearsal.

Demonstrate each operation as the designated supervisor on the intended instance, within its mandate. Record the actor, instance, scope, requested and observed revisions, outcome and time without secrets. For an interrupted request, retrieve the original outcome before retrying. Repeating the same intent must not duplicate work. Verify denied access, revoked grants, an unreachable instance, a conflicting transfer and recovery after interruption. Never count an administrator acting in the supervisor's place as proof of autonomy.
