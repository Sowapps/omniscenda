/** Ask for knowledges by their title, now or later, and follow them. Everyone with the right sees the same schedule. */
export async function render(ui) {
  const {root, actor, lang, t, api, el, link, notice, report} = ui;
  const can = op => actor?.founder === true || actor?.actions?.includes(op);
  const statuses = {
    queued: t("En attente", "Waiting"), running: t("En cours", "At work"), delivered: t("Acquise", "Acquired"),
    refused: t("Non acquise", "Not acquired"), stopped: t("Arrêtée", "Stopped"), choice: t("Sens à choisir", "Meaning to choose")
  };
  const time = seconds => new Intl.DateTimeFormat(lang, {dateStyle:"medium", timeStyle:"short"}).format(new Date(seconds * 1000));
  const minutes = seconds => `${Math.max(1, Math.round(seconds / 60))} min`;
  const completeLabel = t("Compléter", "Complete");
  const completing = new Set();
  const publishedTitle = reason => reason.match(/already published as « (.+) »\. It can be completed\./i)?.[1];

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
    if (exchange.conflicts) warnings.push([t(`En conflit avec une autre instance : ${exchange.conflicts}. Les deux textes sont gardés. `,
      `In conflict with another instance: ${exchange.conflicts}. Both texts are kept. `), can("K11") ? link("/admin/conflicts", t("Choisir", "Choose")) : ""]);
    if (exchange.aside) warnings.push(t(`Reçues mais illisibles par cette version : ${exchange.aside}. Leur dernière édition lisible reste affichée.`,
      `Received but unreadable by this version: ${exchange.aside}. Their last readable edition stays.`));
    if (exchange.problem) warnings.push(t("Le dernier échange a échoué. Il sera retenté.", "The last exchange failed. It will be tried again."));
    return facts.length || warnings.length ? [el("h2", {}, t("Échanges", "Exchanges")), warnings.map(line => el("p", {}, line)),
      el("dl", {}, facts.map(([label, value]) => [el("dt", {}, label), el("dd", {}, String(value))]))] : [];
  }

  /** The service answers in English. A reader gets the known reasons in their language. */
  function why(reason) {
    const lostImage = reason.match(/the illustration\. (.*)/i)?.[1];
    if (lostImage) return t("L’illustration ne peut pas être reprise. La fiche reste publiée.",
      "The illustration cannot be retained. The current edition stays published.") + " " + lostImage;
    const loss = reason.match(/a reader would lose something, (.*)/i)?.[1];
    if (loss) return t("La fiche reste publiée. Éléments qui seraient perdus : ", "The current edition stays published. Items that would be lost: ") +
      (lang === "fr" ? loss.replace(/(^|, )(measure|link to|source|figure|slug|title|revision) /g,
        (_, separator, word) => separator + ({measure:"mesure", "link to":"lien vers", source:"source", figure:"nombre", slug:"adresse", title:"titre", revision:"édition"})[word] + " ") : loss);
    const other = reason.match(/treats another subject and stays unpublished: (.*)/i)?.[1];
    if (other) return t("Le texte traite un autre sujet. Il est gardé et reste non publié : ", "The text treats another subject. It is kept and stays unpublished: ") + other;
    const known = [
      [/validator refused/, "Le texte ne respecte pas toutes les règles de publication.", "The text does not follow every publication rule."],
      [/time limit/, "Le temps accordé est écoulé.", "The time allowed is over."],
      [/token limit|allowance/, "Le volume accordé est atteint.", "The volume allowed is reached."],
      [/same text again/, "Le rédacteur n’arrive plus à améliorer le texte.", "The writer cannot improve the text any more."],
      [/^Kept as it is$/, "Gardée telle quelle.", "Kept as it is."],
      [/has just been published/, "Une fiche au nom proche vient de paraître. La publication reprend toute seule.", "A knowledge with a similar name was just published. The publication goes on by itself."],
      [/Stopped by request|^stopped$/, "Arrêtée sur demande.", "Stopped by request."],
      [/illustration could not be reviewed/i, "L’illustration n’a pas pu être vérifiée. La fiche reste publiée.", "The illustration could not be checked. The current edition stays published."],
      [/lose something|would be lost/i, "La nouvelle édition ferait perdre une information. La fiche reste publiée.", "The new edition would lose information. The current edition stays published."],
      [/published edition changed/i, "La fiche a changé depuis le début de la rédaction. Demandez de compléter l’édition actuelle.", "The edition changed during writing. Ask to complete the current edition."],
      [/no readable published knowledge/i, "Aucune fiche publiée et lisible ne porte ce titre exact.", "No readable published knowledge has this exact title."],
      [/several readable published knowledges/i, "Plusieurs fiches portent ce titre. La demande doit désigner une seule fiche.", "Several knowledges share this title. The request must identify one knowledge."],
      [/only a French edition/i, "Le service peut compléter les fiches dont le texte d’origine est en français.", "The service can complete editions written in French."],
      [/already waiting/i, "Une demande pour ce titre est déjà en cours ou en attente.", "A request for this title is already open."],
      [/no place was chosen/, "Aucun domaine n’a pu être choisi pour ce titre.", "No topic could be chosen for this title."]
    ];
    const published = publishedTitle(reason);
    if (published) return t(`La fiche « ${published} » existe et peut être complétée.`, `“${published}” is published and can be completed.`);
    const found = known.find(([pattern]) => pattern.test(reason));
    return found ? t(found[1], found[2]) : t("Raison technique : ", "Technical reason: ") + reason;
  }

  function completeButton(title, {at, done, waiting} = {}) {
    const label = waiting ? t("Demande en cours", "Request open") : completeLabel;
    return el("button", {type:"button", class:"secondary", disabled:waiting || completing.has(title),
      "aria-label":`${label} · ${title}`, onclick:async event => {
        const button = event.currentTarget;
        if (completing.has(title)) return;
        completing.add(title);
        button.disabled = true;
        try {
          await api("K02", {title, complete:true, at:at?.()});
          done?.();
          completing.delete(title);
          await refresh();
          notice(t("Demande de complément enregistrée.", "Completion request saved."));
        } catch (error) {
          if (error.status === 409) notice(why(error.message), true);
          else report(error);
        } finally {
          completing.delete(title);
          button.disabled = false;
        }
      }}, label);
  }

  /** The title is taken, and the reader wants a homonym. A few words tell OS which subject to write about. */
  function another(title, done, at) {
    const words = el("input", {name:"meaning", required:true, minlength:3, maxlength:240});
    return el("form", {onsubmit:async event => {
      event.preventDefault();
      const button = event.submitter;
      if (button) button.disabled = true;
      try {
        await api("K02", {title, meaning:words.value, at:at()});
        done();
        await refresh();
        notice(t("Demande enregistrée. La page peut être fermée.", "Request saved. You can close this page."));
      } catch (error) {
        if (button) button.disabled = false;
        if (error.status === 409) notice(why(error.message), true);
        else report(error);
      }
    }}, el("label", {}, t("Ou un autre sujet du même nom, en quelques mots", "Or another subject with this name, in a few words"), words),
    el("button", {type:"submit", class:"secondary"}, t("Demander cet autre sujet", "Ask for this other subject")));
  }

  function form() {
    const names = el("textarea", {name:"titles", required:true, rows:3, maxlength:4800});
    const when = el("input", {name:"at", type:"datetime-local"});
    const submit = el("button", {type:"submit"}, t("Lancer", "Launch"));
    const offer = el("div", {"aria-live":"polite"});
    const entered = () => names.value.split(/\r?\n/).map(line => line.trim()).filter(Boolean);
    const start = () => when.value ? Math.floor(new Date(when.value).getTime() / 1000) : undefined;
    const plain = title => title.normalize("NFKC").replaceAll("’", "'").toLowerCase().trim().replace(/\s+/g, " ");
    names.addEventListener("input", () => offer.replaceChildren());
    return [el("form", {onsubmit:async event => {
      event.preventDefault();
      submit.disabled = true;
      offer.replaceChildren();
      try {
        await api("K02", {titles:entered(), at:start()});
        names.value = when.value = "";
        await refresh();
        notice(t("Demande enregistrée. La page peut être fermée.", "Request saved. You can close this page."));
      } catch (error) {
        const title = error.status === 409 && publishedTitle(error.message);
        if (title) {
          notice();
          offer.append(el("p", {}, why(error.message)), completeButton(title, {at:start, done:() => {
            names.value = entered().filter(line => plain(line) !== plain(title)).join("\n");
            offer.replaceChildren();
          }}), another(title, () => {
            names.value = entered().filter(line => plain(line) !== plain(title)).join("\n");
            offer.replaceChildren();
          }, start));
        } else if (error.status === 409) notice(why(error.message), true);
        else report(error);
      } finally {
        submit.disabled = false;
      }
    }},
    el("h2", {}, t("Demander des connaissances", "Ask for knowledges")),
    el("label", {}, t("Titres, un par ligne", "Titles, one per line"), names),
    el("label", {}, t("Heure de départ, vide pour maintenant", "Start time, empty for now"), when), submit), offer];
  }

  /** The meanings that a title can have. One of them, or a few words, starts the writing. */
  function choices(item) {
    const send = async (event, answer) => {
      event.preventDefault();
      event.submitter && (event.submitter.disabled = true);
      event.currentTarget.disabled = true;
      try {
        await api("K04", {id:item.id, revision:item.revision, ...answer});
        document.activeElement?.blur();
        await refresh();
        notice(t("Choix enregistré.", "Choice saved."));
      } catch (error) {
        report(error);
        await refresh();
      }
    };
    const label = choice => choice.keep ? t("Garder la fiche telle quelle", "Keep the knowledge as it is")
      : item.about ? t(`Renommer en « ${choice.title} » et ranger dans ${choice.place}`, `Rename to “${choice.title}” and move to ${choice.place}`) : choice.meaning;
    const words = el("input", {name:"meaning", required:true, minlength:3, maxlength:240});
    return [el("p", {}, item.about ? t("Cette fiche semble traiter un autre sujet que celui de son titre. ", "This knowledge seems to treat another subject than its title. ") + item.choices[0].meaning
        : t("Plusieurs sujets portent ce titre. Lequel voulez-vous ?", "Several subjects bear this title. Which one do you want?")),
      el("ul", {class:"knowledge-choices"}, item.choices.map((choice, index) => el("li", {}, el("button", {type:"button", class:"secondary",
        onclick:event => send(event, {choice:index + 1})}, label(choice))))),
      item.about ? null : el("form", {onsubmit:event => send(event, {meaning:words.value})},
        el("label", {}, t("Un autre sujet, en quelques mots", "Another subject, in a few words"), words), el("button", {type:"submit"}, t("Choisir ce sujet", "Choose this subject")))];
  }

  function row(item, now) {
    const facts = [statuses[item.status] ?? item.status];
    if (item.complete) {
      if (item.status === "delivered") facts[0] = t("Complétée", "Completed");
      else if (item.status === "refused") facts[0] = t("Complément refusé", "Completion refused");
      else facts[0] = t("Complément", "Completion") + " · " + facts[0];
    }
    if (item.move && !item.about) facts[0] = t("Renommer en « ", "Rename to “") + item.move.title + t(" »", "”") + " · " + facts[0];
    if (item.settle) facts[0] = t("Conflit à régler", "Conflict to settle") + " · " + facts[0];
    if (item.contest) facts[0] = item.status === "delivered" ? t("Corrigée", "Corrected") : item.status === "refused" && item.answer ? t("Texte gardé", "Text kept")
      : t("Erreur signalée", "Reported error") + " · " + facts[0];
    if (item.status === "queued" && item.at > now) facts.push(t("départ ", "starts ") + time(item.at));
    if (item.seconds) facts.push(minutes(item.seconds));
    if (item.tokens) facts.push(new Intl.NumberFormat(lang).format(item.tokens) + " tokens");
    const open = ["queued", "running", "choice"].includes(item.status);
    const asking = item.status === "choice" && can("K04");
    const suggestion = item.reason && publishedTitle(item.reason);
    return el("li", {}, el("strong", {}, item.title), el("p", {}, facts.join(" · ")),
      item.meaning && item.status !== "choice" ? el("p", {}, item.meaning) : null,
      item.contest ? el("p", {}, item.contest.sentence) : null, item.answer ? el("p", {}, item.answer.reason) : null,
      item.reason ? el("p", {}, why(item.reason)) : null,
      can("K06") && /^article-[0-9a-f]{24}$/.test(item.article ?? item.target ?? "") ? el("p", {}, link(`/admin/knowledges/${item.article ?? item.target}`, t("Gérer la fiche", "Manage the knowledge"))) : null,
      asking ? choices(item) : null,
      suggestion && can("K02") ? completeButton(suggestion) : null,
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
  const marked = el("section", {class:"knowledge-completions", hidden:true});
  const list = el("div");
  const trade = el("section");
  const suggested = el("section", {class:"knowledge-completions", hidden:true});
  let markState, suggestedState;

  /** Subjects that the published texts name and that nobody wrote. A person chooses: nothing starts by itself. */
  function suggestions(rows, waiting) {
    const left = rows.filter(row => !waiting.has(row.title));
    const state = JSON.stringify(left);
    if (state === suggestedState) return;
    suggestedState = state;
    suggested.hidden = !left.length;
    const others = row => row.count > row.cited.length ? t(` et ${row.count - row.cited.length} autres`, ` and ${row.count - row.cited.length} others`) : "";
    const items = part => el("ul", {}, part.map(row => el("li", {}, el("span", {}, row.title,
      el("small", {}, t("Citée dans ", "Named in ") + row.cited.join(", ") + others(row))), can("K02") ? el("button", {type:"button", class:"secondary",
      "aria-label":`${t("Demander", "Ask for")} · ${row.title}`, onclick:async event => {
        const button = event.currentTarget;
        button.disabled = true;
        try {
          await api("K02", {title:row.title});
          await refresh();
          notice(t("Demande enregistrée. La page peut être fermée.", "Request saved. You can close this page."));
        } catch (error) {
          button.disabled = false;
          if (error.status === 409) notice(why(error.message), true);
          else report(error);
        }
      }}, t("Demander", "Ask for")) : null)));
    const expanded = suggested.querySelector("details")?.open;
    suggested.replaceChildren(...(left.length ? [el("h2", {}, t("Sujets proposés", "Suggested subjects")),
      el("p", {}, t("Des fiches publiées les citent et personne ne les a écrits.", "Published knowledges name them and nobody wrote them.")), items(left.slice(0, 6)),
      ...(left.length > 6 ? [el("details", {open:expanded}, el("summary", {}, t(`Voir les autres sujets (${left.length - 6})`, `Show more (${left.length - 6})`)), items(left.slice(6)))] : [])] : []));
  }
  async function refresh() {
    const data = await api("K01");
    const typing = list.querySelector("input:focus");
    if (typing?.value) return;  // Words being typed are never lost to a refresh.
    status.textContent = readiness(data.service);
    trade.replaceChildren(...exchanges(data.service.exchange ?? {}).flat(Infinity));
    list.replaceChildren(el("h2", {}, t("Suivi", "Progress")), data.items.length
      ? el("ul", {}, data.items.map(item => row(item, data.now))) : el("p", {}, t("Aucune demande pour l’instant.", "No request yet.")));
    const marks = data.toComplete ?? [];
    const open = new Set(data.items.filter(item => ["queued", "running"].includes(item.status)).map(item => item.title));
    suggestions(data.proposed ?? [], open);
    const state = JSON.stringify(marks.map(item => [item.title, open.has(item.title)]));
    if (state === markState) return;
    markState = state;
    marked.hidden = !marks.length;
    const markList = items => el("ul", {}, items.map(item => el("li", {}, el("span", {}, item.title),
      can("K02") ? completeButton(item.title, {waiting:open.has(item.title)}) : null)));
    const expanded = marked.querySelector("details")?.open;
    marked.replaceChildren(...(marks.length ? [el("h2", {}, t("Fiches à compléter", "Knowledges to complete")),
      markList(marks.slice(0, 6)), ...(marks.length > 6 ? [el("details", {open:expanded},
        el("summary", {}, t(`Voir les autres fiches (${marks.length - 6})`, `Show more (${marks.length - 6})`)), markList(marks.slice(6)))] : [])] : []));
  }
  root.append(status);
  if (can("K02")) root.append(...form());
  root.append(marked, list, suggested, trade);
  await refresh();
  setInterval(() => document.hidden || refresh().catch(() => {}), 15000);
}
