const ID = "[A-Za-z0-9][A-Za-z0-9_.:\\-]{0,127}";
const KEY = "[A-Za-z0-9][A-Za-z0-9_\\-]{0,63}";
const ASSET = "[a-z0-9][a-z0-9\\-]{0,63}";
const RENDITION = "[a-z0-9][a-z0-9_\\-]{0,63}";
const CLASSIFICATIONS = ["is_a", "instance_of", "has_subtype", "has_instance"];
const EDITABLE = ["draft", "changes"];
const copy = value => structuredClone(value);
const localized = (values, lang) => values?.[lang] || values?.[lang === "fr" ? "en" : "fr"] || "";

function controls(ui) {
  const {el, t} = ui;
  const field = (label, node) => el("label", {}, label, node);
  const actions = (...items) => el("div", {class:"actions"}, items);
  const live = () => el("div", {"aria-live":"polite"});
  const section = (title, ...items) => el("section", {}, el("h2", {}, title), items);
  const choice = (choices, value, change) => {
    const node = el("select", {}, Object.entries(choices).map(([id, label]) =>
      el("option", {value:id, selected:id === value}, label)));
    node.addEventListener("change", () => change(node.value));
    return node;
  };
  const lookup = (label, choices, value, change) => field(label, choice(choices, value, change));
  const entry = (label, value, store, opts = {}) => {
    const {multiline, required = true, ...attrs} = opts;
    const node = multiline ? el("textarea", {required, ...attrs}, value ?? "") :
      el("input", {required, value:value ?? "", ...attrs});
    node.addEventListener("input", () => {
      node.setCustomValidity("");
      store(node.type === "number" && node.value ? node.valueAsNumber : node.value);
    });
    return field(label, node);
  };
  const bind = (label, row, key, opts, change = () => {}) =>
    entry(label, row[key], value => {row[key] = value; change();}, opts);
  const check = (label, checked, change) => field(el("span", {}, label),
    el("input", {type:"checkbox", checked, onchange:event => change(event.target.checked)}));
  const validate = node => {
    for (const input of node.querySelectorAll("input, textarea, select")) {
      if (!input.willValidate) continue;
      if (["text", "textarea"].includes(input.type) || input.tagName === "TEXTAREA") {
        input.setCustomValidity(input.required && !input.value.trim() ?
          t("Saisissez une valeur.", "Enter a value.") : "");
      }
      if (!input.validity.valid) {
        let panel = input.closest("details");
        while (panel) {
          panel.open = true;
          panel = panel.parentElement.closest("details");
        }
        input.reportValidity();
        return false;
      }
    }
    return true;
  };
  const failure = (error, conflict) => {
    if (error.status !== 409) throw error;
    if (!conflict.children.length) {
      conflict.append(el("p", {}, t("Le serveur a signalé un conflit. Vos modifications restent dans cette vue.",
        "The server reported a conflict. Your edits are still in this view.")));
    }
    ui.notice(error.message, true);
  };
  const confirmReload = () => globalThis.confirm(t(
    "Recharger le brouillon et abandonner les modifications locales ?", "Reload the draft and discard local edits?"));
  return {field, actions, live, section, choice, lookup, entry, bind, check, validate, failure, confirmReload};
}

const QUESTIONS_FR = {
  classification:"Quels types ou classes décrivent le sujet ?",
  parts:"Que contient ce sujet et de quoi fait-il partie ?",
  context:"Quelles personnes, quels lieux, quelles œuvres ou quels autres sujets lui donnent son contexte ?",
  unexpected:"Quels autres liens ressortent des éléments consultés ?",
  "event.organizers":"Qui a organisé l’événement ?",
  "event.participants":"Qui y a participé et dans quel rôle ?",
  "event.place":"Où a-t-il eu lieu ?",
  "person.roles":"Quels rôles et affiliations sont étayés ?",
  "person.works":"Qu’a créé la personne ou à quoi a-t-elle contribué ?",
  "organization.members":"Qui a fondé, dirigé ou rejoint l’organisation ?",
  "organization.activities":"Quelles activités l’organisation a-t-elle menées ?",
  "place.location":"Quels lieux le contiennent et comment cela a-t-il évolué ?",
  "work.creators":"Qui a créé ou interprété l’œuvre ?",
  "work.editions":"Quelles versions, éditions ou adaptations sont liées ?",
  "software.versions":"Quelles versions ou variantes sont pertinentes ?",
  "software.dependencies":"Quelles dépendances ou plateformes sont pertinentes pour cette version ?"
};

