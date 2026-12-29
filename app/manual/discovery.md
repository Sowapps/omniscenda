# Related knowledge on a draft

## Automatic writing

Before a new title or completion, the agent answers the same four common questions below. Its outline separates research leads worth a section from proposals for a distinct subject and explains uncertain boundaries. The writer checks those leads against its own sources. A fresh reader checks the accepted edition and the identity of any candidate. The private study keeps the outline and evidence. These records never write draft links, publish relations or submit new requests.

## Draft discovery

Review related knowledge while preparing a P03 proposal. The proposal author opens the questionnaire, selects any applicable subject types and can record unexpected findings. The common questions apply to every selected type. A questionnaire version fixes its question IDs and meaning. The draft's contribution type, such as a new article or correction, is separate from the subject types.

| Operation | Private HTTP route | Purpose |
| --- | --- | --- |
| L01 | `GET /v1/proposals/{id}/relations` | Read the questions, current draft revision, saved answers and unanswered questions. Optionally select types with `?types=event,work`. |
| L02 | `POST /v1/proposals/{id}/relations` | Replace the recorded answers using the exact draft revision and the questionnaire version returned by L01. |
| L03 | `POST /v1/proposals/{id}/needs` | Explicitly submit one selected gap as a private A19 knowledge request. The author needs both L03 and A19 grants in the draft's domain. |

L02 and L03 use the API's usual write idempotency key. Only the author can access the draft through these operations. Earlier revisions remain in proposal history.

## Record the review

Send L02 with `revision`, `questionnaireVersion`, `reason`, optional `types` and an `answers` object keyed by question ID. Each answer has a `status`, `scopeChecked` and `reason`. Describe the material and period actually checked. For deferred work, describe the pending scope and why it was deferred. Omit unanswered questions when saving a partial review. For example, a review can include this answer:

```json
{
  "status": "no-evidence",
  "scopeChecked": "The 2032 programme, printed pages 4–8",
  "reason": "The pages do not identify the organizer.",
  "evidence": [{"id": "evidence-programme", "locator": "pp. 4–8"}]
}
```

- `findings` requires one or more items in `findings`.
- `no-evidence` records the limits of the material checked. References to that material are optional.
- `supported-absence` records a proposed absence within the stated scope. Give the reason and cite independently authenticated retained evidence that supports the negative claim.
- `inapplicable` records why the question does not apply.
- `deferred` records why review will happen later.

A finding has a stable `id`, a short `label`, a relation `kind` in lower snake case, an `assertion` and an `identityReason`. Record `period` or `version` where relevant. Supply an `evidence` array of attached P10 IDs and locators, using an empty array when there is no supporting material. An `assertion` of `mention` records a reference. Use `classification` for `is_a`, `instance_of`, `has_subtype` or `has_instance`. Use `relation` for other asserted relationships.

| Identity resolution | Required information |
| --- | --- |
| `known` | Exact stable `target` ID in the common reading projection. A proposed relation or classification needs independently authenticated retained evidence. |
| `ambiguous` | Reason for the uncertainty and optional `candidates` drawn from the common projection. |
| `gap` | `qualification`, `requestText` and an `assessment`. Qualify the gap as `missing-from-projection`, `unknown`, `inaccessible`, `disputed` or `indeterminable`. |

For a gap assessment, explain `impact`, `uncertainty`, `cost` and `granularity`. Choose a `representation` of `within-subject`, `separate-record` or `undecided`. Give the `rationale` for the `followUp` choice of `intake-only`, `reassess` or `investigate`. Add a `trigger` for reassessment. For example, a precise detail offered with support can warrant a record even when actively looking for comparable details would have limited benefit.

L02 maintains draft links for supported relations and classifications with a verified target. Their evidence references are P10 IDs. Other findings and claims of absence stay in the private questionnaire. Publication still requires the separate proposal and review workflow.

Each managed link needs its own assessment. A pre-existing link outside the questionnaire remains readable only when the exact link was present in the reviewed revision and one supported non-link assertion retained all its references as decisive evidence. Current access rules still apply.

## Submit or request missing work

After changing the questionnaire, rerun P07 on the resulting proposal revision before P08. An adopted questionnaire needs an answer to every applicable question before submission. Explicit reasons for deferral or inapplicability count as answers. P08 rechecks the exact evidence and visible target revisions used in the review. Refresh the answers if those dependencies change. P06 invalidates previous answers and links produced by the questionnaire. Drafts that have never adopted a questionnaire can continue through the existing submission flow.

To submit a gap marked `investigate`, send L03 with the current `revision`, the `findingId` and a `reason`. The response contains a `requestId` for private lookup via A21. Repeating the same conversion returns the same request ID, including across saved reviews when the request intent is unchanged. Set a distinct finding ID for a different gap. A19 can resolve the question from existing knowledge, record a gap or ask for clarification. Review, prioritization and launching work are separate operations.

When L01 reports needsRecheck, review the linked revisions and evidence again. A changed dependency can make an otherwise complete questionnaire stale.
