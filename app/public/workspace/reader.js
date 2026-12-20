const readers = new WeakMap();
const display = (value) => value === '' || value == null ? '—' : String(value);

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function button(text, onClick) {
  const control = element('button', text);
  control.type = 'button';
  control.addEventListener('click', onClick);
  return control;
}

function searchText(text) {
  return String(text).normalize('NFKD').toLowerCase()
    .replace(/\p{M}/gu, '').replace(/œ/g, 'oe').replace(/æ/g, 'ae')
    .replace(/[^\p{L}\p{N}]+/gu, ' ').trim();
}

function fieldsList(fields) {
  const list = element('dl', undefined, 'reader-fields');
  for (const [label, value] of fields) {
    list.append(element('dt', label), element('dd', display(value)));
  }
  return list;
}

function section(id, heading, ...children) {
  const node = element('section', undefined, 'reader-section');
  const title = element('h3', heading);
  title.id = id;
  title.tabIndex = -1;
  node.append(title, ...children);
  return node;
}

class Reader {
  constructor(root) {
    this.root = root;
    this.previous = [];
    this.next = [];
    this.view = 'wiki';
    this.exports = new Map();

    const search = element('form', undefined, 'reader-search');
    search.setAttribute('role', 'search');
    const label = element('label', 'Search knowledge');
    label.htmlFor = 'reader-query';
    this.query = element('input');
    this.query.type = 'search';
    this.query.id = label.htmlFor;
    this.query.autocomplete = 'off';
    this.query.setAttribute('aria-controls', 'reader-results');
    this.query.addEventListener('input', () => this.showResults());
    search.addEventListener('submit', (event) => {
      event.preventDefault();
      this.resultList.querySelector('button')?.click();
    });
    search.append(label, this.query);

    const layout = element('div', undefined, 'reader-layout');
    const results = element('nav', undefined, 'reader-results');
    results.setAttribute('aria-label', 'Search results');
    this.matchStatus = element('p', undefined, 'reader-meta');
    this.matchStatus.setAttribute('role', 'status');
    this.resultList = element('ul');
    this.resultList.id = 'reader-results';
    results.append(this.matchStatus, this.resultList);

    this.article = element('article', undefined, 'reader-article');
    this.article.setAttribute('aria-labelledby', 'reader-title');
    this.context = element('aside', undefined, 'reader-context');
    this.context.setAttribute('aria-label', 'Record context');
    layout.append(results, this.article, this.context);
    root.replaceChildren(search, layout);
  }

  update(data, act) {
    const actor = data.actor;
    if (this.actor && (actor?.id !== this.actor.id || actor?.role !== this.actor.role)) {
      this.query.value = '';
      this.current = undefined;
      this.previous = [];
      this.next = [];
      this.view = 'wiki';
      this.exports.clear();
    }
    this.actor = actor;
    this.act = act;
    this.records = new Map(data.records.map((record) => [record.id, record]));
    for (const [id, request] of this.exports) {
      const record = this.records.get(id);
      if (!record || record.revision !== request.revision) {
        this.exports.delete(id);
      }
    }
    this.searchIndex = Array.from(this.records.values(), (record) => ({
      record,
      id: searchText(record.id),
      title: searchText(record.title || ''),
      text: searchText([
        record.id, record.title, record.description, record.claim, record.date,
        record.source, record.edition, record.locator, record.quote,
        this.records.has(record.relation) ? record.relation : '',
      ].join(' ')),
    }));
    this.previous = this.liveHistory(this.previous);
    this.next = this.liveHistory(this.next);
    if (!this.records.has(this.current)) {
      const location = this.previous.pop() ?? this.next.pop();
      this.current = location?.id ?? this.records.keys().next().value;
      this.view = location?.view ?? 'wiki';
    }
    if (this.previous.at(-1)?.id === this.current) this.previous.pop();
    if (this.next.at(-1)?.id === this.current) this.next.pop();
    const focused = document.activeElement;
    const focusTarget = this.root.contains(focused) ? focused.id : '';
    const focusedResult = this.resultList.contains(focused) ? focused.dataset.recordId : undefined;
    this.showResults();
    this.showRecord();
    if (focusedResult !== undefined) {
      Array.from(this.resultList.querySelectorAll('button'))
        .find((control) => control.dataset.recordId === focusedResult)
        ?.focus({ preventScroll: true });
    } else if (focusTarget && !this.root.contains(focused)) {
      this.root.querySelector('#' + CSS.escape(focusTarget))?.focus({ preventScroll: true });
    }
  }

