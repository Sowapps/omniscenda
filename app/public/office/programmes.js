export async function render(ui) {
  const {root, path, view, actor, lang, t, api, el, link, button, detail, report, notice} = ui;
  const can = op => actor?.founder === true || actor?.actions?.includes(op);
  const human = actor?.kind === "human";
  const supervisor = actor?.kind === "agent" && actor.supervisor === true;
  const operator = row => actor?.founder || human || supervisor ||
    Boolean(actor?.id && [row.owner, row.programmeCreator].includes(actor.id));
  const dash = "—";
  const acquisitions = "/admin/acquisitions";
  const evidence = "/admin/evidence/";
  const results = "/admin/results/";
  const reviews = "/admin/reviews/";
  const decisions = "/admin/decisions/";
  const proposals = "/contribute/";
  const rights = {
    cite: t("Citer", "Cite"), retain: t("Conserver", "Retain"), display: t("Afficher", "Display"),
    translate: t("Traduire", "Translate"), redistribute: t("Redistribuer", "Redistribute")
  };
  const yesNo = value => value ? t("Oui", "Yes") : t("Non", "No");
  const statuses = {
    pending: t("En attente de décision", "Awaiting decision"), approved: t("Approuvé", "Approved"),
    declined: t("Refusé", "Declined"), hold: t("En suspens", "On hold"), excluded: t("Exclu", "Excluded"),
    superseded: t("Remplacé", "Superseded"), paused: t("En pause", "Paused"), resumed: t("Repris", "Resumed"),
    queued: t("En file", "Queued"), running: t("En cours", "Running"), stopped: t("Arrêté", "Stopped"),
    failed: t("En échec", "Failed"), completed: t("Terminé", "Completed"),
    staged: t("Préparé", "Staged"), duplicate: t("Doublon", "Duplicate"),
    quarantined: t("En quarantaine", "Quarantined"), reserved: t("Réservé", "Reserved"),
    settled: t("Rapproché", "Settled"), uncertain: t("Consommation inconnue", "Usage unknown"),
    withdrawn: t("Retiré", "Withdrawn"), draft: t("Brouillon", "Draft")
  };
  const cadence = {once: t("Une fois", "Once"), daily: t("Quotidien", "Daily"), weekly: t("Hebdomadaire", "Weekly")};
  const rev = t("Révision", "Revision");
  const reason = t("Motif", "Reason");
  const provider = t("Fournisseur", "Provider");
  const edition = t("Édition", "Edition");
  const scope = t("Périmètre", "Scope");
  const topic = t("Sujet exact", "Exact topic");
  const planId = t("Identifiant du programme", "Plan ID");
  const creatorLabel = t("Créateur du programme", "Programme creator");
  const evidenceId = t("Identifiant de preuve", "Evidence ID");
  const resultId = t("Identifiant du résultat", "Result ID");
  const amount = t("Montant (unité du fournisseur)", "Amount (provider units)");
  const attemptId = t("Identifiant de tentative", "Attempt ID");
  const unknown = t("Inconnu", "Unknown");
  const unavailable = t("Aucune opération accessible sur cet écran.", "No operations are available on this screen.");

  const status = value => statuses[value] ?? value ?? dash;
  const revision = value => rev + " " + value;
  const ref = (base, id, op, label = id, suffix = "") =>
    id && can(op) ? link(base + encodeURIComponent(id) + suffix, label) : label;
  const paragraph = value => el("p", {}, value);
  const empty = (fr, en) => paragraph(t(fr, en));
  const section = (title, ...children) => el("section", {}, el("h2", {}, title), ...children);
  const facts = entries => el("dl", {}, entries.filter(([, value]) => value != null)
    .map(([label, value]) => [el("dt", {}, label), el("dd", {}, typeof value === "number" ? String(value) : value)]));
  const list = (items, show, message = t("Aucun élément.", "No items.")) =>
    items?.length ? el("ul", {}, items.map(item => el("li", {}, show(item)))) : paragraph(message);
  const revisioned = (row, entries = []) => facts([[t("Identifiant", "ID"), row.id],
    [rev, row.revision], [t("État", "Status"), row.status == null ? null : status(row.status)], ...entries]);
  const date = (seconds, timeZone = "UTC") => {
    const instant = new Date(seconds * 1000);
    return seconds == null || !Number.isFinite(instant.getTime()) ? dash :
      new Intl.DateTimeFormat(lang, {dateStyle:"medium", timeStyle:"medium", timeZone}).format(instant) + " " + timeZone;
  };
  const dateValue = value => value == null || !Number.isFinite(new Date(value * 1000).getTime())
    ? "" : new Date(value * 1000).toISOString().slice(0, 19);
  const evidenceRefs = values => list(values, id => ref(evidence, id, "P11"));
  const reviewLink = row => row && ref(reviews, row.id, "D03", t("Dossier de relecture", "Review case") + " · " + row.id);
  const decisionLink = id => ref(decisions, id, "D09");
  const proposalLink = id => ref(proposals, id, "P05");
  const planLink = (id, version, title = id) => ref(acquisitions + "/", id, "A03", title,
    version == null ? "" : "?revision=" + encodeURIComponent(version));
  const jobRef = id => id && can("O14") ? link("/admin/jobs", t("Travaux", "Jobs") + " · " + id) : id;
  const accordion = (title, ...children) => el("details", {}, el("summary", {}, title), ...children);
  const live = () => el("div", {role:"status", "aria-atomic":"true"});
  const receipt = (target, title, ...children) => {
    const heading = el("h3", {tabindex:"-1"}, title);
    target.replaceChildren(heading, ...children);
    heading.focus();
  };

  function field(name, label, options = {}) {
    const {value, kind = "text", required = false, choices, min, max, placeholder} = options;
    const attrs = {name, required, placeholder};
    const stored = kind === "instant" ? dateValue(value) : value;
    let input;
    if (choices) {
      input = el("select", attrs, Object.entries(choices).map(([key, text]) =>
        el("option", {value:key, selected:key === String(stored ?? "")}, text)));
    } else if (kind === "lines" || kind === "area") {
      input = el("textarea", {...attrs, maxlength:kind === "area" ? max ?? 4096 : undefined},
        Array.isArray(stored) ? stored.join("\n") : stored ?? "");
    } else {
      const type = {number:"number", instant:"datetime-local", local:"datetime-local", date:"date"}[kind] ?? "text";
      input = el("input", {...attrs, type, value:stored, min, max:kind === "number" ? max : undefined,
        maxlength:kind === "text" ? max ?? 4096 : undefined,
        pattern:kind === "id" ? "[a-zA-Z0-9][a-zA-Z0-9_.:\\-]{0,127}" :
          kind === "digest" ? "[a-f0-9]{64}" : undefined,
        step:kind === "number" || kind === "instant" ? 1 : undefined});
    }
    const labelText = label + (kind === "instant" ? " (UTC)" : kind === "lines" ?
      t(" (une valeur par ligne)", " (one per line)") : "");
    return {
      name, input, node:el("label", {}, labelText, input),
      read() {
        const raw = input.value.trim();
        if (kind === "lines") return raw.split(/\r?\n/).map(line => line.trim()).filter(Boolean);
        if (!raw) {
          if (required) throw Error(t("Champ obligatoire", "Required field") + " · " + label);
          return undefined;
        }
        if (kind === "number") {
          const value = Number(raw);
          if (!Number.isSafeInteger(value)) throw Error(t("Entier requis", "Whole number required") + " · " + label);
          return value;
        }
        if (kind === "instant") {
          const value = Date.parse(raw + "Z") / 1000;
          if (!Number.isSafeInteger(value)) throw Error(t("Date invalide", "Invalid date") + " · " + label);
          return value;
        }
        return kind === "text" || kind === "area" ? input.value : raw;
      }
    };
  }
  const id = (name, label, value, required = true) => field(name, label, {kind:"id", value, required});
  const number = (name, label, min = 1, value, required = true, max) =>
    field(name, label, {kind:"number", value, required, min, max});
  const instant = (name, label, value, required = true) => field(name, label, {kind:"instant", value, required});
  const text = (name, label, value, required = true, max) => field(name, label, {value, required, max});
  const area = (name, label, value, required = true) => field(name, label, {kind:"area", value, required});
  const lines = (name, label, value) => field(name, label, {kind:"lines", value});
  const select = (name, label, choices, value) => field(name, label, {choices, value, required:true});
  const optionalSelect = (name, label, choices) =>
    field(name, label, {choices:{"":t("Tous", "All"), ...choices}});
  const values = fields => Object.fromEntries(fields.flatMap(field => {
    const value = field.read();
    return value === undefined ? [] : [[field.name, value]];
  }));
  const grid = fields => el("div", {class:"grid"}, fields.map(field => field.node));
  const form = (fields, label, submit, layout = grid(fields)) => {
    const trigger = el("button", {type:"submit"}, label);
    const node = el("form", {onsubmit:async event => {
      event.preventDefault();
      if (trigger.disabled) return;
      trigger.disabled = true;
      notice();
      try { await submit(values(fields)); }
      catch (error) {
        if (error.status === 409) {
          const conflict = Error(error.message + " " +
            t("Vérifiez l’état actuel avant de réessayer.", "Check the current state before retrying."));
          conflict.status = error.status;
          report(conflict);
        } else report(error);
      } finally { trigger.disabled = false; }
    }}, layout, trigger);
    node.addEventListener("invalid", event => {
      for (let group = event.target.closest("details"); group; group = group.parentElement?.closest("details")) {
        group.open = true;
      }
    }, true);
    return node;
  };

  function repeatable(title, addLabel, initial, makeFields) {
    const rows = new Map();
    const body = el("div");
    const add = button(addLabel, () => insert().focus(), true);
    function insert(value) {
      const fields = makeFields(value);
      const item = el("div", {class:"panel"}, grid(fields), button(t("Supprimer cette ligne", "Remove this row"), () => {
        rows.delete(item);
        item.remove();
        add.focus();
      }, true));
      rows.set(item, fields);
      body.append(item);
      return fields[0].input;
    }
    initial.forEach(insert);
    return {node:el("fieldset", {}, el("legend", {}, title), body, add),
      read:() => [...rows.values()].map(values)};
  }
  const claimEditor = initial => repeatable(t("Constats", "Findings"), t("Ajouter un constat", "Add finding"), initial,
    (claim = {}) => [id("id", t("Identifiant du constat", "Finding ID"), claim.id),
      select("kind", t("Nature", "Type"), {fact:t("Fait","Fact"), attribution:t("Propos attribués","Attributed statement")}, claim.kind || "fact"),
      area("text", t("Texte du constat", "Finding text"), claim.text),
      lines("evidence", t("Identifiants des preuves à citer", "Supporting evidence IDs"), claim.evidence)]);
  const showClaims = claims => list(claims, claim => [
    el("strong", {}, claim.id), paragraph(claim.text), evidenceRefs(claim.evidence)
  ], t("Aucun constat.", "No findings."));

  function paged(title, op, label, fields, draw, onPage, initial, auto = false) {
    const rows = el("div");
    const heading = el("h2", {tabindex:"-1"}, title);
    let query, cursor, generation = 0;
    const displayed = [];
    const more = button(t("Afficher la suite", "Load more"), async () => {
      if (cursor != null) await load(query, cursor);
    }, true);
    more.hidden = true;
    async function load(filters, after) {
      const request = after == null ? ++generation : generation;
      const page = await api(op, {...filters, ...(after == null ? {} : {cursor:after})});
      if (request !== generation || (after != null && filters !== query)) return;
      if (after == null) {
        rows.replaceChildren();
        displayed.length = 0;
        query = filters;
      }
      if (onPage) await onPage(page);
      if (request !== generation) return;
      const items = page.items.map(draw);
      if (op === "A02") {
        displayed.push(...items.map((node, i) => ({node, slot:page.items[i].window})));
        displayed.sort((a,b) => Number(b.slot?.state === "due") - Number(a.slot?.state === "due")
          || (b.slot?.priority ?? 0) - (a.slot?.priority ?? 0)
          || (a.slot?.windowStart ?? Infinity) - (b.slot?.windowStart ?? Infinity));
        rows.replaceChildren(...displayed.map(row => row.node));
      } else rows.append(...items);
      if (after == null && !items.length) rows.append(empty("Aucun élément trouvé.", "No items found."));
      if (after != null) {
        const first = items[0] ?? heading;
        first.setAttribute("tabindex", "-1");
        first.focus();
      }
      cursor = page.next;
      more.hidden = cursor == null;
    }
    const filters = fields && form(fields, label, async data => {
      await load(data);
      heading.focus();
    });
    const node = el("section", {}, heading, filters, rows, more);
    return {node, start:auto ? () => load(initial ?? {}) : null,
      refresh:() => load(query ?? initial ?? {})};
  }

  function minimumAmount(plan) {
    return plan.minimumAmount ?? (plan.execution === "codex" &&
      ["author","reviewer","validator"].every(role => plan.roleRevisions?.[role]) ? 3 : 1);
  }

  function planEditor(plan, done) {
    const base = plan ?? {};
    const saved = base.schedule ?? {};
    const calendar = [
      field("startLocal", t("Début dans le fuseau du programme", "Start in plan time zone"),
        {kind:"local", value:saved.startLocal}),
      number("windowSeconds", t("Durée en secondes","Duration in seconds"), 1, saved.windowSeconds, true, 86400),
      number("amount", t("Unités par échéance","Units per occurrence"), minimumAmount(base), saved.amount),
      number("priority", t("Priorité","Priority"), -1000, saved.priority ?? 0, true, 1000),
      lines("exceptions", t("Dates exclues (AAAA-MM-JJ)","Excluded dates (YYYY-MM-DD)"), saved.exceptions)
    ];
    const enabled = el("input", {type:"checkbox", checked:!!base.schedule});
    const settings = el("fieldset", {}, grid(calendar));
    const sync = () => { settings.hidden = settings.disabled = !enabled.checked; calendar[0].input.required = enabled.checked; };
    enabled.addEventListener("change", sync);
    sync();
    const operational = [
      select("recurrence", t("Récurrence", "Recurrence"), cadence, base.recurrence ?? "once"),
      text("timeZone", t("Fuseau de récurrence (IANA)", "Recurrence time zone (IANA)"), base.timeZone ?? "UTC", true, 100),
      instant("deadline", t("Échéance", "Deadline"), base.deadline),
      number("budget", t("Budget total", "Total budget"), 1, base.limits?.budget),
      number("perRun", t("Plafond par exécution", "Per-run limit"), 1, base.limits?.perRun)
    ];
    const why = plan && area("reason", reason);
    const fields = supervisor ? operational : [
      text("topic", t("Sujet", "Topic"), base.topic), area("scope", scope, base.scope),
      lines("sources", t("Identifiants des preuves sources", "Source evidence IDs"), base.sources),
      lines("questions", t("Questions essentielles de la campagne", "Essential campaign questions"), base.questions),
      ...(plan ? [] : [id("articleId", t("Article à enrichir (identifiant facultatif)", "Article to enrich (optional ID)"),
        base.enrich?.id, false),
      number("articleRevision", t("Version de l’article à enrichir", "Article revision to enrich"),
        1, base.enrich?.revision, false)]),
      ...operational,
      select("execution", t("Exécution", "Execution"), {manual:t("Manuelle","Manual"),
        synthetic:t("Simulation","Synthetic"),fixture:t("Jeu de test","Fixture"),codex:"Codex"}, base.execution ?? "manual"),
      id("provider", provider, base.provider)
    ];
    const claims = supervisor ? null : claimEditor(base.claims ?? []);
    const policy = supervisor ? null :
      id("sourcePolicy", t("Identifiant de la politique des sources", "Source policy ID"), base.sourcePolicy, false);
    const roles = supervisor ? null : repeatable(t("Versions des rôles", "Role revisions"), t("Ajouter un rôle", "Add role"),
      Object.entries(base.roleRevisions ?? {}).map(([role, revision]) => ({role, revision})),
      (row = {}) => [id("role", t("Identifiant du rôle", "Role ID"), row.role), number("revision", rev, 1, row.revision)]);
    return form(fields, plan ? t("Proposer la révision", "Propose revision") : t("Soumettre le programme", "Submit plan"),
      async data => {
        const {budget, perRun, questions, articleId, articleRevision, ...other} = data;
        const payload = {...other, limits:{budget, perRun}};
        if (!supervisor) {
          if (questions?.length) payload.questions = questions;
          else if (base.questions) payload.questions = null;
          if ((articleId || articleRevision || base.enrich) && !questions?.length) {
            throw Error(t("Indiquez les questions auxquelles cet ajout doit répondre.",
              "Specify the questions this addition should answer."));
          }
          if (articleId || articleRevision) {
            if (!articleId || !articleRevision) throw Error(t("Indiquez l’article et sa version.",
              "Provide both the article ID and its revision."));
            payload.enrich = {id: articleId, revision: articleRevision};

          }
          const roleEntries = roles.read().map(row => [row.role, row.revision]);
          if (new Set(roleEntries.map(([role]) => role)).size !== roleEntries.length) {
            throw Error(t("Chaque rôle doit être unique.", "Each role must be unique."));
          }
          Object.assign(payload, {claims:claims.read(), sourcePolicy:policy.read() ?? null,
            roleRevisions:Object.fromEntries(roleEntries)});
        }
        if (enabled.checked) payload.schedule = values(calendar);
        else if (base.schedule) payload.schedule = null;
        const minimum = minimumAmount({...base, ...payload});
        if (perRun < minimum || (payload.schedule && payload.schedule.amount < minimum)) {
          throw Error(t("Prévoyez au moins trois unités pour les trois rôles.", "Reserve at least three units for all three roles."));
        }
        if (!plan) return done(await api("A01", payload));
        function normalize(value) {
          if (Array.isArray(value)) return value.map(normalize);
          if (value && typeof value === "object") {
            return Object.fromEntries(Object.keys(value).sort().map(key => [key, normalize(value[key])]));
          }
          return value;
        }
        const changes = Object.fromEntries(Object.entries(payload).filter(([key, value]) =>
          JSON.stringify(normalize(value)) !== JSON.stringify(normalize(plan[key]))));
        if (!Object.keys(changes).length) throw Error(t("Aucune modification.", "No changes."));
        return done(await api("A04", {id:plan.id, revision:plan.revision, reason:why.read(), changes}));
      }, el("div", {}, grid(fields), el("label", {}, enabled,
        t("Préparer des échéances dans le fuseau choisi","Schedule windows in the selected time zone")), settings, claims?.node,
        !supervisor && accordion(t("Politique des sources et rôles", "Source policy and roles"), policy.node, roles.node),
        why && why.node));
  }

  function jobSummary(job) {
    return revisioned(job, [
      [t("Programme", "Plan"), planLink(job.planId, job.planRevision,
        job.planId && job.planRevision ? job.planId + " · " + revision(job.planRevision) : job.planId)],
      [t("Fenêtre", "Window"), date(job.windowStart) + " → " + date(job.windowEnd)],
      [t("Agent affecté", "Assigned worker"), job.worker],
      [t("Motif d’arrêt", "Stop reason"), job.stopReason],
      [t("Résultat", "Result"), ref(results, job.result?.resultId, "A11")],
      [t("Dernière étape", "Last step"), job.checkpoint?.step],
      [t("Tentatives", "Attempts"), list(job.attempts, attempt => [
        attempt.id, " · ", status(attempt.status), attempt.reservationId ? " · " + attempt.reservationId : null
      ])]
    ]);
  }

  function runList(boundId) {
    const runStates = Object.fromEntries(["queued", "running", "stopped", "failed", "completed"].map(key => [key, statuses[key]]));
    const filters = [optionalSelect("status", t("État", "Status"), runStates),
      ...(!supervisor ? [id("worker", t("Identifiant de l’agent", "Worker ID"), undefined, false)] : []),
      instant("since", t("À partir du", "From"), undefined, false),
      instant("before", t("Strictement avant le", "Before"), undefined, false)];
    if (!boundId) filters.unshift(id("planId", planId, undefined, false));
    const filter = boundId ? {name:"planId", node:null, read:() => boundId} : null;
    if (filter) filters.push(filter);
    return paged(t("Exécutions", "Runs"), "A09", t("Filtrer les exécutions", "Filter runs"), filters,
      job => el("article", {}, el("h3", {}, jobRef(job.id)), jobSummary(job)),
      null, boundId ? {planId:boundId} : {}, true);
  }

  function lookup(label, display, action) {
    return form([id("id", label)], display, ({id}) => action(id));
  }

  function coverageReport(report, latest = true) {
    const title = latest ? t("Couverture du dernier résultat", "Latest result coverage") :
      t("Couverture du sujet", "Subject coverage");
    if (report.available === false) return section(title, paragraph(t("Preuves indisponibles.", "Evidence unavailable.")));
    const labels = {
      covered: t("Traité", "Covered"), essential: t("Lacune essentielle", "Essential gap"),
      uncertain: t("À vérifier", "Uncertain"), optional: t("À approfondir", "Further work"),
      excluded: t("Hors périmètre", "Out of scope")
    };
    const roles = {author:t("Auteur", "Author"), reviewer:t("Relecture", "Reviewer"),
      validator:t("Validation", "Validator")};
    const counts = Object.entries(labels).filter(([key]) => report.counts[key])
      .map(([key, label]) => [label, report.counts[key]]);
    const refused = report.refused || report.refusals?.length > 0;
    return section(title, paragraph(refused ?
      t("Publication suspendue après un refus éditorial.", "Publication held after editorial refusal.") : report.blocked ?
      t("Publication suspendue pour couverture insuffisante.", "Publication held for insufficient coverage.") :
      t("Aucune lacune bloquante signalée.", "No blocking omissions reported.")),
      el("dl", {class:"coverage-counts"}, counts.map(([label, count]) =>
        el("div", {}, el("dt", {}, label), el("dd", {}, String(count))))),
      report.questions && el("div", {class:"coverage-findings"}, report.questions.map(item =>
        el("details", {}, el("summary", {}, labels[item.status] + " · " + item.question),
          facts(item.findings.map(row => [roles[row.role] + " · " + labels[row.status], row.reason]))))),
      latest && report.resultId && ref(results, report.resultId, "A11", t("Voir le résultat", "View result")));
  }

  function researchReport(research) {
    const phases = {
      research:t("Recherche en cours", "Research in progress"), review:t("En cours de relecture", "Under review"),
      held:t("En suspens", "On hold"), published:t("Publié", "Published"),
      reconcile:t("Rapprochement requis", "Reconciliation required")
    };
    const categories = {
      coverage:t("Couverture", "Coverage"), sources:t("Sources", "Sources"), conflict:t("Contradiction", "Conflict"),
      rights:t("Droits d’utilisation", "Usage rights"), provider:t("Fournisseur", "Provider"),
      interruption:t("Interruption", "Interruption"), instructions:t("Instructions", "Instructions"),
      tools:t("Outils", "Tools"), other:t("Autre", "Other")
    };
    const severities = {
      info:t("Information", "Information"), warning:t("Avertissement", "Warning"), error:t("Erreur", "Error")
    };
    const label = (labels, key, fallback) => typeof key === "string" && Object.hasOwn(labels, key) ? labels[key] : fallback;
    const format = new Intl.NumberFormat(lang);
    const count = value => Number.isSafeInteger(value) && value >= 0 ? format.format(value) : dash;
    const phase = label(phases, research.phase, t("Phase inconnue", "Unknown phase"));
    const metrics = [
      [t("Appels / limite", "Calls / limit"), count(research.calls) + " / " + count(research.limit)],
      [t("Sources", "Sources"), count(research.sources)],
      [t("Origines distinctes", "Distinct origins"), count(research.origins)],
      [t("Questions avec références / total", "Questions with references / total"),
        count(research.questionsWithBasis ?? research.completed) + " / " + count(research.questions)]
    ];
    const coverage = research.editorialCoverage;
    if (coverage && Number.isSafeInteger(coverage.required) && coverage.required > 0) {
      for (const [role, title] of [
        ["author", t("Couverture selon la rédaction", "Writer coverage")],
        ["reviewer", t("Couverture selon la relecture", "Reviewer coverage")],
        ["validator", t("Couverture selon la validation", "Validator coverage")]
      ]) {
        metrics.push([title, coverage[role] == null ? t("En attente", "Pending")
          : count(coverage[role]) + " / " + count(coverage.required)]);
      }
    }
    const blockers = {
      complete:t("Couverture insuffisante", "Insufficient coverage"),
      originalsChecked:t("Sources originales à vérifier", "Original sources need verification"),
      conflictsResolved:t("Contradictions à résoudre", "Conflicting evidence"),
      overflow:t("Dossier à répartir", "Dossier requires splitting"),
      capacity:t("Budget insuffisant pour une nouvelle revue", "Insufficient budget for another review"),
      empty:t("Aucun passage exploitable", "No usable passages"),
      changed:t("Document modifié ou indisponible", "Document changed or unavailable"),
      wording:t("Formulation à vérifier", "Wording needs review"),
      "resume-review":t("Relecture prête à reprendre", "Ready to resume review"),
      "further-research":t("Sources complémentaires nécessaires", "Further evidence needed"),
      unchanged:t("Aucun nouveau passage pertinent", "No new relevant passage")
    };
    const pending = Array.isArray(research.blockers) ? research.blockers.filter(k =>
      typeof k === "string" && Object.hasOwn(blockers, k)) : [];
    const signals = Array.isArray(research.signals) ? research.signals : null;
    const rows = signals?.filter(item => item && typeof item === "object" && !Array.isArray(item)) ?? [];
    const signalList = rows.length ? el("ul", {class:"research-signals", role:"list"}, rows.map(item => {
      const total = count(item.count);
      return el("li", {}, el("strong", {}, label(categories, item.category, t("Catégorie inconnue", "Unknown category"))),
        el("span", {}, label(severities, item.severity, t("Gravité inconnue", "Unknown severity"))),
        el("span", {}, total === dash ? t("Nombre inconnu", "Unknown count") :
          total + (item.count === 1 ? " signal" : t(" signaux", " signals"))));
    })) : signals?.length === 0 ?
      empty("Aucun signal rapporté.", "No signals reported.") : empty("Signaux indisponibles.", "Signals unavailable.");
    return el("section", {class:"research-report", "aria-labelledby":"research-progress"},
      el("h2", {id:"research-progress"}, t("Recherche", "Research")),
      el("dl", {class:"research-counts"}, el("div", {class:"research-phase"}, el("dt", {}, "Phase"), el("dd", {}, phase)),
        metrics.map(([term, value]) =>
          el("div", {}, el("dt", {}, term), el("dd", {}, value)))),
      el("h3", {}, t("Signaux et motifs de fin", "Signals and end reasons")),
      ...pending.map(key => el("p", {}, blockers[key])), signalList);
  }

  async function windows(plans) {
    if (!can("W11")) return;
    const scheduled = plans.filter(p => p.schedule && (supervisor || actor?.founder || (human && can("W01") && can("A03")) ||
      (operator(p) && p.authorController === actor?.controller)));
    for (let i=0; i<scheduled.length; i+=30) {
      const batch = scheduled.slice(i,i+30);
      try {
        const {items} = await api("W11", {planIds:batch.map(p => p.id).join(",")});
        for (const plan of batch) plan.window = items.find(row =>
          row.planId === plan.id && row.planRevision === plan.revision);
      } catch (error) {report(error);}
    }
  }

  function occurrence(plan, reload) {
    const row = plan.window;
    if (!row) return null;
    const labels = {due:t("À lancer","Due"), future:t("À venir","Upcoming"), recorded:t("Enregistrée","Recorded"),
      missed:t("Échue","Missed"), skipped:t("Ignorée","Skipped"), blocked:t("Bloquée","Blocked"),
      expired:t("Expirée","Expired"), "occurrence-bound":t("Déjà liée","Already bound")};
    return el("div", {}, facts([
      [t("Échéance calculée","Scheduled window"), labels[row.state]],
      [t("Début","Start"), row.localStart && row.localStart+" "+row.timeZone],
      [t("Motif","Reason"), row.reason],
      [t("Prochaine fenêtre","Next window"), row.nextWindow && date(row.nextWindow.windowStart,row.timeZone)],
      [t("Exécution","Run"), row.jobId && jobRef(row.jobId)]
    ]), reload && row.state==="due" && row.canSubmit === true &&
      can("W12") && can("A08") &&
      button(t("Lancer cette échéance","Launch this occurrence"), async () => {
        try {
          const result = await api("W12", {planId:plan.id, revision:plan.revision, windowStart:row.windowStart});
          await reload(t("Échéance enregistrée","Occurrence recorded"), jobRef(result.job.id));
        } catch (error) {
          if (error.status === 409) await reload(t("Échéance modifiée","Occurrence changed"));
          throw error;
        }
      }));
  }

  async function schedule() {
    const loads = [];
    if (can("A02")) {
      const planStates = Object.fromEntries(["pending", "approved", "declined", "hold", "excluded", "superseded"]
        .map(key => [key, statuses[key]]));
      const research = el("div", {});
      const agenda = paged(t("Agenda des programmes", "Plan schedule"), "A02", t("Filtrer les programmes", "Filter plans"),
        [optionalSelect("status", t("État", "Status"), planStates),
          id("owner", supervisor ? creatorLabel : t("Responsable", "Owner"), undefined, false),
          text("topic", topic, undefined, false), instant("dueBefore", t("Échéance au plus tard le", "Due by"), undefined, false)],
        plan => el("article", {}, el("h3", {}, planLink(plan.id, null, plan.topic)),
          plan.scope && paragraph(plan.scope), revisioned(plan, [[creatorLabel, plan.programmeCreator ?? plan.owner],
            [t("Échéance", "Deadline"), date(plan.deadline, plan.timeZone)],
            [t("Récurrence", "Recurrence"), cadence[plan.recurrence]], [provider, plan.provider],
            [t("Lacunes", "Gaps"), plan.gaps?.length ? list(plan.gaps, String) : null],
            [t("Priorité", "Priority"), plan.window?.priority ?? plan.schedule?.priority ?? plan.effectivePriority]]), occurrence(plan, async title => {
              await agenda.refresh();
              notice(title);
            })), page => {
              research.replaceChildren();
              if (page.research && typeof page.research === "object" && !Array.isArray(page.research)) {
                research.append(researchReport(page.research));
              }
              return windows(page.items);
            }, {}, true);
      root.append(research, agenda.node);
      loads.push(agenda.start);
    }
    if (can("A03") && !can("A02")) root.append(section(t("Ouvrir un programme", "Open plan"),
      lookup(planId, t("Ouvrir", "Open"), key => location.assign(planLink(key).href))));
    if (can("A01")) {
      const output = live();
      root.append(section(t("Nouveau programme", "New plan"), planEditor(null, ({plan, review}) => {
        receipt(output, t("Programme soumis à relecture", "Plan submitted for review"),
          revisioned(plan, [[t("Programme", "Plan"), planLink(plan.id, null, plan.topic)]]), reviewLink(review));
      }), output));
    }
    if (can("A09")) {
      const runs = runList();
      root.append(runs.node);
      loads.push(runs.start);
    }
    if (can("A11") || can("P11") || can("A12")) {
      const open = (base, op, label) => can(op) && lookup(label, t("Ouvrir", "Open"),
        key => location.assign(ref(base, key, op).href));
      root.append(section(t("Ouvrir par identifiant", "Open by ID"),
        open(results, "A11", resultId), open(evidence, "P11", evidenceId),
        !can("A11") && can("A12") && impactLookup()));
    }
    if (!root.childElementCount) root.append(paragraph(unavailable));
    for (const load of loads) {
      try { await load(); } catch (error) { report(error); }
    }
  }

  function windowFields(simulate = false) {
    return [instant("windowStart", t("Début de fenêtre", "Window starts")), instant("windowEnd", t("Fin de fenêtre", "Window ends")),
      number("amount", amount), instant("expiresAt", t("Expiration de la réservation", "Reservation expiry")),
      ...(simulate ? [instant("pretendAt", t("Instant simulé", "Simulated time"), undefined, false)] : [])];
  }

  const reservationSummary = row => revisioned(row, [[provider, row.provider],
    [amount, row.amount], [attemptId, row.attemptId],
    [t("Programme", "Plan"), planLink(row.planId, row.planRevision)],
    [t("Expiration", "Expiry"), date(row.expiresAt)],
    [t("Consommation mesurée", "Metered usage"), row.actual ?? unknown]]);

  function execution(plan, paused, reload) {
    const node = section(t("Simulation et exécution", "Simulation and execution"));
    const simulate = can("A05");
    const queue = can("A08") && plan.status === "approved" && !paused;
    if (!simulate && !queue) return null;
    const output = live();
    const operations = {};
    if (simulate) operations.A05 = t("Simuler", "Simulate");
    if (queue) operations.A08 = t("Mettre une exécution en file", "Queue a run");
    const action = select("action", t("Action", "Action"), operations, simulate ? "A05" : "A08");
    const fields = windowFields(true);
    fields[2].input.min = minimumAmount(plan);
    const pretend = fields.pop();
    const simulatedTime = el("div", {}, pretend.node);
    const updateAction = () => {
      const isSimulation = action.read() === "A05";
      simulatedTime.hidden = !isSimulation;
      pretend.input.disabled = !isSimulation;
      queueNote.hidden = isSimulation;
    };
    const queueNote = paragraph(t("Cette action enregistre une exécution et réserve sa capacité. Un agent habilité peut prendre le travail en charge.",
      "This records a run and reserves its capacity. An authorized worker can claim the job."));
    action.input.addEventListener("change", updateAction);
    updateAction();
    node.append(form([action, ...fields], t("Valider l’action", "Confirm action"), async ({action, ...data}) => {
      if (action === "A05") {
        const at = pretend.read();
        const result = await api(action, {id:plan.id, revision:plan.revision, ...data,
          ...(at === undefined ? {} : {pretendAt:at})});
        receipt(output, result.eligible ? t("Exécution admissible", "Run eligible") : t("Exécution bloquée", "Run blocked"),
          result.reason && paragraph(result.reason),
          facts([[t("Montant manquant", "Shortfall"), result.expectedShortfall ?? unknown]]),
          result.reservationPreview && facts([[provider, result.reservationPreview.provider],
            [amount, result.reservationPreview.amount], [t("Expiration", "Expiry"), date(result.reservationPreview.expiresAt)]]));
      } else {
        const {job, reservation} = await api(action, {id:plan.id, revision:plan.revision, ...data});
        await reload(t("Exécution mise en file", "Run queued"), jobSummary(job), reservationSummary(reservation));
      }
    }, el("div", {}, grid([action, ...fields]), simulatedTime, queueNote)), output);
    return node;
  }

  function targets(plan, reload) {
    const reasons = {
      subject_qualification_required:t("Sujet à identifier", "Identify the subject"),
      legacy_target_pending:t("Vérifier la tentative liée à l’ancien format", "Reconcile the related legacy attempt")
    };
    const queue = el("div", {});
    const panel = section(t("Besoins partagés", "Shared needs"),
      list(plan.targetAttachments, entry => entry.id + " · " + entry.amount));
    if (can("T01")) {
      async function load(cursor) {
        const page = await api("T01", {programmeId:plan.programmeId, planId:plan.id, cursor});
        queue.replaceChildren(list(page.items, item => [
          el("strong", {}, item.dimensions.identity), paragraph(item.id + " · " + revision(item.revision)),
          paragraph(item.eligible ? t("Disponible", "Eligible") : item.blockers.map(code => reasons[code] || code).join(", ")),
          detail({dimensions:item.dimensions, order:item.order, assessment:item.assessment})
        ]));
        if (page.next) queue.append(button(t("Suite","Next"), () => load(page.next)));
      }
      panel.append(button(t("Afficher les priorités", "Show priorities"), () => load()), queue);
    }
    if (can("T02") && operator(plan) && plan.status === "pending") {
      const entries = repeatable(t("Sélection complète", "Full selection"), t("Ajouter un besoin", "Add need"),
        plan.targetAttachments ?? [], (item = {}) => [
          id("id",t("Identifiant du besoin", "Target ID"),item.id),
          number("revision",rev,1,item.revision),number("amount",amount,1,item.amount)]);
      const fields = [area("reason",reason)];
      panel.append(form(fields,t("Soumettre la sélection à relecture","Submit selection for review"),async data => {
        const next = await api("T02",{id:plan.id,revision:plan.revision,targets:entries.read(),...data});
        await reload(t("Sélection révisée","Selection revised"),reviewLink(next.review));
      },el("div",{},entries.node,grid(fields))));
    }
    return panel;
  }

  async function planDetail() {
    root.append(link(acquisitions, t("Tous les programmes", "All plans")));
    if (!can("A03")) return root.append(paragraph(unavailable));
    const content = el("div");
    const output = live();
    const chosen = ui.params.get("revision") ?? undefined;
    const filter = number("revision", rev, 1, chosen, false);
    root.append(form([filter], t("Afficher la version", "Show version"), ({revision}) => load(revision)), output, content);
    let generation = 0;
    async function load(version) {
      const request = ++generation;
      const {plan, currentRevision, pause, costCeiling, progress, coverage, research, nextRun, nextRunState, controlling, canRevise} =
        await api("A03", {id:path.id, ...(version == null ? {} : {revision:version})});
      if (request !== generation) return;
      const current = plan.revision === currentRevision;
      if (current) await windows([plan]);
      if (request !== generation) return;
      const paused = pause?.status === "paused";
      const reload = async (title, ...nodes) => {
        receipt(output, title, ...nodes);
        filter.input.value = "";
        try { await load(); }
        catch (error) {
          content.replaceChildren(paragraph(t("Actualisez le programme pour continuer.", "Refresh the plan to continue.")));
          report(error);
        }
      };
      content.replaceChildren(section(plan.topic, plan.scope && paragraph(plan.scope), revisioned(plan, [
        [t("Version actuelle", "Current revision"), currentRevision],
        [t("Version précédente", "Previous version"), plan.previousPlanId &&
          planLink(plan.previousPlanId, plan.previousPlanRevision, plan.previousPlanId + " · " + revision(plan.previousPlanRevision))],
        [t("Décision", "Decision"), decisionLink(plan.decisionId)],
        [reason, plan.reason], [creatorLabel, plan.programmeCreator ?? plan.owner],
        [provider, plan.provider],
        [t("Récurrence", "Recurrence"), cadence[plan.recurrence]], [t("Fuseau de récurrence", "Recurrence time zone"), plan.timeZone],
        [t("Échéance", "Deadline"), date(plan.deadline, plan.timeZone)], [t("Budget total", "Total budget"), costCeiling],
        [t("Plafond par exécution", "Per-run limit"), plan.limits.perRun],
        [t("Article à enrichir", "Article to enrich"), plan.enrich && plan.enrich.id + " · " + revision(plan.enrich.revision)],
        [t("Questions essentielles", "Essential questions"), plan.questions && list(plan.questions, q => q)],
        [t("Preuves sources", "Source evidence"), plan.sources && evidenceRefs(plan.sources)],
        [t("Constats", "Findings"), plan.claims && showClaims(plan.claims)]
      ]), !supervisor && detail({execution:plan.execution ?? "manual",sourcePolicy:plan.sourcePolicy, roleRevisions:plan.roleRevisions}),
      !current && empty("Version historique en lecture seule.", "Historical revision is read-only.")),
      section(t("Avancement", "Progress"), facts([
        [t("Pause du programme", "Programme pause"), pause ? status(pause.status) : t("Aucune", "None")],
        [t("Motif de la pause", "Pause reason"), pause?.reason],
        [t("Date de réexamen", "Reconsider on"), pause?.until == null ? null : date(pause.until)],
        [t("Exécutions par état", "Runs by status"), list(Object.entries(progress), ([key, count]) => status(key) + " · " + count)],
        [t("Prochaine exécution", "Next run"), nextRunState === "queued" && nextRun
          ? [jobRef(nextRun.id), " · ", date(nextRun.windowStart, plan.timeZone), " → ", date(nextRun.windowEnd, plan.timeZone)]
          : t("Aucune exécution en file.", "No queued run.")]
      ])));
      if (coverage) content.append(coverageReport(coverage));
      if (research && typeof research === "object" && !Array.isArray(research)) content.append(researchReport(research));
      if (plan.window) content.append(occurrence(plan, reload));
      if (current && (can("T01") || can("T02"))) content.append(targets(plan, reload));
      const canResume = paused && (actor?.founder || (!pause.founder &&
        (pause.protected ? human && pause.actorId === actor?.id : human || pause.actorId === actor?.id)));
      if (current && operator(plan) && (!supervisor || controlling)) {
        if (can("A04") && (supervisor ? canRevise : !["hold", "excluded"].includes(plan.status))) {
          content.append(section(t("Modifier le programme", "Revise plan"), planEditor(plan, ({plan: successor, review, changed}) =>
            reload(t("Nouvelle version soumise à relecture", "New version submitted for review"),
              planLink(successor.id, null, successor.topic), reviewLink(review), detail(changed)))));
        }
        if (!paused && can("A06")) {
          content.append(section(t("Suspendre le programme", "Pause programme"),
            form([area("reason", reason), instant("until", t("Réexaminer le", "Reconsider on"), undefined, false)],
              t("Mettre en pause", "Pause programme"), async data => {
                const state = await api("A06", {id:plan.id, revision:plan.revision, ...data});
                await reload(t("Programme en pause", "Programme paused"), revisioned(state.pause),
                  list(state.stopped, item => [jobRef(item.id), item.checkpoint?.step ? " · " + item.checkpoint.step : null]));
              })));
        }
        if (canResume && can("A07") && plan.status === "approved") {
          content.append(section(t("Reprendre le programme", "Resume programme"),
            form([area("reason", reason)], t("Reprendre", "Resume"), async data => {
              const state = await api("A07", {id:plan.id, revision:plan.revision, pauseRevision:pause.revision, ...data});
              await reload(t("Programme repris", "Programme resumed"), revisioned(state.pause),
                empty("Une fenêtre explicite est requise.", "An explicit run window is required."));
            })));
        }
        const controls = execution(plan, paused, reload);
        if (controls) content.append(controls);
      }
      if (can("A09")) {
        const runs = runList(plan.id);
        content.append(runs.node);
        try { await runs.start(); } catch (error) { report(error); }
      }
    }
    await load(chosen);
  }

  function showImpact(impact) {
    return facts([
      [t("Résultat", "Result"), ref(results, impact.resultId, "A11")],
      [rev, impact.revision],
      [t("Propositions touchées", "Affected proposals"), list(impact.affectedProposals, row =>
        [proposalLink(row.id), " · ", revision(row.revision), " · ", status(row.status), " · ", row.claimId])],
      [t("Preuves par constat", "Evidence by finding"), list(impact.claims, claim => [
        el("strong", {}, claim.claimId), facts([
          [t("Filiations connues distinctes", "Distinct known lineages"), claim.distinctKnownLineages],
          [t("Indépendance", "Independent support"), t("À évaluer", "Requires assessment")],
          [t("Filiations", "Lineages"), list(claim.evidenceLineage, item =>
            [ref(evidence, item.evidenceId, "P11"), item.origin ? " · " + item.origin : null,
              item.upstream?.length ? evidenceRefs(item.upstream) : null])],
          [t("Preuves indisponibles", "Unavailable evidence"), evidenceRefs(claim.unavailableEvidence)]
        ])
      ])],
      [t("Publication sur le wiki", "Wiki publication"),
        ({visible:t("Visible","Visible"), hidden:t("Masquée","Hidden"),
          none:t("Aucune publication","No publication")})[impact.publicationExposure] ?? unknown]
    ]);
  }

  function impactLookup(known, initialId) {
    if (!can("A12")) return null;
    const output = live();
    const label = t("Examiner les effets sur les usages", "Inspect downstream effects");
    const fields = known ? [] : [id("id", resultId, initialId),
      number("revision", t("Révision actuelle du résultat", "Current result revision"))];
    return section(label, form(fields, label, async data => {
      output.replaceChildren();
      output.append(showImpact(await api("A12", known ?? data)));
    }), output);
  }

  function reconsideration(decisionId, result) {
    if (!decisionId || !can("D11") || !human) return null;
    const output = live();
    let pending;
    const fields = [number("configurationRevision", t("Révision de la configuration de décision", "Decision configuration revision"), 0, 0),
      select("scope", scope, {comparison:t("Comparaison", "Comparison"), replacement:t("Remplacement proposé", "Proposed replacement")}, "comparison"),
      area("reason", reason), id("challengeId", t("Identifiant de contestation", "Challenge ID"), undefined, false),
      id("sampleId", t("Identifiant d’échantillon", "Sample ID"), undefined, false)];
    return section(t("Rouvrir l’examen de la décision", "Reopen decision review"),
      paragraph(t("La décision actuelle reste applicable pendant le réexamen.", "The current decision remains effective during reassessment.")),
      form(fields, t("Ouvrir un réexamen", "Open reassessment"), async data => {
        const payload = {id:decisionId, revision:result.revision, ...data};
        const binding = JSON.stringify(payload);
        if (pending?.binding !== binding) pending = {binding, id:crypto.randomUUID()};
        const state = await api("D11", {...payload, requestId:pending.id});
        receipt(output, t("Réexamen ouvert", "Reassessment opened"), reviewLink(state.review),
          paragraph(jobRef(state.job.id)),
          facts([[t("Décision toujours applicable", "Decision still in effect"), decisionLink(state.effectiveDecisionId)]]));
      }), output);
  }

  async function resultDetail() {
    root.append(link(acquisitions, t("Programmes de recherche", "Research programmes")));
    if (!can("A11")) {
      root.append(impactLookup(null, path.id) ?? paragraph(unavailable));
      return;
    }
    const {result, detailsAvailable, decisionId, proposalIds} = await api("A11", {id:path.id});
    root.append(section(t("Résultat et provenance", "Result and provenance"), revisioned(result, [
      [t("Décision", "Decision"), decisionLink(decisionId)],
      ...(detailsAvailable ? [[edition, result.edition], [t("Origine", "Origin"), result.origin],
        [t("Exécution", "Run"), jobRef(result.jobId)], [t("Autorité d’accès", "Access basis"), ref(evidence, result.accessBasis, "P11")],
        [t("Version des preuves", "Evidence versions"), list(Object.entries(result.evidenceRevisions ?? {}),
          ([id, version]) => [ref(evidence, id, "P11"), " · ", revision(version)])],
        [t("Constats", "Findings"), showClaims(result.claims)],
        [t("Lacunes", "Gaps"), list(result.gaps, String)],
        [t("Propositions liées", "Linked proposals"), list(proposalIds, proposalLink)]] : [])
    ]), !detailsAvailable && empty("Détails indisponibles. Vérifiez les droits et versions des preuves.",
      "Details unavailable. Check evidence rights and revisions.")));
    if (detailsAvailable && result.coverage) root.append(coverageReport(result.coverage, false));
    const impact = impactLookup({id:result.id, revision:result.revision});
    if (impact) root.append(impact);

    if (can("A13") && detailsAvailable && result.status === "approved" && decisionId && result.claims.length) {
      const output = live();
      const choices = result.claims.map(claim => ({id:claim.id, node:el("input", {type:"checkbox", name:"claimIds"}), label:claim.text}));
      root.append(section(t("Créer des brouillons pour les constats", "Create drafts from findings"),
        form([], t("Créer les brouillons sélectionnés", "Create selected drafts"), async () => {
          const claimIds = choices.filter(check => check.node.checked).map(check => check.id);
          if (!claimIds.length) throw Error(t("Sélectionnez au moins un constat.", "Select at least one finding."));
          const created = await api("A13", {id:result.id, revision:result.revision, claimIds});
          receipt(output, t("Brouillons", "Drafts"),
            list(created.proposals, item => [item.claimId, " · ", proposalLink((item.receipt.proposal ?? item.receipt).id)]),
            el("h4", {}, t("Déjà liés", "Already linked")),
            list(created.duplicates, item => [item.claimId, " · ", proposalLink(item.proposalId)]),
            created.skipped?.length && detail(created.skipped, t("Éléments ignorés", "Skipped items")));
        }, el("fieldset", {}, el("legend", {}, t("Constats à proposer", "Findings to propose")),
          choices.map(check => el("label", {class:"row"}, check.node, check.id + " · " + check.label)))), output));
    }
    const reopen = reconsideration(decisionId, result);
    if (reopen) root.append(reopen);
  }

  function rightFields(mode, custody) {
    const renewal = mode === "renew";
    return Object.entries(rights).map(([name, label]) => {
      const input = el("input", {type:"checkbox", name});
      if (!renewal) return {node:el("label", {class:"row"}, input, label), name, read:() => input.checked};
      return field(name, label, {choices:{"":t("Sans changement", "Leave unchanged"), yes:t("Autoriser", "Allow"),
        no:t("Refuser", "Deny")}});
    }).map(entry => {
      if (custody === "external" && entry.name === "retain" && renewal) {
        return field("retain", rights.retain, {choices:{"":t("Sans changement", "Leave unchanged"), no:t("Refuser", "Deny")}});
      }
      return entry;
    });
  }

  function rightsSummary(current) {
    return facts(Object.entries(rights).map(([key, label]) => [label, yesNo(current[key])]));
  }

  function evidenceRegistration() {
    const output = live();
    const fields = [text("source", t("Source", "Source"), undefined, true, 512),
      text("edition", edition, undefined, true, 512),
      field("digest", t("Empreinte SHA-256", "SHA-256 digest"), {kind:"digest", required:true}),
      text("locator", t("Repère de citation (page, section…)", "Citation locator (page, section…)"), undefined, true, 1024),
      select("custody", t("Conservation", "Custody"), {retained:t("Copie conservée", "Retained copy"),
        external:t("Source externe", "External source")}, "external"),
      text("origin", t("Origine", "Origin"), undefined, true, 512),
      lines("upstream", t("Identifiants des preuves en amont", "Upstream evidence IDs"))];
    const declared = rightFields("register");
    return section(t("Enregistrer une preuve", "Register evidence"), form(fields,
      t("Enregistrer la preuve", "Register evidence"), async data => {
        const chosen = values(declared);
        if (data.custody === "external" && chosen.retain) {
          throw Error(t("Une preuve externe ne peut pas être déclarée conservée.", "External evidence cannot be declared retained."));
        }
        const item = await api("P10", {...data, rights:chosen});
        receipt(output, t("Preuve à vérifier indépendamment", "Evidence awaiting independent verification"),
          facts([[evidenceId, ref(evidence, item.evidenceId, "P11")], [rev, item.revision],
            [t("Identifiant de vérification", "Verification ID"), item.verificationId]]),
          rightsSummary(item.rights));
      }, el("div", {}, grid(fields), el("fieldset", {},
        el("legend", {}, t("Droits déclarés", "Declared rights")), declared.map(field => field.node)))), output);
  }

  function discovery() {
    const output = live();
    if (can("A10")) {
      const claims = claimEditor([]);
      const origin = area("origin", t("Contexte de la découverte", "Discovery context"));
      const work = [id("jobId", t("Identifiant de l’exécution", "Run ID")), number("jobRevision", t("Révision du travail", "Job revision")),
        id("attemptId", attemptId), id("hostId", t("Hôte de l’exécution", "Worker host"))];
      const mode = select("mode", t("Origine du constat", "Finding origin"), {
        incidental:t("Découverte incidente", "Incidental discovery"), scheduled:t("Tentative qui m’a été affectée", "My assigned attempt")
      }, "incidental");
      const incidental = el("div", {}, origin.node);
      const scheduled = grid(work);
      const scheduledWrapper = el("div", {}, scheduled);
      function switchMode() {
        const inJob = mode.read() === "scheduled";
        incidental.hidden = inJob;
        origin.input.disabled = inJob;
        scheduledWrapper.hidden = !inJob;
        work.forEach(field => { field.input.disabled = !inJob; });
      }
      mode.input.addEventListener("change", switchMode);
      switchMode();
      const fields = [text("edition", edition), id("accessBasis", t("Identifiant de la preuve d’accès", "Access evidence ID")),
        lines("gaps", t("Lacunes explicites", "Known gaps"))];
      root.append(section(t("Signaler un résultat", "Report a result"),
        form(fields, t("Soumettre les constats à relecture", "Submit findings for review"), async data => {
          const findings = claims.read();
          if (!findings.length && !data.gaps.length) {
            throw Error(t("Saisissez un constat ou une lacune.", "Enter a finding or a gap."));
          }
          if (findings.some(claim => !claim.evidence.length)) {
            throw Error(t("Chaque constat doit citer une preuve.", "Each finding must cite evidence."));
          }
          const originData = mode.read() === "scheduled" ? values(work) : values([origin]);
          const {result, review, job} = await api("A10", {...data, ...originData, claims:findings});
          receipt(output, t("Résultat soumis à relecture", "Result submitted for review"),
            revisioned(result, [[resultId, ref(results, result.id, "A11")],
              [t("Exécution", "Run"), jobRef(job?.id)]]), reviewLink(review));
        }, el("div", {}, mode.node, incidental, scheduledWrapper, grid(fields), claims.node)), output));
    }
    if (can("P10")) root.append(evidenceRegistration());
    if (!root.childElementCount) root.append(paragraph(unavailable));
  }

  function evidenceImpact(impact) {
    return facts([
      [t("Preuves dépendantes", "Dependent evidence"), evidenceRefs(impact.dependentEvidence)],
      [t("Propositions touchées", "Affected proposals"), list(impact.proposals, row => [
        proposalLink(row.id), " · ", revision(row.revision), " · ", status(row.status),
        paragraph(row.nextAction === "hold" ? t("Maintien en suspens à examiner", "Review for hold") :
          t("À contrôler de nouveau", "Recheck required")),
        evidenceRefs(row.evidence),
        list(row.claims, claim => [claim.id, " · ", claim.retainedSupport ?
          t("Appui conservé", "Retained support") : t("Appui indisponible", "Support unavailable")])
      ])]
    ]);
  }

  async function evidenceDetail() {
    root.append(link(acquisitions, t("Programmes de recherche", "Research programmes")));
    const impact = impactLookup();
    if (!can("P11")) {
      root.append(impact ?? paragraph(unavailable));
      return;
    }
    const inspected = el("div");
    const output = live();
    const purpose = select("purpose", t("Usage examiné", "Use to inspect"), rights, "cite");
    const inspect = form([purpose], t("Vérifier l’usage", "Check use"), async () => {
      current = await load();
      draw();
    });
    let current, activeRestriction;
    async function load() {
      return api("P11", {id:path.id, purpose:purpose.read()});
    }
    async function update(data, title, eventId, extra) {
      current = {...current, revision:data.revision, rights:data.rights,
        allowed:data.rights[current.purpose], locator:data.rights.cite ? current.locator : undefined};
      receipt(output, title, facts([[rev, data.revision], ...eventId]), rightsSummary(data.rights), extra, evidenceImpact(data.impact));
      try {
        current = await load();
        draw();
      } catch (error) {
        inspected.replaceChildren(paragraph(t("Relisez la preuve avant de continuer.", "Read the evidence again before continuing.")));
        report(error);
      }
    }
    function draw() {
      inspected.replaceChildren(revisioned({id:current.evidenceId, revision:current.revision}, [
        [t("Source", "Source"), current.source], [edition, current.edition], [t("Origine", "Origin"), current.origin],
        [t("Conservation", "Custody"), current.custody === "retained" ? t("Copie conservée", "Retained copy") :
          t("Source externe", "External source")],
        [t("Vérifiée", "Verified"), yesNo(current.authenticated)], [t("Repère de citation", "Citation locator"), current.locator],
        [t("Usage autorisé", "Use allowed"), rights[current.purpose] + " · " + yesNo(current.allowed)],
        [t("Limites", "Limitations"), current.omissionReason],
        [t("Droits effectifs", "Effective rights"), rightsSummary(current.rights)],
        [t("Preuves en amont", "Upstream evidence"), evidenceRefs(current.upstream)]
      ]), detail(current.digest, t("Empreinte SHA-256", "SHA-256 digest")));
      if (can("S01") && current.source && current.edition) inspected.append(link("/admin/sources?" +
        new URLSearchParams({id:current.source, edition:current.edition}), t("Règles de cette édition","Edition rules")));
      const expected = current.revision;
      if (can("P13") && human) {
        inspected.append(section(t("Restreindre un usage", "Restrict a use"),
          form([select("operation", t("Usage à restreindre", "Use to restrict"), rights, current.purpose),
            area("reason", reason), text("basis", t("Fondement", "Basis"), undefined, false),
            field("reviewDate", t("Date de réexamen", "Review date"), {kind:"date", required:true})],
          t("Restreindre l’usage", "Restrict use"), async data => {
            const response = await api("P13", {id:path.id, revision:expected, ...data});
            activeRestriction = response.restrictionId;
            await update(response, t("Restriction enregistrée", "Restriction recorded"),
              [[t("Identifiant de restriction", "Restriction ID"), response.restrictionId]]);
          })));
      }
      if (can("P14") && human) {
        const renewal = current.authenticated;
        const fields = [id("restrictionId", renewal ? t("Identifiant de la restriction", "Restriction ID") :
          t("Identifiant de la vérification initiale", "Initial verification ID"), activeRestriction),
          area("reason", reason), text("verification", t("Référence du contrôle indépendant", "Independent verification reference")),
          instant("validUntil", t("Droits valides jusqu’au", "Rights valid until"), undefined, false)];
        const renewed = rightFields(renewal ? "renew" : "initial", current.custody);
        if (!renewal && current.custody === "external") renewed.find(item => item.name === "retain").node
          .querySelector("input").disabled = true;
        inspected.append(section(renewal ? t("Rétablir des droits", "Restore rights") : t("Vérifier la preuve", "Verify evidence"),
          form(fields, renewal ? t("Rétablir les droits", "Restore rights") : t("Enregistrer la vérification", "Record verification"), async data => {
            const given = values(renewed);
            if (!Object.keys(given).length) throw Error(t("Sélectionnez au moins un droit.", "Select at least one right."));
            const restored = Object.fromEntries(Object.entries(given).map(([key, value]) => [key, value === true || value === "yes"]));
            const response = await api("P14", {id:path.id, revision:expected, ...data, rights:restored});
            activeRestriction = undefined;
            await update(response, t("Contrôle enregistré", "Verification recorded"),
              [[t("Identifiant de rétablissement", "Restoration ID"), response.restorationId]],
              facts([[t("Usages encore indisponibles", "Uses still unavailable"), list(response.unresolved, key => rights[key])]]));
          }, el("div", {}, grid(fields), el("fieldset", {},
            el("legend", {}, t("Droits vérifiés", "Verified rights")), renewed.map(field => field.node))))));
      }
    }
    root.append(section(t("Droits et conservation", "Rights and custody"), inspect, output, inspected));
    if (impact) root.append(impact);
    current = await load();
    draw();
  }

  function imports() {
    const stageOutput = live();
    const inspected = el("div");
    let inspectId;
    async function readImport(key) {
      const loaded = paged(t("Lignes de l’import", "Import entries"), "A15", null, null,
        row => el("article", {}, el("h3", {}, row.itemKey ?? t("Ligne", "Entry") + " " + (row.offset + 1)),
          facts([[t("Position", "Offset"), row.offset], [t("État", "Status"), status(row.status)],
            [reason, row.reason], [resultId, ref(results, row.resultId, "A11")]])),
        page => summary.replaceChildren(importSummary(page.job)), {id:key}, true);
      const summary = el("div");
      await loaded.start();
      inspected.replaceChildren(summary, loaded.node);
    }
    function importSummary(job) {
      return revisioned(job, [[t("Paquet", "Package"), job.binding?.packageId],
        [t("Position suivante", "Next offset"), job.checkpoint.nextOffset],
        [t("Total des entrées", "Total entries"), job.checkpoint.total],
        ...["staged", "duplicate", "quarantined"].map(key => [status(key), job.result[key] ?? 0])]);
    }
    if (can("A14")) {
      const offset = number("offset", t("Position de départ", "Start offset"), 0, 0);
      const fields = [id("packageId", t("Identifiant du paquet enregistré", "Registered package ID")),
        number("packageRevision", t("Révision du paquet", "Package revision")),
        field("digest", t("Empreinte du paquet", "Package digest"), {kind:"digest", required:true}),
        id("rights", t("Identifiant de la preuve de droits", "Rights evidence ID")),
        id("source", t("Identifiant de la preuve source", "Source evidence ID")), offset,
        number("pageSize", t("Entrées par étape", "Entries per step"), 1, 25, true, 100)];
      const mapping = [id("key", t("Champ de l’identifiant", "ID field")),
        id("text", t("Champ du texte", "Text field")), id("edition", t("Champ de l’édition", "Edition field"))];
      root.append(section(t("Préparer un paquet enregistré", "Stage a registered package"),
        form(fields, t("Vérifier et préparer cette étape", "Validate and stage this step"), async data => {
          const {job, replayed} = await api("A14", {...data, mapping:values(mapping)});
          offset.input.value = String(job.checkpoint.nextOffset);
          if (inspectId) inspectId.input.value = job.id;
          receipt(stageOutput, replayed ? t("Étape déjà enregistrée", "Step already recorded") :
            t("Étape enregistrée", "Step recorded"), importSummary(job));
          if (can("A15")) await readImport(job.id);
        }, el("div", {}, grid(fields), el("fieldset", {},
          el("legend", {}, t("Correspondance des champs", "Field mapping")), grid(mapping)))), stageOutput));
    }
    if (can("A15")) {
      inspectId = id("id", t("Identifiant de l’import", "Import ID"));
      root.append(section(t("Examiner un import", "Inspect an import"),
        form([inspectId], t("Afficher les entrées", "Show entries"), data => readImport(data.id)), inspected));
    }
    if (!root.childElementCount) root.append(paragraph(unavailable));
  }

  function capacitySummary(result) {
    return facts([[provider, result.provider], [t("Unité", "Unit"), result.unit],
      [t("Disponibilité", "Available"), result.available ?? unknown],
      [t("Observation manquante ou périmée", "Missing or stale reading"), yesNo(result.unknown)],
      [t("Consommation à rapprocher", "Unresolved usage"), yesNo(result.unresolved)],
      [t("Fenêtres actives", "Active windows"), list(result.windows, win => [
        el("strong", {}, win.id + " · " + win.class), facts([
          [t("Période", "Period"), date(win.startsAt) + " → " + date(win.endsAt)],
          [t("Mesuré à", "Observed at"), date(win.observedAt)],
          [t("À actualiser avant", "Refresh before"), date(win.refreshAt)],
          [t("Renouvellement", "Next renewal"), win.nextRenewal == null ? unknown : date(win.nextRenewal)],
          [t("Disponible", "Available"), win.available ?? unknown],
          [t("Réservé", "Reserved"), win.reserved], [t("Protégé", "Protected"), win.protected],
          [t("Incertain", "Uncertain"), win.uncertain], [t("Consommé", "Consumed"), win.consumed],
          [t("Montant manquant", "Shortfall"), win.shortfall ?? unknown]
        ])
      ], t("Aucune fenêtre active.", "No active windows."))]
    ]);
  }

  function capacity() {
    let fillSettlement;
    if (can("A16")) {
      const output = live();
      root.append(section(t("Consulter la capacité", "Check capacity"),
        form([id("provider", provider), id("window", t("Identifiant de fenêtre", "Window ID"), undefined, false)],
          t("Afficher la capacité", "Show capacity"), async data => {
            output.replaceChildren();
            output.append(capacitySummary(await api("A16", data)));
          }), output));
    }
    if (can("A17")) {
      const output = live();
      root.append(section(t("Réserver une capacité", "Reserve capacity"),
        form([id("planId", planId), number("revision", t("Révision approuvée", "Approved revision")),
          id("provider", provider, undefined, false), ...windowFields()], t("Réserver", "Reserve"), async data => {
          const {reservation} = await api("A17", data);
          receipt(output, t("Réservation enregistrée", "Reservation recorded"), reservationSummary(reservation));
          fillSettlement?.(reservation);
        }), output));
    }
    if (can("A18")) {
      const output = live();
      const reservationId = id("id", t("Identifiant de réservation", "Reservation ID"));
      const version = number("revision", t("Révision de la réservation", "Reservation revision"));
      const attempt = id("attemptId", attemptId);
      fillSettlement = row => {
        reservationId.input.value = row.id;
        version.input.value = String(row.revision);
        attempt.input.value = row.attemptId;
      };
      const mode = select("usage", t("Consommation", "Usage"), {
        measured:t("Consommation mesurée", "Metered usage"),
        unknown:t("Consommation inconnue", "Unknown usage"),
        cancel:t("Annuler une réservation non attachée", "Cancel an unattached reservation")
      }, "measured");
      const actual = number("actual", t("Consommation mesurée (unité du fournisseur)", "Metered usage (provider units)"), 0);
      const input = el("div", {}, actual.node);
      function toggle() {
        const measured = mode.read() === "measured";
        input.hidden = !measured;
        actual.input.disabled = !measured;
      }
      mode.input.addEventListener("change", toggle);
      toggle();
      const fields = [reservationId, version, attempt, mode, area("reason", reason)];
      root.append(section(t("Rapprocher une réservation", "Reconcile a reservation"),
        form(fields, t("Enregistrer la consommation", "Record usage"), async ({usage, ...data}) => {
          const measured = {cancel:0, unknown:null};
          const response = await api("A18", {...data, actual:usage === "measured" ? actual.read() : measured[usage]});
          fillSettlement(response.reservation);
          receipt(output, t("Consommation enregistrée", "Usage recorded"), reservationSummary(response.reservation),
            facts([[t("Dépassement", "Overrun"), response.overrun ?? unknown]]), capacitySummary(response.capacity));
        }, el("div", {}, grid(fields), input)), output));
    }
    if (!root.childElementCount) root.append(paragraph(unavailable));
  }

  const screens = {
    [acquisitions]: schedule,
    [acquisitions + "/{id}"]: planDetail,
    "/admin/results/{id}": resultDetail,
    "/admin/discoveries/new": discovery,
    "/admin/imports": imports,
    "/admin/evidence/{id}": evidenceDetail,
    "/admin/capacity": capacity
  };
  if (Object.hasOwn(screens, view.path)) await screens[view.path]();
}
