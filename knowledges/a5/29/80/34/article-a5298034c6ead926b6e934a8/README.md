# Intervalle de confiance

[Catalogue](../../../../../README.md) · [Mathématiques](../../../../../navigation/mathematiques/README.md) · [Statistiques](../../../../../navigation/mathematiques/statistiques.md)

Un intervalle de confiance exprime la précision liée à l’échantillonnage lorsqu’on estime un paramètre tel qu’une moyenne. Pour une moyenne ou une proportion, il se présente souvent comme une estimation tirée de l’échantillon, assortie d’une marge d’erreur de part et d’autre. Son calcul repose sur un modèle statistique : si les hypothèses de ce modèle sont fausses, l’incertitude réelle peut être plus grande que ne le suggèrent les bornes. 〔1, 2, 3, 4〕

## Comprendre la procédure

Si l’on répétait les prélèvements sous les hypothèses du modèle, environ 95 % des intervalles construits par la même procédure au niveau de confiance de 95 % contiendraient le paramètre fixe. Pour une moyenne, à dispersion et niveau de confiance égaux, davantage de données resserrent en général l’intervalle. 〔1〕

## Lire les bornes

Une fois l’intervalle calculé, le paramètre fixe se trouve entre ses bornes ou en dehors. Lire le niveau de confiance comme la probabilité que cet intervalle précis le contienne, ou comme la proportion d’individus comprise entre les bornes, serait trompeur. 〔1〕

## Du calcul à l’exemple chiffré

Pour estimer la moyenne d’une population, on calcule d’abord celle de l’échantillon. On lui retranche puis on lui ajoute une marge d’erreur, qui dépend du niveau de confiance choisi, de la taille de l’échantillon et de l’[écart type](../../../../../f4/3e/4e/f8/article-f43e4ef838370e27481956fd/README.md), une mesure de la dispersion des valeurs autour de leur moyenne. Un exercice du manuel universitaire OpenStax en donne une illustration. Des notes d’examen suivent une loi normale, c’est-à-dire une répartition symétrique en forme de cloche, dont l’écart type est supposé connu et égal à trois points. Un échantillon aléatoire de 36 notes a pour moyenne 68. L’intervalle à 90 % va de 67,18 à 68,82 ; celui à 95 %, de 67,02 à 68,98. Avec les mêmes données, un niveau de confiance plus élevé donne donc un intervalle plus large. Le choix de ce niveau est un compromis : on gagne en fréquence de réussite de la procédure, on perd en finesse. En pratique, l’écart type de la population est rarement connu. On le remplace par celui de l’échantillon, ce qui rend le calcul moins sûr, surtout quand les données sont peu nombreuses. William Gosset, qui travaillait pour la brasserie Guinness à Dublin, s’est heurté à ce problème. La loi de probabilité qu’il a établie, dite loi de Student d’après son pseudonyme, tient compte de la taille de l’échantillon. Son emploi suppose un échantillon aléatoire simple et une population à peu près normale. 〔2, 5〕

## Proportions et sondages

La même démarche s’applique à une proportion, avec d’autres formules. Le manuel OpenStax prend l’exemple d’un sondage électoral qui attribue 40 % des voix à un candidat, à trois points près. Au niveau de confiance de 95 %, souvent retenu pour ces enquêtes, l’intervalle va de 0,37 à 0,43 lorsque la proportion est exprimée entre zéro et un. La méthode de base présentée par ce manuel utilise une approximation par la loi normale. Elle n’y est admise que si l’échantillon compte plus de cinq réponses de chaque type, par exemple plus de cinq « oui » et plus de cinq « non ». Une autre difficulté tient à ce que la vraie proportion est inconnue : il faut l’estimer pour calculer la marge, et l’écart type que l’on en déduit peut être inexact. Le manuel propose une correction, dite « plus quatre », qui consiste à ajouter quatre réponses fictives, deux de chaque type, avant le calcul. La marge ainsi obtenue suppose que les personnes interrogées ont été choisies au hasard. Elle ne mesure pas l’erreur due à un recrutement déséquilibré. 〔3, 4〕

## Comparer des résultats sans se tromper

Si le modèle est correct, les valeurs comprises dans un intervalle à 95 % peuvent être considérées comme plus compatibles avec les données que celles situées au-dehors. L’intervalle est ainsi lié aux tests statistiques, qui calculent une valeur P : plus celle-ci est faible, moins les données s’accordent avec l’hypothèse testée et le reste du modèle. Il réunit en général les valeurs dont le test donne P supérieur à 0,05. Ce seuil est conventionnel. Une valeur située hors des bornes n’est donc pas réfutée pour autant, et une valeur située à l’intérieur n’est pas démontrée. Le chevauchement de deux intervalles prête aussi à confusion. Un guide consacré aux erreurs d’interprétation des tests donne l’exemple de deux moyennes dont les intervalles à 95 % sont (1,04 ; 4,96) et (4,16 ; 19,84). Ils se recouvrent, et pourtant le test de l’absence de différence donne P = 0,03. Pour comparer deux groupes, il faut estimer et tester directement leur différence. En revanche, si deux intervalles à 95 % ne se recouvrent pas, le test fondé sur les mêmes hypothèses donne P inférieur à 0,05. Enfin, l’intervalle ne prédit pas où tomberont 95 % des estimations futures. Selon le même guide, pour deux études indépendantes de même précision, sans biais et aux estimations de loi normale, la probabilité que l’intervalle à 95 % de la première contienne l’estimation de la seconde est de 83 %. 〔4, 6〕

