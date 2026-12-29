const $ = selector => document.querySelector(selector);
const params = new URLSearchParams(location.search);
const requested = (params.get("lang") || "fr").toLowerCase();
const locale = /^(?:fr|en)(?:-(?:[a-z]{2}|[0-9]{3}))?$/.test(requested) ? requested : "fr";
const lang = locale.slice(0, 2);
const t = (fr, en) => lang === "en" ? en : fr;
const root = $("#content");
const status = $("#status");
const domain = params.get("domain") || "general";
const inspectionPath = "/office/inspection";
const inspectionLabel = t("Supervision en lecture seule", "Read-only supervision");
const inspectionView = {path:inspectionPath, session:true, group:"inspection", ops:["O01", "W11"],
  fr:"Supervision", en:"Supervision"};
const inspectionScreens = new Set([inspectionPath, "/admin/acquisitions", "/admin/acquisitions/{id}",
  "/admin/capacity", "/admin/grants"]);
let actor = null;
let setup;
let view;
let path = {};
let retries = new Map();

function el(tag, attrs = {}, ...items) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (value !== false && value != null) node.setAttribute(key, value === true ? "" : value);
  }
  node.append(...items.flat(Infinity).filter(x => x != null && x !== false));
  return node;
}

function link(url, label) {
  const target = new URL(url, location.origin);
  if (target.origin !== location.origin) throw Error(t("Adresse externe refusée.", "External address denied."));
  target.searchParams.set("lang", locale);
  if (domain !== "general") target.searchParams.set("domain", domain);
  return el("a", {href: target.href}, label);
}

function notice(message = "", error = false) {
  status.textContent = message;
  status.classList.toggle("error", error);
}

function report(error) {
  notice(error.message || String(error), true);
  if (error.status === 401) {
    const inspection = actor?.sessionMode === "inspection" || view?.path === inspectionPath;
    actor = null;
    $("#inspection-indicator").hidden = true;
    $("#sign-out")?.remove();
    signIn(inspection);
  }
}

function button(label, work, secondary = false) {
  return el("button", {type:"button", class:secondary ? "secondary" : "", onclick: async event => {
    const target = event.currentTarget;
    target.disabled = true;
    notice();
    try { await work(event); } catch (error) { report(error); }
    finally { target.disabled = false; }
  }}, label);
}

async function send(url, options) {
  const response = await fetch(url, {cache:"no-store", credentials:"same-origin", ...options});
  const data = await response.json();
  if (!response.ok) {
    const error = Error(data.error || response.statusText);
    error.status = response.status;
    throw error;
  }
  return data;
}

async function api(id, input = {}) {
  const op = setup.operations[id];
  if (actor?.sessionMode === "inspection" && !actor.actions.includes(id)) {
    throw Error(t("Opération indisponible en supervision.", "Operation unavailable in inspection mode."));
  }
  const data = {...input};
  if (domain !== "general" && op.access === "actor") data.domain ??= domain;
  const [method, pattern] = op.route.split(" ");
  const url = pattern.replace(/\{(\w+)\}/g, (_, key) => {
    if (data[key] == null) throw Error(t("Référence manquante", "Missing reference"));
    const value = encodeURIComponent(data[key]);
    delete data[key];
    return value;
  });
  const clean = Object.entries(data).filter(([,v]) => v !== undefined);
  if (method === "GET") return send(url + (clean.length ? "?" + new URLSearchParams(clean) : ""));
  const body = JSON.stringify(data);
  const headers = {"Content-Type":"application/json"};
  const binding = id + url + body;
  if (op.access === "actor") {
    if (!retries.has(binding)) retries.set(binding, crypto.randomUUID());
    headers["Idempotency-Key"] = retries.get(binding);
  }
  const result = await send(url, {method, headers, body});
  retries.delete(binding);
  return result;
}

