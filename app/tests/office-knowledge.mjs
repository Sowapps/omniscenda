/** Exercise the screen of one published knowledge with intercepted, synthetic responses. No HTTP server. */
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {createRequire} from "node:module";
import {join} from "node:path";

const {chromium} = createRequire(import.meta.url)("playwright");
const app = new URL("../", import.meta.url);
const origin = "https://os-knowledge.invalid";
const read = path => readFile(new URL(path, app), "utf8");
const views = JSON.parse(await read("config/views.json"));
const operations = {...JSON.parse(await read("config/operations.json")), ...JSON.parse(await read("config/extensions.json"))};
const html = await read("public/office/index.html");
const id = "article-" + "a".repeat(24);
const sentences = [{text:"Le lac couvre 750 hectares."}, {text:"Il se trouve dans l’Hérault."}, {heading:"Histoire", text:"Les travaux commencent en 1964."},
  {heading:"Histoire", text:"La ruffe, une roche rouge très ancienne, colore l’eau et les berges de toute la vallée jusqu’au village abandonné."}, {fact:"Surface", text:"750 hectares"}].map((row, i) => ({number:i + 1, ...row}));
const browser = await chromium.launch({args:["--disable-background-networking", "--host-resolver-rules=MAP * ~NOTFOUND"]});
try {
  for (const viewport of [{width:1280, height:900}, {width:390, height:844}]) {
    const mobile = viewport.width < 500;
    const page = await browser.newPage({viewport, isMobile:mobile, hasTouch:mobile, serviceWorkers:"block", locale:"fr-FR"});
    const posted = [], unexpected = [], errors = [];
    const requests = [
      {id:"kept", revision:3, status:"refused", title:"Lac d’essai", target:id, contest:{number:2, sentence:"Il se trouve dans l’Hérault.", why:"Je crois qu’il est dans le Gard."},
        answer:{verdict:"right", reason:"La notice du département le place dans l’Hérault.", addresses:["https://www.un.example/lac"]}},
      {id:"done", revision:3, status:"delivered", title:"Lac d’essai", target:id, article:id, contest:{number:1, sentence:"Le lac couvre 700 hectares.", why:"Il couvre 750 hectares."},
        answer:{verdict:"wrong", reason:"L’étude de 2024 donne 750 hectares.", addresses:["https://deux.example/etude"], changes:[{before:"Le lac couvre 700 hectares.", after:"Le lac couvre 750 hectares."}]}}];
    page.on("pageerror", error => errors.push(error.message));
    await page.route("**/*", async route => {
      const url = new URL(route.request().url());
      const path = url.pathname;
      if (url.origin === origin) {
        if (path === `/admin/knowledges/${id}`) return route.fulfill({contentType:"text/html", body:html});
        if (path === "/office/views.json") return route.fulfill({json:{views, operations, public:false}});
        if (path === operations.O01.route.split(" ")[1]) return route.fulfill({json:{founder:true, actions:["K03", "K06", "K07"]}});
        if (path === `/v1/published-knowledges/${id}`) return route.fulfill({json:{id, title:"Lac d’essai", revision:posted.length ? 3 : 2, lang:"fr", group:"geographie/lacs", sentences, sources:[], requests, now:10, service:{running:true, model:true}}});
        if (path === `/v1/published-knowledges/${id}/corrections`) {
          const data = route.request().postDataJSON();
          posted.push(data);
          if (posted.length === 1) return route.fulfill({status:409, json:{error:"The text has changed. Choose the sentence again."}});
          const item = {id:"new", revision:1, status:"queued", title:"Lac d’essai", target:id, contest:{number:data.number, sentence:data.sentence, why:data.why}};
          requests.unshift(item);
          return route.fulfill({json:item});
        }
        if (path === `/v1/published-knowledges/${id}/titles`) {
          if (route.request().method() === "GET") return route.fulfill({json:{id, revision:3, address:"/fr/wiki/lac-de-l-essai", formerAddress:"/fr/wiki/lac-d-essai", former:"Lac d’essai", title:url.searchParams.get("title"), taken:null, waiting:false, bears:[{id:"x", title:"Étang"}], names:["Lac d’essai"], opens:[{id:"y", title:"Hérault"}], count:1}});
          const data = route.request().postDataJSON();
          posted.push(data);
          if (!data.apart) return route.fulfill({status:409, json:{error:"This is another name of « Étang ». Confirm that both subjects differ."}});
          const item = {id:"renamed", revision:1, status:"queued", title:"Lac d’essai", target:id, move:{title:data.title}};
          requests.unshift(item);
          return route.fulfill({json:item});
        }
        if (/^\/office\/(?:office|knowledge)\.(?:js|css)$/.test(path) || path === "/omniscenda.svg") {
          const contentType = path.endsWith(".js") ? "text/javascript" : path.endsWith(".css") ? "text/css" : "image/svg+xml";
          return route.fulfill({contentType, body:await read(`public${path}`)});
        }
      }
      unexpected.push(route.request().url());
      return route.abort();
    });
    await page.goto(`${origin}/admin/knowledges/${id}`);
    await page.getByRole("heading", {name:"Signaler une erreur"}).waitFor();
    await page.getByText("Les sources confirment la phrase.").waitFor();
    assert.equal(await page.locator(".knowledge-followed ins").innerText(), "Le lac couvre 750 hectares.");
    assert.equal(await page.locator(".knowledge-proofs a").first().getAttribute("href"), "https://www.un.example/lac");
    await page.getByLabel("Quelques mots de la phrase").fill("herault");
    assert.equal(await page.locator(".sentence").count(), 1);
    await page.getByLabel("Quelques mots de la phrase").fill("roche");
    await page.getByRole("button", {name:/La ruffe/}).click();
    await page.getByLabel(/Expliquez l’erreur/).fill("La ruffe est du Permien, donc récente.");
    if (process.env.OS_KNOWLEDGE_CAPTURES) {
      await page.screenshot({path:join(process.env.OS_KNOWLEDGE_CAPTURES, mobile ? "phone.png" : "desktop.png"), fullPage:true});
    }
    await page.getByRole("button", {name:"Faire vérifier"}).click();
    await page.getByRole("status").getByText("La fiche a changé depuis son ouverture. Relisez la phrase, puis envoyez à nouveau.").waitFor();
    assert.equal(await page.getByLabel(/Expliquez l’erreur/).inputValue(), "La ruffe est du Permien, donc récente.");  // What was typed stays.
    await page.getByRole("button", {name:"Faire vérifier"}).click();
    await page.getByText("En attente", {exact:true}).waitFor();
    assert.deepEqual([posted[1].number, posted[1].revision, posted[1].sentence], [4, 3, sentences[3].text]);
    await page.getByLabel("Nouveau titre").fill("Lac de l’essai");
    await page.getByRole("button", {name:"Voir les effets"}).click();
    await page.getByText("Une fiche l’ouvre et garde son lien : Hérault").waitFor();
    await page.getByText("Adresse : lac-d-essai → lac-de-l-essai").waitFor();
    await page.getByRole("button", {name:"Renommer en « Lac de l’essai »"}).click();
    await page.getByRole("status").getByText("C’est aussi un autre nom de « Étang ». Confirmez que les deux sujets diffèrent.").waitFor();
    await page.getByLabel(/Les deux sujets sont différents/).check();
    if (process.env.OS_KNOWLEDGE_CAPTURES) {
      await page.locator(".knowledge-title-change").screenshot({path:join(process.env.OS_KNOWLEDGE_CAPTURES, mobile ? "phone-title.png" : "desktop-title.png")});
    }
    await page.getByRole("button", {name:"Renommer en « Lac de l’essai »"}).click();
    await page.getByText("« Lac d’essai » → « Lac de l’essai »").waitFor();
    assert.deepEqual([posted[3].title, posted[3].apart, posted[3].revision], ["Lac de l’essai", true, 3]);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), viewport.width);
    assert.ok((await page.locator(".sentence").first().boundingBox()).height >= 40);
    assert.deepEqual(unexpected, []);
    assert.deepEqual(errors, []);
    await page.close();
    console.log(`Knowledge screen passed at ${viewport.width} × ${viewport.height}`);
  }
} finally {
  await browser.close();
}