## Ce que la largeur ne dit pas

Un intervalle étroit n’est pas toujours une garantie d’exactitude. Les calculs courants supposent que les sujets observés ont été sélectionnés au hasard, ou les traitements attribués au hasard, et que les données manquantes le sont elles aussi au hasard, une fois pris en compte certains facteurs mesurés. Si ces hypothèses ne tiennent pas, rien n’assure que la procédure atteigne la fréquence de réussite annoncée. Le guide déjà cité avertit que l’intervalle ne donne qu’une mesure de l’incertitude dans le meilleur des cas. Le lien entre largeur et précision est lui-même débattu. Pour les auteurs de ce guide, la largeur mesure directement la précision de l’estimation lorsque le modèle est correct. Un article critique, dont le titre anglais dénonce l’erreur de « placer sa confiance dans les intervalles de confiance », soutient au contraire que ce lien n’est pas garanti par la théorie. Il décrit des procédures particulières qui peuvent produire un intervalle vide ou extrêmement étroit alors que le paramètre reste mal connu. Ces cas montrent qu’il faut savoir comment un intervalle a été construit ; ils n’établissent pas que les intervalles usuels pour une moyenne présentent ce défaut. 〔4, 6〕

## Origines, débats et approche bayésienne

Le statisticien Jerzy Neyman a exposé la théorie des intervalles de confiance dans l’entre-deux-guerres. D’après l’article critique cité plus haut, qui reproduit des extraits de la discussion, elle a aussitôt suscité des réserves. Bowley doutait qu’elle réponde à la question que l’on se pose, à savoir la chance que le paramètre soit entre les bornes. Fisher craignait des conclusions en apparence contradictoires, faute d’un résultat unique. Selon cet article, le but de Neyman était autre : fixer une règle de conduite qui maîtrise la fréquence des erreurs, et non mesurer une croyance. L’intervalle de crédibilité, issu de la statistique bayésienne, répond plus directement à la question de Bowley. On peut lui attribuer, par exemple, une probabilité de 95 % de contenir la vraie valeur. Il faut pour cela ajouter une hypothèse, appelée loi a priori, qui décrit les valeurs jugées plausibles avant l’examen des données. Le résultat dépend donc aussi de ce choix. La fréquence des contresens est, elle aussi, discutée. Une enquête de Hoekstra et ses collègues, publiée en 2014 et connue ici par une étude qui l’a réanalysée, soumettait six affirmations, toutes tenues pour fausses, à 442 étudiants de première année de psychologie, 34 étudiants de master et 120 chercheurs, dont 118 ont été retenus. Les participants en approuvaient en moyenne 3,51, 3,24 et 3,45 respectivement. L’étude de réanalyse juge ce constat fragile : certaines phrases étaient ambiguës et il fallait répondre à toutes. Dans sa propre enquête, les étudiants de master approuvaient davantage les énoncés corrects que les autres, mais ils approuvaient aussi des énoncés tenus pour faux plus souvent qu’on ne pouvait s’y attendre. Elle ne portait toutefois que sur les étudiants d’un seul établissement et n’incluait pas de chercheurs. 〔6, 4, 7〕

## Fiche technique

- Objet du niveau de confiance — Procédure de construction 〔1〕

## Sources

1. NIST · Confidence Limits for the Mean · Relevé documentaire du 22 décembre 2026 — https://www.itl.nist.gov/div898/handbook/eda/section3/eda352.htm — Interprétation du niveau de confiance et largeur
2. Search · web-76137e9223a57a62 · 2026-12-26 · 2f7594aa57228892d13f2d86c6e3530b5fac3d61b93caa63feef0009dda510ef — https://openstax.org/books/introductory-statistics/pages/8-1-a-single-population-mean-using-the-normal-distribution
3. Search · web-297c89be6c33d631 · 2026-12-26 · 74564c6d9b6f9a879f20ee213b0dc529cf7f7a453eda67107dff1590b56a94bf — https://openstax.org/books/introductory-statistics/pages/8-3-a-population-proportion
4. Statistical tests, P values, confidence intervals, and power: a guide to misinterpretations · PMC4877414 · 2026-12-26 · a96cb314d423d41f0181b916c8a93a3d1c0a40e0c70b60bf043eb8a8bd515dc8 — https://pmc-oa-opendata.s3.amazonaws.com/PMC4877414.1/PMC4877414.1.xml
5. Search · web-a81cfbdfe9fc7264 · 2026-12-26 · f64d54b35e66034a72bf8916fb0433622e252329f9cab6b498f10165355d25f7 — https://openstax.org/books/introductory-statistics/pages/8-2-a-single-population-mean-using-the-student-t-distribution
6. The fallacy of placing confidence in confidence intervals · PMC4742505 · 2026-12-26 · fc7bc694eeedf80cb4d8c6f084dae0ae8c2e7d54478290aa43b20809a13a3242 — https://pmc-oa-opendata.s3.amazonaws.com/PMC4742505.1/PMC4742505.1.xml
7. The Interpretation of Scholars' Interpretations of Confidence Intervals: Criticism, Replication, and Extension of Hoekstra et al. (2014) · PMC4937803 · 2026-12-26 · 036a8a29e1d247f4a014547b58d15f702cc66f2c42116de3195a5e2969ad44b0 — https://pmc-oa-opendata.s3.amazonaws.com/PMC4937803.1/PMC4937803.1.xml

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 1](revisions/1/README.md)
