# Médiane statistique

[Catalogue](../../../../../README.md) · [Mathématiques](../../../../../navigation/mathematiques/README.md) · [Statistiques](../../../../../navigation/mathematiques/statistiques.md)

La médiane partage une série ordonnée en deux moitiés au sens des rangs. Elle correspond au deuxième [quartile](../../../../../6d/41/0f/b9/article-6d410fb93fe53cdfef42057a/README.md), situé au 50e centile. La notion s’applique à un échantillon, à une population entière ou à une loi de probabilité. Son écart avec la moyenne donne souvent un indice sur l’asymétrie d’une distribution, sans suffire à en établir la forme. 〔1, 2, 3, 4〕

## Repérer le centre

Quand l’effectif est impair, on retient la valeur centrale. Quand il est pair, l’usage courant consiste à prendre la moyenne des deux valeurs centrales. Comme la médiane se fonde sur les rangs, elle résiste mieux que la moyenne à une valeur extrême isolée. 〔1, 2〕

## Voir les extrêmes

Les séries 1, 2, 9 et 1, 2, 900 ont toutes deux une médiane de 2. Ce résultat situe leur centre de la même façon, tout en masquant la forte différence d’amplitude entre les deux séries. 〔1, 2〕

## Distinguer le rang et la valeur

Pour un effectif n, la position de la médiane dans la série triée s’obtient en divisant n + 1 par 2. Avec 97 observations, c’est la 49e. Avec 100 observations, le calcul donne 50,5 : la médiane se situe entre la 50e et la 51e valeur. Ce résultat désigne un emplacement, et non la médiane elle-même, qu’il faut ensuite lire ou calculer à partir des données. Les valeurs répétées demandent une précision. Dans un exemple pédagogique portant sur les âges de 40 patients d’un service d’urgences, les 20e et 21e valeurs sont toutes deux égales à 24 ans. La médiane est donc de 24 ans, mais moins de la moitié des patients ont strictement moins de 24 ans, puisque certains ont exactement cet âge. Le partage en deux moitiés concerne les rangs : il ne signifie pas que la moitié des observations sont strictement inférieures à la médiane. La médiane a aussi une propriété d’optimalité : elle rend minimale la moyenne des écarts absolus entre les observations et une valeur unique choisie pour les représenter. Lorsque l’effectif est pair, plusieurs valeurs peuvent atteindre ce minimum. Prendre le milieu des deux valeurs centrales est alors une convention commode, et non la seule solution possible. 〔5, 3〕

## Interpréter l’écart avec la moyenne

Dans une distribution parfaitement symétrique, la moyenne et la médiane coïncident. Quand la distribution s’étire vers les grandes valeurs, la moyenne est souvent supérieure à la médiane. Quand la distribution s’étire vers les petites valeurs, la moyenne est souvent inférieure à la médiane. La série 4, 5, 6, 6, 6, 7, 7, 7, 7, 8 illustre le second cas : sa moyenne est de 6,3 et sa médiane de 6,5. À l’inverse, la série 6, 7, 7, 7, 7, 8, 8, 8, 9, 10 s’étire vers la droite, avec une moyenne de 7,7 et une médiane de 7,5. Dans les deux exemples, la moyenne se déplace davantage que la médiane du côté de l’étirement. Cette relation est une tendance, pas une loi. Elle connaît des exceptions, surtout parmi les données discrètes, c’est-à-dire celles qui ne prennent que des valeurs séparées. L’ordre de la moyenne et de la médiane ne remplace donc pas l’examen de la distribution, par exemple au moyen d’un histogramme. 〔4〕

## Lire les revenus et les patrimoines

L’enquête de la Réserve fédérale sur les finances des familles aux États-Unis montre ce que les deux indicateurs apportent ensemble. En 2022, le patrimoine net médian, c’est-à-dire les actifs moins les dettes, était estimé à 192 900 dollars, contre 1 063 700 dollars pour le patrimoine net moyen. La médiane situe la famille placée au milieu du classement. La moyenne tient compte de tous les montants, y compris des plus élevés. Entre 2019 et 2022, après correction de l’inflation, la médiane a augmenté de 37 % et la moyenne de 23 %. Les auteurs du rapport y voient le signe d’un certain resserrement de la distribution des patrimoines. L’évolution d’une médiane compare toutefois des distributions à deux dates : à elle seule, elle ne dit pas comment la situation d’une famille donnée a changé. Le mode de collecte compte également. L’enquête de 2022 mesure le revenu de l’année précédente : pour 2021, elle donne une médiane de 70 300 dollars et une moyenne de 141 900 dollars. Une autre enquête américaine, menée par le Bureau du recensement et portant sur la même année de revenu, aboutit à 75 900 et 110 600 dollars, selon les chiffres corrigés de l’inflation que rapporte la Réserve fédérale. Les médianes sont donc proches, alors que les moyennes s’écartent nettement. Selon la Réserve fédérale, cet écart entre les moyennes tient probablement en grande partie au plafonnement des très hauts revenus dans les données du recensement. Les deux enquêtes n’emploient pas non plus la même définition de la famille ou du ménage, ce qui limite la comparaison. 〔6, 7〕

