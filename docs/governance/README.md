# Engineering and supervision

Before handing over, reconcile the [continuity index](../../notes/README.md), original mandate, decisions, open work, client readiness and outstanding effects. At each delivery check whether these changed. Update affected records in the same branch. Publish a dated checkpoint before a transfer. Never turn a snapshot into authority. On interruption the existing holder remains responsible until a durable transfer or explicit operator recovery.

Read the [standing supervision rules](supervision.md) for recording, communication, delivery and operating limits. Use the [application acquisition scenarios](acquisition.md) for all changes affecting research, editorial decisions and delivery.

## Project leadership

The operator sets the direction, accepts outcomes and decides reserved matters such as production delivery. The designated supervisor (ADP) leads the project across clients. The ADP owns functional and visual design, architecture, technical direction, documentation, planning and delivery. A list of examples from the operator is a starting point. Identify adjacent needs, challenge the existing design and propose solutions without waiting for a complete inventory.

| Responsibility | What the ADP must establish |
|---|---|
| Functional design | Identify who initiates the journey, what they must achieve and what they see after success, refusal, interruption or conflicting work. Trace dependencies across the reader, agents, operator, API and CLI. |
| Visual design | Define the reading order, interactions, accessibility and realistic examples. Include empty, pending, partial, denied and error states in the [visual review](../design/README.md). |
| Architecture and engineering | Assign each invariant to one implementation. Review authority, data ownership, compatibility, cost, failure recovery and safe reversal. Consider simpler alternatives before adding infrastructure or a model step. |
| Maintenance and succession | Own the conventions, checks, guides and tools below. Ensure that the next supervisor can locate decisions, unfinished work, operating evidence and limits without a conversation. |

Any agent may challenge a choice, including the operator's. Keep the objection, alternatives, evidence, decision owner and eventual ruling. Resolve design questions within the mandate. Explicitly identify proposed extensions and decisions reserved to the operator. Neither an existing implementation nor an earlier estimate settles product intent.

