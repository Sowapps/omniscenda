# RFC 8259 Format d’échange de données JSON

[Catalogue](../../../../../README.md) · [Informatique](../../../../../navigation/informatique/README.md) · [RFC](../../../../../navigation/informatique/rfc.md)

La RFC 8259 définit la syntaxe de JSON, un format textuel d’échange de données indépendant du langage de programmation. Cette édition remplace la RFC 7159, corrige des erreurs et précise les conditions d’interopérabilité. 〔1, 2〕

## Une valeur au niveau racine

Un texte JSON représente une valeur, qui peut être un objet, un tableau ou une valeur scalaire. Le document montre ainsi que le booléen true peut constituer à lui seul un texte JSON valide. 〔1, 2〕

## Encodage des échanges ouverts

Les échanges entre systèmes qui ne font pas partie d’un écosystème fermé utilisent UTF-8, défini par la RFC 3629. Cette exigence d’encodage figure parmi les changements apportés à la RFC 7159. 〔1, 2〕

## Objets, tableaux et valeurs

Un objet, délimité par des accolades, associe des noms de type chaîne à des valeurs. Deux-points séparent chaque nom de sa valeur, et une virgule sépare les membres. Entre crochets, un tableau contient une suite ordonnée de valeurs séparées par des virgules. Les valeurs scalaires sont les chaînes, les nombres, true, false et null. Dans une chaîne entre guillemets doubles, il faut échapper les guillemets doubles, les barres obliques inverses et les caractères de contrôle. 〔3〕

## Limites de lecture

Les noms d’un objet devraient être uniques. Selon l’analyseur, un doublon peut entraîner un rejet ou être interprété différemment, par exemple en conservant la dernière valeur. Les analyseurs peuvent limiter la taille du texte, la profondeur d’imbrication, la longueur des chaînes ainsi que la plage et la précision des nombres. Les entiers de −(2^53−1) à 2^53−1 sont représentables exactement en binary64. Un nombre comme 1E400 peut dépasser la plage prise en charge. 〔3〕

## Fiche technique

- Date de publication — décembre 2017 〔1〕

## Sources

1. RFC Editor (IETF) — The JavaScript Object Notation (JSON) Data Interchange Format · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc8259.txt — En-tête, résumé, §§ 1.3, 2–3 et 13
2. RFC Editor (IETF) — The JavaScript Object Notation (JSON) Data Interchange Format · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc8259.txt — §§ 8.1 et 14.1, entrée RFC3629, et annexe A
3. RFC Editor · RFC 8259 · Relevé documentaire du 22 décembre 2026 — https://www.rfc-editor.org/rfc/rfc8259.html — Sections 3 à 7 et 9, syntaxe et limites

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 1](revisions/1/README.md)
