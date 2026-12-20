export async function render({root, api, t, el, detail}) {
  const spec = await api("O21");
  const filter = el("input", {type:"search", placeholder:t("Filtrer par chemin ou opération", "Filter by route or operation")});
  const list = el("div");
  const count = el("p", {"aria-live":"polite"});
  root.append(el("p", {}, spec.info.title + " · OpenAPI " + spec.openapi, " · ",
    el("a", {href:"/openapi.json"}, t("Description JSON","JSON description"))),
    el("label", {}, t("Opération", "Operation"), filter), count, list);
  for (const [path, methods] of Object.entries(spec.paths)) {
    for (const [verb, entry] of Object.entries(methods)) {
      const auth = (entry.security || spec.security || []).flatMap(rule => Object.keys(rule)).join(" / ");
      list.append(el("details", {}, el("summary", {}, verb.toUpperCase()+" "+path),
        el("p",{},entry.operationId || "", " · ", auth || t("Public","Public")),
        el("p",{},entry.summary),el("p",{},entry.responses["200"]?.description),detail(entry,"OpenAPI")));
    }
  }
  function apply() {
    let n = 0;
    for (const node of list.children) {
      node.hidden = !node.textContent.toLowerCase().includes(filter.value.trim().toLowerCase());
      if (!node.hidden) n++;
    }
    count.textContent = n + t(" opérations", " operations");
  }
  filter.addEventListener("input", apply);
  apply();
}
