/** Look after one published knowledge: contest a sentence, give another title, and follow what was decided. */
export async function render(ui) {
  const {root, path, actor, lang, t, api, el, notice, report} = ui;
  const can = op => actor?.founder === true || actor?.actions?.includes(op);
  const id = path.id;
  const open = item => ["queued", "running", "choice"].includes(item.status);
  const reasons = [
    [/no longer in the text/i, "La phrase n’est plus dans le texte. Choisissez-la à nouveau.", "The sentence is no longer in the text. Choose it again."],
    [/text has changed/i, "La fiche a changé depuis son ouverture. Relisez la phrase, puis envoyez à nouveau.", "The knowledge changed since you opened it. Read the sentence, then send again."],
    [/already waiting/i, "Une demande sur cette fiche est déjà en cours.", "A request on this knowledge is already open."],
    [/French edition/i, "Le service corrige seulement les fiches dont le texte d’origine est en français.", "The service corrects only knowledges written in French."],
    [/translations/i, "Cette fiche a des traductions relues, à corriger en même temps.", "This knowledge has reviewed translations to correct with it."],
    [/lose something/i, "La correction ferait perdre une autre information. Le texte reste tel quel.", "The correction would lose something else. The text stays as it is."],
    [/edition changed/i, "La fiche a changé entre-temps. Refaites la demande.", "The knowledge changed meanwhile. Ask again."],
    [/already leads to « (.*) »/i, "Ce titre mène déjà à la fiche « $1 ».", "This title already leads to “$1”."],
    [/already its title/i, "La fiche porte déjà ce titre.", "This is already its title."],
    [/another name of « (.*) »/i, "C’est aussi un autre nom de « $1 ». Confirmez que les deux sujets diffèrent.", "This is another name of “$1”. Confirm that both subjects differ."],
    [/knowledge has changed/i, "La fiche a changé. Regardez à nouveau les effets.", "The knowledge changed. Look at the effects again."],
    [/too many times/i, "Cette fiche a déjà été corrigée trop de fois. Il faut la réécrire.", "This knowledge was corrected too many times. It must be written again."],
    [/Stopped by request/i, "Arrêtée sur demande.", "Stopped by request."]
  ];
  const why = reason => {
    const found = reasons.find(([pattern]) => pattern.test(reason));
    return found ? t(found[1], found[2]).replace("$1", reason.match(found[0])[1] ?? "") : t("Raison technique : ", "Technical reason: ") + reason;
  };

  function renamed(item) {
    const state = ({queued:t("Renommage en attente", "Rename waiting"), running:t("Renommage en cours", "Being renamed"), delivered:t("Renommée", "Renamed"), refused:t("Renommage refusé", "Rename refused"), stopped:t("Arrêté", "Stopped")})[item.status] ?? item.status;
    return el("li", {}, el("strong", {}, state), el("p", {}, `« ${item.title} » → « ${item.move.title} »`), item.reason ? el("p", {}, why(item.reason)) : null);
  }

  /** Where the request stands, then the decision with its proofs. */
  function followed(item) {
    const answer = item.answer;
    const state = item.status === "delivered" ? t("Corrigée", "Corrected") : item.status === "refused" && answer ? t("Texte gardé", "Text kept")
      : ({queued:t("En attente", "Waiting"), running:t("Vérification en cours", "Being checked"), refused:t("Sans suite", "Not done"), stopped:t("Arrêtée", "Stopped")})[item.status] ?? item.status;
    const verdict = answer && item.status === "refused" ? (answer.verdict === "right" ? t("Les sources confirment la phrase.", "The sources support the sentence.")
      : t("Aucune source ouverte ne prouve l’erreur.", "No opened source proves the error.")) : null;
    return el("li", {}, el("strong", {}, state), el("blockquote", {}, item.contest.sentence), el("p", {}, t("Signalé : ", "Reported: ") + item.contest.why),
      verdict ? el("p", {}, verdict) : null, answer ? el("p", {}, answer.reason) : item.reason ? el("p", {}, why(item.reason)) : null,
      ...(answer?.changes ?? []).map(change => el("div", {class:"knowledge-change"}, el("p", {}, el("del", {}, change.before)), el("p", {}, change.after ? el("ins", {}, change.after) : t("Phrase retirée.", "Sentence removed.")))),
      answer?.addresses?.length ? el("ul", {class:"knowledge-proofs"}, answer.addresses.map(address => el("li", {}, el("a", {href:address, rel:"noreferrer"}, new URL(address).hostname.replace(/^www\./, ""))))) : null,
      open(item) && can("K03") ? el("button", {type:"button", class:"secondary", onclick:async event => {
        event.target.disabled = true;
        try { await api("K03", {id:item.id, revision:item.revision}); await refresh(); }
        catch (error) { event.target.disabled = false; report(error); }
      }}, t("Arrêter", "Stop")) : null);
  }

  /** What another title touches is shown before anyone can ask for it. */
  function titled() {
    const name = el("input", {name:"title", required:true, maxlength:200, value:data.title});
    const effects = el("div", {class:"knowledge-effects", "aria-live":"polite"});
    const names = rows => rows.map(row => row.title ?? row).join(", ");
    name.addEventListener("input", () => effects.replaceChildren());
    const fail = error => { if (error.status === 409) notice(why(error.message), true); else report(error); };
    title.replaceChildren(el("h2", {}, t("Renommer", "Rename")), el("form", {onsubmit:async event => {
      event.preventDefault();
      effects.replaceChildren();
      try {
        const found = await api("K08", {id, title:name.value});
        const apart = el("input", {type:"checkbox", name:"apart"});
        const refused = found.taken ? t(`Ce titre mène déjà à la fiche « ${found.taken.title} ».`, `This title already leads to “${found.taken.title}”.`) : found.waiting ? t("Une demande pour ce titre est déjà en attente.", "A request for this title is already waiting.")
          : found.translated ? t("Son titre a une traduction relue, à changer en même temps.", "Its title has a reviewed translation to change with it.") : null;
        const place = address => address.split("/").pop();
        if (!found.formerAddress) return effects.append(el("p", {}, el("strong", {}, refused)));
        effects.append(el("ul", {}, el("li", {}, t("Adresse : ", "Address: ") + place(found.formerAddress) + " → " + place(found.address)), el("li", {}, t(`L’ancienne adresse de « ${found.former} » mènera toujours à la fiche.`, `The former address of “${found.former}” will still lead to the knowledge.`)),
          el("li", {}, t("On la trouvera encore sous : ", "It will still be found as: ") + names(found.names)),
          el("li", {}, found.count ? (found.count === 1 ? t("Une fiche l’ouvre et garde son lien : ", "One knowledge opens it and keeps its link: ") : t(`${found.count} fiches l’ouvrent et gardent leur lien : `, `${found.count} knowledges open it and keep their link: `)) + names(found.opens) + (found.count > found.opens.length ? "…" : "") : t("Aucune autre fiche ne l’ouvre.", "No other knowledge opens it.")),
          el("li", {}, t("Son texte et ses sources ne changent pas. L’édition actuelle reste dans l’historique.", "Its text and its sources stay the same. The present edition stays in the history."))));
        if (refused) return effects.append(el("p", {}, el("strong", {}, refused)));
        if (found.bears.length) effects.append(el("label", {}, t(`C’est aussi un autre nom de « ${names(found.bears)} ». Les deux sujets sont différents.`, `This is also another name of “${names(found.bears)}”. Both subjects differ.`), apart));
        effects.append(el("button", {type:"button", onclick:async event => {
          const button = event.currentTarget;
          button.disabled = true;
          try {
            await api("K09", {id, revision:found.revision, title:found.title, apart:apart.checked || undefined});
            effects.replaceChildren();
            await refresh();
            notice(t("Renommage demandé.", "Rename requested."));
          } catch (error) { button.disabled = false; fail(error); }
        }}, t(`Renommer en « ${found.title} »`, `Rename to “${found.title}”`)));
      } catch (error) { fail(error); }
    }}, el("label", {}, t("Nouveau titre", "New title"), name), el("button", {type:"submit", class:"secondary"}, t("Voir les effets", "Show the effects"))), effects);
  }

  const title = el("section", {class:"knowledge-title-change"});
  const head = el("div");
  const choice = el("section", {class:"knowledge-sentences"});
  const form = el("section", {class:"knowledge-contest", hidden:true});
  const past = el("section", {class:"knowledge-followed"});
  let data, revision, pastState, chosen;

  function contested(row) {
    chosen = row;
    const words = el("textarea", {name:"why", required:true, rows:4, minlength:10, maxlength:1000});
    form.hidden = false;
    form.replaceChildren(el("h2", {}, t("Ce qui est faux", "What is wrong")), el("blockquote", {}, row.fact ? `${row.fact} · ${row.text}` : row.text), el("form", {onsubmit:async event => {
      event.preventDefault();
      const button = event.submitter;
      if (button) button.disabled = true;
      try {
        await api("K07", {id, revision:data.revision, number:chosen.number, sentence:chosen.text, why:words.value});
        form.hidden = true;
        await refresh();
        notice(t("Demande enregistrée. Le texte ne change que si une source le prouve.", "Request saved. The text changes only if a source proves it."));
        past.scrollIntoView({block:"start"});
      } catch (error) {
        if (button) button.disabled = false;
        if (error.status === 409) { notice(why(error.message), true); await refresh(); }
        else report(error);
      }
    }}, el("label", {}, t("Expliquez l’erreur. Une adresse où vérifier aide beaucoup.", "Explain the error. An address to check it helps a lot."), words),
    el("button", {type:"submit"}, t("Faire vérifier", "Have it checked")), el("button", {type:"button", class:"secondary", onclick:() => { form.hidden = true; }}, t("Annuler", "Cancel"))));
    form.scrollIntoView({block:"start"});
    words.focus({preventScroll:true});
  }

  function sentences() {
    const filter = el("input", {type:"search", autocomplete:"off"});
    const list = el("div");
    const plain = text => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
    const shown = () => {
      const asked = plain(filter.value).split(/\s+/).filter(Boolean);
      const parts = new Map();
      for (const row of data.sentences) {
        if (!asked.every(word => plain(`${row.heading ?? ""} ${row.fact ?? ""} ${row.text}`).includes(word))) continue;
        const heading = row.fact ? t("Repères", "Key facts") : row.heading ?? t("Introduction", "Introduction");
        parts.set(heading, [...(parts.get(heading) ?? []), row]);
      }
      list.replaceChildren(...(parts.size ? [...parts].map(([heading, rows], index) => el("details", {open:asked.length > 0 || index === 0}, el("summary", {}, `${heading} (${rows.length})`),
        el("ul", {}, rows.map(row => el("li", {}, el("button", {type:"button", class:"sentence", onclick:() => contested(row)}, row.fact ? `${row.fact} · ${row.text}` : row.text)))))) : [el("p", {}, t("Aucune phrase ne contient ces mots.", "No sentence holds these words."))]));
    };
    filter.addEventListener("input", shown);
    choice.replaceChildren(el("h2", {}, t("Signaler une erreur", "Report an error")), el("p", {}, t("Choisissez la phrase fausse. Un agent rédacteur vérifie les sources, puis un agent relecteur contrôle la correction. Sans preuve, le texte reste.",
      "Choose the wrong sentence. A writing agent checks the sources, then a reading agent checks the correction. Without a proof the text stays.")), el("label", {}, t("Quelques mots de la phrase", "A few words of the sentence"), filter), list);
    shown();
  }

  async function refresh() {
    data = await api("K06", {id});
    if (revision !== data.revision) {
      // The same sentence can stand elsewhere in the new edition. What was typed on it stays.
      chosen = chosen && data.sentences.find(row => row.text === chosen.text);
      if (!chosen) form.hidden = true;
      revision = data.revision;
      head.replaceChildren(el("p", {class:"knowledge-title"}, el("strong", {}, data.title), " · " + t("édition ", "edition ") + data.revision), el("p", {}, el("a", {href:`/reader/?id=${encodeURIComponent(id)}&lang=${lang}`}, t("Lire la fiche", "Read the knowledge"))));
      if (can("K07")) sentences();
      if (can("K08") && can("K09")) titled();
    }
    const asked = data.requests.filter(item => item.contest || item.move);
    const state = JSON.stringify(asked);
    if (state === pastState) return;
    pastState = state;
    past.replaceChildren(...(asked.length ? [el("h2", {}, t("Demandes et décisions", "Requests and decisions")), el("ul", {}, asked.map(item => item.contest ? followed(item) : renamed(item)))] : []));
  }
  root.append(head, form, choice, title, past);
  await refresh();
  setInterval(() => document.hidden || refresh().catch(() => {}), 15000);
}
