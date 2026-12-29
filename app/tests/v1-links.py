"""Links between knowledges: case, meaning, positions, two instances and the page. No model, no network."""
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import unittest

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / "bin"))
import knowledge_exchange as exchange
import knowledge_links
import v1_links as links
from v1_core import Problem

TEMPLATE = next(iter(exchange.Catalogue(exchange.RELEASE).entries.values()))[1]


def key(number):
    return f"article-{number:024x}"


def packed(number, title, *texts, **more):
    article = json.loads(json.dumps(TEMPLATE["article"]))
    sections = [dict(article["sections"][0], id=f"part{n}", heading=f"Partie {n}", text=text) for n, text in enumerate(texts[1:])]
    article.update(id=key(number), slug=key(number), title=title, revision=1, relations=[], variants={}, lead=texts[0], sections=sections)
    entry = dict(TEMPLATE, article=article, versions=[], history=[dict(id=key(number), revision=1, op="publish", at="2026-12-27T08:00:00+00:00")])
    return exchange.pack(key(number), entry, group="web/technologies", alias=f"fiche-{number}", filename=key(number) + ".json", origin="forge", **more)


NAMES = {"Mars": (True, []), "Effet de serre": (False, ["effets de serre"]), "Domain Name System": (True, ["DNS"]), "World Wide Web": (True, ["Web"]),
         "World Wide Web Consortium": (True, ["W3C"]), "Mercure (planète)": (True, []), "Mercure (métal)": (False, []), "Lecteur": (False, [])}


def library(text, *more):
    rows = [packed(n, title, "Une première phrase.", "Un texte.") for n, title in enumerate(NAMES, 1) if title != "Lecteur"]
    return {d.identity: d for d in [*rows, packed(99, "Lecteur", text, *(more or ["Rien d’autre."]))]}


class Model:
    """Answers with the names above, and refuses the passages that hold one of the given words."""

    def __init__(self, *refused):
        self.refused, self.asked = refused, []

    def __call__(self, prompt, schema, *rest, usage, **options):
        data = json.loads(prompt)
        usage.update(total_tokens=100)
        if "titles" in data:
            return dict(titles=[dict(number=r["number"], proper=NAMES[r["title"]][0], forms=NAMES[r["title"]][1]) for r in data["titles"]])
        self.asked += data["rows"]
        return dict(good=[r["number"] for r in data["rows"] if not any(word in r["passage"] for word in self.refused)])


def linked(text, *refused, more=()):
    model, dossiers = Model(*refused), library(text, *more)
    linker = knowledge_links.Linker(dossiers, model, lambda text: None)
    linker.run(20)
    article = dossiers[key(99)].entry["article"]
    found = linker.found[key(99)]
    links.verified(key(99), article, {k: v for k, v in found.items()})
    raw = {links.digest(t): t.strip().encode() for t in links.texts(article)}
    return [(raw[mark][a:b].decode(), dossiers[target].title) for mark in raw for a, b, target in found.get("texts", {}).get(mark, [])], model, linker


