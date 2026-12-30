# Versions

The [rule](../../docs/governance/README.md#version-numbers) says how a number is chosen. The newest one comes first.

| Version | State | Date | What it brings |
| --- | --- | --- | --- |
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
