# Analyse de séquences biologiques

[Catalogue](../../../../../README.md) · [Bio-informatique](../../../../../navigation/bio-informatique/README.md) · [Méthodes et ressources](../../../../../navigation/bio-informatique/methodes-et-ressources.md)

L’analyse de séquences biologiques regroupe les méthodes bio-informatiques qui servent à caractériser et à comparer les séquences d’[ADN](../../../../../54/9c/66/a0/article-549c66a012cfbe374e15e956/README.md), d’[ARN](../../../../../79/6b/e6/04/article-796be60418ed22a7d6db8fa0/README.md) et de [protéines](../../../../../72/5f/4b/42/article-725f4b428c55c3520ec52d19/README.md). Une séquence représente l’ordre des nucléotides dans un ADN ou un ARN, ou celui des acides aminés dans une protéine. L’analyse peut porter aussi bien sur une portion de séquence que sur des collections de séquences issues de génomes ou de [protéomes](../../../../../3d/e9/ec/22/article-3de9ec2265d01fd8bc2ead4e/README.md), c’est-à-dire d’ensembles de protéines. 〔1, 2, 3, 4〕

## Aligner les séquences

Un alignement met en correspondance les positions de deux séquences ou plus. Il fait apparaître des positions identiques, des différences et des espaces qui peuvent correspondre à des insertions ou à des délétions. Un alignement global couvre les séquences d’un bout à l’autre ; un alignement local recherche des régions qui se ressemblent sans exiger que le reste des séquences concorde. Un alignement multiple, qui porte sur plus de deux séquences, aide à repérer les positions ou les régions conservées au sein d’un groupe. 〔5, 2, 1, 3〕

## Rechercher dans les banques de données

Pour comparer une séquence à une banque de données, il n’est pas toujours nécessaire d’aligner intégralement chaque séquence de la banque. BLAST, par exemple, repère de courtes correspondances et cherche à les prolonger en alignements locaux. Pour chaque alignement, il fournit une estimation de sa signification statistique. L’article qui présente BLAST+ en 2009 décrit notamment deux outils : blastn compare une séquence de nucléotides à une banque de séquences de nucléotides ; blastx traduit la séquence de départ en séquences d’acides aminés avant de les comparer à une banque de protéines. 〔2, 6〕

## Caractériser et annoter

La comparaison peut servir à annoter une séquence, c’est-à-dire à lui associer des informations sur ses régions ou sur leur fonction possible. Dans la banque Pfam, les responsables construisent pour chaque famille un profil statistique à partir d’un alignement de séquences représentatives. Ce profil sert à rechercher d’autres régions compatibles avec la famille. Lorsqu’une région correspond suffisamment à un profil de domaine de Pfam, cette correspondance peut indiquer la présence du domaine, même si sa fonction reste inconnue. Les responsables de Pfam ajoutent des informations fonctionnelles tirées des publications lorsqu’elles sont disponibles. 〔1, 4〕

## Tenir compte de la structure

Pour certains ARN, l’ordre des nucléotides ne suffit pas à lui seul à mettre en évidence une parenté évolutive : la séquence peut avoir beaucoup changé alors que la disposition des paires de bases, appelée structure secondaire, est restée plus stable. Des méthodes de comparaison combinent donc les ressemblances de séquence et les ressemblances de structure. Une structure similaire ne démontre toutefois pas à elle seule une origine commune : des contraintes comparables peuvent aussi conduire à des structures semblables. 〔3〕

## Sources

1. The EMBL-EBI Job Dispatcher sequence analysis tools framework in 2024 · PMC11223882 · 2027-01-02 · 593b71cf8e08c6b95a32b68a480e2df8bfe30410cf1ed8893ad46bfac0f93216 — https://pmc-oa-opendata.s3.amazonaws.com/PMC11223882.1/PMC11223882.1.xml
2. BLAST+: architecture and applications · PMC2803857 · 2027-01-02 · 2cc1abf8a1c95f58637325da62fdee36e52ac717736d5479a11c10b42af92ac6 — https://pmc-oa-opendata.s3.amazonaws.com/PMC2803857.1/PMC2803857.1.xml
3. LocARNAscan: Incorporating thermodynamic stability in sequence and structure-based RNA homology search · PMC3716875 · 2027-01-02 · a9ebe201d5e8d344c012f968e57c4bd238099696a1ede4dc6e87c7110f50d6e0 — https://pmc-oa-opendata.s3.amazonaws.com/PMC3716875.1/PMC3716875.1.xml
4. The Pfam protein families database: embracing AI/ML · PMC11701544 · 2027-01-02 · 309150237a1c65a0af41455c1755fdafd5caf6a3d7721a1bd0c83d8d0af44514 — https://pmc-oa-opendata.s3.amazonaws.com/PMC11701544.1/PMC11701544.1.xml
5. Sequence alignment - Wikipedia · web-5bad39df47d7625e · 2027-01-02 · e7f1e2af04c1f6909f9e8df42734f3e5e623d6ddfd50243d859704d1b8e927b3 — https://en.wikipedia.org/wiki/Sequence\_alignment
6. SW\#db: GPU-Accelerated Exact Sequence Similarity Database Search · PMC4699916 · 2027-01-02 · a08afcada7973e347cf27a484c80179445b8550decf8089bf8f055ace300c4ea — https://pmc-oa-opendata.s3.amazonaws.com/PMC4699916.1/PMC4699916.1.xml

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
