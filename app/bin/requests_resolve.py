"""Resolve a knowledge request against one authorized visitor snapshot."""

from collections import Counter
from copy import deepcopy
from fractions import Fraction
import re
import unicodedata


FACT_LABELS = {
    "birth_date": ("birth date", "date of birth", "born", "date de naissance", "naissance"),
    "birth_place": ("birthplace", "birth place", "place of birth", "lieu de naissance"),
    "death_date": ("death date", "date of death", "died", "date de deces", "deces"),
    "release_date": ("release date", "date of release", "date de sortie", "date de parution"),
    "inventory_number": ("inventory number", "numero d inventaire"),
    "height": ("height", "hauteur"),
}

MEASURE_LABELS = {
    "length": ("length", "total length", "overall length", "longueur", "longueur totale"),
    "elevation": ("elevation", "altitude"),
    "maximum_depth": ("maximum depth", "max depth", "max. depth", "profondeur maximale",
                      "profondeur maximum", "profondeur max", "profondeur max."),
}
MEASURE_KEYS = {label: key for key, labels in MEASURE_LABELS.items() for label in labels}
MEASURE_PREFIX = re.compile(
    r"^(" + "|".join(re.escape(label) for label in sorted(MEASURE_KEYS, key=len, reverse=True))
    + r")(?= |$)"
)
MEASURE_SCOPE = re.compile(
    r" (?:at|as of|under|when|if|with|without|in|on|since|during|before|after|above|below|including|excluding|"
    r"au|aux|a|lorsque|lorsqu|quand|si|en|sur|depuis|pendant|avant|apres|avec|sans|hors) (?=\S)"
)
MEASURE_SUBJECT_TYPES = {
    "fleuve": {"fleuve", "river"},
    "riviere": {"riviere", "river"},
    "river": {"fleuve", "riviere", "river", "cours d eau"},
    "cours d eau": {"fleuve", "riviere", "river", "cours d eau"},
    "lac": {"lac", "lake"},
    "lake": {"lac", "lake"},
    "montagne": {"montagne", "mountain"},
    "mountain": {"montagne", "mountain"},
    "pont": {"pont", "bridge"},
    "bridge": {"pont", "bridge"},
    "tunnel": {"tunnel"},
}
MEASURE_UNITS = {
    "m": (1, ("m", "metre", "metres", "meter", "meters")),
    "km": (1000, ("km", "kilometre", "kilometres", "kilometer", "kilometers")),
    "ft": (Fraction("0.3048"), ("ft", "foot", "feet", "pied", "pieds")),
    "mi": (Fraction("1609.344"), ("mi", "mile", "miles")),
}
UNIT_KEYS = {alias: key for key, (_, aliases) in MEASURE_UNITS.items() for alias in aliases}
UNIT_PATTERN = "|".join(UNIT_KEYS)
LABEL_UNIT = re.compile(r" (?:en|in) (" + UNIT_PATTERN + r")$| *\((" + UNIT_PATTERN + r")\)$")
MEASURE_VALUE = re.compile(
    r"([+-]?(?:[0-9]+|[0-9]{1,3}(?: [0-9]{3})+)(?:[.,][0-9]+)?) *(" + UNIT_PATTERN + r")?"
)

RELATION_LABELS = {
    "is_a": (),
    "has_subtype": (),
    "instance_of": (),
    "has_instance": (),
    "part_of": (),
    "has_part": (),
    "uses": (),
    "used_by": (),
    "located_in": ("location", "localisation"),
    "location_of": (),
    "took_part_in": (),
    "had_participant": ("participants", "participant"),
    "about": (),
    "subject_of": (),
    "created_by": ("creator", "createur", "cree par"),
    "created": (),
    "occurred_on": (),
    "date_of_occurrence": (),
    "includes": (),
    "included_in": (),
    "performed_by": ("performer", "interprete", "interprete par"),
    "performed": (),
    "recorded_as": (),
    "recording_of": (),
    "issued_on": (),
    "date_of_issue": (),
    "member_of": ("group membership", "membre de"),
    "has_member": ("members", "membres"),
    "related_to": ("relations", "related subjects", "sujets lies"),
}

