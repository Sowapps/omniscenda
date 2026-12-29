# Exchange of knowledges between instances

The [current chapter](../current/exchange.md) says what is delivered. The code has one path, a deployment. Knowledges have another one, a branch of the same repository that holds no code. The forge and production both acquire, send and receive. Neither may fail because of the other.

## Requests of the operator, word for word

Keep these sentences as they were written. A summary never replaces them. The delivery stops when one of them has no check that passes.

| ID | Date | Words of the operator | Check |
| --- | --- | --- | --- |
| X1 | 2026-12-23 | « On est censé pouvoir poser le repos et repartir avec une novuelle isntance pouvant faire les acquisitions. » | A new instance made from the repository alone reads every knowledge, acquires one and sends it |
| X2 | 2026-12-23 | « Evidemment, les acquisitions doivent commit et push et ainsi tout est toujours saugardé sur github » | Every accepted knowledge has a commit, then a confirmed remote commit |
| X3 | 2026-12-23 | « Le push mérite un cadre mais il est nécessaire, sinon le github n'est jamais mis à jour. Après ça peut se faire sur action et pas à chaque acquisition pour envoyer des lots et éviter les conflits mais globalement, ça ne modifie pas de code. Après c'est sur que si plusieurs instances tournent, c'est bien qu'elles puissent gérer le cas de conflit mais aujourd'hui, y'a que la forge et la prod et tu les gères. ça suppose aussi le pull de temps en temps, règles à définir par toi. » | Sending by batch and on action, receiving on a schedule, two instances that send at the same time |
| X4 | 2026-12-23 | « Faut qu'on puisse laner des acquisitions sur la prod, si tu ne peux pas le faire toi, faut que moi je puisse le programmer sans m'en occuper facilement, en lancant juste. » | A title typed in the application is acquired now or at a chosen time, with no other step |
| X5 | 2026-12-23 | « y' arine de spécifique à un utilisateur. Tu dois avoir suffisamment de droit pour voir la programmation et possiblement interagir avec » | A supervisor sees and drives an acquisition that another account scheduled |
| X6 | 2026-12-27 | « Tout voyage ensemble -> Contraire à la demande » | A knowledge reaches a running instance whose code does not change |
| X7 | 2026-12-27 | « Le code a un chemin de voyage, avec déploiement et tout. Mais les connaissances peuvent être récupérées sans le code. La prod doit pouvoir push et pull les connaissances. Donc certaines peuvent avoir été créées avec la forge et certaines avec la prod !! Donc l'app ne doit pas planter ni sur la forge ni sur la prod » | Exchanges in both directions between two versions of the application, with every page open on both sides |
| X8 | 2026-12-27 | « Sacahnt que la prod ne doit pas mettre à jour son code d'elle même. Elle pourrait utiliser une fonctionanlité git ou 2 dossiers séparés pour faire ça. Tu n' aspas précisé comment. » | The code folder is identical before and after every exchange, and a branch that holds code is refused |

## Two folders

- The code folder belongs to the release. It is read-only and only a deployment replaces it. It carries the knowledges of its release, so that a new instance reads at once without a network. That stock is only a start and no longer grows: new knowledges, links and corrections reach an instance through the exchange, never through a release made for them.
- The knowledge folder belongs to the instance, beside its private data, and survives a deployment. `OS_KNOWLEDGE_HOME` names it. Its default is `knowledge` in the parent of the private instance.

| In the knowledge folder | Content |
| --- | --- |
| `repository/` | Bare Git copy of the branch `knowledges` alone, with no working files |
| `editions/NAME/` | A complete catalogue, checked and ready to read, never changed once written |
| `current` | A regular file with the name of the edition being read, replaced in one operation |
| `conflicts/` | Texts put aside, with their origin and the reason |
| `status.json` | Last reception, last sending, what waits, what was set aside |

A visit resolves the edition once and keeps it to its end. The former edition stays long enough for the visits that began on it. No symbolic link is used.

## The branch of knowledges

The branch `knowledges` shares no commit with the code. It accepts files under `knowledges/` only. Each knowledge keeps its present address, `knowledges/aa/bb/cc/dd/ID/`, with its record, its history, its earlier revisions and its attachments. Two files join them.

- `layout.json` holds the layout, when there is one.
- `exchange.json` holds `format`, `origin` (`forge` or `production`), `revision`, `group`, `alias`, `filename`, `order`, `status` and the SHA-256 of each file that travels.

A withdrawn knowledge keeps its folder with `exchange.json` alone, whose `status` is `withdrawn`. An absence never means a withdrawal.

Indexes, inventories and Markdown copies are computed by each instance and never sent between instances. The forge alone adds the pages that people browse on GitHub. An instance ignores them.

## Receiving

1. At start, before an acquisition, before a sending and every hour. `OS_KNOWLEDGE_EXCHANGE=off` stops every exchange.
2. Refuse the whole reception when the branch holds a path outside `knowledges/`, a link or an executable file.
3. Check each knowledge alone. Build the next edition apart, compare it with the one in use, then replace `current`.
4. The highest accepted revision of a knowledge wins, whether it comes from the release, the branch or the instance. A withdrawal wins over the copies of a release.
5. A network cut, a full disk or a failed check leaves the edition in use as it is.

