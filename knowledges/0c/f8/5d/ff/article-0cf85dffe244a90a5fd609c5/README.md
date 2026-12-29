# Variance

[Catalogue](../../../../../README.md) · [Mathématiques](../../../../../navigation/mathematiques/README.md) · [Statistiques](../../../../../navigation/mathematiques/statistiques.md)

La variance corrigée mesure la dispersion d’un échantillon autour de sa moyenne. Elle s’exprime dans le carré de l’unité des observations. Calculée sur un échantillon, elle sert aussi à estimer la variance de la population dont celui-ci est issu. Cette dernière décrit la dispersion de toutes les valeurs de la population, et non d’une partie d’entre elles. 〔1, 2〕

## Calculer la variance

Pour n observations, avec n supérieur à un, on additionne les carrés des écarts à la moyenne et on divise par n moins un. Les carrés empêchent les écarts de signes opposés de se compenser. Pour 2 et 4 [mètres](../../../../../5d/a7/65/ee/article-5da765ee39ffac074e923321/README.md), la moyenne est de 3 mètres, les carrés valent chacun 1 mètre carré et la variance corrigée vaut 2 mètres carrés. 〔1〕

## Interpréter la dispersion

Elle résume la dispersion si aucun écart ne domine. Une valeur extrême peut toutefois dominer le résultat et donner une impression trompeuse de la dispersion des autres observations. Sa racine, l’[écart type](../../../../../f4/3e/4e/f8/article-f43e4ef838370e27481956fd/README.md), rétablit l’unité initiale. 〔1〕

## Population entière ou échantillon

Le diviseur dépend de ce que les données représentent. Lorsqu’un recensement fournit toutes les valeurs d’une population, on mesure les écarts par rapport à la moyenne de cette population et on divise la somme de leurs carrés par le nombre total de valeurs. Le résultat, noté σ², est alors la variance de la population : il n’y a rien à estimer. Lorsque les données ne forment qu’un échantillon, on emploie la variance corrigée, notée s², comme estimation de σ². Un même tableau de nombres peut donc donner deux résultats différents selon la question posée. Les notes d’une classe entière, par exemple, forment une population si l’on ne s’intéresse qu’à cette classe. Elles deviennent un échantillon si l’on s’en sert pour estimer la dispersion dans un ensemble plus vaste. Dans ce second cas, l’estimation n’est utile que si la classe ressemble suffisamment à cet ensemble : la correction du diviseur ne répare pas un échantillon mal choisi. Dans les deux cas, la variance ne peut pas être négative. Elle est nulle lorsque toutes les valeurs sont identiques et augmente à mesure que les valeurs s’éloignent de leur moyenne. 〔2〕

## Pourquoi corriger le diviseur

La correction, dite de Bessel, tient à ce que la vraie moyenne de la population est en général inconnue. On la remplace par la moyenne de l’échantillon, calculée avec les observations mêmes dont on mesure ensuite les écarts. Si l’on divisait simplement par le nombre n d’observations, on obtiendrait en moyenne une valeur trop faible, égale à la variance de la population multipliée par (n − 1)/n. Diviser par n − 1 compense exactement ce facteur. Celui-ci se rapproche de un quand n augmente : le choix du diviseur compte donc surtout pour les petits échantillons. On dit que la variance corrigée est un estimateur « sans biais ». Cela signifie que, si l’on pouvait répéter indéfiniment le tirage d’échantillons de même taille, la moyenne des résultats serait égale à la variance de la population. Un échantillon particulier peut néanmoins donner une valeur trop haute ou trop basse. La démonstration suppose en outre des observations indépendantes et de même loi, c’est-à-dire sans influence les unes sur les autres et soumises aux mêmes probabilités. Elle ne garantit pas ce résultat pour des données qui s’écartent de ces conditions. Elle ne porte par ailleurs que sur la variance : on ne peut pas en conclure que l’écart type, sa racine carrée, est lui aussi estimé sans biais. 〔3, 2〕

## Additionner des variations

