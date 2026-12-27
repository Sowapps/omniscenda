# Exchange of knowledges between instances

The [target](../target/exchange.md) keeps the requests of the operator and what remains. This chapter describes what the application does now.

## Where knowledges are read

[InstalledCatalogue](../../../app/src/PrivateV1/InstalledCatalogue.php) gives the folder of the knowledges for one visit. It is the edition named by `current` in the knowledge folder, otherwise the catalogue of the release. The knowledge folder is `OS_KNOWLEDGE_HOME`, by default `knowledge` in the parent of the private instance. A site that serves the working folder of the forge, and whose instance has no such folder, reads `app/var/knowledge`. The folder is resolved once a visit, so a reception that ends meanwhile never mixes two editions. A missing, linked or incomplete edition leaves the reader on the release. The records, Markdown copies, layouts, illustrations, marks and the project page all come from this one folder. A cached page belongs to one edition. The knowledge folder never passes through a link, and an edition stays an hour after its replacement for the visits that began on it.

## The branch and the editions

[knowledge_exchange.py](../../../app/bin/knowledge_exchange.py) keeps a bare Git copy of the branch `knowledges` and never writes in the code folder. The branch accepts plain files under `knowledges/` only. Any other path, a link or an executable file refuses the whole reception, in the last commit or in any new one before it. Each knowledge travels with `exchange.json`, which holds its format, origin, revision, place, status and the digest of each file. A knowledge is checked alone. An unreadable one is set aside with its reason, and its last readable edition stays.

An edition is built apart from checked knowledges, compared with the one in use, read in full by [the code that serves the pages](../../../app/bin/check-edition.php), then named in `current` in one operation. Its name comes from what it holds, so that a return to an earlier release never brings an earlier edition back. Every accepted revision stays word for word in the edition that replaces it, whether the next one comes from a release or from the branch: one that changes or omits an earlier revision is set aside. A withdrawal is written in the edition, so no restart and no silence of the branch brings the knowledge back. Only a new publication does. A knowledge missing without a withdrawal, or at a lower revision, stops the change. The highest revision wins between the release, the edition in use and the branch. Indexes and Markdown copies are computed on each side by [the catalogue builder](../../../app/bin/catalogue_tree.py), which moved into the application. The commands of `tools/dev` keep their address.

An accepted knowledge gets a local commit at once. Fields and files that this application does not know stay with their knowledge through a correction. A sending receives first, puts what waits on top of the branch, sends without force and confirms the remote commit. When the branch moved meanwhile, it receives and tries again. An answer lost after the branch accepted the commit is confirmed by the next reception, without a second sending. When both sides corrected one knowledge, or created one title, the first one on the branch is shown. The other leaves the pages, even when a release holds a copy, stays in `conflicts/` and is named in the status with its reason, until a decision.

`start` opens the branch once, from the forge, with every knowledge of the release and its exact address. It refuses when the branch exists. The forge also computes the pages that people browse on GitHub and sends their differences with its knowledges, or alone after it received some made elsewhere. An instance ignores them.

## Acquiring by title

K01, K02 and K03 list, launch or schedule, and stop acquisitions asked by their title. K04 answers when [a title has several meanings](homonyms.md). The screen is `/admin/knowledges`. It says first whether anything can start, then takes the titles and an optional time, then shows the progress, with a known refusal explained in the language of the reader, and the exchanges last. The schedule belongs to the project: whoever holds the operation sees and drives every row. A named supervisor can receive the four operations. Nothing in a request names a source, a claim or a plan. This is the only way to acquire a knowledge, on the forge as in production. The former commands `scripts/dev/revise.py` and `acquire.py` start nothing and send here.

[knowledge_service.py](../../../app/bin/knowledge_service.py) runs as two separate processes. `exchange` alone holds the GitHub key. It receives every hour and when a title asks for it, and sends at the end of a series, after 10 knowledges or 30 minutes. `write` alone holds the login of the model. It runs one title at a time. Each role accepts one process. The page shows whether the writer runs, whether the model client is available, and the last exchange.

Without the writer or the model, the titles wait and nothing starts. A title is taken in one transaction, so a stop asked meanwhile always wins and two processes never take the same one. A stop closes the whole chain, down to the model client in its own session. A quota reached or a login lost during a text puts the title back in the queue instead of refusing it. A run that was cut comes first at the next start, unless its stop was asked. A store held by the site for a moment is waited for. A busy host is tried again before any cost, never taken for a refusal of the title. An accepted text that meets a busy knowledge folder, a full disk or a fault of Git waits two minutes, then twice as long each time up to an hour, and is delivered without a new turn. The page gives the reason meanwhile. A writer or a check that the host kills or cannot start waits the same way, within the same allowance of tokens. Its layout is kept with its cost before the delivery and is paid once. A publication cut before its receipt is completed the same way. A new edition is written to its own file system before it is shown, without flushing the rest of the host. The branch holds knowledges, pages to browse and `knowledges/extensions/`, the place kept for later formats. A correction leaves the page to browse in place until the forge refreshes it. The pages show what the forge itself shows, never an edition that it refused. The branch refuses source and program files, and the address of the remote repository never holds a login. A failed exchange is reported and tried again, without stopping the rest. The sign of life is one small file of the private instance, so the store does not grow with it.

