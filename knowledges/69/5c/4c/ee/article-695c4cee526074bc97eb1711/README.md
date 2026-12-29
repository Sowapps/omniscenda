# Coefficient de corrélation

[Catalogue](../../../../../README.md) · [Mathématiques](../../../../../navigation/mathematiques/README.md) · [Statistiques](../../../../../navigation/mathematiques/statistiques.md)

Le coefficient de corrélation de Pearson résume le sens et l’intensité d’une relation linéaire entre deux variables quantitatives appariées dont les dispersions sont non nulles. Dans un échantillon, on note généralement ce coefficient r. Il atteint +1 lorsque tous les points sont sur une droite montante et −1 lorsqu’ils sont sur une droite descendante. L’idée de mesurer ainsi l’association entre des données observées doit beaucoup aux travaux de Francis Galton sur l’hérédité. Pour interpréter le coefficient, il faut aussi savoir quels groupes ont été réunis dans le calcul : une association visible dans l’ensemble peut s’inverser à l’intérieur de chacun d’eux. 〔1, 2, 3, 6, 7〕

## Mesurer la relation

Pour chaque paire, on multiplie les écarts des deux valeurs à leurs moyennes respectives. On divise la somme de ces produits par la racine carrée du produit des deux sommes de carrés des écarts, une par variable. Le résultat varie de moins un à plus un. 〔1, 2〕

## Examiner le nuage

Un coefficient nul peut coexister avec une relation non linéaire. Le nuage de points aide à repérer une courbure ou des valeurs atypiques. Une association observée ne suffit pas à établir une causalité. 〔1, 2〕

## Corrélation et pente

Un coefficient positif indique que les grandes valeurs d’une variable tendent à aller de pair avec les grandes valeurs de l’autre. S’il est négatif, elles tendent à aller de pair avec les petites valeurs de l’autre. Le coefficient est sans unité et ne donne pas la pente : il ne dit pas de combien varie une mesure quand l’autre augmente d’une unité. En régression linéaire simple, quand on ajuste une droite par les moindres carrés avec une constante, r² est la proportion de la variabilité observée de la variable qu’on cherche à expliquer qui est expliquée par la droite. Ce carré ne conserve pas le sens de l’association. 〔3, 4〕

## De l’échantillon à la population

Le coefficient calculé dans l’échantillon sert à estimer la corrélation dans la population étudiée. Le test classique de Student évalue, sous ses hypothèses, dans quelle mesure les données sont compatibles avec une corrélation nulle dans la population. À coefficient observé égal, le résultat de ce test peut changer selon le nombre de paires mesurées. La significativité statistique ne mesure donc pas l’intensité du lien. Le tutoriel sur BFpack dans JASP précise que le calcul du test bayésien dans ce module utilise une approximation qui peut être moins précise avec de très petits échantillons. 〔3, 4〕

## Accord entre mesures

Deux méthodes peuvent donner des valeurs qui augmentent ensemble sans donner des résultats assez proches pour être utilisées l’une à la place de l’autre. L’étude prospective « Correlation and Agreement Between Common Carotid Artery and Aortic Velocity–Time Integrals in Unsedated Dogs: A Prospective Pilot Study » l’illustre. Elle compare les intégrales vitesse-temps, mesurées par Doppler dans l’artère carotide commune et dans l’aorte. Chaque intégrale cumule la [vitesse](../../../../../b1/bf/da/27/article-b1bfda279b4e8b51560da730/README.md) du sang sur la durée de l’éjection cardiaque. Chez les 48 chiens non sédatés dont les deux mesures étaient exploitables, les chercheurs ont observé une corrélation positive. La différence moyenne entre les deux mesures était faible, mais les écarts variaient considérablement d’un chien à l’autre. L’étude n’a donc pas établi que ces mesures étaient interchangeables. 〔5〕

## Naissance de l’idée

