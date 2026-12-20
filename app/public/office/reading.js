const subjectId = /^[A-Za-z0-9-]{1,128}$/;
const digest = /^[a-f0-9]{64}$/;
const segment = value => encodeURIComponent(value);
const historyPath = id => "/reader/history/" + segment(id);
const sourcePath = source => "/sources/" + segment(source.id) + "/" + segment(source.edition || "unknown");
const routes = {
  "/explore/": explore,
  "/reader/versions": versions,
  "/reader/history/{id}": history,
  "/sources/{id}/{edition}": source,
  "/exports/": exportsView
};

function withQuery(path, values) {
  const params = new URLSearchParams(Object.entries(values).filter(([, value]) => value != null && value !== ""));
  return params.size ? path + "?" + params : path;
}

function address(value) {
  if (typeof value !== "string" || !value) return null;
  try {
    const url = new URL(value, location.origin);
    return ["http:", "https:"].includes(url.protocol) && !url.username && !url.password ? url : null;
  } catch {
    return null;
  }
}

function wikiAddress(value) {
  const url = address(value);
  if (!url || url.origin !== location.origin ||
      !/^\/(?:fr|en)\/wiki\/(?:[^/]+(?:\/technical)?)?$/.test(url.pathname)) return null;
  for (const key of [...url.searchParams.keys()]) {
    if (!["q", "cursor", "lang"].includes(key)) url.searchParams.delete(key);
  }
  const [language] = url.searchParams.getAll("lang");
  if (language && (!/^(?:fr|en)(?:-(?:[a-z]{2}|[0-9]{3}))?$/i.test(language) ||
      language.slice(0, 2).toLowerCase() !== url.pathname.slice(1, 3) || url.searchParams.getAll("lang").length !== 1)) {
    url.searchParams.delete("lang");
  }
  return url.pathname + url.search + url.hash;
}

export async function render(ui) {
  const {root, view, el, t, lang, params, report, notice} = ui;
  const messages = {
    400: t("Vérifiez les valeurs saisies et réessayez.", "Check your selections and try again."),
    401: t("Ouvrez une session pour accéder à cet espace.", "Sign in to access this workspace."),
    403: t("Cette opération est refusée pour cet accès.", "This operation is denied for this access."),
    404: t("Cette sélection est indisponible.", "This selection is unavailable."),
    409: t("La sélection a changé. Rechargez l’édition courante et réessayez.", "The selection has changed. Reload the current edition and try again.")
  };
  function readingError(status) {
    return Object.assign(Error(messages[status] || t("Le service de lecture est indisponible.", "The reading service is unavailable.")), {status});
  }
  async function read(id, input = {}, language = lang) {
    try {
      return await ui.api(id, {...input, lang: language});
    } catch (error) {
      throw readingError(error.status);
    }
  }
  function form(fields, label, work) {
    const submit = el("button", {type: "submit"}, label);
    return el("form", {onsubmit: async event => {
      event.preventDefault();
      if (submit.disabled) return;
      submit.disabled = true;
      notice();
      try {
        await work();
      } catch (error) {
        report(error);
      } finally {
        submit.disabled = false;
      }
    }}, fields, submit);
  }
  const field = (label, input) => el("label", {}, label, input);
  const select = options => el("select", {}, options.map(([value, label]) => el("option", {value}, label)));
  const list = (items, renderItem, empty) => items.length
    ? el("ul", {}, items.map((item, index) => el("li", {}, renderItem(item, index))))
    : empty && el("p", {class: "muted"}, empty);
  const result = () => el("div", {"aria-live": "polite"});
  const unavailable = t("Indisponible", "Unavailable");
  const wikiReturn = wikiAddress(params.get("return")) || wikiAddress(document.referrer);
  const wikiLink = (url, label) => {
    const href = wikiAddress(url);
    return href ? el("a", {href}, label) : label;
  };
  const wiki = (id, label, url) => wikiAddress(url)
    ? wikiLink(url, label)
    : ui.link(withQuery("/reader/", {id, q: params.get("q")}), label);
  const go = (path, values, label) => ui.link(withQuery(path, {...values, return: wikiReturn}), label);
  const date = value => {
    const parsed = value && new Date(value);
    return parsed && !Number.isNaN(parsed.getTime())
      ? new Intl.DateTimeFormat(lang, {dateStyle: "long", timeZone: "UTC"}).format(parsed)
      : t("Date inconnue", "Date unknown");
  };

  if (wikiReturn) root.append(el("p", {}, wikiLink(wikiReturn, t("Retour au wiki", "Back to the wiki"))));
  await routes[view.path]({...ui, read, readingError, form, field, select, list, result, unavailable, wiki, wikiLink, go, date});
}

