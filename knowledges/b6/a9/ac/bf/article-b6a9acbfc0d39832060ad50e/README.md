# Écart interquartile

[Catalogue](../../../../../README.md) · [Mathématiques](../../../../../navigation/mathematiques/README.md) · [Statistiques](../../../../../navigation/mathematiques/statistiques.md)

L’écart interquartile est la différence entre le troisième [quartile](../../../../../6d/41/0f/b9/article-6d410fb93fe53cdfef42057a/README.md), au 75e centile, et le premier quartile, au 25e centile. Il s’exprime dans l’unité des observations. On le lit de préférence avec la médiane, qui partage les données ordonnées en deux moitiés, et avec les deux quartiles eux-mêmes. Il correspond à la longueur de la boîte dans une boîte à moustaches et sert aussi à repérer des valeurs à vérifier. 〔1, 2, 3, 4, 5〕

## Mesurer le milieu

Cet écart mesure l’étalement de la moitié centrale des données. Il est peu sensible aux valeurs très éloignées du centre. Si le premier quartile vaut 12 minutes et le troisième 20 minutes, l’écart interquartile vaut 8 minutes. 〔1, 2〕

## Délimiter la lecture

Dans cet exemple, les 8 minutes renseignent peu sur les extrémités de la distribution. Le temps maximal reste inconnu à partir de ce seul écart. Sur une série finie, la valeur obtenue peut aussi dépendre de la convention de calcul des quartiles. 〔1, 2〕

## Trouver les quartiles

Une méthode simple, présentée dans un manuel d’OpenStax, consiste à ranger les valeurs par ordre croissant puis à chercher la médiane. Le premier quartile est alors la valeur du milieu de la moitié inférieure, et le troisième quartile celle de la moitié supérieure. Prenons la série 1 ; 1 ; 2 ; 2 ; 4 ; 6 ; 6,8 ; 7,2 ; 8 ; 8,3 ; 9 ; 10 ; 10 ; 11,5. Le premier quartile y vaut 2 et le troisième 9. L’écart interquartile est la distance entre ces deux valeurs. Cette méthode n’est pas la seule. La documentation du logiciel de statistique R recense neuf façons de calculer les quantiles, c’est-à-dire les valeurs qui, comme les quartiles, découpent une série ordonnée selon une proportion choisie. Certaines retiennent une valeur observée ou la moyenne de deux valeurs voisines, d’autres calculent une valeur intermédiaire entre deux observations. La méthode employée par défaut dans R n’est pas celle que recommandaient Hyndman et Fan en 1996, ni celle qu’utilise par défaut le logiciel SAS. Les mêmes données peuvent donc donner des écarts différents d’un logiciel à l’autre. Pour comparer deux résultats, mieux vaut s’assurer qu’ils reposent sur la même méthode. 〔4, 6〕

## Lire une boîte à moustaches

La boîte à moustaches est un graphique qui rend l’écart interquartile visible. Une extrémité du [rectangle](../../../../../6a/90/db/1a/article-6a90db1ad56111a67a3a5807/README.md) marque le premier quartile, l’autre le troisième. La longueur du rectangle représente donc l’écart, et un trait indique la médiane. Dans la version la plus simple, deux lignes appelées moustaches prolongent la boîte jusqu’à la plus petite et à la plus grande valeur. Dans d’autres versions, des points isolés signalent les valeurs atypiques, et les moustaches ne vont plus jusqu’aux extrêmes. Il faut donc savoir quelle version est utilisée avant d’interpréter leur longueur. Le graphique aide à comparer des groupes mesurés dans la même unité. Une boîte plus longue indique que la moitié centrale des valeurs y est plus étalée. Elle ne signifie pas que le groupe compte davantage d’observations : le rectangle contient toujours environ la moitié des données, quelle que soit sa longueur. 〔5, 4〕

## Repérer les valeurs atypiques

Une règle courante dans l’enseignement utilise l’écart interquartile pour fixer deux seuils. Le seuil bas se trouve à 1,5 fois l’écart au-dessous du premier quartile, le seuil haut à 1,5 fois l’écart au-dessus du troisième. Une valeur située hors de ces limites est considérée comme potentiellement atypique. Le manuel d’OpenStax l’applique à 13 prix immobiliers. Le seuil haut s’établit à 1 159 375 dollars, et une maison à 5 500 000 dollars le dépasse. Le seuil bas est négatif, si bien qu’aucun prix ne peut se trouver au-dessous. La règle signale une valeur, elle ne la condamne pas. Une valeur atypique peut provenir d’une erreur ou d’une anomalie, mais aussi apporter une information essentielle sur les données. Le manuel demande donc de toujours l’examiner. Dépasser le seuil ne suffit pas à justifier sa suppression. 〔4〕

## Choisir les bons indicateurs

