/** Ask for knowledges by their title, now or later, and follow them. Everyone with the right sees the same schedule. */
export async function render(ui) {
  const {root, actor, lang, t, api, el, notice, report} = ui;
  const can = op => actor?.founder === true || actor?.actions?.includes(op);
  const statuses = {
    queued: t("En attente", "Waiting"), running: t("En cours", "At work"), delivered: t("Acquise", "Acquired"),
    refused: t("Non acquise", "Not acquired"), stopped: t("Arrêtée", "Stopped")
  };
  const time = seconds => new Intl.DateTimeFormat(lang, {dateStyle:"medium", timeStyle:"short"}).format(new Date(seconds * 1000));
  const minutes = seconds => `${Math.max(1, Math.round(seconds / 60))} min`;

  /** What the reader must know before asking, in one line. */
  function readiness(service) {
    if (!service.running) return t("Le service d’acquisition ne tourne pas. Les titres attendent et rien n’est lancé.",
      "The acquisition service is not running. Titles wait and nothing starts.");
    if (!service.model) return t("L’IA est indisponible ou son quota est atteint. Les titres attendent et rien n’est lancé.",
      "The AI is unavailable or its quota is reached. Titles wait and nothing starts.");
    return t("Le service est prêt.", "The service is ready.");
  }

  function exchanges(exchange) {
    const facts = [[t("Connaissances lisibles ici", "Knowledges readable here"), exchange.knowledges],
      [t("Dernière réception", "Last reception"), exchange.received && time(exchange.received)],
      [t("Dernier envoi", "Last sending"), exchange.sent && time(exchange.sent)],
      [t("En attente d’envoi", "Waiting to be sent"), exchange.waiting]].filter(([, value]) => value);
    const warnings = [];
    if (exchange.conflicts) warnings.push(t(`En conflit avec une autre instance : ${exchange.conflicts}. Les deux textes sont gardés.`,
      `In conflict with another instance: ${exchange.conflicts}. Both texts are kept.`));
    if (exchange.aside) warnings.push(t(`Reçues mais illisibles par cette version : ${exchange.aside}. Leur dernière édition lisible reste affichée.`,
      `Received but unreadable by this version: ${exchange.aside}. Their last readable edition stays.`));
    if (exchange.problem) warnings.push(t("Le dernier échange a échoué. Il sera retenté.", "The last exchange failed. It will be tried again."));
    return facts.length || warnings.length ? [el("h2", {}, t("Échanges", "Exchanges")), warnings.map(line => el("p", {}, line)),
      el("dl", {}, facts.map(([label, value]) => [el("dt", {}, label), el("dd", {}, String(value))]))] : [];
  }

  /** The service answers in English. A reader gets the known reasons in their language. */
  function why(reason) {
    const known = [
      [/validator refused/, "Le texte ne respecte pas toutes les règles de publication.", "The text does not follow every publication rule."],
      [/time limit/, "Le temps accordé est écoulé. Relancer le titre reprend le travail.", "The time allowed is over. Asking again resumes the work."],
      [/token limit|allowance/, "Le volume accordé est atteint.", "The volume allowed is reached."],
      [/same text again/, "Le rédacteur n’arrive plus à améliorer le texte.", "The writer cannot improve the text any more."],
      [/Stopped by request|^stopped$/, "Arrêtée sur demande.", "Stopped by request."],
      [/lose something|would be lost/, "La nouvelle édition ferait perdre une information.", "The new edition would lose something."],
      [/no place was chosen/, "Aucun domaine n’a pu être choisi pour ce titre.", "No topic could be chosen for this title."]
    ];
    const published = reason.match(/already published as « (.+?) »/);
    if (published) return t(`Déjà publiée : « ${published[1]} ».`, `Already published: “${published[1]}”.`);
    const found = known.find(([pattern]) => pattern.test(reason));
    return found ? t(found[1], found[2]) : t("Raison technique : ", "Technical reason: ") + reason;
  }

  function form() {
    const names = el("textarea", {name:"titles", required:true, rows:3, maxlength:4800});
    const when = el("input", {name:"at", type:"datetime-local"});
    const submit = el("button", {type:"submit"}, t("Lancer", "Launch"));
    return el("form", {onsubmit:async event => {
      event.preventDefault();
      submit.disabled = true;
      try {
        const titles = names.value.split(/\r?\n/).map(line => line.trim()).filter(Boolean);
        const at = when.value ? Math.floor(new Date(when.value).getTime() / 1000) : undefined;
        await api("K02", at === undefined ? {titles} : {titles, at});
        names.value = when.value = "";
        await refresh();
        notice(t("Demande enregistrée. La page peut être fermée.", "Request saved. You can close this page."));
      } catch (error) {
        report(error);
      } finally {
        submit.disabled = false;
      }
    }},
    el("h2", {}, t("Demander des connaissances", "Ask for knowledges")),
    el("label", {}, t("Titres, un par ligne", "Titles, one per line"), names),
    el("label", {}, t("Heure de départ, vide pour maintenant", "Start time, empty for now"), when), submit);
  }

  function row(item, now) {
    const facts = [statuses[item.status] ?? item.status];
    if (item.status === "queued" && item.at > now) facts.push(t("départ ", "starts ") + time(item.at));
    if (item.seconds) facts.push(minutes(item.seconds));
    if (item.tokens) facts.push(new Intl.NumberFormat(lang).format(item.tokens) + " tokens");
    const open = ["queued", "running"].includes(item.status);
    return el("li", {}, el("strong", {}, item.title), el("p", {}, facts.join(" · ")),
      item.reason ? el("p", {}, why(item.reason)) : null,
      open && can("K03") ? el("button", {type:"button", class:"secondary", "aria-label":t("Arrêter", "Stop") + " · " + item.title, onclick:async event => {
        event.target.disabled = true;
        try {
          await api("K03", {id:item.id, revision:item.revision});
          await refresh();
        } catch (error) {
          event.target.disabled = false;
          report(error);
        }
      }}, t("Arrêter", "Stop")) : null);
  }

  const status = el("p", {"aria-live":"polite"});
  const list = el("div");
  const trade = el("section");
  async function refresh() {
    const data = await api("K01");
    status.textContent = readiness(data.service);
    trade.replaceChildren(...exchanges(data.service.exchange ?? {}).flat(Infinity));
    list.replaceChildren(el("h2", {}, t("Suivi", "Progress")), data.items.length
      ? el("ul", {}, data.items.map(item => row(item, data.now))) : el("p", {}, t("Aucune demande pour l’instant.", "No request yet.")));
  }
  root.append(status);
  if (can("K02")) root.append(form());
  root.append(list, trade);
  await refresh();
  setInterval(() => document.hidden || refresh().catch(() => {}), 15000);
}
