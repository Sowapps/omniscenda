# Unicode

[Catalogue](../../../../../README.md) · [Informatique](../../../../../navigation/informatique/README.md) · [Encodages](../../../../../navigation/informatique/encodages.md)

Unicode est un standard qui associe les caractères qu’il code à des identifiants numériques appelés points de code. Ces nombres sont exprimés ici en hexadécimal. Il vise à permettre l’échange, le traitement et l’affichage de textes dans de nombreuses écritures, qu’il s’agisse de documents contemporains ou historiques. Dans sa version 18.0, publiée en 2026, il compte 172 808 caractères. Son répertoire est le même que celui de la norme internationale ISO/IEC 10646, avec laquelle il reste synchronisé à mesure que de nouveaux caractères sont ajoutés. 〔1, 2, 8, 9〕

## Plage des points de code

La plage va de U+0000 à U+10FFFF. Certains points de code restent sans attribution. Un point de code identifie un caractère abstrait uniquement s’il en code un. 〔1〕

## Éléments de texte et glyphes

Un élément de texte peut réunir plusieurs caractères codés. Ainsi, Unicode identifie la lettre majuscule latine A indépendamment de son tracé. La forme visible, appelée glyphe, peut varier pour un même caractère. 〔1〕

## Origine et évolution

Avant Unicode, des systèmes de codage différents pouvaient attribuer le même nombre à des caractères différents ou, à l’inverse, donner des nombres différents à un même caractère. Un texte risquait donc d’être altéré lorsqu’il passait d’un système à un autre. Le [Consortium Unicode](../../../../../3a/26/92/2d/article-3a26922d23abf5b9bfd3e306/README.md), organisme à but non lucratif, développe et fait évoluer le standard. Chaque version comprend une spécification de base, des tables de caractères, des annexes et une base de données. 〔3, 2〕

## Encodage informatique

Le point de code donne la valeur numérique à représenter, mais ne fixe pas à lui seul les octets qui seront écrits dans un fichier. Le standard définit plusieurs formes d’encodage pour le même répertoire : [UTF-8](../../../../../3a/30/e7/b0/article-3a30e7b01697bff36a735c69/README.md), UTF-16 et UTF-32, dont les unités ont respectivement 8, 16 et 32 bits. En UTF-8, ces unités sont des octets et leur nombre varie selon le point de code. Les caractères du jeu ASCII, un codage antérieur, conservent chacun leur octet d’origine. En UTF-16 et en UTF-32, quand on écrit les unités sous forme d’octets, il faut préciser dans quel ordre les octets de chaque unité sont placés. 〔4〕

## Propriétés et traitement du texte

Unicode définit des propriétés que les logiciels peuvent utiliser pour repérer les limites des mots et des phrases ou pour afficher correctement un texte où se côtoient des passages écrits de gauche à droite et de droite à gauche. Deux suites de caractères codés peuvent représenter le même texte : une lettre accentuée peut, par exemple, être codée en un seul caractère ou par une lettre suivie d’un accent combinant. En appliquant la même forme de normalisation canonique aux deux suites, on obtient une représentation commune qui permet de les comparer. L’article « Unicode-8 based linguistics data set of annotated Sindhi text » présente un jeu de données constitué à partir de textes sindhis en [écriture](../../../../../39/0f/4f/af/article-390f4faf50db1f92cf31362f/README.md) arabo-persane, qui se lit de droite à gauche. Ces textes proviennent de journaux, de blogs et de réseaux sociaux. Unicode 8 sert à coder les textes ; les outils de traitement linguistique servent, eux, à annoter dans ce corpus les catégories grammaticales et la structure des mots. 〔5, 6, 7〕

## Naissance et diffusion

