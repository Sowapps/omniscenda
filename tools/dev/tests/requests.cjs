const assert = require("node:assert/strict");
const {readFileSync} = require("node:fs");
const {join} = require("node:path");
const {test} = require("node:test");

const source = readFileSync(join(__dirname, "../../../app/public/office/requests.js"));
const moduleReady = import("data:text/javascript;base64," + source.toString("base64"));
globalThis.location = new URL("https://example.invalid/requests/");

function el(tag, attrs = {}, ...items) {
  const children = [];
  const node = {
    tag, attrs, children,
    append(...nodes) {
      children.push(...nodes.flat(Infinity).filter(child => child != null && child !== false));
    }
  };
  node.append(...items);
  return node;
}

function content(node) {
  return node?.children ? node.children.map(content).join("") : String(node);
}

function descendants(node, tag) {
  return node?.children
    ? [...(node.tag === tag ? [node] : []), ...node.children.flatMap(child => descendants(child, tag))]
    : [];
}

function receipt(state, parts, earlierParts = []) {
  return {
    id:"need-1", revision:2, state, updatedAt:"2026-12-21", payload:{text:"Synthetic request"},
    history:[
      {revision:2, assessment:{id:"earlier", parts:earlierParts}},
      {revision:2, assessment:{id:"current", parts}},
      {revision:1, assessment:{id:"old-revision", parts:earlierParts}}
    ]
  };
}

function available(label, value, references = []) {
  return {disposition:"answered", answerStatus:"available", answer:{label, value, references}};
}

async function show(lang, mode, row) {
  const {render} = await moduleReady;
  const root = el("main");
  const calls = [];
  const history = [];
  await render({
    root, lang, el,
    path:mode === "detail" ? {id:row.id} : {},
    view:{path:mode === "review" ? "/admin/requests" : "/requests/"},
    t:(fr, en) => lang === "fr" ? fr : en,
    link:(href, text) => el("a", {href}, text),
    button:(label, run) => el("button", {run}, label),
    detail(value) {
      history.push(value);
      return el("details");
    },
    async api(operation, args) {
      calls.push([operation, args]);
      if (operation === "A21" && mode === "detail") return row;
      if (operation === "A20") return mode === "review" ? {items:[row]} : {requests:[row]};
      throw new Error("Unexpected operation " + operation);
    }
  });
  assert.equal(calls.length, 1);
  if (mode === "review") assert.equal(calls[0][1].scope, "review");
  if (mode !== "list") assert.strictEqual(history[0], row);
  return root;
}

