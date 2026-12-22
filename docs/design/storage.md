# Storage review and reversible trial

## What the sources establish

The [requirements](../project/requirements.md) and [decision chronology](../decisions/recovered.md) govern the comparison. The original project organization table (D05) provisionally named `knowledge/` at the repository root after J01 and pilot authorization. Keep the root light. The same table provides for `ai/`, `communication/`, `legal/`, `tests/` and host integration when real deliverables require them. Documentation responsibilities include project, governance, research, sources, reports, guides and specifications. Restricted evidence needs its own custody controls.

F17 prefers a directory with Markdown, assets and metadata for each item. It leaves the list and schema open. W04-T0 illustrates sharded record families under `corpus/units`, `claims`, `evidence` and `decisions`. D30 selects individual JSON records for a first prototype. It does not ratify those literal paths. The later operator request names `knowledges`. Under the full adaptation request the [reference implementation](../../tools/dev/knowledge.md) uses [knowledges/](../../knowledges/README.md) at the root. The application directory is its generated delivery interface. The reversible experiment below remains a separate test of the original pinned edition.

## Single-repository baseline

D01 requires one Git repository capable of preserving the project. W01 already tested the effect of internal partitions, targeted checkout and history. In the 40,000-file sample the complete clone retained 14.62 MB of packs with 33 commits and 9.61 MB with one. A partial clone after selected retrieval retained 2.15 MB but still needed access to historical objects. These measurements do not establish hosting capacity. Compare equivalent histories, asset rewrites and recovery guarantees rather than just counting paths.

Keep one editorial authority. Try physical layout and binary changes first, then selective access and rebuildable indexes, then hosting alternatives before seeking a change to D01. A mirror, backup or generated delivery cannot replace authoritative records. D29 requires custody of indispensable evidence. Where it lives and who may receive it remain distinct decisions. D30 selected S1, R1 and I1 for a reversible prototype. A storage trial cannot settle the final format.

## Design evidence to carry forward

| Studies at e914c31 | Design consequence and next check |
|---|---|
| W01 architecture, market and evidence | Model Git history, file counts, asset size, selective access, substitution and maintenance. Reproduce storage costs on realistic revision histories. The small pilot cannot settle scale. |
| W02 access, editorial, sources, recognition and experiments | Preserve multilingual fallback, accessible presentation, competing evidence, acquisition method and persistent identifiers. Check use-specific rights, independent assessment, recoverability and withdrawal. |
| W03 comparison, scope, user journeys, traceability and pilot acceptance | Separate subject, assertion, evidence, assessment, disposition and scoped release. Exercise a contested case, partial result, excluded submission, appeal and withdrawal across interfaces. |
| W04 functional contracts A0–D0, fixture and review | Distinguish the version of an artifact from the editorial revision describing it. Keep exact dependencies, uncertainty, time, language, audience, issuer and omissions. Test typed links and versions after correction. |
| W04 architecture options and implementation sequence | S1 favors independent review. S2 groups bounded JSON Lines segments and risks unrelated write conflicts. S3 uses a versioned TriG profile and adds interpretation and tooling constraints. A local index can be discarded and rebuilt. |
| W04 first sources, licensing and custody | E1 keeps cleared bytes in Git. E2 uses an inventory and separately recoverable objects. E3 retains a versioned reference. E3 alone cannot satisfy D29 for decisive support. Check audience, permitted action, expiry, replacement and takedown for each component. |
| Later acquisition plan, composed reader, contribution journey and V1 completion | Preserve the two-way service, independent article IDs, queue controls, human protections, public and delegated access, review history, CLI, web, HTTP and scoped reuse. |

## Current distribution

The application is installed from `app/`. [Delivery](../../app/catalogue/README.md) includes research prompts, coverage, a separate project article, the checked inventory and one JSON file per approved subject under `app/catalogue/knowledges/`. Each document carries the current article, prior versions and public history. Articles include identifiers, locale, title, lead, sections, facts, references, policy, relations and route inputs. The runtime can add reverse navigation, language fallbacks and local restrictions. A public history event cannot reconstruct the private decision that produced it.

The pinned inventory has 124 subjects plus the separate project article. Its 136 revisions contain 17 directed relation occurrences. The 124 current versions have 268 sections, 124 facts, 250 source references and 14 directed relations. Both endpoints together cover 18 subjects. The other 106 have no structured subject relation. All current targets exist. Two older versions have missing current citation IDs. Preserve their bytes and reapply the current visibility policy. This inventory exercises no composed document or binary media dependency.

The installed application and underlying editorial records have different responsibilities. A distribution file cannot by itself restore proposals, review records, decisions, original evidence, reader reservations, private restrictions or publication notices. Never reconstruct an editorial history from public correction labels. Resolve each public source ID to its exact held record using the originating domain and evidence identity. Similar titles or locators can identify different evidence. Check retained bytes against their recorded digest and independently assess their adequacy.

## Experiment only

The [pinned trial](../../tools/dev/storage-trial.md) uses the following disposable projection.

```text
manifest.json
reference/knowledges.sha256
knowledge/<id>/
  metadata.json
  history.json
  assets/index.json
  revisions/<number>/
    record.json
    content.md
    citations.json
    relations.json
```

JSON carries the reconstructable data in this experiment. Markdown is derived. The asset index explicitly records what this catalogue contains. A future draft must specify the edit authority of each file, collision rules, content references, path normalization, hash and size verification, alternate text, attribution, availability and recovery. Reject dangling mandatory dependencies. Omit optional assets safely and visibly. Test both outcomes on a separate fixture with real bytes.

## Conditions before migration

1. Verify the source and installation projection together. Enforce byte equality and keep the application-only installation contract.
2. On two fresh installations and an upgraded one, compare each public revision, content field, language, relation, reference, reverse link, address, alias, redirect, access denial, export and notice. Include homonyms, corrected citations, missing media, expiry, current withdrawals and private overlays.
3. Rebuild the private chain separately from a controlled backup. Reconcile all proposals, decisions, supporting records and digests. Test replacing an unsuitable source without losing a supported subject. Block only unsupported claims and restricted actions. Keep the decision to release material separate.
4. Inject a missing or altered blob, stale manifest, unauthorized path, conflicting write and interrupted restore. Repeat without duplicates. Restore the previous distribution under current restrictions. Require independent review of the [comparison receipt](../../tools/dev/reconcile-catalogues.md) and reader results.
5. Record a decision on the tested proposal, remaining exclusions and rollback. Any transfer, integration or deployment requires its own applicable mandate.
