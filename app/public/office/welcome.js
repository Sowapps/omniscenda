/** The first sign-in. The link holds a key of ten minutes, whose only use is to register the one that this browser makes. */
export async function render(ui) {
  const {root, t, el, send, link, notice} = ui;
  const temporary = location.hash.slice(1);
  // The key leaves the address and the history before anything else.
  history.replaceState(null, "", location.pathname + location.search);
  const hex = bytes => [...bytes].map(byte => byte.toString(16).padStart(2, "0")).join("");
  const headers = {"Content-Type":"application/json"};
  const signIn = key => send("/v1/session", {method:"POST", headers:{...headers, Authorization:"Bearer " + key}, body:"{}"});
  const spent = () => root.replaceChildren(el("p", {}, t("Ce lien a déjà servi ou a dépassé dix minutes. Demandez-en un nouveau.",
    "This link was already used or is older than ten minutes. Ask for a new one.")), link("/requests/", t("J’ai déjà ma clé", "I already have my key")));
  if (!/^[0-9a-f]{64}$/.test(temporary)) return spent();

  const start = el("button", {type:"button", onclick:async () => {
    start.disabled = true;
    notice();
    try {
      const key = hex(crypto.getRandomValues(new Uint8Array(32)));
      const fingerprint = hex(new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(key))));
      await signIn(temporary);
      await send("/v1/me/keys", {method:"POST", headers:{...headers, "Idempotency-Key":crypto.randomUUID()}, body:JSON.stringify({fingerprint})});
      keep(key);
      await signIn(key);
    } catch (error) {
      if ([401, 403].includes(error.status)) return spent();
      start.disabled = false;
      notice(t("La clé n’a pas pu être créée. Réessayez.", "The key could not be made. Try again."), true);
    }
  }}, t("Créer ma clé", "Make my key"));

  /** A form that password managers recognize. The key is shown before the session opens, so that a cut never loses it. */
  function keep(key) {
    const field = el("input", {type:"password", name:"password", autocomplete:"new-password", readonly:true, value:key});
    const name = el("input", {type:"text", name:"username", autocomplete:"username", readonly:true, value:"omniscenda"});
    root.replaceChildren(el("form", {class:"panel sign-in", onsubmit:event => {
      event.preventDefault();
      location.assign(link("/requests/", "").href);
    }}, el("h2", {}, t("Votre clé est prête", "Your key is ready")),
    el("p", {}, t("Acceptez que votre navigateur l’enregistre, ou copiez-la dans un coffre. Elle ne sera plus affichée.",
      "Let your browser save it, or copy it to a vault. It will not be shown again.")),
    el("label", {}, t("Nom", "Name"), name), el("label", {}, t("Clé personnelle", "Personal key"), field),
    el("div", {class:"actions"}, el("button", {type:"submit"}, t("Enregistrer et poser une question", "Save and ask a question")),
      el("button", {type:"button", class:"secondary", onclick:async () => {
        try {
          await navigator.clipboard.writeText(key);
          notice(t("Clé copiée.", "Key copied."));
        } catch {
          field.type = "text";
          field.select();
          notice(t("Copiez le texte sélectionné.", "Copy the selected text."));
        }
      }}, t("Copier la clé", "Copy key")))));
  }
  root.append(el("p", {}, t("Ce lien ouvre votre accès une seule fois. Votre navigateur crée une clé, qui vous servira ensuite à vous connecter.",
    "This link opens your access once. Your browser makes a key, which you then use to sign in.")), start);
}
