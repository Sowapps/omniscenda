/** Two texts of one knowledge, written on two instances. A person keeps one, the other, or both under two titles. */
export async function render(ui) {
  const {root, actor, lang, t, api, el, notice, report} = ui;
  const can = op => actor?.founder === true || actor?.actions?.includes(op);
  const origins = {forge:t("Forge", "Forge"), production:"Production"};
  const reasons = [
    [/corrected on both sides/, "Les deux instances ont corrigé la même fiche.", "Both instances corrected the same knowledge."],
    [/same title/, "Les deux instances ont écrit une fiche sous le même titre.", "Both instances wrote a knowledge under the same title."],
    [/same subject/, "Les deux instances ont écrit le même sujet sous deux noms.", "Both instances wrote the same subject under two names."],
    [/after this withdrawal/, "Une instance a retiré la fiche, l’autre l’a corrigée.", "One instance withdrew the knowledge, the other one corrected it."],
    [/withdrawn/, "Une instance a retiré la fiche, l’autre l’a complétée.", "One instance withdrew the knowledge, the other one completed it."],
    [/cannot read/, "Le texte lisible ici ne peut pas encore être comparé : l’autre vient d’une version plus récente.", "The other text comes from a later version and cannot be compared yet."]
  ];
  const explain = reason => { const found = reasons.find(([pattern]) => pattern.test(reason)); return found ? t(found[1], found[2]) : reason; };
  const list = el("div");
  let state;

  function text(side, name) {
    if (!side) return el("section", {}, el("h3", {}, name), el("p", {}, t("Texte illisible par cette version.", "This version cannot read it.")));
    const parts = [];
    let heading;
    for (const row of side.sentences) {
      const label = row.fact ? t("Repères", "Key facts") : row.heading;
      if (label && label !== heading) parts.push(el("h4", {}, heading = label));
      parts.push(el("p", {class:row.alone ? "alone" : null}, row.fact ? `${row.fact} · ${row.text}` : row.text));
    }
    return el("section", {}, el("h3", {}, name), el("p", {}, el("strong", {}, side.title ?? t("Fiche retirée", "Withdrawn knowledge")), ` · ${origins[side.origin] ?? side.origin} · ` + t("édition ", "edition ") + side.revision),
      side.withdrawn ? el("p", {}, t("Les lecteurs ne voient plus cette fiche.", "Readers no longer see this knowledge.")) : parts);
  }

  function decide(item, input, label, secondary) {
    return el("button", {type:"button", class:secondary ? "secondary" : null, onclick:async event => {
      const button = event.currentTarget;
      button.disabled = true;
      try {
        await api("K12", {id:item.id, ...input()});
        await refresh();
        notice(t("Choix enregistré. L’autre texte reste gardé dans le dossier des décisions.", "Choice saved. The other text stays in the folder of the decisions."));
      } catch (error) {
        button.disabled = false;
        if (error.status === 409) notice(t("Ce titre est déjà pris, ou une demande est déjà en cours sur cette fiche.", "This title is taken, or a request on this knowledge is already open."), true);
        else report(error);
      }
    }}, label);
  }

  function shown(item) {
    const title = el("input", {maxlength:200, value:item.aside?.title ?? ""});
    const has = choice => can("K12") && !item.waiting && item.choices.includes(choice);
    return el("article", {class:"knowledge-conflict"}, el("h2", {}, item.aside?.title ?? item.shown?.title ?? t("Fiche", "Knowledge")), el("p", {}, explain(item.reason)),
      el("p", {}, t("Les phrases marquées n’existent que d’un côté.", "The marked sentences stand on one side only.")),
      item.waiting ? el("p", {}, el("strong", {}, t("Choix enregistré, en cours d’application.", "Choice saved, being applied."))) : null,
      el("div", {class:"knowledge-sides"}, text(item.shown, t("Texte lu aujourd’hui", "Text read today")), text(item.aside, t("Texte mis de côté", "Text put aside"))),
      el("div", {class:"knowledge-decisions"}, has("shown") ? decide(item, () => ({keep:"shown"}), item.shown.withdrawn ? t("Laisser la fiche retirée", "Leave it withdrawn") : t("Garder le texte lu aujourd’hui", "Keep the text read today")) : null,
        has("aside") ? decide(item, () => ({keep:"aside"}), item.aside.withdrawn ? t("Retirer la fiche", "Withdraw the knowledge") : t("Prendre le texte mis de côté", "Take the text put aside"), true) : null,
        has("both") ? el("div", {}, el("label", {}, t("Garder les deux : titre du texte mis de côté", "Keep both: title of the text put aside"), title), decide(item, () => ({keep:"both", title:title.value}), t("Garder les deux", "Keep both"), true)) : null));
  }

  async function refresh() {
    const data = await api("K11");
    const now = JSON.stringify(data.items);
    if (now === state || list.contains(document.activeElement) && document.activeElement.matches("input") && state !== undefined && data.items.some(item => item.choices.includes("both")) && !data.items.some(item => item.waiting)) return;
    state = now;
    list.replaceChildren(...(data.items.length ? data.items.map(shown) : [el("p", {}, t("Aucun conflit. Les deux instances ont les mêmes textes.", "No conflict. Both instances have the same texts."))]));
  }
  root.append(list);
  await refresh();
  setInterval(() => document.hidden || refresh().catch(() => {}), 15000);
}