QUESTIONS = tuple(
    (re.compile(pattern), predicate)
    for pattern, predicate in (
        (r"when was (.+) born", "birth date"),
        (r"where was (.+) born", "birthplace"),
        (r"when did (.+) die", "death date"),
        (r"when was (.+) released", "release date"),
        (r"where is (.+?) located", "located in"),
        (r"how tall is (.+)", "height"),
        (r"qui a cree (.+)", "created by"),
        (r"who created (.+)", "created by"),
        (r"who performed (.+)", "performed by"),
        (r"qui a interprete (.+)", "performed by"),
        (r"where is (.+)", "located in"),
        (r"ou (?:se trouve|est situee?) (.+)", "located in"),
        (r"ou est nee? (.+)", "birthplace"),
        (r"ou (.+) est nee?", "birthplace"),
        (r"quand est ne[e]? (.+)", "birth date"),
        (r"quand (.+) est ne[e]?", "birth date"),
        (r"(?:qui est|qu est ce que|who is|what is) (.+)", ""),
    )
)
QUESTION_PREFIX = re.compile(
    r"^(?:what (?:is|are)|which (?:is|are)|quel(?:le)?s? (?:est|sont)|"
    r"donne moi|give me) "
)
DETERMINER = re.compile(r"^(?:the|le|la|les|l) ")
VERIFY_PREFIX = re.compile(
    r"^(?:(?:please )?(?:verify|confirm|corroborate|fact check|prove|verifie[zr]?|confirme[zr]?|"
    r"corrobore[zr]?|prouve[zr]?|can you verify|peux tu verifier) (?:that |que )?|"
    r"independent verification of |(?:verification|preuve) independante (?:de |d ))"
)
VERIFY_SUFFIX = re.compile(
    r" (?:with|using|by|avec|par|and|et) (?:an? |une? |des )?"
    r"(?:independent (?:source|evidence|proof|verification)s?|second source|"
    r"(?:source|preuve|verification)s? independante?s?|(?:seconde|deuxieme) source)$"
)
VERIFY_SIGNAL = re.compile(
    r"\b(?:independent(?:ly)?|independant(?:e|es|s)?|independamment|"
    r"verification|verifier|verifie|verify|corroborate|corroboration|"
    r"second source|(?:seconde|deuxieme) source|fact check|prove|prouver)\b"
)
VERIFICATION_USES = {
    "independent verification", "independent corroboration", "verification independante", "preuve independante",
}


def _fold(text):
    folded = unicodedata.normalize("NFKD", text.casefold())
    folded = folded.replace("œ", "oe").replace("æ", "ae")
    return "".join(char for char in folded if not unicodedata.combining(char))


def _normalize(text):
    # A trailing sign can distinguish article titles such as C, C++ and C#.
    return " ".join(re.findall(r"[^\W_]+(?:[+#]+(?=\W|$))?", _fold(text)))


def _measure_text(text):
    # Keep punctuation that can be significant in a condition, amount or date.
    return " ".join(_fold(text).replace("’", "'").replace("'", " ").replace("−", "-").split())


def _measurement(predicate):
    match = MEASURE_PREFIX.match(predicate)
    if not match:
        return None
    scope = predicate[match.end():].strip()
    if scope in ("a pleine capacite", "lorsqu il est a pleine capacite", "when it is at full capacity"):
        scope = "at full capacity"
    return MEASURE_KEYS[match.group(1)], scope


def _one_edit(left, right):
    """Allow one insertion, deletion, substitution, or adjacent transposition."""
    if abs(len(left) - len(right)) > 1:
        return False
    if len(left) > len(right):
        left, right = right, left
    for index, (first, second) in enumerate(zip(left, right)):
        if first == second:
            continue
        if len(left) < len(right):
            return left[index:] == right[index + 1:]
        return left[index + 1:] == right[index + 1:] or (
            left[index:index + 2] == right[index:index + 2][::-1]
            and left[index + 2:] == right[index + 2:]
        )
    return True


