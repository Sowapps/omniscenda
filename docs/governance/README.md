# Engineering and supervision

## Before a change

The operator sets the outcome, approves the plan and reserves changes of direction. The supervisor owns design, sequencing, resources and follow-through. A developer implements a bounded brief. A reviewer challenges the result independently. A recorded delivery, an approval and a merge are different events.

Finish the analysis before asking for a decision. State the problem, users, facts, affected components, intended result, exclusions, evidence and estimate. For a development plan show its contribution against an explicit baseline. Target at least five percentage points on a defined measure. Do not recast a checklist as overall maturity. Separate source completion from hosting and acquisition volume.

## During work

1. Confirm the approved scope, branch and concurrent work. Use a short-lived branch from develop. Keep the mounted development site out of experiments.
2. Check consumers in both directions. Include CLI, HTTP, web, local workers, schemas, tests, installation, upgrades, rollback and adjacent tools. Reuse an existing mechanism if it covers the need.
3. Challenge the design against a normal journey and the highest-impact counterexamples. Review authority, disclosure, stale or partial data, language, retries and resource pressure. Repeat after correction until no new material issue is found. Record what could not be established.
4. Prefer one representative success and selected failure tests. Avoid repeated heavy runs. A network error is not proof of missing permissions. Reuse valid receipts, check mutable state at execution and keep independent work moving. Stop only the affected action when its result or authority is uncertain.
5. For independent sessions, assign one owner per approved task. Check quotas before, during and after sustained use. Close only verified completed sessions. Confirm the process exited and the task lock is free.

## Specification review

1. Keep the private record current on receipt. Analyze read-only, report the diagnosis and obtain explicit approval of the plan before any intervention, including documentation. Update the target first in the approved scope, including the decision, use case, access rules and observable acceptance conditions. Amend the existing entry for repeated or changed requirements.
2. Before assigning work, compare the pinned target and current chapters to the working tree. Include the sections, exclusions and checks in the brief. The plan preview warns about local specification differences. Keep an intentionally historical review pinned.
3. At implementation, revise the target first. Move verified parts into the current contract in the same commit as the implementation, tests and manual changes. Identify partial delivery, version compatibility and open questions. Compare the rendered result for any interface change.
4. Review the entire branch with `python3 -IB tools/dev/git/git-check.py specifications origin/develop` before opening the feature PR. Exit 2 flags non-merge commits missing specification paths. The staged check blocks application or engineering agent changes missing either chapter. Never edit unrelated documentation to silence a warning.
5. The independent reviewer traces the delivered change to its requirement, test and decision. Compare the merged tree with the reviewed revision. Recheck the target after conflicting changes. Path checks cannot establish meaning.

Verification-only work can report coverage of a defined review scope. Give development credit only for delivered changes.

## Delivery

Review explicit staged paths, access boundaries, authorship, rights and sensitive data. Run applicable checks from [developer tools](../../tools/dev/README.md). Keep generated identities and client transcripts out of Git. Use the operator-approved Git identity. Open a focused pull request to develop. Record evidence, risks and reviewer disposition. Merge and promote to main only under explicit authority. Close linked tasks when their actual acceptance conditions are met.

A migration must account for each required capability in the destination or name its replacement or approved exclusion. Verify a fresh checkout without workstation state. Keep a rollback path until the destination can perform the same work. Do not turn optional experiments into installation prerequisites.

## Baselines and transfer

Before using a migrated contract, identify its revision, source register, authority and acceptance evidence. Compare all expected paths and digests, including design studies and original current and target chapters. Classify each absent or changed item, the replacement, any narrowing and the affected behavior. Preserve source evidence separately from disclosure decisions. Record an unresolved dependency immediately and continue unaffected work.

The [reconciliation](../specifications/reconciliation.md) connects active chapters and originals. The [staged integrity check](../../tools/dev/spec-integrity.md) protects the recovered texts. Run `python3 -IB tools/dev/docs.py check` to check active links, chapter and register coverage. Retain each identifier in its original namespace. Store the source language, date and precision, initiator, contributors, alternatives, objections, reviewer and revision, authority, result, limitations and successor. Preserve sensitive provenance in the controlled record. Keep attribution out of Git metadata where required. Independent review must still evaluate the meaning of every change and test observable behavior.
