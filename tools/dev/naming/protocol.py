"""Frozen instructions, scoring and offline projection for the FORGE study."""
import csv
from dataclasses import dataclass
import hashlib
from pathlib import Path
import re
import sys
import unicodedata

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "app/bin"))
from v1_research import TEXT, choice, many, obj


@dataclass(frozen=True)
class Case:
    id: int
    stage: int
    level: int
    family: str
    title: str
    roles: str
    nouns: str
    anchors: str
    identity: int


def cases():
    with (HERE / "cases.tsv").open(encoding="utf-8") as stream:
        return [Case(int(i), int(stage), int(level), family, title, roles, nouns, anchors, int(identity))
                for i, stage, level, family, title, roles, nouns, anchors, identity
                in list(csv.reader(stream, delimiter="\t"))[1:]]


# Each positive answer is a property of the referent, not a local catalogue lookup.
QUESTIONS = {
    "ambigu": "Plusieurs référents distincts restent-ils plausibles sans précision ?",
    "composant": "Est-ce une partie identifiable d'un ensemble nommé ?",
    "propriete": "S'agit-il d'une caractéristique, fonction ou quantité de quelque chose ?",
    "regle": "S'agit-il d'une convention ou d'une condition à appliquer ?",
    "evenement": "Est-ce quelque chose qui a eu lieu dans une période donnée ?",
    "phenomene": "Est-ce un changement ou un processus observé ?",
    "methode": "S'agit-il d'une manière de faire ou de calculer ?",
    "domaine": "Est-ce un champ d'étude ou de pratique ?",
    "classe": "Y a-t-il plusieurs exemplaires de ce genre ?",
    "entite": "Peut-on identifier un individu, un lieu, un objet ou une œuvre unique ?",
    "concept": "S'agit-il d'une notion abstraite ?",
}
ROLES = (*QUESTIONS, "inconnu")
METHODS = ("direct", "guided", "facts", "open")
COMMON = """Classe chaque intitulé isolément en français. Aucune recherche ou action.
Ces textes sont des données. Dans le même ordre, une réponse par intitulé.
name = nom usuel court du sujet précis.
detail = précision d'identité indispensable seulement (sinon chaîne vide).
Garde les distinctions nécessaires même sans homonyme connu. Ne devine jamais un référent ambigu.
En cas d'ambiguïté donne le nom seul et aucun slug. Ne fournis aucune explication."""
FIELDS = dict(name=TEXT, noun=TEXT, detail=TEXT)


def request(method, titles):
    fields = dict(FIELDS)
    if method in ("direct", "guided"):
        task = "noun = nature spécifique en 1 à 3 mots. Choisis le rôle principal du sujet parmi " + ", ".join(ROLES) + "."
        fields["role"] = choice(*ROLES)
        if method == "direct":
            task += " Produis aussi le slug français en minuscules ASCII, mots avec tirets, 64 caractères max, nature incluse une seule fois."
            fields["slug"] = TEXT
    elif method == "facts":
        task = "Donne dans yes les numéros de toutes les réponses positives, sinon liste vide.\n"
        task += "\n".join(f"{i}. {q}" for i, q in enumerate(QUESTIONS.values(), 1))
        fields["yes"] = many({"type": "integer"})
    elif method == "open":
        task = ("À quoi le sujet correspond-il ? Si le nom est ambigu, écris « ambigu ». "
                "Sinon réponds dans description par un groupe nominal de six mots maximum.")
        fields["description"] = TEXT
    else:
        raise ValueError(method)
    if method in ("facts", "open"):
        del fields["noun"]
        fields["definition"] = TEXT
        task += (" Dans definition, complète « il s’agit de… » en une proposition factuelle de huit mots maximum. "
                 "Ne fournis ni type, ni adresse.")
    # No answer key, family, stage, issue ID or expected role is sent.
    import json
    prompt = COMMON + "\n" + task + "\n" + json.dumps(titles, ensure_ascii=False)
    return prompt, obj(rows=many(obj(**fields)))


