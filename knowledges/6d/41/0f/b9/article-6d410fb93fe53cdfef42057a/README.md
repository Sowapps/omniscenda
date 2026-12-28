# Quartile

[Catalogue](../../../../../README.md) · [Mathématiques](../../../../../navigation/mathematiques/README.md) · [Statistiques](../../../../../navigation/mathematiques/statistiques.md)

Les trois seuils appelés quartiles correspondent aux 25e, 50e et 75e centiles. Le deuxième quartile, au 50e centile, est la médiane. Les quartiles font partie des quantiles : à une proportion cumulée donnée, ils associent une valeur de la variable étudiée. Dans les études statistiques, le mot désigne aussi, par extension, chacun des quatre groupes que ces seuils délimitent : on parle alors du quartile le plus bas ou du quartile le plus élevé. Les écarts entre les trois seuils renseignent en outre sur l’asymétrie d’une distribution. 〔1, 2, 3, 7, 8〕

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

## Un calcul pas à pas

Prenons dix valeurs déjà rangées par ordre croissant : 1, 3, 6, 7, 10, 12, 14, 15, 22 et 120. Une méthode courante dans l’enseignement coupe la série en deux moitiés, puis cherche la médiane de chacune. Ici, la médiane de l’ensemble se place entre 10 et 12. La moitié basse contient donc 1, 3, 6, 7 et 10 : sa valeur centrale, 6, est le premier quartile. La moitié haute contient 12, 14, 15, 22 et 120 : sa valeur centrale, 15, est le troisième quartile. Avec un nombre impair de valeurs, la médiane est elle-même une observation. Il faut alors décider si on la compte dans les deux moitiés ou si on l’écarte des deux. Les deux variantes existent et peuvent donner des quartiles différents, alors qu’elles concordent toujours lorsque le nombre de valeurs est pair. 〔9〕

## Les réglages des logiciels

Deux logiciels peuvent afficher des quartiles différents pour les mêmes données sans que l’un d’eux se trompe. La documentation du logiciel statistique R en donne la mesure : sa fonction de calcul des quantiles propose 9 méthodes, appelées « types », décrites par Hyndman et Fan dans un article de 1996. Toutes s’appuient sur une ou deux observations voisines dans la série ordonnée. Les types 4 à 9 pratiquent une interpolation linéaire : ils placent le seuil entre ces deux observations, en proportion du rang visé. Aucun choix ne fait l’unanimité. D’après cette même documentation, R applique par défaut le type 7, Hyndman et Fan recommandaient le type 8, et d’autres auteurs ont défendu en 2014 le type 6. Le site pédagogique The Math Doctors, qui a comparé plusieurs méthodes sur de petites séries, juge qu’aucune n’est vraiment fausse et que les écarts deviennent négligeables pour de grands ensembles de données. Pour reproduire un résultat, mieux vaut donc connaître le logiciel et le réglage utilisés. 〔10, 9〕

## Valeurs extrêmes et loi normale

Les quartiles dépendent peu des valeurs les plus éloignées. Dans la série 1, 3, 6, 7, 10, 12, 14, 15, 22 et 120, on peut remplacer 120 par n’importe quelle valeur supérieure à 22 : avec la méthode des deux moitiés, le premier et le troisième quartile restent 6 et 15. L’étendue totale, elle, change aussitôt. C’est pourquoi l’écart interquartile est dit robuste. Cette qualité a une contrepartie : les quartiles seuls ne signalent pas la présence d’une valeur comme 120. Dans le cas particulier de la loi normale, dont la courbe en cloche est symétrique autour de la moyenne, les quartiles se déduisent de la moyenne et de l’[écart type](../../../../../f4/3e/4e/f8/article-f43e4ef838370e27481956fd/README.md), une mesure usuelle de la dispersion. Le premier quartile se trouve à environ 0,67 écart type sous la moyenne et le troisième à la même distance au-dessus. L’écart interquartile vaut alors environ 1,349 écart type. Ce rapport ne s’applique pas à toutes les distributions. Et des quartiles conformes à ces positions ne suffisent pas à prouver que des données suivent une loi normale. 〔9, 11, 8〕

## Mesurer l’asymétrie

La position de la médiane entre les deux autres quartiles indique si la partie centrale d’une distribution est déséquilibrée. Le coefficient d’asymétrie de Bowley, aussi associé au nom de Galton, en fait un nombre. On calcule la distance de la médiane au troisième quartile, on en retranche la distance du premier quartile à la médiane, puis on divise le résultat par l’écart interquartile. Le coefficient est compris entre -1 et 1. Il est positif si les valeurs s’étalent davantage entre la médiane et le troisième quartile, négatif dans le cas inverse, et nul si les deux distances sont égales. Il n’est pas défini quand le premier et le troisième quartile coïncident. Ce coefficient résiste bien aux valeurs extrêmes, mais il ne décrit que la moitié centrale des données. Deux séries ayant les mêmes quartiles reçoivent le même coefficient, même si leurs extrémités sont très différentes. Une valeur nulle ne garantit donc pas que toute la distribution soit symétrique. 〔8〕

