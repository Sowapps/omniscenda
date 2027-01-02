# Effet de lot

[Catalogue](../../../../../README.md) · [Bio-informatique](../../../../../navigation/bio-informatique/README.md) · [Méthodes et ressources](../../../../../navigation/bio-informatique/methodes-et-ressources.md)

En [bio-informatique](../../../../../b3/8a/39/2d/article-b38a392d951beed8620ff46d/README.md), un effet de lot est une variation systématique des mesures biologiques due au fait que les échantillons ont été préparés ou mesurés dans des séries distinctes. Cette variation est d’origine technique, et non biologique. Dans les analyses à haut débit, elle peut affecter de nombreuses mesures à la fois, masquer un signal réel ou faire apparaître une différence entre groupes là où il n’y en a pas. 〔1, 2, 3〕

## Origine et détection

Un lot est un groupe d’échantillons traités ensemble. En [protéomique](../../../../../8b/87/95/bb/article-8b8795bbfa0aa6f07adc26c0/README.md) par spectrométrie de masse, il peut correspondre à une série de préparation ou à une session de mesure. Le simple fait de travailler en plusieurs séries ne prouve pas qu’elles modifient les résultats. Pour repérer une variation associée au lot, on peut représenter les profils par une analyse en composantes principales (ACP), qui résume leurs grands axes de variation, puis examiner s’ils se regroupent par lot ou par groupe biologique. Dans leur réanalyse des données de Leduc et ses collègues, publiée en 2026 dans Nature Communications, les auteurs d’omicsGMF ont observé que les deux premiers axes de l’ACP réalisée après estimation des valeurs manquantes reflétaient surtout les différences entre séries de mesure pSCoPE, sans ajustement pour ces séries. Un regroupement par lot ne suffit toutefois pas à en établir la cause, notamment si les groupes biologiques sont répartis inégalement entre les lots. 〔4, 3, 5, 1〕

## Répartition des échantillons

Répartir les échantillons de chaque condition entre les lots permet de comparer les groupes au sein d’une même série. Dans une étude publiée en 2022 dans Genome Biology, Leduc et ses collègues ont placé des monocytes et des [cellules](../../../../../07/6d/35/a9/article-076d35a96c70eaf127425d4d/README.md) de mélanome dans chaque série multiplexée du protocole pSCoPE, c’est-à-dire dans chaque série où ces cellules étaient mesurées ensemble. Pour ce protocole, ils ont réparti les cellules au hasard entre les canaux de mesure et utilisé un échantillon de référence. À l’inverse, si chaque condition est traitée dans un lot qui lui est propre, le contraste biologique et le contraste technique coïncident : les mesures seules ne permettent pas de les séparer. Une correction numérique ne remplace pas les comparaisons que le [plan expérimental](../../../../../f7/56/28/7a/article-f756287aae321933d0ca9235/README.md) n’a pas rendues possibles. 〔5, 2, 1〕

## Ajustement et comparaison statistique

Corriger les mesures pour visualiser les profils et ajuster un test pour comparer les conditions sont deux opérations distinctes. Lorsque le plan permet d’estimer séparément leurs effets, le test peut inclure le lot et la condition dans un même modèle. Une étude méthodologique publiée en 2015 dans Biostatistics, consacrée aux données d’expression génique, montre pourquoi cette distinction importe : lorsque les groupes sont inégalement représentés dans les lots, corriger d’abord les mesures en préservant les différences entre groupes, puis les tester sans tenir compte des lots, peut conduire à surestimer la solidité des écarts observés. 〔3, 2〕

## Protéomique en cellule unique

