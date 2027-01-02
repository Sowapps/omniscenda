# Séquençage de l’ARN en cellule unique

[Catalogue](../../../../../README.md) · [Bio-informatique](../../../../../navigation/bio-informatique/README.md) · [Méthodes et ressources](../../../../../navigation/bio-informatique/methodes-et-ressources.md)

Le séquençage de l’[ARN](../../../../../79/6b/e6/04/article-796be60418ed22a7d6db8fa0/README.md) en [cellule](../../../../../07/6d/35/a9/article-076d35a96c70eaf127425d4d/README.md) unique, ou scRNA-seq, est une méthode de [transcriptomique](../../../../../10/ed/0a/45/article-10ed0a4544e5ac9cb08ce223/README.md) qui estime l’expression des [gènes](../../../../../c7/c4/64/6e/article-c7c4646ec597ee4642225135/README.md) à partir des ARN détectés dans chaque cellule. Le séquençage de l’ARN en vrac donne au contraire une mesure agrégée pour l’échantillon. La résolution unicellulaire permet de distinguer, au sein d’un même [tissu](../../../../../f8/66/d5/be/article-f866d5be004f240ce9f94176/README.md), des populations qui se mêlent dans cette mesure d’ensemble. 〔1, 2〕

## De l’échantillon aux lectures

Dans les protocoles sur cellules entières qui utilisent des puits ou des microgouttelettes, le tissu est d’abord dissocié pour mettre les cellules en suspension. Les puits ou les gouttelettes servent ensuite à séparer les cellules. Lors de la préparation de la bibliothèque, les ARN messagers capturés sont copiés en ADN complémentaire, puis ces copies sont amplifiées avant le séquençage. Si un code-barres propre au puits ou à la gouttelette est ajouté lors de la préparation, cette courte séquence permet de retrouver le compartiment d’origine dans les lectures produites par le séquenceur. Le séquençage de l’ARN sur noyaux uniques est une approche voisine : il porte sur les ARN présents dans le [noyau](../../../../../28/45/e0/be/article-2845e0bed96647f473a2539f/README.md) et ne donne donc pas le même profil que l’analyse de la cellule entière. 〔1, 3〕

## Des lectures à la matrice d’expression

Le traitement informatique comprend un contrôle de la qualité des lectures brutes. Si la bibliothèque comporte des codes-barres cellulaires, ils servent à attribuer les lectures à leur compartiment d’origine. La comparaison à une référence permet d’attribuer des lectures à des gènes. Dans les protocoles équipés d’identifiants moléculaires uniques, distincts des codes-barres cellulaires, on regroupe les lectures issues de l’amplification d’une même molécule pour éviter de la compter plusieurs fois. Selon le protocole, le tableau obtenu contient des comptages de lectures ou de molécules détectées, par gène et par profil. À ce stade, un code-barres ne correspond pas nécessairement à une seule cellule : un compartiment peut être vide ou avoir capturé plusieurs cellules. 〔1, 4〕

## Contrôle qualité et normalisation

Le filtrage vise à écarter les profils peu fiables, notamment ceux de cellules endommagées ou de plusieurs cellules capturées ensemble. Un faible nombre de gènes détectés ou une forte proportion de lectures attribuées aux gènes mitochondriaux peuvent signaler un profil dégradé. Ces indicateurs dépendent toutefois du tissu et de l’échantillon. Dans un échantillon de tumeur ovarienne séreuse de haut grade, Hippen et ses coauteurs (2021) ont écarté 88,1 % des profils en excluant ceux dont plus de 10 % des comptages provenaient de gènes mitochondriaux. Un seuil fixe peut ainsi modifier fortement la composition des données analysées, sans que chaque profil écarté corresponde nécessairement à une cellule endommagée. La normalisation rend les profils retenus plus comparables en tenant compte des différences de quantité totale détectée. Elle ne permet pas de retrouver l’expression des gènes dont les ARN n’ont pas été détectés. Une correction distincte peut viser les [effets de lot](../../../../../8c/ac/df/33/article-8cacdf33a2a943cdf7e6668c/README.md), c’est-à-dire les écarts techniques entre séries de mesures. 〔1, 2〕

## Regroupement et identité cellulaire

Pour explorer les profils, on peut sélectionner les gènes dont l’expression varie le plus et résumer l’information en un nombre réduit de dimensions. Ce résumé sert notamment à former des groupes de cellules aux profils similaires. Regrouper les cellules ne revient pas à les identifier : un [algorithme](../../../../../19/f1/45/85/article-19f145857554f60ea0360329/README.md) peut produire des groupes sans que chacun corresponde à un [type cellulaire](../../../../../7d/c2/52/40/article-7dc25240004a5eb3b4913ef0/README.md) distinct. L’annotation consiste à proposer une identité biologique à partir de gènes marqueurs, dont l’expression caractérise le groupe, ou par comparaison avec des profils de référence. Les atlas cellulaires fournissent de tels profils, mais ne répertorient pas nécessairement toutes les identités présentes dans l’échantillon étudié. 〔1〕

## Interprétation biologique

Les profils annotés permettent de poser des questions que la mesure en vrac ne résout pas directement : par exemple, quels gènes changent d’expression entre deux conditions au sein d’une même population cellulaire ? Une autre analyse peut ordonner les cellules selon la variation de leurs profils pour proposer une trajectoire, par exemple de différenciation. La position sur cette trajectoire, appelée pseudotemps, est inférée à partir des données d’expression : ce n’est pas une mesure du temps écoulé pour chaque cellule. 〔4, 1〕

## Sources

1. Current best practices in single‐cell RNA‐seq analysis: a tutorial · PMC6582955 · 2026-12-29 · 7414847ead3b8134ac0e979d8b3423df1446ecb67fa197357e6b5ed733128a4a — https://pmc-oa-opendata.s3.amazonaws.com/PMC6582955.1/PMC6582955.1.xml
2. miQC: An adaptive probabilistic framework for quality control of single-cell RNA-sequencing data · PMC8415599 · 2026-12-29 · e001006e7069fc03eee7ae38a4e024d3ea76ab1ce40c9ffcae32f9267f5ff887 — https://pmc-oa-opendata.s3.amazonaws.com/PMC8415599.1/PMC8415599.1.xml
3. Best practices for the execution, analysis, and data storage of plant single-cell/nucleus transcriptomics · PMC10980355 · 2026-12-29 · 2d9d63ac7e62d43e85688779802df9a9431a6a40106974b7cb798b099f19bd8a — https://pmc-oa-opendata.s3.amazonaws.com/PMC10980355.1/PMC10980355.1.xml
4. A systematic evaluation of single cell RNA-seq analysis pipelines · PMC6789098 · 2026-12-29 · 316ad84c6c94ec840439d3e333c5a5bee58f7fe9819e8396c153c9ad57938b28 — https://pmc-oa-opendata.s3.amazonaws.com/PMC6789098.1/PMC6789098.1.xml

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)

- [Identification des types cellulaires](../../../../../extensions/subjects/35/c1/02/bc/subject-35c102bc4a5ce829ddda2d22/README.md)

- [Séquençage de l’ARN sur noyaux uniques](../../../../../extensions/subjects/3e/4d/a3/3c/subject-3e4da33cfb0e11fe72ea3df2/README.md)

- [Séquençage de l’ARN en vrac](../../../../../extensions/subjects/88/56/02/1b/subject-8856021baf72ecc752cedfb4/README.md)
