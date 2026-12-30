# Contributions and evidence

**Current** · Implemented locally

## Optics HTTP API

| ID | HTTP | Input summary | Output | Availability | Auth |
| --- | --- | --- | --- | --- | --- |
| P01 | `POST /v1/proposals` | Proposal ID, base, target revision, exact replacement, unit, sources | Synthetic technical receipt only | Opt-in | None |
| P02 | `GET /v1/proposals/{proposal_id}` | Scoped proposal ID | Original disposition, qualification and time | Opt-in | None |

P01 supports only `replace_measurement` and uses the demo identity. P01 and P02 require a prepared receipt directory.

## Private submission

Use POST `/api/submit` with an author bearer key or CLI `submit` with the author key file. The common mutation envelope carries a mission ID, a record and optionally a parent proposal ID. The mission must be open. The receipt identifies a pending proposal. Check the queue through `list`. Only approval can make a new record readable.

The record carries `id`, `title`, `description`, `claim`, `date` (YYYY-MM-DD), `source`, `edition`, `locator`, `quote` and `relation`. Use empty strings for a new ID and an absent relation. A link must resolve to another current record. The service assigns the revision. A resubmission must preserve author, mission and record identity and reference an eligible prior proposal. [Author client and examples](../../../app/bin/acquire.php)