function searchBox(ui, choose, {snapshot = () => undefined, language = ui.lang, choosePassage, allowPageSelection = false} = {}) {
  const {el, t, read, field, select, form, list, result, button, wikiLink} = ui;
  const query = el("input", {type: "search", required: true, maxlength: 512});
  const mode = select([["q", t("Titre ou passage", "Title or passage")], ["id", t("Identifiant exact", "Exact ID")]]);
  const output = result();
  const matches = el("ul");
  let next;
  let input;
  const more = button(t("Autres résultats", "More results"), load, true);
  more.hidden = true;

  async function load() {
    const binding = input;
    const cursor = next;
    const page = await read("R01", {...binding, cursor}, language);
    if (binding !== input) return;
    if (!cursor) {
      matches.replaceChildren();
      output.replaceChildren(page.hits.length ? matches : el("p", {}, t("Aucun résultat.", "No results.")));
    }
    for (const hit of page.hits) {
      const selectable = !hit.pageOnly || allowPageSelection;
      matches.append(el("li", {},
        selectable ? button(hit.title + " · " + hit.id, () => choose(hit, page.snapshot), true)
          : wikiLink(hit.url, hit.title),
        selectable && choosePassage && hit.anchor && [" ", button(t("Sélectionner le passage", "Select matching passage"),
          () => choosePassage(hit), true)],
        selectable && [" ", wikiLink(hit.url, t("Lire dans le wiki", "Read in the wiki"))],
        hit.context && el("p", {lang: hit.lang}, hit.context),
        list((hit.paths || []).filter(path => path.length > 1), path =>
          path.map((entry, index) => [index ? " → " : "", wikiLink(entry.url, entry.title)])),
        hit.pathsIncomplete && el("small", {}, t("Certains parcours sont indisponibles.", "Some entry paths are unavailable."))));
    }
    next = page.next || undefined;
    more.hidden = !next;
  }

  return el("div", {},
    form(el("div", {class: "grid"}, field(t("Rechercher un article", "Find an article"), query),
      field(t("Rechercher par", "Search by"), mode)), t("Rechercher", "Search"), async () => {
      const value = query.value.trim();
      if (!value || (mode.value === "id" && !subjectId.test(value))) throw ui.readingError(400);
      input = {[mode.value]: value, snapshot: snapshot(), limit: 10};
      next = undefined;
      more.hidden = true;
      output.replaceChildren();
      await load();
    }), output, more);
}

function relationLabel(ui, kind) {
  const {t} = ui;
  const labels = {
    has_part: t("contient", "has part"), part_of: t("fait partie de", "part of"),
    uses: t("utilise", "uses"), used_by: t("est utilisé par", "used by"),
    related_to: t("est lié à", "related to"), instance_of: t("est une instance de", "instance of")
  };
  return Object.hasOwn(labels, kind) ? labels[kind] : kind.replaceAll("_", " ");
}

function articleView(ui, row, {snapshot, historical = false, offerExplore = false} = {}) {
  const {el, t, lang, read, detail, button, list, wiki, go, result, unavailable} = ui;
  const statuses = {
    estimated: t("Estimation", "Estimated"), disputed: t("Contesté", "Disputed"),
    unknown: t("Inconnu", "Unknown"), documented: t("Documenté", "Documented")
  };
  const titleLanguage = row.languages?.title;
  const title = el("h2", {lang: titleLanguage?.lang || row.lang}, row.title);
  const refs = new Map((row.sources || []).map((ref, index) => [ref.id, index + 1]));
  const citations = (items = []) => items.filter(id => refs.has(id)).map(id => {
    const number = refs.get(id);
    return [" ", el("a", {href: "#reading-source-" + number}, t("Source", "Source") + " " + number)];
  });
  const targets = new Map((row.relations || []).map(relation => [relation.target, relation.label]));
  const passage = (text = "") => {
    const nodes = [];
    let offset = 0;
    for (const match of text.matchAll(/\[([^\]\r\n]+)\]\(([A-Za-z0-9-]{1,128})\)/g)) {
      nodes.push(text.slice(offset, match.index), targets.has(match[2]) ? wiki(match[2], match[1]) : match[1]);
      offset = match.index + match[0].length;
    }
    return [...nodes, text.slice(offset)];
  };
  const textLanguage = language => language && language.toLowerCase() !== lang
    ? el("small", {}, t("Langue du texte", "Text language"), " · ", language) : null;
  return el("article", {}, title,
    el("p", {}, t("Révision", "Revision"), " ", row.revision, row.type && " · " + row.type),
    textLanguage(titleLanguage?.lang || row.lang),
    el("div", {class: "actions"},
      wiki(row.id, t("Ouvrir l’article actuel dans le wiki", "Open the current wiki article"), row.url),
      offerExplore && go("/explore/", {id: row.id, snapshot}, t("Explorer les liens", "Explore related records")),
      !historical && go(historyPath(row.id), {}, t("Historique", "History")),
      !historical && go("/exports/", {id: row.id, snapshot}, t("Exporter cet article", "Export this article"))),
    historical && el("p", {class: "muted"}, t("Révision affichée selon les droits actuels.", "Revision shown under current access rights.")),
    !row.lead && !row.sections?.length && !row.facts?.length &&
      el("p", {class: "muted"}, t("Aucun contenu détaillé disponible.", "No detailed content is available.")),
    row.lead && el("p", {lang: row.languages?.lead?.lang || row.lang}, passage(row.lead)),
    (row.sections || []).map(part => el("section", {lang: row.lang},
      el("h3", {}, part.heading), el("p", {}, passage(part.text), citations(part.refs)))),
    !!row.facts?.length && el("section", {}, el("h3", {}, t("Faits", "Facts")),
      el("dl", {lang: row.lang}, row.facts.map(fact => {
        const value = fact.value == null ? unavailable : typeof fact.value === "boolean"
          ? (fact.value ? t("Oui", "Yes") : t("Non", "No")) : String(fact.value);
        return [el("dt", {}, fact.label), el("dd", {}, value, " · ", statuses[fact.status] || fact.status,
          fact.reason && " · " + fact.reason, citations(fact.refs))];
      }))),
    !!row.relations?.length && el("section", {}, el("h3", {}, t("Articles liés", "Related articles")),
      list(row.relations, relation => [relationLabel(ui, relation.kind), " · ", wiki(relation.target, relation.label)])),
    !!row.sources?.length && el("section", {}, el("h3", {}, t("Sources", "Sources")),
      el("ol", {}, row.sources.map((ref, index) => {
        const citation = result();
        return el("li", {id: "reading-source-" + (index + 1), tabindex: "-1"},
          el("strong", {}, ref.title), ref.locator && el("p", {}, ref.locator),
          ref.attribution && el("p", {}, ref.attribution), externalSource(ui, ref.url),
          ref.citationId && [button(t("Détails de la citation", "Citation details"), async () => {
            citation.replaceChildren();
            const match = await read("R03", {id: ref.citationId, snapshot});
            citation.replaceChildren(citationSummary(ui, match),
              go(sourcePath(match.source), {citation: match.id}, t("Voir l’édition de la source", "View source edition")));
          }, true), citation]);
      }))),
    row.attribution && el("p", {}, t("Attribution", "Attribution"), " · ", row.attribution),
    detail({id: row.id, revision: row.revision, languages: row.languages, snapshot}));
}