def _near_title(query, title):
    left, right = query.split(), title.split()
    if len(left) != len(right):
        return False
    differences = [(first, second) for first, second in zip(left, right) if first != second]
    return len(differences) == 1 and any(
        min(len(first), len(second)) >= 4
        and first.isalpha() and second.isalpha() and _one_edit(first, second)
        for first, second in differences
    )


def _rows(container, key):
    values = container.get(key)
    return [value for value in values if isinstance(value, dict)] if isinstance(values, list) else []


def _catalogue(pages):
    candidates = []
    for page in pages:
        if not isinstance(page, dict):
            continue
        # A field is asked only when it is there: any other one opens the text of the knowledge.
        article = page["technical"] if "technical" in page else page
        if not isinstance(article, dict):
            continue
        fields = ("id", "title", "type", "slug", "lang")
        if not all(isinstance(article.get(key), str) and article[key] for key in fields):
            continue
        revision = article.get("revision")
        if type(revision) is not int or revision < 1:
            continue
        url = page.get("url")
        if not isinstance(url, str) or not re.fullmatch(r"/(?:fr|en)/wiki/[^/?#\s\\]+", url):
            url = None
        candidates.append(article | {"url": url})

    counts = Counter(article["id"] for article in candidates)
    return {
        article["id"]: article
        for article in sorted(candidates, key=lambda row: row["id"])
        if counts[article["id"]] == 1
    }


def _subjects(subject, catalogue, context, *, fuzzy=True):
    selected = context.get("subjectId")
    subject_type = _normalize(context.get("subjectType", ""))
    articles = [
        article for article in catalogue.values()
        if not subject_type or _normalize(article["type"]) == subject_type
    ]
    if not subject:
        return [article for article in articles if article["id"] == selected]
    # Stable IDs are exact selectors. Text names can refer to several subjects.
    choices = [article for article in articles if _normalize(article["id"]) == subject]
    if not choices:
        choices = [
            article for article in articles
            if subject in (_normalize(article["title"]), _normalize(article["slug"]))
        ]
    if not choices and fuzzy:
        choices = [article for article in articles if _near_title(subject, _normalize(article["title"]))]
    return [article for article in choices if selected is None or article["id"] == selected]


def _measure_subjects(name, catalogue, context, *, fuzzy=True):
    normalized = _normalize(name)
    if not normalized:
        return []
    subject = DETERMINER.sub("", normalized)
    for candidate in dict.fromkeys((normalized, subject)):
        direct = _subjects(candidate, catalogue, context, fuzzy=False)
        if direct:
            return direct
    described = {}
    for descriptor, compatible in MEASURE_SUBJECT_TYPES.items():
        reduced = []
        if subject.startswith(descriptor + " "):
            reduced.append(subject[len(descriptor) + 1:])
        if subject.endswith(" " + descriptor):
            reduced.append(subject[:-len(descriptor) - 1])
        for candidate in reduced:
            described.update((article["id"], article) for article in
                             _subjects(candidate, catalogue, context, fuzzy=False)
                             if _normalize(article["type"]) in compatible)
    if described:
        return [described[key] for key in sorted(described)]
    return (_subjects(normalized, catalogue, context) or _subjects(subject, catalogue, context)) if fuzzy else []


