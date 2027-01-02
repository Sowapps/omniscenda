# Séquençage de l’ARN en vrac

[Catalogue](../../../../../README.md) · [Bio-informatique](../../../../../navigation/bio-informatique/README.md) · [Méthodes et ressources](../../../../../navigation/bio-informatique/methodes-et-ressources.md)

Le séquençage de l’ARN en vrac (bulk RNA-seq) est une méthode de [transcriptomique](../../../../../10/ed/0a/45/article-10ed0a4544e5ac9cb08ce223/README.md), c’est-à-dire d’étude des [ARN](../../../../../79/6b/e6/04/article-796be60418ed22a7d6db8fa0/README.md) présents dans un [échantillon biologique](../../../../1d/33/02/article-a11d330263a872d05df43943/README.md). Il sert à estimer l’abondance des transcrits, les molécules d’ARN issues de la transcription des [gènes](../../../../../c7/c4/64/6e/article-c7c4646ec597ee4642225135/README.md). L’échantillon est l’unité de mesure : le résultat décrit l’ensemble des ARN analysés, sans indiquer de quelle [cellule](../../../../../07/6d/35/a9/article-076d35a96c70eaf127425d4d/README.md) provient chaque transcrit. 〔1, 2, 3〕

## Des lectures à l’abondance

Le séquençage produit des lectures, c’est-à-dire des suites de lettres qui représentent les séquences lues. Lorsqu’une séquence génomique de référence est disponible, on peut y repérer l’origine des lectures pour estimer l’abondance des ARN. En l’absence d’un génome de référence, on peut d’abord assembler les lectures pour reconstituer des séquences du transcriptome. La mesure peut porter sur un gène dans son ensemble ou sur ses différentes formes d’ARN, appelées isoformes. Des isoformes qui partagent les mêmes régions de séquence peuvent être difficiles à distinguer : une lecture issue d’une telle région ne suffit pas à les départager. 〔1, 2〕

## Comparaison entre échantillons

L’analyse d’expression différentielle cherche à déterminer quels gènes présentent des abondances différentes entre des groupes d’échantillons. Les nombres bruts de lectures ne sont pas directement comparables : un échantillon séquencé plus en profondeur fournit davantage de lectures. La normalisation ajuste les mesures pour tenir compte de cette différence. L’analyse statistique doit aussi tenir compte de la variabilité entre échantillons biologiques d’un même groupe. Comme de nombreux gènes sont examinés à la fois, les résultats des tests sont ajustés pour limiter la proportion attendue de faux positifs parmi les différences retenues. 〔1, 2〕

## Un signal collectif

Dans un [tissu](../../../../../f8/66/d5/be/article-f866d5be004f240ce9f94176/README.md) qui réunit plusieurs [types cellulaires](../../../../../7d/c2/52/40/article-7dc25240004a5eb3b4913ef0/README.md), une différence d’expression entre deux échantillons peut refléter un changement de la proportion de ces types, et pas nécessairement un changement d’expression au sein des cellules d’un même type. La déconvolution cherche à estimer ces proportions par calcul, parfois à l’aide de profils de référence obtenus par séquençage de l’ARN à l’échelle de la cellule individuelle. Ces estimations ne sont pas des mesures cellule par cellule. Dans leur comparaison des méthodes de déconvolution publiée en 2020 dans Nature Communications, Avila Cobos et ses collègues ont constaté que les estimations étaient moins bonnes lorsque les profils de référence omettaient des types cellulaires présents dans les mélanges simulés. Le séquençage à l’échelle de la cellule individuelle, lui, permet d’étudier les différences d’expression au sein de groupes de cellules de même identité. 〔3, 4〕

## Lectures courtes et longues

Le séquençage de l’ARN en vrac peut produire des lectures courtes ou longues. Selon la méthode, on lit l’ARN lui-même ou une copie appelée ADN complémentaire. Dans une étude publiée en 2024 dans Nature Methods, le consortium LRGASP a évalué la quantification des transcrits sur des échantillons humains. Le volet consacré à la reconstruction de transcrits sans référence de bonne qualité comprenait notamment un échantillon de sang de lamantin. Parmi les jeux de lectures longues comparés, ceux dont les lectures étaient plus longues et plus fidèles à la séquence ont permis de reconstruire les transcrits plus précisément que ceux qui offraient une profondeur de séquençage accrue. Pour la quantification, le consortium a observé qu’une profondeur accrue, c’est-à-dire un plus grand nombre de lectures, améliorait la précision des estimations d’abondance. Reconstituer la séquence d’un transcrit et estimer son abondance sont donc deux objectifs distincts. 〔5〕

## Sources

1. A survey of best practices for RNA-seq data analysis · PMC4728800 · 2026-12-30 · aaef1e337bedb5e1409f6ef1a1c529940b8b1eba2d889a7cd72084e36ba1e2e7 — https://pmc-oa-opendata.s3.amazonaws.com/PMC4728800.1/PMC4728800.1.xml
2. Comparison of software packages for detecting differential expression in RNA-seq studies · PMC4293378 · 2026-12-30 · 263c6e907aa35c89e04b245e4654dd9c106e1427331c666a0acaa43dda447b0b — https://pmc-oa-opendata.s3.amazonaws.com/PMC4293378.1/PMC4293378.1.xml
3. Benchmarking of cell type deconvolution pipelines for transcriptomics data · PMC7648640 · 2026-12-30 · 8fbc7af2f22fd19f3a30b6f80a4a87e529bddffbefb7d5a6b107a3241844ac99 — https://pmc-oa-opendata.s3.amazonaws.com/PMC7648640.1/PMC7648640.1.xml
4. Current best practices in single‐cell RNA‐seq analysis: a tutorial · PMC6582955 · 2026-12-30 · 7414847ead3b8134ac0e979d8b3423df1446ecb67fa197357e6b5ed733128a4a — https://pmc-oa-opendata.s3.amazonaws.com/PMC6582955.1/PMC6582955.1.xml
5. Systematic assessment of long-read RNA-seq methods for transcript identification and quantification · PMC11543605 · 2026-12-30 · 9b8af56bb096d9e8ff6ac2e7da2e243141f48574c89c85011d554c80c4557b6e — https://pmc-oa-opendata.s3.amazonaws.com/PMC11543605.1/PMC11543605.1.xml

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)

- [Méthodes de transcriptomique](../../../../../extensions/subjects/a0/a9/d9/91/subject-a0a9d991a61898070541c1ff/README.md) (fiche à venir)

- [Séquençage de l’ARN en cellule unique](../../../../../extensions/subjects/b8/0f/8a/e9/subject-b80f8ae9a5d44cd8996081b3/README.md)
