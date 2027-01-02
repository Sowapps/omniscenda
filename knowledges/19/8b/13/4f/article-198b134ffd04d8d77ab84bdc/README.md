# Approches omiques en cellule unique

[Catalogue](../../../../../README.md) · [Bio-informatique](../../../../../navigation/bio-informatique/README.md) · [Méthodes et ressources](../../../../../navigation/bio-informatique/methodes-et-ressources.md)

Les approches omiques en cellule unique regroupent les méthodes qui produisent ou analysent des profils moléculaires à grande échelle en distinguant les [cellules](../../../../../07/6d/35/a9/article-076d35a96c70eaf127425d4d/README.md) les unes des autres. Elles se distinguent des approches qui mesurent le signal global d’un échantillon, sans attribuer directement les mesures aux cellules qui le composent. Cette résolution permet d’étudier la diversité des cellules d’un même [tissu](../../../../../f8/66/d5/be/article-f866d5be004f240ce9f94176/README.md). En [transcriptomique](../../../../../10/ed/0a/45/article-10ed0a4544e5ac9cb08ce223/README.md), par exemple, certaines méthodes mesurent des milliers d’[ARN](../../../../../79/6b/e6/04/article-796be60418ed22a7d6db8fa0/README.md) dans des milliers de cellules en parallèle. La [bio-informatique](../../../../../b3/8a/39/2d/article-b38a392d951beed8620ff46d/README.md) intervient pour transformer et comparer ces profils et leur donner une interprétation biologique. 〔1, 2, 3, 4〕

## Des premières mesures au profilage parallèle

La synthèse publiée dans Genes situe un jalon en 2009 : l’équipe de Fuchou Tang a séquencé les ARN messagers de cellules prélevées individuellement dans des embryons de souris. L’introduction d’étiquettes moléculaires propres à chaque cellule a ensuite permis, dans certaines méthodes, de traiter ensemble des molécules issues de nombreuses cellules, puis de les réattribuer à leur cellule d’origine. Ce regroupement technique ne produit donc pas un profil agrégé. Selon le matériel disponible, le profilage de l’ARN peut porter sur des noyaux isolés plutôt que sur des cellules entières. Cela est utile notamment pour certains tissus cérébraux congelés, mais ne renseigne pas sur les ARN situés hors du [noyau](../../../../../28/45/e0/be/article-2845e0bed96647f473a2539f/README.md). 〔1, 2〕

## Des profils moléculaires complémentaires

La génomique en cellule unique peut repérer les variations de l’[ADN](../../../../../54/9c/66/a0/article-549c66a012cfbe374e15e956/README.md) cellule par cellule. La transcriptomique mesure les ARN, notamment les ARN messagers, qui renseignent sur l’expression des [gènes](../../../../../c7/c4/64/6e/article-c7c4646ec597ee4642225135/README.md). Parmi les méthodes épigénomiques, certaines mesurent l’accessibilité de la chromatine, c’est-à-dire la facilité avec laquelle différentes régions de l’ADN empaqueté sont accessibles. La [protéomique](../../../../../8b/87/95/bb/article-8b8795bbfa0aa6f07adc26c0/README.md), elle, mesure des [protéines](../../../../../72/5f/4b/42/article-725f4b428c55c3520ec52d19/README.md), par exemple au moyen d’anticorps dirigés contre des cibles choisies ou par spectrométrie de masse. Les approches multiomiques peuvent associer plusieurs de ces mesures dans une même cellule, par exemple ses ARN et l’accessibilité de sa chromatine. Ces mesures sont complémentaires : un profil d’ARN ne mesure pas directement l’abondance des protéines. 〔1, 2〕

## Interprétation bio-informatique

En transcriptomique, les données de séquençage servent à compter, pour chaque gène et chaque étiquette cellulaire, les lectures (fragments de séquence) ou, selon le protocole, les molécules d’ARN capturées. Avant de comparer les profils, on contrôle la qualité des données et on normalise les comptages pour tenir compte des différences de quantité totale d’ARN mesurée d’une cellule à l’autre. On peut ensuite regrouper les cellules dont les profils d’expression se ressemblent, puis attribuer un [type cellulaire](../../../../../7d/c2/52/40/article-7dc25240004a5eb3b4913ef0/README.md) aux groupes en s’appuyant sur des gènes caractéristiques. Une autre démarche consiste à comparer les profils à un jeu de données dont les cellules ont déjà été identifiées. Une catégorie attribuée par comparaison n’est pas une identification certaine : si la population recherchée manque dans la référence, elle risque d’être confondue avec une population connue. La qualité des mesures limite aussi l’interprétation. De l’ARN libéré par des cellules endommagées peut brouiller les profils, et la dissociation du tissu peut modifier la proportion des types cellulaires recueillis. Une population rare peut donc échapper à l’analyse malgré la résolution cellulaire. 〔3, 4, 1, 2〕