for (const lang of ["fr", "en"]) {
  const french = lang === "fr";
  const partial = french ? "Réponse partielle" : "Partially answered";
  const recorded = french ? "État enregistré" : "Recorded state";
  const unverified = french ? "Disponibilité non vérifiée" : "Availability unverified";

  test(lang + " displays a localized gap, timestamp and separate subject choices", async () => {
    const row = receipt("needs-clarification", [
      {disposition:"clarification", reason:"subject_unresolved", query:"Nova"}
    ]);
    row.updatedAt = "2026-12-21T09:26:37.402508+00:00";
    row.choices = [1, 2].map(n => ({
      question:n, query:"Question " + n, title:"Nova", type:"Star", subjectId:"star" + n
    }));
    const root = await show(lang, "detail", row);
    assert.ok(content(root).includes(french ? "Sujet non identifié" : "Subject not identified"));
    assert.deepEqual(descendants(root, "legend").map(content), ["Question 1", "Question 2"]);
    const [stamp] = descendants(await show(lang, "list", row), "time");
    assert.equal(stamp.attrs.datetime, row.updatedAt);
    assert.doesNotMatch(content(stamp), /T09:26/);
  });

  test(lang + " structured answers, dates, scalars and citations", async () => {
    const lead = french ? "Un texte de définition." : "A definition in plain text.";
    const refs = [
      {title:"Wiki", locator:"Definition", revision:3, url:"/" + lang + "/wiki/example"},
      {title:"Printed source", locator:"p. 7", revision:3, url:"https://example.org/ref"},
      {title:"Hostile URL", locator:"p. 8", revision:3, url:"/\t/example.org/ref"}
    ];
    const row = receipt("satisfied", [
      available("Example", {title:"Example", lead, type:"concept", privateNotes:"DO NOT RENDER"}, refs),
      available("Related subject", {title:"Another example", type:"concept", subjectId:"internal-id"}),
      available("Date", "2024-02-29"),
      available("Invalid date", "2024-02-30"),
      available("Count", 0),
      available("Flag", false),
      available("Literal", "<img src=x>")
    ]);
    for (const mode of ["detail", "review"]) {
      const root = await show(lang, mode, row);
      const text = content(root);
      for (const expected of [lead, "Another example", "2024-02-30", "Count · 0", "Flag · false",
        "<img src=x>", "Wiki · Definition · v3", "Printed source · p. 7 · v3",
        french ? "29 février 2024" : "February 29, 2024"]) {
        assert.ok(text.includes(expected), expected);
      }
      assert.doesNotMatch(text, /\[object Object\]|DO NOT RENDER|internal-id/);
      assert.equal(descendants(root, "img").length, 0);
      const links = descendants(root, "a").map(node => node.attrs.href);
      assert.ok(links.includes(refs[0].url));
      assert.ok(!links.includes(refs[1].url) && !links.includes(refs[2].url));
    }
  });

  test(lang + " partial coverage, revoked references and recorded state", async () => {
    const lost = {disposition:"answered", answerStatus:"withdrawn", query:"Lost part"};
    const old = available("Old assessment", "old assessment text");
    const remaining = available("Remaining part", "still available");
    const gap = {disposition:"gap", query:"Open question", reason:"value_unavailable"};
    const partialRow = receipt("partially-satisfied", [remaining, lost, gap], [old]);

    for (const mode of ["detail", "review"]) {
      const text = content(await show(lang, mode, partialRow));
      for (const expected of [partial, "still available", "Open question", "Lost part",
        french ? "Référence désormais indisponible." : "Reference no longer available."]) {
        assert.ok(text.includes(expected), expected);
      }
      assert.ok(!text.includes("old assessment text"));
    }

    const completeRow = receipt("satisfied", [remaining, lost]);
    for (const mode of ["list", "detail", "review"]) {
      const root = await show(lang, mode, completeRow);
      assert.ok(content(root).includes(partial + " · " + recorded));
    }

    const superseded = {...available("Old version", "history only"), answerStatus:"superseded"};
    const restricted = {...lost, answerStatus:"restricted"};
    const noCurrent = french ? "Aucune réponse actuellement disponible" : "No answer currently available";
    for (const mode of ["detail", "review"]) {
      const text = content(await show(lang, mode, receipt("partially-satisfied", [superseded, restricted, gap])));
      assert.ok(text.includes(noCurrent + " · " + recorded + " — " + partial));
      assert.ok(text.includes(french ? "Référence remplacée." : "Reference superseded."));
      assert.ok(!text.includes("history only"));
    }

    const withdrawn = content(await show(lang, "detail", receipt("satisfied", [restricted])));
    assert.ok(withdrawn.includes(noCurrent));
    assert.ok(withdrawn.includes(french ? "Demande satisfaite lors de l’examen" : "Answered at review time"));
    assert.ok(!withdrawn.includes(french ? "Réponse disponible" : "Recorded state — Answered ·"));

    const {history, ...summary} = partialRow;
    const text = content(await show(lang, "list", summary));
    assert.ok(text.includes(unverified + " · " + recorded + " — " + partial));
    assert.ok(!text.includes("still available"));

    const unverifiedPart = {...remaining};
    delete unverifiedPart.answerStatus;
    const incomplete = content(await show(lang, "detail", receipt("satisfied", [lost, unverifiedPart])));
    assert.ok(incomplete.includes(unverified + " · " + recorded));
    assert.ok(!incomplete.includes("still available"));
  });
}
