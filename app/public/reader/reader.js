'use strict';

const byId = id => document.getElementById(id);
const identifier = /^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}(?![\s\S])/;
const contract = 'os-service/1';
const parameters = new URLSearchParams(location.search);
const requestedSnapshot = parameters.get('snapshot');
const snapshot = requestedSnapshot ?? document.body.dataset.snapshot;
const messages = {
  400: 'The service rejected the request.',
  403: 'Access denied.',
  404: 'The requested item is unavailable at this version.',
  503: 'The applicable access policy could not be established.',
};
let activeRead;
let activeSearch;
let currentRecord;

function node(tag, text, className) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  if (className) element.className = className;
  return element;
}

function isObject(value) {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

function exactJSON(source) {
  const tokens = /"(?:[^"\\]|\\[\s\S])*"|-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?/g;
  return JSON.parse(source.replace(tokens, token => token[0] === '"' ? token : `"${token}"`));
}

function fields(target, pairs) {
  for (const [label, value] of pairs) {
    if (value === undefined || value === '') continue;
    const description = node('dd');
    description.append(valueNode(value));
    target.append(node('dt', label), description);
  }
}

function valueNode(value) {
  if (isObject(value)) {
    if (!Object.keys(value).length) return document.createTextNode('{}');
    const list = node('dl', undefined, 'technical-fields');
    fields(list, Object.entries(value));
    return list;
  }
  if (Array.isArray(value)) {
    if (!value.length) return document.createTextNode('[]');
    const list = node('ul');
    for (const item of value) {
      const row = node('li');
      row.append(valueNode(item));
      list.append(row);
    }
    return list;
  }
  return document.createTextNode(value === null ? 'null' : String(value));
}

async function request(path, options = {}) {
  const response = await fetch(path, { ...options, mode: 'same-origin', redirect: 'error', cache: 'no-store' });
  if (response.status !== 200) throw new Error(messages[response.status] || 'The service could not complete the request.');
  const source = await response.text();
  const envelope = JSON.parse(source);
  if (envelope.contract !== contract || envelope.status !== 'ok' || envelope.error !== null || !isObject(envelope.result)) {
    throw new Error('The service returned an unexpected response.');
  }
  return { result: envelope.result, exact: exactJSON(source).result, source };
}

function setView(technical) {
  byId('wiki-view').hidden = !currentRecord || technical;
  byId('technical-view').hidden = !currentRecord || !technical;
  byId('wiki-button').setAttribute('aria-pressed', String(!technical));
  byId('technical-button').setAttribute('aria-pressed', String(technical));
}

function clearRecord() {
  currentRecord = null;
  byId('view-switch').hidden = true;
  byId('contents').hidden = true;
  byId('context').hidden = true;
  setView(false);
  for (const id of ['overview-content', 'answer', 'citations', 'technical-fields', 'summary-fields', 'relations', 'provenance']) {
    byId(id).replaceChildren();
  }
  byId('omissions').textContent = '';
}

function recordLink(target) {
  const url = new URL(location.href);
  url.search = new URLSearchParams({ id: target, snapshot }).toString();
  url.hash = '';
  return url;
}

function omissionText(omissions) {
  if (!Array.isArray(omissions)) return '';
  const codes = omissions.map(item => typeof item === 'string' ? item : item?.code).filter(code => typeof code === 'string');
  return codes.length ? `Omissions: ${codes.join(', ')}` : '';
}

function citationCard(citation, signal) {
  const card = node('div', undefined, 'source-entry');
  const content = node('div');
  card.append(node('span', '↳', 'source-number'), content);
  content.append(node('h3', citation.work || citation.constituent_id || 'Source'));
  content.append(node('p', [citation.edition, citation.locator, citation.language].filter(value => typeof value === 'string').join(' · '), 'source-meta'));
  const showQuote = (parent, quote, language) => {
    const block = node('blockquote', quote);
    if (typeof language === 'string') block.lang = language;
    parent.append(block);
  };
  if (typeof citation.quote === 'string' && citation.quote) {
    showQuote(content, citation.quote, citation.language);
  } else if (typeof citation.constituent_id === 'string' && identifier.test(citation.constituent_id)) {
    const button = node('button', 'Read quotation', 'quote-button');
    button.type = 'button';
    const feedback = node('p', '', 'small');
    feedback.setAttribute('role', 'status');
    const detail = node('div');
    button.addEventListener('click', async () => {
      button.disabled = true;
      detail.replaceChildren();
      feedback.textContent = 'Reading citation…';
      try {
        const target = citation.constituent_id;
        const { result } = await request(`/v1/citations/${encodeURIComponent(target)}?${new URLSearchParams({ snapshot })}`, { signal });
        if (signal.aborted) return;
        if (result.target !== target || result.snapshot !== snapshot) throw new Error('The service returned an unexpected response.');
        if (result.answerability === 'abstain') {
          feedback.textContent = `The service abstained from providing a quotation. ${omissionText(result.omissions)}`;
        } else if (typeof result.citation?.quote === 'string' && result.citation.quote) {
          showQuote(detail, result.citation.quote, result.citation.language);
          feedback.textContent = 'Quotation loaded.';
        } else {
          feedback.textContent = 'The service returned no quotation.';
        }
      } catch (error) {
        if (!signal.aborted) feedback.textContent = error.message;
      } finally {
        button.disabled = false;
      }
    });
    content.append(button, feedback, detail);
  }
  return card;
}

