# Rehearse catalogue route recovery

The [repository delivery tool](catalogue-delivery.py) ships only approved articles and
their inventory. Use this rehearsal to retain the separate instance reservations
that protect historical aliases, withdrawn addresses and homonym pages. Run it
on closed disposable copies. [The existing route trial](tests/catalogue-paths.py)
shows the address changes when only the distribution is available.

## Inputs and commands

Provide the extracted candidate directory, including `knowledges.sha256` and
`knowledges/`, and an authorized JSON copy of the exact `v1_public.snapshot`
projection. Keep the snapshot and outputs in private custody. The tool takes
two lowercase SHA-256 pins from the separately verified copy receipts. Use the
exact manifest bytes for the inventory pin and the exact JSON file bytes for the
snapshot pin, including whitespace. Keep the candidate, snapshot and receipt
together for replay. Select a directory owned by the current user with no access
for group or others for the output paths. The snapshot and sidecar must also
be owner-only regular files.

```bash
python3 -IB tools/dev/catalogue-routes.py capture \
  --catalogue COPIED_CANDIDATE --snapshot PRIVATE/snapshot.json \
  --inventory-sha256 INVENTORY_PIN --snapshot-sha256 SNAPSHOT_PIN \
  --sidecar PRIVATE/routes.json
```

Repeat the command with `verify` to check the retained sidecar. Use `restore`
with the same inputs and `--output PRIVATE/replay.json` to build an inert reader
input. Use the replay JSON only with a disposable reader harness. It contains
the candidate's articles and versions, the verified history in source order,
local identities including inactive ones, and the recovered reservations.

The candidate must match the complete public snapshot by identity, current
record, retained revisions and per-identity history. A partial candidate with
extra or missing identities, a divergent projection, or a legacy overlay
requires separate reconciliation. Validate both locale registries, including
the canonical and alias claims, group membership shape and historical reverse
lookup. Withdrawn owners and old groups may remain reserved when absent from
the public candidate. Claims that disagree on ownership stop the operation.

## Verification and restart

The deterministic version 1 sidecar contains the two pins and the exact
`reservedPaths` value. Every operation rechecks the manifest, its article bytes,
the snapshot pin and the pairing. Verification and restoration require the
sidecar bytes to match that validated pairing exactly. A success prints the
operation and sidecar SHA-256. A conflict or invalid input exits 2.

Capture and restore install owner-only outputs atomically in the target
directory. Retry with the same inputs and path after interruption. An identical
output is reused. A different file, symlink or partial file at the requested
path causes a refusal. A process killed before installation may leave a private
`.catalogue-routes-*` temporary file. After confirming the process has stopped,
remove that orphan if needed. Keep changed editions in new paths with their
own verified pins.

Run the standalone local regression with
`python3 -IB tools/dev/tests/catalogue-routes.py`. It reuses the synthetic
SQLite and PHP reader fixture and requires Python 3 with SQLite and PHP with
its Intl and Mbstring extensions. Composer dependencies are
unnecessary for this harness. The rehearsal covers the paired JSON projection.
Integration still needs to qualify reader policy, overlays, historical and
restricted delivery, composed pages and media, and any decision to operate a
restored service.
