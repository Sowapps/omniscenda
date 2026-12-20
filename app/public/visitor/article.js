import { renderTimeline } from './timeline.js';
import { renderDiscography } from './discography.js';

const relationNames = {
  is_a: 'Sous-catégorie de', has_subtype: 'Sous-catégorie',
  instance_of: 'Catégorie', has_instance: 'Exemple',
  part_of: 'Fait partie de', has_part: 'Composant',
  uses: 'Utilise', used_by: 'Utilisé par', located_in: 'Situé dans', location_of: 'Accueille',
  took_part_in: 'A participé à', had_participant: 'Participant',
  about: 'Sujet principal', subject_of: 'Pour approfondir',
  created_by: 'Création de', created: 'A créé', occurred_on: 'Date', date_of_occurrence: 'Événement',
  includes: 'Comprend', included_in: 'Figure dans', performed_by: 'Interprète', performed: 'A interprété',
  recorded_as: 'Enregistrement', recording_of: 'Enregistrement de', issued_on: 'Parution',
  date_of_issue: 'Paru à cette date', member_of: 'Membre de', has_member: 'Membre',
  related_to: 'Voir aussi'
};

const labels = {
  en: {
    wiki: 'Wiki', technical: 'Technical record', export: 'Export',
    overview: 'Overview', contents: 'Contents', facts: 'Facts',
    relations: 'Relations', sources: 'Sources', reference: 'Reference',
    documented: 'Documented', estimated: 'Estimated', disputed: 'Disputed',
    unknown: 'Unknown', reason: 'Reason', revision: 'Revision',
    identifier: 'Identifier', slug: 'Slug', type: 'Type', language: 'Language',
    section: 'Section', nullValue: 'No value recorded',
  },
  fr: {
    wiki: 'Wiki', technical: 'Fiche technique', export: 'Exporter',
    overview: 'Vue d’ensemble', contents: 'Sommaire', facts: 'Faits',
    relations: 'Relations', sources: 'Sources', reference: 'Référence',
    documented: 'Documenté', estimated: 'Estimé', disputed: 'Contesté',
    unknown: 'Inconnu', reason: 'Motif', revision: 'Révision',
    identifier: 'Identifiant', slug: 'Identifiant d’URL', type: 'Type', language: 'Langue',
    section: 'Section', nullValue: 'Information non établie',
  },
};

function node(tag, value, className) {
  const element = document.createElement(tag);
  if (value !== undefined) element.textContent = value;
  if (className) element.className = className;
  return element;
}

function contentNode(tag, text, lang, className) {
  const element = node(tag, text, className);
  if (lang) element.lang = lang;
  return element;
}

