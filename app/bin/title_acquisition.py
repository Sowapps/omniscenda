"""Acquire one knowledge from its title on any instance, then keep it in the branch of knowledges.

python3 -IB bin/title_acquisition.py "Title" [--meaning TEXT | --complete] [--home INSTANCE] [--tokens N]
The text is accepted by OS alone. This code places it, compares it, lays it out and hands it to the exchange.
"""
import argparse
import csv
from contextlib import contextmanager, nullcontext
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import signal
import sys
import tempfile
import time

BIN = Path(__file__).resolve().parent
sys.path.insert(0, str(BIN))
import catalogue_tree as tree  # noqa: E402
from knowledge_exchange import Catalogue, Exchange, Later, Refused, pack, unchanged  # noqa: E402
from knowledge_illustration import opinion, place as place_image  # noqa: E402
from knowledge_losses import compare, forgotten_records  # noqa: E402
from study_run import DEFAULTS, DELIVERY, Stop, StudyRun, lock, need, private  # noqa: E402
from v1_core import digest, identifier, Problem  # noqa: E402
from v1_titles import already, completion, plain, published, reject_published  # noqa: E402
import v1_subjects as subjects  # noqa: E402
import v1_granularity as scope  # noqa: E402

MINUTES, TOKENS = 15, 1_500_000
LAYOUT = 120  # Seconds for the layout, never a reason to refuse.
# Words of a title or of a place that ask for a second look before a subject is said not to touch health.
HEALTH = re.compile(
    r"\b(?:m[ée]dec|m[ée]dic|malad|patholog|syndrom|sympt[ôo]m|diagnos|traitement|th[ée]rap|chirurg|vaccin|infect|cancer|tumeur|douleur|dose|posolog|toxi|poison|"
    r"nutrition|pharmac|allerg|grossesse|n[ée]onat|p[ée]diatr|psychiatr|psycholog|d[ée]pression|suicid|addict|drogue|alcool|tabac|diab[èe]t|glyc[ée]m|hypertens|cardi|insuffisance|"
    r"h[ée]morrag|fracture|br[ûu]lure|r[ée]anim|secours|urgence|contracep|sant[ée]|soin|hygi[èe]ne|nutriment|vitamine|r[ée]gime|je[ûu]ne|virus|bact[ée]ri|parasit|"
    r"[ée]pid[ée]mi|pand[ée]mi|antibio|anesth)|(?:ite|ose|algie|[ée]mie|path[ie]e?|ectomie|plastie|scopie)\b", re.I)


def table(folder, name):
    with (Path(folder) / name).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream, delimiter="\t", strict=True))


class Programme:
    """Where each subject belongs."""

    def __init__(self, release, dossiers=None):
        from knowledge_subjects import topics
        self.rows = topics(table(release, "placements.tsv"), dossiers or {})
        self.places = {row["group"]: row["placement"] for row in self.rows}
        self.subjects = table(release, "subjects.tsv")

    def find(self, title):
        return next((row for row in self.subjects if plain(row["subject_fr"]) == plain(title)), None)

    def place(self, title, invoke, usage, precision=None, previous=None):
        """The subject that the title means, and its place. The programme knows its own subjects, a precision given with the request comes before it.

        The second reader of a clinical subject never depends on that place alone. A doubt is enough, and a word such as « traitement » is looked at twice.
        """
        planned = None if precision else self.find(title)
        row = planned and next(row for row in self.rows if row["group"] == planned["group"])
        try:
            found = subjects.senses(title, invoke, usage, precision=precision, place=row and dict(domain=row["domain_fr"], topic=row["topic_fr"]), topics=None if row else self.rows, previous=previous)
            if row is None:
                need(1 <= found["topic"] <= len(self.rows), "no place was chosen for this title")
                row = self.rows[found["topic"] - 1]
            clinical = found["health"] != "no" or self.health(title, found["meaning"], row, invoke, usage)
        except (RuntimeError, TimeoutError) as error:
            raise failed_check("title selection", error) from None
        return dict(group=row["placement"], clinical=clinical, meaning=found["meaning"], qualifier=found["qualifier"] or row["topic_fr"].lower(),
                    forms=found["forms"])

    @staticmethod
    def health(title, meaning, row, invoke, usage):
        """Every medical place follows the health rules. Elsewhere a word only asks the question, and an agent answers it."""
        if row["placement"].startswith("medecine/"):
            return True
        return bool(HEALTH.search(title) or HEALTH.search(row["placement"])) and subjects.health(title, meaning, dict(domain=row["domain_fr"], topic=row["topic_fr"]), invoke, usage)


