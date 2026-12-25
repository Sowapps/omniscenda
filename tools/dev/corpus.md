# Corpus desk

Run this optional supervisor from the checkout root with Python 3 and the
application's installed PHP CLI. Use the existing initialized local instance
selected by the console's normal configuration. Select the object's domain
explicitly when it differs from `general`.

```sh
python3 -IB tools/dev/corpus.py queue --key-file /path/to/authorized.key
python3 -IB tools/dev/corpus.py queue --pages 3 --domain catalogue --key-file /path/to/authorized.key
python3 -IB tools/dev/corpus.py request need-example --domain catalogue --revision 2 --key-file /path/to/authorized.key
python3 -IB tools/dev/corpus.py request need-example --scope review --domain catalogue --revision 2 --key-file /path/to/authorized.key
python3 -IB tools/dev/corpus.py acquisition-job acquisition-example --revision 4 --key-file /path/to/authorized.key
```

The Python tool passes the supplied path directly to `php app/bin/console`
with `--key-file` and sends a JSON query on standard input. The application
console handles credential access and authorization. The wrapper issues actor
GET operations only. The application records its normal audit entries and
can initialize missing storage, so use an already initialized instance.
A filesystem that forbids all writes is incompatible with ordinary audited
reads. The tool has no third-party Python dependencies or installation step.

## Find and resume work

`queue` reads one page of up to 20 items per granted list by default.
`--pages` accepts 1 through 5 and sets the maximum per list. The summary
uses personal A20, A02, P04, D01, D08 and O14. It follows each list's own
cursor and keeps the first observation of each ID within that list.
`hasMore` describes the final page read. The desk keeps cursors private.
Repeated or invalid cursors stop the command with exit 1 and no report.

In multi-page mode the desk refreshes domain grants before further list
reads and before reporting. Losing a list grant during the scan stops the
command. Follow the returned `inspect` arguments with the same credential.
The application checks access to the item on each read. A scan spans
separate reads, so concurrent changes can affect coverage and revisions.

For writes, use the standard application command with the actual current
revision, original actor where required and a stable request ID. Never
replace a missing grant by changing identity. A reader request can be
revised with A22, assessed with A23 or rechecked after publication. A
discovery can become a separate request through L03. A plan needs an
applied decision and a reservation before a run. The founder or a delegated
author can register a package with A26. A14 stages it under verified rights.
P07 checks an editable proposal and reports evidence blockers. P08
submits an eligible revision for independent review. An unauthenticated
source needs an independent verifier with P14. A dedicated agent or an
authorized human may act. Keep author, verifier, reviewer and validator
controllers separate. See the [request guide](../../app/manual/requests.md)
and [decision workflow](../../app/manual/decisions.md).

## Select the identifier

| Kind | Official read | Identifier and observable state |
| --- | --- | --- |
| `request` | A21 `request:show` | Personal request receipt ID. Shows recorded state, archive status and counts from the latest assessment of the current revision, including current answer availability. |
| `programme` | A03 `acquisition:show` | Plan ID, including the separate ID of a successor when applicable. Shows plan status, programme pause and recorded next-run state. |
| `discovery` | L01 `proposal:relations` | Editable proposal ID. Shows unanswered question count and dependency recheck status. The application limits this view to the draft author. |
| `import` | A15 `import:show` | Staging job ID from A14. Shows checkpoint offsets and outcome counts on the requested page. Follow the returned read arguments for the next page. |
| `proposal` | P05 `proposal:show` | Draft ID. Shows status and the application's workflow hint for the current revision. |
| `measurement-receipt` | P02 `proposal:receipt` | External receipt ID from P01. Shows the original measurement disposition and links to the bound draft revision when granted. |
| `review` | D03 `review:show` | Review case ID. Shows case status, subject revision changes, assessment currency and review-job availability. |
| `decision` | D09 `decision:show` | Decision ID. Shows recorded or applied status, controlling and effective flags, and effect counts. |
| `job` | O15 `job:show` | Job ID. Shows job status and stop or recovery flags. For an acquisition job, follow W05 for usage and effect reconciliation status. |
| `acquisition-job` | W05 `worker:queue` | Acquisition job ID. Shows queue blockers, unresolved usage and uncertain effects. |
| `result` | A11 `acquisition:result` | Acquisition result ID. Shows review status and whether current evidence permits access to the result details. |

`request --scope review` uses A21's private editorial scope. It requires
A21, A23 and D09 in the selected domain. A21 checks access to the receipt
and the desk refreshes domain grants before reporting. `intakeOrigins`
shows recorded request revisions, assessment, part, target and proposal
IDs, and linked proposal revisions. Each projected applied decision
contains its ID, reviewed and applied subject revisions, controlling and
effective flags, and a fixed wiki effect status when present. Follow-up
reads use those explicit IDs and current grants. D09 checks access again.

