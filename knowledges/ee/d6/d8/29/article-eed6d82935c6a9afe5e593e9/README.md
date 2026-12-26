# JSON

[Catalogue](../../../../../README.md) · [Informatique](../../../../../navigation/informatique/README.md) · [Formats](../../../../../navigation/informatique/formats.md)

JSON, sigle de JavaScript Object Notation, est un format textuel d’échange de données lisible par les humains et par les logiciels. Il permet de représenter aussi bien une valeur simple, comme un nombre, qu’un ensemble structuré, comme une liste ou un objet dont les champs portent un nom. 〔1, 2, 3〕

## Valeurs et structures

Une valeur JSON peut être un objet, un tableau, un nombre, une chaîne de caractères, un booléen (vrai ou faux) ou la valeur spéciale null. Un objet associe des noms de champs à des valeurs ; un tableau rassemble des éléments en liste. Les structures peuvent s’imbriquer : un document de commande peut, par exemple, contenir un tableau dont chaque élément est un objet décrivant un produit. JSON ne distingue pas un type entier d’un type à virgule flottante. Il ne possède pas non plus de type propre aux dates : une application peut les représenter par des chaînes de caractères. 〔2, 4, 5〕

## Normalisation et validation

La spécification de JSON Schema renvoie à la RFC 8259 pour la définition des valeurs et des structures de JSON. Cette référence normative ne date pas les premiers usages du format. JSON Schema remplit une autre fonction : il permet d’exprimer, dans un document lui-même écrit en JSON, les contraintes auxquelles des données doivent satisfaire. Un schéma peut ainsi préciser quels champs sont obligatoires. Respecter la syntaxe de JSON ne suffit donc pas pour satisfaire aux exigences d’un schéma particulier. 〔2, 1〕

## Documentation des expériences

Dans la recherche, JSON peut servir à conserver les métadonnées, c’est-à-dire les informations qui décrivent une expérience ou un jeu de données. Les auteurs de l’outil Adamant décrivent une chaîne de travail où un schéma est présenté sous forme de formulaire interactif : le chercheur renseigne les champs et le logiciel produit un document JSON à partir des réponses. Dans leur exemple d’intégration au cahier de laboratoire électronique eLabFTW, la description est affichée sous une forme destinée à la lecture, tandis que les données JSON et leur schéma sont joints à l’expérience pour rester réutilisables. 〔1〕

## Sources

1. Adamant: a JSON schema-based metadata editor for research data management workflows · PMC9178528 · 2026-12-26 · b2361c0098e0d5ab36406cf1c360a8b4aeca552273490955b215edf733d46014 — https://pmc-oa-opendata.s3.amazonaws.com/PMC9178528.1/PMC9178528.1.xml
2. JSON Schema: A Media Type for Describing JSON Documents · web-7a85b732756814dd · 2026-12-26 · 30cdce4ad7ec0f127ddc6387a19c83c8e5fdf00d3827952b47edb18969576c02 — https://json-schema.org/draft/2020-12/json-schema-core
3. JSON · web-e2fc312ee710e731 · 2026-12-26 · 6cd6be9ab71894d6b35153517f8ac9339664c1d6ecd4736aa3eb0535abf09213 — https://www.json.org/json-en.html
4. Schema validation and evaluation framework for extracted schemas in JSON databases · PMC13039129 · 2026-12-26 · f39a3a8953adbfdf0e6390ff20a6e0e543a7fcddbe03fc33fbaca046e8ca677d — https://pmc-oa-opendata.s3.amazonaws.com/PMC13039129.1/PMC13039129.1.xml
5. JSON Schema - Type-specific Keywords · web-848497b332116e88 · 2026-12-26 · 731fb4fa85edc2c990870e9e1a4f6b5d8e782f3bedb584c32fbbc8cc387971e2 — https://json-schema.org/understanding-json-schema/reference/type

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
