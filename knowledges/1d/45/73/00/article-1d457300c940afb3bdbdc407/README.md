# XML

[Catalogue](../../../../../README.md) · [Informatique](../../../../../navigation/informatique/README.md) · [Formats](../../../../../navigation/informatique/formats.md)

XML représente le contenu d’un document au moyen d’éléments délimités par des balises. Un document XML bien formé possède exactement un élément racine. Le sigle XML signifie « Extensible Markup Language », ou « langage de balisage extensible ». Dérivé de SGML, un langage de balisage plus général, XML a été conçu pour faciliter le traitement et l’échange de documents sur le [Web](../../../../../ff/ba/b4/fd/article-ffbab4fdc5c21d34b15fc5a1/README.md). 〔1, 2〕

## Contenu et balises

Un élément peut contenir du texte et des éléments enfants. Quand il possède une balise ouvrante et une balise fermante, leurs noms doivent correspondre. Un élément vide peut s’écrire sous forme abrégée, avec une barre oblique avant le chevron fermant. 〔1〕

## Imbrication et validité

Un élément enfant doit se fermer avant l’élément qui le contient. La bonne formation ne suffit pas à garantir la conformité à une définition de type de document. 〔1〕

## Attributs et encodage

Un élément peut porter des attributs : chacun associe un nom à une valeur. Dans la balise, cette valeur est délimitée par des guillemets simples ou doubles. L’ordre des attributs dans la balise n’a pas de signification. L’encodage, qui détermine comment les caractères sont représentés dans le fichier, peut être indiqué dans une déclaration. Sauf indication fournie par le protocole de transport, si le document ne comporte ni déclaration d’encodage ni marque d’ordre des octets en tête, l’encodage attendu est [UTF-8](../../../../../3a/30/e7/b0/article-3a30e7b01697bff36a735c69/README.md). 〔2〕

## Vocabulaires et schémas

XML ne fixe pas de liste universelle de noms d’éléments : chaque format fondé sur XML peut définir un vocabulaire adapté à son usage. Lorsqu’un document combine plusieurs vocabulaires, les espaces de noms XML permettent de distinguer des éléments ou des attributs de même nom en les rattachant à des espaces distincts. Pour vérifier qu’un document respecte les règles d’un format, on peut employer un schéma XSD, qui décrit sa structure et peut aussi imposer des types de valeurs, par exemple une date ou un nombre entier. Un analyseur XML peut reconnaître la structure du document sans pour autant savoir ce que les éléments représentent pour l’application. 〔3, 4, 5, 6〕

## Publication et échange

Dans les fichiers de PubMed Central au format JATS, un format de balisage d’articles scientifiques, JATSdecoder peut extraire séparément les métadonnées (par exemple le titre), le résumé et le corps du texte, à condition que ces informations soient présentes et balisées de façon exploitable. Le modèle JATS pour la publication autorise notamment un article sans corps de texte. Dans le corpus de PubMed Central analysé dans l’étude sur JATSdecoder, l’outil extrait le texte par section, sans distinguer les sections des sous-sections, car leur balisage n’est pas uniforme. Dans un autre domaine, le format phyloXML sert à stocker et à transmettre des arbres évolutifs avec des données associées, comme la longueur des branches ou les noms des taxons, c’est-à-dire des groupes d’organismes. 〔7, 8, 5〕

## Fiche technique

- Éléments racines d’un document XML bien formé — 1 〔1〕

## Sources

1. W3C · Extensible Markup Language 1.0 · Relevé documentaire du 21 décembre 2026 — https://www.w3.org/TR/xml/ — Fifth Edition, sections 2.1, 2.8 and 3
2. Extensible Markup Language (XML) 1.0 (Fifth Edition) · web-87eecebcfdad7bea · 2026-12-26 · f58a4b9e1e5b8bac13fb55c4e5c7c8c5e2c176aa45ee68e2f1ab2498511927ec — https://www.w3.org/TR/2008/REC-xml-20081126/
3. Efficient processing of complex XSD using Hive and Spark · PMC8384044 · 2026-12-26 · 0591c2a67dab4748f139afb2e284294d69d916e3044cfd0c8d761dda44b67fa8 — https://pmc-oa-opendata.s3.amazonaws.com/PMC8384044.1/PMC8384044.1.xml
4. Namespaces in XML 1.0 (Third Edition) · web-f7275f55fde751c7 · 2026-12-26 · b4a649e5fdab9852d68eca21442481599164949bcdee5549f2ec7e38fb3cd3a8 — https://www.w3.org/TR/REC-xml-names/
5. phyloXML: XML for evolutionary biology and comparative genomics · PMC2774328 · 2026-12-26 · 7c07dff6450633fed936a77dc5a903de381e8257495d90ae319caa89df17f6e2 — https://pmc-oa-opendata.s3.amazonaws.com/PMC2774328.1/PMC2774328.1.xml
6. XML Schema Part 2: Datatypes Second Edition · web-31315a28d02c4c69 · 2026-12-26 · 980de872aa2c50013d5202176eb85eef3f183a7df635fdcb6b4aa34c1c12eb72 — https://www.w3.org/TR/xmlschema-2/
7. Software review: The JATSdecoder package—extract metadata, abstract and sectioned text from NISO-JATS coded XML documents; Insights to PubMed central’s open access database · PMC8542361 · 2026-12-26 · bc43c0e0f32d1b13b131461b3e0ba170acb92db958fcf7e921f3008165c4a957 — https://pmc-oa-opendata.s3.amazonaws.com/PMC8542361.1/PMC8542361.1.xml
8. Element: Article · web-d5d061bd0b2f6afa · 2026-12-26 · 18db9670068298622394396821f2f1f56ecb2bd6581a8b57b4307140aa0d2225 — https://jats.nlm.nih.gov/publishing/tag-library/1.3/element/article.html

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 1](revisions/1/README.md)
