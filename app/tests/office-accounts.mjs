import assert from "node:assert/strict";
import {mock, test} from "node:test";
import {render} from "../public/office/system.js";

class Element {
  constructor(tag, attrs, items) {
    this.tag = tag;
    this.attrs = attrs;
    this.id = attrs.id;
    this.required = !!attrs.required;
    this.hidden = !!attrs.hidden;
    this.listeners = {};
    this.replaceChildren(...items);
    this.value = attrs.value ?? (tag === "select"
      ? (this.children.find(option => option.attrs.selected) ?? this.children[0]).value : "");
  }

  append(...items) {
    for (const item of items.flat(Infinity)) {
      if (item == null || item === false) continue;
      if (item instanceof Element) item.parent = this;
      this.children.push(item);
    }
  }

  replaceChildren(...items) {
    this.children = [];
    this.append(...items);
  }

  setAttribute(name, value) { this.attrs[name] = value; }
  removeAttribute(name) { delete this.attrs[name]; }
  addEventListener(event, listener) { this.listeners[event] = listener; }
  focus() {}
  remove() { this.parent.children = this.parent.children.filter(item => item !== this); }

  get text() {
    return this.children.map(item => item instanceof Element ? item.text : String(item)).join("");
  }

  *elements(tag) {
    if (this.tag === tag) yield this;
    for (const item of this.children) {
      if (item instanceof Element) yield* item.elements(tag);
    }
  }

  emit(event) { return this.listeners[event]({preventDefault() {}}); }
}

const el = (tag, attrs, ...items) => new Element(tag, attrs, items);
const find = (root, tag, predicate) => [...root.elements(tag)].find(predicate);
const label = (root, title) => find(root, "label", node => node.children[0] === title);
const field = (root, title) => label(root, title).children[1];
const choose = (node, value) => {
  node.value = value;
  node.emit("change");
};

const existing = {
  id:"demo-author", identityRef:"demo:author", kind:"agent", editorialRole:"author",
  controller:"demo-author", revision:7, status:"active", keyRequired:true
};

async function office({lang = "en", page = "actors", founder = true} = {}) {
  const root = el("main", {});
  const calls = [];
  const errors = [];
  await render({
    root, lang, domain:"demo", view:{path:"/admin/" + page},
    actor:{founder, ceiling:10, actions:["O03"]},
    operations:Object.fromEntries(["O02", "O03", "O06", "O07", "A26", "A29", "P03"]
      .map(id => [id, {access:"actor"}])),
    t:(fr, en) => lang === "fr" ? fr : en,
    el, button:(title, work) => Object.assign(el("button", {}, title), {press:work}),
    notice() {},
    report:error => errors.push(error.message),
    api:async (id, body) => {
      if (id === "O02") return {items:[existing]};
      if (id === "O06") return {items:[]};
      assert.equal(id, "O03");
      calls.push(body);
      return {...body, id:"demo-new", controller:body.controller ?? "demo-new"};
    }
  });
  return {root, calls, errors};
}

