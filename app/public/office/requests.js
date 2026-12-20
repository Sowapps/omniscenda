export async function render(ui) {
  const {root, path, view, t, api, el, link, lang, button, detail, report, notice, refresh} = ui;
  const labels = {
    proposed:t("Proposée","Proposed"), accepted:t("Recherche à mener","Research needed"),
    satisfied:t("Réponse disponible","Answered"), withdrawn:t("Retirée","Withdrawn"),
    "needs-clarification":t("À préciser","Clarification requested"),
    "partially-satisfied":t("Réponse partielle","Partially answered"),
    rejected:t("Refusée","Declined"), abandoned:t("Classée sans suite","Closed")
  };
  const entry = row => el("article", {},
    el("h2", {}, link("/requests/" + encodeURIComponent(row.id), row.payload.text)),
    el("small", {}, labels[row.state], " · ", row.updatedAt));
  const current = row => row.history.filter(e => e.revision === row.revision && e.assessment).at(-1)?.assessment;
  function answers(row) {
    const node = el("section", {}, el("h2", {}, labels[row.state] || row.state));
    for (const part of current(row)?.parts || []) {
      if (part.answer) {
        const answer = part.answer;
        const value = /^\d{4}-\d{2}-\d{2}$/.test(answer.value)
          ? new Intl.DateTimeFormat(lang, {dateStyle:"long",timeZone:"UTC"}).format(new Date(answer.value))
          : String(answer.value);
        node.append(el("p", {}, el("strong", {}, answer.label + " · "), value));
        for (const ref of answer.references) {
          const label = [ref.title || ref.subjectId, ref.locator, "v" + ref.revision].filter(Boolean).join(" · ");
          node.append(el("p", {}, ref.url?.startsWith("/") ? el("a", {href:ref.url}, label) : label));
        }
      } else if (part.answerStatus) {
        node.append(el("p", {}, t("Référence désormais indisponible.", "Reference no longer available.")));
      } else if (part.reason || part.query) {
        node.append(el("p", {}, part.query && el("strong", {}, part.query + " · "),
          part.reason?.replaceAll("_"," ") || ""));
      }
    }
    return node;
  }
  function editor(row) {
    const text = el("textarea", {required:true,maxlength:4000}, row?.payload.text || "");
    const verify = el("input", {type:"checkbox", checked:row?.payload.context?.verification});
    const use = el("input", {value:row?.payload.intendedUse || "", maxlength:256});
    const reason = el("input", {required:!!row});
    const submit = el("button", {}, row ? t("Préciser","Clarify") : t("Envoyer ma demande","Submit request"));
    const form = el("form", {}, el("label", {}, t("Que cherchez-vous ?","What are you looking for?"), text),
      el("label", {}, t("Usage prévu, facultatif","Intended use, optional"), use),
      el("label", {class:"row"}, verify, t("Demander une vérification indépendante","Request independent verification")),
      row && el("label", {}, t("Motif de la modification ou du retrait","Reason for clarification or withdrawal"), reason),
      el("div", {class:"actions"}, submit, row && button(t("Retirer ma demande","Withdraw request"), async () => {
        if (!reason.reportValidity()) return;
        await api("A22", {id:row.id, revision:row.revision, reason:reason.value, action:"withdraw"});
        refresh();
      }, true)));
    form.onsubmit = async event => {
      event.preventDefault();
      const payload = {text:text.value, locale:row?.payload.locale || lang,
        context:{...row?.payload.context, verification:verify.checked}};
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
          el("legend", {}, part.query || part.reason?.replaceAll("_"," ") || part.id),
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
    for (const choice of row.choices || []) {
      root.append(button(choice.title + " · " + choice.type, async () => {
        await api("A22", {id:row.id,revision:row.revision,action:"clarify", reason:"subject-choice",
          payload:{...row.payload,context:{...row.payload.context,subjectId:choice.subjectId}}});
        refresh();
      },true));
    }
    if (!["withdrawn","satisfied","rejected","abandoned"].includes(row.state)) root.append(editor(row));
    else if (!row.archived) root.append(button(t("Archiver","Archive"),async () => {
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
  if (!admin) root.append(editor());
  root.append(list,more);
  await load();
}
