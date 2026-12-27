'use strict';

const lang = document.documentElement.lang === 'fr' ? 'fr' : 'en';
const words = lang === 'fr' ? {
  previous: 'Retour à la page précédente',
  year: 'Année du calendrier',
} : {
  previous: 'Return to the previous reader page',
  year: 'Calendar year',
};
const search = document.querySelector('form.search');
const searchInput = search?.querySelector('input[name="q"]');
const query = searchInput?.value ?? '';
const readerRoot = `/${lang}/wiki/`;
const current = new URL(location.href);
const address = url => url.pathname + url.search + url.hash;
const isReaderPage = url => url.origin === location.origin &&
  /^\/(?:fr|en)\/(?:wiki\/|help\/reading$|(?:history|sources)\/.+)/.test(url.pathname);
const isArticle = url => url.origin === location.origin && url.pathname.startsWith(readerRoot) &&
  url.pathname !== readerRoot;
const sameArticle = (a, b) => a.pathname.replace(/\/technical$/, '') === b.pathname.replace(/\/technical$/, '');

const preferences = document.querySelector('[data-wiki-preferences]');
const menus = document.querySelectorAll('.masthead-actions details');
for (const menu of menus) {
  menu.addEventListener('keydown', event => {
    if (event.key === 'Escape' && menu.open) {
      event.preventDefault();
      menu.open = false;
      menu.querySelector('summary').focus();
    }
  });
  menu.addEventListener('focusout', event => {
    if (event.relatedTarget && !menu.contains(event.relatedTarget)) menu.open = false;
  });
}
document.addEventListener('click', event => {
  for (const menu of menus) {
    if (!menu.contains(event.target)) menu.open = false;
  }
});

const alternate = preferences?.querySelector('[data-wiki-alternate]');
if (alternate) {
  const destination = new URL(alternate.href);
  const defaultFragment = destination.hash;
  const updateAlternate = () => {
    destination.hash = location.hash || defaultFragment;
    alternate.href = destination.href;
  };
  window.addEventListener('hashchange', updateAlternate);
  window.addEventListener('pageshow', updateAlternate);
  updateAlternate();
}

function readerUrl(path) {
  const url = new URL(path, location.origin);
  if (query) url.searchParams.set('q', query);
  return url;
}

function ordinaryClick(event) {
  return !event.defaultPrevented && event.button === 0 &&
    !event.ctrlKey && !event.metaKey && !event.shiftKey && !event.altKey;
}

function fragmentId(hash) {
  try {
    return decodeURIComponent(hash.slice(1));
  } catch {
    return '';
  }
}

// The reader suppresses referrers. Pass a one-time reader address within this tab.
const transferKey = 'os-wiki-navigation';
const departureKey = 'os-wiki-departure';
try {
  const transfer = JSON.parse(sessionStorage.getItem(transferKey));
  sessionStorage.removeItem(transferKey);
  if (transfer?.to === address(current) && Date.now() - transfer.at < 15000) {
    history.replaceState({...history.state, wikiArrival: transfer}, '');
  }
} catch {
  // Query links and native browser history are available without storage.
}
const arrival = history.state?.wikiArrival;

for (const link of document.querySelectorAll(
  '.destinations a[href^="/"], .reading a[href^="/"], .parents a[href^="/"], .views a[href^="/"]'
)) {
  const target = new URL(link.href);
  if (isArticle(target)) link.href = readerUrl(target).href;
}

function linksTo(href) {
  return [...document.links].filter(link => link.href === href);
}

function rememberNavigation(target, link = null) {
  const source = new URL(location.href);
  const to = address(target);
  const from = address(source);
  const origin = link ? {href: link.href, index: linksTo(link.href).indexOf(link)} : null;
  history.replaceState({...history.state, wikiDeparture: {to, origin}}, '');
  if (source.pathname === target.pathname && source.search === target.search && target.hash) return;
  try {
    sessionStorage.setItem(transferKey, JSON.stringify({
      to,
      from,
      cursor: source.pathname === readerRoot ? source.searchParams.get('cursor') : arrival?.cursor,
      at: Date.now(),
    }));
  } catch {
    // The links still work without storage.
  }
}

const main = document.querySelector('main');
const pageHeading = main?.querySelector('h1');

