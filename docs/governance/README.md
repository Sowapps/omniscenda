# Engineering and supervision

Before handing over, reconcile the [continuity index](../../notes/README.md), original mandate, decisions, open work, client readiness and outstanding effects. At each delivery check whether these changed. Update affected records in the same branch. Publish a dated checkpoint before a transfer. Never turn a snapshot into authority. On interruption the existing holder remains responsible until a durable transfer or explicit operator recovery.

Use the [application acquisition scenarios](acquisition.md) for all changes affecting research, editorial decisions and delivery.

## Before a change

The operator sets the outcome, approves the plan and reserves changes of direction. The supervisor owns design, sequencing, resources and follow-through. A developer implements a bounded brief. A reviewer challenges the result independently. A recorded delivery, an approval and a merge are different events.

Finish the analysis before asking for a decision. State the problem, users, facts, affected components, intended result, exclusions, evidence and estimate. For a development plan show its contribution against an explicit baseline. Target at least five percentage points on a defined measure. Do not recast a checklist as overall maturity. Separate source completion from hosting and acquisition volume.

## Sizing a plan

A remark or question never starts an intervention. Keep relevant evidence, including the question behind each answer, in the controlled record immediately. Separate approved rules, proposals, open work, completed work and verification. Analyze read-only, record the full scoped plan and wait for its explicit approval before editing or dispatching. Give a duration while proposing work. At execution record start and deadline, report the active assignment count and estimated finish, and keep later estimates separate. Report the execution percentage with its scope and denominator. Distinguish implemented features from reviews, delivery and catalogue coverage.

Map responsibilities to independently testable tasks. Identify existing mechanisms, new components, affected records, revisions, relations, files, required scenarios, review cycles, migrations, delivery and rollback. Schedule independent tasks together within the available capacity. Use comparable timed work and state differences in volume or complexity. Leave the final lot for comparison, lessons and a concrete next proposal.

Run [estimate.py](../../tools/dev/estimate.py) with a private JSON object. Use seconds for every time input.

- `groups` lists successive arrays of unique task names. Each group consumes its task count divided by `slots`, rounded up to whole parallel rounds. `reviews` counts sequential review and recheck pairs. `deliveries` counts complete integration and release steps.
- `history` lists objects with `receipt` relative to the plan file, actual `elapsed` and two lists of distinct assignment names, `parallel` and `review`. Each receipt has an `agents` array with unique `name` and `duration` fields. Choose samples with one comparable parallel round and a subsequent review pair. Use the longest parallel duration, the sum of serial reviews and the remaining elapsed time. The remainder includes supervision, fixes and waits.
- Record data counts in `volumes` and explicit unmeasured time by reason in `allowances`. Counts guide sample selection. For measured additional serial work only, supply optional `batch_costs` keyed by volume with `units` and `seconds` per comparable batch. Each started batch contributes its measured time. Avoid counting work already represented in a parallel group or release. Multiply each component median and maximum by its count, add allowances and round each total up to five minutes. Median and maximum are component estimates, not percentiles of elapsed totals. This small-sample range has no statistical confidence guarantee.

At completion record actual duration by operation, elapsed time against original and revised ranges, changed scope and causes of error. Retain the original observations. Split unlike samples and update the next estimate accordingly. Report individual assignment cost, duration, output size, tokens and observed context events separately from shared account usage. Label unavailable observations.

## During work

1. Confirm the approved scope, branch and concurrent work. Use a short-lived branch from develop, one for each lot, and cut a lot that is too large. Each branch is reviewed, corrected and merged alone, and its merge is delivered to the site of the forge. Keep the mounted development site out of experiments.
2. Check consumers in both directions. Include CLI, HTTP, web, local workers, schemas, tests, installation, upgrades, rollback and adjacent tools. Reuse an existing mechanism if it covers the need.
3. Challenge the design against a normal journey and the highest-impact counterexamples. Review authority, disclosure, stale or partial data, language, retries and resource pressure. Repeat after correction until no new material issue is found. Record what could not be established.
4. Prefer one representative success and selected failure tests. Avoid repeated heavy runs. A network error is not proof of missing permissions. Reuse valid receipts, check mutable state at execution and keep independent work moving. Stop only the affected action when its result or authority is uncertain.
5. For independent sessions, assign one owner per approved task. Check quotas before, during and after sustained use. Close only verified completed sessions. Confirm the process exited and the task lock is free.

## Acceptance before integration

For each change keep a private JSON contract under `local/` alongside its mandate. Before implementation record `evidence` (private reference and exact request with context), `actor`, `outcome`, `restrictions` (authority and justification, including newly proposed limits), `counterexample` and `proof` (the observable test and evidence needed). Separate these from implementation proposals. Reconcile later decisions explicitly. Check this contract against the original evidence at handoff. If the proposed means excludes a required outcome, change the design first.

