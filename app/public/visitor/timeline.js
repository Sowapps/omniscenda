const labels = {
    en: {
        heading: 'Timeline',
        open: 'Open related article',
        source: 'Source',
        sources: 'Sources',
        missingSources: 'No source available',
    },
    fr: {
        heading: 'Chronologie',
        open: 'Ouvrir l’article lié',
        source: 'Source',
        sources: 'Sources',
        missingSources: 'Aucune source disponible',
    },
};

const datePattern = /^\d{4}(?:-(?:0[1-9]|1[0-2])(?:-(?:0[1-9]|[12]\d|3[01]))?)?$/;

function parseDate(value) {
    if (typeof value !== 'string' || value !== value.trim() || !datePattern.test(value)
        || value.startsWith('0000')) return null;

    // Pad only for parsing and calendar validation. The DOM retains the original precision.
    const fullDate = (value + '-01-01').slice(0, 10);
    const date = new Date(fullDate + 'T00:00:00Z');
    return Number.isNaN(date.getTime()) || date.toISOString().slice(0, 10) !== fullDate ? null : date;
}

function sourceHref(value) {
    if (typeof value !== 'string') return null;
    try {
        const url = new URL(value);
        return url.protocol === 'https:' || url.protocol === 'http:' ? url.href : null;
    } catch {
        return null;
    }
}

/**
 * Append a timeline to the current article view. Call once per render with the
 * filtered public article. `onOpen(id)` handles navigation in the caller.
 * Events use ISO dates at year, month, or day precision. Sort by the supplied
 * date strings, so a period precedes dates within it and ties keep input order.
 * Resolve references against this article's public sources only.
 */
export function renderTimeline(root, article, { lang, onOpen } = {}) {
    if (!Array.isArray(article?.timeline) || article.timeline.length === 0) return;

    const events = [];
    for (const entry of article.timeline) {
        const date = parseDate(entry?.date);
        if (date && typeof entry.text === 'string' && entry.text.trim()) events.push({ entry, date });
    }
    if (events.length === 0) return;
    events.sort((left, right) => left.entry.date.localeCompare(right.entry.date));

    const locale = /^fr(?:-|$)/i.test(lang ?? article.lang ?? '') ? 'fr' : 'en';
    const copy = labels[locale];
    const dateOptions = { year: 'numeric', timeZone: 'UTC' };
    const formatDate = {
        4: new Intl.DateTimeFormat(locale, dateOptions),
        7: new Intl.DateTimeFormat(locale, { ...dateOptions, month: 'long' }),
        10: new Intl.DateTimeFormat(locale, { ...dateOptions, month: 'long', day: 'numeric' }),
    };
    const sources = new Map();
    if (Array.isArray(article.sources)) {
        for (const source of article.sources) {
            if (typeof source?.id === 'string' && source.id) sources.set(source.id, source);
        }
    }

    const doc = root.ownerDocument;
    const node = (tag, text) => {
        const element = doc.createElement(tag);
        if (text !== undefined) element.textContent = text;
        return element;
    };
    const section = node('section');
    section.className = 'timeline';
    section.lang = locale;
    const list = node('ol');
    section.append(node('h2', copy.heading), list);

    for (const { entry, date } of events) {
        const item = node('li');
        const time = node('time', formatDate[entry.date.length].format(date));
        time.dateTime = entry.date;
        const event = node('p');
        event.append(time, ' — ', entry.text);
        item.append(event);

        const citations = node('ul');
        for (const ref of new Set(Array.isArray(entry.refs) ? entry.refs : [])) {
            const source = sources.get(ref);
            if (!source) continue;

            const title = typeof source.title === 'string' && source.title.trim() ? source.title : copy.source;
            const locator = typeof source.locator === 'string' ? source.locator.trim() : '';
            const label = locator ? `${title} · ${locator}` : title;
            const href = sourceHref(source.url);
            const citation = node('li');
            if (href) {
                const link = node('a', label);
                link.href = href;
                citation.append(link);
            } else {
                citation.textContent = label;
            }
            citations.append(citation);
        }
        if (citations.childElementCount) {
            citations.setAttribute('aria-label', copy.sources);
            item.append(citations);
        } else {
            item.append(node('p', copy.missingSources));
        }

        if (typeof entry.target === 'string' && entry.target.trim() && typeof onOpen === 'function') {
            const button = node('button', copy.open);
            button.type = 'button';
            button.setAttribute('aria-label', `${copy.open} — ${entry.text}`);
            button.addEventListener('click', () => onOpen(entry.target));
            item.append(button);
        }
        list.append(item);
    }
    root.append(section);
}