The report includes up to 20 origins and up to 20 applied decisions per
origin, in the order A21 returns them. `originCount` and
`appliedDecisionCount` give the respective totals. Reasons, requester and
linking actor details, request wording and raw decisions stay private.
An empty trace records zero links. A stale `--revision` returns exit 3
and suppresses the trace and follow-ups.

Retain the identifiers returned by the originating workflow. The same
identifier works for an authorized console lookup after web intake. A29
request-import checkpoint receipts and A26 registered packages have no
by-ID GET in this catalogue. Consult the originating receipt for A29 or use
A15 with the A14 staging job ID for registered packages already staged.
For a lost response to a new A26 registration, repeat the same actor,
domain, request ID and payload. The stable package ID survives a restore.
Keep the original receipts for older packages. A committed A29 page can
return its receipt even when new pages are temporarily blocked.

## Interpret the report

- `--revision` pins the lookup. A03 and P05 can select a historical
  revision. Other reads return the available record and the desk compares
  its revision locally. Exit 3 marks an observed mismatch or a historical
  record. A current-only mismatch reports the observed revision and
  suppresses its state. Both cases suppress follow-ups. Without
  `--revision`, the report records the revision it observed.
- `nextReads` entries give the official console command and arguments to
  pass to this wrapper. Append your `--key-file` path to those arguments.
  O01 `access:whoami` filters related lookups to current domain grants.
  The application checks object access and revision again on each lookup.
  A list can be empty, for example when a receipt has no supported outgoing
  reference. The observations and grants are snapshots from separate calls.
- `blockers` contains observations from the selected operation. An empty
  list means that the projection found no blocker. Eligibility to act
  still depends on the application's complete policy and state checks.
  The workflow hint describes the proposal's stage. In particular P07
  records a check and requires its own authorized action.
- A failed console call ends the inspection, with exit 1 for an operation
  failure and exit 2 for invalid arguments. A timeout ends the inspection
  with exit 1. Errors omit console diagnostics and response bodies.
  For an interrupted write, consult its existing receipt, job or decision
  effects. Unresolved usage or effects require reconciliation through the
  authorized workflow.
- The report carries operational IDs, revisions, fixed labels and counts.
  Keep it within the audience allowed to see those identifiers. The
  wrapper never emits request text, drafts, evidence, raw errors, usage
  amounts, raw checkpoints or credential paths. The A15 numeric read
  cursor is included in its revision-bound follow-up arguments.

Run the isolated tests with
`python3 -IB tools/dev/tests/corpus.py`. They validate the checked-in
operation catalogue and simulate console responses and failures without an
instance, PHP process or key.

For a proposal spanning several routes, inspect A30 before resuming the [ordinary console steps](../../app/manual/programmes.md#follow-acquisition-origins). Keep origin identifiers private.

## Observe quota and usage

For independently supervised engineering sessions, use the [mission receipt report](../../scripts/dev/agents/usage.md). Keep those observations separate from application attempts.

Use a distinct stable instance label and the actual job identifier. The
monitor is optional. It cannot commission or settle a job. Protect its
private database under local/state/corpus-usage. Operator labels must be
opaque identifiers. Keep source text, personal names and secrets out of
labels. Choose one attribution channel per attempt. Use shared when work
serves multiple targets. Missing observations stay unknown.

```sh
python3 -IB tools/dev/corpus-usage.py pilot sample --source application --channel programme --item job-1 --phase before
python3 -IB tools/dev/corpus-usage.py pilot sample --source application --channel programme --item job-1 --phase checkpoint
python3 -IB tools/dev/corpus-usage.py pilot record --channel programme --item job-1 < /private/attempt.json
python3 -IB tools/dev/corpus-usage.py pilot sample --source application --channel programme --item job-1 --phase after
python3 -IB tools/dev/corpus-usage.py pilot show --item job-1
```

Record checkpoints from a separate session during work. The application
probe reads its configured provider. It records valid windows even at the
configured stop threshold. A recorded observation never permits execution. For the engineering account select
`--source supervisor`. An unavailable window gives exit 2 and a null
observation. Account percentages may include other sessions. Record the
JSON diagnostic already emitted by the commissioned runner. The monitor
accepts a matching job and attempt, filters the payload and counts an
identical replay once. A changed receipt for the same attempt is refused.
After interruption check the original work item and reservation before
considering another run. A missing diagnostic cannot establish zero
usage. Do not retry an uncertain call to obtain a diagnostic.

Run `python3 -IB tools/dev/tests/corpus-usage.py` for offline replay,
isolation and incomplete telemetry tests.