En calcul des probabilités, la variance décrit aussi la dispersion d’une grandeur aléatoire, comme le résultat d’un dé. Elle est alors la moyenne théorique du carré de l’écart entre cette grandeur et son espérance, c’est-à-dire sa propre moyenne théorique. Elle possède une propriété précieuse : la variance de la somme de grandeurs indépendantes est la somme de leurs variances. Cette règle n’est pas valable dans tous les cas, car la dispersion d’une somme dépend du lien entre les grandeurs additionnées. Deux jeux de dés le montrent. Dans le premier, on additionne deux lancers indépendants. Dans le second, on double le résultat d’un seul lancer. Un premier résultat élevé peut être tempéré par un second plus faible dans le premier jeu, jamais dans le second. Le double d’un lancer est donc plus dispersé que la somme de deux lancers. Quand les grandeurs sont liées, il faut tenir compte de leur covariance, une quantité qui traduit leur tendance à varier ensemble, dans le même sens ou en sens opposés. Pour deux grandeurs, on ajoute à la somme des variances le double de la covariance, qui peut être positive ou négative. L’indépendance entraîne une covariance nulle, mais une covariance nulle ne prouve pas l’indépendance. L’addition simple concerne les variances de grandeurs indépendantes, et non leurs écarts types. Quand on additionne de plus en plus d’observations indépendantes et de même loi, l’écart type de la somme augmente donc moins vite que leur nombre. 〔2, 4, 5〕

## Comparer les variances de plusieurs groupes

Deux échantillons ont rarement exactement la même variance, même s’ils proviennent de populations également dispersées. Des tests statistiques aident à juger si la différence observée dépasse ce que le hasard rend plausible. Les plus classiques, le test F et le test de Bartlett, reposent sur l’hypothèse que les données suivent une loi normale, dont la courbe a la forme d’une cloche. Une étude de Xuan Li et de ses collègues, publiée en 2015 dans la revue PLOS ONE et consacrée à la méthylation de l’[ADN](../../../../../54/9c/66/a0/article-549c66a012cfbe374e15e956/README.md), une modification chimique de cette molécule, a comparé 7 tests sur des données simulées, avec 20, 50 ou 200 sujets par groupe. Le test F et celui de Bartlett étaient les plus performants avec des données normales. Avec des données non normales, ils annonçaient trop souvent une différence inexistante : leur taux d’erreur dépassait le seuil prévu de 0,05. Les valeurs extrêmes les perturbaient aussi davantage que les autres tests. Celui de Brown-Forsythe, conçu pour mieux résister à ces écarts, respectait ce seuil dans la quasi-totalité des 48 scénarios tout en gardant une assez bonne capacité à détecter les vraies différences. Ces résultats dépendent des situations simulées et ne désignent pas un test idéal pour toutes les données. Les auteurs rappellent aussi qu’une valeur extrême peut venir d’un problème technique ou porter une information biologique importante. Quand aucun jeu de données indépendant ne permet de trancher, ils proposent de refaire l’analyse avec plusieurs tests sur de nouveaux échantillons tirés au hasard parmi les données disponibles. Un résultat qui se maintient d’un échantillon et d’un test à l’autre leur paraît plus rassurant. 〔6〕

## Fiche technique

- Diviseur de la variance corrigée d’un échantillon de taille n &gt; 1 — n − 1 〔1〕

## Sources

1. NIST · Measures of Scale · Relevé documentaire du 22 décembre 2026 — https://www.itl.nist.gov/div898/handbook/eda/section3/eda356.htm — Variance et standard deviation
2. 2.7 Measures of the Spread of the Data - Introductory Business Statistics 2e \| OpenStax · web-673ebb729a84bab1 · 2026-12-26 · 41ff39652c788d2298565bf7b1dea70f1cd85ca70528a5b9fc23b56a2e850bf3 — https://openstax.org/books/introductory-business-statistics-2e/pages/2-7-measures-of-the-spread-of-the-data
3. Proof of Bessel's Correction · web-c67119a5e1ae0206 · 2026-12-26 · 4a24d12f3bdd1d9d3939a522f7d8b2004539966818d5298a13bc35c5ee1dfa01 — https://gregorygundersen.com/blog/2019/01/11/bessel/
4. 7.1. Sums of Independent Random Variables — Data 88S Textbook · web-f8d988e1219dd176 · 2026-12-26 · dddbde0e2a77c253612814b9f369894bc88b13876ab329aa1af310cd95a79624 — https://data88s.org/textbook/content/Chapter\_07/01\_Sums\_of\_Independent\_Random\_Variables.html
5. 2.8. Calculations with Random Variables — Machine Learning 0 documentation · web-82109e6b5c3bd801 · 2026-12-26 · c08364ba06009b908393b704d6eb00f76a599c2cb80e8a6d4059f449042540e8 — https://staff.fnwi.uva.nl/r.vandenboomgaard/MachineLearning/LectureNotes/ProbabilityStatistics/rvCalculations.html
6. A Comparative Study of Tests for Homogeneity of Variances with Application to DNA Methylation Data · PMC4684215 · 2026-12-26 · 1546e924677a20c1899467a7f02aec8b7ed6537c7244416a76aa98417d8fe4a1 — https://pmc-oa-opendata.s3.amazonaws.com/PMC4684215.1/PMC4684215.1.xml

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 1](revisions/1/README.md)
