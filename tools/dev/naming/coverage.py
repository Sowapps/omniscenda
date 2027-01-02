"""Generate a standalone French report from two local catalogue observations."""

import argparse
from contextlib import contextmanager, ExitStack
from dataclasses import dataclass
from datetime import datetime, timezone
from html import escape
import json
import os
from pathlib import Path
import stat
import sys
import uuid
from zoneinfo import ZoneInfo


DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
READ_FILE = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
STALE_SECONDS = 600

CAUSES = {
    "clear": ("Sans alerte", "Relire et confirmer les deux slugs."),
    "unregistered-type": ("Type non enregistré", "Documenter le type et vérifier son inscription au registre."),
    "unknown-type": ("Type inconnu", "Identifier le type à partir d’une définition citée."),
    "length": ("Longueur", "Proposer un nom court qui distingue le sujet, puis contrôler les deux slugs."),
    "move": ("Changement proposé", "Vérifier le nouveau slug et la conservation des anciens liens."),
    "conflict": ("Conflit", "Vérifier à quel sujet revient chaque slug et préserver les liens établis."),
    "other": ("Autre cause", "Examiner le diagnostic de la mesure et préciser la cause."),
    "missing-slug": ("Slug manquant", "Retrouver les deux slugs dans une nouvelle mesure."),
    "absent": ("Absence", "Retrouver la fiche dans la prochaine mesure et expliquer son absence."),
}


@dataclass(frozen=True)
class Row:
    title: str
    fr: str
    en: str
    reason: str
    verified: bool
    previously_verified: bool = False
    languages: tuple = ()
    examined: bool = False

    @property
    def diagnoses(self):
        return tuple(v if v in CAUSES else "other" for v in self.languages)

    @property
    def slugs(self):
        return self.fr, self.en

    @property
    def cause(self):
        if self.reason in ("clear", "unregistered-type") and not all(s.strip() for s in self.slugs):
            return "missing-slug"
        if self.reason in ("clear", "unregistered-type", "unknown-type", "length", "conflict", "move"):
            return self.reason
        return "other"

    @property
    def stable(self):
        return self.cause in ("clear", "unregistered-type")

    @property
    def reviewed(self):
        return self.cause == "clear" and self.verified


@dataclass(frozen=True)
class Snapshot:
    edition: str
    observed: datetime
    rows: dict[str, Row]


@dataclass(frozen=True)
class Comparison:
    before: Row | None
    now: Row | None

    @property
    def row(self):
        return self.now if self.now is not None else Row("Fiche retirée", "", "", "absent", False)

    @property
    def scope(self):
        if self.now is None:
            return "absent"
        return "arrival" if self.before is None else "baseline"

    @property
    def cause(self):
        return self.now.cause if self.now is not None else "absent"

    @property
    def changed(self):
        return self.scope == "baseline" and self.before.slugs != self.now.slugs

    @property
    def lost_stability(self):
        return self.scope == "baseline" and self.before.stable and not self.now.stable

    @property
    def lost_review(self):
        return self.now is not None and not self.now.reviewed and (
            self.now.previously_verified or (self.before is not None and self.before.reviewed))

    @property
    def regression(self):
        return (self.changed and not self.now.reviewed) or self.lost_stability or self.lost_review

    @property
    def action(self):
        if self.regression:
            return "Comparer à la référence et expliquer l’écart. " + CAUSES[self.cause][1]
        if self.now is not None and self.now.reviewed:
            return "Contrôler de nouveau lors de la prochaine mesure."
        return CAUSES[self.cause][1]


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key.")
        result[key] = value
    return result


