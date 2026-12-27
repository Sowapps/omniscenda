# Écart type

[Catalogue](../../../../../README.md) · [Mathématiques](../../../../../navigation/mathematiques/README.md) · [Statistiques](../../../../../navigation/mathematiques/statistiques.md)

L’écart type est la racine carrée de la [variance](../../../../../0c/f8/5d/ff/article-0cf85dffe244a90a5fd609c5/README.md). Il résume les écarts à la moyenne et s’exprime dans la même unité que les observations. L’écart type peut décrire la dispersion des mesures entre personnes ou, par exemple, celle des scores obtenus par une même personne à plusieurs tests. Pour toute distribution dont la variance est finie, connaître la moyenne et l’écart type suffit à fixer un plafond à la part des valeurs très éloignées de la moyenne. Le terme anglais correspondant, « standard deviation », est attribué à Karl Pearson, l’un des fondateurs de la revue de statistique Biometrika, et date de la fin du XIXe siècle. 〔1, 2, 3, 8, 9, 10〕

## Mesurer la dispersion

Dans le calcul usuel sur un échantillon de n observations, où n est supérieur à un, on additionne les carrés des écarts à la moyenne de l’échantillon, puis on divise par n moins un avant de prendre la racine carrée. 〔1〕

## Peser les grands écarts

Le passage au carré donne beaucoup de poids aux grands écarts. Avec une distribution à queues lourdes, l’écart type peut alors donner une impression trompeuse de l’étalement central. Un indicateur plus résistant, comme l’[écart interquartile](../../../../../b6/a9/ac/bf/article-b6a9acbfc0d39832060ad50e/README.md), peut être nécessaire. 〔1〕

## Variabilité et répétition des mesures

La dispersion des valeurs observées à un moment donné ne renseigne pas à elle seule sur la stabilité des mesures d’une occasion à l’autre. Dans l’étude « Reproducibility of domain-specific physical activity over two seasons in children », menée dans l’ouest de la Norvège, les chercheurs ont présenté séparément la moyenne et l’écart type des niveaux d’activité en hiver et au printemps. Pour examiner la concordance des mesures, ils ont étudié les différences entre les mesures appariées pour chaque enfant. Les résultats peuvent dépendre du contraste entre les saisons et ne se transposent pas nécessairement aux régions où ce contraste est moins marqué. 〔2〕

## Dispersion relative à la moyenne

Le coefficient de variation est le rapport de l’écart type à la moyenne. Il est indéfini si la moyenne est nulle. Un simple déplacement du zéro de l’échelle change la moyenne sans modifier l’écart type. Il peut donc modifier le coefficient, voire le rendre indéfini si la nouvelle moyenne est nulle. Si l’écart type est nul, le coefficient reste nul tant que la moyenne ne l’est pas. Dans l’étude comparative « Intraindividual standard deviation vs. Coefficient of variation », les chercheurs ont calculé les deux indicateurs pour chaque participant après avoir ramené les résultats de plusieurs tests cognitifs à une échelle commune, celle des scores T. La comparaison vaut donc pour l’échelle utilisée. Dans ce groupe, les critères de comparaison des modèles ont favorisé le modèle qui tenait compte de l’écart type, du score moyen et de leur interaction plutôt que celui qui utilisait le coefficient de variation seul. Ce résultat concernait à la fois la distinction entre participants sans trouble cognitif et participants ayant un trouble cognitif léger de type amnésique, et l’épaisseur du cortex entorhinal. 〔3〕

## Position par rapport à une référence

Un score standardisé, ou score z, peut situer une mesure individuelle par rapport à une distribution de référence. Le calculateur pédiatrique fondé sur les courbes italiennes d’indice de masse corporelle (IMC) situe l’IMC sur une échelle transformée qui tient compte de l’asymétrie de la distribution de référence pour l’âge et le sexe. Il n’indique pas de combien d’écarts types la mesure s’écarte de la moyenne de l’IMC brut. Une même valeur d’IMC peut ainsi correspondre à des scores différents selon l’âge et le sexe de référence. Les données de ces courbes ont été recueillies de 1994 à 2004 ; leur représentativité pour la population pédiatrique italienne actuelle reste incertaine. 〔4〕