## Comparer des groupes par quartile

En [épidémiologie](../../../../../df/60/99/f1/article-df6099f12ed71ede7b932d19/README.md), on répartit souvent les participants en quatre groupes selon leur niveau d’exposition, puis on compare le risque de maladie du groupe le plus bas à celui des autres. Un article méthodologique publié en 2012 dans BMC Medical Research Methodology critique cet usage, car il revient à supposer que le risque est le même pour toutes les personnes d’un groupe. Les auteurs citent une étude sur l’arsenic, mesuré dans des ongles de pied, et le cancer de la vessie. Les trois premiers groupes couvraient des teneurs de 0,014 à 0,161 μg/g, le dernier allait de 0,161 à 17,5 μg/g. Des expositions très inégales y étaient donc traitées comme équivalentes. Ce regroupement fait perdre de l’information et peut empêcher de détecter un lien réel. Les seuils dépendent aussi des données de chaque étude. L’article compare deux travaux sur le nombre d’opérations du cancer du côlon par hôpital. Dans l’un, le quartile le plus bas correspondait à 57 cas ou moins en 6 ans ; dans l’autre, à moins de 61 cas en 3 ans. Le même mot recouvrait ainsi des niveaux d’activité différents. Les auteurs ne rejettent pas tout découpage : ils s’en servent pour un premier examen des données. Pour l’analyse principale, ils conseillent de modéliser directement la relation entre l’exposition et le risque. Cette recommandation porte sur la recherche épidémiologique, et non sur l’emploi des quartiles pour décrire une série. 〔7〕

## Fiche technique

- Centiles de référence — 25e, 50e et 75e 〔1〕

## Sources

1. Wolfram MathWorld · Quartile · Relevé documentaire du 22 décembre 2026 — https://mathworld.wolfram.com/Quartile.html — Définition et conventions
2. NIST · Percentiles · Relevé documentaire du 22 décembre 2026 — https://www.itl.nist.gov/div898/handbook/prc/section2/prc262.htm — Estimation et comparaison des conventions
3. Survey data integration for distribution function and quantile estimation · PMC13782165 · 2026-12-26 · 6c79426db277bfba713e35ce78315107d40b710cbcd40de0120c71cf927bb28f — https://pmc-oa-opendata.s3.amazonaws.com/PMC13782165.1/PMC13782165.1.xml
4. Become Competent within One Day in Generating Boxplots and Violin Plots for a Novice without Prior R Experience · PMC7712237 · 2026-12-26 · 9d5699a4efb8f639ad749058e8630c1795f29bdec1675e76e0ecdcdd9153d7dc — https://pmc-oa-opendata.s3.amazonaws.com/PMC7712237.1/PMC7712237.1.xml
5. R: Box Plot Statistics · web-694b561b3a99f47f · 2026-12-26 · 9defd9f742120d3015f0c2f011bcfd54e143a8858128f9e0c02b516057f672cd — https://stat.ethz.ch/R-manual/R-devel/library/grDevices/html/boxplot.stats.html
6. An exploratory data analysis of electroencephalograms using the functional boxplots approach · PMC4541028 · 2026-12-26 · b6a8207bf51d91b645b37ef598184a59b8394dc357662979acd9d7db3df1645f — https://pmc-oa-opendata.s3.amazonaws.com/PMC4541028.1/PMC4541028.1.xml
7. Against quantiles: categorization of continuous variables in epidemiologic research, and its discontents · PMC3353173 · 2026-12-27 · 9fcb15f861023205ed000db3f502f3eeec110e5ca06076822a561d0ad4f3f05c — https://pmc-oa-opendata.s3.amazonaws.com/PMC3353173.1/PMC3353173.1.xml
8. A quantile definition for skewness - The DO Loop · web-9f67b72ed8195fcc · 2026-12-27 · 5a72ed1d26563a9d6d300a2b8230bdd23f57adc741a0eafed1c117f036917ae1 — https://blogs.sas.com/content/iml/2017/07/19/quantile-skewness.html
9. The Many Meanings of “Quartile” – The Math Doctors · web-86cf1261920de930 · 2026-12-27 · 658dec9d92757476658e6f206c18dd2b73a00671460586e1f1c6c6ffbe1ce1a9 — https://www.themathdoctors.org/the-many-meanings-of-quartile/
10. R: Sample Quantiles · web-1026e873fad995c3 · 2026-12-27 · 2d35949daa4c1c6c56e3d05f94159c9af64c20aa598b161d2a3f6f92b442ee1d — https://search.r-project.org/R/refmans/stats/html/quantile.html
11. Interquartile range - Wikipedia · web-d9ddc2ee70811d27 · 2026-12-27 · 04e46207c0ad7354e42020499e45afe9fb8cdf3f2d039d9bcd17e1d96a9c7b55 — https://en.wikipedia.org/wiki/Interquartile\_range

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 2](revisions/2/README.md)
- [Version 1](revisions/1/README.md)