def _measure_question(question, explicit_subject, catalogue, context):
    qualifier, comma, rest = question.partition(", ")
    if comma and MEASURE_SCOPE.match(" " + qualifier) and (
            QUESTION_PREFIX.match(rest) or rest.startswith(("how long is ", "how deep is ", "what s "))):
        question = rest
    else:
        qualifier = ""
    words = _predicate(re.sub(r"^what s ", "what is ", question).rstrip("."))
    if explicit_subject:
        return (explicit_subject, " ".join(filter(None, (words, qualifier)))) if _measurement(words) else None
    # A measure's phrasing must not reinterpret a visible title.
    if _subjects(_normalize(question), catalogue, context, fuzzy=False):
        return None

    how_long = re.fullmatch(r"how long is (.+)", words)
    deepest = re.fullmatch(r"how deep is (.+?) at its deepest point(?: (.+))?", words)
    if how_long:
        name, predicate = how_long[1], "length"
    elif deepest:
        name, predicate = deepest[1], "maximum depth"
        if deepest[2]:
            predicate += " " + deepest[2]
    else:
        possessive = re.fullmatch(r"(.+?) s (.+)", words)
        if possessive and _measurement(_predicate(possessive[2])):
            name, predicate = possessive[1], _predicate(possessive[2])
        elif _measurement(words):
            divisions = [
                (words[match.end():], words[:match.start()])
                for match in re.finditer(r" (?:of|de|du|des|d) ", words)
                if not words[:match.start()].endswith(" as")
            ]
            # Try the shortest property first, leaving articles with "of"/"de" intact.
            if not divisions:
                return "", " ".join(filter(None, (words, qualifier)))
            name, predicate = divisions[0]
        else:
            return None
    if qualifier:
        predicate += " " + qualifier

    # Keep an exact name before considering a trailing qualification. Try longer
    # name fragments first, since a scope marker may occur inside a title.
    if _measure_subjects(name, catalogue, context, fuzzy=False):
        return name, predicate
    markers = list(MEASURE_SCOPE.finditer(name))
    for marker in reversed(markers):
        candidate = name[:marker.start()].rstrip(",")
        if _measure_subjects(candidate, catalogue, context, fuzzy=False):
            return candidate, predicate + name[marker.start():]
    if markers:
        marker = markers[0]
        return name[:marker.start()].rstrip(","), predicate + name[marker.start():]
    return name, predicate


def _interpret(text, catalogue, context, subject):
    """Return a subject and an entire predicate, preserving qualifiers in the predicate."""
    if subject:
        return subject, _predicate(text)
    if _subjects(text, catalogue, context, fuzzy=False):
        return text, ""
    for pattern, predicate in QUESTIONS:
        match = pattern.fullmatch(text)
        if match and predicate:
            return match.group(1), predicate

    words = QUESTION_PREFIX.sub("", text)
    possessive = re.fullmatch(r"(.+) s (.+)", words)
    if possessive and _subjects(possessive.group(1), catalogue, context):
        return possessive.group(1), possessive.group(2)
    divisions = [
        (words[match.end():], _predicate(words[:match.start()]))
        for match in re.finditer(r" (?:of|de|du|des|d) ", words)
    ]
    # The longest exact title takes precedence over a suffix shared by another article.
    for candidate, predicate in divisions:
        if _subjects(candidate, catalogue, context, fuzzy=False):
            return candidate, predicate
    for candidate, predicate in reversed(divisions):
        if _subjects(candidate, catalogue, context):
            return candidate, predicate

    for pattern, predicate in QUESTIONS:
        match = pattern.fullmatch(text)
        if match:
            return match.group(1), predicate
    if _subjects(text, catalogue, context):
        return text, ""
    if context.get("subjectId"):
        return "", _predicate(words)
    if possessive and _property_key(possessive.group(2)):
        return possessive.group(1), possessive.group(2)
    for candidate, predicate in reversed(divisions):
        if _property_key(predicate):
            return candidate, predicate
    if divisions:
        return divisions[-1]
    return text, ""


def _predicate(text):
    return DETERMINER.sub("", QUESTION_PREFIX.sub("", text))


def _aliases(groups):
    return {name: key for key, names in groups.items() for name in (key.replace("_", " "), *names)}


FACT_KEYS = _aliases(FACT_LABELS)
RELATION_KEYS = _aliases(RELATION_LABELS)


def _property_key(predicate):
    measure = _measurement(predicate)
    return measure[0] if measure else FACT_KEYS.get(predicate) or RELATION_KEYS.get(predicate)


def _reference(article, locator, *, technical=False):
    url = article["url"]
    return {
        "kind": "wiki",
        "subjectId": article["id"],
        "title": article["title"],
        "revision": article["revision"],
        "url": url + "/technical" if url and technical else url,
        "locator": locator,
    }


