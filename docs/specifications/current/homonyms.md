# Homonyms

The [target](../target/homonyms.md) keeps the requests of the operator and what remains.

## The subject of a title

[One question](../../../app/bin/v1_subjects.py) lists the subjects that French readers look for under a title, each stated in one sentence with a short qualifier, its other names and whether it touches health. When it says no and a word of the title or of the place suggests the contrary, a second question decides. A doubt keeps the health rules, and a medical place always has them. A completion asks the same question once when the knowledge holds no answer. If nobody answers, the health rules apply and are recorded for that study. The answer is kept beside the study and never asked twice. A precision given with K02 decides. Without it, the place of the title in the programme decides. Without a place, only a meaning that nearly every reader expects is taken.

The topics offered are those of the plan, then those that published knowledges already use without being in it. A date in `since` marks a topic added later. After the check of the subjects, the texts of its domain first published before that date, or on it, are compared with it once, twenty at a time. Only an added topic can take one, as a new edition with the same text. Those written through the initial topic reconciliation cutoff (2026-12-28) are compared once with the whole plan instead. Another domain takes one only when a second reader, shown both places in no order, chooses it. `knowledge-topics.json` in the private instance remembers what was compared, and each move with the edition that was read before it is done. When another edition came in between, the move falls and the present one is looked at. The edition found after the move decides, compared as written, as a whole, apart from the numbers of its edition. A text that stays is compared once, whatever its later editions.

When nothing decides, the request takes the status `choice`. It holds its title, uses no place at work and shows its meanings in `/admin/knowledges`. K04 answers with the number of a meaning or a free precision, and the request returns to the queue. `scripts/dev/knowledges.py choose` does the same on the forge.

## The writing

The sentence is bound to the study before its first draft, like the clinical rules. The author receives it. Rule R11 asks each reader whether the text treats it. Before the publication, a separate question compares the finished text with the sentence. Two opinions are needed to refuse. A completion of a knowledge that states its subject is compared too. The refused text stays in its study, unpublished, and the reason names the subject that it treats. The sentence is stored in `meaning`, a field of `exchange.json`, and in `meanings.json` of an edition. A study begun before this rule is compared with its place in the programme.

## Two subjects with one name

Published knowledges that bear the title, or one of the other names of the subject, are compared by a model before any writing and again before the publication. A doubt counts as the same subject. Another subject gives a new knowledge, with the qualifier in its title when the name itself is taken. A knowledge published between the last comparison and the publication sends the accepted text back for one more comparison, out of the lock. The former rule refused every second title inside one domain. When a typed title is taken, the page offers to complete the knowledge or to name another subject, and `ask --meaning` does the same on the forge.

Between two instances no model is asked. When each title is one of the names of the other knowledge and one of these titles has several words, the two are one subject under two names: the received one stays, the other is set aside with its text, like two equal titles.

## The published knowledges

When nothing is at work, or at the [pause of a long queue](exchange.md#acquiring-by-title), [the service](../../../app/bin/knowledge_service.py) checks by groups of twenty the knowledges that state no subject. A doubt goes to a second opinion on the whole text. A confirmed one becomes a request in the status `choice`, with a proposed title and place or the choice to keep the knowledge as it is. Each knowledge is checked once in each instance.

[An accepted correction](../../../app/bin/knowledge_subjects.py) publishes a new edition whose text, sources, image, layout and links are the same, under the right title and place. The former edition becomes a version, and the former title stays one of the names of the knowledge. The address in the branch stays. The freed title can be asked again.

## Limits

Two instances that write one subject under two titles of a single word, such as two acronyms, keep both texts readable. Nothing proves without a model that they treat the same subject.

A search for a name shows the knowledge with this exact title, then every knowledge that has it as another name, before the other titles and the passages. The signs + and # count, so that « C++ » and « C# » stay two names. The page that lists several meanings still appears only for identical titles.