def names_of(dossiers, *, visible_only=False):
    """Every name of each published knowledge, with its domain."""
    return {key: ([d.title, *d.links.get("names", {}).get("forms", [])], d.meta["group"].split("/")[0])
            for key, d in dossiers.items() if not visible_only or not d.withdrawn}


class DeliveryLimit(RuntimeError):
    """A check has no authorized time or tokens for another model dispatch."""


def failed_check(stage, error):
    from v1_study_diagnostics import failure
    if isinstance(error, DeliveryLimit):
        return Stop(str(error))
    return Stop(f"{stage} interrupted: {failure(error)}")


def told_apart(dossiers, title, meaning, forms, invoke, usage, apart=()):
    """Published knowledges with one of these names that treat another subject. The same subject is never written twice."""
    known = [key for key in subjects.alike([title, *forms], names_of(dossiers)) if key not in apart]
    if known:
        try:
            twins = subjects.same(title, meaning, [(key, dossiers[key].title, dossiers[key].entry["article"]["lead"]) for key in known], invoke, usage)
        except (RuntimeError, TimeoutError) as error:
            raise failed_check("homonym comparison", error) from None
        need(not twins, already(dossiers[twins[0]].title) if twins else "")
    return known


def checked(folder, article, meaning, invoke, offer=None):
    """The last question before a publication. Its answer and its cost are kept, so that a delivery tried again never pays it twice."""
    import title_naming
    inputs = [meaning, article] + ([offer] if offer else [])
    path, text = Path(folder) / "subject.json", tree.DELIVERY["sha"](tree.encode(inputs))
    row = json.loads(path.read_bytes()) if path.exists() else {}
    if row.get("text") != text:
        usage, verdict = {}, {}
        try:
            other = subjects.treated(article, meaning, invoke, usage, naming=offer, verdict=verdict)
        except (RuntimeError, TimeoutError) as error:
            raise failed_check("subject verification", error) from None
        row = dict(text=text, other=other, tokens=(usage.get("total_tokens") or 0) + row.get("tokens", 0))
        row["namingReview"] = verdict or {"reason": "No supported naming proposal or verdict"}
        row["naming"] = title_naming.accepted(offer, verdict)
        if offer and not row["naming"] and offer["registered"] not in (None, offer["labels"]["en"]):
            row["namingReview"]["registryConflict"] = True
        private(path, row)
    need(row["other"] is None, f"The text treats another subject and stays unpublished: {row['other']}")
    return row["tokens"], row.get("naming")


def accepted(home, key, number):
    """The approved public edition of a study, through the checks of the handoff. Nothing private leaves the study."""
    handoff = runpy.run_path(str(BIN / "publication-handoff.py"))
    with tempfile.TemporaryDirectory(prefix="handoff-", dir=home) as work:
        path = Path(work) / "packet.json"
        handoff["export"](home, [key], "title-acquisition", path)
        packet = json.loads(path.read_bytes())
    delivery = tree.DELIVERY
    entry = delivery["projected_entry"](packet["projection"], delivery["projection"](packet["projection"]), key)
    delivery["entry_revisions"](entry, key)
    need(entry["article"]["revision"] == number, "the study holds another edition")
    return entry


