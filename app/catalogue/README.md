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

The [knowledges](knowledges/) directory contains the approved articles. The TSV files above remain the research backlog. Each JSON file contains one published article, its available previous versions and dated public history events. Use the article ID for joins and revision numbers for comparisons. The file name is a reading aid. References point to cited material. Source copies, private evidence, requests and credentials stay outside the repository.

To deliver another reviewed change, use the public projection of the applied decision. Preserve the subject ID, references, related IDs, revision sequence and public history. Include one file per identity. Never regenerate from drafts. Verify the resulting reader output and any affected links before release.

### Installation and updates

Deploy the whole application tree including this directory. Standard instances with the project article read the files automatically. This also applies to an existing installation when the code is updated. No database import or reset is needed. Use a complete release tree when changing the files. A local article with the same ID takes precedence even when withdrawn or unavailable. A local correction tied to an outdated baseline requires reconciliation and stays hidden. The reader cache includes the bundled content.

Run `python3 -IB app/tests/v1-project.py` from the repository root with the application dependencies installed. Check the French wiki search for “montagnes de plus de 4 000 m” and follow the Denali and Mont Whitney links. Use the same checks after an upgrade. Do not copy the development database into a deployment.
