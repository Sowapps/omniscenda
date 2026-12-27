"""Render Markdown navigation for the reference catalogue from validated records."""

import csv
import posixpath
from collections import Counter
from functools import cache
from pathlib import Path


ROOT_PAGE = "README.md"
_MARKDOWN = str.maketrans({
    **{char: "\\" + char for char in "\\`*_[]#!~|"},
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
})


def _plain(text):
    return " ".join(text.split()).translate(_MARKDOWN)


def _link(page, target, label):
    relative = posixpath.relpath(target, posixpath.dirname(page) or ".")
    return f"[{_plain(label)}]({relative})"


def _bullets(links):
    return "\n".join("- " + link for link in links)


def _group_label(slug):
    labels = {"epistemologie": "Épistémologie", "geographie": "Géographie", "systeme-solaire": "Système solaire",
              "batiments-et-tours": "Bâtiments et tours", "telescopes": "Télescopes",
              "mathematiques": "Mathématiques", "geometrie": "Géométrie", "rfc": "RFC",
              "mecanismes": "Mécanismes", "cours-d-eau": "Cours d’eau", "non-classe": "Non classé",
              "medecine": "Médecine"}
    return labels.get(slug) or _planned_labels().get(slug) or slug.replace("-", " ").capitalize()


@cache
def _planned_labels():
    """Names of the domains and topics where planned subjects are placed."""
    path = Path(__file__).resolve().parents[2] / "app/catalogue/placements.tsv"
    names = {}
    if not path.is_file():
        return names  # An earlier catalogue has no planned places.
    with path.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream, delimiter="\t", strict=True):
            domain, topic = row["placement"].split("/")
            names[domain] = row["domain_fr"]
            names.setdefault(topic, row["topic_fr"])
    return names


def article_page(article, document, navigation, current_sources, extra):
    """Derive readable current and historical articles from the same structured content."""
    citations = {source["id"]: n for n, source in enumerate(article["sources"], 1)}

    def cited(text, refs):
        numbers = ", ".join(str(citations[key]) for key in refs)
        return _plain(text) + (f" 〔{numbers}〕" if numbers else "")

    lead = navigation + "\n\n" + cited(article["lead"], article.get("leadRefs", []))
    sections = [{"heading": _plain(section["heading"]), "text": cited(section["text"], section["refs"])}
                for section in article["sections"]]
    if article["facts"]:
        lines = []
        for fact in article["facts"]:
            value = fact["value"] if fact["value"] is not None else fact["reason"] or "Inconnu"
            lines.append(cited(f"{fact['label']} — {value}", fact["refs"]))
        sections.append({"heading": "Fiche technique", "text": _bullets(lines)})
    sources = []
    for source in article["sources"]:
        text = (_plain(source["title"]) + " — " + _plain(source["locator"])
                if source["id"] in current_sources else "Référence remplacée depuis cette version.")
        sources.append(f"{citations[source['id']]}. {text}")
    sections.append({"heading": "Sources", "text": "\n".join(sources)})
    return document(_plain(article["title"]), lead, [*sections, *extra])


def subject_labels(entries):
    titles = {identity: row["article"]["title"] for identity, (_, row) in entries.items()}
    titles["omniscenda"] = "OmniScenda"
    counts = Counter(title.casefold() for title in titles.values())
    return {identity: (title, counts[title.casefold()] > 1) for identity, title in titles.items()}


def navigation_index(groups):
    members = {}
    for identity, group in groups.items():
        members.setdefault(group, set()).add(identity)
    domains = {}
    for group in members:
        domain, topic = group.split("/")
        domains.setdefault(domain, set()).add(topic)
    return members, domains


def _domain_page(domain):
    return f"navigation/{domain}/README.md"


def _topic_page(group):
    return f"navigation/{group}.md"