function focusDestination(target) {
  if (!target || target === document.activeElement) return;
  if (!target.matches('a[href], button, input, [tabindex]')) target.tabIndex = -1;
  target.focus();
}

function focusFragment() {
  const target = document.getElementById(fragmentId(location.hash));
  if (!main?.contains(target)) return false;
  focusDestination(target);
  return true;
}

function restoreDeparture(from) {
  const departure = history.state?.wikiDeparture;
  if (!departure || (from && from !== departure.to)) return false;
  const origin = departure.origin;
  const target = origin ? linksTo(origin.href)[origin.index] : searchInput;
  focusDestination(target ?? pageHeading ?? main);
  return true;
}

document.addEventListener('click', event => {
  const link = event.target.closest('a[href]');
  if (!link || !ordinaryClick(event) || (link.target && link.target !== '_self') || link.hasAttribute('download')) return;
  const target = new URL(link.href);
  if (!isReaderPage(target)) return;
  if (address(target) === address(new URL(location.href)) && target.hash) {
    focusFragment();
    return;
  }
  rememberNavigation(target, link);
});

search?.addEventListener('submit', event => {
  if (event.defaultPrevented || !searchInput) return;
  const target = new URL(search.action);
  target.search = new URLSearchParams(new FormData(search));
  rememberNavigation(target);
});

window.addEventListener('pagehide', () => {
  try {
    sessionStorage.setItem(departureKey, address(new URL(location.href)));
  } catch {
    // Native history remains available.
  }
});

window.addEventListener('pageshow', event => {
  const type = performance.getEntriesByType('navigation')[0]?.type;
  if (event.persisted || type === 'back_forward') {
    let from;
    try {
      from = sessionStorage.getItem(departureKey);
    } catch {
      // The saved control can still be resolved within this entry.
    }
    if (restoreDeparture(from)) return;
  }
  if (!focusFragment() && arrival && type !== 'reload') focusDestination(pageHeading ?? main);
});

window.addEventListener('hashchange', event => {
  if (event.newURL !== location.href) return;
  if (!restoreDeparture(address(new URL(event.oldURL))) && !focusFragment()) {
    focusDestination(pageHeading ?? main);
  }
});

const heading = document.querySelector('.article-header > h1');
const calendarLists = document.querySelectorAll(
  '.reading > .node-timeline:is([id^="calendar-"], :has(> [id^="calendar-"])) > .items'
);
const isYear = heading && /^\d{4}$/.test(heading.textContent) && calendarLists.length > 0;
if (heading) {
  const header = heading.parentElement;
  const back = header.querySelector('.back');
  const searchBack = back?.querySelector('a');
  const from = arrival ? new URL(arrival.from, location.origin) : null;

  function returnToPrevious(link) {
    link.addEventListener('click', event => {
      if (ordinaryClick(event) && history.state?.wikiArrival?.at === arrival.at) {
        event.preventDefault();
        history.back();
      }
    });
  }

  if (searchBack && arrival?.cursor) {
    const url = new URL(searchBack.href);
    url.searchParams.set('cursor', arrival.cursor);
    searchBack.href = url.href;
  }
  const fromSearch = from?.origin === location.origin && from.pathname === readerRoot;
  if (searchBack && fromSearch) {
    returnToPrevious(searchBack);
  } else if (from && isReaderPage(from) && !sameArticle(from, current)) {
    const link = document.createElement('a');
    link.href = from.href;
    link.textContent = words.previous;
    returnToPrevious(link);
    const links = back ?? document.createElement('p');
    links.className = 'back';
    links.append(link);
    if (!links.isConnected) heading.before(links);
  }

  const anchor = document.getElementById(fragmentId(current.hash));
  const inclusion = anchor?.matches('.node-include_page') ? anchor : anchor?.parentElement;
  const includedOriginal = inclusion?.matches('.node-include_page')
    ? inclusion.querySelector(':scope > .original') : null;
  if (includedOriginal && searchBack) {
    const sectionBack = searchBack.cloneNode(true);
    if (fromSearch) returnToPrevious(sectionBack);
    includedOriginal.classList.add('with-return');
    includedOriginal.append(sectionBack);
  }

  if (isYear && !header.querySelector('.identity-type')) {
    const label = document.createElement('p');
    label.className = 'identity-type';
    label.textContent = words.year;
    heading.after(label);
  }
}

