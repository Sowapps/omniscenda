# Coefficient de corrélation

[Catalogue](../../../../../README.md) · [Mathématiques](../../../../../navigation/mathematiques/README.md) · [Statistiques](../../../../../navigation/mathematiques/statistiques.md)

Le coefficient de corrélation de Pearson résume le sens et l’intensité d’une relation linéaire entre deux variables quantitatives appariées dont les dispersions sont non nulles. Dans un échantillon, on note généralement ce coefficient r. Il atteint +1 lorsque tous les points sont sur une droite montante et −1 lorsqu’ils sont sur une droite descendante. 〔1, 2, 3〕

## Mesurer la relation

Pour chaque paire, on multiplie les écarts des deux valeurs à leurs moyennes respectives. On divise la somme de ces produits par la racine carrée du produit des deux sommes de carrés des écarts, une par variable. Le résultat varie de moins un à plus un. 〔1, 2〕

## Examiner le nuage

Un coefficient nul peut coexister avec une relation non linéaire. Le nuage de points aide à repérer une courbure ou des valeurs atypiques. Une association observée ne suffit pas à établir une causalité. 〔1, 2〕

## Corrélation et pente

Un coefficient positif indique que les grandes valeurs d’une variable tendent à aller de pair avec les grandes valeurs de l’autre. S’il est négatif, elles tendent à aller de pair avec les petites valeurs de l’autre. Le coefficient est sans unité et ne donne pas la pente : il ne dit pas de combien varie une mesure quand l’autre augmente d’une unité. En régression linéaire simple, quand on ajuste une droite par les moindres carrés avec une constante, r² est la proportion de la variabilité observée de la variable qu’on cherche à expliquer qui est expliquée par la droite. Ce carré ne conserve pas le sens de l’association. 〔3, 4〕

## De l’échantillon à la population

Le coefficient calculé dans l’échantillon sert à estimer la corrélation dans la population étudiée. Le test classique de Student évalue, sous ses hypothèses, dans quelle mesure les données sont compatibles avec une corrélation nulle dans la population. À coefficient observé égal, le résultat de ce test peut changer selon le nombre de paires mesurées. La significativité statistique ne mesure donc pas l’intensité du lien. Le tutoriel sur BFpack dans JASP précise que le calcul du test bayésien dans ce module utilise une approximation qui peut être moins précise avec de très petits échantillons. 〔3, 4〕

## Accord entre mesures

Deux méthodes peuvent donner des valeurs qui augmentent ensemble sans donner des résultats assez proches pour être utilisées l’une à la place de l’autre. L’étude prospective « Correlation and Agreement Between Common Carotid Artery and Aortic Velocity–Time Integrals in Unsedated Dogs: A Prospective Pilot Study » l’illustre. Elle compare les intégrales vitesse-temps, mesurées par Doppler dans l’artère carotide commune et dans l’aorte. Chaque intégrale cumule la vitesse du sang sur la durée de l’éjection cardiaque. Chez les 48 chiens non sédatés dont les deux mesures étaient exploitables, les chercheurs ont observé une corrélation positive. La différence moyenne entre les deux mesures était faible, mais les écarts variaient considérablement d’un chien à l’autre. L’étude n’a donc pas établi que ces mesures étaient interchangeables. 〔5〕

## Fiche technique

- Étendue du coefficient de Pearson défini — De −1 à +1 〔1〕

## Sources

1. NIST Dataplot · Correlation · Relevé documentaire du 22 décembre 2026 — https://www.itl.nist.gov/div898/software/dataplot/refman2/auxillar/correlat.htm — Pearson, définition et interprétation
2. NIST · Scatter Plot · Relevé documentaire du 22 décembre 2026 — https://www.itl.nist.gov/div898/handbook/eda/section3/eda33q.htm — Types de nuages de points et causalité
3. A default Bayesian hypothesis test for correlations and partial correlations · PMC3505519 · 2026-12-26 · a018c7d41b6e6383a3a7a16fadead5f2f431070db6d6dad388cfcee35bc280b4 — https://pmc-oa-opendata.s3.amazonaws.com/PMC3505519.1/PMC3505519.1.xml
4. A tutorial on Bayesian hypothesis testing of correlation coefficients using the BFpack-module in JASP · PMC12518421 · 2026-12-26 · 38a4537976c6b6bfc66180f9df110875592bd8245a0537f03f7a8ef81d1aa7a4 — https://pmc-oa-opendata.s3.amazonaws.com/PMC12518421.1/PMC12518421.1.xml
5. Correlation and Agreement Between Common Carotid Artery and Aortic Velocity–Time Integrals in Unsedated Dogs: A Prospective Pilot Study · PMC13808288 · 2026-12-26 · b74549d5b5d212167f7b61997aa8bc6786e50166a4eaf6040933be1df2c20622 — https://pmc-oa-opendata.s3.amazonaws.com/PMC13808288.1/PMC13808288.1.xml

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 1](revisions/1/README.md)
