# Méthodes de transcriptomique

[Catalogue](../../../../../README.md) · [Bio-informatique](../../../../../navigation/bio-informatique/README.md) · [Méthodes et ressources](../../../../../navigation/bio-informatique/methodes-et-ressources.md)

Les méthodes de transcriptomique sont des méthodes d’analyse moléculaire qui servent à identifier les [ARN](../../../../../79/6b/e6/04/article-796be60418ed22a7d6db8fa0/README.md) d’un [échantillon biologique](../../../../../a1/1d/33/02/article-a11d330263a872d05df43943/README.md), à estimer leur abondance ou à comparer les profils obtenus dans différents échantillons. Le transcriptome désigne l’ensemble des ARN présents dans l’échantillon étudié, qu’il s’agisse d’une [cellule](../../../../../07/6d/35/a9/article-076d35a96c70eaf127425d4d/README.md) ou d’un regroupement de cellules. Une analyse peut porter sur des ARN codants ou non codants sans pour autant les recenser tous. La [biologie moléculaire](../../../../../82/a8/01/b5/article-82a801b5cbe461db088be176/README.md) intervient dans la préparation et la mesure des ARN ; la [bio-informatique](../../../../../b3/8a/39/2d/article-b38a392d951beed8620ff46d/README.md) permet notamment d’exploiter les données de séquençage pour établir un profil d’expression. 〔1, 2, 3〕

## Des puces au séquençage

Les puces à ADN ont permis de mesurer en parallèle l’expression de nombreux [gènes](../../../../../c7/c4/64/6e/article-c7c4646ec597ee4642225135/README.md). Elles reposent sur l’hybridation : des séquences issues de l’échantillon, marquées pour être détectables, se fixent à des sondes complémentaires disposées sur la puce. Le profil obtenu dépend donc des sondes choisies à l’avance. Le séquençage à haut débit des ARN, ou RNA-seq, a élargi l’analyse à des transcrits qui ne figuraient pas dans les catalogues. Dans les approches classiques à lectures courtes, les ARN sont copiés sous forme d’ADN complémentaire ; les séquences obtenues à partir de ces copies sont appelées lectures. Des contrôles de qualité interviennent à plusieurs étapes de l’analyse. Par exemple, pour les données recueillies cellule par cellule, ils permettent de repérer les cellules pour lesquelles trop peu de lectures peuvent être rattachées à des séquences de référence. Selon ce que l’on cherche à observer, la préparation peut privilégier les ARN messagers ou retirer les ARN ribosomiques, très abondants. Ce choix détermine en partie les ARN que l’analyse pourra détecter. 〔4, 3, 1〕

## Identification des ARN

Les lectures peuvent être alignées sur un génome de référence pour repérer les régions transcrites et les jonctions entre les segments conservés dans l’ARN après épissage. Elles peuvent aussi servir à reconstruire les transcrits sans génome de référence. Plusieurs variantes d’ARN, appelées isoformes, peuvent provenir d’un même gène et partager une grande partie de leur séquence. Il est alors difficile de déterminer, à partir de fragments courts, quels segments appartiennent à une même molécule. En 2015, Gordon et ses collègues ont utilisé de longues lectures d’ADN complémentaire pour distinguer des isoformes chez Plicaturopsis crispa, un champignon décomposeur du [bois](../../../../../52/e7/81/ea/article-52e781ea56e13899e9d7858f/README.md), sans les assembler à partir de lectures courtes. Les auteurs n’ont comparé les lectures courtes et longues que chez cette espèce. Ils ont aussi produit des lectures longues pour trois autres espèces, sans y répéter la comparaison. 〔1, 2〕

## Estimation de l’abondance

