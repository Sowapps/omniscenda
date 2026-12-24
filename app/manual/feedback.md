# Private attempt feedback

`app/bin/v1_feedback.py` stores categorized conclusions for application attempts. The caller supplies the authorized instance and records each role's actual conclusions, including success, limitations, insufficient research, failures and abandoned work. A success and a coverage gap can coexist for the same attempt. Each conclusion is independent of the corresponding editorial decision.

## Local maintenance CLI

Run the CLI as the OS account that owns the existing private instance. Use an absolute instance path with owner-only permissions. `summary` uses the journal's local Python API under that account and requires only `--home`. `resolve` and `purge` additionally require `--key-file` with an absolute path to the current founder credential. The CLI authenticates it through the V1 `LocalAPI` identity operation (`O01`) against the selected instance. The V1 authentication call uses the instance application store and its normal audit log. Named accounts and delegated supervisors are denied maintenance writes.

Use the instance's `keys/founder.key` or an owner-only file containing its current value. The file must be regular, owned by the effective user and have a single hard link. The application storage guards reject the repository's `local/` workspace, symbolic links in any path component and parent traversal. Pass the file path on the command line and keep the credential value in the file.

```sh
python3 -B app/bin/v1_feedback_cli.py --home /example/instance summary
python3 -B app/bin/v1_feedback_cli.py --home /example/instance resolve feedback-0123456789abcdef0123456789abcdef --key-file /example/instance/keys/founder.key
python3 -B app/bin/v1_feedback_cli.py --home /example/instance purge --older-than 1780000000 --key-file /example/instance/keys/founder.key
```

Each successful invocation prints one JSON object. The group criterion is exact equality on all four fields in the [table below](#python-interface). Use `summary --help` to display the permitted values. The summary returns `groups` in role, outcome, category and severity order, with open and closed groups in the same list. Each group contains its opaque `key`, the four criterion values, a `count` of distinct retained attempts in that group, `first_seen` and `last_seen` for the retained occurrences and `resolved_at` for the current closure. Times are integer Unix seconds. An open group has `resolved_at: null`. The output contains aggregate metadata only. Treat it as private instance data.

`resolve` acts on the group identified by its key at transaction time. It returns `{"changed": true}` when it closes an open group and `{"changed": false}` for a closed or absent group. Repeating a closure is a no-op while the group remains closed. A new distinct attempt reopens a retained closed group under the same key.

`purge` accepts a cutoff from 0 to 2⁶³ − 1 in Unix seconds and returns `{"removed": N}`. A call removes at most 100 occurrences in groups whose closure time is strictly earlier than the cutoff. Repeat the cutoff explicitly to drain further eligible occurrences until a call returns zero. The [retention rules below](#recurrence-and-retention) describe ordering and recurrence.

Exit status `0` indicates success, including no-op maintenance. Exit status `2` indicates invalid arguments. Exit status `1` indicates a refusal or a storage failure. Failures use fixed diagnostics on standard error. The CLI suite uses disposable data and credentials. Run it with `python3 -B -S app/tests/v1-feedback-cli.py -v`.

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

The historical research worker also records outcomes at settlement. It assigns a local attempt identifier without recording the lease. A held source decision, insufficient research, terminal failure and successful settlement remain distinct. A journal failure emits a fixed warning and cannot cause another provider request.
