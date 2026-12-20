const domains = new Map([
  ["tower", "Patrimoine monumental"],
  ["music", "Musique et ouvrages"],
]);

const statuses = new Map([
  ["queued", "En attente"],
  ["running", "En cours"],
  ["paused", "En pause"],
  ["blocked", "Point à traiter"],
  ["cancelled", "Arrêtée"],
  ["applied", "Mise à jour appliquée"],
  ["duplicate", "Doublon"],
  ["deferred", "Point à traiter"],
  ["rejected", "Refus"],
  ["compared", "Réexamen terminé"],
]);

const topicGuides = new Map([
  ["tower", {
    criteria: "Indiquez le titre du monument entre guillemets, puis la commune à l’extérieur des guillemets.",
    example: "À quelle date a été classé le « Château des Tilleuls » à Valmont ?",
    limit: "La base du Ministère de la Culture renseigne les dates de protection au titre des monuments historiques.",
    refine: "Vérifiez le titre officiel et la commune. Laissez la commune à l’extérieur des guillemets.",
  }],
  ["music", {
    criteria: "Indiquez le titre entre guillemets, puis le rôle recherché (auteur, compositeur ou interprète). Ajoutez l’année de l’édition à la fin, entre parenthèses.",
    example: "Qui est le compositeur de l’album « Les Jardins de verre » (2021) ?",
    limit: "Le catalogue de la BnF décrit les éditions et les rôles crédités dans les notices.",
    refine: "Vérifiez le titre exact, le rôle et l’année de l’édition. Placez l’année à la fin, entre parenthèses.",
  }],
]);

const steps = new Map([
  ["discover", "Recherche de sources"],
  ["submit", "Proposition"],
  ["draft", "Rédaction"],
  ["assess_link", "Évaluation de la fiche liée"],
  ["assess", "Évaluation"],
  ["source_decision", "Décision sur la source"],
  ["content_decision", "Décision sur le contenu"],
  ["bind_source", "Rattachement local de la source"],
  ["apply", "Application"],
  ["reassess", "Réexamen"],
]);

const modes = new Map([
  ["fixture", "Données de test"],
  ["live", "Exécution réelle"],
  ["off", "Désactivé"],
]);

const verdicts = new Map([
  ["approve", "Approuvé"], ["allow", "Autorisé"], ["reject", "Refusé"],
  ["changes", "Corrections demandées"], ["hold", "En attente de décision"],
  ["supported", "Étayé par les éléments examinés"],
  ["contradicted", "Contredit"],
  ["insufficient", "Éléments insuffisants"],
  ["ambiguous", "Sujet ou affirmation ambiguë"],
  ["allowed", "Autorisé"],
  ["approved", "Approuvé"],
  ["declined", "Refusé"],
  ["rejected", "Rejeté"],
  ["excluded", "Exclu"],
]);

const roles = new Map([
  ["worker", "Service local"], ["founder", "Fondateur"], ["operator", "Exploitation"],
  ["author", "Rédaction"],
  ["reviewer", "Évaluation"],
  ["assessor", "Évaluation"],
  ["validator", "Validation"],
]);

const contributorRoles = new Map([
  ["written_by", "Auteur ou autrice"], ["composed_by", "Compositeur ou compositrice"],
  ["instance_of", "Relève de la catégorie"], ["related_to", "Sujet associé"],
  ["author", "Auteur ou autrice"], ["composer", "Compositeur ou compositrice"],
  ["editor", "Édition"], ["instrumentalist", "Instrumentiste"],
  ["performer", "Interprète"], ["singer", "Chant"],
]);

const dependencyStatuses = new Map([
  ...statuses,
  ["pending", "En attente"], ["proposed", "Proposée"], ["submitted", "Soumise"],
  ["approved", "Approuvée"], ["published", "Publiée"], ["resolved", "Résolue"],
  ["accepted", "Acceptée"], ["declined", "Refusée"], ["refused", "Refusée"],
  ["held", "Suspendue"], ["withdrawn", "Retirée"], ["missing", "Manquante"],
]);

const sourceUses = new Map([
  ["discover", "Recherche"], ["read", "Lecture"], ["reference", "Citation de la référence"], ["model", "Traitement"],
  ["store", "Conservation"], ["quote", "Reproduction d’un extrait"], ["export", "Export"],
]);

const usageLabels = new Map([
  ["provider", "Fournisseur"], ["model", "Modèle"], ["used", "Utilisé"],
  ["remaining", "Restant"], ["limit", "Limite"], ["window", "Fenêtre"],
  ["scope", "Périmètre"], ["status", "État"], ["unknown", "Inconnu"],
  ["input_tokens", "Jetons en entrée"], ["output_tokens", "Jetons en sortie"],
  ["total_tokens", "Total de jetons"], ["requests", "Appels"], ["calls", "Appels"],
  ["observed_at", "Heure de mesure"], ["reset_at", "Renouvellement"],
]);

const actionLabels = new Map([
  ["assigned", "Étape attribuée"], ["researchreply", "Compte rendu"],
  ["researchfailure", "Échec de traitement"], ["researchstart", "Enquête ouverte"],
  ["restore", "Restauration"], ["expired", "Délai expiré"], ["deferred", "Décision reportée"],
  ["researchstop", "Arrêter l’enquête"],
  ["interrupted", "Traitement interrompu"],
  ["researchpause", "Mettre en pause"],
  ["researchresume", "Reprendre après la pause"],
  ["researchretry", "Reprendre l’enquête"],
  ["researchrevise", "Faire corriger la proposition"],
  ["reassess", "Réexaminer avec les réglages actuels"],
  ["researchhold", "Suspendre l’ajout"],
  ["researchrelease", "Lever la suspension"],
  ["researchplan", "Plan enregistré"],
  ["researchdispatch", "Créneau mis en file"],
]);

const actionNotes = new Map([
  ["researchpause", "L’étape en cours peut se terminer, y compris une validation. La pause bloque le prochain départ et ne prolonge pas le délai."],
  ["researchresume", "Le service reprendra à l’étape en attente avec les réglages de départ."],
  ["researchretry", "La reprise utilise les réglages figés de l’enquête."],
  ["researchrevise", "Une nouvelle rédaction sera soumise à une évaluation indépendante avant toute décision."],
  ["researchhold", "La suspension retire l’ajout des usages actifs."],
  ["researchrelease", "La levée de la suspension rend l’ajout de nouveau utilisable si le service l’autorise."],
]);

const impacts = new Map([
  ["queued", "L’enquête attend son exécution."],
  ["running", "Le service a attribué l’étape à un traitement."],
  ["paused", "Aucune nouvelle étape ne démarrera avant la reprise."],
  ["cancelled", "L’enquête est arrêtée."],
  ["duplicate", "L’information figure déjà dans les connaissances. Effet de cette enquête inchangé."],
  ["rejected", "La décision refuse la source ou la proposition. Aucun changement appliqué par cette enquête."],
  ["compared", "Le réexamen fournit un avis consultatif. La décision et ses effets restent inchangés."],
]);

const differences = new Map([
  ["new", "Nouvelle fiche"], ["add", "Nouvelle information"],
  ["duplicate", "Information déjà présente"], ["refinement", "Précision"],
  ["conflict", "Contradiction"], ["uncertain", "À vérifier"],
]);

const identities = new Map([
  ["new", "Nouveau sujet"], ["matched", "Fiche existante identifiée"],
  ["unmatched", "Fiche correspondante introuvable"], ["ambiguous", "Identification ambiguë"],
]);

const decisionLabels = new Map([
  ["researchpause", "Pause demandée"], ["researchresume", "Reprise après la pause"],
  ["researchstop", "Arrêt demandé"], ["researchretry", "Reprise demandée"],
  ["reassess", "Réexamen demandé"], ["researchhold", "Ajout suspendu"],
  ["researchrelease", "Suspension levée"],
]);