function mergeCitations(target, duplicate) {
  const extra = duplicate.querySelector(':scope > .citations');
  if (!extra) return;
  const current = target.querySelector(':scope > .citations');
  if (!current) {
    const after = target.querySelector(':scope > :is(.context, .reason)');
    if (after) after.before(extra);
    else target.append(extra);
    return;
  }
  const sources = new Map(Array.from(current.querySelectorAll('a'), link => [link.hash, link]));
  for (const link of extra.querySelectorAll('a')) {
    if (!sources.has(link.hash)) sources.set(link.hash, link);
  }
  const links = [...sources.values()].sort((a, b) => a.hash.localeCompare(b.hash, lang, {numeric: true}));
  current.replaceChildren();
  for (const link of links) {
    if (current.childElementCount) current.append(' ');
    current.append(link);
  }
}

function statementKey(row) {
  const title = row.querySelector(':scope > a, :scope > span[lang], :scope > span:not([class])');
  const value = row.querySelector(':scope > .value');
  const date = row.querySelector(':scope > .date time');
  if (!title) return null;
  return JSON.stringify([
    title.textContent.trim(), title.getAttribute('href'), title.lang,
    date?.dateTime ?? value?.textContent.trim(),
    ...['status', 'context', 'reason'].map(name => {
      const field = row.querySelector(`:scope > .${name}`);
      return field ? [field.textContent.trim(), field.lang] : null;
    }),
  ]);
}

// Only collapse identical rendered statements. Different dates, subjects,
// statuses and reasons retain their own rows and citation links.
if (isYear) {
  for (const list of calendarLists) {
    const seen = new Map();
    let previousDate;
    for (const row of [...list.children]) {
      const key = statementKey(row);
      if (key === null) continue;
      if (seen.has(key)) {
        mergeCitations(seen.get(key), row);
        row.remove();
      } else {
        seen.set(key, row);
        const date = row.querySelector(':scope > .date time')?.dateTime;
        if (date && date === previousDate) row.classList.add('same-calendar-date');
        previousDate = date;
      }
    }
  }
}

// The default article timeline can project the same statement as the facts
// table. Keep the dated reading and merge all of the fact's citations into it.
if (!document.querySelector('.reading > .technical')) {
  const timeline = new Map();
  for (const row of document.querySelectorAll('.reading > #timeline.node-timeline > .items > li')) {
    const key = statementKey(row);
    if (key !== null) timeline.set(key, row);
  }
  const facts = document.querySelector('.reading > #facts.node-facts');
  for (const row of facts?.querySelectorAll(':scope > .items > li') ?? []) {
    const datedRow = timeline.get(statementKey(row));
    if (datedRow) {
      mergeCitations(datedRow, row);
      row.remove();
    }
  }
}

const lightTheme = document.querySelector('[data-wiki-theme]');
if (lightTheme) {
  const preference = 'os-wiki-light';
  const status = document.querySelector('[data-wiki-theme-status]');
  try {
    lightTheme.checked = localStorage.getItem(preference) === 'true';
  } catch {
    // The checkbox also works without persistent storage or scripting.
  }
  lightTheme.addEventListener('change', () => {
    try {
      localStorage.setItem(preference, String(lightTheme.checked));
      status.textContent = '';
    } catch {
      status.textContent = status.dataset.wikiThemeStatus;
    }
  });
}

const outline = document.querySelector('[data-wiki-outline]');
if (outline) {
  const links = Array.from(outline.querySelectorAll('a[href^="#"]'));
  const updateCurrent = () => {
    const current = fragmentId(window.location.hash);
    for (const link of links) {
      if (current && fragmentId(link.hash) === current) {
        link.setAttribute('aria-current', 'location');
      } else {
        link.removeAttribute('aria-current');
      }
    }
  };
  window.addEventListener('hashchange', updateCurrent);
  window.addEventListener('pageshow', updateCurrent);
  updateCurrent();
}

// A question typed on the home page goes to its form in this tab only. Its words never enter an address or a log.
for (const field of document.querySelectorAll("[data-question]")) {
  const go = field.closest(".request-prompt").querySelector("a");
  go.addEventListener("click", () => {
    if (field.value.trim()) sessionStorage.setItem("os-question", field.value.trim());
  });
  field.addEventListener("keydown", event => {
    if (event.key === "Enter") go.click();
  });
}
