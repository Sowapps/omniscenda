const missionStatuses = { open: "Ouverte", paused: "En pause", done: "Terminée" };
const proposalStatuses = {
  pending: "En attente",
  changes: "Modifications demandées",
  rejected: "Rejetée",
  approved: "Approuvée",
  withdrawn: "Retirée",
  superseded: "Remplacée",
};
export function proposalStatusLabel(value) {
  return Object.hasOwn(proposalStatuses, value) ? proposalStatuses[value] : value;
}

const verdicts = new Map([
  ["supported", "Confirmée par les éléments de preuve"],
  ["contradicted", "Contredite par les éléments de preuve"],
  ["insufficient", "Éléments de preuve insuffisants"],
  ["ambiguous", "Sujet ou affirmation ambiguë"],
]);
const sourceStatuses = { pending: "En attente d’examen", allowed: "Autorisée", excluded: "Exclue" };
const dispatchStatuses = new Map([
  ["waiting", "En attente"], ["running", "En cours"], ["blocked", "Bloquée"],
  ["paused", "En pause"], ["complete", "Terminée"], ["closed", "Close"],
]);
const dispatchSteps = new Map([
  ["submit", "Soumettre la proposition"], ["allow", "Examiner la source"],
  ["assess", "Évaluer la proposition"], ["approve", "Statuer sur la proposition"],
]);
const missionActions = {
  open: [["pause", "Mettre la mission en pause"], ["finish", "Terminer la mission"]],
  paused: [["resume", "Reprendre la mission"], ["finish", "Terminer la mission"]],
  done: [["resume", "Rouvrir la mission"]],
};

const views = new WeakMap();

function element(tag, value) {
  const node = document.createElement(tag);
  if (value !== undefined) node.textContent = value;
  return node;
}

function status(label, tone) {
  const badge = element("span", label);
  badge.className = "admin-status";
  badge.dataset.tone = tone;
  return badge;
}

function field(label, control) {
  const wrapper = element("label", label);
  wrapper.append(control);
  return wrapper;
}

function requiredText(tag, name) {
  const input = element(tag);
  input.name = name;
  input.required = true;
  input.addEventListener("input", () => input.setCustomValidity(""));
  return input;
}

function submitButton(label) {
  const button = element("button", label);
  button.type = "submit";
  return button;
}

function mutationForm(root, view, action, focusId) {
  const form = element("form");
  const controls = element("fieldset");
  controls.disabled = view.busy;
  form.append(controls);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (view.busy) return;

    const request = action();
    if (!request) return;

    view.busy = true;
    const active = document.activeElement;
    for (const group of root.querySelectorAll("form > fieldset")) group.disabled = true;
    try {
      await view.act(request.op, request.fields);
      form.reset();
      if (root.isConnected && document.activeElement === document.body) {
        const target = [...root.querySelectorAll("[data-admin-focus]")]
          .find((heading) => heading.dataset.adminFocus === focusId);
        target?.focus();
      }
    } catch {
      // The workspace reports the error. Keep the entered reason available for retry.
      controls.disabled = false;
      if (form.contains(active) && document.activeElement === document.body) active.focus();
    } finally {
      view.busy = false;
      for (const group of root.querySelectorAll("form > fieldset")) group.disabled = false;
    }
  });
  return { form, controls };
}

function readRequired(control, message) {
  const value = control.value.trim();
  if (!value) {
    control.setCustomValidity(message);
    control.reportValidity();
  }
  return value;
}

function projectForm(root, view) {
  const topic = requiredText("input", "topic");
  const evidence = document.createElement("input");
  evidence.type = "checkbox";
  evidence.name = "privateEvidence";
  const { form, controls } = mutationForm(root, view, () => {
    const value = readRequired(topic, "Saisissez un sujet de mission.");
    if (value) return { op: "project", fields: { topic: value, privateEvidence: evidence.checked } };
  }, "missions");
  form.className = "admin-project";
  controls.append(field("Sujet de la mission", topic),
    field("Réserver les éléments de preuve à l’examen. Exiger une décision distincte de publication.", evidence),
    submitButton("Démarrer la mission"));
  return form;
}

