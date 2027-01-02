# Optional proposal fields

P03 can propose structured facts, sections, localized text, a category, a date and a description of the subject's granularity. P06 can replace these fields on an editable proposal. Existing proposals can continue to use statements and assertions alone.

Each structured fact describes the same subject at the scope of its proposal. The granularity describes that scope in the original language, for example “One sensor on the prototype” or “First edition of the manual.” It carries no hierarchy or automatic expansion to broader subjects.

## Proposal example

Register and qualify the evidence first. The IDs below stand for private evidence records in the proposal's scope.

```json
{
  "type": "new",
  "statement": "The prototype catalogue identifies the sensor housing.",
  "title": "Prototype sensor housing",
  "locale": "en",
  "sources": ["catalogue-passage"],
  "category": "Component",
  "date": "2024-02-29",
  "granularity": "Housing of the first prototype sensor",
  "facts": [
    {
      "id": "length",
      "label": "Housing length in millimetres",
      "value": "12.7500",
      "status": "documented",
      "evidence": ["catalogue-passage"]
    },
    {
      "id": "maker",
      "label": "Manufacturer",
      "value": null,
      "status": "unknown",
      "reason": "The catalogue leaves the manufacturer unrecorded.",
      "evidence": ["catalogue-passage"]
    }
  ],
  "sections": [
    {
      "id": "catalogue",
      "heading": "Catalogue entry",
      "text": "The entry describes the housing of the first prototype.",
      "evidence": ["catalogue-passage"]
    }
  ],
  "variants": [
    {"field": "title", "lang": "fr", "text": "Boîtier du capteur du prototype"},
    {"field": "type", "lang": "fr", "text": "Composant"},
    {"field": "section.catalogue.heading", "lang": "fr", "text": "Notice du catalogue"}
  ]
}
```

| Proposal status | Value and reason | PHP status |
| --- | --- | --- |
| `documented` | A supported scalar value. A reason is optional. | `documented` |
| `unknown` | A null value and a reason describing the documented gap and its scope. | `unknown` |
| `uncertain` | A qualified scalar value and a reason documenting the uncertainty. | `estimated` |
| `contested` | A qualified scalar value and a reason documenting the dispute. | `disputed` |

Values can be booleans, signed 64-bit integers or strings. Use decimal strings for exact representations such as `"12.7500"`. Decimal tokens decoded by the proposal transport become strings in storage. The optional article date uses ISO `YYYY-MM-DD` with calendar validation. PHP receives the article date and granularity as sourced facts. The article category feeds the PHP article type.

## Revisions and language

Use the [translation review](translation.md) for wording and evidence.

The original is the value in the proposal's `locale`, either `en` or `fr`. Supply each translation as its own variant. A field and locale identify one variant, with case-insensitive locale matching. Supported fields are `title`, `lead`, `type`, `granularity`, `section.<id>.heading`, `section.<id>.text` and the nonempty text members `label`, `reason` and `value` of `fact.<id>`. Numeric, boolean and date literals retain their original value. A variant can cite additional evidence. The proposal's original field evidence also applies.

On P06, omitted optional fields carry forward. Empty arrays replace the corresponding facts, sections or variants with empty lists. Null clears `category`, `date` or `granularity`. An explicit sections list supplies the article body. Omit it on a new rich draft to use ordinary assertion sections. A replacement can keep a previously explicit empty sections list. Use the usual replacement statement and sources on P06. Previously generated assertions are server-managed. Include fresh variant entries when changing an original value, its field evidence or its locale. A revised proposal requires fresh review even when the variant text carries forward.

The PHP reader resolves a reviewed variant for the same article revision. Its existing resolver tries the requested tag, less specific forms of that tag and English, then uses the original when no candidate is available. That means a Canadian French request can show a Canadian French title, a French heading and an English passage on the same page. The title and lead report the selected language and fallback explicitly. Sections expose the selected languages for their heading and text. The reviewed catalogue carries the original language and values for all fields.

## Review and release

The generated assertions bind each structured fact, section and translated value to its content and evidence. The primary proposal title and lead, category, date and granularity also receive review assertions when optional fields are present. Review the formatted assertion with its actual original text, status, reason and evidence. The independent finding supports the qualified assertion as written. For a contested fact this can mean evidence of the disagreement itself. Each generated assertion requires inspected source evidence, including evidence for a documented gap. The common lineage, custody and independent decision checks apply.

The release projection reevaluates present citation, display and applicable retention rights. Translations also depend on current translation permission and the reviewed revisions of linked evidence, including upstream records. A changed revision or expired translation grant can produce a fallback to the original. If the base article's display gate fails, the article is withheld. Redistribution remains subject to the PHP citation and export gate. The structured payload contains citation IDs issued by the server.

The reader selects translations on the permitted revision after citation checks. Title, lead, sections and structured fields can fall back independently. Composition and relations use their own reviewed projections.