## Calcul en population et repères d’interprétation

Pour calculer l’écart type d’une population entière, on prend les écarts à la moyenne de cette population. On additionne leurs carrés, on divise la somme par le nombre total d’observations, puis on prend la racine carrée. L’erreur type de la moyenne décrit la dispersion des moyennes d’un échantillon à l’autre, et non celle des observations individuelles. Pour une loi normale, environ 68 %, 95 % et 99,7 % des valeurs se trouvent respectivement à moins d’un, de deux et de trois écarts types de la moyenne. 〔5, 6, 7〕

## Un exemple et son calcul par ordinateur

Prenons un échantillon de quatre valeurs : 4, 7, 13 et 16. Leur moyenne est 10. La variance calculée avec la division par n moins un vaut 30 ; l’écart type est donc la racine carrée de 30. Une formule algébriquement équivalente évite de calculer d’abord la moyenne : elle utilise la somme des valeurs et celle de leurs carrés, puis effectue une soustraction. Sur ordinateur, elle peut pourtant échouer. Les nombres y sont conservés avec une précision limitée. Si les deux termes à soustraire sont très grands et presque égaux, l’essentiel des chiffres utiles disparaît. Ce risque est particulièrement élevé quand l’écart type est petit par rapport à la moyenne. Ajouter un même très grand nombre aux quatre valeurs de l’exemple ne change pas leur dispersion. La formule raccourcie peut alors donner une variance négative, ce qui est impossible pour une moyenne de carrés. Calculer d’abord la moyenne, puis les écarts, redonne 30 dans cet exemple. Une méthode due à Welford met à jour la moyenne et la somme des carrés des écarts à chaque nouvelle valeur. Elle ne lit les données qu’une fois et résiste beaucoup mieux à cette perte de précision. 〔11〕

## Estimer sans biais : la correction de Bessel

On note souvent σ l’écart type d’une population et s celui d’un échantillon, qui sert à l’estimer. La division par n moins un, appelée correction de Bessel, tient au fait que la moyenne de la population est inconnue. On la remplace par celle de l’échantillon, calculée à partir des mêmes observations, ce qui fait perdre un « degré de liberté », c’est-à-dire une information indépendante. Sans correction, la variance estimée est trop faible en moyenne. Par exemple, pour des échantillons de 5 observations tirés d’une population de variance 10, la division par 5 donne en moyenne un résultat inférieur à 10, alors que la division par 4 donne 10 en moyenne. Cette correction supprime le biais de la variance lorsque les observations sont tirées indépendamment. Elle ne supprime pas tout à fait celui de l’écart type : à cause de la racine carrée, s reste en moyenne un peu inférieur à σ. Pour des données normales, il existe un facteur correctif, et ce biais devient négligeable quand l’échantillon grandit. Aucun facteur ne convient à toutes les distributions. L’absence de biais n’est pas le seul critère possible. Diviser par n peut parfois réduire l’erreur quadratique moyenne, qui combine le biais et la variabilité de l’estimation. Par ailleurs, si des mesures successives se ressemblent parce qu’elles sont corrélées positivement, le calcul habituel tend à sous-estimer la variabilité réelle, même avec la correction de Bessel. 〔12, 13〕

## Une garantie au-delà de la loi normale

Les proportions propres à la loi normale ne s’appliquent pas à n’importe quelles données. L’inégalité de Bienaymé-Tchebychev fournit une garantie bien plus générale, valable dès que la moyenne et la variance de la distribution sont définies et finies. Elle affirme que la probabilité de s’écarter de la moyenne de plus de k écarts types ne dépasse pas 1/k². Au moins 75 % des valeurs se trouvent donc à deux écarts types au plus de la moyenne, et au moins 88,88 % à trois écarts types au plus. Supposons que des articles comptent en moyenne 1000 mots, avec un écart type de 200 mots. Sans rien savoir d’autre de la distribution, on peut affirmer qu’un article choisi au hasard a au moins 75 % de chances de compter entre 600 et 1400 mots. Ces pourcentages sont des minimums, et non des estimations de la proportion réelle, qui peut être nettement plus élevée. Pour une loi normale, 95 % des valeurs se trouvent déjà à environ 1,96 écart type au plus de la moyenne. L’inégalité est donc peu précise lorsque la forme de la distribution est connue. Pour k égal à un, elle n’apprend rien. Enfin, elle porte sur la moyenne et l’écart type de la distribution elle-même : quand on ne dispose que de valeurs estimées sur un échantillon, les bornes doivent être un peu plus larges. 〔8〕