  liveHistory(history) {
    const live = [];
    for (const location of history) {
      if (!this.records.has(location.id)) continue;
      if (live.at(-1)?.id === location.id) live.pop();
      live.push(location);
    }
    return live;
  }

  showResults() {
    const query = searchText(this.query.value);
    const terms = query ? [...new Set(query.split(' '))] : [];
    const matches = this.searchIndex.filter(({ text }) => terms.every((term) => text.includes(term)));
    if (query) {
      const rank = ({ id, title }) => {
        if (id === query || title === query) return 0;
        if (terms.every((term) => title.includes(term))) return 1;
        return 2;
      };
      matches.sort((first, second) => rank(first) - rank(second));
    }

    if (this.records.size === 0) {
      this.matchStatus.textContent = 'No published records.';
    } else if (matches.length === 0) {
      this.matchStatus.textContent = 'No matching records.';
    } else {
      this.matchStatus.textContent = matches.length === 1 ? '1 record' : `${matches.length} records`;
    }
    this.resultList.replaceChildren(...matches.map(({ record }) => {
      const row = element('li');
      const open = button(record.title || record.id, () => this.open(record.id));
      open.dataset.recordId = record.id;
      if (record.id === this.current) open.setAttribute('aria-current', 'true');
      row.append(open);
      return row;
    }));
  }

  open(id) {
    if (!this.records.has(id)) return;
    if (id !== this.current) {
      this.previous.push({ id: this.current, view: this.view });
      this.next = [];
      this.current = id;
      this.view = 'wiki';
    }
    this.showSelection();
  }

  move(from, to) {
    const location = from.pop();
    if (!location) return;
    to.push({ id: this.current, view: this.view });
    this.current = location.id;
    this.view = location.view;
    this.showSelection();
  }

  showSelection() {
    this.showResults();
    this.showRecord();
    this.title.focus();
  }

  showRecord() {
    const record = this.records.get(this.current);
    this.title = element('h2', record ? (record.title || record.id) : 'Knowledge reader');
    this.title.id = 'reader-title';
    this.title.tabIndex = -1;
    this.article.replaceChildren(this.title);
    this.context.replaceChildren();
    this.context.hidden = !record;
    if (!record) return;

    const header = element('header', undefined, 'reader-heading');
    const history = element('nav', undefined, 'reader-history');
    history.setAttribute('aria-label', 'Record history');
    for (const [label, id, from, to] of [
      ['← Back to ', 'reader-back', this.previous, this.next],
      ['Forward to ', 'reader-forward', this.next, this.previous],
    ]) {
      const target = this.records.get(from.at(-1)?.id);
      if (!target) continue;
      const control = button(label + (target.title || target.id), () => this.move(from, to));
      control.id = id;
      history.append(control);
    }
    if (history.childElementCount) header.append(history);
    const meta = [record.date, 'Revision ' + record.revision].filter(Boolean).join(' · ');
    header.append(this.title, element('p', meta, 'reader-meta'));

    const controls = element('div', undefined, 'reader-controls');
    const views = element('div', undefined, 'reader-views');
    views.setAttribute('role', 'group');
    views.setAttribute('aria-label', 'Record view');
    for (const [view, label] of [['wiki', 'Wiki'], ['technical', 'Technical record']]) {
      const control = button(label, () => {
        if (this.view === view) return;
        this.view = view;
        this.showRecord();
        this.root.querySelector('#reader-view-' + view).focus({ preventScroll: true });
      });
      control.id = 'reader-view-' + view;
      control.setAttribute('aria-pressed', String(view === this.view));
      views.append(control);
    }

    const exportButton = button('Export JSON', () => this.exportRecord(record.id));
    exportButton.id = 'reader-export';
    exportButton.setAttribute('aria-disabled', String(this.exports.has(record.id)));
    controls.append(views, exportButton);
    const exportMessage = this.exports.has(record.id) ? 'Preparing export…' : '';
    this.exportStatus = element('p', exportMessage, 'reader-meta reader-export-status');
    this.exportStatus.setAttribute('role', 'status');

    const citation = section('reader-citation', 'Citation', fieldsList([
      ['Source', record.source], ['Edition', record.edition], ['Locator', record.locator],
    ]));
    const relation = this.records.get(record.relation);
    const content = this.view === 'wiki'
      ? [
        section('reader-overview', 'Overview',
          element('p', record.description || 'No description available.', 'reader-prose')),
        section('reader-claim', 'Dated claim',
          element('p', record.claim || 'No claim available.', 'reader-prose')),
      ]
      : [
        section('reader-technical', 'Technical fields', fieldsList([
          ['Record ID', record.id], ['Title', record.title], ['Description', record.description],
          ['Claim', record.claim], ['Date', record.date], ['Revision', record.revision],
          ['Related record ID', relation?.id],
        ])),
      ];
    content.push(
      citation,
      section('reader-evidence', 'Evidence',
        record.quote
          ? element('blockquote', record.quote)
          : element('p', 'No quotation available.', 'reader-meta')),
    );
    const connectionsHeading = this.showContext(record, relation, content);
    const shortcuts = element('nav', undefined, 'reader-shortcuts');
    shortcuts.setAttribute('aria-label', 'Record shortcuts');
    shortcuts.append(
      this.headingLink(citation.firstElementChild),
      this.headingLink(connectionsHeading),
    );
    this.article.replaceChildren(header, controls, this.exportStatus, shortcuts, ...content);
  }

