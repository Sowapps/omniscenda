# What a text states of its subject

The [target](../target/facts.md) keeps the request and the rules.

## How they are found

[knowledge_details.py](../../../app/bin/knowledge_details.py) reads the published texts that were never read, the newest first, 20 in a run. For each one, [the collector](../../../app/bin/v1_details.py) receives its numbered sentences and the subjects that it already links to. It answers with the nature of the subject in one to four words, at most 10 figures or dates, the relations, and at most 6 subjects that deserve a knowledge of their own. A program keeps a value only when it stands once, word for word, in the sentence given, and takes the word that qualifies it, such as « environ ». The verifier then sees each finding with its sentence and the one before, and never the instructions of the collector. What it does not confirm is left out.

On 28 December 2026, ten real texts of ten domains gave 64 facts and 5 relations. Each one was read beside its sentence by the supervisor and none was wrong. One text costs about 12,000 tokens for both agents.

## How they are kept

They stand in `details.json` beside the record in the branch, and in `details/ID.json` in an edition. A fact holds the digest of its passage, the place of its value in bytes and its label. A relation holds its passage, its kind and its target, and a missing subject or the nature its passage and its words. A value is whole: a digit, a sign, a thousand, an end of a range, a unit or a scale such as « millions de degrés », a rate such as « par litre » or « au litre », or a ceiling such as « ne dépasse pas » that stands just outside refuses it, when it is collected, when it is received and when it is shown. The file is checked again against the text at each reception. The accepted record, its revision and its history are the same with and without it. Two instances that read the same text keep the fuller reading. A correction keeps what belongs to the passages that did not change, and the text is read again.

The [service](../../../app/bin/knowledge_service.py) looks for them after the links, in the pauses of the queue. A long queue waits for one run only.

## What readers see

[StatedFacts](../../../app/src/PrivateV1/StatedFacts.php) gives them to the pages during their preparation. The page ends with « Repères », with its entry in the contents, and each related subject says what it is for this one. A value has the sources of its passage. The type of a record that had none is the nature that its text gives. The search, the technical record and the exports receive them too. An address is always decided by the accepted record alone, so it never moves. A corrected passage shows nothing until it is read again, and damaged details show nothing.

The Markdown copy, the history and the older reader routes show the accepted record without them.

## Subjects that are missing

K01 returns `proposed`: the subjects that readable texts name, that no published knowledge or open request bears, the most cited first, 40 at most. The screen of the knowledges shows them with the texts that name them and a button. Nothing starts without a person.

## Asking for a figure or a date

[FactSearch](../../../app/src/PrivateV1/FactSearch.php) reads the condition and finds the facts. [StatedValue](../../../app/src/PrivateV1/StatedValue.php) turns a value into a kind and an interval, for comparison only: lengths, areas, volumes, masses, durations, temperatures, shares, speeds, energies, dates down to the day, and counts with their noun. A unit that it does not know is compared with itself only. « 1 h 30 » and « 14 g pour 1000 kcal » are not one amount and prove nothing. « environ 442 m » proves nothing between 419 and 465 m, 5 % on each side, and « vers 1850 » nothing between 1845 and 1855. An equality finds the figure as the text writes it. « 5 g par litre » and « 5 g de sel au litre » are no mass, and « jusqu'à 5 m » proves no least value.

The nine groups of [the strict comparison](wiki.md#comparing-measurements) answer first and alone for their types. A subject whose nature is a kind of the group, such as « Lac artificiel », joins through its facts. A comparison that the strict grammar refuses stays refused for the types of its groups. A dwarf planet never joins the planets. A disputed value never answers.

A page keeps the kinds of its measures among its words, so a search opens only the pages that can answer. With 2,000 knowledges a precise question took 0.05 to 0.34 s and 14 MiB on 28 December 2026.

Each fact of a page has its own address, made from its label and its value. It stays the same when other facts come or leave. A result shows the very sentence that its value was taken from. A value that no text of ours states, such as one of an older record, shows its sources and no sentence. The API of the search returns `stated` with each hit, and `stated.near` when nothing answers.

Tests: `app/tests/fact-search.php`, `app/tests/v1-details.py`, `app/tests/stated-facts.php`, `app/tests/v1-exchange.py` for their travel, `app/tests/v1-titles.py` for the service and the list.
