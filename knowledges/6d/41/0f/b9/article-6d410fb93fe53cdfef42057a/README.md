# Quartile

[Catalogue](../../../../../README.md) · [Mathématiques](../../../../../navigation/mathematiques/README.md) · [Statistiques](../../../../../navigation/mathematiques/statistiques.md)

Les trois seuils appelés quartiles correspondent aux 25e, 50e et 75e centiles. Le deuxième quartile, au 50e centile, est la médiane. Les quartiles font partie des quantiles : à une proportion cumulée donnée, ils associent une valeur de la variable étudiée. 〔1, 2, 3〕

## Situer les observations

Les quartiles répartissent approximativement les observations ordonnées en quatre groupes. Ils sont pertinents pour repérer les valeurs qui marquent le premier quart, le milieu et les trois premiers quarts de la série au sens des rangs. 〔1, 2〕

## Comparer les seuils

Sur un échantillon fini, le rang recherché peut tomber entre deux observations ordonnées. Plusieurs méthodes permettent alors d’interpoler, avec des résultats qui peuvent différer, surtout sur les petits échantillons. Pour comparer des quartiles, il faut préciser la convention de calcul employée. 〔1, 2〕

## Quartiles d’une population

Il faut distinguer le quartile de la population étudiée de son estimation à partir d’un échantillon. Dans une population finie, on peut définir le quartile comme la plus petite valeur pour laquelle la proportion d’individus ayant une valeur inférieure ou égale à ce seuil atteint ou dépasse la proportion visée. Si de nombreux individus ont la même valeur, plusieurs quartiles peuvent coïncider : ces repères de rang ne garantissent pas des groupes de même effectif. Cette distinction entre le seuil de population et son estimation compte notamment dans les enquêtes, où l’on cherche à estimer les seuils sans observer tous les individus. 〔3〕

## Écart interquartile

L’intervalle interquartile va du premier au troisième quartile. Sa largeur, appelée [écart interquartile](../../../../../b6/a9/ac/bf/article-b6a9acbfc0d39832060ad50e/README.md), est obtenue en soustrayant le premier quartile du troisième. Elle mesure la dispersion dans la partie centrale de la distribution, et non l’étendue totale entre la plus petite et la plus grande valeur. 〔4〕

## Boîte à moustaches

Dans la boîte à moustaches de Tukey produite par R, les bords de la boîte sont deux seuils appelés « charnières ». Ils peuvent différer des quartiles inférieur et supérieur calculés séparément. Un trait dans la boîte marque la médiane. Avec le facteur usuel de 1,5, on calcule deux seuils : l’un à 1,5 fois la largeur de la boîte sous le bord inférieur, l’autre à la même distance au-dessus du bord supérieur. Ces seuils ne sont pas tracés. Les moustaches s’arrêtent aux observations les plus extrêmes qui ne franchissent pas ces seuils. Les observations au-delà de ces seuils sont représentées séparément comme des points atypiques selon cette règle. 〔4, 5, 6〕

## Fiche technique

- Centiles de référence — 25e, 50e et 75e 〔1〕

## Sources

1. Wolfram MathWorld · Quartile · Relevé documentaire du 22 décembre 2026 — https://mathworld.wolfram.com/Quartile.html — Définition et conventions
2. NIST · Percentiles · Relevé documentaire du 22 décembre 2026 — https://www.itl.nist.gov/div898/handbook/prc/section2/prc262.htm — Estimation et comparaison des conventions
3. Survey data integration for distribution function and quantile estimation · PMC13782165 · 2026-12-26 · 6c79426db277bfba713e35ce78315107d40b710cbcd40de0120c71cf927bb28f — https://pmc-oa-opendata.s3.amazonaws.com/PMC13782165.1/PMC13782165.1.xml
4. Become Competent within One Day in Generating Boxplots and Violin Plots for a Novice without Prior R Experience · PMC7712237 · 2026-12-26 · 9d5699a4efb8f639ad749058e8630c1795f29bdec1675e76e0ecdcdd9153d7dc — https://pmc-oa-opendata.s3.amazonaws.com/PMC7712237.1/PMC7712237.1.xml
5. R: Box Plot Statistics · web-694b561b3a99f47f · 2026-12-26 · 9defd9f742120d3015f0c2f011bcfd54e143a8858128f9e0c02b516057f672cd — https://stat.ethz.ch/R-manual/R-devel/library/grDevices/html/boxplot.stats.html
6. An exploratory data analysis of electroencephalograms using the functional boxplots approach · PMC4541028 · 2026-12-26 · b6a8207bf51d91b645b37ef598184a59b8394dc357662979acd9d7db3df1645f — https://pmc-oa-opendata.s3.amazonaws.com/PMC4541028.1/PMC4541028.1.xml

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 1](revisions/1/README.md)