def laid_out(record, invoke, say, usage):
    """A layout never holds the delivery, and a text already short enough costs nothing."""
    from v1_core import Problem
    from v1_layout import PARAGRAPH, lay_out, longest, texts, verified
    if max(longest(text) for text in texts(record) if text.strip()) <= PARAGRAPH:
        return None
    try:
        layout = verified(record, lay_out(record, lambda prompt, schema, model, effort, seconds, **options: invoke(prompt, schema, model, effort, LAYOUT, **options), usage=usage))
        return (json.dumps(layout, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n").encode()
    except (Problem, RuntimeError, TimeoutError, ValueError, KeyError, TypeError) as error:
        usage["pending"] = type(error).__name__
        say(f"no layout: {str(error)[:160]}")
        return None


def layout_once(folder, record, invoke, say):
    """Keep the layout and its cost before the delivery, so that a delivery tried again never pays it twice."""
    path, text = Path(folder) / "layout.json", tree.DELIVERY["sha"](tree.encode(record))
    row = json.loads(path.read_bytes()) if path.exists() else {}
    if row.get("text") != text or row.get("pending"):
        usage = {}
        made = laid_out(record, invoke, say, usage)
        row = dict(text=text, layout=made and made.decode(), tokens=(usage.get("total_tokens") or 0) + row.get("tokens", 0))
        if usage.get("pending"):
            row["pending"] = usage["pending"]
        private(path, row)
    return row


def shared(source, target):
    """An edition never changes, so its files are shared. Another disk receives a copy."""
    try:
        os.link(source, target)
    except OSError:
        shutil.copy2(source, target)


@contextmanager
def study_catalogue(folder, source):
    """Keep the commissioned reader edition available for a cut study and its public handoff."""
    store = folder / "catalogue"
    pointer = store / "current"
    if not pointer.exists():
        name = tree.DELIVERY["sha"]((source / tree.MANIFEST).read_bytes())[:24]
        edition = store / "editions" / name
        edition.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not edition.exists():
            staging = edition.with_suffix(".pending")
            shutil.rmtree(staging, ignore_errors=True)
            shutil.copytree(source, staging, copy_function=shared)
            staging.rename(edition)
            registry = source.parent.parent / "registry" / f"{source.name}.json.z"
            if source.name == name and registry.is_file():
                (store / "registry").mkdir(mode=0o700, exist_ok=True)
                shared(registry, store / "registry" / registry.name)
        pending = pointer.with_suffix(".pending")
        pending.write_text(name + "\n")
        pending.replace(pointer)
    previous = os.environ.get("OS_KNOWLEDGE_HOME")
    os.environ["OS_KNOWLEDGE_HOME"] = str(store)
    try:
        yield store / "editions" / pointer.read_text().strip()
    finally:
        if previous is None:
            os.environ.pop("OS_KNOWLEDGE_HOME", None)
        else:
            os.environ["OS_KNOWLEDGE_HOME"] = previous


def illustrated(folder, former, entry, invoke, deadline):
    """Have an independent reader place the existing image on these exact bytes."""
    assets = former.assets
    if "diagram.json" not in assets:
        return assets, 0
    placement = tree.decode(assets["diagram.json"])
    article = entry["article"]
    digest = tree.DELIVERY["sha"](tree.encode(entry))
    path = folder / "illustration.json"
    row = json.loads(path.read_bytes()) if path.exists() else {}
    if row.get("digest") != digest:
        usage = {}
        seconds = min(60, int(deadline - time.time()))
        need(seconds > 0, "time limit reached before the illustration review")
        try:
            caption, reason = opinion(article, placement, invoke, usage, seconds=seconds)
        except (RuntimeError, TimeoutError, ValueError, KeyError, TypeError) as error:
            raise failed_check("illustration review", error) from None
        row = dict(digest=digest, caption=caption, reason=reason, tokens=usage.get("total_tokens") or 0)
        private(path, row)
    need(row["caption"], "A reader would lose something, the illustration. " + row["reason"])
    return place_image(assets, placement, article, digest, row["caption"]), row["tokens"]


def discovery_cost(old, usage):
    """Keep actual tokens distinct from a reservation after an unmeasured dispatch."""
    from v1_editorial import volume
    actual = usage.get("total_tokens") or 0
    debit = volume(dict(usage=usage)) if usage.get("requests") else actual
    return dict(tokens=old.get("tokens", 0) + actual, counted=old.get("counted", old.get("tokens", 0)) + debit)


def outline(folder, article, base, invoke, seconds, tokens, warn=None):
    """Keep the plan with this study, including across a failure before the first draft."""
    path = folder / "outline.json"
    subject = {k: article[k] for k in ("title", "meaning", "revision") if k in article}
    if base:
        subject["existing"] = subjects.shown(base.entry["article"])
    old = json.loads(path.read_bytes()) if path.exists() else {}
    if old:
        need(old["subject"] == digest(subject), "the outline belongs to another subject or edition")
        if "plan" in old:
            return old
    from v1_editorial import EXPECTED, UNMEASURED
    remaining = tokens - old.get("counted", 0)
    need(seconds > 0, "time limit reached before discovery")
    need(remaining > 0, "token limit reached before discovery")
    warning = dict(stage="discovery and draft")
    if seconds < 120:
        warning["time"] = dict(remaining=seconds, requested=120)
    if remaining < EXPECTED + UNMEASURED:
        warning["tokens"] = dict(remaining=remaining, estimated=EXPECTED + UNMEASURED, roles=1)
    if warn and len(warning) > 1:
        warn(warning)
    usage = {}
    try:
        plan = scope.plan(subject, invoke, usage, min(seconds, 120))
    except (RuntimeError, TimeoutError) as error:
        private(path, dict(subject=digest(subject), pending=type(error).__name__, **discovery_cost(old, usage)))
        raise failed_check("discovery", error) from None
    row = dict(subject=digest(subject), plan=plan, **discovery_cost(old, usage))
    private(path, row)
    return row


def read_outline(folder, record, catalogue, invoke, seconds, say, tokens):
    """An independent check on the accepted edition. Findings stay in the private study."""
    path = folder / "outline.json"
    if not path.exists():
        return 0  # Resume a study commissioned before outlines.
    plan = json.loads(path.read_bytes())["plan"]
    dossiers = catalogue.dossiers()
    names = names_of(dossiers, visible_only=True) if plan["topics"] else {}
    rows = scope.proposals(record, plan, names, dossiers)
    path = folder / "outline-review.json"
    stamp = scope.review_stamp(record, rows)
    old = json.loads(path.read_bytes()) if path.exists() else {}
    if old.get("stamp") == stamp and "pending" not in old:
        return old["tokens"]
    from v1_editorial import EXPECTED
    remaining = tokens - old.get("counted", old.get("tokens", 0))
    if seconds <= 0 or remaining <= 0:
        seconds = 0
    elif seconds < 60 or remaining < EXPECTED:
        say(f"scope review: {seconds}s and {remaining:,} tokens left, estimated 60s and {EXPECTED:,}")
    usage = {}
    row = dict(stamp=stamp, topics=digest(plan["topics"]), subject=record["id"], revision=record["revision"], edition=digest(record))
    try:
        row["additions"] = []
        row["findings"] = scope.review(record, rows, invoke, usage, min(seconds, 120), additions=row["additions"])
        if seconds <= 0 and (rows or scope.passages(record)):
            row["pending"] = "allowance"
    except (RuntimeError, TimeoutError) as error:
        row["pending"] = type(error).__name__
        row["findings"] = scope.review(record, rows, invoke, usage, 0)
    if "pending" in row:
        say("scope review pending: " + row["pending"])
    row.update(discovery_cost(old, usage))
    private(path, row)
    return row["tokens"]


def delivery_spent(folder):
    """The cumulative receipt covers the stage receipts, not an extra charge."""
    def tokens(name):
        path = folder / name
        return json.loads(path.read_bytes()).get("tokens", 0) if path.is_file() else 0
    return max(tokens("delivery-usage.json"), sum(tokens(name) for name in
               ("layout.json", "subject.json", "illustration.json")))


def finish(exchange, study, home, group, invoke, say, folder, forms=(), *, base=None, clinical=None, deadline=None, remaining=None, meaning=None, apart=()):
    """Compare, lay out and keep an accepted edition. The former one stays readable until this one is complete."""
    key, number = study["outcome"]["article"], study["outcome"]["articleRevision"]
    if base is not None:
        need((key, number) == (base.identity, base.revision + 1), "The study returned an unexpected edition.")
    try:
        entry = accepted(Path(home), key, number)
    except Problem as error:
        if error.status >= 500:
            raise Later(f"The accepted text is kept, its handoff waits: {error}") from None
        raise Stop(f"The accepted text cannot be delivered: {error}") from None
    except tree.DELIVERY["Conflict"] as error:
        raise Stop(f"The accepted text cannot be delivered: {error}") from None
    catalogue = Catalogue(exchange.current(), exchange.origin)
    known = catalogue.dossiers(only=key) if base is not None else catalogue.dossiers()
    live = known.get(key)
    if base is not None:
        need(live and (unchanged(live, base) or live.entry == entry), "The published edition changed during completion. Ask again from the current edition.")
        try:
            missing = tree.DELIVERY["check_revision_advance"](tree.DELIVERY["entry_revisions"](base.entry, key), tree.DELIVERY["entry_revisions"](entry, key))
        except tree.DELIVERY["Conflict"] as error:
            raise Stop(f"The edition cannot replace the published one: {error}") from None
        lost = compare(base.entry["article"], entry["article"]) + [f"revision {n}" for n in missing]
        need(not lost, "a reader would lose something, " + ", ".join(lost[:5]))
    elif live:
        need(live.entry == entry, already(live.title))
        # Delivery completed before the receipt. An identical public edition
        # needs no layout or model work, even if a private record disappeared.
        return key, number, delivery_spent(folder)
    else:
        reject_published(published(catalogue), entry["article"]["title"], need)
    assets, image_tokens, subject_tokens = None, 0, 0

    spent = delivery_spent(folder)
    usage_path = folder / "delivery-usage.json"
    prior_usage = json.loads(usage_path.read_bytes()) if usage_path.is_file() else {}
    coverage = dict(unmeasured=prior_usage.get("unmeasured", 0))
    review_path = folder / "outline-review.json"
    reserved = json.loads(review_path.read_bytes()) if review_path.is_file() else {}
    reserved = reserved.get("counted", reserved.get("tokens", 0))

    def bounded(prompt, schema, model, effort, seconds, **options):
        nonlocal spent
        left = int(deadline - time.time()) if deadline is not None else seconds
        if left <= 0:
            raise DeliveryLimit("time limit reached during delivery")
        if remaining is not None and spent + reserved >= remaining:
            raise DeliveryLimit("token limit reached during delivery")
        aggregate = options.pop("usage", None)
        single = {}
        try:
            return invoke(prompt, schema, model, effort, min(seconds, left), usage=single, **options)
        finally:
            charged = single.get("total_tokens") or 0
            if charged or single.get("requests"):
                spent += charged
                if not charged:
                    coverage["unmeasured"] += 1
                private(usage_path, dict(tokens=spent, **coverage))
            if aggregate is not None:
                total = (aggregate.get("total_tokens") or 0) + charged
                aggregate.update(single)
                if total:
                    aggregate["total_tokens"] = total

    naming = None
    if meaning:
        import title_naming
        subject_tokens, naming = checked(folder, entry["article"], meaning, bounded, title_naming.proposal(study, entry["article"]))
    if base is None and meaning:
        usage = {}
        # Another subject with this name can have been published during the writing.
        apart = [*apart, *told_apart(known, entry["article"]["title"], meaning, forms, bounded, usage, apart)]
        subject_tokens += usage.get("total_tokens") or 0
    if base is not None:
        assets, image_tokens = illustrated(folder, base, entry, bounded, deadline)
        need(image_tokens + subject_tokens <= remaining, "token limit reached during the illustration review")
    alias = base.meta["alias"] if base else tree.folder(entry["article"]["title"], key, {d.meta["alias"] for d in known.values()} | {"omniscenda"})
    layout = layout_once(folder, entry["article"], bounded, say)
    free = int(deadline - time.time()) if deadline else 0
    spent = max(spent, subject_tokens + image_tokens + layout["tokens"])
    # The outline reader has a separate cumulative receipt and debits its prior cost itself.
    read_outline(folder, entry["article"], catalogue, invoke, free, say, (remaining or 0) - spent)
    from knowledge_trails import trails
    from knowledge_destinations import identity, pending
    navigation = {}
    trace = trails(study, entry["article"]["sources"])
    if trace:
        navigation["trails"] = trace
    # Only an exact reviewed sense can claim a pending subject. A title alone never binds.
    if not base and pending(known | catalogue.withdrawn, meaning):
        navigation["binding"] = identity(meaning)
    dossier = pack(key, entry, group=group, alias=alias, filename=base.meta["filename"] if base else key + ".json",
                   origin=exchange.origin, assets=assets, layout=layout["layout"] and layout["layout"].encode(),
                   extra=({"clinical": clinical} if clinical is not None else {}) | ({"meaning": meaning} if meaning else {})
                   | ({"navigation": navigation} if navigation else {}) | ({"naming": naming} if naming else {}),
                   # Its other names are known from its first instant, so that the next writing is compared with them.
                   links=dict(names=dict(title=entry["article"]["title"], forms=list(forms))) if forms and base is None else None)
    if base is not None:
        exchange.accept(dossier, base=base)
    else:
        def twin(dossiers):
            new = [k for k in subjects.alike([entry["article"]["title"], *forms], names_of(dossiers)) if k not in apart]
            if new:  # Published a moment ago. The two subjects are compared at the next try, out of the lock.
                raise Later(f"The accepted text is kept, « {dossiers[new[0]].title} » has just been published")

        exchange.accept(dossier, new_title=True, twin=twin)
    return key, number, spent


def worker_counters():
    """Best-effort counters for the dedicated title process, never a service-wide total."""
    data = {}
    try:
        times = os.times()
        data["cpuSeconds"] = times.user + times.system + times.children_user + times.children_system
    except (OSError, AttributeError):
        pass
    try:
        metrics = dict(line.split(': ', 1) for line in Path('/proc/self/io').read_text().splitlines())
        for field in ('read_bytes', 'write_bytes'):
            if field in metrics:
                data[field] = int(metrics[field])
    except (OSError, ValueError):
        pass
    return data


def worker_cost(start):
    if start is None:
        return {}
    return {name:round(value-start[name], 3) for name,value in worker_counters().items()
            if name in start and value >= start[name]}


def acquire(title, exchange, place, *, tokens=TOKENS, minutes=MINUTES, invoke=None, say=print, run=StudyRun,
            complete=False, request=None, target=None, meaning=None, cover=None, previous=None, counters=None):
    """Write one knowledge. `place` holds the private studies, beside the instance and never in the code."""
    started = time.time()
    for name, value in DEFAULTS.items():
        os.environ.setdefault(name, value)
    if invoke is None:
        from model_adapter import invoke
    title = " ".join(title.split())
    need(0 < len(title) <= 200 and title.isprintable(), "give a title of 200 characters at most")
    from v1_editorial import EXPECTED
    need(tokens > 0, "token limit reached before title selection")
    if tokens < EXPECTED:
        say(f"title selection: {tokens:,} tokens left, estimated {EXPECTED:,}")
    source = exchange.current()
    catalogue = Catalogue(source, exchange.origin)
    identity = title_id(title)
    if complete:
        if request is None:
            record = completion(published(catalogue), title, need)
            request = f'{record["id"]}-r{record["revision"]}'
            previous = f'{record["id"]}-r{record["revision"] - 1}'
            prior = Path(place) / "studies" / ("complete-" + identifier(previous))
            receipt = prior / "outline-review.json"
            if receipt.exists() and (prior / "state.json").exists():
                review = json.loads(receipt.read_bytes())
                delivered = json.loads((prior / "state.json").read_bytes()).get("delivered")
                if ("pending" in review and delivered and delivered["article"] == record["id"]
                        and delivered["revision"] == record["revision"]):
                    request = previous
        identity = "complete-" + identifier(request)
    folder = Path(place) / "studies" / identity
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    with lock(folder / "run.lock", "this title is already being acquired"):
        if complete and not (folder / "catalogue/current").exists():
            record = completion(published(catalogue), title, need)
            need(target is None or record["id"] == target, "The published title now names a different knowledge.")
        with study_catalogue(folder, source) if complete else nullcontext() as pinned:
            base, placement_tokens = None, 0
            if complete:
                original = Catalogue(pinned, exchange.origin)
                record = completion(published(original), title, need)
                base = original.dossiers(only=record["id"])[record["id"]]
                record = base.entry["article"]
                group = base.meta["group"]
                recover = forgotten_records(record, base.entry["versions"])
                if len(recover) > 40:
                    say(f"{len(recover) - 40} more earlier statements wait for the next edition")
                article = dict(id=record["id"], revision=record["revision"], title=record["title"], group=group,
                               clinical=None,
                               reason=base.meta.get("reason"), recover=recover[:40], **({"meaning": base.meta["meaning"]} if base.meta.get("meaning") else {}))
                article["clinical"], placement_tokens = judged(folder, base, invoke)
            else:
                begun = folder / "state.json"
                if (folder / "place").exists() and begun.exists() and not json.loads(begun.read_bytes()).get("delivered"):
                    # A study begun before the meanings were asked goes on as it was commissioned. Its place still tells what is expected.
                    place_ = json.loads((folder / "place").read_bytes())
                    row = next(row for row in Programme(exchange.release, catalogue.dossiers()).rows if row["placement"] == place_["group"])
                    article = dict(id=identity, title=title, expected=f"{title}, {row['domain_fr']} / {row['topic_fr']}")
                else:
                    place_ = choose(catalogue, exchange.release, title, folder, invoke, meaning, previous)
                    identity = study_of(place_)
                    folder = Path(place) / "studies" / identity
                    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
                    article = dict(id=identity, title=place_["title"], meaning=place_["meaning"], apart=place_["apart"])
                article |= dict(revision=0, group=place_["group"], clinical=place_["clinical"], forms=place_.get("forms", []))
                placement_tokens = place_["tokens"]
            if cover:
                article["cover"] = cover
            return write_title(article, exchange, folder, folder if complete else place, started, minutes, tokens, invoke, say, run, base, placement_tokens, counters)


def judged(folder, base, invoke):
    """Whether a completion follows the health rules. A missing mark, or one set by the look of a title, is judged once by an agent before the study begins."""
    path, group = folder / "health.json", base.meta["group"]
    if path.exists():
        row = json.loads(path.read_bytes())
        return row["clinical"], row["tokens"]
    marked, usage = base.meta.get("clinical"), {}
    if group.startswith("medecine/") or marked is False:
        return group.startswith("medecine/") or marked, 0
    if (folder / "state.json").exists():  # A study already begun keeps the rules it was given.
        return bool(marked or marked is None and (HEALTH.search(base.title) or HEALTH.search(group))), 0
    from knowledge_subjects import named
    place = named(group)
    try:
        clinical = subjects.health(base.title, base.meta.get("meaning") or base.entry["article"]["lead"][:subjects.LEAD], dict(domain=place["domain_fr"], topic=place["topic_fr"]), invoke, usage)
    except RuntimeError:
        clinical = True  # Without an answer the stricter rules apply. They are recorded, because the study keeps them after a cut.
    private(path, dict(clinical=clinical, tokens=usage.get("total_tokens") or 0))
    return clinical, usage.get("total_tokens") or 0


def title_id(title):
    return "title-" + hashlib.sha256(plain(title).encode()).hexdigest()[:24]


def sense_path(folder, precision):
    suffix = "-" + hashlib.sha256(plain(precision).encode()).hexdigest()[:12] if precision else ""
    return folder / ("sense" + suffix + ".json")


def study_of(chosen):
    """One study for each subject, whatever other subject once had this title."""
    return "title-" + hashlib.sha256(f"{plain(chosen['title'])}\n{chosen['meaning']}".encode()).hexdigest()[:24]


def choose(catalogue, release, title, folder, invoke, precision=None, previous=None):
    """The subject, its place and its title, asked once. A qualifier is added only when another subject already bears the name."""
    chosen = sense_path(folder, precision)
    if chosen.exists():
        row = json.loads(chosen.read_bytes())
        # A study already begun keeps its subject. Before that, a title taken meanwhile is chosen again.
        if (folder.parent / study_of(row) / "state.json").exists() or not any(plain(row["title"]) == plain(dossier.title) for dossier in catalogue.dossiers().values()):
            return row
    if not precision:
        reject_published(published(catalogue), title, need)
    known, usage = catalogue.dossiers(), {}
    found = Programme(release, known).place(title, invoke, usage, precision, previous)
    # Carry the canonical public sense into the independent final subject check.
    # A model's paraphrase must not become a new destination or leak a private precision.
    from knowledge_destinations import pending
    found["meaning"] = pending(known | catalogue.withdrawn, precision, title) or found["meaning"]
    apart = told_apart(known, title, found["meaning"], found["forms"], invoke, usage)
    named = title
    if not subjects.bare(title)[1] and subjects.alike([title], names_of(known)):
        named = f"{title} ({found['qualifier']})"
    reject_published(published(catalogue), named, need)
    result = dict(group=found["group"], clinical=found["clinical"], forms=found["forms"], meaning=found["meaning"], title=named, apart=apart, tokens=usage.get("total_tokens") or 0)
    private(chosen, result)
    return result


def write_title(article, exchange, folder, place, started, minutes, tokens, invoke, say, run, base, placement_tokens, counters=None):
    study_run = run(article, started, folder, place, lambda text, **_: say(text))
    cost = counted = 0
    if (folder / "outline.json").exists() or not (study_run.state.get("homes") or study_run.state.get("delivered")):
        planned = outline(folder, article, base, invoke, int(started + minutes * 60 - time.time()),
                          tokens - placement_tokens, getattr(study_run, "warn", None))
        article["outline"], cost = planned["plan"], planned["tokens"]
        counted = planned.get("counted", cost)
    if not study_run.state.get("delivered"):
        allowance = tokens - counted - placement_tokens
        need(allowance > 0, "token limit reached")
        home, study = study_run.edit(minutes, allowance)
        accepted = time.time()
        spent = study_run.usage()
        try:
            key, number, paid = finish(exchange, study, home, article["group"], invoke, study_run.progress, folder, article.get("forms", ()),
                                       base=base, clinical=article["clinical"], deadline=accepted + DELIVERY,
                                       remaining=allowance - spent.get("counted", spent["tokens"]),
                                       meaning=article.get("meaning") or article.get("expected"), apart=article.get("apart", ()))
        except OSError as error:
            raise Later(f"the text is accepted and kept, its delivery waits: {error.strerror or type(error).__name__}") from None
        study_run.save(delivered=dict(article=key, revision=number, group=article["group"]), layoutTokens=paid,
                       deliveryAttempt=worker_cost(counters),
                       acquisitionSeconds=int(accepted - started), deliverySeconds=int(time.time() - accepted))
    elif (folder / "outline-review.json").exists():
        # An explicit retry may finish a pending reading, never rewrite or redeliver the text.
        prior = json.loads((folder / "outline-review.json").read_bytes())
        if "pending" in prior:
            catalogue = Catalogue(exchange.current(), exchange.origin)
            key = study_run.state["delivered"]["article"]
            live = catalogue.dossiers(only=key).get(key)
            if live and not live.withdrawn and digest(live.entry["article"]) == prior["edition"]:
                spent = study_run.usage()
                left = tokens - placement_tokens - counted - study_run.state["layoutTokens"] - spent.get("counted", spent["tokens"])
                read_outline(folder, live.entry["article"], catalogue, invoke, int(started + minutes * 60 - time.time()), say, left)
    used = study_run.usage()["tokens"] + placement_tokens + cost + study_run.state.get("layoutTokens", 0)
    if (folder / "outline-review.json").exists():
        used += json.loads((folder / "outline-review.json").read_bytes())["tokens"]
    return dict(study_run.state["delivered"], title=article["title"], seconds=int(time.time() - started), tokens=used)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("title")
    parser.add_argument("--home", type=Path, help="Private instance. Default OS_PRIVATE_HOME")
    parser.add_argument("--tokens", type=int, default=TOKENS)
    parser.add_argument("--complete", action="store_true", help="Complete a readable published title.")
    parser.add_argument("--meaning", help="Which subject the title means, when several bear it.")
    parser.add_argument("--reconsider", action="store_true", help="Read earlier sense alternatives from standard input")
    parser.add_argument("--cover", help="One thing that readers asked for, to explain among the rest.")
    parser.add_argument("--request", help="Keep the study under this scheduled request ID.")
    parser.add_argument("--target", help="Published identity selected by the request.")
    args = parser.parse_args()
    os.umask(0o077)
    try:
        home = Path(args.home or os.environ["OS_PRIVATE_HOME"])
        exchange = Exchange(home, say=lambda text: print(text, flush=True))
        done = acquire(args.title, exchange, home.parent, tokens=args.tokens, say=lambda text: print(text, flush=True),
                       complete=args.complete, request=args.request, target=args.target, meaning=args.meaning, cover=args.cover,
                       previous=json.load(sys.stdin) if args.reconsider else None, counters=worker_counters())
        print("ACQUIRED " + json.dumps(done, ensure_ascii=False))
    except subjects.Choose as question:
        sys.exit("CHOOSE " + json.dumps(question.choices, ensure_ascii=False))
    except Later as reason:
        sys.exit(f"LATER {args.title}: {reason}")
    except (Stop, Refused) as reason:
        sys.exit(f"NOT ACQUIRED {args.title}: {reason}")
    except Exception as reason:  # The host or this code failed. That says nothing about the title.
        sys.exit(f"LATER {args.title}: {type(reason).__name__} {reason}")


if __name__ == "__main__":
    # A stop from the caller also closes the model client, which runs in its own session.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit("stopped"))
    main()