def parse_snapshot(data, label):
    try:
        value = json.loads(data.decode("utf-8"), object_pairs_hook=unique_object)
        if not isinstance(value, dict) or not isinstance(value.get("rows"), list):
            raise ValueError
        edition = value["edition"]
        observed = value["observed"]
        if not isinstance(edition, str) or type(observed) not in (int, float):
            raise ValueError
        edition.encode("utf-8")
        observed = datetime.fromtimestamp(observed, timezone.utc)
        rows = {}
        for record in value["rows"]:
            if not isinstance(record, dict):
                raise ValueError
            key, title, fr, en, reason = (
                record[field] for field in ("id", "title", "fr", "en", "reason")
            )
            verified = record["verified"]
            if not all(isinstance(item, str) for item in (key, title, fr, en, reason)):
                raise ValueError
            for item in (key, title, fr, en, reason):
                item.encode("utf-8")
            if not key or key in rows or type(verified) is not bool:
                raise ValueError
            langs = record.get("languages", [])
            if not isinstance(langs, list) or len(langs) not in (0, 2) or not all(isinstance(v, str) for v in langs):
                raise ValueError
            rows[key] = Row(title, fr, en, reason, verified, record.get("previouslyVerified") is True, tuple(langs),
                            record.get("examined") is True)
        return Snapshot(edition, observed, rows)
    except (ValueError, KeyError, OverflowError, OSError):
        raise ValueError(f"{label} is not a valid observation.") from None


