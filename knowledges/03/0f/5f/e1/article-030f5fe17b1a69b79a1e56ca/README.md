# Analyse informatique des données unicellulaires

[Catalogue](../../../../../README.md) · [Bio-informatique](../../../../../navigation/bio-informatique/README.md) · [Méthodes et ressources](../../../../../navigation/bio-informatique/methodes-et-ressources.md)

L’analyse informatique des données unicellulaires regroupe les méthodes bio-informatiques et statistiques qui étudient des mesures biologiques obtenues à l’échelle de [cellules](../../../../../07/6d/35/a9/article-076d35a96c70eaf127425d4d/README.md) individuelles. Dans le cas du séquençage de l’[ARN](../../../../../79/6b/e6/04/article-796be60418ed22a7d6db8fa0/README.md) unicellulaire, chaque cellule est décrite par un profil d’expression, établi à partir des ARN détectés pour les différents [gènes](../../../../../c7/c4/64/6e/article-c7c4646ec597ee4642225135/README.md). Contrairement à une mesure globale qui combine les signaux de plusieurs cellules, ces profils permettent d’étudier la diversité des cellules d’un même échantillon. Ils peuvent servir à repérer des groupes de cellules, à comparer leur expression génétique ou à proposer des trajectoires entre états cellulaires. 〔1, 2, 3, 4〕

## Des mesures aux profils

L’acquisition produit les mesures ; le traitement informatique les organise pour rendre les profils comparables. Pour le séquençage de l’ARN, les fragments lus servent à établir un tableau de comptages par gène et par cellule. Le contrôle qualité cherche à écarter les profils peu fiables, sans éliminer par erreur des cellules dont le profil est inhabituel pour des raisons biologiques. La normalisation ajuste les comptages pour les rendre plus comparables d’une cellule à l’autre. Elle ne permet pas de retrouver l’expression de gènes dont l’ARN n’a pas été détecté faute d’un échantillonnage suffisant. Des écarts entre lots de mesures peuvent subsister et être pris à tort pour des différences biologiques. Pour en tenir compte, certains modèles statistiques incluent le lot de mesure comme facteur technique. 〔2, 1, 3〕

## Types et états cellulaires

La réduction de dimension résume un grand nombre de mesures en un ensemble plus restreint de variables. Ces résumés peuvent servir à regrouper les cellules dont les profils se ressemblent. Comparer les profils à une référence aide ensuite à attribuer un [type cellulaire](../../../../../7d/c2/52/40/article-7dc25240004a5eb3b4913ef0/README.md) aux groupes ou aux cellules. Dans leur étude publiée en 2018 dans Nature Communications, Megan Crow et ses collègues ont utilisé MetaNeighbor pour comparer des jeux de données cérébrales. Ils ont retrouvé d’un jeu de données à l’autre la distinction entre neurones et cellules non neuronales, évaluée dans huit études, ainsi que celle entre neurones excitateurs et inhibiteurs dans le cortex. Les auteurs soulignent toutefois que les études ne distinguent pas toujours les types cellulaires avec le même degré de détail. L’inférence de trajectoire cherche à ordonner les profils le long de transitions possibles, par exemple lors d’une différenciation. Certaines méthodes s’appuient sur un regroupement préalable des cellules. L’ordre est déduit des ressemblances entre profils : il ne constitue pas un suivi direct de chaque cellule dans le temps. 〔1, 2, 3〕

## Comparaisons statistiques

L’analyse d’expression différentielle cherche à déterminer quels gènes présentent des niveaux d’expression différents entre les groupes comparés. Lorsqu’on compare l’expression d’un même type cellulaire entre conditions, les mesures portent sur les cellules, mais celles d’un même donneur ne sont pas indépendantes. Dans leur étude publiée en 2021 dans Nature Communications, Zimmerman, Espeland et Langefeld ont montré que traiter ces cellules comme indépendantes augmentait le nombre de différences détectées à tort dans les tests évalués. Pour tenir compte de cette dépendance, on peut regrouper les mesures par donneur et par type cellulaire avant la comparaison, ou conserver les mesures individuelles et employer un modèle statistique qui représente explicitement le lien entre cellules d’un même donneur. Dans les simulations de cette étude, l’agrégation détectait un peu moins bien les différences réelles que les modèles mixtes lorsque les donneurs fournissaient des nombres similaires de cellules. L’écart se creusait quand ces nombres devenaient plus inégaux. 〔2, 5〕

## Combinaison des mesures moléculaires

L’analyse ne se limite pas à l’ARN. Selon une synthèse publiée en 2022 dans Frontiers in Cell and Developmental Biology, les premières techniques combinant plusieurs catégories de mesures moléculaires dans une même cellule ont été publiées en 2014. Les techniques dites multiomiques peuvent, par exemple, associer les mesures d’expression des gènes à celles de l’accessibilité de la chromatine, c’est-à-dire du degré auquel certaines régions de l’[ADN](../../../../../54/9c/66/a0/article-549c66a012cfbe374e15e956/README.md) sont accessibles. Mettre ces mesures en relation permet d’étudier comment les variations de l’expression accompagnent celles de l’accessibilité de l’ADN, notamment au cours du développement. La finesse de cette comparaison dépend de ce que la technique détecte effectivement dans chaque cellule ou [noyau](../../../../../28/45/e0/be/article-2845e0bed96647f473a2539f/README.md). 〔4〕

## Sources

1. Current best practices in single‐cell RNA‐seq analysis: a tutorial · PMC6582955 · 2026-12-30 · 7414847ead3b8134ac0e979d8b3423df1446ecb67fa197357e6b5ed733128a4a — https://pmc-oa-opendata.s3.amazonaws.com/PMC6582955.1/PMC6582955.1.xml
2. A systematic evaluation of single cell RNA-seq analysis pipelines · PMC6789098 · 2026-12-30 · 316ad84c6c94ec840439d3e333c5a5bee58f7fe9819e8396c153c9ad57938b28 — https://pmc-oa-opendata.s3.amazonaws.com/PMC6789098.1/PMC6789098.1.xml
3. Characterizing the replicability of cell types defined by single cell RNA-sequencing data using MetaNeighbor · PMC5830442 · 2026-12-30 · ca5244f552a61c6bc14634a867cf6fa67949a1c88fec67240ef36ec982063f17 — https://pmc-oa-opendata.s3.amazonaws.com/PMC5830442.1/PMC5830442.1.xml
4. Single-Cell Multiomics Techniques: From Conception to Applications · PMC8979110 · 2026-12-30 · c869585dc2b7d6af2a4cdee7afa8fe6c428dd381714f5d980f0a6a5d17ea1db6 — https://pmc-oa-opendata.s3.amazonaws.com/PMC8979110.1/PMC8979110.1.xml
5. A practical solution to pseudoreplication bias in single-cell studies · PMC7854630 · 2026-12-30 · c47e73f38b7e8c050e19385ad962bf9bcc9d22861e9c2d37d70ff1284df934c7 — https://pmc-oa-opendata.s3.amazonaws.com/PMC7854630.1/PMC7854630.1.xml

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)

- [Mesures biologiques à l’échelle unicellulaire](../../../../../extensions/subjects/10/58/5b/91/subject-10585b910663862b63087342/README.md) (fiche à venir)