test("editorial roles are localized, agent-only and absent from recovery", async () => {
  for (const [lang, heading, kindName, roleName, controllerName, roles] of [
    ["en", "New account", "Type", "Editorial role", "Controller", ["Author", "Verifier", "Reviewer", "Validator"]],
    ["fr", "Nouveau compte", "Type", "Rôle éditorial", "Responsable", ["Auteur", "Vérificateur", "Relecteur", "Validateur"]]
  ]) {
    const {root} = await office({lang});
    const editor = find(root, "section", node => node.children[0]?.text === heading);
    const kind = field(editor, kindName);
    const role = field(editor, roleName);
    const controller = field(editor, controllerName);
    assert.equal(role.attrs.multiple, undefined);
    assert.deepEqual([...role.elements("option")].slice(1).map(node => [node.value, node.text]),
      ["author", "verifier", "reviewer", "validator"].map((id, index) => [id, roles[index]]));
    assert.ok(role.disabled && role.parent.parent.hidden);
    assert.equal(controller.required, false);

    choose(kind, "agent");
    assert.ok(!role.disabled && !role.parent.parent.hidden && controller.required);
    choose(role, "reviewer");
    assert.ok(controller.disabled && controller.parent.parent.hidden && !controller.required);
    choose(role, "");
    assert.ok(!controller.disabled && !controller.parent.parent.hidden && controller.required);
    choose(role, "validator");
    choose(kind, "service");
    assert.ok(role.disabled && role.parent.parent.hidden && controller.required);
    assert.equal(controller.attrs["aria-describedby"], "service-controller-hint");
    choose(kind, "agent");
    assert.equal(role.value, "");
    assert.equal(controller.attrs["aria-describedby"], undefined);
    assert.ok(controller.required);

    const recovery = find(root, "article", node => node.children[0]?.text === existing.identityRef);
    assert.equal([...recovery.elements("select")].length, 0);
    const summary = find(recovery, "dl", () => true);
    assert.ok([...summary.elements("dd")].some(node => node.text === roles[0]));
  }
});

test("registration sends only the active fields and recovery preserves the identity binding", async () => {
  // Exercise the existing confirmation flow without generating any key material.
  mock.method(crypto, "getRandomValues", () => new Uint8Array());
  mock.method(crypto.subtle, "digest", async () => new Uint8Array([0]).buffer);
  globalThis.addEventListener = () => {};
  globalThis.removeEventListener = () => {};
  try {
    for (const mode of ["author", "verifier", "reviewer", "validator", "service", "classic", "human", "recovery"]) {
      const {root, calls, errors} = await office();
      const scope = mode === "recovery" ? find(root, "article", () => true) : root;
      const generate = find(scope, "button", node => node.text === "Generate key");
      const editor = generate.parent;
      field(editor, "Verified identity reference").value = existing.identityRef;
      const expected = {identityRef:existing.identityRef, fingerprint:"00"};
      if (mode === "recovery") {
        Object.assign(expected, {kind:"agent", recoverActor:existing.id, revision:existing.revision});
      } else {
        const editorial = ["author", "verifier", "reviewer", "validator"].includes(mode);
        expected.kind = ["human", "service"].includes(mode) ? mode : "agent";
        choose(field(editor, "Type"), expected.kind);
        if (mode === "classic" || mode === "service") {
          await editor.emit("submit");
          assert.deepEqual(errors.splice(0), ["Enter the account controller."]);
        }
        if (mode !== "human") field(editor, "Controller").value = existing.id;
        if (editorial) {
          choose(field(editor, "Editorial role"), mode);
          expected.editorialRole = mode;
        } else if (mode !== "human") {
          expected.controller = existing.id;
        }
      }
      await editor.emit("submit");
      assert.deepEqual(errors.splice(0), ["Generate and save the key before registration."]);
      await generate.press();
      find(editor, "input", node => node.attrs.type === "checkbox").checked = true;
      await editor.emit("submit");
      assert.deepEqual(errors, []);
      assert.deepEqual(calls, [expected]);
      if (mode === "author") {
        const receipt = find(root, "h3", node => node.text === "Account registered").parent;
        assert.ok(receipt.text.includes("Editorial roleAuthor"));
      }
    }
  } finally {
    mock.restoreAll();
    delete globalThis.addEventListener;
    delete globalThis.removeEventListener;
  }
});

test("registration stays founder-only and the grant form lists delegated imports", async () => {
  const {root} = await office({founder:false});
  assert.equal(find(root, "button", node => node.text === "Register account"), undefined);
  const grants = (await office({page:"grants"})).root;
  const choices = find(grants, "details", node => node.children[0]?.text === "Choose actions to delegate");
  assert.match(choices.text, /P03/);
  assert.match(choices.text, /A26/);
  assert.match(choices.text, /A29/);
  assert.doesNotMatch(choices.text, /O03|O07/);
});
