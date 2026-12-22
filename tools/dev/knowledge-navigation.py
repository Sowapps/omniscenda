"""Render Markdown navigation for the reference catalogue from validated records."""

import posixpath
from collections import Counter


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
    labels = {"geographie": "Géographie", "systeme-solaire": "Système solaire",
              "batiments-et-tours": "Bâtiments et tours", "telescopes": "Télescopes",
              "mathematiques": "Mathématiques", "geometrie": "Géométrie", "rfc": "RFC",
              "mecanismes": "Mécanismes", "cours-d-eau": "Cours d’eau", "non-classe": "Non classé"}
    return labels.get(slug, slug.replace("-", " ").capitalize())


def article_page(article, document, navigation, extra=()):
    """Derive readable current and historical articles from the same structured content."""
    citations = {source["id"]: n for n, source in enumerate(article["sources"], 1)}

    def cited(text, refs):
        numbers = ", ".join(str(citations[key]) for key in refs)
        return _plain(text) + (f" 〔{numbers}〕" if numbers else "")

    lead = navigation + "\n\n" + cited(article["lead"], article.get("leadRefs", []))
    sections = [{"heading": _plain(section["heading"]), "text": cited(section["text"], section["refs"])}
                for section in article["sections"]]
    sections.append({"heading": "Sources", "text": "\n".join(
        f"{citations[s['id']]}. {_plain(s['title'])} — {_plain(s['locator'])}" for s in article["sources"])})
    return document(_plain(article["title"]), lead, [*sections, *extra])


def render_navigation(entries, paths, groups, document, revision_path):
    """Render the complete reading tree. The caller supplies validated paths and topic assignments."""
    root = "README.md"
    index = {}
    titles = {identity: row["article"]["title"] for identity, (_, row) in entries.items()}
    titles["omniscenda"] = "OmniScenda"
    counts = Counter(value.casefold() for value in titles.values())
    for identity in entries:
        domain, theme = groups[identity].split("/")
        index.setdefault(domain, {}).setdefault(theme, []).append(identity)

    def subject_order(identity):
        return titles[identity].casefold(), identity

    def subject_link(page, identity):
        label = titles[identity]
        if counts[label.casefold()] > 1:
            label += " · " + identity
        return _link(page, paths[identity] + "/README.md", label)

    files = {}
    domains = []
    for domain, themes in sorted(index.items()):
        domain_page = f"navigation/{domain}/README.md"
        domain_label = _group_label(domain)
        domains.append(_link(root, domain_page, domain_label))
        theme_links = []
        for theme, subjects in sorted(themes.items()):
            theme_page = f"navigation/{domain}/{theme}.md"
            theme_label = _group_label(theme)
            theme_links.append(_link(domain_page, theme_page, theme_label))
            subjects = sorted(subjects, key=subject_order)
            files[theme_page] = document(
                _plain(theme_label), _link(theme_page, domain_page, domain_label),
                [{"heading": "Articles", "text": _bullets(subject_link(theme_page, i) for i in subjects)}],
            )
            for identity in subjects:
                folder = paths[identity]
                page = folder + "/README.md"
                row = entries[identity][1]
                lead = " · ".join((_link(page, root, "Catalogue"), _link(page, domain_page, domain_label),
                                  _link(page, theme_page, theme_label)))
                sections = []
                targets = {relation["target"] for relation in row["article"]["relations"]}
                if targets:
                    sections.append({"heading": "Articles liés", "text": _bullets(
                        subject_link(page, target) for target in sorted(targets, key=subject_order)
                    )})
                history = [_link(page, folder + "/record.json", "Fiche structurée (JSON)"),
                           _link(page, folder + "/history.json", "Historique (JSON)")]
                for previous in reversed(row["versions"]):
                    revision = previous["revision"]
                    old = revision_path(folder + "/", revision) + "README.md"
                    history.append(_link(page, old, f"Version {revision}"))
                    back = _link(old, page, "Version actuelle")
                    files[old] = article_page(previous, document, f"Version {revision} · {back}")
                sections.append({"heading": "Versions et données", "text": _bullets(history)})
                files[page] = article_page(row["article"], document, lead, sections)
        files[domain_page] = document(_plain(domain_label), _link(domain_page, root, "Catalogue"),
                                      [{"heading": "Thèmes", "text": _bullets(theme_links)}])

    project = paths["omniscenda"]
    lead = " · ".join((
        _link(root, project + "/README.md", "Le projet"),
        _link(root, project + "/README.en.md", "Project in English"),
        _link(root, "../tools/dev/knowledge.md", "Guide de contribution"),
    ))
    files[root] = document("Catalogue des connaissances", lead, [{"heading": "Domaines", "text": _bullets(domains)}])
    return files
