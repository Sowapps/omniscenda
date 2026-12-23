const identifier = /^[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,127}$/;
const pathPart = value => identifier.test(value ?? "") ? encodeURIComponent(value) : null;
const jobStates = ["queued", "running", "stopped", "failed", "completed"];
const founderOnly = new Set(["O02", "O03", "O04", "O05", "O07", "O08", "O11", "A25", "G02", "G03"]);
const selectors = ["kind", "operation", "status", "provider", "planId"];
const editorialRoles = ["author", "verifier", "reviewer", "validator"];
const hex = bytes => Array.from(bytes, byte => byte.toString(16).padStart(2, "0")).join("");

function screens(ui) {
  const {root, path, actor, domain, lang, t, el, link, api, button, detail, notice, report} = ui;
  const can = id => !!ui.operations[id] && (founderOnly.has(id) ? !!actor?.founder
    : !!(actor?.founder || actor?.actions?.includes(id)));
  const labels = {
    id:t("Identifiant", "ID"), kind:t("Type", "Type"), status:t("État", "Status"),
    provider:t("Fournisseur", "Provider"), planId:t("Programme", "Programme"),
    operation:t("Opération", "Operation"), domain:t("Domaine", "Domain"),
    action:t("Action", "Action"), actor:t("Personne ou agent", "Actor"), result:t("Résultat", "Result"),
    reason:t("Motif", "Reason"), revision:t("Révision", "Revision"), version:t("Version", "Version"),
    scope:t("Périmètre", "Scope"), expires:t("Expiration", "Expiry"),
    authority:t("Autorité", "Authority"), effectiveAt:t("Prise d’effet", "Effective time"),
    updated:t("Mise à jour", "Updated"), controller:t("Responsable", "Controller"),
    editorialRole:t("Rôle éditorial", "Editorial role"),
    author:t("Auteur", "Author"), verifier:t("Vérificateur", "Verifier"),
    reviewer:t("Relecteur", "Reviewer"), validator:t("Validateur", "Validator"),
    identityRef:t("Référence d’identité vérifiée", "Verified identity reference"),
    principal:t("Compte bénéficiaire", "Recipient account"), ceiling:t("Plafond", "Ceiling"),
    owner:t("Propriétaire", "Owner"), outcome:t("Issue", "Outcome"), at:t("Date", "Time"),
    progress:t("Avancement", "Progress"), unit:t("Unité", "Unit"),
    from:t("À partir de", "From"), to:t("Avant", "Before"), until:t("Avant", "Before"),
    active:t("Actif", "Active"), suspended:t("Suspendu", "Suspended"), expired:t("Expiré", "Expired"),
    scheduled:t("Programmé", "Scheduled"), revoked:t("Révoqué", "Revoked"),
    queued:t("En attente", "Queued"), running:t("En cours", "Running"), stopped:t("Arrêté", "Stopped"),
    failed:t("Échec", "Failed"), completed:t("Terminé", "Completed"),
    human:t("Personne", "Person"), agent:t("Agent", "Agent"), service:t("Service", "Service"),
    acquisition:t("Acquisition", "Acquisition"), import:t("Import", "Import"),
    ready:t("Disponible", "Ready"), unavailable:t("Indisponible", "Unavailable"), unknown:t("Inconnu", "Unknown"),
    allow:t("Autoriser", "Allow"), hold:t("Mettre en attente", "Hold"), deny:t("Refuser", "Deny"),
    unread:t("Non lues", "Unread"), acknowledged:t("Accusé enregistré", "Acknowledged"),
    startsAt:t("Début de fenêtre", "Window start"), endsAt:t("Fin de fenêtre", "Window end"),
    observedAt:t("Date de l’observation", "Observation time"), refreshAt:t("Actualiser avant", "Refresh by"),
    protected:t("Réserve protégée", "Protected reserve"), remaining:t("Solde observé", "Observed balance"),
    reviewRef:t("Référence du réexamen", "Review reference"),
    suspensionId:t("Identifiant de suspension", "Suspension ID")
  };
  const label = key => Object.hasOwn(labels, key) ? labels[key] : key;
  const empty = () => el("p", {class:"muted"}, t("Aucun résultat.", "No results."));
  const closed = () => el("p", {class:"muted"}, t("Action ou lecture indisponible pour ce compte dans ce domaine.",
    "This account cannot perform this action or read in this domain."));
  const date = value => Number.isSafeInteger(value) && value <= 8640000000000
    ? new Intl.DateTimeFormat(lang, {dateStyle:"medium", timeStyle:"medium"}).format(new Date(value * 1000))
    : t("Non renseigné", "Not recorded");
  const val = value => value == null ? "—" : String(value);
  const localTime = value => {
    if (!Number.isSafeInteger(value) || value > 8640000000000) return "";
    const local = new Date(value * 1000);
    local.setMinutes(local.getMinutes() - local.getTimezoneOffset());
    return local.toISOString().slice(0, 19);
  };
  const enumText = value => value == null ? "—" : label(value);
  const definition = entries => el("dl", {class:"properties"}, entries.filter(([, value]) => value != null)
    .map(([name, value]) => el("div", {}, el("dt", {}, name),
      el("dd", {}, typeof value === "number" ? val(value) : value))));
  const fields = (row, keys) => definition(keys.map(key => [label(key), row[key] == null ? null : val(row[key])]));
  const section = (name, ...children) => el("section", {class:"panel"}, el("h2", {}, name), children);
  const fold = (name, ...children) => el("details", {}, el("summary", {}, name), children);
  const formatRoutes = {
    review:"/admin/reviews/", decision:"/admin/decisions/", request:"/requests/", proposal:"/contribute/",
    plan:"/admin/acquisitions/", result:"/admin/results/", policy:"/admin/policies/"
  };
  function ref(kind, id, text = id) {
    const part = pathPart(id);
    return part && Object.hasOwn(formatRoutes, kind) ? link(formatRoutes[kind] + part, text) : val(text);
  }
  const route = (url, name) => link(url, name);

  function input(key, options = {}) {
    const {type = "text", values, required, value, title = label(key), ...attrs} = options;
    let node;
    if (values) {
      node = el("select", {required, ...attrs},
        values.map(item => {
          const [id, name] = Array.isArray(item) ? item : [item, label(item)];
          return el("option", {value:id, selected:id === (value ?? values[0])}, name);
        }));
    } else {
      node = el(type === "textarea" ? "textarea" : "input", {
        type:type === "textarea" ? undefined : type, required, value:type === "textarea" ? undefined : value,
        maxlength:type === "text" ? 128 : undefined,
        step:type === "datetime-local" ? 1 : type === "number" ? 1 : undefined, ...attrs
      }, type === "textarea" ? value : null);
    }
    const caption = type === "datetime-local" ? title + t(" (heure locale)", " (local time)") : title;
    return {node, label:el("label", {}, caption, node), read() {
      const raw = node.value.trim();
      if (!raw) {
        if (required) throw Error(t("Renseignez le champ requis ", "Complete the required field ") + title);
        return undefined;
      }
      if (attrs.pattern && !identifier.test(raw)) {
        throw Error(t("Identifiant invalide pour ", "Invalid identifier for ") + title);
      }
      if (type === "datetime-local") {
        const seconds = Date.parse(raw) / 1000;
        if (!Number.isSafeInteger(seconds) || seconds < 0) throw Error(t("Date invalide.", "Invalid date."));
        return seconds;
      }
      if (type === "number") {
        const number = Number(raw);
        if (!Number.isSafeInteger(number) || number < (attrs.min ?? 0) || number > (attrs.max ?? Number.MAX_SAFE_INTEGER)) {
          throw Error(t("Entier hors limites.", "Integer outside allowed range."));
        }
        return number;
      }
      return raw;
    }};
  }

  const refInput = (key, options = {}) => input(key, {pattern:"[a-zA-Z0-9][a-zA-Z0-9_.:\\-]{0,127}", ...options});
  const timeInput = (key, options = {}) => input(key, {type:"datetime-local", ...options});
  const intInput = (key, options = {}) => input(key, {type:"number", min:0, max:Number.MAX_SAFE_INTEGER, ...options});
  const reasonInput = (max = 4096) => input("reason", {type:"textarea", maxlength:max, required:true});
  const values = inputs => Object.fromEntries(Object.entries(inputs).flatMap(([key, field]) => {
    const value = field.read();
    return value === undefined ? [] : [[key, value]];
  }));
  function idList(field) {
    const items = (field.read() ?? "").split(/[\s,]+/).filter(Boolean);
    if (!items.length || items.length > 100 || new Set(items).size !== items.length || items.some(id => !identifier.test(id))) {
      throw Error(t("Saisissez des identifiants distincts, séparés par des virgules.",
        "Enter distinct identifiers separated by commas."));
    }
    return items;
  }
  const grid = inputs => el("div", {class:"grid"}, Object.values(inputs).map(field => field.label));
  const options = (key, list, any = t("Tous", "All")) => input(key, {values:[["", any], ...list]});

  function fail(error) {
    if (error.status === 401) return report(error);
    const messages = {
      403:t("Accès refusé pour ce compte ou ce domaine.", "Access denied for this account or domain."),
      404:t("Enregistrement indisponible dans ce domaine.", "Record unavailable in this domain."),
      409:t("Conflit. Vérifiez la révision, l’état actuel et les conditions de l’action avant de réessayer.",
        "Conflict. Check the revision, current state and action requirements before retrying."),
      503:t("Service indisponible. Réessayez quand il est rétabli.", "Service unavailable. Try again when it recovers.")
    };
    report(messages[error.status] ? Error(messages[error.status]) : error);
  }
  function form(name, body, submit) {
    const control = el("button", {type:"submit"}, name);
    const node = el("form", {}, body, control);
    node.addEventListener("submit", async event => {
      event.preventDefault();
      if (control.disabled) return;
      control.disabled = true;
      notice();
      try { await submit(); } catch (error) { fail(error); }
      finally { control.disabled = false; }
    });
    return node;
  }
  function action(op, name, inputs, payload, output, renderResult, context) {
    const editor = form(name, [context, grid(inputs)], async () => {
      const response = await api(op, {...values(inputs), ...payload});
      output.replaceChildren(renderResult(response));
      editor.remove();
      output.focus();
      notice(t("Action enregistrée.", "Action recorded."));
    });
    return editor;
  }
  const receipt = () => el("div", {tabindex:"-1"});

  function paged(host, op, filters, draw, searchTitle = t("Filtrer", "Filter"), initialQuery = {}) {
    if (!can(op)) {
      host.append(closed());
      return async () => {};
    }
    const results = el("div", {"aria-live":"polite", tabindex:"-1"});
    let query = initialQuery;
    let next;
    let request = 0;
    const pager = button(t("Page suivante", "Next page"), async () => {
      try { await load(query, next); } catch (error) { fail(error); }
    }, true);
    pager.hidden = true;
    const reload = async () => load(query);
    async function load(input, cursor) {
      const sequence = ++request;
      const previous = pager.hidden;
      pager.hidden = true;
      results.setAttribute("aria-busy", "true");
      try {
        const page = await api(op, {...input, ...(cursor == null ? {} : {cursor})});
        if (sequence !== request) return;
        query = input;
        next = page.next;
        results.replaceChildren(...(page.items.length ? page.items.map(draw) : [empty()]));
        pager.hidden = next == null;
        if (cursor != null) results.focus();
      } catch (error) {
        if (sequence !== request) return;
        pager.hidden = previous;
        throw error;
      } finally {
        if (sequence === request) results.setAttribute("aria-busy", "false");
      }
    }
    if (filters) host.append(form(searchTitle, grid(filters), () => load(values(filters))));
    host.append(results, pager);
    return reload;
  }

  async function independent(...work) {
    await Promise.all(work.map(async run => {
      try { await run(); } catch (error) { fail(error); }
    }));
  }

  function identity() {
    const domainSwitch = refInput("domain", {required:true, value:domain});
    return section(t("Session et domaine", "Session and domain"),
      definition([
        [label("actor"), actor?.id], [label("kind"), enumText(actor?.kind)], [label("controller"), actor?.controller],
        [label("domain"), domain], [label("expires"), actor?.expires != null ? date(actor.expires)
          : t("Aucune échéance de compte indiquée", "No account expiry reported")],
        [label("authority"), actor?.founder ? t("Fondateur", "Founder") : t("Droits du domaine", "Domain permissions")]
      ]),
      form(t("Changer de domaine", "Switch domain"), domainSwitch.label, async () => {
        const url = new URL("/admin/", location.origin);
        url.searchParams.set("lang", lang);
        url.searchParams.set("domain", domainSwitch.read());
        location.assign(url.href);
      }),
      actor?.actions?.length ? fold(t("Opérations autorisées", "Allowed operations"),
        el("ul", {}, actor.actions.map(op => el("li", {}, operationName(op), " · ", op,
          actor.ceilings?.[op] == null ? "" : " · " + label("ceiling") + " " + actor.ceilings[op])))) : null);
  }

  function operationName(id) {
    if (!Object.hasOwn(ui.operations, id)) return id;
    const [fr, en] = operationLabels[id] ?? [];
    return fr ? t(fr, en) : ui.operations[id].command;
  }

  function policyLink() {
    const field = refInput("id", {required:true, title:t("Identifiant de la règle", "Policy ID")});
    return section(t("Règles et versions", "Policies and versions"),
      form(t("Ouvrir la règle", "Open policy"), field.label, async () => {
        location.assign(link("/admin/policies/" + encodeURIComponent(field.read()), "").href);
      }));
  }

  async function overview() {
    root.append(identity());
    const metrics = section(t("Activité et coûts observés", "Activity and observed costs"));
    const reviews = section(t("Dossiers à relire", "Review cases"));
    const notices = section(t("Mes notifications", "My notices"));
    if (can("O09") || can("O10") || can("O11")) root.append(policyLink());
    root.append(metrics, reviews, notices);

    async function showMetrics() {
      if (!can("O13")) return metrics.append(closed());
      const query = {from:timeInput("from"), to:timeInput("to"), planId:refInput("planId"), provider:refInput("provider")};
      const result = el("div", {"aria-live":"polite"});
      async function load() {
        const data = await api("O13", values(query));
        const funnel = {plan:t("Programmes", "Plans"), job:t("Travaux", "Jobs"),
          result:t("Résultats", "Results"), proposal:t("Propositions", "Proposals"),
          review:t("Relectures", "Reviews"), decision:t("Décisions", "Decisions")};
        result.replaceChildren(definition([
          [t("Éléments par type", "Records by type"), el("ul", {}, Object.entries(data.funnel)
            .map(([key, count]) => el("li", {}, funnel[key] ?? key, " · ", val(count))))],
          [t("Décisions renversées", "Decision reversals"), data.reversals],
          [t("Couverture par état", "Coverage by status"), Object.keys(data.coverage).length
            ? el("ul", {}, Object.entries(data.coverage)
            .map(([key, count]) => el("li", {}, label(key), " · ", val(count))))
            : t("Aucune donnée de couverture", "No coverage data")],
          [t("Événements", "Events"), data.traffic ? data.traffic.events : t("Inconnu pour ce filtre", "Unknown for this filter")],
          [t("Latence moyenne (ms)", "Mean latency (ms)"), data.traffic?.meanLatencyMs],
          [t("Latence maximale (ms)", "Maximum latency (ms)"), data.traffic?.maxLatencyMs],
          [t("Refus", "Refusals"), data.traffic?.refusals], [t("Échecs", "Failures"), data.traffic?.failures],
          [t("Sous-totaux observés", "Observed subtotals"), Object.keys(data.cost.observedByUnit).length
            ? el("ul", {}, Object.entries(data.cost.observedByUnit).map(([unit, amount]) => el("li", {}, val(amount), " ", unit)))
            : t("Aucun montant observé", "No amounts observed")],
          [t("Justificatifs observés", "Observed receipts"), data.cost.observedReceipts],
          [t("Observations absentes", "Missing observations"), data.cost.missingObservations],
          [t("Justificatifs contradictoires", "Conflicting receipts"), data.cost.conflictingReceipts]
        ]), detail(data.states, t("Détail des états", "Status breakdown")));
      }
      metrics.append(form(t("Appliquer la période et les filtres", "Apply period and filters"), grid(query), load), result);
      await load();
    }

    if (can("D01")) reviews.append(route("/admin/reviews", t("Ouvrir la file de relecture", "Open review queue")));
    const listReviews = paged(reviews, "D01", null, ({review, conflicts}) => el("article", {},
      el("h3", {}, ref("review", review.id)), fields(review, ["kind", "status", "revision"]),
      conflicts.length ? el("ul", {}, conflicts.map(conflict => el("li", {}, reviewConflict(conflict)))) : null),
      undefined, {limit:5});
    await independent(showMetrics, listReviews, () => inbox(notices));
  }

  function reviewConflict(key) {
    const conflicts = {
      "stale-subject":t("Sujet modifié", "Subject changed"),
      "shared-author-controller":t("Responsable commun avec l’auteur", "Controller shared with author"),
      "active-assignment":t("Attribution active", "Active assignment"),
      "assessment-current":t("Évaluation actuelle", "Current assessment"),
      "case-closed":t("Dossier clos", "Case closed")
    };
    return Object.hasOwn(conflicts, key) ? conflicts[key] : key;
  }

  async function inbox(host = root) {
    const list = paged(host, "O18", {state:options("status", ["unread", "acknowledged"])}, row => {
      const noticeKinds = {
        "proposal-outcome":[t("Issue d’une proposition", "Proposal outcome"), "proposal"],
        "request-outcome":[t("Issue d’une demande", "Request outcome"), "request"],
        "decision-challenge":[t("Contestation", "Challenge"), "decision"],
        "decision-effect":[t("Effet d’une décision", "Decision effect"), "decision"]
      };
      const [heading, target] = Object.hasOwn(noticeKinds, row.kind) ? noticeKinds[row.kind] : [row.kind ?? row.id, null];
      const item = el("article", {}, el("h3", {}, heading), fields(row, ["id", "revision", "outcome"]),
        row.decisionId ? el("p", {}, ref("decision", row.decisionId)) :
          row.subjectId ? el("p", {}, ref(target, row.subjectId)) : null,
        row.reason || row.ground ? el("p", {}, row.reason || row.ground) : null);
      const state = el("p", {}, row.acknowledgment ? label("acknowledged") : label("unread"));
      item.append(state);
      if (!row.acknowledgment && can("O19")) {
        const ack = button(t("Accuser réception", "Acknowledge receipt"), async () => {
          try {
            const result = await api("O19", {id:row.id, revision:row.revision});
            state.textContent = label("acknowledged") + " · " + date(result.acknowledgment.at);
            ack.remove();
            state.setAttribute("tabindex", "-1");
            state.focus();
          } catch (error) { fail(error); }
        });
        item.append(ack);
      }
      return item;
    });
    await list();
  }

  function accountSummary(row) {
    return definition([
      [label("id"), row.id], [label("identityRef"), row.identityRef], [label("kind"), enumText(row.kind)],
      [label("editorialRole"), row.editorialRole == null ? null : enumText(row.editorialRole)],
      [t("Supervision des programmes", "Programme supervision"), row.supervisor === true ? t("Oui", "Yes") : null],
      [label("controller"), row.controller], [label("domain"), row.domain], [label("status"), enumText(row.status)],
      [label("revision"), row.revision], [label("expires"), row.expires == null
        ? t("Sans échéance", "No expiry") : date(row.expires)]
    ]);
  }

  function register(recovery = null) {
    const supervisor = el("input", {type:"checkbox"});
    const inputs = recovery ? {identityRef:refInput("identityRef", {required:true})} : {
      kind:input("kind", {values:["human", "agent", "service"], required:true}),
      identityRef:refInput("identityRef", {required:true}),
      editorialRole:options("editorialRole", editorialRoles, t("Aucun rôle éditorial", "No editorial role")),
      controller:refInput("controller", {value:""}),
      expires:timeInput("expires")
    };
    let fields;
    if (recovery) {
      fields = grid(inputs);
    } else {
      const {kind, identityRef, editorialRole, controller, expires} = inputs;
      const roleField = el("div", {}, editorialRole.label);
      const supervisorField = el("label", {class:"row"}, supervisor,
        t("Agent de supervision des programmes", "Programme supervisor agent"));
      const serviceHint = el("p", {id:"service-controller-hint", class:"muted"},
        t("Pour un service exécutant, vous pouvez indiquer l’identifiant d’un auteur IA enregistré.",
          "For an execution service, you can enter the ID of a registered AI author."));
      const controllerField = el("div", {}, controller.label, serviceHint);
      const updateFields = () => {
        const isAgent = kind.node.value === "agent";
        supervisorField.hidden = supervisor.disabled = !isAgent;
        if (!isAgent) supervisor.checked = false;
        roleField.hidden = editorialRole.node.disabled = !isAgent || supervisor.checked;
        if (!isAgent) editorialRole.node.value = "";
        controllerField.hidden = controller.node.disabled = isAgent &&
          (supervisor.checked || editorialRole.node.value !== "");
        controller.node.required = !controller.node.disabled && kind.node.value !== "human";
        serviceHint.hidden = kind.node.value !== "service";
        if (serviceHint.hidden) controller.node.removeAttribute("aria-describedby");
        else controller.node.setAttribute("aria-describedby", serviceHint.id);
      };
      kind.node.addEventListener("change", updateFields);
      editorialRole.node.addEventListener("change", updateFields);
      supervisor.addEventListener("change", updateFields);
      updateFields();
      fields = el("div", {class:"grid"}, kind.label, identityRef.label, supervisorField, roleField, controllerField, expires.label);
    }
    const output = receipt();
    const keyField = el("textarea", {readonly:true, spellcheck:"false", autocomplete:"off", rows:2});
    const saved = el("input", {type:"checkbox", required:true});
    const display = el("div", {hidden:true},
      el("p", {}, t("Conservez cette clé dans un coffre sécurisé. Elle disparaît à l’enregistrement ou en quittant la page.",
        "Save this key in a secure vault. It disappears when you register the account or leave the page.")),
      el("label", {}, t("Clé à conserver", "Key to save"), keyField),
      button(t("Copier la clé", "Copy key"), async () => {
        try {
          await navigator.clipboard.writeText(keyField.value);
          notice(t("Clé copiée.", "Key copied."));
        } catch {
          keyField.focus();
          keyField.select();
          notice(t("Copie automatique indisponible. Copiez le texte sélectionné.",
            "Automatic copy unavailable. Copy the selected text."));
        }
      }, true),
      el("label", {class:"row"}, saved, t("J’ai sauvegardé la clé en lieu sûr.", "I saved the key in a secure place.")));
    let fingerprint;
    saved.disabled = true;
    function clearKey() {
      keyField.value = "";
      fingerprint = undefined;
      saved.checked = false;
      saved.disabled = true;
      display.hidden = true;
      generate.hidden = false;
    }
    const generate = button(t("Générer la clé", "Generate key"), async () => {
      if (fingerprint) return;
      if (!globalThis.crypto?.subtle) {
        return notice(t("Ouvrez cette page dans un contexte HTTPS sécurisé.", "Open this page in a secure HTTPS context."), true);
      }
      const key = hex(crypto.getRandomValues(new Uint8Array(32)));
      fingerprint = hex(new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(key))));
      keyField.value = key;
      saved.disabled = false;
      generate.hidden = true;
      display.hidden = false;
      globalThis.addEventListener("pagehide", clearKey, {once:true});
      keyField.focus();
    }, true);
    const submit = recovery ? t("Associer la nouvelle clé", "Bind new key") : t("Enregistrer le compte", "Register account");
    const editor = form(submit, [fields, generate, display], async () => {
      const row = values(Object.fromEntries(Object.entries(inputs).filter(([, field]) => !field.node.disabled)));
      if (recovery) Object.assign(row, {kind:recovery.kind, recoverActor:recovery.id, revision:recovery.revision});
      if (!recovery && supervisor.checked) row.supervisor = true;
      if (!recovery && row.kind !== "human" && !row.editorialRole && !row.supervisor && !row.controller) {
        throw Error(t("Indiquez le responsable du compte.", "Enter the account controller."));
      }
      if ([row.identityRef, row.controller].some(value => /^[a-f0-9]{64}$/i.test(value ?? ""))) {
        throw Error(t("Saisissez une référence de compte ou d’identité.", "Enter an account or identity reference."));
      }
      if (!fingerprint || !saved.checked) {
        throw Error(t("Générez et sauvegardez la clé avant l’enregistrement.", "Generate and save the key before registration."));
      }
      const registered = await api("O03", {...row, fingerprint});
      globalThis.removeEventListener("pagehide", clearKey);
      clearKey();
      editor.remove();
      output.replaceChildren(el("h3", {}, t("Compte enregistré", "Account registered")), accountSummary(registered));
      output.focus();
      notice(t("Compte enregistré.", "Account registered."));
    });
    return section(recovery ? t("Vérifiez l’identité pour rétablir l’accès", "Verify identity to restore access")
      : t("Nouveau compte", "New account"), editor, output);
  }

  const scope = () => input("scope", {values:[[domain, domain], ["*", t("Tous les domaines", "All domains")]], required:true});
  const binding = row => ({id:row.id, revision:row.revision});
  function actorChanges(row) {
    const output = receipt();
    const operation = {suspend:t("Suspendre dans le périmètre choisi", "Suspend in selected scope"),
      restore:t("Rétablir après réexamen", "Restore after review")};
    const scopeNote = el("p", {}, t("Révision actuelle affichée ci-dessus. Une suspension globale ferme aussi les sessions.",
      "The current revision is shown above. A global suspension also ends sessions."));
    const actions = fold(t("Suspension et rétablissement", "Suspension and restoration"));
    function receiptFor(updated) {
      // A receipt can expose the suspension ID even when later account listings cannot.
      actions.remove();
      return el("div", {}, accountSummary(updated), definition([
        [label("scope"), updated.scope], [label("suspensionId"), updated.suspensionId],
        [t("Délégations expirées", "Expired grants"), updated.expiredGrantCount],
        [t("Délégations révoquées", "Revoked grants"), updated.revokedGrantCount]
      ]), updated.affectedAssignments ? assignments(updated.affectedAssignments) : null,
      route("/admin/actors", t("Relire les comptes et leurs révisions", "Reload accounts and revisions")));
    }
    if (can("O04")) {
      actions.append(action("O04", operation.suspend, {scope:scope(), reason:reasonInput()},
        binding(row), output, receiptFor, scopeNote));
    }
    if (can("O05")) {
      actions.append(action("O05", operation.restore, {scope:scope(),
        suspensionId:refInput("suspensionId", {required:true}), reviewRef:refInput("reviewRef", {required:true}),
        reason:reasonInput()}, binding(row), output, receiptFor,
      el("p", {}, t("Reprenez l’identifiant du reçu de suspension correspondant.",
        "Use the ID from the matching suspension receipt."))));
    }
    return [actions, output];
  }

  function assignments(pending) {
    return fold(t("Attributions à revérifier", "Assignments to recheck"),
      pending.items.length ? el("ul", {}, pending.items.map(item => el("li", {},
        item.domain, " · ", item.kind, " · ", item.id))) : empty(),
      pending.truncated ? el("p", {}, t("Liste partielle.", "Partial list.")) : null);
  }

  async function accounts() {
    const list = section(t("Comptes enregistrés", "Registered accounts"));
    if (can("O03")) root.append(register());
    root.append(list);
    const load = paged(list, "O02", {
      kind:options("kind", ["human", "agent", "service"]), scope:refInput("scope"),
      status:options("status", ["active", "suspended", "expired"])
    }, row => el("article", {}, el("h3", {}, row.identityRef), accountSummary(row),
      can("O03") && row.keyRequired && row.status === "active" ? register(row) : null,
      can("O04") || can("O05") ? actorChanges(row) : null));
    await load();
  }

  function grantSummary(grant) {
    return definition([
      [label("principal"), grant.principal], [label("domain"), grant.domain], [label("status"), enumText(grant.status)],
      [label("revision"), grant.revision], [label("authority"), grant.authority], [label("ceiling"), grant.ceiling],
      [t("Émise le", "Issued"), date(grant.issuedAt)], [label("expires"), date(grant.expires)],
      [t("Révocation", "Revocation"), grant.revokedAt != null ? date(grant.revokedAt) : null],
      [t("Révoquée par", "Revoked by"), grant.revokedBy], [label("reason"), grant.revocationReason],
      [t("Actions", "Actions"), el("ul", {}, grant.actions.map(op => el("li", {}, operationName(op), " · ", op)))]
    ]);
  }

  function issueGrant() {
    const inputs = {
      principal:refInput("principal", {required:true}), ceiling:intInput("ceiling", {required:true, max:actor.ceiling}),
      expires:timeInput("expires", {required:true})
    };
    const catalog = Object.entries(ui.operations).filter(([id, op]) => (op.access === "actor"
      || (ui.public===false && id.startsWith("R") && op.access==="public"))
      && !founderOnly.has(id) && !["O01", "O06"].includes(id));
    const checks = catalog.map(([id]) => [id, el("input", {type:"checkbox"})]);
    const choices = fold(t("Choisir les actions à déléguer", "Choose actions to delegate"), el("div", {class:"grid"},
      checks.map(([id, box]) => el("label", {class:"row"}, box, operationName(id), " · ", id))));
    const output = receipt();
    const editor = form(t("Accorder la délégation", "Issue grant"),
      [el("p", {}, t("Périmètre de la délégation", "Grant scope"), " · ", domain), grid(inputs), choices],
      async () => {
        const actions = checks.filter(([, box]) => box.checked).map(([id]) => id);
        if (!actions.length) throw Error(t("Sélectionnez une action au moins.", "Select at least one action."));
        const grant = await api("O07", {...values(inputs), actions, scope:domain});
        output.replaceChildren(el("h3", {}, grant.id), grantSummary(grant));
        output.focus();
        editor.reset();
        notice(t("Délégation accordée.", "Grant issued."));
      });
    return section(t("Nouvelle délégation", "New grant"),
      el("p", {}, t("Les imports A26 et A29 sont réservés aux agents ayant le rôle Auteur.",
        "Import grants A26 and A29 require an agent with the Author role.")), editor, output);
  }

  async function grants() {
    if (can("O07")) root.append(issueGrant());
    const list = section(t("Délégations du domaine", "Domain grants"));
    root.append(list);
    const filters = {
      operation:input("operation", {values:[["", t("Toutes", "All")],
        ...Object.entries(ui.operations).filter(([, operation]) => operation.access === "actor")
          .map(([id]) => [id, operationName(id) + " · " + id])]}),
      from:timeInput("from"), until:timeInput("until")
    };
    if (actor?.founder) filters.principal = refInput("principal");
    const load = paged(list, "O06", filters, row => {
      const output = receipt();
      const card = el("article", {}, el("h3", {}, row.id), grantSummary(row));
      if (can("O08") && row.revokedAt == null && row.status !== "expired") {
        card.append(fold(t("Révoquer la délégation", "Revoke grant"),
          action("O08", t("Enregistrer la révocation", "Record revocation"), {
            reason:reasonInput(), effectiveAt:timeInput("effectiveAt")
          }, binding(row), output, updated => el("div", {}, grantSummary(updated),
            assignments(updated.pendingEffects.assignments)))), output);
      }
      return card;
    });
    await load();
  }

  function jobSummary(job) {
    return definition([
      [label("kind"), enumText(job.kind)], [label("status"), enumText(job.status)], [label("owner"), job.owner],
      [label("revision"), job.revision], [label("updated"), job.updated == null ? null : date(job.updated)],
      [label("planId"), job.planId ? ref("plan", job.planId) : null], [label("provider"), job.provider],
      [t("Résultat acquis", "Acquisition result"), job.result?.resultId ? ref("result", job.result.resultId) : null],
      [t("Arrêt demandé", "Stop requested"), job.stopRequested ? date(job.stopRequested.at) : null],
      [t("Comptabilisation à vérifier", "Usage needs reconciliation"), job.reconciliationRequired
        ? t("Oui", "Yes") : null], [label("progress"), typeof job.progress === "number" ? val(job.progress) : null]
    ]);
  }

  // Inspect workflow metadata through known fields. The API can also store private inputs and paths.
  function jobTechnical(job) {
    const numeric = (record, keys) => Object.fromEntries(keys.filter(key => Number.isFinite(record?.[key]))
      .map(key => [key, record[key]]));
    const step = ["reserved", "reported"].includes(job.checkpoint?.step) ? job.checkpoint.step : undefined;
    const latest = jobInputs(job);
    return {
      checkpoint:job.checkpoint == null ? null : {
        ...numeric(job.checkpoint, ["offset", "nextOffset", "count", "processed", "total"]), step
      },
      progress:typeof job.progress === "number" ? job.progress : numeric(job.progress, ["processed", "total", "percent"]),
      limits:numeric(job.limits, ["budget", "perRun", "maxAttempts"]),
      counts:numeric(job.result, ["staged", "duplicate", "quarantined"]),
      attempt:Number.isSafeInteger(latest) || pathPart(latest) ? latest : null,
      window:numeric(job, ["windowStart", "windowEnd"]),
      stopRequested:!!job.stopRequested, recoveryOnly:!!job.recoveryOnly
    };
  }

  function jobInputs(job) {
    const attempt = Array.isArray(job.attempts) ? job.attempts.at(-1) ?? null :
      Number.isInteger(job.attempts) ? (Object.hasOwn(job, "latestAttempt") ? job.latestAttempt : job.attempts || null) : null;
    return typeof attempt === "object" ? attempt?.id ?? null : attempt;
  }

  function jobDetails(job, host) {
    host.replaceChildren(el("div", {}, el("h3", {}, job.id), jobSummary(job),
      job.binding?.packageId && pathPart(job.binding.packageId) ? definition([
        [t("Paquet d’import", "Import package"), job.binding.packageId],
        [t("Révision du paquet", "Package revision"), job.binding.packageRevision]
      ]) : null, detail(jobTechnical(job), t("Point de reprise et tentative", "Checkpoint and attempt"))));
    if (job.failureCode && pathPart(job.failureCode)) {
      host.append(el("p", {}, t("Code d’échec", "Failure code"), " · ", job.failureCode));
    }
    if (can("O16") && ["queued", "running"].includes(job.status) && !job.stopRequested) {
      const output = receipt();
      host.append(fold(t("Demander l’arrêt", "Request stop"), action("O16", t("Confirmer la demande", "Confirm request"),
        {reason:reasonInput(1000)}, binding(job), output,
        response => el("div", {}, el("p", {}, response.confirmed
          ? t("Arrêt confirmé.", "Stop confirmed.") : t("Le travailleur doit confirmer l’arrêt.", "The worker must confirm the stop.")),
        jobSummary(response.job)))), output);
    }
    if (can("O17") && ["failed", "stopped"].includes(job.status)) {
      const output = receipt();
      const acquisition = job.kind === "acquisition";
      const attempt = jobInputs(job);
      const inputs = acquisition ? {
        reason:reasonInput(),
        expiresAt:timeInput("expires", {required:true, title:t("Expiration de la réservation", "Reservation expiry")})
      } : {};
      const payload = {...binding(job), checkpoint:job.checkpoint ?? null, ...(acquisition ? {attemptId:attempt} : {attempt})};
      if (!acquisition || pathPart(attempt)) {
        const note = acquisition ? t("La reprise vérifie la fenêtre, la capacité et la comptabilisation de la tentative précédente.",
          "Retry checks the run window, capacity and prior attempt accounting.")
          : t("La demande reprend le point de contrôle et la tentative affichés.", "Retry uses the displayed checkpoint and attempt.");
        host.append(fold(t("Reprendre le travail", "Retry job"), action("O17", t("Confirmer la reprise", "Confirm retry"),
          inputs, payload, output, response => el("div", {}, el("p", {}, response.reused
            ? t("Effet existant conservé.", "Existing effect retained.")
            : t("Tentative mise en attente.", "Attempt queued.")),
          jobSummary(response.job), response.reservation ? fields(response.reservation, ["id", "status", "revision"]) : null),
          el("p", {}, note))), output);
      }
    }
  }

  function jobList(host, initial = {}) {
    const filters = {kind:refInput("kind", {list:"system-job-kinds"}), state:options("status", jobStates)};
    host.append(el("datalist", {id:"system-job-kinds"}, ["acquisition", "import"].map(kind =>
      el("option", {value:kind, label:label(kind)}))));
    if (initial.kind) filters.kind.node.value = initial.kind;
    if (initial.state) filters.state.node.value = initial.state;
    const load = paged(host, "O14", filters, row => {
      const contents = el("div", {tabindex:"-1", "aria-live":"polite"}, jobSummary(row));
      return el("article", {}, el("h3", {}, row.id), can("O15") ? button(t("Lire la version actuelle", "Read current revision"),
        async () => {
          try {
            const response = await api("O15", {id:row.id});
            jobDetails(response.job, contents);
            contents.focus();
          } catch (error) { fail(error); }
        }, true) : null, contents);
    }, undefined, initial);
    return load();
  }

  async function jobs() {
    if (can("O15")) {
      const id = refInput("id", {required:true, title:t("Identifiant du travail", "Job ID")});
      const found = receipt();
      root.append(section(t("Consulter un travail", "Look up a job"),
        form(t("Rechercher par identifiant", "Find by ID"), id.label, async () => {
          found.replaceChildren();
          const response = await api("O15", {id:id.read()});
          jobDetails(response.job, found);
          found.focus();
        }), found));
    }
    const list = section(t("File des travaux", "Job queue"));
    root.append(list);
    await jobList(list);
  }

  function ruleEditor(initial) {
    const rows = new Set();
    const area = el("div");
    function add(rule = {}) {
      if (rows.size >= 100) return notice(t("Maximum de 100 règles.", "Up to 100 rules."), true);
      const id = refInput("id", {value:rule.id, title:t("Identifiant de règle", "Rule ID"), required:true});
      const match = Object.fromEntries(selectors.map(key => [key, refInput(key, {value:rule.match?.[key]})]));
      const outcome = input("outcome", {values:["allow", "hold", "deny"], value:rule.outcome ?? "hold", required:true});
      const row = {node:el("div", {class:"panel"}), read:() => ({id:id.read(), match:values(match), outcome:outcome.read()})};
      row.node.append(grid({id, outcome}), grid(match), button(t("Retirer cette règle", "Remove this rule"), () => {
        rows.delete(row);
        row.node.remove();
        addButton.focus();
      }, true));
      rows.add(row);
      area.append(row.node);
      return id.node;
    }
    const addButton = button(t("Ajouter une règle", "Add rule"), () => add()?.focus(), true);
    for (const rule of initial) add(rule);
    return {node:el("div", {}, area, addButton), read:() => Array.from(rows, row => row.read())};
  }

  function caseEditor() {
    const mode = input("kind", {title:t("Source des cas", "Case source"), values:[
      ["cases", t("Scénarios synthétiques", "Synthetic scenarios")], ["sample", t("Révisions de travaux", "Historical job revisions")]
    ]});
    const rows = new Set();
    const area = el("div");
    const addButton = button(t("Ajouter un cas", "Add case"), () => add()?.focus(), true);
    function add() {
      if (rows.size >= 100) return notice(t("Maximum de 100 cas.", "Up to 100 cases."), true);
      const inputs = mode.node.value === "sample"
        ? {id:refInput("id", {required:true, title:t("Identifiant du travail", "Job ID")}),
          revision:intInput("revision", {min:1, required:true})}
        : Object.fromEntries(selectors.map(key => [key, refInput(key)]));
      const row = {node:el("div", {class:"panel"}), read:() => values(inputs)};
      row.node.append(grid(inputs), button(t("Retirer ce cas", "Remove this case"), () => {
        rows.delete(row);
        row.node.remove();
        addButton.focus();
      }, true));
      rows.add(row);
      area.append(row.node);
      return Object.values(inputs)[0].node;
    }
    mode.node.addEventListener("change", () => { rows.clear(); area.replaceChildren(); add(); });
    add();
    return {node:el("div", {}, mode.label, area, addButton), read() {
      if (!rows.size) throw Error(t("Ajoutez au moins un cas.", "Add at least one case."));
      return {[mode.read()]:Array.from(rows, row => row.read())};
    }};
  }

  function simulationResult(result) {
    return el("div", {}, definition([
      [t("Version de référence", "Baseline version"), result.baseline?.version ?? t("Aucune version active", "No active version")],
      [t("Résultats modifiés", "Changed outcomes"), result.changed],
      [t("Conflits", "Conflicts"), result.conflicts]
    ]), result.cases.map(item => el("article", {},
      el("h3", {}, item.sample ? item.sample.id + " · " + label("revision") + " " + item.sample.revision
        : t("Cas", "Case") + " " + item.case),
      definition([[t("Avant", "Before"), enumText(item.before.outcome)], [t("Après", "After"), enumText(item.after.outcome)],
        [t("Conflit de règles", "Rule conflict"), item.after.conflict ? t("Oui", "Yes") : t("Non", "No")]]),
      detail({before:item.before.matches, after:item.after.matches}, t("Règles correspondantes", "Matched rules")))));
  }

  function policyRead(row) {
    if (!row) return el("p", {}, t("Aucune règle n’est encore en vigueur.", "No policy version is effective yet."));
    return el("div", {}, fields(row, ["id", "revision", "authority", "reason"]), definition([
      [label("effectiveAt"), date(row.effectiveAt)]
    ]), row.rules.length ? el("ul", {}, row.rules.map(rule => el("li", {},
      rule.id, " · ", enumText(rule.outcome), " · ", Object.keys(rule.match).length
        ? Object.entries(rule.match).map(([key, value]) => label(key) + " = " + value).join(", ")
        : t("Tous les cas", "Every case")))) : empty());
  }

  async function policy() {
    const id = path.id;
    const valid = pathPart(id);
    if (!valid) return root.append(closed());
    const read = section(t("Version et historique", "Version and history"));
    const edit = el("div");
    root.append(read, edit);
    const version = intInput("version", {min:1});
    const viewPanel = el("div", {tabindex:"-1", "aria-live":"polite"});
    const historyPanel = el("div", {tabindex:"-1"});
    let cursor = null;
    let versionShown;
    let reading = false;
    const next = button(t("Suite de l’historique", "More history"), async () => {
      try { await readVersion(versionShown, cursor); } catch (error) { fail(error); }
    }, true);
    next.hidden = true;

    function editPolicy(data) {
      edit.replaceChildren();
      if (!can("O10") && !can("O11")) return;
      const rules = ruleEditor(data.policy?.rules ?? []);
      const result = receipt();
      const sectionEdit = section(t("Scénarios et révision", "Scenarios and revision"),
        el("h3", {}, t("Règles proposées", "Proposed rules")), rules.node);
      edit.append(sectionEdit);
      if (can("O10")) {
        const cases = caseEditor();
        const pinned = data.unreadable ? intInput("version", {min:1, title:t("Version de référence", "Baseline version")}) : null;
        sectionEdit.append(fold(t("Comparer avant et après", "Compare before and after"),
          form(t("Lancer la simulation", "Run simulation"), [pinned?.label, cases.node], async () => {
            const baseline = pinned?.read() ?? data.policy?.revision;
            const output = await api("O10", {...(data.latestVersion || data.unreadable ? {id} : {}),
              ...(baseline == null ? {} : {version:baseline}),
              rules:rules.read(), ...cases.read()});
            result.replaceChildren(simulationResult(output));
            result.focus();
          })));
      }
      if (can("O11")) {
        const reason = reasonInput(1000);
        const effectiveAt = timeInput("effectiveAt");
        sectionEdit.append(fold(t("Enregistrer une révision approuvée", "Record an approved revision"),
          form(t("Appliquer les règles proposées", "Apply proposed rules"), [
            el("p", {}, t("Dernière révision sur laquelle portera l’écriture", "Latest revision used for the write"),
              " · ", val(data.latestVersion)), grid({reason, effectiveAt})
          ], async () => {
            const response = await api("O11", {id, revision:data.latestVersion, ...values({reason, effectiveAt}),
              rules:rules.read()});
            version.node.value = response.policy.revision;
            result.replaceChildren(policyRead(response.policy), el("p", {}, t("Éléments à revérifier", "Items to recheck"),
              " · ", val(response.pendingRechecks.total)), detail(response.pendingRechecks.sample,
              t("Références à revérifier", "References to recheck")),
            button(t("Relire après l’enregistrement", "Read after saving"), async () => {
              try { await readVersion(response.policy.revision); } catch (error) { fail(error); }
            }, true));
            result.focus();
            notice(t("Révision enregistrée.", "Revision recorded."));
            // Keep the receipt and retire the editor bound to the previous revision.
            for (const child of [...sectionEdit.children]) if (child !== result && child.tagName !== "H2") child.remove();
          })));
      }
      sectionEdit.append(result);
    }

    async function readVersion(selected, pageCursor = null) {
      if (reading) return;
      reading = true;
      next.hidden = true;
      try {
        const data = await api("O09", {id, ...(selected == null ? {} : {version:selected}),
          ...(pageCursor == null ? {} : {cursor:pageCursor})});
        versionShown = selected;
        cursor = data.next;
        if (pageCursor == null) {
          version.node.value = selected ?? "";
          viewPanel.replaceChildren(definition([
            [t("Version en vigueur", "Effective version"), val(data.activeVersion)],
            [t("Dernière révision", "Latest revision"), val(data.latestVersion)]
          ]), policyRead(data.policy));
          editPolicy(data);
        }
        historyPanel.replaceChildren(...(data.history.length ? data.history.map(row => el("article", {},
          button(label("version") + " " + row.version, async () => {
            try { await readVersion(row.version); viewPanel.focus(); } catch (error) { fail(error); }
          }, true),
          definition([[label("actor"), row.actor], [label("at"), date(row.changed)],
            [label("effectiveAt"), date(row.effectiveAt)], [label("reason"), row.reason]]))) : [empty()]));
        if (pageCursor != null) historyPanel.focus();
      } catch (error) {
        if (error.status !== 404 || selected != null || pageCursor != null || !can("O11")) throw error;
        cursor = null;
        versionShown = undefined;
        viewPanel.replaceChildren(el("p", {}, t("Aucune règle avec cet identifiant dans ce domaine.",
          "No policy with this ID in this domain.")));
        historyPanel.replaceChildren(empty());
        editPolicy({policy:null, latestVersion:0});
      } finally {
        next.hidden = cursor == null;
        reading = false;
      }
    }

    read.append(el("p", {}, id), route("/admin/", t("Choisir une autre règle", "Choose another policy")));
    if (!can("O09")) {
      read.append(closed());
      if (can("O10")) editPolicy({unreadable:true});
      return;
    }
    read.append(form(t("Lire la version", "Read version"), [version.label,
      el("small", {}, t("Laissez la version vide pour lire la règle en vigueur.",
        "Leave version empty to read the effective policy."))], async () => {
      await readVersion(version.read());
      viewPanel.focus();
    }), viewPanel, historyPanel, next);
    await readVersion();
  }

  async function audit() {
    const list = section(t("Événements dans ce domaine", "Events in this domain"));
    root.append(list);
    const filters = {
      from:timeInput("from"), to:timeInput("to"),
      entity:refInput("id", {title:t("Identifiant ciblé", "Target ID")}),
      action:input("action", {values:[["", t("Toutes", "All")],
        ...Object.keys(ui.operations).map(op => [op, operationName(op) + " · " + op])]}),
      result:intInput("result", {min:100, max:599, title:t("Code HTTP", "HTTP status")})
    };
    if (actor?.founder) filters.actor = refInput("actor");
    const load = paged(list, "O12", filters, row => {
      const kind = row.operation === "D03" ? "review" :
        ["O09", "O11"].includes(row.operation) ? "policy" : null;
      return el("article", {}, el("h3", {}, operationName(row.operation), " · ", row.operation),
        definition([[label("at"), date(row.at)], [label("actor"), row.actor],
          [label("domain"), row.domain], [t("Cible", "Target"), row.target ? ref(kind, row.target) : null],
          [label("result"), row.result], [t("Durée (ms)", "Duration (ms)"), row.duration_ms]]));
    });
    await load();
  }

  function observations() {
    const fields = {
      provider:refInput("provider", {required:true}), unit:refInput("unit", {required:true}),
      revision:intInput("revision", {required:true, value:0}),
      required:input("required", {required:true, maxlength:4096, title:t("Classes de fenêtres requises", "Required window classes")}),
      domains:input("domains", {required:true, maxlength:4096, value:domain, title:t("Domaines autorisés", "Authorized domains")})
    };
    const windows = new Set();
    const area = el("div");
    function add(window = {}) {
      if (windows.size >= 100) return notice(t("Maximum de 100 fenêtres.", "Up to 100 windows."), true);
      const inputs = {
        id:refInput("id", {required:true, value:window.id, title:t("Identifiant de fenêtre", "Window ID")}),
        class:refInput("class", {required:true, value:window.class, title:t("Classe", "Class")}),
        ...Object.fromEntries(["startsAt", "endsAt", "observedAt", "refreshAt"].map(key =>
          [key, timeInput(key, {required:true, value:localTime(window[key])})])),
        protected:intInput("protected", {required:true, value:window.protected ?? 0}),
        remaining:intInput("remaining", {value:window.remaining,
          title:t("Solde observé (vide si inconnu)", "Observed balance (blank if unknown)")})
      };
      const row = {node:el("div", {class:"panel"}), read:() => ({remaining:null, ...values(inputs)})};
      row.node.append(grid(inputs), button(t("Retirer la fenêtre", "Remove window"), () => {
        windows.delete(row);
        row.node.remove();
        addButton.focus();
      }, true));
      windows.add(row);
      area.append(row.node);
      return inputs.id.node;
    }
    const addButton = button(t("Ajouter une fenêtre", "Add window"), () => add()?.focus(), true);
    add();
    const output = receipt();
    const editor = form(t("Enregistrer l’observation", "Record observation"), [
      el("p", {}, t("Séparez les classes et domaines par des virgules. Pour une mise à jour, indiquez la révision du dernier reçu et reprenez chaque fenêtre non échue.",
        "Separate classes and domains with commas. For an update, enter the last receipt revision and include every unexpired window.")),
      route("/admin/capacity", t("Voir la capacité calculée", "View calculated capacity")), grid(fields), area, addButton
    ], async () => {
      const {provider, unit, revision} = values(fields);
      const required = idList(fields.required);
      const domains = idList(fields.domains);
      if (!domains.includes(domain)) throw Error(t("Incluez le domaine courant.", "Include the current domain."));
      const seen = new Set();
      const rows = Array.from(windows, row => row.read());
      const now = Math.floor(Date.now() / 1000);
      for (const row of rows) {
        if (seen.has(row.id)) throw Error(t("Chaque fenêtre doit avoir un identifiant unique.", "Window IDs must be unique."));
        if (!(row.startsAt <= row.observedAt && row.observedAt <= now && now < row.refreshAt && row.refreshAt <= row.endsAt)) {
          throw Error(t("Vérifiez les dates de début, d’observation, d’actualisation et de fin.",
            "Check the start, observation, refresh and end times."));
        }
        seen.add(row.id);
      }
      if (!rows.length) throw Error(t("Ajoutez au moins une fenêtre.", "Add at least one window."));
      const saved = await api("A25", {provider, unit, revision, required, domains, windows:rows});
      fields.revision.node.value = saved.revision;
      fields.provider.node.readOnly = true;
      const title = t("Observation enregistrée", "Observation recorded");
      output.replaceChildren(el("h3", {}, title), definition([
        [label("provider"), saved.id], [label("unit"), saved.unit], [label("revision"), saved.revision],
        [t("Domaines", "Domains"), saved.domains.join(", ")], [t("Classes requises", "Required classes"), saved.required.join(", ")]
      ]), saved.windows.map(row => el("article", {}, el("h3", {}, row.id),
        definition([[t("Classe", "Class"), row.class], [label("remaining"), row.remaining ?? label("unknown")],
          [label("protected"), row.protected], [label("observedAt"), date(row.observedAt)],
          [label("startsAt"), date(row.startsAt)], [label("refreshAt"), date(row.refreshAt)],
          [label("endsAt"), date(row.endsAt)]]))));
      output.focus();
      notice(title);
    });
    return section(t("Observations de capacité", "Capacity observations"), editor, output);
  }

  async function health() {
    const readiness = section(t("Disponibilité", "Readiness"));
    const current = el("div", {"aria-live":"polite"});
    const load = async () => {
      if (!can("O20")) return current.replaceChildren(closed());
      const output = await api("O20");
      current.replaceChildren(el("p", {}, output.ready ? t("Service disponible", "Service ready")
        : t("Service indisponible", "Service unavailable")), definition([
        [label("domain"), output.domain], [t("Dépôt", "Repository"), enumText(output.dependencies.repository)],
        [t("Travailleurs", "Workers"), enumText(output.dependencies.workers)],
        [t("Fournisseurs", "Providers"), enumText(output.dependencies.providers)]
      ]));
    };
    readiness.append(current);
    if (can("O20")) readiness.append(button(t("Actualiser l’état", "Refresh health"), async () => {
      try { await load(); } catch (error) { fail(error); }
    }, true));
    const list = section(t("Travaux et échecs", "Jobs and failures"));
    root.append(readiness);
    if (can("A25")) root.append(observations());
    root.append(list);
    await independent(load, () => jobList(list, {state:"failed"}));
  }

  return {overview, accounts, grants, jobs, inbox, policy, audit, health};
}