def _sources(article, refs):
    if not isinstance(refs, list) or not refs or not all(isinstance(ref, str) for ref in refs):
        return []
    sources = _rows(article, "sources")
    counts = Counter(source.get("id") for source in sources if isinstance(source.get("id"), str))
    index = {
        source["id"]: source for source in sources
        if isinstance(source.get("id"), str) and counts[source["id"]] == 1
        and isinstance(source.get("title"), str) and source["title"]
        and isinstance(source.get("url"), str) and isinstance(source.get("locator"), str)
        and (source["url"] or source["locator"])
    }
    if any(ref not in index for ref in refs):
        return []
    result = []
    for ref in dict.fromkeys(refs):
        source = index[ref]
        reference = _reference(article, source["locator"])
        reference.update(kind="source", sourceId=ref, title=source["title"], url=source["url"] or None)
        if isinstance(source.get("attribution"), str):
            reference["attribution"] = source["attribution"]
        result.append(reference)
    return result


def _answer(part, article, kind, label, value, references):
    return {
        "part": part,
        "kind": kind,
        "subjectId": article["id"],
        "label": label,
        "value": deepcopy(value),
        "revision": article["revision"],
        "references": references,
    }


def _gap(part, kind, query, reason, subject_id=None, *, predicate=None, scope=""):
    gap = {"part": part, "kind": kind, "query": query, "reason": reason, "subjectId": subject_id}
    if predicate:
        gap["predicate"] = predicate
    if scope:
        gap["measurementScope"] = scope
    return gap


def _subject_details(article):
    return {
        "subjectId": article["id"],
        **{key: article[key] for key in ("title", "type", "revision", "url")},
    }


def _fact_matches(article, predicate):
    facts = [row for row in _rows(article, "facts") if row.get("target") is None]
    exact = [row for row in facts if isinstance(row.get("label"), str) and _normalize(row["label"]) == predicate]
    key = FACT_KEYS.get(predicate)
    if key is None or (exact and key != "inventory_number"):
        return exact
    return [
        row for row in facts
        if isinstance(row.get("label"), str) and FACT_KEYS.get(_normalize(row["label"])) == key
    ]


def _parts(article, predicate, *, legacy=False, atomic=False):
    if (
        atomic or not predicate or predicate in FACT_KEYS or predicate in RELATION_KEYS
        or predicate in MEASURE_KEYS
        or _fact_matches(article, predicate)
        or any(
            isinstance(row.get("heading"), str) and _normalize(row["heading"]) == predicate
            for row in _rows(article, "sections")
        )
    ):
        return [predicate]
    parts = re.split(r" (?:and|et) ", predicate)
    normalized = [_predicate(part) for part in parts]
    if _measurement(predicate) and not all(
        part in MEASURE_KEYS or part in FACT_KEYS or part in RELATION_KEYS for part in normalized
    ):
        return [predicate]
    return parts if legacy else normalized


def _quantity(value, label_unit, key):
    if type(value) not in (str, int, float):
        return None
    # Typed JSON numbers may use exponent notation. Text must be a whole
    # scalar measurement, with no prose, interval or conditional expression.
    if isinstance(value, str):
        match = MEASURE_VALUE.fullmatch(_measure_text(value))
        if not match:
            return None
        amount = match[1].replace(" ", "").replace(",", ".")
        value_unit = UNIT_KEYS.get(match[2])
    else:
        amount, value_unit = str(value), None
    if label_unit and value_unit and label_unit != value_unit:
        return None
    unit = value_unit or label_unit
    if not unit:
        return None
    try:
        metres = Fraction(amount) * MEASURE_UNITS[unit][0]
    except ValueError:
        return None
    return metres if metres >= 0 or key == "elevation" else None


