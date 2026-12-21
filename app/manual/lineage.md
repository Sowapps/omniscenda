# Evidence lineage and source profiles

The private decision workflow checks the current evidence behind each approved
assertion. It reads the exact reviewed subject revision, the independent
assessment and the evidence records in the selected domain. A source profile is
an edition-specific use decision. Source identity, the authenticity of a
particular passage, its current use permissions and its ability to support an
assertion are distinct fields.

## Check the support for an assertion

A factual finding needs current support attached to its claim. The reviewer
lists the cited passages and every terminal origin they inspected in
`evidenceInspected`. The origin must be authenticated, retained with permission
and bound to the exact edition, digest and locator. The route from the cited
passage to its origins must be complete, available and acyclic. A source marked
unknown or doubtful does not supply factual support. Derivatives and mirrors
with a shared observation or identical origin digest count as one origin
group. The check returns the groups without imposing an independent-source
count. An inspected, usable contradiction blocks a supported finding.

An assertion stored with `kind: "attribution"` asserts that a named source
made a statement. Its independent review verifies the statement against that
source's own authenticated and retained passage. A circular citation or missing
upstream witness can leave that attribution intact, with the lineage issue
preserved in the receipt. The same chain cannot establish the underlying
fact. Claims with no kind use the factual path. The Python check reads the
kind from the stored subject revision. Use the same field on A10 and P03.
The conversion from an acquisition finding to a proposal retains this distinction.

Approval confirms permissions to consult and reference each required passage and
to retain the decisive evidence. With no explicit profile, these uses follow
the currently authenticated P14 evidence rights. With a profile, they need
both the edition's rules and the corresponding current evidence rights. Grant
expiry is checked at each use. An expired, restricted or withdrawn passage
cannot be made usable by editing its source profile. Proposal approvals also
pass the existing proposal eligibility gate. Display, translation and
redistribution use their own permissions in the surrounding application.

## Read and revise an edition profile

Call `v1_lineage.handle(ctx, data)` in the transport-authorized transaction
with operation S01, S02 or S03. The source identifier is the exact `source`
string used by the evidence register. It can contain spaces. The edition
is its exact `edition` value. The datastore keys the pair within the
selected domain. The same source can have different decisions for different
editions.

| Operation | Input | Result |
| --- | --- | --- |
| S01 | `{"id":"Example register","edition":"First edition"}` | `source`, `edition`, and the current `profile`. A null profile means that no explicit revision exists. |
| S02 | Exact identity, expected `revision`, `classification`, `reason`, `grants` and `restrictions` | The saved profile revision and an advisory impact report. |
| S03 | Same identity as S01 | The current formal `profileRevision` (0 if absent), directly affected evidence IDs, dependent evidence, subjects, decisions and unresolved decision IDs. |

S02 uses revision 0 for creation and the exact current revision for each
replacement. The operator supplies a reason and both complete rule lists. The
new revision records a server-issued decision ID, the previous revision and the
authorized actor. A profile can record an `unknown`, `doubtful` or
`identified` source before any passage is available. Registering such an
object supplies no passage authentication.

```json
{
  "id": "Example register",
  "edition": "First edition",
  "revision": 0,
  "classification": "doubtful",
  "reason": "The original publication has yet to be identified.",
  "grants": [
    {"use": "read"},
    {"use": "reference", "scope": {"domain": "general"}},
    {"use": "store", "expires": "2027-03-01T00:00:00Z"}
  ],
  "restrictions": []
}
```

The supported profile uses are `read`, `reference`, `store` and `model`. Omitting
`scope` matches all contexts in the domain. The supported scope keys are
`domain`, `kind`, `subjectId` and `claimId`. Every supplied key must
match the stored decision context. Grants can have inclusive `startsAt`
and exclusive `expires` in UTC. Restrictions take precedence and persist
until revised. Either rule can carry a UTC `reviewAt` reminder. S02 rejects
stale revisions with 409 and malformed rules with 400.

An impact report identifies current evidence and transitive dependents, and
checks the frozen lineage of recorded and applied decisions. This retains
links for reconsideration even if a newer evidence revision removed an edge.
A report includes known human protection and leaves any decision disposition
to adjudication. It contains references and review candidates. The profile
operation records only the profile decision.

## Authorization and verification

Use `source:profile`, `source:revise` and `source:impact` with a personal key
or the corresponding HTTP operations with a bearer key or personal session.
A profile revision needs S02 and an idempotency key. A delegated verifier
may create a profile or amend a verifier decision. A human ruling remains
protected against automated changes. Use a named key for an agent.
The decision layer checks support at preview, recording, application and
publication. The visitor projection checks current permissions again before
serving an article or a previous revision.

Run `python3.12 -B app/tests/v1-lineage.py -v` from an integrated checkout.
Set `V1_LINEAGE_TEST_ROOT` to an authorized directory for the temporary
database, which is deleted when the tests finish. Replay
`python3.12 -B app/tests/v1-workflow.py` with the application dependencies
available and the hook connected.
