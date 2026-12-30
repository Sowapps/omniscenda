# Protéomique en cellule unique

[Catalogue](../../../../../README.md) · [Bio-informatique](../../../../../navigation/bio-informatique/README.md) · [Méthodes et ressources](../../../../../navigation/bio-informatique/methodes-et-ressources.md)

La protéomique en cellule unique est la branche de la [protéomique](../../../../../8b/87/95/bb/article-8b8795bbfa0aa6f07adc26c0/README.md) qui étudie les [protéines](../../../../../72/5f/4b/42/article-725f4b428c55c3520ec52d19/README.md) à l’échelle de la [cellule](../../../../../07/6d/35/a9/article-076d35a96c70eaf127425d4d/README.md) individuelle. Parmi les [approches omiques en cellule unique](../../../../../19/8b/13/4f/article-198b134ffd04d8d77ab84bdc/README.md), elle se distingue de la [transcriptomique](../../../../../10/ed/0a/45/article-10ed0a4544e5ac9cb08ce223/README.md), qui mesure les [ARN](../../../../../79/6b/e6/04/article-796be60418ed22a7d6db8fa0/README.md). Selon la méthode, on mesure un ensemble de protéines choisies à l’avance ou l’on cherche à identifier et à quantifier un éventail plus large de protéines. En conservant un profil par cellule plutôt qu’un signal moyen pour tout l’échantillon, on peut étudier la diversité des types et des états cellulaires. 〔1, 2〕

## Mesurer cellule par cellule

En cytométrie en flux à fluorescence, des anticorps munis de marqueurs fluorescents reconnaissent des protéines choisies à l’avance. Lorsqu’une cellule passe devant un laser, l’instrument mesure la lumière émise par les marqueurs. Cette approche permet d’examiner de nombreuses cellules, mais le choix des anticorps détermine quelles protéines peuvent être étudiées. La spectrométrie de masse appliquée aux peptides vise une couverture protéique plus large, avec un débit de cellules généralement moindre. Adapter cette technique aux cellules individuelles a notamment demandé de limiter les pertes de matière pendant la préparation. Présentée dans Genome Biology en 2018, SCoPE-MS combinait des échantillons de cellules individuelles munis de marqueurs distincts pour les analyser ensemble. Un échantillon dit porteur, préparé à partir de plusieurs cellules, fournissait davantage d’ions à fragmenter pour faciliter l’identification des peptides. En 2021, l’équipe de SCoPE2 a rapporté dans la même revue la quantification d’environ 1 000 protéines par cellule et de plus de 3 000 sur l’ensemble des cellules étudiées. Une protéine mesurée dans l’ensemble de l’expérience ne l’est pas nécessairement dans chaque cellule. 〔1, 3, 2〕

## Identifier les protéines

Dans les approches par spectrométrie de masse décrites ici, les protéines sont découpées en peptides, c’est-à-dire en fragments plus courts. L’instrument mesure le rapport entre la masse et la charge des ions issus de ces peptides, puis analyse les fragments qu’ils produisent. Les logiciels peuvent comparer les signaux obtenus à des spectres de référence, mesurés ou prédits à partir de séquences connues. Ils attribuent ensuite les peptides reconnus à des protéines ou à des groupes de protéines. À chaque niveau, des critères de confiance servent à limiter les identifications erronées. Un signal trop faible peut ne pas fournir assez de fragments pour reconnaître le peptide. 〔3, 4〕

## Estimer les abondances

Identifier une protéine revient à déterminer laquelle est détectée ; la quantifier exige en plus un signal exploitable pour estimer son abondance. Sans marquage, cette estimation peut s’appuyer sur l’aire des pics associés aux peptides. Avec un marquage comme celui de SCoPE2, les peptides provenant de plusieurs cellules peuvent être analysés ensemble : la fragmentation libère des ions rapporteurs dont le signal permet d’estimer l’abondance relative dans chaque cellule. Si d’autres peptides sont isolés et fragmentés en même temps que le peptide recherché, leurs signaux peuvent fausser cette estimation. 〔4, 3, 2〕

## Préparer les données à la comparaison

