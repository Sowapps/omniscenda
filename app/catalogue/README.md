# Omniscenda catalogue

See [approved knowledge](#approved-knowledge) for the articles installed with the application.

## Initial research requests

These are original French research questions. They contain no acquired answers or copied articles. The backlog covers 20 domains in 100 groups. Each group links ten subjects to a question. The item key identifies the request permanently, independently of spelling, rank or future article IDs.

From the application directory, preview newline-delimited JSON without credentials or network access.

```sh
python3 -B bin/catalogue-requests.py --batch 1
python3 -B bin/catalogue-requests.py --key water.potable.01
```

Omit both options to list all 1,000. Batch 1 contains 100 starting points, one per group. It favours public benefit, concepts that unlock neighbouring subjects, gaps around existing articles and reuse by human and machine readers. For example, drinking water helps interpret different sources of water. The Eiffel Tower connects construction, engineers and lifts. The web and AI groups support software users. The other nine batches rotate across the same groups. Their order is a proposal for review, independent of evidence strength and live allocation.

Check existing coverage and aliases first. To try one case on an initialized instance, set `OS_PRIVATE_HOME` to its absolute path and point `KEY_FILE` at a private file with request creation rights. The following action writes one request. Reuse its token only for an identical retry by the same actor.

```sh
python3 -B bin/catalogue-requests.py --key water.potable.01 | php bin/console request:create --request-id catalogue-v1.water.potable.01 --key-file "$KEY_FILE"
```

Review the returned answers, gaps and candidate matches. Preserve uncertain or conflicting evidence. Validate ambiguous names and subject identity before sharing any research task. Import by target only after this step. No item authorizes execution or spending.

## Approved knowledge

The repository source is under `knowledges/` at the project root. Use `python3 -IB tools/dev/knowledge.py check` there and follow `tools/dev/knowledge.md`. This installation directory is the exact generated projection.

The [knowledges](knowledges/) directory contains the approved articles. The TSV files above remain the research backlog. Each JSON file contains one published article, its available previous versions and dated public history events. Use the article ID for joins and revision numbers for comparisons. The file name is a reading aid. References point to cited material. Source copies, private evidence, requests and credentials stay outside the repository.

To deliver another reviewed change, use the public projection of the applied decision. Preserve the subject ID, references, related IDs, revision sequence and public history. Include one file per identity. Never regenerate from drafts. Verify the resulting reader output and any affected links before release.

### Prepare a repository delivery

Run these commands from the repository root with a supplied JSON projection from
`v1_public.snapshot` and an explicit authorization file. Keep both inputs outside
Git. The projection must come from the intended source instance at the reviewed
edition. The tool reads the supplied file offline.

```sh
python3 -IB tools/dev/catalogue-delivery.py --snapshot /tmp/v1_public.snapshot --allow /tmp/catalogue-allow.json
python3 -IB tools/dev/catalogue-delivery.py --snapshot /tmp/v1_public.snapshot --allow /tmp/catalogue-allow.json --output /tmp/catalogue-candidate.zip
```

The example authorization below uses synthetic identities and an illustrative
hash. Replace them with the reviewed identities and the expected SHA-256 from the
baseline inventory. Include only the identities authorized for this delivery.

```json
{
  "article-aaaaaaaaaaaaaaaaaaaaaaaa": {"action": "upsert", "expected": null},
  "article-bbbbbbbbbbbbbbbbbbbbbbbb": {"action": "withdraw", "expected": "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"},
  "article-cccccccccccccccccccccccc": {"action": "restore", "expected": null}
}
```

For a revision, use `upsert` with the expected hash of the existing article file.
A new revision must advance the revision number and agree with any overlapping
historical versions, including their recorded dates and operations. The
current projection supplies the complete permitted history.

The candidate preserves public fact values as JSON strings, finite numbers,
booleans, or `null` for facts with status `unknown`. Facts must retain their
public citation references. Extra fact fields, including private evidence
fields, cause a delivery conflict.

Use `withdraw` with the reviewed hash when the identity is held locally
and missing from the public projection. That absence includes failed projection
and other holds, so it only takes effect with explicit withdrawal authorization.
Use `restore` for a previously withdrawn identity with a current public
projection and an absent baseline entry. Preserve the earlier review record
when authorizing a restoration. An existing filename is retained on revision.
New or restored entries use the stable identity as their filename.

Preview reports each identity, filename, action, before and after file hashes,
and the SHA-256 of both manifests. A conflict rejects the batch with exit status
2. Legacy overlays, composed articles, incompatible history and unsupported
fields require manual reconciliation. The reader requires a nonempty inventory.

The optional ZIP contains the complete candidate `knowledges/` inventory and
`knowledges.sha256`. Compare its preview baseline hash with the intended intake
tree during review, and verify reader behavior in an isolated installation.
The command preserves the source tree, checks it again before creating the ZIP,
and refuses to replace a different file at the candidate path. Repeating the
same command reuses an identical ZIP. If a process stops before creating it,
retry with the same inputs. A hard interruption can leave a staging file with a `.catalogue-` prefix. Only the exact output path
identifies the completed candidate.

### Installation and updates

Deploy the whole application tree including this directory. Standard instances with the project article read the files automatically. This also applies to an existing installation when the code is updated. No database import or reset is needed. Use a complete release tree when changing the files. A local article with the same ID takes precedence even when withdrawn or unavailable. A local correction tied to an outdated baseline requires reconciliation and stays hidden. The reader cache includes the bundled content.

Run `python3 -IB app/tests/v1-project.py` from the repository root with the application dependencies installed. Check the French wiki search for “montagnes de plus de 4 000 m” and follow the Denali and Mont Whitney links. Use the same checks after an upgrade. Do not copy the development database into a deployment.

### Integrity and local decisions

After an approved file change, run `LC_ALL=C bash -c 'sha256sum *.json > ../knowledges.sha256'` inside `app/catalogue/knowledges/`. Expand the approved candidate and commit the reviewed source, generated files and inventory together. The preparation and readiness checks reject a partial or mixed delivery. The hashes describe the files in the release tree. They do not confer editorial approval.

The founder can use the existing reconsider operation with an article ID, current store version, request ID, reason and published flag. Include a source ID to act on a reference. A restored PHP store holds bundled articles individually. Release each only after reconciling later decisions. A local hold takes precedence over a repository update. Historical citations still require current authorization, so an archived file may contain more revisions than the history page offers.

Candidate ZIP entries have fixed timestamps. Identical inputs produce identical archive bytes across clock changes. A retry preserves an identical file and refuses any different file at that path. For a candidate created with older timestamp behavior, use a fresh destination and compare the member inventory. An article archive excludes the instance's reserved routes and aliases. Retain the matching recovery state separately.