function decisionForm(root, view, id, actions, focusId) {
  const operation = element("select");
  operation.name = "operation";
  operation.required = true;
  const prompt = element("option", "Choisir une action");
  prompt.value = "";
  operation.append(prompt);
  for (const [op, label] of actions) {
    const option = element("option", label);
    option.value = op;
    operation.append(option);
  }
  const verdict = element("select");
  verdict.name = "verdict";
  for (const [value, label] of [["", "Choisir une conclusion"], ...verdicts]) {
    const option = element("option", label);
    option.value = value;
    verdict.append(option);
  }
  const finding = field("Évaluation", verdict);
  const updateFinding = () => {
    finding.hidden = verdict.disabled = operation.value !== "assess";
    verdict.required = !verdict.disabled;
  };
  operation.addEventListener("change", updateFinding);
  updateFinding();
  const reason = requiredText("textarea", "reason");
  reason.rows = 2;
  const { form, controls } = mutationForm(root, view, () => {
    const value = readRequired(reason, "Saisissez le motif de cette action.");
    if (value) return { op: operation.value, fields: {
      id, reason: value, ...(operation.value === "assess" ? { verdict: verdict.value } : {}),
    } };
  }, focusId);
  form.className = "admin-decision";
  controls.append(field("Action", operation), finding, field("Motif", reason), submitButton("Appliquer l’action"));
  return form;
}

function heading(tag, title, focusId) {
  const node = element(tag, title);
  node.tabIndex = -1;
  node.dataset.adminFocus = focusId;
  return node;
}

function missionCard(root, view, actor, mission) {
  const card = element("article");
  card.className = "admin-card";
  const header = element("header");
  const focusId = "mission:" + mission.id;
  header.append(
    heading("h3", mission.topic, focusId),
    status(missionStatuses[mission.status] ?? mission.status, mission.status),
  );
  card.append(header);
  const progress = element("p");
  progress.className = "admin-dispatch";
  progress.dataset.dispatchMission = mission.id;
  progress.hidden = true;
  card.append(progress);
  if (actor.role === "founder" && missionActions[mission.status]) {
    card.append(decisionForm(root, view, mission.id, missionActions[mission.status], focusId));
  }
  return card;
}

export function renderDispatch(root, dispatch) {
  for (const progress of root.querySelectorAll("[data-dispatch-mission]")) {
    const id = progress.dataset.dispatchMission;
    const entry = dispatch && Object.hasOwn(dispatch, id) ? dispatch[id] : undefined;
    const label = dispatchStatuses.get(entry?.status);
    const reason = typeof entry?.reason === "string" ? entry.reason.trim() : "";
    const message = label
      ? ["Traitement : " + label, dispatchSteps.get(entry.step), reason].filter(Boolean).join(" · ")
      : "";
    if (progress.textContent !== message) progress.textContent = message;
    progress.hidden = !message;
  }
}

function needsHumanReview(proposal) {
  return proposal.status === "approved" && proposal.decidedBy === "validator";
}

function proposalActions(actor, proposal, mission) {
  const founder = actor.role === "founder";
  const validator = actor.role === "validator";
  const independent = actor.id !== proposal.author;
  const pending = proposal.status === "pending";
  const allowed = proposal.sourceStatus === "allowed";
  const aiApproval = needsHumanReview(proposal);
  const actions = [];

  if (pending && independent && (founder || actor.role === "reviewer") && allowed && !proposal.assessment) {
    actions.push(["assess", "Consigner une évaluation indépendante"]);
  }

  if (pending && (founder || validator)) {
    if (independent && proposal.sourceStatus === "pending") {
      actions.push(["allow", "Autoriser la source"]);
    }
    if (proposal.sourceStatus !== "excluded") {
      actions.push(["exclude", "Exclure la source"]);
    }
    if (mission?.status === "open" && independent && allowed && proposal.assessor && proposal.assessor !== actor.id
        && (founder || proposal.assessment?.verdict === "supported")) {
      actions.push(["approve", "Approuver et appliquer"]);
    }
    actions.push(["changes", "Demander des modifications"], ["reject", "Rejeter la proposition"]);
  }

  if (proposal.status === "approved" && (founder || (validator && aiApproval))) {
    if (founder && aiApproval && independent && proposal.assessor !== actor.id && mission?.status === "open") {
      actions.push(["approve", "Confirmer l’approbation par l’IA"]);
    }
    if (allowed) actions.push(["exclude", "Exclure la source"]);
    actions.push(["withdraw", aiApproval ? "Retirer l’approbation par l’IA" : "Retirer l’approbation"]);
  }
  return actions;
}

