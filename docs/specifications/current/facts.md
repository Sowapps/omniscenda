# What a text states of its subject

The [target](../target/facts.md) keeps the request and the rules.

## How they are found

[knowledge_details.py](../../../app/bin/knowledge_details.py) reads the published texts that were never read, the newest first, 5 in a run, so that the queue is looked at between two runs. For each one, [the collector](../../../app/bin/v1_details.py) receives its numbered sentences and the subjects that it already links to. It answers with the nature of the subject in one to four words, at most 10 figures or dates, the relations, and at most 6 subjects that deserve a knowledge of their own. A program keeps a value only when it stands once, word for word, in the sentence given, and takes the word that qualifies it, such as « environ ». The verifier then sees each finding with its sentence and the one before, and never the instructions of the collector. What it does not confirm is left out.

On 28 December 2026, ten real texts of ten domains gave 64 facts and 5 relations. Each one was read beside its sentence by the supervisor and none was wrong. One text costs about 12,000 tokens for both agents.

## How they are kept

They stand in `details.json` beside the record in the branch, and in `details/ID.json` in an edition. A fact holds the digest of its passage, the place of its value in bytes and its label. A relation holds its passage, its kind and its target, and a missing subject or the nature its passage and its words. A value is whole: a digit, a sign, a thousand, an end of a range, a margin, a part of a date, what a number counts, a unit or a scale such as « millions de degrés », a rate such as « par litre » or « au litre », or a ceiling such as « ne dépasse pas » that stands just outside refuses it, when it is collected, when it is received and when it is shown. The file is checked again against the text at each reception. The accepted record, its revision and its history are the same with and without it. Two instances that read the same text keep the fuller reading, with what the other one read alone. A correction keeps what belongs to the passages that did not change, on both sides of an exchange, and only the facts of the other passages come from the new reading. An instance that does not know these files can leave them beside a text that it corrected: what no longer belongs to the text leaves, and the knowledge is received.

The [service](../../../app/bin/knowledge_service.py) looks for them after the links, in the pauses of the queue. A long queue waits for one run only.

## What readers see

[StatedFacts](../../../app/src/PrivateV1/StatedFacts.php) gives them to the pages during their preparation. The page ends with « Repères », with its entry in the contents, and each related subject says what it is for this one. A value has the sources of its passage. The type of a record that had none is the nature that its text gives. The search, the technical record and the exports receive them too. An address is always decided by the accepted record alone, so it never moves. A corrected passage shows nothing until it is read again, and damaged details show nothing.

The Markdown copy, the history and the older reader routes show the accepted record without them.

## Subjects that are missing

K01 returns `proposed`: the subjects that readable texts name, that no published knowledge or open request bears, the most cited first, 40 at most. The screen of the knowledges shows them with the texts that name them and a button. Nothing starts without a person.

Tests: `app/tests/v1-details.py`, `app/tests/stated-facts.php`, `app/tests/v1-exchange.py` for their travel, `app/tests/v1-titles.py` for the service and the list.
