# Knowledge requests and shared targets

Ask a question in plain words at `/requests/`. The page shows a short answer written from the published knowledges, with links to them. When something is missing, a founder or a supervisor who can launch acquisitions gets it written first, three knowledges at most without a choice. For anyone else the list waits for them. The page updates by itself and names what is still missing. See [how a question is followed](../../docs/specifications/current/questions.md).

The rest of this guide covers the structured matching of a subject and a property, and the shared targets.

For a new subject with an unusual technical field, use an explicit form such as `Spectroscope : Pouvoir de résolution du mode haute résolution de NIRSpec`. A provisional target lets a reviewer associate a matching draft with the request. For a provisional target created before question binding, refresh coverage before linking. Recheck coverage after publication to see the cited answer.

| Operation | How to use it |
| --- | --- |
| A19 · `request:create` | Open **Knowledge requests** at `/requests/`. Describe what you are looking for and optionally add an intended use or request independent verification. The private receipt includes available answers, their citations, and any remaining gaps. An available value can coexist with a need for independent evidence. |
| A20 · `request:list` | Browse your requests, including archived receipts. Use the state, archive and cursor filters in the API or console. Reviewers with an assessment grant can list their domain's review queue at `/admin/requests` or with `scope: "review"`. |
| A21 · `request:show` | Open a receipt by ID. Consult the current answer parts and their supporting revisions, then the history. Structured wiki answers display readable subject information alongside their citations. |
| A22 · `request:revise` | Use the current request revision and record a reason. Clarify the subject or wording, withdraw the request, or archive a closed receipt. Withdrawal removes this request's contribution to its targets. |
| A23 · `request:qualify` | Enter a rationale. Use **Check coverage** to refresh the answers against the wiki, even when coverage is partial. Use the controls for each unresolved part to link research, ask for clarification, or decline that part. Send the current request revision and previous assessment ID. |
| A24 · `target:prioritize` | Expand a target's **Priority** panel. Submit its current revision, rationale, confidence and applicable scores. The response gives the effective priority and its constraints. |
| A28 · `target:list` | List active targets in the authorized domain. Pass the returned `next` as `cursor` to continue. The response includes shared dimensions, target revision and the current priority assessment, when available. |
| A29 · `request:import` | As founder or an author agent with A29, submit a programme ID, revision and a page of items with stable item keys and target dimensions. Omit the cursor for the first page, then reuse the returned `nextCursor`. Use a null or omitted `nextCursor` on the last page. Replaying a page with the same items returns its receipt. Each delegated principal has a separate cursor. Reconcile active reservations before importing a new page. A committed page remains replayable under a later reservation. |

When a research question forms one unit, set `context.atomicQuestion` to true to preserve conjunctions inside it. Explicit semicolon and sentence boundaries still separate questions. By default, coordinated properties such as date and place of birth are checked separately.

The resolver recognizes inventory numbers in French and English. For example, enter “Vase bleu : numéro d’inventaire” or “Blue vase: inventory number”. An unresolved object can have a provisional target. Recheck existing requests to pick up the new property. An entry number or section heading alone cannot answer this question. Use a documented identifier with a visible citation. Keep leading zeroes in a text value. Conflicting French and English facts, estimates, disputes and missing citations leave a gap.

On a restricted installation, reading coverage from the shared catalogue requires active R02 authority in the general domain even for requests managed elsewhere. Assessments and trace inspection also require their own grants in the request domain.

The resolver recognizes length, elevation and maximum depth in French and
English. For example, ask « Quelle est la longueur totale du fleuve Orme ? »
or “What is the maximum depth of Lac d’Azur at full capacity?” The second
question requires a fact whose label includes the same condition. The
condition stays in the private gap query and a digest distinguishes its
shared target from the unqualified target.

A measurement answer requires a documented fact about the subject, a single
number, a supported unit and usable citations. Supply the unit in the value
or in the label, for example `730 m` or `Elevation (m)`. Supported units
are metres, kilometres, feet and miles. Put the condition in the fact label.
Measurements with a free-text reason, estimates, disputes, conflicts, prose
mentions and indirect evidence can leave a gap. The source article retains
its facts and citations for review. Use A23 **Check coverage** to reassess an
older receipt under these rules while keeping earlier assessments in history.

The personal list shows the recorded request state. For requests recorded as
answered or partially answered, open the receipt to verify current availability.
The receipt and review queue show which answer parts are still available and
whether any reference has become unavailable. A change to a supporting revision
or to reading access can affect one part while other parts remain available.
The recorded state comes from the assessment history. The history shows the
information the service returns under current reading permissions.

Use the console with your scoped key file and a JSON request on standard input.
Choose a new request ID for each new write and reuse that ID if you retry the
same write. After a revision conflict, reopen the current receipt before
submitting another assessment.

