# Unicode

[Catalogue](../../../../../README.md) · [Informatique](../../../../../navigation/informatique/README.md) · [Encodages](../../../../../navigation/informatique/encodages.md)

Unicode est un standard qui associe les caractères qu’il code à des identifiants numériques appelés points de code. Ces nombres sont exprimés ici en hexadécimal. Il vise à permettre l’échange, le traitement et l’affichage de textes dans de nombreuses écritures, qu’il s’agisse de documents contemporains ou historiques. 〔1, 2〕

## Plage des points de code

La plage va de U+0000 à U+10FFFF. Certains points de code restent sans attribution. Un point de code identifie un caractère abstrait uniquement s’il en code un. 〔1〕

## Éléments de texte et glyphes

Un élément de texte peut réunir plusieurs caractères codés. Ainsi, Unicode identifie la lettre majuscule latine A indépendamment de son tracé. La forme visible, appelée glyphe, peut varier pour un même caractère. 〔1〕

## Origine et évolution

Avant Unicode, des systèmes de codage différents pouvaient attribuer le même nombre à des caractères différents ou, à l’inverse, donner des nombres différents à un même caractère. Un texte risquait donc d’être altéré lorsqu’il passait d’un système à un autre. Le Consortium Unicode, organisme à but non lucratif, développe et fait évoluer le standard. Chaque version comprend une spécification de base, des tables de caractères, des annexes et une base de données. 〔3, 2〕

## Encodage informatique

Le point de code donne la valeur numérique à représenter, mais ne fixe pas à lui seul les octets qui seront écrits dans un fichier. Le standard définit plusieurs formes d’encodage pour le même répertoire : [UTF-8](../../../../../3a/30/e7/b0/article-3a30e7b01697bff36a735c69/README.md), UTF-16 et UTF-32, dont les unités ont respectivement 8, 16 et 32 bits. En UTF-8, ces unités sont des octets et leur nombre varie selon le point de code. Les caractères du jeu ASCII, un codage antérieur, conservent chacun leur octet d’origine. En UTF-16 et en UTF-32, quand on écrit les unités sous forme d’octets, il faut préciser dans quel ordre les octets de chaque unité sont placés. 〔4〕

## Propriétés et traitement du texte

Unicode définit des propriétés que les logiciels peuvent utiliser pour repérer les limites des mots et des phrases ou pour afficher correctement un texte où se côtoient des passages écrits de gauche à droite et de droite à gauche. Deux suites de caractères codés peuvent représenter le même texte : une lettre accentuée peut, par exemple, être codée en un seul caractère ou par une lettre suivie d’un accent combinant. En appliquant la même forme de normalisation canonique aux deux suites, on obtient une représentation commune qui permet de les comparer. L’article « Unicode-8 based linguistics data set of annotated Sindhi text » présente un jeu de données constitué à partir de textes sindhis en écriture arabo-persane, qui se lit de droite à gauche. Ces textes proviennent de journaux, de blogs et de réseaux sociaux. Unicode 8 sert à coder les textes ; les outils de traitement linguistique servent, eux, à annoter dans ce corpus les catégories grammaticales et la structure des mots. 〔5, 6, 7〕

## Fiche technique

- Plus grand point de code — U+10FFFF 〔1〕

## Sources

1. Unicode Consortium · The Unicode Standard · Relevé documentaire du 21 décembre 2026 — https://www.unicode.org/versions/Unicode18.0.0/core-spec/chapter-1/ — Unicode 18.0.0, Chapter 1, §1.3.1 Characters and Glyphs and §1.3.2 Text Elements
2. Unicode Standard · web-210ed2b158a32122 · 2026-12-26 · 7edc0fe3078d1279cfd23ea3d6ff434c0a5a5be5aef35228f358078af25f54da — https://www.unicode.org/standard/standard.html
3. What is Unicode? · web-4b0313cd703d8a2c · 2026-12-26 · e1a154861e1b19041815a6d871631bd86244e803ae87e9fb51c61e6bd3542a2c — https://www.unicode.org/standard/WhatIsUnicode.html
4. Chapter 2 – Unicode 16.0.0 · web-9e0b19048e91c86c · 2026-12-26 · 4e0b51f6b274629c7043434b075d4b867bd43ea4e1a1dd72b3c2da3320e8289c — https://www.unicode.org/versions/Unicode16.0.0/core-spec/chapter-2/
5. UAX \#44: Unicode Character Database · web-138477d51241a0b8 · 2026-12-26 · d951c7cf4f697c238e7a96ab891cf27fdf0b1d94454aa0071a9d5b0d3a0e1ab4 — https://www.unicode.org/reports/tr44/
6. UAX \#15: Unicode Normalization Forms · web-5365b3d1201909aa · 2026-12-26 · efcf19da85342bd87fb93b590975ca422597243f2e19c6cb46e941d0d2d48d73 — https://www.unicode.org/reports/tr15/
7. Unicode-8 based linguistics data set of annotated Sindhi text · PMC6139473 · 2026-12-26 · d24647071014a96b1535051d48a10c30debbacaf153a08b9b5a45857d5907e7b — https://pmc-oa-opendata.s3.amazonaws.com/PMC6139473.1/PMC6139473.1.xml

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 1](revisions/1/README.md)
