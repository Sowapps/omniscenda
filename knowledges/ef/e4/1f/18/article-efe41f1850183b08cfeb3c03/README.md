# Profils moléculaires cellulaires

[Catalogue](../../../../../README.md) · [Bio-informatique](../../../../../navigation/bio-informatique/README.md) · [Méthodes et ressources](../../../../../navigation/bio-informatique/methodes-et-ressources.md)

En [biologie cellulaire](../../../../../50/58/27/1c/article-5058271c31e85eca2ca6283d/README.md), les profils moléculaires cellulaires sont des ensembles de mesures qui renseignent, selon la méthode, sur l’identité, l’abondance ou les modifications chimiques des molécules observées. Un profil peut porter sur un échantillon de [cellules](../../../../../07/6d/35/a9/article-076d35a96c70eaf127425d4d/README.md) analysées ensemble ou sur une cellule individuelle. Dans le premier cas, le signal global peut masquer des différences entre cellules ; dans le second, les profils permettent de rechercher ces différences au sein d’un même échantillon. 〔1, 2, 3〕

## Molécules étudiées

Un profil génomique peut renseigner sur le nombre de copies de certaines régions de l’[ADN](../../../../../54/9c/66/a0/article-549c66a012cfbe374e15e956/README.md). Un profil épigénomique peut renseigner sur la méthylation, une modification chimique de l’ADN qui ne change pas sa séquence. Un profil [transcriptomique](../../../../../10/ed/0a/45/article-10ed0a4544e5ac9cb08ce223/README.md) renseigne sur les [ARN](../../../../../79/6b/e6/04/article-796be60418ed22a7d6db8fa0/README.md) produits par les cellules ; un profil [protéomique](../../../../../8b/87/95/bb/article-8b8795bbfa0aa6f07adc26c0/README.md), sur leurs [protéines](../../../../../72/5f/4b/42/article-725f4b428c55c3520ec52d19/README.md) ; un profil métabolomique, sur de petites molécules, les métabolites, qui reflètent leur activité biochimique. Ces mesures décrivent des aspects complémentaires de la cellule : l’abondance d’un ARN messager ne correspond pas nécessairement à celle de la protéine dont il porte les instructions. Les approches dites multiomiques peuvent réunir plusieurs catégories de mesures dans une même cellule. La méthode CITE-seq, par exemple, associe le séquençage des ARN messagers à la mesure de protéines sélectionnées, reconnues par des anticorps munis d’étiquettes moléculaires. 〔1, 3, 2〕

## Signaux et abondances

Dans un tableau de comptages issu du séquençage des ARN messagers, une valeur non nulle indique que des molécules correspondant au [gène](../../../../../c7/c4/64/6e/article-c7c4646ec597ee4642225135/README.md) ont été captées et comptées. Le nombre obtenu n’est pas pour autant le nombre total de molécules présentes dans la cellule : même deux cellules identiques peuvent donner des comptages différents selon la quantité de matériel captée et séquencée. Une normalisation, c’est-à-dire un ajustement des valeurs, peut servir à comparer les abondances relatives entre cellules. Dans un profil métabolomique obtenu par imagerie de spectrométrie de masse, le signal mesuré est celui d’ions ; il faut distinguer la détection du signal de l’identification de la molécule qui l’a produit. Des molécules de même masse mais de structure différente peuvent rester indiscernables sans analyse complémentaire. 〔4, 3〕

## Molécules non mesurées ou non détectées

Une molécule peut manquer au profil parce que la méthode ne la recherche pas. Dans une analyse par anticorps, par exemple, seules les protéines visées par les anticorps du test peuvent être mesurées de cette façon. Une molécule peut aussi relever du périmètre de l’analyse sans avoir produit de signal détectable. Ainsi, un comptage nul lors du séquençage des ARN peut résulter du fait qu’aucun exemplaire de l’ARN n’a été capté et séquencé. Le fait qu’une molécule n’ait pas été recherchée ou que son comptage soit nul ne prouve pas qu’elle soit absente de la cellule. 〔2, 4〕

## Comparaison des cellules

Les profils individuels servent à repérer des populations rares et à distinguer des types ou des états cellulaires que l’analyse d’un échantillon en bloc peut masquer. L’identification d’un groupe repose notamment sur des marqueurs, c’est-à-dire des ARN ou des protéines dont l’abondance aide à reconnaître les cellules. Dans une étude publiée en 2021 dans Nature Medicine, les chercheurs ont regroupé des cellules du sang périphérique prélevées dans le cadre d’une étude sur la COVID-19 menée dans des centres britanniques. Ils ont attribué une identité aux groupes à partir d’ARN marqueurs connus, en s’appuyant aussi sur des protéines de surface. Dans cet exemple, les groupes sont issus de la comparaison des profils ; leur identité biologique est ensuite interprétée à l’aide des marqueurs. 〔1, 5〕

## Sources

1. Advances in single-cell omics and multiomics for high-resolution molecular profiling · PMC10984936 · 2026-12-30 · 42606587a67269c99b048cb12fa7d0071a545eb661670bd2d233fd70505d3437 — https://pmc-oa-opendata.s3.amazonaws.com/PMC10984936.1/PMC10984936.1.xml
2. Key Considerations on CITE‐Seq for Single‐Cell Multiomics · PMC12645808 · 2026-12-30 · a2a12847599946eeacb964b28b1d8a02b9a442399bac4eb552ae2c77376dafba — https://pmc-oa-opendata.s3.amazonaws.com/PMC12645808.1/PMC12645808.1.xml
3. HT SpaceM enables high-throughput mapping of metabolic diversity at the single-cell level · PMC12853170 · 2026-12-30 · 1185fdd453c99239b51f6b05bf8f7a48249cad05db9deedc49df051cf080417a — https://pmc-oa-opendata.s3.amazonaws.com/PMC12853170.1/PMC12853170.1.xml
4. Current best practices in single‐cell RNA‐seq analysis: a tutorial · PMC6582955 · 2026-12-30 · 7414847ead3b8134ac0e979d8b3423df1446ecb67fa197357e6b5ed733128a4a — https://pmc-oa-opendata.s3.amazonaws.com/PMC6582955.1/PMC6582955.1.xml
5. Single-cell multi-omics analysis of the immune response in COVID-19 · PMC8121667 · 2026-12-30 · 803d57d7e79ea45bc3966f1bbbb21a4860c2f9840ad200da780681298be9879d — https://pmc-oa-opendata.s3.amazonaws.com/PMC8121667.1/PMC8121667.1.xml

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
