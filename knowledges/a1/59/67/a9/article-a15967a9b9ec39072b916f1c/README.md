# Moyenne pondérée

[Catalogue](../../../../../README.md) · [Mathématiques](../../../../../navigation/mathematiques/README.md) · [Statistiques](../../../../../navigation/mathematiques/statistiques.md)

La moyenne pondérée tient compte de l’importance relative des valeurs. On additionne les produits de chaque valeur par son poids et on divise par la somme des poids, qui sont non négatifs et de somme strictement positive. Selon ce que l’on cherche à résumer, les poids peuvent traduire une durée d’exposition, la contribution d’une observation à l’estimation pour la population visée par une enquête ou la précision d’une estimation. Deux moyennes calculées avec des poids différents peuvent même se classer dans l’ordre inverse de celui que l’on observe dans chaque sous-groupe. Pour des [vitesses](../../../../../b1/bf/da/27/article-b1bfda279b4e8b51560da730/README.md), la grandeur choisie comme poids, durée ou distance, détermine aussi la formule à employer. 〔1, 2, 3, 4, 5, 6, 7, 8〕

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

## Durées, distances et vitesses

Un véhicule parcourt un trajet à 60 km/h, puis revient par le même chemin à 20 km/h. Sa vitesse moyenne n’est pas de 40 km/h, moyenne simple des deux vitesses, mais de 30 km/h : le retour, plus lent, dure plus longtemps et doit donc peser davantage. Si le véhicule avait roulé à ces deux vitesses pendant des durées égales, la moyenne aurait bien été de 40 km/h. Quand on connaît la durée de chaque étape, on pondère les vitesses par ces durées et on applique le calcul habituel. Quand on connaît plutôt les distances, on emploie la moyenne harmonique pondérée : on divise la somme des distances par la somme des quotients de chaque distance par la vitesse correspondante. Les deux méthodes reviennent à diviser la distance totale par le temps total et donnent donc le même résultat. L’erreur serait de pondérer les vitesses par les distances dans la formule habituelle. 〔8〕

## Quand la composition change

La moyenne d’une population réunit celles de ses groupes, pondérées par la part de chacun. Elle peut donc évoluer parce que les résultats des groupes changent, parce que leurs parts changent, ou pour ces deux raisons à la fois. Une analyse publiée par la Brookings Institution en donne un exemple avec les résultats en mathématiques des élèves de 17 ans aux États-Unis, mesurés par un programme national d’évaluation. Entre 1992 et 2012, le score moyen de l’ensemble a baissé d’un point, alors que celui des élèves blancs, celui des élèves noirs et celui des élèves hispaniques avaient chacun légèrement augmenté. Dans le même temps, la part des élèves blancs était passée de 75 à 57 pour cent, celle des élèves noirs de 15 à 13 pour cent et celle des élèves hispaniques de 7 à 22 pour cent. Les scores moyens des élèves noirs et hispaniques étant inférieurs à celui des élèves blancs, la nouvelle répartition a masqué les progrès de chaque groupe. Ces chiffres décrivent un effet de composition. Ils n’expliquent pas les écarts de résultats entre les groupes. 〔9〕

## Le paradoxe de Simpson

Une différence présente dans chaque sous-groupe peut s’inverser lorsque les sous-groupes sont réunis. Ce phénomène porte le nom du statisticien britannique Edward H. Simpson, qui l’a décrit en 1951, mais Yule en avait déjà traité en 1903. L’article « Viewing Simpson’s Paradox », diffusé sur arXiv, l’illustre par un exemple chiffré. La proportion de guérisons est de 0,7 chez les hommes traités, contre 0,6 chez les hommes non traités. Elle est de 0,3 chez les femmes traitées, contre 0,2 chez les femmes non traitées. Le traitement paraît donc préférable dans les deux cas. Pourtant, sur l’ensemble, on compte 16 guérisons et 24 échecs avec le traitement, contre 20 guérisons et 20 échecs sans lui. L’explication tient aux poids : les hommes, qui guérissent ici plus souvent, forment 0,25 du groupe traité mais 0,75 du groupe non traité. Des poids différents ne suffisent pas à produire ce renversement. Il est impossible, par exemple, si le plus faible taux du premier groupe dépasse le plus élevé du second. Un cas réel concerne les candidatures aux études supérieures de l’université de Californie à Berkeley pour l’automne 1973. Parmi les 8 442 candidats, 44 pour cent ont été admis, contre 35 pour cent des 4 351 candidates. L’écart défavorable aux femmes disparaissait lorsqu’on examinait les départements séparément, et s’inversait même dans plusieurs d’entre eux. Les femmes postulaient en effet davantage dans des départements qui admettaient peu de candidats. Le taux global et les taux par département répondent ainsi à des questions différentes, et le calcul seul ne dit pas lequel convient pour juger d’une cause. 〔9, 7〕

