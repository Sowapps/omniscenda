# Reviewing references

Run `python3 -IB app/bin/knowledge_references.py --home INSTANCE` with the instance's usual knowledge folder. This is a private local administration tool. A visitor never runs it. It reads the current edition and sibling studies. Do not pipe its output into public logs. The reports can contain private review material.

- `topics` groups names for investigation. Compare the proposals and their evidence, especially when two meanings share a name. `subjects` lists the distinct confirmed identities under that name, even after a restore without studies. `supported_sources` filters to supported missing separate subjects. A candidate title match can be a homonym.
- `passages` has the current source identity, revision, text digest, UTF-8 byte bounds and context. Count distinct sources separately from occurrences. `issues` reports unmatched study data. No study means no evidence of what an older writer intended.
- `approved` is the index of public subjects, their incoming identities, distinct source counts and optional binding. `sources` resolves source names. The index is not a request queue.

## Editorial decisions

Only an authorized editorial decision can be applied. Supply a private JSON list to the same command with `--preview FILE`. Inspect the changes and affected destinations, then repeat with the same file and `--apply DIGEST` using the returned approval. A stale change requires another preview. Repeating an applied decision is a no-op. The application writes to the local knowledge branch. Use the existing exchange procedure for transfer. Never edit generated pages.

Except for a subject rename, each object names `op`, `source` (the knowledge ID) and `revision` (the current number).

- `reference` takes the exact proposed `title`, `kind`, a permanent public `sense` identifying the meaning and an optional boolean `inline`. Require one supported independent reading for the requested relation and a matching excerpt for inline placement. Use one agreed sense across sources. A shared spelling is not proof of identity.
- `mention` takes the confirmed `subject` ID, `digest` and `start` from the reviewed passage. This is a separate editorial judgement that the words refer to that meaning. It adds no classification. Never approve a bare mechanical count, title or ambiguous passage.
- `label` changes the relation's own `name` for one source and `subject`. `rename` changes a pending subject's `title` across incoming sources using its `subject` ID alone. Neither action rewrites the prose. Correct a published title through the normal revision workflow.
- `root` requires `confirmed` as a boolean. An unknown parent is not evidence that none exists.
- `bind` attaches a `subject` to an already reviewed knowledge. Automatic writing may match the exact established sense of a pending destination. Different wording or uncertain matches require explicit adjudication. A title or a click never starts writing.
- `trail` reconstructs public bibliographic fields for one exact edition from retained evidence. It does not copy a query, user information, a prompt or a document into the public record. A missing discovery route stays unknown.

The source edition contains each reference's supporting digest and source IDs. The public renderer preserves the distinction between an approved mention, a broader subject and a component. Conflicting decisions require reconciliation. Partial inventories, rights changes, source removal, withdrawals and failed replays must be examined before any wider campaign. The current tool does not launch one.

## Reconcile a selection

Run the following on the authorized instance, using its normal exchange environment. Replace the uppercase placeholders. The selection includes sources **and** any targets that may acquire a binding. Only use IDs of published, readable records. Do not select more than 24 records per preview.

1. `python3 -IB app/bin/knowledge_references.py --home INSTANCE --reconcile SOURCE TARGET` previews deterministic and cached decisions. Inspect new references, targets, pending reasons and receipt issues. A known target outside the selection cannot gain a new binding.
2. With authority for editorial review, add `--review` to that command. OS groups unresolved meanings and uses its configured provider. No external search or writing. Private judgements live in `reference-reviews/` beside the instance. Deleting a cached decision requires another authorized review. There is no model use in the next step.
3. Inspect the preview. Use the same selection with `--apply DIGEST` in place of `--review`. If the edition or proposed changes differ, start with a fresh preview. Changes are applied together to the local knowledge branch. Run the existing approved exchange for publication. Compare the old subject addresses and new destinations on the receiving edition.

Use `approved` in the ordinary inventory for live source counts. An entry with a target is already bound. An unverified outline means that OS could not tie a historical receipt to the exact proposal list. Preserve its evidence. A selected introduction can identify a renamed subject that has no matching title or alias. A deferred link is independent of writing. Resolve conflicts through the editorial process. No operation here starts another acquisition or assigns a parent solely from a catalogue path.