function signIn(inspection = false) {
  retries.clear();
  root.replaceChildren();
  const key = el("input", {type:"password", required:true, maxlength:256, autocomplete:inspection ? "off" : "current-password"});
  const form = el("form", {class:"panel sign-in"},
    el("h2", {}, inspection ? inspectionLabel : t("Espace personnel", "Personal space")),
    el("label", {}, inspection ? t("Clé de supervision", "Supervisor key") : t("Clé personnelle", "Personal key"), key),
    el("button", {}, t("Ouvrir une session", "Sign in")),
    el("p", {class:"muted"}, inspection ? t("Session de quinze minutes maximum.", "Session lasts up to fifteen minutes.") :
      t("Session d’une heure. La clé reste hors des URL.", "One hour session. Your key stays out of URLs.")),
    inspection ? link("/admin/", t("Espace personnel", "Personal space")) : link(inspectionPath, inspectionLabel));
  form.addEventListener("submit", async event => {
    event.preventDefault();
    const headers = {"Content-Type":"application/json", Authorization:"Bearer " + key.value.trim()};
    key.value = "";
    try {
      await send(inspection ? "/v1/session/inspection" : "/v1/session", {
        method:"POST", headers, body:inspection ? JSON.stringify({domain}) : "{}"
      });
      location.reload();
    } catch (e) { notice(t("Connexion refusée.", "Sign-in failed."), true); }
  });
  root.append(form);
}

function detail(value, label = t("Données techniques", "Technical data")) {
  return el("details", {}, el("summary", {}, label), el("pre", {}, JSON.stringify(value, null, 2)));
}

function settings(canSignOut = !!actor) {
  const options = $("#options");
  const alternate = new URL(location.href);
  alternate.searchParams.set("lang", t("en", "fr"));
  const theme = el("button", {type:"button", class:"secondary", onclick: () => {
    document.documentElement.classList.toggle("light");
    const light = document.documentElement.classList.contains("light");
    try { localStorage.setItem("os-wiki-light", String(light)); } catch {}
    showTheme();
  }});
  function showTheme() {
    theme.textContent = document.documentElement.classList.contains("light") ?
      t("Mode sombre", "Dark mode") : t("Mode clair", "Light mode");
  }
  try { document.documentElement.classList.toggle("light", localStorage.getItem("os-wiki-light") === "true"); } catch {}
  showTheme();
  options.append(el("a", {href:alternate.href}, t("English","Français")), theme);
  if (canSignOut) {
    const signOut = button(t("Déconnexion","Sign out"), async () => {
      await send("/v1/session/logout", {method:"POST", headers:{"Content-Type":"application/json"}, body:"{}"});
      location.reload();
    }, true);
    signOut.id = "sign-out";
    options.append(signOut);
  }
}

function inspectionHome(inspection) {
  if (!inspection) {
    root.append(el("p", {}, t("Fermez la session personnelle pour ouvrir une session de supervision.",
      "Sign out of the personal session to start an inspection session.")));
    return;
  }
  const scope = el("input", {required:true, maxlength:128, value:domain});
  root.append(el("form", {class:"panel", onsubmit:event => {
    event.preventDefault();
    const url = new URL(location.href);
    url.searchParams.set("domain", scope.value.trim());
    location.assign(url.href);
  }}, el("label", {}, t("Domaine", "Domain"), scope), el("button", {}, t("Ouvrir", "Open"))));
  if (!actor.actions.includes("W11")) return;
  const ids = el("input", {required:true, maxlength:3869});
  const results = el("div", {"aria-live":"polite"});
  const lookup = el("form", {onsubmit:async event => {
    event.preventDefault();
    results.replaceChildren();
    notice();
    try {
      const {items} = await api("W11", {planIds:ids.value.split(",").map(id => id.trim()).join(",")});
      const windows = detail(items, t("Fenêtres calculées", "Calculated windows"));
      windows.open = true;
      results.append(windows);
    } catch (error) { report(error); }
  }}, el("label", {}, t("Identifiants des programmes, séparés par des virgules", "Comma-separated plan IDs"), ids),
    el("button", {}, t("Afficher les créneaux", "Show windows")));
  root.append(el("section", {}, el("h2", {}, t("Échéances des programmes", "Scheduled occurrences")), lookup, results));
}

