export async function render(ui) {
  const {root, path, view, t, api, el, link, lang, button, detail, report, notice, refresh,
    submissionClosed, submissionNotice} = ui;
  const labels = {
    proposed:t("Proposée","Proposed"), accepted:t("Recherche à mener","Research needed"),
    satisfied:t("Réponse disponible","Answered"), withdrawn:t("Retirée","Withdrawn"),
    "needs-clarification":t("À préciser","Clarification requested"),
    "partially-satisfied":t("Réponse partielle","Partially answered"),
    rejected:t("Refusée","Declined"), abandoned:t("Classée sans suite","Closed")
  };
  function current(row) {
    const history = row.history || [];
    for (let i = history.length - 1; i >= 0; i--) {
      const event = history[i];
      if (event.revision === row.revision && event.assessment) return event.assessment;
    }
  }

  function localReference(url) {
    if (typeof url !== "string" || !url.startsWith("/") || url.startsWith("//")) return false;
    try {
      return new URL(url, location.origin).origin === location.origin;
    } catch {
      return false;
    }
  }

  const isAvailable = part => part.answerStatus === "available" && !!part.answer;
  const isUnavailable = part => ["withdrawn", "restricted", "superseded"].includes(part.answerStatus);
  const isAnswerPart = part => part.answerStatus || part.answer || part.disposition === "answered";
  const unverified = t("Disponibilité non vérifiée", "Availability unverified");

  function answerState(row, parts) {
    const recorded = labels[row.state] || row.state;
    const hadAnswer = ["satisfied", "partially-satisfied"].includes(row.state);
    let availability;
    if (parts.some(isAvailable)) {
      availability = parts.every(part => part.disposition === "answered" && isAvailable(part))
        ? labels.satisfied : labels["partially-satisfied"];
    } else if (parts.some(part => isAnswerPart(part) && !isUnavailable(part))) {
      availability = unverified;
    } else if (parts.some(isUnavailable)) {
      availability = t("Aucune réponse actuellement disponible", "No answer currently available");
    } else if (hadAnswer) {
      availability = unverified;
    }
    if (!availability || availability === recorded) return recorded;
    const assessment = row.state === "satisfied"
      ? t("Demande satisfaite lors de l’examen", "Answered at review time") : recorded;
    return availability + " · " + t("État enregistré", "Recorded state") + " — " + assessment;
  }

  const reasons = new Map([
    ["value_unavailable", t("Valeur non disponible", "Value unavailable")],
    ["conflicting_values", t("Valeurs contradictoires", "Conflicting values")],
    ["edge_unavailable", t("Relation non établie", "Relationship not established")],
    ["coverage_unavailable", t("Information manquante", "Information missing")],
    ["ambiguous_subject", t("Plusieurs sujets possibles", "Several possible subjects")],
    ["subject_unresolved", t("Sujet non identifié", "Subject not identified")],
    ["independent_evidence_required", t("Source indépendante requise", "Independent source required")]
  ]);
  const reasonText = value => reasons.get(value) ?? value;
  function updated(value) {
    const date = new Date(value);
    if (!value || Number.isNaN(date.getTime())) return value;
    return el("time", {datetime:value}, new Intl.DateTimeFormat(lang, {
      dateStyle:"medium", timeStyle:"short"
    }).format(date));
  }
  const entry = row => el("article", {},
    el("h2", {}, link("/requests/" + encodeURIComponent(row.id), row.payload.text)),
    el("small", {}, answerState(row, current(row)?.parts || []), " · ", updated(row.updatedAt)));

  function answerValue({value, label}) {
    if (typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value)) {
      const date = new Date(value);
      if (!Number.isNaN(date.getTime()) && date.toISOString().slice(0, 10) === value) {
        return new Intl.DateTimeFormat(lang, {dateStyle:"long",timeZone:"UTC"}).format(date);
      }
    }
    if (["string", "number", "boolean"].includes(typeof value)) return String(value);
    if (value && typeof value === "object") {
      const {title, type, lead} = value;
      const text = [title !== label && title, type, lead]
        .filter(field => typeof field === "string" && field.trim()).join(" · ");
      if (text) return text;
      if (typeof title === "string" && title.trim() && title === label) return "";
    }
    return t("Valeur indisponible", "Value unavailable");
  }

  function answers(row) {
    const parts = current(row)?.parts || [];
    const node = el("section", {}, el("h2", {}, answerState(row, parts)));
    for (const part of parts) {
      if (isAvailable(part)) {
        const answer = part.answer;
        const value = answerValue(answer);
        node.append(el("p", {}, el("strong", {}, answer.label), value && " · " + value));
        for (const ref of answer.references || []) {
          const label = [ref.title || ref.subjectId, ref.locator, "v" + ref.revision].filter(Boolean).join(" · ");
          node.append(el("p", {}, localReference(ref.url) ? el("a", {href:ref.url}, label) : label));
        }
      } else if (isAnswerPart(part)) {
        const message = part.answerStatus === "superseded"
          ? t("Référence remplacée. Voir l’historique.", "Reference superseded. See history.")
          : isUnavailable(part)
            ? t("Référence désormais indisponible.", "Reference no longer available.")
            : unverified;
        node.append(el("p", {}, part.query && el("strong", {}, part.query + " · "), message));
      } else if (part.reason || part.query) {
        node.append(el("p", {}, part.query && el("strong", {}, part.query),
          part.query && part.reason && " · ", reasonText(part.reason)));
      }
    }
    return node;
  }
  function withdraw(row, reason) {
    return button(t("Retirer ma demande","Withdraw request"), async () => {
      if (!reason.reportValidity()) return;
      await api("A22", {id:row.id, revision:row.revision, reason:reason.value, action:"withdraw"});
      refresh();
    }, true);
  }
  function editor(row) {
    const text = el("textarea", {required:true,maxlength:4000}, row?.payload.text || "");
    const verify = el("input", {type:"checkbox", checked:row?.payload.context?.verification});
    const use = el("input", {value:row?.payload.intendedUse || "", maxlength:256});
    const reason = el("input", {required:!!row});
    const submit = el("button", {}, row ? t("Préciser","Clarify") : t("Envoyer ma demande","Submit request"));
    const form = el("form", {class:"request-form"}, el("label", {}, t("Que cherchez-vous ?","What are you looking for?"), text),
      el("label", {}, t("Usage prévu, facultatif","Intended use, optional"), use),
      el("label", {class:"row"}, verify, el("span", {}, t("Demander une vérification indépendante","Request independent verification"))),
      row && el("label", {}, t("Motif de la modification ou du retrait","Reason for clarification or withdrawal"), reason),
      el("div", {class:"actions"}, submit, row && withdraw(row, reason)));
    form.onsubmit = async event => {
      event.preventDefault();
      const payload = {text:text.value, locale:row?.payload.locale || lang,
        context:{...row?.payload.context, verification:verify.checked}};
      if (row && text.value !== row.payload.text) delete payload.context.subjectChoices;
      if (use.value.trim()) payload.intendedUse = use.value.trim();
      submit.disabled = true;
      try {
        const result = row ? await api("A22", {id:row.id,revision:row.revision,reason:reason.value,
          action:"clarify",payload}) : await api("A19", payload);
        location.assign(link("/requests/" + encodeURIComponent(result.id),"").href);
      } catch (e) {report(e); submit.disabled = false;}
    };
    return form;
  }
  function review(row) {
    const last = current(row);
    const section = el("article", {}, el("h2", {}, row.payload.text), answers(row), detail(row));
    if (row.archived || ["withdrawn","satisfied","rejected","abandoned"].includes(row.state)) return section;
    const reason = el("textarea", {required:true});
    const apply = async (action, parts) => {
      if (!reason.reportValidity()) return;
      await api("A23", {id:row.id, revision:row.revision, previousAssessmentId:last?.id, action,
        assessment:{reason:reason.value,guideRevision:"coverage-1",parts}});
      refresh();
    };
    section.append(el("label", {}, t("Justification","Rationale"), reason),
      button(t("Relire le wiki","Check coverage"), () => apply("resolve", [])));
    for (const part of last?.parts || []) {
      if (["gap","unknown","clarification"].includes(part.disposition)) {
        const dimensions = part.targetDimensions || {};
        const stable = dimensions.identity && !dimensions.identity.startsWith("provisional:");
        const subject = el("input", {value:stable ? dimensions.identity : "",
          placeholder:t("Identifiant stable","Stable ID")});
        const predicate = el("input", {value:dimensions.predicate || "",
          placeholder:t("Propriété recherchée","Requested property")});
        const change = (disposition, target) => apply("review", [{id:part.id, disposition,
          reason:reason.value, ...(target && {target})}]);
        section.append(el("fieldset", {},
          el("legend", {}, part.query || reasonText(part.reason) || part.id),
          el("div", {class:"grid"}, el("label",{}, t("Sujet","Subject"), subject),
            el("label",{}, t("Propriété partageable","Shareable property"),predicate)),
          el("div",{class:"actions"},
            button(t("Lier la recherche","Link research"), () => {
              const identity = subject.value.trim();
              const property = predicate.value.trim();
              if (!identity || !property) {
                return notice(t("Précisez le sujet et la propriété.","Enter a subject and property."),true);
              }
              return change("gap", {qualifiers:{},period:null,language:row.payload.locale || lang,intendedUse:null,
                ...dimensions,identity,predicate:property});
            }),
            button(t("Demander des précisions","Ask for clarification"), () => change("clarification"),true),
            button(t("Refuser ce manque","Decline this gap"), () => change("rejected"),true))));
      }
      if (!part.targetId) continue;
      const fields = ["benefit","completeness","demand","preservation","confidence"];
      const inputs = fields.map(() => el("input",{type:"number",min:0,max:100}));
      const revision = el("input",{type:"number",min:1,value:part.targetRevision || 1});
      section.append(el("details", {}, el("summary", {}, t("Priorité","Priority") + " · " + part.targetId),
        el("label", {}, t("Révision de la cible","Target revision"),revision),
        el("div", {class:"grid"}, inputs.map((input,i) => el("label", {},
          t(["Utilité","Complétude","Demande","Préservation","Confiance"][i],fields[i])+" / 100",input))),
        button(t("Évaluer","Assess"), async () => {
          if (!reason.reportValidity() || !inputs.every(n=>n.reportValidity())) return;
          const values = inputs.map(n=>n.value ? Number(n.value) : null);
          const result = await api("A24", {id:part.targetId, revision:Number(revision.value), policy:"v1-priority/1",
            guideRevision:"coverage-1", rationale:reason.value, confidence:values[4],
            scores:Object.fromEntries(fields.slice(0,4).map((field,i)=>[field,values[i]]))});
          revision.value = result.target.revision;
          section.append(detail(result,t("Calcul de priorité","Priority calculation")));
          notice(t("Priorité enregistrée","Priority recorded") + " · " + (result.effectivePriority ?? "—"));
        })));
    }
    return section;
  }
  if (path.id) {
    const row = await api("A21", {id:path.id});
    root.append(link("/requests/",t("Toutes mes demandes","All requests")),el("h2",{},row.payload.text),answers(row));
    const choiceGroups = new Map();
    for (const choice of submissionClosed("A22") ? [] : row.choices || []) {
      if (!choiceGroups.has(choice.question)) {
        const group = el("fieldset", {}, el("legend", {}, choice.query));
        choiceGroups.set(choice.question, group);
        root.append(group);
      }
      choiceGroups.get(choice.question).append(button(choice.title + " · " + choice.type, async () => {
        const context = {...row.payload.context};
        context.subjectChoices = {...context.subjectChoices, [choice.question]:choice.subjectId};
        await api("A22", {id:row.id,revision:row.revision,action:"clarify", reason:"subject-choice",
          payload:{...row.payload,context}});
        refresh();
      },true));
    }
    if (!["withdrawn","satisfied","rejected","abandoned"].includes(row.state)) {
      if (submissionClosed("A22")) {
        root.append(submissionNotice());
        const reason = el("input", {required:true});
        root.append(el("div", {class:"request-form"},
          el("label", {}, t("Motif du retrait","Reason for withdrawal"), reason), withdraw(row, reason)));
      } else {
        root.append(editor(row));
      }
    } else if (!row.archived) root.append(button(t("Archiver","Archive"),async () => {
      await api("A22",{id:row.id,revision:row.revision,reason:"archive",action:"archive"});
      refresh();
    },true));
    root.append(detail(row,t("Historique de la demande","Request history")));
    return;
  }
  const admin = view.path === "/admin/requests";
  const list = el("div");
  let cursor;
  const more = button(t("Voir la suite","Load more"), load,true);
  async function load() {
    const page = await api("A20",admin ? {scope:"review",cursor} : {archived:"all",cursor});
    const rows = page.items || page.requests;
    if (!cursor && !rows.length) list.append(el("p",{},t("Aucune demande.","No requests yet.")));
    list.append(...rows.map(admin ? review : entry));
    cursor = page.next || page.nextCursor;
    more.hidden = !cursor;
  }
  if (!admin) root.append(submissionClosed("A19") ? submissionNotice() : editor());
  root.append(list,more);
  await load();
}
