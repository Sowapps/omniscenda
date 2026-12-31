# Where each long operation starts and ends

The [target](../target/performance.md#finding-an-operation-again) keeps the request of the operator. Each numbered operation, such as K02 or R05, is found with `python3 -IB tools/dev/docs.py find K02`: its command, its route, its input, its output and its screens. This page holds the operations that have no number, or whose work goes on after their answer. Paths start in `app/`, unless they start with `scripts/` or `tools/`.

## Manual performance measurements

[Manual qualification](../target/performance.md#qualification) is independent of the integration gate. The [command](../../../tools/dev/checks/operations.py) measures one selected group on a disposable FORGE copy. See the [runbook](../../../tools/dev/README.md#manual-performance-qualification). No automatic launch or receipt is required. The scope check for [registered operations](../../../app/config/operations.json) still requires a declared measurement or exclusion. A missing result or exceeded limit fails the selected run.

An interactive confirmation, a verified acquisition stop and exclusive service locks precede the copy. The supervisor monitors resource pressure and owns cleanup. The acquisition stop marker survives completion, cancellation and overload. The command never resumes a service. FORGE serializes service starts and stops separately from the measurement. Automatic recovery checks the pause inside that transition. Only an explicit start with both service locks held by the new process can lift the pause. Management uses only the page lookups that supply its identifiers. Exchange skips web initialization. Neither performs the reading benchmark.

## Reading

| Operation | Starts at | Ends with | Where to follow it |
| --- | --- | --- | --- |
| Prepare the pages of a language | `bin/prepare-pages.php LANG`, or the first visit, through `PageEdition::prepare` | One file `LANG-….shelf` in the page folder, shown in one operation | The command prints pages, seconds and memory. `LANG.lock` is held meanwhile |
| Prepare them beside the visits | `PageEdition::prepareBeside`, when a received edition only holds more | The same file | `….tried` tells the last attempt. A failed one starts again after 30 seconds |
| Export the whole edition | `GET /api/reader/package` with the type of the composed pages, through `PagePackage::pieces` | The JSON file, complete before its first byte leaves | The answer: a fault gives an error and never a cut file |
| Export it by the program | R05 with `scope: edition`, from the console or `POST /v1/exports`, through `whole` in `bin/v1_reader.py` and `bin/history.php` | The same package with its receipt | The answer, stopped after 60 seconds. It needs twice the size of the package in the temporary folder meanwhile, beside the file of its caller |
| List or export every text for an older client | `GET /api/reader` and `GET /api/reader/package`, through `ReadingRecords::visible` | One JSON file | The answer |

## Exchange

| Operation | Starts at | Ends with | Where to follow it |
| --- | --- | --- | --- |
| Receive the knowledges | `bin/knowledge_exchange.py receive`, every hour by `bin/knowledge_service.py exchange` | A new edition named in `current`, or nothing changed | `status.json` of the knowledge folder: `received`, `problem`, `aside` |
| Send the knowledges | `bin/knowledge_exchange.py send`, at the end of a series by the same service | A commit confirmed on the branch `knowledges` | `sent`, `sentCommit` and `problem` in `status.json` |
| Build an edition | `bin/knowledge_exchange.py build`, `Exchange.switch` after each change | `editions/NAME`, its registry, then `current` | `edition`, `switched` and `inputs` in `status.json` |
| Accept, link or withdraw a knowledge | `Exchange.accept` and `Exchange.link` | A local commit, then an edition | The commit on the local branch, then `status.json` |

## Writing

| Operation | Starts at | Ends with | Where to follow it |
| --- | --- | --- | --- |
| Write or complete a knowledge | K02, or `scripts/dev/knowledges.py ask` and `complete`, taken by `bin/knowledge_service.py write` | `bin/title_acquisition.py` hands an approved text to `Exchange.accept` | K01, or `scripts/dev/knowledges.py status`. The study keeps its own files |
| Answer a question | `scripts/dev/knowledges.py question`, or A19 from the site, taken by the same service | The written answer, or the subjects to write first | `scripts/dev/knowledges.py answer`, A21 |
| Look for links, compare with the plan | `bin/knowledge_links.py` and `bin/knowledge_subjects.py`, between two writings | `Exchange.link`, or a proposed place | `scripts/dev/knowledges.py status` |
| Reserve the address of a new text | `reserve` in `bin/v1_public.py`, through `bin/catalogue.php reserve` | The addresses kept with the decision | The decision that asked for it: an address refused leaves it unpublished |
| Deliver an addition to a published knowledge | `bin/publication-handoff.py`, through `bin/catalogue.php delivery` | One sealed packet | Its digest, printed at the end |

## Management

| Operation | Starts at | Ends with | Where to follow it |
| --- | --- | --- | --- |
| Back up and restore | O24 to O26 in `bin/v1_maintenance.py`, `bin/private.php backup` and `restore` | An archive proved after its writing, or an instance whose publications wait for a decision | The receipt of the operation |
| Measure one operation group | `tools/dev/checks/operations.py` | The table, then a receipt in `local/state/measures/` for the committed code | The output, line by line. Exit 1 names what exceeds |

R12 checks a package that the caller supplies, so it holds that package whole, and its memory follows the size of that package. `bin/console` refuses more than 64 MiB. `bin/v1_reader.py --verify` reads a local file of any size. The measure covers a selection, and the check of a whole edition is not made lighter yet.