async function explore(ui) {
  const {root, el, t, params, read, button, form, list, field, select, result, detail, report} = ui;
  const graph = result();
  const preview = result();
  const trail = el("div", {class: "actions", "aria-label": t("Parcours d’exploration", "Exploration path")});
  const direction = select([["both", t("Les deux sens", "Both directions")],
    ["out", t("Liens sortants", "Outgoing links")], ["in", t("Liens entrants", "Incoming links")]]);
  if (["in", "out", "both"].includes(params.get("direction"))) direction.value = params.get("direction");
  const role = el("input", {maxlength: 64, value: params.get("role") || ""});
  const depth = el("input", {type: "number", min: 0, max: 6, required: true, value: 1});
  const bound = el("input", {type: "number", min: 1, max: 100, required: true, value: 30});
  const target = el("input", {required: true, maxlength: 128, pattern: "[A-Za-z0-9\\-]{1,128}", value: params.get("id") || ""});
  let snapshot = params.get("snapshot") || undefined;
  let previous = [];
  let active;
  let selected;
  let graphVersion = 0;
  let previewVersion = 0;

  function filters(id = target.value.trim(), edition = snapshot) {
    return {target: id, snapshot: edition, role: role.value.trim() || undefined, direction: direction.value,
      depth: Number(depth.value), bound: Number(bound.value)};
  }

  async function show(id, walk) {
    const version = ++previewVersion;
    selected = id;
    preview.replaceChildren();
    const row = await read("R02", {id, snapshot: walk.snapshot});
    if (active !== walk || version !== previewVersion) return;
    preview.replaceChildren(articleView(ui, row.article, {snapshot: row.snapshot}),
      ...(id === walk.nodes[0]?.id ? [] : [button(t("Explorer à partir de cet article", "Explore from this article"), () =>
        walkFrom(filters(id, walk.snapshot), true), true)]));
  }

  async function walkFrom(input, follow = false, backward = false) {
    const version = ++graphVersion;
    const walk = await read("R04", input);
    if (version !== graphVersion) return;
    if (backward) {
      previous.pop();
    } else if (follow && active) {
      previous.push(active.input);
    } else {
      previous = [];
    }
    active = walk;
    walk.input = {...input, snapshot: walk.snapshot};
    snapshot = walk.snapshot;
    target.value = input.target;
    direction.value = input.direction;
    role.value = input.role || "";
    depth.value = input.depth;
    bound.value = input.bound;
    const nodes = new Map(walk.nodes.map(node => [node.id, node]));
    const pick = id => button(nodes.get(id)?.title || id, () => show(id, walk), true);
    const back = previous.at(-1);
    trail.replaceChildren(...(back ? [button(t("Revenir à", "Back to") + " " + back.target,
      () => walkFrom(back, false, true), true)] : []));
    graph.replaceChildren(el("section", {},
      el("h2", {}, t("Articles accessibles", "Visible articles")),
      list(walk.nodes, node => [pick(node.id), " · ", node.type,
        " · ", t("Distance", "Distance"), " ", node.depth]),
      el("h2", {}, t("Relations", "Relationships")),
      list(walk.edges, edge => el("div", {},
        el("div", {class: "row"}, pick(edge.source), " → ", relationLabel(ui, edge.kind), " → ", pick(edge.target)),
        el("small", {}, t("Révision de départ", "Source revision"), " ", edge.revision, " · ",
          edge.evidenceCoverage === "cited" ? t("Références disponibles dans l’article de départ", "References available in the source article")
            : t("Références indisponibles pour ce lien", "References unavailable for this link"))),
        t("Aucune relation visible avec ces filtres.", "No visible relationships match these filters.")),
      walk.limited && el("p", {class: "muted"}, t("Le parcours est limité par la profondeur ou le nombre de résultats.",
        "The depth or result limit bounds this traversal.")),
      detail({snapshot: walk.snapshot, nodes: walk.nodes, edges: walk.edges})));
    try {
      await show(input.target, walk);
    } catch (error) {
      if (active === walk && selected === input.target) report(error);
    }
  }

  root.append(
    searchBox(ui, (hit, edition) => walkFrom(filters(hit.id, edition)), {snapshot: () => snapshot}),
    form([
      el("div", {class: "grid"}, field(t("Identifiant de l’article de départ", "Starting article ID"), target),
        field(t("Type de relation, facultatif", "Relationship type, optional"), role),
        field(t("Sens du parcours", "Traversal direction"), direction),
        field(t("Profondeur", "Depth"), depth), field(t("Nombre maximal d’articles", "Maximum articles"), bound)),
      button(t("Reprendre sur l’édition courante", "Use the current edition"), async () => {
        snapshot = undefined;
        graphVersion++;
        previous = [];
        active = undefined;
        trail.replaceChildren();
        graph.replaceChildren();
        preview.replaceChildren();
        if (subjectId.test(target.value.trim())) await walkFrom(filters());
      }, true)
    ], t("Explorer", "Explore"), () => walkFrom(filters())), trail, graph, preview);
  if (target.value) await walkFrom(filters());
}

