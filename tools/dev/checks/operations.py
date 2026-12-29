"""Measure the memory, the time and the disk of every operation, and refuse a delivery when one exceeds its limit or has no measure.

python3 -IB tools/dev/checks/operations.py [--knowledges N] [--only reading|exchange|management] [--folder KNOWLEDGE-FOLDER]

It works on a private copy in memory and sends nothing. Without --knowledges it takes the present knowledges, else it adds some until N: their words, their
links and their lengths vary, so that no index gains from a repetition. Each operation runs alone, under the memory limit of the production.
The memory of a page is what PHP asked for. The memory of a program is the resident size of the largest of its processes, those that it starts included.
The time of a page is the middle one of three visits, because another program of the computer can delay one. None may take twice the limit.
What is being written is looked at every 20 milliseconds: a shorter peak is not seen.
A run without any excess leaves a private receipt for the committed code. The acceptance before an integration asks for the two sizes of each part.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import re
import secrets
import shutil
import socket
import stat
import subprocess as sp
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[3]
APP = ROOT / "app"
sys.path.insert(0, str(APP / "bin"))
sys.dont_write_bytecode = True
PRODUCTION = 128  # MiB that the production gives to PHP.
SIZE = 2000  # Knowledges of the second measure.
# What a receipt proves: another version of one of these needs its own measures.
MEASURED = ("app/bin", "app/src", "app/config", "app/public", "app/packages", "app/composer.lock", "tools/dev/checks/operations.py")
PACKAGE = {"Accept": "application/vnd.os.pages+json"}

# Operation: MiB, seconds, MiB of new disk. The same limits hold for the present knowledges and for 2,000.
LIMITS = {
    "reading": {
        "prepare the pages": (128, 60, 80), "prepare the pages beside the visits": (128, 60, 80), "home": (64, .6, 0), "page": (64, .3, 0), "technical view": (64, .3, 0), "reading copy": (64, .3, 0), "domain": (64, .3, 0),
        "search a frequent word": (64, .3, 0), "search a rare word": (64, .3, 0), "search two words": (64, .3, 0), "search a measure": (64, .3, 0), "search a fact": (64, .3, 0), "history": (64, .4, 0),
        "source": (64, .3, 0), "older address": (64, .3, 0), "page unknown": (64, .3, 0), "page during a preparation": (64, .5, 80),
    },
    "exchange": {
        "build the edition again": (128, 90, 250), "add a knowledge": (128, 5, 3), "link a knowledge": (128, 5, 3), "complete a knowledge": (128, 5, 3), "withdraw a knowledge": (128, 5, 3),
        "send": (128, 40, 10), "receive nothing": (128, 5, 1), "receive a knowledge": (128, 10, 5),
    },
    "management": {
        "export a page": (64, .3, 0), "export everything": (64, 5, 0), "older list of every text": (64, 8, 0), "older export of every text": (64, 8, 0),
        "R05 of every text by the site": (64, 10, 0), "older export of a text": (64, .3, 0), "R01": (128, 1, 0), "R02": (128, 1, 0), "R03": (128, 2, 0), "R04": (128, 1, 0), "R05": (128, 1, 0), "R06": (128, 1, 0),
        "R07": (128, 1, 0), "R08": (128, 1, 0), "R09": (128, 1, 0), "R10": (128, 2, 0), "R11": (128, 1, 0), "R12": (128, 1, 0), "R13": (128, 1, 0),
        "R05 of the whole edition": (128, 10, 80), "R13 of the whole edition": (128, 10, 80), "R12 of the whole edition": (128, 40, 80), "deliver an addition": (128, 30, 1), "hold everything after a restoration": (128, 5, 1),
        "K01": (128, 1, 1), "K02": (128, 1, 1), "K06": (128, 1, 1), "K08": (128, 1, 1), "K10": (128, 1, 1), "K11": (128, 1, 1), "choose the cited pages to visit": (128, 20, 5), "A19": (128, 6, 1), "A20": (128, 6, 1), "A21": (128, 6, 1), "O24": (128, 2, 5),
        "look for links": (128, 60, 1), "look for facts": (128, 60, 1), "compare with the plan": (128, 10, 1), "open the texts for a question": (128, 15, 1), "reserve the address of a new text": (128, 60, 1),
    },
}
# MiB of the files that the programs of an operation write at the same moment, whatever their names and whether they stay. This has a limit of its own beside
# the disk that stays, because a temporary file leaves nothing after it.
PASSING = 50
WHOLE = {"prepare the pages": 80, "prepare the pages beside the visits": 80, "page during a preparation": 80, "build the edition again": 250,
         "export everything": 80, "older list of every text": 80, "older export of every text": 80,
         "R05 of every text by the site": 160, "R05 of the whole edition": 160, "R13 of the whole edition": 160, "R12 of the whole edition": 320}  # Two copies for R05: the pages, then the answer.
# The installed subjects as a correction of this site changes them: one more section, with a source of its own.
ADDITION = """require 'vendor/autoload.php'; use App\\PrivateV1\\{ArticleOverlay, PagePreparation, Store};
$id = $argv[1]; $state = (new Store(getenv('OS_PRIVATE_HOME') . '/data'))->transaction(static fn(array $state): array => $state);
PagePreparation::reserve($state, [], [$id], $view); $base = $view['catalog'][$id]; $revision = $base['revision'] + 1;
$source = ['id'=>'source-of-measure', 'title'=>'Measure', 'url'=>'https://example.org/measure', 'locator'=>'1'] + $base['sources'][0];
$change = ['revision'=>$revision, 'lead'=>'', 'leadRefs'=>[], 'facts'=>[], 'relations'=>[], 'sources'=>[$source], 'sections'=>[['heading'=>'Mesure', 'text'=>'Un passage ajouté.', 'refs'=>[$source['id']]]]] + array_diff_key($base, ['variants'=>true]);
echo json_encode(['deliver'=>[$id], 'catalog'=>(object)[], 'catalogVersions'=>(object)[], 'history'=>[], 'localArticleIds'=>[], 'reservedPaths'=>(object)[], 'legacyOverlays'=>[$id=>['origin'=>ArticleOverlay::origin($view, $id),
    'versions'=>[], 'current'=>['mode'=>'corrected', 'enrichment'=>true, 'revision'=>$revision, 'at'=>'2026-12-28T12:00:00+00:00', 'article'=>$change]]]], JSON_THROW_ON_ERROR);"""
HOLD = """require 'vendor/autoload.php'; $state = json_decode(file_get_contents(getenv('OS_PRIVATE_HOME') . '/data/state.json'), true);
$state['catalog']['omniscenda'] = App\\PrivateV1\\ProjectArticle::record(); $state = App\\PrivateV1\\Reconsider::onRestore($state);
exit(count($state['bundleHolds']) > 100 ? 0 : 1);"""
# These operations work on the records of the private store, one page of them at a time. None reads the published knowledges.
APART = {
    "A01 A02 A03 A04 A05 A06 A07 A08 A09 A10 A11 A12 A13 A14 A15 A16 A17 A18 A22 A23 A24 A25 A26 A27 A28 A29 A30 A31": "acquisition plans, whose requests are measured with A19 to A21",
    "D01 D02 D03 D04 D05 D06 D07 D08 D09 D10 D11 D12 D13 D14 D15 D16 D17 D18 D19": "editorial decisions. Their publication reserves an address, which is measured",
    "O01 O02 O03 O04 O05 O06 O07 O08 O09 O10 O11 O12 O13 O14 O15 O16 O17 O18 O19 O20 O21 O22 O23 O25 O26 O27": "accounts, rights, logs and maintenance of the private store",
    "P01 P02 P03 P04 P05 P06 P07 P08 P09 P10 P11 P12 P13 P14": "one proposal or one piece of evidence", "K03 K04 K05": "one request of the queue", "K06 K07 K09 K12": "one published knowledge or one conflict",
    "T01 T02 L01 L02 L03": "one target or one proposal", "C01 C02 C03 C04 C05 C06 C07": "one composition or one medium", "G01 G02 G03 G04 G05": "the settings of the roles",
    "W01 W02 W03 W04 W05 W06 W07 W08 W09 W10 W11 W12": "one job of a worker", "S01 S02 S03": "the profiles of the sources",
}


def copy_of(source, folder):
    """The present edition and its branch, without anything private and without the address of the remote."""
    folder.mkdir(mode=0o700, parents=True)
    name = (source / "current").read_text().strip()
    sp.run(["git", "clone", "-q", "--bare", str(source / "repository"), str(folder / "repository")], check=True, capture_output=True)
    shutil.copytree(source / "editions" / name, folder / "editions" / name)
    (folder / "current").write_text(name + "\n")


def exchange_of(place, name="knowledge"):
    import knowledge_exchange as exchange
    return exchange, exchange.Exchange(folder=place / name, origin="forge", remote=str(place / "remote.git"))


def words(rng, text, invented):
    """The same sentence with other words, so that every knowledge has a vocabulary of its own."""
    return re.sub(r"[a-zà-ÿ]{5,}", lambda found: found[0][:3] + rng.choice(invented) if rng.random() < .3 else found[0], text)


def grow(place, wanted):
    """Add knowledges to the copy until it holds `wanted`."""
    exchange, trade = exchange_of(place)
    rng = random.Random(28)
    syllables = ["ba", "cor", "del", "fin", "gra", "hel", "jun", "kar", "lum", "mor", "nel", "pra", "quin", "ros", "sel", "tor", "ual", "ver", "xan", "zi"]
    invented = ["".join(rng.choices(syllables, k=rng.randint(1, 3))) for _ in range(9000)]
    present = exchange.Catalogue(trade.current(), "forge").dossiers()
    keys, count = list(present), wanted - len(present)
    names = ("article-" + hashlib.sha256(f"measure {n}".encode()).hexdigest()[:24] for n in range(2 * wanted))
    made = [key for key in names if key not in present][:count]  # The copy can already hold some of them.
    known, tip = [*keys, *made], trade.tip(exchange.LOCAL)
    for start in range(0, count, 60):
        batch = []
        for key in made[start:start + 60]:
            model = present[rng.choice(keys)]
            former = model.entry["article"]
            title = " ".join(rng.choice(invented).capitalize() for _ in range(rng.randint(1, 3))) + " " + key[8:14]
            sections = [dict(section, id=f"s{n}", heading=words(rng, section["heading"], invented), text=words(rng, section["text"], invented))
                        for n, section in enumerate(former["sections"] * rng.choice((1, 1, 1, 2, 3))) if n == 0 or rng.random() < .8]
            refs = sections[0]["refs"][:1]
            relations = [dict(kind="related_to", target=target, label="Voir aussi", refs=refs) for target in sorted(set(rng.sample(known, rng.randint(0, 12))) - {key})]
            article = {name: value for name, value in former.items() if name != "variants"} | dict(
                id=key, title=title, slug=title.lower().replace(" ", "-") + "--" + key.encode().hex(), revision=1, sections=sections, relations=relations,
                lead=words(rng, former["lead"], invented), facts=[dict(fact, label=words(rng, fact["label"], invented)) for fact in former["facts"]], policy=dict(former["policy"], attribution=title))
            history = [dict(id=key, revision=1, op="publish", at="2026-12-28T08:00:00+00:00")]
            versions = []
            if rng.random() < .3:
                versions = [article]
                article = dict(article, revision=2, lead=words(rng, article["lead"], invented))
                history.append(dict(id=key, revision=2, op="correct", at="2026-12-28T09:00:00+00:00"))
            batch.append(exchange.pack(key, dict(article=article, versions=versions, history=history), group=model.meta["group"], alias="measure-" + key[8:], filename=key + ".json", origin="forge",
                                       links=dict(names=dict(title=title, forms=[title.split()[0] + " " + rng.choice(invented)], proper=False))))
        commit = trade.commit(tip, batch, f"Add {len(batch)} knowledges")
        trade.git("update-ref", exchange.LOCAL, commit, tip)
        tip = commit
    trade.build()


def sample(entry, key, title):
    """A new knowledge made from a published one."""
    entry = json.loads(json.dumps(entry).replace(entry["article"]["id"], key))
    entry["article"] = {name: value for name, value in entry["article"].items() if name != "variants"} | dict(title=title, slug=title.lower().replace(" ", "-"), revision=1)
    entry["versions"], entry["history"] = [], [dict(id=key, revision=1, op="publish", at="2026-12-28T10:00:00+00:00")]
    return entry


def call(home, op, **data):
    """One operation, as a command of the application."""
    message = dict(op=op, key=(home / "keys/founder.key").read_text().strip(), home=str(home), body=json.dumps(data), path={}, public=op.startswith("R"), cli=True, token=secrets.token_hex(12))
    from v1_api import run
    return run(message)


def php(*args, given="", keep=None, env={}):
    done = sp.run(["php", "-d", f"memory_limit={PRODUCTION}M", *args], cwd=APP, input=given, env=os.environ | env, text=True, stdout=keep or sp.PIPE, stderr=sp.PIPE)
    assert done.returncode == 0, "PHP refused: " + (done.stderr.strip() or "nothing said")[-120:]
    return done.stdout


def step(place, name):
    """One operation of a program, in its own process. What follows a colon names another knowledge of measure."""
    name, _, which = name.partition(":")
    home, key, title = place / "site/instance", "article-" + hashlib.sha256(f"measured{which}".encode()).hexdigest()[:24], "Connaissance de mesure" + which
    facts = json.loads((place / "facts.json").read_bytes())
    if name in ("build the edition again", "add a knowledge", "link a knowledge", "complete a knowledge", "withdraw a knowledge", "send", "receive nothing"):
        exchange, trade = exchange_of(place)
    if name == "prepare the pages beside the visits":
        # The process that a visit starts, with nothing ready before it.
        (place / "beside").mkdir()
        php("bin/prepare-pages.php", "fr", env=dict(OS_PAGE_CACHE=str(place / "beside")))
    elif name == "deliver an addition":
        records = json.loads(php("bin/catalogue.php", "delivery", given=(place / "addition.json").read_text()))
        assert records.keys() == {facts["article"]}, "the addition was not delivered"
    elif name == "hold everything after a restoration":
        php("-r", HOLD)
    elif name == "build the edition again":
        trade.status(inputs=None)
        for path in (place / "knowledge/registry").glob("*"):
            path.unlink()
        trade.build()
    elif name in ("add a knowledge", "complete a knowledge"):
        present = exchange.Catalogue(trade.current(), "forge")
        entry, base = sample(present.entries[facts["article"]][1], key, title), None
        if name.startswith("complete"):
            base = present.dossiers(only=key)[key]
            entry["versions"] = [entry["article"]]
            entry["article"] = dict(entry["article"], revision=2, lead="Une introduction plus longue. " + entry["article"]["lead"])
            entry["history"].append(dict(id=key, revision=2, op="correct", at="2026-12-28T11:00:00+00:00"))
        trade.accept(exchange.pack(key, entry, group="catalogue/non-classe", alias="connaissance-de-mesure" + which.replace(" ", "-"), filename=key + ".json", origin="forge"), base=base, new_title=base is None)
    elif name == "link a knowledge":
        trade.link({key: dict(names=dict(title=title, forms=["Mesure de connaissance"], proper=False))})
    elif name == "withdraw a knowledge":
        trade.accept(exchange.withdraw(exchange.Catalogue(trade.current(), "forge").dossiers()[key]))
    elif name == "send":
        trade.send()
    elif name == "receive nothing":
        trade.receive()
    elif name == "receive a knowledge":
        exchange, trade = exchange_of(place, "other")
        assert trade.receive(), "nothing was received"
    elif name == "look for links":
        import knowledge_links
        exchange, trade = exchange_of(place)
        linker = knowledge_links.Linker(exchange.Catalogue(trade.current(), "forge").dossiers(), None)
        linker.waiting()
    elif name == "choose the cited pages to visit":
        import knowledge_sources
        exchange, trade = exchange_of(place)
        # Nothing leaves the host here: each page answers at once, and holds nothing of the text.
        knowledge_sources.watch(home, exchange.Catalogue(trade.current(), "forge").dossiers(), visit=lambda address: ("", set()))
    elif name == "look for facts":
        import knowledge_details
        exchange, trade = exchange_of(place)
        assert knowledge_details.Reader(exchange.Catalogue(trade.current(), "forge").dossiers(), None).waiting()
    elif name == "compare with the plan":
        import knowledge_subjects
        from title_acquisition import table
        exchange, trade = exchange_of(place)
        catalogue = exchange.Catalogue(trade.current(), "forge")
        rows = table(trade.release, "placements.tsv")
        knowledge_subjects.check(catalogue, {}, knowledge_subjects.topics(rows, catalogue.dossiers()), None, 0)
        knowledge_subjects.sort(trade, catalogue, {}, rows, None, 0)
    elif name == "open the texts for a question":
        import knowledge_questions
        knowledge_questions.library(exchange_of(place)[1]).near("Pourquoi dort-on et que se passe-t-il pendant le sommeil ?")
    elif name == "reserve the address of a new text":
        from v1_public import catalogue_projection
        exchange, trade = exchange_of(place)
        article = sample(exchange.Catalogue(trade.current(), "forge").entries[facts["article"]][1], key, title)["article"]
        catalogue_projection(home, "reserve", dict(localArticleIds=[key], catalog={key: article}, expect=key, legacyOverlays={}, reservedPaths={}))
    else:
        article, edition, revised = facts["article"], facts["edition"], facts["revised"]
        requests = {
            "R01": dict(q="sommeil"), "R02": dict(id=article, depth=1), "R03": dict(id=facts["citation"]), "R04": dict(id=article, depth=2), "R05": dict(scope="selection", targets=[article]),
            "R06": dict(), "R07": dict(id=revised), "R08": dict(id=revised, revision=1), "R09": {"id": revised, "from": 1, "to": 2}, "R10": dict(id=revised, depth=1),
            "R11": dict(id=facts["source"], edition=facts["sourceEdition"]), "K01": dict(), "K02": dict(title="Un titre que personne n’a publié " + secrets.token_hex(3)),
            "K06": dict(id=article), "K08": dict(id=article, title="Un titre que personne n’a publié"), "K10": dict(), "K11": dict(),
            "A19": dict(text="Quelle est la durée du sommeil ?", locale="fr"), "A20": dict(scope="review"), "A21": dict(id=facts.get("request")),
            "O24": dict(scope="instance", destination=str(place / "site/backup.zip")),
        }
        if name.endswith("whole edition"):
            # Through the console, as an operator asks for it.
            (place / "asked.json").write_text(json.dumps(dict(scope="edition")))
            (place / "written").mkdir(exist_ok=True)
            with open(place / "written/whole.json", "w+b") as out:
                php("bin/console", "export:create", "--key-file", str(home / "keys/founder.key"), "--input", str(place / "asked.json"), keep=out)
                out.seek(0)
                receipt = json.loads(out.read(4096).split(b',"package":')[0] + b"}")  # Its head only: the rest stays on the disk.
            if name.startswith("R12"):
                with open(place / "written/request.json", "wb") as asked, open(place / "written/whole.json", "rb") as out:
                    out.seek(out.read(4096).index(b',"package":') + 1)
                    asked.write(b"{")
                    shutil.copyfileobj(out, asked)
                with open(place / "written/report.json", "w+b") as report:  # The report stays on the disk: this measure must not hold it.
                    checked = sp.run(["php", "-d", f"memory_limit={PRODUCTION}M", "bin/console", "export:verify", "--input", str(place / "written/request.json")], cwd=APP, stdout=report, stderr=sp.PIPE)
                    report.seek(0)
                    head = report.read(12)
                    report.seek(max(0, report.seek(0, 2) - 40))
                    assert checked.returncode == 0 and head.startswith(b'{"reports":') and report.read().rstrip().endswith(b'"valid":true}'), "the whole export was not proved: " + checked.stderr.decode()[-120:]
            if name.startswith("R13"):
                assert call(home, "R13", **receipt)["notices"][0]["status"] == "current", "the whole export is not the present one"
        elif name in ("R12", "R13"):
            made = call(home, "R05", scope="selection", targets=[article])
            call(home, name, **(dict(package=made["package"]) if name == "R12" else dict(id=made["id"], cursor=made["cursor"])))
        else:
            found = call(home, name, **requests[name])
            if name == "A19":
                (place / "facts.json").write_text(json.dumps(facts | dict(request=found["id"])))


def disk(*folders):
    seen, total = set(), 0
    for folder in [folder for folder in folders if folder.exists()]:
        for path in folder.rglob("*"):
            info = path.lstat()
            if info.st_ino not in seen:
                seen.add(info.st_ino)
                total += info.st_blocks * 512
    return total


WATCH = """import json, resource, subprocess, sys, time
began = time.time()
done = subprocess.run(sys.argv[1:], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
fault = (done.stderr.strip().splitlines() or ["stopped"])[-1][:160] if done.returncode else ""
print(json.dumps([resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024, time.time() - began, fault]))"""


class Table:
    def __init__(self, title):
        self.bad, self.done = [], set()
        print(f"\n{title}\n{'operation':36} {'memory':>9} {'limit':>6}   {'time':>7} {'limit':>6}   {'disk':>8} {'limit':>5}   {'passing':>8} {'limit':>5}")

    def add(self, name, limits, memory, seconds, space, passing, fault=""):
        most = WHOLE.get(name, PASSING)
        over = [text for text, value, limit in (("memory", memory, limits[0]), ("time", seconds, limits[1]), ("disk", space, limits[2] + .1), ("temporary files", passing, most)) if value > limit]
        verdict = "FAILED " + fault if fault else "EXCEEDS " + " and ".join(over) if over else "ok"
        print(f"{name:36} {memory:5.0f} MiB {limits[0]:6} {seconds:7.2f} s {limits[1]:6} {space:6.1f} MiB {limits[2]:5}   {passing:6.1f} MiB {most:5}  {verdict}", flush=True)
        self.done.add(name)
        if fault or over:
            self.bad.append(f"{name}: {verdict}")


class Passing(threading.Thread):
    """The largest size of what the measured programs are writing: the files open to write, and the new files of an edition that waits to be shown.

    The file of the caller counts with the disk that stays.
    """

    def __init__(self, place):
        super().__init__(daemon=True)
        self.place, self.most, self.over = str(place).encode(), 0, threading.Event()
        self.caller = f"{place}/written/"
        self.editions = [Path(place) / name / "editions/.next.pending" for name in ("knowledge", "other")]

    def run(self):
        while not self.over.wait(.02):
            held = {}
            for process in Path("/proc").glob("[0-9]*"):
                try:
                    # Every measured program knows the folder of the measure.
                    links = list((process / "fd").iterdir()) if self.place in (process / "environ").read_bytes() else []
                except OSError:  # Another account, or already ended.
                    continue
                for link in links:
                    try:
                        info = link.stat()
                        flags = re.search(r"^flags:\s*([0-7]+)", (process / "fdinfo" / link.name).read_text(), re.M)
                        if stat.S_ISREG(info.st_mode) and int(flags[1], 8) & os.O_ACCMODE != os.O_RDONLY and not os.readlink(link).startswith(self.caller):
                            held[info.st_dev, info.st_ino] = info.st_blocks * 512
                    except OSError:  # Closed meanwhile. The others still count.
                        continue
            for folder, _, names in (step for edition in self.editions for step in os.walk(edition)):
                for name in names:
                    try:
                        info = os.lstat(os.path.join(folder, name))
                    except OSError:
                        continue
                    if info.st_nlink == 1:  # The others are shared with the former edition.
                        held[info.st_dev, info.st_ino] = info.st_blocks * 512
            self.most = max(self.most, sum(held.values()))

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *_):
        self.over.set()
        self.join()


def alone(place, env, name, folders):
    """Run one step in its own process, then read what it used: memory, seconds, disk that stays and temporary files."""
    with Passing(place) as passing:
        memory, seconds, space, fault = step_alone(place, env, name, folders)
    return memory, seconds, space, passing.most / 1048576, fault


def step_alone(place, env, name, folders):
    before = disk(*folders)
    # A new process counts the memory of the one that started it. A small one stands between them.
    done = sp.run([sys.executable, "-ISB", "-c", WATCH, sys.executable, "-IB", __file__, "--place", str(place), "--step", name], env=env, capture_output=True, text=True)
    memory, seconds, fault = json.loads(done.stdout.splitlines()[-1])
    return memory, seconds, max(0, disk(*folders) - before) / 1048576, fault


class Site:
    """The local site under the memory limit of the production. Each answer tells what it used."""

    def __init__(self, place, env):
        self.place, ini = place, place / "ini"
        ini.mkdir()
        (ini / "limit.ini").write_text(f"memory_limit={PRODUCTION}M\nauto_prepend_file={place}/first.php\n")
        (place / "first.php").write_text(f"<?php register_shutdown_function(static function (): void {{ file_put_contents('{place}/peak', (string)memory_get_peak_usage(true)); }});")
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            self.port = probe.getsockname()[1]
        self.server = sp.Popen(["php", "bin/private.php", "serve"], cwd=APP, stdout=sp.DEVNULL, stderr=sp.DEVNULL, env=env | dict(OS_PRIVATE_PORT=str(self.port), PHP_INI_SCAN_DIR=f":{ini}"))
        for _ in range(200):
            with socket.socket() as probe:
                if probe.connect_ex(("127.0.0.1", self.port)) == 0:
                    return
            time.sleep(.05)
        raise SystemExit("The local site did not start.")

    def get(self, path, headers={}, data=None):
        """The answer with what it used: memory, seconds and temporary files."""
        with Passing(self.place) as passing:
            answer = self.asked(path, headers, data)
        return *answer, passing.most / 1048576

    def asked(self, path, headers, data):
        (self.place / "peak").unlink(missing_ok=True)
        began = time.time()
        opener = urllib.request.build_opener(type("Stay", (urllib.request.HTTPRedirectHandler,), {"redirect_request": lambda *_: None}))
        try:
            with opener.open(urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data, headers), timeout=180) as reply:
                body, status = reply.read(), reply.status
        except urllib.error.HTTPError as error:
            body, status = error.read(), error.code
        seconds = time.time() - began
        for _ in range(100):
            if (self.place / "peak").exists() and (self.place / "peak").stat().st_size:
                break
            time.sleep(.01)
        return status, body, int((self.place / "peak").read_text() or 0) / 1048576, seconds

    def close(self):
        self.server.terminate()
        self.server.wait(10)


def chosen(place):
    """A knowledge to read, one with several editions, one source and one citation."""
    exchange, trade = exchange_of(place)
    rows = exchange.Catalogue(trade.current(), "forge").registry["rows"]
    article = next((key for key, row in rows.items() if row["title"] == "Sommeil"), next(iter(rows)))
    revised = next((key for key, row in rows.items() if {"1", "2"} <= row["seals"].keys()), article)
    return dict(article=article, revised=revised, count=len(rows))


def reading(table, site, facts, place, env, cache):
    limits, article = LIMITS["reading"], facts["article"]
    (place / "facts.json").write_text(json.dumps(facts))
    before = disk(*cache())
    status, _, memory, seconds, passing = site.get("/fr/wiki/")
    table.add("prepare the pages", limits["prepare the pages"], memory, seconds, (disk(*cache()) - before) / 1048576, passing, "" if status == 200 else f"answer {status}")
    table.add("prepare the pages beside the visits", limits["prepare the pages beside the visits"], *alone(place, env, "prepare the pages beside the visits", [place / "beside"]))
    shutil.rmtree(place / "beside", ignore_errors=True)
    page = json.loads(site.get(f"/api/reader/pages/{article}?lang=fr")[1])
    source = json.loads(site.get(f"/api/reader/search?lang=fr&q=sommeil")[1])
    address, slug = page["url"], page["technical"]["slug"]
    link = re.search(rb'"internal":"[^"]*sources/([0-9a-f]{64})|/fr/sources/([0-9a-f]{64})', site.get(address)[1])
    facts |= dict(edition=source["edition"], source=(link[1] or link[2]).decode())
    # The home view changes nothing, so the second answer is the ordinary one.
    for name, path, expected in (
            ("home", "/fr/wiki/", 200), ("page", address, 200), ("technical view", address + "/technical", 200), ("reading copy", address + "/markdown", 200), ("domain", "/fr/wiki/?domain=medecine", 200),
            ("search a frequent word", "/fr/wiki/?q=eau", 200), ("search a rare word", "/fr/wiki/?q=mitochondrie", 200), ("search two words", "/fr/wiki/?q=guerre+mondiale", 200),
            ("search a measure", "/fr/wiki/?q=montagnes+de+plus+de+4+000+m", 200), ("search a fact", "/fr/wiki/?q=histoire+avant+1900", 200), ("history", f"/fr/history/{facts['revised']}", 200), ("source", f"/fr/sources/{facts['source']}", 200),
            ("older address", "/reader?slug=" + urllib.request.quote(slug), 302), ("page unknown", "/fr/wiki/adresse-inconnue", 404)):
        results = [site.get(path) for _ in range(3)]
        slowest = max(r[3] for r in results)
        fault = f"answer {results[0][0]}" if any(status != expected for status, *_ in results) else f"one visit took {slowest:.2f} s" if slowest > 2 * limits[name][1] else ""
        table.add(name, limits[name], max(r[2] for r in results), sorted(r[3] for r in results)[1], 0, max(r[4] for r in results), fault)
    record = json.loads(site.get(f"/api/reader/sources/{facts['source']}?lang=fr")[1])
    facts |= dict(citation=record["references"][0]["citationId"], sourceEdition=record["edition"] or "unknown")


def renewed(table, site, facts, place, env, cache):
    """A knowledge has just arrived: the visit answers at once, and the next pages are prepared beside it."""
    *_, fault = alone(place, env, "add a knowledge: de passage", ())
    before = disk(*cache())
    status, _, memory, seconds, passing = site.get("/fr/wiki/")
    limit = LIMITS["reading"]["page during a preparation"]
    fault = fault or ("" if status == 200 else f"answer {status}")
    for _ in range(400):
        # The preparation goes on after the answer, so it is followed until its end.
        with Passing(place) as beside:
            found = json.loads(site.get("/api/reader/search?lang=fr&q=connaissance+de+mesure+de+passage")[1])["hits"]
            time.sleep(.25)
        passing = max(passing, beside.most / 1048576)
        if any(hit["title"] == "Connaissance de mesure de passage" for hit in found):
            break
    else:
        fault = fault or "the next pages never came"
    table.add("page during a preparation", limit, memory, seconds, max(0, disk(*cache()) - before) / 1048576, passing, fault)


def measured_code():
    """The programs and the settings of the application, and this command, as they are committed. Nothing when something is not."""
    def git(*args):
        return sp.run(["git", "--no-optional-locks", *args], cwd=ROOT, capture_output=True, text=True)
    if git("status", "--porcelain", "--", *MEASURED).stdout:
        return None
    named = git("rev-parse", *("HEAD:" + name for name in MEASURED))
    return hashlib.sha256(named.stdout.encode()).hexdigest() if named.returncode == 0 else None


def receipt(only, size, count):
    """Keep how many knowledges were measured, so that the gate compares two real sizes."""
    code = measured_code()
    if code is None:
        print("No receipt: the measured code is not committed.")
        return
    path = ROOT / "local/state/measures" / f"{code}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    found = json.loads(path.read_bytes()) if path.exists() else {}
    for group in [only] if only else LIMITS:
        found.setdefault(group, {})[size] = count
    path.write_text(json.dumps(found, indent=1) + "\n")
    print("Receipt", path.relative_to(ROOT))


def undeclared():
    """Every operation of the application is measured here, or is said to read no published knowledge."""
    declared = {name for names in APART for name in names.split()} | {name for rows in LIMITS.values() for name in rows}
    known = {name for file in ("operations.json", "extensions.json") for name in json.loads((APP / "config" / file).read_bytes())}
    return sorted(known - declared)


def measure(args):
    import install
    os.umask(0o077)
    missing = undeclared()
    bad = [f"{name}: no measure and no reason" for name in missing]
    with tempfile.TemporaryDirectory(prefix="os-operations-", dir=args.temporary) as place:
        place = Path(place)
        copy_of(args.folder, place / "knowledge")
        (place / "site").mkdir()
        install.initialize(install.preflight(), place / "site/instance")
        env = dict(PATH=os.environ["PATH"], HOME=str(place), LANG="C.UTF-8", TMPDIR=str(place), OS_PRIVATE_HOME=str(place / "site/instance"), OS_KNOWLEDGE_HOME=str(place / "knowledge"),
                   OS_PAGE_CACHE=str(place / "pages"), OS_KNOWLEDGE_ORIGIN="forge", OS_READER_MODE="public", GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL="/dev/null")
        own = [sys.executable, "-IB", __file__, "--place", str(place)]
        sp.run([*own, "--grow", str(args.knowledges)], env=env, check=True)
        facts = json.loads(sp.run([*own, "--choose"], env=env, check=True, capture_output=True).stdout)
        table = Table(f"{facts['count']} knowledges, each operation alone, PHP under {PRODUCTION} MiB")
        (place / "pages").mkdir()

        def cache():
            return [place / "pages"]
        site = Site(place, env)
        try:
            reading(table, site, facts, place, env, cache)
            (place / "facts.json").write_text(json.dumps(facts))
            if args.only in (None, "reading"):
                renewed(table, site, facts, place, env, cache)
            if args.only in (None, "management"):
                limits = LIMITS["management"]
                whole = json.dumps(dict(scope="edition")).encode()
                for name, path, headers, *data in (("export a page", f"/api/reader/pages/{facts['article']}/export?lang=fr", {}), ("export everything", "/api/reader/package?lang=fr", PACKAGE),
                                            ("older list of every text", "/api/reader?lang=fr", {}), ("older export of every text", "/api/reader/package?lang=fr", {}),
                                            ("R05 of every text by the site", "/v1/exports", {"Content-Type": "application/json"}, whole),
                                            ("older export of a text", f"/api/reader/export?lang=fr&id={facts['article']}", {})):
                    status, body, memory, seconds, passing = site.get(path, headers, *data)
                    held = json.loads(body) if status == 200 else {}
                    held = held["package"]["packages"][0] if "package" in held else held
                    rows = held.get("pages") or held.get("articles") or [held]
                    fault = "" if status == 200 and len(rows) > (facts["count"] // 3 if "every" in name else 0) else f"answer {status}"
                    table.add(name, limits[name], memory, seconds, 0, passing, fault)
                (place / "addition.json").write_text(sp.run(["php", "-r", ADDITION, facts["article"]], cwd=APP, env=env, check=True, capture_output=True, text=True).stdout)
                for name in [name for name in limits if name not in table.done]:
                    table.add(name, limits[name], *alone(place, env, name, [place / "site", place / "knowledge", place / "written"]))
                    shutil.rmtree(place / "written", ignore_errors=True)
            if args.only in (None, "exchange"):
                sp.run(["git", "clone", "-q", "--bare", str(place / "knowledge/repository"), str(place / "remote.git")], check=True, capture_output=True)
                for name, limit in LIMITS["exchange"].items():
                    if name == "send":
                        # The other instance holds everything except what is about to leave.
                        shutil.copytree(place / "knowledge", place / "other", copy_function=os.link)
                        *_, fault = alone(place, env, "add a knowledge: des autres", ())
                        if fault:
                            table.bad.append(f"send: nothing to send, {fault}")
                    folders = [place / ("other" if name == "receive a knowledge" else "knowledge")]
                    table.add(name, limit, *alone(place, env, name, folders))
        finally:
            site.close()
        expected = {name for group, rows in LIMITS.items() if args.only in (None, group) for name in rows}
        bad += table.bad + [f"{name}: no measure" for name in sorted(expected - table.done)]
    print("\nEvery operation holds its limits." if not bad else "\nREFUSED\n" + "\n".join(bad))
    if not bad and (not args.knowledges or args.knowledges >= SIZE):
        receipt(args.only, "more" if args.knowledges else "present", facts["count"])
    return bool(bad)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--knowledges", type=int, default=0, help="Add knowledges until there are this many")
    parser.add_argument("--only", choices=tuple(LIMITS))
    parser.add_argument("--folder", type=Path, default=APP / "var/knowledge", help="The knowledge folder to copy")
    parser.add_argument("--temporary", default="/dev/shm", help="Where the private copy is made")
    for hidden in ("--place", "--step"):
        parser.add_argument(hidden, help=argparse.SUPPRESS)
    parser.add_argument("--grow", type=int, help=argparse.SUPPRESS)
    parser.add_argument("--choose", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.place is None:
        sys.exit(measure(args))
    os.umask(0o077)
    place = Path(args.place)
    if args.step:
        step(place, args.step)
    elif args.choose:
        print(json.dumps(chosen(place)))
    else:
        grow(place, args.grow or 0)


if __name__ == "__main__":
    main()
