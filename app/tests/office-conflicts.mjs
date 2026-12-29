/** Exercise the screens of the conflicts and of the sources that changed, with intercepted, synthetic responses. No HTTP server. */
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {createRequire} from "node:module";
import {join} from "node:path";

const {chromium} = createRequire(import.meta.url)("playwright");
const app = new URL("../", import.meta.url);
const origin = "https://os-conflicts.invalid";
const read = path => readFile(new URL(path, app), "utf8");
const views = JSON.parse(await read("config/views.json"));
const operations = {...JSON.parse(await read("config/operations.json")), ...JSON.parse(await read("config/extensions.json"))};
const html = await read("public/office/index.html");
const id = "article-" + "a".repeat(24);
const name = `${id}-r2-${"b".repeat(12)}`;
const same = [{number:1, text:"Le lac se trouve dans l’Hérault.", alone:false}, {number:3, heading:"Histoire", text:"Les travaux commencent en 1964.", alone:false}];
const line = text => ({number:2, text, alone:true});
const browser = await chromium.launch({args:["--disable-background-networking", "--host-resolver-rules=MAP * ~NOTFOUND"]});
try {
  for (const viewport of [{width:1280, height:900}, {width:390, height:844}]) {
    const mobile = viewport.width < 500;
    const page = await browser.newPage({viewport, isMobile:mobile, hasTouch:mobile, serviceWorkers:"block", locale:"fr-FR"});
    const posted = [], unexpected = [], errors = [];
    const conflict = {id:name, reason:"corrected on both sides", at:10, choices:["shown", "aside", "both"], waiting:null,
      shown:{id, title:"Lac d’essai", revision:2, origin:"production", withdrawn:false, sentences:[same[0], line("Il couvre 750 hectares."), same[1]]},
      aside:{id, title:"Lac d’essai", revision:2, origin:"forge", withdrawn:false, sentences:[same[0], line("Il couvre 1 250 hectares depuis 2024."), same[1]]}};
    const moved = {items:[{address:"https://www.un.example/lac", state:"changed", checked:1798400000, id, title:"Lac d’essai", revision:2, lang:"fr", sentences:[{number:2, text:"Il couvre 750 hectares.", missing:["750"]}], count:1},
      {address:"https://deux.example/perdue", state:"gone", checked:1798400000, id, title:"Barrage", revision:1, lang:"en", sentences:[{number:1, text:"Il est en terre.", missing:[]}], count:4}], total:2, visited:120, last:1798400000};
    page.on("pageerror", error => errors.push(error.message));
    await page.route("**/*", async route => {
      const url = new URL(route.request().url());
      const path = url.pathname;
      if (url.origin === origin) {
        if (["/admin/conflicts", "/admin/moved-sources"].includes(path)) return route.fulfill({contentType:"text/html", body:html});
        if (path === "/office/views.json") return route.fulfill({json:{views, operations, public:false}});
        if (path === operations.O01.route.split(" ")[1]) return route.fulfill({json:{founder:true, actions:["K07", "K10", "K11", "K12"]}});
        if (path === "/v1/knowledge-conflicts") return route.fulfill({json:{items:[conflict], total:1}});
        if (path === "/v1/moved-sources") return route.fulfill({json:moved});
        if (path === `/v1/knowledge-conflicts/${name}/decisions` || path === `/v1/published-knowledges/${id}/corrections`) {
          posted.push(route.request().postDataJSON());
          if (path.endsWith("corrections")) moved.items.shift();
          else conflict.waiting = {id:"title-1"};
          return route.fulfill({json:{id:"title-1", revision:1, status:"queued"}});
        }
        if (/^\/office\/(?:office|conflicts|moved)\.(?:js|css)$/.test(path) || path === "/omniscenda.svg") {
          const contentType = path.endsWith(".js") ? "text/javascript" : path.endsWith(".css") ? "text/css" : "image/svg+xml";
          return route.fulfill({contentType, body:await read(`public${path}`)});
        }
      }
      unexpected.push(route.request().url());
      return route.abort();
    });
    const capture = async label => process.env.OS_KNOWLEDGE_CAPTURES
      && page.screenshot({path:join(process.env.OS_KNOWLEDGE_CAPTURES, `${mobile ? "phone" : "desktop"}-${label}.png`), fullPage:true});
    await page.goto(`${origin}/admin/conflicts`);
    await page.getByText("Les deux instances ont corrigé la même fiche.").waitFor();
    assert.deepEqual(await page.locator(".alone").allInnerTexts(), ["Il couvre 750 hectares.", "Il couvre 1 250 hectares depuis 2024."]);
    await capture("conflicts");
    await page.getByLabel(/Garder les deux/).fill("Lac d’essai en 2024");
    await page.getByRole("button", {name:"Garder les deux"}).click();
    await page.getByText("Choix enregistré, en cours d’application.").waitFor();
    assert.deepEqual(posted, [{keep:"both", title:"Lac d’essai en 2024"}]);
    assert.equal(await page.getByRole("button", {name:"Garder le texte lu aujourd’hui"}).count(), 0);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), viewport.width);
    await page.goto(`${origin}/admin/moved-sources`);
    await page.getByText("La page a changé pour : 750").waitFor();
    await page.getByText("Et 3 autres phrases du même passage.").waitFor();
    await capture("moved");
    await page.getByRole("button", {name:"Faire vérifier"}).click();
    await page.getByRole("status").getByText(/Vérification demandée/).waitFor();
    assert.equal(posted[1].number, 2);
    assert.match(posted[1].why, /^La page citée https:\/\/www\.un\.example\/lac a changé pour 750/);
    assert.equal(await page.getByRole("button", {name:"Faire vérifier"}).count(), 0);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), viewport.width);
    assert.deepEqual(unexpected, []);
    assert.deepEqual(errors, []);
    await page.close();
    console.log(`Conflicts and sources passed at ${viewport.width} × ${viewport.height}`);
  }
} finally {
  await browser.close();
}
