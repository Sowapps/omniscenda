// Relation names follow the public Relations::connect contract.
const relationKinds = new Set([
  'is_a', 'has_subtype', 'instance_of', 'has_instance',
  'part_of', 'has_part', 'uses', 'used_by', 'located_in', 'location_of',
  'took_part_in', 'had_participant', 'about', 'subject_of',
  'created_by', 'created', 'occurred_on', 'date_of_occurrence',
  'includes', 'included_in', 'performed_by', 'performed',
  'recorded_as', 'recording_of', 'issued_on', 'date_of_issue',
  'member_of', 'has_member', 'related_to',
]);

const parentKinds = new Set(['part_of', 'included_in', 'about']);
const childKinds = new Set(['has_part', 'includes', 'subject_of']);

function normalize(text, locale) {
  return text.toLocaleLowerCase(locale)
    .normalize('NFKD')
    .replace(/\p{M}/gu, '')
    .replace(/œ/g, 'oe')
    .replace(/æ/g, 'ae')
    .replace(/(\d)\s*(?:metres?|meters?|m)\b/gu, '$1 m')
    .replace(/\b(?:metres?|meters?)\b/gu, 'm')
    .replace(/[^\p{L}\p{N}]+/gu, ' ')
    .trim();
}

function words(fields, locale) {
  const text = fields.filter(value =>
    typeof value === 'string' || typeof value === 'number' || typeof value === 'boolean'
  ).join(' ');
  const normalized = normalize(text, locale);
  return new Set(normalized ? normalized.split(' ') : []);
}

function matches(index, term) {
  if (index.has(term)) return true;
  if (term.length < 3 || !/^\p{L}+$/u.test(term)) return false;
  for (const word of index) {
    if (word.startsWith(term)) return true;
  }
  return false;
}

function indexArticle(article, locale) {
  const title = normalize(article.title, locale);
  const titleWords = new Set(title ? title.split(' ') : []);
  const identity = words([article.title, article.type], locale);
  const content = words([
    article.lead,
    ...(article.sections ?? []).flatMap(section => [section.heading, section.text]),
    ...(article.facts ?? []).flatMap(fact => [
      fact.label, fact.reason, fact.status === 'unknown' ? null : fact.value,
    ]),
    ...(article.sources ?? []).flatMap(source => [source.title, source.locator]),
  ], locale);
  return { article, title, titleWords, identity, content, neighbors: new Map(), parents: new Set() };
}

function linkArticles(entries, locale) {
  const byId = new Map(entries.map(entry => [entry.article.id, entry]));
  for (const entry of entries) {
    for (const relation of entry.article.relations ?? []) {
      const target = byId.get(relation.target);
      if (!target || target === entry || !relationKinds.has(relation.kind)) continue;

      if (!entry.neighbors.has(target)) entry.neighbors.set(target, new Set(target.identity));
      if (!target.neighbors.has(entry)) target.neighbors.set(entry, new Set(entry.identity));
      const context = entry.neighbors.get(target);
      for (const word of words([relation.label], locale)) context.add(word);

      if (parentKinds.has(relation.kind)) entry.parents.add(target);
      if (childKinds.has(relation.kind)) target.parents.add(entry);
    }
  }
}

function contextDistance(entry, missingTerms, parentsOnly) {
  for (const [neighbor, context] of entry.neighbors) {
    if (parentsOnly && !entry.parents.has(neighbor)) continue;
    if (missingTerms.every(term => matches(context, term))) return 1;
  }

  // Follow parent links to find nested subarticles from a subject's title.
  const visited = new Set([entry, ...entry.parents]);
  const queue = [...entry.parents].map(parent => ({ parent, distance: 1 }));
  for (const { parent, distance } of queue) {
    for (const ancestor of parent.parents) {
      if (visited.has(ancestor)) continue;
      if (missingTerms.every(term => matches(ancestor.identity, term))) return distance + 1;
      visited.add(ancestor);
      queue.push({ parent: ancestor, distance: distance + 1 });
    }
  }
  return Infinity;
}

/**
 * Search the public reader response and return the original articles in relevance order.
 * The response already selects the content language and contains the permitted projection.
 */
export function find(articles, query, lang) {
  const locale = lang === 'fr' ? 'fr' : 'en';
  const phrase = normalize(query, locale);
  if (!phrase) return [];

  const terms = [...new Set(phrase.split(' '))];
  const entries = articles.map(article => indexArticle(article, locale));
  linkArticles(entries, locale);

  const results = [];
  for (const entry of entries) {
    const titleHits = terms.filter(term => matches(entry.titleWords, term)).length;
    const identityHits = terms.filter(term => matches(entry.identity, term)).length;
    const missing = terms.filter(term => !matches(entry.identity, term) && !matches(entry.content, term));

    let rank;
    let distance = 0;
    if (entry.title === phrase) {
      rank = 4;
    } else if (identityHits === terms.length) {
      rank = 3;
    } else if (!missing.length) {
      rank = 2;
    } else {
      // A neighbouring subject can clarify a partial match. Only a parent
      // may introduce a subarticle that has no terms of its own in the query.
      distance = contextDistance(entry, missing, missing.length === terms.length);
      if (!Number.isFinite(distance)) continue;
      rank = missing.length < terms.length ? 1 : 0;
    }
    results.push({ article: entry.article, rank, titleHits, identityHits, distance });
  }

  results.sort((left, right) =>
    right.rank - left.rank ||
    right.titleHits - left.titleHits ||
    right.identityHits - left.identityHits ||
    left.distance - right.distance
  );
  return results.map(result => result.article);
}
