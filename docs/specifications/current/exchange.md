# Exchange of knowledges between instances

The [target](../target/exchange.md) keeps the requests of the operator and what remains. This chapter describes what the application does now.

## Where knowledges are read

[InstalledCatalogue](../../../app/src/PrivateV1/InstalledCatalogue.php) gives the folder of the knowledges for one visit. It is the edition named by `current` in the knowledge folder, otherwise the catalogue of the release. The knowledge folder is `OS_KNOWLEDGE_HOME`, by default `knowledge` in the parent of the private instance. The folder is resolved once a visit, so a reception that ends meanwhile never mixes two editions. A missing, linked or incomplete edition leaves the reader on the release. The records, Markdown copies, layouts, illustrations, marks and the project page all come from this one folder.

## The branch and the editions

[knowledge_exchange.py](../../../app/bin/knowledge_exchange.py) keeps a bare Git copy of the branch `knowledges` and never writes in the code folder. The branch accepts plain files under `knowledges/` only. Any other path, a link or an executable file refuses the whole reception. Each knowledge travels with `exchange.json`, which holds its format, origin, revision, place, status and the digest of each file. A knowledge is checked alone. An unreadable one is set aside with its reason, and its last readable edition stays.

An edition is built apart from checked knowledges, compared with the one in use, then named in `current` in one operation. A knowledge missing without a withdrawal, or at a lower revision, stops the change. The highest revision wins between the release, the edition in use and the branch. Indexes and Markdown copies are computed on each side by [the catalogue builder](../../../app/bin/catalogue_tree.py), which moved into the application. The commands of `tools/dev` keep their address.

An accepted knowledge gets a local commit at once. A sending receives first, puts what waits on top of the branch, sends without force and confirms the remote commit. When both sides corrected one knowledge, or created one title, the first one on the branch is shown and the other is kept in `conflicts/`.

## Settings

| Variable | Use |
| --- | --- |
| `OS_KNOWLEDGE_HOME` | Knowledge folder, outside the code |
| `OS_KNOWLEDGE_REMOTE` | Address of the repository. Without it the instance only reads |
| `OS_KNOWLEDGE_ORIGIN` | `forge` or `production`, the default |
| `OS_KNOWLEDGE_KEY` | Private key file, read by the exchange process alone |
| `OS_KNOWLEDGE_EXCHANGE` | `off` stops every reception and sending |

`python3 -IB bin/knowledge_exchange.py receive`, `send`, `build` and `status` run from the application folder. Exit 1 means that nothing changed, with the reason.

No instance is bound to a remote repository yet. The forge still delivers through the code branches until the remaining lots land.