def stamp(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


@contextmanager
def file_location(path):
    """Pin each directory without traversing symbolic links."""
    directory = os.open(path.anchor or ".", DIRECTORY)
    try:
        for part in path.parent.parts[len(Path(path.anchor).parts):]:
            child = os.open(part, DIRECTORY, dir_fd=directory)
            os.close(directory)
            directory = child
        yield directory, path.name
    finally:
        os.close(directory)


def destination_stamp(location):
    directory, name = location
    try:
        info = os.stat(name, dir_fd=directory, follow_symlinks=False)
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("Destination must be a regular file or absent.")
    return stamp(info)


def read_file(location, label):
    directory, name = location
    with os.fdopen(os.open(name, READ_FILE, dir_fd=directory), "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise ValueError(f"{label} must be a regular file.")
        data = stream.read()
        if stamp(info) != stamp(os.fstat(stream.fileno())):
            raise ValueError(f"{label} changed during the read.")
        return data


@contextmanager
def staged_file(location, data, mode=0o644):
    directory, _ = location
    temporary = f".coverage-{uuid.uuid4().hex}.tmp"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
    fd = os.open(temporary, flags, 0o600, dir_fd=directory)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fchmod(stream.fileno(), mode)
            os.fsync(stream.fileno())
        yield temporary
    finally:
        try:
            os.unlink(temporary, dir_fd=directory)
        except FileNotFoundError:
            pass


def install_file(location, temporary, expected):
    directory, name = location
    if expected is None:
        os.link(temporary, name, src_dir_fd=directory, dst_dir_fd=directory, follow_symlinks=False)
    else:
        if destination_stamp(location) != expected:
            raise ValueError("Destination changed during generation.")
        os.replace(temporary, name, src_dir_fd=directory, dst_dir_fd=directory)
    os.fsync(directory)


def comparison_rows(baseline, current):
    records = [
        Comparison(row, current.rows.get(key)) for key, row in baseline.rows.items()
    ]
    records.extend(
        Comparison(None, row) for key, row in current.rows.items() if key not in baseline.rows
    )
    return sorted(records, key=lambda record: (record.row.title.casefold(), record.row.slugs))


def ratio(count, total):
    if not total:
        return "0 / 0"
    percentage = f"{100 * count / total:.1f}".replace(".", ",")
    return f"{count} / {total} <small>({percentage} %)</small>"


def time_element(observed, paris):
    local = observed.astimezone(paris)
    return f'<time datetime="{observed.isoformat()}">{local:%d/%m/%Y à %H:%M:%S}</time>'


def render_record(record):
    row = record.row
    flags = []
    if record.now is not None:
        if row.reviewed:
            flags.append("Vérifiée")
        elif row.stable:
            flags.append("Stable")
        else:
            flags.append("À résoudre")
    if record.scope == "arrival":
        flags.append("Ajout")
    if record.regression:
        flags.append("Régression à examiner")
    if record.changed:
        flags.append("Slugs modifiés")
    if record.lost_stability:
        flags.append("Stabilité perdue")
    if record.lost_review:
        flags.append("Vérification perdue")
    causes = " ".join(sorted({record.cause, *row.diagnoses} - ({"clear"} if record.cause != "clear" else set())))
    cause = CAUSES[record.cause][0]
    if len(set(row.diagnoses)) > 1:
        cause = " · ".join(f"{lang} {CAUSES[c][0]}" for lang, c in zip(("FR", "EN"), row.diagnoses))
    slug_heading = "Derniers slugs observés" if record.now is None else "Slugs observés"
    slugs = "".join(
        f'<div><dt>{lang}</dt><dd><bdi>{escape(slug)}</bdi></dd></div>'
        if slug.strip() else f"<div><dt>{lang}</dt><dd>Non mesuré</dd></div>"
        for lang, slug in zip(("FR", "EN"), row.slugs)
    )
    if row.examined:
        flags.append("Termes examinés")
    badge = "".join(f"<span>{flag}</span>" for flag in flags)
    return f"""<li class="record" data-cause="{record.cause}" data-causes="{causes}" data-scope="{record.scope}"
    data-regression="{str(record.regression).lower()}">
  <h3><bdi>{escape(row.title) if row.title.strip() else "Titre non renseigné"}</bdi></h3>
  <div class="badges"><span>{cause}</span>{badge}</div>
  <dl aria-label="{slug_heading}">{slugs}</dl>
  <p><strong>Prochaine action</strong> {record.action}</p>
</li>"""


STYLE = """
:root { color-scheme: light; font-family: system-ui, sans-serif; color: #172f2a; background: #edf2ee; }
* { box-sizing: border-box; }
body { margin: 0; line-height: 1.55; }
header { background: #163d32; color: #fff; padding: 2rem 0 3rem; }
.wrap { width: min(100% - 2rem, 66rem); margin-inline: auto; }
main { padding-bottom: 3rem; }
h1, h2, h3, p { margin: 0; }
h1 { font-family: Georgia, serif; font-size: clamp(2.15rem, 5vw, 3.6rem); font-weight: 500; line-height: 1.08; }
h2 { font-size: 1.35rem; margin-bottom: .6rem; }
h3 { font-size: 1.12rem; line-height: 1.28; }
p, h3, dd { overflow-wrap: anywhere; }
header p { color: #d7eee3; margin-top: .55rem; }
.notice { background: #fff; border: 1px solid #bdcfc4; border-radius: .75rem; padding: .8rem 1rem; margin: -1.35rem 0 1.5rem; }
.notice[data-stale="true"] { background: #fff4d8; border-color: #b57d2a; color: #5a380b; }
section + section { margin-top: 1.65rem; }
.metrics, .records { list-style: none; padding: 0; margin: 0; }
.metrics { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 14rem), 1fr)); gap: .65rem; }
.metrics li, .record { background: #fff; border: 1px solid #cad9d0; border-radius: .75rem; padding: .9rem 1rem; }
.metrics strong { font-size: 1.33rem; display: block; font-variant-numeric: tabular-nums; }
.metrics small { white-space: nowrap; font-size: .82rem; }
.notes, .previous, output { color: #415a51; font-size: .93rem; margin-top: .7rem; }
.filters { display: flex; flex-wrap: wrap; gap: .65rem; }
.filters label { flex: 1 1 13rem; }
select { display: block; width: 100%; color: inherit; background: #fff; border: 1px solid #73877c;
         border-radius: .5rem; padding: .55rem; min-height: 2.75rem; font: inherit; }
select:focus-visible { outline: 3px solid #1a7155; outline-offset: 2px; }
output { display: block; margin-bottom: .55rem; }
.records { display: grid; gap: .65rem; grid-template-columns: repeat(auto-fit, minmax(min(100%, 25rem), 1fr)); }
.record[data-regression="true"], .record[data-scope="absent"] { border-inline-start: .25rem solid #a66829; }
.record p { margin-top: .55rem; }
.badges { display: flex; flex-wrap: wrap; gap: .35rem; margin-top: .45rem; }
.badges span { background: #e8f2ed; border-radius: .35rem; padding: .12rem .45rem; font-size: .83rem; }
dl { margin: .65rem 0 0; }
dl div { display: grid; grid-template-columns: 2.3rem minmax(0, 1fr); gap: .4rem; }
dt { color: #3a5549; font-size: .85rem; }
dd { margin: 0; }
[hidden] { display: none !important; }
"""


SCRIPT = """
(() => {
  const freshness = document.querySelector('#freshness');
  const expires = Number(freshness.dataset.expires);
  function checkFreshness() {
    const stale = Date.now() >= expires;
    const message = stale
      ? 'Mesure périmée · Utiliser une nouvelle observation.'
      : 'Mesure à jour · Périmée 10 minutes après son observation.';
    if (freshness.textContent !== message) freshness.textContent = message;
    freshness.dataset.stale = String(stale);
  }
  checkFreshness();
  const delay = expires - Date.now();
  if (delay > 0) setTimeout(checkFreshness, Math.min(delay, 60000));
  setInterval(checkFreshness, 1000);
  document.addEventListener('visibilitychange', checkFreshness);
  window.addEventListener('pageshow', checkFreshness);

  const filters = document.querySelector('#filters');
  const cause = document.querySelector('#cause');
  const scope = document.querySelector('#scope');
  const count = document.querySelector('#shown');
  const rows = [...document.querySelectorAll('.record')];
  function filterRows() {
    let visible = 0;
    for (const row of rows) {
      const match = scope.value === 'all' || scope.value === row.dataset.scope ||
        (scope.value === 'regression' && row.dataset.regression === 'true');
      row.hidden = !match || (cause.value !== 'all' && !row.dataset.causes.split(' ').includes(cause.value));
      if (!row.hidden) visible += 1;
    }
    count.textContent = visible === 0
      ? 'Aucune fiche pour cette sélection.'
      : visible + ' sur ' + rows.length + ' fiches affichées';
  }
  const saved = new URLSearchParams(location.hash.slice(1));
  for (const select of [cause, scope]) {
    const value = saved.get(select.name);
    if ([...select.options].some(option => option.value === value)) select.value = value;
  }
  filters.hidden = false;
  filterRows();
  filters.addEventListener('change', () => {
    filterRows();
    const selection = new URLSearchParams();
    for (const select of [cause, scope]) {
      if (select.value !== 'all') selection.set(select.name, select.value);
    }
    try {
      history.replaceState(null, '', '#' + selection.toString());
    } catch (error) {
      // Some embedded Share views deny history access.
    }
  });
  setTimeout(() => location.reload(), 60000);
})();
"""


def render(baseline, current):
    records = comparison_rows(baseline, current)
    total = len(baseline.rows)
    baseline_stable = sum(row.stable for row in baseline.rows.values())
    baseline_reviewed = sum(row.reviewed for row in baseline.rows.values())
    present = [record.now for record in records if record.scope == "baseline"]
    stable = sum(row.stable for row in present)
    verified = sum(row.reviewed for row in present)
    examined = sum(row.examined for row in present)
    clear = sum(row.cause == "clear" for row in present)
    absent = sum(record.scope == "absent" for record in records)
    regressed = sum(record.regression for record in records)
    arrivals = [record.now for record in records if record.scope == "arrival"]
    arrival_stable = sum(row.stable for row in arrivals)
    arrival_reviewed = sum(row.reviewed for row in arrivals)
    cause_counts = dict.fromkeys(CAUSES, 0)
    for record in records:
        for c in {record.cause, *record.row.diagnoses}:
            if c != "clear" or record.cause == "clear":
                cause_counts[c] += 1
    options = "".join(
        f'<option value="{key}">{label} ({cause_counts[key]})</option>'
        for key, (label, _) in CAUSES.items() if cause_counts[key]
    )
    cards = "\n".join(render_record(record) for record in records)
    paris = ZoneInfo("Europe/Paris")
    expiration = int(current.observed.timestamp() * 1000) + STALE_SECONDS * 1000
    stale = datetime.now(timezone.utc).timestamp() * 1000 >= expiration
    freshness = (
        "Mesure périmée · Utiliser une nouvelle observation." if stale else
        "Fraîcheur à confirmer. La mesure expire 10 minutes après son observation."
    )
    return f"""<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Couverture des slugs · Omniscenda</title>
<style>{STYLE}</style>
</head>
<body>
<header><div class="wrap">
  <h1>Couverture des slugs</h1>
  <p>Édition <bdi>{escape(current.edition)}</bdi> · Observée le {time_element(current.observed, paris)}</p>
</div></header>
<main class="wrap">
  <p class="notice" id="freshness" role="status" data-stale="{str(stale).lower()}"
    data-expires="{expiration}">{freshness}</p>
  <section>
    <h2>Progression sur la référence</h2>
    <ul class="metrics">
      <li>Sans alerte <strong>{ratio(clear, total)}</strong></li>
      <li>Stables avec alerte <strong>{ratio(stable - clear, total)}</strong></li>
      <li>À corriger <strong>{ratio(len(present) - stable, total)}</strong></li>
      <li>Vérifiées <strong>{ratio(verified, total)}</strong></li>
      <li>Termes examinés <strong>{ratio(examined, total)}</strong></li>
      <li>Absences <strong>{ratio(absent, total)}</strong></li>
      <li>Régressions à examiner <strong>{ratio(regressed, total)}</strong></li>
      <li>Ajouts <strong>{len(arrivals)}</strong>{arrival_stable} stables · {arrival_reviewed} vérifiées</li>
    </ul>
    <p class="notes">Référence du {time_element(baseline.observed, paris)} · Édition
    <bdi>{escape(baseline.edition)}</bdi> · {total} fiches, dont {baseline_stable} stables et {baseline_reviewed}
    vérifiées à l’origine. Un examen linguistique peut encore appeler une correction. La vérification
    couvre aussi les deux slugs et leurs anciens liens.</p>
    <p class="notes">Une régression à examiner signale un changement de slug non vérifié ou une perte de stabilité
    ou de vérification. Les absences restent dans la référence et les ajouts sont comptés à part.</p>
  </section>
  <section>
    <h2>Fiches de connaissance</h2>
    <div class="filters" id="filters" hidden>
      <label>Cause<select name="cause" id="cause">
        <option value="all">Toutes les causes</option>{options}
      </select></label>
      <label>Périmètre<select name="scope" id="scope">
        <option value="all">Toutes les fiches</option>
        <option value="baseline">Référence présente</option>
        <option value="absent">Absences</option>
        <option value="regression">Régressions à examiner</option>
        <option value="arrival">Ajouts</option>
      </select></label>
    </div>
    <output id="shown" for="cause scope">{len(records)} fiches affichées</output>
    <ul class="records" aria-label="Fiches">{cards}</ul>
  </section>
</main>
<script>{SCRIPT}</script>
</body>
</html>
""".encode("utf-8")


def generate(args):
    with ExitStack() as stack:
        paths = (args.input, args.base, args.output)
        if any(not path.name or path.name == ".." for path in paths):
            raise ValueError("Expected three file paths.")
        locations = [stack.enter_context(file_location(path)) for path in paths]
        keys = {(stamp(os.fstat(directory))[:2], name) for directory, name in locations}
        if len(keys) != len(paths):
            raise ValueError("INPUT, BASE and OUTPUT must be distinct files.")
        source, base, output = locations
        base_stamp = destination_stamp(base)
        output_stamp = destination_stamp(output)
        if args.init and base_stamp is not None:
            raise ValueError("BASE already exists and is frozen.")
        if not args.init and base_stamp is None:
            raise ValueError("BASE is missing. Initialize it explicitly.")
        if output_stamp is not None:
            source_stat = os.stat(source[1], dir_fd=source[0], follow_symlinks=False)
            if output_stamp[:2] == stamp(source_stat)[:2] or (
                base_stamp is not None and output_stamp[:2] == base_stamp[:2]
            ):
                raise ValueError("OUTPUT must not alias an observation.")
        data = read_file(source, "INPUT")
        current = parse_snapshot(data, "INPUT")
        baseline = current if args.init else parse_snapshot(read_file(base, "BASE"), "BASE")
        report = render(baseline, current)
        with staged_file(output, report) as pending:
            if args.init:
                with staged_file(base, data, 0o600) as frozen:
                    install_file(base, frozen, None)
            install_file(output, pending, output_stamp)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", metavar="INPUT.json", type=Path)
    parser.add_argument("base", metavar="BASE.json", type=Path)
    parser.add_argument("output", metavar="OUTPUT.html", type=Path)
    parser.add_argument("--init", action="store_true", help="freeze the first baseline")
    try:
        generate(parser.parse_args())
    except ValueError as error:
        print(f"Coverage report: {error}", file=sys.stderr)
        return 1
    except (OSError, OverflowError, KeyError) as error:
        detail = error.__class__.__name__
        print(f"Coverage report: file or observation unavailable ({detail}).", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