async function versions(ui) {
  const {root, params, el, t, lang, read, button, form, field, select, list, result, detail, go, date} = ui;
  const scope = select([["general", t("Catalogue général", "General catalogue")], ["current", t("Édition courante", "Current edition")]]);
  const day = el("input", {type: "date", value: params.get("date") || ""});
  const editions = result();
  const selection = result();
  let input;
  let cursor;
  const more = button(t("Autres éditions", "More editions"), load, true);
  more.hidden = true;

  function choose(edition) {
    const current = edition.current === true;
    const language = edition.lang || lang;
    const articles = result();
    let previewVersion = 0;
    async function showArticle(operation, input, historical) {
      const version = ++previewVersion;
      articles.replaceChildren();
      const row = await read(operation, input, language);
      if (version === previewVersion) {
        articles.replaceChildren(articleView(ui, row.article, {
          snapshot: row.snapshot, historical, offerExplore: !historical
        }));
      }
    }
    selection.replaceChildren(el("section", {},
      el("h2", {}, current ? t("Édition courante sélectionnée", "Current edition selected") :
        t("Édition historique sélectionnée", "Historical edition selected")),
      el("p", {}, date(edition.date), " · ", language),
      current && go("/exports/", {snapshot: edition.id}, t("Exporter cette édition", "Export this edition")),
      current && searchBox(ui, (hit, snapshot) => showArticle("R02", {id: hit.id, snapshot}, false),
        {snapshot: () => edition.id, language}),
      !current && list(edition.revisions || [], row =>
        [button((row.title || row.id) + " · " + t("Révision", "Revision") + " " + row.revision,
          () => showArticle("R08", {id: row.id, revision: row.revision}, true), true),
        " ", go(historyPath(row.id), {revision: row.revision}, t("Historique", "History"))],
        t("Aucune révision accessible pour cette édition.", "This edition has no accessible revisions.")),
      articles, detail({id: edition.id, lang: language, date: edition.date})));
  }

  async function load() {
    const binding = input;
    const pageCursor = cursor;
    const page = await read("R06", {...binding, cursor: pageCursor});
    if (binding !== input) return;
    if (!pageCursor) editions.replaceChildren();
    const show = list(page.items, edition =>
      button([edition.current ? t("Édition courante", "Current edition") : t("Édition", "Edition"),
        date(edition.date), edition.lang || lang, edition.id.slice(0, 12)].join(" · "), () => choose(edition), true),
      page.dateCoverage === "unavailable"
        ? t("La recherche par date est indisponible sur cette base.", "Date selection is unavailable on this version.")
        : t("Aucune édition pour ces critères.", "No editions match these criteria."));
    editions.append(show);
    cursor = page.next || undefined;
    more.hidden = !cursor;
  }

  async function restart() {
    input = {scope: scope.value, date: day.value || undefined};
    cursor = undefined;
    more.hidden = true;
    editions.replaceChildren();
    selection.replaceChildren();
    await load();
  }
  root.append(form(el("div", {class: "grid"}, field(t("Périmètre", "Scope"), scope),
    field(t("Date de l’édition, facultative", "Edition date, optional"), day)),
    t("Afficher les éditions", "Show editions"), restart), editions, more, selection);
  await restart();
}

