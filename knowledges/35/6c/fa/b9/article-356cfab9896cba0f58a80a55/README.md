# Moyenne arithmétique

[Catalogue](../../../../../README.md) · [Mathématiques](../../../../../navigation/mathematiques/README.md) · [Statistiques](../../../../../navigation/mathematiques/statistiques.md)

La moyenne arithmétique s’obtient en divisant la somme des valeurs par n, où n désigne le nombre d’observations et doit être strictement positif. Elle résume un ensemble de valeurs numériques par un seul nombre, mais ne renseigne pas à elle seule sur leur variabilité. Lorsque certaines observations doivent compter plus que d’autres, on emploie une [moyenne pondérée](../../../../../a1/59/67/a9/article-a15967a9b9ec39072b916f1c/README.md). 〔1, 2, 3〕

## Répartir le total

Lorsque chaque observation a le même poids, la moyenne donne la part que chacune recevrait si le total était réparti uniformément. Pour les valeurs 1, 2 et 9, le total de 12 se répartit en trois parts de 4. 〔1〕

## Situer le centre

Une valeur extrême peut éloigner la moyenne du centre usuel. Dans cette série, la médiane vaut 2 alors que la moyenne vaut 4. En remplaçant 9 par 90, la moyenne monte à 31 et la médiane reste à 2. 〔1〕

## Équilibrer les écarts

On peut se représenter la moyenne comme le point d’équilibre d’une balance. Plaçons les valeurs 1, 2, 6, 7 et 9 sur une règle graduée, avec le même poids pour chacune : la règle tient en équilibre sur 5, leur moyenne. Les écarts des valeurs situées au-dessous de 5 compensent exactement ceux des valeurs situées au-dessus. Cette propriété est générale. Si l’on soustrait la moyenne de chaque valeur et que l’on additionne les écarts en gardant leur signe, on obtient toujours zéro. Aucun autre nombre ne possède cette propriété pour la même série. L’exemple montre aussi que la moyenne n’est pas forcément une valeur observée, puisque 5 ne figure pas dans la série. L’équilibre n’indique pas non plus si les valeurs sont proches ou éloignées les unes des autres : la somme des écarts est nulle dans les deux cas. 〔2〕

## Pondérer les observations

Dans une moyenne pondérée, chaque valeur est multipliée par un poids qui fixe son influence. On additionne ces produits, puis on divise par la somme des poids, et non par le nombre de valeurs. Si tous les poids sont égaux, on retrouve la moyenne ordinaire. Un exercice de manuel en donne une illustration. Un marchand vend quatre qualités de thé à 32, 24, 10 et 2 dollars le kilogramme. Il en écoule respectivement 1 200, 3 150, 7 580 et 2 875 kilogrammes. Le prix moyen du kilogramme vendu, pondéré par ces quantités, est de 13,21 dollars. Le thé à 10 dollars, le plus vendu, pèse le plus dans le calcul. Une moyenne simple des quatre prix répondrait à une autre question, car elle ignorerait les quantités. Le même principe s’applique à un tableau qui indique combien de fois chaque valeur apparaît : ces effectifs servent de poids. Dans une moyenne de notes, les poids peuvent être les crédits attribués à chaque cours. Le résultat dépend donc du choix des poids, qu’il faut connaître pour l’interpréter. 〔3〕

## Indiquer dispersion et précision

Dans les publications scientifiques, la moyenne est souvent accompagnée d’un [écart type](../../../../../f4/3e/4e/f8/article-f43e4ef838370e27481956fd/README.md) ou d’une erreur type. Ces deux grandeurs ne disent pas la même chose. L’écart type décrit la dispersion des données. L’erreur type renseigne sur la précision de la moyenne calculée à partir d’un échantillon. Elle est égale à l’écart type divisé par la racine carrée du nombre d’observations. À dispersion égale, elle est donc plus petite dans un grand échantillon, sans que les données soient pour autant moins dispersées. Lorsque les données suivent une loi normale, dont la courbe en cloche est symétrique, environ 68 % des valeurs se trouvent à moins d’un écart type de la moyenne et 95 % à moins de deux. Ces proportions ne valent pas pour n’importe quelle série. Un article consacré aux limites de la loi normale en donne un exemple. Des concentrations d’[insuline](../../../../../cb/d6/a5/72/article-cbd6a5726d779912151b60bf/README.md) dans le sang de rats y sont résumées par une moyenne de 296 et un écart type de 172. Si ces données suivaient une loi normale, l’intervalle contenant 95 % des valeurs irait de -48 à 640, et 4 % des animaux auraient une concentration négative, ce qui est impossible. La moyenne n’est pas fausse pour autant : c’est la description symétrique de la dispersion qui ne convient pas. 〔4〕

