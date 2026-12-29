# Supervision reconciliation · 29 December 2026

This is a disposition index, not a second rule book. The 204 labels below identify decisions and scope records in the original register. Each is classified once. References to successors reuse labels. The protected register retains the source behind each label. Use the linked Git rule for a reconciled successor. For unresolved scope consult [work remaining](../../notes/backlog.md) and original evidence before acting.

## Cutover

Keep the existing host check (`python3 -IB local/tools/continuity.py handoff`) until both the records and tools lots have passed independent acceptance and integration, and a fresh checkout passes public recovery. On a fresh checkout without a private register use [loss recovery](../../notes/operations.md#loss-of-private-state) only. Never copy private evidence into Git.

Before retiring installed copies, check the installed inventory against the preserved sources, compare every disposition with its private reference and test the tracked check on an isolated copy. If any conflict is unresolved, retain its source and flag it in the active workstream. Preserve the prior register, inventory and superseded files as a private rollback set. After cutover use `python3 -IB scripts/dev/tracking/continuity.py handoff`. Confirm that all evidence links and receipts survive. If interrupted reconcile the inventory and restore affected files from that set before attempting another transition.

## Disposition

159 entries map to tracked guidance, specifications or backlog. Of the other 45, five retain a paused or provider-specific scope, twenty record past circumstances, two are proposals or reported constraints, and eighteen have successors. None confers new authority. The open-window change remains a target. Marketing a candidate as deployed, reviving a stopped plan, using a past quota exception or treating an old hosting recipe as current would all be incorrect.

| Destination or status | Count | Register labels |
| --- | ---: | --- |
| [docs/governance/supervision.md#communication](../../docs/governance/supervision.md#communication) | 33 | SOHUBLINK-01, CONTEXT-01, QUIET-01, CODEWORDS-02, ONEPLAN-01, PLANONCE-03, LISTS-03, LISTS-01, DEVREPORT-02, DEVREPORT-01, AGENTROLE-02, AGENTROLE-01, WHOACTS-01, OLDPLAN-01, NEXTSTEP-01, ASKBOTH-01, CLEAR-01, ACQREPORT-01, PANEL-01, EXPLICIT-01, VERBATIM-01, FINISH-01, REPORT-02, ASK-02, ASK-01, REMOTE-01, QUESTIONS-01, CONSOLE-01, TERM-01, PROGRESS-01, SCOPE-01, REPORT-01, LOTS-03 |
| [docs/governance/supervision.md#records](../../docs/governance/supervision.md#records) | 13 | OPSREF-01, PROMPTS-03, LOOKFIRST-01, SCRIPTS-01, LOCAL-01, PROC-03, PROCEDURE-01, SAMEPLAN-01, RULEDOC-01, RULE-01, PROOF-01, KEEP-01, LEAN-02 |
| [docs/governance/supervision.md#delivery](../../docs/governance/supervision.md#delivery) | 25 | BRANCHLIFE-01, ADPSTANDARD-01, WHOLEREVIEW-01, BRANCHLOT-01, FORGESITE-01, MEASUREONCE-01, FIRSTREVIEW-01, SAMEHOST-01, ONETEST-03, ONETEST-02, ONETEST-01, SOHUBBUTTON-01, TESTS-01, DEPLOYASK-01, PLACES-01, DEPLOY-01, LOSS-01, PROMPTS-02, PROMPTS-01, PROC-04, VIEWS-02, LEAN-01, VISUAL-01, OPS-01, REUSE-01 |
| [docs/governance/supervision.md#resources](../../docs/governance/supervision.md#resources) | 9 | COSTMEASURE-01, SLOTS-01, HOSTLOAD-01, WINDOW-01, COST-01, NATIVE-01, QUOTA-01, CLAUDE-01, ISO-02 |
| [docs/governance/supervision.md#hosting](../../docs/governance/supervision.md#hosting) | 4 | NOSIW-01, HOSTTASK-01, DOCKER-02, RELAY-01 |
| [docs/governance/supervision.md#acquisition](../../docs/governance/supervision.md#acquisition) | 44 | ACQCUT-01, QUOTAKEPT-01, PLANSCOPE-01, PACE-04, PROOFKIND-02, PACE-03, PROOFKIND-01, ACQQUEUE-02, HOSTLOAD-02, HOMONYMS-01, MEANING-01, LINKCASE-01, PARALLEL-01, APART-01, WHERE-01, NOHAND-02, NOHAND-01, OSPROCESS-01, REQUEST-01, FORMAT-01, CHALLENGE-01, PROCESS-01, SOURCES-01, DEPTH-15, OSINTAKE-05, OSINTAKE-04, OSINTAKE-03, OSINTAKE-02, DEPTH-12, DEPTH-10, DEPTH-09, DEPTH-07, DEPTH-06, DEPTH-05, OSINTAKE-01, CONTENT-01, SIZE-01, BATCHPUSH-01, NAV-01, PATH-01, ARBO-01, DEPTH-04, DEPTH-03, DEPTH-02 |
| [docs/governance/README.md#version-numbers](../../docs/governance/README.md#version-numbers) | 1 | VERSION-01 |
| [docs/governance/README.md#sizing-a-plan](../../docs/governance/README.md#sizing-a-plan) | 2 | ESTIMATE-02, ESTIMATE-01 |
| [docs/governance/README.md#specification-review](../../docs/governance/README.md#specification-review) | 1 | SPEC-01 |
| [docs/governance/README.md#workstreams-and-plans](../../docs/governance/README.md#workstreams-and-plans) | 1 | QUEUE-01 |
| [AGENTS.md#operator-presentation](../../AGENTS.md#operator-presentation) | 7 | PLANCHALLENGE-03, PLANCHALLENGE-02, PLANCHALLENGE-01, PLANVIEW-01, CARD-01, WORDS-01, RECORD-01 |
| [AGENTS.md](../../AGENTS.md) | 3 | RULESREAD-01, NOMEMORY-01, PLAN-01 |
| [docs/specifications/target/succession.md](../../docs/specifications/target/succession.md) | 5 | LAUNCH-02, ADPLAUNCH-01, NAME-01, LAUNCH-01, COMPACT-01 |
| [docs/specifications/target/performance.md](../../docs/specifications/target/performance.md) | 2 | LIGHT-02, LIGHT-01 |
| [docs/specifications/target/exchange.md](../../docs/specifications/target/exchange.md) | 4 | COMPAT-01, CODEONLY-01, OWNCODE-01, EXCHANGE-01 |
| [notes/backlog.md](../../notes/backlog.md) | 5 | OLDBRANCHES-01, SPECGUARD-01, COMPLETE-01, ATELIERMOCK-01, ATELIERID-01 |
| Paused scope — verify original mandate | 5 | STOPALL-20261229, QUOTAEND-01, FACTSPLAN-01, ACQREQUEST-01, CODEX-01 |
| Historical — no replay | 20 | NIGHT-02, LIGHTPLAN-01, MEMORY-01, PROOFPLAN-01, HOLIDAYQUOTA-02, ACCESSPLAN-01, REQUESTPLAN-01, COSTPLAN-01, DEPLOY-06, HOMONYMSPLAN-01, SOHUBBUTTON-02, DEPLOY-05, DEPLOY-04, LINKSPLAN-01, MEPBUTTON-01, DEPLOY-03, DEPLOY-02, LAUNCHERPLAN-01, HOLIDAYQUOTA-01, QUOTA-02 |
| Reported or proposed — no authority | 2 | HOSTTASK-02, PACE-02 |
| Superseded, see successors below | 18 | All entries in the next table |

## Successors

| Earlier label | Current reference and scope |
| --- | --- |
| NODELIVERY-01 | FORGESITE-01 and BRANCHLOT-01 allow verified FORGE delivery. Production remains separate. |
| CODEWORDS-01 | CODEWORDS-02 changes terminology for code review. |
| SIWCHANNEL-01, SIWCONTACT-01, PAUSE-01 | NOSIW-01 governs contact until renewed direction. |
| LISTS-02 | LISTS-01 and LISTS-03 govern versioned counts. The former private lists remain the baseline until the tools cutover. |
| PACE-01 | PACE-03 and PACE-04 refine activity detection and the interim pace. Effective thresholds need qualification. |
| PLANONCE-02, PLANONCE-01 | PLANONCE-03 governs paired card and text delivery. |
| LOTS-02, LOTS-01 | [LOTS-03 and ADPSTANDARD-01](supervision.md#communication) require a delivery lot followed by the final assessment. |
| MEPFORM-01 | SOHUBBUTTON-01 replaces the two choices with one positive action. |
| ACQQUEUE-01 | ACQQUEUE-02 and PARALLEL-01 replace the fixed size. The stop overrides queue filling. |
| TNR-01 | TESTS-01 and ONETEST-01 through ONETEST-03 govern focused checks. |
| ACQUIRE-02, ACQUIRE-01 | ACQCUT-01 and ACQQUEUE-02 govern splitting and planned work only within a live mandate. |
| WEBHOST-01, DOCKER-01 | SAMEHOST-01 and [hosting](supervision.md#hosting) supersede earlier production packaging. The precise future hosting contract remains unconfirmed. |

The outstanding automatic guards and launcher qualification are in [open work](../../notes/backlog.md). Verify the live provider mandate before resuming any campaign. Historical exceptions never settle it.