function showRecord(result, exact, source, signal) {
  currentRecord = result;
  const record = Array.isArray(result.records) ? result.records.find(item => item?.id === result.target) : undefined;
  byId('title').textContent = record?.label || result.target;
  if (typeof record?.language === 'string') byId('title').lang = record.language;
  else byId('title').removeAttribute('lang');
  document.title = `${byId('title').textContent} · Omniscenda`;
  byId('record-kind').textContent = record?.kind || 'Knowledge';
  byId('lead').textContent = 'Knowledge, its exact values, and the sources available at this version.';
  byId('overview-content').append(node('p', result.answerability === 'abstain'
    ? 'The service abstained from answering for this record.'
    : 'This record contains structured information. A long description is not available in the current response.'));
  const answer = exact.answer ?? exact.extract;
  if (result.answerability !== 'abstain' && answer !== undefined && answer !== null) {
    if (isObject(answer) && typeof answer.reading === 'string') {
      const panel = node('div', undefined, 'measurement');
      const value = node('div', answer.reading, 'measure-value');
      if (typeof answer.unit === 'string') value.append(node('span', answer.unit));
      panel.append(node('div', 'Recorded reading', 'eyebrow'), value);
      byId('answer').append(panel);
    }
    byId('answer').append(valueNode(answer));
  } else {
    byId('answer').append(node('p', 'No answer is available.'));
  }
  const citations = [result.citation, ...(Array.isArray(result.citations) ? result.citations : [])].filter(isObject);
  for (const citation of citations) byId('citations').append(citationCard(citation, signal));
  if (!citations.length) byId('citations').append(node('p', 'No citation was supplied in this response.', 'small'));
  fields(byId('technical-fields'), [['Knowledge ID', result.target], ['Revision', result.revision], ['Snapshot', result.snapshot], ['Answerability', result.answerability], ['Answer', answer], ['Omissions', exact.omissions]]);
  byId('raw-response').textContent = source;
  byId('answerability').textContent = result.answerability === 'supported' ? 'Source-supported' : String(result.answerability || 'Unknown status');
  fields(byId('summary-fields'), [['Knowledge ID', result.target], ['Kind', record?.kind], ['Language', record?.language], ['Corpus version', result.snapshot]]);
  byId('omissions').textContent = omissionText(result.omissions);
  for (const related of (Array.isArray(result.records) ? result.records : [])) {
    if (related?.id === result.target || typeof related?.id !== 'string' || !identifier.test(related.id)) continue;
    const link = node('a', undefined, 'relation');
    link.href = recordLink(related.id);
    link.append(node('span', related.kind || 'Related record'), node('strong', related.label || related.id));
    byId('relations').append(link);
  }
  if (!byId('relations').childElementCount) byId('relations').append(node('p', 'No connected record was supplied.', 'small'));
  fields(byId('provenance'), [['Snapshot', result.snapshot], ['Record revision', result.revision], ['Policy revision', result.provenance?.policy_revision], ['Record SHA-256', result.provenance?.record_sha256], ['Manifest SHA-256', result.provenance?.manifest_sha256]]);
  byId('contents').hidden = false;
  byId('context').hidden = false;
  byId('view-switch').hidden = false;
  setView(false);
}

async function openKnowledge(target) {
  activeRead?.abort();
  activeRead = new AbortController();
  const { signal } = activeRead;
  clearRecord();
  if (!identifier.test(target) || !identifier.test(snapshot)) {
    byId('status').textContent = 'Enter a valid knowledge ID and corpus version.';
    return;
  }
  byId('status').textContent = 'Reading knowledge…';
  try {
    const { result, exact, source } = await request(`/v1/knowledge/${encodeURIComponent(target)}?${new URLSearchParams({ snapshot })}`, { signal });
    if (signal.aborted) return;
    if (result.target !== target || result.snapshot !== snapshot) throw new Error('The service returned an unexpected response.');
    showRecord(result, exact, source, signal);
    byId('target').value = target;
    history.replaceState(null, '', recordLink(target));
    byId('status').textContent = result.answerability === 'abstain' ? 'Read returned an abstention.' : 'Knowledge loaded.';
  } catch (error) {
    if (!signal.aborted) {
      byId('title').textContent = 'Knowledge unavailable';
      byId('lead').textContent = '';
      byId('status').textContent = error.message;
    }
  }
}