Automatic targets use a stable catalogue identity and a recognized property
such as `birth_date`. Sharing requires compatible identity, predicate,
qualifiers, language, period, intended use and access domain. The shared target
does not carry the wording, request ID, answers or requester. A
`provisional:` identity belongs to one part of a private revision. A reviewer
must identify that subject and link the gap to a stable identity before
research can start. Ambiguous identities and unrecognized properties can be
qualified explicitly. Use shareable terminology when entering a target.
Submitting a request or ranking a target grants no authority to run research.

A receipt hides an answer if the exact content or its references are no
longer visible. Withdrawing a linked subject can hide a section even if
the parent revision is unchanged. Reopening the receipt after restoration
shows the answer again when it matches the authorized projection. An
unrelated field with the same label cannot replace a section or relation.

## Resolving namesakes

Choose a subject under the question it answers. Other questions retain their own candidates. When only the selection changes, a reviewed rejection on another unchanged question remains effective even if the numbering of its parts changes or a namesake disappears from the catalogue. For older receipts without question positions, check the review after clarification or rechecking the wiki. Only a unique original target with matching dimensions and query can carry the decision across revisions. Editing the wording clears positional choices in the form. A22 accepts a map in context.subjectChoices from one-based question numbers as strings to available subject IDs. The older context.subjectId still selects a subject globally. Refresh the receipt after a conflict. The list shows local time and the detail explains recognized coverage gaps in the selected language.

For A23 use review to amend parts or resolve to recheck coverage. An omitted action retains the earlier whole-assessment behavior. An unknown action is rejected. For A24 use only the dimension names of the active policy.

## Trace an intake through editorial decisions

A23 can bind a current unresolved part with a research target to an existing
proposal. The founder or an actor with A23 and D09 in the request domain can
record the link. Get the request revision, latest assessment ID, part ID and
target ID from A20 with `scope: "review"` or A21 with `scope: "review"`. Get
the current proposal revision through the authorized editorial workflow.
Use the same domain for both records.

Send this JSON to `php bin/console request:qualify --key-file FILE --input LINK.json`
or to `POST /v1/knowledge-requests/need-example/assessments`. Use the same ID in
the HTTP path and body if both are supplied. Choose one durable idempotency ID
for each intended write.

```json
{
  "id": "need-example",
  "domain": "general",
  "revision": 1,
  "previousAssessmentId": "coverage-example",
  "action": "link",
  "assessment": {"reason": "The proposed correction addresses this research target."},
  "link": {
    "partId": "need-1-fact",
    "targetId": "target-example",
    "proposalId": "proposal-example",
    "proposalRevision": 3
  },
  "requestId": "trace-example-1"
}
```

For a known subject, a correction, relation or withdrawal uses the article
revision in its structured target, falling back to its base when the target
is absent. A merge can link to either participating article. A new or source
proposal needs an existing publication binding to that article. A split can
link to its bound child article. An objection has no article match. A
provisional target can link to a new proposal with no base or target. The
rationale records the examiner's judgment about the question and its scope.
Links never match titles, answer a part, change priorities or grant editorial
authority. The same work can be linked explicitly from several private receipts.

Read the trace with `GET /v1/knowledge-requests/need-example?scope=review&domain=general`
or `php bin/console request:show --key-file FILE --input QUERY.json` with
`{"id":"need-example","scope":"review","domain":"general"}`. The current
grants must include A21 for this read and A23 and D09 for the review scope.
Plain A21 remains a personal receipt. A20 and shared targets do not include
the trace.

The review receipt and link response include `intakeOrigins`. Each entry
identifies the recorded request revision, assessment, part, target and proposal
revision, plus who recorded it and why. Its `appliedDecisions` list follows the
same proposal for the same subject from the linked revision onward, including
an application at the linked revision. Each decision gives the exact reviewed
and applied revisions, outcome, application date and current controlling and
effective flags. `linkedAt` and `appliedAt` are integer Unix timestamps in
seconds. A corresponding wiki effect reports its processing status
when present. An applied decision records an editorial outcome. Its wiki
effect and current reader availability must be checked separately. For new
and source proposals and for splits, an article match requires a publication
binding established by the time of the decision.
Use D09 for the full decision. Check current availability separately and use
A23 `resolve` to refresh coverage. A new corrective proposal needs its own
explicit link. Historical links remain visible in review after request
revision, withdrawal or archive. Older receipts start with an empty trace.

After a lost response, use the same actor, idempotency ID and write to
retrieve the current review receipt. Current grants still apply. The private
request stores the replay fingerprint for a successful link, so this also
works after instance restoration and after the request closes. A changed
write under the same actor and ID conflicts, including a change of operation
or domain. Older links whose transport receipts were lost before a durable
fingerprint was recorded can be inspected with A21 review scope.

Recording the same link with a fresh ID and current preconditions leaves one
entry for that assessment. Changing its rationale conflicts. A later
assessment can record its own link and rationale at the same request revision.
A stale revision or assessment, a closed receipt or a mismatched subject
rejects a new link. To link previously untargeted work, first qualify the
unresolved part with a compatible target.
