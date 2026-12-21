export async function render(ui) {
  const {root, path, view, actor, lang, params, t, el, link, api, button, detail, report, notice} = ui;
  const labels = {
    proposal: t("Proposition", "Proposal"), plan: t("Plan de recherche", "Research plan"),
    result: t("Découverte ou résultat", "Discovery or result"),
    approve: t("Approuver", "Approve"), decline: t("Refuser", "Decline"),
    "request-changes": t("Demander des modifications", "Request changes"),
    hold: t("Mettre en attente", "Put on hold"), exclude: t("Exclure", "Exclude"),
    abstain: t("S’abstenir", "Abstain"),
    supported: t("Étayée", "Supported"),
    contradicted: t("Contredite", "Contradicted"),
    insufficient: t("Preuves insuffisantes", "Insufficient evidence"),
    ambiguous: t("Ambiguë", "Ambiguous"),
    queued: t("En attente", "Queued"), claimed: t("Attribué", "Assigned"),
    assessed: t("Évalué", "Assessed"), pending: t("À décider", "Pending"),
    recorded: t("Enregistrée", "Recorded"), applied: t("Appliquée", "Applied"),
    running: t("En cours", "Running"), stopped: t("Arrêté", "Stopped"),
    completed: t("Terminé", "Completed"), failed: t("En échec", "Failed"),
    refused: t("Refusé", "Refused"), superseded: t("Remplacé", "Superseded"),
    subject: t("Sujet", "Subject"), wiki: "Wiki",
    human: t("Humain", "Human"), agent: "Agent", service: "Service",
    "stale-subject": t("Révision dépassée", "Subject revision is stale"),
    "shared-author-controller": t("Contrôle partagé avec l’auteur", "Shared controller with the author"),
    "active-assignment": t("Attribution en cours", "Active assignment"),
    "assessment-current": t("Évaluation en cours de validité", "Assessment is current"),
    "case-closed": t("Dossier clos", "Case closed")
  };
  const kinds = ["proposal", "plan", "result"];
  const outcomes = ["approve", "decline", "request-changes", "hold", "exclude"];
  const verdicts = ["supported", "contradicted", "insufficient", "ambiguous"];
  const word = value => Object.hasOwn(labels, value) ? labels[value] : value;
  const unknown = t("Indisponible", "Unavailable");
  const none = t("Aucun", "None");
  const revision = t("Révision", "Revision");
  const reasonLabel = t("Motif", "Reason");
  const can = op => actor?.founder || actor?.actions?.includes(op);
  const reviewUrl = id => "/admin/reviews/" + encodeURIComponent(id);
  const decisionUrl = id => "/admin/decisions/" + encodeURIComponent(id);
  const decisionLink = id => id ? link(decisionUrl(id), id) : none;
  const reviewLink = id => link(reviewUrl(id), id);
  const subjectLink = row => link(({
    proposal: "/contribute/", plan: "/admin/acquisitions/", result: "/admin/results/"
  })[row.kind] + encodeURIComponent(row.subjectId), row.subjectId);
  const dateFormat = new Intl.DateTimeFormat(lang, {dateStyle: "medium", timeStyle: "short"});
  function date(value) {
    if (value == null) return unknown;
    const time = new Date(value * 1000);
    return Number.isNaN(time.getTime()) ? String(value) : dateFormat.format(time);
  }
  const now = () => Math.floor(Date.now() / 1000);
  const seconds = value => value ? Math.floor(new Date(value).getTime() / 1000) : undefined;
  const empty = message => el("p", {class: "muted"}, message);
  const facts = rows => el("dl", {}, rows.filter(([, value]) => value != null)
    .flatMap(([name, value]) => [el("dt", {}, name), el("dd", {}, typeof value === "number" ? String(value) : value)]));
  const section = (title, ...content) => el("section", {}, el("h2", {}, title), ...content);
  const disclosure = (title, ...content) => el("details", {}, el("summary", {}, title), ...content);
  const list = (items, make, message) => items.length
    ? el("ul", {}, items.map(item => el("li", {}, make(item))))
    : empty(message);
  const input = (attrs = {}) => el("input", attrs);
  const idInput = (required = false) => input({required, maxlength: 128, pattern: "[a-zA-Z0-9][a-zA-Z0-9_.:\\-]{0,127}"});
  const textBox = (required = true) => el("textarea", {required, maxlength: 4096});
  const select = (options, prompt) => el("select", {},
    prompt && el("option", {value: ""}, prompt),
    options.map(value => el("option", {value}, word(value))));
  const field = (label, control) => el("label", {}, label, control);
  const check = (label, attrs = {}) => {
    const control = input({type: "checkbox", ...attrs});
    return {control, node: el("label", {class: "row"}, control, label)};
  };
  const needText = control => {
    const value = control.value.trim();
    if (!value) throw Error(t("Renseignez le motif.", "Enter a reason."));
    return value;
  };
  const ids = value => {
    const refs = [...new Set(value.trim().split(/\s+/).filter(Boolean))];
    if (refs.length > 1000 || refs.some(ref => !/^[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,127}$/.test(ref))) {
      throw Error(t("Vérifiez les identifiants saisis.", "Check the identifiers entered."));
    }
    return refs;
  };

  function form(label, fields, submit) {
    const action = el("button", {type: "submit"}, label);
    const node = el("form", {}, ...fields, action);
    node.addEventListener("submit", async event => {
      event.preventDefault();
      if (action.disabled) return;
      action.disabled = true;
      notice();
      try {
        await submit();
      } catch (error) {
        report(error);
      } finally {
        action.disabled = false;
      }
    });
    return node;
  }

  function denied() {
    root.append(empty(t("Votre session ne donne pas accès à cette vue.", "Your session cannot access this view.")));
  }

  function renderFocus(...content) {
    root.replaceChildren(...content);
    root.setAttribute("tabindex", "-1");
    root.focus();
  }

  function paged(operation, fields, filters, matches, card, emptyMessage) {
    const rows = el("div", {"aria-live": "polite"});
    const warning = el("p", {class: "muted"});
    let criteria = {};
    let cursor = null;
    let shown = 0;
    let pending = false;
    async function read(nextCriteria, after) {
      return api(operation, {...nextCriteria.server, limit: 30, cursor: after ?? undefined});
    }
    function append(page) {
      const current = page.items.filter(row => matches(row, criteria.local));
      shown += current.length;
      rows.append(...current.map(card));
      cursor = page.next;
      more.hidden = cursor == null;
      warning.textContent = shown ? "" : cursor != null
        ? t("Aucun résultat sur cette page. Voir la suite pour poursuivre la recherche.",
            "No match on this page. Load more to continue the search.")
        : emptyMessage;
    }
    async function update(load) {
      if (pending) return;
      pending = true;
      more.disabled = true;
      try {
        await load();
      } finally {
        pending = false;
        more.disabled = false;
      }
    }
    const start = () => update(async () => {
      const next = filters();
      const page = await read(next, null);
      criteria = next;
      shown = 0;
      rows.replaceChildren();
      append(page);
    });
    const more = button(t("Voir la suite", "Load more"), () => update(async () => {
      if (cursor != null) append(await read(criteria, cursor));
    }), true);
    more.hidden = true;
    root.append(form(t("Filtrer", "Filter"), [el("div", {class: "grid"}, fields)], start), rows, warning, more);
    return start();
  }

  function reviewQueue() {
    const kind = select(kinds, t("Tous", "All"));
    const risk = input({maxlength: 128});
    const priority = input({maxlength: 128});
    const assignee = idInput();
    const conflict = el("select", {}, el("option", {value: ""}, t("Tous", "All")),
      el("option", {value: "yes"}, t("Avec conflit", "With conflict")),
      el("option", {value: "no"}, t("Sans conflit", "Without conflict")));
    return paged("D01", [
      field(t("Type de sujet", "Subject type"), kind), field(t("Risque", "Risk"), risk),
      field(t("Priorité", "Priority"), priority), field(t("Responsable", "Assignee"), assignee),
      field(t("Conflits", "Conflicts"), conflict)
    ], () => ({
      server: {kind: kind.value || undefined, actor: assignee.value || undefined},
      local: {risk: risk.value.trim(), priority: priority.value.trim(), conflict: conflict.value}
    }), ({review, conflicts}, filters) =>
      (!filters.risk || String(review.risk ?? "") === filters.risk) &&
      (!filters.priority || String(review.priority ?? "") === filters.priority) &&
      (!filters.conflict || (conflicts.length > 0) === (filters.conflict === "yes")),
    reviewQueueCard, t("Aucun dossier correspondant.", "No matching reviews."));
  }

  function reviewQueueCard({review, conflicts}) {
    const card = el("article");
    function show(row, currentConflicts) {
      const title = word(row.kind) + " · " + row.subjectId;
      const controls = assignmentControls(row, currentConflicts.length === 0, updated => {
        show(updated, updated.status === "claimed" ? ["active-assignment"] : []);
        card.focus();
      });
      card.replaceChildren(el("h2", {}, can("D03") ? link(reviewUrl(row.id), title) : title),
        facts([[t("État", "Status"), word(row.status)], [revision, row.subjectRevision],
          [t("Risque", "Risk"), row.risk], [t("Priorité", "Priority"), row.priority],
          [t("Responsable", "Assignee"), row.assignment?.actor.id],
          [t("Expiration", "Expiry"), row.assignment && date(row.assignment.expiresAt)],
          [t("Conflits", "Conflicts"), currentConflicts.map(word).join(", ") || none]]),
        controls.length ? disclosure(t("Gérer l’attribution", "Manage assignment"), ...controls) : null);
    }
    card.setAttribute("tabindex", "-1");
    show(review, conflicts);
    return card;
  }

  function decisionHistory() {
    const all = t("Tous", "All");
    const kind = select(kinds, all);
    const subjectId = idInput();
    subjectId.value = params.get("subject") ?? "";
    const status = select(["recorded", "applied", "superseded"], all);
    const outcome = select(outcomes, all);
    const actorKind = select(["human", "agent", "service"], all);
    const model = input({maxlength: 128});
    const grantId = idInput();
    const from = input({type: "datetime-local"});
    const to = input({type: "datetime-local"});
    return paged("D08", [
      field(t("Type de sujet", "Subject type"), kind), field(t("Identifiant du sujet", "Subject ID"), subjectId),
      field(t("État", "Status"), status), field(t("Verdict", "Outcome"), outcome),
      field(t("Type de décideur", "Validator type"), actorKind), field(t("Modèle", "Model"), model),
      field(t("Identifiant de l’autorisation", "Grant ID"), grantId),
      field(t("Depuis", "From"), from), field(t("Jusqu’au (exclu)", "Until (exclusive)"), to)
    ], () => {
      const start = seconds(from.value);
      const end = seconds(to.value);
      if (start != null && end != null && start >= end) {
        throw Error(t("La fin doit suivre le début.", "The end must be after the start."));
      }
      return {
        server: {
          kind: kind.value || undefined, subjectId: subjectId.value || undefined,
          status: status.value && status.value !== "superseded" ? status.value : undefined,
          outcome: outcome.value || undefined, actorKind: actorKind.value || undefined,
          model: model.value.trim() || undefined, grantId: grantId.value || undefined
        },
        local: {start, end, superseded: status.value === "superseded"}
      };
    }, (item, filters) =>
      (!filters.superseded || !!item.successorId) &&
      (filters.start == null || item.recordedAt >= filters.start) &&
      (filters.end == null || item.recordedAt < filters.end),
    item => el("article", {},
      el("h2", {}, link(decisionUrl(item.id), word(item.outcome) + " · " + item.subjectId)),
      facts([[t("Type", "Type"), word(item.kind)], [revision, item.subjectRevision],
        [t("État", "Status"), word(item.successorId ? "superseded" : item.status)],
        [t("Décideur", "Validator"), item.authority?.id], [t("Date de décision", "Decision date"), date(item.recordedAt)]])),
    t("Aucune décision correspondante.", "No matching decisions."));
  }

  const settingsFacts = settings => settings
    ? facts([[revision, settings.revision], [t("Guide", "Guide"), settings.guideId],
      [t("Règle", "Policy"), settings.policyId], [t("Rôle", "Role settings"), settings.roleSettingsId],
      [t("Modèle", "Model"), settings.model], [t("Fournisseur", "Provider"), settings.provider]])
    : empty(unknown);

  function assessment(heading, value) {
    if (!value) return el("div", {}, el("h3", {}, heading), empty(t("Aucune évaluation disponible.", "No assessment available.")));
    return el("div", {}, el("h3", {}, heading),
      facts([[t("Recommandation", "Recommendation"), word(value.recommendation)],
        [t("Évaluateur", "Reviewer"), value.actor?.id], [t("Date", "Date"), date(value.at)],
        [reasonLabel, value.reason], [t("Incertitude", "Uncertainty"), value.uncertainty || none],
        [t("Désaccord", "Dissent"), value.dissent || none]]),
      list(Object.entries(value.findings ?? {}), ([id, finding]) => [
        el("strong", {}, id + " · " + word(finding.verdict)), el("p", {}, finding.reason),
        el("small", {}, t("Preuves citées", "Cited evidence"), " · ", (finding.evidence ?? []).map(ref => {
          const item = value.evidence?.items[ref];
          return item ? ref + " r" + item.revision + (item.unavailable ? " (" + unknown + ")" : "") : ref;
        }).join(", ") || none)
      ], t("Aucun constat par affirmation.", "No individual findings.")));
  }

  function reviewEvidence(snapshot) {
    const entries = Object.entries(snapshot.items);
    const evidence = new Map(), inspected = new Map();
    const sectionNode = section(t("Preuves du dossier", "Review evidence"));
    if (!entries.length) sectionNode.append(empty(t("Aucune preuve disponible.", "No evidence available.")));
    for (const [id, item] of entries) {
      const result = el("div", {"aria-live": "polite"});
      const marked = check(t("Marquer comme consultée", "Mark as inspected"), {disabled: true});
      const uses = [];
      const panel = disclosure(id + " · r" + item.revision + (item.unavailable ? " · " + unknown : ""),
        item.unavailable ? empty(t("Cette révision n’est plus consultable.", "This revision is no longer available.")) :
          facts([[t("Source", "Source"), item.source], [t("Édition", "Edition"), item.edition],
            [t("En amont", "Upstream"), item.upstream?.join(", ") || none]]));
      if (!item.unavailable && can("P11")) {
        panel.append(button(t("Vérifier l’accès actuel", "Check current access"), async () => {
          try {
            const found = await api("P11", {id, purpose: "cite"});
            const access = found.allowed === true;
            const exact = found.revision === item.revision;
            marked.control.disabled = !(access && exact);
            if (marked.control.disabled) {
              marked.control.checked = false;
              for (const use of uses) { use.checked = false; use.disabled = true; }
            }
            result.replaceChildren(facts([[revision, found.revision],
              [t("Droit de citer", "Citation right"), access ? t("Accordé", "Granted") : t("Refusé", "Denied")],
              [t("Information disponible", "Available information"), found.omissionReason],
              [t("Repère", "Locator"), access && exact ? found.locator : null]]),
              !exact && empty(t("La révision actuelle diffère de celle du dossier.",
                "The current revision differs from the review revision.")));
          } catch (error) {
            marked.control.disabled = true;
            marked.control.checked = false;
            for (const use of uses) { use.checked = false; use.disabled = true; }
            result.replaceChildren();
            throw error;
          }
        }, true), result, marked.node);
        marked.control.addEventListener("change", () => {
          for (const use of uses) {
            use.disabled = !marked.control.checked;
            if (use.disabled) use.checked = false;
          }
        });
        evidence.set(id, uses);
        inspected.set(id, marked.control);
      }
      sectionNode.append(panel);
    }
    if (snapshot.missing.length) sectionNode.append(el("p", {}, t("Preuves manquantes", "Missing evidence"), " · ", snapshot.missing.join(", ")));
    if (snapshot.cycles.length) sectionNode.append(el("p", {}, t("Cycles de provenance", "Provenance cycles"), " · ", snapshot.cycles.join(", ")));
    return {sectionNode, evidence, inspected};
  }

  function assignmentControls(review, mayClaim, rerender) {
    const live = review.assignment?.expiresAt > now();
    const ours = review.assignment?.actor.id === actor?.id;
    const controls = [];
    if (can("D02") && mayClaim && (review.status !== "claimed" || !live) &&
        ["queued", "claimed", "assessed"].includes(review.status)) {
      const duration = input({type: "number", min: 1, max: 86400, value: 1800, required: true});
      controls.push(form(t("Prendre le dossier", "Claim review"),
        [field(t("Durée de l’attribution (secondes)", "Assignment duration (seconds)"), duration)], async () => {
          const updated = await api("D02", {id: review.id, revision: review.revision, duration: Number(duration.value)});
          await rerender(updated);
        }));
    }
    if (can("D05") && live && ours && review.status === "claimed") {
      const disposition = el("select", {}, el("option", {value: "release"}, t("Libérer", "Release")),
        el("option", {value: "recusal"}, t("Se récuser", "Recuse")));
      const reason = textBox();
      controls.push(form(t("Rendre le dossier", "Return review"),
        [field(t("Type de remise", "Disposition"), disposition), field(reasonLabel, reason)], async () => {
          const updated = await api("D05", {id: review.id, revision: review.revision, assignmentId: review.assignment.id,
            reason: needText(reason), disposition: disposition.value});
          await rerender(updated);
        }));
    }
    return controls;
  }

  function assessmentForm(data, evidenceUI, rerender) {
    const {review, subject} = data;
    const {evidence, inspected} = evidenceUI;
    const recommendation = select([...outcomes, "abstain"], t("Choisir une recommandation", "Choose a recommendation"));
    recommendation.required = true;
    const reason = textBox();
    const uncertainty = textBox(false);
    const dissent = textBox(false);
    const claims = new Map((subject.claims ?? []).map(claim => [claim.id, claim]));
    const findings = Object.entries(data.evidence.claims).map(([id, refs]) => {
      const verdict = select(verdicts, t("Choisir un constat", "Choose a finding"));
      const rationale = textBox(false);
      const uses = refs.filter(ref => evidence.has(ref)).map(ref => {
        const use = check(ref, {disabled: true});
        evidence.get(ref).push(use.control);
        return {...use, ref};
      });
      return {id, verdict, rationale, uses, node: el("fieldset", {},
        el("legend", {}, claims.get(id)?.text || id),
        field(t("Constat", "Finding"), verdict),
        field(t("Motif du constat", "Finding rationale"), rationale),
        uses.length ? el("div", {}, el("p", {}, t("Citer parmi les preuves consultées", "Cite inspected evidence")),
          uses.map(use => use.node)) : empty(t("Aucune preuve rattachée et accessible.", "No accessible attached evidence.")))};
    });
    return form(t("Enregistrer l’évaluation", "Record assessment"),
      [...findings.map(item => item.node), field(t("Recommandation", "Recommendation"), recommendation),
        field(reasonLabel, reason), field(t("Incertitude", "Uncertainty"), uncertainty),
        field(t("Désaccord", "Dissent"), dissent)], async () => {
        const records = [];
        for (const item of findings) {
          if (!item.verdict.value && recommendation.value === "abstain") continue;
          if (!item.verdict.value) throw Error(t("Choisissez un constat pour chaque affirmation.", "Choose a finding for every claim."));
          const refs = item.uses.filter(use => use.control.checked).map(use => use.ref);
          if (item.verdict.value === "supported" && !refs.length) {
            throw Error(t("Citez une preuve consultée pour chaque constat étayé.",
              "Cite inspected evidence for each supported finding."));
          }
          records.push({claimId: item.id, verdict: item.verdict.value, evidence: refs, reason: needText(item.rationale)});
        }
        const evidenceInspected = [...inspected].filter(([, control]) => control.checked).map(([ref]) => ref);
        await api("D04", {id: review.id, revision: review.revision, assignmentId: review.assignment.id,
          evidenceInspected, findings: records, recommendation: recommendation.value, reason: needText(reason),
          uncertainty: uncertainty.value.trim(), dissent: dissent.value.trim()});
        await rerender();
      });
  }

  function subjectContext(data) {
    const {review, subject} = data;
    return section(t("Sujet à la révision examinée", "Subject at the reviewed revision"),
      facts([[t("Type", "Type"), word(review.kind)], [t("Sujet", "Subject"), subjectLink(review)],
        [t("État à la révision examinée", "Status at the reviewed revision"), word(subject.status)],
        [t("Révision examinée", "Reviewed revision"), review.subjectRevision],
        [t("Révision actuelle", "Current revision"), data.currentSubjectRevision],
        [t("Champs modifiés", "Changed fields"), data.changedFields.join(", ") || none],
        [t("Titre", "Title"), subject.title || subject.topic], [t("Périmètre", "Scope"),
          typeof subject.scope === "string" ? subject.scope : null],
        [t("Texte soumis", "Submitted text"), subject.statement],
        [t("Fiche visée (révision)", "Target record (revision)"),
          typeof subject.target === "string" ? subject.target :
            subject.target && [subject.target.id, subject.target.revision].filter(v => v != null).join(" · ")],
        [t("Version de référence", "Base version"),
          typeof subject.base === "string" ? subject.base :
            subject.base && [subject.base.id, subject.base.revision].filter(v => v != null).join(" · ")],
        [t("Édition", "Edition"), subject.edition],
        [t("Décision de référence", "Controlling decision"), decisionLink(data.controllingDecisionId)],
        [t("Décision effective", "Effective decision"), decisionLink(data.effectiveDecisionId)]]),
      el("h3", {}, t("Affirmations", "Claims")),
      list(subject.claims ?? [], claim => [el("strong", {}, claim.id, " · ",
        claim.kind === "attribution" ? t("Propos attribués","Attributed statement") : t("Fait","Fact")), el("p", {}, claim.text)],
        t("Aucune affirmation dans cette révision.", "No claims at this revision.")),
      subject.gaps?.length ? el("div", {}, el("h3", {}, t("Lacunes signalées", "Reported gaps")),
        list(subject.gaps, gap => gap)) : null);
  }

  function decisionSpec(review, outcome) {
    return {kind: review.kind, subjectId: review.subjectId, revision: review.subjectRevision,
      reviewId: review.id, reviewRevision: review.revision, outcome};
  }

  function decisionPreview(data, predecessorId) {
    const {review} = data;
    const op = predecessorId ? "D12" : "D07";
    const area = el("div", {"aria-live": "polite"});
    const outcome = select(outcomes.filter(item => item !== "exclude" || actor?.kind === "human"),
      t("Choisir un verdict", "Choose an outcome"));
    outcome.required = true;
    const previewForm = form(t("Prévisualiser la décision", "Preview decision"),
      [field(t("Verdict proposé", "Proposed outcome"), outcome)], async () => {
        area.replaceChildren();
        const proposed = outcome.value;
        const preview = await api("D06", decisionSpec(review, proposed));
        if (outcome.value !== proposed) return;
        if (preview.status === "blocked") {
          area.append(el("p", {class: "error"}, preview.reason),
            preview.controllingDecisionId ? decisionLink(preview.controllingDecisionId) : null);
          return;
        }
        if (preview.status !== "ready" || preview.action !== op ||
            (preview.predecessorId ?? null) !== (predecessorId ?? null)) {
          throw Error(t("La décision de référence a changé. Rechargez le dossier.", "The controlling decision changed. Reload the review."));
        }
        const reason = textBox();
        const effectiveAt = input({type: "datetime-local"});
        const record = form(predecessorId ? t("Enregistrer le remplacement", "Record successor") :
          t("Enregistrer la première décision", "Record first decision"),
        [field(reasonLabel, reason), field(t("Prise d’effet (facultative)", "Effective time (optional)"), effectiveAt)], async () => {
          const result = await api(op, {id: predecessorId || undefined, previewId: preview.id,
            reason: needText(reason), effectiveAt: seconds(effectiveAt.value)});
          previewForm.remove();
          area.replaceChildren(el("p", {}, t("Décision enregistrée. Ouvrez-la pour l’appliquer.",
            "Decision recorded. Open it to apply it.")), decisionLink(result.id));
          area.focus();
        });
        area.setAttribute("tabindex", "-1");
        area.append(facts([[t("Verdict", "Outcome"), word(preview.outcome)],
          [t("Révision du sujet", "Subject revision"), preview.subjectRevision],
          [t("Révision de l’évaluation", "Assessment revision"), preview.reviewRevision],
          [t("Décideur", "Validator"), preview.authority.id],
          [t("Expiration", "Expiry"), date(preview.expiresAt)],
          [t("Décision effective remplacée", "Effective decision to replace"),
            decisionLink(preview.impact.replacesAppliedDecisionId)],
          [t("Effets prévus", "Expected effects"), preview.impact.targets.map(word).join(", ")]]), record);
        const change = preview.impact.identity;
        if (change) {
          const names = {keep:t("Fiche conservée","Surviving article"), absorb:t("Fiche absorbée","Absorbed article"),
            preserve:t("Fiche d’origine","Original article")};
          record.before(facts(Object.entries(names).filter(([field])=>change[field]).map(([field,label])=>
            [label, change[field].id+" · "+change[field].revision])));
        }
      });
    outcome.addEventListener("change", () => area.replaceChildren());
    return section(t("Décider", "Decide"), previewForm, area);
  }

  async function reviewWorkspace(id, update = false) {
    const data = await api("D03", {id});
    const {review, subject} = data;
    const live = review.assignment?.expiresAt > now();
    const ours = review.assignment?.actor.id === actor?.id;
    const current = review.subjectRevision === data.currentSubjectRevision &&
      (!review.predecessorId || review.predecessorId === data.controllingDecisionId);
    const rerender = () => reviewWorkspace(id, true);
    const evidence = reviewEvidence(data.evidence);
    const information = [
      link("/admin/reviews", t("File de revue", "Review queue")),
      subjectContext(data), section(t("Attribution", "Assignment"),
        facts([[t("Dossier", "Review"), review.id], [revision, review.revision],
          [t("État", "Status"), word(review.status)], [t("Responsable", "Assignee"), review.assignment?.actor.id],
          [t("Date d’ouverture", "Opened"), date(review.openedAt)],
          [t("Expiration", "Expiry"), review.assignment && date(review.assignment.expiresAt)],
          [t("Évaluation actuelle", "Current assessment"), data.assessmentCurrent ? t("Oui", "Yes") : t("Non", "No")]]),
        !current && empty(t("La révision examinée ou la décision de référence a changé.",
          "The reviewed revision or controlling decision has changed.")),
        ...assignmentControls(review,
          data.reviewActive && current && (!live || review.assessment?.recommendation === "abstain") &&
          actor?.id !== subject.owner && actor?.controller !== subject.authorController, rerender)),
      evidence.sectionNode
    ];
    if (data.reviewActive && current && live && ours && review.status === "claimed" && can("D04")) {
      information.push(section(t("Évaluer les affirmations", "Assess claims"), assessmentForm(data, evidence, rerender)));
    }
    if (review.assessment) {
      information.push(section(t("Constats enregistrés", "Recorded findings"),
        el("div", {class: "grid"}, data.comparison && assessment(t("Évaluation précédente", "Previous assessment"),
          data.comparison.previousAssessment), assessment(t("Évaluation du dossier", "Review assessment"), review.assessment)),
        data.comparison && facts([[t("Verdict précédent", "Previous outcome"), word(data.comparison.previousOutcome)],
          [t("Affirmations dont le constat a changé", "Claims with changed findings"), data.comparison.changedClaimIds.join(", ") || none],
          [t("Preuves modifiées", "Evidence changed"), data.comparison.changedEvidence ? t("Oui", "Yes") : t("Non", "No")]])));
    }
    information.push(disclosure(t("Paramètres d’évaluation", "Assessment settings"),
      el("div", {class: "grid"},
        data.comparison && el("div", {}, el("h3", {}, t("Précédents", "Previous")), settingsFacts(data.comparison.previousSettings)),
        el("div", {}, el("h3", {}, t("Du dossier", "Review")), settingsFacts(review.settings)),
        el("div", {}, el("h3", {}, t("Actuels", "Current")), settingsFacts(data.currentSettings)))));
    if (review.predecessorId) information.push(section(t("Réexamen", "Reassessment"),
      facts([[t("Décision réexaminée", "Reconsidered decision"), decisionLink(review.predecessorId)],
        [t("Périmètre", "Scope"), review.scope === "replacement" ? t("Remplacement possible", "Replacement allowed") :
          t("Comparaison", "Comparison")], [reasonLabel, review.reason]]),
      data.canTrackJob && jobStatus(review.jobId)));
    if (can("D06") && current && data.assessmentCurrent && review.assessment?.recommendation !== "abstain" &&
        actor?.controller !== subject.authorController && actor?.id !== subject.owner &&
        actor?.controller !== review.assessment?.actor.controller && actor?.id !== review.assessment?.actor.id) {
      const predecessor = data.controllingDecisionId;
      if ((!predecessor && can("D07")) || (review.scope === "replacement" && predecessor && can("D12"))) {
        information.push(decisionPreview(data, predecessor));
        if (can("D18") && can("D19")) {
          information.push(link("/admin/batches?review=" + encodeURIComponent(id),
            t("Sélectionner ce dossier pour un lot", "Select this review for a batch")));
        }
      }
    }
    if (update) renderFocus(...information);
    else root.append(...information);
  }

  function jobStatus(id) {
    const receipt = el("div", {"aria-live": "polite"});
    return el("div", {}, el("p", {}, t("Travail", "Job"), " · ", id), can("O15") &&
      button(t("Consulter l’état du travail", "Check job status"), async () => {
        let job;
        try {
          ({job} = await api("O15", {id}));
        } catch (error) {
          if (error.status !== 503) throw error;
          receipt.replaceChildren(empty(t("Le suivi détaillé du travail est indisponible.",
            "Detailed job status is unavailable.")));
          return;
        }
        receipt.replaceChildren(facts([[t("État", "Status"), word(job.status)],
          [t("Arrêt demandé", "Stop requested"), job.stopRequested && date(job.stopRequested.at)],
          [t("Tentatives", "Attempts"), typeof job.attempts === "number" ? job.attempts : job.attempts?.length],
          [t("Résultat", "Result"), job.result?.reviewId ? reviewLink(job.result.reviewId) : null]]),
          job.result?.items && batchResults(job.result.items));
      }, true), receipt);
  }

  function challengeForm(decision, challengeId) {
    const reason = textBox();
    const evidence = textBox(false);
    const requestedReview = textBox(false);
    const receipt = el("div", {"aria-live": "polite", tabindex: "-1"});
    const editor = form(t("Déposer une contestation", "Submit challenge"), [
      field(reasonLabel, reason), field(t("Identifiants des preuves (séparés par des espaces)",
        "Evidence IDs (space separated)"), evidence),
      field(t("Vérification demandée (facultative)", "Requested review (optional)"), requestedReview)
    ], async () => {
      const result = await api("D10", {id: decision.id, reason: needText(reason),
        evidence: ids(evidence.value), requestedReview: requestedReview.value.trim()});
      editor.remove();
      receipt.append(facts([[t("Contestation", "Challenge"), result.id], [t("État", "Status"), word(result.status)],
        [t("File", "Queue"), result.queue === "adjudication" ? t("Réexamen", "Adjudication") : result.queue]]));
      if (challengeId && !challengeId.value) challengeId.value = result.id;
      receipt.focus();
    });
    return section(t("Contestation", "Challenge"), editor, receipt);
  }

  function reopenForm(decision, data, challengeId) {
    const dependencyKind = select(["evidence","edition","assertion","guide","policy","model"]);
    const dependencyValue = input({maxlength:256});
    const impact = el("div", {"aria-live":"polite"});
    let preview;
    for (const control of [dependencyKind, dependencyValue]) control.addEventListener("input", () => {
      preview = null;
      impact.replaceChildren();
    });
    const checkDependency = button(t("Vérifier la dépendance","Check dependency"), async () => {
      const dependency = {kind:dependencyKind.value, value:needText(dependencyValue)};
      const result = await api("D03", {id:decision.reviewId, dependencyKind:dependency.kind, dependencyValue:dependency.value});
      const analysis = result.dependencyAnalysis;
      impact.replaceChildren(facts([[t("Décisions concernées","Affected decisions"), analysis.eligible.length],
        [t("À examiner","Uncertain"), analysis.uncertain.length]]),
        list(analysis.eligible, item=>decisionLink(item.decisionId), t("Aucune correspondance.","No match.")));
      preview = analysis.eligible.some(item => item.decisionId === decision.id)
        ? {dependency, dependencyDigest:result.dependencyDigest} : null;
    });
    const scope = el("select", {}, el("option", {value: "comparison"}, t("Comparer", "Compare")),
      el("option", {value: "replacement"}, t("Permettre un remplacement", "Allow replacement")));
    const reason = textBox();
    const sampleId = idInput();
    sampleId.value = params.get("sample") ?? "";
    const work = el("div", {"aria-live": "polite", tabindex: "-1"});
    let priorRequest;
    let requestId;
    const editor = form(t("Ouvrir le réexamen", "Open reassessment"), [
      field(t("Périmètre", "Scope"), scope), field(reasonLabel, reason),
      field(t("Contestation associée (facultative)", "Related challenge (optional)"), challengeId),
      field(t("Échantillon associé (facultatif)", "Related sample (optional)"), sampleId)
    ], async () => {
      if (dependencyValue.value.trim() && !preview) throw Error(t("Vérifiez que la dépendance concerne cette décision.",
        "Check that this dependency affects this decision."));
      const request = {id: decision.id, revision: data.currentSubjectRevision, ...preview,
        configurationRevision: data.currentSettings.revision, reason: needText(reason), scope: scope.value,
        challengeId: challengeId.value || undefined, sampleId: sampleId.value || undefined};
      const binding = JSON.stringify(request);
      if (priorRequest !== binding) {
        priorRequest = binding;
        requestId = crypto.randomUUID();
      }
      const result = await api("D11", {...request, requestId});
      editor.remove();
      work.append(facts([[t("Nouveau dossier", "New review"), reviewLink(result.review.id)],
        [t("Décision effective", "Effective decision"), decisionLink(result.effectiveDecisionId)],
        [t("État du travail", "Job status"), word(result.job.status)]]), jobStatus(result.job.id));
      work.focus();
    });
    return section(t("Réexaminer avec les paramètres actuels", "Reassess with current settings"),
      facts([[t("Révision actuelle du sujet", "Current subject revision"), data.currentSubjectRevision],
        [t("Décision effective", "Effective decision"), decisionLink(data.effectiveDecisionId)],
        [t("Coût estimé", "Estimated cost"), t("Inconnu", "Unknown")]]),
      disclosure(t("Paramètres actuels", "Current settings"), settingsFacts(data.currentSettings)),
      disclosure(t("Par dépendance","By dependency"), field(t("Type","Type"),dependencyKind),
        field(t("Référence","Reference"),dependencyValue),checkDependency,impact),
      editor, work);
  }

  function effectPanel(decision, initial, controlling, effective) {
    const area = el("div", {"aria-live": "polite"});
    function renderEffects(items) {
      area.replaceChildren(...items.map(item => {
        const card = el("article", {}, el("h3", {}, word(item.target)),
          facts([[t("État", "Status"), word(item.status)], [t("Révision du sujet", "Subject revision"), item.subjectRevision],
            [t("Tentatives", "Attempts"), item.attempts], [t("Erreur", "Error"), item.error],
            [t("Effet précédent", "Previous effect decision"), item.previousEffectiveDecisionId ?
              decisionLink(item.previousEffectiveDecisionId) : null]]));
        if (item.status === "failed" && item.target === "wiki" && can("D15") &&
            controlling === decision.id && effective === decision.id) {
          const reason = textBox();
          const retry = form(t("Remettre cet effet en file", "Requeue this effect"), [field(reasonLabel, reason)], async () => {
            const updated = await api("D15", {id: decision.id, receiptId: item.id, revision: item.revision, reason: needText(reason)});
            renderEffects(items.map(entry => entry.id === updated.id ? updated : entry));
            notice(t("Effet remis en file.", "Effect requeued."));
            area.focus();
          });
          card.append(retry);
        }
        return card;
      }));
      if (!items.length) area.append(empty(t("Aucun effet pour cette sélection.", "No effects for this selection.")));
    }
    area.setAttribute("tabindex", "-1");
    renderEffects(initial);
    const target = select(["subject", "wiki"], t("Toutes les cibles", "All targets"));
    return section(t("Effets et suivi", "Effects and follow-up"), can("D14") &&
      form(t("Actualiser les effets", "Refresh effects"), [field(t("Cible", "Target"), target)], async () => {
        const result = await api("D14", {id: decision.id, target: target.value || undefined});
        renderEffects(result.items);
      }), area);
  }

  async function decisionView(id, update = false) {
    const current = await api("D09", {id});
    const {decision, controllingDecisionId, effectiveDecisionId} = current;
    const focused = decision.id === controllingDecisionId;
    const canApply = focused && decision.status === "recorded" && can("D13") && can(decision.recordAction) &&
      (!decision.batch || can("D19")) && actor?.id === decision.authority?.id;
    const information = [
      link("/admin/decisions", t("Historique des décisions", "Decision history")),
      section(t("Décision et versions", "Decision and revisions"),
        facts([[t("Verdict", "Outcome"), word(decision.outcome)], [t("État", "Status"), word(decision.status)],
          [t("Sujet", "Subject"), subjectLink(decision)], [t("Révision décidée", "Decided revision"), decision.subjectRevision],
          [t("Dossier et révision", "Review and revision"), [reviewLink(decision.reviewId), " · r" + decision.reviewRevision]],
          [t("Révision appliquée", "Applied revision"), current.appliedRevision ?? none],
          [t("Décision de référence", "Controlling decision"), decisionLink(controllingDecisionId)],
          [t("Décision effective", "Effective decision"), decisionLink(effectiveDecisionId)],
          [t("Précédente", "Predecessor"), decisionLink(decision.predecessorId)],
          [t("Suivante", "Successor"), decisionLink(decision.successorId)],
          [t("Décideur", "Validator"), decision.authority?.id],
          [t("Type de décideur", "Validator type"), word(decision.authority?.kind)],
          [t("Protection humaine", "Human protection"), decision.protected ? t("Oui", "Yes") : t("Non", "No")],
          [t("Autorisation", "Grant"), decision.authority?.grantId],
          [t("Date de décision", "Decision date"), date(decision.recordedAt)],
          [t("Date de prise d’effet", "Effective time"), date(decision.effectiveAt)],
          [t("Date d’application", "Application date"), decision.appliedAt != null ? date(decision.appliedAt) : null],
          [reasonLabel, decision.reason]])),
      section(t("Évaluations", "Assessments"), el("div", {class: "grid"},
        decision.predecessorId && assessment(t("Précédente", "Previous"), current.previousAssessment),
        assessment(t("À la révision retenue", "At the selected revision"), current.assessment)))
    ];
    if (canApply) {
      information.push(section(t("Appliquer", "Apply"), decision.effectiveAt > now()
        ? empty(t("La date de prise d’effet n’est pas encore atteinte.", "The effective time has not arrived."))
        : button(t("Appliquer cette décision", "Apply this decision"), async () => {
          await api("D13", {id, decisionId: decision.id, revision: decision.subjectRevision});
          await decisionView(id, true);
          notice(t("Décision appliquée.", "Decision applied."));
        })));
    }
    information.push(effectPanel(decision, current.effects, controllingDecisionId, effectiveDecisionId));
    const resultImpact = decision.kind === "result" && can("A12");
    if (resultImpact || current.article) {
      const impact = el("div", {"aria-live":"polite"});
      information.push(section(t("Impact","Impact"),
        button(t("Examiner les dépendances","Inspect dependencies"), async () => {
          const result = resultImpact ? await api("A12",{id:decision.subjectId,revision:current.currentSubjectRevision})
            : await api("R10",{...current.article,lang});
          impact.replaceChildren(facts(resultImpact
            ? [[t("Affirmations","Claims"),result.claims.length],[t("Propositions","Proposals"),result.proposals?.length]]
            : [[t("Vues concernées","Affected views"),result.views.length],
               [t("Couverture","Coverage"),result.impactIncomplete?t("Partielle","Partial"):t("Complète","Complete")]]),
            detail(result));
        }),impact));
    }
    const challengeId = idInput();
    if (can("D10")) information.push(challengeForm(decision, challengeId));
    if (focused && can("D11") && actor?.kind === "human") {
      const container = section(t("Réexaminer", "Reassess"));
      if (can("D03")) {
        container.append(button(t("Vérifier la révision et les paramètres", "Check revision and settings"), async () => {
          const data = await api("D03", {id: decision.reviewId});
          if (data.controllingDecisionId !== id || !data.canReopen) {
            throw Error(t("Le réexamen n’est plus disponible pour cette décision.",
              "Reassessment is no longer available for this decision."));
          }
          const editor = reopenForm(decision, data, challengeId);
          container.replaceWith(editor);
          editor.setAttribute("tabindex", "-1");
          editor.focus();
        }, true));
      } else {
        container.append(empty(t("La lecture du dossier est nécessaire pour confirmer la révision et les paramètres.",
          "Review access is required to confirm the revision and settings.")));
      }
      information.push(container);
    }
    if (update) renderFocus(...information);
    else root.append(...information);
  }

  function batchResults(items) {
    return list(items, item => [
      word(item.kind) + " · " + item.subjectId + " · " + word(item.status),
      item.reason && el("p", {}, item.reason), item.decisionId && el("p", {}, decisionLink(item.decisionId))
    ], t("Aucun résultat individuel.", "No individual results."));
  }

  function batchView() {
    const reviewId = idInput(true);
    reviewId.value = params.get("review") ?? "";
    const outcome = select(outcomes.filter(item => item !== "exclude" || actor?.kind === "human"),
      t("Choisir un verdict", "Choose an outcome"));
    outcome.required = true;
    const selected = el("div", {"aria-live": "polite"});
    const previewArea = el("div", {"aria-live": "polite", tabindex: "-1"});
    const candidates = new Map();
    const limit = input({type: "number", min: 1, max: 50, value: 10, required: true});
    let generation = 0;
    function clearPreview() {
      generation++;
      previewArea.replaceChildren();
    }
    function showItems() {
      selected.replaceChildren(list([...candidates], ([key, item]) => [
        el("p", {}, word(item.kind) + " · " + item.subjectId + " · r" + item.revision + " · " + word(item.outcome)),
        reviewLink(item.reviewId), " · r" + item.reviewRevision, " ",
        button(t("Retirer", "Remove"), event => {
          const parent = event.currentTarget.closest("li");
          const next = parent.nextElementSibling?.querySelector("button") ||
            parent.previousElementSibling?.querySelector("button") || reviewId;
          candidates.delete(key);
          clearPreview();
          parent.remove();
          if (!candidates.size) showItems();
          next.focus();
        }, true)
      ], t("Aucun dossier sélectionné.", "No reviews selected.")));
    }
    const add = form(t("Ajouter la révision du dossier", "Add review revision"), [
      field(t("Identifiant du dossier évalué", "Assessed review ID"), reviewId), field(t("Verdict", "Outcome"), outcome)
    ], async () => {
      const choice = outcome.value;
      const data = await api("D03", {id: reviewId.value});
      const {review} = data;
      if (!data.assessmentCurrent || review.assessment?.recommendation === "abstain" ||
          review.subjectRevision !== data.currentSubjectRevision) {
        throw Error(t("Ce dossier n’a pas d’évaluation exploitable à la révision actuelle.",
          "This review has no usable assessment at the current revision."));
      }
      const key = review.kind + "/" + review.subjectId;
      if (candidates.has(key)) throw Error(t("Ce sujet figure déjà dans le lot.", "This subject is already in the batch."));
      if (candidates.size >= 50) throw Error(t("Le lot est limité à 50 sujets.", "A batch is limited to 50 subjects."));
      candidates.set(key, decisionSpec(review, choice));
      clearPreview();
      showItems();
      reviewId.value = "";
      reviewId.focus();
    });
    const preview = form(t("Prévisualiser le lot", "Preview batch"), [field(t("Limite du lot", "Batch limit"), limit)], async () => {
      clearPreview();
      const version = generation;
      const items = [...candidates.values()];
      if (!items.length || items.length > Number(limit.value)) {
        throw Error(t("Sélectionnez au moins un dossier dans la limite indiquée.",
          "Select at least one review within the batch limit."));
      }
      const result = await api("D18", {rule: "independent-items-v1", limit: Number(limit.value), items});
      if (version !== generation) return;
      const rows = result.eligible.map(item => {
        const choose = check(word(item.kind) + " · " + item.subjectId + " · r" + item.subjectRevision + " · " + word(item.outcome));
        const reason = textBox(false);
        reason.disabled = true;
        choose.control.addEventListener("change", () => {
          reason.disabled = !choose.control.checked;
          reason.required = choose.control.checked;
        });
        return {item, choose, reason, node: el("fieldset", {},
          el("legend", {}, item.subjectId), choose.node, field(reasonLabel, reason),
          el("p", {}, t("Expiration", "Expiry"), " · ", date(item.expiresAt)),
          item.predecessorId && el("p", {}, t("Décision à remplacer", "Decision to replace"), " · ", decisionLink(item.predecessorId)))};
      });
      const excluded = result.excluded.map(item => ({...item, status: "refused"}));
      previewArea.append(el("h3", {}, t("Dossiers exclus de l’aperçu", "Excluded from preview")),
        batchResults(excluded), el("h3", {}, t("Dossiers admissibles", "Eligible reviews")),
        disclosure(t("Données de l’aperçu", "Preview details"), detail({id: result.id, digest: result.digest, rule: result.rule})));
      if (!rows.length) {
        previewArea.append(empty(t("Aucun dossier admissible.", "No eligible reviews.")));
        return;
      }
      previewArea.append(form(t("Enregistrer les décisions sélectionnées", "Record selected decisions"),
        rows.map(row => row.node), async () => {
          const chosen = rows.filter(row => row.choose.control.checked).map(({item, reason}) => ({
            kind: item.kind, subjectId: item.subjectId, reason: needText(reason)
          }));
          if (!chosen.length) throw Error(t("Cochez au moins un dossier admissible.", "Select at least one eligible review."));
          const job = await api("D19", {batchId: result.id, digest: result.digest, items: chosen});
          const receipt = section(t("Résultat du lot", "Batch result"), batchResults(job.result.items), jobStatus(job.id));
          if (version === generation) {
            previewArea.replaceChildren(receipt);
            previewArea.focus();
          } else {
            root.append(receipt);
          }
        }));
    });
    limit.addEventListener("input", clearPreview);
    showItems();
    root.append(section(t("Composer le lot", "Build batch"), add, selected, preview), previewArea);
  }

  async function samplesView() {
    const sampleId = idInput(true);
    sampleId.value = params.get("sample") ?? "";
    const area = el("div", {"aria-live": "polite"});
    const percent = new Intl.NumberFormat(lang, {style: "percent", maximumFractionDigits: 1});
    const rate = value => value == null ? unknown : percent.format(value);
    function show(receipt) {
      const {sample} = receipt;
      area.replaceChildren(section(t("Échantillon figé", "Frozen sample"),
        facts([[t("Identifiant", "ID"), sample.id],
          [t("Période", "Period"), date(sample.from) + " → " + date(sample.to)],
          [t("État", "Status"), word(sample.status)], [t("Tirage", "Seed"), sample.seed],
          [t("Population hors classement", "Unclassifiable population"), sample.unclassifiable.length],
          [t("Revues terminées", "Completed reviews"), receipt.completed],
          [t("Corrections", "Corrections"), receipt.corrections],
          [t("Taux parmi les revues terminées", "Rate among completed reviews"), rate(receipt.correctionRate)],
          [t("Estimation pondérée dans la population", "Weighted population estimate"), rate(receipt.populationCorrectionRate)],
          [t("Durée écoulée (secondes)", "Elapsed time (seconds)"), receipt.elapsedSeconds]]),
        el("h3", {}, t("Couverture par verdict", "Coverage by outcome")),
        list(sample.stratumOrder, key => [
          el("strong", {}, word(key)), facts([[t("Population", "Population"), sample.population[key].length],
            [t("Sélectionnées", "Selected"), receipt.coverage[key] ?? 0],
            [t("Revues terminées", "Completed reviews"), receipt.completedByStratum[key] ?? 0],
            [t("Désaccords", "Disagreements"), receipt.disagreementsByStratum[key] ?? 0]])
        ], t("Aucune strate classée.", "No classified strata.")),
        disclosure(t("Désaccords par type d’évaluateur", "Disagreements by reviewer type"),
          facts(Object.entries(receipt.disagreementsByActorKind).map(([key, count]) => [word(key), count]))),
        el("h3", {}, t("Décisions sélectionnées", "Selected decisions")),
        list(sample.selection, item => [
          can("D09") ? link(decisionUrl(item.id) + "?sample=" + encodeURIComponent(sample.id), item.id) : item.id,
          " · " + word(item.stratum), el("p", {}, item.reason)
        ], t("Aucune décision sélectionnée.", "No decisions selected.")),
        el("h3", {}, t("Revues en attente", "Pending reviews")),
        list(receipt.unresolved, decisionLink, t("Aucune revue en attente.", "No pending reviews."))));
    }
    const showForm = can("D17") && form(t("Consulter l’échantillon", "Open sample"),
      [field(t("Identifiant de l’échantillon", "Sample ID"), sampleId)], async () => {
        show(await api("D17", {id: sampleId.value}));
      });
    if (can("D16")) {
      const kind = select(kinds, t("Tous", "All"));
      const from = input({type: "datetime-local", required: true});
      const to = input({type: "datetime-local", required: true});
      const size = input({type: "number", min: 1, max: 200, value: 20, required: true});
      const seed = input({required: true, maxlength: 128});
      const decisionIds = textBox(false);
      root.append(section(t("Figer un échantillon", "Freeze a sample"), form(t("Créer l’échantillon", "Create sample"), [
        field(t("Type de sujet", "Subject type"), kind), field(t("Depuis", "From"), from),
        field(t("Jusqu’au (exclu)", "Until (exclusive)"), to), field(t("Taille", "Size"), size),
        field(t("Graine du tirage", "Sampling seed"), seed),
        field(t("Limiter à ces identifiants de décision (séparés par des espaces)",
          "Limit to these decision IDs (space separated)"), decisionIds)
      ], async () => {
        const start = seconds(from.value);
        const end = seconds(to.value);
        if (start < 0 || start >= end) throw Error(t("Vérifiez la période.", "Check the date range."));
        const population = ids(decisionIds.value);
        const sample = await api("D16", {kind: kind.value || undefined, from: start, to: end,
          size: Number(size.value), seed: needText(seed), decisionIds: population.length ? population : undefined});
        sampleId.value = sample.id;
        area.replaceChildren(el("p", {}, t("Échantillon figé", "Sample frozen"), " · ", sample.id));
        if (can("D17")) show(await api("D17", {id: sample.id}));
      })));
    }
    root.append(showForm, area);
    if (showForm && sampleId.value && sampleId.checkValidity()) show(await api("D17", {id: sampleId.value}));
  }

  switch (view.path) {
    case "/admin/reviews":
      return can("D01") ? reviewQueue() : denied();
    case "/admin/reviews/{id}":
      return can("D03") ? reviewWorkspace(path.id) : denied();
    case "/admin/decisions":
      return can("D08") ? decisionHistory() : denied();
    case "/admin/decisions/{id}":
      return can("D09") ? decisionView(path.id) : denied();
    case "/admin/batches":
      return can("D03") && can("D18") && can("D19") ? batchView() : denied();
    case "/admin/samples":
      return can("D16") || can("D17") ? samplesView() : denied();
  }
}