const reasonLabels = new Map([
  ["conflicting-draft-relation", "Le lien proposé contredit celui de la source."],
  ["invalid-heritage-reference", "La référence patrimoniale est invalide."],
  ["unsupported-subject-type", "Ce type de sujet n’est pas pris en charge."],
  ["unverified-protection-event", "La mesure de protection reste à vérifier."],
  ["protection-claim-mismatch", "La mesure de protection diffère de celle de la source."],
  ["unresolved-monument-concept", "Le concept de monument reste à identifier."],
  ["existing-bnf-record", "Cette notice de la BnF est déjà utilisée ou réservée."],
  ["existing-subject-title", "Vérifiez l’œuvre et l’édition qui portent déjà ce titre."],
  ["invalid-bnf-reference", "La référence de la BnF est invalide."],
  ["unverified-bnf-title", "Le titre de la notice reste à vérifier."],
  ["unsupported-bnf-material", "Ce type de document de la BnF n’est pas pris en charge."],
  ["contributor-role-mismatch", "Le rôle proposé diffère du crédit de la notice."],
  ["unresolved-person-credit", "Le crédit ne permet pas d’identifier une seule personne."],
  ["unverified-credit-locator", "L’emplacement du crédit reste à vérifier."],
  ["unverified-contributor-authority", "Le numéro d’autorité de la personne reste à vérifier."],
  ["unresolved-contributor-identity", "Vérifiez l’identité de la personne avant de relier les fiches."],
  ["contributor-unavailable", "La fiche de la personne est indisponible."],
  ["invalid-new-subject-draft", "La proposition de fiche est invalide."],
  ["invalid-passage", "Le passage est invalide."],
  ["invalid-source-metadata", "Les métadonnées de la source sont invalides."],
  ["passage-binding-mismatch", "La proposition ne correspond pas au passage retenu."],
  ["subject-title-mismatch", "Le titre proposé diffère du titre de la source."],
  ["invalid-candidate-list", "La liste des fiches candidates est invalide."],
  ["duplicate-candidate-id", "Deux fiches candidates ont le même identifiant."],
  ["unsupported-publisher", "Cet éditeur n’est pas pris en charge."],
  ["Unverified BnF record title or material.", "Vérifiez le titre et le type de document de la notice."],
  ["The predicate does not match the BnF contributor role.", "Le rôle attribué à la personne diffère du crédit de la notice."],
  ["Ambiguous or unsupported BnF credit.", "Le crédit de la BnF est ambigu ou non pris en charge."],
  ["The BnF credit does not establish a personal authority.", "Le crédit ne permet pas de confirmer le numéro d’autorité de la personne."],
  ["The contributor identity is ambiguous.", "Plusieurs personnes peuvent correspondre au crédit."],
  ["The matching contributor is held or pending.", "La fiche correspondante est suspendue ou en attente."],
  ["The contributor needs an independently reviewed identity binding.", "Une revue indépendante doit confirmer l’identité de la personne."],
  ["The contributor identity changed. Review the current catalogue.", "L’identité de la personne a changé. Vérifiez le catalogue actuel."],
  ["A revision cannot change the subject.", "Une révision doit conserver le même sujet."],
  ["A hidden fact prevents a complete comparison.", "Un fait masqué empêche la comparaison complète."],
  ["Topic commissioned.", "Enquête demandée."],
  ["Review required.", "Un examen humain est requis."],
  ["Research window expired.", "Le délai de traitement est écoulé."],
  ["Window or authority unavailable.", "Le délai ou les autorisations de traitement sont insuffisants."],
  ["No eligible passage found.", "Aucun élément de source admissible trouvé."],
  ["Several records match. Refine the title or append an edition year (YYYY).", "Le catalogue renvoie plusieurs notices ou une liste de résultats incomplète."],
  ["The fact already exists. The decision authorized no change to its references.", "Le fait est déjà présent. La décision laisse ses références inchangées."],
  ["The assertion already appears in prose. No structured reference was changed.", "Le texte de la fiche contient déjà cette information. Les références structurées restent inchangées."],
  ["Passage selected for rights review.", "Un élément a été retenu pour vérification des droits."],
  ["Source use unavailable.", "L’usage de cette source est indisponible."],
  ["A hidden fact prevents a complete comparison.", "Un élément non visible empêche de comparer la proposition à la fiche."],
  ["Comparison changed. Review the current evidence.", "La comparaison a changé. Vérifiez les éléments actuels."],
  ["Possible duplicate. Resolve the title or edition before creating a subject.", "Un doublon est possible. Vérifiez le titre ou l’édition avant toute création."],
  ["The decision does not identify the intended subject.", "La décision ne désigne pas le bon sujet. Vérifiez le rapport de validation."],
  ["The decision does not bind the reviewed proposal.", "La décision ne correspond pas à la proposition examinée."],
  ["Research window expired. Review the case before starting a new topic.", "Délai expiré. Vérifiez le dossier avant de lancer une autre enquête."],
  ["Target revision or source permissions changed.", "La révision examinée ou les droits sur la source ont changé."],
  ["Worker restarted. Check usage and effects before retrying.", "Le service a redémarré pendant le traitement. Vérifiez la consommation et les effets avant de reprendre."],
  ["Lease expired. Check usage and effects before retrying.", "La réservation de l’étape a expiré. Vérifiez la consommation et les effets avant de reprendre."],
]);

const workerMessages = new Map([
  ["stopped", "Le service de traitement est arrêté. Les enquêtes restent en file et leur délai continue de courir."],
  ["starting", "Le service de traitement démarre et vérifie les enquêtes interrompues."],
  ["active", "Le service de traitement est actif."],
  ["draining", "Le service de traitement s’arrête. L’étape en cours peut encore se terminer."],
  ["stalled", "Le traitement semble bloqué. Demandez à l’opérateur de vérifier le processus, la consommation et les effets avant toute reprise."],
]);
const unknown = "Inconnu";
const views = new WeakMap();

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function present(value) {
  return value !== undefined && value !== null && value !== "";
}

function labelFor(labels, value) {
  return labels.get(value) ?? (present(value) ? String(value) : unknown);
}

function valueText(value, labels) {
  if (!present(value)) return unknown;
  if (typeof value === "boolean") return value ? "Oui" : "Non";
  if (Array.isArray(value)) return value.length
    ? value.map(item => valueText(item, labels)).join(" · ") : unknown;
  if (typeof value === "object") {
    const entries = Object.entries(value);
    return entries.length ? entries.map(([key, item]) =>
      `${labels?.get(key) ?? key} — ${valueText(item, labels)}`).join(" · ") : unknown;
  }
  return labels?.get(value) ?? String(value);
}

function facts(entries) {
  const list = element("dl", undefined, "research-facts");
  for (const [label, value] of entries) {
    const item = element("div");
    item.append(element("dt", label), element("dd", valueText(value)));
    list.append(item);
  }
  return list;
}

function field(label, control) {
  const wrapper = element("label", label);
  wrapper.append(control);
  return wrapper;
}

function setOptions(control, options, value) {
  control.replaceChildren();
  for (const [key, label] of options) {
    const option = element("option", label);
    option.value = key;
    control.append(option);
  }
  control.value = value;
  if (control.selectedIndex === -1) control.selectedIndex = 0;
}

function button(text) {
  const node = element("button", text);
  node.type = "submit";
  return node;
}

function readRequired(control, message) {
  const value = control.value.trim();
  if (!value) {
    control.setCustomValidity(message);
    control.reportValidity();
  }
  return value;
}

function focusPoint(node, key) {
  node.dataset.researchFocus = key;
  return node;
}

function disclosure(title, key, openDetails, defaultOpen = false) {
  const node = element("details");
  node.dataset.researchDetail = key;
  node.open = openDetails.get(key) ?? defaultOpen;
  node.append(focusPoint(element("summary", title), key));
  return node;
}

