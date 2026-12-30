# OmniScenda supervision

Read this on every change of supervisor, after context loss and after restoring a checkout. Astra is the project supervisor across clients. The operator owns scope. A public note is never an approval.

On the primary host, start with the active index in `local/work/follow-up.md` and follow the link in its active row to the file for that outcome. See the [workstream method](../docs/governance/README.md#workstreams-and-plans) for maintenance. On a fresh checkout, use the [backlog](backlog.md) and [loss of private state procedure](operations.md#loss-of-private-state). Keep investigations separate from normal operation.

1. Read [open work](backlog.md) and [operating decisions](decisions.md). Check the actual checkout, local differences, delivered pull requests and later changes.
2. Read [operations and recovery](operations.md), the [script guide](../scripts/dev/README.md), [project brief](../docs/project/README.md), [governance](../docs/governance/README.md) and [decision register](../docs/decisions/README.md). Compare [current](../docs/specifications/current/README.md) with [target](../docs/specifications/target/README.md) for the topic.
3. On the primary host read the host guide, latest private checkpoint in `local/work/checkpoint.md`, outstanding decisions and relevant mandate. Check the [handoff](../scripts/dev/tracking/README.md#offline-register) before relying on the index. Open the work file linked from its active row. Inspect only records needed for the plan. Missing private state requires [read-only reconstruction](operations.md#loss-of-private-state).
4. Report in French which version and decisions apply, who holds authority, what is complete, what remains paused, what is unknown and the next permitted action. Reconcile live jobs, scheduler, quotas, notifications and publication before changing anything.

For investigations only, see the [decision chronology](history/decisions.md), [handover snapshot](handover/RECORDS-01.md) and [supervision migration](history/supervision.md). Update pending work when a decision changes. Keep public procedures, tests and decision rationale in Git. Keep conversation text, approvals, personal data, IDs of accounts and sessions, host paths, private logs, secrets, unpublished content and live data outside public Git.

Investigation indexes include [release records](history/versions.md), [request evidence](history/evidence.md) and [contract reconciliation](history/reconciliation.md).