function follow(link, action) {
  link.addEventListener('click', event => {
    if (event.defaultPrevented || event.button !== 0 ||
        event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    action();
  });
  return link;
}

function recordLink(text, target, lang, onOpen) {
  const link = node('a', text);
  link.href = `?${new URLSearchParams({ id: target, lang })}`;
  return follow(link, () => onOpen(target));
}

function localLink(text, destination) {
  const link = node('a', text);
  link.href = `#${destination.id}`;
  return follow(link, () => {
    destination.focus({ preventScroll: true });
    destination.scrollIntoView();
  });
}

function prose(text, lang, linkTo) {
  const fragment = document.createDocumentFragment();
  for (const body of text.split(/\r?\n(?:[ \t]*\r?\n)+/u)) {
    const paragraph = contentNode('p', undefined, lang, 'prose');
    let end = 0;
    for (const match of body.matchAll(/\[([^\[\]\r\n]+)\]\(([^()\s]+)\)/gu)) {
      const [markup, label, target] = match;
      paragraph.append(body.slice(end, match.index), linkTo(label, target));
      end = match.index + markup.length;
    }
    paragraph.append(body.slice(end));
    fragment.append(paragraph);
  }
  return fragment;
}

function citations(refs, sources, label) {
  const citations = node('sup', undefined, 'citations');
  for (const id of new Set(refs)) {
    const source = sources.get(id);
    if (!source) continue;
    const link = localLink(`[${source.number}]`, source.item);
    link.setAttribute('aria-label', `${label('reference')} ${source.number}`);
    citations.append(' ', link);
  }
  return citations.childElementCount ? citations : null;
}

function section(id, heading, className, lang) {
  const element = node('section', undefined, className);
  const title = contentNode('h2', heading, lang);
  title.id = `reader-article-${id}`;
  title.tabIndex = -1;
  element.setAttribute('aria-labelledby', title.id);
  element.append(title);
  return element;
}

function contents(sections, label) {
  const nav = node('nav', undefined, 'contents');
  nav.setAttribute('aria-label', label('contents'));
  const list = node('ul');
  let current;
  for (const block of sections) {
    const heading = block.firstElementChild;
    const link = localLink(heading.textContent, heading);
    block.addEventListener('focusin', () => {
      if (current === link) return;
      current.removeAttribute('aria-current');
      link.setAttribute('aria-current', 'location');
      current = link;
    });
    if (heading.lang) link.lang = heading.lang;
    if (!current) {
      link.setAttribute('aria-current', 'location');
      current = link;
    }
    const item = node('li');
    item.append(link);
    list.append(item);
  }
  nav.append(list);
  return nav;
}

function sourceList(sources, label) {
  const block = section('sources', label('sources'), 'sources');
  const list = node('ol');
  const targets = new Map();
  for (const source of sources) {
    const number = targets.size + 1;
    if (targets.has(source.id)) continue;
    const item = node('li');
    item.id = `reader-article-source-${number}`;
    item.tabIndex = -1;
    const title = source.title || source.id;
    let url;
    try {
      url = new URL(source.url);
    } catch {
      // The title and locator remain usable without a valid URL.
    }
    if (url && (url.protocol === 'https:' || url.protocol === 'http:')) {
      const link = node('a', title);
      link.href = url.href;
      item.append(link);
    } else {
      item.append(title);
    }
    if (source.locator) item.append(` · ${source.locator}`);
    if (source.attribution && source.attribution !== title) item.append(node('small', source.attribution));
    list.append(item);
    targets.set(source.id, { number, item });
  }
  block.append(list);
  return { block, targets };
}

function factsSection(facts, sources, lang, label) {
  const block = section('facts', label('facts'), 'facts');
  const list = node('dl');
  for (const fact of facts) {
    const entry = node('div');
    const value = node('dd');
    const valueText = fact.value === null ? label('nullValue') :
      typeof fact.value === 'string' ? fact.value : JSON.stringify(fact.value);
    const status = node('span', label(fact.status), 'status');
    status.dataset.status = fact.status;
    value.append(node('code', valueText), ' ', status);
    if (fact.reason) {
      const reason = node('p');
      reason.append(`${label('reason')} · `, contentNode('span', fact.reason, lang));
      value.append(reason);
    }
    const refs = citations(fact.refs, sources, label);
    if (refs) value.append(refs);
    entry.append(contentNode('dt', fact.label, lang), value);
    list.append(entry);
  }
  block.append(list);
  return block;
}

function relationsSection(relations, label, linkTo, lang, technical) {
  const block = section('relations', label('relations'), 'relations');
  const list = node('ul');
  for (const { kind, target, label: title, type } of relations) {
    const item = node('li');
    const name = lang === 'fr' ? relationNames[kind] : null;
    item.append(node('span', name || kind.replaceAll('_', ' ')), linkTo(title || target, target));
    if (type) item.append(node('small', type));
    if (technical) item.append(node('code', kind + ' · ' + target));
    list.append(item);
  }
  block.append(list);
  return block;
}

function technicalMetadata(article, label) {
  const block = section('technical', label('technical'));
  const list = node('dl');
  const fields = {
    identifier: article.id, slug: article.slug, type: article.type,
    language: article.lang, revision: article.revision,
  };
  for (const [key, value] of Object.entries(fields)) {
    if (value === undefined || value === null || value === '') continue;
    const item = node('dd');
    item.append(node('code', String(value)));
    list.append(node('dt', label(key)), item);
  }
  block.append(list);
  return block;
}

export function renderArticle(root, article, { lang, view, onView, onOpen, onExport, t }) {
  const activeElement = root.ownerDocument.activeElement;
  const focusedView = root.contains(activeElement) ? activeElement.dataset.articleView : undefined;
  const fallback = /^fr(?:-|$)/i.test(lang) ? labels.fr : labels.en;
  function label(key) {
    const translation = t?.(key);
    return typeof translation === 'string' && translation.trim() && translation !== key
      ? translation : fallback[key] ?? key;
  }

  const relations = article.relations ?? [];
  const allowedTargets = new Set(relations.map(relation => relation.target));
  const linkTo = (text, target) => allowedTargets.has(target)
    ? recordLink(text, target, lang, onOpen) : text;
  const { block: sources, targets } = sourceList(article.sources ?? [], label);
  if (article.attribution) sources.append(node('small', article.attribution));
  const facts = article.facts?.length ? factsSection(article.facts, targets, article.lang, label) : null;
  const reading = [];
  if (article.lead) {
    const overview = section('overview', label('overview'));
    overview.className = 'lead';
    overview.append(prose(article.lead, article.languages?.lead.lang || article.lang, linkTo));
    reading.push(overview);
  }
  for (const [index, item] of (article.sections ?? []).entries()) {
    const number = index + 1;
    const heading = item.heading
      ? `${number}. ${item.heading}` : `${label('section')} ${number}`;
    const block = section(`section-${number}`, heading, undefined, item.headingLang || article.lang);
    if (item.text) block.append(prose(item.text, item.textLang || article.lang, linkTo));
    const refs = citations(item.refs, targets, label);
    if (refs) (block.lastElementChild.matches('p') ? block.lastElementChild : block).append(refs);
    reading.push(block);
  }

  const header = node('header');
  header.append(contentNode('p', article.type, article.lang, 'category'));
  header.append(contentNode('h1', article.title, article.languages?.title.lang || article.lang));
  if (lang !== article.lang) {
    const original = new Intl.DisplayNames([lang], { type: 'language' }).of(article.lang);
    header.append(node('p', lang === 'fr'
      ? 'Les éléments non traduits restent en ' + original + '.'
      : 'Untranslated fields remain in ' + original + '.', 'language-note'));
  }
  const controls = node('div', undefined, 'views');
  let restoredFocus;
  for (const option of ['wiki', 'technical']) {
    const button = node('button', label(option));
    button.type = 'button';
    button.dataset.articleView = option;
    button.setAttribute('aria-pressed', String(view === option));
    button.addEventListener('click', () => onView(option));
    controls.append(button);
    if (focusedView === option) restoredFocus = button;
  }
  const exportButton = node('button', label('export'));
  exportButton.type = 'button';
  exportButton.addEventListener('click', () => onExport());
  controls.append(exportButton);
  header.append(controls);

  const details = [];
  if (facts) details.push(facts);
  if (relations.length) details.push(relationsSection(relations, label, linkTo, lang, view === 'technical'));
  if (targets.size) details.push(sources);
  if (view === 'wiki') {
    const extra = node('div');
    const dated = article.facts.filter(f => f.status === 'documented' && f.refs.length &&
      (/^\d{4}-\d{2}-\d{2}$/.test(f.value) || f.presentation === 'year'));
    const releases = dated.filter(f => f.presentation === 'release');
    if (releases.length) {
      const entries = releases.map(f => {
        const candidates = relations.filter(r => r.kind === 'includes' &&
          (f.label === r.label || f.label.endsWith(' ' + r.label)));
        const release = candidates.length === 1 ? candidates[0] : null;
        return { title: f.label, date: f.value, refs: f.refs, target: release?.target, type: release?.type };
      });
      renderDiscography(extra, { ...article, discography: { scope: article.type, entries } }, { lang, onOpen });
    } else if (dated.length > 1) {
      const timeline = dated.map(f => ({ date: String(f.value), text: f.label, refs: f.refs }));
      renderTimeline(extra, { ...article, timeline }, { lang });
    }
    if (extra.firstElementChild) {
      const block = extra.firstElementChild;
      block.firstElementChild.id = 'reader-article-dates';
      block.firstElementChild.tabIndex = -1;
      reading.push(block);
    }
  }
  const sections = view === 'technical'
    ? [technicalMetadata(article, label), ...details, ...reading] : [...reading, ...details];
  root.classList.add('article');
  root.replaceChildren(header);
  if (sections.length) {
    const toc = contents(sections, label);
    toc.prepend(node('strong', label('contents')));
    const toggle = node('button', label('contents'), 'disclosure');
    toggle.type = 'button';
    toggle.setAttribute('aria-expanded', 'false');
    toggle.setAttribute('aria-controls', 'contents-list');
    toc.lastElementChild.id = 'contents-list';
    toggle.onclick = () => toggle.setAttribute('aria-expanded', String(toggle.getAttribute('aria-expanded') !== 'true'));
    toc.firstElementChild.after(toggle);
    const body = node('div', undefined, 'body');
    body.append(...sections);
    root.append(toc, body);
  }
  restoredFocus?.focus({ preventScroll: true });
}
