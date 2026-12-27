/** Ask for knowledges by their title, now or later, and follow them. Everyone with the right sees the same schedule. */
export async function render(ui) {
  const {root, actor, lang, t, api, el, notice, report} = ui;
  const can = op => actor?.founder === true || actor?.actions?.includes(op);
  const statuses = {
    queued: t("En attente", "Waiting"), running: t("En cours", "At work"), delivered: t("Acquise", "Acquired"),
    refused: t("Non acquise", "Not acquired"), stopped: t("Arrêtée", "Stopped")
  };
  const time = seconds => new Intl.DateTimeFormat(lang, {dateStyle:"medium", timeStyle:"short"}).format(new Date(seconds * 1000));
  const minutes = seconds => t(`${Math.max(1, Math.round(seconds / 60))} min`, `${Math.max(1, Math.round(seconds / 60))} min`);

  function state(service) {
    const lines = [];
    if (!service.running) {
      lines.push(t("Le service d’acquisition ne tourne pas. Les titres restent en attente et rien n’est lancé.",
        "The acquisition service is not running. Titles stay waiting and nothing starts."));
    } else if (!service.model) {
      lines.push(t("L’accès à l’IA est indisponible ou son quota est atteint. Les titres restent en attente et rien n’est lancé.",
        "The AI is unavailable or its quota is reached. Titles stay waiting and nothing starts."));
    } else {
      lines.push(t("Le service est prêt.", "The service is ready."));
    }
    const exchange = service.exchange ?? {};
    if (exchange.knowledges) lines.push(t(`${exchange.knowledges} connaissances lisibles ici.`, `${exchange.knowledges} knowledges readable here.`));
    if (exchange.received) lines.push(t("Dernière réception : ", "Last reception: ") + time(exchange.received) + ".");
    if (exchange.sent) lines.push(t("Dernier envoi : ", "Last sending: ") + time(exchange.sent) + ".");
    if (exchange.waiting) lines.push(t(`${exchange.waiting} en attente d’envoi.`, `${exchange.waiting} waiting to be sent.`));
    if (exchange.conflicts) lines.push(t(`${exchange.conflicts} en conflit entre deux instances. Les deux textes sont gardés.`,
      `${exchange.conflicts} in conflict between two instances. Both texts are kept.`));
    if (exchange.aside) lines.push(t(`${exchange.aside} reçues mais illisibles par cette version. Leur dernière édition lisible reste affichée.`,
      `${exchange.aside} received but unreadable by this version. Their last readable edition stays.`));
    if (exchange.problem) lines.push(t("Le dernier échange a échoué. Il sera retenté.", "The last exchange failed. It will be tried again."));
    return el("section", {"aria-label":t("État", "State")}, el("h2", {}, t("État", "State")), lines.map(line => el("p", {}, line)));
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

  function row(item) {
    const facts = [statuses[item.status] ?? item.status];
    if (item.status === "queued") facts.push(t("départ ", "starts ") + time(item.at));
    if (item.seconds) facts.push(minutes(item.seconds));
    if (item.tokens) facts.push(new Intl.NumberFormat(lang).format(item.tokens) + " tokens");
    const open = ["queued", "running"].includes(item.status);
    return el("li", {}, el("strong", {}, item.title), el("p", {}, facts.join(" · ")),
      item.reason ? el("p", {}, item.reason) : null,
      open && can("K03") ? el("button", {type:"button", onclick:async event => {
        event.target.disabled = true;
        try {
          await api("K03", {id:item.id, revision:item.revision});
          await refresh();
        } catch (error) {
          event.target.disabled = false;
          report(error);
        }
      }}, t("Arrêter", "Stop") + " · " + item.title) : null);
  }

  const status = el("div", {"aria-live":"polite"});
  const list = el("div");
  async function refresh() {
    const data = await api("K01");
    status.replaceChildren(state(data.service));
    list.replaceChildren(el("h2", {}, t("Suivi", "Progress")), data.items.length
      ? el("ul", {}, data.items.map(row)) : el("p", {}, t("Aucune demande pour l’instant.", "No request yet.")));
  }
  root.append(status);
  if (can("K02")) root.append(form());
  root.append(list);
  await refresh();
  setInterval(() => document.hidden || refresh().catch(() => {}), 15000);
}
