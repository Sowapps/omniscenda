import { renderArticle } from './article.js';
import { find } from './find.js';
import { translator } from './messages.js';

const ui = Object.fromEntries(
  ['home', 'search', 'query', 'language', 'theme', 'results', 'results-heading', 'results-list',
    'reader-content', 'reader-status', 'retry', 'article', 'export-status']
    .map(id => [id, document.getElementById(id)])
);
const root = document.documentElement;
const languagePreference = 'os-visitor-language';
const themePreference = 'os-reader-theme';
const maxQueryLength = ui.query.maxLength;
const refreshInterval = 30_000;
const requestTimeout = 10_000;
const slugPattern = /^[\p{L}\p{M}\p{N}]+(?:-[\p{L}\p{M}\p{N}]+)*--(?:[0-9a-f]{2}){1,64}$/u;
const notices = {
  en: {
    choose: 'Choose an article from the results.',
    unavailable: 'This article is unavailable.',
    exporting: 'Preparing export…',
    exported: 'Download started.',
    exportFailed: 'The export could not be downloaded.',
    changed: 'The article changed. Review it before exporting again.'
  },
  fr: {
    choose: 'Choisissez un article dans les résultats.',
    unavailable: 'Cet article est indisponible.',
    exporting: 'Préparation de l’export…',
    exported: 'Téléchargement lancé.',
    exportFailed: 'Le téléchargement de l’export a échoué.',
    changed: 'L’article a changé. Consultez-le avant de l’exporter à nouveau.'
  }
};

