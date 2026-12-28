# RFC 8259 Format d’échange de données JSON

[Catalogue](../../../../../README.md) · [Informatique](../../../../../navigation/informatique/README.md) · [RFC](../../../../../navigation/informatique/rfc.md)

La RFC 8259 définit la syntaxe de [JSON](../../../../../ee/d6/d8/29/article-eed6d82935c6a9afe5e593e9/README.md), un format textuel d’échange de données indépendant du langage de programmation. Cette édition remplace la RFC 7159, corrige des erreurs et précise les conditions d’interopérabilité. Le numéro d’une RFC désigne un document précis, dont le texte reste inchangé après publication : les révisions paraissent dans de nouvelles RFC. Son nom abrège JavaScript Object Notation, car sa syntaxe dérive de la manière dont JavaScript écrit les objets. Le format a été mis en avant à partir de 2001 par le développeur Douglas Crockford qui, selon le site Two-Bit History, en a publié la grammaire en ligne en 2002. Il est aussi décrit par une norme parallèle, ECMA-404, conçue pour définir la même syntaxe que la RFC. 〔1, 2, 4, 7, 8, 9〕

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

La grammaire de JSON décrit les textes valides. Le rapport normatif entre la RFC et la spécification [Ecma](../../../../../21/0d/6b/37/article-210d6b3751a1d5f5fd139171/README.md) n’est pas établi dans ce complément. Les conditions d’emploi du type de média enregistré pour JSON n’y sont pas précisées non plus. 〔5〕

## Norme jumelle et type de média

Le texte de la RFC 8259 et celui de la norme ECMA-404 permettent de préciser ces deux points. ECMA-404 est publiée par Ecma International, l’organisation qui publie aussi la norme du langage JavaScript, appelé [ECMAScript](../../../../../7f/b9/c3/47/article-7fb9c3478d5ac0ab473fc5b7/README.md) dans ce cadre. Elle se limite à la syntaxe et laisse aux applications le soin de s’accorder sur le sens des données. La RFC, publiée par l’[IETF](../../../../../df/b1/ac/31/article-dfb1ac3143ac5953bd62cadf/README.md), un organisme de normalisation d’[Internet](../../../../../5d/e5/70/dd/article-5de570dd7ee9a22e97a244f3/README.md), y ajoute des recommandations pour que les logiciels se comprennent. Ainsi, ECMA-404 n’exige pas que les noms d’un objet soient uniques, alors que la RFC déconseille plusieurs pratiques que l’autre norme admet. Chacun des deux documents cite l’autre comme référence normative. La RFC précise toutefois que ce mot n’a pas ici son sens habituel : il n’est pas nécessaire de consulter ECMA-404 pour la comprendre. La mention souligne que les deux textes définissent de la même façon ce qu’est un texte JSON. ECMA-404 indique que les deux organismes corrigeront ensemble toute divergence. Les restrictions supplémentaires de la RFC ne s’imposent pas pour autant à qui applique seulement ECMA-404. Le type de média, étiquette qui signale la nature d’un contenu transmis, est application/json. Il a été enregistré par la RFC 4627, qui a décrit JSON avant la RFC 7159. Pour un texte envoyé sur un réseau, la RFC 8259 interdit d’ajouter au début une marque d’ordre des octets, le caractère U+FEFF. Un logiciel qui en reçoit une peut l’ignorer au lieu de signaler une erreur. 〔8, 10, 7〕

## Naissance et diffusion du format

