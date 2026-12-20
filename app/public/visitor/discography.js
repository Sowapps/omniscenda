const labels = {
  en: { heading: 'Discography', scope: 'Scope', type: 'Type', role: 'Role', sources: 'Sources' },
  fr: { heading: 'Discographie', scope: 'Périmètre', type: 'Type', role: 'Rôle', sources: 'Sources' },
};

function hasText(value) {
  return typeof value === 'string' && value.trim() !== '';
}

function isDiscographyDate(value) {
  if (typeof value !== 'string' || value.startsWith('0000')) return false;
  if (value.length === 4) return /^\d{4}$/.test(value);
  if (value.length !== 10 || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;

  const date = new Date(`${value}T00:00:00Z`);
  return Number.isFinite(date.getTime()) && date.toISOString().slice(0, 10) === value;
}

function sourceUrl(value) {
  if (!hasText(value)) return null;
  try {
    const url = new URL(value);
    return url.protocol === 'https:' || url.protocol === 'http:' ? url.href : null;
  } catch {
    return null;
  }
}

/** Append a discography for a public reader article. Keep entry order and supplied date precision. */
export function renderDiscography(root, article, { lang = article?.lang, onOpen } = {}) {
  const discography = article?.discography;
  if (!hasText(discography?.scope) || !Array.isArray(discography.entries)) return;

  const sources = new Map();
  if (Array.isArray(article.sources)) {
    for (const source of article.sources) {
      if (hasText(source?.id) && hasText(source.title)) sources.set(source.id, source);
    }
  }

  const locale = /^fr(?:-|$)/i.test(lang ?? '') ? 'fr' : 'en';
  const copy = labels[locale];
  const node = (tag, text) => {
    const element = root.ownerDocument.createElement(tag);
    if (text !== undefined) element.textContent = text;
    return element;
  };

  const entries = node('ul');
  for (const entry of discography.entries) {
    if (!isDiscographyDate(entry?.date) || !hasText(entry.title) || !Array.isArray(entry.refs)) continue;

    // A row needs at least one source in the public article payload.
    const citations = node('ul');
    citations.setAttribute('aria-label', copy.sources);
    for (const id of new Set(entry.refs)) {
      const source = sources.get(id);
      if (!source) continue;
      const citation = node('li');
      const href = sourceUrl(source.url);
      if (href) {
        const link = node('a', source.title);
        link.href = href;
        citation.append(link);
      } else {
        citation.textContent = source.title;
      }
      if (hasText(source.locator)) citation.append(' — ', source.locator);
      citations.append(citation);
    }
    if (!citations.childElementCount) continue;

    const date = node('time', entry.date);
    date.dateTime = entry.date;
    const target = entry.target;
    const canOpen = hasText(target) && typeof onOpen === 'function';
    const title = node(canOpen ? 'button' : 'span', entry.title);
    if (canOpen) {
      title.type = 'button';
      title.setAttribute('aria-label', [entry.title, entry.type, entry.role, entry.date].filter(Boolean).join(' · '));
      title.addEventListener('click', () => onOpen(target));
    }

    const row = node('li');
    const details = node('p');
    details.append(date, ' — ', title);
    if (hasText(entry.type)) details.append(` · ${copy.type} · ${entry.type}`);
    if (hasText(entry.role)) details.append(` · ${copy.role} · ${entry.role}`);
    row.append(details, node('p', copy.sources), citations);
    entries.append(row);
  }
  if (!entries.childElementCount) return;

  const section = node('section');
  section.className = 'discography';
  section.lang = locale;
  section.setAttribute('aria-label', copy.heading);
  section.append(node('h2', copy.heading), node('p', `${copy.scope}: ${discography.scope}`), entries);
  root.append(section);
}