## Le coût des poids inégaux

Dans une enquête, des poids très inégaux peuvent rendre la moyenne moins précise, car une partie des réponses pèse alors beaucoup plus que les autres. Pour mesurer cette perte, on compare la variance de la moyenne pondérée, c’est-à-dire l’ampleur de ses fluctuations d’un échantillon à l’autre, à celle que donnerait un échantillon aléatoire simple de même taille. Ce rapport s’appelle l’effet de plan. En divisant le nombre d’observations par l’effet de plan, on obtient la taille effective de l’échantillon, définie par Kish en 1965. Un article du WikiJournal of Science donne cet exemple : avec un effet de plan de 2, un échantillon de 1 000 observations n’est pas plus précis qu’un échantillon aléatoire simple de 500. L’effet de plan ne vient pas toujours des seuls poids. Il peut aussi refléter d’autres choix, comme le tirage de personnes par grappes, et certains plans bien conçus améliorent au contraire la précision. Pour la part due aux poids, la formule de Kish donne une perte d’autant plus grande que les poids sont dispersés. Elle suppose qu’ils n’ont pas de lien avec la grandeur étudiée. Si ce lien existe, il faut estimer autrement la variance de la moyenne pondérée. Cette perte de précision n’est pas une raison d’ignorer les poids : lorsque les probabilités de sélection sont connues, ils permettent d’obtenir des estimations sans biais de sélection pour la population visée. 〔10〕

## Fiche technique

- Diviseur avec des poids non normalisés — Somme des poids 〔1〕

## Sources

1. Wolfram MathWorld · Weighted Mean · Relevé documentaire du 22 décembre 2026 — https://mathworld.wolfram.com/WeightedMean.html — Moyenne discrète et poids relatifs
2. NumPy · numpy.average · Relevé documentaire du 22 décembre 2026 — https://numpy.org/doc/stable/reference/generated/numpy.average.html — Parameters, weights
3. Personal PM2.5 Exposure Using Time-Weighted Average Scenarios in the Seoul Metropolitan Area · PMC13211426 · 2026-12-26 · fb62617491f2e777fb72d7a72ae03371d01457011e37b581fe4d2f444d53c74f — https://pmc-oa-opendata.s3.amazonaws.com/PMC13211426.1/PMC13211426.1.xml
4. Association of remnant cholesterol with depression among US adults · PMC10108798 · 2026-12-26 · 2c07bfbcdf82fa4774ff23a82da5212b536221ab3d164bc5349cfd594e6fa5ae — https://pmc-oa-opendata.s3.amazonaws.com/PMC10108798.1/PMC10108798.1.xml
5. Reducing the biases of the conventional meta-analysis of correlations · PMC12631149 · 2026-12-26 · 11fd49642f4ec017abb92e2954eef0ed6c53d3670a6d4dc21ae81d5e1ca7cdcd — https://pmc-oa-opendata.s3.amazonaws.com/PMC12631149.1/PMC12631149.1.xml
6. Vitamin C Can Shorten the Length of Stay in the ICU: A Meta-Analysis · PMC6521194 · 2026-12-26 · f30c687ccd4b894d41e8408294c2731574057f6219b74aa7e0c56c0b007a97f3 — https://pmc-oa-opendata.s3.amazonaws.com/PMC6521194.1/PMC6521194.1.xml
7. \[1804.07940\] Viewing Simpson’s Paradox · web-dcf4655e27e02702 · 2026-12-27 · f822239baaa9011bbfa849266911400573b0a4072c98fc41b02838cbe4032835 — https://ar5iv.labs.arxiv.org/html/1804.07940
8. Harmonic mean - Wikipedia · web-c475616eadf59912 · 2026-12-27 · 5c737880825b34fbae75d4c4c671fc1fcbfc64cabafa7050cc478402e1f0e0f2 — https://en.wikipedia.org/wiki/Harmonic\_mean
9. When average isn't good enough: Simpson's paradox in education and earnings · web-c75d1a860f1da682 · 2026-12-27 · 25fd856e44470407b83056f618486a24e91e86ec1cdfa498a0a79b50f61c34dc — https://www.brookings.edu/articles/when-average-isnt-good-enough-simpsons-paradox-in-education-and-earnings/
10. WikiJournal of Science/Design effect - Wikiversity · web-3adffd52a92c2c99 · 2026-12-27 · f6827c804c859bf38f7ffd0b26b92ae9e7de3e548f5777cba22c043cc4a3f15d — https://en.wikiversity.org/wiki/WikiJournal\_of\_Science/Design\_effect

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 2](revisions/2/README.md)
- [Version 1](revisions/1/README.md)
