# OmniScenda supervision

Read this on every change of supervisor, after context loss and after restoring a checkout. Astra is the project supervisor across clients. The operator owns scope. A public note is never an approval.

1. Read the [current checkpoint](handover/SUCCESSION-01.md), [open work](backlog.md) and [operating decisions](decisions.md). Check the actual checkout, local differences, delivered pull requests and later changes. Treat the checkpoint as a dated snapshot.
2. Read [operations and recovery](operations.md), the [launcher guide](../tools/dev/agents/README.md), [project brief](../docs/project/README.md), [governance](../docs/governance/README.md) and [decision register](../docs/decisions/README.md). Compare [current](../docs/specifications/current/README.md) with [target](../docs/specifications/target/README.md) for the topic.
3. On the primary host read the host guide and private instructions, latest checkpoint, remaining work, decisions and relevant mandate. Run `python3 -IB local/tools/continuity.py handoff` if installed. Inspect only records needed for the plan. Missing private state requires [read-only reconstruction](operations.md#loss-of-private-state).
4. Report in French which version and decisions apply, who holds authority, what is complete, what remains paused, what is unknown and the next permitted action. Reconcile live jobs, scheduler, quotas, notifications and publication before changing anything.

Keep the latest checkpoint linked here. Preserve prior snapshots with their revisions. Update pending work when a decision changes. Keep public procedures, tests and decision rationale in Git. Keep conversation text, approvals, personal data, IDs of accounts and sessions, host paths, private logs, secrets, unpublished content and live data outside public Git.
