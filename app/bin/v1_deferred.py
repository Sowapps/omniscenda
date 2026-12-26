"""Facts an author could not establish. Keep the supported article, explain the gap where it belongs."""
from v1_core import require
from v1_note_composition import writing

# Situations and wording are invented. They show levels of guidance, never facts or a template.
EXAMPLES = (
    "Examples of tone, all fictional, never to be copied or cited. "
    "Open brief, place the harbour in its period: « Le port était déjà en activité au XIXe siècle. » "
    "Focused brief, say what the document can date: « Un registre de 1842 mentionne le port en activité. » "
    "Precise brief, separate the register from the opening: « Le registre de 1842 atteste que le port "
    "fonctionnait déjà cette année-là. Il ne précise pas quand il a ouvert. » "
    "Measurements missing: « Les témoignages décrivent une baisse du niveau. Ils ne permettent pas, à eux "
    "seuls, de dire si elle était inhabituelle pour la saison. » "
    "Sources that do not compare: « Les deux études portent sur des zones différentes. On ne peut donc pas "
    "en déduire comment la population a évolué. » ")

AUTHOR = (
    " When a fact is missing, first look for it in other reliable sources: another institution, a study, "
    "a report or a dated press article that states the origin of its figure. An inaccessible site proves "
    "nothing about the fact. If several real attempts fail, do not hold back the supported article. Remove "
    "or narrow whatever depends on the fact. If the reader needs to know, add one natural sentence at the "
    "relevant place that says what can and cannot be concluded. Match its precision to the subject and the "
    "evidence. Never mention searches, sites, errors or this process in the article. "
    "Record each such fact in deferred: section is the exact heading, or empty for the lead, missing names "
    "the fact in French, sources lists the public addresses or PMC identifiers you actually submitted to "
    "os_read for it, at least two different ones, and notice is the exact sentence of the article that "
    "explains the gap. Leave deferred empty when nothing important is missing. Never defer an essential "
    "definition of the subject or use it to avoid a correction you can make. " + EXAMPLES)

REVIEW = (
    " The deferred list gives facts the author sought in several sources without success, with the "
    "sentence that tells the reader. Judge three things: whether the attempts were reasonable, whether "
    "the sentence is accurate, natural and in the right place, and whether the remaining text stands "
    "without the fact. If all three hold, the missing fact is a justified omission. It is not a material "
    "omission and must not appear in corrections, even if an official site might hold it. Require a "
    "correction if the text relies on the missing fact, if the reader is misled, if the subject cannot be "
    "understood without it, or if you opened a source with os_read that states it. Then give that address. "
    "The same applies to a missing fact you notice yourself: ask for it only with a source you opened. "
    "Otherwise ask for a sentence explaining the gap if the reader needs one. Put facts still to be found "
    "in followup, one per line in French. They never block approval. ")


def key(value):
    return " ".join(value.split()).casefold()


def attempted(actions):
    """Map each address or identifier really submitted to its document, whether or not the publisher answered.
    An address that OS never asked, because its site was silent, proves nothing."""
    return {event[field]: event["document"] for event in actions
            if event.get("tool") == "os_read" and isinstance(event.get("document"), str)
            and not (event.get("attempts") and all("site-not-answering" in (row.get("errors") or {}) for row in event["attempts"]))
            for field in ("asked", "requested", "document") if isinstance(event.get(field), str)}


def proven(row, known):
    return set(row["sources"]) <= known.keys() and len({known[source] for source in row["sources"]}) >= 2


def settled(answer, actions):
    """A fact sought in fewer than two sources is not deferred. It stays a limit, in the words of the author. The article does not change."""
    known = attempted(actions)
    moved = [row["missing"] for row in answer.get("deferred", []) if not proven(row, known) and row["missing"].strip()]
    if not moved:
        return answer, []
    return dict(answer, deferred=[row for row in answer["deferred"] if row["missing"] not in moved],
                limits=[*answer["limits"], *(line for line in moved if line not in answer["limits"])]), moved


def check(answer, actions):
    """Verify what can be verified. The reviewers judge relevance and wording."""
    known = attempted(actions)
    texts = {"": answer["lead"]["text"], **{row["heading"]: row["body"]["text"] for row in answer["sections"]}}
    seen = set()
    for row in answer.get("deferred", []):
        writing(row["missing"].strip() and key(row["missing"]) not in seen, "Name each deferred fact once.", 409)
        seen.add(key(row["missing"]))
        writing(row["section"] in texts, "A deferred fact must name an exact section heading.", 409)
        writing(row["notice"].strip() and key(row["notice"]) in key(texts[row["section"]]),
                "The sentence explaining a deferred fact must appear in its section.", 409)
        writing(proven(row, known),
                "A deferred fact needs two different sources really submitted to os_read.", 409)


def open_facts(answer, opinions=()):
    """Private follow-up kept with the approved edition."""
    require(isinstance(answer, dict), "Missing author answer.", 409)
    rows = [dict(section=row["section"], missing=row["missing"], sources=row["sources"])
            for row in answer.get("deferred", [])]
    seen = {key(row["missing"]) for row in rows}
    for opinion in opinions:
        for line in opinion.get("followup", []):
            if line.strip() and key(line) not in seen:
                seen.add(key(line))
                rows.append(dict(section=None, missing=line.strip(), sources=[]))
    return rows
