# Recover an instance

The maintenance commands run under the operating-system account that owns the instance. Keep the application offline during recovery. Use the [maintenance procedure](../../app/manual/maintenance.md) for exact JSON requests and invocation paths.

- Before an upgrade, capture both application databases and the legacy store through the supported backup operation. Record the build and archive digest separately. A verified digest establishes integrity only.
- Restore a preview into a fresh private destination. Reconcile against a trusted checkpoint newer than the backup. A legacy-only archive cannot restore the complete office or establish current reuse rights.
- Check restrictions, withdrawals, media, pending tasks, reservations and prior receipts before allowing reads or retries. Keep unresolved records on hold. Recover credentials through the approved access procedure. Never restore an old login by copying an operator's home.
- Verify indexes, a protected read, an anonymous read under the intended mode and a permitted export. Switch traffic only after approval. Keep the previous instance intact until acceptance. If a rollback might discard decisions, reconcile them before it serves traffic.

For the legacy store alone, restore into an empty store initialized with the native init command. A new full installation already contains a project article. Use disposable fixtures for rehearsals.