async function relations(ui, c) {
  const {root, t, el, api, button, notice, path:{id}, lang} = ui;
  const can = op => ui.actor.actions.includes(op);
  const writable = can("L02");
  const {section, actions, live, lookup, entry, bind, check, validate, failure, confirmReload} = c;
  const form = el("div"), requests = el("div"), conflict = live(), feedback = live();
  const evidenceOptions = el("datalist", {id:"editor-evidence-ids"});
  const types = {
    event:t("Événement","Event"), person:t("Personne","Person"), organization:t("Organisation","Organization"),
    place:t("Lieu","Place"), work:t("Œuvre","Work"), software:t("Logiciel","Software")
  };
  const states = {
    "":t("Sans réponse","Unanswered"), findings:t("Constats","Findings"),
    "no-evidence":t("Aucune preuve trouvée","No evidence found"),
    "supported-absence":t("Absence étayée","Supported absence"),
    inapplicable:t("Sans objet","Inapplicable"), deferred:t("Reporté","Deferred")
  };
  const assertions = {relation:t("Relation","Relation"), mention:t("Mention","Mention"),
    classification:t("Classification","Classification")};
  const resolutions = {known:t("Sujet identifié","Known subject"), ambiguous:t("Identité incertaine","Ambiguous identity"),
    gap:t("Besoin de connaissance","Knowledge gap")};
  const qualifications = {
    "missing-from-projection":t("Absent du référentiel consulté","Missing from the reading projection"),
    unknown:t("Inconnu","Unknown"), inaccessible:t("Inaccessible","Inaccessible"),
    disputed:t("Contesté","Disputed"), indeterminable:t("Indéterminable","Indeterminable")
  };
  const representations = {"within-subject":t("Dans le sujet","Within the subject"),
    "separate-record":t("Fiche distincte","Separate record"), undecided:t("À décider","Undecided")};
  const followUps = {"intake-only":t("Consigner seulement","Record only"), reassess:t("Réexaminer","Reassess"),
    investigate:t("Enquêter","Investigate")};
  const classKinds = {is_a:t("Est un type de","Is a type of"), instance_of:t("Est une instance de","Is an instance of"),
    has_subtype:t("A pour sous-type","Has subtype"), has_instance:t("A pour instance","Has instance")};
  const reasonLabel = t("Motif","Reason");
  let current, drafts, selected, dirty, busy = false, saveReason = "";

  const modified = () => {dirty = true; requests.replaceChildren();};
  const rule = (label, row, key, attrs) => bind(label, row, key, attrs, modified);
  const question = key => lang === "fr" ? QUESTIONS_FR[key] || current.questions[key] : current.questions[key];

  function evidenceEditor(records, required) {
    const list = el("div");
    function draw() {
      list.replaceChildren(...records.map((item, index) => el("fieldset", {},
        el("legend", {}, t("Référence de preuve","Evidence reference")),
        rule(t("Identifiant de preuve jointe","Attached evidence ID"), item, "id",
          {pattern:ID, list:"editor-evidence-ids"}),
        rule(t("Emplacement dans la source","Location in source"), item, "locator", {maxlength:1024}),
        writable && button(t("Retirer la preuve","Remove evidence"), () => {
          records.splice(index, 1); modified(); draw();
        }, true))),
        ...(writable && records.length < 20 ? [button(t("Ajouter une preuve","Add evidence"), () => {
          records.push({id:"", locator:""}); modified(); draw(); list.querySelector("fieldset:last-of-type input")?.focus();
        }, true)] : []));
    }
    draw();
    return el("div", {}, required && el("p", {}, t("Citez une preuve conservée et authentifiée indépendamment.",
      "Cite independently authenticated retained evidence.")), list);
  }

  function assessmentEditor(row) {
    const trigger = el("div");
    const showTrigger = () => trigger.replaceChildren(row.followUp === "reassess" ?
      rule(t("Déclencheur du réexamen","Reassessment trigger"), row, "trigger", {maxlength:1024}) : "");
    showTrigger();
    return el("fieldset", {}, el("legend", {}, t("Évaluer le besoin","Assess the gap")),
      rule(t("Impact","Impact"), row, "impact", {maxlength:1024}),
      rule(t("Incertitude","Uncertainty"), row, "uncertainty", {maxlength:1024}),
      rule(t("Coût","Cost"), row, "cost", {maxlength:1024}),
      rule(t("Granularité","Granularity"), row, "granularity", {maxlength:1024}),
      lookup(t("Représentation","Representation"), representations, row.representation, value => {
        row.representation = value; modified();
      }),
      lookup(t("Suite","Follow-up"), followUps, row.followUp, value => {
        row.followUp = value; modified(); showTrigger();
      }),
      rule(t("Justification de la suite","Follow-up rationale"), row, "rationale", {maxlength:1024}), trigger);
  }

  function findingEditor(row, remove) {
    const fields = el("div"), dynamic = el("div"), kind = el("div"), optional = el("div");
    let candidates = (row.candidates || []).join(", ");
    const drawKind = () => {
      kind.replaceChildren(row.assertion === "classification" ?
        lookup(t("Type de classification","Classification kind"), classKinds,
          CLASSIFICATIONS.includes(row.kind) ? row.kind : CLASSIFICATIONS[0], value => {
            row.kind = value; modified();
          }) : rule(t("Type de lien (ex. related_to)","Link kind (e.g. related_to)"), row, "kind",
          {pattern:"[a-z][a-z0-9]*(?:_[a-z0-9]+)*", maxlength:64}));
    };
    const drawAssessment = () => {
      optional.replaceChildren(row.resolution === "gap" ? assessmentEditor(row.assessment) :
        check(t("Évaluer la suite","Assess follow-up"), Boolean(row.assessment), on => {
          if (on) row.assessment = {representation:"undecided", followUp:"intake-only"};
          else delete row.assessment;
          modified(); drawAssessment();
        }), row.assessment && row.resolution !== "gap" && assessmentEditor(row.assessment));
    };
    const drawResolution = () => {
      if (row.resolution === "known") dynamic.replaceChildren(
        rule(t("Identifiant du sujet cible","Target subject ID"), row, "target", {pattern:ID}));
      else if (row.resolution === "ambiguous") dynamic.replaceChildren(entry(
        t("Candidats (identifiants séparés par des virgules)","Candidates (comma-separated IDs)"),
        candidates, value => {candidates = value; row.candidates = value.split(",").map(x => x.trim()).filter(Boolean); modified();},
        {required:false}));
      else {
        row.qualification ??= "unknown";
        row.assessment ??= {representation:"undecided", followUp:"intake-only"};
        dynamic.replaceChildren(lookup(t("Qualification","Qualification"), qualifications, row.qualification, value => {
          row.qualification = value; modified();
        }), rule(t("Question à résoudre","Question to resolve"), row, "requestText", {multiline:true, maxlength:2048}));
      }
      fields.replaceChildren(evidenceEditor(row.evidence, row.resolution === "known" && row.assertion !== "mention"));
      drawAssessment();
    };
    drawKind(); drawResolution();
    return el("fieldset", {}, el("legend", {}, t("Constat","Finding")),
      rule(t("Libellé","Label"), row, "label", {maxlength:160}),
      lookup(t("Nature du constat","Finding type"), assertions, row.assertion, value => {
        row.assertion = value;
        if (value === "classification" && !CLASSIFICATIONS.includes(row.kind)) row.kind = CLASSIFICATIONS[0];
        if (value === "relation" && CLASSIFICATIONS.includes(row.kind)) row.kind = "";
        modified(); drawKind(); drawResolution();
      }), kind,
      lookup(t("Résolution de l’identité","Identity resolution"), resolutions, row.resolution, value => {
        row.resolution = value; modified(); drawResolution();
      }),
      rule(t("Justification de l’identité","Identity rationale"), row, "identityReason", {maxlength:1024}),
      rule(t("Période","Period"), row, "period", {required:false, maxlength:160}),
      rule(t("Version","Version"), row, "version", {required:false, maxlength:160}),
      dynamic, optional, fields, writable && button(t("Retirer ce constat","Remove finding"), remove, true));
  }

  function questionEditor(key) {
    const row = drafts[key] ??= {status:""};
    const content = el("div"), list = el("div");
    const drawFindings = () => list.replaceChildren(...row.findings.map((item, index) =>
      findingEditor(item, () => {row.findings.splice(index, 1); modified(); drawFindings();})),
      ...(writable && row.findings.length < 20 ? [button(t("Ajouter un constat","Add finding"), () => {
        row.findings.push({id:"finding-" + crypto.randomUUID(), assertion:"relation", resolution:"known", evidence:[]});
        modified(); drawFindings(); list.querySelector("fieldset:last-of-type input")?.focus();
      }, true)] : []));
    function draw() {
      content.replaceChildren();
      if (!row.status) return;
      content.append(rule(t("Périmètre examiné","Scope checked"), row, "scopeChecked", {maxlength:1024}),
        rule(reasonLabel, row, "reason", {maxlength:1024}));
      if (row.status === "findings") {
        row.findings ??= [];
        drawFindings(); content.append(list);
      }
      if (["no-evidence", "supported-absence"].includes(row.status)) {
        row.evidence ??= [];
        content.append(evidenceEditor(row.evidence, row.status === "supported-absence"));
      }
    }
    draw();
    return el("fieldset", {}, el("legend", {}, question(key)),
      lookup(t("Réponse","Answer"), states, row.status, value => {row.status = value; modified(); draw();}), content);
  }

  function requireAnswer(ok, message) {
    if (!ok) throw Error(message);
  }

  function findingPayload(row) {
    const {id, label, assertion, kind, resolution, identityReason, period, version, evidence, assessment} = row;
    const result = {id, label, assertion, kind, resolution, identityReason, evidence};
    if (period?.trim()) result.period = period.trim();
    if (version?.trim()) result.version = version.trim();
    if (assessment) {
      result.assessment = {...assessment};
      if (assessment.followUp !== "reassess") delete result.assessment.trigger;
    }
    if (resolution === "known") {
      result.target = row.target;
      requireAnswer(assertion === "mention" || evidence.length,
        t("Ajoutez une preuve pour chaque relation ou classification identifiée.",
          "Add evidence for each identified relation or classification."));
    } else if (resolution === "ambiguous") {
      result.candidates = [...new Set(row.candidates || [])];
      requireAnswer(result.candidates.length <= 20 && result.candidates.every(id => new RegExp("^" + ID + "$").test(id)),
        t("Saisissez jusqu’à vingt identifiants de candidats valides.", "Enter up to twenty valid candidate IDs."));
    } else {
      result.qualification = row.qualification;
      result.requestText = row.requestText;
    }
    return result;
  }

  function answersPayload() {
    return Object.fromEntries(Object.keys(current.questions).filter(key => drafts[key].status).map(key => {
      const row = drafts[key];
      const answer = {status:row.status, scopeChecked:row.scopeChecked, reason:row.reason};
      if (row.status === "findings") {
        requireAnswer(row.findings.length, t("Ajoutez au moins un constat à la réponse.",
          "Add at least one finding to the answer."));
        answer.findings = row.findings.map(findingPayload);
      }
      if (["no-evidence", "supported-absence"].includes(row.status)) {
        requireAnswer(row.status !== "supported-absence" || row.evidence.length,
          t("Citez une preuve pour étayer une absence.", "Cite evidence to support an absence."));
        answer.evidence = row.evidence;
      }
      return [key, answer];
    }));
  }

  function drawRequests() {
    const gaps = Object.entries(current.answers).flatMap(([key, answer]) => (answer.findings || [])
      .filter(row => row.resolution === "gap" && row.assessment?.followUp === "investigate")
      .map(row => ({...row, question:key})));
    requests.replaceChildren();
    if (!can("L03") || !can("A19") || !gaps.length) return;
    let chosen = "", reason = "";
    const fields = el("div"), receipt = live(), text = el("p");
    fields.append(lookup(t("Besoin enregistré","Saved gap"),
      {"":t("Choisir un besoin","Select a gap"), ...Object.fromEntries(gaps.map(gap => [gap.id, gap.label + " · " + question(gap.question)]))}, "",
      value => {chosen = value; text.textContent = gaps.find(gap => gap.id === chosen)?.requestText || "";}),
      text, entry(reasonLabel, "", value => {reason = value;}, {maxlength:1024}));
    requests.append(section(t("Demander une recherche","Request investigation"), fields,
      button(t("Soumettre la demande","Submit request"), async () => {
        if (busy || dirty || !validate(fields)) return;
        requireAnswer(chosen, t("Choisissez le besoin à soumettre.","Select the gap to submit."));
        busy = true;
        try {
          const result = await api("L03", {id, revision:current.revision, findingId:chosen, reason:reason.trim()});
          receipt.replaceChildren(el("p", {}, t("Demande enregistrée","Request recorded"), " · ", result.requestId));
        } catch (error) {failure(error, conflict);}
        finally {busy = false;}
      }), receipt));
  }

  function draw() {
    const answers = el("fieldset", {disabled:!writable},
      el("legend", {}, t("Questions et réponses","Questions and answers")),
      Object.keys(current.questions).map(questionEditor));
    const justification = el("div", {}, entry(t("Motif de l’enregistrement","Reason for saving"), saveReason,
      value => {saveReason = value;}, {maxlength:1024}));
    form.replaceChildren(el("p", {}, t("Révision du brouillon","Draft revision"), " ", current.revision),
      current.needsRecheck ? el("p", {}, t("Vérifiez les réponses pour ce périmètre avant d’enregistrer.",
        "Review the answers for this scope before saving.")) : "",
      el("fieldset", {disabled:!writable}, el("legend", {}, t("Types de sujet","Subject types")),
        current.availableTypes.map(type => check(types[type] || type, selected.has(type), on => {
          if (on) selected.add(type); else selected.delete(type);
          modified();
        })),
        writable && button(t("Charger les questions de ces types","Load questions for these types"), async () => {
          if (busy) return;
          busy = true; form.inert = true;
          const wanted = [...selected].sort();
          try {
            const next = await api("L01", {id, types:wanted.join(",")});
            if (next.revision !== current.revision || next.questionnaireVersion !== current.questionnaireVersion) {
              failure({status:409, message:t("Le questionnaire a changé.","The questionnaire changed.")}, conflict);
              return;
            }
            if (wanted.join(",") !== [...selected].sort().join(",")) return;
            current = {...next, answers:current.answers};
            draw();
          } finally {busy = false; form.inert = false;}
        }, true)),
      answers, writable && justification,
      writable && button(t("Enregistrer les réponses","Save answers"), async () => {
        if (busy || !validate(answers) || !validate(justification)) return;
        requireAnswer([...selected].sort().join(",") === current.types.join(","),
          t("Chargez les questions des types sélectionnés.","Load the questions for the selected types."));
        const payload = copy({id, revision:current.revision, questionnaireVersion:current.questionnaireVersion,
          types:current.types, answers:answersPayload(), reason:saveReason.trim()});
        busy = true; form.inert = true;
        try {
          const next = await api("L02", payload);
          current = next;
          conflict.replaceChildren();
          drafts = {...drafts, ...copy(next.answers)};
          dirty = false; saveReason = "";
          draw(); drawRequests();
          feedback.replaceChildren(...(next.missing.length ? [
            el("p", {}, t("Questions sans réponse","Unanswered questions")),
            el("ul", {}, next.missing.map(key => el("li", {}, question(key))))
          ] : []));
          notice(t("Réponses enregistrées.","Answers saved."));
        } catch (error) {failure(error, conflict);}
        finally {busy = false; form.inert = false;}
      }),
      button(t("Recharger le brouillon","Reload draft"), async () => {
        if (!busy && (!dirty || confirmReload())) await load();
      }, true));
  }

  async function load() {
    busy = true; form.inert = true;
    try {
      const next = await api("L01", {id});
      if (can("P05")) {
        try {
          const {proposal} = await api("P05", {id, revision:next.revision});
          evidenceOptions.replaceChildren(...proposal.evidence.map(value => el("option", {value})));
        } catch (error) {
          if (![403,404].includes(error.status)) throw error;
          evidenceOptions.replaceChildren();
        }
      }
      current = next; drafts = copy(next.answers); selected = new Set(next.types); dirty = false; saveReason = "";
      conflict.replaceChildren(); feedback.replaceChildren();
      draw(); drawRequests();
    } finally {busy = false; form.inert = false;}
  }

  root.append(form, evidenceOptions, conflict, feedback, requests);
  await load();
}

