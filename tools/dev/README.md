# Development tools

## Compare subject types and addresses

The [isolated naming study](naming/README.md) replays short French examples offline and compares classification, naming, ambiguity and cost. Live experiments need an explicit scope and budget. They never put subjects into the acquisition queue.

## Receive a campaign publication

From a dedicated clean writer checkout, use the [application export](../../app/manual/campaign.md) and an independently trusted receipt channel. Each file is named after its article with a .json suffix. Both directories must be private. Keep secrets and instance files off this transport.

```sh
python3 -IB tools/dev/publication-inbox.py --inbox /private/incoming --receipts /private/proofs --source iw1 --base FULL_REVIEWED_DEVELOP_SHA
```

Preview first. With an authorized delivery add `--run`. Process promptly within the five-minute lifetime. Check each outcome and the remote branch SHA. A repeat with the same receipt reconciles the same delivery. Keep unresolved records for investigation. A missing, altered, stale or conflicting packet needs reconciliation with the source instance. Never refresh the timestamp or overwrite a branch. A confirmed branch still needs normal review through develop and main. Monitor the origin for withdrawals and use the existing publication batch for authorized corrections and withdrawals. Transport and activation are host responsibilities.

Run from the checkout root on Linux with Python 3.12+, PHP CLI 8.4.1+, Composer 2 and Git. The web application and its command-line workers run from app/ without this directory. Keep tests outside a mounted service checkout.

See [corpus supervision](corpus.md) for cross-channel inspection and local usage observations.

## Follow applied publications