Un article d’histoire des statistiques mis en ligne par l’université de York distingue deux étapes. Les outils mathématiques sont apparus d’abord chez des savants qui étudiaient les erreurs de mesure, notamment en astronomie. Parmi eux figurent Pierre Simon Laplace (1749-1827) et Carl Friedrich Gauss (1777-1855). Auguste Bravais a lui aussi obtenu le terme de produit qui entre dans le calcul de la corrélation, mais il ne cherchait pas à mesurer l’intensité d’un lien entre deux variables. Plus de 30 ans après Bravais, Francis Galton a abordé la question autrement, à partir de données observées. Il voulait comprendre l’hérédité, et cette recherche servait aussi son programme eugéniste, c’est-à-dire un projet de sélection humaine fondé sur l’hérédité. Selon cet article, ce but explique qu’il ait découvert la corrélation, alors que Bravais n’avait pas de raison particulière de la chercher. L’attribution a été discutée. Karl Pearson, dont le coefficient porte le nom, avait d’abord crédité Bravais. En 1920, il s’est corrigé et a présenté Galton comme le découvreur. Ces éléments éclairent l’origine de l’idée, mais ils ne permettent pas de dater la formule associée au nom de Pearson. 〔6〕

## Qualifier l’intensité

Pour dire si une corrélation est forte ou faible, on regarde sa valeur sans tenir compte du signe, qui n’indique que le sens du lien. Un article publié en 2020 dans la revue Cureus rapporte des repères souvent employés en médecine. Au-dessus de 0,7, la corrélation y est dite très forte. Entre 0,5 et 0,7, elle est modérée. Entre 0,3 et 0,5, elle est passable, et au-dessous de 0,3, elle est faible. Ces mots sont des étiquettes d’usage, rapportées ici pour la médecine. Ils ne disent pas si le lien est important en pratique et ne doivent pas être transposés sans précaution à un autre domaine. Il est donc plus clair de donner la valeur du coefficient que le seul adjectif. 〔8〕

## Le coefficient de Spearman

Deux variables peuvent évoluer toujours dans le même sens, ou toujours en sens opposé, sans que les points suivent une droite. On parle alors de relation monotone. Le coefficient de Spearman sert à mesurer ce type de lien, alors que celui de Pearson mesure la part linéaire de la relation. Tous deux varient de -1 à 1. L’usage courant réserve Pearson aux données qui suivent une loi normale, c’est-à-dire une répartition en cloche, et Spearman aux autres. L’article publié en 2020 dans Cureus conteste que ce critère suffise. Dans ses exemples, Pearson met en évidence certaines tendances même quand les données ne sont pas normales, mais Spearman convient mieux lorsque la relation est monotone sans être droite. L’auteur conseille de calculer les deux quand les jeux de données sont nombreux. Un écart net entre eux invite à examiner les données de plus près ; il ne prouve pas à lui seul l’existence d’un lien particulier. 〔8〕

## Groupes réunis, groupes séparés

Un coefficient calculé sur une population entière ne vaut pas forcément pour les groupes qui la composent. Un article publié en 2013 dans Frontiers in Psychology l’illustre par un exemple imaginaire sur la consommation de café et le névrosisme, un trait de personnalité lié à la tendance aux émotions négatives. Dans l’ensemble, la corrélation est de 0,88. Elle est de 0,86 chez les hommes, mais de −0,85 chez les femmes, aussi nombreuses que les hommes. Le chiffre global masque donc une relation opposée dans la moitié de la population. Le renversement peut même toucher tous les groupes à la fois. Ce phénomène est appelé paradoxe de Simpson. Il survient aussi quand on passe d’une comparaison entre personnes à ce qui se produit chez une même personne. Selon le même article, les personnes les plus rapides à une tâche sont en général aussi les plus précises. Pourtant, chez un même individu, aller plus vite s’accompagne d’une précision moindre. Quand des groupes distincts sont connus, il est donc utile d’examiner la relation dans chacun d’eux. Le résultat aide à décrire les données, mais ne révèle pas à lui seul le mécanisme qui les produit. 〔7〕

## Précision de l’estimation