const operationLabels = {
  O01:["Lire son identité", "Read own identity"], O02:["Lister les comptes", "List accounts"],
  O03:["Enregistrer un compte", "Register account"], O04:["Suspendre un compte", "Suspend account"],
  O05:["Rétablir un compte", "Restore account"], O06:["Lire les délégations", "Read grants"],
  O07:["Accorder une délégation", "Issue grant"], O08:["Révoquer une délégation", "Revoke grant"],
  O09:["Lire une règle", "Read policy"], O10:["Simuler une règle", "Simulate policy"],
  O11:["Réviser une règle", "Revise policy"], O12:["Lire le journal", "Read audit log"],
  O13:["Lire les indicateurs", "Read metrics"], O14:["Lister les travaux", "List jobs"],
  O15:["Lire un travail", "Read job"], O16:["Demander un arrêt", "Request stop"],
  O17:["Reprendre un travail", "Retry job"], O18:["Lire les notifications", "Read notices"],
  O19:["Accuser réception", "Acknowledge receipt"], O20:["Lire l’état du service", "Read service health"],
  A25:["Enregistrer la capacité observée", "Record observed capacity"], D01:["Lister les dossiers à relire", "List review cases"]
};

export async function renderInbox(ui) {
  await screens(ui).inbox();
}

export async function render(ui) {
  const routes = {
    "/admin/":"overview", "/admin/actors":"accounts", "/admin/grants":"grants", "/admin/jobs":"jobs",
    "/admin/policies/{id}":"policy", "/admin/audit":"audit", "/admin/status":"health", "/inbox/":"inbox"
  };
  if (!Object.hasOwn(routes, ui.view.path)) throw Error(ui.t("Écran indisponible.", "Screen unavailable."));
  await screens(ui)[routes[ui.view.path]]();
}
