# Contributions and evidence

Identify the intended interface first. The optics measurement and receipt pair P01–P02 does not cover the P03–P09 editorial draft lifecycle. Use [drafts](../../../app/manual/drafts.md), [fields](../../../app/manual/fields.md) and [the browser workflow](../../../app/manual/contribute-web.md). Preserve the selected subject, base revision, language, statement, claim bindings and proposed change. Submit with the current revision and a distinct request identity. A receipt acknowledges the operation. Decisions and application have separate records.

Use P10–P14 for evidence registration, inspection, attachment, restriction and restoration. Record exact editions, locators, digests, custody and rights. Link a use to the claim it supports. Follow [lineage](../../../app/manual/lineage.md) and [discovery](../../../app/manual/discovery.md). Record ambiguous and missing targets explicitly. A link candidate does not create an accepted fact. Test invalid references, stale revisions, replay and withdrawn support in drafts, evidence, discovery and intake.

## Historical source · e914c31

Preserved for comparison. Follow the active contracts above.

``````text
<!-- baseline:start -->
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
<!-- baseline:end -->
``````
