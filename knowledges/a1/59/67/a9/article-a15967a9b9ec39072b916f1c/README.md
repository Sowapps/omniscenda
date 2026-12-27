# Moyenne pondérée

[Catalogue](../../../../../README.md) · [Mathématiques](../../../../../navigation/mathematiques/README.md) · [Statistiques](../../../../../navigation/mathematiques/statistiques.md)

La moyenne pondérée tient compte de l’importance relative des valeurs. On additionne les produits de chaque valeur par son poids et on divise par la somme des poids, qui sont non négatifs et de somme strictement positive. Selon ce que l’on cherche à résumer, les poids peuvent traduire une durée d’exposition, la contribution d’une observation à l’estimation pour la population visée par une enquête ou la précision d’une estimation. 〔1, 2, 3, 4, 5, 6〕

## Combiner des groupes

Deux groupes de 10 et 30 observations, de moyennes respectives 2 et 6, donnent une moyenne commune de 5 quand chaque moyenne de groupe est pondérée par son effectif. Chaque observation compte alors autant. 〔1, 2〕

## Choisir les poids

Des poids égaux redonnent la [moyenne arithmétique](../../../../../35/6c/fa/b9/article-356cfab9896cba0f58a80a55/README.md) des valeurs à combiner. Appliqués aux deux moyennes de groupe, ils donnent 4. Ce résultat accorde la même importance aux groupes et serait trompeur si l’on cherchait la moyenne de toutes les observations. 〔1, 2〕

## Poids relatifs

Multiplier tous les poids par le même facteur strictement positif ne change pas la moyenne : le numérateur et le dénominateur sont multipliés par ce même facteur. On peut donc exprimer chaque poids comme une part du total et additionner directement les produits des valeurs par ces parts. Une valeur de poids nul ne contribue pas au résultat. Avec des poids non négatifs, la moyenne reste comprise entre la plus petite et la plus grande des valeurs de poids positif. 〔3〕

## Moyenne dans le temps

Dans l’étude « Personal PM2.5 Exposure Using Time-Weighted Average Scenarios in the Seoul Metropolitan Area », menée auprès d’adultes de la région métropolitaine de Séoul, la concentration de particules fines dans chaque lieu a été pondérée par le temps que chaque personne y avait passé pour estimer son exposition moyenne sur la journée. À concentration égale, une exposition plus longue pèse donc davantage dans le calcul. Parmi les méthodes testées, celle qui combinait les durées propres à chaque participant et des concentrations propres aux différents lieux donnait les estimations les plus proches des mesures réalisées avec des appareils portatifs. Ce scénario sous-estimait toutefois légèrement les concentrations lors de brefs épisodes de forte concentration. Une moyenne journalière, même exacte, n’indique pas la hauteur des pics. 〔3〕

## Poids d’enquête

Dans une enquête, les poids peuvent servir à tenir compte de la façon dont les personnes ont été sélectionnées. La moyenne vise alors à renseigner sur la population que l’enquête cherche à représenter, plutôt qu’à décrire les seuls répondants en leur donnant à tous le même poids. L’étude « Association of remnant cholesterol with depression among US adults » a analysé les données des adultes de 18 ans ou plus des cycles 2005–2016 de l’enquête américaine sur la santé et la nutrition (NHANES). Les auteurs ont calculé des moyennes pondérées pour les variables continues, comme l’âge, en utilisant les poids du sous-échantillon examiné à jeun. Ils ont exclu les dossiers auxquels il manquait des données nécessaires à l’analyse, ainsi que ceux dont le poids d’enquête était nul. 〔4〕

## Précision des estimations

Une méta-analyse peut combiner les estimations d’un effet issues de plusieurs études en donnant davantage de poids aux plus précises. Une méthode consiste à utiliser l’inverse de la [variance](../../../../../0c/f8/5d/ff/article-0cf85dffe244a90a5fd609c5/README.md) de chaque estimation : plus cette mesure de l’incertitude statistique est faible, plus le poids est grand. Cette règle ne garantit pas une estimation sans biais. Dans « Reducing the biases of the conventional meta-analysis of correlations », les auteurs ont retrouvé, dans des simulations reproduisant des conditions courantes en psychologie, un biais de petit échantillon dans les méta-analyses classiques de corrélations. Ce biais vient du fait que les poids sont calculés à partir de variances qui dépendent elles-mêmes des corrélations estimées. 〔6, 5〕

## Fiche technique

- Diviseur avec des poids non normalisés — Somme des poids 〔1〕

## Sources

1. Wolfram MathWorld · Weighted Mean · Relevé documentaire du 22 décembre 2026 — https://mathworld.wolfram.com/WeightedMean.html — Moyenne discrète et poids relatifs
2. NumPy · numpy.average · Relevé documentaire du 22 décembre 2026 — https://numpy.org/doc/stable/reference/generated/numpy.average.html — Parameters, weights
3. Personal PM2.5 Exposure Using Time-Weighted Average Scenarios in the Seoul Metropolitan Area · PMC13211426 · 2026-12-26 · fb62617491f2e777fb72d7a72ae03371d01457011e37b581fe4d2f444d53c74f — https://pmc-oa-opendata.s3.amazonaws.com/PMC13211426.1/PMC13211426.1.xml
4. Association of remnant cholesterol with depression among US adults · PMC10108798 · 2026-12-26 · 2c07bfbcdf82fa4774ff23a82da5212b536221ab3d164bc5349cfd594e6fa5ae — https://pmc-oa-opendata.s3.amazonaws.com/PMC10108798.1/PMC10108798.1.xml
5. Reducing the biases of the conventional meta-analysis of correlations · PMC12631149 · 2026-12-26 · 11fd49642f4ec017abb92e2954eef0ed6c53d3670a6d4dc21ae81d5e1ca7cdcd — https://pmc-oa-opendata.s3.amazonaws.com/PMC12631149.1/PMC12631149.1.xml
6. Vitamin C Can Shorten the Length of Stay in the ICU: A Meta-Analysis · PMC6521194 · 2026-12-26 · f30c687ccd4b894d41e8408294c2731574057f6219b74aa7e0c56c0b007a97f3 — https://pmc-oa-opendata.s3.amazonaws.com/PMC6521194.1/PMC6521194.1.xml

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 1](revisions/1/README.md)