class Navigation:
    """Render individual reading pages using the same catalogue-wide labels and links."""

    def __init__(self, entries, paths, groups, document, revision_path, *, render_article=article_page):
        self.entries = entries
        self.paths = paths
        self.groups = groups
        self.document = document
        self.revision_path = revision_path
        self.render_article = render_article
        self.labels = subject_labels(entries)
        self.members, self.domains = navigation_index(groups)

    def _subject_order(self, identity):
        return self.labels[identity][0].casefold(), identity

    def _subject_link(self, page, identity):
        label, ambiguous = self.labels[identity]
        if ambiguous:
            label += " · " + identity
        return _link(page, self.paths[identity] + "/README.md", label)

    def _related(self, page, article):
        targets = {relation["target"] for relation in article["relations"]} & self.paths.keys()
        if not targets:
            return []
        links = (self._subject_link(page, target) for target in sorted(targets, key=self._subject_order))
        return [{"heading": "Articles liés", "text": _bullets(links)}]

    def catalogue(self, contribution_link=True):
        project = self.paths["omniscenda"]
        links = [
            _link(ROOT_PAGE, project + "/README.md", "Le projet"),
            _link(ROOT_PAGE, project + "/README.en.md", "Project in English"),
        ]
        if contribution_link:
            links.append(_link(ROOT_PAGE, "../tools/dev/knowledge.md", "Guide de contribution"))
        lead = " · ".join(links)
        links = (_link(ROOT_PAGE, _domain_page(domain), _group_label(domain)) for domain in sorted(self.domains))
        raw = self.document("Catalogue des connaissances", lead,
                            [{"heading": "Domaines", "text": _bullets(links)}])
        return ROOT_PAGE, raw

    def domain(self, domain):
        page = _domain_page(domain)
        if domain not in self.domains:
            return page, None
        links = (_link(page, _topic_page(f"{domain}/{topic}"), _group_label(topic))
                 for topic in sorted(self.domains[domain]))
        raw = self.document(_plain(_group_label(domain)), _link(page, ROOT_PAGE, "Catalogue"),
                            [{"heading": "Thèmes", "text": _bullets(links)}])
        return page, raw

    def topic(self, group):
        page = _topic_page(group)
        if group not in self.members:
            return page, None
        domain, topic = group.split("/")
        subjects = sorted(self.members[group], key=self._subject_order)
        links = (self._subject_link(page, identity) for identity in subjects)
        raw = self.document(_plain(_group_label(topic)), _link(page, _domain_page(domain), _group_label(domain)),
                            [{"heading": "Articles", "text": _bullets(links)}])
        return page, raw

    def reading(self, identity, articles=None):
        """Render selected revisions, or all editions of this subject by default."""
        row = self.entries[identity][1]
        current = row["article"]
        if articles is None:
            articles = [*reversed(row["versions"]), current]
        base = self.paths[identity] + "/"
        page = base + "README.md"
        current_sources = {source["id"] for source in current["sources"]}
        files = {}
        for article in articles:
            if article is current:
                group = self.groups[identity]
                domain, topic = group.split("/")
                destination = page
                lead = " · ".join((_link(page, ROOT_PAGE, "Catalogue"),
                                   _link(page, _domain_page(domain), _group_label(domain)),
                                   _link(page, _topic_page(group), _group_label(topic))))
                sections = self._related(destination, article)
                history = [_link(page, base + "record.json", "Fiche structurée (JSON)"),
                           _link(page, base + "history.json", "Historique (JSON)")]
                for old in reversed(row["versions"]):
                    # Only the filtered history can show a revision whose evidence was replaced, even entirely.
                    if {source["id"] for source in old["sources"]} - current_sources:
                        continue
                    revision = old["revision"]
                    archive = self.revision_path(base, revision) + "README.md"
                    history.append(_link(page, archive, f"Version {revision}"))
                sections.append({"heading": "Versions et données", "text": _bullets(history)})
            else:
                revision = article["revision"]
                destination = self.revision_path(base, revision) + "README.md"
                back = _link(destination, page, "Version actuelle")
                lead = f"Archive du dépôt · Version {revision} · {back}"
                sections = self._related(destination, article)
            files[destination] = self.render_article(article, self.document, lead, current_sources, sections)
        return files


def render_navigation(entries, paths, groups, document, revision_path, contribution_link=True):
    """Render the complete reading tree. The caller supplies validated paths and topic assignments."""
    navigation = Navigation(entries, paths, groups, document, revision_path)
    files = dict(navigation.topic(group) for group in sorted(navigation.members))
    files.update(navigation.domain(domain) for domain in sorted(navigation.domains))
    for identity in entries:
        files.update(navigation.reading(identity))
    page, raw = navigation.catalogue(contribution_link)
    files[page] = raw
    return files
