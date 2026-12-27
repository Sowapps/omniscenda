# UTF-8

[Catalogue](../../../../../README.md) · [Informatique](../../../../../navigation/informatique/README.md) · [Encodages](../../../../../navigation/informatique/encodages.md)

UTF-8 code chaque valeur scalaire [Unicode](../../../../../50/ff/6f/92/article-50ff6f923c6c6d89ec460c52/README.md) sur un à quatre octets. Les valeurs de zéro à 127 gardent le même octet qu’en ASCII. Il peut représenter l’ensemble des caractères d’Unicode, le répertoire qui attribue un numéro à chaque caractère. Le [W3C](../../../../../98/ca/de/58/article-98cade58155cd017710310bf/README.md), organisme qui élabore des normes pour le [Web](../../../../../ff/ba/b4/fd/article-ffbab4fdc5c21d34b15fc5a1/README.md), recommande vivement aux auteurs de pages de n’employer que cet encodage. 〔1, 2, 3〕

## Structure des suites

Dans une suite de plusieurs octets, les premiers bits du premier octet signalent combien d’octets composent la suite. Les octets qui suivent commencent tous par les deux bits 10. 〔1〕

## Suites exclues

Pour une valeur donnée, une suite plus longue que nécessaire est invalide. Les points de code U+D800 à U+DFFF, réservés aux substituts d’UTF-16, sont exclus de l’encodage direct en UTF-8. 〔1〕

## Conception et objectifs

Rob Pike, qui a participé à la naissance d’UTF-8, l’a racontée dans un témoignage reproduit sur le blog de Michael Tsai. Son équipe préparait Plan 9, un [système d’exploitation](../../../../../ea/0e/fb/8d/article-ea0efb8d62200fbc5ce73187/README.md), avec une première version d’UTF dont elle était mécontente. Des membres d’un comité de X/Open, un groupement qui travaillait à des normes informatiques, lui ont alors demandé d’examiner un autre projet, nommé FSS/UTF. Lui et son collègue Ken Thompson ont préféré proposer leur propre solution. Selon ce récit, Thompson a trouvé la répartition des bits au cours d’un dîner, et Plan 9 fonctionnait entièrement avec le nouvel encodage avant la fin de la semaine. Pike explique ce choix par un défaut du projet initial. Un programme qui commençait à lire au milieu d’un texte ne pouvait pas toujours retrouver le début d’un caractère en sautant moins d’un caractère. D’autres critères de conception accompagnent le récit : rester compatible avec les anciens [systèmes de fichiers](../../../../../80/67/e1/cd/article-8067e1cd52985d7c6eb26330/README.md), indiquer dès le premier octet la longueur de la suite et ne pas consommer trop d’octets. Il s’agit du souvenir d’un participant, qui signale lui-même des points incertains. Selon Wikipédia, Thompson a esquissé l’encodage le 2 septembre 1992 en compagnie de Pike, puis les deux hommes l’ont mis en œuvre dans les jours suivants. Une foire aux questions hébergée par l’université de Cambridge donne la même date et présente Thompson comme l’inventeur d’UTF-8. Elle renvoie toutefois au récit de Pike et n’en est donc pas entièrement indépendante. 〔4, 5, 6〕

## Recherche et découpage du texte

Un octet qui représente un caractère ASCII n’apparaît jamais à l’intérieur du code d’un autre caractère. Cette propriété compte pour les anciens systèmes de fichiers, qui interdisent la barre oblique et l’octet nul dans les noms de fichiers. Un programme qui cherche une barre oblique ne risque donc pas d’en trouver une fausse au milieu d’une lettre accentuée correctement encodée. Plus généralement, le code d’un caractère n’est jamais contenu dans celui d’un autre. Chaque point de code, c’est-à-dire chaque numéro du répertoire Unicode, correspond en outre à une seule suite d’octets. La recherche d’un fragment de texte en est facilitée. Un point de code ne correspond cependant pas toujours à un signe complet pour le lecteur. Certains signes, dont de nombreux emojis, sont formés de plusieurs points de code combinés. Un seul signe affiché peut donc occuper plus de quatre octets, et compter les octets ou les points de code ne revient pas à compter les signes visibles. 〔4, 2〕

## Comparaison avec les autres formes d’Unicode

UTF-8, UTF-16 et UTF-32 représentent les mêmes caractères, mais les découpent autrement. UTF-16 utilise une ou deux unités de 16 bits par point de code, soit deux ou quatre octets. UTF-32 emploie toujours une unité de 32 bits, soit quatre octets. Cette longueur fixe peut simplifier certains traitements, mais elle augmente la place occupée, car 21 bits suffisent pour chaque valeur. Le minimum est donc d’un octet en UTF-8, de deux en UTF-16 et de quatre en UTF-32, tandis que le maximum est de quatre octets dans les trois cas. Entre ces bornes, la longueur dépend de la place du caractère dans le répertoire Unicode. Le plan multilingue de base, qui en est la première partie, réunit la plupart des caractères courants. En UTF-8, les caractères ASCII prennent un octet, ceux de plusieurs autres blocs alphabétiques deux, et le reste de ce plan trois. Les caractères situés hors du plan en prennent quatre. La lettre « á », lorsqu’elle correspond à un seul point de code, occupe ainsi deux octets, et une lettre tifinaghe, utilisée pour écrire le berbère, trois. En UTF-16, tout caractère du plan occupe deux octets et les autres quatre. La forme la plus compacte dépend donc du texte. Un caractère ASCII prend moins de place en UTF-8 qu’en UTF-16, alors que c’est l’inverse pour une lettre tifinaghe. Les unités de plusieurs octets posent aussi une question d’ordre : il faut savoir si l’octet de poids fort vient en premier ou en dernier. UTF-8 se lit octet par octet et ignore ce problème. Un fichier UTF-8 peut néanmoins commencer par une marque appelée BOM, qui est le caractère U+FEFF encodé. Elle sert alors seulement à signaler l’encodage du fichier, sans indiquer un ordre des octets. 〔2, 7〕

