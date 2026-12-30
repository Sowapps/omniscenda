/** Exercise the real office screen with intercepted, synthetic responses. No HTTP server. */
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {createRequire} from "node:module";
import {join} from "node:path";

const {chromium} = createRequire(import.meta.url)("playwright");
const app = new URL("../", import.meta.url);
const origin = "https://os-complete.invalid";
const read = path => readFile(new URL(path, app), "utf8");
const views = JSON.parse(await read("config/views.json"));
const operations = {...JSON.parse(await read("config/operations.json")), ...JSON.parse(await read("config/extensions.json"))};
const html = await read("public/office/index.html");
const marks = ["XML", "Hydrologie", "Océanographie", "Histoire des sciences de l’information et de la communication",
  "Mécanique quantique", "Botanique", "Topographie"].map((title, i) => ({id:`fixture-${i}`, title, reason:"short"}));
const browser = await chromium.launch({args:["--disable-background-networking", "--host-resolver-rules=MAP * ~NOTFOUND"]});
try {
  for (const viewport of [{width:1280, height:900}, {width:390, height:844}]) {
    const mobile = viewport.width < 500;
    const page = await browser.newPage({viewport, isMobile:mobile, hasTouch:mobile, serviceWorkers:"block", locale:"fr-FR"});
    const posted = [];
    const requests = [{id:"refused", revision:2, status:"refused", title:"Réfraction", complete:true, reason:"a reader would lose something, figure 12"},
      {id:"pending", revision:2, status:"interrupted", title:"Mercure", reason:"homonym comparison interrupted: codex_timeout"},
      {id:"java", revision:3, status:"choice", title:"Java", at:10, choices:[{meaning:"Un langage de programmation."}, {meaning:"Une île d’Indonésie."}]},
      {id:"dom", revision:1, status:"choice", title:"DOM", at:10, about:"article-1", choices:[{title:"Département d’outre-mer", meaning:"Une collectivité française.", group:"lieux/regions",
        place:"Lieux / Régions"}, {keep:true}]}];
    const unexpected = [];
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    await page.route("**/*", async route => {
      const url = new URL(route.request().url());
      const path = url.pathname;
      if (url.origin === origin) {
        if (path === "/admin/knowledges") return route.fulfill({contentType:"text/html", body:html});
        if (path === "/office/views.json") return route.fulfill({json:{views, operations, public:false}});
        if (path === operations.O01.route.split(" ")[1]) return route.fulfill({json:{founder:true, actions:["K01", "K02", "K03", "K04"]}});
        if (path === "/v1/title-acquisitions") {
          if (route.request().method() === "GET") {
            return route.fulfill({json:{items:requests, toComplete:marks, now:10, service:{running:true, model:true}}});
          }
          const data = route.request().postDataJSON();
          posted.push(data);
          if (!data.complete) {
            return route.fulfill({status:409, json:{error:"This knowledge is already published as « DTD ». It can be completed."}});
          }
          const item = {id:`demand-${requests.length}`, title:data.title, revision:1, at:data.at ?? 10, complete:true, status:"queued"};
          requests.push(item);
          return route.fulfill({json:{items:[item]}});
        }
        const chosen = path.match(/^\/v1\/title-acquisitions\/(\w+)\/choices$/);
        if (chosen) {
          const item = requests.find(row => row.id === chosen[1]);
          posted.push(route.request().postDataJSON());
          Object.assign(item, {status:"queued", revision:item.revision + 1});
          return route.fulfill({json:item});
        }
        if (/^\/office\/(?:office|knowledges)\.(?:js|css)$/.test(path) || path === "/omniscenda.svg") {
          const contentType = path.endsWith(".js") ? "text/javascript" : path.endsWith(".css") ? "text/css" : "image/svg+xml";
          return route.fulfill({contentType, body:await read(`public${path}`)});
        }
      }
      unexpected.push(route.request().url());
      return route.abort();
    });
    await page.goto(`${origin}/admin/knowledges`);
    const marked = page.locator(".knowledge-completions");
    await marked.getByRole("heading", {name:"Fiches à compléter"}).waitFor();
    await page.getByText("La fiche reste publiée. Éléments qui seraient perdus : nombre 12", {exact:true}).waitFor();
    const interruption = page.getByText("La comparaison des homonymes a été interrompue.", {exact:true});
    await interruption.waitFor();
    assert.equal(await interruption.locator("..").getByText("Interrompue", {exact:true}).count(), 1);
    assert.equal(await page.getByText(/codex_timeout/).count(), 0);
    if (process.env.OS_CAPTURE_DIR) {
      await interruption.scrollIntoViewIfNeeded();
      await page.screenshot({path:join(process.env.OS_CAPTURE_DIR, "interrupted-" + viewport.width + ".png")});
    }
    assert.deepEqual(posted, []);
    assert.equal(await marked.getByRole("button").count(), 6);
    await marked.getByText("Voir les autres fiches (1)").click();
    assert.equal(await marked.getByRole("button").count(), 7);
    await marked.getByText("Voir les autres fiches (1)").click();
    const names = page.getByLabel("Titres, un par ligne");
    await names.fill("DTD\nNouveau sujet");
    await page.getByRole("button", {name:"Lancer", exact:true}).click();
    const offer = page.getByRole("button", {name:"Compléter · DTD"});
    await offer.waitFor();
    assert.deepEqual(posted, [{titles:["DTD", "Nouveau sujet"]}]);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), viewport.width);
    assert.ok((await offer.boundingBox()).height >= 44);
    if (process.env.OS_COMPLETION_CAPTURES) {
      await page.screenshot({path:join(process.env.OS_COMPLETION_CAPTURES, mobile ? "phone.png" : "desktop.png"), fullPage:true});
    }
    assert.equal(await page.getByLabel("Ou un autre sujet du même nom, en quelques mots").count(), 1);
    await offer.click();
    await page.getByRole("status").getByText("Demande de complément enregistrée.").waitFor();
    assert.deepEqual(posted[1], {title:"DTD", complete:true});
    assert.equal(await names.inputValue(), "Nouveau sujet");
    await marked.getByRole("button", {name:"Compléter · XML"}).click();
    await page.getByText("Complément · En attente", {exact:true}).nth(1).waitFor();
    assert.deepEqual(posted[2], {title:"XML", complete:true});
    assert.equal(await marked.getByRole("button", {name:"Demande en cours · XML"}).isDisabled(), true);
    await page.getByText("Plusieurs sujets portent ce titre. Lequel voulez-vous ?", {exact:true}).waitFor();
    const words = page.getByLabel("Un autre sujet, en quelques mots");
    await words.fill("la danse");
    await page.getByRole("button", {name:"Choisir ce sujet"}).click();
    await words.waitFor({state:"detached"});
    assert.deepEqual([posted[3].meaning, posted[3].choice], ["la danse", undefined]);
    await page.getByText("Cette fiche semble traiter un autre sujet que celui de son titre. Une collectivité française.", {exact:true}).waitFor();
    const rename = page.getByRole("button", {name:"Renommer en « Département d’outre-mer » et ranger dans Lieux / Régions"});
    assert.ok((await rename.boundingBox()).height >= 44);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), viewport.width);
    await rename.click();
    await rename.waitFor({state:"detached"});
    assert.equal(posted[4].choice, 1);
    assert.deepEqual(unexpected, []);
    assert.deepEqual(errors, []);
    await page.close();
    console.log(`Completion screen passed at ${viewport.width} × ${viewport.height}`);
  }
} finally {
  await browser.close();
}