## Sending

1. An accepted knowledge is committed at once in `repository/`, with its layout.
2. Send on action, at the end of a batch, after 10 knowledges or 30 minutes, whichever comes first.
3. When the remote branch moved, receive, join both sides knowledge by knowledge, then send again. Never force.
4. A draft, a refused text, a private request, an account, a key or a proof never leaves the instance.
5. After a cut, compare the remote commit before sending again. The same edition is never sent twice.
6. On the forge, a normal service stop ends the batch even when more titles wait. After closing the writers the exchange owner attempts a bounded final sending. On its next start it reconciles unfinished work with the remote before retrying, independently of the model and the usual batch thresholds. The operator can distinguish a stopped service from a confirmed sending, an outstanding transfer or a conflict. A failed transfer stays recoverable. Keep the deliberate pause, the exchange switch and the separate roles. No permanent service is needed.

Bound the wait for writers. On timeout defer the transfer and retain the service locks until the last writer exits. Give an ordinary sending its measured performance allowance within the overall stop budget. A repeated stop must still show the last outcome. A failed check must remain visible. Refuse to recreate a previously confirmed remote branch, including when it disappears between reception and sending.

A separate process does the exchanges and alone reads the GitHub key. Another one writes and alone holds the login of the model. The web pages have neither.

## Versions and formats

- An unknown field or an unknown extra file is ignored and kept as it is when it travels again.
- Knowledges are delivered before the code, and a delivery of the code holds the code only. At any time the version online reads the branch as it is, and the next version reads what the version online wrote. A change that the version online cannot read takes a new `format`, and is written only once that version is replaced.
- A knowledge whose `format` is newer than the application keeps its last readable edition. The status names it.
- An invalid knowledge is set aside alone. The others are read.

## Conflicts

- One title created on both sides gives two identities. The first one received on the branch is shown. The other goes to `conflicts/` and the status names both.
- One knowledge corrected on both sides gives two texts with the same revision number. The first one received on the branch is shown. The other goes to `conflicts/`.
- Nothing is deleted. Only an editorial decision ends a conflict.

## Acquiring from any instance

- A title is enough, inside or outside the programme. A title outside the programme gets its place from OS.
- Launch now or at a chosen time. The schedule belongs to the project, not to an account.
- The supervisor only launches a request or an acquisition on the environment that the operator names. Writing, placing, reading, correcting, laying out, publishing and sending belong to the process of OS. No command outside the application takes part.
- The layout, the comparison with the former edition and the reader checks live in the application, so production finishes a knowledge without the forge.
- Without a signed-in model client or without quota, the application says so and starts nothing.
- A withdrawal keeps the digests of the accepted revisions, and a later publication must hold them all. A withdrawal without them is set aside and the knowledge stays readable.
- A cut at any step leaves an accepted text both readable and waiting to be sent, and never shortens the hour of the former edition.
- A knowledge that the forge cannot read or that it refuses to show keeps its page and its place in the lists on GitHub, even when the other side rewrote its folder.
- An exchange never burdens the whole host. It asks its own file system alone to write.
- Only an explicit answer about the text or its subject refuses a title. A program killed, cut, out of memory or that the host cannot start is no answer.
- The load of the host never refuses a title, nor does a busy folder, a full disk or a fault of Git. An accepted text leaves again by itself once the fault ends, without a new turn.
- A stop reaches everything that was started for a title, even after the death of an intermediate process.
- A subject of health always has its second reader, whether the programme or the model placed it.
- Every open title is always visible, whoever asked it. At most 200 wait at the same time.

## What remains

The [current chapter](../current/exchange.md) covers the two folders, the branch, reception, sending, formats, conflicts and the acquisition by title. Still open:

- OS revises a knowledge already published when its title is asked again, with the statements to bring back and its illustration. The code exists in the former command and must move into the process of OS. The records marked to complete wait for it.
- A request, a real question, starts the acquisitions that answer it. The [questions chapter](questions.md) covers it.
- [The rehearsal](../../../app/tests/v1-exchange-rehearsal.py) passes with the forge, production and a new instance that acquire, send and read each other. [The faults](../../../app/tests/v1-exchange.py) listed below pass at the boundary of the exchange, with simulated releases and formats. A real upgrade from the public version, then back, remains.
- Private studies of delivered titles stay on the instance. A rule for keeping or removing them is still to be chosen.
- The screen of the forge site works once both processes run on the instance of that site. Until then the supervisor asks the instance of the working folder.
- An image of the writer that holds the model client. Until then `OS_WRITER_IMAGE` names one.
- An operator ends a conflict from the application. Until then both texts stay and the page counts them.
- Production is bound to the branch only when the operator asks for it. It needs a deployment, a signed-in model client and a key that the code branches refuse.

## Acceptance

Rehearse with two versions of the application, one branch and disposable data: creation on each side, a correction on each side of one knowledge, one title on both sides, a withdrawal, a newer format, an invalid knowledge, a branch that holds code, a cut during reception and sending, a deployment during an exchange. Compare every knowledge before and after. One loss, one closed page or one changed code file stops the delivery. A simulated writer replaces the model.
