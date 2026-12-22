"""Regenerate the affected parts of a previously verified format 2 projection."""

from collections import Counter


def titles(entries):
    return {"omniscenda": "OmniScenda",
            **{identity: row["article"]["title"] for identity, (_, row) in entries.items()}}


def labels(entries):
    names = titles(entries)
    counts = Counter(title.casefold() for title in names.values())
    return {identity: (title, counts[title.casefold()] > 1) for identity, title in names.items()}


def group_members(groups):
    members = {}
    for identity, group in groups.items():
        members.setdefault(group, set()).add(identity)
    return members


def domain_topics(groups):
    domains = {}
    for group in groups:
        domain, topic = group.split("/")
        domains.setdefault(domain, set()).add(topic)
    return domains


def navigation_delta(k, before, entries, paths, old_groups, groups, changed):
    nav = k["NAVIGATION"]
    link, plain = nav["_link"], nav["_plain"]
    group_label, bullets = nav["_group_label"], nav["_bullets"]
    document, article_page = k["document"], nav["article_page"]
    old_labels, next_labels = labels(before), labels(entries)
    relabelled = {key for key in old_labels.keys() | next_labels.keys()
                  if old_labels.get(key) != next_labels.get(key)}
    root = "README.md"
    files = {}

    def subject_order(identity):
        return next_labels[identity][0].casefold(), identity

    def subject_link(page, identity):
        label, ambiguous = next_labels[identity]
        if ambiguous:
            label += " · " + identity
        return link(page, paths[identity] + "/README.md", label)

    def related(page, targets):
        if not targets:
            return []
        links = (subject_link(page, target) for target in sorted(targets, key=subject_order))
        return [{"heading": "Articles liés", "text": bullets(links)}]

    old_members, members = group_members(old_groups), group_members(groups)
    dirty_groups = {group for group in old_members.keys() | members.keys()
                    if old_members.get(group) != members.get(group)}
    dirty_groups.update(groups[key] for key in relabelled if key in groups)
    for group in sorted(dirty_groups):
        domain, topic = group.split("/")
        page = f"navigation/{group}.md"
        domain_page = f"navigation/{domain}/README.md"
        if group in members:
            subjects = sorted(members[group], key=subject_order)
            files[page] = document(plain(group_label(topic)), link(page, domain_page, group_label(domain)),
                                   [{"heading": "Articles", "text": bullets(
                                       subject_link(page, key) for key in subjects)}])
        else:
            files[page] = None

    old_domains, domains = domain_topics(old_members), domain_topics(members)
    for domain in sorted(old_domains.keys() | domains.keys()):
        if old_domains.get(domain) == domains.get(domain):
            continue
        page = f"navigation/{domain}/README.md"
        files[page] = None
        if domain in domains:
            links = (link(page, f"navigation/{domain}/{topic}.md", group_label(topic))
                     for topic in sorted(domains[domain]))
            files[page] = document(plain(group_label(domain)), link(page, root, "Catalogue"),
                                   [{"heading": "Thèmes", "text": bullets(links)}])
    if old_domains.keys() != domains.keys():
        lead = " · ".join((link(root, paths["omniscenda"] + "/README.md", "Le projet"),
                           link(root, paths["omniscenda"] + "/README.en.md", "Project in English"),
                           link(root, "../tools/dev/knowledge.md", "Guide de contribution")))
        links = (link(root, f"navigation/{domain}/README.md", group_label(domain))
                 for domain in sorted(domains))
        files[root] = document("Catalogue des connaissances", lead,
                               [{"heading": "Domaines", "text": bullets(links)}])

    # Historical relations may point at absent targets. Their links can appear on
    # restoration, and a title collision can affect links to either identity.
    reading = {}
    for identity, (_, row) in entries.items():
        if identity not in changed and not relabelled:
            continue
        current = row["article"]
        previous = before.get(identity, (None, None))[1]
        archives = {article["revision"]: article for article in previous["versions"]} if previous else {}
        current_sources = {source["id"] for source in current["sources"]}
        changed_sources = set()
        if identity in changed and previous:
            changed_sources = current_sources ^ {source["id"] for source in previous["article"]["sources"]}
        base = paths[identity] + "/"
        page = base + "README.md"
        documents = {}
        for article in [current, *row["versions"]]:
            targets = {relation["target"] for relation in article["relations"]}
            revision = article["revision"]
            if article is current:
                modified = identity in changed
            else:
                modified = archives.get(revision) is not article or any(
                    source["id"] in changed_sources for source in article["sources"])
            if not modified and not targets & relabelled:
                continue
            if article is current:
                domain, topic = groups[identity].split("/")
                destination = page
                lead = " · ".join((link(page, root, "Catalogue"),
                                   link(page, f"navigation/{domain}/README.md", group_label(domain)),
                                   link(page, f"navigation/{domain}/{topic}.md", group_label(topic))))
            else:
                destination = k["revision_path"](base, revision) + "README.md"
                back = link(destination, page, "Version actuelle")
                lead = f"Archive du dépôt · Version {revision} · {back}"
            sections = related(destination, targets & paths.keys())
            if article is current:
                history = [link(page, base + "record.json", "Fiche structurée (JSON)"),
                           link(page, base + "history.json", "Historique (JSON)")]
                for old in reversed(row["versions"]):
                    revision = old["revision"]
                    archive = k["revision_path"](base, revision) + "README.md"
                    history.append(link(page, archive, f"Version {revision}"))
                sections.append({"heading": "Versions et données", "text": bullets(history)})
            documents[destination] = article_page(article, document, lead, current_sources, sections)
        if documents:
            reading[identity] = documents
            files.update(documents)
    return files, reading