function runActions(run, config, withinWindow) {
  const actions = [];
  if (["queued", "running"].includes(run.status) && !run.pauseRequested) actions.push("researchpause");
  if (run.status === "paused" && withinWindow) actions.push("researchresume");
  if (["queued", "running", "blocked", "paused"].includes(run.status)) actions.push("researchstop");
  if (run.status === "blocked" && withinWindow) actions.push("researchretry");
  if (run.canRevise) actions.push("researchrevise");
  if (config?.revision && run.revision && !run.held && run.reports?.assess
      && ["applied", "duplicate", "deferred", "compared"].includes(run.status)) actions.push("reassess");
  if (run.status === "applied" && typeof run.held === "boolean") {
    actions.push(run.held ? "researchrelease" : "researchhold");
  }
  return actions;
}

async function submit(view, action, fields, clearDraft, feedback = view.feedback) {
  if (view.busy) return;
  view.busy = true;
  feedback.textContent = "Enregistrement en cours…";
  feedback.dataset.error = "false";
  for (const control of view.shell.querySelectorAll('button[type="submit"], [data-dispatch-plan]')) {
    control.setAttribute("aria-disabled", "true");
  }
  try {
    const receipt = await view.act(action, fields);
    if (!view.root.contains(view.shell)) return;
    clearDraft();
    feedback.textContent = action === "researchdispatch" && present(receipt?.id)
      ? `Enquête ${receipt.id} mise en file.`
      : ({
        researchstart: "Demande enregistrée.",
        researchplan: "Plan enregistré.",
        researchdispatch: "Créneau mis en file.",
      })[action] ?? "Action enregistrée.";
  } catch {
    if (!view.root.contains(view.shell)) return;
    feedback.textContent = ["researchplan", "researchdispatch"].includes(action)
      ? "Action non confirmée. Consultez le message du service et l’état du plan."
      : "Action non confirmée. Consultez le message du service et l’état de l’enquête.";
    feedback.dataset.error = "true";
  } finally {
    view.busy = false;
    for (const control of view.shell.querySelectorAll('button[type="submit"], [data-dispatch-plan]')) {
      control.removeAttribute("aria-disabled");
    }
  }
}

function startForm(view) {
  const form = element("form", undefined, "research-form research-start");
  const domain = element("select");
  domain.name = "domain";
  setOptions(domain, domains, "tower");
  const topic = element("input");
  topic.name = "topic";
  topic.required = true;
  topic.setAttribute("aria-describedby", "research-topic-criteria research-topic-example");
  topic.addEventListener("input", () => topic.setCustomValidity(""));
  const start = button("Lancer une enquête");
  const guidance = element("div", undefined, "research-guide");
  const criteria = element("p");
  criteria.id = "research-topic-criteria";
  const example = element("p", undefined, "research-example");
  example.id = "research-topic-example";
  const limit = element("p", undefined, "research-muted");
  const scope = element("p", undefined, "research-muted research-start-note");
  const updateGuide = () => {
    const guide = topicGuides.get(domain.value);
    criteria.textContent = guide.criteria;
    example.textContent = "Exemple — " + guide.example;
    limit.textContent = guide.limit;
  };
  domain.addEventListener("change", updateGuide);
  updateGuide();
  guidance.append(criteria, example, limit);
  form.append(field("Domaine", domain), field("Votre question", topic), guidance, start, scope);
  form.addEventListener("submit", event => {
    event.preventDefault();
    if (view.busy || !present(view.config?.revision)) return;
    const value = readRequired(topic, "Saisissez un sujet d’enquête.");
    if (!value) return;
    const rawTopic = topic.value;
    const selectedDomain = domain.value;
    void submit(view, "researchstart", {
      domain: selectedDomain, topic: value, configRevision: view.config.revision,
    }, () => {
      if (topic.value === rawTopic && domain.value === selectedDomain) topic.value = "";
    });
  });
  view.start = start;
  view.startScope = scope;
  return form;
}

function runForm(view, run, key, actions) {
  const form = element("form", undefined, "research-form research-action");
  const operation = focusPoint(element("select"), key + ":operation");
  operation.name = "operation";
  operation.required = true;
  const draft = view.drafts.get(key);
  setOptions(operation, [["", "Choisir une action"], ...actions.map(action => [
    action, actionLabels.get(action),
  ])], draft?.action ?? "");

  const reason = focusPoint(element("textarea"), key + ":reason");
  reason.name = "reason";
  reason.rows = 2;
  reason.required = true;
  reason.value = draft?.reason ?? "";
  const apply = focusPoint(button("Enregistrer l’action"), key + ":submit");
  if (view.busy) apply.setAttribute("aria-disabled", "true");
  const note = element("p", undefined, "research-muted research-action-note");
  const updateNote = () => {
    note.textContent = operation.value === "reassess"
      ? `Le réexamen porte sur la révision ${run.revision} de la fiche avec les réglages ${view.config.revision}. La décision en vigueur et ses effets restent inchangés.`
      : actionNotes.get(operation.value) ?? "";
    note.hidden = !note.textContent;
  };
  const saveDraft = () => {
    if (operation.value || reason.value) {
      view.drafts.set(key, {action: operation.value, reason: reason.value});
    } else {
      view.drafts.delete(key);
    }
  };
  operation.addEventListener("change", () => {
    saveDraft();
    updateNote();
  });
  reason.addEventListener("input", () => {
    reason.setCustomValidity("");
    saveDraft();
  });
  updateNote();

  form.addEventListener("submit", event => {
    event.preventDefault();
    if (view.busy) return;
    const action = operation.value;
    if (!actions.includes(action)) return;
    const value = readRequired(reason, "Indiquez le motif de cette action.");
    if (!value) return;

    saveDraft();
    const submittedDraft = view.drafts.get(key);
    const fields = {id: run.id, reason: value};
    if (action === "reassess") fields.configRevision = view.config.revision;
    void submit(view, action, fields, () => {
      if (view.drafts.get(key) !== submittedDraft) return;
      view.drafts.delete(key);
      const card = [...view.runs.children].find(node => node.dataset.researchRun === key);
      const current = card?.querySelector("form");
      current?.reset();
      current?.elements.operation.dispatchEvent(new Event("change"));
    });
  });
  form.append(field("Action", operation), field("Motif", reason), apply, note);
  return form;
}

function settings(config) {
  const body = element("div", undefined, "research-stack");
  if (!config) {
    body.append(element("p", "Les réglages en vigueur sont indisponibles.", "research-muted"),
      facts([["Consommation", unknown]]));
    return body;
  }
  if (config.pilot) {
    body.append(element("p", config.pilot.pending
      ? "Reprise suspendue. Vérifiez la consommation globale puis utilisez researchreconcile en console."
      : `Pilote · ${config.pilot.queries}/4 enquêtes et ${config.pilot.rechecks}/1 réévaluation.`,
      config.pilot.pending ? "research-plan-warning" : "research-muted"));
  }
  body.append(facts([
    ["Révision", config.revision],
    ["Mode", labelFor(modes, config.mode)],
    ["Nombre maximal de sujets", config.run?.max_topics],
    ["Durée maximale d’exécution (s)", config.run?.dispatch_seconds],
    ["Quota du compte à la dernière mesure", Object.entries(config.usage ?? {}).map(([minutes, window]) =>
      `${window.used} % utilisés sur ${Number(minutes) / 60} h · renouvellement le ${new Date(window.renews * 1000).toLocaleString("fr-FR")}`).join(" · ") || unknown],
  ]));
  const assignments = Object.entries(config.roles ?? {});
  if (assignments.length) {
    const grid = element("div", undefined, "research-roles");
    for (const [role, setting] of assignments) {
      const item = element("div");
      item.append(element("h4", labelFor(roles, role)), facts([
        ["Fournisseur", setting?.provider], ["Modèle", setting?.model], ["Effort", setting?.effort],
        ["Guide", setting?.guide], ["Version du guide", setting?.guide_revision],
      ]));
      grid.append(item);
    }
    body.append(grid);
  }
  return body;
}

function outcomeStatus(run) {
  if (["rejected", "refused", "declined"].includes(run.status)) return "rejected";
  if (run.status === "deferred" && !run.previous &&
      [run.reports?.source_decision?.verdict, run.reports?.content_decision?.verdict]
        .some(verdict => ["reject", "rejected", "declined", "excluded"].includes(verdict))) {
    return "rejected";
  }
  return run.status;
}

