# RFC 8259 Format d’échange de données JSON

Archive du dépôt · Version 1 · [Version actuelle](../../README.md)

La RFC 8259 définit la syntaxe de JSON, un format textuel d’échange de données indépendant du langage de programmation. Cette édition remplace la RFC 7159, corrige des erreurs et précise les conditions d’interopérabilité. 〔1, 2〕

## Une valeur au niveau racine

Un texte JSON représente une valeur, qui peut être un objet, un tableau ou une valeur scalaire. Le document montre ainsi que le booléen true peut constituer à lui seul un texte JSON valide. 〔1, 2〕

## Encodage des échanges ouverts

Les échanges entre systèmes qui ne font pas partie d’un écosystème fermé utilisent UTF-8, défini par la RFC 3629. Cette exigence d’encodage figure parmi les changements apportés à la RFC 7159. 〔1, 2〕

## Fiche technique

- Date de publication — décembre 2017 〔1〕

## Sources

1. RFC Editor (IETF) — The JavaScript Object Notation (JSON) Data Interchange Format · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc8259.txt — En-tête, résumé, §§ 1.3, 2–3 et 13
2. RFC Editor (IETF) — The JavaScript Object Notation (JSON) Data Interchange Format · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc8259.txt — §§ 8.1 et 14.1, entrée RFC3629, et annexe A
