"""The editorial rules, written once. Readers judge the meaning. A program validates that every rule was answered and respected."""
from pathlib import Path

from v1_core import digest, require
from v1_note_composition import WritingDefect

METHOD = 10  # First prompt version under these rules. Earlier ledgers keep their two recorded opinions.
PROMPT = 16  # Current prompt version. 11 gives the correcting author the rules, 12 its own critical review and an answer to each request,
             # 13 closes a turn with a draft already checked and allows verified unit conversions,
             # 14 sends a correction and a later reading only the works of the parts concerned,
             # 15 asks for sources that suit the kind of subject and welcomes a hypothesis that is named as one.
             # 16 adds the shared terminology check to R7 for both sides of the review.
SKILL = Path(__file__).resolve().parents[1] / "skills/self-review/SKILL.md"

# Meaning. Only a reader can judge it.
READING = {
    "R1": "Every statement says what its cited passages say, for the same people, period, place and conditions.",
    "R2": "A disputed statement, a recommendation or a finding of a single source names that source, with its year when it matters.",
    "R3": "No sentence gives a general reader a false impression, by its wording, its order or what it leaves out nearby.",
    "R4": "The essential aspects of the subject are explained. A commissioned aspect that cannot be supported is stated as a gap.",
    "R5": "Uncertainty, limits and the scope of each study are stated without exaggeration.",
    "R6": "The sources suit what they support and are independent. Each assessment is fair and names a less reliable source as such.",
    "R7": "The French is natural, precise and understandable. Each heading announces its section.",
}
# The same rules from version 15 on. A reading already begun keeps the words it was asked with.
SUITED = {
    "R2": "A disputed statement, an unsettled hypothesis or theory, a legend, a recommendation or a finding of a single source is presented as what it is and names who holds it, "
          "with the year when it matters. Presented that way, it is welcome.",
    "R6": "The sources suit the kind of subject and what they support, and are independent. A site for the general public suits a dish, a place, a craft or a tradition: outside "
          "science and health no scientific work is required. A copy of another page or an advertisement proves nothing. Each assessment is fair, says why the source is "
          "convincing here and names a less reliable one as such.",
}
PROOFS = (
    "What proves a statement depends on the subject. Every text rests on at least two independent and convincing sources, one of them primary. In science, primary is a study, "
    "its data or the body that established them. For a dish, a craft, a place, a work or a tradition, primary is whoever knows it directly, such as a cook, a trade body, a producer, "
    "a museum, a town or an archive, and a serious site for the general public is a good source: no scientific work is needed. A page that copies another one proves nothing more, "
    "and an advertisement never proves the merits of what it sells. In each assessment say why the source is convincing for this subject. A relevant hypothesis, an unsettled "
    "theory, a legend or a disputed origin has its place when the sentence says that it is one and who holds it. Never present it as established. ")
TERMINOLOGY = ("Use the established term for this sense in each language. Keep established borrowings. "
               "Reject a literal rendering that changes the meaning. Separate deliberate reuse from missing evidence. "
               "Judge supplied wording only. A missing optional variant alone is not a defect.")
REVISION = {"R8": "The addition agrees with the original edition and does not repeat it."}
SUBJECT = {"R11": "The text treats the subject stated in meaning, and no homonym of its title."}
CLINICAL = {
    "R9": "The text informs and never gives personal advice or reassurance about a symptom.",
    "R10": "Every threshold, grade, delay, dose, indication, test choice or conduct is stated by a recognized source, with its source, year and population.",
}
# Form and evidence. The same text always receives the same answer.
PROGRAM = {
    "P1": "Every part cites passages that OS opened, and only those.",
    "P2": "Every figure of a part occurs in the passages that part cites.",
    "P3": "At least two independent works are cited, one of them primary.",
    "P4": "The introduction and the sections have the expected structure, without repetition.",
    "P5": "Every missing fact kept for later was sought in two different sources and its sentence is in the text.",
    "P6": "A clinical text cites at least one recognized work.",
    "P7": "Each reader received every cited passage unchanged.",
    "P8": "Each reader answered every rule, every part, every source and every earlier request.",
    "P9": "Every refused rule has a request that names it, and no request remains.",
}
TEXT = ("P1", "P2", "P3", "P4", "P5", "P6")  # What an author can correct.