## Recourir à la moyenne géométrique

Certaines données positives sont très asymétriques : beaucoup de valeurs modestes et quelques valeurs très élevées. Elles sont parfois bien décrites par une loi dite log-normale, ce qui signifie que leurs [logarithmes](../../../../../fd/7f/4f/6b/article-fd7f4f6bb6a31faef00ccc0e/README.md) suivent une loi normale. On peut alors calculer la moyenne arithmétique des logarithmes, puis revenir à l’échelle de départ. Le résultat est la [moyenne géométrique](../../../../../ba/0c/30/03/article-ba0c300372cd114f759f531d/README.md). Pour des données log-normales, la moyenne arithmétique est toujours supérieure à la moyenne géométrique, et l’écart grandit avec l’asymétrie. Dans l’exemple de l’insuline chez le rat, les auteurs de l’article estiment la moyenne géométrique à 256, contre 296 pour la moyenne arithmétique. Faute de disposer des mesures d’origine, ils l’ont déduite de la moyenne et de l’écart type publiés, en supposant une loi log-normale. Ces auteurs recommandent d’employer couramment la moyenne géométrique pour ce type de données, sauf si une autre loi les décrit mieux. Il s’agit de leur position, non d’une règle valable pour toutes les séries. Les deux moyennes ne mesurent pas la même grandeur : il faut donc préciser laquelle est utilisée. 〔4〕

## Combiner des estimations

La moyenne sert aussi à réunir plusieurs estimations d’une même grandeur. Un exemple célèbre est celui du savant britannique Francis Galton, qui étudia en 1906 des centaines d’estimations du poids d’un bœuf. Selon un article de recherche sur la « sagesse des foules », qui rappelle cet épisode, leur moyenne s’écartait de moins de 1 % du poids réel. Les auteurs ajoutent que la moyenne arithmétique était meilleure que chacune des estimations individuelles. Ce succès ne garantit pas que toute moyenne d’opinions soit juste. Pour que l’estimation collective soit exacte, soulignent les mêmes auteurs, les réponses doivent se répartir autour d’un centre, moyenne ou médiane, qui coïncide avec la vraie valeur. Les erreurs par excès et par défaut peuvent alors se compenser dans la moyenne. Si presque tous les participants se trompent dans le même sens, la moyenne conserve cette erreur commune. Cet épisode illustre un usage de la moyenne arithmétique ; il ne permet pas d’en dater l’origine. 〔5〕

## Fiche technique

- Diviseur pour n observations de même poids — n 〔1〕

## Sources

1. NIST · Measures of Location · Relevé documentaire du 22 décembre 2026 — https://www.itl.nist.gov/div898/handbook/eda/section3/eda351.htm — Mean, normal and skewed distributions
2. 7.2 Mean as a Balancing Point \| A Matrix Algebra Companion for Statistical Learning (matrix4sl) · web-df24a524310c89bc · 2026-12-26 · de217423e07feda2c1f7999e74be7498a8a055a2f7af54ce0ec574366b8dfa43 — https://www.gastonsanchez.com/matrix4sl/mean-as-a-balancing-point.html
3. 5.1.4: Weighted Mean \| Introductory Algebra · web-62ccec9ab7042149 · 2026-12-26 · b906f5ec0f44927f21c580457661bcc898b2b59686f66c2698c572869d2562b1 — https://courses.lumenlearning.com/uvu-introductoryalgebra/chapter/5-1-4-weighted-mean/
4. Problems with Using the Normal Distribution – and Ways to Improve Quality and Efficiency of Data Analysis · PMC3136454 · 2026-12-26 · f1916d770eed8b854726bb2a4a38a7a2981f7e51df58db35eb9884d4a4f20893 — https://pmc-oa-opendata.s3.amazonaws.com/PMC3136454.1/PMC3136454.1.xml
5. The motor Wisdom of the Crowd · PMC9532022 · 2026-12-26 · 82c789216d80dc2071249cf0e223dc569a826dcf22552fcd47343b2fc542d6e1 — https://pmc-oa-opendata.s3.amazonaws.com/PMC9532022.1/PMC9532022.1.xml

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 1](revisions/1/README.md)