Lorsque plusieurs cellules proviennent du même [échantillon biologique](../../../../../a1/1d/33/02/article-a11d330263a872d05df43943/README.md), elles ne comptent pas comme autant d’échantillons indépendants. Une étude méthodologique de 2021 a montré cette dépendance entre cellules d’un même donneur en [transcriptomique](../../../../../10/ed/0a/45/article-10ed0a4544e5ac9cb08ce223/README.md) unicellulaire. Dans leur banc d’essai publié en 2025 dans Nature Communications, les auteurs ont le plus souvent retenu ComBat ou limma pour l’étape de correction du lot dans les chaînes de protéomique par spectrométrie de masse en acquisition indépendante des données (DIA). Ils ont évalué séparément, au sein de chaque chaîne, le choix du test qui compare l’abondance des [protéines](../../../../../72/5f/4b/42/article-725f4b428c55c3520ec52d19/README.md) entre groupes. L’étude portait sur des échantillons simulés et sur des cellules réelles étudiées avec un protocole d’ajout de protéines. Le classement concernait des chaînes complètes, dont les résultats dépendaient aussi de la normalisation, du traitement des valeurs manquantes et du test. Il ne valide pas à lui seul un test appliqué aux seules valeurs corrigées : si les groupes sont inégalement répartis entre les lots, corriger les mesures en préservant les écarts entre groupes puis les tester sans tenir compte du lot peut donner une confiance excessive dans ces écarts. Une mesure peut manquer lorsque l’abondance de la protéine est proche de la limite de détection ou inférieure à celle-ci. Dans une étude de 2026, omicsGMF a permis de tenir compte des lots connus et des valeurs manquantes dans une même analyse exploratoire, mais ce résultat de visualisation ne valide pas à lui seul un test entre conditions. Ces travaux ne désignent pas de méthode supérieure spécifiquement pour une comparaison entre deux conditions avec peu de cellules par échantillon. 〔6, 4, 2, 3〕

## Sources

1. When no answer is better than a wrong answer: A causal perspective on batch effects · PMC12319767 · 2026-12-29 · 43038b3eba62fb97ca2153ecf7ae94d35a3eb4b312cebf4928bf05627a73b4cf — https://pmc-oa-opendata.s3.amazonaws.com/PMC12319767.1/PMC12319767.1.xml
2. Methods that remove batch effects while retaining group differences may lead to exaggerated confidence in downstream analyses · PMC4679072 · 2026-12-29 · e04645123d488501f0df3224c1c17177e0c7a0f0b9a079902e92ec7ab59d2396 — https://pmc-oa-opendata.s3.amazonaws.com/PMC4679072.1/PMC4679072.1.xml
3. omicsGMF: a multi-tool for dimensionality reduction, batch correction and imputation in bulk- and single-cell proteomics · PMC13381881 · 2026-12-29 · e43fa015aeef9de58f8562fb8ffc4b5d147bcbf29167078cbea4004f42d547a3 — https://pmc-oa-opendata.s3.amazonaws.com/PMC13381881.1/PMC13381881.1.xml
4. Benchmarking informatics workflows for data-independent acquisition single-cell proteomics · PMC12639053 · 2026-12-29 · 0d5647d103549514d40ef7343778ca2cb73ea0e862ffd2e3509aa05b1069791c — https://pmc-oa-opendata.s3.amazonaws.com/PMC12639053.1/PMC12639053.1.xml
5. Exploring functional protein covariation across single cells using nPOP · PMC9756690 · 2026-12-29 · c5940b6aeb33ea341028a507f80f8c629607314f96a6c115eea6b0132aa00ff9 — https://pmc-oa-opendata.s3.amazonaws.com/PMC9756690.1/PMC9756690.1.xml
6. A practical solution to pseudoreplication bias in single-cell studies · PMC7854630 · 2026-12-29 · c47e73f38b7e8c050e19385ad962bf9bcc9d22861e9c2d37d70ff1284df934c7 — https://pmc-oa-opendata.s3.amazonaws.com/PMC7854630.1/PMC7854630.1.xml

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)

- [Variation technique des mesures biologiques](../../../../../extensions/subjects/8e/69/33/a5/subject-8e6933a54066f8e62bdf7a7b/README.md)
