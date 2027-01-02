# Versions

The [rule](../../docs/governance/README.md#version-numbers) says how a number is chosen. The newest one comes first.

| Version | State | Date | What it brings |
| --- | --- | --- | --- |
| v1.7.0-r10 | FORGE candidate | 2 January 2027 | Shared terminology, reviewed bilingual slugs and distinct examination and verification receipts. [Rehearsal](#reviewed-terms). No production release. |
| v1.7.0-r9 | FORGE candidate | 2 January 2027 | Bilingual slug coverage and migration checks, qualified short names and bounded queue handoff. No production release. [Checks](#slug-verification) |
| v1.6.0 | Stable, in production | 30 December 2026 | Reader performance, questions, publication recovery, ancestry and links to published or pending subjects |
| v1.6.0-r4 | Included in v1.6.0 | 30 December 2026 | Reconcile reviewed references with published and pending subjects |
| v1.6.0-r3 | Candidate for the site of the forge | 30 December 2026 | Send accepted batches at shutdown and recover unconfirmed transfers on restart |
| v1.6.0-r2 | Candidate for the site of the forge | 29 December 2026 | Missing destinations, ancestry and source trails on the forge |
| v1.6.0-r1 | Candidate for the site of the forge | 28 December 2026 | Light pages whatever the number of knowledges, questions answered from the knowledges, sources that suit the subject, a cheaper writing, every operation measured |
| v1.5.0 | Abandoned before any deployment, because a page needed too much memory | 27 December 2026 | Knowledges that travel without the code, links inside the texts, homonyms |
| v1.4.0 | Stable, replaced | 26 December 2026 | |
| v1.3.0, v1.2.0 | Stable, replaced | 26 December 2026 | |
| v1.1.0, [v1.0.1](v1.0.1.md) | Stable, replaced | 23 December 2026 | |
| [v1.0.0](v1.0.0.md) | Stable, replaced | 22 December 2026 | |

## Closing v1.6.0

Production was confirmed on 30 December at commit `6adfec7d7f3d6e88d5018acfd0e8b194facb8645`. The knowledge branch can advance independently. A matching public inventory does not identify the active knowledge commit.

At release, nine of fourteen planned development items were recorded as delivered. Five remain [open against their original scope](../../docs/specifications/target/progress.md). T01 and T02 cover structured facts and typed relations, T09 concerns conflict resolution inside the application, T24 concerns commit and push coverage, and D25 concerns writing cost at equal quality. The deployed release did not establish these complete outcomes. T26 stays open for tracking the last modification of each component.

The working number 1.6.1 currently covers documentation planning. It conveys no stable tag, production change or assignment of the remaining product features.

## Reviewed terms

The candidate replayed three untyped titles on two isolated installations in opposite order. The writer and independent reader responses were simulated. This checks how OS carries a decision through publication. It cannot measure a live writer’s accuracy.

The 130 reference cases gave stable results in both orders. Of these, 34 matched the proposed spelling, 66 returned a different proposal and 11 remained open as expected. Another 19 lacked a supported short name or a valid municipal code. A separate replay supplied synthetic evidence for those 19 without changing the original results.

The disposable migration matched all 1,894 proposed French and English slugs across 947 subjects after reconciling one optical class with the installed definitions. Reversal and a second application passed. Keep the [live report procedure](../../tools/dev/naming/README.md) separate from the rehearsal.

## Slug verification

The reference catalogue started with 6 of 866 subjects clear and none
verified. All 866 bilingual subjects passed evidence review and replay.
The owner applied 721 French and 817 English changes. All 2,018 former
paths kept their owners. Two copies reproduced the targets after reversal.
Prepared checks preserved 725 whole exports, 141 exclusions and 865 dated
histories per language. The project record was already undated on a
separate unmodified installation. Browser checks sampled both viewport
sizes. These are correctness checks, with no load or production trial.

The 130-case study tested consistency separately from spelling. For French,
34 original outputs matched the proposed strings, 66 used alternatives,
11 lacked enough evidence by design and 19 needed better inputs. English
required two more short names. Separate trials supplied documented compact
names or valid synthetic municipal identifiers and tested eight missing
qualifiers. Preserve this distinction in future comparisons. Conditional
support for an input does not establish that a future author will supply it.
Review arrivals separately from the fixed baseline.