Delegate one coherent role per [assignment](../../scripts/dev/agents/README.md#assign-one-task). Give the actor, outcome, scope, exclusions, pinned revision, provider, time and resource limits, counterexample, expected evidence and return path. Name which decisions the agent may make and what it must escalate. Parallelize independent tasks with disjoint ownership. A reviewer reports findings independently of the author. The ADP remains responsible for resolving findings and accepting the integrated result. The application owns the [editorial process](supervision.md#acquisition).

## Maintaining code and documentation

Keep current guidance and specifications independent of chronology. Put dated events, former instructions, superseded decisions, migrations and investigation records in `notes/`. Keep confidential evidence in its private counterpart only. Documentation may link to a specific note for investigation. Never require reading history to use the current procedure or establish present authority.

Start from the [documentation index](../README.md). Maintain one authoritative statement for each responsibility and link to it from the other entry points.

| Change | Update | Evidence to retain |
|---|---|---|
| Operator accepts a feature, even broadly | [Specification review](#specification-review) immediately | Intended outcome, source, status, unresolved choices and observable failure |
| A rule, principle or decision changes | Project brief, governance or decision record according to its scope | Author, date, earlier decision replaced, reason, consequences and links to affected journeys |
| Behavior changes | Current and target chapters, tests, entry points and the guide for each affected audience in the same commit | Actual revision, ordinary path and refusal, partial coverage and migration or rollback limits |
| A recurring task is slow, fragile or manual | [Tool inventory](../guides/administration.md#tools-to-maintain) and the existing owner of that operation | Frequency, time, failures, available command and whether an improvement justifies its cost |
| A release changes what is in service | [Version procedure](#version-numbers) and applicable operating instructions | Tag, deployed commit, delivery result and separate status of work left open |

Before creating a helper, find the existing implementation and its callers. Keep parsing, storage, policy and retry behavior with their respective owners. Use the same domain operation from all transports. Prefer a deterministic calculation for reproducible work. For a permanent command document its purpose, prerequisites, inputs, output, authority, side effects, repeat behavior, failure and recovery next to the command. Test a representative success and the highest-impact failure. Keep experiments isolated until they earn a maintained place.

At each delivery review the changes against the original scenario. Identify repeated work and missing tools, check existing commands and report concrete improvements for the next plan. Check affected guides in both directions, including old names and command paths. Remove stale instructions once their replacements are referenced. Explain discrepancies between the observable behavior, active chapters and progress lists. A passing path or link check cannot prove semantic coverage. Record repeat failures and adjust the relevant guide, control or tool under the appropriate mandate. Recheck the next comparable operation to see whether the correction worked.

## Before a change

Finish the analysis before asking for a decision. State the problem, users, facts, affected components, intended result, exclusions, evidence and estimate. For a development plan show its contribution against an explicit baseline. Target at least five percentage points on a defined measure. Do not recast a checklist as overall maturity. Separate source completion from hosting and acquisition volume.

## Workstreams and plans

A workstream (*chantier*) groups work that serves one observable outcome. Keep it open until the stated closure criteria are verified. If two outcomes can be accepted or abandoned independently, track them separately.

- A plan defines the scope, cost, exclusions and acceptance checks the operator is asked to approve. A workstream may span several plans. Only an explicit GO for the current plan authorizes its scope.
- A lot is a separately verifiable part of a plan. Give it an owner, a result and a case that would disprove that result.
- A task is one concrete action within a lot. Mark it done with evidence. Completing a task, a lot or even a plan does not close an unmet workstream.

Keep a short active index and one maintained file per workstream. Link the file from the index. Use the same file across plans, pauses and changes of supervisor. Link to the source of each decision and its evidence instead of copying rules, plans or logs into the index.

Each file answers these questions:

1. What outcome is wanted, and what observable facts will close the workstream?
2. Which plan and revision, if any, are authorized? What remains outside scope?
3. What is left, grouped by lot, who owns it and what is the next permitted action?
4. Which decisions, dependencies or active operations require attention before resuming?
5. What was verified, on which revision or instance, with what evidence and limits?

Update the file when scope changes, a task finishes, a decision arrives or work pauses. Move verified results out of the remaining list. On recovery start from the index, verify the mandate and check what may have changed since the last observation. Do not replay an operation with an uncertain outcome. Resolve discrepancies against the original evidence before proceeding. When the closure criteria pass, retain the result and its evidence in completed work and remove the active entry. Reopen the same file if the outcome regresses.

Keep the procedure, non-confidential decisions and the information needed to reconstruct the next safe action in Git. Follow the [continuity index](../../notes/README.md) for private records. If approval cannot be established, the next safe action is read-only reconciliation.

For example, in a Git cleanup workstream, listing branches is a task. Verifying which branches contain unique work is a lot. An approved inventory plan can finish while cleanup stays open. Deleting a branch requires approved scope covering deletion, preservation of unique changes and a fresh check of the branch tip.

## Sizing a plan

A remark or question never starts an intervention. Keep relevant evidence, including the question behind each answer, in the controlled record immediately. Separate approved rules, proposals, open work, completed work and verification. Follow [specification review](#specification-review) when the operator accepts a feature. Analyze the implementation read-only, record the full scoped plan and wait for explicit approval before starting it or dispatching work. Give a duration while proposing work. At execution record start and deadline, report the active assignment count and estimated finish, and keep later estimates separate. Report the execution percentage with its scope and denominator. Distinguish implemented features from reviews, delivery and catalogue coverage.

Use actual costs from previous checks. Separate focused checks, independent review, host waits and each performance scale. Record estimate, elapsed time and the next adjustment. Map responsibilities to independently testable tasks. Identify existing mechanisms, new components, affected records, revisions, relations, files, required scenarios, review cycles, migrations, delivery and rollback. Schedule independent tasks together within the available capacity. Use comparable timed work and state differences in volume or complexity. Leave the final lot for comparison, lessons and a concrete next proposal.

Run [estimate.py](../../tools/dev/estimate.py) with a private JSON object. Use seconds for every time input.

- `groups` lists successive arrays of unique task names. Each group consumes its task count divided by `slots`, rounded up to whole parallel rounds. `reviews` counts sequential review and recheck pairs. `deliveries` counts complete integration and release steps.
- `history` lists objects with `receipt` relative to the plan file, actual `elapsed` and two lists of distinct assignment names, `parallel` and `review`. Each receipt has an `agents` array with unique `name` and `duration` fields. Choose samples with one comparable parallel round and a subsequent review pair. Use the longest parallel duration, the sum of serial reviews and the remaining elapsed time. The remainder includes supervision, fixes and waits.
- Record data counts in `volumes` and explicit unmeasured time by reason in `allowances`. Counts guide sample selection. For measured additional serial work only, supply optional `batch_costs` keyed by volume with `units` and `seconds` per comparable batch. Each started batch contributes its measured time. Avoid counting work already represented in a parallel group or release. Multiply each component median and maximum by its count, add allowances and round each total up to five minutes. Median and maximum are component estimates, not percentiles of elapsed totals. This small-sample range has no statistical confidence guarantee.

At completion record actual duration by operation, elapsed time against original and revised ranges, changed scope and causes of error. Retain the original observations. Split unlike samples and update the next estimate accordingly. Report individual assignment cost, duration, output size, tokens and observed context events separately from shared account usage. Label unavailable observations.

## During work

1. Confirm the approved scope, branch and concurrent work. Use a short-lived branch from develop. Keep the mounted development site out of experiments.
2. Check consumers in both directions. Include CLI, HTTP, web, local workers, schemas, tests, installation, upgrades, rollback and adjacent tools. Reuse an existing mechanism if it covers the need.
3. Challenge the design against a normal journey and the highest-impact counterexamples. Review authority, disclosure, stale or partial data, language, retries and resource pressure. Repeat after correction until no new material issue is found. Record what could not be established.
4. Prefer one representative success and selected failure tests. Avoid repeated heavy runs. A network error is not proof of missing permissions. Reuse valid receipts, check mutable state at execution and keep independent work moving. Stop only the affected action when its result or authority is uncertain.
5. For independent sessions, assign one owner per approved task. Check quotas before, during and after sustained use. Close only verified completed sessions. Confirm the process exited and the task lock is free.

## Acceptance before integration

For each change keep a private JSON contract under `local/` alongside its mandate. Before implementation record `evidence` (private reference and exact request with context), `actor`, `outcome`, `restrictions` (authority and justification, including newly proposed limits), `counterexample` and `proof` (the observable test and evidence needed). Separate these from implementation proposals. Reconcile later decisions explicitly. Check this contract against the original evidence at handoff. If the proposed means excludes a required outcome, change the design first.

Run the counterexample against the previous design when possible and against the candidate. Give the independent reviewer the original requirement with sensitive details removed, its constraints and the candidate. Preserve the private acceptance contract unchanged between assignment and review. Use the contract fingerprint printed by `python3 -IB tools/dev/git/acceptance.py CONTRACT` in the assignment brief. Ask for a final line of `ACCEPT` or `REVISE` with reasons above. Use the existing mission launcher. For a product PR run `python3 -IB tools/dev/git/git-check.py acceptance BASE --contract CONTRACT --review ISSUE` before integration. The command checks specification paths, the review mandate and result on the exact tree and the counterexample suite when relevant. A change of the programs, the public files or the settings of the application, or of the measuring command, also needs the [measure of every operation](../specifications/target/performance.md#qualification) on that very code, with the present knowledges and with 2,000: `python3 -IB tools/dev/checks/operations.py`, then the same with `--knowledges 2000`. Each one leaves a private receipt with the number of knowledges when no limit is exceeded. The second number must be the larger one. Without them the gate refuses. Recheck after changes. A refusal or missing proof keeps the PR open. Preserve the private records apart from Git. The local gate does not configure remote branch protection or establish the truth of a claim.

## Specification review

1. Keep the private record current on receipt. As soon as the operator accepts a feature or change, record the accepted outcome in the versioned target specification. This requires no plan or GO, even if the request is still broad. Capture what is known about the actor, use case, constraints and observable result. Identify open questions and distinguish proposed solutions from decisions. Amend the existing functional entry, link the decision and update the outstanding work list without assigning an unapproved release. A repeated request must not duplicate the entry. A question or suggestion alone does not establish acceptance.

   Recording the feature authorizes no implementation, assignment, new access, acquisition, merge or deployment. Before implementing, report the diagnosis, present a plan and obtain the operator's explicit GO. Other interventions retain their existing approval requirements.

2. Before design, inventory relevant commitments in earlier studies, decisions and the target. Distinguish proposals and gaps. Compare with verified behavior. Before assigning work, compare the pinned target and current chapters to the working tree. Include the sections, exclusions and checks in the brief. The plan preview warns about local specification differences. Keep an intentionally historical review pinned.
3. At implementation, revise the target first. Move verified parts into the current contract in the same commit as the implementation, tests and manual changes. Identify partial delivery, version compatibility and open questions. Compare the rendered result for any interface change.
4. Review the entire branch with `python3 -IB tools/dev/git/git-check.py specifications origin/develop` before opening the feature PR. Exit 2 flags non-merge commits missing specification paths. The staged check blocks application or engineering agent changes missing either chapter. Never edit unrelated documentation to silence a warning.
5. The independent reviewer traces the delivered change to its requirement, test and decision. Compare the merged tree with the reviewed revision. Recheck the target after conflicting changes. Path checks cannot establish meaning.

Verification-only work can report coverage of a defined review scope. Give development credit only for delivered changes.

## Delivery

Review the [rendered pages](../specifications/current/web.md#visual-verification), including failure states, before asking for acceptance. Record which combinations were measured, inspected visually or omitted. When a version meets its requirements, propose delivery and closure. Give a concrete reason for any proposed delay and submit it for operator approval.

Review explicit staged paths, access boundaries, authorship, rights and sensitive data. Run applicable checks from [developer tools](../../tools/dev/README.md). Keep generated identities and client transcripts out of Git. Use the operator-approved Git identity. Open a focused pull request to develop. Record evidence, risks and reviewer disposition. Merge and promote to main only under explicit authority. Close linked tasks when their actual acceptance conditions are met.

A migration must account for each required capability in the destination or name its replacement or approved exclusion. Verify a fresh checkout without workstation state. Keep a rollback path until the destination can perform the same work. Do not turn optional experiments into installation prerequisites.

## Version numbers

The operator chose the convention of SoHub on 28 December 2026: `vMAJOR.MINOR.PATCH-rN`.

- An incompatibility raises the major number, a feature the minor one, a correction the patch one.
- Each candidate delivery, such as one to the site of the forge, raises `rN` and nothing else. The number before it stays the same until a stable version ends it.
- Ordinary integration on the FORGE creates no version or tag. The stable version drops the suffix. Only the operator decides it, and what goes to production.
- One version is common to all the components. The last change of each one is followed internally.
- Knowledges travel without the code and never change a version. A number already used is never given again.

The [register of the versions](../project/versions.md) holds the state of each one. On confirmed deployment, reconcile the tag and observed code revision, date and previous release. Distinguish a proposal, a deployed release and a later knowledge transfer. Keep the operational receipt private. For production requests follow the [delivery rule](supervision.md#delivery).

Maintain [delivered items](../specifications/current/progress.md) and [outstanding items](../specifications/target/progress.md) with `python3 -IB tools/dev/progress.py`. Use `--preview` for the working lists. The default report follows the fetched main branch. At release, preserve the original count, the IDs still open and the evidence in the version register. Keep unfinished items visible with their original assignment until a new scope is agreed. Use `plan VERSION ID ...` to reassign them and `next VERSION` for the working number only. Verify that every ID occurs once. A later reassignment changes the live report, never the recorded result at release. A release must never count an unproved item as done.

## Baselines and transfer

Before using a migrated contract, identify its revision, source register, authority and acceptance evidence. Compare all expected paths and digests, including design studies and original current and target chapters. Classify each absent or changed item, the replacement, any narrowing and the affected behavior. Preserve source evidence separately from disclosure decisions. Record an unresolved dependency immediately and continue unaffected work.

The [reconciliation](../specifications/reconciliation.md) connects active chapters and originals. The [staged integrity check](../../tools/dev/spec-integrity.md) protects the recovered texts. Run `python3 -IB tools/dev/docs.py check` to check active links, chapter and register coverage. Retain each identifier in its original namespace. Store the source language, date and precision, initiator, contributors, alternatives, objections, reviewer and revision, authority, result, limitations and successor. Preserve sensitive provenance in the controlled record. Keep attribution out of Git metadata where required. Independent review must still evaluate the meaning of every change and test observable behavior.
