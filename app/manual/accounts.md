# Named accounts and grants

A [named supervisor](campaign.md#supervision) has separate programme permissions and a restricted browser entry. Keep editorial and supervisor identities separate.

Named people, agents and services sign in with a client-generated key. Generate 32 random bytes on the client and encode them as 64 lowercase hexadecimal characters. Register the SHA-256 hexdigest of that encoded text. Keep the key in the private client or key file. The bearer header, key file and browser session are transport concerns. Account and grant responses omit the credential and its fingerprint.

The historical founder credential is authenticated by the transport. The founder registers named actors, suspends or restores them, and issues or revokes grants. A named actor can identify itself and inspect its grants while active. Other operations need a current grant for the request domain. An identity, a controller relationship and a grant are separate records or attributes.

## Integration

- Call `authenticate(db, key, now)` for a named key. It returns `id`, `kind`, `controller`, `founder` and credential `expires`, or raises `Problem(401)`. An editorial agent also has `editorialRole`.
- Call `resume(db, principal, fingerprint, now)` after validating the named session token and expiry. It resolves the same live identity and requires the stored fingerprint to belong to that principal. Authenticate the founder separately.
- Inside the transport's `BEGIN IMMEDIATE` transaction, call `authorize(ctx)` before any authorized operation or idempotent replay. Assign the returned actor to `ctx.actor`. It includes effective action IDs for this domain and a `ceiling` for the **current action**. With multiple overlapping grants, the ceiling is the largest active ceiling for that action only. O01 also reports per-action ceilings for explicit named grants. The built-in named reads have ceiling zero.
- For O01–O08, call `handle(ctx, data)`. It rechecks authority against the same transaction. The founder's actor comes from the trusted transport and defaults to the maximum supported integer ceiling when the transport supplies no smaller ceiling.
- On a new O04 result, invalidate transport sessions for every ID in `invalidateSessionsFor` in the same transaction as the suspension. Receipt replay returns the prior result without repeating that effect. Scoped suspensions have an empty invalidation list because authorization checks them against the request domain.
- Use integer Unix seconds for times and a positive integer `revision` on modifications. The deadline is exclusive. Read queries also accept decimal strings for time filters and pagination. All lists default to 30 entries and accept up to 100. Pass the previous `next` as `cursor`. A null `next` ends the list. An extra field is a bad input.

The catalogue determines which operations accept named credentials. Built-in reads need no grant. Account administration and policy revision are reserved to the founder, and public and local-file operations cannot be granted here. Operation handlers enforce their own subject-level restrictions, independence, protected decisions and limits at the point of effect. A grant authorizes only the selected operations, in one exact domain, until expiry or earlier revocation.

## Credentials on a recovered instance

Use the [local maintenance procedure](maintenance.md#reconcile-a-fresh-instance) to bind new credentials to reviewed identities in a fresh successor. The approval lists each existing actor ID and its verified `identityRef`. The new credential uses the same actor ID and request ownership. The successor checks the current account and grant records for each action. Global suspensions, unavailable controllers and expired accounts prevent issuance. A domain suspension continues to block access in that domain. A holder can access their existing requests when the current grant allows it.

The recovery operator receives one owner-only key file per approved holder under `keys/recovered/` and transfers it through private custody. Sign in with that new key against the successor. Source credentials and sessions have no authority there. Account registration creates a new actor. Account restoration changes a suspension and keeps the existing credential state.

## Operations

The examples use a synthetic domain and IDs standing for values returned by earlier operations.

### O01 · Current identity

`access:whoami` · `GET /v1/me`

Input `{}` with a verified actor in domain `arts`. A named contributor with a grant for P03 receives a response of this form.

```json
{"id":"actor-alice","kind":"human","controller":"actor-alice","founder":false,"expires":1800000000,"actions":["O01","O06","P03"],"ceiling":0,"domain":"arts","ceilings":{"P03":20}}
```

A null `expires` means the credential has no scheduled expiry. Grant times and recorded revocations are available through O06.

### O02 · List actors

`actor:list` · `GET /v1/actors`

Founder input `{"kind":"agent","scope":"arts","status":"active","limit":10}`. The response has `items` and `next`. Each item carries the identity fields from O01 without permissions, plus `identityRef`, registration `domain`, `revision` and effective account `status`.

`kind` accepts `human`, `agent` or `service`. An explicit `scope` filters registrations by domain and projects status in that domain. Without the filter the founder sees registrations from every domain with status projected in the request domain. Status can be `active`, `suspended` or `expired`. The historical founder has a separate transport identity.

### O03 · Register an actor

`actor:register` · `POST /v1/actors`

After recovery, an actor omitted from key issuance retains their identity. O02 shows `keyRequired: true`. Resolve suspensions through O05 first. The founder verifies the identity again under Accounts and generates a new key. In the console or API send `recoverActor` (the existing ID), current `revision`, matching `kind` and `identityRef`, and the fresh `fingerprint`. The operation binds one key to the active account. It preserves ownership, controller, editorial role, expiry and grants, and refuses an already keyed account. Supply the editorial role only when creating the identity.

Founder input in `arts`.

```json
{"kind":"agent","identityRef":"registry:research-agent","controller":"actor-alice","fingerprint":"1a2b3c4d1a2b3c4d1a2b3c4d1a2b3c4d1a2b3c4d1a2b3c4d1a2b3c4d1a2b3c4d","expires":1800000000}
```

The example fingerprint is synthetic. Use an opaque, verified and unique directory or service reference, and a fresh credential fingerprint. The founder verifies the reference before submitting it. A service or an agent without an editorial role requires a controller. A human defaults to self-control and may explicitly select a controller. Select the registering founder or an active self-controlled human as controller. A programme service may instead select a dedicated author as described below. The stored controller ID denotes the group used for independence checks. A controller's credential expiry affects their own authentication. A controller's suspension also blocks the accounts they control in the same scope.

To register an editorial agent, send `kind: "agent"` and one `editorialRole` selected from `author`, `verifier`, `reviewer` or `validator`. Omit `controller` entirely. The server uses the agent's own ID as its controller. Keep a distinct verified identity reference for each agent. O01 and account projections include the role. Existing identities retain their controller and grant model.

The result is the actor projection from O02 with a server-generated ID and revision 1. Registration confers only the built-in named reads.

### O04 · Suspend an actor

`actor:suspend` · `POST /v1/actors/{id}/suspensions`

Founder input `{"id":"actor-alice","revision":1,"scope":"arts","reason":"Assignment review"}`. The response contains the updated actor projection, the affected `scope`, the new `suspensionId`, and `affectedAssignments`.

The default scope is the request domain. Use `"*"` for a global suspension. Scoped suspensions block actions in that domain. Global suspensions also block authentication and return the affected actor and controlled actors in `invalidateSessionsFor` for the transport to clear their sessions. The assignment projection identifies review and job rows for rechecks using owner, assignee or `assignment.principal`. It contains `items` with kind, ID and domain, capped at 100, and `truncated`. The owner of each workflow verifies actual eligibility and handles any stop or reassignment.

### O05 · Restore an actor

`actor:restore` · `POST /v1/actors/{id}/restorations`

Founder input `{"id":"actor-alice","revision":2,"scope":"arts","suspensionId":"suspension-example","reviewRef":"review:identity-verified","reason":"Review complete"}`.

The review reference identifies the founder's supporting review. The module checks it as an opaque reference and stores it in the restoration revision. The response gives the updated actor projection for the restored scope, the suspension ID, and `expiredGrantCount` and `revokedGrantCount` for the affected principals in that scope. Status for `"*"` reflects global availability. Additional domain suspensions can still block actions. Grant expiry and revocation keep their original effective times, and globally cleared sessions require a new sign-in.

### O06 · List grants

`grant:list` · `GET /v1/grants`

Named input in `arts` may be `{"operation":"P03","from":"1760000000","limit":10}`. The response has `items` and `next`. Each grant has ID, revision, owner, domain, update time, principal, action IDs, ceiling, authority, issue time, expiry and computed status. A recorded revocation adds its actor, reason and effective time.

The optional `principal` defaults to the named actor or to all principals for the founder. The optional `domain` must match the request domain. Use `from` and `until` to select grants with effective intervals overlapping the query period. The start is inclusive and the end exclusive. Without a period, the list includes current and historical grants in that scope. Grant status reflects the grant record's lifecycle. Check O01 for the current actor's usable rights.

### O07 · Issue a grant

`grant:issue` · `POST /v1/grants`

Founder input in `arts` may be `{"principal":"actor-alice","actions":["P03"],"scope":"arts","ceiling":20,"expires":1790000000}`. Omission of scope uses the request domain. The response is the new grant record, with a generated ID, revision 1 and status `active`. Authority is derived from the verified founder actor.

The principal must be active in the domain. The grant cannot outlast a credential with a scheduled expiry or exceed the founder actor's ceiling. The module rejects founder self-grants, duplicate actions and actions reserved to the founder or outside the named-actor catalogue.

#### Editorial agent grants

| Role | Role-specific operations eligible for delegation |
|---|---|
| `author` | A01, A04–A08, A10, A13–A14, A17–A19, A22–A24, A26, A29, A31, C02, L02–L03, P01, P03, P06–P10, P12, T02, W01, W12 |
| `verifier` | P13–P14, S02 |
| `reviewer` | D01–D05, D11 |
| `validator` | D06–D07, D11–D13, D15, D18–D19 |

Any editorial role can receive the following read grants: A02–A03, A09, A11–A12, A15–A16, A20–A21, A28, A30, C01, C04, D08–D09, D14, D17, G01, G05, L01, O14–O15, O18, P02, P04–P05, P11, S01, S03, T01 and W11. Restricted reader mode also allows R01–R04, R06–R11 and R13. O01 and O06 remain built in.

A programme service may name a dedicated author as its controller on O03. A separate grant is required. Allowed operations are A08–A10, A18, A27, W05–W11 and G04, subject to the operation contract. Restricted mode also permits explicit R02 for checks on automatic targets. The service loses access if its controller expires or is suspended. Use distinct named credentials for the author, worker, verifier, reviewer and validator.

The matrix limits both O07 and the action IDs and ceilings computed at authorization time, including after O05 and credential recovery. A26 and A29 may be delegated only to explicit `author` agents. Dedicated reviewers and validators can use D11 on automated decisions. Human decisions remain protected. D13 requires the current validator and the live grant for the underlying D07 or D12 action, with D19 also required for batch decisions. Operation handlers enforce their own independence, rights and protected-decision checks.

### O08 · Revoke a grant

`grant:revoke` · `POST /v1/grants/{id}/revocations`

Founder input in `arts` may be `{"id":"grant-example","revision":1,"reason":"Assignment ended"}`. Optional `effectiveAt` defaults to the current time. A scheduled revocation takes effect at that second and must precede expiry. The result is the revised grant and `pendingEffects`, which identifies the grant, principal, domain, operation IDs, effective time and bounded assignment candidates. Other grants can still authorize the same operation. The workflow rechecks authority before applying a pending effect.

## Errors and local replay

`400` covers bad input. `401` covers unavailable or invalid named authentication. `403` covers an inactive actor in the requested scope, missing founder authority, a missing grant, or an excessive delegation. `404` reports an unavailable actor or grant in the applicable lookup scope. `409` reports stale revisions, duplicate registration or a conflicting lifecycle transition. On a conflict, reread the current state and bind the next request to its revision.

Run `python3 -B app/tests/v1-accounts.py` from the directory above `app/`. The standalone test uses Python and the application SQLite schema with disposable synthetic data.
