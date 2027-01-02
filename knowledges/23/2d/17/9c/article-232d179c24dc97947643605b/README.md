# Séquençage de l’ARN sur noyaux uniques

[Catalogue](../../../../../README.md) · [Bio-informatique](../../../../../navigation/bio-informatique/README.md) · [Méthodes et ressources](../../../../../navigation/bio-informatique/methodes-et-ressources.md)

Le séquençage de l’[ARN](../../../../../79/6b/e6/04/article-796be60418ed22a7d6db8fa0/README.md) sur noyaux uniques (snRNA-seq) regroupe des méthodes de [transcriptomique](../../../../../10/ed/0a/45/article-10ed0a4544e5ac9cb08ce223/README.md), c’est-à-dire d’étude des ARN produits par l’expression des [gènes](../../../../../c7/c4/64/6e/article-c7c4646ec597ee4642225135/README.md). Chaque profil est établi à partir d’un [noyau](../../../../../28/45/e0/be/article-2845e0bed96647f473a2539f/README.md) isolé, et non d’une [cellule](../../../../../07/6d/35/a9/article-076d35a96c70eaf127425d4d/README.md) entière. Il renseigne surtout sur les ARN du noyau. La comparaison de ces profils permet de distinguer des populations cellulaires au sein d’un [tissu](../../../../../f8/66/d5/be/article-f866d5be004f240ce9f94176/README.md). 〔1, 2〕

## Du noyau au profil d’expression

Les noyaux sont séparés du tissu sans qu’il soit nécessaire de récupérer les cellules intactes. Les ARN recueillis sont copiés sous forme d’ADN complémentaire, qui est séquencé. Dans les méthodes à gouttelettes, de courtes séquences servant de codes-barres permettent de regrouper les lectures par noyau analysé, même si elles sont séquencées ensemble. Ce regroupement ne garantit pas que tous les ARN associés au profil proviennent du noyau : des ARN libres dans la préparation peuvent aussi être captés. Les lectures sont ensuite comparées à un génome de référence pour établir un profil d’expression des gènes par noyau. Là où un séquençage global du tissu donne un signal moyen, ces profils font apparaître des différences entre populations cellulaires. 〔3, 4, 2, 1〕

## ARN détectés et limites de mesure

Le noyau contient notamment des ARN en cours de maturation. Les données nucléaires comportent donc des lectures correspondant à des introns, des segments qui peuvent être retirés de l’ARN lors de sa maturation. Dans une étude publiée en 2018 dans PLoS ONE sur le cortex visuel primaire de la souris, la prise en compte de ces lectures a aidé à distinguer des types de neurones proches, même si les chercheurs ont détecté moins de gènes par noyau que par cellule entière. Les ARN situés dans le cytoplasme sont mal représentés dans un profil nucléaire. La capture n’est pas exhaustive dans le noyau non plus : selon la méthode, elle cible les ARN munis d’une queue poly(A), une suite d’adénines, ou s’étend aussi à des ARN qui en sont dépourvus. 〔2, 4〕

## Échantillons et usages

L’analyse des noyaux donne accès à des échantillons congelés et à des tissus dont il est difficile de séparer les cellules intactes. Dans le cerveau, la dissociation peut par exemple endommager les neurones. Une étude publiée en 2017 dans Scientific Reports a utilisé des noyaux de cortex somatosensoriel congelé de souris pour distinguer des sous-types de neurones excitateurs. À une autre échelle, l’étude présentant la méthode à gouttelettes snHH-seq dans Advanced Science a analysé plus de 730 000 noyaux issus d’échantillons tumoraux congelés provenant de 32 patients atteints de différents types de tumeurs. Le nombre de profils ne garantit toutefois pas que les proportions observées reflètent celles du tissu : dans une comparaison publiée en 2026 dans Cell Reports Methods sur le cortex de souris, les proportions des [types cellulaires](../../../../../7d/c2/52/40/article-7dc25240004a5eb3b4913ef0/README.md) retrouvés variaient selon le mode d’isolement des noyaux. 〔3, 5, 4〕

## Sources

1. Single cell and single nucleus RNA sequencing in liver tissues: applications and prospects in model and non-model organisms · PMC13160493 · 2026-12-30 · 6ed4277bb555c25d24104eb20898c9198290363fb88eeb1b03e98f27b97b4b54 — https://pmc-oa-opendata.s3.amazonaws.com/PMC13160493.1/PMC13160493.1.xml
2. Single-nucleus and single-cell transcriptomes compared in matched cortical cell types · PMC6306246 · 2026-12-30 · ff2db8ff9c4b0265457fc0a8f7e78d434a84a63caa8982794b5c163d43209802 — https://pmc-oa-opendata.s3.amazonaws.com/PMC6306246.1/PMC6306246.1.xml
3. Comparative analysis of nuclei isolation methods for brain single-nucleus RNA sequencing · PMC13030979 · 2026-12-30 · 4ba2bfeb0b02823bb342bc6b6b86901e7529aee8c1b241a9416edd4d0f1ddb21 — https://pmc-oa-opendata.s3.amazonaws.com/PMC13030979.1/PMC13030979.1.xml
4. Pan‐Cancer Single‐Nucleus Total RNA Sequencing Using snHH‐Seq · PMC10837386 · 2026-12-30 · ee978938ffc33a4017842664b0944f0c576d3638fe964ee1347802e858d7542c — https://pmc-oa-opendata.s3.amazonaws.com/PMC10837386.1/PMC10837386.1.xml
5. A comparative strategy for single-nucleus and single-cell transcriptomes confirms accuracy in predicted cell-type expression from nuclear RNA · PMC5519641 · 2026-12-30 · 9bb2091ea68252604f6934d6ff369a0455945410c854bc546199f440325bbab0 — https://pmc-oa-opendata.s3.amazonaws.com/PMC5519641.1/PMC5519641.1.xml

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)

- [Noyau cellulaire](../../../../../extensions/subjects/9f/90/da/f8/subject-9f90daf8a40c85bb891c5414/README.md) (fiche à venir)
