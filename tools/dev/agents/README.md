# Supervision and engineering assignments

## Resume without copying a session

From the checkout run `bash tools/dev/adp.sh --status`. It validates the saved binding without printing its value. `bash tools/dev/adp.sh` uses the caller's terminal. The first call creates one read-only diagnostic thread. Later calls resume local/supervisor/thread. Keep that file and local/state/ private and preserve them when updating. Avoid simultaneous turns on a single thread.

Run `python3 -IB tools/dev/inspect-local.py` in the checkout containing local/. Reconcile reported changes with their owner. After authorization and with no concurrent edits, `python3 -IB tools/dev/inspect-local.py --install-shortcut` creates local/adp.sh or preserves the matching original as local/adp.sh.previous and installs a forwarding script. Repeating the command leaves it intact. Verify `bash local/adp.sh --status` before use. If a previously bound session is missing, stop and locate its original state. To use the prior launcher during rollback, invoke `bash local/adp.sh.previous` while the old private tools are still present.

## Assign one task

Use a private JSON file under local/state/tasks/. The repository is Sowapps/omniscenda. The missions array holds issue (unique positive number), id (uppercase name), type (executor or reviewer), provider (codex or claude), explicit model, effort, base (full product commit) and brief (French mandate). Include allowed files, outcome, exclusions, evidence and stop conditions. Never publish private instructions on the issue tracker.

1. Check resource headroom with `python3 -B tools/dev/agents/capacity.py`. OS_AGENT_SLOTS defaults to 4, OS_RESERVE_MIB to 2048. Reassess on a new host.
2. Run `python3 -B tools/dev/agents/launch-wave.py plan --manifest FILE`. Review the entire assignment. The digest binds the reviewed bytes. Only the operator's mandate supplies authority. For an approved GitHub issue manifest replace --manifest FILE with --from-issue NUMBER. This needs gh and repository read access.
3. Check quota under the actual supervisor policy with `python3 -B tools/dev/agents/quota.py codex checkpoint`. Only window usage and renewal times are retained. The client may need writable runtime state. A successful ordinary shell check alone cannot qualify the supervisor. Unknown or exhausted quota blocks dispatch. Never change host permissions or consume extra credits to clear this check.
4. Run `python3 -B tools/dev/agents/launch-agent.py --manifest FILE NUMBER --approved DIGEST` in a dedicated foreground terminal. Add --interactive only for supervised use. A named terminal may own the process. The supervisor launcher itself does not create a terminal.
5. Check `python3 -B tools/dev/agents/launch-wave.py status`. Compare the receipt, active lock, final report and exact diff. A successful client exit does not approve the work. Close verified idle sessions. Confirm release with `python3 -B tools/dev/agents/capacity.py --drained`.

## Boundaries and recovery

Each job gets a clean archive at local/state/waves/NUMBER/work. Codex uses native read-only review or workspace-write delivery. Batch output goes to REPORT.md beside work/. Interactive reviews return their report in the terminal. Only use trusted development accounts. File reads and host-approved commands depend on the effective client policy. A checkout is not a security boundary. Do not expose private evidence to a developer account.

Claude uses a separate isolated client. Verify account login and disabled paid overage before selecting --confirm-claude-usage-credits-off. Its status line may send JSON via stdin to `python3 -IB tools/dev/agents/claude-status.py`. The quota reader accepts recent numeric windows only.

Never retry a completed or interrupted task automatically. For a known failed task verify the same digest, evidence, work directory and lack of external effects before adding --retry-failed. Keep unrelated work moving. Before switching machines repeat a real authorized assignment, observe quota, confirm the receipt and confirm zero residual workers.
