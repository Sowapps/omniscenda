# Private attempt feedback

`app/bin/v1_feedback.py` stores categorized conclusions for application attempts. The caller supplies the authorized instance and records each role's actual conclusions, including success, limitations, insufficient research, failures and abandoned work. A success and a coverage gap can coexist for the same attempt. Each conclusion is independent of the corresponding editorial decision.

## Python interface

`home` is an existing, absolute, canonical `pathlib.Path` to a private application instance owned by the current effective user. Use the same `home` across processes serving the instance.

| Function | Result |
| --- | --- |
| `record(home, *, attempt, role, outcome, category, severity)` | Returns the opaque `feedback-…` group key after commit. |
| `summary(home)` | Returns a list of retained groups sorted by role, outcome, category and severity. An unused instance returns `[]`. |
| `resolve(home, key)` | Returns `True` on closure and `False` for an already closed or missing group. |
| `purge(home, older_than)` | Returns the number of occurrences removed by this transaction, up to `PURGE_LIMIT` (100). |

Use the application-generated attempt identifier. The supported shapes are `attempt-` followed by 24 or 64 lowercase hexadecimal digits, as produced by V1 identifier helpers. The caller verifies the identifier's provenance and keeps the originating attempt accessible under its own access rules. The journal validates the shape and keeps the identifier as a link to that attempt. Never encode a subject, credential, evidence, raw error or other user data into an identifier.

| Field | Exported constant | Values |
| --- | --- | --- |
| `role` | `ROLES` | `author`, `reviewer`, `validator`, `worker`, `operator`, `founder` |
| `outcome` | `OUTCOMES` | `success`, `limited`, `insufficient`, `failed`, `abandoned` |
| `category` | `CATEGORIES` | `completion`, `instruction-limit`, `tool-limit`, `insufficient-research`, `coverage-gap`, `access-limit`, `budget-limit`, `error`, `abandonment`, `recusal` |
| `severity` | `SEVERITIES` | `info`, `low`, `medium`, `high`, `critical` |

The category is the reason code. Choose it from the exported vocabulary before calling `record`. All four fields require exact string values. Invalid input raises `ValueError` without quoting the submitted values. An unsafe instance or storage path is rejected. The caller handles filesystem and SQLite failures. A transaction that cannot get a SQLite lock within the five-second busy timeout may raise `sqlite3.OperationalError` and can be retried with the same input.

## Recurrence and retention

A group represents one combination of `role`, `outcome`, `category` and `severity`. Each distinct attempt contributes one occurrence to that group. Reemitting the same conclusion for the same attempt returns the existing key and keeps its original time and closure state while the occurrence is retained. A different severity forms a separate group. A new occurrence in a closed group reopens it under the same key. Concurrent changes take effect in SQLite transaction order. `resolve` closes the group as it exists when the operation acquires its write transaction.

A group in `summary` has `key`, `role`, `outcome`, `category`, `severity`, `count`, `attempts`, `first_seen`, `last_seen` and `resolved_at`. `count` is the number of retained occurrences. `attempts` lists their identifiers by recorded time and then identifier. The three time fields use integer Unix seconds. `resolved_at` is `None` for open groups. `first_seen` and `last_seen` describe the retained occurrences. The list is an instance-wide snapshot and includes both open and closed groups.

Pass an absolute cutoff as nonnegative integer Unix seconds to `purge`. It considers only groups closed strictly before the cutoff and processes them by closure time and then key. Within each group it removes occurrences in identifier order. A large group can span several calls and remains closed while it is partly retained. An empty group is removed in the same transaction. An occurrence that has been purged is eligible to be recorded again. If its whole group was purged, a later emission creates a new group with a new key. Retention scheduling belongs to the caller.

## Storage and integration

The database lives at `home/feedback/journal.sqlite3`. The feedback directory and database are created with owner-only permissions (up to `0700` and `0600`, respectively). The store checks file type, ownership, permissions and single-link regular files, including SQLite sidecars when present. Run it on a private local filesystem with working SQLite locking and keep the instance directory under the same trusted owner during access. SQLite uses its rollback journal to recover interrupted transactions. `summary` takes a read snapshot and can trigger recovery of an interrupted write. A damaged or incompatible store surfaces a storage error for local handling. Purge removes selected rows from the feedback store. Backups and forensic erasure require a separate retention policy.

Integrations own the HTTP, web and console routes and must authorize each operation and each view of attempt references. Recording and editorial operations use separate transactions, so callers need to arrange retries for missed emissions. The attempt link supports authorized investigation when the originating record is retained. Reconstructing the original run requires independently retained source material, provider state and role output. Summary size grows with the retained attempts. Include the feedback store explicitly in any instance backup or restore policy that must preserve this journal.

Run the disposable checks with `python3 -B -S app/tests/v1-feedback.py -v`.