async function search(text, cursor) {
  if (!identifier.test(snapshot)) {
    byId('status').textContent = 'The requested corpus version is invalid.';
    return;
  }
  activeSearch?.abort();
  activeSearch = new AbortController();
  const { signal } = activeSearch;
  const output = byId('search-results');
  output.replaceChildren();
  output.hidden = true;
  byId('status').textContent = 'Searching…';
  try {
    const { result } = await request('/v1/search', {
      method: 'POST', headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
      body: JSON.stringify({ contract, operation: 'search', snapshot, text, cursor }), signal,
    });
    if (signal.aborted) return;
    if (result.operation !== 'search' || result.snapshot !== snapshot || result.answerability !== 'abstain' || !Array.isArray(result.candidates)) {
      throw new Error('The service returned an unexpected response.');
    }
    output.append(node('h2', 'Search results'));
    for (const candidate of result.candidates) {
      if (typeof candidate?.id !== 'string' || !identifier.test(candidate.id) || typeof candidate.label !== 'string') throw new Error('The service returned an unexpected response.');
      const row = node('div', undefined, 'search-row');
      const button = node('button', candidate.label);
      button.type = 'button';
      button.setAttribute('aria-label', `Open knowledge ${candidate.id}`);
      button.addEventListener('click', async () => {
        await openKnowledge(candidate.id);
        if (currentRecord?.target === candidate.id) {
          byId('title').tabIndex = -1;
          byId('title').focus();
        }
      });
      row.append(button, node('span', candidate.id, 'small'));
      output.append(row);
    }
    if (typeof result.next_cursor === 'string') {
      const next = node('button', 'Next results', 'quote-button');
      next.type = 'button';
      next.addEventListener('click', () => search(text, result.next_cursor));
      output.append(next);
    }
    output.hidden = false;
    byId('status').textContent = result.candidates.length ? `${result.candidates.length} candidate(s) found.` : 'No matching candidates.';
  } catch (error) {
    if (!signal.aborted) {
      output.replaceChildren();
      output.hidden = true;
      byId('status').textContent = error.message;
    }
  }
}

byId('wiki-button').addEventListener('click', () => setView(false));
byId('technical-button').addEventListener('click', () => setView(true));
document.querySelectorAll('#contents a').forEach(link => link.addEventListener('click', () => setView(false)));
byId('lookup').addEventListener('submit', event => { event.preventDefault(); openKnowledge(byId('target').value.trim()); });
byId('search').addEventListener('submit', event => {
  event.preventDefault();
  const text = byId('query').value.trim();
  if (!text || [...text].length > 256) {
    byId('status').textContent = 'Enter between 1 and 256 characters to search.';
    return;
  }
  search(text);
});

function syncAppearance() {
  const { theme, style } = document.documentElement.dataset;
  byId('dark-mode').setAttribute('aria-pressed', String(theme === 'dark'));
  byId('light-mode').setAttribute('aria-pressed', String(theme === 'light'));
  byId('reader-style').value = style;
  byId('appearance-label').textContent = `${theme === 'dark' ? 'Dark' : 'Light'} · ${{ os: 'Standard', reading: 'Reading', compact: 'Compact' }[style]}`;
}

function savePreference(key, value) {
  try { localStorage.setItem(key, value); byId('appearance-status').hidden = true; }
  catch { byId('appearance-status').textContent = 'Preference applied for this page. Browser storage is unavailable.'; byId('appearance-status').hidden = false; }
}

for (const theme of ['dark', 'light']) {
  byId(`${theme}-mode`).addEventListener('click', () => {
    document.documentElement.dataset.theme = theme;
    syncAppearance();
    savePreference('os-reader-theme', theme);
  });
}
byId('reader-style').addEventListener('change', event => {
  const style = event.target.value;
  if (!['os', 'reading', 'compact'].includes(style)) return;
  document.documentElement.dataset.style = style;
  syncAppearance();
  savePreference('os-reader-presentation', style);
});
document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && byId('appearance').open) {
    byId('appearance').open = false;
    byId('appearance').querySelector('summary').focus();
  }
});
syncAppearance();
byId('corpus-label').textContent = snapshot === document.body.dataset.snapshot ? 'Optics demonstration' : snapshot;
const sectionLinks = [...document.querySelectorAll('#contents a')];
function markSection(id) {
  for (const link of sectionLinks) {
    if (link.hash === `#${id}`) link.setAttribute('aria-current', 'location');
    else link.removeAttribute('aria-current');
  }
}
markSection('overview');
sectionLinks.forEach(link => link.addEventListener('click', () => markSection(link.hash.slice(1))));
if ('IntersectionObserver' in window) {
  const observer = new IntersectionObserver(entries => {
    const visible = entries.filter(entry => entry.isIntersecting).sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top);
    if (visible.length && currentRecord && !byId('wiki-view').hidden) markSection(visible[0].target.id);
  }, { rootMargin: '-10% 0px -65% 0px' });
  for (const id of ['overview', 'values', 'sources']) observer.observe(byId(id));
}
const initialTarget = parameters.get('id');
if (initialTarget) openKnowledge(initialTarget);