Run the counterexample against the previous design when possible and against the candidate. Give the independent reviewer the original requirement with sensitive details removed, its constraints and the candidate. Preserve the private acceptance contract unchanged between assignment and review. Use the contract fingerprint printed by `python3 -IB tools/dev/git/acceptance.py CONTRACT` in the assignment brief. Ask for a final line of `ACCEPT` or `REVISE` with reasons above. The first review of a branch reads its whole change: it receives the complete difference and the list of the changed files, and its report names each of them with what was read of it. The next ones answer for the corrections and their effects, and the gate follows them back to that first one. The gate refuses a report without one of them, one that says that a file was not read, and one that changed after its receipt. Use the existing mission launcher. For a product PR run `python3 -IB tools/dev/git/git-check.py acceptance BASE --contract CONTRACT --review ISSUE` before integration. The command checks specification paths, the review mandate and result on the exact tree and the counterexample suite when relevant. A change of the programs, the public files or the settings of the application, or of the measuring command, also needs the [measure of every operation](../specifications/target/performance.md#qualification) on that very code, with the present knowledges and with 2,000: `python3 -IB tools/dev/checks/operations.py`, then the same with `--knowledges 2000`. Each one leaves a private receipt with the number of knowledges when no limit is exceeded. The second number must be the larger one. Without them the gate refuses. Recheck after changes. A refusal or missing proof keeps the PR open. Preserve the private records apart from Git. The local gate does not configure remote branch protection or establish the truth of a claim.

## Specification review

1. Keep the private record current on receipt. Analyze read-only, report the diagnosis and obtain explicit approval of the plan before any intervention, including documentation. Update the target first in the approved scope, including the decision, use case, access rules and observable acceptance conditions. Amend the existing entry for repeated or changed requirements.
2. Before assigning work, compare the pinned target and current chapters to the working tree. Include the sections, exclusions and checks in the brief. The plan preview warns about local specification differences. Keep an intentionally historical review pinned.
3. At implementation, revise the target first. Move verified parts into the current contract in the same commit as the implementation, tests and manual changes. Identify partial delivery, version compatibility and open questions. Compare the rendered result for any interface change.
4. A commit of the application or of its engineering agents changes its chapters, target and current, and moves, adds or rewrites an item of the [list to do](../specifications/target/progress.md) or of the [list done](../specifications/current/progress.md). The message check refuses it otherwise, and the push checks each commit again, a merge for what its resolution itself changed. An item never stands in both lists, and leaves both only when the reason of the message names it. A knowledge and its layout follow the chapters and no item. The only way out is a line `Specs: up to date - REASON` in the message, for a commit that catches up or that is a part of an item still open. `python3 -IB tools/dev/git/git-check.py specifications origin/develop` reviews the entire branch. Never edit unrelated documentation to silence a warning.
5. The independent reviewer traces the delivered change to its requirement, test and decision. Compare the merged tree with the reviewed revision. Recheck the target after conflicting changes. Path checks cannot establish meaning.

`python3 -IB tools/dev/progress.py` tells how far the project and one version are, from both lists. No percentage comes from anywhere else.

Verification-only work can report coverage of a defined review scope. Give development credit only for delivered changes.

## Delivery

Review the [rendered pages](../specifications/current/web.md#visual-verification), including failure states, before asking for acceptance. Record which combinations were measured, inspected visually or omitted. When a version meets its requirements, propose delivery and closure. Give a concrete reason for any proposed delay and submit it for operator approval.

Review explicit staged paths, access boundaries, authorship, rights and sensitive data. Run applicable checks from [developer tools](../../tools/dev/README.md). Keep generated identities and client transcripts out of Git. Use the operator-approved Git identity. Open a focused pull request to develop. Record evidence, risks and reviewer disposition. Merge and promote to main only under explicit authority. Close linked tasks when their actual acceptance conditions are met.

A migration must account for each required capability in the destination or name its replacement or approved exclusion. Verify a fresh checkout without workstation state. Keep a rollback path until the destination can perform the same work. Do not turn optional experiments into installation prerequisites.

## Version numbers

The operator chose the convention of SoHub on 28 December 2026: `vMAJOR.MINOR.PATCH-rN`.

- An incompatibility raises the major number, a feature the minor one, a correction the patch one.
- Each candidate delivery, such as one to the site of the forge, raises `rN` and nothing else. The number before it stays the same until a stable version ends it.
- The stable version drops the suffix. Only the operator decides it, and what goes to production.
- One version is common to all the components. It stands in `app/config/version.json`, and `python3 -IB tools/dev/versions.py next KIND` writes the next one. `python3 -IB tools/dev/versions.py` tells when each component last changed, and in which version, from the sources alone.
- Knowledges travel without the code and never change a version. A number already used is never given again.

The [register of the versions](../project/versions.md) holds the state of each one.

## Baselines and transfer

Before using a migrated contract, identify its revision, source register, authority and acceptance evidence. Compare all expected paths and digests, including design studies and original current and target chapters. Classify each absent or changed item, the replacement, any narrowing and the affected behavior. Preserve source evidence separately from disclosure decisions. Record an unresolved dependency immediately and continue unaffected work.

The [reconciliation](../specifications/reconciliation.md) connects active chapters and originals. The [staged integrity check](../../tools/dev/spec-integrity.md) protects the recovered texts. Run `python3 -IB tools/dev/docs.py check` to check active links, chapter and register coverage. Retain each identifier in its original namespace. Store the source language, date and precision, initiator, contributors, alternatives, objections, reviewer and revision, authority, result, limitations and successor. Preserve sensitive provenance in the controlled record. Keep attribution out of Git metadata where required. Independent review must still evaluate the meaning of every change and test observable behavior.
