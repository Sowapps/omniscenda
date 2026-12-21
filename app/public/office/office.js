const $ = selector => document.querySelector(selector);
const params = new URLSearchParams(location.search);
const requested = (params.get("lang") || "fr").toLowerCase();
const locale = /^(?:fr|en)(?:-(?:[a-z]{2}|[0-9]{3}))?$/.test(requested) ? requested : "fr";
const lang = locale.slice(0, 2);
const t = (fr, en) => lang === "en" ? en : fr;
const root = $("#content");
const status = $("#status");
const domain = params.get("domain") || "general";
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
  if (error.status === 401) signIn();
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

function signIn() {
  retries.clear();
  root.replaceChildren();
  const key = el("input", {type:"password", required:true, maxlength:256, autocomplete:"off"});
  const form = el("form", {class:"panel sign-in"},
    el("h2", {}, t("Espace personnel", "Personal space")),
    el("label", {}, t("Clé personnelle", "Personal key"), key),
    el("button", {}, t("Ouvrir une session", "Sign in")),
    el("p", {class:"muted"}, t("Session d’une heure. La clé reste hors des URL.", "One hour session. Your key stays out of URLs.")));
  form.addEventListener("submit", async event => {
    event.preventDefault();
    const headers = {"Content-Type":"application/json", Authorization:"Bearer " + key.value.trim()};
    key.value = "";
    try {
      await send("/v1/session", {method:"POST", headers, body:"{}"});
      location.reload();
    } catch (e) { notice(t("Connexion refusée.", "Sign-in failed."), true); }
  });
  root.append(form);
}

function detail(value, label = t("Données techniques", "Technical data")) {
  return el("details", {}, el("summary", {}, label), el("pre", {}, JSON.stringify(value, null, 2)));
}

function settings() {
  const options = $("#options");
  const alternate = new URL(location.href);
  alternate.searchParams.set("lang", t("en", "fr"));
  const theme = button("", () => {
    document.documentElement.classList.toggle("light");
    const light = document.documentElement.classList.contains("light");
    try { localStorage.setItem("os-wiki-light", String(light)); } catch {}
    showTheme();
  }, true);
  function showTheme() {
    theme.textContent = document.documentElement.classList.contains("light") ?
      t("Mode sombre", "Dark mode") : t("Mode clair", "Light mode");
  }
  try { document.documentElement.classList.toggle("light", localStorage.getItem("os-wiki-light") === "true"); } catch {}
  showTheme();
  options.append(el("a", {href:alternate.href}, t("English","Français")), theme);
  if (actor) options.append(button(t("Déconnexion","Sign out"), async () => {
    await send("/v1/session/logout", {method:"POST", headers:{"Content-Type":"application/json"}, body:"{}"});
    location.reload();
  }, true));
}

async function main() {
  document.documentElement.lang = lang;
  $("#brand").href = "/" + lang + "/wiki/" + (locale === lang ? "" : "?lang=" + locale);
  setup = await send("/office/views.json");
  view = setup.views.find(row => {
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
  if (privateView) {
    try { actor = await api("O01"); } catch (error) { if (error.status !== 401) throw error; }
  }
  settings();
  const menu = el("select", {"aria-label":t("Navigation", "Navigation"),
    onchange:e=>location.assign(e.target.value)}, el("option", {value:location.href}, t("Naviguer vers…","Go to…")));
  $("nav").append(menu);
  const sections = new Map();
  const admin = view.path.startsWith("/admin/");
  const names = {personal:t("Mon espace","Personal space"), system:t("Administration","Administration"),
    decisions:t("Validation","Review"), programmes:t("Acquisition","Acquisition"),
    reading:t("Consultation","Reading"), docs:t("Ressources","Resources")};
  for (const row of setup.views) {
    if (row.path.includes("{")) continue;
    const managed = row.path.startsWith("/admin/");
    if (managed && !admin && row.path !== "/admin/") continue;
    if (managed && actor && !row.ops.some(id=>actor.actions.includes(id))) continue;
    const group = managed ? (row.group === "requests" ? "programmes" : names[row.group] ? row.group : "system") :
      row.session ? "personal" : row.group;
    if (!sections.has(group)) {
      const panel = el("details", {open:true}, el("summary", {}, names[group]));
      const choices = el("optgroup", {label:names[group]});
      sections.set(group,{panel,choices});
      $("nav").append(panel);
      menu.append(choices);
    }
    const {panel,choices} = sections.get(group);
    const a = link(row.path, row[lang]);
    choices.append(el("option", {value:a.href,selected:row === view},row[lang]));
    if (row === view) a.setAttribute("aria-current", "page");
    panel.append(a);
  }
  for (const [group,{panel}] of sections) {
    panel.open = !!panel.querySelector("[aria-current]") || (admin ? group === "system" :
      group === "personal" || group === "reading");
  }
  if (privateView && !actor) return signIn();
  const page = await import("./" + view.group + ".js");
  const ui = {root, path, view, actor, domain, lang, t, params, api, el, link, notice, button, detail, report,
              refresh: () => location.reload(), operations:setup.operations, public:setup.public};
  if (view.group === "reading") ui.lang = locale;
  await page.render(ui);
}
main().catch(report);
