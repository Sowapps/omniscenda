# Engineering checkpoint · 26 December 2026

Follows [the midday checkpoint of 25 December](RESUME-01.md), kept as a dated snapshot.

## Delivered

- One command has OS take up a published first edition, or a stopped clinical study, and deliver the accepted edition on main. See the [script guide](../../scripts/dev/README.md).
- The thirteen medical subjects are published.
- A series of twenty other first editions gave nineteen new editions. Jupiter reached its token limit and keeps its published edition.
- [Layouts](../../docs/specifications/current/reader.md#short-excerpts-and-laid-out-texts) cut long texts into short paragraphs without changing a word. The command that publishes an edition now adds its layout. That automatic step has passed its tests and has not served a real delivery yet.
- [Numbered rules](../../app/manual/editorial-rules.md), one reader for the meaning, a second one for clinical subjects, and a program as validator. A refusal of the validator goes back to the author with its rule.
- The writer [challenges its own text](../../app/skills/self-review/SKILL.md) and checks its draft during the same turn, with any client.
- A source that does not answer never blocks an acquisition. An expired mandate no longer costs a written text.

The [catalogue](../../knowledges/README.md) is the reference for the published editions.

## Trial of the critical review

Twelve first editions delivered on 26 December 2026, one command each. The first six without the critical review, the last six with it, one of them with Codex.

| Measure | Six before | Six with the review |
| --- | --- | --- |
| Texts returned by a program check | 13 | 0 |
| Corrections asked by a reader | 8 | 7, of which 3 with Codex |
| Accepted at the first reading | 0 | 1 |
| Average duration | 7 min 51 s | 7 min 33 s |
| Average tokens, cached input included | 444,000 | 452,000 |
| Average new tokens | 223,000 | 161,000 |
| Average tokens of the first text | 101,000 | 217,000 |

Different subjects and small numbers. The returns for a wrong figure also stopped because figures are now read passage by passage. The first text costs more, since each draft check reads the context again.

## Paused

Jupiter waits for a larger token allowance from the operator. The scheduled intake stays stopped. 83 first editions remain to be taken up, Jupiter included.

## Environments and unknowns

- Reading the whole catalogue takes less than one second on a quiet host and is stopped after eight.
- The public site still runs v1.1.0, without the thirteen medical subjects. A search for Cardiologie there gives no result. Nothing was deployed.

## Next action

Present the next plan as a card. Start only after an explicit GO on its current version. Use [the recovery guide](../operations.md).
