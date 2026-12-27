"""A question in plain words, from its first reading to its answer. The three roles of the model are simulated."""
from contextlib import closing
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / "bin"))
import knowledge_exchange as exchange
import knowledge_questions
import knowledge_service
import v1_questions as questions
import v1_requests
import v1_titles
from v1_api import fingerprint, run
from v1_core import Problem, connect

FOUNDER, MEMBER = "33" * 32, "55" * 32
OSMOSIS = "L'osmose est le passage de l'eau à travers une membrane.\n\nEn 1748, Nollet l'observe avec une vessie."


def record(key, title, lead, revision=1, *sections):
    return dict(id=key, title=title, lead=lead, sections=[dict(heading=h, text=t) for h, t in sections], facts=[], revision=revision, lang="fr", type="Article", slug=key, sources=[], url="/wiki/" + key)


def point(state, need="Expliquer le point.", **fields):
    return dict(dict(need=need, state=state, knowledge=0, passages=[], lacks="", title="", meaning=""), **fields)


class Model:
    """Each role answers in turn, and what it received is kept."""

    def __init__(self, *plans, answers=(), checks=()):
        self.left = dict(plan=list(plans), answer=list(answers), check=list(checks))
        self.seen = []

    def __call__(self, prompt, schema, *rest, usage=None, **options):
        data = json.loads(prompt)
        self.seen.append(data)
        usage.update(total_tokens=10)
        role = "plan" if "articles" in data else "check" if "answer" in data else "answer"
        return self.left[role].pop(0)


def said(text, *passages):
    return dict(paragraphs=[dict(sentences=[dict(text=text, passages=list(passages))])])


