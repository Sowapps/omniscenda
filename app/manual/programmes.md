# Acquisition programmes

A three-role campaign accepts `questions` in A01 or A04 changes, with 1 to 12 distinct strings of up to 1024 characters. A01 alone accepts an [addition](campaign.md#coverage-and-additions) through `enrich`. This requires explicit questions and a single occurrence. These fields do not extend the scheduling supervisor's authority.

For these jobs A10 includes `coverage` with `reports` keyed by author, reviewer and validator and `approvals` keyed by reviewer and validator with their boolean verdicts. Incomplete extractions carry an empty approvals object. An incomplete extraction with missing sections or source gaps returns only the author assessment. Each role supplies 1 to 24 findings with `question`, `status`, `reason` and `claimIds`. Reasons are limited to 500 characters. Only `covered` uses nonempty references to the submitted claims. Other states are `essential`, `optional`, `uncertain` and `excluded`. Each required question appears once per role. The server computes blocking status. A03 shows the last result for the selected plan. A11 retains the original result, grouped findings and evidence checks.

The private application routes A01–A18 to `v1_programmes.handle(ctx, data)`. The
transport authenticates the operation and domain, supplies `Context`, and commits
or rolls back the entire call under SQLite `BEGIN IMMEDIATE`. Times are Unix
seconds. Amounts are integers in the provider's configured unit. IDs used below
are illustrative. Replace them with IDs returned by the service. Mutation
revisions are integers. Read filters `revision`, `dueBefore`, `since`, `before`,
`limit`, and `cursor` also accept decimal query strings. Paged responses contain
`items` and an opaque `next` cursor.

A plan or result stays pending until an applied decision supplies its status and
`decisionId`. A proposed revision has its own ID and a link to the exact base
revision. Programme budget, pause and occurrence identity follow the original
plan ID across revisions. An approved successor controls new runs. Stale
predecessors and competing protected or approved successors block a run.
An operator grant allows a scoped human to act across owners within the domain.
An ordinary agent can operate on its own plans and jobs within its grant.
An author agent may register a package with A26. Supply the entries, their
canonical digest, the source and rights evidence. Use the resulting package
ID and revision with A14. Resume with the saved offset and inspect staged
items with A15. A repeated page preserves the original item and result IDs.
For new registrations the same A26 request ID, actor, domain and payload
recover the package even after a restore without transport receipts.
A changed payload conflicts. For older packages keep the original ID and
revision and reconcile an uncertain result before starting over.
For manual research, register a separate service under the author, grant it
A27, A10 and A18 and use the exact attempt and host for the lease and report.
The service cannot report an incidental result. Its lease ends no later than
the service, its author or the effective acquisition and claim grants.
Settle the reservation before starting an incompatible import.
An actor ceiling applies to each reservation. A founder still needs approved
plans and known capacity and is subject to plan and provider ceilings.

## Plans and runs

| Action | Example input | Result |
| --- | --- | --- |
| A01 Create a plan | `{"topic":"Catalogue review","scope":"One edition","sources":["ev-1"],"recurrence":"once","timeZone":"Europe/Paris","deadline":1800000300,"provider":"local-provider","limits":{"budget":60,"perRun":30}}` | Pending `plan` and its `review`. Sources are evidence IDs. Optional `claims` carry the ID, text and evidence IDs. `sourcePolicy` and `roleRevisions` record settings to freeze into the job. |
| A02 List plans | `{"status":"approved","owner":"operator","topic":"Catalogue review","dueBefore":"1800000400","limit":"10"}` | Page of domain plans. The due filter uses the plan deadline. Topic matches the exact stored topic. |
| A03 Inspect a plan | `{"id":"plan-1","revision":"1"}` | Selected `plan`, current revision, active or resumed pause, job counts, cost ceiling and earliest queued run where available. Omitting revision selects the head. |
| A04 Propose changes | `{"id":"plan-1","revision":2,"changes":{"scope":"One section"},"reason":"Narrow the review"}` | Pending successor, `review` and `changed` fields. The approved original remains effective until a controlling decision on its successor. |
| A05 Simulate a run | `{"id":"plan-1","revision":2,"windowStart":1800000000,"windowEnd":1800000080,"amount":30,"expiresAt":1800000060,"pretendAt":1800000001}` | `eligible`, a prospective reservation or blocked reason, and `expectedShortfall` when known. Uses the same budget rules as a real reservation and makes zero writes. |
| A06 Pause | `{"id":"plan-1","revision":2,"reason":"Check a rights report","until":1800000070}` | Pause record with revision, and stopped jobs with retained checkpoints. `until` is a reconsideration time. The pause requires explicit resumption. |
| A07 Resume | `{"id":"plan-1","revision":2,"pauseRevision":1,"reason":"Review resolved"}` | Resumed pause and the state `explicit-window-required`. Outstanding usage blocks resumption. The actor who set a human pause or the founder can reverse it. A founder pause requires the founder. |
| A08 Queue a run | `{"planId":"plan-1","revision":2,"windowStart":1800000000,"windowEnd":1800000080,"amount":30,"expiresAt":1800000060}` | `job` and `reservation`, created together. An identical slot binding returns its persisted receipt. An equivalent A17 reservation can be attached once. |
| A09 List runs | `{"planId":"plan-1","status":"queued","since":"1800000000","limit":"10"}` | Page of acquisition jobs, with plan, attempts, checkpoint, and outcome. Optional `worker` selects the recorded worker, and `before` is exclusive. |

`recurrence` accepts `once`, `daily`, and `weekly`. Occurrences use the local
date or ISO week at `windowStart` for repeating plans. A one-off plan has one
programme-wide occurrence. A run window fits within the deadline, lasts at most
24 hours and contains the acceptance time. The controller supplies an explicit
window for A08. T01 and T02 manage ranked targets.


## Findings and review

| Action | Example input | Result |
| --- | --- | --- |
| A10 Report findings | `{"origin":"Incidental catalogue review","edition":"edition-1","accessBasis":"ev-1","claims":[{"id":"claim-1","text":"Example finding","evidence":["ev-1"]}],"gaps":["Missing page"]}` | Pending `result` and `review`. For scheduled work replace `origin` with `jobId`, `jobRevision`, `hostId` and `attemptId` for the assigned running attempt. A scheduled report also returns the completed job. |
| A11 Inspect a result | `{"id":"result-1"}` | Result, decision ID and linked proposal IDs. Details are withheld when a recorded evidence revision or permission is no longer current. |
| A12 Inspect impact | `{"id":"result-1","revision":2}` | Known evidence lineage per claim, distinct linked origin groups, unavailable evidence and affected draft proposals. Check independent origins separately. Exposure reflects the current publication state. |
| A13 Propose findings | `{"id":"result-1","revision":2,"claimIds":["claim-1"]}` | Draft receipts and already linked duplicates. The current result must be approved and its evidence revisions and citation rights must still be valid. Selection uses exact finding IDs. |

A10 requires a finding or an explicit gap. Findings bind authenticated
citation-eligible evidence and the exact revisions consulted. This is intake
for review. Review and draft creation use the project modules.

## Staging registered imports

| Action | Example input | Result |
| --- | --- | --- |
| A14 Stage an import | `{"packageId":"package-1","packageRevision":1,"digest":"0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef","mapping":{"key":"ref","text":"statement","edition":"edition"},"rights":"ev-1","source":"ev-1","offset":0,"pageSize":25}` | Staging `job`, checkpoint `nextOffset`, counts and replay indicator. Use the actual registered digest and pass the returned offset for the next page. |
| A15 Inspect staging | `{"id":"import-1","limit":"20"}` | Job plus page of staged, duplicate or quarantined entries. Eligible entries have pending acquisition results. Quarantined entries include reasons. |

Trusted registration writes a scoped `importPackage` with status `registered`,
`entries` (up to 10,000 JSON entries), `digest` (SHA-256 over the canonical
entry array), `source` (authenticated edition evidence eligible for citation)
and `rights` (authenticated evidence eligible for retention and citation).
A14 checks the exact package revision and binds the mapping and rights before
staging. Within the same stage, an identical registered row with a repeated
item key links to the first result. Any content difference, including an
unmapped field, quarantines that repeat. Inspect its reason with A15. A
repeat from a stage predating row digests also requires inspection. Earlier
receipts and results remain unchanged. Each page is an independent transaction. The first page
starts at offset zero. A page may contain up to 100 entries. For a retry, keep
the exact original offset and page size. An overlap, an unrecorded page
or a changed size at a completed offset returns 409. Inspect A15 for the
current checkpoint before continuing an older stage without page receipts.
Inputs are
trusted registered records and their IDs. The operation has no filesystem or
network import path.

## Capacity and jobs

| Action | Example input | Result |
| --- | --- | --- |
| A16 Inspect capacity | `{"provider":"local-provider","window":"short-1"}` | Provider, unit, aggregate availability, missing or stale observation flag, unresolved usage flag and active window details. The optional selector filters window details only. |
| A17 Reserve capacity | `{"planId":"plan-1","revision":2,"windowStart":1800000000,"windowEnd":1800000080,"amount":30,"expiresAt":1800000060}` | Stable `reservation` bound to programme occurrence and attempt. Every configured active window is charged once. `provider` defaults to the approved plan provider. |
| A18 Reconcile usage | `{"id":"acquisition-1","revision":1,"attemptId":"attempt-1","actual":24,"reason":"Meter receipt"}` | Updated reservation, overrun and capacity. Supply `actual:null` for unknown usage of an attached stopped or completed attempt. Supply zero to cancel an unattached reservation. Repeating confirmed usage returns the existing settlement. |

The operator supplies through A25 a trusted `capacity` record keyed by provider, with `unit`,
authorized `domains`, `required` window classes and `windows`. A window has a
stable per-period `id`, `class`, `startsAt`, `endsAt`, `observedAt`,
`refreshAt`, `remaining` (integer or null), `protected` and optional
`nextRenewal`. Keep active IDs stable across observations. Supply a
conservative remaining allowance before the local ledger debits in that
window. The module subtracts local confirmed debits, reservations, uncertain
usage and protected reserve. Reconcile incoming meter observations
to this convention before updating snapshots. A percentage alone leaves the
integer amount unknown. The ledger is shared across the provider's authorized
domains. Unknown required windows and unresolved usage block new commitments.
Expiry does not clear an unresolved debit.

O14 and O15 read `job` records. O16 must preserve attempts, the checkpoint and
the reservation when marking a job stopped. An authorized human or meter
service confirms actual use through A18. For HTTP or console reports, claim
through A27 with the worker host. Keep the same host and worker for A10.
The earlier `claim_acquisition_attempt(ctx, data)` helper is internal to the
trusted legacy worker. It uses A08 and binds the internal result handler to
the assigned worker without issuing a host lease. Never mix that helper
with a routed A10. Dedicated programme services must use A27. O17 uses `retry_acquisition(ctx, data)`, with the
job `id`, `revision`, previous `attemptId`, `expiresAt` and `reason`.
The original slot, plan revision and checkpoint apply. The previous debit
must be settled. A stopped job requires the founder or a trusted
`retryAllowed` flag derived from the stop's authority. See the worker manual for
execution and recovery.

A stale revision, blocked authority, exhausted budget or unavailable capacity refuses the mutation.

## Follow acquisition origins

Use the console with the current domain and a scoped actor. Both commands
take the current proposal ID and revision. A stale revision gives 409.
No command below changes an approval.

* A30 `acquisition:origins` takes `{"id":"proposal-1","revision":2}`.
  Grant A30, P05 and D09 and verify proposal access. The response includes
  `origins`, `appliedDecisions` and `articleCorrections`. Rights limit the
  coordinates returned. A11 enables result lookup, A09 and A15 add plan or
  package details. A21 and A23 enable linked requests. L01 allows matching
  owned discovery conversions. A hidden or unlinked origin cannot establish
  absence of prior work. Private request text and reasons are omitted.
* A31 `acquisition:link-result` takes e.g.
  `{"id":"proposal-1","revision":2,"resultId":"result-1","resultRevision":3,"claimId":"height"}`.
  Grant A31, A11 and A13 to the author. The editable proposal must already
  include the exact finding from an approved result with valid evidence.
  It returns the bound identifiers and revisions. A conflicting binding
  gives 409. Use A13 for a new proposal. Access failures can return 403 or
  404. Revoked evidence blocks replay.

For a contribution, resume P03 with the original request identifier and
input. For a discovery, convert the finding with L03 and keep its request
identifier. Only revision one carries the discovery origin. A revised request can be linked separately. For either kind of request, inspect A21, link the current part
and proposal with A23, then check A21 with review scope. When a subject is
provisional, match its title before linking. Reassess coverage after
publication. For a manual programme resume A09 and A11. For an import
inspect A15 and A11. Use A30 before repeating work. P03 and A31 preserve
replay references for new operations across restore. An identical request
identifier with changed input conflicts. Reconcile older attempts manually.