const PROVIDERS = {
  paragraph:["text.localized", "knowledge.field", "knowledge.passage", "pages.fragment"],
  include_page:["pages.by_id", "pages.fragment", "knowledge.related_page"],
  list:["pages.title_group", "knowledge.related_collection"],
  figure:["media.asset", "knowledge.related_media"],
  sections:["knowledge.sections"], facts:["knowledge.facts"], timeline:["knowledge.timeline"]
};
const SOURCE_KEYS = {
  "knowledge.record":["id"], "knowledge.field":["field"], "knowledge.passage":["text_id"],
  "knowledge.related_page":["relation", "target_id", "page_role"], "knowledge.related_media":["relation", "direction", "asset_id"],
  "knowledge.related_collection":["relation", "target_id", "collection"], "pages.by_id":["page_id"],
  "pages.fragment":["page_id", "node_key"], "pages.title_group":["group_id"], "media.asset":["asset_id"]
};
const FRAGMENTS = {region:{x:0, y:0, width:1, height:1}, page:{number:1}, time:{start_ms:0, end_ms:1}};
const RIGHTS = ["display", "download", "transform", "redistribute"];

function fragmentEditor(ui, c, fragment, assign) {
  const {t, el} = ui;
  const {lookup, entry} = c;
  const current = el("div", {class:"grid"});
  const kinds = {"":t("Rendu entier","Whole rendition"), region:t("Zone","Region"),
    page:t("Page","Page"), time:t("Extrait temporel","Time range")};
  const names = {x:t("Abscisse","X offset"), y:t("Ordonnée","Y offset"), width:t("Largeur","Width"),
    height:t("Hauteur","Height"), number:t("Numéro de page","Page number"),
    start_ms:t("Début (ms)","Start (ms)"), end_ms:t("Fin exclue (ms)","Exclusive end (ms)")};
  function draw() {
    current.replaceChildren();
    if (!fragment) return;
    for (const [key, min] of Object.entries(FRAGMENTS[fragment.kind])) {
      current.append(entry(names[key], fragment[key], value => {
        fragment[key] = value; assign(fragment);
      }, {type:"number", min, step:1}));
    }
  }
  draw();
  return el("div", {}, lookup(t("Sélection dans le rendu","Rendition selection"), kinds, fragment?.kind || "", kind => {
    fragment = kind ? {kind, revision:fragment?.revision || 1, ...FRAGMENTS[kind]} : undefined;
    assign(fragment); draw();
  }), current);
}