function impact(run, status) {
  if (status === "applied") {
    if (run.held === true) return "Effet retiré des usages actifs par la suspension.";
    if (run.activeReference === false) return "Référence inactive. Vérifiez l’état de la fiche et les droits sur la source.";
    if (run.activeReference === true) return "Référence active et accessible en lecture.";
    return "Mise à jour appliquée. La disponibilité de la référence reste à confirmer.";
  }
  if (status === "blocked" || status === "deferred") return "La demande attend une résolution.";
  return impacts.get(status) ?? "L’effet reste à confirmer.";
}

function nextStep(run, status, withinWindow) {
  if (["queued", "running", "paused", "blocked"].includes(status) && run.grantAvailable === false) {
    return "Une autorisation manque. Faites vérifier les accès avant toute reprise.";
  }
  if (status === "blocked" && withinWindow) {
    return "Vérifiez la consommation et les effets de l’étape avant de demander une reprise.";
  }
  if (status === "blocked" || (status === "paused" && !withinWindow)) {
    return "Le délai de reprise est écoulé ou inconnu. Vous pouvez arrêter l’enquête.";
  }
  if (status === "rejected") return run.reports?.source_decision || run.reports?.content_decision
    ? "Consultez la décision dans « Proposition, source et avis » avant de reformuler la demande."
    : "Vérifiez le motif du refus avant de reformuler la demande.";
  if (status === "deferred") {
    if (run.reason === "Window or authority unavailable." || String(run.reason).startsWith("Research window expired.")) {
      return "Faites vérifier le délai et les autorisations avant de soumettre une nouvelle demande.";
    }
    if (run.step === "discover") {
      if (Array.isArray(run.diagnostics) &&
          run.diagnostics.some(item => /^(network_error|http_error|http-\d{3}|transport-timeout)$/.test(item?.code))) {
        return "Faites vérifier la disponibilité du catalogue avant de soumettre à nouveau la demande.";
      }
      const guide = topicGuides.get(run.domain);
      return guide?.refine ?? "Précisez le titre avant de soumettre une nouvelle demande.";
    }
    if (run.step === "source_decision") return "Vérifiez les droits sur la source ou recherchez une source admissible.";
    return "Consultez les éléments examinés avant de reprendre le sujet dans une nouvelle demande.";
  }
  return null;
}

function linkedProposal(card, run, key, openDetails) {
  const submitted = run.submitted;
  const fields = [
    ["Fiche liée", submitted?.relatedTitle],
    ["Relation", submitted?.relation],
    ["Rôle", contributorRoles.get(submitted?.role) ?? submitted?.role],
  ].filter(([, value]) => present(value));
  const dependencies = Array.isArray(run.dependencies)
    ? run.dependencies.filter(item => present(item?.id) || present(item?.title)) : [];
  if (!fields.length && !dependencies.length) return;

  const details = disclosure("Proposition liée et dépendances", key + ":links", openDetails);
  if (fields.length) details.append(facts(fields));
  if (dependencies.length) {
    const list = element("ul", undefined, "research-dependencies");
    for (const {id, title, status} of dependencies) {
      const item = element("li");
      item.append(element("span", valueText(title || id)),
        element("span", labelFor(dependencyStatuses, status), "research-muted"));
      if (present(title) && present(id)) item.append(element("small", valueText(id)));
      list.append(item);
    }
    details.append(element("h5", "Propositions dont dépend cette enquête"), list);
  }
  card.append(details);
}

function report(card, run, key, openDetails) {
  const data = run.reports;
  if (!present(run.submitted?.description) && !run.draft && !run.reference && !Object.keys(data ?? {}).length) return;
  const details = disclosure("Proposition, source et avis", key + ":report", openDetails);
  if (present(run.submitted?.description)) {
    details.append(facts([["Description soumise", run.submitted.description]]));
  }
  if (run.draft) {
    const draft = run.draft;
    details.append(element("h4", "Proposition"), facts([
      ["Sujet", draft.subject_title], ["Identifiant du sujet", draft.subject],
      ["Type", draft.subject_type], ["Propriété", draft.predicate],
      ["Affirmation", draft.claim], ["Incertitude", draft.uncertainty === "none"
        ? "Aucune signalée" : reasonLabels.get(draft.uncertainty) ?? draft.uncertainty],
    ]));
  }
  if (run.reference) {
    const ref = run.reference;
    details.append(element("h4", "Source examinée"), facts([
      ["Titre", ref.title], ["Adresse", ref.url], ["Passage", ref.locator], ["Édition", ref.edition],
      ["Usages retenus", ref.uses?.length ? valueText(ref.uses, sourceUses) : "Aucun"], ["Fin de validité", ref.expires],
    ]));
  }
  for (const [name, title] of [
    ["assess_link", "Évaluation de la fiche liée"],
  ["assess", "Évaluation"], ["source_decision", "Décision sur la source"],
    ["content_decision", "Décision sur le contenu"],
  ]) {
    const result = data?.[name];
    if (result) details.append(element("h4", title), facts([
      ["Avis", labelFor(verdicts, result.verdict)], ["Motif", result.rationale],
    ]));
  }
  card.append(details);
}

function comparison(card, run, key, openDetails) {
  const data = run.comparison;
  if (!data) return;
  const details = disclosure("Détail du réexamen", key + ":comparison", openDetails);
  details.append(facts([
    ["Avis précédent", labelFor(verdicts, data.oldVerdict)],
    ["Nouvel avis", labelFor(verdicts, data.newVerdict)],
    ["Réglages précédents", data.oldSettingsRevision],
    ["Réglages du réexamen", data.newSettingsRevision ?? run.configRevision],
    ["Écarts de réglages", data.changes && Object.keys(data.changes).length === 0
      ? "Aucun écart signalé" : data.changes],
  ]));
  const reasons = [["Motif précédent", data.oldRationale], ["Nouveau motif", data.newRationale]]
    .filter(([, value]) => present(value));
  if (reasons.length) details.append(facts(reasons));
  card.append(details);
}