## Mesurer la précision et la dispersion

La résistance de la médiane aux valeurs extrêmes a une contrepartie. Lorsqu’on estime le centre d’une population à partir d’un grand échantillon issu d’une loi normale, la médiane fluctue davantage que la moyenne d’un échantillon à l’autre. Son efficacité est alors d’environ 64 % : la [variance](../../../../../0c/f8/5d/ff/article-0cf85dffe244a90a5fd609c5/README.md) de la moyenne représente à peu près cette part de la variance de la médiane. Ce chiffre dépend de la loi supposée et de la taille de l’échantillon. La moyenne peut perdre cet avantage si les données comportent beaucoup de valeurs très éloignées du centre. Pour décrire l’étalement des données, on peut accompagner la médiane de l’[intervalle interquartile](../../../../../b6/a9/ac/bf/article-b6a9acbfc0d39832060ad50e/README.md), qui sépare le premier quartile du troisième, ou de l’écart absolu médian. Les quartiles sont généralement moins sensibles aux valeurs aberrantes que le minimum et le maximum. Le choix de l’indicateur a des effets concrets en recherche médicale. Certains essais cliniques ne publient que la médiane, les quartiles ou les valeurs extrêmes, alors que leur mise en commun dans une méta-analyse requiert souvent la moyenne et l’[écart-type](../../../../../f4/3e/4e/f8/article-f43e4ef838370e27481956fd/README.md), une mesure de la dispersion. Une étude méthodologique propose des formules pour estimer ces grandeurs dans trois situations, selon les informations publiées. Dans ses simulations, elles donnent de bons résultats pour des données normales. Pour des données asymétriques, l’estimation de l’écart-type est légèrement biaisée dans les deux premières situations ; dans la troisième, les auteurs jugent que la méthode reste très performante. Les formules reposent toutefois sur l’hypothèse d’une loi normale, alors que la médiane est souvent publiée lorsque cette hypothèse ne convient pas. Une moyenne ainsi reconstituée reste donc une approximation. 〔3, 8〕

## Retracer l’origine du terme

L’usage de la médiane est antérieur à la généralisation de son nom actuel. Laplace l’avait déjà employée avant que Gustav Fechner ne contribue à la répandre dans l’analyse des données, notamment pour des phénomènes psychologiques et sociaux. L’expression française « valeur médiane » est attribuée à Antoine-Augustin Cournot, qui l’utilise en 1843 pour la valeur divisant une distribution de probabilité en deux moitiés égales. En anglais, Francis Galton parle d’abord de « middle-most value » en 1869, puis de « medium » en 1880, avant d’adopter « median » en 1881. Ces dates concernent surtout le vocabulaire et n’indiquent pas à elles seules quand l’idée est apparue. L’histoire de la notion hors d’Europe reste, en outre, relativement peu étudiée. 〔3〕

## Fiche technique

- Rang centile associé — 50e centile 〔1〕

## Sources

1. NIST · Measures of Location · Relevé documentaire du 22 décembre 2026 — https://www.itl.nist.gov/div898/handbook/eda/section3/eda351.htm — Median, Cauchy distribution, robustness
2. Wolfram MathWorld · Quartile · Relevé documentaire du 22 décembre 2026 — https://mathworld.wolfram.com/Quartile.html — Définition, Q2
3. Median - Wikipedia · web-1f34747238b7df13 · 2026-12-25 · 001fb3d14c2b2aedb143afede2785d9bc3eba6fd42993384f1eb2127ce65db6f — https://en.wikipedia.org/wiki/Median
4. Search · web-dfcffa5b0f2cce6f · 2026-12-25 · 9a0d55750dc91568ba90cebf764b661c70941a8a493676e5f561ce1bc6483999 — https://openstax.org/books/introductory-statistics-2e/pages/2-6-skewness-and-the-mean-median-and-mode
5. Search · web-33780fa095a98bb6 · 2026-12-25 · 301da9810d57738f53eb2750209e56430be54603fbde8e7183807f7c34d54a94 — https://openstax.org/books/introductory-statistics-2e/pages/2-5-measures-of-the-center-of-the-data
6. Lock · web-76d365566043fb60 · 2026-12-25 · a1ce9ab25cd05d5c59e22f2ba2535681e8aea4c411e646c46f663a7246dfa585 — https://www.federalreserve.gov/publications/october-2023-changes-in-us-family-finances-from-2019-to-2022.htm
7. Lock · web-261e5e735c4bb19f · 2026-12-25 · c689fea4781743c43c9048e563f2fc2b4517ac6acf5328fe8acf8d74e89bb73e — https://www.census.gov/library/publications/2022/demo/p60-276.html
8. Estimating the sample mean and standard deviation from the sample size, median, range and/or interquartile range · PMC4383202 · 2026-12-25 · afa43b611b6fa96bdaaff78d89e6d4df0d660e721bf96d9e9d028dd79327dc3d — https://pmc-oa-opendata.s3.amazonaws.com/PMC4383202.1/PMC4383202.1.xml

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 1](revisions/1/README.md)