Un coefficient calculé sur un échantillon gagne à être accompagné d’un [intervalle de confiance](../../../../../a5/29/80/34/article-a5298034c6ead926b6e934a8/README.md). C’est une fourchette obtenue par une méthode qui, si l’on répétait l’étude de nombreuses fois, contiendrait la valeur de la population dans une proportion choisie des cas. Quand la corrélation n’est pas nulle dans la population, les coefficients obtenus d’un échantillon à l’autre ne suivent pas une loi normale. Une transformation mathématique, dite z de Fisher, permet d’en tenir compte. Elle donne une fourchette asymétrique, qui ne s’étend pas autant de chaque côté du coefficient observé. Une étude par simulation parue dans le Journal of Methods and Measurement in the Social Sciences a testé des effectifs de 20, 30, 50 et 100. D’après son résumé, cette transformation améliorait les intervalles même pour 100 observations. Ce réglage compte toutefois bien moins que la conception de l’étude. Les auteurs citent le nombre d’observations, la fiabilité des mesures, c’est-à-dire leur constance, et la restriction d’étendue, qui consiste à n’observer qu’une partie des valeurs possibles. Le résumé ne précise pas dans quel sens ni de combien ces défauts déplacent le coefficient. 〔9〕

## Fiche technique

- Étendue du coefficient de Pearson défini — De −1 à +1 〔1〕

## Sources

1. NIST Dataplot · Correlation · Relevé documentaire du 22 décembre 2026 — https://www.itl.nist.gov/div898/software/dataplot/refman2/auxillar/correlat.htm — Pearson, définition et interprétation
2. NIST · Scatter Plot · Relevé documentaire du 22 décembre 2026 — https://www.itl.nist.gov/div898/handbook/eda/section3/eda33q.htm — Types de nuages de points et causalité
3. A default Bayesian hypothesis test for correlations and partial correlations · PMC3505519 · 2026-12-26 · a018c7d41b6e6383a3a7a16fadead5f2f431070db6d6dad388cfcee35bc280b4 — https://pmc-oa-opendata.s3.amazonaws.com/PMC3505519.1/PMC3505519.1.xml
4. A tutorial on Bayesian hypothesis testing of correlation coefficients using the BFpack-module in JASP · PMC12518421 · 2026-12-26 · 38a4537976c6b6bfc66180f9df110875592bd8245a0537f03f7a8ef81d1aa7a4 — https://pmc-oa-opendata.s3.amazonaws.com/PMC12518421.1/PMC12518421.1.xml
5. Correlation and Agreement Between Common Carotid Artery and Aortic Velocity–Time Integrals in Unsedated Dogs: A Prospective Pilot Study · PMC13808288 · 2026-12-26 · b74549d5b5d212167f7b61997aa8bc6786e50166a4eaf6040933be1df2c20622 — https://pmc-oa-opendata.s3.amazonaws.com/PMC13808288.1/PMC13808288.1.xml
6. Canadian Psychological Association · web-943e5323ab6b5997 · 2026-12-27 · 065bbe23f163e0c6d74c41ac7b1de7edea3d55b4aa0e7c652512a3a3b2b8997a — https://www.york.ac.uk/depts/maths/histstat/bravais.htm
7. Simpson's paradox in psychological science: a practical guide · PMC3740239 · 2026-12-27 · 259b7c87910c5c634843481a333a7475e4536ee6095c5f4255be75bc46d2763e — https://pmc-oa-opendata.s3.amazonaws.com/PMC3740239.1/PMC3740239.1.xml
8. Raiders of the Lost Correlation: A Guide on Using Pearson and Spearman Coefficients to Detect Hidden Correlations in Medical Sciences · PMC7779167 · 2026-12-27 · beb6151760c04d98d905c3e17cb577c134389444e8fbaa35868117b64dabd12d — https://pmc-oa-opendata.s3.amazonaws.com/PMC7779167.1/PMC7779167.1.xml
9. Correlation Coefficients: Mean Bias and Confidence Interval Distortions \| Journal of Methods and Measurement in the Social Sciences · web-c5902ca05ec30935 · 2026-12-27 · 8d1aa9dfc6e744047d701bea6dc81c5dba66c21f639618dae5bc5423e8dd5399 — https://journals.librarypublishing.arizona.edu/jmmss/article/id/764/

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 2](revisions/2/README.md)
- [Version 1](revisions/1/README.md)