class Questions(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory(prefix="os-questions-")
        self.addCleanup(work.cleanup)
        self.home = Path(work.name) / "instance"
        (self.home / "keys").mkdir(parents=True, mode=0o700)
        self.home.chmod(0o700)
        key = self.home / "keys/founder.key"
        key.write_text(FOUNDER)
        key.chmod(0o600)
        with closing(connect(self.home)):
            pass
        self.count, self.state = 0, dict(knowledges=1)
        self.pages = [record("article-osmose", "Osmose", OSMOSIS), record("article-tcp", "TCP", "TCP transmet des octets dans l'ordre.")]
        for name in ("articles",):
            stand = patch.object(v1_requests, name, lambda ctx, locale: self.pages)
            stand.start()
            self.addCleanup(stand.stop)
        row = self.call("O03", FOUNDER, kind="agent", supervisor=True, identityRef="member", fingerprint=fingerprint(MEMBER))
        self.call("O07", FOUNDER, principal=row["id"], actions=["K01"], ceiling=10, expires=int(time.time()) + 3600)

    def call(self, op, key=FOUNDER, **data):
        self.count += 1
        return run(dict(op=op, key=key, home=str(self.home), body=json.dumps(data), path={}, public=False, cli=True, token=f"test-{self.count}"))

    def ask(self, text="Pourquoi l'eau traverse-t-elle une membrane ?"):
        return self.call("A19", text=text, locale="fr")["id"]

    def follow(self, key, model):
        """One look of the service, with the real step and simulated roles."""
        trade = unittest.mock.Mock(remote="", folder=self.home.parent / "knowledge", origin="production")
        trade.status.side_effect = lambda **fields: self.state.update(fields) or dict(self.state)
        library = questions.Library(self.pages)
        folder = self.home.parent / "replies"
        folder.mkdir(exist_ok=True)

        def reader(asked):
            spent = []
            found = questions.step(asked["row"], asked["text"], library, knowledge_questions.kept(folder, model, spent), {})
            return dict(found, tokens=sum(spent))

        service = knowledge_service.Service(self.home, exchange=trade, reader=reader, probe=lambda: dict(available=True, blockers=[]), room=lambda *_: None)
        service.say = lambda text: None
        service.step_question(apart=False)
        return self.call("A21", id=key)["question"]

    def end(self, title, status="delivered", **fields):
        """The ordinary writing of this title has ended."""
        def change(ctx):
            row = next(row for _, row in ctx.scan(v1_titles.KIND) if row["title"] == title and row["status"] == "queued")
            ctx.save(v1_titles.KIND, row["id"], dict(row, status=status, **fields), row["revision"])
        knowledge_service.Service(self.home, exchange=unittest.mock.Mock()).store(change)

    def test_a_question_already_covered_is_answered_and_writes_nothing(self):
        key = self.ask()
        model = Model(dict(kind="question", message="", points=[point("existing", knowledge=1, passages=["1.1"])]),
                      answers=[said("L'eau traverse la membrane par osmose.", "1.1")], checks=[dict(faults=[], covered=[1])])
        found = self.follow(key, model)
        self.assertEqual((found["status"], found["works"], self.call("K01")["items"]), ("answered", [], []))
        self.assertEqual(found["answer"]["paragraphs"][0]["sources"][0]["url"], "/wiki/article-osmose")
        self.assertFalse(found["answer"]["outdated"])
        self.pages[0] = dict(self.pages[0], revision=2)
        self.assertTrue(self.call("A21", id=key)["question"]["answer"]["outdated"])
        del self.pages[0]
        self.assertIsNone(self.call("A21", id=key)["question"]["answer"])

    def test_existing_incomplete_and_missing_points_live_together(self):
        words = "Pourquoi l'eau traverse-t-elle une membrane, et TCP face à QUIC ?"
        key = self.ask(words)
        points = [point("existing", knowledge=1, passages=["1.1"]), point("incomplete", knowledge=2, lacks="La fermeture d'une connexion TCP."),
                  point("missing", title="QUIC", meaning="QUIC est un protocole de transport d'Internet."), point("missing", title="quic", meaning="Le même protocole.")]
        plan = dict(kind="question", message="", points=points)
        tcp = questions.Library(self.pages).near(words).index("article-tcp") + 1
        points[0].update(knowledge=3 - tcp, passages=[f"{3 - tcp}.1"])
        points[1].update(knowledge=tcp)
        # The incomplete one is read whole before that is believed, and then comes first.
        again = [dict(points[0], knowledge=2, passages=["2.1"]), dict(points[1], knowledge=1), *points[2:]]
        model = Model(plan, dict(plan, points=again), answers=[said("L'eau traverse la membrane.", "1.1")], checks=[dict(faults=[], covered=[1])])
        found = self.follow(key, model)
        self.assertTrue(next(row for row in model.seen[1]["articles"] if row["title"] == "TCP")["whole"])
        self.assertEqual((found["status"], [work["title"] for work in found["works"]]), ("writing", ["TCP", "QUIC"]))
        self.assertTrue(found["answer"])
        rows = {row["title"]: row for row in self.call("K01")["items"]}
        self.assertEqual((rows["TCP"]["complete"], rows["QUIC"]["meaning"]), (True, "QUIC est un protocole de transport d'Internet."))
        self.assertNotIn("traverse-t-elle", json.dumps(rows))
        # A refused writing holds nothing: the other one is read, and nothing is paid twice.
        self.end("QUIC", "refused", reason="no source")
        self.assertEqual(self.follow(key, Model())["status"], "writing")
        self.end("TCP", article="article-tcp")
        self.pages[1] = record("article-tcp", "TCP", "TCP ferme une connexion en quatre messages.", 2)
        model = Model(answers=[said("L'eau traverse la membrane.", "1.1")], checks=[dict(faults=[], covered=[1, 2])])
        found = self.follow(key, model)
        self.assertEqual((found["status"], [p["state"] for p in found["points"]]), ("partial", ["existing", "existing", "missing", "missing"]))
        self.assertEqual(len(self.call("K01")["items"]), 2)

    def test_a_written_knowledge_that_still_lacks_the_point_is_completed_once(self):
        key = self.ask("Comment un ours passe-t-il l'hiver ?")
        plan = dict(kind="question", message="", points=[point("missing", title="Hibernation", meaning="L'hibernation est un état de vie ralentie.")])
        self.follow(key, Model(plan))
        self.end("Hibernation", article="article-hiver")
        self.pages.append(record("article-hiver", "Hibernation", "L'hibernation ralentit la vie en hiver."))
        found = self.follow(key, Model(answers=[said("La vie ralentit.", "1.1")] * 2, checks=[dict(faults=[], covered=[])] * 2))
        self.assertEqual((found["status"], [work["complete"] for work in found["works"]]), ("writing", [False, True]))
        self.end("Hibernation", article="article-hiver")
        self.pages[-1] = record("article-hiver", "Hibernation", "L'hibernation ralentit la vie en hiver, sans rien de plus.", 2)
        found = self.follow(key, Model(answers=[said("La vie ralentit.", "1.1")] * 2, checks=[dict(faults=[], covered=[])] * 2))
        self.assertEqual((found["status"], found["points"][0]["state"], len(found["works"])), ("partial", "incomplete", 2))

    def test_more_than_three_writings_wait_for_a_choice(self):
        key = self.ask("Raconte tous les protocoles du monde ?")
        plan = dict(kind="question", message="", points=[point("missing", title=f"Protocole {n}", meaning=f"Le protocole numéro {n}.") for n in range(1, 5)])
        found = self.follow(key, Model(plan))
        self.assertEqual((found["status"], len(found["proposed"]), self.call("K01")["items"]), ("choice", 4, []))
        for writings in ([5], [1, 1], [0]):
            with self.subTest(writings=writings), self.assertRaises(Problem):
                self.call("K05", id=key, revision=found["revision"], writings=writings)
        with self.assertRaises(Problem):
            self.call("K05", MEMBER, id=key, revision=found["revision"], writings=[1])
        # The operation alone is not the right to launch, and its receipt holds nothing private.
        row = self.call("O03", FOUNDER, kind="agent", supervisor=True, identityRef="chooser", fingerprint=fingerprint("77" * 32))
        self.call("O07", FOUNDER, principal=row["id"], actions=["K01", "K05"], ceiling=10, expires=int(time.time()) + 3600)
        with self.assertRaisesRegex(Problem, "right to launch"):
            self.call("K05", "77" * 32, id=key, revision=found["revision"], writings=[1])
        found = self.call("K05", id=key, revision=found["revision"], writings=[2])
        self.assertEqual(set(found), {"id", "revision", "status"})
        self.assertEqual((found["status"], [row["title"] for row in self.call("K01")["items"]]), ("writing", ["Protocole 2"]))

    def test_without_the_right_nothing_is_written(self):
        key = self.ask("Qu'est-ce que QUIC ?")

        def lower(ctx):
            row = ctx.get(questions.KIND, key)
            ctx.save(questions.KIND, key, dict(row, launch=False), row["revision"])
        knowledge_service.Service(self.home, exchange=unittest.mock.Mock()).store(lower)
        found = self.follow(key, Model(dict(kind="question", message="", points=[point("missing", title="QUIC", meaning="Un protocole de transport.")])))
        self.assertEqual((found["status"], self.call("K01")["items"]), ("choice", []))

    def test_vague_and_personal_questions_write_nothing(self):
        for kind, status in (("unclear", "unclear"), ("advice", "declined"), ("outside", "declined")):
            key = self.ask(f"Dois-je arrêter mon traitement ? {kind}")
            found = self.follow(key, Model(dict(kind=kind, message="Quel sujet voulez-vous ?", points=[])))
            self.assertEqual((found["status"], found["message"], self.call("K01")["items"]), (status, "Quel sujet voulez-vous ?", []))
        row = self.call("A21", id=key)
        self.call("A22", id=key, revision=row["revision"], reason="precision", action="clarify", payload=dict(text="Comment agit l'aspirine ?", locale="fr"))
        self.assertEqual(self.call("A21", id=key)["question"]["status"], "queued")

    def test_an_answer_that_explains_nothing_is_not_shown(self):
        key = self.ask("Comment fabrique-t-on une membrane ?")
        plan = dict(kind="question", message="", points=[point("existing", need="La matière et la mesure des membranes, montées en usine.", knowledge=1, passages=["1.1"])])
        found = self.follow(key, Model(plan, answers=[said("L'osmose traverse une membrane.", "1.1")] * 2, checks=[dict(faults=[], covered=[])] * 2))
        self.assertEqual((found["status"], found["answer"], found["points"][0]["need"]), ("writing", None, "La matière et la mesure des membranes, montées en usine."))
        self.assertEqual([row["title"] for row in self.call("K01")["items"] if row["complete"]], ["Osmose"])

    def test_a_point_left_aside_is_asked_again_before_any_writing(self):
        key = self.ask()
        plan = dict(kind="question", message="", points=[point("existing", knowledge=1, passages=["1.1"]), point("existing", knowledge=1, passages=["1.2"])])
        model = Model(plan, answers=[said("L'eau passe.", "1.1"), said("L'eau passe, et Nollet l'observe en 1748.", "1.1", "1.2")], checks=[dict(faults=[], covered=[1]), dict(faults=[], covered=[1, 2])])
        found = self.follow(key, model)
        self.assertEqual((found["status"], "1748" in found["answer"]["paragraphs"][0]["text"], self.call("K01")["items"]), ("answered", True, []))

    def test_a_new_wording_counts_as_a_question_and_a_plain_title_ends_it(self):
        row = self.call("O03", FOUNDER, kind="human", identityRef="asker", fingerprint=fingerprint("66" * 32))
        self.call("O07", FOUNDER, principal=row["id"], actions=["A19", "A21", "A22"], ceiling=10, expires=int(time.time()) + 3600)
        row = self.call("A19", "66" * 32, text="Pourquoi le ciel est-il bleu ?", locale="fr")
        for n in range(5):
            self.assertEqual(row["question"]["status"], "queued")
            row = self.call("A22", "66" * 32, id=row["id"], revision=row["revision"], reason="again", action="clarify", payload=dict(text=f"Pourquoi le ciel est-il bleu, essai {n} ?", locale="fr"))
        self.assertEqual((row["question"]["status"], row["question"]["why"]), ("declined", "daily"))
        key = self.ask()
        self.call("A22", id=key, revision=1, reason="title", action="clarify", payload=dict(text="Osmose", locale="fr"))
        row = self.call("A21", id=key)
        self.assertEqual((row["state"], row["question"]), ("satisfied", None))

    def test_the_words_of_the_question_never_reach_the_queue(self):
        words = "Pourquoi mon voisin Paul boit-il du thé vert le matin ?"
        key = self.ask(words)
        copy = dict(kind="question", message="", points=[point("missing", need=words, title="Thé vert", meaning="Le thé vert est une boisson.", lacks=words)])
        model = Model(copy, copy)
        self.follow(key, model)
        self.assertIn("neutral words", model.seen[1]["remark"])
        with closing(connect(self.home, readonly=True)) as db:
            rows = [text for (text,) in db.execute("SELECT content FROM records WHERE kind=?", (v1_titles.KIND,))]
        self.assertEqual((len(rows), "Paul" in rows[0]), (1, False))
        for text, words, wrong in (("La différence entre TCP et UDP.", "Quelle est la différence entre TCP et UDP ?", False),
                                   ("Quelle est la différence entre TCP et UDP", "Quelle est la différence entre TCP et UDP ?", True),
                                   ("On demande où dort Xelvar.", "Où dort Xelvar ?", True), ("Le sommeil de Xelvar.", "Où dort Xelvar ?", False),
                                   ("Le thé vert est une boisson.", "Le thé vert ?", False), ("Pourquoi Paul", "Pourquoi Paul ?", True)):
            with self.subTest(text=text):
                self.assertEqual(questions.copied(text, words), wrong)

    def test_a_knowledge_withdrawn_between_two_readings_blocks_nothing(self):
        key = self.ask()
        plan = dict(kind="question", message="", points=[point("existing", knowledge=1, passages=["1.1"]), point("missing", title="QUIC", meaning="Un protocole de transport.")])
        self.follow(key, Model(plan, answers=[said("L'eau passe.", "1.1")], checks=[dict(faults=[], covered=[1])]))
        self.end("QUIC", article="article-quic")
        self.pages[0] = record("article-quic", "QUIC", "QUIC transporte des données.")
        found = self.follow(key, Model(answers=[said("QUIC transporte des données.", "1.1")], checks=[dict(faults=[], covered=[1])]))
        self.assertEqual((found["status"], [p["state"] for p in found["points"]]), ("partial", ["missing", "existing"]))
        self.assertEqual(found["answer"]["proof"][0]["passages"][0]["link"]["title"], "QUIC")

    def test_a_long_paragraph_is_cut_between_two_sentences(self):
        rows = [dict(text=" ".join([f"mot{n}"] * 25) + ".", passages=["1.1"]) for n in range(5)]
        parts = questions.shorter([dict(sentences=rows), dict(sentences=rows[:1])])
        self.assertEqual([len(part["sentences"]) for part in parts], [2, 2, 1, 1])
        self.assertEqual([row for part in parts for row in part["sentences"]], [*rows, rows[0]])

    def test_a_personal_word_never_reaches_the_queue(self):
        key = self.ask("J'ai mal, est-ce grave ?")
        found = self.follow(key, Model(dict(kind="question", message="", points=[point("missing", title="Douleur", meaning="La douleur que je ressens au dos.")])))
        self.assertEqual((found["status"], self.call("K01")["items"]), ("unclear", []))

    def test_an_answer_that_adds_something_is_never_shown(self):
        key = self.ask()
        plan = dict(kind="question", message="", points=[point("existing", knowledge=1, passages=["1.1", "1.2"])])
        # A figure absent from its passage, then a statement that the checker refuses.
        model = Model(plan, answers=[said("En 1750, Nollet l'observe.", "1.2"), said("Nollet invente la membrane.", "1.2")],
                      checks=[dict(faults=[dict(sentence=1, reason="Le passage ne le dit pas.")], covered=[1])])
        found = self.follow(key, model)
        self.assertIn("1750", model.seen[2]["faults"][0])
        self.assertEqual((found["status"], found["answer"], len(found["points"][0]["passages"])), ("partial", None, 2))
        index = dict(a=dict(text="Une hauteur de 1 250,5 m en 1889."))
        for text, wrong in (("Elle mesure 1250.5 m.", False), ("Elle mesure 1 250,5 m en 1889.", False), ("Elle mesure 1 251 m.", True), ("Voir https://example.org.", True)):
            with self.subTest(text=text):
                self.assertEqual(bool(questions.defects(said(text, "a")["paragraphs"], index)), wrong)

    def test_a_cut_reading_goes_on_without_paying_twice(self):
        key = self.ask()
        plan = dict(kind="question", message="", points=[point("existing", knowledge=1, passages=["1.1"])])
        class Cut(Model):
            def __call__(self, prompt, *rest, **options):
                if "passages" in json.loads(prompt):
                    raise exchange.Later("the model was cut")
                return super().__call__(prompt, *rest, **options)

        self.assertEqual(self.follow(key, Cut(plan))["status"], "queued")

        def now(ctx):
            row = ctx.get(questions.KIND, key)
            ctx.save(questions.KIND, key, dict(row, at=ctx.now, status="reading", holder="gone"), row["revision"])
        knowledge_service.Service(self.home, exchange=unittest.mock.Mock()).store(now)
        second = Model(answers=[said("L'eau passe.", "1.1")], checks=[dict(faults=[], covered=[1])])
        self.assertEqual(self.follow(key, second)["status"], "answered")

    def test_a_withdrawal_frees_the_writings_that_waited_for_it_alone(self):
        plan = dict(kind="question", message="", points=[point("missing", title="QUIC", meaning="Un protocole de transport.")])
        one, two = self.ask("Qu'est-ce que QUIC ?"), self.ask("Pourquoi QUIC ?")
        self.follow(one, Model(plan))
        self.follow(two, Model(plan))
        self.assertEqual(len(self.call("K01")["items"]), 1)
        for key, status in ((one, "queued"), (two, "stopped")):
            self.call("A22", id=key, revision=self.call("A21", id=key)["revision"], reason="done", action="withdraw")
            self.assertEqual((self.call("A21", id=key)["question"]["status"], self.call("K01")["items"][0]["status"]), ("stopped", status))
        # A title that a person asked stays, whatever the questions that joined it.
        self.call("K02", title="HTTP/3")
        key = self.ask("Pourquoi HTTP/3 ?")
        self.follow(key, Model(dict(plan, points=[point("missing", title="HTTP/3", meaning="Une version de HTTP.")])))
        self.call("A22", id=key, revision=1, reason="done", action="withdraw")
        self.assertEqual({row["title"]: row["status"] for row in self.call("K01")["items"]}, {"QUIC": "stopped", "HTTP/3": "queued"})


if __name__ == "__main__":
    unittest.main()