class Links(unittest.TestCase):
    def test_locator_only_xml_remains_readable(self):
        xml = "https://pmc-oa-opendata.s3.amazonaws.com/PMC11509039.1/PMC11509039.1.xml"
        ref = dict(id=key(1), locator=xml, title="Example", facts=[])
        data = dict(references=[ref], attribution="", title="Example", edition=None, url="")
        code = r'''
            require 'vendor/autoload.php';
            echo App\PrivateV1\ReadingHtml::render("sources", json_decode($argv[1], true),
                json_decode($argv[2], true), "fr");
        '''
        def shown(urls):
            return sp.check_output(['php', '-r', code, json.dumps(data), json.dumps(urls)], cwd=APP, text=True)
        html = shown({key(1): "/wiki/example"})
        self.assertIn(xml, html)
        self.assertIn("https://pmc.ncbi.nlm.nih.gov/articles/PMC11509039/", html)
        self.assertNotIn("PMC11509039", shown({}))
        ref["locator"] = "https://www.ebi.ac.uk/europepmc/webservices/rest/PMC11509039/fullTextXML"
        html = shown({key(1): "/wiki/example"})
        self.assertIn(ref["locator"], html)
        self.assertIn("https://pmc.ncbi.nlm.nih.gov/articles/PMC11509039/", html)
        data["url"] = "https://publisher.example.org/issue"
        html = shown({key(1): "/wiki/example"})
        self.assertIn(data["url"], html)
        self.assertIn(ref["locator"], html)
        self.assertNotIn(ref["locator"], shown({}))
        data["url"] = ref["locator"]
        self.assertEqual(shown({key(1): "/wiki/example"}).count(ref["locator"]), 1)

    def test_ancestry_and_published_address_without_referrers(self):
        sid = "subject-" + "0" * 24
        top, left, right, child = [key(n) for n in range(1, 5)]
        pages = {k: {"title": k[-1], "parents": [top], "root": False} for k in (left, right)}
        pages[top] = {"title": "Shared", "parents": [], "root": True}
        pages[child] = {"title": "Child", "parents": [left, right], "root": False}
        pages[sid] = {"title": "Published", "incoming": [], "target": child}
        code = r'''
            require 'vendor/autoload.php';
            use App\PrivateV1\InstalledCatalogue;
            use App\PrivateV1\SubjectNavigation as Nav;
            InstalledCatalogue::follow($argv[1]);
            $urls = json_decode($argv[2], true);
            echo Nav::ancestry(Nav::row($argv[3]), $urls, 'fr');
            $redirect = Nav::serve($argv[4], $urls, 'fr', 'fr');
            echo $redirect->getStatusCode() . $redirect->headers->get('Location');
        '''
        with tempfile.TemporaryDirectory() as place:
            folder = Path(place) / 'navigation'
            folder.mkdir()
            urls = {k: '/wiki/' + k for k in (left, right, top, child)}

            def rendered():
                for k, row in pages.items():
                    (folder / (k[-2:] + '.json')).write_text(json.dumps({k: row}))
                return sp.check_output(['php', '-r', code, place, json.dumps(urls), child, sid], cwd=APP, text=True)
            html = rendered()
            self.assertEqual(html.count('Racine'), 2)
            self.assertTrue(html.endswith('302' + urls[child]))
            pages[top]['root'] = False
            self.assertEqual(rendered().count('Ascendance inconnue'), 2)
            del urls[top]
            self.assertNotIn('Shared', rendered())
            pages[top] = {"title": "Pending", "incoming": [left], "parents": []}
            pages[left]["parents"] = [sid]
            pages[sid] = {"title": "Pending", "incoming": [left]}
            self.assertIn('fiche à venir', rendered())

    def test_the_case_of_a_proper_name_is_exact_and_a_common_noun_is_read(self):
        found, model, _ = linked("Le 10 mars 1977, on parle de l’effet de serre. La planète Mars est froide.")
        self.assertEqual(found, [("effet de serre", "Effet de serre"), ("Mars", "Mars")])
        self.assertNotIn("⟦mars⟧", "".join(r["passage"] for r in model.asked))

    def test_the_longest_name_wins_and_other_names_count(self):
        found, _, _ = linked("Le World Wide Web Consortium, ou W3C, veille sur le Web. Le DNS aussi.")
        self.assertEqual(found, [("World Wide Web Consortium", "World Wide Web Consortium"), ("Web", "World Wide Web"), ("DNS", "Domain Name System")])

    def test_a_refused_passage_leaves_a_plain_word_and_is_never_asked_again(self):
        found, model, linker = linked("Son album « Venus and Mars » sort. Le disque Mars plaît. Puis Mars brille.", "disque ⟦")
        self.assertEqual(found, [("Mars", "Mars")])
        self.assertFalse(any("Venus and ⟦" in r["passage"] for r in model.asked))  # Never inside a quotation.
        asked = len(model.asked)
        linker.run(40)
        self.assertEqual(len(model.asked), asked)

    def test_two_subjects_with_one_name_share_no_word(self):
        found, model, _ = linked("Mercure tourne autour du Soleil.")
        self.assertEqual(len(model.asked), 2)
        self.assertEqual(len(found), 1)
        self.assertEqual(linked("Mercure tourne.", "tourne")[0], [])

    def test_a_word_already_linked_is_settled_and_never_paid_again(self):
        dossiers = library("Le World Wide Web Consortium veille.")
        text = "Le World Wide Web Consortium veille."
        linker = knowledge_links.Linker(dossiers, Model(), lambda text: None)
        linker.learn(20)
        linker.found[key(99)]["texts"] = {links.digest(text): [[3, 17, key(4)]]}
        self.assertEqual(linker.run(40)["left"], 0)
        self.assertEqual([row[2] for row in linker.found[key(99)]["texts"][links.digest(text)]], [key(4)])

    def test_a_target_opens_once_in_a_knowledge_and_never_from_itself(self):
        found, _, _ = linked("Mars est là. Mars encore. Ce Lecteur lit.", more=("Mars toujours.",))
        self.assertEqual(found, [("Mars", "Mars")])

    def test_a_wrong_position_is_refused(self):
        article = library("L’été sur Mars.")[key(99)].entry["article"]
        mark = links.digest(article["lead"])
        for rows in ([[2, 4, key(1)]], [[0, 999, key(1)]], [[5, 9, key(99)]], [[14, 18, key(1)], [14, 18, key(2)]], [[5, 5, key(1)]]):
            with self.subTest(rows=rows), self.assertRaises((Problem, UnicodeDecodeError)):
                links.verified(key(99), article, dict(texts={mark: rows}))
        with self.assertRaises(Problem):
            links.verified(key(99), article, dict(texts={"0" * 64: [[0, 1, key(1)]]}))

    def test_both_instances_keep_their_links_and_a_corrected_text_loses_only_its_own(self):
        dossier = packed(99, "Lecteur", "Mars et le DNS.", "Le Web.")
        lead, second = (links.digest(t) for t in links.texts(dossier.entry["article"]))
        one = exchange.linked(dossier, dict(texts={lead: [[0, 4, key(1)]]}, names=links.named("Lecteur", dict(proper=False, forms=[]))))
        two = exchange.linked(dossier, dict(texts={lead: [[11, 14, key(3)]], second: [[3, 6, key(4)]]}))
        both = exchange.together(one, two)
        self.assertEqual({t for rows in both.links["texts"].values() for _, _, t in rows}, {key(1), key(3), key(4)})
        self.assertEqual(both.entry, dossier.entry)
        self.assertEqual(both.links["names"]["title"], "Lecteur")
        corrected = packed(99, "Lecteur", "Mars, corrigé.", "Le Web.")
        self.assertEqual(list(exchange.carried(both, corrected).links["texts"]), [second])

    def test_links_travel_show_on_the_page_and_vanish_with_their_target(self):
        with tempfile.TemporaryDirectory(prefix="os-links-") as work:
            root = Path(work)
            remote = root / "remote.git"
            sp.run(["git", "init", "-q", "--bare", "--initial-branch=knowledges", str(remote)], check=True)
            sides = [exchange.Exchange(folder=root / name, origin=name, remote=str(remote)) for name in ("forge", "production")]
            real = exchange.Catalogue(exchange.RELEASE).dossiers()
            source, target = next(d for d in real.values() if d.title == "HTTPS"), next(d for d in real.values() if d.title == "HTTP")
            text = source.entry["article"]["lead"].strip()
            start = len(text[:text.index("HTTP,")].encode())
            sides[0].start()
            sides[1].receive()
            self.assertEqual(sides[0].link({source.identity: dict(texts={links.digest(text): [[start, start + 4, target.identity]]})}), 1)
            sides[0].send()
            place = lambda d: "knowledges/" + exchange.tree.dossier(d.identity, exchange.tree.DEFAULT_DEPTH)
            browse = lambda: sides[0].git("show", f"{exchange.LOCAL}:{place(source)}/README.md").decode()
            self.assertIn(f"[HTTP]({os.path.relpath(place(target), place(source))}/README.md)", browse())
            sides[1].receive()
            read = exchange.Catalogue(sides[1].current()).dossiers()[source.identity]
            self.assertEqual(read.entry, source.entry)
            self.assertEqual(sum(map(len, read.links["texts"].values())), 1)
            self.assertEqual(self.page(sides[1], source, text), 1)
            sides[0].accept(exchange.withdraw(target))
            sides[0].send()
            self.assertNotIn("[HTTP](", browse())
            sides[1].receive()
            self.assertEqual(self.page(sides[1], source, text), 0)

    def page(self, side, source, text):
        """How many links the reader draws in this text, with the addresses of the knowledges that are readable."""
        code = ('require "src/PrivateV1/InstalledCatalogue.php"; require "src/PrivateV1/SubjectNavigation.php";'
                'require "src/PrivateV1/TextLinks.php"; require "src/PrivateV1/TextLayout.php";'
                '$d = json_decode(stream_get_contents(STDIN), true); $blocks = App\\PrivateV1\\TextLayout::blocks($d["text"], App\\PrivateV1\\TextLayout::read([$d["id"]]), App\\PrivateV1\\TextLinks::read([$d["id"]]));'
                'echo json_encode(array_merge(...array_column($blocks, 1)), JSON_UNESCAPED_UNICODE);')
        done = sp.run(["php", "-r", code], cwd=APP, input=json.dumps(dict(text=text, id=source.identity)), text=True, capture_output=True, check=True,
                      env=dict(PATH=os.environ["PATH"], OS_KNOWLEDGE_HOME=str(side.folder)))
        shown = " ".join(json.loads(done.stdout))
        plain = links.LINK.sub(lambda m: m.group()[1:m.group().index("]")], shown)
        self.assertEqual(plain.split(), text.split())
        readable = exchange.Catalogue(side.current()).entries
        return sum(m.group().split("](")[1][:-1] in readable for m in links.LINK.finditer(shown))


if __name__ == "__main__":
    unittest.main()
