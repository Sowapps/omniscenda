# Links between knowledges

The [target](../target/links.md) keeps the requests of the operator and what remains.

[The links module](../../../app/bin/v1_links.py) finds in each published text the names of the other knowledges. A model gives once for each title whether it is a proper name and which other names French texts use. A program then finds the passages: exact case for a proper name or an acronym, free first letter for a common noun, the longest name first, never inside a quotation, an existing link or across a cut of the page. The model answers yes or no for each passage, with the first lines of the target. Two passages at most are judged for one target. A refused passage is kept and never asked again.

A link is `[start, end, target]`, two positions in the UTF-8 bytes of one exact text, named by its SHA-256. `links.json` beside the record of the knowledge holds them with the refused passages and the names of the title. An edition holds them in `links/ID.json`. [The reader](../../../app/src/PrivateV1/TextLinks.php) draws them after the layout. It draws a link only when the target has a readable page, so a withdrawn knowledge leaves the plain word. A corrected text loses its own links alone. The forge draws the same links on the pages for GitHub. The Markdown view of the application shows the plain text.

[The linker](../../../app/bin/knowledge_links.py) goes on where it stopped and shows its answers by group. `--propose FILE` keeps them apart for a reading by a person, `--publish FILE` shows them. Links travel in the branch without a new revision. When both instances linked one text, both sets stay, and the first one received wins on a word that both chose. An application without this chapter keeps the file as it is.