Le RNA-seq permet d’estimer l’abondance relative des ARN au sein d’un seul échantillon, sans avoir à le comparer à un autre. Les lectures servent d’indices d’abondance, mais leur nombre brut n’est pas un décompte direct des molécules. Dans le RNA-seq classique à lectures courtes, à nombre égal de molécules, un transcrit plus long peut donner davantage de lectures, car il offre plus de fragments susceptibles d’être séquencés. Une même lecture peut aussi correspondre à plusieurs gènes ou à plusieurs isoformes. Des modèles statistiques tiennent compte de cette ambiguïté pour estimer l’abondance de chaque isoforme ou celle de l’ensemble des transcrits d’un gène. La profondeur de séquençage, c’est-à-dire le nombre de lectures obtenues pour l’échantillon, influe à la fois sur la détection des ARN peu abondants et sur la précision des estimations. 〔3, 1〕

## Comparaison des échantillons

On peut comparer les profils pour savoir quels ARN sont détectés dans chaque échantillon ou pour rechercher des écarts d’abondance. Un ARN détecté dans un échantillon mais pas dans un autre n’est pas nécessairement absent du second : il peut être trop peu abondant pour y être détecté. Dans le cadre décrit ici, l’analyse d’expression différentielle compare les abondances relatives après normalisation, sans mesurer directement un écart du nombre de molécules d’ARN par cellule. La normalisation rend les comptages comparables en tenant notamment compte des différences de profondeur de séquençage. Certaines méthodes tiennent aussi compte de la composition des échantillons : si quelques ARN très abondants occupent une plus grande part des lectures dans un échantillon, les autres ARN peuvent y paraître moins abondants sans que leur nombre de molécules ait diminué. Pour tirer des conclusions au-delà des seuls échantillons mesurés, il faut des répétitions biologiques indépendantes : elles permettent d’estimer la variabilité au sein de chaque groupe. Des écarts dus au traitement des échantillons en lots distincts peuvent subsister après normalisation. 〔1, 3〕

## Analyse à l’échelle de la cellule

Un profil obtenu à partir d’un ensemble de cellules ne distingue pas la contribution de chacune. Le séquençage des ARN cellule par cellule permet de comparer les profils individuels et d’aider à distinguer des [types cellulaires](../../../../../7d/c2/52/40/article-7dc25240004a5eb3b4913ef0/README.md) au sein d’un [tissu](../../../../../f8/66/d5/be/article-f866d5be004f240ce9f94176/README.md). En contrepartie, la mesure dans une cellule capte une partie seulement de ses ARN : une variation observée d’une cellule à l’autre peut donc refléter aussi bien une différence biologique qu’une limite de détection. 〔1〕

## Sources

1. A survey of best practices for RNA-seq data analysis · PMC4728800 · 2026-12-31 · aaef1e337bedb5e1409f6ef1a1c529940b8b1eba2d889a7cd72084e36ba1e2e7 — https://pmc-oa-opendata.s3.amazonaws.com/PMC4728800.1/PMC4728800.1.xml
2. Widespread Polycistronic Transcripts in Fungi Revealed by Single-Molecule mRNA Sequencing · PMC4503453 · 2026-12-31 · bc8fa9b1511427788b4dc28efc49671c7810f333f2fa81ed854fc5495d4081db — https://pmc-oa-opendata.s3.amazonaws.com/PMC4503453.1/PMC4503453.1.xml
3. RSEM: accurate transcript quantification from RNA-Seq data with or without a reference genome · PMC3163565 · 2026-12-31 · 2303c0866892d6380b2b688ffb27acd664117e18fb9d7792df8737b2e2a30762 — https://pmc-oa-opendata.s3.amazonaws.com/PMC3163565.1/PMC3163565.1.xml
4. Comparison of RNA-seq and microarray-based models for clinical endpoint prediction · PMC4506430 · 2026-12-31 · b7b45de5f92df216e258ad5dc8b87ac63cea58e18013a659b01a146ce48187a8 — https://pmc-oa-opendata.s3.amazonaws.com/PMC4506430.1/PMC4506430.1.xml

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