L’[écart type](../../../../../f4/3e/4e/f8/article-f43e4ef838370e27481956fd/README.md) est une autre mesure de la dispersion, généralement présentée avec la moyenne. Le statisticien Stian Lydersen compare ces indicateurs sur un exemple fictif : les durées d’hospitalisation de 13 patients, de 3 à 62 jours. La moyenne est de 19 jours et l’écart type de 15,8 jours. La médiane est de 13 jours, les quartiles sont de 10 et 24 jours, et l’écart interquartile de 14 jours. Ces nombres ne répondent pas à la même question. Selon l’auteur, la médiane peut mieux décrire un séjour « typique », tandis que la moyenne convient mieux pour estimer un coût ou un besoin en personnel. Il juge aussi que l’écart interquartile seul informe moins que les deux quartiles. Ici, la médiane est plus proche du premier quartile que du troisième, ce qui révèle une distribution étirée vers les longues durées. Le seul nombre de 14 jours ne le montre pas. Certains chercheurs préfèrent la médiane et les quartiles lorsque les données ne suivent pas la loi normale, dont la courbe symétrique a la forme d’une cloche. Lydersen conteste toutefois l’idée que la moyenne et l’écart type seraient alors à proscrire. Il conseille de les donner, et d’y ajouter la médiane et les quartiles quand ils sont utiles. Il précise enfin que la médiane et les quartiles conviennent mal aux données réparties en quelques catégories seulement, par exemple codées de 1 à 4. 〔3〕

## Estimer un écart type manquant

Une méta-analyse réunit les résultats de plusieurs études. Pour des grandeurs mesurées sur une échelle continue, elle a besoin de la taille de l’échantillon, de la moyenne et de l’écart type de chaque étude. Or certains essais médicaux publient seulement la médiane, les valeurs extrêmes ou les quartiles. Il faut alors estimer les indicateurs absents. Un article de méthode paru en 2014 propose pour cela des formules qui tiennent compte de la taille de l’échantillon. Ses auteurs les ont testées sur des données simulées. Quand les valeurs extrêmes, les quartiles et la médiane sont tous connus, l’estimation de l’écart type est presque sans biais pour des données normales : elle ne s’écarte guère, en moyenne, de la vraie valeur. Pour des données simulées très asymétriques, l’erreur relative moyenne reste inférieure à 10 % pour la plupart des tailles d’échantillon. Ces résultats proviennent de simulations menées par les auteurs de la méthode, avec des distributions choisies à l’avance. Ils ne garantissent pas la même précision pour toute étude réelle. Un écart type ainsi obtenu reste une estimation, et l’écart interquartile ne doit pas être recopié à sa place : ce sont deux mesures différentes. 〔7, 3〕

## Fiche technique

- Calcul à partir des quartiles — Q3 − Q1 〔1〕

## Sources

1. NIST · Measures of Scale · Relevé documentaire du 22 décembre 2026 — https://www.itl.nist.gov/div898/handbook/eda/section3/eda356.htm — Interquartile range
2. Wolfram MathWorld · Quartile · Relevé documentaire du 22 décembre 2026 — https://mathworld.wolfram.com/Quartile.html — Définition et conventions
3. Mean and standard deviation or median and quartiles? \| Tidsskrift for Den norske legeforening · web-704f5de4b9777ca4 · 2026-12-26 · 0546343c3f5b9a8fc8dc5107dd6b942d8ec0710f0a94897eae4fca3606c408ba — https://tidsskriftet.no/en/2020/06/medisin-og-tall/mean-and-standard-deviation-or-median-and-quartiles
4. 2.3 Measures of the Location of the Data - Introductory Statistics \| OpenStax · web-5c920ce8a4fe1877 · 2026-12-26 · 0b554e14c67db4f274342ee82058b2168aab799e91adf9fa828ac8cfa0013914 — https://openstax.org/books/introductory-statistics/pages/2-3-measures-of-the-location-of-the-data
5. 2.4 Box Plots - Introductory Statistics \| OpenStax · web-54222db56d869036 · 2026-12-26 · a78f5bebe9723408114f383a7d3641c7f3a794cf1b351c32e8d40d877072926c — https://openstax.org/books/introductory-statistics/pages/2-4-box-plots
6. R: Sample Quantiles · web-c17bfb4641889f75 · 2026-12-26 · 2d35949daa4c1c6c56e3d05f94159c9af64c20aa598b161d2a3f6f92b442ee1d — https://search.r-project.org/R/refmans/stats/html/quantile.html
7. Estimating the sample mean and standard deviation from the sample size, median, range and/or interquartile range · PMC4383202 · 2026-12-26 · afa43b611b6fa96bdaaff78d89e6d4df0d660e721bf96d9e9d028dd79327dc3d — https://pmc-oa-opendata.s3.amazonaws.com/PMC4383202.1/PMC4383202.1.xml

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 1](revisions/1/README.md)
