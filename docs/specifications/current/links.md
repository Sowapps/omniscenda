# Links between knowledges

## Reconciliation after writing in v1.6.0-r4

The [local OS command](../../../app/manual/references.md#reconcile-a-selection) checks up to 24 selected readable sources. It recovers independently supported separate subjects from the exact published revisions. The ordinary missing-topic inventory still excludes resolved candidate findings. The selected comparison includes those proofs. A review is tied to the ordered proposals by digest. Older receipts must reconstruct the original review input, including candidate introductions. A changed relation cannot borrow the former finding. A retained readable title and introduction from history can verify an old receipt but cannot authorize a new target. If an exact spelling competes with a renamed subject, the selected introductions must resolve the meaning. Independently identified homonyms are grouped by verified target, not spelling. A pending homonym does not supersede a verified distinct candidate. A verified current target, or an exact established meaning on an already reviewed reference, can be reused without a model. Historical proposals are evidence, not a live count of missing subjects.

When an acquisition specifies the established public sense and name of a pending destination, OS carries that sense through placement and the final subject check. A paraphrase alone does not replace the identity. For older publications the comparison can ask an independent OS reviewer to verify an introduction against the cited passages, or to distinguish an unassigned meaning. Results are reused for unchanged inputs. A preview never activates the title queue.

Only confirmed relationships enter the navigation graph. It retains existing inline anchors and reports competing senses, missing evidence, self references, uncertain results and cycles separately. A reconciliation creates typed links in navigation, without automatically annotating words in prose. Publication remains independent of this step. No reader privilege, public schema or server dependency changes.

## Pending subjects in v1.6.0-r2

The [supervisor inventory](../../../app/manual/references.md) compares study receipts with final revisions and scans the readable edition for mentions. It reports review status, passages, distinct sources and approved references separately. A title alone groups search results, never identities. An explicit decision uses a permanent sense key. The preview binds the changes to the current edition. See [the decision](../../decisions/README.md#missing-destinations-and-source-trails).

Public decisions travel with the source in the navigation field of its exchange metadata. The existing links file keeps its format. A reviewed destination can be readable before publication without creating a knowledge. The edition projects incoming references, placement, parents and permitted traces into small files. The forge renders a stable relative Markdown page for each confirmed pending destination. The same page leads to the canonical record after binding. HTML resolves a bound address temporarily to the current wiki path. A withdrawal suppresses its incoming links and the pending view.

The first confirmed source, an additional mention, a relabel and a binding are different decisions. A supported passage can remain a graph edge without an inline occurrence. The reader also shows the catalogue path separately from broader subjects and from inclusion. See [exchange checks](../../../app/tests/v1-exchange.py) and [inventory checks](../../../app/tests/knowledge-inventory.py).

Restoration reconstructs confirmed names and anchored spellings from the public edition. Missing study files do not reconstruct unconfirmed proposals. A published address survives the loss of its last incoming link. Each parent path ends in a root or a notice that the higher parent is not established. A competing publication of the same destination is set aside on exchange. Corrections retain a reference only when its proof and supporting sources survive. The import checks a public passage locator against the same patterns used when it was collected.

Renames and edge labels advance independently. A new layout break removes only the inline placement. A withdrawal arriving from before the binding keeps the hidden identity. A lower-case longer proposal reserves its span even when it cannot itself be counted. On import, a PMC trail must match the cited document. The reader also opens repository copies that have only a locator.

The original title stays on the reference across renames so the inventory can still recognize evidenced spellings without an inline link. Layout is checked against the selected edition even when two instances send the same revision. Both Europe PMC and S3 XML locators lead to a readable public copy and to the file consulted.

On the same layout, conflicting inline decisions require reconciliation. Only proposed names reserve additional case variants for long titles. A publisher URL and a different consulted XML address are both visible when authorized.

The edition applies layout cuts only when displaying an anchor. The approved location still travels in both directions. The inventory respects classified names even after binding. For a citation with a publisher URL and a separate PMC XML locator, the latter must match the exact read receipt, title and edition. Two different repository URLs are ambiguous.

On import, current layout positions are checked against the exact text before use. For a bound proper name the inventory uses only the forms of the published knowledge, irrespective of the spelling of the pending title or the previous excerpt.

## Links between readable texts

The [target](../target/links.md) keeps the requests of the operator and what remains.

[The links module](../../../app/bin/v1_links.py) finds in each published text the names of the other knowledges. A model gives once for each title whether it is a proper name and which other names French texts use. A program then finds the passages: exact case for a proper name or an acronym, free first letter for a common noun, the longest name first, never inside a quotation, an existing link or across a cut of the page. The model answers yes or no for each passage, with the first lines of the target. Two passages at most are judged for one target. A refused passage is kept and never asked again, nor is one whose word another link already holds. A correction received from the other instance keeps our links on every text that it left alone.

A link is `[start, end, target]`, two positions in the UTF-8 bytes of one exact text, named by its SHA-256. `links.json` beside the record of the knowledge holds them with the refused passages and the names of the title. An edition holds them in `links/ID.json`. [The reader](../../../app/src/PrivateV1/TextLinks.php) draws them after the layout. It draws a link only when the target has a readable page, so a withdrawn knowledge leaves the plain word. A corrected text loses its own links alone. The forge draws the same links on the pages for GitHub. The Markdown view of the application shows the plain text.

[The linker](../../../app/bin/knowledge_links.py) goes on where it stopped and shows its answers by group. `--propose FILE` keeps them apart for a reading by a person, `--publish FILE` shows them. Links travel in the branch without a new revision. When both instances linked one text, both sets stay, and the first one received wins on a word that both chose. An application without this chapter keeps the file as it is.
