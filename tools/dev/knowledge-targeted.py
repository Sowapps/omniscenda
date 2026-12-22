"""Regenerate the affected parts of a previously verified format 2 projection."""


def navigation_delta(k, before, entries, paths, old_groups, groups, changed):
    nav = k["NAVIGATION"]
    navigation = nav["Navigation"](entries, paths, groups, k["document"], k["revision_path"],
                                   render_article=nav["article_page"])
    old_labels, next_labels = nav["subject_labels"](before), navigation.labels
    relabelled = {key for key in old_labels.keys() | next_labels.keys()
                  if old_labels.get(key) != next_labels.get(key)}

    old_members, old_domains = nav["navigation_index"](old_groups)
    members, domains = navigation.members, navigation.domains
    dirty_groups = {group for group in old_members.keys() | members.keys()
                    if old_members.get(group) != members.get(group)}
    dirty_groups.update(groups[key] for key in relabelled if key in groups)
    files = dict(navigation.topic(group) for group in sorted(dirty_groups))
    files.update(navigation.domain(domain) for domain in sorted(old_domains.keys() | domains.keys())
                 if old_domains.get(domain) != domains.get(domain))
    if old_domains.keys() != domains.keys():
        page, raw = navigation.catalogue()
        files[page] = raw

    # Historical relations may point at absent targets. Their links can appear on
    # restoration, and a title collision can affect links to either identity.
    reading = {}
    for identity, (_, row) in entries.items():
        if identity not in changed and not relabelled:
            continue
        current = row["article"]
        previous = before.get(identity, (None, None))[1]
        archives = {article["revision"]: article for article in previous["versions"]} if previous else {}
        changed_sources = set()
        if identity in changed and previous:
            changed_sources = ({source["id"] for source in current["sources"]}
                               ^ {source["id"] for source in previous["article"]["sources"]})
        selected = []
        for article in [current, *row["versions"]]:
            if article is current:
                modified = identity in changed
            else:
                modified = archives.get(article["revision"]) is not article or any(
                    source["id"] in changed_sources for source in article["sources"])
            if modified or any(relation["target"] in relabelled for relation in article["relations"]):
                selected.append(article)
        if selected:
            documents = navigation.reading(identity, selected)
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
    reference = {}
    # Corrections preserve aliases, filenames, record order and group assignments.
    if before.keys() != entries.keys():
        reference["index.json"] = k["reference_index"](index, depth, groups)
    candidate = {}
    installed_index = k["reading_index"](installed)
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
    # The project record carries its own Markdown prose and may link to a newly
    # available dossier or revision even when its reading bytes stay unchanged.
    for page, revision, lang in k["reading_documents"](paths["omniscenda"], None):
        raw = installed[f"markdown/omniscenda.{revision}.{lang}.md"]
        installed_index["omniscenda"]["documents"][str(revision)][lang] = k["reading_metadata"](
            page, raw, lang, addresses)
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
    candidate.update(k["reading_indexes"]({key: installed_index[key] for key in paths}))
    media = k["illustration_files"](entries, assets, digests)
    candidate.update({key: None for key in installed if k["is_illustration"](key) and key not in media})
    candidate.update(media)
    candidate[k["MANIFEST"]] = k["DELIVERY"]["inventory_from_digests"](digests)
    return reference, candidate