Selon l’historique publié par le Consortium Unicode, le projet naît à la fin de 1987 de discussions entre des ingénieurs d’Apple et de Xerox : Joe Becker, Lee Collins et Mark Davis. Il a des antécédents, notamment la station de travail Star, lancée par Xerox en 1980, et des normes d’Extrême-Orient qui codaient les caractères sur deux octets. D’autres entreprises rejoignent le groupe à partir de 1989, dont Sun, puis Microsoft et IBM en 1990. La société Unicode, Inc. est constituée en Californie le 3 janvier 1991. La conception initiale excluait les caractères composites, comme les lettres accentuées codées d’un seul bloc. Au milieu de 1989, le groupe se rapproche des normes existantes : il ajoute tous les caractères composites déjà présents dans les normes [ISO](../../../../../67/aa/ab/8d/article-67aaab8d82524b0c04d5b427/README.md). Il décide aussi que deux caractères distingués par une norme nationale le resteront dans Unicode, afin qu’un texte puisse être converti puis reconverti sans perte. La diffusion d’Unicode se mesure bien sur le [Web](../../../../../ff/ba/b4/fd/article-ffbab4fdc5c21d34b15fc5a1/README.md), où domine son encodage UTF-8. Le [W3C](../../../../../98/ca/de/58/article-98cade58155cd017710310bf/README.md), organisme qui élabore des standards du Web, rapporte deux séries de données. En janvier 2012, Google estimait qu’environ 80 % des pages de son échantillon étaient en UTF-8, en comptant les pages en ASCII (environ 16 %), puisque l’ASCII est un sous-ensemble de l’UTF-8. Le service W3Techs, qui examine les pages d’accueil des sites les plus utilisés, donnait 86 % en janvier 2016, 96,1 % en janvier 2021 et 97,9 % en janvier 2023. Google comptait des pages et W3Techs des sites : le premier chiffre ne se compare donc pas directement aux suivants. Toujours selon le W3C, tous les navigateurs convertissent en Unicode les pages écrites dans un autre encodage. 〔10, 11〕

## Points réservés et caractères supplémentaires

Tous les points de code ne sont pas destinés à recevoir un caractère du standard. Plus de 137 000 d’entre eux forment des zones à usage privé : une entreprise ou un groupe d’utilisateurs peut leur donner le sens de son choix. Un texte qui les emploie n’est donc compris que par ceux qui connaissent cette convention. Les points allant de U+D800 à U+DFFF, dits de substitution, ont un rôle technique. Ils ne représenteront jamais de caractères à eux seuls. L’encodage UTF-16 les utilise par paires pour désigner les points situés de U+10000 à U+10FFFF. Les caractères placés dans cette plage sont appelés supplémentaires. Un même caractère supplémentaire occupe ainsi deux unités en UTF-16, quatre octets en UTF-8 et une seule unité en UTF-32. Il s’agit pourtant toujours d’un seul caractère. Un programme qui compte les unités au lieu des caractères peut donc annoncer une longueur trompeuse. 〔9〕

## Admission de nouvelles écritures

Unicode code des écritures, et non des langues : les lettres latines n’y forment qu’un seul ensemble, bien qu’elles servent à des milliers de langues. La Script Encoding Initiative, un projet de Berkeley qui aide à préparer des demandes d’ajout, compte 23 écritures dans la première version, en 1991, et 172 dans la version 17.0. La version 18.0 en ajoute trois. Ce projet décrit ainsi la procédure. Une proposition est généralement rédigée par des chercheurs, des créateurs de caractères ou des représentants d’une communauté. Un groupe de travail spécialisé examine les preuves d’usage et les détails techniques, puis adresse une recommandation au Comité technique Unicode, qui décide. Les ébauches sont ensuite soumises à des relecteurs extérieurs et souvent examinées en parallèle par les instances de l’ISO, où s’expriment des représentants nationaux. La lenteur est voulue, car un codage publié est permanent. Le tolong siki, une écriture récente créée par Narayan Oraon pour la langue kurukh, a fait l’objet d’une première proposition en 2010. Il n’a été formellement accepté qu’en novembre 2024, après que son usage a été jugé stable et reconnu. D’après la Script Encoding Initiative, les demandes sont jugées au cas par cas, souvent à partir d’informations incomplètes, et des écritures au profil apparemment semblable peuvent connaître des sorts différents. L’absence d’une écriture dans le standard ne prouve donc pas qu’elle soit inutilisée. 〔9, 8, 12〕

## Unification des caractères chinois

