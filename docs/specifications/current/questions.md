# A real question, and its answer

The [target](../target/questions.md) holds the words of the operator and the rules. [Requests](acquisition.md#requests-discovery-and-capacity) keep the wording, its revisions and the structured matching.

## Following a question

A request created or clarified with A19 or A22 in the general domain, that the structured matching does not satisfy, gets a private record beside it. [v1_questions.py](../../../app/bin/v1_questions.py) holds its rules. The writing process follows one question at a time, beside the texts at work, when the model is available and the host can carry it. [knowledge_questions.py](../../../app/bin/knowledge_questions.py) reads it in a process of its own. The words of the question pass through a private file, never a command line.

| Status | Meaning |
| --- | --- |
| queued, reading | It waits for a role of the model, or one reads it |
| writing | Its writings are in the queue of titles. What exists is already answered |
| choice | More than three writings, or an author without the right to launch. K05, with the right to launch, starts those chosen or none |
| answered, partial | The end. A partial one names what is missing |
| unclear, declined | Nothing was written. The page gives the reason and takes a clearer wording |
| failed, stopped | Five faults of the host or of the model, or a withdrawal |

The home page of the wiki holds the question field under the search when submissions are open. Its words wait in the tab until the form of `/requests/` opens, after the sign-in when there is one. They never enter an address.

## The three roles

The program ranks the published knowledges by the rare words that they share with the question, names first. The **documentalist** receives the best passages of the first eight and returns up to six points. An article that it calls incomplete, or a published one that bears a title it calls missing, is shown whole and the question is asked again, once. The program refuses a passage that does not exist. A subject, a title or a point to cover that speaks in the first person, holds an address or a long number, or repeats the whole question, however short, or eight of its words in a row, is asked again once, then dropped.

The **answer writer** receives the knowledges concerned, whole up to 60,000 characters, and returns sentences that each name their passages. The program refuses a sentence without an existing passage, a figure that these passages do not hold, an address, and more than fourteen sentences. It cuts a paragraph of more than sixty words between two sentences. The **answer checker** compares each sentence with its passages and says which points are really explained. One correction is allowed, and it also serves to explain a point left aside, before any writing starts. After it the page shows the passages alone. An answer that explains no point is not shown either: the page says what is missing.

Each reply is kept in the private folder of the question under the digest of what was asked, so a cut never pays it twice.

## Joining the queue of titles

A missing point becomes a title with its subject, an incomplete one a completion. Both carry a point to cover, which the writer receives as a topic and never as an instruction. From there they are ordinary acquisitions: subject, writing, readers, publication, links. A title already open on the same subject is joined. What a question waits for is taken before the other titles, after a text that was cut. A withdrawal takes away only the writings that no other question and no person asked.

When every writing has ended, the answer is written again on all the points. A knowledge just written that still lacks one is completed once. A refused writing is never tried again by itself.

## Reading the answer

A21 and the review queue return `question`: the answer with its knowledges and the passages of each sentence, the points, the writings and those proposed. The addresses and the editions come from the reader projection at that moment. The answer is marked when a knowledge has changed since, and leaves the page when one is no longer readable. On the forge, `scripts/dev/knowledges.py question`, `answer` and `allow` do the same.

A person without the right to launch asks five questions a day. A new wording counts as one.

## Limits

The ranking reads every published knowledge at each question. The check of private words is a filter of a few forms, beside the instruction given to the documentalist. It cannot recognize every private detail, such as a name written in other words. English editions are not searched.