## Quand l’écart type n’est pas publié

Certains essais médicaux ne publient que la médiane, les valeurs extrêmes ou les [quartiles](../../../../../6d/41/0f/b9/article-6d410fb93fe53cdfef42057a/README.md), qui délimitent la moitié centrale des données. Or une méta-analyse, qui combine les résultats de plusieurs études, a généralement besoin de la moyenne et de l’écart type lorsque le résultat est une grandeur continue. Il faut alors estimer ce dernier. Des règles simples divisent l’étendue, soit la différence entre le maximum et le minimum, par quatre ou par six. Une étude parue en 2014 dans BMC Medical Research Methodology montre leur faiblesse. Pour des données normales, l’étendue tend à croître avec le nombre d’observations. Un diviseur fixe ne convient donc qu’autour d’une certaine taille d’échantillon : environ 27 observations pour quatre, environ 463 pour six. Les auteurs proposent des formules qui tiennent compte de cette taille et, si on les connaît, des quartiles. Dans leurs simulations, elles donnent une estimation presque sans biais pour des données normales et légèrement biaisée pour des données asymétriques. Ces résultats portent sur des erreurs moyennes et sur les quelques distributions testées, et les auteurs y évaluent leur propre méthode. Un écart type ainsi reconstitué reste une approximation, moins sûre que la valeur calculée à partir des données individuelles. 〔14〕

## Naissance du terme

Le nom est plus récent que l’idée. Selon une étude historique déposée sur arXiv, Karl Pearson a introduit « standard deviation » en 1894. Une page de l’université du Vermont, adaptée d’archives d’histoire des mathématiques, donne plutôt 1893. Ces deux sources s’accordent donc sur l’auteur, mais pas sur l’année. D’après l’étude déposée sur arXiv, des auteurs antérieurs désignaient déjà cette grandeur par d’autres noms, mais employaient plus souvent deux autres unités de dispersion. La première, l’erreur probable, est l’écart à la moyenne qu’une valeur a autant de chances de dépasser que de ne pas atteindre. Pour une loi normale, elle vaut environ 0,6745 écart type. La seconde, le module, est plus grande que l’écart type : deux modules correspondent à environ 2,8 écarts types. Le nouveau terme n’a pas aussitôt remplacé les anciens usages. La même étude indique que l’erreur probable était encore très employée dans les premières décennies du XXe siècle, y compris par Pearson et son école. Elle relève que l’écart type l’avait entièrement supplantée dans le manuel de statistique publié par Ronald Fisher en 1925. Elle attribue enfin l’expression « standard error », ou erreur type, à George Udny Yule, qui l’a introduite en 1897 pour désigner l’écart type d’une estimation. 〔9, 10〕

## Fiche technique

- Unité de l’écart type — Celle des observations 〔1〕

## Sources