function runCard(view, run, key, withinWindow, events) {
  const {openDetails} = view;
  const card = element("article", undefined, "research-card");
  card.dataset.researchRun = key;
  const header = element("header");
  const title = focusPoint(element("h4", run.topic || "Enquête sans sujet"), key);
  title.tabIndex = -1;
  const newSubject = run.identity?.status === "new" || run.difference?.status === "new";
  const status = outcomeStatus(run);
  const outcome = status === "applied"
    ? newSubject ? "Création de fiche" : "Enrichissement"
    : labelFor(statuses, status);
  const badge = element("span", outcome, "research-status");
  badge.dataset.status = run.held === true ? "held" : status;
  header.append(title, badge);
  const summary = element("div", undefined, "research-outcome");
  if (!["applied", "duplicate", "compared", "cancelled"].includes(status)) {
    const stage = [run.previous ? "Réexamen" : null, steps.get(run.step)].filter(Boolean);
    if (stage.length) summary.append(element("p", stage.join(" · "), "research-stage"));
  }
  summary.append(element("p", impact(run, status)));
  if (status === "applied" && present(run.revision)) {
    const revision = run.targetRevision && run.targetRevision !== run.revision
      ? `${run.targetRevision} → ${run.revision}` : run.revision;
    summary.append(element("p", `Révision de la fiche — ${revision}`));
  }
  if (run.comparison) {
    const {newVerdict, revision, newSettingsRevision} = run.comparison;
    const version = revision ?? run.targetRevision ?? run.revision;
    const configVersion = newSettingsRevision ?? run.configRevision;
    summary.append(element("p", `Nouvel avis — ${labelFor(verdicts, newVerdict)}`));
    const versions = [present(version) ? `Révision examinée ${version}` : null,
      present(configVersion) ? `Réglages ${configVersion}` : null].filter(Boolean);
    if (versions.length) summary.append(element("p", versions.join(" · "), "research-muted"));
  }

  const subject = run.draft?.subject;
  if (status === "applied" && run.activeReference === true && run.held !== true
      && typeof subject === "string" && subject.trim()) {
    const link = focusPoint(element("a", "Ouvrir la fiche"), key + ":reader");
    link.href = "/reader/?" + new URLSearchParams({lang: "fr", id: subject});
    summary.append(link);
  }
  const reason = run.reason !== `Processing ${run.step}` && present(run.reason) ? run.reason : null;
  const reasonLabel = reasonLabels.get(reason);
  if (reasonLabel && ["blocked", "deferred", "rejected"].includes(status)) {
    summary.append(element("p", reasonLabel));
  } else if (!reason && ["blocked", "deferred"].includes(status)) {
    summary.append(element("p", "Le service n’a pas renseigné le motif.", "research-reason"));
  }
  if (run.pauseRequested) summary.append(element("p", run.status === "blocked"
    ? "Après vérification de la consommation et des effets, la reprise laissera l’enquête en pause. Il faudra lever la pause séparément."
    : "Pause demandée après l’étape en cours."));
  const next = nextStep(run, status, withinWindow);
  if (next) summary.append(element("p", next, "research-next"));
  if (run.protected) summary.append(element("p", "Cette fiche est protégée. Une modification nécessite une décision humaine."));
  card.append(header, summary);

  linkedProposal(card, run, key, openDetails);
  comparison(card, run, key, openDetails);
  const actions = runActions(run, view.config, withinWindow);
  if (present(run.id) && actions.length) {
    const controls = disclosure("Agir sur l’enquête", key + ":actions", openDetails);
    controls.append(runForm(view, run, key, actions));
    card.append(controls);
  }
  report(card, run, key, openDetails);

  const context = [
    ["Identifiant", run.id], ["Domaine", labelFor(domains, run.domain)],
    ["Mode", labelFor(modes, run.mode)], ["Révision des réglages", run.configRevision],
  ];
  if (present(run.mission)) context.push(["Mission", run.mission]);
  if (present(run.proposal)) context.push(["Identifiant de la proposition", run.proposal]);
  if (present(run.previous)) context.push(["Enquête précédente", run.previous]);
  if (reason) context.push(["Motif enregistré", reasonLabel ?? reason]);
  if (events.at(-1)?.time) context.push(["Dernière étape enregistrée le", historyTime(events.at(-1).time)]);
  if (run.targetRevision) context.push(["Révision examinée", run.targetRevision]);
  if (run.difference?.status) context.push(["Comparaison", labelFor(differences, run.difference.status)]);
  if (run.identity?.status) context.push(["Identification", labelFor(identities, run.identity.status)]);
  if (["queued", "running", "paused", "blocked"].includes(run.status)) {
    if (run.queueOrder) context.push(["Position dans la file", run.queueOrder]);
    if (run.deadline) context.push(["Échéance", historyTime(run.deadline)]);
  }
  if (present(run.revision)) context.push(["Révision du résultat", run.revision]);
  const page = Array.isArray(run.diagnostics) && run.diagnostics.find(d => d?.code === "catalogue-page");
  if (Number.isSafeInteger(page?.total) && Number.isSafeInteger(page?.returned)) {
    context.push(["Notices reçues", page.returned + " sur " + page.total]);
  }
  // The other diagnostics only expose codes. Free text may carry private data.
  const codes = Array.isArray(run.diagnostics) ? [...new Set(run.diagnostics.map(item => item?.code)
    .filter(code => typeof code === "string" && /^[a-z0-9][a-z0-9_.-]{0,79}$/i.test(code)))] : [];
  const issues = codes.filter(code => code !== "catalogue-page");
  if (issues.length) context.push(["Codes de diagnostic", issues]);
  const details = disclosure("Références du traitement", key + ":context", openDetails);
  details.append(facts(context));
  card.append(details);
  if (run.decisions?.length) {
    const decisions = disclosure("Interventions humaines", key + "-decisions", openDetails);
    for (const item of run.decisions) {
      decisions.append(element("p", [historyTime(item.at), decisionLabels.get(item.op) ?? actionLabels.get(item.op) ?? item.op,
        item.reason].filter(present).join(" · ")));
    }
    card.append(decisions);
  }
  if (events.length) {
    const trace = disclosure("Étapes enregistrées", key + ":steps", openDetails);
    const list = element("ol", undefined, "research-trace");
    for (const event of events) {
      list.append(element("li", [historyTime(event.time), event.stage, event.title].join(" · ")));
    }
    trace.append(list);
    card.append(trace);
  }
  return card;
}

function renderRuns(view, runs, events) {
  const byRun = new Map();
  for (const {runId, stage, type, time, title} of events) {
    if (!runId || !stage || !actionLabels.has(type)) continue;
    if (!byRun.has(runId)) byRun.set(runId, []);
    byRun.get(runId).push({stage, title: decisionLabels.get(type) ?? title, time});
  }
  const now = Date.now();
  const windows = runs.map(run => ["blocked", "paused"].includes(run.status) && run.deadline * 1000 > now);
  const traces = runs.map(run => byRun.get(run.id) ?? []);
  const signature = JSON.stringify([runs, windows, traces, view.config?.revision]);
  if (signature === view.runSignature) return;
  view.runSignature = signature;

  const focused = document.activeElement;
  const hasFocus = view.runs.contains(focused);
  const focusKey = focused?.dataset.researchFocus;
  const runKey = hasFocus ? focused.closest("[data-research-run]")?.dataset.researchRun : undefined;
  const selection = hasFocus && focused.tagName === "TEXTAREA"
    ? [focused.selectionStart, focused.selectionEnd, focused.selectionDirection] : undefined;
  for (const detail of view.runs.querySelectorAll("details")) {
    view.openDetails.set(detail.dataset.researchDetail, detail.open);
  }

  view.runs.replaceChildren(...runs.map((run, index) => runCard(view, run,
    present(run.id) ? "run:" + run.id : "missing:" + index, windows[index], traces[index])));
  if (!runs.length) view.runs.append(element("p", "Aucune enquête enregistrée.", "research-muted"));

  if (hasFocus) {
    const points = [...view.runs.querySelectorAll("[data-research-focus]")];
    const target = points.find(node => node.dataset.researchFocus === focusKey)
      ?? points.find(node => node.dataset.researchFocus === runKey) ?? view.runsTitle;
    target.focus({preventScroll: true});
    if (selection && target.tagName === "TEXTAREA") target.setSelectionRange(...selection);
  }
}

function historyEntry(event, runs) {
  const runId = event.runId ?? event.run_id ?? event.run?.id ?? event.run;
  const run = runs.get(runId);
  const status = event.status ?? event.outcome;
  const type = event.type ?? event.action ?? event.event ?? event.op ?? event.kind;
  const time = event.at ?? event.time ?? event.timestamp ?? event.createdAt ?? event.created_at;
  const source = event.source?.id ?? event.reference;
  const step = event.details?.step ?? event.step;
  const usage = Object.entries(event.details?.usage ?? {}).filter(([, value]) => present(value));
  const properties = [
    ["Enquête", event.topic ?? run?.topic], ["Identifiant de l’enquête", runId],
    ["Domaine", domains.get(event.domain ?? run?.domain)], ["Rôle", roles.get(event.role) ?? event.role],
    ["Acteur", event.actor?.id ?? event.actor?.name ?? event.actorId ?? event.actor],
    ["Fournisseur", event.provider], ["Modèle", event.model],
    ["Révision des réglages", event.revision],
    ["Révision de la fiche", event.details?.revision], ["Source", source], ["Sujet", event.subject],
    ["Étape", steps.get(step) ?? step], ["Motif", reasonLabels.get(event.details?.reason) ?? event.details?.reason],
    ["Avis", verdicts.get(event.details?.verdict)], ["Durée (s)", event.details?.elapsed],
    ["Consommation", usage.length ? valueText(Object.fromEntries(usage), usageLabels) : null],
    ["Impact", event.impact],
  ];
  return {
    title: actionLabels.get(type) ?? steps.get(type) ?? type ?? "Événement",
    runId, type, time, status,
    stage: steps.get(step),
    properties: properties.filter(([, value]) => present(value)),
  };
}