def regenerate(k, installed, before, entries, names, depth, old_groups, groups, assets,
               planned, changes):
    """Return candidate patches. Unchanged payloads retain the verified baseline bytes."""
    k["check_groups"](groups, entries)
    k["require"](assets.keys() <= entries.keys(), "An attachment would lose its owner.")
    changed = {item["id"]: item["file"] for item in changes if item["operation"] != "unchanged"}
    if not changed:
        return {}, {}

    paths, index = k["subject_paths"](entries, names, depth)
    reference = {"index.json": k["reference_index"](index, depth, groups)}
    candidate = {}
    installed_index = k["decode"](installed["markdown/index.json"])
    old_documents = {}
    digests = {name: installed_index[key]["digest"] for key, (name, _) in before.items()}
    for identity, name in changed.items():
        path = k["dossier"](identity, depth)
        prefix = path + "/"
        row = entries[identity][1] if identity in entries else None
        old = before[identity][1] if identity in before else None
        if identity in before:
            old_reading = k["reading_documents"](path, old)
            new_reading = k["reading_documents"](path, row) if row is not None else []
            if row is None:
                reference[prefix + "history.json"] = None
            for page in {page for page, _, _ in old_reading} - {page for page, _, _ in new_reading}:
                reference[page] = None
                reference[page.removesuffix("README.md") + "record.json"] = None
            for revision, lang in {(rev, lang) for _, rev, lang in old_reading} - {
                    (rev, lang) for _, rev, lang in new_reading}:
                candidate[f"markdown/{identity}.{revision}.{lang}.md"] = None
            old_documents[identity] = installed_index.pop(identity)["documents"]
            del digests[name]
        raw = planned.get(name)
        candidate["knowledges/" + name] = raw
        if row is not None:
            reference.update(k["subject_files"](prefix, row, False, previous=old))
            k["require"](k["encode"](row) == raw, "Planned entry differs from candidate record.")
            digests[name] = k["DELIVERY"]["sha"](raw)
            installed_index[identity] = {"digest": digests[name], "documents": {}}

    navigation, reading = navigation_delta(k, before, entries, paths, old_groups, groups, changed)
    reference.update(navigation)
    addresses = k["reading_addresses"](entries, paths)
    for identity, pages in reading.items():
        documents = installed_index[identity]["documents"]
        for page, revision, lang in k["reading_documents"](paths[identity], entries[identity][1]):
            key = str(revision)
            if page in pages:
                raw = pages[page]
                candidate[f"markdown/{identity}.{revision}.{lang}.md"] = raw
                documents.setdefault(key, {})[lang] = k["reading_metadata"](page, raw, lang, addresses)
            elif identity in changed:
                documents[key] = old_documents[identity][key]
    candidate["markdown/index.json"] = k["encode"]({key: installed_index[key] for key in paths})
    candidate[k["MANIFEST"]] = "".join(f"{digest}  {name}\n"
                                      for name, digest in sorted(digests.items())).encode("ascii")
    return reference, candidate