  headingLink(heading) {
    const link = element('a', heading.textContent);
    link.href = '#' + heading.id;
    link.addEventListener('click', (event) => {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      const nav = link.parentElement;
      if (nav.classList.contains('reader-contents')) {
        nav.querySelector('[aria-current]')?.removeAttribute('aria-current');
        link.setAttribute('aria-current', 'location');
      }
      heading.focus();
      heading.scrollIntoView({ block: 'start' });
    });
    return link;
  }

  showContext(record, relation, sections) {
    const contents = element('nav', undefined, 'reader-contents');
    contents.setAttribute('aria-label', 'On this page');
    contents.append(element('h3', 'On this page'));
    for (const item of sections) contents.append(this.headingLink(item.firstElementChild));

    const connections = section('reader-related', 'Related records');
    connections.className = 'reader-connections';
    if (record.relation) {
      this.addRelation(connections, 'Links to', relation ? [relation] : []);
    }
    const incoming = Array.from(this.records.values()).filter((item) => item.relation === record.id);
    if (incoming.length) this.addRelation(connections, 'Linked from', incoming);
    if (!record.relation && !incoming.length) {
      connections.append(element('p', 'No related records.', 'reader-meta'));
    }
    this.context.replaceChildren(contents, connections);
    return connections.firstElementChild;
  }

  addRelation(container, label, records) {
    container.append(element('h4', label));
    if (records.length === 0) {
      container.append(element('p', 'Related record unavailable.', 'reader-meta'));
      return;
    }
    const list = element('ul');
    for (const record of records) {
      const item = element('li');
      item.append(button(record.title || record.id, () => this.open(record.id)));
      list.append(item);
    }
    container.append(list);
  }

  async exportRecord(id) {
    if (this.exports.has(id) || this.current !== id) return;
    const pending = { revision: this.records.get(id).revision };
    this.exports.set(id, pending);
    this.root.querySelector('#reader-export').setAttribute('aria-disabled', 'true');
    this.exportStatus.textContent = 'Preparing export…';

    let message = 'Export failed.';
    try {
      const record = await this.act('export', { id });
      if (this.exports.get(id) !== pending || !this.records.has(id) || !this.root.contains(this.article)) return;
      if (record.id !== id || record.revision !== pending.revision) {
        message = 'Record changed. Refresh and try again.';
        return;
      }

      const blob = new Blob([JSON.stringify(record, null, 2) + '\n'], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const download = element('a');
      download.href = url;
      download.download = 'omniscenda-record.json';
      try {
        download.click();
        message = 'Export ready.';
      } finally {
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      }
    } catch {
      // The workspace also displays API errors; keep the reader action retryable.
    } finally {
      if (this.exports.get(id) === pending) {
        this.exports.delete(id);
        if (this.current === id && this.root.contains(this.article)) {
          this.root.querySelector('#reader-export').setAttribute('aria-disabled', 'false');
          this.exportStatus.textContent = message;
        }
      }
    }
  }
}

export function render(root, data, act) {
  let reader = readers.get(root);
  if (!reader || !root.contains(reader.article)) {
    reader = new Reader(root);
    readers.set(root, reader);
  }
  reader.update(data, act);
}
