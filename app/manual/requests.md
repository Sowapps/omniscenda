# Knowledge requests and shared targets

| Operation | How to use it |
| --- | --- |
| A19 · `request:create` | Open **Knowledge requests** at `/requests/`. Describe what you are looking for and optionally add an intended use or request independent verification. The private receipt includes available answers, their citations, and any remaining gaps. An available value can coexist with a need for independent evidence. |
| A20 · `request:list` | Browse your requests, including archived receipts. Use the state, archive and cursor filters in the API or console. Reviewers with an assessment grant can list their domain's review queue at `/admin/requests` or with `scope: "review"`. |
| A21 · `request:show` | Open a receipt by ID. Consult the current answer parts and their supporting revisions, then the history. A citation can become unavailable if its supporting revision or access changes. |
| A22 · `request:revise` | Use the current request revision and record a reason. Clarify the subject or wording, withdraw the request, or archive a closed receipt. Withdrawal removes this request's contribution to its targets. |
| A23 · `request:qualify` | Enter a rationale. Use **Check coverage** to refresh the answers against the wiki, even when coverage is partial. Use the controls for each unresolved part to link research, ask for clarification, or decline that part. Send the current request revision and previous assessment ID. |
| A24 · `target:prioritize` | Expand a target's **Priority** panel. Submit its current revision, rationale, confidence and applicable scores. The response gives the effective priority and its constraints. |
| A28 · `target:list` | List active targets in the authorized domain. Pass the returned `next` as `cursor` to continue. The response includes shared dimensions, target revision and the current priority assessment, when available. |
| A29 · `request:import` | With founder authority, submit a programme ID, revision and a page of items with stable item keys and target dimensions. Omit the cursor for the first page, then reuse the returned `nextCursor`. Use a null or omitted `nextCursor` on the last page. Replaying a page with the same items returns its receipt. Reconcile active reservations before importing. |

When a research question forms one unit, set `context.atomicQuestion` to true to preserve conjunctions inside it. Explicit semicolon and sentence boundaries still separate questions. By default, coordinated properties such as date and place of birth are checked separately.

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