Les caractères d’origine chinoise, dits han, servent à écrire le chinois et le japonais, parfois le coréen et, autrefois, le vietnamien. Leur tracé habituel peut varier d’une région à l’autre. Unicode attribue pourtant un seul point de code à un caractère dont l’identité fondamentale n’est pas en cause, même si ses formes régionales diffèrent sensiblement. Ce principe est appelé unification han. Il a une conséquence visible : pour ces caractères unifiés, c’est la police de caractères qui donne au texte son aspect japonais, coréen ou chinois. Avec une police inadaptée, le texte reste compréhensible, mais certains signes peuvent paraître étranges au lecteur. Le Consortium Unicode conseille donc d’employer une police conçue pour le japonais quand on s’adresse à des lecteurs japonais. Certaines polices contiennent plusieurs tracés régionaux pour un même point de code. Les noms de personnes posent une difficulté particulière, car certains noms japonais s’écrivent avec une variante précise. Quelques variantes ont leur propre point de code : 髙 (U+9AD9) est ainsi distinct de 高 (U+9AD8). Beaucoup d’autres peuvent être indiquées par une séquence de variation, c’est-à-dire une suite de codes qui demande un tracé déterminé. Le Consortium soutient que ces difficultés tiennent aux polices ou à des limites héritées des normes japonaises, et non à l’unification elle-même. Il s’agit de la position de l’organisme responsable de ce choix ; elle ne suffit pas à trancher le débat. Il reconnaît par ailleurs que des caractères utiles ne sont pas encore codés, surtout pour des noms de lieux, des noms de personnes et des langues chinoises autres que le mandarin et le cantonais. 〔13〕

## Entrée des emojis dans le standard

Les emojis, petits symboles graphiques insérés dans les messages, apparaissent au Japon à la fin du XXe siècle. Une étude publiée en 2015 dans PLoS ONE rappelle que plusieurs opérateurs japonais les codaient alors de manières incompatibles. Le même problème que pour les lettres se posait donc : un symbole envoyé depuis un réseau risquait de ne pas être reconnu sur un autre. Toujours selon cette étude, les emojis sont normalisés pour la première fois dans Unicode 6.0, avec un ensemble de base de 722 caractères. En août 2015, la version 8.0 en définissait 1 281, formés d’un ou de deux caractères codés. Les auteurs attribuent leur succès mondial à leur prise en charge par l’iPhone d’Apple en 2010. Les premiers emojis ont été repris par souci de compatibilité, ce qui explique la présence de symboles propres à l’[Asie de l’Est](../../../../../95/4e/0f/02/article-954e0f02bd0306d8621cd06b/README.md). Les nouveaux passent par une sélection. Les règles du Consortium Unicode demandent notamment des données sur la fréquence d’emploi et prévoient des critères favorables et défavorables, examinés ensemble, sans qu’aucun suffise à décider seul. Un emoji codé ne peut plus être retiré. Le Consortium attribue le code ; les fabricants intègrent ensuite le symbole à leurs produits. 〔14, 15〕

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
8. Unicode 18.0.0 · web-562610262a715647 · 2026-12-27 · e7c984c2738f5c402df0f89fb87fe7b2625d1e767ba07fe2aef723f4c07b7d77 — https://www.unicode.org/versions/Unicode18.0.0/
9. FAQ - Basic Questions · web-c08d9887ee5ed717 · 2026-12-27 · 6667090e0aed05480354d0fd36973f89c1f230844899a79ed427a85911cac520 — https://www.unicode.org/faq/basic\_q.html
10. Summary · web-4dc55cbfdfeaeb01 · 2026-12-27 · e003f3c3e9d7e69a910d2b04f245e9608645f50d0b9de6313086f81ae2270b20 — https://www.unicode.org/history/summary.html
11. Who uses Unicode? · web-c80d604177cc3261 · 2026-12-27 · 0ee68eee97dbcf845437ff62a310a4f73f0ce262634fba81b409d0e7bae0f0b2 — https://www.w3.org/International/questions/qa-who-uses-unicode
12. The Making of a Unicode Release: A Peek Inside Unicode 17.0 - Script Encoding Initiative · web-b6de962110643ffc · 2026-12-27 · 8961b542a27b95d22f72c85a70f8ac242107bbed6846f5f47e158dd9cbb3c0f2 — https://sei.berkeley.edu/2025/09/18/the-making-of-a-unicode-release/
13. FAQ - Chinese and Japanese · web-fa1cf3ef676eeb69 · 2026-12-27 · eb943092873ed2de095a90e5c8dd044e993fc2299432d9775c35f5943d8b3176 — https://unicode.org/faq/han\_cjk.html
14. Sentiment of Emojis · PMC4671607 · 2026-12-27 · 2cd0750aae7c0616fded9a6f506121096981cf8dfac46532f42fce45b119b98b — https://pmc-oa-opendata.s3.amazonaws.com/PMC4671607.1/PMC4671607.1.xml
15. Guidelines for Submitting Unicode® Emoji Proposals · web-7958b9f59dc895f2 · 2026-12-27 · 12d3fb4c2b54b9ecce680a9608d6492c53fe0770966efe6f914b26f61095fc22 — https://www.unicode.org/emoji/proposals.html

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 2](revisions/2/README.md)
- [Version 1](revisions/1/README.md)
