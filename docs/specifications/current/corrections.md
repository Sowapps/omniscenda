# Looking after a published knowledge

The [target](../target/corrections.md) keeps the request and the rules.

## The sheet of a knowledge

K06 gives the sheet of one published knowledge: its numbered sentences, its sources and the requests on it with their decisions. Each French page ends with « Signaler une erreur », which opens it at `/admin/knowledges/{id}`. The list of the acquisitions leads there too.

## Contesting and correcting a sentence

K07 takes one sentence of the edition that the person read, which must be the current one, and 10 to 1,000 characters that say what is wrong. The request joins the queue of the titles and comes before them, because a person waits. It is refused at once when the text changed, when a request on this knowledge is open, when the edition is not French or when it has reviewed translations.

The [service](../../../app/bin/knowledge_service.py) runs [knowledge_correction.py](../../../app/bin/knowledge_correction.py) in its own process. [Two agents](../../../app/bin/v1_correction.py) work there:

| Agent | Receives | Returns | May not |
| --- | --- | --- | --- |
| Correcting writer | The numbered text, the contested sentence, what the person says and the addresses of the cited works. It opens works itself | A verdict, at most six new sentences with their passages, a reason for the person | Change anything that no opened passage states |
| Independent reader | The text, the sentences before and after, the full passages | For each change: proved, complete, consistent. For all: the error is settled | See the thoughts of the writer, or answer from its own knowledge |

Every word that leaves a sentence has its account, however short: the writer names it with the passage that contradicts it, else the program refuses the answer. A figure keeps its place only with the same sign and the same words after it, and one that stands twice in the sentence with all the words that follow it. Anything else said of a figure needs a passage that holds it with this sign. The program checks the answer before the reader sees it, applies it to the exact sentences and compares both editions. A work read again keeps its place among the sources, with the edition that was read. A new work becomes a source of its passage. The links of the sentences that did not move stay, even in a passage that changed. The former edition stays in the history.

The answer of the writer is kept in the private study without the words of any publisher, so that a cut never pays it twice. [What people decided](../../../app/bin/v1_withdrawn.py) stands in `decisions.json` beside the text and travels with it: the digest, the figures and the words of each withdrawn sentence, and the names of the texts that a conflict did not keep. Nothing of it is forgotten, through a completion prepared elsewhere, a conflict or a withdrawal: beyond 200 decisions a new correction is refused. A later completion never receives a withdrawn statement as something to recover. A program refuses a text that brings one back with the same figure or the same words, then an agent reads the new sentences beside the withdrawn ones, found again in the history, and refuses the same statement in other words. This reading takes place only for a text that was corrected, and once for each new edition.

On 28 December 2026, two real trials ran on a private copy. A true altitude contested by a person stayed, with two works that confirm it, in 11 seconds and 24,000 tokens. A false altitude was corrected alone, in 21 seconds and 36,000 tokens, with every other sentence and link unchanged.

## Giving another title

K08 shows what a title would touch before anyone asks for it: the present address and the next one, the knowledges that open this one, the names under which it is still found, and what refuses the title. A title borne by another knowledge is refused, and so is a former title of another one, because its address leads there. « Mont Blanc » and « Mont-Blanc » have one address, so they count as one title everywhere: a request, a rename, a conflict and a new text. Two knowledges that share an address have longer ones that no title can rebuild, so neither is renamed from here. Another name of another knowledge needs a confirmation that both subjects differ. A title with a reviewed translation is refused until both can change together.

K09 puts the rename in the queue, and `knowledge_subjects.py --move` gives the next edition. Its text and its sources stay the same. [PagePaths](../../../app/src/PrivateV1/PagePaths.php) reads the titles of the former editions, so a former address leads to the knowledge on every instance. Another knowledge that takes this title later, here or elsewhere, receives a longer address. One published before 29 December 2026 keeps the address that its readers know, and an address that a site had already given never moves. Before 28 December 2026 a rename lost it. An address that two knowledges had chooses none of them.

## Following the cited pages

[knowledge_sources.py](../../../app/bin/knowledge_sources.py) opens the cited web pages again without any model: 24 pages every two hours, one for each site, between two writings and on a calm host. Two visits a day apart note what is stable: a digest of each paragraph, which one follows which, and the words around each figure that the texts take from the page. So a changed word, a paragraph removed and one added all count. The date of the day, a list of news and the legal notice of the site never do. A later visit that misses something stable, or that gets no page (404 or 410), is confirmed a day later. The words of a page are never kept. A site that does not answer says nothing. The notes stand in `studies/sources.sqlite` beside the instance.

K10 lists the pages that changed or disappeared with every sentence of the passages that cite them, those with a figure that moved first, at `/admin/moved-sources`. A person sends a sentence to a check, which follows the path of a contested sentence. A sentence sent since the change leaves the list, and comes back if the page changes again. On 28 December 2026 the published texts cited 3,390 web pages, so the first two visits of all of them take about 25 days.

## Settling a conflict

K11 gives both texts of each [conflict](exchange.md#the-branch-and-the-editions) sentence by sentence, with a mark on those that stand on one side only, at `/admin/conflicts`. K12 takes the decision, and [knowledge_conflicts.py](../../../app/bin/knowledge_conflicts.py) applies it:

| Decision | Result |
| --- | --- |
| The text that readers see | It stays. The other one leaves the conflicts |
| The text put aside | It becomes the next edition, above both. What readers could open stays in the history |
| Both | The text put aside becomes a knowledge of its own, under a title that nobody bears |

A withdrawn knowledge can come back the same way, and a withdrawal put aside can be applied. The knowledge that stays remembers the text that was not kept, and that memory travels with it. An instance that still holds that text archives it and opens no conflict, and a conflict already open there closes by itself. The files of the text that was not kept stay in the `settled` folder of the knowledges with the decision.

Tests: `app/tests/former-address.php` for the addresses, `app/tests/v1-exchange.py` for the decisions between two instances, `app/tests/office-conflicts.mjs` for both lists, `app/tests/v1-correction.py` for the two agents and the program, `app/tests/v1-sheets.py` for the requests and the service, `app/tests/office-knowledge.mjs` for the screen.