## Atlas cellulaires et organisation des tissus

Les profils individuels servent à établir des atlas qui décrivent les types et les états cellulaires des tissus. Une étude de 2026 publiée dans JCI Insight a ainsi combiné transcriptomique en cellule unique et observations sur coupes de tissu pour cartographier la présence de sérotonine et l’expression des gènes qui lui sont liés dans l’intestin humain. L’atlas couvre des échantillons allant du premier trimestre de la grossesse jusqu’à un âge adulte avancé. Les auteurs ont détecté la sérotonine elle-même dès 14 à 15 semaines d’âge gestationnel dans l’[intestin grêle](../../../../../39/c4/b9/94/article-39c4b9941b7f6d28fdeac13b/README.md) et le gros intestin. Dans cet atlas, le gène TPH1, impliqué dans la synthèse de la sérotonine, était exprimé dans les cellules entérochromaffines, un sous-type de cellules intestinales sécrétrices. La carte décrit une répartition cellulaire et ne démontre pas à elle seule le rôle de la sérotonine dans le développement de l’intestin. Plus généralement, la dissociation d’un tissu fait perdre la position d’origine des cellules. La transcriptomique spatiale complète alors le profilage en situant les signaux dans le tissu, avec une résolution qui dépend de la méthode employée. 〔5, 6〕

## Sources

1. A Single-Cell Omics Technical Guide for Advancing Neuropsychiatric Research · PMC12733151 · 2026-12-30 · 382061d385830bb958e25367271875129d4a1c0b93ea0e1062c3078fe516dbe9 — https://pmc-oa-opendata.s3.amazonaws.com/PMC12733151.1/PMC12733151.1.xml
2. Integrating single-cell, spatial, and bulk multi-omics in the next era of oncology · PMC13915622 · 2026-12-30 · 30628b663b41ccdea067466bc222ef6cf10788e25c74de54302e6bb0b6169eb7 — https://pmc-oa-opendata.s3.amazonaws.com/PMC13915622.1/PMC13915622.1.xml
3. Current best practices in single‐cell RNA‐seq analysis: a tutorial · PMC6582955 · 2026-12-30 · 7414847ead3b8134ac0e979d8b3423df1446ecb67fa197357e6b5ed733128a4a — https://pmc-oa-opendata.s3.amazonaws.com/PMC6582955.1/PMC6582955.1.xml
4. scDiagnostics: systematic assessment of cell type annotation in single-cell transcriptomics data · PMC13548329 · 2026-12-30 · a558cbdc1a8118df5ec1794b128bfbe119e22e42ee7a85c7f2241572f1131dfa — https://pmc-oa-opendata.s3.amazonaws.com/PMC13548329.1/PMC13548329.1.xml
5. Detection of serotonin and serotonin-related genes suggests unique roles in human intestinal epithelial development · PMC13826188 · 2026-12-30 · 25c00168c84a59de8b5d64a5cdbc0d41df42648cb7d495b5b88a0197200f94cd — https://pmc-oa-opendata.s3.amazonaws.com/PMC13826188.1/PMC13826188.1.xml
6. When imaging technology meets single-cell omics: new paradigm in developmental biology · PMC12712248 · 2026-12-30 · 027e7c7eb89e0c5488f2d2d4084de27ca1f147635c76d6bc84144717ada01fc6 — https://pmc-oa-opendata.s3.amazonaws.com/PMC12712248.1/PMC12712248.1.xml

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)

- [Approches omiques sur échantillons groupés](../../../../../extensions/subjects/8f/6c/6f/8b/subject-8f6c6f8bf53bfebd99bf9945/README.md) (fiche à venir)

- [Approches omiques](../../../../../extensions/subjects/9d/d4/77/1b/subject-9dd4771b4fed3a93d2b3505a/README.md) (fiche à venir)
