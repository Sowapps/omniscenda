# Local maintenance

Use the private V1 console on Linux with Python 3.12 and the usual PHP runtime. The console uses an owner-only instance with both SQLite files in DELETE journal mode. All commands here are local and instance-wide. Run from `app/` with `OS_PRIVATE_HOME` set to an absolute, canonical private instance path. The examples use pre-existing owner-only working directories. Supply archive digests from separately recorded custody. Keep archives and staged previews in protected storage because they contain private requests and editorial history.

For an instance previously kept in the operator workspace, follow the
[offline relocation procedure](../install.md#relocate-an-existing-instance)
before running application checks or maintenance against the relocated copy.

## Rebuild indexes

```sh
printf '%s\n' '{"kind":"all","scope":"instance"}' | php bin/console index:rebuild
```

`kind` accepts `all`, `application` or `requests`. An optional `snapshot` is the inventory revision from repository verification. The command replaces the selected SQLite indexes within a transaction and returns rebuilt indexes, table counts and digests, and parity. It rolls back if consistency checks fail. The historical publication caches are derived by the legacy reader and stay outside this operation.

## Verify the repository

```sh
printf '%s\n' '{"action":"verify"}' | php bin/console repository:verify
```

Verify the store schema and integrity, current records against history, and application request and priority links against the request database. The result includes an inventory and revision. Pass `revision` or `inventory` from an earlier check to detect a changed snapshot. Pass `evidence` as an object mapping canonical relative file paths inside the instance to expected SHA-256 digests.

The installer prepares both stores. Use `{"action":"install"}` after manual initialization with `php bin/private.php init` to create the request store and legacy data directory. Use `{"action":"migrate"}` on a disposable working copy for a recognized unversioned store. Migration initializes an empty unversioned request store or stamps an exact version 1 schema with the version 1 tag. The migration command opens an unversioned application store in preflight mode and verifies its schema before stamping it. Unknown schemas require a migration tailored to the source version. Any downgrade uses a verified pre-upgrade backup and matching software in a new isolated location.

## Create a backup

```sh
printf '%s\n' '{"scope":"instance","destination":"/private/v1-recovery/before-change.zip"}' |
  php bin/console backup:create
```

Use a new archive filename outside the instance. The command captures the two SQLite stores and historical state with their write exclusions applied. The receipt contains a SHA-256 digest and a member manifest. Keep that digest independently of the ZIP. Keys, sessions, SQLite replay receipts, legacy receipts and admission previews, research configuration, host files and external evidence are excluded. Only explicitly registered record kinds are included. An unreviewed kind causes a refusal so a later storage format cannot inadvertently include credentials.

## Verify a backup

```sh
printf '{"backup":"/private/v1-recovery/before-change.zip","sha256":"%s"}\n' "$BACKUP_SHA256" |
  php bin/console backup:verify
```

The console accepts a JSON file supplied by `--input` or JSON on standard input. Verification checks the archive against the independent digest, enforces the member manifest, verifies the databases and compares their data with the recorded inventory. Supply `inventory` to compare with a separately held expected inventory. The returned reconciliation checklist covers dependencies outside the archive.

## Restore an isolated preview

```sh
printf '{"backup":"/private/v1-recovery/before-change.zip","sha256":"%s",
  "target":"/private/v1-recovery/preview","restricted":true,"authority":"RECOVERY-REVIEW-42"}\n' "$BACKUP_SHA256" |
  php bin/console backup:restore
```

Use an absent target outside the source instance. Record the current recovery authority reference in `authority`. The console operator's trusted local identity authorizes the command. The reference binds the receipt to the operator's recovery decision. For downgrade rehearsal pass `"mode":"rollback"` and the schema versions required by the older executable in `schemas`, for example `{"application.sqlite":1,"requests.sqlite3":1,"legacy.json":1}`. This restores the compatible backup into the same restricted preview layout.

The target contains owner-only inert snapshots and `RECONCILIATION.json`. Keep it offline. Continue a restore preview with the reconciliation command below. A rollback preview needs the matching older application and its recovery procedure.

### Preserve composition media on an offline copy

O24 preserves composition records and custody metadata. The companion below
preserves the separate V1 composition files under `media/<sha256>`. Make the
O24 archive and O26 preview from a quiescent private copy, then use that same
copy as the media source. Keep the O24 SHA-256 from its receipt, the O26
preview, and the companion SHA-256 from the create result under independent
private custody. Preserve the exact bytes of `RECONCILIATION.json`.

Run from `app/`. Use canonical absolute paths with owner-only parent
directories. Choose a new companion filename and a new restoration directory.

```sh
python3 -B bin/media-backup.py create \
  --source /private/source-copy \
  --backup /private/recovery/before-change.zip --backup-sha256 "$BACKUP_SHA256" \
  --preview /private/recovery/preview --target /private/recovery/media.zip

python3 -B bin/media-backup.py restore \
  --backup /private/recovery/before-change.zip --backup-sha256 "$BACKUP_SHA256" \
  --preview /private/recovery/preview \
  --media-backup /private/recovery/media.zip --media-sha256 "$MEDIA_SHA256" \
  --target /private/recovery/media-snapshot
```

Both commands verify the O24 archive and match the O26 receipt and snapshot
members to it. Creation reads the digest-named media files required by the
verified custody records, including historical and restricted revisions.
It checks rendition and composition pins and stores one copy of each verified
object with a private inventory of byte counts and source revisions. Missing
objects, invalid references, inconsistent counts, modified bytes and unsafe
files cause refusal. Unregistered files are outside this inventory.

Restore needs only the two archives, their independently recorded digests and
the original preview. It checks every object again and creates an owner-only
directory containing `objects/` and `media-inventory.json`. The output is an
inert custody snapshot. Keep it offline pending separate review of rights,
withdrawals and recovery authority. The ordinary reconciliation command below
has no media import step. The companion covers the private Python V1
composition custody store. Legacy PHP media and external evidence have their
own custody procedures.

## Reconcile a fresh instance

Use the standalone console after O25 and O26. Obtain a verified O24 checkpoint whose state reflects the latest decisions at the recovery cutoff. It can be a separately held archive when the source instance is unavailable. Use the same archive for both inputs only when the recovery authority has reviewed it as current. A verified old archive alone gives no evidence about later withdrawals or revocations.

The recovery authority reviews current exclusions, source rights, evidence custody, requests and answers, account identity and controller bindings, grant expiries and revocations, and outstanding work and usage. Record that review and the cutoff outside the archive. Keep the approved file and its SHA-256 digest under separate custody. Use this JSON format for the approved file.

```json
{
  "format": "os-v1-reconciliation/1",
  "authority": "RECOVERY-REVIEW-43",
  "source": "/private/service/source",
  "preview": "/private/v1-recovery/preview",
  "backup": "/private/v1-recovery/before-change.zip",
  "backupSha256": "<independent SHA-256 of the O26 backup>",
  "currentBackup": "/private/v1-recovery/current.zip",
  "currentSha256": "<independent SHA-256 of the reviewed O24 checkpoint>",
  "target": "/private/v1-recovery/successor",
  "actors": [{"id": "actor-alice", "identityRef": "directory:alice"}]
}
```

Use canonical absolute paths and owner-only parent directories. The `source` path identifies the original instance and can be absent. Leave `OS_PRIVATE_HOME` unset or set it to `source` for this command. Use an absent target independent of the source and preview. Include only explicitly approved existing identities in `actors`. An empty list issues only the new instance's founder credential.

```sh
python3 -B bin/v1_reconcile.py --approval /private/v1-recovery/approval.json \
  --sha256 "$APPROVAL_SHA256"
```

The command checks the two archives, the O26 receipt and preview members, and continuity of application, request and legacy history. It rejects missing A29 import pages, changed item bindings or targets and invalid cursor chains. Each page receipt must agree with the cursor, completion status and counts of new and repeated keys in the ordered import. Supply a current checkpoint that preserves the complete prefix of committed pages. It takes the reviewed checkpoint as the state of record, preserving actor identifiers, request ownership and current grant revisions, including scheduled or effective revocations. It restores legacy state through the native legacy store with its media and publication holds, pauses legacy missions and acquisition programmes, and stops queued or running jobs. It installs new credentials for the approved actors and verifies repository integrity before publishing the local directory atomically. The command starts no service or worker and leaves the source untouched.

`RECOVERY.json` records the approval and archive digests, repository revision, work counts and relative paths to the issued keys. Keep the successor offline during review. Transfer fresh credentials to the verified holders through approved private custody. Check the named CLI and site projections against current access rules and verify external evidence before any activation. Use restricted reader mode during authorized site checks. Reconcile pending work and usage before any decision to resume it. If the checkpoint or later decisions cannot be verified, keep the preview offline. After a failure with an existing target or abandoned staging directory, inspect it locally before retrying with a fresh target.

## Offline check

```sh
python3 -B tests/v1-maintenance.py --work-dir /private/v1-recovery/test-work
python3 -B tests/v1-reconcile.py --work-dir /private/v1-recovery/test-work
```

The tests create and remove disposable instances beneath the specified directory. They exercise installation, migration, index parity, backup verification, preview isolation, offline reconciliation, renewed account access and refusal cases. The reconciliation test uses the installed PHP runtime and Composer dependencies.

## Separate scheduling ledgers

Keep the fixture scheduler with its original ledger and investigate an uncertain debit before retrying. In the PHP research pilot, check the worker lease with local `researchauthorize` before provider use. After restoration keep plans paused until the founder confirms lifetime usage for each restored nonterminal plan with `confirmedUsed`. Reconcile the shared pilot separately with local `researchreconcile` using verified cumulative queries and rechecks, the current version, a fresh request ID and a reason. Keep the pilot paused if usage cannot be established. See the [research plan](../src/PrivateV1/ResearchPlan.php) and [shared counters](../src/PrivateV1/Research.php).