def reading(view, original, version=PROMPT):
    """The rules a reader must answer for this text."""
    rules = {**READING, **(SUITED if version >= 15 else {}), **(REVISION if original is not None else {}), **(CLINICAL if view.get("clinical") else {}), **(SUBJECT if view.get("meaning") else {})}
    if version >= 16:
        rules["R7"] += " " + TERMINOLOGY
    return rules


def writing_rules(view, original, version=PROMPT):
    """What a correcting author must respect, word for word. P7 to P9 concern the readers."""
    return {**reading(view, original, version), **{name: PROGRAM[name] for name in TEXT}}


def self_review():
    """Plain text that any client can follow. OS supplies it, whatever skills the client itself has."""
    return SKILL.read_text(encoding="utf-8").partition("\n---\n")[2].strip()


def opening():
    """The method of a new ledger. A ledger keeps the one it was opened with."""
    return METHOD


def readers(state):
    """One reader. A second independent one for a clinical subject, recorded under the validator role."""
    return ("reviewer", "validator") if state.get("clinical") else ("reviewer",)


def decided(reply):
    """The reader answers and requests. The program draws the decision."""
    return dict(reply, decision="revise" if reply["corrections"] else "approve")


def gap(reply, asked):
    """Name what is missing or contradictory in an opinion. None when it can be used.

    asked gives the exact names a reader had to answer: rules, parts, sources and earlier requests.
    """
    refused = {name for name, row in reply["rules"].items() if row["respected"] == "no"}
    named = {row["rule"] for row in reply["corrections"]}
    unresolved = [name for name, answer in reply.get("earlier", {}).items() if answer == "unresolved"]
    if any(set(reply.get(kind, {})) != set(asked[kind]) for kind in ("parts", "sources", "earlier")):
        return "Answer every part, every source and every earlier request, and nothing else."
    if set(reply["rules"]) != set(asked["rules"]) or not all(row["reason"].strip() for row in reply["rules"].values()):
        return "Answer every rule with its reason."
    if refused - named:
        return "A refused rule needs a request."
    if not all(row["request"].strip() for row in reply["corrections"]):
        return "Write each request."
    if unresolved and not reply["corrections"]:
        return "An earlier request left unresolved needs a request."
    if not reply["corrections"] and not all(
            v.strip() for v in [*reply["parts"].values(), *reply["sources"].values(), reply["coverage"]]):
        return "Judge every part and every source."
    return None


def defect(report):
    """Every broken rule its author can correct, with its wording. None when the text itself is in order."""
    return " / ".join(f'{name}: {PROGRAM[name]} {report["results"][name]}' for name in TEXT if report["results"][name]) or None


def validate(checks, opinions, asked):
    """The validator. It reads recorded data only, so it always returns the same decision for the same text and answers.

    checks maps P1 to P7 to a callable that raises a WritingDefect. opinions maps each reader to its reply,
    asked maps each reader to the names it had to answer.
    """
    results = {}
    for name in ("P1", "P2", "P3", "P4", "P5", "P6", "P7"):
        try:
            checks[name]()
            results[name] = ""
        except WritingDefect as exc:
            results[name] = str(exc)
    results["P8"] = " / ".join(f"{role}: {reason}" for role, reply in opinions.items() if (reason := gap(reply, asked[role])))
    left = [f'{role}: {row["rule"]}' for role, reply in opinions.items() for row in reply["corrections"]]
    results["P9"] = "Requests remain. " + " / ".join(left) if left else ""
    require(set(results) == set(PROGRAM), "Incomplete validation.", 409)
    report = dict(method=METHOD, results=results, readers={role: digest(reply) for role, reply in opinions.items()},
                  decision="refuse" if any(results.values()) else "approve")
    return dict(report, digest=digest(report))
