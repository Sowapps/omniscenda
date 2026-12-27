# RFC 8259 Format d’échange de données JSON

[Catalogue](../../../../../README.md) · [Informatique](../../../../../navigation/informatique/README.md) · [RFC](../../../../../navigation/informatique/rfc.md)

La RFC 8259 définit la syntaxe de [JSON](../../../../../ee/d6/d8/29/article-eed6d82935c6a9afe5e593e9/README.md), un format textuel d’échange de données indépendant du langage de programmation. Cette édition remplace la RFC 7159, corrige des erreurs et précise les conditions d’interopérabilité. Le numéro d’une RFC désigne un document précis, dont le texte reste inchangé après publication : les révisions paraissent dans de nouvelles RFC. 〔1, 2, 4〕

## Une valeur au niveau racine

Un texte JSON représente une valeur, qui peut être un objet, un tableau ou une valeur scalaire. Le document montre ainsi que le booléen true peut constituer à lui seul un texte JSON valide. 〔1, 2〕

## Encodage des échanges ouverts

Les échanges entre systèmes qui ne font pas partie d’un écosystème fermé utilisent [UTF-8](../../../../../3a/30/e7/b0/article-3a30e7b01697bff36a735c69/README.md), défini par la RFC 3629. Cette exigence d’encodage figure parmi les changements apportés à la RFC 7159. 〔1, 2〕

## Objets, tableaux et valeurs

Un objet, délimité par des accolades, associe des noms de type chaîne à des valeurs. Deux-points séparent chaque nom de sa valeur, et une virgule sépare les membres. Entre crochets, un tableau contient une suite ordonnée de valeurs séparées par des virgules. Les valeurs scalaires sont les chaînes, les nombres, true, false et null. Dans une chaîne entre guillemets doubles, il faut échapper les guillemets doubles, les barres obliques inverses et les caractères de contrôle. 〔3〕

## Limites de lecture

Les noms d’un objet devraient être uniques. Selon l’analyseur, un doublon peut entraîner un rejet ou être interprété différemment, par exemple en conservant la dernière valeur. Les analyseurs peuvent limiter la taille du texte, la profondeur d’imbrication, la longueur des chaînes ainsi que la plage et la précision des nombres. Les entiers de −(2^53−1) à 2^53−1 sont représentables exactement en binary64. Un nombre comme 1E400 peut dépasser la plage prise en charge. 〔3〕

## Distinction avec JavaScript

Malgré son nom, JSON n’accepte pas toutes les constructions de [JavaScript](../../../../../3b/70/41/bf/article-3b7041bf43a3f3a41b54ce53/README.md). Les commentaires et la valeur undefined, par exemple, ne font pas partie de sa syntaxe. Un texte qui ressemble à un fragment de code JavaScript n’est donc pas nécessairement un texte JSON valide. 〔5〕

## Lecture et production du texte

En JavaScript, sans fonction de transformation, JSON.parse lit un texte JSON valide et renvoie la valeur JavaScript qu’il représente. L’application peut fournir une fonction pour modifier cette valeur avant qu’elle soit renvoyée. À l’inverse, JSON.stringify sert à produire un texte JSON à partir d’une valeur JavaScript. Ces méthodes appartiennent au langage JavaScript : elles ne font pas partie de la syntaxe du format. 〔5, 6〕

## Conventions entre applications

Pour transmettre une donnée dont le type n’a pas d’équivalent direct dans le format, une application peut choisir de la représenter par une chaîne. Sans transformation à la lecture, l’analyse du texte restitue une chaîne, et non le type d’origine : c’est à l’application destinataire de l’interpréter selon la convention retenue pour l’échange. 〔5, 6〕

## Portée du complément

La grammaire de JSON décrit les textes valides. Le rapport normatif entre la RFC et la spécification Ecma n’est pas établi dans ce complément. Les conditions d’emploi du type de média enregistré pour JSON n’y sont pas précisées non plus. 〔5〕

## Fiche technique

- Date de publication — décembre 2017 〔1〕

## Sources

1. RFC Editor (IETF) — The JavaScript Object Notation (JSON) Data Interchange Format · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc8259.txt — En-tête, résumé, §§ 1.3, 2–3 et 13
2. RFC Editor (IETF) — The JavaScript Object Notation (JSON) Data Interchange Format · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc8259.txt — §§ 8.1 et 14.1, entrée RFC3629, et annexe A
3. RFC Editor · RFC 8259 · Relevé documentaire du 22 décembre 2026 — https://www.rfc-editor.org/rfc/rfc8259.html — Sections 3 à 7 et 9, syntaxe et limites
4. Expand sidebar · web-4865cf330ed6fa9c · 2026-12-26 · b821b713ba458f33320459bc890ccc0772a0b922b2732ad505da92ee087b16c5 — https://www.rfc-editor.org/series/rfc/
5. Mozilla · web-71a92278e62aee50 · 2026-12-26 · f7f9875ea0e9ada0867dc9edf3d4b627e0721530506a1e5057c5d61d14edec97 — https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global\_Objects/JSON
6. Mozilla · web-8f8659e47c027d9b · 2026-12-26 · 8256f6d942f22c91e442e9ce96f9537d3b86ddbad82f4b8fd100db93d3289dcd — https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global\_Objects/JSON/parse

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 2](revisions/2/README.md)
- [Version 1](revisions/1/README.md)