function historyTime(value) {
  if (!present(value)) return "Date inconnue";
  const date = new Date(typeof value === "number" ? value * 1000 : value);
  if (Number.isNaN(date.getTime())) return String(value);
  return new Intl.DateTimeFormat("fr-FR", {
    dateStyle: "short", timeStyle: "medium", timeZone: "Europe/Paris",
  }).format(date);
}

function searchable(value) {
  return valueText(value).normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase();
}

function renderHistory(view) {
  const query = searchable(view.query.value.trim());
  const terms = view.query.value.trim() ? query.split(/\s+/) : [];
  const selected = view.outcome.value;
  const matches = view.events.filter(entry => {
    if (selected && entry.status !== selected) return false;
    const haystack = searchable([
      entry.title, historyTime(entry.time), entry.time, labelFor(statuses, entry.status),
      ...entry.properties.map(([, value]) => value),
    ]);
    return terms.every(term => haystack.includes(term));
  });
  view.history.replaceChildren();
  for (const entry of matches) {
    const item = element("li");
    const title = element("h4", entry.title);
    const subline = [historyTime(entry.time)];
    if (present(entry.status)) subline.push(labelFor(statuses, entry.status));
    item.append(title, element("p", subline.join(" · "), "research-muted"));
    if (entry.properties.length) item.append(facts(entry.properties));
    view.history.append(item);
  }
  view.history.hidden = matches.length === 0;
  view.historyCount.textContent = matches.length
    ? `${matches.length} sur ${view.events.length}`
    : view.events.length ? "Aucun événement ne correspond à ces filtres." : "Aucun événement enregistré.";
}

function updateHistory(view, events, runs) {
  const signature = JSON.stringify([events, runs.map(run => [run.id, run.topic, run.domain])]);
  if (signature === view.historySignature) return;
  view.historySignature = signature;
  const byId = new Map(runs.map(run => [run.id, run]));
  view.events = events.map(event => historyEntry(event, byId));
  const options = new Map([["", "Tous les résultats"]]);
  for (const {status} of view.events) {
    if (present(status)) options.set(status, labelFor(statuses, status));
  }
  if (view.outcome.value && !options.has(view.outcome.value)) {
    options.set(view.outcome.value, labelFor(statuses, view.outcome.value));
  }
  setOptions(view.outcome, options, view.outcome.value);
  renderHistory(view);
}

function section(title) {
  const node = element("section", undefined, "research-stack");
  const heading = element("h3", title);
  node.append(heading);
  return [node, heading];
}

const planStatuses = new Map([
  ["active", "Actif"], ["paused", "En pause"], ["stopped", "Arrêté"],
]);

const planBlocks = new Map([
  ["pilot_reconcile", "Vérifiez la consommation globale du pilote en console."],
  ["reconcile", "Après restauration, vérifiez tous les départs du plan avant de le reprendre."],
  ["restored", "Ce créneau précède la reprise. Vérifiez la consommation et les décisions avant de prévoir un nouveau départ."],
  ["configuration", "Réglages modifiés, vérifiez le plan avant de le réactiver."],
  ["limit", "Plafond du plan atteint."], ["budget", "Enveloppe d’enquêtes épuisée."],
  ["capacity", "La file est pleine."], ["priority", "Un autre plan est prioritaire."],
  ["outstanding", "Une enquête sur ce sujet est déjà ouverte."], ["expired", "Échéance passée."],
]);

const planTransitions = new Map([
  ["active", "Reprendre"], ["paused", "Mettre en pause"], ["stopped", "Arrêter définitivement"],
]);

function planButton(label, handler) {
  const control = element("button", label);
  control.type = "button";
  control.addEventListener("click", handler);
  return control;
}

function planInput(name, type = "text", value = "") {
  const input = element("input");
  input.name = name;
  input.type = type;
  input.value = value;
  input.required = true;
  input.addEventListener("input", () => input.setCustomValidity(""));
  return input;
}

function planNumber(name, value, min, max) {
  const input = planInput(name, "number", value);
  input.min = min;
  if (max !== undefined) input.max = max;
  return input;
}

function planDate(name, seconds) {
  const input = planInput(name, "datetime-local");
  input.step = 1;
  if (Number.isSafeInteger(seconds)) input.value = new Date(seconds * 1000).toISOString().slice(0, -5);
  return input;
}

function utcSeconds(input) {
  return Date.parse(input.value + "Z") / 1000;
}

function planTime(seconds, timezone) {
  if (!Number.isSafeInteger(seconds)) return "—";
  const date = new Date(seconds * 1000);
  if (!Number.isFinite(date.getTime())) return String(seconds);
  const options = {
    year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit",
    second: "2-digit", timeZoneName: "shortOffset", timeZone: timezone,
  };
  try {
    return new Intl.DateTimeFormat("fr-FR", options).format(date);
  } catch {
    return date.toISOString();
  }
}

function planFields(plan) {
  const fields = element("div", undefined, "research-plan-fields");
  const id = planInput("id", "text", plan?.id ?? "");
  id.pattern = "[a-z][a-z0-9\\-]{0,47}";
  id.maxLength = 48;
  id.readOnly = Boolean(plan);
  id.setAttribute("aria-describedby", "research-plan-id-help");
  const idField = element("div");
  const idHelp = element("small", "48 caractères maximum. Commencez par une lettre minuscule. Utilisez des minuscules, des chiffres ou des tirets.", "research-muted");
  idHelp.id = "research-plan-id-help";
  idField.append(field("Identifiant du plan", id), idHelp);
  const domain = element("select");
  domain.name = "domain";
  setOptions(domain, domains, plan?.domain ?? "tower");
  const topic = planInput("topic", "text", plan?.topic ?? "");
  const topicField = field("Question d’enquête", topic);
  topicField.className = "research-plan-wide";
  const start = planDate("start", plan?.start ?? Math.ceil(Date.now() / 60000) * 60);
  const expires = planDate("expires", plan?.expires);
  const interval = planNumber("interval", plan?.interval ?? 0, 0);
  const priority = planNumber("priority", plan?.priority ?? 0, -100, 100);
  const limit = planNumber("limit", plan?.limit ?? 1, 1, 100);
  const timezone = planInput("timezone", "text", plan?.timezone ?? "Europe/Paris");
  const zoneList = element("datalist");
  zoneList.id = "research-plan-timezones";
  for (const zone of ["UTC", ...(Intl.supportedValuesOf?.("timeZone") ?? ["Europe/Paris"])]) {
    const option = element("option");
    option.value = zone;
    zoneList.append(option);
  }
  timezone.setAttribute("list", zoneList.id);
  const status = element("select");
  status.name = "status";
  setOptions(status, [["active", "Actif"], ["paused", "En pause"]], "active");
  fields.append(idField, field("Domaine", domain), topicField,
    field("Début (UTC)", start), field("Échéance (UTC)", expires),
    field("Intervalle en secondes (0 ou 60 et plus)", interval), field("Priorité (−100 à 100)", priority),
    field("Plafond total de départs (1 à 100)", limit), field("Fuseau IANA (ex. Europe/Paris)", timezone), zoneList);
  if (!plan) fields.append(field("État initial", status));

  const skips = element("fieldset", undefined, "research-plan-wide research-plan-skips");
  const rows = element("div", undefined, "research-stack");
  const add = planButton("Ajouter une exception", () => addSkip().focus());
  function addSkip(seconds) {
    const row = element("div", undefined, "research-plan-skip");
    const date = planDate("skip", seconds);
    const remove = planButton("Retirer", () => {
      const next = row.nextElementSibling?.querySelector("input") ?? add;
      row.remove();
      next.focus();
    });
    remove.setAttribute("aria-label", "Retirer ce créneau à sauter");
    row.append(field("Créneau à sauter (UTC)", date), remove);
    rows.append(row);
    return date;
  }
  for (const seconds of plan?.skip ?? []) {
    if (seconds * 1000 > Date.now()) addSkip(seconds);
  }
  skips.append(element("legend", "Exceptions"), rows, add);
  fields.append(skips);

  function read() {
    const question = readRequired(topic, "Saisissez une question d’enquête.");
    if (!question) return;
    const zone = timezone.value.trim();
    const cadence = interval.valueAsNumber;
    const begins = utcSeconds(start);
    const ends = utcSeconds(expires);
    const dates = [];
    const now = Math.floor(Date.now() / 1000);
    let invalid;
    if (ends <= begins) invalid = [expires, "L’échéance doit suivre le début."];
    else if (cadence > 0 && cadence < 60) invalid = [interval, "Saisissez 0 pour un départ unique ou au moins 60 secondes."];
    if (!invalid) {
      try {
        if (/^[+-]/.test(zone)) throw new RangeError();
        new Intl.DateTimeFormat("fr-FR", {timeZone: zone});
      } catch {
        invalid = [timezone, "Saisissez un fuseau IANA, par exemple Europe/Paris ou UTC."];
      }
    }
    for (const date of rows.querySelectorAll("input")) {
      const seconds = utcSeconds(date);
      if (seconds <= now) invalid ??= [date, "Sélectionnez un créneau futur."];
      if (dates.includes(seconds)) invalid ??= [date, "Ce créneau est déjà dans les exceptions."];
      dates.push(seconds);
    }
    if (invalid) {
      const [input, message] = invalid;
      input.setCustomValidity(message);
      input.reportValidity();
      // A change elsewhere in the form can resolve a cross-field error.
      input.setCustomValidity("");
      return;
    }
    return {
      id: id.value, topic: question, domain: domain.value, start: begins, expires: ends,
      interval: cadence, priority: priority.valueAsNumber, limit: limit.valueAsNumber,
      status: plan?.status ?? status.value, skip: dates.sort((a, b) => a - b), timezone: zone,
    };
  }
  return {fields, read};
}