Douglas Crockford ne se présente pas comme l’inventeur de JSON. Dans un billet repris par le site No Fluff Just Stuff, il dit l’avoir découvert au printemps 2001, puis lui avoir donné un nom et en avoir montré l’utilité. Il reconnaît que d’autres développeurs s’en servaient en 2000 et mentionne un usage comparable, attribué à Slava Galperin chez Netscape, en juin 1996. Selon un article du site Two-Bit History, le premier message JSON a été envoyé en avril 2001 par Crockford et Chip Morningstar, cofondateurs de la société State Software. L’article précise que ce message était du simple JavaScript et que Crockford ne prétend pas avoir été le premier à employer ce procédé. Les deux hommes cherchaient à transmettre des données à une page web déjà chargée, par une méthode qui fonctionne dans plusieurs navigateurs. Leur message employait comme nom le mot do, que JavaScript réserve à son propre usage, ce qui a posé problème à l’interpréteur. D’après cet article, c’est pour écarter cette difficulté que Crockford a imposé les guillemets autour de tous les noms. Le même article rapporte que des clients hésitaient à adopter une technique dépourvue de spécification officielle. Crockford a donc décidé d’en écrire une. Toujours selon cet article, il a publié la grammaire en 2002 sur le site JSON.org, avec un exemple d’analyseur, c’est-à-dire de programme qui lit le format. La norme ECMA-404 indique pour sa part que JSON a été présenté au public pour la première fois sur ce site en 2001. Ces deux récits ne permettent pas d’établir avec certitude l’année de mise en ligne. D’autres développeurs ont ensuite proposé des analyseurs pour de nombreux langages. L’intérêt pour AJAX, technique par laquelle une page web échange des données après son chargement, a ensuite fortement accru la popularité du format. Le récit de Two-Bit History s’appuie notamment sur les propos de Crockford lui-même. 〔11, 9, 8〕

## Différences avec XML

JSON a remplacé [XML](../../../../../1d/45/73/00/article-1d457300c940afb3bdbdc407/README.md) dans de nombreuses applications. XML est un langage de balisage : des balises ouvrantes et fermantes encadrent les contenus. L’article de Two-Bit History rappelle qu’il a d’abord été conçu pour des documents, même s’il a aussi servi à échanger des données. Il permet par exemple d’entourer de balises quelques mots au milieu d’une phrase. JSON n’a pas d’équivalent direct de ce contenu mixte, mais sa structure peut être plus simple : elle repose sur des objets et des tableaux, proches des outils ordinaires des programmeurs. Toujours selon cet article, la répétition des balises peut rendre un document XML bien plus volumineux que son équivalent JSON lorsqu’il n’est pas compressé. L’auteur présente en revanche comme une simple intuition l’idée que XML aurait surtout rebuté par sa complexité. Ces arguments expliquent une préférence ; ils ne prouvent pas que JSON convienne à tous les usages. La norme ECMA-404 signale d’ailleurs deux limites. JSON n’est pas indiqué pour les applications qui ont besoin de données binaires, c’est-à-dire de données brutes qui ne sont pas du texte. Il ne peut pas non plus représenter directement des données qui se renvoient les unes aux autres en boucle. 〔9, 8, 7〕

## Risques de sécurité à la lecture

La RFC 8259 met en garde contre l’emploi de la fonction eval de JavaScript pour lire du JSON. Cette fonction exécute le texte reçu comme du code. Un texte JSON valide ne contient ni affectation ni appel de fonction, mais un texte malveillant présenté comme du JSON peut en contenir. La RFC y voit en général un risque inacceptable et étend cette mise en garde aux fonctions semblables d’autres langages. À l’inverse, un analyseur conforme à ECMA-404 ne devrait accepter aucun texte qui s’écarte de la syntaxe. Un texte à la syntaxe correcte peut lui aussi poser problème lorsque plusieurs logiciels le lisent tour à tour. Une étude publiée par la société de sécurité Bishop Fox a examiné 49 analyseurs et décrit des scénarios d’attaque fondés sur leurs divergences. Dans l’un d’eux, une commande contient deux fois le nom qui désigne la quantité. Le service du panier retient la dernière valeur, positive, et valide la commande. Le service de paiement retient la première, négative, et s’en sert pour calculer le total. Le contrôle effectué par le premier service ne protège donc pas le second. Il s’agit de démonstrations préparées par l’auteur de l’étude. Elles montrent que le risque existe, sans indiquer à quelle fréquence il se réalise dans des services réels. 〔7, 8, 12〕

## Un profil plus strict pour les protocoles

