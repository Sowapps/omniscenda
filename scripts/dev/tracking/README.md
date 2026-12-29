# Host tracking

Use the [continuity index](../../../notes/README.md) first. Run the following commands from the product root with `python3 -IB scripts/dev/tracking/` before each script name. No client profile or transcript belongs in a task. On a clean checkout do not create an empty host register as a substitute for lost evidence.

## Offline register

- `continuity.py handoff` checks the inventory and prints live and pending rows. Use `topic` before changing work and `close` at completion. Closure refuses active or paused work, including unrelated paused work. Report it separately.
- `note.py` previews a JSON object from standard input. Add `--apply` to append and check it. Supply ISO `date`, unique `heading` and `evidence` including the original context. Optional `checkpoint` moves the current pointer. Use `id` and exactly one of `rule` or `open` to add a direction or outstanding question. A rule is indexed once, pending reconciliation under the [records procedure](../../../docs/governance/supervision.md#records). A question also gets a queue entry. Replaying a note never grants approval. Append a correction with a new heading.
- For a reviewed transition edit the workstream, register and evidence as applicable. Run `continuity.py record docs/follow-up.md docs/work-example.md docs/evidence/YYYY-MM-DD-topic.md` naming exactly the files changed relative to the private root. Preserve every standing ID and original source. Record its disposition and successor when superseded. Never erase completed rows. A plan section has a unique second-level heading, a separate `Plan NAME-01` line, `Astra, full proposal`, quoted proposal, `Operator, answer to that plan`, quoted answer and `Astra's interpretation.` with its scope. A closure section has the matching plan line and nonempty Scope, Checks, Result and Limits lines. Use paused for uncertain resumption and withdrawn only with a stop receipt.
- Check the result with handoff and `python3 -IB tools/dev/inspect-local.py --transfer`. The latter checks all inventoried private files except runtime state and supervisor bindings. Preserve private backups separately. After interruption compare unrecorded differences with the last inventory and the snapshot in `local/state/continuity/` named by the register digest. With verified matching files only, `record` with no arguments can restore a missing current snapshot. Never bless unexplained drift.

## Operator decisions

These commands belong to the supervisor. They do not grant publication authority. Use the current SoHub transport instructions and the [production procedure](../../../docs/governance/supervision.md#delivery).

- `cards.py resolve handled MESSAGE_ID` or `resolve closed MESSAGE_ID` prepares a private four-minute input for the SoHub one-shot client. Only the client transmits it. Check the actual receipt before recording closure. Discard used input. The default SoHub client is in the sibling checkout. Supply `--client PATH` before the action for another installation.
- `cards.py ask TAG SUMMARY_FILE REQUEST_UUID` sends the one-button deployment question for a stable release. Keep the request identifier and receipt privately. Check pending delivery before retrying. Never infer approval from transmission.
- `approvemep.py --status` checks the server request. Only after verifying operator approval use `approvemep.py ID TAG COMMIT APPROVAL_FILE` for exactly that waiting request. Provide the authorized host access file path via `OS_DEPLOY_NETRC`. The client passes the path to curl. Keep all access and approval files outside Git. If the result is uncertain, check status before any retry.

The synthetic checks are in [the test index](../README.md). Live production, billing and message delivery are separate qualifications.