On a clean dedicated worktree, the instance owner can inspect eligible decisions with `python3 -IB app/bin/publication-signals.py --home ABSOLUTE_DIRECTORY`. The output is private. For [supervised synchronization](../../docs/specifications/current/publication.md#supervised-synchronization) use the reviewed branch name, full parent ID, instance directory and subject scope.

```sh
python3 -IB tools/dev/publication-sync.py --home "$INSTANCE" --branch feat/editorial --base "$PARENT" --subject "$ARTICLE" --watch 600
```

Repeat `--subject` for several identities. Use `--all-current` only with authority to synchronize the whole common catalogue, including new identities. New subjects use `--group domain/topic` or the unclassified catalogue group. Existing groups are preserved. Omit `--watch` to drain once. The polling interval is two seconds when idle, with a watch budget of up to 3,600 seconds. Finish each transaction before stopping.

The command prints local commit IDs. It neither pushes nor merges. Retain the private journal below `local/sync-*` and repeat the same arguments, including the original base, after interruption. Check a scope mismatch, stale authority, partial effect or foreign change before retrying. Do not remove locks or reset files on an uncertain outcome. Start a new reviewed branch for a new scope. A deferred batch gives independent items a chance to progress. An unresolved batch exits with an error after the watch budget. Quarantine stops the watch immediately. Reconcile source rights, missing approvals and current visibility before promotion. The watcher follows current authority and can coalesce superseded revisions. It is not a permanent web worker.

## Publish a batch

Use [remote publication batches](../../docs/specifications/current/publication.md#remote-publication-batches) when the assignment includes remote preservation. Select a trusted full FORGE checkout and its reviewed `origin` with one fetch and push destination. Confirm the full develop commit, the publication decisions and the exact IDs. Use one new branch name per batch. Do not use the running web checkout. From the repository root run

```sh
python3 -IB tools/dev/publication-batch.py --home "$INSTANCE" \
  --base "$REVIEWED_DEVELOP" --branch feat/catalogue-june \
  --subject "$SUBJECT" --group science/optics
```

This action commits and pushes. Repeat `--subject` for every approved identity, including dependent changes. Apply one group for new subjects. Use a separate reviewed batch for another group. An explicitly approved restoration also needs `--restore "$SUBJECT"`. An ordinary correction cannot silently bring back a removed dossier.

- Without a watch, drain eligible changes and flush immediately. With `--watch 3600` follow the specified decisions for at most an hour. Flush on the first of ten subject changes, 30 minutes of activity or completion. Never split a linked change. Stop terminates supervision. No daemon or automatic restart is installed.
- The writer fetches develop before starting, every 30 minutes and before push. A new approved catalogue base creates a clean generation under `local/batch-*/`. Older worktrees and commits remain available. If the branch changes to a suffix such as `-r1`, review the replacement against develop and reconcile any previous branch before opening or merging a PR. Never merge competing generations. A changed code base or unexpected remote branch needs review.
- Keep the private journal, worktrees, origin and original arguments. On interruption inspect remote refs, source status and any pending send. Run `python3 -IB tools/dev/publication-batch.py --receipt --branch feat/catalogue-june` with the original batch name to reconcile a lost acknowledgement without a source or a push. A nonempty `sending` value means remote preservation remains unresolved. With continuing authority repeat the same command. A remote SHA matching a pending send is acknowledged without resending. For a stopped mandate inspect only. If authority expired or the source was withdrawn, obtain a new review before further action.
- The result lists the current branch, last confirmed commit, earlier generations and conflicts. Exit 0 means no unresolved conflicts, including a no-op with no new commit. Exit 2 can indicate partial success or an argument error. Inspect the result. Other failures require reconciliation. A branch confirmation never authorizes promotion. Review the diff, active decisions, private-data exclusions and reader restrictions before integration through develop, main and an approved tag.

### Supply a second instance

Only under a separate transfer mandate, run on the producer as its owner with a new destination in a protected private directory outside the web root and repository.

```sh
python3 -IB app/bin/publication-handoff.py --home "$INSTANCE" \
  --subject "$SUBJECT" --source "$SOURCE" --destination "$PACKET"
```

Transmit the private file through the authorized channel. Verify the producer and printed digest independently. Copy the file with owner-only permissions. If a link points to a hidden subject, including in an earlier revision, reconcile the linked editions before transfer. A withdrawal needs a verifiable predecessor matching the installed content and history. On FORGE substitute `--handoff "$PACKET" --source "$SOURCE" --sha256 "$DIGEST"` for `--home` in the batch command. Use immediate delivery. A confirmed branch can still contain a superseded edition. Hold the old PR and check the new branch if a later decision or lost visibility changes the batch. Packets expire after five minutes and are limited to 32 MiB. Keep a separate source confirmation for any future promotion. Reconcile stale packets against prior sends before accepting a new one. Legacy overlays, private review material and composed pages are outside the handoff contract. Hosting consumes tagged source through its own build, never a live Git checkout.

Offline checks use synthetic data and a disposable bare remote. Run `python3 -IB tools/dev/tests/publication-source.py`, `python3 -IB tools/dev/tests/publication-sync.py` and `python3 -IB tools/dev/tests/publication-batch.py`.

## Choose a check

| Command | Scope and access |
|---|---|
| `python3 -IB tools/dev/docs.py check` | Read registry, views and local document links. No account. |
| `python3 -IB tools/dev/docs.py find A19` | Show related commands, routes, fields and views as JSON. No account. |
| `python3 -IB tools/dev/check-host.py --agents` | Local binaries, client options and checkout. Add --access for GitHub write grant and client login. Use --claude to check its native review and quota options. |
| `python3 -IB tools/dev/tests/host-clients.py` | Exercise client prerequisite checks without a live call. |
| `python3 -IB tools/dev/tests/role-boundaries.py` | Test the mailbox and delegated role contracts with synthetic files and intercepted processes. |
| `python3 -IB scripts/dev/tests/succession.py` | Offline succession, interruption and recovery checks. |
| `python3 -IB scripts/dev/tests/supervisor.py` | Simulated initial binding, concurrent rejection and later terminal resume. No provider traffic. |
| `python3 -IB scripts/dev/tests/coordinator.py` | Dedicated tmux sockets, concurrent session isolation, deadline, quota stop and model selection. No provider traffic. |
| `python3 -IB scripts/dev/tests/mission.py` | Git archive, mock client, launch locks, quota ordering and final receipts. No provider traffic. |
| `node --test tools/dev/tests/requests.cjs` | Synthetic personal and review views in French and English, including unavailable references. |
| `python3 -IB tools/dev/tests/container.py` | Validate the committed container definition with Compose offline. Add `--run` only on a designated local rootless engine with access to Ubuntu packages and locked dependencies. See the [container guide](../../docker/README.md). Builds a disposable image, recreates the service, exercises both reader policies, isolated media and offline recovery, then drops its own test project and volume. No gateway or production traffic. |
| `python3 -IB tools/dev/tests/checkout.py --browser` | Disposable app-only Composer install from HEAD, anonymous and protected HTTP probes, optional Node.js and Playwright check. The test owns its listener. |
| `python3 -B tools/verify-v1.py --list` | [Offline application suites](#v1-application-suites). |
| `python3 -IB tools/dev/tests/verify-v1.py` | Synthetic verifier checks with a local archive. No Git checkout or Composer dependencies required. |
| `python3 -IB tools/dev/checks/release-check.py` | Synthetic restore and fallback with installed app/vendor. Optional --previous selects a separate prepared app/ build. |
| `python3 -IB tools/dev/checks/operations.py` | [Exceptional manual measurement only](../../docs/decisions/README.md#manual-performance-qualification). See the [qualification criteria](../../docs/specifications/target/performance.md#qualification) before use. |
| `python3 -IB tools/dev/checks/schedule-rehearse.py` | Offline scheduling, interruption and queue recovery with temporary keys. |

Use `python3 -IB tools/dev/checks/rehearse.py` for the store-only subset. The page comparison takes --before-port and --port for disposable local instances. The measure script takes --base-url for a disposable loopback service. Invoke each with python3 -IB. Never benchmark the shared site. Only run checks relevant to the change.

### Review the rendered examples

Run `python3 -IB tools/dev/tests/checkout.py --visual local/visual` from the
repository root. Each run writes private artifacts to a fresh subdirectory and
discards its temporary loopback instance. It uses bundled reading data and
synthetic workflow records. Keep the output outside published paths. Use
`--all-readings` to include the installed reading inventory. Additional readings
run the same checks and retain one screenshot per language plus any flagged
layouts.

- Open `index.html` offline to compare representative examples for a language,
  width and theme. Each thumbnail links to the full page. Highlighted cards
  indicate incomplete examples or flagged layouts. Rebuild a partial board
  with `node tools/dev/tests/view-board.cjs RUN_DIRECTORY`.
- Use `index.json` to compose review boards. Each representative case has a
  stable `id`, a language, a concrete route and capture filenames keyed by
  width and theme. Registered cases also give the route pattern, operation IDs,
  session requirement and the screen-specific selector used as evidence.
  Compare the dark and light captures at 320, 768 and 1440 pixels in French
  and English.
- Check `outcome` for `captured`, `missing` or `incomplete`. A missing dynamic
  address, a missing screen witness, an unexpected failure or a sign-in screen
  in place of authorized content makes the run fail. Partial runs keep evidence
  already collected. Every representative state starts with review marked
  `pending`. Record manual review separately.
- Use `results.jsonl` for the individual layout measurements and flags,
  including additional readings. Review the content, hierarchy and interactive
  affordances in the screenshots. The contrast heuristic covers opaque RGB
  text and backgrounds. It skips complex composites.

The representative set includes public reading, technical and Markdown views,
a calendar year, source editions, historical previews, query errors with
keyboard recovery, export preparation and anonymous sign-in states. Menu
examples use actual pointer and keyboard events. The language switch checks
theme persistence. The 503 example uses the application's error renderer
with a simulated edition failure.

The office examples cover the default local policy with a disposable personal
session for protected views. Role-specific grants, read-only inspection, the
restricted reader deployment, expired sessions, hosted gateways and legacy
reader mode need separate runs. Some workflow pages show their initial form
or empty list. Alternate workflow outcomes, download contents and the full
range of installed content require their own checks. Compare current and
previous historical previews manually for the effective wording and language
of individual fields.

Browser checks require a Node runtime supported by the installed Playwright release, a resolvable playwright module and matching Chromium builds. The check prefers ordinary Node resolution. On the FORGE it can also resolve the global package through its CLI and use the shared browser cache. Codex assignments require tmux on the development host. Neither tmux nor Playwright is a web runtime dependency. Test lookup with `python3 -IB tools/dev/check-host.py --browser`. No system Chromium or application Node service is required.

## Manual performance qualification

Under the [performance decision](../../docs/decisions/README.md#manual-performance-qualification), use this only to answer a specific cost question with explicit manual authority. Exclude production, CI, hooks, scheduled execution and ordinary delivery. Run only on the primary FORGE terminal with no hosted environment settings. The supervisor first verifies an authorized stop and no work in progress. Never stop or restart acquisitions just to run a check.

From the checkout use `python3 -B scripts/dev/agents/heavy.py --wait 0 -- python3 -IB tools/dev/checks/operations.py --manual --only GROUP`. Select one group, `reading`, `management` or `exchange`. The current edition is sufficient unless the question specifically needs growth. For growth, append `--knowledges N` with a larger total up to 2,000. Enter the one-time confirmation at the terminal. The source and scratch locations are fixed.

Before copying, the command checks the stop marker, service receipt, active queue, capacity and exclusive locks. It works in a temporary directory in shared memory. Every 200 ms the monitor checks FORGE load and disk pressure, at least 2 GiB of available memory and 512 MiB of free scratch space. Sampling cannot exclude a spike between checks. On overload or interruption it ends its process group, removes the temporary copy and releases its locks. Check remaining scratch space after an uncatchable host interruption. Never repeat a failed run automatically. Review the reason, the acquisition pause and the remaining capacity.

Only a complete successful group on committed code records its size under `local/state/measures/`. A partial run proves nothing about unselected groups. For routine regression checks use `python3 -IB tools/dev/tests/acceptance.py` and `python3 -IB tools/dev/tests/manual-performance.py` with miniature fixtures and simulations.

## V1 application suites

Run the verifier from the repository root using Python on a POSIX host.
Running suites requires a Git checkout with a clean `app/` and prepared
`app/vendor/` dependencies matching the committed lock file.

```sh
python3 -B tools/verify-v1.py --list
python3 -B tools/verify-v1.py --jobs 2 wiki requests resolve
python3 -B tools/verify-v1.py --all --jobs 4
```

`--jobs` accepts integers from 1 to 4 and defaults to 1. Named suites run once
in first-requested order for reporting. `--all` reports them alphabetically.
The verifier extracts the pinned application once and gives each suite its
own copy, including dependencies, and a disposable working directory used
for its home and temporary files. Allow disk space for the reference copy under `local/`
and one private copy per active suite in the system temporary directory.
Select a suitable temporary volume with TMPDIR before starting the driver.
The suites use disposable data and do not measure production storage performance.

Results are emitted in order even when suites finish out of order. To save
both passing and failing results in a single ordered log, redirect stdout
and stderr together with `> verify.log 2>&1`. A failed suite or a 240-second
suite timeout makes the verifier exit nonzero. The verifier still reports
the other selected results and removes its temporary files.

## Supervision and local installation

Read [the agent procedure](../../scripts/dev/agents/README.md) before commissioning work. Run `python3 -IB tools/dev/inspect-local.py` to check the maintained private inventory. Supply --baseline FILE separately to compare with the original delivery. The default check is read-only and reports paths only. Reconcile changes with their owner before switching.

Preview Git events with `python3 -IB tools/dev/git/install.py`. Preview the interpreter hook with `python3 -IB tools/dev/hooks/install.py`. Each accepts --install for an explicitly authorized local installation. Review existing hooks and linked worktrees first. Git hooks are shared between worktrees. Never install while another active branch lacks the handlers. The client must separately trust its own hook. Neither installer grants permissions.

Run `python3 -IB tools/dev/git/git-check.py staged` before committing. The message and history checks take a message file or commit respectively and compare identities to the current Git configuration. This default assumes a single approved author. Review historical multi-author commits with an explicit identity policy through metadata.py. A scan supplements manual review of authorship, rights and secrets.

## Supervisor diagnostics and counts

Use `python3 -IB tools/dev/progress.py [VERSION] [--all]` to count the fetched origin/main revision of the two [development lists](../../docs/specifications/target/progress.md). Fetch first to establish freshness. Use `--preview` for the working copy. A mutation reports only a preview. Mutations take `add DOMAIN TITLE SOURCE [VERSION]`, `plan VERSION ID ...`, `done ID PROOF` or `next VERSION`. Use a tracked proof. After a cut leaving the item in both lists, verify the diff then repeat the exact completion command. Resolve unrelated collisions manually. See [progress tests](tests/progress.py).

Use `python3 -IB tools/dev/check-host.py --supervisor` for the extra private-folder and native client checks. Add `--access` for account status or `--browser` for the optional offline Chromium trial in both channels. For a disposable reader container provide the standalone check script separately on a read-only mount. It is absent from the application image. Use `--reader --project ROOT` alone. See [synthetic client diagnostics](tests/host-clients.py) and [browser checks](tests/check-browser.cjs). Run `python3 -IB tools/dev/git/check-github.py` only with authorized local configuration access. It reports saved approval drift, never a remote grant. The staged Git check includes private host paths.
