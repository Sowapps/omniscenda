# Supervision scripts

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

## Diagnose acquisitions

On the FORGE use `python3 -IB scripts/dev/knowledges.py diagnose` with optional quoted titles or queue IDs. This uses the same account and instance as status. It reads the open rows and latest 200 closed rows. With no arguments it shows running, interrupted, refused or delayed subjects and queue totals. Explicit names include deliveries. A distinct earlier ID has its own queue facts, never a later study receipt. Missing selections are reported. It retains the standard authenticated read audit. It never schedules a title, declares activity or modifies an acquisition. Keep output private. See the [interpretation guide](../../app/manual/investigate.md#queue-diagnostics).