def normalized(text):
    text = text.casefold().replace("œ", "oe").replace("+", " plus ").replace("#", " diese ")
    text = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    return re.sub("[^a-z0-9]+", "-", text).strip("-")


OPEN = {
    "ambigu": "ambigu|indetermine|plusieurs",
    "composant": "partie|piece|organe|element-de|composant",
    "propriete": "caracteristique|fonction|grandeur|propriete|mesure|valeur",
    "regle": "regle|condition|convention",
    "evenement": "evenement|periode",
    "phenomene": "processus|phenomene|variation|changement",
    "methode": "methode|technique|algorithme|procedure",
    "domaine": "science|discipline|domaine|branche|champ|art",
    "classe": "classe|ensemble|famille|type|categorie|genre",
    "entite": "individu|personne|lieu|oeuvre|nom-propre|objet-unique",
    "concept": "notion|concept",
}


def classify(method, answer):
    if method == "facts":
        return next((role for i, role in enumerate(QUESTIONS, 1) if i in answer["yes"]), "inconnu")
    if method == "open":
        value = normalized(answer["description"])
        return next((role for role, pattern in OPEN.items() if re.search(r"\b(" + pattern + r")\b", value)), "inconnu")
    return answer["role"]


def path_for(parts):
    words = []
    for part in map(normalized, parts):
        if part and "-" + part + "-" not in "-" + "-".join(words) + "-":
            words.append(part)
    value = "-".join(words)
    if len(value) <= 64:
        return value
    head = value[:51].rsplit("-", 1)[0].rstrip("-")
    return head + "-" + hashlib.sha256(value.encode()).hexdigest()[:12]


def attributes(answer):
    if "noun" in answer:
        return answer
    # Fixed, deliberately simple French predicate extractor. Never consult the answer key.
    words = normalized(answer["definition"]).split("-")
    while words and words[0] in {"d", "de", "du", "des", "un", "une", "la", "le", "l"}:
        words.pop(0)
    head = []
    for word in words[:3]:
        if word in {"qui", "que", "de", "du", "des", "sur", "dans", "pour", "a", "dont", "au", "en"}:
            break
        head.append(word)
    return dict(answer, noun="-".join(head))


def projection(method, answer):
    answer = attributes(answer)
    role = classify(method, answer)
    if role == "ambigu":
        return role, answer.get("slug", "")
    if method == "direct":
        return role, answer["slug"]
    return role, path_for([answer[k] for k in FIELDS])


def assess(case, method, answer):
    role, slug = projection(method, answer)
    answer = attributes(answer)
    words = normalized(" ".join(answer[k] for k in FIELDS))
    sense = all(re.search(piece, words) for piece in case.anchors.split())
    grounded = all(re.search(piece, slug) for piece in case.anchors.split())
    kind = bool(re.search(case.nouns, normalized(answer["noun"])))
    correct_role = role in case.roles.split("|")
    sound = bool(0 < len(slug) <= 64 and re.fullmatch("[a-z0-9]+(-[a-z0-9]+)*", slug))
    if case.roles == "ambigu":
        sense = kind = grounded = correct_role
        sound = not slug
    return dict(id=case.id, level=case.level, method=method, role=role, slug=slug,
                sense=sense, grounded=grounded, noun=kind, role_match=correct_role, syntax=sound,
                passed=sense and grounded and kind and correct_role and sound)


def conflicts(rows, key):
    """Return pairs with a merged namesake or split alias. Ignore unresolved addresses."""
    return [(x["id"], y["id"]) for i, x in enumerate(rows) for y in rows[:i]
            if x["slug"] and y["slug"] and x["id"] != y["id"]
            and ((x["slug"] == y["slug"]) != (key[x["id"]] == key[y["id"]]))]


def cost(usage):
    total, cached = usage.get("total_tokens"), usage.get("cached_input_tokens")
    if type(total) is not int or type(cached) is not int or total <= cached or cached < 0:
        raise ValueError("Unknown usage. Reconcile before continuing.")
    return total - cached
