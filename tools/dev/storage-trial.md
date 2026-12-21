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
python3 -IB tools/dev/storage-trial.py restore /tmp/omniscenda-storage-trial-XXXXXXXX /tmp/omniscenda-storage-trial-YYYYYYYY
python3 -IB tools/dev/tests/storage-trial.py
```

Replace `XXXXXXXX` with the suffix printed by `start`. The `start` and
`resume` commands read the pinned repository inventory and public records
in place. With a complete bundle, `verify` and `restore` use the script and
bundle alone, even if the original catalogue directory is unavailable.
The trial uses private directories in `/tmp` and requires no credentials or
network.

A first `restore` prints a second disposable directory before writing files.
To resume or replay a restore, pass that existing directory as the second
path, replacing `YYYYYYYY` with its suffix. Both directories must be owned
by the caller and have mode 0700.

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
  Verification checks the manifest against its pinned SHA-256 before using
  its file list, then checks every path and file digest. Reconstruction
  reassembles ordered JSON using the pinned indentation and UTF-8 convention
  and checks the original file membership and SHA-256 values against the
  independently pinned source inventory.

## Interruption and conflict

A process lock serializes cooperating commands on each bundle or output.
A file is staged on the same filesystem and atomically linked into place.
Publication fails if the name already exists. Directory and file opens in
the bundle and output reject symlinks.

`resume` checks the existing bundle subset before filling gaps. The manifest
appears last and requires a complete bundle once present. `verify` and
`restore` both require a complete bundle.

When given an existing output, `restore` checks every existing entry and
every file byte before adding missing files. Identical files retain their
inodes and modification times. Conflicting bytes, unexpected entries and
symlinks abort the command. The source inventory is published last on a
fresh restore. An interrupted writer may leave a separate private
`omniscenda-storage-trial-scratch-*` directory. Resume with the bundle or
output path printed by the command.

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
The offline test starts from a temporary catalogue copy, moves its entire
application tree aside, then verifies and restores the bundle. It kills the
restore after five files, rejects conflicting output and symlink destinations,
then resumes twice concurrently at the printed path. It checks all 105 output
files and replay stability, and rejects changed bundle bytes and a forged
manifest. The source bytes are compared before and after each test.
