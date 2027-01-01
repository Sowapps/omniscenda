# Supervision scripts

## Find a tool by operation

Start with the intended result. Keep the invocation in its owning guide and link it here when a new operation becomes reusable.

| I need to | Start here |
|---|---|
| Record evidence, restore the active list, prepare a card | [Tracking and decisions](tracking/README.md) |
| Explain a free slot, compare delivery rates or inspect a stage | [Hourly statistics](#hourly-statistics) |
| Explain a failed title or check a recovery | [Diagnose acquisitions](#diagnose-acquisitions) |
| Monitor an approved queue and restore its service | [Overnight continuity](#overnight-continuity) |
| Continue a finite FORGE queue once the previous intake is supplied | [Queue handoff](#continuing-an-approved-queue) |
| Commission a bounded campaign or see its actual outcomes | [Campaigns](#campaigns) |
| Launch an independent assignment or verify a lost coordinator | [Agent operations](agents/README.md) |
| Measure tokens and context events | [Mission usage](agents/usage.md) |
| Check a product change, catalogue or release | [Choose a check](../../tools/dev/README.md#choose-a-check) |

Run from the repository root. Everything the operator or the supervisor launches to open, check or hand over the project is tracked here. Adapted from the SoHub development guide at b76a18a.

| Command | Purpose and limits |
| --- | --- |
| [Tracking tools](tracking/README.md) | Verify private continuity, append one observation or rule, prepare operator cards and check a specific deployment decision |
| `python3 -IB scripts/dev/agents/check-agent.py` | Optional DNS, TLS and quota diagnostic. No mission. Unknown quota is reported separately |
| `scripts/dev/adp.sh` | Open the current holder through the common launcher of the forge. Join its session if it runs, otherwise resume its saved conversation. A conversation open elsewhere is named and never opened twice |
| `scripts/dev/adp.sh claude` or `codex` | Open that client and make it the holder. Operator only |
| `scripts/dev/adp.sh --status` | Name the holder without opening a client |
| `python3 -IB scripts/dev/revise.py "Title"` | Closed: OS acquires by title itself, at `/admin/knowledges`. Have OS revise one published article and deliver the accepted edition on main. Supervisor only, under an approved plan. The same command resumes. `--tokens` applies a larger total granted by the operator. Add `--new` to create a planned subject, listed in [the programme](../../app/catalogue/subjects.tsv), that has no published edition. Add `--group medecine/topic` for a clinical subject never published whose earlier study stopped. Exit 1 means not delivered, with the reason |
| `python3 -IB scripts/dev/acquire.py --titles "Title" "Other"` | Closed: OS acquires by title itself, at `/admin/knowledges`. Have OS write the planned subjects that are named, several at a time. Supervisor only, for subjects the operator asked for. `--tokens` bounds the volume. Two settings belong to the operator: `OS_ACQUIRE_NEXT=1` lets `--next 20`, with `--group water` for one domain, choose the next missing subjects, and `OS_ACQUIRE_CODEX=1` gives a place to Codex. Without them OS chooses no subject and works with Claude alone. `--status` reports, `--stop` ends after the subjects at work, `--resume` goes on after a stop or a cut, with another volume when `--tokens` gives one. `--forget` gives up what is left. Exit 1 means that a subject was refused or is left |
| `python3 -IB scripts/dev/losses.py --since v1.2.0` | Name everything a reader would lose compared with an earlier state: measures, links, sources, addresses, figures, illustrations, whole subjects. Run it against the public version before each release. `revise.py` runs it for each edition and stops on a loss. Exit 1 names each loss |
| `python3 -IB scripts/dev/illustrate.py --write` | Ask an independent reader whether each illustration left on an earlier edition still suits the new text, and place it again when it does. Its caption can only lose sentences. `revise.py` does it for each edition it delivers. Exit 1 means that an illustration still waits, with the reason |
| `python3 -IB scripts/dev/format.py "Title" --write` | Have OS lay out one published knowledge for reading, without changing a word. A program proves it. `revise.py` already does it for each edition it delivers. Commit the file it writes in `app/catalogue/layouts/`. Exit 1 means nothing was written |
| `python3 -IB scripts/dev/incomplete.py` | List the published knowledges that remain to be completed. `--mark "Title"` marks the current edition and `--clear "Title"` removes the mark. The next edition clears it. A mark starts no writing. Commit `app/catalogue/to-complete.json`. Exit 1 names an unknown title |
| `python3 -IB scripts/dev/knowledges.py ask "Title"` | Ask OS on the forge for knowledges. OS writes as many at once as the host and the quota allow, publishes, links and sends them by itself. `status` shows its queue, `stop` cuts it, `start` goes on. `pace` says how many titles it writes at once: one while the supervisor works, more after 30 minutes of silence. `pace work` and `pace rest` declare it. The supervisor launcher starts it again after a cut |
| `python3 -IB scripts/dev/agents/capacity.py` | Check the host resources before an assignment. `--agents 4 --during-heavy 2` sets how many agents may run, usually and during a heavy work |
| `python3 -IB scripts/dev/agents/heavy.py -- COMMAND` | Run one heavy work alone, at low priority, once the host is calm. Fewer agents may start meanwhile. Exit 75 means that it gave up, with the reason |
| `python3 -IB scripts/dev/agents/quota.py codex checkpoint` | Record the account windows. Use `claude` for the other client |
| `python3 -IB scripts/dev/agents/launch-wave.py status` | List assignments and their results |
| `python3 -IB scripts/dev/agents/usage.py` | Report the measured use of assignments |

The launcher works from any directory and through a link. It is the only command the operator needs. Read [supervision and assignments](agents/README.md) for its states, the planned transfer and delegated work. Read [mission usage](agents/usage.md) for the measurements. Catalogue, Git and documentation tools stay in [tools/dev](../../tools/dev/README.md).

## Maintaining the scripts

- Track every script the operator uses, with its test and this table, in the same change. Never hand over a file from `local/` or an unpublished branch.
- Keep one launcher. Extend `adp.sh` when a state is missing instead of adding another script.
- When a script refuses, it must name the cause. If it can resolve the situation itself, it does so instead of giving instructions.
- Check the existing commands and their documented inputs first. Run the matching tool directly. For example, give [note.py](tracking/README.md) the JSON observation on standard input. Pass changing values as data.
- Write Python in a named `.py` file before running it, including short checks, calculations, supervision and recovery. Never supply Python source through `-c`, standard input, a shell here-document or a generated command string. Apply the same file-first approach to other scripting languages.
- Put one-off work and unqualified experiments under `local/scripts/`. Before repeating an operation, look for a common responsibility. Extend the existing tool where it belongs or make a reusable command with explicit inputs, a documented result and safe retries. Track permanent scripts, tests and usage together in Git before retiring the temporary implementation.
- Compare with the SoHub scripts and guide when either project changes its launcher, and record the compared revision above.

## Checks

| Command | Coverage |
| --- | --- |
| `python3 -IB scripts/dev/tests/succession.py` | Holder change, every open, stopped, saved or lost session state through a stand-in of the forge launcher, transfer and recovery |
| `python3 -IB scripts/dev/tests/supervisor.py` | First launch, concurrent rejection, resume and absence of a private launcher |
| `python3 -IB scripts/dev/tests/acquire.py` | Planned subjects and their chain: place, twins, order, refusals, cuts, stop, quota and volume |
| `python3 -IB scripts/dev/tests/illustrate.py` | An illustration comes back only after a favorable opinion, with its own words, on the exact edition |
| `python3 -IB scripts/dev/tests/tracking.py`, `note.py` and `tracking-actions.py` in the same folder | Synthetic private handoff, replay, inventory and decision checks |
| `python3 -IB scripts/dev/tests/incomplete.py` | A mark names one published edition, and the next one clears it |
| `python3 -IB scripts/dev/tests/losses.py` | Every kind of loss is named, an addition is not one, and a delivery stops on a loss |
| `python3 -IB scripts/dev/tests/revise.py` | One command per article: selection, limits, resumption, refusal and exact delivery |
| `python3 -IB scripts/dev/tests/heavy.py` | One heavy work at a time, fewer agents meanwhile, a bounded wait and no agent stopped |
| `python3 -IB scripts/dev/tests/mission.py` | Assignment isolation, locks and receipts |
| `python3 -IB scripts/dev/tests/coordinator.py` | Terminal sessions, deadline and quota stop |
| `python3 -IB scripts/dev/tests/recovery.py` | Reconciliation after a lost coordinator |
| `python3 -IB scripts/dev/tests/claude-review.py` | Bounded Claude review |
| `python3 -IB scripts/dev/tests/telemetry.py` and `usage.py` | Usage records and reports |

They use disposable clients and contact no provider. Select the relevant checks and run one at a time.

## Hourly statistics

Run `python3 -IB scripts/dev/knowledges.py stats --slots 60` for current assignments, stages and per-place seconds by decision over the last hour. Select 1–1440 minutes. The command also shows distinct deliveries over the last hour and the best rolling hour in the selected history. A present service with no fresh matching evidence reports unknown positions. A pressure reading taken later cannot explain an earlier refusal.

Use `python3 -IB scripts/dev/knowledges.py stats` for current status, the timeline, 24 local-hour groups and a conditional queue projection. Add `--days N` for 1 to 366 days of elapsed hours plus the current partial hour (default 14), or `--csv` for aggregate comparable hours without titles. Keep the JSON private. This read-only FORGE command does not call a model. Run `python3 -IB scripts/dev/tests/knowledge-hours.py` for the offline cases.

- Use the delivery hour in Europe/Paris. Per-hour comparisons retain completed clock hours with at least 45 minutes of observed activity. Include active hours with no delivery. Union overlapping intervals for coverage, sum them for writer time. Repeated local hours count separately. The source retains only the latest claim of each request. Earlier attempts, waits and downtime cannot be reconstructed fully.
- The report counts new titles, excludes completions and moves, and deduplicates delivered identities. Failure codes reuse the queue diagnosis. The mean duration and token cost use delivered receipts, including cached tokens when the client counted them. Token totals exclude failed attempts. Unknown values stay empty. Disk pressure is the observed ten-second I/O wait percentage, sampled during supervision. Never infer disk occupancy or the responsible process from it. Compare sampled writer threads (`sampledParallelMean`) with concurrency reconstructed from claim intervals (`parallelMean`). During transitions the service can still count a finished thread. An unconfirmed current count has no queue forecast.
- The projection applies hourly delivery rates to pending creations, assumes continued work and falls back to the overall rate only for unobserved hours. It flags hours with fewer than three observations. A stopped service, inconsistent pulse or missing baseline cannot yield a reliable forecast. A forecast never changes the queue.

## Campaigns

- Compare new and recovered titles with `python3 -IB scripts/dev/knowledges.py campaign measure NAME`. Use the same remote check as for verification. The rate covers registration through the last outcome or the present while active. It includes idle time. Pending sends can temporarily reduce the observed rate. Host samples are shared. The dedicated worker records deltas of process and completed child CPU time and of the available Linux process I/O counters for its successful attempt. Cached reads can show zero disk bytes. Missing counters have zero records and a null mean. Token receipts can include earlier work. Never interpret fixed wait avoided as extra observed deliveries.

- Inspect the next launch with `python3 -IB scripts/dev/knowledges.py settings`. Only under an approved instruction, append e.g. `--provider codex --writers 1`. Options are independent. Providers are `codex`, `claude` and `inherit`. One to three simultaneous writers can be configured. This limit is a ceiling. Lower capacity, operator activity or a pause still take precedence. The launcher retains these non-secret preferences in its own private state. A settings change never interrupts a running service or opens another one.
- Read `python3 -IB scripts/dev/knowledges.py stats --slots 60` for current observations. A slot disabled by a recorded ceiling differs from one with no observation. Where process ownership is unavailable, `reportedSlots` is separate evidence corroborated by the pulse and queue, never proof of a running process.
- Use `python3 -IB scripts/dev/knowledges.py campaign verify NAME` for per-subject editorial approval, serving revision, committed record and last observed remote directory. This uses the existing OS validation and the exchange's local Git objects. Compare `observedRemoteTip` to `git ls-remote origin refs/heads/knowledges` for live confirmation. A mismatch needs reconciliation. Never retry a title on this evidence alone.
- Offline checks use `python3 -IB scripts/dev/tests/campaign-receipts.py` and `python3 -IB scripts/dev/tests/knowledge-hours.py`.

The FORGE owner can run `python3 -IB scripts/dev/knowledges.py campaign submit FILE` with the approved private JSON document. The writer must already be running with both locks and a current campaign pulse. Supply a unique `name`, a Unix intake deadline `until`, `recover` with the exact id, revision and title of each approved interruption or initial choice, and `waves` as arrays of distinct new titles. Empty recovery or new intake is allowed. Identical replay returns the same campaign. Changing a registered mandate requires a new decision.

Read `python3 -IB scripts/dev/knowledges.py campaign report NAME` and the [slot report](#hourly-statistics) together. Supplied means all titles were considered. Count admissions and exclusions separately. Check individual outcomes, serving identities and exchange receipts separately. Expiry stops new waves. A service pause preserves existing work. Do not start the service or add titles from a status command.

### Continuing an approved queue

Use `python3 -IB scripts/dev/queue_handoff.py PREVIOUS NEXT.json --max-wait SECONDS`
to check a finite list offline. The default opens no instance. Provide a
different name, a future intake deadline, empty recoveries and batches of
new titles. Count the remaining requests from PREVIOUS separately and only
once. Use `--inspect` to check the saved campaigns read-only, including
the previous intake cursor and title overlap. Neither check starts OS.

After the authorized resumption and a fresh service heartbeat, the same
command with `--submit` waits in the foreground until every earlier title
is accounted for. Only an OS exclusion for an open or already published
title may replace an admission. Reconcile the private receipt, including
the reported exclusions. A separate lock prevents concurrent handoffs. Delivery can still be in progress. Keep the process under bounded
supervision with a private receipt. It never starts a writer, removes a
pause, changes the parallelism or extends the approved time. OS performs
admission, checks the catalogue again and applies its load limits.

A pause, an inconsistent predecessor, a changed specification, an expired
deadline or a stale service prevents submission. After an uncertain exit,
inspect the exact name and specification before restarting. A matching
registration is reported without another submission. Verify both queues
with the campaign report and current slots. Registration alone promises
neither immediate admission nor delivery.

Offline checks use `python3 -IB scripts/dev/tests/queue_handoff.py`.

## Overnight continuity

The FORGE launcher uses the service's optional `--confirm-start` handshake. The launcher must see both Linux lock owners in its PID namespace before confirming the service on its private pipe. Use the same host context for statistics and a manual stop. A fresh pulse with an invisible or different owner leaves the current writer count unknown. Other service entry points retain their normal startup.

For an explicitly authorized FORGE run, use the normal title command with the approved subscription client. Then run `python3 -IB scripts/dev/knowledge_watch.py --until ISO_TIMESTAMP_WITH_OFFSET --codex-model APPROVED_MODEL FILE...` from the approved, durable FORGE host context. Supply the private lists of commissioned titles, one per line. This is a supervisor operation. A new process session inside a disposable PID namespace disappears with that namespace. Verify subsequent samples and service state after the command returns.

One watch pins the IDs and titles pending at start. It checks the queue and writer lock every 30 seconds. Only the existing automatic launch path may recover a lost writer. The stop marker takes priority. Changed scope, a drained queue, a pause or the deadline ends monitoring without stopping active work. A held lock with a stale pulse requires investigation. Never resubmit the batch. Inspect private `local/state/acquisition-watch/samples.jsonl` for observations, recovery attempts and outcomes. The watch does not survive a host reboot. Do not start it for a different client or an unapproved batch.

## Diagnose acquisitions

On the FORGE use `python3 -IB scripts/dev/knowledges.py diagnose` with optional quoted titles or queue IDs. This uses the same account and instance as status. It reads the open rows and latest 200 closed rows. With no arguments it shows running, interrupted, refused or delayed subjects and queue totals. Explicit names include deliveries. A distinct earlier ID has its own queue facts, never a later study receipt. Missing selections are reported. It retains the standard authenticated read audit. It never schedules a title, declares activity or modifies an acquisition. Keep output private. See the [interpretation guide](../../app/manual/investigate.md#queue-diagnostics).