async function main() {
  document.documentElement.lang = lang;
  $("#brand").href = "/" + lang + "/wiki/" + (locale === lang ? "" : "?lang=" + locale);
  setup = await send("/office/views.json");
  view = [inspectionView, ...setup.views].find(row => {
    const keys = [];
    const pattern = row.path.replace(/\{(\w+)\}/g, (_, key) => { keys.push(key); return "([^/]+)"; });
    const match = location.pathname.match(new RegExp("^" + pattern + "$"));
    if (!match) return false;
    path = Object.fromEntries(keys.map((key,i) => [key, decodeURIComponent(match[i+1])]));
    return true;
  });
  document.title = view[lang] + " · Omniscenda";
  $("h1").textContent = view[lang];
  const privateView = view.session || (!setup.public && view.group === "reading");
  try {
    const profile = await api("O01");
    if (privateView || profile.sessionMode === "inspection") actor = profile;
  } catch (error) {
    if (error.status !== 401 && privateView) {
      settings(error.status === 403);
      throw error;
    }
  }
  const inspection = actor?.sessionMode === "inspection";
  if (inspection) {
    const indicator = $("#inspection-indicator");
    indicator.textContent = inspectionLabel;
    indicator.hidden = false;
  }
  const closed = new Set(actor?.closedSubmissionActions ?? []);
  if (closed.size) actor.actions = actor.actions.filter(id => !closed.has(id));
  if (closed.has("P01") && view.path === "/proposals/") {
    $("h1").textContent = t("Reçus de mesure", "Measurement receipts");
    document.title = $("h1").textContent + " · Omniscenda";
  }
  settings();
  const menu = el("select", {"aria-label":t("Navigation", "Navigation"),
    onchange:e=>location.assign(e.target.value)}, el("option", {value:location.href}, t("Naviguer vers…","Go to…")));
  $("nav").append(menu);
  const sections = new Map();
  const admin = inspection || view.path.startsWith("/admin/");
  const names = {personal:t("Mon espace","Personal space"), system:t("Administration","Administration"),
    decisions:t("Validation","Review"), programmes:t("Acquisition","Acquisition"),
    reading:t("Consultation","Reading"), docs:t("Ressources","Resources")};
  for (const row of [inspectionView, ...setup.views]) {
    if (row === inspectionView && !inspection) continue;
    if (row.path.includes("{") || row.path === "/welcome/") continue;  // Only its link leads there.
    if (row.path === "/contribute/new" && closed.has("P03")) continue;
    if (row.path === "/proposals/" && closed.has("P01") && !actor.actions.includes("P02")) continue;
    if (inspection && (!inspectionScreens.has(row.path) || !row.ops.some(id=>actor.actions.includes(id)))) continue;
    const managed = row.path.startsWith("/admin/");
    if (managed && !admin && row.path !== "/admin/") continue;
    if (managed && actor && !row.ops.some(id=>actor.actions.includes(id))) continue;
    const group = managed ? (["requests", "knowledges", "moved", "conflicts"].includes(row.group) ? "programmes" : names[row.group] ? row.group : "system") :
      row.session ? "personal" : row.group;
    if (!sections.has(group)) {
      const panel = el("details", {open:true}, el("summary", {}, names[group]));
      const choices = el("optgroup", {label:names[group]});
      sections.set(group,{panel,choices});
      $("nav").append(panel);
      menu.append(choices);
    }
    const {panel,choices} = sections.get(group);
    const a = link(row.path, row.path === "/proposals/" && closed.has("P01")
      ? t("Reçus de mesure", "Measurement receipts") : row[lang]);
    choices.append(el("option", {value:a.href,selected:row === view},row[lang]));
    if (row === view) a.setAttribute("aria-current", "page");
    panel.append(a);
  }
  for (const [group,{panel}] of sections) {
    panel.open = !!panel.querySelector("[aria-current]") || (admin ? group === "system" :
      group === "personal" || group === "reading");
  }
  if (privateView && !actor) return signIn(view.path === inspectionPath);
  if (view.path === inspectionPath) return inspectionHome(inspection);
  if (inspection && (!inspectionScreens.has(view.path) || !view.ops.some(id=>actor.actions.includes(id)))) {
    root.append(el("p", {}, t("Écran indisponible en supervision.", "Screen unavailable in inspection mode.")),
      link(inspectionPath, inspectionLabel));
    return;
  }
  const page = await import("./" + view.group + ".js");
  const ui = {root, path, view, actor, domain, lang, t, params, api, send, el, link, notice, button, detail, report,
              refresh: () => location.reload(), operations:setup.operations, public:setup.public,
              submissionClosed: id => closed.has(id),
              submissionNotice: () => el("p", {role:"status"}, t("Les dépôts sont fermés.", "Submissions are closed."))};
  if (view.group === "reading") ui.lang = locale;
  await page.render(ui);
}
main().catch(report);
