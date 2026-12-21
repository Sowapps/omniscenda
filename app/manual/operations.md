# Private operations

The commands use the authenticated actor, the selected domain (default `general`), and the current record revision. Pass the JSON in each example on standard input to `php app/bin/console COMMAND --key-file FILE`. For HTTP, use the routes in the operation catalogue with a bearer key or private session. Use URL parameters for GET and a JSON object for POST. Substitute path IDs for `{id}` on HTTP.

For POST commands, add `--request-id TOKEN` or the HTTP `Idempotency-Key` header. Exact repeats with the same actor, token and body replay the receipt. A different request using the same token returns 409. Identifiers, revisions, and checkpoints below are examples. Times are Unix seconds in UTC.

| ID | Command | Example standard input |
| --- | --- | --- |
| O09 | `policy:show` | `{"id":"sources","version":1,"limit":10}` |
| O10 | `policy:simulate` | `{"id":"sources","version":1,"rules":[{"id":"hold-import","match":{"kind":"import"},"outcome":"hold"}],"cases":[{"kind":"import"}]}` |
| O11 | `policy:revise` | `{"id":"sources","revision":0,"rules":[{"id":"local-import","match":{"kind":"import"},"outcome":"allow"}],"authority":"founder","reason":"Approved local imports"}` |
| O12 | `audit:list` | `{"action":"O16","entity":"import-12","from":1797740000,"limit":20}` |
| O13 | `metrics:show` | `{"from":1797740000,"to":1797830000,"planId":"programme-1","provider":"local"}` |
| O14 | `job:list` | `{"kind":"import","state":"running","limit":20}` |
| O15 | `job:show` | `{"id":"import-12"}` |
| O16 | `job:stop` | `{"id":"import-12","revision":3,"reason":"Check the source licence"}` |
| O17 | `job:retry` | `{"id":"import-12","revision":5,"attempt":"attempt-previous","checkpoint":{"offset":100}}` |
| O18 | `notice:list` | `{"state":"unread","limit":20}` |
| O19 | `notice:acknowledge` | `{"id":"notice-12","revision":1}` |
| O20 | `system:health` | `{"domain":"general"}` |

## Policies

Revisions replace the rule set. Use revision 0 for creation and the latest revision for updates. The founder approves O11. The effective time defaults to now and can be scheduled in chronological order. By default O09 returns the currently effective policy, alongside the latest revision, even if a future version is pending. Use `version` for a pinned read and `cursor` to continue history.

Rules match exact values for `kind`, `operation`, `status`, `provider`, and `planId`. Every selector in a rule must match. An empty match applies to every case. The evaluation reports inconsistent matches and selects the most restrictive outcome in the order `deny`, `hold`, `allow`. With no match it holds. O10 accepts up to 100 synthetic cases or an explicit `sample` of visible historical job references such as `[{"id":"import-12","revision":3}]`. It returns the before and after results and their impact on the supplied cases. O11 records the count and up to 100 references in a sample of pending rechecks for records linked by `policyId`. The adopter of the policy applies effective versions and carries out the rechecks in the surrounding workflow.

## Audit and metrics

Audit filters include `actor`, `entity`, `action`, `result`, `from`, and `to`. Delegates see their own events. The founder sees the selected domain. A page contains event metadata and status, with a `next` cursor when more entries exist.

Periods include `from` and exclude `to`. Metrics count the latest visible records updated in the period and group them by record type and recorded status. Coverage reflects acquisition-result statuses. Traffic uses transport audit events and is unknown for plan- or provider-specific queries. A reported reversal is a decision whose recorded state is `reversed`. Cost is the observed subtotal per unit for the selected jobs and results. Producers can supply a `usageReceipt` object with an ID, a nonnegative integer amount, and a unit. Equal receipt observations count once. Missing or conflicting observations are tracked separately and can leave the subtotal incomplete. Reservations and account balances remain in the capacity subsystem.

## Jobs and notices

Delegates see their own jobs. The founder sees jobs in the selected domain. O15 exposes the stored inputs, progress, checkpoint, result links and failure details when the producer recorded them.

O16 confirms a queued stop immediately. A local decision reassessment also stops immediately because O16 revokes the right to submit D04 in the same transaction. The original assignment remains in the audit history. Other running work retains its state with a stop request until its worker confirms the checkpoint and stop. A repeated stop returns the existing stop receipt. O17 checks the current job revision, prior attempt and checkpoint (use `null` when absent). It checks holds, the recorded stop authority, the linked plan when present, and the attempt limit (up to five, or the job's lower `maxAttempts`). Completed effects return their existing job record. A new attempt queues local recovery and carries `dispatchAuthorized: false`; executing a provider call requires separate capacity and worker authorization. Existing results, receipts, and accounting data stay attached. The worker must honor the stop and recovery fields when connected.

Notices are visible to their recipient, including when a different actor created them. Older notices without a `recipient` belong to their record owner. O18 can return unread or acknowledged notices. Set `cursor` to the supplied `next` value to continue paged job, audit, policy history or notice results. O19 records a delivery acknowledgment at the expected revision and preserves the notice content and editorial status.

The health command reports local database readiness. Worker and provider readiness are unknown until separately observed.

Run the offline checks from the repository root with `python3.12 -B app/tests/v1-operations.py`.