async function composition(ui, c) {
  const {root, t, el, api, button, notice, detail, path:{id}, lang} = ui;
  const {section, actions, live, lookup, choice, entry, check, validate, failure, confirmReload} = c;
  const can = op => ui.actor.actions.includes(op);
  const editor = el("div"), preview = live(), conflict = live(), receipt = live();
  const names = {
    section:t("Section","Section"), layout:t("Disposition","Layout"), paragraph:t("Paragraphe","Paragraph"),
    include_page:t("Inclusion de page","Page inclusion"), list:t("Liste de références","Reference list"),
    figure:t("Média","Media"), separator:t("Séparateur","Separator"),
    sections:t("Sections du sujet","Subject sections"), facts:t("Faits du sujet","Subject facts"),
    timeline:t("Chronologie du sujet","Subject timeline")
  };
  const providers = {
    "text.localized":t("Texte saisi","Authored text"), "knowledge.field":t("Champ du sujet","Subject field"),
    "knowledge.passage":t("Passage référencé","Referenced passage"), "pages.by_id":t("Page par identifiant","Page by ID"),
    "pages.fragment":t("Bloc d’une autre page","Block from another page"),
    "knowledge.related_page":t("Page d’un sujet lié","Page of a related subject"),
    "pages.title_group":t("Groupe de titres","Title group"),
    "knowledge.related_collection":t("Collection d’un sujet lié","Related subject collection"),
    "media.asset":t("Média par identifiant","Media by ID"), "knowledge.related_media":t("Média lié","Related media"),
    "knowledge.sections":names.sections, "knowledge.facts":names.facts, "knowledge.timeline":names.timeline
  };
  const sourceNames = {field:t("Champ","Field"), text_id:t("Identifiant du passage","Passage ID"),
    page_id:t("Identifiant de page","Page ID"), node_key:t("Clé du bloc","Block key"),
    relation:t("Type de relation","Relation kind"), target_id:t("Identifiant du sujet lié","Related subject ID"),
    page_role:t("Rôle de la page","Page role"), group_id:t("Identifiant du groupe","Group ID"),
    collection:t("Collection","Collection"), direction:t("Sens de la relation","Relation direction"),
    asset_id:t("Identifiant du média","Media asset ID")};
  const sourceChoices = {
    field:{title:t("Titre","Title"), lead:t("Introduction","Lead")},
    page_role:{article:t("Article","Article")}, collection:{releases:t("Éditions","Releases")},
    direction:{incoming:t("Entrante","Incoming"), outgoing:t("Sortante","Outgoing")}
  };
  const listNames = {title:t("Titre","Title"), qualifier:t("Précision","Qualifier"), context:t("Contexte","Context"),
    release_date:t("Date de sortie","Release date"), record_type:t("Type de fiche","Record type")};
  const language = {fr:"Français", en:"English"};
  const revisionLabel = t("Révision","Revision");
  let current, doc, fields, tree, prepared, dirty = false, busy = false, reason = "";
  let serial = 0, expanded = new Set(), mediaRevisions = Object.create(null);

  function invalidate() {
    dirty = true; prepared = undefined; preview.replaceChildren(); receipt.replaceChildren();
  }

  const allowedProviders = kind => PROVIDERS[kind].filter(provider => doc.subject || !provider.startsWith("knowledge."));
  const allowedKinds = () => Object.keys(names).filter(kind => !PROVIDERS[kind] || allowedProviders(kind).length);
  const options = (keys, labels) => Object.fromEntries(keys.map(key => [key, labels[key]]));
  const localizedEditor = (label, values, assign, multiline = false, maximum = 512) => el("fieldset", {},
    el("legend", {}, label), Object.keys(language).map(locale => entry(language[locale], values?.[locale], value => {
      values = {...values};
      if (value.trim()) values[locale] = value; else delete values[locale];
      assign(values); invalidate();
    }, {multiline, maxlength:maximum, required:false, lang:locale})));

  function setMember(object, key, value) {
    if (value === undefined || value === "") delete object[key]; else object[key] = value;
    invalidate();
  }

  function setDisplay(node, key, value) {
    node.display ??= {};
    setMember(node.display, key, value);
    if (!Object.keys(node.display).length) delete node.display;
  }

  function newSource(provider) {
    const source = {provider};
    if (provider === "text.localized") source.values = {};
    for (const key of SOURCE_KEYS[provider] || []) source[key] = Object.keys(sourceChoices[key] || {})[0] || "";
    return source;
  }

  function configureSource(node, provider) {
    node.source = newSource(provider);
    if (node.kind === "figure") {
      node.select = {rendition:""};
      delete mediaRevisions[node.key];
    } else delete node.select;
    if (node.kind === "include_page" && provider !== "pages.fragment") node.select = {parts:["body"]};
    if (node.kind === "list") {
      node.select = {fields:["title"]};
      if (provider === "pages.title_group") {
        setDisplay(node, "scope_note", undefined);
        setDisplay(node, "original_link", undefined);
      }
    }
  }

  function sourceEditor(node, isTitle = false, change = () => {}) {
    const fields = el("div");
    const providersForNode = isTitle ?
      (doc.subject ? ["text.localized", "knowledge.field"] : ["text.localized"]) : allowedProviders(node.kind);
    const provider = node.source.provider;
    if (provider === "text.localized") fields.append(localizedEditor(t("Texte","Text"), node.source.values,
      value => {node.source.values = value;}, !isTitle, isTitle ? 512 : 16384));
    for (const key of SOURCE_KEYS[provider] || []) {
      const values = isTitle && key === "field" ? {title:sourceChoices.field.title} : sourceChoices[key];
      fields.append(values ? lookup(sourceNames[key], values, node.source[key], value => {
        node.source[key] = value; invalidate();
      }) : entry(sourceNames[key], node.source[key], value => {
        node.source[key] = value;
        if (key === "asset_id") {delete mediaRevisions[node.key]; change();}
        invalidate();
      }, {pattern:key === "asset_id" ? ASSET : KEY}));
    }
    const label = t("Source du contenu","Content source");
    return el("div", {"data-source":true}, providersForNode.length > 1 ?
      lookup(label, options(providersForNode, providers), provider, value => {
        if (isTitle) node.source = newSource(value); else configureSource(node, value);
        invalidate();
        if (isTitle) drawFields();
        else drawTree(node.key, "source");
      }) : el("p", {}, label, " · ", providers[provider]), fields);
  }

  function selectChecks(label, labels, selected, store) {
    return el("fieldset", {}, el("legend", {}, label), Object.entries(labels).map(([key, title]) =>
      check(title, selected.includes(key), on => {
        selected = on ? [...selected, key] : selected.filter(item => item !== key);
        store(selected);
      })));
  }

  function displayEditor(node) {
    const {kind} = node;
    if (kind === "paragraph" || kind === "separator") return null;
    const displayed = node.display?.heading;
    const sourced = ["include_page", "list"].includes(kind);
    const heading = el("div");
    function drawHeading() {
      const currentHeading = node.display?.heading;
      heading.replaceChildren(currentHeading === "source_title" ? "" :
        localizedEditor(t("Titre affiché","Displayed heading"), currentHeading,
          value => setDisplay(node, "heading", Object.keys(value).length ? value : undefined)));
    }
    drawHeading();
    const flags = {
      original_link:t("Lien vers l’original","Link to original"), link_each:t("Lier chaque élément","Link each item"),
      scope_note:t("Note de périmètre","Scope note")
    };
    const displayedFlags = kind === "include_page" ? ["original_link"] : kind === "list" ?
      (node.source.provider === "pages.title_group" ? ["link_each"] : ["scope_note","original_link","link_each"]) : [];
    return el("details", {}, el("summary", {}, t("Options d’affichage","Display options")),
      sourced && check(t("Reprendre le titre de la source","Use source title"), displayed === "source_title", on => {
        setDisplay(node, "heading", on ? "source_title" : undefined); drawHeading();
      }), heading, displayedFlags.map(key => check(flags[key], Boolean(node.display?.[key]),
        on => setDisplay(node, key, on))));
  }

  function listSelection(node) {
    const keys = node.source.provider === "pages.title_group" ? ["title","qualifier","context"] :
      ["release_date","title","record_type"];
    const select = node.select ?? {fields:[]};
    const sort = el("div");
    function drawSort() {
      const order = select.order || [];
      sort.replaceChildren(...order.map((item, index) => {
        const choices = select.fields.filter(key => key === item.field || !order.some(row => row.field === key));
        return el("div", {class:"grid"}, lookup(t("Champ de tri","Sort field"), options(choices, listNames),
          item.field, value => {item.field = value; invalidate(); drawSort();}),
        lookup(t("Ordre","Sort direction"), {ascending:t("Croissant","Ascending"), descending:t("Décroissant","Descending")},
          item.direction, value => {item.direction = value; invalidate();}),
        button(t("Retirer ce tri","Remove sort field"), () => {
          order.splice(index, 1);
          if (!order.length) delete select.order;
          invalidate(); drawSort();
        }, true));
      }), select.fields.length > order.length && button(t("Ajouter un champ de tri","Add sort field"), () => {
        select.order = [...order, {field:select.fields.find(key => !order.some(item => item.field === key)),
          direction:"ascending"}];
        invalidate(); drawSort();
      }, true));
    }
    drawSort();
    return el("div", {}, selectChecks(t("Champs à inclure","Fields to include"), options(keys, listNames),
      select.fields, values => {
        select.fields = values;
        if (select.order) {
          select.order = select.order.filter(item => values.includes(item.field));
          if (!select.order.length) delete select.order;
        }
        node.select = select;
        invalidate(); drawSort();
      }), sort);
  }

  function figureEditor(node) {
    const out = live(), inputs = el("div"), revisionField = el("div"), accessible = el("div");
    const previousPin = current.composition?.media?.[node.key];
    const compatiblePin = () => previousPin?.assetId === node.source.asset_id &&
      previousPin.rendition === node.select.rendition ? previousPin.revision : undefined;
    const selectedRevision = () => node.select.fragment?.revision || mediaRevisions[node.key] || compatiblePin();
    const showRevision = () => revisionField.replaceChildren(entry(t("Révision du média","Media edition revision"),
      node.select.fragment?.revision ?? mediaRevisions[node.key] ?? "", value => {
        if (node.select.fragment) node.select.fragment.revision = value;
        setMember(mediaRevisions, node.key, value);
        out.replaceChildren();
      }, {type:"number", min:1, step:1, required:Boolean(node.select.fragment),
        placeholder:compatiblePin() || t("Actuelle","Current")}));
    const showAlt = () => accessible.replaceChildren(node.display.role === "decorative" ? "" :
      localizedEditor(t("Texte alternatif","Alternative text"), node.display.alt, value => {node.display.alt = value;},
        false, 2048));
    showRevision(); showAlt();
    inputs.append(entry(t("Identifiant du rendu","Rendition ID"), node.select.rendition, value => {
      node.select.rendition = value; delete mediaRevisions[node.key];
      invalidate(); showRevision(); out.replaceChildren();
    }, {pattern:RENDITION}), revisionField);
    const block = el("div", {}, inputs, fragmentEditor(ui, c, node.select.fragment, value => {
      if (value && !node.select.fragment) value.revision = selectedRevision() || 1;
      setMember(node.select, "fragment", value);
      if (value) mediaRevisions[node.key] = value.revision;
      else delete mediaRevisions[node.key];
      showRevision(); out.replaceChildren();
    }), lookup(t("Rôle du média","Media role"),
      {informative:t("Informatif","Informative"), decorative:t("Décoratif","Decorative")},
      node.display.role || "informative", value => {
        node.display.role = value;
        if (value === "decorative") delete node.display.alt; else node.display.alt = {};
        invalidate(); showAlt();
      }), accessible, localizedEditor(t("Légende","Caption"), node.display.caption,
      value => setDisplay(node, "caption", Object.keys(value).length ? value : undefined), false, 2048),
      can("C04") && button(t("Consulter ce média","Look up this media"), async () => {
        const asset = node.source.asset_id;
        if (!new RegExp("^" + ASSET + "$").test(asset) || !validate(inputs)) {
          throw Error(t("Renseignez le média et le rendu.","Enter the asset and rendition."));
        }
        const requested = selectedRevision();
        const rendition = node.select.rendition;
        const found = await api("C04", {id:asset, revision:requested});
        if (asset !== node.source.asset_id || rendition !== node.select.rendition || requested !== selectedRevision()) return;
        out.replaceChildren(mediaSummary(ui, found, rendition));
      }, true), out);
    return {block, refresh:() => {showRevision(); out.replaceChildren();}};
  }

  function leafEditor(node) {
    const kind = node.kind;
    if (kind === "separator") return null;
    const includeParts = kind === "include_page" && node.source.provider !== "pages.fragment";
    const figure = kind === "figure" ? figureEditor(node) : null;
    return el("div", {}, sourceEditor(node, false, figure?.refresh),
      includeParts && selectChecks(t("Parties à inclure","Parts to include"),
        {title:t("Titre","Title"), body:t("Contenu","Body")}, node.select?.parts || ["body"], values => {
          node.select = {parts:values}; invalidate();
        }),
      kind === "list" && listSelection(node),
      figure ? figure.block : displayEditor(node),
      check(t("Contenu requis","Required content"), Boolean(node.required), on => {
        node.required = on; invalidate();
      }));
  }

  function layoutEditor(node) {
    const display = node.display, sizing = el("div", {class:"grid"});
    const draw = () => sizing.replaceChildren(...(display.flow === "stack" ? [] : [
      entry(t("Colonnes (vide pour automatique)","Columns (blank for automatic)"),
        display.count === "auto" ? "" : display.count, value => {
          setMember(display, "count", value === "" ? "auto" : value);
        }, {type:"number", min:1, max:12, step:1, required:false}),
      entry(t("Largeur minimale (em)","Minimum width (em)"), display.min_width_em,
        value => setMember(display, "min_width_em", value), {type:"number", min:8, max:80, step:"any", required:false})
    ]));
    draw();
    return el("div", {}, lookup(t("Disposition","Layout"),
      {stack:t("Empilement","Stack"), columns:t("Colonnes","Columns"), gallery:t("Galerie","Gallery")}, display.flow,
      value => {
        display.flow = value;
        if (value === "stack") {delete display.count; delete display.min_width_em;}
        invalidate(); draw();
      }), sizing, lookup(t("Espacement","Gap"), {"":t("Par défaut","Default"), none:t("Aucun","None"),
      small:t("Petit","Small"), normal:t("Normal","Normal"), large:t("Grand","Large")}, display.gap || "",
      value => setMember(display, "gap", value)));
  }

  function indexNodes(nodes, map = new Map(), parent = "", depth = 1) {
    map.set(parent, {nodes, depth});
    for (const node of nodes) if (node.children) indexNodes(node.children, map, node.key, depth + 1);
    return map;
  }

  function title(node) {
    const text = localized(node.heading || node.source?.values || node.display?.caption, lang);
    const target = node.source?.page_id || node.source?.target_id || node.source?.asset_id ||
      node.source?.text_id || node.source?.group_id;
    return names[node.kind] + " · " + (text?.replace(/\s+/g, " ").slice(0, 60) || target || node.key);
  }

  function freshNode(kind) {
    const keys = new Set([...indexNodes(doc.body).values()].flatMap(({nodes}) => nodes.map(node => node.key)));
    let key;
    do {key = "block-" + ++serial;} while (keys.has(key));
    const node = {key, kind};
    if (kind === "section") Object.assign(node, {heading:{}, children:[]});
    else if (kind === "layout") Object.assign(node, {display:{flow:"stack"}, children:[]});
    else if (PROVIDERS[kind]) configureSource(node, allowedProviders(kind)[0]);
    if (kind === "figure") node.display = {role:"informative", alt:{}};
    return node;
  }

  function subtreeDepth(node) {
    return 1 + Math.max(0, ...(node.children || []).map(subtreeDepth));
  }

  function drawTree(focusKey, focusPart = "summary") {
    const containers = indexNodes(doc.body);
    const nodeCount = [...containers.values()].reduce((count, item) => count + item.nodes.length, 0);
    function drawList(nodes, parent = "", depth = 1) {
      const items = nodes.map((node, index) => {
        const descendants = node.children ? indexNodes(node.children, new Map(), node.key) : new Map();
        const targets = [...containers].filter(([key, item]) => key !== parent && !descendants.has(key) &&
          item.nodes.length < 64 && item.depth + subtreeDepth(node) - 1 <= 12);
        const options = Object.fromEntries(targets.map(([key]) => {
          const container = [...containers.values()].flatMap(item => item.nodes).find(item => item.key === key);
          return [key || "$", container ? title(container) : t("Niveau principal","Top level")];
        }));
        let destination = "";
        const move = by => {
          nodes.splice(index, 1); nodes.splice(index + by, 0, node);
          invalidate(); drawTree(node.key);
        };
        const target = el("details", {open:expanded.has(node.key), "data-key":node.key});
        const summary = el("summary", {}, title(node));
        target.addEventListener("toggle", () => {
          if (target.open) expanded.add(node.key); else expanded.delete(node.key);
        });
        target.append(summary, actions(
          index > 0 && button(t("Monter","Move up"), () => move(-1), true),
          index < nodes.length - 1 && button(t("Descendre","Move down"), () => move(1), true),
          button(t("Supprimer","Remove"), () => {
            if (node.children?.length && !globalThis.confirm(t("Supprimer ce groupe et son contenu ?",
              "Remove this group and its contents?"))) return;
            const subtree = node.children ? [...descendants.values()].flatMap(item => item.nodes) : [];
            for (const removed of [node, ...subtree]) {
              delete mediaRevisions[removed.key]; expanded.delete(removed.key);
            }
            nodes.splice(index, 1); invalidate(); drawTree(parent);
          }, true)), targets.length > 0 && actions(lookup(t("Déplacer dans","Move into"),
          {"":t("Choisir une destination","Select a destination"), ...options}, "", value => {destination = value;}),
        button(t("Déplacer","Move"), () => {
          if (!destination) return;
          const destinationKey = destination === "$" ? "" : destination;
          nodes.splice(index, 1); containers.get(destinationKey).nodes.push(node);
          expanded.add(destinationKey); invalidate(); drawTree(node.key);
        }, true)),
        node.kind === "section" ? localizedEditor(t("Titre de section","Section heading"), node.heading,
          value => {node.heading = value;}) : node.kind === "layout" ? layoutEditor(node) : leafEditor(node),
        node.children && drawList(node.children, node.key, depth + 1));
        target.addEventListener("input", () => {summary.textContent = title(node);});
        return el("li", {}, target);
      });
      const kinds = allowedKinds().filter(kind => depth < 12 || !["layout","section"].includes(kind));
      let kind = kinds[0];
      return el("div", {}, el("ol", {}, items),
        depth <= 12 && nodes.length < 64 && nodeCount < 512 && actions(
          lookup(t("Type de bloc","Block type"), options(kinds, names), kind, value => {kind = value;}),
          button(t("Ajouter un bloc","Add block"), () => {
            const node = freshNode(kind);
            nodes.push(node); expanded.add(node.key); invalidate(); drawTree(node.key);
          }, true)));
    }
    tree.replaceChildren(drawList(doc.body));
    const target = [...tree.querySelectorAll("details[data-key]")].find(node => node.dataset.key === focusKey);
    if (!target) return;
    let ancestor = target.parentElement.closest("details[data-key]");
    while (ancestor) {
      ancestor.open = true; expanded.add(ancestor.dataset.key);
      ancestor = ancestor.parentElement.closest("details[data-key]");
    }
    if (focusPart === "source") target.querySelector('[data-source] select')?.focus();
    else target.firstElementChild.focus();
  }

  function drawFields() {
    const title = {
      get source() {return doc.title;},
      set source(value) {doc.title = value;}
    };
    const view = sourceEditor(title, true);
    fields.replaceChildren(section(t("Titre de la page","Page title"), view), tree,
      entry(t("Motif de la modification","Reason for the change"), reason, value => {
        reason = value; invalidate();
      }, {maxlength:4096}));
  }

  function validateTree(nodes) {
    if (!nodes.length) throw Error(t("Ajoutez au moins un bloc à la page et à chaque groupe.",
      "Add at least one block to the page and each group."));
    for (const node of nodes) {
      if (node.children) validateTree(node.children);
      const values = [node.heading, node.source?.values];
      if (node.kind === "figure" && node.display.role !== "decorative") {
        values.push(node.display.alt || {});
      }
      if (values.some(value => value && !Object.keys(value).length)) {
        throw Error(t("Saisissez du texte en français ou en anglais pour le bloc ","Provide French or English text for block ") + node.key);
      }
      if (node.select?.parts?.length === 0 || node.select?.fields?.length === 0) {
        throw Error(t("Choisissez au moins un élément pour le bloc ","Select at least one item for block ") + node.key);
      }
    }
  }

  function showPreview(result, payload) {
    preview.replaceChildren();
    if (result.conflicts?.length) {
      preview.append(section(t("Conflits de composition","Composition conflicts"),
        el("ul", {}, result.conflicts.map(path => el("li", {}, path.join(" / "))))));
      return;
    }
    if (!result.previewDigest || !result.composition) throw Error(t(
      "Le serveur n’a pas fourni d’aperçu applicable.","The server did not return an applicable preview."));
    prepared = {payload, digest:result.previewDigest};
    const attachment = result.composition;
    const impact = attachment.impact;
    const impactList = (label, rows) => rows?.length ? el("div", {}, el("h4", {}, label),
      el("ul", {}, rows.map(row => el("li", {}, Array.isArray(row) ? row.filter(Boolean).join(" · ") : row)))) : null;
    preview.append(section(t("Aperçu de la composition","Composition preview"),
      renderPreview(ui, attachment.document, attachment.media, names, providers),
      el("details", {}, el("summary", {}, t("Pages, adresses et exports concernés","Affected pages, URLs and exports")),
        impactList(t("Pages parentes","Parent pages"), impact?.parents),
        impactList(t("Adresses","URLs"), impact?.urls),
        impactList(t("Périmètres d’export","Export scopes"), impact?.exportScopes),
        impactList(t("Références avant la modification","References before editing"), impact?.dependenciesBefore),
        impactList(t("Références après la modification","References after editing"), impact?.dependenciesAfter)),
      detail(attachment, t("Détails techniques de l’aperçu","Preview technical details")),
      button(t("Enregistrer cette composition","Save this composition"), save)));
  }

  async function previewPage() {
    if (busy) return;
    if (!validate(fields)) return;
    prepared = undefined;
    preview.replaceChildren(); conflict.replaceChildren();
    if (doc.title.provider === "text.localized" && !Object.keys(doc.title.values).length) {
      throw Error(t("Saisissez le titre en français ou en anglais.","Enter the title in French or English."));
    }
    validateTree(doc.body);
    const payload = copy({id, revision:current.revision, reason:reason.trim(), document:doc,
      mediaRevisions:{...mediaRevisions}});
    payload.document.revision += 1;
    busy = true; fields.inert = true;
    try {
      showPreview(await api("C02", {...payload, action:"preview"}), payload);
      preview.querySelector("h2")?.setAttribute("tabindex", "-1");
      preview.querySelector("h2")?.focus();
    } catch (error) {failure(error, conflict);}
    finally {busy = false; fields.inert = false;}
  }

  async function save() {
    if (busy || !prepared) return;
    busy = true; fields.inert = true;
    try {
      const {payload, digest} = prepared;
      const result = await api("C02", {...payload, action:"apply", previewDigest:digest});
      if (!result.applied || !result.composition) throw Error(t(
        "Le serveur n’a pas confirmé l’enregistrement.","The server did not confirm the save."));
      current = {...current, revision:result.revision, currentRevision:result.revision,
        status:"draft", composition:result.composition, baseline:null};
      doc = copy(result.composition.document); mediaRevisions = Object.create(null);
      dirty = false; reason = ""; prepared = undefined;
      preview.replaceChildren(); conflict.replaceChildren(); drawFields(); drawTree();
      receipt.replaceChildren(el("p", {}, t("Composition enregistrée. Révision du brouillon","Composition saved. Draft revision"),
        " ", result.revision, "."));
      editor.querySelector("[data-revision]").textContent = revisionLabel + " " + result.revision;
      notice(t("Composition enregistrée.","Composition saved."));
    } catch (error) {
      if (error.status === 409) {prepared = undefined; preview.replaceChildren();}
      failure(error, conflict);
    } finally {busy = false; fields.inert = false;}
  }

  async function load() {
    busy = true; editor.inert = true;
    try {
      current = await api("C01", {id});
      const source = current.composition?.document || current.baseline;
      const reload = button(t("Recharger le brouillon","Reload draft"), async () => {
        if (!busy && (!dirty || confirmReload())) await load();
      }, true);
      editor.replaceChildren(el("p", {"data-revision":true}, revisionLabel, " ", current.revision), reload);
      preview.replaceChildren(); conflict.replaceChildren(); receipt.replaceChildren();
      prepared = undefined; dirty = false; reason = ""; mediaRevisions = Object.create(null); expanded = new Set();
      if (!source || source.schema_version !== 1) {
        editor.append(el("p", {class:"error"}, t(
          "La composition de référence V1 est indisponible pour ce brouillon.",
          "The V1 baseline composition is unavailable for this draft.")));
        return;
      }
      if (!can("C02") || !EDITABLE.includes(current.status)) {
        editor.append(renderPreview(ui, source, current.composition?.media, names, providers));
        return;
      }
      doc = copy(source); fields = el("div"); tree = el("div");
      editor.append(fields, button(t("Prévisualiser","Preview"), previewPage));
      drawFields(); drawTree();
    } finally {busy = false; editor.inert = false;}
  }

  root.append(editor, conflict, preview, receipt);
  if (can("C03") || can("C04")) root.append(mediaTools(ui, c));
  await load();
}