function detailsList(entries) {
  const list = element("dl");
  for (const [label, value] of entries) {
    if (value === undefined || value === null || value === "") continue;
    const item = element("div");
    item.append(element("dt", label), element("dd", value));
    list.append(item);
  }
  return list;
}

function proposalCard(root, view, actor, proposal, mission, records) {
  const { record } = proposal;
  const verdict = proposal.assessment?.verdict;
  const card = element("article");
  card.className = "admin-card";
  const header = element("header");
  const focusId = "proposal:" + proposal.id;
  header.append(
    heading("h3", record.title, focusId),
    status(proposalStatusLabel(proposal.status), proposal.status),
  );
  card.append(header);
  if (needsHumanReview(proposal)) {
    card.append(status("Approuvée par l’IA · réexamen humain facultatif", "review"));
  }
  card.append(
    detailsList([
      ["Mission", mission?.topic ?? proposal.mission],
      ["Identifiant de la proposition", proposal.id],
      ["Auteur", proposal.author],
      ["Évaluateur", proposal.assessor],
      ["Conclusion", verdicts.get(verdict) ?? verdict ?? (proposal.assessor ? "Non consignée" : "En attente")],
      ["Dernier motif", proposal.reason],
    ]),
    element("p", record.claim),
  );

  const evidence = element("details");
  evidence.append(
    element("summary", "Fiche et source"),
    detailsList([
      ["Description", record.description],
      ["Date de l’affirmation", record.date],
      ["Statut de la source", sourceStatuses[proposal.sourceStatus] ?? proposal.sourceStatus],
      ["Source", record.source],
      ["Édition", record.edition],
      ["Emplacement dans la source", record.locator],
      ["Fiche liée", records.get(record.relation) ?? record.relation],
    ]),
  );
  if (record.quote) {
    const quote = element("figure");
    quote.append(element("figcaption", "Extrait de la source"), element("blockquote", record.quote));
    evidence.append(quote);
  }
  card.append(evidence);
  const actions = proposalActions(actor, proposal, mission);
  if (actions.length) {
    card.append(decisionForm(root, view, proposal.id, actions, focusId));
  }
  return card;
}

export function render(root, data, act) {
  const view = views.get(root) ?? { busy: false };
  view.act = act;
  views.set(root, view);

  const { actor, missions = [], queue, records } = data;
  const missionById = new Map(missions.map((mission) => [mission.id, mission]));
  const recordTitles = new Map(records.map((record) => [record.id, record.title]));

  const missionSection = element("section");
  missionSection.append(heading("h2", "Missions d’acquisition", "missions"));
  if (actor.role === "founder") missionSection.append(projectForm(root, view));
  if (!missions.length) missionSection.append(element("p", "Aucune mission d’acquisition pour le moment."));
  for (const mission of missions) missionSection.append(missionCard(root, view, actor, mission));

  const queueSection = element("section");
  queueSection.append(element("h2", "Examen des propositions"));
  if (!queue.length) queueSection.append(element("p", "Aucune proposition pour le moment."));
  for (const proposal of queue) {
    queueSection.append(proposalCard(root, view, actor, proposal, missionById.get(proposal.mission), recordTitles));
  }

  root.replaceChildren(missionSection, queueSection);
  renderDispatch(root, data.dispatch);
}
