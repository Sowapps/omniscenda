import { render as reader } from './reader.js';
import { render as admin, renderDispatch, proposalStatusLabel } from './admin.js';
import { renderResearch } from './research.js';

const el = selector => document.querySelector(selector);
const adminRoot = el('#admin');
let readerRoot = el('#reader');
const notice = el('#notice');
const refreshDelay = 5000;
let session, state, waiting, reading, acting, timer, uncertain;
let refreshRequired = false, refreshError = '';
let current = 'reader';
let rendered = {};

const updates = document.createElement('div');
updates.className = 'workspace-updates';
updates.hidden = true;
const updateStatus = document.createElement('span');
updateStatus.setAttribute('role', 'status');
const discard = document.createElement('button');
discard.type = 'button';
discard.textContent = 'Abandonner les brouillons et appliquer les mises à jour';
updates.append(updateStatus, discard);
el('#statusbar').after(updates);

function setText(node, text) {
  if (node.textContent !== text) node.textContent = text;
}

function theme(value) {
  document.documentElement.dataset.theme = value;
  el('#theme').textContent = value === 'dark' ? 'Clair' : 'Sombre';
}
theme(localStorage.getItem('uk-private-theme') === 'light' ? 'light' : 'dark');
el('#theme').onclick = () => {
  theme(document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark');
  localStorage.setItem('uk-private-theme', document.documentElement.dataset.theme);
};

function adminCards() {
  return new Map([...adminRoot.querySelectorAll('.admin-card')].map(card => [
    card.querySelector('[data-admin-focus]').dataset.adminFocus, card,
  ]));
}

const readinessRoles = [
  ['dispatcher', 'Coordinateur'], ['author', 'Rédacteur'], ['reviewer', 'Évaluateur'], ['validator', 'Validateur'],
];

function showReadiness() {
  // Availability follows the latest list response, even while a draft holds back its business state.
  const { readiness } = waiting ?? state;
  let status = adminRoot.querySelector('.workspace-readiness');
  if (readiness?.server !== true || readinessRoles.some(([role]) => typeof readiness[role] !== 'boolean')) {
    status?.remove();
    return;
  }

  if (!status) {
    status = document.createElement('p');
    status.className = 'workspace-readiness';
    status.setAttribute('role', 'status');
    adminRoot.querySelector('h2').after(status);
  }
  if (refreshError) {
    setText(status, 'Impossible de vérifier la disponibilité. Cliquez sur « Actualiser » pour réessayer.');
    return;
  }

  const roles = readinessRoles.map(([role, label]) => label + (readiness[role] ? ' disponible' : ' indisponible'));
  const summary = ['Serveur en ligne', ...roles].join(' · ') + '.';
  const guidance = readinessRoles.some(([role]) => !readiness[role])
    ? ' Demandez à l’opérateur de rétablir les rôles indisponibles, puis cliquez sur « Actualiser ».' : '';
  setText(status, summary + guidance);
}

function showPublished(media = false) {
  const items = media ? state.media : state.catalog;
  if (!items?.length || state.actor.role !== 'founder') return;
  const form = document.createElement('form');
  form.className = 'admin-card';
  const title = document.createElement('h3');
  title.dataset.adminFocus = media ? 'media' : 'catalog';
  title.tabIndex = -1;
  title.textContent = media ? 'Médias du lecteur' : 'Publication dans le lecteur';
  const select = document.createElement('select');
  select.setAttribute('aria-label', media ? 'Révision du média' : 'Article');
  select.name = media ? 'media' : 'article';
  for (const article of items) {
    if (media) {
      select.add(new Option((article.held ? 'Suspendu' : 'Publié') + ' · ' + article.id +
        ' · Révision ' + article.assetRevision, article.id));
      continue;
    }
    const status = !article.published ? 'Retiré' :
      article.references.some(ref => ref.held) ? 'Référence suspendue' : 'Publié';
    select.add(new Option(status + ' · ' + article.title + ' · ' + article.type, article.id));
  }
  const reason = document.createElement('input');
  reason.name = 'reason';
  reason.placeholder = 'Motif de cette décision';
  reason.setAttribute('aria-label', reason.placeholder);
  reason.required = true;
  const submit = document.createElement('button');
  const selected = () => items.find(item => item.id === select.value);
  const scope = document.createElement('select');
  scope.name = 'scope';
  scope.setAttribute('aria-label', 'Périmètre de la décision');
  const reference = () => selected().references?.find(ref => ref.id === scope.value);
  const preview = document.createElement('button');
  preview.type = 'button';
  preview.textContent = 'Prévisualiser la suspension de la source';
  const impact = document.createElement('p');
  impact.setAttribute('role', 'status');
  let pending;
  preview.onclick = async () => {
    const ref = reference();
    if (!ref || ref.held) return;
    const controller = new AbortController();
    const access = session;
    const original = state.version;
    pending = controller;
    preview.disabled = true;
    impact.textContent = 'Vérification des références actuelles…';
    try {
      const result = await request('researchpreview', {url: ref.url}, access, controller);
      if (pending !== controller || session !== access || !form.isConnected) return;
      if (result.version !== original || waiting || state.version !== original) {
        impact.textContent = 'Consultez la dernière version avant de continuer.';
        return;
      }
      const info = result.impact;
      const titles = info.affected.map(id => {
        const row = items.find(item => item.id === id);
        return row ? row.title + ' (' + row.type + ')' : id;
      });
      impact.textContent = [
        'Articles directement concernés · ' + (titles.join(', ') || 'Aucun'),
        'Articles masqués · ' + info.hidden.length,
        'Faits retirés · ' + info.removedFacts,
        'Faits conservés · ' + info.retainedFacts,
      ].join(' — ');
    } catch (error) {
      if (pending === controller && session === access) impact.textContent = errorMessage(error);
    } finally {
      if (pending === controller) preview.disabled = false;
    }
  };
  scope.onchange = () => {
    const ref = reference();
    pending?.abort();
    pending = undefined;
    preview.disabled = false;
    preview.hidden = !ref || ref.held;
    impact.textContent = '';
    submit.textContent = ref ? (ref.held ? 'Lever la suspension de cette URL' : 'Suspendre cette URL dans tous les articles')
      : selected().published ? 'Retirer du lecteur' : 'Rétablir dans le lecteur';
  };
  select.onchange = () => {
    if (media) {
      submit.textContent = selected().held ? 'Lever la suspension du média' : 'Suspendre le média partout';
      return;
    }
    scope.replaceChildren(new Option('Cet article uniquement', ''));
    for (const ref of selected().references) {
      if (ref.url) scope.add(new Option((ref.held ? 'Suspendue · ' : '') + ref.title + ' · ' + ref.url, ref.id));
    }
    scope.onchange();
  };
  select.onchange();
  form.onsubmit = async event => {
    event.preventDefault();
    const item = selected();
    const hadFocus = form.contains(document.activeElement);
    if (hadFocus) title.focus({ preventScroll: true });
    submit.disabled = true;
    try {
      const ref = reference();
      const choice = media ? { assetRevision: item.assetRevision, published: item.held }
        : ref ? { sourceId: ref.id, published: ref.held } : { published: !item.published };
      await act('reconsider', { id: item.id, ...choice, reason: reason.value.trim() });
      form.reset();
      select.onchange();
      applyWaiting();
      if (hadFocus && document.activeElement === document.body) {
        adminRoot.querySelector('[data-admin-focus="' + title.dataset.adminFocus + '"]')?.focus({ preventScroll: true });
      }
    } catch (error) {
      setText(notice, errorMessage(error));
    } finally {
      submit.disabled = false;
    }
  };
  form.append(title, select);
  if (!media) form.append(scope, preview, impact);
  form.append(reason, submit);
  adminRoot.append(form);
}

function showAdmin() {
  if (rendered.admin !== state.version) {
    const cards = adminCards();
    const open = new Set([...cards].filter(([, card]) => card.querySelector('details[open]')).map(([id]) => id));
    const active = document.activeElement;
    const cardId = active.closest('.admin-card')?.querySelector('[data-admin-focus]').dataset.adminFocus;
    const focusInAdmin = adminRoot.contains(active);

    admin(adminRoot, state, act);
    showPublished();
    showPublished(true);

    const refreshed = adminCards();
    for (const id of open) {
      const details = refreshed.get(id)?.querySelector('details');
      if (details) details.open = true;
    }
    if (focusInAdmin) {
      const scope = cardId ? refreshed.get(cardId) : adminRoot;
      const controls = scope?.querySelectorAll('input, select, textarea, button, summary, [data-admin-focus]') ?? [];
      const focus = [...controls].find(node => node.tagName === active.tagName && node.name === active.name);
      (focus || scope?.querySelector('[data-admin-focus]') || adminRoot.querySelector('h2'))
        .focus({ preventScroll: true });
    }
    rendered.admin = state.version;
  } else {
    renderDispatch(adminRoot, state.dispatch);
  }
  showReadiness();
}

function showReader() {
  // Editing locks decision forms to their version, never the reader's rights.
  const projection = waiting ?? state;
  const records = JSON.stringify(projection.records);
  if (rendered.reader === records) return;

  const active = document.activeElement;
  const inLayout = active.closest('.reader-layout');
  const inContext = active.closest('.reader-context');
  const currentLink = readerRoot.querySelector('.reader-context [aria-current="location"]')?.getAttribute('href');
  reader(readerRoot, projection, act);

  if (currentLink || inContext) {
    const links = [...readerRoot.querySelectorAll('.reader-context a')];
    links.find(link => link.getAttribute('href') === currentLink)?.setAttribute('aria-current', 'location');
    if (inContext) {
      const controls = [...readerRoot.querySelectorAll('.reader-context button')];
      const focus = active.tagName === 'A'
        ? links.find(link => link.getAttribute('href') === active.getAttribute('href'))
        : controls.find(control => control.textContent === active.textContent);
      (focus || el('#reader-title') || el('#reader-query'))?.focus({ preventScroll: true });
    }
  } else if (inLayout && !readerRoot.contains(active) && document.activeElement === document.body) {
    (el('#reader-title') || el('#reader-query'))?.focus({ preventScroll: true });
  }
  rendered.reader = records;
}

function showHistory() {
  if (rendered.history === state.version) return;
  const list = el('#history ol');
  list.replaceChildren();
  for (const item of state.history.slice().reverse()) {
    const row = document.createElement('li');
    const heading = document.createElement('strong');
    const details = document.createElement('p');
    const target = state.queue.find(p => p.id === item.id)?.record.title
      || state.missions.find(m => m.id === item.id)?.topic || item.url
      || state.catalog?.find(a => a.id === item.id)?.title || item.id;
    heading.textContent = [item.actor, item.op, target].join(' · ');
    details.textContent = ['v' + item.version, item.at, item.assessment?.verdict, item.reason].filter(Boolean).join(' · ');
    row.append(heading, details);
    list.append(row);
  }
  if (!list.children.length) list.textContent = 'Aucune décision pour le moment.';
  rendered.history = state.version;
}

function show(tab) {
  current = tab;
  for (const button of document.querySelectorAll('[data-tab]')) {
    const active = button.dataset.tab === tab;
    button.setAttribute('aria-pressed', String(active));
    el('#' + button.dataset.tab).hidden = !active;
  }
  renderCurrent();
}

function renderCurrent() {
  if (state.actor.mission) {
    const header = document.createElement('h2');
    header.textContent = state.missions[0].topic;
    const info = document.createElement('p');
    info.textContent = [state.actor.id, state.actor.mission,
      'Accès jusqu’au ' + new Date(state.actor.expires * 1000).toLocaleString('fr-FR')].join(' · ');
    const items = state.queue.map(proposal => {
      const line = document.createElement('li');
      line.textContent = [proposal.id, proposal.record?.title, proposalStatusLabel(proposal.status)]
        .filter(Boolean).join(' · ');
      return line;
    });
    const list = document.createElement('ul');
    list.append(...items);
    adminRoot.replaceChildren(header, info, list);
    return;
  }
  if (current === 'research' && state.research) {
    renderResearch(el('#research'), state.research, act);
  }
  if (current === 'reader') showReader();
  if (current === 'admin') showAdmin();
  if (current === 'history') showHistory();
  if (current === 'publication' && rendered.publication !== state.version) void showPublication();
}

async function showPublication() {
  const root = el('#publication');
  const snapshot = state;
  const access = session;
  const version = snapshot.version;
  rendered.publication = version;
  root.replaceChildren();
  try {
    const {renderAdmission} = await import('./admission.js');
    if (session !== access || state.version !== version) return;
    renderAdmission(root, snapshot, async (op, input) => {
      if (session !== access || state.version !== version || waiting || acting) {
        throw new Error('Consultez la dernière version avant de continuer.');
      }
      const controller = new AbortController();
      acting = controller;
      try {
        return await request(op, input, access, controller);
      } catch (error) {
        throw new Error(errorMessage(error), {cause: error});
      } finally {
        if (acting === controller) acting = undefined;
      }
    }, () => session === access && refresh());
  } catch {
    if (session === access && state.version === version) {
      root.textContent = 'Outils de publication indisponibles. Rechargez la page pour réessayer.';
      delete rendered.publication;
    }
  }
}

function showStatus() {
  const message = [
    waiting ? 'Mises à jour en attente. Vos brouillons sont toujours sur la version ' + state.version + '.' : '',
    refreshError,
  ].filter(Boolean).join(' ');
  updates.hidden = !state;
  discard.hidden = !waiting;
  setText(updateStatus, message);
}

function hasDrafts() {
  return [...adminRoot.querySelectorAll('input, select, textarea')].some(control => {
    if (control.type === 'checkbox' || control.type === 'radio') {
      return control.checked !== control.defaultChecked;
    }
    return control.value !== (control.tagName === 'SELECT' ? control.options[0]?.value : control.defaultValue);
  });
}

function apply(next) {
  for (const button of document.querySelectorAll('[data-tab]')) {
    button.hidden = Boolean(next.actor.mission && button.dataset.tab !== 'admin');
  }
  if (next.actor.mission) current = 'admin';
  el('[data-tab="research"]').hidden = !next.research;
  const first = !state;
  if (first && !next.records.length && next.actor.role === 'founder') current = 'admin';
  state = next;
  waiting = undefined;
  refreshRequired = false;
  if (uncertain?.version !== next.version) uncertain = undefined;
  signedIn(true);
  setText(el('#identity'), [({founder:'Fondateur', author:'Rédaction', reviewer:'Évaluation', validator:'Validation'})[state.actor.role] ?? state.actor.role, 'v' + state.version].join(' · '));
  if (first) show(current);
  else renderCurrent();
  showStatus();
}

function applyWaiting() {
  if (waiting && !acting && !hasDrafts()) apply(waiting);
}

for (const event of ['input', 'change', 'reset']) adminRoot.addEventListener(event, () => queueMicrotask(applyWaiting));
discard.onclick = () => {
  if (!waiting || acting) return;
  // Applying a newer version is an explicit choice when the current decision still has a draft.
  for (const form of adminRoot.querySelectorAll('form')) form.reset();
  setText(notice, '');
  apply(waiting);
  el('#refresh').focus({ preventScroll: true });
  void refresh();
};

function signedIn(yes) {
  el('#login').hidden = yes;
  for (const selector of ['nav', '#statusbar', '#logout']) el(selector).hidden = !yes;
}

function logout(message = '', focus = true) {
  session = state = waiting = uncertain = undefined;
  reading?.abort();
  acting?.abort();
  reading = acting = undefined;
  clearInterval(timer);
  timer = undefined;
  current = 'reader';
  rendered = {};
  refreshRequired = false;
  refreshError = '';
  signedIn(false);
  el('#research').replaceWith(el('#research').cloneNode(false));
  el('#research').hidden = true;
  el('[data-tab="research"]').hidden = true;
  for (const id of ['#admin', '#history ol', '#identity', '#publication']) el(id).replaceChildren();
  el('#publication').hidden = true;
  // The reader caches its projection by root element. Retire that root when access ends.
  readerRoot.replaceChildren();
  const cleanReader = readerRoot.cloneNode(false);
  readerRoot.replaceWith(cleanReader);
  readerRoot = cleanReader;
  el('#history').hidden = adminRoot.hidden = readerRoot.hidden = true;
  el('#key').value = '';
  setText(notice, message);
  showStatus();
  if (focus) el('#key').focus();
}
el('#logout').onclick = () => logout();
window.addEventListener('pagehide', () => { if (session) logout('', false); });

// The private API currently sends fixed English errors rather than machine-readable codes.
const serviceErrors = new Map([
  ['Invalid JSON request.', 'Requête JSON invalide.'],
  ['Route unavailable.', 'Fonction indisponible sur le service local.'],
  ['Send a JSON object up to 256 KiB.', 'Envoyez un objet JSON d’au plus 256 Kio.'],
  ['Service unavailable. Check the local installation.', 'Service indisponible. Vérifiez l’installation locale.'],
  ['Action outside grant.', 'Votre accès n’autorise pas cette action.'],
  ['Unexpected field.', 'La requête contient un champ inattendu.'],
  ['Invalid or missing verdict.', 'Choisissez une conclusion valide.'],
  ['Invalid request identifier.', 'Identifiant de requête invalide.'],
  ['Invalid proposal identifier.', 'Identifiant de proposition invalide.'],
  ['Invalid version.', 'Version invalide.'],
  ['Request identifier already used.', 'Cet identifiant de requête a déjà été utilisé.'],
  ['Stale version. Reload and review the current state.',
    'Cette version a changé. Actualisez l’espace et vérifiez son état avant de réessayer.'],
  ['Version limit reached.', 'La limite de versions est atteinte.'],
  ['Record unavailable.', 'Fiche indisponible.'],
  ['Proposal unavailable.', 'Proposition indisponible.'],
  ['Unknown proposal.', 'Proposition inconnue.'],
  ['Unknown mission.', 'Mission inconnue.'],
  ['Invalid evidence scope.', 'Périmètre des éléments de preuve invalide.'],
  ['Mission transition unavailable.', 'Ce changement de statut est indisponible pour la mission.'],
  ['Mission is not open.', 'La mission est fermée ou en pause.'],
  ['Independent review required.', 'Un examen indépendant est requis.'],
  ['Proposal evidence has changed.', 'Les éléments de preuve de la proposition ont changé.'],
  ['Decision superseded or closed.', 'La décision a été remplacée ou clôturée.'],
  ['Source edition excluded.', 'Cette édition de la source est exclue.'],
  ['Revision superseded.', 'La révision a été remplacée.'],
  ['Independent assessment requires an admitted source and an open proposal without a verdict.',
    'Une évaluation indépendante exige une source autorisée et une proposition ouverte sans conclusion.'],
  ['Source decision already recorded.', 'Une décision sur la source a déjà été consignée.'],
  ['Human decision protected.', 'Cette décision humaine est protégée.'],
  ['Related human decision protected.', 'Une décision humaine liée est protégée.'],
  ['Human source decision protected.', 'La décision humaine sur la source est protégée.'],
  ['Only the current decision may be withdrawn.', 'Seule la décision en vigueur peut être retirée.'],
  ['Only open proposals may be returned.', 'Seules les propositions ouvertes peuvent être renvoyées.'],
  ['Approval already applied.', 'L’approbation a déjà été appliquée.'],
  ['Approval requires independent assessment.', 'L’approbation exige une évaluation indépendante.'],
  ['Delegated approval requires a supported assessment of this proposal revision.',
    'L’approbation déléguée exige une évaluation qui confirme cette révision de la proposition.'],
  ['Related record unavailable.', 'Fiche liée indisponible.'],
  ['Source already excluded.', 'La source a déjà été exclue.'],
  ['Invalid language.', 'Langue invalide.'],
  ['Explicit rights review is required.', 'Confirmez explicitement la vérification des droits.'],
  ['A current preview from your own account is required.', 'Préparez un aperçu à jour avec votre propre accès.'],
  ['Existing subject or human decision requires founder review.',
    'Un sujet existant ou une décision humaine nécessite l’examen du fondateur.'],
  ['The preview changed. Reload and review again.', 'L’aperçu a changé. Actualisez l’espace et vérifiez-le de nouveau.'],
  ['A current approved proposal is required.', 'Une proposition approuvée et à jour est requise.'],
  ['Only a local collection can supply an original citation.',
    'Seule une collection locale peut fournir une référence d’origine.'],
  ['Expected a public HTTP(S) citation without credentials.', 'Indiquez une URL publique HTTP(S) sans identifiants.'],
  ['Protected collections require a reviewed original citation.',
    'Les collections protégées exigent une référence d’origine vérifiée.'],
  ['Source is held in the workflow or catalogue.', 'La source est suspendue dans le processus d’examen ou le catalogue.'],
  ['Existing release or hold requires separate review.', 'Une publication ou suspension existante exige un examen distinct.'],
  ['Proposed public text contains the private quotation without permission.',
    'Le texte destiné au public contient un extrait privé dont la reproduction n’est pas autorisée.'],
  ['Research publication requires its current validated edition.',
    'La publication de l’enquête exige son édition validée actuelle.'],
  ['The release cannot be projected completely. Check citation, text and relation.',
    'Impossible de préparer la publication complète. Vérifiez la référence, le texte et le lien.'],
  ['Cross-edition exclusion requires founder review.', 'L’exclusion entre éditions exige l’examen du fondateur.'],
  ['Separate acquisition, assessment and content decisions are required.',
    'Des décisions distinctes sont requises pour l’acquisition, l’évaluation et le contenu.'],
  ['Unexpected rights field.', 'La demande d’autorisation contient un champ inattendu.'],
  ['Invalid original citation.', 'Référence d’origine invalide.'],
  ['Readable citation rights and both attributions are required.',
    'Les droits de lecture et de référence ainsi que les deux attributions sont requis.'],
  ['Choose one review target.', 'Choisissez un seul élément à réexaminer.'],
  ['Unknown media revision.', 'Révision du média inconnue.'],
  ['Unknown article.', 'Article inconnu.'],
  ['Invalid article publication state.', 'État de publication de l’article invalide.'],
  ['Unknown online reference.', 'Référence en ligne inconnue.'],
  ['Article cannot be published.', 'Impossible de publier cet article.'],
  ['Article rights unavailable.', 'Les droits de l’article sont indisponibles.'],
]);

const fieldLabels = new Map([
  ['id', 'Identifiant'], ['topic', 'Sujet'], ['reason', 'Motif'], ['previewToken', 'Jeton d’aperçu'],
  ['articleAttribution', 'Attribution de l’article'], ['sourceAttribution', 'Attribution de la source'],
  ['evidence', 'Justificatif de droits'], ['title', 'Titre d’origine'], ['url', 'URL d’origine'],
  ['locator', 'Emplacement dans la source d’origine'], ['published', 'État de publication'],
  ['read', 'Lecture'], ['reference', 'Référence à la source'], ['quote', 'Reproduction d’un extrait'],
  ['export', 'Exportation'],
]);

function serviceError(value, status) {
  const message = serviceErrors.get(value);
  if (message) return message;
  if (typeof value === 'string') {
    const field = /^(Invalid field|Required field|Explicit permission required for) ([a-zA-Z]+)\.$/.exec(value);
    const label = fieldLabels.get(field?.[2]);
    if (label) {
      if (field[1] === 'Explicit permission required for') return 'Autorisation explicite requise · ' + label + '.';
      return label + (field[1] === 'Required field' ? ' : champ obligatoire.' : ' : champ invalide.');
    }
  }
  return 'La requête a échoué (HTTP ' + status + ').';
}

async function request(op, body, access, controller) {
  const response = await fetch('/api/' + op, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + access.key },
    cache: 'no-store',
    redirect: 'error',
    body: JSON.stringify(body),
    signal: AbortSignal.any([controller.signal, AbortSignal.timeout(6000)]),
  });
  if (response.status === 401 || response.status === 403) {
    if (session === access && !controller.signal.aborted) logout('Accès refusé. Reconnectez-vous.');
    throw new Error('Accès refusé.');
  }
  const result = await response.json().catch(() => undefined);
  if (!response.ok) throw new Error(serviceError(result?.error, response.status));
  if (!result || typeof result !== 'object') throw new Error('Réponse du service invalide.');
  return result;
}