function renderPreview(ui, document, pins = {}, names, providers) {
  const {el, t, lang} = ui;
  const sourceReference = source => {
    const ids = (SOURCE_KEYS[source.provider] || []).map(key => source[key]).filter(Boolean);
    return [providers[source.provider], ...ids].join(" · ");
  };
  function renderNode(node, depth) {
    const header = depth < 6 ? "h" + depth : "h6";
    if (node.kind === "section") return el("section", {}, el(header, {}, localized(node.heading, lang)),
      node.children.map(child => renderNode(child, depth + 1)));
    if (node.kind === "layout") return el("div", {class:node.display.flow === "stack" ? "" : "grid"},
      node.children.map(child => renderNode(child, depth)));
    if (node.kind === "separator") return el("hr");
    if (node.source.provider === "text.localized") return el("p", {}, localized(node.source.values, lang));
    if (node.kind === "figure") {
      const pin = pins[node.key];
      const alt = localized(node.display.alt, lang);
      return el("figure", {}, el("p", {}, sourceReference(node.source), " · ", node.select.rendition,
        pin && " · " + t("Révision","Revision") + " " + pin.revision,
        node.select.fragment && " · " + t("Extrait sélectionné","Selected fragment")),
      alt && el("p", {}, t("Texte alternatif","Alternative text"), " · ", alt),
      node.display.caption && el("figcaption", {}, localized(node.display.caption, lang)));
    }
    const heading = localized(node.display?.heading, lang);
    return el("div", {}, heading && el(header, {}, heading),
      el("p", {}, names[node.kind], " · ", sourceReference(node.source),
        node.required && " · " + t("Requis","Required")));
  }
  return el("article", {},
    el("h3", {}, localized(document.title.values, lang) ||
      t("Titre du sujet", "Subject title") + " · " + document.subject?.id),
    document.body.map(node => renderNode(node, 4)));
}