function openPlanEditor(view, plan, status) {
  const agenda = view.agenda;
  if (view.busy || !present(agenda.configRevision)) return;
  if (agenda.draft) {
    agenda.draft.title.focus();
    return;
  }
  const form = element("form", undefined, "research-form research-card research-plan-editor");
  const title = element("h4", status ? `${planTransitions.get(status)} · ${plan.id}`
    : plan ? `Modifier · ${plan.id}` : "Créer un plan");
  title.id = "research-plan-editor-title";
  title.tabIndex = -1;
  const controls = element("fieldset", undefined, "research-stack research-plan-controls");
  controls.setAttribute("aria-labelledby", title.id);
  const warning = element("p", undefined, "research-plan-warning");
  warning.setAttribute("role", "status");
  warning.hidden = true;
  const configRevision = agenda.configRevision;
  const revision = plan?.revision ?? 0;
  const opener = document.activeElement;
  const editor = status ? null : planFields(plan);
  const reason = element("textarea");
  reason.name = "reason";
  reason.required = true;
  reason.rows = 2;
  reason.addEventListener("input", () => reason.setCustomValidity(""));
  const save = button(status ? planTransitions.get(status) : "Enregistrer le plan");
  const close = () => {
    form.remove();
    agenda.draft = null;
    const restored = opener?.isConnected ? opener : [...agenda.list.querySelectorAll("button")]
      .find(node => node.dataset.researchFocus === opener?.dataset.researchFocus);
    (restored ?? agenda.create).focus({preventScroll: true});
  };
  const buttons = element("div", undefined, "research-plan-actions");
  buttons.append(save, planButton("Fermer sans enregistrer", close));
  if (editor) controls.append(editor.fields);
  if (status === "stopped") {
    controls.append(element("p", "Après l’arrêt, ce plan ne pourra plus reprendre.", "research-plan-warning"));
  }
  if (plan && plan.configRevision !== configRevision) {
    controls.append(element("p", "Cette modification associera le plan aux réglages en vigueur.", "research-muted"));
  }
  const confirmed = status === "active" && plan.blocked === "reconcile"
    ? planNumber("confirmedUsed", "", plan.used, plan.limit) : null;
  if (confirmed) {
    controls.append(field("Total des départs depuis la création, y compris après la sauvegarde", confirmed),
      element("p", "Vérifiez les journaux. Si le total est inconnu, gardez le plan en pause.", "research-muted"));
  }
  controls.append(field("Motif", reason), buttons);
  form.append(title, warning, controls);
  agenda.draft = {title, warning, save, plan, configRevision};
  agenda.editor.append(form);
  title.focus();

  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (view.busy || save.disabled) return;
    const motive = readRequired(reason, "Indiquez le motif de cette décision.");
    if (!motive) return;
    const fields = editor?.read() ?? (status ? {
      id: plan.id, topic: plan.topic, domain: plan.domain, start: plan.start, expires: plan.expires,
      interval: plan.interval, priority: plan.priority, limit: plan.limit, status,
      skip: plan.skip.filter(seconds => seconds * 1000 > Date.now()), timezone: plan.timezone,
    } : undefined);
    if (!fields) return;
    controls.disabled = true;
    try {
      if (confirmed) fields.confirmedUsed = confirmed.valueAsNumber;
      await submit(view, "researchplan", {...fields, revision, configRevision, reason: motive}, close, agenda.feedback);
    } finally {
      controls.disabled = false;
    }
  });
}

function planRow(view, plan) {
  const row = element("li", undefined, "research-plan-row");
  const title = element("h4", plan.topic);
  const main = element("div", undefined, "research-stack");
  const badge = element("span", labelFor(planStatuses, plan.status), "research-status");
  badge.dataset.status = plan.status;
  const heading = element("div", undefined, "research-plan-actions");
  heading.append(title, badge);
  main.append(heading, element("p", `${plan.id} · ${labelFor(domains, plan.domain)} · priorité ${plan.priority} · ${plan.used}/${plan.limit} départs`, "research-muted"));
  const available = Number.isSafeInteger(plan.due);
  if (available) {
    main.append(element("p", `Créneau disponible le ${planTime(plan.due, plan.timezone)} · ${plan.timezone}`, "research-plan-due"));
  }
  if (Number.isSafeInteger(plan.next) && plan.next !== plan.due) {
    main.append(element("p", `Prochain créneau le ${planTime(plan.next, plan.timezone)} · ${plan.timezone}`));
  }
  if (plan.blocked && !["waiting", "paused", "stopped"].includes(plan.blocked)) {
    main.append(element("p", planBlocks.get(plan.blocked) ?? reasonLabels.get(plan.blocked) ?? "Départ bloqué.", "research-plan-warning"));
  }
  if (!available && !Number.isSafeInteger(plan.next) && !plan.blocked && plan.status === "active") {
    main.append(element("p", "Aucun créneau disponible.", "research-muted"));
  }
  const actions = element("div", undefined, "research-plan-actions");
  function addAction(key, label, handler) {
    const control = focusPoint(planButton(label, handler), `plan:${plan.id}:${key}`);
    control.setAttribute("aria-label", `${label} · ${plan.id}`);
    actions.append(control);
    return control;
  }
  if (available) {
    const dispatch = addAction("dispatch", "Lancer ce créneau", () => {
      if (view.busy) return;
      void submit(view, "researchdispatch", {
        id: plan.id, revision: plan.revision, slot: plan.due, configRevision: plan.configRevision,
      }, () => {}, view.agenda.feedback);
    });
    dispatch.dataset.dispatchPlan = "";
    if (view.busy) dispatch.setAttribute("aria-disabled", "true");
  }
  if (plan.status !== "stopped" && present(view.agenda.configRevision)) {
    addAction("edit", "Modifier", () => openPlanEditor(view, plan));
    const status = plan.status === "paused" ? "active" : "paused";
    addAction(status, planTransitions.get(status), () => openPlanEditor(view, plan, status));
    addAction("stopped", "Arrêter…", () => openPlanEditor(view, plan, "stopped"));
  }
  const details = element("details");
  details.append(focusPoint(element("summary", "Calendrier et réglages"), `plan:${plan.id}:details`), facts([
    ["Début", planTime(plan.start, plan.timezone)], ["Échéance", planTime(plan.expires, plan.timezone)],
    ["Fuseau", plan.timezone], ["Fréquence", plan.interval ? `Toutes les ${plan.interval} secondes` : "Départ unique"],
    ["Exceptions", plan.skip.length ? plan.skip.map(time => planTime(time, plan.timezone)).join(" · ") : "Aucune"],
    ["Révision du plan", plan.revision], ["Révision des réglages", plan.configRevision],
  ]));
  row.append(main, details);
  if (actions.children.length) row.append(actions);
  return row;
}

