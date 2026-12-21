# Pinned catalogue storage rehearsal

The rehearsal uses the inventory from revision
`35499fd830bb6c669fcd18ddff110fb8c6cc8fe6` and the
[contract recovery target](../../docs/specifications/target/README.md#recover-the-original-contracts).
It exercises the F17 directory preference, the D30 provisional JSON unit and
the D29 separation of evidence custody from public reading. Linux and the
Python 3 standard library suffice. This prototype is a local experiment.
Choosing a permanent format or adding an application command requires a
separate decision.

## Run

From the repository root, run:

```sh
python3 -IB tools/dev/storage-trial.py start
python3 -IB tools/dev/storage-trial.py resume /tmp/omniscenda-storage-trial-XXXXXXXX
python3 -IB tools/dev/storage-trial.py verify /tmp/omniscenda-storage-trial-XXXXXXXX
python3 -IB tools/dev/storage-trial.py restore /tmp/omniscenda-storage-trial-XXXXXXXX
python3 -IB tools/dev/tests/storage-trial.py
```

Replace the example path with the directory printed by `start`. The tool
accepts only the pinned repository inventory and its listed public records.
It reads them in place and writes under private temporary directories in
`/tmp`. The reader, catalogue and instance remain untouched. `restore`
prints a second disposable directory containing the reconstructed inventory
and original file layout. Keep either directory for inspection or remove it
afterward. The trial requires no credentials or network.

## Layout and reconstruction

- `manifest.json` records the format, pinned source inventory digest, counts
  and SHA-256 of every other trial file. Its own digest appears in the receipt.
- `knowledge/<id>/metadata.json` records stable identity, original filename,
  top-level key order and revision ordering. `history.json` carries the
  original public event array.
- Each `revisions/<number>/record.json` carries all fields of that revision,
  including article and citation policy flags. `content.md` derives a title,
  lead and sections from the record. It is an inspection aid for the local
  rehearsal. The JSON remains the source for reconstruction.
- Per-revision citation and relation indexes retain the exact public entries
  and expose older citation IDs missing from the current revision and relation
  targets outside the bundle. Target presence describes this bundle only.
- Each `assets/index.json` records the absence of media fields in this pinned
  catalogue. Public citation URLs and locators remain metadata. Source
  documents and private evidence are outside the trial and no remote bytes
  are fetched.
- `reference/knowledges.sha256` preserves the original inventory verbatim.
  Reconstruction reassembles ordered JSON using the pinned indentation and
  UTF-8 convention, then compares every byte with the original files. The
  tool validates the whole trial tree against the pinned source before
  reconstruction or restoration.

## Interruption and conflict

A process lock serializes cooperating commands against the same trial.
A file is staged on the same filesystem and atomically moved into place.
The manifest appears last. Keep the printed path if a process is interrupted.
`resume` checks the existing subset before filling gaps and skips identical
files. Once the manifest exists, any missing file is a conflict.
`verify` and `restore` require a complete bundle. A missing manifest is
treated as incomplete by `resume`. Conflicts require inspection or a fresh
trial. A hard interruption during staging may leave a separate private
`omniscenda-storage-trial-scratch-*` directory. Only the directory printed by
`start` is the resumable bundle.

This rehearsal assumes a trusted local user and unmodified source paths during
a run. It tests process interruption, no-clobber conflict handling between
cooperating invocations and deterministic replay. It does not claim
power-loss durability or resistance to races from other software running as
the same user. Runtime access, licence and withdrawal enforcement remain
with the application. In particular, two older bundled revisions have
citation IDs missing from their current records. Preservation alone does
not authorize them for display. Private custody, media payloads, reader
installation and upgrade behavior, and instance withdrawal or restoration
remain outside this run.

## Evidence

The pinned input inventory SHA-256 is
`3a20d244aba5abf2a5e5c5896112e42ef632efab48d54a214e5dc2abceb7ea26`.
The trial manifest SHA-256 is
`cb0664a12a7c204900c0ef99f8c6bc11fe6e3ae8267daa6f3fe8d9012f5e4b82`.

The test suite checked 104 articles, 106 revisions and 106 history events,
190 current citations and 14 current relations. Every recorded relation
target was in the bundle. The restore recreated 105 files, including the
inventory. The suite killed a writer after five completed files, ran two
concurrent resumes, checked inode and modification-time stability on replay,
and checked failure on conflicting bytes with a recomputed manifest, missing
or unexpected files, symlinks, altered inventory and unsafe destinations.
The source bytes were compared before and after each test.
