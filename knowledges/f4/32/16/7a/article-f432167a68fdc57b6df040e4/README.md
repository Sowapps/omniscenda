# Mesures biologiques à haut débit

[Catalogue](../../../../../README.md) · [Bio-informatique](../../../../../navigation/bio-informatique/README.md) · [Méthodes et ressources](../../../../../navigation/bio-informatique/methodes-et-ressources.md)

Les mesures biologiques à haut débit désignent un ensemble de techniques qui produisent un grand nombre de mesures en peu de temps à partir d’[échantillons biologiques](../../../../../a1/1d/33/02/article-a11d330263a872d05df43943/README.md). Traiter plusieurs échantillons ou [cellules](../../../../../07/6d/35/a9/article-076d35a96c70eaf127425d4d/README.md) en parallèle permet d’en analyser davantage dans un temps donné. Chaque échantillon ou cellule peut aussi livrer de nombreuses caractéristiques, sans que ce nombre suffise à établir le débit. Ces techniques vont du profilage des molécules d’un échantillon à l’imagerie de cellules. En [bio-informatique](../../../../../b3/8a/39/2d/article-b38a392d951beed8620ff46d/README.md), les mesures obtenues servent de données d’entrée pour l’analyse. 〔1, 2, 3, 4〕

## Échelle des mesures

Le nombre de résultats ne se confond pas avec le nombre d’échantillons. Une seule cellule peut fournir un profil d’expression portant sur de nombreux [gènes](../../../../../c7/c4/64/6e/article-c7c4646ec597ee4642225135/README.md). À l’inverse, traiter de nombreuses cellules en parallèle augmente le débit sans nécessairement améliorer la détection dans chacune. Une synthèse publiée en 2023 dans l’International Journal of Molecular Sciences rapporte que, dans une comparaison menée par Wang et ses collègues sur des cellules de carcinome hépatocellulaire, la méthode de séquençage de l’[ARN](../../../../../79/6b/e6/04/article-796be60418ed22a7d6db8fa0/README.md) 10× Genomics, à plus haut débit, était moins sensible que Smart-seq2 pour détecter les gènes faiblement exprimés. 〔1, 4〕

## Des échantillons aux signaux

Les techniques dites omiques dressent des inventaires à grande échelle de différentes familles de molécules. La [transcriptomique](../../../../../10/ed/0a/45/article-10ed0a4544e5ac9cb08ce223/README.md) mesure l’abondance des ARN transcrits à partir des gènes, la [protéomique](../../../../../8b/87/95/bb/article-8b8795bbfa0aa6f07adc26c0/README.md) identifie et quantifie des [protéines](../../../../../72/5f/4b/42/article-725f4b428c55c3520ec52d19/README.md), et la métabolomique étudie les petites molécules qui participent aux réactions du métabolisme ou en résultent. Les mesures ne portent pas toujours sur des molécules : en imagerie cellulaire, un logiciel peut tirer de nombreuses mesures des mêmes images. Dans une étude publiée en 2025 dans Archives of Toxicology, les auteurs ont adapté une méthode d’imagerie à haut débit à un format à débit intermédiaire en passant de plaques de 384 puits à des plaques de 96 puits. À partir d’images de cellules humaines d’ostéosarcome en culture dont certaines structures avaient été marquées par fluorescence, le logiciel a extrait des valeurs pour 1 300 caractéristiques morphologiques. Selon les auteurs, ces résultats soutiennent la poursuite du développement et de la validation de la méthode comme complément aux essais de toxicité existants. 〔3, 2〕

## De la moyenne à la cellule

Dans la recherche médicale, les puces de génotypage ont permis d’étudier à grande échelle les associations entre des variantes du génome et des maladies. En transcriptomique, un autre changement a porté sur la résolution de la mesure : un profil obtenu sur des cellules regroupées renseigne sur leur expression moyenne, tandis que des profils établis cellule par cellule peuvent mettre en évidence des différences entre sous-populations. Dans une étude publiée en 2015 dans Nucleic Acids Research, les auteurs d’une méthode de mesure parallèle des ARN messagers ont ainsi distingué quatre [types cellulaires](../../../../../7d/c2/52/40/article-7dc25240004a5eb3b4913ef0/README.md) dans des blastocystes de souris, des embryons à un stade précoce, autour du moment de leur implantation. 〔5, 4, 1〕

## Analyse et comparaison des données

L’acquisition produit les signaux ; l’analyse informatique en tire des valeurs comparables et cherche à les interpréter. En imagerie, l’étude de 2025 dans Archives of Toxicology a par exemple extrait des mesures des images, puis les a rapportées à celles de cellules témoins pour comparer les conditions d’exposition. Pour rapprocher des jeux de données issus d’études différentes, la synthèse publiée en 2017 dans Genome Biology souligne l’importance de méthodes compatibles : pour le séquençage de l’ARN, elle prend l’exemple de la version du génome de référence, de la description des transcrits et du logiciel de quantification. L’analyse peut aussi réunir plusieurs catégories de mesures, par exemple celles des ARN et des protéines. La synthèse publiée en 2024 dans Biology décrit ces rapprochements comme un moyen de repérer des relations que l’examen séparé des données pourrait manquer. 〔2, 5, 3〕

## Sources

1. SC3-seq: a method for highly parallel and quantitative measurement of single-cell gene expression · PMC4482058 · 2026-12-30 · 1447778152141a816992e1266607638f5dd9dfdacfa92bacae75f815ce8289d2 — https://pmc-oa-opendata.s3.amazonaws.com/PMC4482058.1/PMC4482058.1.xml
2. Smaller scale, same impact: replicating high-throughput phenotypic profiling in a medium-throughput lab for use in chemical risk assessment · PMC12477089 · 2026-12-30 · 41a4476b3ea31856326c7ab05b4674ab9d11bf1085d7c67fde4c8761e32f8ab8 — https://pmc-oa-opendata.s3.amazonaws.com/PMC12477089.1/PMC12477089.1.xml
3. Integrating Molecular Perspectives: Strategies for Comprehensive Multi-Omics Integrative Data Analysis and Machine Learning Applications in Transcriptomics, Proteomics, and Metabolomics · PMC11592251 · 2026-12-30 · 78977dbac2b67c0c0c51179ed8ee2397e20a5b8f66f85a8d552fe9f1511259b4 — https://pmc-oa-opendata.s3.amazonaws.com/PMC11592251.1/PMC11592251.1.xml
4. The Evolution of Single-Cell RNA Sequencing Technology and Application: Progress and Perspectives · PMC9918030 · 2026-12-30 · b369a41cc698f02b1f272ac290de3d1aecd5401a9080cb756bc632c7e6614533 — https://pmc-oa-opendata.s3.amazonaws.com/PMC9918030.1/PMC9918030.1.xml
5. Multi-omics approaches to disease · PMC5418815 · 2026-12-30 · c5db66af743f90b6d68da97b9a98d6025dffe8ddab573702f8a324d4dfb56cea — https://pmc-oa-opendata.s3.amazonaws.com/PMC5418815.1/PMC5418815.1.xml

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)

- [Techniques de mesure biologique](../../../../../extensions/subjects/7d/51/71/9f/subject-7d51719ff6f9550968c6bf1a/README.md) (fiche à venir)