function storedPreference(key) {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

function savePreference(key, value) {
  try {
    localStorage.setItem(key, value);
  } catch {
    // The preference still applies to this page.
  }
}

function supportedLanguage(language) {
  const primary = language?.toLowerCase().split('-')[0];
  return primary === 'fr' || primary === 'en' ? primary : null;
}

function safeSlug(slug) {
  return typeof slug === 'string' && slug === slug.toLowerCase() && slugPattern.test(slug) ? slug : '';
}

function readRoute() {
  const params = new URLSearchParams(location.search);
  return {
    lang: supportedLanguage(params.get('lang')) ?? preferredLanguage,
    q: (params.get('q') ?? '').slice(0, maxQueryLength).trim(),
    id: params.get('id'),
    slug: params.get('slug') ?? '',
    view: params.get('view') === 'technical' ? 'technical' : 'wiki'
  };
}

function routeUrl({ lang, q, id, slug, view }) {
  const params = new URLSearchParams({ lang });
  if (q) params.set('q', q);
  if (id) params.set('id', id);
  if (safeSlug(slug)) params.set('slug', slug);
  if (view === 'technical') params.set('view', view);
  return `./?${params}`;
}

function selectArticle(articles, { id, slug }) {
  if (id !== null) return articles.find(article => article.id === id);
  if (!safeSlug(slug)) return undefined;
  const matches = articles.filter(article => article.slug === slug);
  return matches.length === 1 ? matches[0] : undefined;
}

function applyTheme(theme) {
  root.dataset.theme = theme;
  for (const button of ui.theme.querySelectorAll('[data-theme-choice]')) {
    button.setAttribute('aria-pressed', String(button.dataset.themeChoice === theme));
  }
}

function localize() {
  root.lang = route.lang;
  ui.language.value = route.lang;
  ui.query.placeholder = t('query');
  ui.home.href = routeUrl({ lang: route.lang });
  ui.home.setAttribute('aria-label', `Omniscenda · ${t('home')}`);
  for (const node of document.querySelectorAll('[data-message]')) {
    node.textContent = t(node.dataset.message);
  }
}

function interceptLink(event) {
  if (event.defaultPrevented || event.button !== 0 || event.altKey || event.ctrlKey ||
      event.metaKey || event.shiftKey) return false;
  event.preventDefault();
  return true;
}

function navigate(next, focus) {
  const url = new URL(routeUrl(next), location.href);
  const active = document.activeElement;
  if (active?.closest('#article, #results')) {
    const links = [...document.querySelectorAll('#article a, #results a')];
    const index = links.indexOf(active);
    if (index >= 0) history.replaceState({ index, href: active.href, top: window.scrollY }, '', location.href);
  }
  if (url.href !== location.href) history.pushState(null, '', url);
  syncRoute(focus);
}

function openArticle(id) {
  if (typeof id !== 'string' || !id) return;
  const article = catalog?.find(candidate => candidate.id === id);
  navigate({ ...route, id, slug: article?.slug, view: 'wiki' }, 'article');
}

function renderResults(matches, selected) {
  ui.results.hidden = matches.length === 0;
  const heading = ui['results-heading'];
  const title = `${t('results')} (${matches.length})`;
  heading.textContent = title;
  const toggle = document.createElement('button');
  toggle.textContent = title;
  toggle.type = 'button';
  toggle.className = 'disclosure';
  toggle.setAttribute('aria-controls', 'results-list');
  toggle.setAttribute('aria-expanded', String(!selected));
  toggle.onclick = () => toggle.setAttribute('aria-expanded', String(toggle.getAttribute('aria-expanded') !== 'true'));
  ui.results.querySelector('.disclosure')?.remove();
  heading.after(toggle);
  const items = document.createDocumentFragment();
  for (const article of matches) {
    const item = document.createElement('li');
    const link = document.createElement('a');
    const title = document.createElement('span');
    const identity = document.createElement('small');
    title.textContent = article.title;
    title.lang = article.languages?.title.lang || article.lang;
    identity.lang = article.lang;
    identity.textContent = article.type;
    if (matches.some(a => a.id !== article.id && a.title === article.title && a.type === article.type)) {
      identity.textContent += ' · ' + (article.lead?.slice(0, 80) || article.id);
      if (matches.some(a => a.id !== article.id && a.title === article.title && a.type === article.type &&
        a.lead?.slice(0, 80) === article.lead?.slice(0, 80)) && article.lead) identity.textContent += ' · ' + article.id;
    }
    const parent = article.relations.find(r => ['about','part_of','included_in'].includes(r.kind));
    if (parent && !article.title.toLowerCase().includes(parent.label.toLowerCase())) {
      identity.textContent += ' · ' + parent.label;
    }
    link.href = routeUrl({ ...route, id: article.id, slug: article.slug, view: 'wiki' });
    link.append(title, document.createTextNode(' '), identity);
    if (selected === article) link.setAttribute('aria-current', 'page');
    link.addEventListener('click', event => {
      if (interceptLink(event)) openArticle(article.id);
    });
    item.append(link);
    items.append(item);
  }
  ui['results-list'].replaceChildren(items);
}

function showResults(selected) {
  const matches = catalog ? (route.q ? find(catalog, route.q, route.lang) : catalog) : [];
  renderResults(matches, selected);
  return matches.length;
}

function render(focus) {
  const messages = notices[route.lang];
  const selected = catalog && (selectArticle(catalog, route) ??
    (route.id === null && !route.slug && !route.q ? catalog[0] : null));
  const resultCount = showResults(selected);
  ui.article.setAttribute('aria-busy', String(catalog === null && !failed));
  ui.retry.hidden = !failed;
  ui.article.replaceChildren();
  ui['export-status'].textContent = '';
  ui['reader-status'].textContent = '';
  if (route.id !== null || route.slug || route.q) ui.home.removeAttribute('aria-current');
  else ui.home.setAttribute('aria-current', 'page');

  if (failed) ui['reader-status'].textContent = t('error');
  else if (!catalog) ui['reader-status'].textContent = t('loading');
  else if (selected) {
    const canonical = { ...route, id: selected.id, slug: safeSlug(selected.slug) };
    if (route.id !== canonical.id || route.slug !== canonical.slug) {
      history.replaceState(null, '', routeUrl(canonical) + location.hash);
      route = canonical;
    }
    renderArticle(ui.article, selected, {
      lang: route.lang,
      view: route.view,
      onView(view) {
        if ((view === 'wiki' || view === 'technical') && view !== route.view) {
          navigate({ ...route, view }, 'view');
        }
      },
      onOpen: openArticle,
      onExport: () => exportArticle(selected),
      t
    });
  } else if (route.id !== null || route.slug) ui['reader-status'].textContent = messages.unavailable;
  else ui['reader-status'].textContent = resultCount ? messages.choose : t('empty');
  document.title = selected ? selected.title + ' · Omniscenda' : 'Omniscenda';

  if (focus === 'results' && resultCount) focusResults();
  else if (focus === 'view' && selected) {
    (ui.article.querySelector('.views [aria-pressed="true"]') ?? ui['reader-content']).focus();
  } else if (focus) {
    ui['reader-content'].focus({ preventScroll: true });
    ui['reader-content'].scrollIntoView({ block: 'start' });
  }
}

function focusResults() {
  const toggle = ui.results.querySelector('.disclosure');
  toggle.setAttribute('aria-expanded', 'true');
  (toggle.offsetWidth ? toggle : ui['results-heading']).focus();
}

function cancelExport() {
  exportRequest?.abort();
  exportRequest = null;
}

function syncRoute(focus) {
  const previous = route;
  route = readRoute();
  if (JSON.stringify(previous) === JSON.stringify(route)) {
    if (focus === 'results' && !ui.results.hidden) focusResults();
    else if (focus) ui['reader-content'].focus();
    return;
  }
  cancelExport();
  ui.query.value = route.q;
  if (route.lang !== previous.lang) {
    t = translator(route.lang);
    localize();
    loadCatalog({ focus });
  } else {
    render(focus);
  }
}

function request(path, params, signal) {
  return fetch(`${path}?${new URLSearchParams(params)}`, {
    cache: 'no-store',
    signal: AbortSignal.any([signal, AbortSignal.timeout(requestTimeout)]),
    redirect: 'error'
  });
}

async function fetchCatalog(lang, signal) {
  const response = await request('/api/reader', { lang }, signal);
  if (!response.ok) throw new Error('Reader request failed');
  const data = await response.json();
  if (data?.lang !== lang || !Array.isArray(data.articles)) throw new Error('Invalid reader response');
  return data.articles;
}

function cancelCatalog() {
  clearTimeout(refreshTimer);
  catalogRequest?.abort();
  catalogRequest = null;
}

function invalidateCatalog(focus) {
  const active = document.activeElement;
  cancelCatalog();
  cancelExport();
  catalog = null;
  failed = true;
  render(focus);
  if (!focus && !active?.isConnected) ui['reader-content'].focus({ preventScroll: true });
}

function applyCatalog(articles, focus) {
  // Identical data should not disturb the DOM, focus or scroll position.
  if (canonicalJson(articles) === canonicalJson(catalog)) return;
  const active = document.activeElement;
  const previous = catalog && selectArticle(catalog, route);
  const selected = selectArticle(articles, route);
  if (previous && canonicalJson(previous) === canonicalJson(selected)) {
    // Keep callbacks bound to the existing rendered article when only other results changed.
    catalog = articles.map(item => item === selected ? previous : item);
    showResults(previous);
  } else {
    catalog = articles;
    render(focus);
  }
  if (!focus && !active?.isConnected) ui['reader-content'].focus({ preventScroll: true });
}

function refreshCatalog() {
  if (!document.hidden && catalog && !catalogRequest) loadCatalog({ background: true });
}

async function loadCatalog({ background = false, focus } = {}) {
  cancelCatalog();
  const pending = new AbortController();
  catalogRequest = pending;
  const { lang } = route;
  if (!background) {
    cancelExport();
    catalog = null;
    failed = false;
    render();
  }
  try {
    const articles = await fetchCatalog(lang, pending.signal);
    if (catalogRequest !== pending) return false;
    applyCatalog(articles, focus);
  } catch {
    if (catalogRequest === pending) invalidateCatalog(focus);
    return false;
  }
  catalogRequest = null;
  if (!document.hidden) refreshTimer = setTimeout(refreshCatalog, refreshInterval);
  if (!background && !focus && location.hash) {
    try {
      document.getElementById(decodeURIComponent(location.hash.slice(1)))?.scrollIntoView();
    } catch {
      // An invalid fragment has no target.
    }
  }
  return true;
}

function canonicalJson(data) {
  return JSON.stringify(data, (_, value) => {
    if (!value || typeof value !== 'object' || Array.isArray(value)) return value;
    return Object.fromEntries(Object.keys(value).sort().map(key => [key, value[key]]));
  });
}

function download(blob, slug) {
  const link = document.createElement('a');
  const url = URL.createObjectURL(blob);
  link.href = url;
  link.download = (safeSlug(slug) || 'omniscenda-record') + '.json';
  document.body.append(link);
  try {
    link.click();
  } finally {
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
}

async function exportArticle(article) {
  if (exportRequest || !catalog || selectArticle(catalog, route) !== article) return;
  const { lang } = route;
  const messages = notices[lang];
  const pending = new AbortController();
  exportRequest = pending;
  ui['export-status'].textContent = messages.exporting;
  try {
    const response = await request('/api/reader/export', { id: article.id, lang }, pending.signal);
    if (exportRequest !== pending) return;
    if ([401, 403, 404, 410].includes(response.status)) {
      await loadCatalog({ background: true });
      if (exportRequest === pending) ui['export-status'].textContent = messages.exportFailed;
      return;
    }
    if (!response.ok) throw new Error('Export request failed');
    const blob = await response.blob();
    const exported = JSON.parse(await blob.text());
    if (exportRequest !== pending) return;

    // Start a new projection read after the export body arrives.
    const readable = await loadCatalog({ background: true });
    if (exportRequest !== pending) return;
    if (!readable) throw new Error('Export could not be revalidated');
    const latest = selectArticle(catalog, { id: article.id });
    if (canonicalJson(latest) !== canonicalJson(article)) {
      ui['export-status'].textContent = latest ? messages.changed : messages.exportFailed;
      return;
    }
    // Export rights may exclude a visible neighbour and its dependent paragraphs.
    const check = await request('/api/reader/export', { id: article.id, lang }, pending.signal);
    if (!check.ok) throw new Error('Export is no longer available');
    const confirmed = await check.json();
    if (exportRequest !== pending) return;
    if (confirmed.id !== latest.id || confirmed.revision !== latest.revision ||
        canonicalJson(exported) !== canonicalJson(confirmed)) throw new Error('Export changed');
    download(blob, article.slug);
    ui['export-status'].textContent = messages.exported;
  } catch {
    if (exportRequest !== pending) return;
    ui['export-status'].textContent = messages.exportFailed;
  } finally {
    if (exportRequest === pending) exportRequest = null;
  }
}

const preferredLanguage = supportedLanguage(storedPreference(languagePreference)) ??
  navigator.languages.map(supportedLanguage).find(Boolean) ?? 'en';
let route = readRoute();
let t = translator(route.lang);
let catalog = null;
let catalogRequest = null;
let exportRequest = null;
let refreshTimer;
let failed = false;

ui.home.addEventListener('click', event => {
  if (interceptLink(event)) navigate({ lang: route.lang }, 'article');
});
ui.search.addEventListener('submit', event => {
  event.preventDefault();
  const q = ui.query.value.trim();
  ui.query.value = q;
  navigate({ lang: route.lang, q }, 'results');
});
ui.language.addEventListener('change', () => {
  const lang = supportedLanguage(ui.language.value);
  if (!lang) return;
  savePreference(languagePreference, lang);
  navigate({ ...route, lang });
});
ui.theme.addEventListener('click', event => {
  const theme = event.target.closest('[data-theme-choice]')?.dataset.themeChoice;
  if (theme !== 'dark' && theme !== 'light') return;
  applyTheme(theme);
  savePreference(themePreference, theme);
});
ui.retry.addEventListener('click', () => loadCatalog({ focus: 'article' }));
document.addEventListener('visibilitychange', () => {
  if (document.hidden) clearTimeout(refreshTimer);
  else refreshCatalog();
});
window.addEventListener('popstate', event => {
  syncRoute();
  const saved = event.state;
  if (!saved?.href) return;
  const link = document.querySelectorAll('#article a, #results a')[saved.index];
  if (link?.href !== saved.href) return;
  link.closest('nav')?.querySelector('.disclosure')?.setAttribute('aria-expanded', 'true');
  link.focus({ preventScroll: true });
  window.scrollTo(0, saved.top);
});
window.addEventListener('pagehide', () => {
  cancelCatalog();
  cancelExport();
  catalog = null;
  ui.article.replaceChildren();
  ui['results-list'].replaceChildren();
});
window.addEventListener('pageshow', event => {
  if (event.persisted) loadCatalog();
});

ui.query.value = route.q;
const initialUrl = new URL(location.href);
if (!supportedLanguage(initialUrl.searchParams.get('lang'))) {
  initialUrl.searchParams.set('lang', route.lang);
  history.replaceState(null, '', initialUrl);
}
applyTheme(storedPreference(themePreference) === 'light' ? 'light' : 'dark');
localize();
loadCatalog();