[title_acquisition.py](../../../app/bin/title_acquisition.py) writes the text with [the same code as the forge command](../../../app/bin/study_run.py). A subject of the programme keeps its planned place. For another title, one short turn chooses among the same topics and says whether the subject touches health. A doubt, or a word of the title, is enough to call the second reader, whatever the place chosen. The accepted edition goes through the checks of the handoff and the layout, then enters the local branch once the site has read the whole edition. The tokens shown include the place and the layout.

## Completing a published knowledge

K02 accepts `complete: true` with one exact title and the same optional start time. The title must identify one readable published edition. With `complete` omitted or false, a matching published title is refused before it queues and the response offers completion, unless `meaning` says that another subject is asked. K01 returns the current marks in `toComplete`. The screen shows six marked titles at a time before expanding the list. Only an explicit « Compléter » queues the work, including when a typed title already exists.

The study keeps the published identity, revision and group. It reuses the recorded clinical level, with the title and group rules for releases without that field. The current editorial study supports French originals. The study keeps a private copy of the exact catalogue used for the original and the handoff. It receives the reason for the mark and up to 40 statements with figures missing from the current edition. Those statements are leads for research and independent review. The study receives the same fifteen minutes and 1,500,000 tokens as a new knowledge, with the additional clinical opinion when required.

Before delivery, [the comparison](../../../app/bin/knowledge_losses.py) checks for lost measures, links, sources, figures, title, address and editions. [The illustration reader](../../../app/bin/knowledge_illustration.py) must approve reuse of a visible illustration with its existing image and caption sentences. The layout follows. The site reads the resulting edition before the exchange shows it. A refusal states its cause and leaves the current edition and mark in place. The exchange checks the original again under its lock, retains all prior editions and clears the mark with the accepted replacement. A retry of that delivery reuses the illustration opinion and layout.

Tests: `app/tests/v1-titles.py` for the schedule and the service, `app/tests/v1-completion.py` for completion and refusal with a disposable exchange, `app/tests/office-completion.mjs` for the screen with simulated responses, `app/tests/v1-exchange.py` for the exchange and its faults, `app/tests/v1-exchange-rehearsal.py` for the whole path on private instances.

## Settings

| Variable | Use |
| --- | --- |
| `OS_KNOWLEDGE_HOME` | Knowledge folder, outside the code |
| `OS_KNOWLEDGE_REMOTE` | Address of the repository. Without it the instance only reads |
| `OS_KNOWLEDGE_ORIGIN` | `forge` or `production`, the default |
| `OS_KNOWLEDGE_KEY` | Private key file, given to the exchange process alone |
| `OS_KNOWLEDGE_EXCHANGE` | `off` stops every reception and sending |
| `OS_KNOWLEDGE_AUTHOR_NAME`, `OS_KNOWLEDGE_AUTHOR_EMAIL` | Author of the commits. The default names the instance |

`python3 -IB bin/knowledge_exchange.py start`, `receive`, `send`, `build` and `status` run from the application folder. Exit 1 means that nothing changed, with the reason.

In the [container definition](../../../docker/compose.yaml) both processes belong to one profile, off by default. The key is a secret of the first and the login a volume of the second. The site has neither. The start of the site runs `build` beside it, without waiting, so that the knowledges of a new release join those already received.

An instance without the exchange reads the catalogue of its release only. [release-knowledges.py](../../../tools/dev/release-knowledges.py) puts the present edition of the forge into the catalogue and into the reference of a checkout, with its links, layouts, images and marks. It refuses a knowledge that disappears, an accepted revision that changes, and a source or a figure that a reader would lose. It reads the reference back and compares the catalogue that it gives.

## Several writings, chosen by OS

[The service](../../../app/bin/knowledge_service.py) follows each writing apart. One begins when a title waits, unless the load reaches the number of processors. Another one joins it after a minute if [the host and the quota](../../../app/bin/host_room.py) allow it: a load under half of the processors, 900 MiB free, a disk that holds nobody up more than a quarter of the time, and 5 percent of the shortest quota window for each writing at work. No setting holds a number. A stop or a cut closes one writing with everything that it started and leaves the others. The sign of life counts the writings at work.

A title also receives its other names. They are published with it and compared with the names of the published knowledges before the writing, and again at the acceptance, so that one subject asked under two names gives one knowledge even when both are written together.

When nothing is at work any more, the service looks for [links](links.md) in the present edition. An edition already read is not read again, and a missing quota leaves the links for later.

On the forge [one command](../../../scripts/dev/knowledges.py) adds titles to the queue and shows it. OS runs there from `app/var/forge-os`, apart from the session of the supervisor, and the supervisor launcher starts it again after a cut unless it was stopped on purpose.