def _measure_coverage(part, article, predicate, measure):
    key, scope = measure
    answers, quantities = [], set()
    disputed = False
    for fact in _rows(article, "facts"):
        label = fact.get("label")
        if not isinstance(label, str) or fact.get("target") is not None:
            continue
        label_text = _measure_text(label)
        unit = LABEL_UNIT.search(label_text)
        label_unit = UNIT_KEYS[unit[1] or unit[2]] if unit else None
        if _measurement(label_text[:unit.start()] if unit else label_text) != measure:
            continue
        sources = _sources(article, fact.get("refs"))
        if not sources:
            continue
        status = fact.get("status")
        if status == "disputed":
            disputed = True
        if status not in ("documented", "estimated"):
            continue
        quantity = _quantity(fact.get("value"), label_unit, key)
        if quantity is None:
            continue
        quantities.add(quantity)
        # A free-text reason may qualify the assertion in ways the projection
        # cannot match to the request. Require the scope in the label itself.
        reason = fact.get("reason", "")
        if status == "documented" and isinstance(reason, str) and not reason.strip():
            references = [_reference(article, label, technical=True), *sources]
            answer = _answer(part, article, "fact", label, fact["value"], references)
            answer.update(status=status, reason=reason)
            answers.append(answer)

    conflict = disputed or len(quantities) > 1
    if answers and not conflict:
        return answers, []
    reason = "conflicting_values" if conflict else "value_unavailable"
    return [], [_gap(part, "fact", predicate, reason, article["id"], predicate=key, scope=scope)]


def _coverage(part, article, predicate, catalogue, *, stored_kind=None):
    subject_id = article["id"]
    if not predicate:
        lead = article.get("lead")
        value = {"title": article["title"], "type": article["type"]}
        if isinstance(lead, str) and lead.strip():
            value["lead"] = lead
        return [_answer(part, article, "subject", article["title"], value, [
            _reference(article, article["title"])
        ])], []

    # Stored answers have already resolved the question. A same-named fact
    # must not take precedence over a previously selected relation or section.
    consider_facts = stored_kind in (None, "fact")
    measure = _measurement(predicate) if consider_facts else None
    if measure:
        return _measure_coverage(part, article, predicate, measure)

    facts = _fact_matches(article, predicate) if consider_facts else []
    inventory = FACT_KEYS.get(predicate) == "inventory_number"
    if inventory and not facts:
        return [], [_gap(part, "fact", predicate, "coverage_unavailable", subject_id,
                         predicate="inventory_number")]
    if facts:
        answers = []
        uncertain = False
        for fact in facts:
            status = fact.get("status")
            value = fact.get("value")
            sources = _sources(article, fact.get("refs"))
            if inventory and (status != "documented" or type(value) not in (str, int)
                              or not str(value).strip() or not sources):
                uncertain = True
                continue
            if status not in ("documented", "estimated", "disputed") or type(value) not in (
                str, int, float, bool
            ) or not sources:
                continue
            references = [_reference(article, fact["label"], technical=True), *sources]
            answer = _answer(part, article, "fact", fact["label"], value, references)
            answer.update(status=status, reason=fact.get("reason", ""))
            answers.append(answer)
        gaps = []
        if not answers or uncertain:
            gaps.append(_gap(part, "fact", predicate, "value_unavailable", subject_id,
                             predicate=FACT_KEYS.get(predicate)))
        elif any(answer["status"] == "disputed" for answer in answers) or len({
            (type(answer["value"]), answer["value"]) for answer in answers
        }) > 1:
            gaps.append(_gap(part, "fact", predicate, "conflicting_values", subject_id,
                             predicate=FACT_KEYS.get(predicate)))
        return answers, gaps

    relation = RELATION_KEYS.get(predicate) if stored_kind in (None, "relation") else None
    if relation:
        answers = []
        # Both answers and gaps depend only on edges to readable subjects.
        targets = {
            edge["target"] for edge in _rows(article, "relations")
            if edge.get("kind") == relation and isinstance(edge.get("target"), str)
            and edge["target"] in catalogue
        }
        for target in sorted(targets):
            related = catalogue[target]
            target_value = _subject_details(related)
            answers.append(_answer(part, article, "relation", relation, target_value, [
                _reference(article, relation, technical=True),
                _reference(related, related["title"]),
            ]))
        gaps = [] if answers else [_gap(part, "relation", relation, "edge_unavailable", subject_id,
                                        predicate=relation)]
        return answers, gaps

    answers = []
    for section in _rows(article, "sections"):
        heading, text = section.get("heading"), section.get("text")
        if not isinstance(heading, str) or _normalize(heading) != predicate or not isinstance(text, str):
            continue
        sources = _sources(article, section.get("refs"))
        if sources:
            answers.append(_answer(part, article, "section", heading, text, [
                _reference(article, heading), *sources
            ]))
    kind = "fact" if predicate in FACT_KEYS else "property"
    gaps = [] if answers else [_gap(part, kind, predicate, "coverage_unavailable", subject_id,
                                    predicate=FACT_KEYS.get(predicate))]
    return answers, gaps


