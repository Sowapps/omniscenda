# Page composition and media

Use [composition](../../../app/manual/composition.md), [rendering](../../../app/manual/render.md), [media custody](../../../app/manual/assets.md) and [the editor](../../../app/manual/editor.md). The page tree orders presentation. References identify separately reviewable subjects and revisions. Preserve the distinction between structural inclusion, an ordinary relation and a media reference. Names, titles and paths can change independently of identity.

## Original diagrams

The optics edition illustrates Réfraction and Réflexion optique. The latter diagram concerns the oblique mirror example. Its French and English captions distinguish the 30° mirror angles from the 4% power calculation at normal incidence on glass. These are original teaching figures for OS reading and eligible packages. They establish no general licence.

A public illustration uses a separate, sorted SHA-256 inventory at app/catalogue/illustrations.sha256. Each listed illustrations/<id>.json pins the subject ID, current revision, article digest, media asset, bilingual alt text and caption, and reviewed PNG file with credit, use scope and export flag. Only the exact installed article can show it. The founder list includes the stable asset and issued revision for reconsideration. A hold survives a new placement under the same asset ID. Restoring the article after a backup leaves its media held until separately released. Wrong revisions fail and exact retries replay one receipt. Local replacements, compositions, restrictions and missing or inconsistent bytes suppress the optional placement. The existing composition route checks current eligibility again. A package also requires export rights for both article and figure. No private composition bytes are installed from the reference tree. See the [authoring contract](#authoring-contract) and [rendering rules](../../../app/manual/render.md). For an installed public illustration the edition cache keeps text and placement metadata only. Every lookup uses the current bundle and local state fingerprint, checks the exact placement again and obtains its bytes from the verified installation. Private compositions bypass the cache. Before returning a fresh or cached edition, the reader rechecks both installed inventories and the digests of the verified illustration files. A change during projection requires a retry.

The edition key includes the installed articles even without SQLite or an illustration inventory. Generation and delivery call the same PHP validator for plain text and a bounded PNG profile with CRC, decompression, exact scanline size and filter checks. Exercise app/tests/bundled-illustrations.php on an isolated edition, including the old URL after a hold. The same test withdraws a subject, reinstalls its earlier edition and returns to the current edition without altering the local restrictions. A held source remains unavailable in history. A held figure cannot reappear through either media URL or package schema 2 or 3.

## Compositions

C01 reads a composition and C02 submits a revision. C03 and C04 handle media editions, C05 provisions or restricts their source, C06 manages templates and C07 relates media. Apply the operation-specific domain and actor checks. Pin the source revision, attribution, rights, selected region or interval and dependencies. A file in a directory cannot authorize its use. A restricted source must not reappear through a parent, cache, history or alternate rendering.

Exercise the composition, assets, pages and occurrences suites. Include a missing dependency, a cycle, an unavailable required part and denial after withdrawal. The repository delivery CLI currently excludes composed records requiring reconciliation. See [remaining work](../target/composition.md).

If an optional figure fails during conversion or probing, omit that placement while retaining authorized siblings and text. Required or unspecified figures retain strict failure behavior. Validation, source rights, custody and resource limits still apply. The pilot verifies each discography row from current authorized sources and matching date facts. Independent prose changes preserve supported rows. An album link still depends on the reviewed album revision, citation and relationship.

## Historical source · e914c31

Preserved for comparison. Follow the active contracts above.

``````text
<!-- baseline:start -->
# Composed pages on the local service

Articles, help and disambiguation use a common PHP resolver. Version 1 accepts a JSON tree independently of knowledge text. The technical view reads the filtered subject. The pilot builds default bodies from that subject and its reviewed links. An operator can check a document offline. There is no public document upload or visual editor.

The [document contract](../../../app/page-schema.md) defines validation, bounds and diagnostics. The [edition contract](../../../app/edition.md) describes the cache and invalidation. The examples below illustrate selectors. Runtime page identifiers for admitted subjects use the subject ID. The pilot uses `biographie` for the integrated biography anchor.

## Authoring contract

The wire representation is a versioned JSON object. The examples use its YAML subset with unique string keys, explicit strings for dates and IDs, no executable tags, aliases or implicit date conversions. Each node has a stable key unique in the page revision, a rendering kind and typed options. Keep keys stable across moves and translations. A section or layout contains ordered children. A leaf declares a source and the compatible selection. Use versioned, registered providers to read content. The renderer accepts typed results such as localized text, page bodies, lists and media. It never follows a knowledge edge itself.

```yaml
schema_version: 1
page_id: page-mccartney
revision: 1
purpose: article
subject: {provider: knowledge.record, id: ukdemo-022}
title: {provider: knowledge.field, field: title}
body:
  - key: introduction
    kind: paragraph
    source: {provider: knowledge.field, field: lead}
  - key: biography
    kind: include_page
    source:
      provider: knowledge.related_page
      relation: subject_of
      target_id: ukdemo-023
      page_role: article
    select: {parts: [title, body]}
    display: {heading: source_title, original_link: true}
  - key: selected-records
    kind: list
    source:
      provider: knowledge.related_collection
      relation: subject_of
      target_id: ukdemo-024
      collection: releases
    select:
      fields: [release_date, title, record_type]
      order: [{field: release_date, direction: ascending}]
    display: {heading: source_title, scope_note: true, original_link: true}
```

This short example specifies three nodes. Preserve existing independent sections and qualifications during migration. The target page for the biography resolves its **own** subject, including its introduction, sections and nested contributions. Rebase headings under the host. Include one link to the standalone biography and show “Dans Paul McCartney” on that page with a return to the exact section. The host computes its own contents, references and credits. Navigation controls, technical panels and editorial history stay outside the body. A section extract keeps evidence and context even when its host is absent.

The artist has two `subject_of` edges. Require both the named edge and target ID at the selected revision. A single-target read must resolve exactly once. A plain page inclusion can instead use `pages.by_id` and a page ID. A passage uses `pages.fragment` with a page ID and a stable node key. A sourced text specific to a subject can use `knowledge.passage` and a reviewed text ID, without granting that text its own article. Never select by heading or list position.

The releases provider must join each dated statement to a reviewed release ID, territory where known, evidence and the selection's coverage. Verify membership against the selected discography. The current pilot has three marked facts and three included album IDs. Its label suffix matching cannot establish those joins. Require reviewed mappings during migration. Keep an unlinked, evidenced entry if the work has no page. Sort at recorded precision, group overlapping intervals without asserting an order, put undated rows last and use stable IDs for ties. The selection label survives extraction. Do not imply a complete discography.

### A navigation page with no subject

```yaml
schema_version: 1
page_id: choose-let-it-be
revision: 1
purpose: disambiguation
title: {provider: text.localized, values: {fr: Let It Be, en: Let It Be}}
body:
  - key: meanings
    kind: list
    source: {provider: pages.title_group, group_id: let-it-be}
    select: {fields: [title, qualifier, context]}
    display: {link_each: true}
```

Membership comes from the approved address group. Exclude the group page itself. This page can be bookmarked and revised. It adds no knowledge ID, assertion, artificial relation or extra result to the six works and editions. Render navigation separately. A guide may use only page text and media, even with no knowledge provider installed.

### Media in an independent guide

```yaml
schema_version: 1
page_id: reading-guide
revision: 1
purpose: guide
title: {provider: text.localized, values: {fr: Lire une fiche, en: Reading an article}}
body:
  - key: example
    kind: section
    heading: {fr: Sources, en: Sources}
    children:
      - key: comparison
        kind: layout
        display: {flow: columns, count: auto, min_width_em: 20, gap: normal}
        children:
          - key: explanation
            kind: paragraph
            source:
              provider: text.localized
              values: {fr: Suivez le numéro de référence., en: Follow the reference number.}
          - key: sample
            kind: figure
            source: {provider: media.asset, asset_id: guide-citation}
            select: {rendition: responsive_image}
            display:
              alt: {fr: Le renvoi 1 pointe vers la première source., en: Reference 1 points to the first source.}
              caption: {fr: Exemple de renvoi, en: Example reference}
```

The guide asset is an original diagram generated on demand. One placement supplies its own caption, role and text alternative. The asset supplies provenance and credit. A collection can group figures in a gallery. The layout computes columns from available space and children, stacks in source order at narrow widths and linearizes for print. Nested layouts use their own container width. Section depth determines outline levels, including accessible deep levels. Spacing is a theme token. An explicit separator conveys a thematic break. No empty headings or spacer paragraphs.

## Supported media and resolution

The local catalog generates a PNG diagram and PCM audio at revision 2. A placement may link to the asset directly or select a unique evidenced relation by subject, direction, kind, asset and revision. Credit, alternatives, captions and the audio transcript are data. Text and credit remain separate from knowledge claims. The generated examples do not grant rights to any external work. A withheld asset cannot be fetched through its old URL. The pilot serves whole renditions only. The validator rejects unsupported regions, page coordinates and time ranges.

The resolver checks active paths and budgets, rebases headings, prefixes included anchors and scopes citations to records and revisions. Each selection is resolved for reading or distribution. Missing optional content can disappear. Required dependencies can block resolution. A readable but non-exportable figure gets an omission entry without its bytes. Offline reading preserves order, sources, permitted media and group nesting in a linear presentation.
<!-- baseline:end -->
``````