function errorMessage(error) {
  if (error.name === 'TimeoutError') return 'Le service n’a pas répondu dans le délai imparti.';
  if (error instanceof TypeError) return 'Le service local est inaccessible.';
  return error.message;
}

async function refresh(exporting) {
  if (!session || reading || acting !== exporting) return;
  const access = session;
  const controller = new AbortController();
  reading = controller;
  try {
    const next = await request('list', {}, access, controller);
    if (reading !== controller) return;
    if (!Number.isSafeInteger(next.version) || !next.actor?.id || !next.actor?.role ||
        !['records', 'missions', 'queue', 'history'].every(field => Array.isArray(next[field]))) {
      throw new Error('Données de l’espace de travail invalides.');
    }
    if (state && (next.actor.id !== state.actor.id || next.actor.role !== state.actor.role)) {
      logout('Accès modifié. Reconnectez-vous.');
      return;
    }
    refreshError = '';
    const cards = adminCards();
    for (const proposal of next.queue) {
      if (!proposal.record?.quote) cards.get('proposal:' + proposal.id)?.querySelector('figure')?.remove();
    }
    if (state && next.version !== state.version && hasDrafts()) {
      waiting = next;
      if (rendered.reader !== undefined) showReader();
      if (current === 'admin') showReadiness();
      showStatus();
    } else {
      apply(next);
    }
    return true;
  } catch (error) {
    if (reading !== controller) return;
    const message = 'Échec de l’actualisation. ' + errorMessage(error);
    if (state) {
      refreshError = message;
      if (current === 'admin') showReadiness();
      showStatus();
    } else {
      logout(message);
    }
  } finally {
    if (reading === controller) reading = undefined;
  }
}