def current_answers(pages):
    """Match a stored answer against the current projection, including its citations."""
    catalogue = _catalogue(pages)

    def visible(answer):
        subject = answer.get("subjectId")
        if not isinstance(subject, str) or type(answer.get("part")) is not int:
            return False
        article = catalogue.get(subject)
        label = answer.get("label")
        if not article or not isinstance(label, str):
            return False
        predicate = _normalize(label)
        if answer.get("kind") == "subject":
            predicate = ""
        elif answer.get("kind") == "fact":
            raw = _measure_text(label)
            unit = LABEL_UNIT.search(raw)
            name = raw[:unit.start()] if unit else raw
            if _measurement(name):
                predicate = name
        candidates, _ = _coverage(answer["part"], article, predicate, catalogue, stored_kind=answer.get("kind"))
        for candidate in candidates:
            candidate["revision"] = str(candidate["revision"])
            candidate["reference"] = subject
            if candidate == answer and type(candidate["value"]) is type(answer["value"]):
                return True
        return False

    return visible


def _request_parts(text, catalogue, context):
    if _subjects(_normalize(text), catalogue, context, fuzzy=False):
        yield "", _normalize(text), text
        return
    for sentence in re.split(r"[?!\n]+", text):
        subject = ""
        for question in sentence.split(";"):
            normalized = _normalize(question)
            if not normalized:
                continue
            left, separator, right = question.partition(":")
            if separator:
                subject = _normalize(left)
                normalized = _normalize(right)
            yield subject, normalized, right if separator else question


def valid_subject_choices(choices):
    return isinstance(choices, dict) and all(
        isinstance(key, str) and re.fullmatch(r"[1-9][0-9]*", key)
        and isinstance(value, str) and _normalize(value)
        for key, value in choices.items()
    )