## Évolution des règles de validité

Les règles actuelles résultent en partie d’un durcissement. La version 3.0 du standard Unicode interdisait de produire des suites inutilement longues, mais pas de les interpréter à la lecture. La valeur 1, par exemple, s’écrit 00000001. Un logiciel tolérant pouvait aussi la reconnaître dans la suite 11000000 10000001, qui comporte un octet de trop. Le consortium Unicode a jugé que cette tolérance pouvait créer des problèmes de sécurité. Deux suites différentes pouvaient en effet être lues comme le même caractère. Dans son premier rectificatif, il a donc interdit aux logiciels conformes d’interpréter ces formes longues pour les caractères du plan multilingue de base, la première partie du répertoire. Le même document énumère les suites d’octets autorisées ; toutes les autres sont illégales. Une autre différence peut dérouter le lecteur de documents anciens. La norme internationale ISO/IEC 10646-1:2000 admettait aussi des suites de cinq et six octets, pour des valeurs situées hors du répertoire Unicode. Le rectificatif précise qu’elles sont illégales lorsqu’UTF-8 sert à encoder des caractères Unicode. 〔8〕

## Adoption sur le Web

Une page du W3C rassemble plusieurs mesures de l’usage d’UTF-8. Elle cite d’abord un billet de Google de janvier 2012, fondé sur un échantillon de plusieurs milliards de pages. Environ 80 % du Web y utilisait UTF-8, à condition d’inclure les pages en ASCII, qui représentaient à elles seules environ 16 %. Ce regroupement se justifie techniquement, puisqu’un texte ASCII est aussi un texte UTF-8 valide. La page reprend ensuite les chiffres du service W3Techs : 86 % en janvier 2016, 96,1 % en janvier 2021 et 97,9 % en janvier 2023. Pour 2016, elle précise que l’enquête portait sur les pages d’accueil des 10 millions de sites les plus utilisés selon le classement Alexa. Google comptait des pages et W3Techs examinait des sites. L’écart entre 2012 et 2016 ne mesure donc pas exactement une progression. Ces chiffres décrivent en outre le Web public, et non les encodages employés dans les fichiers ou à l’intérieur des logiciels. Le W3C justifie sa recommandation par les risques de sécurité associés à certains autres encodages et par la possibilité d’utiliser les pages partout dans le monde. Il souligne aussi que les auteurs peuvent y insérer directement des caractères très variés, des symboles aux emojis. 〔3〕

## Fiche technique

- Longueur d’une valeur scalaire Unicode en UTF-8 — 1 à 4 octets 〔1〕

## Sources

1. RFC Editor · RFC 3629 · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/info/rfc3629/ — Sections 1, 3 and 4
2. FAQ - UTF-8, UTF-16, UTF-32 &amp; BOM · web-c8dd50a47683fb88 · 2026-12-26 · 46b8326b26c49a322d5e798f75843dde91a43daa7666b25d431be3d3c83b43d0 — https://www.unicode.org/faq/utf\_bom.html
3. Who uses Unicode? · web-362115f52adf6e40 · 2026-12-26 · 0ee68eee97dbcf845437ff62a310a4f73f0ce262634fba81b409d0e7bae0f0b2 — https://www.w3.org/International/questions/qa-who-uses-unicode
4. Michael Tsai - Blog - UTF-8’s History and Virtues · web-1f4bd46bf710c15d · 2026-12-26 · fcbe2e4e76851861969b347d4d70bf6065c745d44f9ce2cec778a63c8100c5ca — https://mjtsai.com/blog/2019/04/03/utf-8s-history-and-virtues/
5. UTF-8 - Wikipedia · web-80eaf19f88c311c3 · 2026-12-26 · 098d36b92af4be038d25a62dd0751d77c614ccc2d1e86175bd96dbd42cb7678f — https://en.wikipedia.org/wiki/UTF-8
6. UTF-8 and Unicode FAQ · web-34b155fe7b4f9ee6 · 2026-12-26 · e3ed3b2650959bc76e5b08070a1580db634672c8a2b6f446f39902568023f914 — https://www.cl.cam.ac.uk/\~mgk25/unicode.html
7. Character encodings: Essential concepts · web-1eb9a63dbb63e37e · 2026-12-26 · 7dd9a3ac5af968abdf3ad70e6ad26741b3d55d2c05e75f1b740f195b5c17864f — https://www.w3.org/International/articles/definitions-characters/
8. Corrigendum \#1: UTF-8 Shortest Form · web-4cd78d1730db5027 · 2026-12-26 · f24ef0e80044a922cd8a034eceaa56ae643fdcdf44d343313968cbe44f4737b7 — https://unicode.org/versions/corrigendum1.html

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 1](revisions/1/README.md)
