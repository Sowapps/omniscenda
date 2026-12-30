# Approches omiques

[Catalogue](../../../../../README.md) · [Bio-informatique](../../../../../navigation/bio-informatique/README.md) · [Méthodes et ressources](../../../../../navigation/bio-informatique/methodes-et-ressources.md)

Les approches omiques sont des méthodes de [biologie moléculaire](../../../../../82/a8/01/b5/article-82a801b5cbe461db088be176/README.md) qui étudient à grande échelle des ensembles de molécules dans un système biologique, par exemple une [cellule](../../../../../07/6d/35/a9/article-076d35a96c70eaf127425d4d/README.md) ou un [tissu](../../../../../f8/66/d5/be/article-f866d5be004f240ce9f94176/README.md). Elles se distinguent par les molécules qu’elles examinent : la [transcriptomique](../../../../../10/ed/0a/45/article-10ed0a4544e5ac9cb08ce223/README.md) étudie les [ARN](../../../../../79/6b/e6/04/article-796be60418ed22a7d6db8fa0/README.md), la [protéomique](../../../../../8b/87/95/bb/article-8b8795bbfa0aa6f07adc26c0/README.md) les [protéines](../../../../../72/5f/4b/42/article-725f4b428c55c3520ec52d19/README.md) et la métabolomique les métabolites, de petites molécules présentes dans ce système. La génomique, qui porte sur l’[ADN](../../../../../54/9c/66/a0/article-549c66a012cfbe374e15e956/README.md), relève aussi de cette famille. Ces approches ont en commun l’échelle de l’analyse, mais pas nécessairement les instruments utilisés. 〔1, 2, 3〕

## Mesurer l’expression des gènes

Le transcriptome est l’ensemble des ARN présents dans les cellules étudiées. Mesurer l’abondance de nombreux ARN en parallèle permet de comparer l’expression des [gènes](../../../../../c7/c4/64/6e/article-c7c4646ec597ee4642225135/README.md) entre échantillons. Les puces à ADN ont servi à établir de tels profils ; le séquençage des ARN fournit lui aussi des données à grande échelle, ainsi que des informations sur leur séquence. Dans un article paru en 2015 dans BMC Genomics, les auteurs d’EXPath ont montré comment leur base permettait de repérer, chez l’arabette, des gènes dont le profil d’expression varie de façon similaire à celui du gène JAZ10 dans des données de traitements hormonaux. Une telle analyse met en évidence des variations conjointes, sans démontrer qu’un gène en commande un autre. 〔1, 2, 4〕

## Identifier les protéines et leurs interactions

Le [protéome](../../../../../3d/e9/ec/22/article-3de9ec2265d01fd8bc2ead4e/README.md) est l’ensemble des protéines d’une cellule, d’un tissu ou d’un [organisme](../../../../../56/1c/1a/76/article-561c1a76bdc7a4b2e145925a/README.md). Pour identifier les protéines présentes dans un échantillon, une méthode consiste à analyser par spectrométrie de masse des peptides, c’est-à-dire des fragments de protéines. La protéomique s’intéresse aussi aux interactions entre protéines : certaines s’associent en complexes qui participent au fonctionnement de la cellule. Dans les cartes de ces interactions, les associations prédites par calcul ne se confondent pas avec celles qui sont étayées par des expériences. 〔1, 2〕

## Dresser un profil des métabolites

La métabolomique dresse le profil des petites molécules d’un échantillon, par exemple des sucres et des acides aminés. Ces molécules ont des propriétés physiques et chimiques diverses. En métabolomique végétale, on utilise notamment la chromatographie, qui sépare des composés du mélange, couplée à la spectrométrie de masse, ou encore la résonance magnétique nucléaire. La méthode retenue détermine en partie les molécules que l’on peut détecter. Un profil n’est donc pas un inventaire exhaustif du métabolome, et certains signaux détectés ne peuvent pas être attribués à une molécule précise. 〔1, 3, 5〕

## Relier les niveaux d’observation

Une étude multiomique combine des données portant sur plusieurs niveaux moléculaires, par exemple des mesures d’ARN et de métabolites obtenues à partir d’échantillons du même organisme. Les progrès du séquençage et de la spectrométrie de masse ont augmenté le volume des données disponibles. Leur rapprochement demande de contrôler la qualité de chaque jeu de données et de recourir à des méthodes informatiques et statistiques adaptées. La [biologie des systèmes](../../../../../25/93/ec/24/article-2593ec249983e43ee7f890df/README.md) utilise ces données pour construire des modèles du fonctionnement du vivant et soumettre les hypothèses qui en découlent à des expériences. En recherche agronomique, par exemple, le croisement de profils moléculaires aide à étudier les réponses des cultures à des contraintes environnementales. 〔1, 2, 3〕

## Sources

1. Multi-omic data integration and analysis using systems genomics approaches: methods and applications in animal production, health and welfare · PMC4850674 · 2026-12-30 · af4d8ef722754d5375b4fc21c023f6276b4241dc5a588587b1603bd92f01b934 — https://pmc-oa-opendata.s3.amazonaws.com/PMC4850674.1/PMC4850674.1.xml
2. Infrastructures of systems biology that facilitate functional genomic study in rice · PMC6419666 · 2026-12-30 · 2bfa0105b803c1177028c0d035bef22eef5e02f32e4a78fed0ae13312f691f1c — https://pmc-oa-opendata.s3.amazonaws.com/PMC6419666.1/PMC6419666.1.xml
3. Applications of Multi-Omics Technologies for Crop Improvement · PMC8446515 · 2026-12-30 · fe7dda282956658a656d31c492f08ab2ba991a9b7b59cfd104fd39fe46b91847 — https://pmc-oa-opendata.s3.amazonaws.com/PMC8446515.1/PMC8446515.1.xml
4. EXPath: a database of comparative expression analysis inferring metabolic pathways for plants · PMC4331720 · 2026-12-30 · 0223a5e6fb1124c2d60c9d53eed256c7cdba07c23db515bccb27a20d0c9214c9 — https://pmc-oa-opendata.s3.amazonaws.com/PMC4331720.1/PMC4331720.1.xml
5. Metabolomics of cereals under biotic stress: current knowledge and techniques · PMC3632780 · 2026-12-30 · 1ba407c7d921a903d5a19e6d4c884f05d49cdb9322cd53b64429d7f8260efea5 — https://pmc-oa-opendata.s3.amazonaws.com/PMC3632780.1/PMC3632780.1.xml

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
