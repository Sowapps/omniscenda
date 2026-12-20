# Role settings and reports

These operations use a private V1 actor credential and the selected domain. Only the founder can compare and approve settings. Use `general` for approval because the existing decision configuration uses a single `adjudication_settings/current` record. Job reports and summaries use the job's domain. POST requests use the V1 transport's idempotency key.

The command names and paths below are registered in the operation catalogue. JSON examples show the decoded body supplied to the role module.

| Command | Operation | HTTP |
| --- | --- | --- |
| `role:show` | G01 | `GET /v1/roles/{id}` |
| `role:compare` | G02 | `POST /v1/role-settings/comparisons` |
| `role:revise` | G03 | `POST /v1/roles/{id}/revisions` |
| `role:report` | G04 | `POST /v1/role-reports` |
| `role:summary` | G05 | `GET /v1/jobs/{id}/role-summary` |

## G01 · Show a role

Request `GET /v1/roles/reviewer` for the current approved settings, with `?revision=1` for an earlier approval. Before the first approval, the current result has revision 0 and uses the deployed files. Use the job snapshot for the exact settings of an older run that used revision 0.

## G02 · Compare a proposal

This example previews a narrower run using a proposed lasting reviewer setting.

```json
{"id":"reviewer","settings":{"effort":"medium","report_fields":{"assess":{"observations":"string-list"}}},"overrides":{"effort":"low"}}
```

The response includes the baseline revision, proposed defaults and role values, overrides, resolved values, changes to guide, schema, policy and model identities, and a comparison digest. This operation leaves the approval unchanged. Per-run overrides narrow the approved role. Provider and model choices are constrained to the deployed provider/model pair.

## G03 · Approve a revision

Preview the proposal again without `overrides`. Replace the digest placeholder below with the returned digest and use the exact returned integer revision. A stale digest or revision requires a new comparison.

```json
{"revision":0,"settings":{"effort":"medium","report_fields":{"assess":{"observations":"string-list"}}},"comparisonDigest":"<digest from the comparison>","reason":"Set the reviewer effort and declare the observation list."}
```

Send to `POST /v1/roles/reviewer/revisions`. Additional fields are optional and have one of four types: `string`, `string-list`, `integer` or `boolean`. Each listed step replaces its previous additional-field declarations when supplying a new `report_fields` map. Required fields keep their existing meanings. A founder can pass an explicit replacement list `retiredRevisions` containing historical settings digests. A retired approved or effective digest blocks further dispatch with that snapshot. Existing assignments and historical reports keep their original settings. To re-evaluate, create a linked job with a new approved snapshot.

## G04 · Record a report

The active actor, attempt, step and job revision must match the assignment. A retry of the same report returns the original receipt. Changing a report after acceptance requires a new authorized attempt.

```json
{"jobId":"job-demo","jobRevision":2,"attemptId":"attempt-demo","step":"assess","outcome":"missing-evidence","rationale":"The supplied edition has a missing page.","unresolved":["Obtain a permitted copy of page 7."],"usage":null,"quota":null}
```

Use `reported` with the legacy step payload in `report`; pass IDs of cited, scoped evidence in `evidence`. Use `recused`, `missing-evidence`, `unresolved`, `failed` or `cancelled` when no verdict is delivered. A missing-evidence or unresolved outcome needs an action. An accepted report may refer to already recorded job effects. The downstream workflow still performs and authorizes effects.

`usage` records a per-call `receiptId`, `unit` and nonnegative integer `amount`. `quota` independently records `windowId`, an opaque `accountRef`, window `start` and `end`, `observedAt` in epoch seconds, `unit` and account values `before` and `after`. A missing value is unknown. Use `null` for an unobserved account value. A late report can record consumption after stoppage with a cancelled or failed outcome. Supply concise permitted observations and references. Keep credentials, private reasoning and raw transcripts out of report fields.

## G05 · Inspect a job summary

Request `GET /v1/jobs/job-demo/role-summary` as the job owner or founder. The result groups accepted reports by outcome, unresolved action, evidence location, effect, actor and observed quota window. Evidence references follow current citation rights. Shared providers and upstream dependencies appear with the report. Elapsed time is measured from claim to receipt, and waiting time from queue to claim. Per-call usage totals deduplicate receipt IDs within a provider and omit conflicting amounts. Account quota observations stay independent of these totals. Legacy jobs without role snapshots show unknown settings.

For a commissioned author with a W10 receipt, G05 projects a `submit` report with `source` set to `runner` if the step has no accepted G04 report. The saved A10 result provides the result link and evidence references. A result containing only gaps appears as `missing-evidence`. Usage comes from the matching settled capacity reservation, so a later W04 settlement updates the summary by the same receipt ID. Diagnostic usage remains in the W10 observation while settlement is pending. A stopped attempt without a W10 receipt still shows its recorded attempt, effect and usage states, with the missing report listed in `pendingReports`.

Run the offline checks from an isolated working directory with `python3 -B -S /path/to/app/tests/v1-roles.py -v`.