def resolve(payload: dict, articles: list[dict], *, legacy_parts=False, part_positions=None, missing_names=None) -> dict:
    """Return a new receipt from one supplied snapshot, without mutating either argument."""
    fields = ("text", "locale", "context", "intendedUse")
    request = deepcopy({key: payload[key] for key in fields if key in payload})
    text = request.get("text")
    normalized = _normalize(text) if isinstance(text, str) else ""
    result = {
        "status": "invalid", "request": request, "normalizedText": normalized,
        "answers": [], "gaps": [], "choices": [], "references": [],
    }
    context = request.get("context", {})
    if not normalized:
        return {**result, "error": "invalid_text"}
    if "locale" in request and not isinstance(request["locale"], str):
        return {**result, "error": "invalid_locale"}
    if not isinstance(context, dict) or any(
        key in context and (not isinstance(context[key], str) or not _normalize(context[key]))
        for key in ("subjectId", "subjectType")
    ) or any(type(context.get(key, False)) is not bool for key in ("verification", "atomicQuestion")) or (
        not valid_subject_choices(context.get("subjectChoices", {}))
    ):
        return {**result, "error": "invalid_context"}

    catalogue = _catalogue(articles)
    use = request.get("intendedUse")
    verify_request = context.get("verification", False) or (
        isinstance(use, str) and _normalize(use) in VERIFICATION_USES
    )
    atomic = context.get("atomicQuestion", False)
    part = 0
    starts = []
    selections = context.get("subjectChoices", {})
    for question_number, (subject, question, raw) in enumerate(_request_parts(text, catalogue, context), 1):
        if part_positions is not None:
            starts.append(part)
        verification = verify_request or bool(
            VERIFY_PREFIX.match(question) or VERIFY_SIGNAL.search(question)
        )
        query = VERIFY_PREFIX.sub("", VERIFY_SUFFIX.sub("", question))
        if verification and query == question and VERIFY_SIGNAL.search(question):
            part += 1
            result["gaps"].append(_gap(part, "verification", question, "independent_evidence_required"))
            continue

        measure_query = VERIFY_PREFIX.sub("", VERIFY_SUFFIX.sub("", _measure_text(raw).rstrip(".")))
        # A global selection restricts results without changing where the name ends.
        measure_context = {key: value for key, value in context.items() if key != "subjectId"}
        measure_question = _measure_question(measure_query, subject, catalogue, measure_context)
        if measure_question:
            name, predicate = measure_question
            candidates = (_measure_subjects(name, catalogue, measure_context) if name
                          else _subjects("", catalogue, context))
            if context.get("subjectId"):
                candidates = [article for article in candidates if article["id"] == context["subjectId"]]
        else:
            name, predicate = _interpret(query, catalogue, context, subject)
            candidates = _subjects(name, catalogue, context)
        selected = selections.get(str(question_number))
        matches = [article for article in candidates if article["id"] == selected] if selected else candidates
        if len(matches) != 1:
            if candidates:
                part += 1
                result["choices"].extend(
                    {"part": part, "question": question_number, "query": question, **_subject_details(article)}
                    for article in candidates
                )
                result["gaps"].append(_gap(part, "clarification", question, "ambiguous_subject"))
                if verification:
                    result["gaps"].append(_gap(part, "verification", question, "independent_evidence_required"))
                continue
            for property_name in _parts({}, predicate, legacy=legacy_parts, atomic=atomic):
                part += 1
                measure = _measurement(property_name)
                key = (_property_key(property_name) if property_name else "subject") if name else None
                # This provisional identity is unique to one private request part.
                # Never place the free-form label in the shared target index.
                if (not key and name and subject == name and property_name
                        and property_name == question and not selected):
                    key = "explicit_property"
                if missing_names is not None and name:
                    missing_names[part] = _normalize(name)
                if selected or context.get("subjectId"):
                    key = None
                result["gaps"].append(_gap(
                    part, "subject", property_name or name or question, "subject_unresolved", predicate=key,
                    scope=measure[1] if measure else "",
                ))
                if verification:
                    result["gaps"].append(_gap(part, "verification", question, "independent_evidence_required"))
            continue

        article = matches[0]
        for property_name in _parts(article, predicate, legacy=legacy_parts, atomic=atomic):
            part += 1
            answers, gaps = _coverage(part, article, property_name, catalogue)
            if verification and not property_name:
                answers = []
            result["answers"].extend(answers)
            result["gaps"].extend(gaps)
            if verification:
                measure = _measurement(property_name)
                result["gaps"].append(_gap(
                    part, "verification", property_name or question, "independent_evidence_required", article["id"],
                    predicate=_property_key(property_name) if property_name else "subject",
                    scope=measure[1] if measure else "",
                ))

    if part_positions is not None:
        for number, (start, end) in enumerate(zip(starts, starts[1:] + [part]), 1):
            for index in range(start + 1, end + 1):
                part_positions[index] = (number, index - start)
    seen_references = set()
    for answer in result["answers"]:
        for reference in answer["references"]:
            key = tuple(reference.items())
            if key not in seen_references:
                seen_references.add(key)
                result["references"].append(reference)
    if result["choices"]:
        result["status"] = "ambiguous"
    elif not result["answers"]:
        result["status"] = "unresolved"
    elif result["gaps"]:
        result["status"] = "partial"
    else:
        result["status"] = "answered"
    return result
