# Annotation des données biologiques

[Catalogue](../../../../../README.md) · [Bio-informatique](../../../../../navigation/bio-informatique/README.md) · [Méthodes et ressources](../../../../../navigation/bio-informatique/methodes-et-ressources.md)

L’annotation des données biologiques est une démarche de bio-informatique qui consiste à associer à des données des informations sur leur contenu, leur contexte ou leur fonction. Pour une séquence d’ADN, elle peut par exemple indiquer les régions qui correspondent à des gènes, le milieu d’où provient l’échantillon ou l’activité attribuée à une protéine codée par la séquence. Elle s’applique aussi bien à des éléments individuels qu’à des collections de séquences réunies dans des bases de données. 〔1, 2, 3, 4〕

## Structure et fonction

Dans un génome, l’annotation structurale décrit les éléments repérés dans la séquence, par exemple les gènes et les exons qui composent leurs transcrits, c’est-à-dire les molécules d’ARN produites à partir de ces gènes. Elle ne dit pas nécessairement quel est le rôle du produit du gène. Une étude publiée en 2026 dans Frontiers in Cardiovascular Medicine a réanalysé des données de séquençage de l’ARN provenant de tissus cardiaques et musculaires squelettiques humains. Les auteurs ont notamment repéré des exons jusque-là non annotés du gène MAOB. Pour l’un des transcrits, l’analyse de la séquence a permis de prédire une protéine, sans confirmer ni que ce transcrit était traduit ni que la séquence protéique prédite était complète plutôt que partielle. Pour l’annotation fonctionnelle, Gene Ontology propose un vocabulaire structuré qui distingue trois dimensions : la fonction moléculaire, c’est-à-dire l’activité du produit du gène, comme la catalyse d’une réaction ; le processus biologique auquel ce produit participe, comme la division cellulaire ; et le composant cellulaire, qui indique où le produit se trouve ou à quel complexe il appartient. 〔1, 3〕

## Contexte et métadonnées

Les métadonnées de contexte décrivent notamment l’origine des séquences et les conditions de leur obtention. Elles peuvent indiquer le milieu de prélèvement, sa localisation géographique ou la méthode de séquençage. Ces renseignements décrivent l’échantillon ou la production des données, et non le rôle d’un gène. En 2011, le Genomic Standards Consortium présentait MIxS, un standard qui définissait les renseignements minimaux à fournir sur les génomes, les métagénomes et les séquences de marqueurs environnementaux lors de leur dépôt dans des bases publiques et de leur publication. Des compléments propres à certains milieux, comme l’eau ou le sol, étaient facultatifs. Pour échanger des données entre bases, il faut aussi savoir quels champs se correspondent. En 2023, un groupe de travail réunissant des spécialistes des standards de génomique et de biodiversité a établi une correspondance entre les champs de MIxS et ceux de Darwin Core, un standard de description des données de biodiversité. L’extension de Darwin Core permettait d’y intégrer les champs du noyau de MIxS, directement liés aux séquences. Pour les compléments environnementaux, le groupe recommandait plutôt d’utiliser les champs de Darwin Core prévus pour consigner des mesures ou des faits. 〔2, 5〕

## Sources et portée des annotations

Une annotation peut s’appuyer sur un résultat expérimental examiné par des spécialistes ou sur une prédiction informatique. Une prédiction ne constitue pas une confirmation expérimentale, et la présence d’une annotation dans une base ne suffit pas à établir l’origine de la preuve. Dans leur description de MetazSecKB publiée en 2015, les auteurs indiquaient avoir donné la priorité aux annotations de localisation déjà présentes dans UniProtKB et avoir utilisé leurs propres prédictions en l’absence d’une telle annotation. MetazSecKB réunissait alors plus de 4 millions d’entrées de séquences de protéines humaines et animales et permettait de rechercher les protéines par espèce ou par identifiant, entre autres critères. Le choix du vocabulaire détermine aussi ce qu’une annotation permet de lire ou de comparer. Dans une synthèse publiée en 2026 dans Biomedicines, les auteurs soulignent que les bases de fonctions protéiques n’organisent pas toutes l’information de la même façon : Gene Ontology distingue des activités, des processus et des localisations, tandis que KEGG relie notamment les produits de gènes à des cartes de réactions et de processus cellulaires. Les descriptions répondent ainsi à des questions différentes, même lorsqu’elles portent sur le même produit. 〔4, 3〕

## Sources

1. Discovery and annotation of putative genes and novel RNA splice-isoforms in the human heart · PMC13685430 · 2027-01-02 · ad391ae2160d25bfffd5f26a6ef1c8fb33c479068157cc5f171cb135c8d3d9ff — https://pmc-oa-opendata.s3.amazonaws.com/PMC13685430.1/PMC13685430.1.xml
2. The Genomic Standards Consortium · PMC3119656 · 2027-01-02 · da95fd205839cbb31506cbbd4c47fc5081380bece80967ea00887e21848e8681 — https://pmc-oa-opendata.s3.amazonaws.com/PMC3119656.1/PMC3119656.1.xml
3. Function Without Closure: Navigating the Conceptual Diversity of Protein Annotation Databases · PMC13800738 · 2027-01-02 · 8aaea47c02ee7017e0ea528ea915cba082052c0802f865766c946f560f4aebc3 — https://pmc-oa-opendata.s3.amazonaws.com/PMC13800738.1/PMC13800738.1.xml
4. MetazSecKB: the human and animal secretome and subcellular proteome knowledgebase · PMC4529745 · 2027-01-02 · 4e72f5e919c097688682b131d9062b07c486890c2714559b9561a6e40568a6fe — https://pmc-oa-opendata.s3.amazonaws.com/PMC4529745.1/PMC4529745.1.xml
5. Aligning Standards Communities for Omics Biodiversity Data: Sustainable Darwin Core-MIxS Interoperability · PMC10565567 · 2027-01-02 · a5bdc2fe264391d97bae23b6d5b44e01475978a77c3abf3dbf27d4d315c63c1a — https://pmc-oa-opendata.s3.amazonaws.com/PMC10565567.1/PMC10565567.1.xml

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