Un profil reprend un format existant et en restreint les usages permis. C’est le rôle d’I-JSON, défini par la RFC 7493. Dans un billet de décembre 2017, Tim Bray, responsable de la rédaction de la RFC 8259, explique que ce profil conserve la syntaxe de JSON, mais écarte des choix autorisés qui peuvent perturber un protocole. Il en donne deux exemples : un encodage autre qu’UTF-8 et la répétition d’un nom dans un même objet. Sur le premier point, la RFC 8259 impose déjà UTF-8 pour les échanges entre systèmes qui ne font pas partie d’un écosystème fermé. Bray recommande I-JSON, plutôt que la RFC 8259, comme fondement d’une interface web entre logiciels ou d’un autre protocole d’Internet. Pour comprendre la syntaxe, il renvoie plutôt à la présentation de Crockford sur JSON.org. Il s’agit de son avis personnel, et non d’une obligation énoncée par la RFC 8259. Le profil réduit les ambiguïtés de lecture, mais les applications doivent toujours convenir de ce que signifient les données échangées. 〔10, 8, 7〕

## Fiche technique

- Date de publication — décembre 2017 〔1〕

## Sources

1. RFC Editor (IETF) — The JavaScript Object Notation (JSON) Data Interchange Format · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc8259.txt — En-tête, résumé, §§ 1.3, 2–3 et 13
2. RFC Editor (IETF) — The JavaScript Object Notation (JSON) Data Interchange Format · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc8259.txt — §§ 8.1 et 14.1, entrée RFC3629, et annexe A
3. RFC Editor · RFC 8259 · Relevé documentaire du 22 décembre 2026 — https://www.rfc-editor.org/rfc/rfc8259.html — Sections 3 à 7 et 9, syntaxe et limites
4. Expand sidebar · web-4865cf330ed6fa9c · 2026-12-26 · b821b713ba458f33320459bc890ccc0772a0b922b2732ad505da92ee087b16c5 — https://www.rfc-editor.org/series/rfc/
5. Mozilla · web-71a92278e62aee50 · 2026-12-26 · f7f9875ea0e9ada0867dc9edf3d4b627e0721530506a1e5057c5d61d14edec97 — https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global\_Objects/JSON
6. Mozilla · web-8f8659e47c027d9b · 2026-12-26 · 8256f6d942f22c91e442e9ce96f9537d3b86ddbad82f4b8fd100db93d3289dcd — https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global\_Objects/JSON/parse
7. RFC 8259 - The JavaScript Object Notation (JSON) Data Interchange Format · web-a414742d38016a5a · 2026-12-27 · f8898276a44e5a59f7e3d66715917b2855f81c042fed40cac48b70c244517f2e — https://www.greenbytes.de/tech/specs/rfc8259.html
8. The JSON Data Interchange Syntax · web-1b105c12b6b9fb33 · 2026-12-27 · 5a526ea87e38171754dfaea17194f7d0d5c982cdb98fa3aeb893f75bab44dee4 — https://tc39.es/ecma404/
9. The Rise and Rise of JSON · web-187f6b1362136936 · 2026-12-27 · 0375e3b3d664f4f022e04bddf59e3c49567b7cb0869bfd4b870dd8e2495b6e81 — https://twobithistory.org/2017/09/21/the-rise-and-rise-of-json.html
10. ongoing by Tim Bray · The Last JSON Spec · web-38baeebdcbae332f · 2026-12-27 · 4723364ed6c3c37b359e7a46683d7009e9775db793e3ef0327133c65bcedc6b4 — https://www.tbray.org/ongoing/When/201x/2017/12/14/RFC-8259-STD-90
11. The Discovery of JSON - No Fluff Just Stuff · web-df79f88e7494fe40 · 2026-12-27 · 42ecada783708368a1b01c471ec14ecacec5ba83f47a4fa42109e742b96e24d6 — https://nofluffjuststuff.com/blog/douglas\_crockford/2008/01/the\_discovery\_of\_json
12. An Exploration &amp; Remediation of JSON Interoperability… \| Bishop Fox · web-f21f69fda83b34a1 · 2026-12-27 · 81daaf900b1e4f2bbfe8a9a3d06d6497a396cd30a3439aec1a545984651a8abd — https://bishopfox.com/blog/json-interoperability-vulnerabilities

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 3](revisions/3/README.md)
- [Version 2](revisions/2/README.md)
- [Version 1](revisions/1/README.md)
