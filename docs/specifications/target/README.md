# Target technical specification

This directory contains outstanding design work. Its examples are candidate contracts. They confer no access or implementation status. Check the [current specification](../current/README.md) before implementing a proposal. Remove delivered portions here when their contracts, tests and user instructions land.

The [list of what is still to do](progress.md) names every open item with its version.

| Outcome | Proposed change | Evidence required |
|---|---|---|
| Transfer project supervision | [Continuity and recovery](succession.md) | Reconstruct the project from a clean clone, rehearse a reversible handover and reject competing, stale or unapproved transitions. |
| Exchange knowledges without the code | [Exchange between instances](exchange.md) | Two versions of the application create, send and receive on one branch, with nothing lost, every page open and no code changed. |
| Stay light in every operation | [Performance](performance.md) | One command measures every operation with the present knowledges and with 2,000, and each one holds its limit under the memory of the production. |
| Ask for the right proofs | [Sources, order and pace](proofs.md) | A dish needs no scientific work, a long queue still gets its links and topics, and OS slows down while someone works. |
| Ask from the forge site | [Access](access.md) | A question typed on the forge site is answered there, and new subjects have their topics. |
| Answer a real question | [Questions](questions.md) | A question in plain words gets a written answer from the knowledges alone, and what is missing is written first. |
| Write for less | [Cost](cost.md) | The weight of a new knowledge drops, with the same rules, length and sources. |
| Tell homonyms apart | [Homonyms](homonyms.md) | Every text treats the subject that was asked, and two subjects with one name have each their knowledge. |
| Link and complete knowledges | [Links and completion](links.md) | A reader goes from one knowledge to another, no word changes, and a completed knowledge loses nothing. |
| Contest, correct, rename and settle a published knowledge | [Corrections](corrections.md) | A sentence changes only with a proof, and nothing else of the text is lost. |
| Give each knowledge its facts and relations | [Facts](facts.md) | Every value stands word for word in its text, two agents agree, and no address moves. |
| Find precise facts in context | [Reader and page evolution](reader.md) | Compare multilingual search, detail, parent and export against the same edition. |
| Select useful, lasting subjects at scale | [Acquisition](acquisition.md) | Reconcile repeated and partially satisfied requests without duplicate work. |
| Explain decisions over time | [Evidence and oversight](decisions.md) | Reproduce an assessment and distinguish its changed inputs. |

## Recover the original contracts

Maintain the [reconciliation](../reconciliation.md) and original decision scope under the [contract recovery decision](../../decisions/README.md). Obtain new evidence for every unqualified scenario before closing it. Verify the active contracts against each release independently of the preserved source.

Before each new catalogue format or release compare all revisions, dependencies and authorization boundaries with the [existing recovery checks](../current/publication.md). Qualify activation and rollback independently of offline recovery.

## Complete the recovery corrections

Preserve the [recovery follow-up](../../decisions/README.md) through the current [delegation](../current/access.md), [interface](../current/application.md), [composition](../current/composition.md), [reader](../current/reader.md) and [publication](../current/publication.md) checks. Requalify permissions, withdrawn dependencies and route ownership on each affected deployment.

For future changes under the [main delivery request](../../decisions/README.md), compare the [reference catalogue](../current/publication.md) and its installed projection byte for byte. Exercise old and new clients, restore held and withdrawn content under current restrictions, and compare the final main tree with the tested tree after promotion.

## Qualification still required

- Compare representative fresh and upgraded instances. Include anonymous and restricted readers, a delegated worker, reviewed corrections and export withdrawal. Capture software revision, configuration revision, evidence rights and result. Keep credentials and raw evidence private.
- Establish measured limits for storage, latency, backlog age, worker concurrency and cost with bounded workloads before a capacity commitment. A small fixture establishes behavior only.
- Qualify each live provider and client revision separately on its intended host. Verify account, network, isolation, unknown quota, interruption and return to idle. Synthetic responses do not establish live quality.
- Before a change to an external contract, specify its migration, old-client behavior, rollback boundary and authorized audience. Record unresolved product decisions separately from engineering choices.

## Keeping this specification current

Record incoming requests and their evidence immediately in private follow-up.
Analyze the relevant contracts and report the diagnosis before proposing a plan.
Obtain explicit approval before any intervention, including documentation edits.
Update the affected target first in the authorized work, before dispatch or implementation. Link the decision and state the acceptance conditions. When
implementing or changing behavior, update the affected target section first.
Retain incomplete parts and retire only verified portions with their contract,
tests and user instructions in the same change. Record the delivered behavior
in the [current specification](../current/README.md). A delivery may span several
commits. A single supported example does not close a general requirement.
Record any unchanged contract and reason in the review.

The [interface review](../../decisions/README.md) covers existing screens. Keep
the [visual checks](../../design/README.md) for subsequent changes. Track any
remaining screen-specific defect explicitly in the affected chapter.

## Outstanding cross-domain work

- [Composition](composition.md) ties the authoring model to the ordered tree, media, portability and downgrade checks.
- [Publication](publication.md) covers inclusion, dates, identity, release policy and retrieval.
- [Qualification](qualification.md) tracks end-to-end acceptance, capacity, migration and restoration.

Use [reconciliation](../reconciliation.md) to compare the preserved design with later implementation. Historical examples below are scoped to their original service. They do not automatically add new release obligations.

Recheck the [catalogue importer](../current/publication.md) before new deliveries. Repeat [historical correction](../current/decisions.md) tests when canonical ownership or citation mapping changes.

## Historical source · e914c31

Preserved for comparison. Follow the active contracts above.

``````text
<!-- baseline:start -->
# Target technical specification

Use this directory for design proposals and remaining qualification criteria. The [current application specification](../current/application.md) owns the implemented transport, authorization and screen inventories. The active development review tracks defects separately from new design. The frozen pre-integration inventory is preserved at d17f24c.

- [Cross-domain qualification](qualification.md) · End-to-end criteria, model execution, capacity and future deployment
- [Reading](reader.md) · Structured search beyond V1, regional variants and independent retrieval
- [Composition](composition.md) · Portable documents, inclusion and extensions
- [Publication](publication.md) · Address policies, search and delivery
- [Acquisition](acquisition.md) · Lasting value, coverage, priority and proposed pilot
- [Decisions](decisions.md) · Source assessment, quality monitoring and policy changes

## Acceptance and transfer

For a new operation document inputs, result, access, errors and affected consumers. Publish the exact contract in the application catalogue once implemented. Check CLI, HTTP and web against the same revision. Preserve unresolved differences and the decision evidence. An interface registration alone cannot establish functional acceptance.
<!-- baseline:end -->
``````