async function act(op, fields) {
  if (!state || acting) throw new Error('Attendez la fin de la requête en cours.');
  if (op !== 'export' && (waiting || refreshRequired)) {
    const message = 'Consultez la dernière version de l’espace avant de soumettre cette action.';
    setText(notice, message);
    throw new Error(message);
  }

  reading?.abort();
  reading = undefined;
  const controller = new AbortController();
  const access = session;
  acting = controller;
  setText(notice, '');
  try {
    if (op === 'export') {
      const record = await request(op, fields, access, controller);
      // Recheck the live projection after receiving a potentially delayed response.
      // No file should be created if the source was excluded while it was in flight.
      if (acting !== controller || !await refresh(controller) || session !== access) {
        throw new Error('Impossible de vérifier la fiche actuelle. Cliquez sur « Actualiser », puis réessayez.');
      }
      const current = (waiting ?? state).records.find(item => item.id === fields.id);
      if (!current) throw new Error('Fiche indisponible.');
      if (Object.keys(current).length !== Object.keys(record).length ||
          Object.keys(current).some(key => current[key] !== record[key])) {
        throw new Error('La fiche a changé. Cliquez sur « Actualiser », puis réessayez.');
      }
      return record;
    }
    const version = state.version;
    const intent = JSON.stringify([op, fields, version]);
    const requestId = uncertain?.intent === intent ? uncertain.requestId : crypto.randomUUID();
    let receipt;
    try {
      receipt = await request(op, { ...fields, version, requestId }, access, controller);
    } catch (error) {
      if (acting === controller && (error instanceof TypeError || error.name === 'TimeoutError')) {
        uncertain = { intent, requestId, version };
        refreshRequired = true;
        throw new Error('Le résultat de l’action est inconnu. Vérifiez l’espace après actualisation avant de réessayer. ' + errorMessage(error));
      }
      throw error;
    }
    if (acting !== controller) throw new Error('L’accès a changé.');
    uncertain = undefined;
    refreshRequired = true;
    setText(notice, 'Enregistré · ' + receipt.id + ' · v' + receipt.version);
    return receipt;
  } catch (error) {
    if (acting === controller) setText(notice, errorMessage(error));
    throw error;
  } finally {
    if (acting === controller) {
      acting = undefined;
      if (op !== 'export') void refresh();
    }
  }
}

for (const tab of document.querySelectorAll('[data-tab]')) {
  tab.onclick = () => { if (state) show(tab.dataset.tab); };
}
el('#refresh').onclick = () => { void refresh(); };
document.addEventListener('visibilitychange', () => { if (!document.hidden && state) void refresh(); });
el('#login').onsubmit = async event => {
  event.preventDefault();
  if (session) return;
  const access = { key: el('#key').value.trim() };
  session = access;
  el('#key').value = '';
  setText(notice, '');
  if (await refresh() && session === access) timer = setInterval(refresh, refreshDelay);
};
el('#connect').disabled = false;