async function history(ui) {
  const {root, path, params, el, t, read, button, form, list, field, select, result, detail, wiki, wikiLink, go, date} = ui;
  const id = path.id;
  const lower = el("input", {type: "date"});
  const upper = el("input", {type: "date"});
  const timeline = result();
  const preview = result();
  const differences = result();
  const impact = result();
  let timelineVersion = 0;
  let previewVersion = 0;
  const revisionLabel = revision => t("Révision", "Revision") + " " + revision;

  async function open(revision) {
    const version = ++previewVersion;
    preview.replaceChildren();
    const row = await read("R08", {id, revision});
    if (version === previewVersion) preview.replaceChildren(articleView(ui, row.article, {historical: true}));
  }

  async function compare(from, to) {
    const version = timelineVersion;
    differences.replaceChildren();
    const diff = await read("R09", {id, from, to});
    if (version !== timelineVersion) return;
    const kinds = {text: t("Texte", "Text"), fact: t("Fait", "Fact"), relation: t("Lien", "Link"), source: "Source"};
    const captions = {title: t("Titre", "Title"), lead: t("Introduction", "Lead")};
    const side = (change, key, label) => el("div", {},
      el("strong", {}, label),
      el("p", {}, change[key + "Field"] && change[key + "Field"] + " · ",
        change[key] || t("Absent de la comparaison", "Absent from the comparison")));
    differences.replaceChildren(el("section", {},
      el("h2", {}, t("Différences", "Changes"), " · ", revisionLabel(diff.from), " → ", revisionLabel(diff.to)),
      diff.comparisonOmitted && el("p", {class: "muted"}, t("Comparaison partielle. Certains éléments sont indisponibles.",
        "Partial comparison. Some fields are unavailable.")),
      diff.changes.map(change => el("article", {},
        el("h3", {}, kinds[change.kind] || change.kind, " · ",
          change.kind === "text" && Object.hasOwn(captions, change.field) ? captions[change.field] : change.field),
        el("div", {class: "grid"}, side(change, "before", t("Avant", "Before")),
          side(change, "after", t("Après", "After"))))),
      !diff.changes.length && !diff.comparisonOmitted && el("p", {}, t("Aucune différence visible.", "No visible changes."))));
  }

  async function inspectImpact(revision, depth) {
    const version = timelineVersion;
    impact.replaceChildren();
    const response = await read("R10", {id, revision, depth});
    if (version !== timelineVersion) return;
    impact.replaceChildren(el("section", {},
      el("h2", {}, t("Conséquences visibles", "Visible impact")),
      response.impactIncomplete && el("p", {class: "muted"}, t("Certaines dépendances n’ont pas pu être comparées.",
        "Some dependencies could not be compared.")),
      el("h3", {}, t("Pages composées", "Composed pages")),
      list(response.views, page => [wiki(page.id, page.title, page.url),
        list(page.selections, item => wikiLink(item.url, item.label || t("Passage inclus", "Included passage")))],
        t("Aucun changement visible dans les pages composées.", "No visible changes in composed pages.")),
      el("h3", {}, t("Dépendances actuelles", "Current dependants")),
      list(response.currentDependants, row => [wiki(row.id, row.title), " · ", revisionLabel(row.revision)],
        t("Aucune dépendance visible à cette profondeur.", "No visible dependants at this depth."))));
  }

  function decisionLink(value) {
    const url = address(value);
    return url && url.origin === location.origin && /^\/(?:admin\/)?decisions\/[A-Za-z0-9_.:-]{1,128}$/.test(url.pathname)
      ? go(url.pathname, {}, t("Décision associée", "Related decision")) : null;
  }

  function renderTimeline(response) {
    const options = response.revisions.map(({revision}) => [revision, revisionLabel(revision)]);
    const from = select(options);
    const to = select(options);
    const affected = select(options);
    const depth = el("input", {type: "number", min: 1, max: 6, required: true, value: 1});
    to.value = String(options.at(-1)?.[0] ?? "");
    affected.value = to.value;
    timeline.replaceChildren(el("div", {},
      el("p", {}, t("Révision actuelle", "Current revision"), " ", response.current),
      response.dateCoverageIncomplete && el("p", {class: "muted"}, t("Certaines révisions n’ont pas de date enregistrée.",
        "Some revisions have no recorded date.")),
      list([...response.revisions].reverse(), row => [
        el("div", {class: "row"}, button(revisionLabel(row.revision), () => open(row.revision), true),
          date(row.at), row.revision === response.current && el("strong",{},t("Actuelle", "Current"))),
        row.decisionLinks.map(decisionLink)
      ], t("Aucune révision pour cette période.", "No revisions match this date range.")),
      options.length > 1 && form(el("div", {class: "grid"},
        field(t("Révision de départ", "From revision"), from), field(t("Révision d’arrivée", "To revision"), to)),
        t("Comparer", "Compare"), () => compare(from.value, to.value)),
      !!options.length && form(el("div", {class: "grid"},
        field(t("Révision à examiner", "Revision to inspect"), affected), field(t("Profondeur", "Depth"), depth)),
        t("Examiner les conséquences", "Inspect impact"), () => inspectImpact(affected.value, Number(depth.value))),
      detail({id, current: response.current})));
  }

  async function load() {
    if (lower.value && upper.value && lower.value > upper.value) throw ui.readingError(400);
    timelineVersion++;
    previewVersion++;
    timeline.replaceChildren();
    preview.replaceChildren();
    differences.replaceChildren();
    impact.replaceChildren();
    renderTimeline(await read("R07", {id, fromDate: lower.value || undefined, toDate: upper.value || undefined}));
  }

  root.append(el("p", {}, wiki(id, t("Ouvrir l’article actuel dans le wiki", "Open the current wiki article"))),
    form(el("div", {class: "grid"}, field(t("Depuis le", "From date"), lower), field(t("Jusqu’au", "Through date"), upper)),
      t("Filtrer l’historique", "Filter history"), load), timeline, preview, differences, impact);
  await load();
  const revision = params.get("revision");
  if (/^[1-9][0-9]{0,15}$/.test(revision || "")) await open(revision);
}

