/** Cited pages that disappeared or no longer hold a figure. Each sentence can be sent to a check, and nothing changes by itself. */
export async function render(ui) {
  const {root, actor, lang, t, api, el, link, notice, report} = ui;
  const can = op => actor?.founder === true || actor?.actions?.includes(op);
  const day = seconds => new Intl.DateTimeFormat(lang, {dateStyle:"long"}).format(new Date(seconds * 1000));
  const list = el("div", {class:"knowledge-followed"});
  const summary = el("p", {"aria-live":"polite"});

  function doubt(item, row) {
    const gone = item.state === "gone";
    return el("li", {}, el("blockquote", {}, row.fact ? `${row.fact} · ${row.text}` : row.text),
      !gone && row.missing.length ? el("p", {}, t("La page a changé pour : ", "The page changed for: ") + row.missing.join(", ")) : null,
      can("K07") && item.lang === "fr" ? el("button", {type:"button", class:"secondary", onclick:async event => {
        const button = event.currentTarget;
        button.disabled = true;
        try {
          await api("K07", {id:item.id, revision:item.revision, number:row.number, sentence:row.text, why:gone
            ? t(`La page citée ${item.address} n’existe plus. Vérifiez la phrase avec une autre source.`, `The cited page ${item.address} is gone. Check the sentence with another source.`).slice(0, 1000)
            : row.missing.length ? t(`La page citée ${item.address} a changé pour ${row.missing.join(", ")}. Vérifiez si la valeur a changé.`, `The cited page ${item.address} changed for ${row.missing.join(", ")}. Check whether the value changed.`).slice(0, 1000)
              : t(`Le texte de la page citée ${item.address} a changé. Vérifiez que la phrase reste juste.`, `The text of the cited page ${item.address} changed. Check that the sentence is still right.`).slice(0, 1000)});
          await refresh();
          notice(t("Vérification demandée. Le texte ne change que si une source le prouve.", "Check requested. The text changes only if a source proves it."));
        } catch (error) {
          button.disabled = false;
          if (error.status === 409) notice(t("Une demande sur cette fiche est déjà en cours, ou le texte a changé.", "A request on this knowledge is already open, or the text changed."), true);
          else report(error);
        }
      }}, t("Faire vérifier", "Have it checked")) : null);
  }

  async function refresh() {
    const data = await api("K10");
    summary.textContent = data.visited ? t(`${data.visited} pages citées suivies. Dernière visite : ${day(data.last)}.`, `${data.visited} cited pages followed. Last visit: ${day(data.last)}.`)
      : t("Aucune page citée n’a encore été revue.", "No cited page was visited again yet.");
    list.replaceChildren(data.items.length ? el("ul", {}, data.items.map(item => el("li", {}, el("p", {}, el("strong", {}, link(`/admin/knowledges/${item.id}`, item.title))),
      el("p", {}, item.state === "gone" ? t("Page disparue : ", "Page gone: ") : t("Page modifiée : ", "Page changed: "), el("a", {href:item.address, rel:"noreferrer"}, new URL(item.address).hostname.replace(/^www\./, "")), " · " + day(item.checked)),
      el("ul", {}, item.sentences.map(row => doubt(item, row))), item.count > item.sentences.length ? el("p", {}, t(`Et ${item.count - item.sentences.length} autres phrases du même passage.`, `And ${item.count - item.sentences.length} more sentences of the same passage.`)) : null))) : el("p", {}, t("Aucune source suivie n’a disparu ni changé.", "No followed source disappeared or changed.")));
  }
  root.append(summary, list);
  await refresh();
}
