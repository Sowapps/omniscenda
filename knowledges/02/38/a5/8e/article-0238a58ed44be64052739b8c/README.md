# Identification des types cellulaires

[Catalogue](../../../../../README.md) · [Bio-informatique](../../../../../navigation/bio-informatique/README.md) · [Méthodes et ressources](../../../../../navigation/bio-informatique/methodes-et-ressources.md)

En [bio-informatique](../../../../../b3/8a/39/2d/article-b38a392d951beed8620ff46d/README.md), l’identification des types cellulaires consiste à attribuer une identité biologique à des [cellules](../../../../../07/6d/35/a9/article-076d35a96c70eaf127425d4d/README.md), une à une ou par groupes, à partir de leurs profils moléculaires. C’est une tâche d’annotation, non une méthode unique. Elle sert notamment à décrire la composition cellulaire d’un [tissu](../../../../../f8/66/d5/be/article-f866d5be004f240ce9f94176/README.md). Elle peut s’appuyer sur les quantités d’[ARN](../../../../../79/6b/e6/04/article-796be60418ed22a7d6db8fa0/README.md) mesurées dans chaque cellule, mais aussi sur d’autres indices, comme l’accessibilité de la chromatine, qui indique quelles régions de l’[ADN](../../../../../54/9c/66/a0/article-549c66a012cfbe374e15e956/README.md) sont plus ou moins exposées. L’identité peut être proposée à partir de marqueurs connus ou transférée depuis des profils déjà annotés. 〔1, 2, 3, 4〕

## Identification à partir des marqueurs

Sans jeu de profils déjà annoté, on peut chercher des [gènes](../../../../../c7/c4/64/6e/article-c7c4646ec597ee4642225135/README.md) marqueurs, c’est-à-dire des gènes dont l’expression est caractéristique d’un [type cellulaire](../../../../../7d/c2/52/40/article-7dc25240004a5eb3b4913ef0/README.md) dans le contexte étudié. Une démarche consiste à regrouper les cellules dont les profils se ressemblent, à repérer les gènes qui distinguent chaque groupe, puis à confronter ces indices aux marqueurs connus. Le regroupement ne fournit pas, à lui seul, une identité biologique. Comme un même marqueur peut être partagé par plusieurs types, la concordance de plusieurs indices aide à les départager. On peut aussi utiliser des marqueurs pour proposer une identité cellule par cellule, sans attribuer d’emblée la même étiquette à tout un groupe. 〔5, 1〕

## Transfert depuis une référence annotée

Le transfert d’annotations repose sur des profils auxquels une étiquette de type cellulaire a déjà été attribuée. Une méthode peut comparer directement le profil d’une cellule à ceux de la référence ou apprendre, à partir de ces exemples, à associer des profils à des étiquettes. Un atlas cellulaire, qui rassemble des profils de différents types ou états, peut servir de référence si ses profils sont annotés et adaptés aux cellules étudiées. Une référence ne couvre pas nécessairement tous les types présents dans le nouvel échantillon : un type absent de la référence peut déjà être connu par ailleurs. Les noms peuvent aussi varier d’une référence à l’autre. Une [ontologie cellulaire](../../../../../7b/94/35/d6/article-7b9435d6fd712fda68344430/README.md), qui organise les catégories et leurs relations, aide à situer une étiquette précise dans une catégorie plus large, sans établir à elle seule l’identité de la cellule. 〔3, 2, 5〕

## Évaluation et identités indéterminées

Pour apprécier une attribution, on peut confronter l’étiquette proposée au profil des marqueurs et examiner les résultats par type cellulaire, plutôt que de s’en tenir à un score global. Dans l’étude « Adjustments to the reference dataset design improve cell type label transfer », publiée en 2023 dans Frontiers in Bioinformatics, des méthodes de transfert aux performances globales proches ont donné des résultats différents pour certaines populations de cellules mononucléées du sang périphérique. Dans ces essais, où la référence couvrait tous les types étudiés, un score de confiance élevé ne garantissait pas que l’étiquette prédite concorde avec l’annotation utilisée pour l’évaluation. Si aucun rapprochement n’est suffisamment étayé, l’identité peut rester indéterminée. La méthode mtANN, présentée en 2023 dans PLOS Computational Biology, laisse ainsi certaines cellules sans étiquette lorsque ses prédictions sont trop incertaines, sans établir que ces cellules appartiennent à un type jusque-là inconnu. 〔1, 3, 2〕

## Types et états cellulaires

Une différence entre profils moléculaires ne signale pas nécessairement un type distinct. Au cours de la différenciation, par exemple, les cellules peuvent passer par des états intermédiaires qui s’inscrivent dans un continuum plutôt que dans des catégories nettement séparées. La synthèse publiée en 2020 dans Genome Biology souligne que le niveau de détail pertinent dépend de la question posée et des données disponibles. Une annotation peut donc distinguer de grandes catégories cellulaires sans que les données permettent de délimiter avec la même netteté leurs sous-types ou leurs états intermédiaires. 〔5〕

## Sources

1. A self-training interpretable cell type annotation framework using specific marker gene · PMC11488977 · 2026-12-30 · 09ca3eb6be78a55667925590f1b25efa87eae0023e5ede6cf6cb90add80ce4aa — https://pmc-oa-opendata.s3.amazonaws.com/PMC11488977.1/PMC11488977.1.xml
2. Cell-type annotation with accurate unseen cell-type identification using multiple references · PMC10335708 · 2026-12-30 · 28b414d5f1bebf6001ee3fdcd50f2f525df7aca56d9db740fa6a0703f5890711 — https://pmc-oa-opendata.s3.amazonaws.com/PMC10335708.1/PMC10335708.1.xml
3. Adjustments to the reference dataset design improve cell type label transfer · PMC10114588 · 2026-12-30 · d68505e70253f291ec45c34fd4583f4d42da727e0f005634519734a9b078e4d0 — https://pmc-oa-opendata.s3.amazonaws.com/PMC10114588.1/PMC10114588.1.xml
4. scATAnno: Automated Cell Type Annotation for Single-cell ATAC-seq Data · PMC13568823 · 2026-12-30 · 50076735309b8df0b2fc9abd15a90385cc92ec414893e72c99d80c10d35afd8b — https://pmc-oa-opendata.s3.amazonaws.com/PMC13568823.1/PMC13568823.1.xml
5. Eleven grand challenges in single-cell data science · PMC7007675 · 2026-12-30 · 2877732c97c12c326974dd139151d79b0d85610c4638bb9fb906862746daa3b0 — https://pmc-oa-opendata.s3.amazonaws.com/PMC7007675.1/PMC7007675.1.xml

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)

- [Marqueurs moléculaires des types cellulaires](../../../../../extensions/subjects/31/89/af/9f/subject-3189af9fbda4e82a9d94a7db/README.md) (fiche à venir)

- [Ontologies cellulaires](../../../../../extensions/subjects/b7/91/2c/38/subject-b7912c38a47f830eb3674c33/README.md) (fiche à venir)

- [Profils moléculaires cellulaires](../../../../../extensions/subjects/c2/ea/43/e2/subject-c2ea43e29eeb08427dd74eee/README.md) (fiche à venir)

- [Annotation bio-informatique](../../../../../extensions/subjects/f1/5b/bf/35/subject-f15bbf35fed9a4c2640b2671/README.md) (fiche à venir)