Les abondances estimées forment un tableau qui associe les cellules aux protéines mesurées. Une valeur manquante n’est pas une preuve d’absence : la protéine peut être présente à une abondance proche ou inférieure au seuil de détection. Selon l’analyse, on peut écarter les protéines trop rarement mesurées ou estimer certaines valeurs manquantes, une opération appelée imputation. Une valeur imputée reste une estimation, pas une mesure. La normalisation vise à rendre les signaux comparables. La correction des [effets de lot](../../../../../8c/ac/df/33/article-8cacdf33a2a943cdf7e6668c/README.md) vise, elle, à réduire les écarts systématiques entre séries de mesures, qui pourraient être pris pour des différences biologiques. Une étude publiée en 2025 dans Nature Communications a comparé des combinaisons de ces traitements pour un mode particulier de spectrométrie de masse, l’acquisition indépendante des données. Elle s’est appuyée sur des échantillons simulant des cellules individuelles et sur des échantillons issus de cellules individuelles, auxquels des peptides de référence ont été ajoutés après digestion. Ce cadre ne couvre pas toutes les méthodes de protéomique en cellule unique. 〔4〕

## Interpréter les profils cellulaires

Une fois les mesures préparées, on peut comparer statistiquement l’abondance des protéines entre groupes ou chercher des cellules dont les profils se ressemblent. Examiner si les protéines associées à une même fonction sont surreprésentées parmi celles qui varient aide à formuler une interprétation biologique. Dans leur étude de 2021 publiée dans Genome Biology, les auteurs de SCoPE2 ont observé une variation continue des profils protéiques parmi des cellules de type macrophage obtenues en culture à partir de monocytes de la lignée U-937. Une fois les cellules différenciées, ce gradient a été observé sans traitement supplémentaire visant à les polariser, c’est-à-dire à les orienter vers un état particulier. Des mesures d’ARN menées en parallèle ont également fait apparaître ce gradient dans ce modèle. Une mesure sur un mélange de cellules ne restitue pas cette distribution. Elle garde cependant son intérêt : dans une étude de 2021 sur un modèle de leucémie aiguë myéloïde, publiée dans Nature Communications, les mesures sur des groupes de cellules triées ont servi de référence pour évaluer les différences d’abondance estimées à partir des profils individuels. 〔4, 2, 5〕

## Sources

1. Navigating the Landscape of Cytometry-Based Single-Cell Proteomics: Quantification, Annotation, and Resources · PMC13116774 · 2026-12-29 · 7a782814af9748769305ad4d5ed80f128373f4c518f066a50f0c1d777e53495a — https://pmc-oa-opendata.s3.amazonaws.com/PMC13116774.1/PMC13116774.1.xml
2. Single-cell proteomic and transcriptomic analysis of macrophage heterogeneity using SCoPE2 · PMC7839219 · 2026-12-29 · 8a958e57d45e109219ef3c9aa1dcf8b306f6b500683162b204494ca27050ea1c — https://pmc-oa-opendata.s3.amazonaws.com/PMC7839219.1/PMC7839219.1.xml
3. SCoPE-MS: mass spectrometry of single mammalian cells quantifies proteome heterogeneity during cell differentiation · PMC6196420 · 2026-12-29 · 107a911ef5452c202ffe2d2466da891da1444f4bde9f91758f17bc7c15b5bde4 — https://pmc-oa-opendata.s3.amazonaws.com/PMC6196420.1/PMC6196420.1.xml
4. Benchmarking informatics workflows for data-independent acquisition single-cell proteomics · PMC12639053 · 2026-12-29 · 0d5647d103549514d40ef7343778ca2cb73ea0e862ffd2e3509aa05b1069791c — https://pmc-oa-opendata.s3.amazonaws.com/PMC12639053.1/PMC12639053.1.xml
5. Quantitative single-cell proteomics as a tool to characterize cellular hierarchies · PMC8185083 · 2026-12-29 · fcdbe20d2e157cb9627e31cecb185389fc46a20a8ff30053e9c5fc91ad73236c — https://pmc-oa-opendata.s3.amazonaws.com/PMC8185083.1/PMC8185083.1.xml

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)

- [Approches omiques en cellule unique](../../../../../extensions/subjects/2f/7e/f5/1f/subject-2f7ef51ff3272f266358ee42/README.md)

- [Protéomique](../../../../../extensions/subjects/63/a6/5d/c5/subject-63a65dc5e9b9a866320f5a37/README.md)