1. NIST · Measures of Scale · Relevé documentaire du 22 décembre 2026 — https://www.itl.nist.gov/div898/handbook/eda/section3/eda356.htm — Variance, standard deviation et distributions à queues lourdes
2. Reproducibility of domain-specific physical activity over two seasons in children · PMC6029381 · 2026-12-26 · ac9838d08c82cb47833aea9f89b09213ee84acbf515170d7a1a3876ebabe2034 — https://pmc-oa-opendata.s3.amazonaws.com/PMC6029381.1/PMC6029381.1.xml
3. Intraindividual standard deviation vs. Coefficient of variation: a comparative analysis of late‐life cognitive dispersion · PMC12738009 · 2026-12-26 · 73f201697cd6e03aa86de431c72d9fc2f4cc92691c102e5f30b3ac7d4f1f896b — https://pmc-oa-opendata.s3.amazonaws.com/PMC12738009.1/PMC12738009.1.xml
4. An interactive web-based tool for computing BMI standard deviation scores in Italian children and adolescents using national growth references · PMC13658362 · 2026-12-26 · 130044274e64bbfc2f4f07f177599378a64857cfb5250da117ff7cc20970e84d — https://pmc-oa-opendata.s3.amazonaws.com/PMC13658362.1/PMC13658362.1.xml
5. 2.7 Measures of the Spread of the Data - Introductory Statistics 2e \| OpenStax · web-ef1086b81b62529a · 2026-12-26 · 3a57364a539d608b3798b9dd63d41f81b8200d536c2af5591ccef94296b531a9 — https://openstax.org/books/introductory-statistics-2e/pages/2-7-measures-of-the-spread-of-the-data
6. 6.1 The Standard Normal Distribution - Introductory Statistics 2e \| OpenStax · web-d823285a20140604 · 2026-12-26 · bef2256e505b86c4e4319b5f06ff77714ef16ba059788377889c85025a9015a9 — https://openstax.org/books/introductory-statistics-2e/pages/6-1-the-standard-normal-distribution
7. 68–95–99.7 rule - Wikipedia · web-9f7db4542ad75879 · 2026-12-26 · 249e8962df1a6e3a61496a0a2eeec09cbb6ab12698058203204af4d2c8300c71 — https://en.wikipedia.org/wiki/68%E2%80%9395%E2%80%9399.7\_rule
8. Chebyshev's inequality - Wikipedia · web-5b36513999b0ac42 · 2026-12-27 · 27e57ccbfbc8b1d6c86ebfda685cca473e77cb3be385d36524b1d7d4eaaa7c4b — https://en.wikipedia.org/wiki/Chebyshev\_inequality
9. \[2610.06233\] On the nineteenth-century origins of significance testing and p-hacking · web-5110c75605480176 · 2026-12-27 · cad3ed8486701645691699df4432624f430cfe917812f809e7e9a6017d9b38c5 — https://ar5iv.labs.arxiv.org/html/2610.06233
10. Pearson · web-242ba50b4cb19607 · 2026-12-27 · 99c8ba828a050ed797d9360b85f07d7e87a04c30b843e2cffadb187df619dfe6 — https://www.uvm.edu/\~rsingle/stats/Pearson.html
11. Algorithms for calculating variance - Wikipedia · web-a479dc543d2b9998 · 2026-12-27 · ec848aa852aa0ece1006ccf567422f0fa1df65cf88c88aa57ffc22eedf874efa — https://en.wikipedia.org/wiki/Algorithms\_for\_calculating\_variance
12. \[2503.22333\] On Bessel’s Correction: Unbiased Sample Variance, the Bariance, and a Novel Runtime-Optimized Estimator · web-464acbf44fdeb2a5 · 2026-12-27 · a7fe822ff493b674ed562ef480aeec84c52bb9c2d838b5197aa756eb67931c73 — https://ar5iv.labs.arxiv.org/html/2503.22333
13. Unbiased estimation of standard deviation - Wikipedia · web-e4a9adc6f61c1b83 · 2026-12-27 · 93152298943b23fa80932acbd0216b5b866d12321a4b71f0b3c411fdcb79f1f1 — https://en.wikipedia.org/wiki/Unbiased\_estimation\_of\_standard\_deviation
14. Estimating the sample mean and standard deviation from the sample size, median, range and/or interquartile range · PMC4383202 · 2026-12-27 · afa43b611b6fa96bdaaff78d89e6d4df0d660e721bf96d9e9d028dd79327dc3d — https://pmc-oa-opendata.s3.amazonaws.com/PMC4383202.1/PMC4383202.1.xml

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 2](revisions/2/README.md)
- [Version 1](revisions/1/README.md)
