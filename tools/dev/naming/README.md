# Comparing subject naming rules

## Replaying a naming fixture

Use `php tools/dev/naming/portable.php FILE.json` from the repository root. Supply a JSON object keyed by case. Each value is a short list of projected subjects with unique IDs, titles, types and optional public facts. The command reports candidates, incremental forward and reverse registries by ID, stability and distinctness. It checks existing links at each arrival. Run alternate names of one subject as separate inputs. Keep expected spellings outside this input. Compare a missing candidate separately from an unequal address. An order-independent fallback does not prove that the correct subject type is available. The [instance command](../../../app/manual/reader.md#address-changes) checks the real rights projections.

This is an isolated study of [cross-instance naming](../../../docs/specifications/target/homonyms.md#independent-naming-across-instances). It never writes to the OS catalogue or changes live routes. Run from the repository root on the FORGE. Offline checks use `python3 -IB tools/dev/tests/naming.py`. With a private study directory already present, `python3 -IB tools/dev/naming/study.py local/state/EXPERIMENT` prints a JSON report. No model is used in either command.

## Design

The frozen TSV contains 60 French inputs in five successive stages of 5, 10, 15, 15 and 15. Four editorial levels cover the general field through a specific property or phenomenon. The last stage contains three unseen families plus three other cases. Do not send annotations to a client. Do not adjust rules or prompts from holdout outputs.

- Direct asks the model for its own final path. Guided chooses a role from a common list and OS joins the name, noun and distinguishing detail. Both report the same diagnostic role.
- Facts asks independent factual questions. The first positive predicate in the fixed order determines the role, with ambiguity first. OS extracts a short noun phrase from the beginning of a factual definition, then assembles the address with the supplied name and identity clue. No model-selected type or address is requested. The alternative open wording extracts a role from a short free description using a fixed vocabulary. Compare open vs closed only on the first 15. Neither is an ontology or a guarantee of correct facts.
- Each normal method is repeated independently on the first 15. A group of five titles shares one context. A fresh client turn receives exactly the same group in each comparison. Responses correspond by position. Compare identical prompts separately from different names of one subject.
- The control uses the actual PHP route generator on titles alone and on two invented records with the same title, in both arrival orders. It does not simulate the rest of the production pipeline.

## Reading the evidence

Each row declares accepted broad roles, a pattern for its specific noun and space-separated required lexical clues (alternatives use a vertical bar). Score clues in the normalized name, noun and detail, not in the supplied title. For the two ambiguous prompts require no invented address. Syntax checks lowercase ASCII, hyphen separators and 64 characters as study criteria only. The address must also carry the required identity clues itself. The composite score requires all five tests. The title-only control reports the same alias and collision pairs. Inspect disputed answers before drawing conclusions. A lexical miss need not be a factual error. Exact repetition is a different measure. A correct-looking string alone cannot establish identity.

The report groups cases by their first accepted role, while scoring against every listed alternative. Paired contrasts give the cases won only by one of the methods on the shared inputs. Flagged IDs explain each failed check. The replay simulates competing claims on copies of the output, in increasing and decreasing level order and with neighboring addresses first. It neither asserts a factual parent relationship nor sends additional examples to the model. Incomplete and unknown subjects stay pending. This tests deterministic admission given fixed outputs, not model invariance to a changed prompt. A separate PHP fixture exercises historical aliases under a reviewed rule change.

The two Titanic film prompts share one identity. Different subjects sharing an address and repeated names producing incompatible addresses are reported separately from the score. Dates, place variants and identity clues must survive normalization. Only a paired comparison on identical items is meaningful. These small, related examples cannot establish population accuracy.

## Live boundary

Run only authorized stages, using `python3 -IB tools/dev/naming/study.py local/state/EXPERIMENT --stage N`. Supply each new review issue with `--review ISSUE`. Earlier reviews are included automatically on restart. The native OS adapter uses Codex, a ChatGPT account, low effort, no search and a 100-second timeout. The tool reports measured uncached tokens including known reviews between groups. Shared subscription usage also includes other projects. It cannot measure the cost of this study. Follow the [supervision rules](../../../docs/governance/supervision.md#resources) for reminders, explicit limits and access. No paid overages.

Keep the private directory intact. The protocol, input and controller are pinned. A started request without a complete receipt, a failure or unknown spend requires reconciliation before further dispatch. Verify the controller and child are gone and retain the evidence. After the deadline, use the same directory with `--exclude-repeat LABEL REASON` alone for a lost optional repeat. For a lost primary use `--exclude-covered LABEL REASON` only if two other primary methods have complete matching groups. The missing observation stays out of scores and measured spend and is never retried. Report the resulting unequal denominators and use only matched subjects in paired comparisons. Reports list incomplete dispatches separately. Preserve the previous study and a linked continuation receipt when the controller must change. Run `--upgrade-from COMMIT` alone with the previous controller commit in the same study directory after reconciliation. It checks the prior fingerprint against the current titles and protocol plus the previous controller bytes, compares grouping and invocation source, preserves a receipt and replaces only the lock metadata. Review the scoring independently. Carry all observations, exclusions and review references forward. Only a documented refusal before dispatch can be treated as an unsent request. Never replay an uncertain outcome.

Live batches wait for host capacity with a bounded `--wait` in seconds. Defer saturated load, memory shortage and high or unknown I/O pressure. Below saturation when load averages exceed half the processor count, require a two-second sample showing at least half the CPU capacity idle or waiting, then recheck pressure. Resume the same command after a clean stop. Store no private inputs in Git.

## Diagnostics without retuning

Preserve the frozen score. Inspect the cases that fail solely on noun vocabulary separately. Repeated abstentions are not usable links. The repeat report distinguishes literal equality, identical nonempty paths and identical paths passing both times. It excludes unmatched runs. For closed questions, count positive answers compatible with any reference role, positive sets containing no accepted role, and sets where precedence hides a compatible answer. Count blank definitions separately. These observations cannot establish that the wording caused a miss. Compare input groups separately when the denominators differ.

## Offline bilingual replay

Run `php tools/dev/naming/portable.php SETS.json fr` and repeat with `en`. Supply a JSON object mapping case names to arrays of projected fixtures with id, title, type and facts. Never include expected slugs as input. With Composer installed, append `--instance` after the language to test the active rule revision in the selected OS_PRIVATE_HOME. Each test still uses an empty namespace. The tool does not write any records. Each case starts without reservations and runs in both arrival orders. Compare the returned offers, reasons, ordered assignments and distinctness. Prior ownership and export agreement are checked at each arrival. Compare expectations separately. A stable fallback is not proof of a correct identification.

## FORGE coverage

Run `python3 -IB tools/dev/naming/observe.py init` once with the approved starting edition.
The baseline is private and fixed. Run `refresh` after a change. The authenticated
Share page at `slugs.html` reports both languages. An absent baseline item stays
in the denominator and later arrivals have their own counts. Stability and
review are separate. A review receipt is an operator-controlled private map
of subject ID to the exact observation seal under
`local/state/slug-coverage/reviewed.json`. Issue it only after independent
type review and navigation checks. A changed input invalidates its receipt.

For an approved monitoring period use `watch --until UNIX_SECONDS`. One process
checks the current edition and relevant inputs every 45 seconds. Rebuilds run
through the shared heavy-work guard. While a rebuild is waiting the page shows
the previous time and warns when stale. Check the process and observation after
a host restart. The optional `evidence` command writes bilingual eligible naming
inputs locally for the supervisor. Keep all JSON outside Share. Never submit a
title from the observer. Check the renderer with
`python3 -IB tools/dev/naming/test_coverage.py`.

## Reviewing class vocabulary

Compare a fresh instance with the instance that has the approved definitions enabled. A literal class supported by the cited opening takes precedence over a less specific suggestion. Keep that class in the portable binding too. Run `python3 -IB tools/dev/naming/test_classify.py` to check partial updates.

The generator rejects two explicit names under a single evidence key, even for identical spellings. Inspect homonyms separately. Omit the optional fourth field for an unresolved case. The generator does not decide whether two subjects are the same.

The optional third path argument to `classify.php` selects an explicit previous vocabulary for reproducible generation. Without that argument the installed vocabulary supplies the baseline. Unrelated bindings, names and classes remain. Contradictions with a registered translation require a separate reviewed correction. A fourth column matching the title explicitly retires that English override. Record intentional reuse in the private review sheet even when both languages have the same spelling. A specific public title and type suffice for an established name without adding a class from restricted facts.

The fourth optional tab-separated field is an established English navigation name. Identical spellings keep the ordinary title. A different name requires an exact public evidence key. Do not copy private source details or justifications into the generated vocabulary. Preserve previously supported types that are still applicable. See the [naming guide](../../../app/manual/naming.md).

Keep the independent examination receipts in `examined.json` beside `reviewed.json` in the private observation directory. Both map subject IDs to the observed seal. The first records which terms were examined. The second requires successful language and route verification. When the first ledger exists an old verification cannot count without a corresponding current examination.

Use the approved bilingual observation as the private starting point. Match
the exact title and public navigation group for broad classes, the public
type for specific ones and the cited opening for generic records. Have a
different reviewer check the French and English nouns, including every
uncertain case. Do not copy restricted facts, drafts or private annotations
into the vocabulary. The administrator's local patterns remain authoritative.

With one reviewed UTF-8 TSV row per input (subject ID, French class, English
class, no header), run `php tools/dev/naming/classify.php EVIDENCE.json LABELS.tsv`.
Inspect the JSON before replacing `app/src/PrivateV1/reviewed-names.json`.
Keep earlier bindings that remain supported outside the input set. Compare
the bilingual impact on two copies before any owner action. Run
`php app/tests/slug-evidence.php` and the existing slug tests. Recheck
published group changes and loss of evidence. A move remains a proposal
until the instance owner applies the matching preview.

## Checking a migration

Keep the original complete bilingual refresh preview from
`php app/bin/page-addresses.php preview` privately. Compare the ID sets
and targets against both rehearsals. Save previous canonical and alias
owners before applying the approved receipt. Test rollback on copies.
Keep the catalogue and its settings stationary while verifying each site.

With the matching OS_PRIVATE_HOME and OS_KNOWLEDGE_HOME, set OS_PAGE_CACHE
to a fresh, owner-only directory unique to this site and this check. Run
`php -d memory_limit=512M app/bin/prepare-pages.php fr en` after applying,
then `php -d memory_limit=512M tools/dev/naming/verify.php PREVIEW.json`.
The reader requires one current shelf per language and a full projection
with only move or unchanged decisions. It checks prepared destinations,
former paths, translations, search, history, Markdown grants and exports.
Exit 0 indicates agreement, 1 reports mismatches by ID and 2 means the
inputs cannot certify the migration. Keep the report private.

A matching shelf alone cannot prove which installation produced it. Never
reuse a cache across sites. Compare the complete prior alias inventory
separately. Compare `datesDigest` and every `undated` ID with the original
projection before accepting history. A revision can lack a dated event.
A difference requires investigation even if both caches are internally
consistent. Then visit representative pages on desktop and phone, then repeat
the preview on the same instance and require every row unchanged.
