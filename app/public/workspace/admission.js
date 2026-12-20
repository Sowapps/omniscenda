function node(tag, value) {
  const item = document.createElement(tag);
  if (value !== undefined) item.textContent = value;
  return item;
}

function field(parent, label, control) {
  const wrapper = node('label');
  wrapper.append(node('span', label), control);
  parent.append(wrapper);
  return control;
}

function select(parent, label, choices) {
  const control = node('select');
  for (const [value, text] of choices) {
    const option = node('option', text);
    option.value = value;
    control.append(option);
  }
  control.required = true;
  return field(parent, label, control);
}

function line(parent, label, value) {
  const item = node('p');
  item.append(node('strong', label), document.createTextNode(' ' + value));
  parent.append(item);
}

function showPreview(root, result) {
  const article = result.article;
  root.append(node('h3', article.title), node('p', article.lead));
  line(root, 'Article', article.id + ' · révision ' + article.revision + ' · ' + article.lang);
  line(root, 'Attribution de l’article', article.attribution);
  for (const fact of article.facts) line(root, fact.label, fact.value);
  for (const citation of article.sources) {
    line(root, 'Source', [citation.title, citation.url, citation.locator, citation.attribution]
      .filter(Boolean).join(' · '));
  }
  for (const relation of article.relations) line(root, 'Sujet lié', relation.label);
  for (const [key, label] of [['allow', 'Acquisition'], ['assess', 'Évaluation'], ['approve', 'Approbation du contenu']]) {
    const decision = result.decisions[key];
    line(root, label, decision.role + ' · version ' + decision.version + ' · ' + decision.at);
  }
}

export function renderAdmission(root, snapshot, call, refresh) {
  root.replaceChildren();
  const actor = snapshot.actor;
  if (!actor || !['founder', 'author', 'reviewer', 'validator'].includes(actor.role)) return;

  const panel = node('section');
  panel.className = 'admin-card';
  panel.append(node('h2', 'Admission d’un article'));
  root.append(panel);
  const missions = new Set((snapshot.missions ?? []).filter(m => m.status === 'open').map(m => m.id));
  const queue = (snapshot.queue ?? []).filter(p => p.status === 'approved' && p.sourceStatus === 'allowed'
    && missions.has(p.mission) && (actor.role !== 'author' || p.author === actor.id));
  if (!queue.length) {
    panel.append(node('p', 'Aucune proposition approuvée dans une mission ouverte.'));
    return;
  }

  const form = node('form');
  const controls = node('fieldset');
  form.append(controls);
  const proposal = select(controls, 'Proposition approuvée', queue.map(p =>
    [p.id, p.record.title + ' · ' + p.mission + ' / ' + p.id]));
  const lang = select(controls, 'Langue de l’article', [['', 'Choisir une langue'], ['fr', 'Français'], ['en', 'Anglais']]);
  const articleAttribution = field(controls, 'Attribution de l’article', node('input'));
  const sourceAttribution = field(controls, 'Attribution de la source', node('input'));
  const evidence = field(controls, 'Référence privée du justificatif de droits', node('textarea'));
  const title = field(controls, 'Titre original pour une collection locale', node('input'));
  const url = field(controls, 'URL d’origine', node('input'));
  const locator = field(controls, 'Emplacement dans la source d’origine', node('input'));
  for (const control of [articleAttribution, sourceAttribution, evidence]) {
    control.required = true;
    control.maxLength = 5000;
  }
  const read = field(controls, 'Lecture autorisée pour les visiteurs', node('input'));
  const reference = field(controls, 'Référence à la source autorisée pour les visiteurs', node('input'));
  for (const control of [read, reference]) {
    control.type = 'checkbox';
    control.required = true;
  }
  const permission = [['', 'Choisir une autorisation'], ['true', 'Autorisé'], ['false', 'Refusé']];
  const quote = select(controls, 'Autorisation de reproduire un extrait', permission);
  const distribute = select(controls, 'Autorisation d’exporter l’article et la source', permission);
  controls.append(node('button', 'Prévisualiser'));
  const message = node('p');
  message.setAttribute('role', 'status');
  const preview = node('section');
  panel.append(form, message, preview);

  form.addEventListener('input', () => {
    preview.replaceChildren();
    message.textContent = '';
  });

  form.addEventListener('submit', async event => {
    event.preventDefault();
    if (controls.disabled) return;
    preview.replaceChildren();
    message.textContent = 'Préparation de l’aperçu…';
    controls.disabled = true;
    try {
      const result = await call('preview', {
        id: proposal.value, version: snapshot.version, lang: lang.value,
        rights: {
          articleAttribution: articleAttribution.value, sourceAttribution: sourceAttribution.value,
          evidence: evidence.value, read: read.checked, reference: reference.checked,
          ...(title.value || url.value || locator.value
            ? {original: {title: title.value, url: url.value, locator: locator.value}} : {}),
          quote: quote.value === 'true', export: distribute.value === 'true',
        },
      });
      if (!root.contains(panel)) return;
      showPreview(preview, result);
      message.textContent = 'Aperçu prêt.';
      if (['founder', 'validator'].includes(actor.role) && result.previewToken) {
        showConfirmation(preview, controls, message, result, call, refresh, actor.role === 'validator');
      } else if (actor.role === 'validator') {
        message.textContent = 'Aperçu prêt. Cette publication nécessite la confirmation du fondateur.';
      }
    } catch (error) {
      preview.replaceChildren();
      message.textContent = error.message || 'Impossible de préparer l’aperçu.';
    } finally {
      controls.disabled = false;
    }
  });
}

function showConfirmation(preview, previewControls, message, result, call, refresh, delegated) {
  const form = node('form');
  const controls = node('fieldset');
  const reason = field(controls, 'Motif de la publication', node('textarea'));
  reason.required = true;
  reason.maxLength = 5000;
  const rightsReviewed = delegated
    ? field(controls, 'J’ai vérifié les justificatifs de droits, les autorisations et les attributions de cet aperçu', node('input'))
    : null;
  if (rightsReviewed) {
    rightsReviewed.type = 'checkbox';
    rightsReviewed.required = true;
  }
  controls.append(node('button', 'Confirmer et publier cette révision'));
  form.append(controls);
  preview.append(form);
  let requestId;
  let previousReason;
  form.addEventListener('submit', async event => {
    event.preventDefault();
    if (controls.disabled || (rightsReviewed && !rightsReviewed.checked)) return;
    controls.disabled = true;
    previewControls.disabled = true;
    const value = reason.value.trim();
    try {
      if (requestId === undefined || previousReason !== value) {
        requestId = crypto.randomUUID();
        previousReason = value;
      }
      const receipt = await call('publish', {
        id: result.id, version: result.version, previewToken: result.previewToken, requestId, reason: value,
        ...(rightsReviewed ? {rightsReviewed: true} : {}),
      });
      form.remove();
      message.textContent = 'Publication de ' + receipt.id + ' · révision ' + receipt.revision + '.';
    } catch (error) {
      message.textContent = error.message || 'Impossible de confirmer la publication.';
      controls.disabled = false;
      previewControls.disabled = false;
      return;
    }
    try {
      await refresh();
    } catch {
      message.textContent += ' L’actualisation de l’espace a échoué. Rechargez la page pour consulter le reçu dans l’historique.';
    } finally {
      previewControls.disabled = false;
    }
  });
}