function externalSource(ui, value) {
  const url = address(value);
  return url && /^https?:\/\//i.test(value)
    ? ui.el("p", {}, ui.el("a", {href: url.href, referrerpolicy: "no-referrer"},
      ui.t("Consulter l’original", "Open the original"))) : null;
}

function citationSummary(ui, row) {
  const {el, t} = ui;
  return el("div", {},
    el("p", {}, t("Repère", "Locator"), " · ", row.locator || ui.unavailable),
    row.attribution && el("p", {}, t("Attribution", "Attribution"), " · ", row.attribution),
    row.quotation ? el("blockquote", {}, row.quotation) : el("p", {},
      row.quotationReason === "No quotation in the public citation projection."
        ? t("Aucun extrait cité dans les données accessibles.", "No quotation in the accessible citation data.")
        : row.quotationReason || t("Extrait indisponible.", "Quotation unavailable.")));
}

async function source(ui) {
  const {root, path, params, el, t, read, button, form, field, select, list, result, wiki, detail, unavailable} = ui;
  const uses = {read: t("Lire", "Read"), reference: t("Référencer", "Reference"),
    quote: t("Citer un extrait", "Quote an extract"), export: t("Exporter", "Export")};
  const purpose = select(Object.entries(uses));
  const output = result();
  const initialCitation = params.get("citation");

  async function showCitation(id, target) {
    target.replaceChildren();
    const row = await read("R03", {id});
    if (row.source.id !== path.id || (row.source.edition || "unknown") !== path.edition) throw ui.readingError(404);
    target.replaceChildren(citationSummary(ui, row));
  }

  async function load(highlight) {
    output.replaceChildren();
    const row = await read("R11", {id: path.id, edition: path.edition, use: purpose.value});
    const selected = result();
    output.replaceChildren(el("section", {},
      el("h2", {}, row.title),
      el("p", {}, row.edition ? t("Édition identifiée", "Identified edition") : t("Édition non identifiée", "Edition unidentified"),
        row.editionLabel && [" · ", row.editionLabel]),
      el("p", {}, t("Attribution", "Attribution"), " · ", row.attribution || unavailable),
      externalSource(ui, row.url),
      el("p", {}, uses[row.intendedUse], " · ", row.useAllowed ? t("Usage autorisé", "Use permitted") :
        t("Usage non autorisé", "Use not permitted")),
      el("h3", {}, t("Usages autorisés", "Permitted uses")),
      list(row.uses, use => uses[use] || use, t("Aucun usage autorisé dans cette vue.", "No use is permitted in this view.")),
      selected,
      el("h3", {}, t("Références dans les articles", "References in articles")),
      list(row.references, ref => {
        const citation = result();
        return [el("span", {lang: ref.titleLanguage?.lang}, wiki(ref.id, ref.title)),
          " · ", t("Révision", "Revision"), " ", ref.revision,
          ref.locator && el("p", {}, ref.locator),
          ref.attribution && ref.attribution !== row.attribution && el("p", {}, ref.attribution),
          ref.factsLanguage?.fallback && el("small", {},
            t("Langue des faits", "Language of facts"), " · ", ref.factsLanguage.lang),
          list(ref.facts, fact => el("span", {lang: ref.factsLanguage?.lang}, fact)),
          button(t("Consulter la citation", "View citation"),
            () => showCitation(ref.readerCitationId || ref.citationId, citation), true), citation];
      }, t("Aucune référence visible.", "No visible references.")),
      detail({id: row.id, edition: row.edition})));
    if (highlight) await showCitation(highlight, selected);
  }

  root.append(form(field(t("Usage envisagé", "Intended use"), purpose),
    t("Vérifier cet usage", "Check this use"), () => load()), output);
  await load(initialCitation);
}

async function requestExport(ui, input) {
  // Save the response bytes as received. JSON numbers must survive offline verification.
  const [method, route] = ui.operations.R05.route.split(" ");
  let response;
  try {
    response = await fetch(route, {
      method, credentials: "same-origin", cache: "no-store",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({...input, lang: ui.lang})
    });
  } catch {
    throw ui.readingError();
  }
  if (!response.ok) throw ui.readingError(response.status);
  const bytes = await response.blob();
  let payload;
  try {
    payload = JSON.parse(await bytes.text());
  } catch {
    throw ui.readingError();
  }
  return {bytes, payload};
}

function exportSummary(ui, payload) {
  const {el, t, list, detail} = ui;
  const data = payload.package;
  const scopes = {edition: t("Édition complète autorisée", "Complete authorized edition"),
    page: t("Article", "Article"), node: t("Passage", "Passage")};
  return el("section", {},
    el("h2", {}, t("Contenu du paquet", "Package contents")),
    el("p", {}, t("Langue des données", "Data language"), " · ", data.lang),
    data.packages.map(member => el("article", {},
      el("h3", {}, scopes[member.selection.scope], " · ", member.pages.length, " ", t("article(s)", "article(s)")),
      !!member.selection.node_path.length && el("p", {}, t("Passage", "Passage"), " · ", member.selection.node_path.join(" / ")),
      el("details", {}, el("summary", {}, t("Articles, révisions et attribution", "Articles, revisions and attribution")),
        list(member.pages, page => [
          el("strong", {lang: page.lang}, page.title), " · ", t("Révision", "Revision"), " ", page.revision,
          list([...new Set([...page.credits, ...page.sources.map(ref => ref.attribution).filter(Boolean)])],
            credit => credit, t("Aucune attribution dans le paquet pour cet article.", "The package records no attribution for this article.")),
          list(page.sources, ref => [ref.title, ref.locator && " · " + ref.locator])
        ], t("Le paquet ne contient aucun article.", "The package contains no articles."))),
      el("h4", {}, t("Omissions signalées", "Reported omissions")),
      list(member.omissions, omission => [omission.page_id, " · ", omission.node_key, " · ",
        omission.reason === "media_unavailable" ? t("Média indisponible", "Media unavailable") : omission.reason],
        t("Aucune omission signalée.", "No omissions reported.")),
      detail(member.manifest, t("Inventaire du paquet", "Package inventory")))),
    detail({id: payload.id, edition: data.edition, sha256: data.sha256}, t("Identifiants et empreinte", "Identifiers and digest")));
}

