# Editorial rules

These rules apply to every knowledge that OS writes. They are written once in `app/bin/v1_rules.py`. A test keeps this page identical.

## What a reader judges

From prompt version 16, R7 also includes the [shared check](terminology.md#shared-check). Apply it to the supplied wording. An absent optional variant alone is not a defect.

An independent reader answers each rule with yes or no and a reason. A refusal names the broken rule, the place and the remedy. An idea that breaks no rule is kept for later and never blocks.

| Rule | Requirement |
| --- | --- |
| R1 | Every statement says what its cited passages say, for the same people, period, place and conditions. |
| R2 | A disputed statement, a recommendation or a finding of a single source names that source, with its year when it matters. |
| R3 | No sentence gives a general reader a false impression, by its wording, its order or what it leaves out nearby. |
| R4 | The essential aspects of the subject are explained. A commissioned aspect that cannot be supported is stated as a gap. |
| R5 | Uncertainty, limits and the scope of each study are stated without exaggeration. |
| R6 | The sources suit what they support and are independent. Each assessment is fair and names a less reliable source as such. |
| R7 | The French is natural, precise and understandable. Each heading announces its section. |

For an addition to a published edition:

| Rule | Requirement |
| --- | --- |
| R8 | The addition agrees with the original edition and does not repeat it. |

For a clinical subject, with a second independent reader:

| Rule | Requirement |
| --- | --- |
| R9 | The text informs and never gives personal advice or reassurance about a symptom. |
| R10 | Every threshold, grade, delay, dose, indication, test choice or conduct is stated by a recognized source, with its source, year and population. |

## What the validator checks

The validator is a program. It uses the recorded text, sources and answers only, without a model, the network or the clock. The same text and answers always give the same decision. One broken rule is enough to refuse.

| Rule | Requirement |
| --- | --- |
| P1 | Every part cites passages that OS opened, and only those. |
| P2 | Every figure of a part occurs in the passages that part cites. |
| P3 | At least two independent works are cited, one of them primary. |
| P4 | The introduction and the sections have the expected structure, without repetition. |
| P5 | Every missing fact kept for later was sought in two different sources and its sentence is in the text. |
| P6 | A clinical text cites at least one recognized work. |
| P7 | Each reader received every cited passage unchanged. |
| P8 | Each reader answered every rule, every part, every source and every earlier request. |
| P9 | Every refused rule has a request that names it, and no request remains. |

For P2, a unit conversion written right after the figure of its source, such as « 300 pieds (91 m) », is recalculated by the program and accepted when it is right. Rules P1 to P6 are also checked before any reading. A defect goes straight back to the author.

## The path of a text

1. The author writes, with these rules, then [challenges its own text](../skills/self-review/SKILL.md) and submits its draft to the program during the same turn.
2. The program checks P1 to P6.
3. The reader answers the rules. A second one does so for a clinical subject. They never see each other's answers.
4. OS draws the decision from the answers. A request sends the text back to its author, who receives rules R1 to R10 that apply and P1 to P6, corrects only what is named and answers each request.
5. A corrected text is read once more. Only an error, an unsupported statement, an unsatisfied request or a new defect can still block.
6. The validator checks P1 to P9 on the exact text. Its approval is recomputed at publication. If the text breaks one of the rules P1 to P6, it goes back to the author at step 4 with that rule.

A program can prove that a figure is in its source. It cannot tell that a true sentence misleads. That is why a reader stays, and why a clinical text has two.
