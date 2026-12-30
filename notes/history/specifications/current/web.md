# Web views

**Current** · Implemented locally

## Optics web views

| Screen | GET path | Input | Visible result | Operations | Auth |
| --- | --- | --- | --- | --- | --- |
| Search | `/reader/` | Text, default snapshot | Candidates, no results or error | R01 | None |
| Wiki | `/reader/` | ID, snapshot | Current short article and citation links | R02 | None |
| Technical record | `/reader/` | Same record, selected tab | Exact values and structured information | R02 | None |
| Quotation | `/reader/` | Citation and snapshot | Authorized passage or refusal | R03 | None |
| Reading preferences | `/reader/` | Theme and density | Local presentation choices | Browser only | None |

## Private workspace

The **Enquêtes** tab on GET `/` requires the founder's role key for its data. It reads `list` and submits the research operations as authenticated JSON POST requests. Choose a domain and a topic. The receipt appears with the observed processing status, frozen settings, source and claim reports, diagnostic codes, human interventions and links to active reader results. Reassessment leaves the previous decision in force. Only the worker can complete an assigned step. Sign-in, readiness, updates, retry and action receipts use French labels. Source text, recorded reasons and unknown diagnostics keep their original wording. The agenda shows the next eligible occurrence and permits plan changes or explicit dispatch.

GET `/reader/` redirects to the [wiki routes](publication.md) without credentials. A blank query opens the start page. A technical link selects the same subject. A mismatched legacy ID and slug cannot open a different article. The server renders results and pages in the selected language. Local storage can retain the theme. The historical browser catalogue is available only in legacy mode. Restricted mode requires a full reader session.

At `/`, **Acquisitions** shows the founder a separate publication form for the imported catalogue. A reason is mandatory for each article or reference decision. The history includes the actor, time and target.

GET `/` returns the login page without credentials. The role key opens Reader, Acquisitions, Publication and History. The Publication tab prepares an authenticated preview, including rights, prior decisions and source details. A confirmable preview can be released with a reason. The private Reader searches only eligible records. Export rechecks visibility.