function mediaSummary(ui, edition, selected) {
  const {el, t, lang, detail} = ui;
  const renditions = Object.entries(edition.renditions).filter(([id]) => !selected || id === selected);
  return el("div", {}, el("p", {}, edition.id, " · ", t("Révision","Revision"), " ", edition.revision),
    renditions.length ? el("ul", {}, renditions.map(([id, meta]) => el("li", {}, id, " · ", meta.mime,
      " · ", meta.license, " · ", localized(meta.credit, lang)))) :
      el("p", {}, t("Ce rendu ne figure pas dans l’édition.","This edition does not contain that rendition.")),
    detail(edition, t("Droits déclarés et preuves","Declared rights and evidence")));
}

function mediaTools(ui, c) {
  const {el, t, api, button, notice} = ui;
  const {bind, entry, check, validate, actions, failure, live} = c;
  const can = op => ui.actor.actions.includes(op);
  const title = t("Éditions de média","Media editions");
  const assetLabel = t("Identifiant du média","Media asset ID");
  const editionLabel = t("Révision de l’édition","Edition revision");
  const summary = live(), conflict = live(), registry = el("div");
  const lookup = {};
  let draft, busy = false;

  async function find() {
    if (busy || !validate(query)) return;
    busy = true; query.inert = true;
    try {
      const result = await api("C04", {id:lookup.id, revision:lookup.revision || undefined});
      summary.replaceChildren(mediaSummary(ui, result));
    } finally {busy = false; query.inert = false;}
  }
  const query = el("div", {}, bind(assetLabel, lookup, "id", {pattern:ASSET}),
    bind(editionLabel, lookup, "revision", {type:"number", min:1, step:1, required:false}),
    button(t("Consulter l’édition","Look up edition"), find));

  const newRendition = () => ({id:"", source:{}, evidence:{}, license:"", validFrom:0, validUntil:null,
    rights:Object.fromEntries(RIGHTS.map(use => [use, false])), fragments:[]});
  const rightNames = {display:t("Afficher","Display"), download:t("Télécharger","Download"),
    transform:t("Transformer","Transform"), redistribute:t("Redistribuer","Redistribute")};
  const editionTime = (label, row, key, required) => entry(label, row[key], value => {
    row[key] = value === "" ? null : value;
  }, {type:"number", min:key === "validFrom" ? 0 : 1, step:1, required});

  function pointer(label, row) {
    return el("fieldset", {}, el("legend", {}, label),
      bind(t("Identifiant","ID"), row, "id", {pattern:ID}),
      bind(t("Révision","Revision"), row, "revision", {type:"number", min:1, step:1}));
  }

  function rendition(row, remove) {
    const derivative = el("div"), fragments = el("div");
    function drawDerivative() {
      derivative.replaceChildren();
      if (row.derivedFrom) derivative.append(pointer(t("Édition d’origine","Parent edition"), row.derivedFrom),
        bind(t("Rendu d’origine","Parent rendition"), row.derivedFrom, "rendition", {pattern:RENDITION}));
    }
    function drawFragments() {
      fragments.replaceChildren(...row.fragments.map((item, index) => el("fieldset", {},
        el("legend", {}, t("Extrait","Fragment")),
        fragmentEditor(ui, c, item, value => {
          if (value) row.fragments[index] = value;
          else {row.fragments.splice(index, 1); drawFragments();}
        }),
        button(t("Retirer cet extrait","Remove fragment"), () => {
          row.fragments.splice(index, 1); drawFragments();
        }, true))),
        ...(row.fragments.length < 64 ? [button(t("Déclarer un extrait","Declare fragment"), () => {
          row.fragments.push({kind:"page", revision:draft.revision + 1, number:1}); drawFragments();
        }, true)] : []));
    }
    drawDerivative(); drawFragments();
    return el("fieldset", {}, el("legend", {}, t("Rendu déclaré","Declared rendition")),
      bind(t("Identifiant du rendu","Rendition ID"), row, "id", {pattern:RENDITION}),
      pointer(t("Rendu local approuvé","Approved local rendition"), row.source),
      pointer(t("Preuve des droits","Rights evidence"), row.evidence),
      bind(t("Licence","License"), row, "license", {maxlength:256}),
      el("fieldset", {}, el("legend", {}, t("Droits accordés par la source","Rights granted by the source")),
        RIGHTS.map(use => check(rightNames[use], row.rights[use], on => {row.rights[use] = on;}))),
      editionTime(t("Début de validité (secondes Unix)","Valid from (Unix seconds)"), row, "validFrom", true),
      editionTime(t("Fin exclue (secondes Unix, facultative)","Exclusive end (Unix seconds, optional)"),
        row, "validUntil", false),
      check(t("Rendu dérivé","Derived rendition"), Boolean(row.derivedFrom), on => {
        if (on) row.derivedFrom = {}; else delete row.derivedFrom;
        drawDerivative();
      }), derivative, fragments, button(t("Retirer ce rendu","Remove rendition"), remove, true));
  }

  function startDeclaration() {
    draft = {revision:0, renditions:[newRendition()]};
    const list = el("div"), fields = el("div");
    function draw() {
      list.replaceChildren(...draft.renditions.map((row, index) => rendition(row, () => {
        draft.renditions.splice(index, 1); draw();
      })), ...(draft.renditions.length < 32 ? [button(t("Ajouter un rendu","Add rendition"), () => {
        draft.renditions.push(newRendition()); draw();
      }, true)] : []));
    }
    draw();
    fields.append(bind(assetLabel, draft, "id", {pattern:ASSET}),
      bind(t("Révision attendue (0 pour une création)","Expected revision (0 for creation)"), draft, "revision",
        {type:"number", min:0, step:1}),
      bind(t("Motif de la déclaration","Reason for declaration"), draft, "reason", {maxlength:4096}), list);
    registry.replaceChildren(el("h3", {}, t("Déclarer une édition locale","Declare a local edition")), fields,
      actions(button(t("Enregistrer l’édition","Save edition"), async () => {
        if (busy || !validate(fields)) return;
        if (!draft.renditions.length) throw Error(t("Ajoutez au moins un rendu.","Add at least one rendition."));
        const payload = copy(draft);
        payload.renditions.forEach(row => row.fragments.forEach(fragment => {fragment.revision = payload.revision + 1;}));
        busy = true; registry.inert = true;
        try {
          const result = await api("C03", payload);
          conflict.replaceChildren();
          summary.replaceChildren(mediaSummary(ui, result));
          registry.replaceChildren();
          draft = undefined;
          notice(t("Édition enregistrée.","Edition saved."));
        } catch (error) {failure(error, conflict);}
        finally {busy = false; registry.inert = false;}
      }), button(t("Annuler la déclaration","Cancel declaration"), () => {
        registry.replaceChildren(); conflict.replaceChildren(); draft = undefined;
      }, true)));
  }

  return el("details", {}, el("summary", {}, title), can("C04") && query,
    can("C03") && button(t("Nouvelle déclaration","New declaration"), () => {
      if (!draft) startDeclaration();
    }, true), registry, conflict, summary);
}

export async function render(ui) {
  const {root, path, view, t, el, actor} = ui;
  const relationView = view.path === "/contribute/{id}/relations";
  const compositionView = view.path === "/contribute/{id}/composition";
  if (!path.id || !(relationView || compositionView)) return;
  if (!actor?.actions.includes(relationView ? "L01" : "C01")) {
    root.append(el("p", {}, t("Cette vue nécessite une autorisation.","This view requires permission.")));
    return;
  }
  if (actor.actions.includes("P05")) {
    root.append(ui.link("/contribute/" + encodeURIComponent(path.id), t("Suivre le brouillon","Track draft")));
  }
  const uiControls = controls(ui);
  if (relationView) await relations(ui, uiControls);
  else await composition(ui, uiControls);
}