function exportsView(ui) {
  const {root, params, el, t, read, button, form, field, select, list, result, detail, go} = ui;
  const scope = select([["selection", t("Articles ou passage", "Articles or passage")],
    ["edition", t("Édition complète autorisée", "Complete authorized edition")]]);
  const schema = select([["3", "JSON · 3"], ["2", "JSON · 2"]]);
  if (params.get("schema") === "2") schema.value = "2";
  const suppliedId = params.get("id");
  const suppliedNode = params.get("node");
  const targets = new Map(subjectId.test(suppliedId || "") ? [[suppliedId, suppliedId]] : []);
  if (!params.has("id") && !params.has("node")) scope.value = "edition";
  const node = el("input", {maxlength: 512, value: suppliedNode || ""});
  const direct = el("input", {maxlength: 128, pattern: "[A-Za-z0-9\\-]{1,128}"});
  const selected = result();
  const selection = el("div", {});
  const output = result();
  const notices = result();
  const receiptStatus = result();
  const file = el("input", {type: "file", accept: ".json,application/json"});
  const checkButton = button(t("Consulter les avis du reçu", "Check receipt notices"), checkNotices);
  checkButton.disabled = true;
  let snapshot = params.get("snapshot") || params.get("edition") || undefined;
  let receipt;
  let urls = [];
  let noticeVersion = 0;

  function downloaded(bytes, name, label) {
    const href = URL.createObjectURL(bytes);
    urls.push(href);
    return el("a", {href, download: name}, label);
  }

  function showTargets() {
    selection.hidden = scope.value === "edition";
    node.disabled = selection.hidden;
    selected.replaceChildren(list([...targets], ([id, title]) =>
      el("div", {class: "row"}, title, button(t("Retirer", "Remove") + " " + title, () => {
        targets.delete(id);
        showTargets();
        direct.focus();
      }, true)),
      t("Aucun article sélectionné.", "No articles selected.")));
  }

  function addTarget(id, title = id) {
    if (!subjectId.test(id)) throw ui.readingError(400);
    if (!targets.has(id) && targets.size === 16) {
      throw Error(t("Sélectionnez jusqu’à 16 articles.", "Select up to 16 articles."));
    }
    targets.set(id, title);
    showTargets();
  }

  function setReceipt(value) {
    receipt = value;
    noticeVersion++;
    checkButton.disabled = false;
    notices.replaceChildren();
    receiptStatus.replaceChildren(el("p", {},
      t("Reçu sélectionné", "Selected receipt"), " · ", receipt.id.slice(0, 12), " · ", receipt.lang));
  }

  async function create() {
    const input = {scope: scope.value, snapshot, format: "json", schema: Number(schema.value)};
    if (input.scope === "selection") {
      input.targets = [...targets.keys()];
      if (!input.targets.length) throw Error(t("Ajoutez au moins un article.", "Add at least one article."));
      const key = node.value.trim();
      if (key && input.targets.length !== 1) {
        throw Error(t("Sélectionnez un seul article pour ce passage ou effacez sa clé.",
          "Select one article for this passage or clear the passage key."));
      }
      if (key) input.node = key;
    }
    const {bytes, payload} = await requestExport(ui, input);
    const savedReceipt = {id: payload.id, cursor: payload.cursor, lang: payload.package.lang};
    for (const url of urls) URL.revokeObjectURL(url);
    urls = [];
    setReceipt(savedReceipt);
    const suffix = payload.id.slice(0, 12) + ".json";
    output.replaceChildren(el("section", {},
      el("h2", {}, t("Téléchargements", "Downloads")),
      el("div", {class: "actions"},
        downloaded(bytes, "omniscenda-export-" + suffix, t("Télécharger les données et le reçu", "Download data and receipt")),
        downloaded(new Blob([JSON.stringify(savedReceipt, null, 2)], {type: "application/json"}),
          "omniscenda-receipt-" + suffix, t("Télécharger le reçu seul", "Download receipt only"))),
      exportSummary(ui, payload)));
  }

  function refreshLink(row) {
    const url = address(row.refresh);
    const match = url?.origin === location.origin && url.pathname.match(/^\/api\/reader\/pages\/([A-Za-z0-9-]{1,128})\/export$/);
    if (!match || receipt.lang !== ui.lang || !digest.test(row.edition || "")) return null;
    return go("/exports/", {id: match[1], snapshot: row.edition, node: url.searchParams.get("node"),
      schema: url.searchParams.get("schema")}, t("Préparer un nouvel export", "Prepare a new export"));
  }

  async function checkNotices() {
    const registration = receipt;
    const version = ++noticeVersion;
    notices.replaceChildren();
    try {
      const response = await read("R13", {id: registration.id, cursor: registration.cursor}, registration.lang);
      if (version !== noticeVersion) return;
      const statuses = {
        current: t("Sélection à jour", "Selection is current"),
        "revision-changed": t("Révision modifiée", "Revision changed"),
        "edition-changed": t("Édition modifiée", "Edition changed"),
        "selection-changed": t("Sélection modifiée", "Selection changed"),
        unavailable: t("Sélection indisponible", "Selection unavailable")
      };
      const advice = {
        "verify-local-copy": t("Vérifiez la copie locale.", "Verify the local copy."),
        "compare-before-reuse": t("Comparez les versions avant toute réutilisation.", "Compare versions before reuse."),
        "stop-use-and-review": t("Cessez de réutiliser cette sélection et examinez votre copie.", "Stop reusing this selection and review your copy.")
      };
      notices.replaceChildren(list(response.notices, (row, index) => [
        response.notices.length > 1 && t("Sélection", "Selection") + " " + (index + 1) + " · ",
        el("strong", {}, statuses[row.status] || row.status),
        el("p", {}, advice[row.advice] || row.advice),
        row.status !== "current" && row.status !== "unavailable" && refreshLink(row)],
        t("Aucun avis pour ce reçu.", "No notices for this receipt.")),
        detail({id: response.id, notices: response.notices}));
    } finally {
      if (receipt) checkButton.disabled = false;
    }
  }

  scope.addEventListener("change", showTargets);
  selection.append(searchBox(ui, hit => {
    addTarget(hit.id, hit.title);
  }, {
    snapshot: () => snapshot,
    allowPageSelection: true,
    choosePassage: hit => {
      if (targets.size > (targets.has(hit.id) ? 1 : 0)) {
        throw Error(t("Retirez les autres articles avant de sélectionner ce passage.",
          "Remove the other articles before selecting this passage."));
      }
      addTarget(hit.id, hit.title);
      node.value = hit.anchor;
      node.focus();
    }
  }),
  form(field(t("Identifiant exact, si connu", "Exact ID, if known"), direct),
    t("Ajouter l’article", "Add article"), () => {
      addTarget(direct.value.trim());
      direct.value = "";
      direct.focus();
    }),
  selected, el("p", {}, t("Pour exporter un passage, sélectionnez un seul article.",
    "Select one article to export a passage.")),
  field(t("Clé ou chemin du passage, facultatif", "Passage key or path, optional"), node));

  const edition = el("p", {class: "muted"});
  function showEdition() {
    if (!snapshot || snapshot === "current") {
      edition.textContent = t("Édition courante", "Current edition");
    } else {
      edition.textContent = digest.test(snapshot) ? t("Édition sélectionnée", "Selected edition") + " · " + snapshot
        : t("Identifiant d’édition invalide.", "Invalid edition ID.");
    }
  }
  showEdition();
  root.append(edition, el("div", {class: "actions"},
    go("/reader/versions", {}, t("Voir les éditions", "View editions")),
    button(t("Utiliser l’édition courante", "Use current edition"), () => {
      snapshot = undefined;
      showEdition();
    }, true)),
  el("section", {}, el("h2", {}, t("Sélection à exporter", "Export selection")),
    field(t("Périmètre", "Scope"), scope), selection,
    form(field(t("Format et schéma", "Format and schema"), schema), t("Préparer le téléchargement", "Prepare download"), create)),
  output,
  el("section", {}, el("h2", {}, t("Avis de réutilisation", "Reuse notices")),
    form(field(t("Charger un reçu ou un export enregistré", "Load a saved receipt or export"), file),
      t("Ouvrir le reçu", "Open receipt"), async () => {
        if (!file.files.length) throw Error(t("Choisissez un fichier de reçu.", "Choose a receipt file."));
        let value;
        try {
          value = JSON.parse(await file.files[0].text());
        } catch {
          throw Error(t("Le fichier de reçu est illisible.", "The receipt file cannot be read."));
        }
        const language = value?.package?.lang || value?.lang;
        if (typeof value?.id !== "string" || !digest.test(value.id) ||
            typeof value.cursor !== "string" || !/^[A-Za-z0-9_-]{1,6000}$/.test(value.cursor) ||
            typeof language !== "string" || !/^(?:fr|en)(?:-(?:[a-z]{2}|[0-9]{3}))?$/.test(language)) {
          throw Error(t("Reçu incomplet ou invalide.", "Incomplete or invalid receipt."));
        }
        setReceipt({id: value.id, cursor: value.cursor, lang: language});
      }), receiptStatus, checkButton, notices),
  el("details", {}, el("summary", {}, t("Vérifier le paquet hors ligne", "Verify the package offline")),
    el("p", {}, t("Depuis le répertoire app, remplacez export.json par le fichier de données téléchargé.",
      "From the app directory, replace export.json with the downloaded data file.")),
    el("pre", {}, "python3 -B -c 'import json,sys; print(json.dumps({\"package\": json.load(sys.stdin)[\"package\"]}))' < export.json | python3 -B bin/v1_reader.py --verify")));
  showTargets();
}
