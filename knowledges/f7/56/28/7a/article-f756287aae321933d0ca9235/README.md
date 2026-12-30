# Plan expérimental

[Catalogue](../../../../../README.md) · [Mathématiques](../../../../../navigation/mathematiques/README.md) · [Statistiques](../../../../../navigation/mathematiques/statistiques.md)

En statistique, un plan expérimental organise à l’avance les essais d’une étude pour estimer l’effet de facteurs sur une ou plusieurs réponses mesurées. Il précise les conditions à comparer et la façon de répartir ou d’ordonner les essais. L’ordre peut être fixé ou tiré au sort : choisir les conditions à tester et décider quand les tester sont deux décisions distinctes. 〔1, 2, 3〕

## Conditions et mesures

Un facteur est une variable étudiée, et ses niveaux sont les valeurs ou les modalités retenues pour les essais. Une condition expérimentale correspond à une combinaison de ces niveaux. L’unité expérimentale est l’entité à laquelle on attribue cette condition ; la réponse est ce que l’on mesure pour comparer les conditions. Ainsi, dans une étude publiée en 2026 dans Materials sur la découpe d’un [acier](../../../../../69/dc/44/85/article-69dc4485fa131555c373ea8f/README.md) au laser, les facteurs étudiés étaient la puissance du laser, la [vitesse](../../../../../b1/bf/da/27/article-b1bfda279b4e8b51560da730/README.md) de découpe et la position du foyer. La dureté de l’acier après découpe était la réponse étudiée dans le plan factoriel. 〔1, 4, 3〕

## Ordre et répétition des essais

La randomisation consiste à recourir au hasard pour attribuer les conditions aux unités expérimentales ou pour ordonner les essais. Lorsque les conditions sont toujours testées dans le même ordre, une évolution au cours du temps peut se confondre avec l’effet d’un facteur. Les auteurs de l’étude de découpe publiée en 2026 dans Materials signalent ce risque pour leur série, exécutée dans l’ordre du tableau des essais, sans tirage au sort. Le plan peut aussi regrouper les unités en blocs, c’est-à-dire en groupes semblables selon une caractéristique qui risque d’influencer la réponse sans être au centre de l’étude. Dans un plan en blocs randomisés, les conditions sont attribuées au hasard aux unités séparément dans chaque bloc. La répétition indépendante d’une même condition permet d’estimer la variabilité des résultats sous cette condition. 〔1, 3〕

## Choix des comparaisons

Un plan factoriel complet teste toutes les combinaisons des niveaux retenus. Il permet d’étudier non seulement l’effet propre de chaque facteur, mais aussi les interactions : il y a interaction lorsque l’effet d’un facteur dépend du niveau d’un autre. Un plan factoriel fractionnaire ne retient qu’une partie des combinaisons ; il réduit le nombre de conditions à tester, mais certains effets peuvent alors être impossibles à distinguer les uns des autres. Le choix du plan dépend de la question posée. Pour repérer les facteurs importants, on peut commencer par un plan de criblage ; pour rechercher des réglages favorables, un plan de surface de réponse sert à modéliser la variation de la réponse selon les réglages étudiés. 〔4, 1, 2〕

## Portée des résultats

Le plan détermine quelles comparaisons les données rendront possibles ; c’est l’analyse des réponses mesurées qui fournit les estimations d’effet. Dans l’étude de découpe publiée en 2026 dans Materials, une seule valeur de dureté était rapportée par condition. Les auteurs présentent donc leur analyse comme exploratoire : ces données ne donnent pas d’estimation indépendante de la variabilité entre répétitions, et les tendances observées ne constituent pas une validation des effets des réglages. 〔2, 4, 3〕

## Origines de la méthode

Une synthèse publiée en 2026 dans eNeuro attribue à Ronald Fisher la formulation des principes fondateurs des plans expérimentaux statistiques : l’attribution aléatoire, la répétition et le regroupement en blocs. Elle souligne que les outils informatiques ont depuis élargi les possibilités de mise en œuvre de ces plans. 〔1〕

## Sources

1. Experimental Designs for Preclinical Neuroscience Experiments: Part I—Design Basics · PMC12935496 · 2026-12-30 · 84fa54eb920d06f243a690e1cdc7772b16195b1078b379fafbf6902c3574982b — https://pmc-oa-opendata.s3.amazonaws.com/PMC12935496.1/PMC12935496.1.xml
2. Experimental Design and Optimization of Dispersion Systems in Fine and Specialty Chemical Fabrication · PMC13209249 · 2026-12-30 · b9fdb232554db00ba487e144949e4e8711507927557d013853065c567f6d87cd — https://pmc-oa-opendata.s3.amazonaws.com/PMC13209249.1/PMC13209249.1.xml
3. Experimental Investigation of High-Power Fiber Laser Cutting of Hardox 400 Steel: Process–Hardness Relationships and Thermal-Model Interpretation · PMC13805615 · 2026-12-30 · e21f007ee5d02413af619835032462e330855ed5b2be6093abf4fb41314d80e6 — https://pmc-oa-opendata.s3.amazonaws.com/PMC13805615.1/PMC13805615.1.xml
4. Multi-Objective Optimization of Aluminum Alloy Anodizing Parameters Using Citric Acid via Full Factorial Design and Grey Relational Analysis · PMC13860106 · 2026-12-30 · a1e72a4ca7ed009c28cda819e7f580bdb4b71d792695ffb0f5217c7a3a2700a3 — https://pmc-oa-opendata.s3.amazonaws.com/PMC13860106.1/PMC13860106.1.xml

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
