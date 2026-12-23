const identifier = "[a-zA-Z0-9][a-zA-Z0-9_.:\\-]{0,127}";
const idPath = value => encodeURIComponent(value);
const words = value => [...new Set(value.trim().split(/\s+/).filter(Boolean))];
const rights = ["cite", "retain", "display", "translate", "redistribute"];

function pointer(id, revision) {
  if (!id) return null;
  if (!revision) return id;
  const number = Number(revision);
  return {id, revision: String(number) === revision && Number.isSafeInteger(number) && number > 0
    ? number : revision};
}

export async function render(ui) {
  const {root, path, view, actor, lang, t, params, api, el, link, notice, button, detail, report, refresh,
    submissionClosed, submissionNotice} = ui;
  const types = {
    new:t("Nouveau contenu", "New content"), correction:t("Correction", "Correction"),
    relation:t("Relation", "Relation"), source:t("Source", "Source"), objection:t("Objection", "Objection"),
    merge:t("Fusion", "Merge"), split:t("Scission", "Split"), withdrawal:t("Retrait de contenu", "Content withdrawal")
  };
  const stages = {
    draft:t("Brouillon", "Draft"), changes:t("Modifications demandées", "Changes requested"),
    pending:t("En attente d’examen", "Awaiting review"), hold:t("En suspens", "On hold"),
    approved:t("Approuvée", "Approved"), declined:t("Refusée", "Declined"),
    excluded:t("Exclue", "Excluded"), withdrawn:t("Retirée", "Withdrawn"),
    applied:t("Appliquée", "Applied")
  };
  const nextActions = {
    check:t("Vérifier le brouillon", "Check the draft"), revise:t("Préparer une révision", "Prepare a revision"),
    await_review:t("Attendre l’examen", "Await review"), await_reassessment:t("Attendre le réexamen", "Await reassessment")
  };
  const uses = {
    cite:t("Citer", "Cite"), retain:t("Conserver", "Retain"), display:t("Afficher", "Display"),
    translate:t("Traduire", "Translate"), redistribute:t("Redistribuer", "Redistribute")
  };
  const evidenceRoles = {
    support:t("Justificatif", "Support"), contradiction:t("Contradiction", "Contradiction"),
    context:t("Contexte", "Context")
  };
  const yes = t("Oui", "Yes"), no = t("Non", "No");
  const version = t("Révision", "Revision");
  const reasonLabel = t("Motif", "Reason");
  const allowed = id => actor?.founder || actor?.actions?.includes(id);
  const title = (fr, en) => el("h2", {}, t(fr, en));
  const label = (name, field) => el("label", {}, name, field);
  const input = (attrs = {}) => el("input", attrs);
  const idInput = (value = "", required = false) => input({value, required, pattern:identifier, maxlength:128});
  const textArea = (value = "", required = false) => el("textarea", {required, maxlength:4096}, value);
  const empty = (fr, en) => el("p", {class:"muted"}, t(fr, en));
  const unavailable = () => empty("Cette action n’est pas accessible dans votre session.",
    "This action is unavailable in your session.");
  const ref = (id, suffix = "") => "/contribute/" + idPath(id) + suffix;
  const tracker = (id, name = id) => link(ref(id), name);
  const all = () => link("/contribute/", t("Mes contributions", "My contributions"));
  const editorLink = id => link(ref(id, "/edit"), t("Modifier ou soumettre", "Edit or submit"));
  const canEditView = () => !submissionClosed("P06") && ["P06", "P07", "P10", "P11", "P12"].some(allowed);
  const decisionLink = id => allowed("D09") ? link("/admin/decisions/" + idPath(id), id) : id;
  const date = value => typeof value === "number" && Number.isFinite(new Date(value * 1000).getTime())
    ? new Intl.DateTimeFormat(lang, {dateStyle:"medium", timeZone:"UTC"}).format(new Date(value * 1000))
    : String(value ?? "—");
  const status = value => stages[value] ?? value;
  const list = nodes => el("ul", {}, nodes.map(node => el("li", {}, node)));
  const facts = entries => el("dl", {}, entries.filter(([, value]) => value != null && value !== "").map(
    ([name, value]) => [el("dt", {}, name), el("dd", {}, typeof value === "number" ? String(value) : value)]
  ));
  const pointerText = value => typeof value === "string" ? value :
    value ? value.id + " · " + version + " " + value.revision : "";
  const result = () => el("div", {tabindex:"-1"});
  function show(node, ...content) {
    node.replaceChildren(...content.filter(item => item != null && item !== false));
    node.focus();
  }
  function select(options, selected = "", blank) {
    return el("select", {}, blank != null && el("option", {value:"", selected:selected === ""}, blank),
      Object.entries(options).map(([value, name]) => el("option", {value, selected:value === selected}, name)));
  }
  function sayError(error) {
    if (error.status === 401) return report(error);
    const reasons = {
      "Expected a citation locator.":t("Indiquez un repère de citation, comme une page ou un tableau.",
        "Enter a citation locator, such as a page or table."),
      "Evidence is already attached to this claim.":t("Ce justificatif est déjà lié à l’affirmation.",
        "This evidence is already attached to the claim."),
      "Measurement receipt conflict.":t("Ce reçu correspond à une autre mesure. Utilisez un nouvel identifiant.",
        "This receipt belongs to a different measurement. Use a new ID."),
      "Invalid measurement value.":t("Vérifiez la valeur exacte et le point décimal.", "Check the exact value and decimal point."),
      "Measurement is out of bounds.":t("La valeur dépasse les limites de précision admises.",
        "The value exceeds the supported precision limits.")
    };
    const messages = {
      400:t("Vérifiez les valeurs saisies.", "Check the values you entered."),
      403:t("Accès refusé pour cette action ou ce périmètre.", "Access denied for this action or scope."),
      404:t("Référence ou service introuvable dans ce périmètre.", "Reference or service unavailable in this scope."),
      409:t("Conflit de révision ou de référence. Consultez la version actuelle avant de réessayer.",
        "Revision or reference conflict. Check the current version before retrying.")
    };
    notice(reasons[error.message] ?? messages[error.status] ??
      t("Service indisponible. Réessayez.", "Service unavailable. Try again."), true);
  }
  function problem(fr, en) {
    notice(t(fr, en), true);
    return false;
  }
  function submitForm(fields, caption, work) {
    const submit = el("button", {type:"submit"}, caption);
    const form = el("form", {}, fields, submit);
    form.addEventListener("invalid", event => {
      for (let parent = event.target.parentElement; parent && parent !== form; parent = parent.parentElement) {
        if (parent.tagName === "DETAILS") parent.open = true;
      }
    }, true);
    form.addEventListener("submit", async event => {
      event.preventDefault();
      if (submit.disabled) return;
      submit.disabled = true;
      notice();
      let done = false;
      try { done = await work(); } catch (error) { sayError(error); }
      finally { submit.disabled = done === true; }
    });
    return form;
  }
  function action(caption, work, secondary = true) {
    return button(caption, async () => {
      try { await work(); } catch (error) { sayError(error); }
    }, secondary);
  }
  function duplicateHints(ids = []) {
    if (!ids.length) return null;
    return el("div", {}, el("p", {}, t("Contributions semblables", "Similar contributions")),
      list(ids.map(id => allowed("P05") ? tracker(id) : id)));
  }
  function pager(host, load, renderRow, emptyText, first) {
    const rows = el("div");
    let cursor = first.next;
    const more = action(t("Voir la suite", "Load more"), async () => {
      const page = await load(cursor);
      cursor = page.next;
      append(page.items);
      more.hidden = cursor == null || cursor === "";
      if (more.hidden) rows.focus();
    });
    rows.tabIndex = -1;
    function append(items) {
      rows.append(...items.map(renderRow));
    }
    append(first.items);
    more.hidden = cursor == null || cursor === "";
    show(host, rows, more);
    if (!first.items.length) rows.append(el("p", {class:"muted"}, emptyText));
  }

  function browse() {
    if (submissionClosed("P03")) root.append(submissionNotice());
    root.append(el("div", {class:"actions"}, allowed("P03") &&
      link("/contribute/new", t("Nouvelle contribution", "New contribution")),
      (allowed("P01") || allowed("P02")) && link("/proposals/", submissionClosed("P01") ? t("Reçus de mesure", "Measurement receipts") : t("Proposer une mesure", "Measurement proposal")),
      allowed("O18") && link("/inbox/", t("Mes notifications", "My notices"))));
    if (!allowed("P04")) return root.append(unavailable());
    const stage = select(stages, "", t("Toutes", "All"));
    const type = select(types, "", t("Tous", "All"));
    const day = input({type:"date"});
    const output = result();
    async function load() {
      const filter = {owner:actor.id, limit:20, stage:stage.value || undefined,
        type:type.value || undefined, date:day.value || undefined};
      const read = cursor => api("P04", {...filter, cursor});
      pager(output, read, row => el("article", {},
        el("h3", {}, allowed("P05") ? tracker(row.id, types[row.type] ?? row.type) : types[row.type] ?? row.type),
        facts([[t("État", "Status"), status(row.stage)], [version, row.revision], [t("Date UTC", "UTC date"), date(row.time)],
          [reasonLabel, row.reason], [t("Suite", "Next step"), nextActions[row.nextAction]]]), el("small", {}, row.id)),
      t("Aucune contribution pour ces filtres.", "No contributions match these filters."), await read());
    }
    root.append(submitForm(el("div", {class:"grid"}, label(t("État", "Status"), stage),
      label(t("Type", "Type"), type), label(t("Date UTC", "UTC date"), day)),
    t("Filtrer", "Filter"), load), output);
    return load();
  }

  function articleFields(initial = {}) {
    const category = input({value:initial.type ?? "", maxlength:160});
    const exactDate = input({type:"date", value:initial.date ?? ""});
    const granularity = input({value:initial.granularity ?? "", maxlength:160});
    const node = el("details",{},el("summary",{},t("Fiche détaillée et traductions","Article details and translations")),
      el("div",{class:"grid"}, label(t("Catégorie","Category"),category),
        label(t("Date du sujet","Subject date"),exactDate),
        label(t("Périmètre précis","Exact scope"),granularity)));
    const groups = {};
    for (const [key,caption] of [["facts",t("Fait","Fact")],["sections",t("Section","Section")],
                                 ["variants",t("Traduction","Translation")]]) {
      const entries = new Map(), box = el("div");
      const insert = (data = {}) => {
        const row = el("fieldset",{},el("legend",{},caption));
        const fields = {};
        function bind(name, title, control) {
          fields[name] = control;
          row.append(label(title,control));
        }
        if (key !== "variants") bind("id",t("Identifiant stable","Stable ID"),idInput(data.id,true));
        if (key === "facts") {
          bind("label",t("Libellé","Label"),input({value:data.label ?? "",required:true}));
          bind("status",t("État du fait","Fact status"),select({documented:t("Documenté","Documented"),
            unknown:t("Inconnu","Unknown"),uncertain:t("Incertain","Uncertain"),
            contested:t("Contesté","Contested")},data.status ?? "documented"));
          bind("value",t("Valeur","Value"),input({value:String(data.value ?? "")}));
          bind("reason",reasonLabel,textArea(data.reason));
          const sync = () => {
            fields.value.disabled = fields.status.value === "unknown";
            fields.value.required = !fields.value.disabled;
            fields.reason.required = fields.status.value !== "documented";
          };
          fields.status.addEventListener("change",sync);
          sync();
        } else {
          if (key === "sections") bind("heading",t("Titre de section","Section heading"),
            input({value:data.heading ?? "",required:true}));
          else {
            bind("field",t("Champ à traduire","Field to translate"),input({value:data.field ?? "",
              required:true,placeholder:"title, lead, type, section.history.text, fact.size.label"}));
            bind("lang",t("Langue cible","Target language"),
              input({value:data.lang ?? "",required:true,placeholder:"fr-CA"}));
          }
          bind("text",t("Texte","Text"),textArea(data.text,true));
        }
        bind("evidence",t("Justificatifs","Evidence IDs"),
          input({value:(data.evidence ?? []).join(" "),required:key !== "variants"}));
        row.append(action(t("Retirer","Remove"),()=>{ entries.delete(row); row.remove(); }));
        entries.set(row,()=> {
          const value = Object.fromEntries(Object.entries(fields).map(([name,ctrl])=>[name,ctrl.value.trim()]));
          value.evidence = words(value.evidence);
          if (value.status === "unknown") value.value = null;
          else if (key === "facts" && value.value === String(data.value)) value.value = data.value;
          if (!value.reason) delete value.reason;
          return value;
        });
        box.append(row);
      };
      for (const data of initial[key] ?? []) insert(data);
      node.append(box,action("+ " + caption,()=>insert()));
      groups[key] = () => [...entries.values()].map(read=>read());
    }
    return {node, read:()=> {
      const output = {};
      for (const [name,ctrl,old] of [["category",category,"type"],["date",exactDate,"date"],
          ["granularity",granularity,"granularity"]]) {
        if (ctrl.value.trim() || initial[old]) output[name] = ctrl.value.trim() || null;
      }
      for (const [name,read] of Object.entries(groups)) {
        const items = read();
        if (items.length || initial[name]?.length) output[name] = items;
      }
      return output;
    }};
  }

  function draftFields(row) {
    const rich = articleFields(row?.articleFields);
    const title = input({value:row?.title || "", maxlength:160});
    const locale = select({fr:"Français", en:"English"}, row?.locale || lang);
    const statement = textArea(row?.statement, true);
    const sources = input({value:row?.sources?.join(" ") ?? ""});
    const day = input({type:"date", value:typeof row?.time === "string" ? row.time : ""});
    const claims = [];
    const claimRows = el("div");
    const add = action(t("Ajouter une affirmation", "Add a claim"), () => {
      if (claims.length >= 100) return problem("Limite de 100 affirmations.", "Limit of 100 claims.");
      appendClaim();
      claims.at(-1).text.focus();
    });
    function appendClaim(claim = {}) {
      const text = textArea(claim.text, true);
      const evidence = input({value:claim.evidence?.join(" ") ?? ""});
      const kind = select({fact:t("Fait","Fact"), attribution:t("Propos attribués","Attributed statement")}, claim.kind || "fact");
      const heading = input({maxlength:120, value:claim.heading || ""});
      const item = {id:claim.id, original:claim.text, text, evidence, kind, heading};
      const fields = el("fieldset", {},
        el("legend", {}, t("Affirmation", "Claim"), claim.id ? " · " + claim.id : ""),
        label(t("Nature de l’affirmation","Assertion type"),kind),
        label(t("Titre de section","Section heading"),heading),
        label(t("Texte de l’affirmation", "Claim text"), text),
        label(t("Identifiants des justificatifs, séparés par des espaces", "Supporting evidence IDs, separated by spaces"), evidence),
        action(t("Supprimer cette affirmation", "Remove this claim"), () => {
          claims.splice(claims.indexOf(item), 1);
          fields.remove();
          add.focus();
        }));
      claims.push(item);
      claimRows.append(fields);
    }
    if (!row?.measurement) for (const claim of row?.claims ?? []) {
      if (!row.articleFields || !claim.id.startsWith("article-field-")) appendClaim(claim);
    }
    const content = [
      label(t("Titre de la fiche", "Article title"), title),
      label(t("Langue du contenu", "Content language"), locale),
      label(t("Proposition", "Statement"), statement),
      label(t("Identifiants des sources, séparés par des espaces", "Source IDs, separated by spaces"), sources),
      label(t("Date UTC, facultative", "UTC date, optional"), day),
      rich.node,
      el("details", {}, el("summary", {}, t("Affirmations distinctes", "Individual claims")), claimRows, add)
    ];
    function value() {
      const occupied = new Set(claims.map(claim => claim.id));
      let index = 1;
      const entries = claims.map(claim => {
        while (occupied.has("claim-" + index)) index++;
        const id = claim.id ?? "claim-" + index++;
        const followsStatement = claims.length === 1 && claim.id === "claim-1" &&
          claim.original === row?.statement && claim.text.value === claim.original;
        return {id, text:followsStatement ? statement.value.trim() : claim.text.value.trim(),
          kind:claim.kind.value, ...(claim.heading.value.trim() ? {heading:claim.heading.value.trim()} : {}),
          evidence:words(claim.evidence.value)};
      });
      return {...rich.read(), statement:statement.value.trim(), sources:words(sources.value), locale:locale.value,
        ...(title.value.trim() ? {title:title.value.trim()} : {}),
        ...(day.value ? {time:day.value} : {}), ...(entries.length ? {claims:entries} : {})};
    }
    return {content, value};
  }

  function referenceFields(name, value) {
    const id = idInput(typeof value === "string" ? value : value?.id);
    const revision = idInput(typeof value === "object" ? value?.revision : "");
    const fields = el("fieldset", {}, el("legend", {}, name), el("div", {class:"grid"},
      label(t("Identifiant du contenu", "Record ID"), id), label(version, revision)));
    revision.addEventListener("input", () => { id.required = revision.value !== ""; });
    return {fields, id, revision, value:() => pointer(id.value, revision.value)};
  }

  function create() {
    root.append(all());
    if (submissionClosed("P03")) return root.append(submissionNotice());
    if (!allowed("P03")) return root.append(unavailable());
    const type = select(types, "new");
    const target = referenceFields(t("Contenu visé", "Target record"));
    const base = referenceFields(t("Référence de départ", "Base reference"));
    const fields = draftFields();
    const output = result();
    const searchText = input({type:"search", maxlength:4096, required:true});
    const matches = result();
    const instructions = el("p", {});
    const targetFields = el("div", {}, instructions, target.fields, base.fields);
    if (allowed("R01") || ui.operations?.R01?.access === "public") {
      const search = submitForm([label(t("Rechercher un contenu existant", "Find an existing record"), searchText)],
        t("Rechercher", "Search"), async () => {
          const {hits:items} = await api("R01", {text:searchText.value.trim(), lang});
          show(matches, items.length ? list(items.map(row => action(
            row.title + " · " + row.id + " · " + version + " " + row.revision, () => {
              if (type.value === "new") type.value = "correction";
              const destination = type.value==="merge" && target.id.value && target.id.value!==row.id ? base : target;
              destination.id.value = row.id;
              destination.revision.value = row.revision;
              if (type.value === "correction") {
                base.id.value = row.id;
                base.revision.value = row.revision;
              }
              type.dispatchEvent(new Event("change"));
              destination.id.focus();
            }))) : empty("Aucun contenu trouvé.", "No matching records."));
        });
      root.append(search, matches);
    }
    const form = submitForm([label(t("Type", "Type"), type), targetFields, fields.content],
      t("Créer le brouillon", "Create draft"), async () => {
        const row = await api("P03", {type:type.value, ...fields.value(),
          ...(type.value !== "new" ? {target:target.value(), base:base.value()} : {})});
        show(output, el("p", {}, t("Brouillon créé", "Draft created"), " · ", row.id, " · ", version, " ", String(row.revision)),
          allowed("P05") && el("div", {class:"actions"}, tracker(row.id, t("Voir le suivi", "View tracking")),
            canEditView() && editorLink(row.id)), duplicateHints(row.duplicateHints));
        return true;
      });
    function updateType() {
      for (const field of [target.fields, base.fields]) field.disabled = type.value === "new";
      const merge = type.value === "merge", split = type.value === "split";
      instructions.textContent = merge ? t("Sélectionnez la fiche à conserver puis celle à absorber. Rédigez le contenu réuni.",
        "Pick the surviving article first, then the one to absorb. Write the combined content.") :
        split ? t("Sélectionnez la fiche d’origine. La nouvelle fiche détaillera un de ses éléments.",
          "Choose the original article. The new article will cover one of its parts.") : "";
      base.fields.hidden = split;
      if (split) base.id.value = base.revision.value = "";
      target.id.required = merge || split || target.revision.value !== "";
      base.id.required = merge || type.value === "correction" || base.revision.value !== "";
      target.revision.required = merge || split;
      base.revision.required = merge;
      targetFields.hidden = type.value === "new";
    }
    type.addEventListener("change", updateType);
    updateType();
    root.append(form, output);
  }

  function measurements() {
    root.append(all());
    if (submissionClosed("P01")) root.append(submissionNotice());
    if (!allowed("P01") && !allowed("P02")) return root.append(unavailable());
    function receipt(node, response) {
      const disposition = {needs_qualification:t("À qualifier", "Needs qualification"), hold:stages.hold};
      show(node, facts([[t("Reçu", "Receipt"), response.proposal_id],
        [t("Mesure", "Measurement"), response.change.value + " " + response.change.unit],
        [t("État à la réception", "Status at receipt"), disposition[response.disposition] ?? response.disposition],
        [t("Enregistrée le (UTC)", "Recorded at (UTC)"), response.recorded_at],
        [version, response.revision]]), allowed("P05") &&
        tracker(response.proposalId, t("Suivre cette contribution", "Track this contribution")), detail(response));
    }
    const lookupId = idInput("", true);
    if (allowed("P01")) {
      const external = idInput("P-" + crypto.randomUUID().replaceAll("-", ""), true);
      const base = input({pattern:"[a-f0-9]{40}", maxlength:40, required:true});
      const target = idInput("", true), revision = idInput("", true);
      const measure = input({pattern:"-?[0-9]+(\\.[0-9]+)?([eE][+\\-]?[0-9]+)?", maxlength:96, required:true});
      const unit = select({mm:"mm", ms:"ms"}, "mm");
      const factId = idInput("", false);
      const refs = input();
      const legacy = [];
      const legacyRows = el("div");
      const addSource = action(t("Ajouter une référence d’édition", "Add an edition reference"), () => {
        if (legacy.length >= 4) return problem("Limite de quatre sources.", "Limit of four sources.");
        const source = idInput("", true), edition = idInput("", true);
        const digest = input({pattern:"[a-f0-9]{64}", maxlength:64, required:true});
        const role = select({indispensable:t("Indispensable", "Indispensable"), supplementary:t("Complémentaire", "Supplementary")}, "indispensable");
        const retention = select({retain:t("Copie conservée", "Retained copy"), reference_only:t("Référence seule", "Reference only")}, "retain");
        const read = () => ({source_id:source.value, revision:edition.value, sha256:digest.value,
          role:role.value, retention:retention.value});
        const row = el("fieldset", {}, el("legend", {}, t("Référence d’édition", "Edition reference")),
          label(t("Source", "Source"), source), label(t("Édition", "Edition"), edition),
          label(t("Empreinte SHA-256", "SHA-256 digest"), digest), label(t("Rôle", "Role"), role),
          label(t("Conservation", "Retention"), retention),
          action(t("Supprimer", "Remove"), () => { legacy.splice(legacy.indexOf(read), 1); row.remove(); addSource.focus(); }));
        legacy.push(read);
        legacyRows.append(row);
        source.focus();
      });
      const output = result();
      const form = submitForm([
        label(t("Identifiant du reçu", "Receipt ID"), external),
        label(t("Identifiant du fait (requis si plusieurs mesures ont la même unité)",
          "Fact ID (required for multiple measurements with the same unit)"), factId),
        label(t("Commit de référence (40 caractères hexadécimaux)", "Base commit (40 hex characters)"), base),
        el("div", {class:"grid"}, label(t("Contenu mesuré", "Measured record"), target), label(version, revision),
          label(t("Valeur exacte (point décimal)", "Exact value (decimal point)"), measure), label(t("Unité", "Unit"), unit)),
        label(t("Identifiants des justificatifs, séparés par des espaces", "Evidence IDs, separated by spaces"), refs),
        el("details", {}, el("summary", {}, t("Références d’édition", "Edition references")), legacyRows, addSource)
      ], t("Proposer la mesure", "Submit measurement"), async () => {
        const sources = [...words(refs.value), ...legacy.map(read => read())];
        if (!sources.length || sources.length > 4) return problem("Saisissez une à quatre sources.", "Enter one to four sources.");
        const answer = await api("P01", {proposal_id:external.value, base:base.value,
          target:pointer(target.value, revision.value), change:{kind:"replace_measurement", value:measure.value, unit:unit.value,
            ...(factId.value ? {factId:factId.value} : {})}, sources});
        lookupId.value = answer.proposal_id;
        receipt(output, answer);
        return true;
      });
      root.append(el("section", {}, title("Nouvelle mesure", "New measurement"), form, output));
    }
    if (allowed("P02")) {
      const output = result();
      root.append(el("section", {}, title("Retrouver un reçu", "Find a receipt"),
        submitForm(label(t("Identifiant du reçu", "Receipt ID"), lookupId), t("Consulter", "Look up"),
          async () => receipt(output, await api("P02", {id:lookupId.value}))), output));
    }
  }

  function proposalSummary(data) {
    const row = data.proposal;
    const attachments = row.attachments ?? [];
    const changes = Object.entries(data.diff).map(([field, change]) => {
      const fieldNames = {
        statement:t("Proposition", "Statement"), claims:t("Affirmations", "Claims"),
        target:t("Contenu visé", "Target record"), base:t("Référence de départ", "Base reference"),
        evidence:t("Justificatifs", "Evidence"), measurement:t("Mesure", "Measurement")
      };
      const readable = value => {
        if (value == null) return "—";
        if (field === "claims") return value.map(claim => claim.text).join(" · ") || "—";
        if (field === "measurement") return value.value + " " + value.unit;
        if (Array.isArray(value)) return value.join(", ") || "—";
        return pointerText(value);
      };
      return el("li", {}, el("strong", {}, fieldNames[field] ?? field),
        el("p", {}, t("Avant", "Before"), " · ", readable(change.before)),
        el("p", {}, t("Après", "After"), " · ", readable(change.after)));
    });
    return el("article", {},
      el("h2", {}, types[row.type] ?? row.type),
      el("p", {}, row.statement),
      facts([[t("État", "Status"), status(row.status)], [version, row.revision],
        [t("Dernière révision", "Latest revision"), data.currentRevision],
        [t("Motif de la décision","Decision reason"), data.decisionReason],
        [t("Date UTC", "UTC date"), date(row.time)], [reasonLabel, row.reason],
        [t("Réponse aux observations", "Response to findings"), row.response === row.reason ? null : row.response],
        [t("Contenu visé", "Target record"), pointerText(row.target)],
        [t("Référence de départ", "Base reference"), pointerText(row.base)],
        [t("Suite", "Next step"), nextActions[data.nextAction]],
        [t("Décision actuelle", "Current decision"), data.decisionId ? decisionLink(data.decisionId) : null],
        [t("Décision précédente", "Previous decision"), row.previousDecisionId ? decisionLink(row.previousDecisionId) : null]]),
      el("h3", {}, t("Affirmations et justificatifs", "Claims and supporting evidence")),
      list(row.claims.map(claim => el("div", {},
        el("p", {}, claim.text),
        el("small", {}, (claim.evidence ?? []).join(", ") || t("Aucun justificatif.", "No supporting evidence."))))),
      attachments.length > 0 && el("div", {}, el("h3", {}, t("Pièces liées et provenance", "Attachments and provenance")),
        list(attachments.map(item => facts([[t("Justificatif", "Evidence"), item.evidenceId],
          [t("Rôle", "Role"), evidenceRoles[item.role]], [t("Affirmation", "Claim"), item.claimId],
          [t("Origine", "Origin"), item.origin], [t("Sources en amont", "Upstream sources"), item.upstream?.join(", ")]])))),
      el("h3", {}, t("Changements depuis la révision précédente", "Changes since the previous revision")),
      changes.length ? el("ul", {}, changes) : empty("Aucun changement de contenu.", "No content changes."),
      detail(data));
  }

  function editDraft(row) {
    const fields = draftFields(row);
    const reason = textArea("", true), response = textArea();
    const base = referenceFields(t("Référence de départ", "Base reference"), row.base);
    const target = referenceFields(t("Contenu visé", "Target record"), row.target);
    const replacement = () => ({...fields.value(), base:base.value(), target:target.value()});
    const saved = JSON.stringify(replacement());
    const changed = () => JSON.stringify(replacement()) !== saved || reason.value.trim() || response.value.trim();
    base.id.required = row.type === "correction";
    base.id.addEventListener("input", () => { if (row.type === "correction") base.id.required = true; });
    base.revision.addEventListener("input", () => { if (row.type === "correction") base.id.required = true; });
    const section = el("section", {}, title("Nouvelle révision", "New revision"),
      row.attachments?.length ? el("p", {}, t(
        "Une nouvelle révision efface les liens de contexte et de contradiction. Vous pourrez les rattacher ensuite.",
        "A new revision clears context and contradiction attachments. You can attach them again afterward.")) : null,
      submitForm([...fields.content, ...(row.type === "new" ? [] : [target.fields, base.fields]), label(reasonLabel, reason),
        label(t("Réponse aux observations, facultative", "Response to findings, optional"), response)],
      t("Enregistrer la révision", "Save revision"), async () => {
        await api("P06", {id:row.id, revision:row.revision, reason:reason.value.trim(),
          ...(response.value.trim() ? {response:response.value.trim()} : {}), replacement:replacement()});
        refresh();
        return true;
      }));
    return {section, changed};
  }

  function blockers(items = []) {
    if (!items.length) return null;
    return list(items.map(item => item.claimId + " · " +
      (item.reason === "Requires authenticated retained support."
        ? t("Un justificatif authentifié et conservé est requis.", "Authenticated retained support is required.") : item.reason)));
  }

  function checkDraft(row, canProceed) {
    const output = result();
    async function runCheck() {
      const check = await api("P07", {id:row.id, revision:row.revision});
      show(output, el("p", {}, check.eligible ? t("Brouillon admissible à la soumission.", "Draft eligible for submission.")
        : t("Des justificatifs bloquent la soumission.", "Evidence issues block submission.")),
      blockers(check.blockers), duplicateHints(check.duplicates),
      check.contradictions.length > 0 && el("div", {}, el("p", {}, t("Contradictions signalées", "Reported contradictions")),
        list(check.contradictions.map(item => item.proposalId && allowed("P05") ?
          tracker(item.proposalId, t("Mesure différente", "Different measurement") + " · " + item.proposalId) : item.evidenceId ?? item.proposalId))),
      detail(check), check.eligible && allowed("P08") && action(t("Soumettre pour examen", "Submit for review"), async () => {
        if (!canProceed()) return;
        const answer = await api("P08", {id:row.id, revision:row.revision, checkId:check.checkId});
        if (!answer.submitted) {
          show(output, el("p", {}, t("Les justificatifs ont changé ou sont insuffisants. Relancez la vérification.",
            "Evidence changed or is insufficient. Run the check again.")), blockers(answer.blockers), detail(answer));
          return;
        }
        checkButton.disabled = true;
        show(output, el("p", {}, t("Contribution soumise. Examen", "Contribution submitted. Review"),
          " · ", answer.reviewId), tracker(row.id, t("Voir le suivi", "View tracking")), detail(answer));
      }, false));
    }
    const checkButton = action(t("Vérifier la révision enregistrée", "Check the saved revision"), runCheck, false);
    return el("section", {}, title("Vérification et soumission", "Check and submit"), checkButton, output);
  }

  function evidenceTools(row, canAttach, canProceed) {
    const holder = el("section", {}, title("Justificatifs", "Evidence"));
    const attachId = idInput("", true);
    if (allowed("P11")) {
      const evidenceId = idInput("", true);
      const purpose = select(uses, "cite");
      const output = result();
      holder.append(el("h3", {}, t("Consulter les droits", "Check usage rights")),
        submitForm([label(t("Identifiant du justificatif", "Evidence ID"), evidenceId),
          label(t("Usage souhaité", "Intended use"), purpose)], t("Consulter", "Look up"), async () => {
          const item = await api("P11", {id:evidenceId.value, purpose:purpose.value});
          const omissions = {
            "Independent verification required.":t("Vérification indépendante requise.", "Independent verification required."),
            "This use is restricted or its grant has expired.":t("Usage restreint ou autorisation expirée.", "Use restricted or grant expired."),
            "The evidence record contains citation metadata.":t("La fiche contient les métadonnées de citation.", "The record contains citation metadata.")
          };
          show(output, facts([[t("Source", "Source"), item.source], [t("Édition", "Edition"), item.edition],
            [version, item.revision], [t("Repère de citation", "Citation locator"), item.locator],
            [t("Origine", "Origin"), item.origin], [t("Sources en amont", "Upstream sources"), item.upstream?.join(", ")],
            [t("Usage autorisé", "Use allowed"), item.allowed ? yes : no],
            [t("Limite", "Limitation"), omissions[item.omissionReason] ?? item.omissionReason]]), detail(item));
          if (canAttach && !attachId.value) attachId.value = item.evidenceId;
        }), output);
    }
    if (canAttach && allowed("P10")) {
      const labels = {
        source:t("Source", "Source"), edition:t("Édition", "Edition"), digest:t("Empreinte SHA-256", "SHA-256 digest"),
        locator:t("Repère de citation (page, tableau…)", "Citation locator (page, table…)"),
        origin:t("Origine", "Origin"), upstream:t("Identifiants des sources en amont, séparés par des espaces",
          "Upstream evidence IDs, separated by spaces")
      };
      const fields = {source:input({required:true,maxlength:512}), edition:input({required:true,maxlength:512}),
        digest:input({required:true,pattern:"[a-f0-9]{64}",maxlength:64}),
        locator:input({required:true,maxlength:1024}), origin:input({required:true,maxlength:512}), upstream:input()};
      const custody = select({retained:t("Copie conservée", "Retained copy"), external:t("Référence externe", "External reference")}, "retained");
      const checks = Object.fromEntries(rights.map(right => [right, input({type:"checkbox"})]));
      const output = result();
      custody.addEventListener("change", () => {
        checks.retain.disabled = custody.value === "external";
        if (checks.retain.disabled) checks.retain.checked = false;
      });
      const registration = submitForm([
        el("div", {class:"grid"}, Object.entries(fields).map(([key, field]) => label(labels[key], field))),
        label(t("Conservation", "Custody"), custody),
        el("fieldset", {}, el("legend", {}, t("Usages déclarés", "Declared uses")), rights.map(right =>
          el("label", {class:"row"}, checks[right], uses[right])))
      ], t("Enregistrer le justificatif", "Register evidence"), async () => {
        const values = Object.fromEntries(Object.entries(fields).map(([key, field]) => [key, field.value.trim()]));
        const item = await api("P10", {...values, upstream:words(values.upstream), custody:custody.value,
          rights:Object.fromEntries(rights.map(right => [right, checks[right].checked]))});
        if (!attachId.value) attachId.value = item.evidenceId;
        show(output, el("p", {}, t("Justificatif enregistré. Vérification indépendante requise.",
          "Evidence registered. Independent verification required.")), facts([
          [t("Justificatif", "Evidence"), item.evidenceId], [version, item.revision],
          [t("Référence de vérification", "Verification reference"), item.verificationId]]), detail(item));
        return true;
      });
      holder.append(el("details", {}, el("summary", {}, t("Enregistrer un justificatif", "Register evidence")), registration, output));
    }
    if (canAttach && allowed("P12")) {
      const role = select(evidenceRoles, "support");
      const choices = Object.fromEntries(row.claims.map(claim => [claim.id, claim.text]));
      const claim = select(choices, row.claims.length === 1 ? row.claims[0].id : "", t("Choisir", "Choose"));
      holder.append(el("h3", {}, t("Lier un justificatif à la révision", "Attach evidence to this revision")),
        submitForm([label(t("Identifiant du justificatif", "Evidence ID"), attachId),
          label(t("Rôle", "Role"), role), label(t("Affirmation", "Claim"), claim)], t("Lier", "Attach"), async () => {
          if (role.value === "support" && !claim.value) return problem("Choisissez une affirmation à justifier.",
            "Choose a claim for the supporting evidence.");
          if (!canProceed()) return;
          await api("P12", {id:row.id, revision:row.revision, evidenceId:attachId.value, role:role.value,
            ...(claim.value ? {claimId:claim.value} : {})});
          refresh();
          return true;
        }));
    }
    return holder;
  }

  function withdrawal(row) {
    const reason = textArea("", true), output = result();
    return el("section", {}, title("Retirer la soumission", "Withdraw submission"),
      submitForm(label(reasonLabel, reason), t("Retirer", "Withdraw"), async () => {
        const answer = await api("P09", {id:row.id, revision:row.revision, reason:reason.value.trim()});
        show(output, answer.decisionId
          ? el("p", {}, t("Une décision est en vigueur", "A decision is in effect"), " · ", decisionLink(answer.decisionId))
          : el("p", {}, t("Soumission retirée.", "Submission withdrawn.")),
        tracker(row.id, t("Actualiser le suivi", "Reload tracking")), detail(answer));
        return true;
      }), output);
  }

  function challenge(decisionId) {
    const reason = textArea("", true), evidence = input(), requestedReview = textArea(), output = result();
    return el("section", {}, title("Contester la décision", "Challenge decision"),
      submitForm([label(reasonLabel, reason), label(t("Identifiants des justificatifs, séparés par des espaces",
        "Evidence IDs, separated by spaces"), evidence),
      label(t("Examen demandé, facultatif", "Requested review, optional"), requestedReview)],
      t("Envoyer la contestation", "Submit challenge"), async () => {
        const answer = await api("D10", {id:decisionId, reason:reason.value.trim(), evidence:words(evidence.value),
          ...(requestedReview.value.trim() ? {requestedReview:requestedReview.value.trim()} : {})});
        show(output, el("p", {}, t("Contestation transmise pour arbitrage.", "Challenge sent for adjudication.")),
          facts([[t("Identifiant de suivi", "Tracking ID"), answer.id], [version, answer.revision]]), detail(answer));
        return true;
      }), output);
  }

  async function draft() {
    const editing = view.path.endsWith("/edit");
    root.append(el("div", {class:"actions"}, all(), editing && tracker(path.id, t("Voir le suivi", "View tracking"))));
    if (!allowed("P05")) return root.append(unavailable());
    const selected = editing ? null : params.get("revision");
    const revision = selected == null ? undefined : Number(selected);
    if (selected != null && (!/^[1-9][0-9]*$/.test(selected) || !Number.isSafeInteger(revision))) {
      root.append(tracker(path.id, t("Ouvrir la révision actuelle", "Open current revision")));
      return problem("La révision demandée est invalide.", "The requested revision is invalid.");
    }
    if (selected != null) root.append(tracker(path.id, t("Ouvrir la révision actuelle", "Open current revision")));
    let data;
    try {
      data = await api("P05", {id:path.id, revision});
    } catch (error) {
      if (selected != null && error.status === 400) {
        return problem("La révision historique n’a pas pu être lue. La révision actuelle reste accessible.",
          "The historical revision could not be read. You can still open the current revision.");
      }
      throw error;
    }
    const row = data.proposal;
    const current = row.revision === data.currentRevision;
    const editable = current && row.owner === actor.id && ["draft", "changes"].includes(row.status);
    root.append(proposalSummary(data));
    if (editable) root.append(el("div", {class:"actions"},
      allowed("L01") && link(ref(row.id, "/relations"), t("Liens et besoins", "Relations and needs")),
      allowed("C01") && ["new","source","correction","relation","merge","split"].includes(row.type)
        && link(ref(row.id, "/composition"), "Composition")));
    if (editing) {
      const canChange = editable && !submissionClosed("P06");
      if (submissionClosed("P06")) root.append(submissionNotice());
      const editor = canChange && !row.measurement && allowed("P06") ? editDraft(row) : null;
      const canProceed = () => !editor?.changed() || problem(
        "Enregistrez vos modifications avant de continuer.", "Save your edits before continuing.");
      if (editor) root.append(editor.section);
      if (canChange && row.measurement && allowed("P01")) root.append(link("/proposals/",
        t("Préparer une nouvelle mesure", "Prepare a new measurement")));
      if (allowed("P11") || (canChange && (allowed("P10") || allowed("P12")))) {
        root.append(evidenceTools(row, canChange, canProceed));
      }
      if (canChange && allowed("P07")) root.append(checkDraft(row, canProceed));
      return;
    }
    const history = el("div", {class:"actions"},
      row.revision > 1 && link(ref(row.id, "?revision=" + (row.revision - 1)), t("Révision précédente", "Previous revision")),
      !current && link(ref(row.id, "?revision=" + (row.revision + 1)), t("Révision suivante", "Next revision")),
      editable && canEditView() && editorLink(row.id));
    root.append(history);
    if (allowed("P11")) root.append(evidenceTools(row, false));
    if (current && row.owner === actor.id && row.status === "pending" && allowed("P09")) root.append(withdrawal(row));
    if (current && data.decisionId && allowed("D10")) root.append(challenge(data.decisionId));
  }

  function inbox() {
    root.append(all());
    if (!allowed("O18")) return root.append(unavailable());
    const state = select({unread:t("À lire", "Unread"), acknowledged:t("Avec accusé", "Acknowledged")},
      "", t("Tous les états", "All states"));
    const output = result();
    const kinds = {
      request:t("Demande", "Request"), assignment:t("Affectation", "Assignment"),
      "decision-challenge":t("Contestation", "Challenge"), correction:t("Correction", "Correction")
    };
    function row(item) {
      const article = el("article", {}, el("h3", {}, item.title || kinds[item.kind] || t("Notification", "Notice")));
      const receipt = result();
      const recipient = actor.id;
      const seen = item.acknowledged === true || (item.state ?? item.status) === "acknowledged";
      const acknowledgment = el("span", {}, seen ? yes : no);
      const links = el("div", {class:"actions"},
        item.proposalId && allowed("P05") && tracker(item.proposalId, t("Ouvrir la contribution", "Open contribution")),
        item.requestId && allowed("A21") && link("/requests/" + idPath(item.requestId), t("Ouvrir la demande", "Open request")),
        item.reviewId && allowed("D03") && link("/admin/reviews/" + idPath(item.reviewId), t("Ouvrir l’examen", "Open review")),
        item.decisionId && allowed("D09") && decisionLink(item.decisionId));
      article.append(item.message ? el("p", {}, item.message) : el("p", {}, item.reason ?? item.ground ?? ""),
        facts([[t("Notification", "Notice"), item.id], [version, item.revision],
          [t("Accusé de réception", "Acknowledgment"), acknowledgment]]), links);
      if (!seen && allowed("O19")) {
        const acknowledge = action(t("Accuser réception", "Acknowledge"), async () => {
          const answer = await api("O19", {id:item.id, revision:item.revision, recipient});
          acknowledgment.textContent = yes;
          show(receipt, el("p", {}, t("Réception confirmée", "Receipt acknowledged"), " · ", answer.id,
            " · ", version, " ", String(answer.revision)));
          acknowledge.remove();
        }, false);
        article.append(acknowledge, receipt);
      }
      return article;
    }
    async function load() {
      const filters = {recipient:actor.id, state:state.value || undefined};
      const read = cursor => api("O18", {...filters, cursor});
      pager(output, read, row, t("Aucune notification.", "No notices."), await read());
    }
    root.append(submitForm(label(t("État de réception", "Receipt status"), state), t("Filtrer", "Filter"), load), output);
    return load();
  }

  try {
    switch (view.path) {
      case "/proposals/": return measurements();
      case "/contribute/new": return create();
      case "/contribute/": return await browse();
      case "/inbox/": return await inbox();
      case "/contribute/{id}":
      case "/contribute/{id}/edit": return await draft();
    }
  } catch (error) {
    sayError(error);
  }
}