function createAgenda(view) {
  const shell = element("details", undefined, "research-agenda");
  const summary = element("summary", "Agenda des enquêtes");
  const body = element("div", undefined, "research-stack research-agenda-body");
  const description = element("p", "Un créneau est mis en file ici ou par la commande de l’opérateur. Enregistrer un plan ne démarre aucun service. Les dossiers déjà en file poursuivent leur traitement.", "research-muted");
  const create = planButton("Créer un plan", () => openPlanEditor(view));
  const feedback = element("p", undefined, "research-feedback");
  feedback.setAttribute("role", "status");
  const editor = element("div", undefined, "research-agenda-editor");
  const list = element("ul", undefined, "research-plans");
  const notice = element("p", undefined, "research-muted");
  const recent = element("details");
  const last = element("ul", undefined, "research-plan-recent");
  recent.append(element("summary", "Derniers créneaux lancés par plan"), last);
  body.append(description, create, feedback, editor, notice, list, recent);
  shell.append(summary, body);
  view.agenda = {summary, create, editor, list, notice, recent, last, feedback};
  return shell;
}

function renderAgenda(view, plans) {
  const agenda = view.agenda;
  agenda.configRevision = view.config?.revision;
  const supported = Array.isArray(plans);
  const configured = present(agenda.configRevision);
  agenda.create.hidden = !supported || !configured;
  agenda.notice.textContent = !supported ? "Agenda indisponible sur cette version du service."
    : !configured ? "Les réglages en vigueur sont indisponibles."
    : plans.length ? "" : "Aucun plan enregistré.";
  agenda.notice.hidden = !agenda.notice.textContent;
  const draft = agenda.draft;
  if (draft) {
    const stale = draft.plan && plans?.find(plan => plan.id === draft.plan.id)?.revision !== draft.plan.revision;
    const message = stale ? "Ce plan a changé. Votre saisie est conservée. Fermez le formulaire et consultez la nouvelle révision avant de modifier le plan."
      : !supported || draft.configRevision !== agenda.configRevision
        ? "Les réglages ont changé ou sont indisponibles. Votre saisie est conservée. Rouvrez le formulaire pour utiliser les réglages en vigueur."
        : "";
    draft.warning.textContent = message;
    draft.warning.hidden = !message;
    draft.save.disabled = Boolean(message);
  }
  const available = supported && plans.some(plan => Number.isSafeInteger(plan.due));
  const summary = available ? "Agenda des enquêtes · créneau disponible" : "Agenda des enquêtes";
  if (agenda.summary.textContent !== summary) agenda.summary.textContent = summary;
  const signature = JSON.stringify([plans, agenda.configRevision]);
  if (signature === agenda.signature) return;
  agenda.signature = signature;

  const focused = document.activeElement;
  const focusKey = agenda.list.contains(focused) ? focused.dataset.researchFocus : undefined;
  const open = new Set([...agenda.list.querySelectorAll("details[open] > summary")]
    .map(node => node.dataset.researchFocus));
  const rows = supported ? plans.map(plan => planRow(view, plan)) : [];
  agenda.list.replaceChildren(...rows);
  const points = [...agenda.list.querySelectorAll("[data-research-focus]")];
  for (const node of points) {
    if (open.has(node.dataset.researchFocus)) node.parentElement.open = true;
  }
  if (focusKey) (points.find(node => node.dataset.researchFocus === focusKey) ?? agenda.summary).focus({preventScroll: true});
  const recent = supported ? plans.filter(plan => Number.isSafeInteger(plan.last))
    .sort((a, b) => b.last - a.last).slice(0, 5) : [];
  agenda.recent.hidden = !recent.length;
  agenda.last.replaceChildren(...recent.map(plan => element("li", `${planTime(plan.last, plan.timezone)} · ${plan.timezone} · ${plan.topic} (${plan.id})`)));
}

function createView(root) {
  const shell = element("div", undefined, "os-research");
  const title = element("h2", "Enquêtes");
  const worker = element("p", undefined, "research-muted");
  worker.setAttribute("role", "status");
  const feedback = element("p", undefined, "research-feedback");
  feedback.setAttribute("role", "status");

  const controls = element("details");
  controls.append(element("summary", "Réglages en vigueur et consommation"));
  const configBody = element("div");
  configBody.className = "research-card";
  controls.append(configBody);

  const [list, runsTitle] = section("Suivi des enquêtes");
  runsTitle.tabIndex = -1;
  const runs = element("div", undefined, "research-stack");
  list.append(runs);

  const archive = element("details", undefined, "research-archive");
  archive.append(element("summary", "Historique des traitements"));
  const filters = element("div", undefined, "research-filters");
  const query = element("input");
  query.type = "search";
  const outcome = element("select");
  filters.append(field("Rechercher dans l’historique", query), field("Résultat", outcome));
  const historyCount = element("p", undefined, "research-muted");
  historyCount.setAttribute("aria-live", "polite");
  const history = element("ol", undefined, "research-events");
  archive.append(filters, historyCount, history);

  const view = {
    root, shell, worker, feedback, configBody, runs, runsTitle, query, outcome, historyCount, history,
    drafts: new Map(), openDetails: new Map(),
  };
  query.addEventListener("input", () => renderHistory(view));
  outcome.addEventListener("change", () => renderHistory(view));
  shell.append(title, worker, startForm(view), feedback, createAgenda(view), list, controls, archive);
  root.replaceChildren(shell);
  return view;
}

// Reuse the mount across list refreshes. The host owns authentication and mutation receipts.
export function renderResearch(root, data, act) {
  let view = views.get(root);
  if (!view || !root.contains(view.shell)) {
    view = createView(root);
    views.set(root, view);
  }
  view.config = data?.config;
  const workerStatus = workerMessages.get(data?.worker)
    ?? "L’état du traitement est inconnu. Demandez à l’opérateur de vérifier le processus, la consommation et les effets avant toute reprise.";
  if (view.worker.textContent !== workerStatus) view.worker.textContent = workerStatus;
  view.act = act;
  view.start.disabled = !present(view.config?.revision);
  view.start.textContent = data?.worker === "active" ? "Lancer une enquête" : "Mettre en file";
  view.startScope.hidden = !view.start.disabled && view.config?.allowNewSubjects !== true;
  view.startScope.textContent = view.start.disabled
    ? "Les réglages en vigueur sont indisponibles. Faites vérifier le service avant de lancer une enquête."
    : view.config?.mode === "fixture"
      ? "Cet essai peut simuler la création d’une fiche après examen."
      : "Une enquête peut conduire à la création d’une fiche après examen.";
  view.configBody.previousElementSibling.textContent = view.config
    ? labelFor(modes, view.config.mode) + " · Réglages du dernier démarrage et consommation"
    : "Service non configuré · Détails";

  const configSignature = JSON.stringify(view.config ?? null);
  if (configSignature !== view.configSignature) {
    view.configSignature = configSignature;
    view.configBody.replaceChildren(settings(view.config));
  }

  const runs = Array.isArray(data?.runs) ? data.runs : [];
  const events = Array.isArray(data?.events) ? data.events : [];
  renderAgenda(view, data?.plans);
  updateHistory(view, events, runs);
  renderRuns(view, runs, view.events);
}
