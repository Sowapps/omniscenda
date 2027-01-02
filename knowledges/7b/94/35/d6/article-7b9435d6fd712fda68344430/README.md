# Ontologies cellulaires

[Catalogue](../../../../../README.md) · [Bio-informatique](../../../../../navigation/bio-informatique/README.md) · [Méthodes et ressources](../../../../../navigation/bio-informatique/methodes-et-ressources.md)

Les ontologies cellulaires sont des vocabulaires structurés de la [bio-informatique](../../../../../b3/8a/39/2d/article-b38a392d951beed8620ff46d/README.md) qui définissent les types de [cellules](../../../../../07/6d/35/a9/article-076d35a96c70eaf127425d4d/README.md) et les relations entre eux. Elles appartiennent à la famille des ontologies biomédicales. Elles décrivent des catégories, comme les chondrocytes, et non les cellules individuelles observées dans une expérience. Leurs termes servent à annoter les données biologiques, c’est-à-dire à indiquer à quel [type cellulaire](../../../../../7d/c2/52/40/article-7dc25240004a5eb3b4913ef0/README.md) se rapporte une observation. Leur périmètre varie : la Cell Ontology (CL) est conçue pour couvrir plusieurs espèces, tandis que la Brain Data Standards Ontology décrit des types cellulaires d’une région précise du cerveau. 〔1, 2, 3〕

## Termes et relations

Dans la Cell Ontology, une entrée associe un nom à un identifiant unique. Par exemple, CL:0000218 désigne la catégorie « cellule de Schwann » dans une base de données. La plupart des entrées ont une définition rédigée et certaines comportent des synonymes. Deux noms peuvent ainsi désigner une même catégorie sans qu’il soit nécessaire de créer deux entrées. Le lien « est un type de » indique qu’une catégorie est plus précise qu’une autre : dans la classification initiale, un chondrocyte est un type de cellule mésenchymateuse. Le lien « se développe à partir de » décrit au contraire une filiation au cours du développement, et non l’appartenance à une catégorie. Un même terme peut avoir plusieurs parents. La structure n’est donc pas un arbre simple, dans lequel chaque terme n’aurait qu’un seul parent. 〔1〕

## Périmètre et évolution

La première publication de la Cell Ontology, en 2005, présentait quelque 680 types cellulaires, issus notamment d’organismes modèles animaux et végétaux. En juin 2016, l’équipe recensait environ 2 200 classes. Pour les cellules présentes dans l’[organisme](../../../../../56/1c/1a/76/article-561c1a76bdc7a4b2e145925a/README.md), la CL privilégiait les vertébrés, tout en proposant des catégories générales réutilisables pour d’autres animaux. Elle comprenait aussi des catégories de cellules cultivées en laboratoire. Ces décomptes mesurent le contenu de versions de l’ontologie, et non le nombre de types cellulaires dans la nature. Dans l’ensemble d’ontologies biomédicales OBO Foundry, les catégories de la Cell Ontology peuvent être combinées à celles d’autres ressources. Ainsi, dans la Gene Ontology, la définition de la différenciation neuronale fait référence à la catégorie « neurone » de la Cell Ontology. 〔1, 2〕

## Des atlas aux catégories

À partir des [ARN](../../../../../79/6b/e6/04/article-796be60418ed22a7d6db8fa0/README.md) mesurés dans des cellules individuelles, on peut regrouper les cellules dont les profils d’expression des [gènes](../../../../../c7/c4/64/6e/article-c7c4646ec597ee4642225135/README.md) se ressemblent. Dans Scientific Data, les auteurs ont présenté la Brain Data Standards Ontology, consacrée au cortex moteur primaire chez l’être humain, la souris et le ouistiti. Elle fait partie de la Provisional Cell Ontology, qui étend la Cell Ontology en proposant des types cellulaires candidats issus d’analyses de cellules individuelles. Dans cette ressource, la catégorie de type cellulaire est reliée au groupe formé à partir des profils d’expression, sans se confondre avec lui. La ressource peut aussi associer ces catégories à des informations sur la région du cerveau ou la forme des cellules. Les auteurs ont présenté les correspondances entre espèces comme des hypothèses d’origine évolutive commune, et non comme des équivalences établies. 〔3〕

## Comparer les annotations

Un vocabulaire commun aide à repérer des observations qui pourraient concerner le même type cellulaire, même lorsque les équipes lui ont donné des noms différents. Dans Science Advances, une étude sur l’appareil reproducteur femelle a comparé les gènes marqueurs publiés pour plusieurs jeux de données sur l’ovaire de souris. Des populations aux noms différents partageaient de nombreux marqueurs, ce qui suggérait qu’elles relevaient d’un même type. Les auteurs ont proposé une nomenclature harmonisée pour faciliter la comparaison et la réannotation. La proposition porte sur l’ovaire, les trompes et l’utérus chez les femmes et les souris femelles adultes ayant des cycles reproductifs, hors grossesse. Un terme commun ne suffit toutefois pas à rendre les mesures équivalentes : les techniques diffèrent par les populations qu’elles permettent de retrouver et par les ARN qu’elles détectent. 〔4, 1〕

## Sources

1. An ontology for cell types · PMC551541 · 2026-12-30 · 5f90d525ab3e6da8011fd67dbe83dd38bf62b4bd57a5b5cdb54ff66860342da2 — https://pmc-oa-opendata.s3.amazonaws.com/PMC551541.1/PMC551541.1.xml
2. The Cell Ontology 2016: enhanced content, modularization, and ontology interoperability · PMC4932724 · 2026-12-30 · 206d704426cfab074c27dec4211bd50e5ae5ea3ba083a8e62151896cded7e95c — https://pmc-oa-opendata.s3.amazonaws.com/PMC4932724.1/PMC4932724.1.xml
3. Brain Data Standards - A method for building data-driven cell-type ontologies · PMC9873614 · 2026-12-30 · f77f22fa527a521b51faf4f7de5cb09c8ea8665c44d7bc094ed9a8b8a3dab8b2 — https://pmc-oa-opendata.s3.amazonaws.com/PMC9873614.1/PMC9873614.1.xml
4. Standardizing Cell Ontology terms for cross-study integration in the female reproductive tract · PMC13651846 · 2026-12-30 · be94f39b0a54593b8d5b94f9c191280073df9a7b7b11cce773cb20d36c1d0c0d — https://pmc-oa-opendata.s3.amazonaws.com/PMC13651846.1/PMC13651846.1.xml

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
