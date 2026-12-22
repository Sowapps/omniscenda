# Build and review the knowledge catalogue

[Browse the source tree](../../knowledges/README.md). Each approved article lives under a readable directory. Its permanent ID is in `metadata.json`. A rename of a folder confers no authority to change the ID, route, language or revision. Preserve prior folder names on later imports. Keep the index under version control. Rebuilding from installation files alone cannot recover custom folder names. Homonyms retain existing directories and receive a distinct ID suffix when needed. In a lead or paragraph prefix a line beginning with two hashes and a space with a backslash. Add one more backslash if the text already escapes that marker. Withdrawals with incoming links require reviewed changes to all current referring records in the same delivery. Historical links remain intact. Use the index for the mapping and the exact installation filename and record ordering.

| File in a subject directory | Purpose |
|---|---|
| README.md | Title, lead and ordered sections in the original language. A single level-one heading and the level-two section headings separate the fields. |
| metadata.json | Stable ID, revision, facts, scope, field references, policy, variants and section descriptors in matching order. |
| sources.json | Public citation records, labels, locators, attribution and permitted actions. |
| relations.json | Directed links with their support and target IDs. The reader derives reverse navigation. |
| history.json | Ordered public events. Earlier editions use the same content files under `revisions/<number>/`. |

For the separate project article, bilingual metadata is the source. Its two Markdown pages are verified reading views. The 1,000 research prompts and coverage assessments retain their own [workflow](../../app/catalogue/README.md). The current approved articles have no bundled binary dependencies. Keep private evidence, composition media, history restrictions and [reserved routes](catalogue-routes.md) in controlled custody.

## Commands

From the repository root with Python 3, use a fresh destination outside both input trees. Commands never update the live application or replace an existing divergent file. Retry an interrupted write to the same output. The check compares exact bytes and membership, including version history and the project record.

```sh
python3 -IB tools/dev/knowledge.py check
python3 -IB tools/dev/knowledge.py build --output /tmp/os-built-catalogue
python3 -IB tools/dev/knowledge.py expand --catalogue /tmp/os-built-catalogue --output /tmp/os-reference
python3 -IB tools/dev/knowledge.py check --source /tmp/os-reference --catalogue /tmp/os-built-catalogue
python3 -IB tools/dev/tests/knowledge.py
```

For an approved editorial change, generate a delivery candidate through the ordinary decision and publication process. Extract only its validated catalogue members into an isolated directory and include the approved project JSON alongside its inventory. Run `expand` on this directory and compare the resulting tree with the reference. Review changed text, provenance, scope, previous revisions, alias reservations and declared withdrawals. Preserve the existing identity mapping for unchanged subjects. Build from the reviewed source and use the [history comparison](reconcile-catalogues.md) before staging the reference and the matching application projection together. Review all deletions explicitly. Do not edit the installed copy independently.

The Git guard runs `python3 -IB tools/dev/knowledge.py check --staged`. Verify the displayed and technical views, history, source holds, fallback languages and denials against the previous edition. An approval to store a note is separate from permission to publish its original source. Maintain offline installation from `app/` alone.
