# Operating the service

## Mixed catalogue export

The bilingual catalogue regression checks the exact exported set against the explicit article and source grants, including original OS articles and restricted records in the same edition.

## Reader cache recovery

Prepared pages, a lock or a directory that cannot be trusted or used trigger a preparation from the verified catalogue and private store. The PHP reader checks the rights window after final inventory validation and restores media bytes from the bundle. Keeping the pages is optional. They stand in `app/var/cache/prepared-pages/`, in a private folder of the system temporary folder on a read-only deployment, or in the private folder that `OS_PAGE_CACHE` names. `OS_PRIVATE_HOME=DIRECTORY php bin/prepare-pages.php fr en` prepares them before any visit, from the application folder and under the account of the site. Private store authorization remains mandatory.

## Explicit application storage

Application entry points require an explicit private instance for durable operations. The operator workspace, web roots and cache are reserved. Refuse symbolic path components. [Move a legacy instance offline](../../../app/install.md#relocate-an-existing-instance) before enabling the new path. Prepared pages use disposable storage under app/var/cache when available. On a read-only deployment they use a private directory of the system temporary folder, owned by the reader with mode 0700. They render in memory when neither is safe: a symbolic link, another owner, open permissions or a shared parent without the sticky bit. Preserve databases, original notes, private reports and keys outside that cache.

## Engineering assignments

[Host checks](../../../tools/dev/check-host.py) derive Claude flags from the same [native arguments](../../../scripts/dev/agents/claude-options.py) as the quota probe and reviewer. Neither development client requires a project isolation wrapper. Claude usage probes share the same disabled tools, hooks, external configuration and command handling as reviews. Malformed quota objects in the acquisition adapter produce a fixed readiness error. The separate [role tests](../../../tools/dev/tests/role-boundaries.py) verify mailbox and delegated credential rules. These optional operator utilities use Linux namespaces on a compatible host and do not launch the model client.

The [supervisor](../../../scripts/dev/agents/README.md) runs bounded native Codex assignments or tool-free Claude reviews with explicit public input. Unknown readings are recorded and do not stop work. Confirmed exhaustion blocks new work and stops the affected running client. The native client must confirm that extra usage is disabled before a Claude review. A subsequent indication of enabled billing halts it. Missing numeric windows alone do not prevent review. A successful report still needs independent disposition. After loss of the coordinator, the supervisor can reconcile a completed Codex attempt with its original mandate, worker receipt, exact report, verified session closure and free locks. A missing or mismatched receipt remains uncertain. Recovery preserves the original status and records the result separately. A stopped supervisor may have written a complete terminal pending file before the final status replacement. Recovery verifies ownership, regular file type, mandate and items, state, exit, time, report size, usage and the structure of each available quota window. Its separate record binds both the worker receipt and any terminal pending bytes. The status command exposes the reconciled client outcome only after verifying that record for the same attempt. An ambiguous pending file or a changed report leaves the attempt unresolved.

## Acquisition client

Use the platform root and the same absolute private `OS_PRIVATE_HOME` as the service. In addition to the application dependencies, use Python 3.12+ with PyYAML. The [native acquisition provider](../../../app/manual/provider.md) requires Linux, prlimit and Codex 0.179.0 or 0.180.0. Use the authorized file-backed Codex login with `OS_MODEL_LOGIN=native` or select a dedicated owner-only credential with `OS_MODEL_AUTH_FILE` for sealed descriptor staging. Combining them is invalid. The adapter only enables native live search for explicit research turns and requires a completed search event. The native read-only thread must confirm that its tools have no network access and its environment list is empty. A private temporary client home is discarded after each call. There is no API billing fallback.

## Engineering forecasts

A supervisor runs `python3 -IB tools/dev/estimate.py PLAN.json` with private receipt paths and measured seconds. The [planning procedure](../../governance/README.md#sizing-a-plan) describes the input and assumptions. Standard output reports model seconds and rounded minutes. Floating-point noise within four units in the last place of a positive five-minute boundary leaves that boundary unchanged. Each sample names a nonempty parallel list and exactly two serial reviews. Invalid selections, missing samples and inconsistent times fail without editing records. A floating-point rounding error of up to four units in the last place of elapsed time counts as zero residual.

## Container definition

The web image uses Ubuntu 26.04 without FFmpeg. The separate Ubuntu 24.04 decoder image installs the media packages without pulling in Bubblewrap. The build rejects an unexpected wrapper in either target. The web service retains the instance. The media service has an isolated network namespace with no external network, no application volume and a private Unix socket. The socket directory is mounted read-only by the web service. The [protocol](../../../app/bin/media_transport.py) accepts bounded bytes and a typed request. The [worker](../../../app/bin/media_service.py) independently measures media, validates coordinates and constructs utility commands. It never accepts a path or command from the web service. The decoder uses the earlier of the caller’s monotonic deadline and its local limit. Each peer ends its write side after one frame and rejects trailing bytes. The web service checks response types, fields and body shape and verifies the exact dimensions of a projected region. Tests cover invalid frames, oversized declarations, missing isolation and worker loss. See the [media guide](../../../app/manual/assets.md) for standalone operation.

The [Dockerfile](../../../docker/Dockerfile) and [Compose service](../../../docker/compose.yaml) define one deployment across environments. Instance settings, gateway routing and volume identity distinguish environments. The current hosting platform consumes the reviewed source tag and hosting requirements, with a separate build operated by the hosting team. The web image installs the locked dependencies in a dedicated build stage. The runner supplies the existing media tests by standard input to the running service and the recovery test to a separate container after stopping the server. It treats a skipped mandatory fixture as a failed check and retains media failure until the independent recovery check finishes. The runtime copy sets root ownership and grants read and directory traversal to the service without rewriting the files in a later layer. The service runs preparation and Apache under one non-root identity with the packaged code read-only. The web service has no published host port, requires explicit origin and reader mode and stores the private instance on a project-specific volume. See [container operations](../../../docker/README.md) for the build and access boundary. The [dedicated check](../../../tools/dev/tests/container.py) exports the committed app tree and verifies the effective Compose configuration offline. Its optional container exercise requires a local rootless Docker endpoint and uses a unique Omniscenda project with disposable state. It compares all three recovered snapshots with the backup receipt, looks for the project article and checks the specific refusal of a wrong digest. Cleanup is scoped to the generated Compose project and both image tags. An offline Compose check establishes configuration shape only. [Container qualification](../target/qualification.md#docker-delivery) tracks separate runtime evidence.

## Installation and maintenance

Use [operations](../../../app/manual/operations.md), [worker controls](../../../app/manual/workers.md), [runner](../../../app/manual/runner.md) and [maintenance](../../../app/manual/maintenance.md) for current inputs, authorities and results. O20 reports health. O22 handles index rebuilding. O23–O26 cover verification and backup operations. Keep private instance data and operator access outside the web root and deployment archive. Test a restoration into a new destination with known evidence, active restrictions and negative read checks before considering a switch.

Programme work requires the configured worker, policy, budget and domain. A preview is not a dispatch. Check receipts before retrying and keep work with unknown outcomes separate. The model adapter is optional. Do not infer provider access from a synthetic check.

The historical measurement, page migration, rehearsal, release check and schedule rehearsal scripts now live under `tools/dev/checks/`. The old team startup helper is absent. See [installation](../../../app/install.md), [hosting](../../../app/hosting.md) and [recovery](../../guides/recovery.md) for supported paths.

Keep the fixture scheduler with its original ledger. Treat an absent receipt as an uncertain debit and reconcile it before retry. In the separate PHP pilot, restoring nonterminal plans pauses them. The founder must reconcile lifetime submissions with `confirmedUsed` per plan and reconcile shared live counts separately with the local `researchreconcile` command. Neither confirmation substitutes for the other. See [maintenance](../../../app/manual/maintenance.md).

The [offline media companion](../../../app/manual/maintenance.md#preserve-composition-media-on-an-offline-copy) verifies O24 and the corresponding O26 inert preview, collects referenced composition files by digest and checks the private manifest when restoring them to a separate destination. It never grants access or activates an instance.

## Historical source · e914c31

Preserved for comparison. Follow the active contracts above.

``````text
<!-- baseline:start -->
# Administration and operations

**Current** · Implemented locally

## Local diagnostic and dispatch rehearsal

`python3 -B bin/schedule-rehearse.py` from the installed platform takes no arguments. OS access and a writable local directory suffice. A temporary instance creates its own keys and runs the scheduler against the PHP queue. No model, listener, external service or persistent schedule. JSON returns ok, dated checks and the failure if any. Exit 0 after cleanup, 1 on error. Backdated slots simulate sleep. The run exercises overlapping attempts, founder revocation, an interrupted receipt write, reconciliation, queue restart, explicit retry, stop and named grant expiry. Two native backups bracket enqueue. After restore, dispatch refuses a missing or copied scheduler ledger. The original debit remains charged in the separate private ledger. With a fresh local fixture grant the older copy returns no matching receipt and the later copy retains the original receipt with the case cancelled. Reconcile against the original ledger before considering any new schedule. Native backups exclude that ledger. Host power loss and a real recurring provider cycle remain untested.

Run from the platform root. `python3 -B bin/readiness.py --home ABSOLUTE_PATH [--backup ARCHIVE] [--supervisor CHECKOUT] [--json]` is a read-only Linux inventory. Requires OS read access. No key, HTTP, worker launch or provider use. It invokes `php bin/private.php runtime` for JSON runtime metadata, checks Composer versions, private state, process evidence, available resources and an optional archive up to 16 MiB. Exit 0 means the observed checks passed, 1 needs attention and 2 means blocked or incorrect arguments. A backup still needs a restore test. Check Windows port capacity separately on Hyperion.

`python3 -B bin/schedule.py --home ABSOLUTE_PATH` takes the following subcommands. OS owner access to a private fixture is required. The file research/disposable must contain the word fixture followed by a newline. JSON output. Mutations simulate unless explicitly committed. No daemon is installed.

- `init --limit N --period-seconds S --commit` binds a fixed UTC reservation budget to the store.
- `apply PLAN.json --expected-revision N --reason TEXT --commit` creates at zero or replaces the matching revision. Fields are id, topic, domain (tower or music), start and expires in UTC to the second, interval_seconds (null for once), integer priority, status (active, paused or permanently stopped) and optional skip array of UTC slots.
- `status [--at UTC]` returns the budget and due occurrences, latest slot only per plan. Highest priority first. Changing a plan affects future dispatch. Control existing cases separately.
- `run OCCURRENCE --expected-revision N --grant FOUNDER_FILE --commit` reserves one occurrence then submits one native fixture case. The ledger records the receipt. No model or worker starts. A replay returns the prior outcome.
- `reconcile OCCURRENCE --grant FOUNDER_FILE --commit` looks up the original intent using the console-only founder operation `researchreceipt` (requestId and intent in, receipt or null out). Missing evidence leaves the reservation charged. Only use `--close-charged REASON` after investigation. Keep the ledger with the fixture. A restored instance requires fresh authorization.

An interrupted job remains blocked pending reconciliation. If a pause was requested, retry preserves the pause. Use a distinct authorized resume while capacity and the original deadline permit.

## Bounded research worker

Use the platform root and the same absolute private `UK_PRIVATE_HOME` as the service. In addition to the application dependencies, use Python 3.12 with PyYAML. For live calls the tested host has Linux user namespaces, Bubblewrap, prlimit and Codex 0.179.0 signed in to ChatGPT. Select the existing owner-only credential with `UK_MODEL_ADAPTER_CHATGPT_AUTH_FILE`. Keep secrets out of configuration and Git. No API billing fallback.

1. Issue only missing grants through `php bin/private.php issue ROLE` for worker, author, reviewer and validator. Protect the instance and all four key files. Use the existing founder key solely for private workspace access. Keep the loopback service running while using the web UI.
2. Read `config/agents.yaml`. The role guides in the sibling guides directory, model, effort, report rules and run limits are resolved before dispatch. Override with `--config PATH`. Use a private JSON policy file mapping each authorized hostname to host, upstream, basis, expires (UTC ISO timestamp) and uses (list). Discovery requires discover, store and model. A cited amendment additionally requires read and reference. Export is separate. Unknown uses must be withheld.
3. Inspect `python3 -B bin/worker.py check --policy FILE` with OS access to those files. This checks account capacity and isolation without sending a prompt. Start `python3 -B bin/worker.py run --policy FILE` and open Enquêtes. Confirm the mode and measured quota before commissioning. The pilot has two concurrent topics, one call at a time and at most 900 seconds of dispatch. One installation admits four live questions and one reassessment. Usage observations can be missing. Each acquisition tries at most three candidate pages. Monitor the console for failures. Source qualification acts within the operator policy.
4. `--once` handles at most one step. `python3 -B bin/worker.py drain` asks the local instance to stop after the current step. Verify the worker exit. A killed worker can leave an outstanding reservation. Restart the sole worker to mark its incomplete reservation blocked immediately. If no restart occurs, the next claim checks lease expiry. Inspect provider usage and actual effects before a manual retry. Reconcile cancellations and later human decisions after restoration. Never downgrade a live store to software that ignores research holds.
5. To rehearse without Codex or a publisher, use a distinct disposable home with a private `research/disposable` marker containing the line `fixture`. Replace `--policy FILE` with `--fixture FILE` for check and run. Supply an owner-only JSON object with example.org as its sole policy under policies and simulated passage lists and role reports keyed by topic under topics. Keep that service separate from user data and real use.

### Catalogue mode

With `--policy FILE`, use one JSON object per authorized citation host. Adding a catalogue adapter selects catalogue mode for the whole worker. It never falls back to publisher websites. Store the file with the instance, outside Git. Set `UK_MODEL_STOP_PERCENT` between 1 and 100 to stop at the specified percentage used in any observed account window before a model request. The default is 100. The private trial used 86. A missing second window is unknown. A local step count is separate from the provider's account use.

| Private setting | Discovery and citation | Inputs and output |
| --- | --- | --- |
| `pop.culture.gouv.fr`, adapter `heritage` | HTTPS GET on `tabular-api.data.gouv.fr/api/resources/{resource}/data/`, citation on `/notice/merimee/{reference}` at the configured host. No account, key or cookie. | Obtain the current resource identifier for the authorized protected buildings table from its publisher and set `resource`. A French question or quoted name yields a title, optional municipality, protection type and date, notice update and locator. |
| `catalogue.bnf.fr`, adapter `bnf` | HTTPS GET on `/api/SRU` with CQL, UNIMARC XML. Citation on `/ark:/12148/{record}`. No account, key or cookie. | Topic with title and contributor, optional year in parentheses, or a supported score edition query. Returns bounded bibliographic data including credit, locator and attribution. Set `allow_new` to true only with authority to propose linked works. |

For source diagnostics, `python3 -B bin/heritage.py TOPIC --resource ID` and `python3 -B bin/bnf.py TOPIC` accept an optional `--limit` up to three. Local OS access and operator authorization for the request are required. These standalone commands issue one live lookup each. They print JSON candidates and diagnostics to standard output. They cannot establish rights, reserve work or update the catalogue. Do not pipe results directly into a model.

`python3 -B bin/worker.py run --policy FILE --until-idle` processes available steps under the same four grants, stops on idle or budget exhaustion and emits local JSON progress and an exit receipt. It cannot be combined with `--once`. The web server may remain up. The last configuration alone does not demonstrate a running worker.

## Research previews

Run `python3 -B bin/research.py` from the platform root with an absolute private `UK_PRIVATE_HOME` or `--home PATH` before the subcommand. Requires local OS access and the active owner-only founder key in the instance. The CLI prints private JSON with a store version, action and result, or fails with a nonzero exit. No provider, network request, reservation or decision change.

- `preview --edition SHA256` or `preview --role reviewer --guide SHA256` takes the old digest. It lists affected cases and decisions, human protections, exclusions and conditional workload. Author and validator guides are also selectable. Check rights, revision and capacity again before dispatch.
- `sample --seed evening --limit 12` gives a stratified selection with case IDs, denominators, missing verdicts and measurable disagreements. Keep the result with its snapshot version to reopen the same cases after the population changes.
- `simulate --slots 1` estimates the next step under a single worker. Pass 0–4 free slots after checking host and provider capacity. Omit the option for unknown capacity. Candidate order and grant availability come from the snapshot. No live quota measurement is made.

## Operator commands

The local sample permits references without quotation. Each article and URL policy requires explicit boolean read, reference, quote, export and revoked fields and a visible attribution. A false export permission keeps an otherwise readable subject out of downloads. Never infer permission to export from permission to read.

Use the [shell access table](access.md#shell-entry-points) for command forms, OS prerequisites and role credentials. Paths below start at the platform root.

- `python3 -B bin/install.py --home PATH [--check]` diagnoses dependencies and instance access. Without the flag it initializes or reuses the service, returning the URL, PID and founder key path. Visitor access defaults to public on loopback. Managed launches honor `UK_PRIVATE_PORT`, `UK_READER_MODE`, `UK_PAGE_MODE` (pages or legacy) and `UK_PRIVATE_LOOPBACK` (127.0.0.1 or ::1).
- `python3 -B bin/measure.py --base-url ORIGIN --users N --duration SECONDS` reports local HTTP throughput, latency, errors and initial link checks. Use disposable instances. `python3 -B bin/rehearse.py` exercises migration and fallback on synthetic data in a disposable tree.
- `python3 -B bin/package.py` creates, verifies and restores full or selected reader projections. See the [package format](../../../app/package.md). Restore emits JSON on stdout and grants no serving rights.
- The operator command `php bin/reader-import.php ARTICLES ASSESSMENT DECISIONS SOURCES PLAN` requires a new catalogue. A trusted local operator authenticates the files independently. SHA-256 binds exact bytes and cannot identify the author of a receipt. The plan binds the three review files, article files, per-URL reference policies and reviewed translation variants. Each article needs independent acceptance and validation and every URL needs a local reference decision for that article. It returns the count and plan digest. Store the files outside transfer scope.
- Appending `--correct KEY_FILE` requires founder access, one reviewed next revision, the current store version, previous article digest and reason in the plan. Identity, type, language, release decisions, relations, sources and rights remain fixed. A successful correction retains the old version privately and returns the ID, version, revision and plan digest.
- `--append` completes a new sample with additional reviewed subjects. Set `extends` to the initial plan digest. The initial import must still be the sole event at version 1. Reject conflicting identities and changed terms for an existing URL. Check the combined graph before the atomic write. The original catalogue stays intact on failure.
- For a visitor subject the founder can send `reconsider` with `id`, `published`, `version`, `requestId` and `reason`. With `sourceId`, the operation imposes or lifts a hold across all citations of that exact URL. It never grants new source rights. A replay returns the original receipt. Consult `list` for current status. Restores place previously published articles on hold pending reconciliation.
- The founder's `list` also returns `media` entries with `id`, `assetRevision` and `held`. For an asset, send the same decision fields using its ID and current integer `assetRevision`, without `sourceId`. False holds the asset across placements and locales. True lifts only this hold. The receipt includes ID, asset revision, state version and `media-held` or `media-released`. Restore holds all current media before serving any guide or article.

- `python3 -B bin/start.py` returns the verified local address, service status, process ID and path of the founder credential. A conflicting listener prevents reuse.
- `python3 -B bin/recovery.py backup FILE` takes the instance from `UK_PRIVATE_HOME` and writes a new verified archive without credentials. Treat the archive as private.
- `python3 -B bin/recovery.py restore FILE` requires a fresh destination and restores data with fresh founder access and open work paused. Existing destinations are refused. [Recovery contract](../../../app/recovery.md)
- `python3 -B bin/reuse.py RECORD.json` reads one local export. Supply `--collection DIR` to verify its quotation against the source edition. [Verification limits](../../../app/reuse.md)

## Existing local tools

Local files require an OS account with access to the relevant files. No UK account, password, passphrase, key or session cookie is required for the four commands below.

| Entry point | Input | Result and boundary | Authentication |
| --- | --- | --- | --- |
| `php local/operations/proposals/console.php submit example` | Synthetic sample or a compatible JSON file in place of `example` | P01 behavior in private local state outside the web server | Local files |
| `php local/operations/proposals/console.php status P-00000000000000000000000000000001` | Example proposal ID | P02 receipt from that same local state | Local files |
| `python3 -B local/operations/proposals/test-console.py` | Local PHP demo and platform dependencies | Dispositions, duplicate, conflict and unsupported creation checks | Local files |
| `python3 -B tools/prototypes/w05/W05-E/test_lifecycle.py` | Separate synthetic cases | Decision and application simulation | Local files |

The ignored demo tools exist on the current workstation. A fresh clone lacks them.

## Dispatch one private agenda item

From `app/`, use `python3 -B bin/worker.py schedule --home ABSOLUTE_HOME --grant FOUNDER_FILE`. The local operator needs OS access to the private store and its owner-only founder key. JSON status is idle or preview. With `--commit` one eligible occurrence can return dispatched with a queue receipt. No listener or provider is needed. No timer is installed.

An error or unconfirmed write returns nonzero. For unconfirmed, preserve the occurrence and check the queue, plan debit and original request receipt before retrying. Each invocation lists the current plans again and may select a different item. The separate disposable ledger exercise has no authority over this agenda.

## Interpret worker status

The unrestricted founder’s authenticated list response includes `research.worker`. Check it on the Enquêtes tab or use `php bin/private.php call list FOUNDER_FILE` with an empty JSON object on stdin. The worker locks a private progress file for its current generation after preflight. Starting, active and draining require a fresh observation. Stalled means the observed phase exceeded its deadline. Unknown means the lock or observation is insufficient or inconsistent. Stopped means the worker lock is free or absent.

For stalled or unknown activity check the owner process, last job, receipt and provider usage before considering recovery. A stopped process can still have outstanding work. Reconcile uncertain effects before retrying. Listing and refreshing start no work.
<!-- baseline:end -->
``````
