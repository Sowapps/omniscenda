# Courbe de Bézier

[Catalogue](../../../../../README.md) · [Mathématiques](../../../../../navigation/mathematiques/README.md) · [Géométrie](../../../../../navigation/mathematiques/geometrie.md)

En [géométrie](../../../../../18/45/6b/04/article-18456b04e39c2a2365570966/README.md), une courbe de Bézier est une courbe paramétrique polynomiale définie par une suite ordonnée de points de contrôle. À chaque valeur du paramètre, qui varie usuellement de 0 à 1, correspond un point du tracé dont les coordonnées sont données par des polynômes. La construction s’applique aussi bien dans le plan que dans l’espace et sert notamment à dessiner des contours ou à définir des trajectoires. 〔1, 2〕

## Rôle des points de contrôle

Pour obtenir un point de la courbe, on combine les points de contrôle en leur attribuant des poids qui varient avec le paramètre. Ces poids sont donnés par les polynômes de Bernstein. Le tracé part du premier point de contrôle et arrive au dernier, mais il ne passe pas nécessairement par les points intermédiaires. Il reste dans l’enveloppe convexe des points de contrôle, c’est-à-dire la plus petite région convexe qui les contient. Si le premier point de contrôle est distinct du deuxième, la droite qui les relie donne la direction de la tangente au départ. À l’arrivée, la même règle s’applique à l’avant-dernier et au dernier point. Déplacer les points intermédiaires, lorsqu’il y en a, permet de modifier la forme du tracé et peut changer ses directions de départ et d’arrivée sans déplacer les extrémités. 〔1, 3〕

## Degré et subdivision

Avec deux points de contrôle, la forme linéaire trace le segment qui les relie. La forme quadratique utilise trois points et la forme cubique, quatre. Ces appellations désignent le degré de la représentation en polynômes de Bernstein : les polynômes qui donnent les coordonnées peuvent se réduire à un degré inférieur. Inversement, une élévation de degré donne une nouvelle suite de points de contrôle sans changer la courbe. L’[algorithme](../../../../../19/f1/45/85/article-19f145857554f60ea0360329/README.md) de de Casteljau permet de scinder la courbe en deux portions de Bézier qui, mises bout à bout, redonnent exactement le tracé initial. 〔3, 1, 4〕

## Des carrosseries à la conception assistée

La base de Bernstein est antérieure à son usage en dessin industriel : Sergeï Bernstein l’avait introduite pour démontrer un théorème d’approximation. La synthèse historique d’un article de Sensors de 2022 relie l’usage de ces courbes aux travaux de deux ingénieurs français de l’automobile, Paul de Casteljau et Pierre Bézier, qui cherchaient à décrire et à modifier mathématiquement les formes des carrosseries. Elle explique que les travaux de de Casteljau ont surtout circulé au sein de son entreprise, tandis que le nom de Bézier est resté associé aux courbes. Un article du Journal of Imaging de 2023 situe en 1962 leur présentation publique par Pierre Bézier. 〔4, 3〕

## Contours et trajectoires

Un tracé complexe peut être composé de plusieurs portions de faible degré. Un raccord sans angle demande, lorsque les tangentes existent, que les portions se rejoignent avec la même direction de parcours. Selon l’usage, on impose aussi que la courbure soit continue au raccord. La courbure mesure la variation de la direction de la tangente par unité de distance parcourue le long du tracé. Dans une étude publiée en 2025 dans PLOS One, les auteurs utilisent des courbes de Bézier pour esquisser et retoucher les contours d’un modèle avant de construire ses surfaces. Dans une étude publiée en 2023 dans Sensors sur des engins à roues, les auteurs optimisent les paramètres de forme des portions de Bézier pour réduire le temps de parcours dans un espace plan sans obstacle. Pour chaque trajet évalué, ils calculent un profil de [vitesse](../../../../../b1/bf/da/27/article-b1bfda279b4e8b51560da730/README.md) sous contraintes de vitesse, d’[accélération](../../../../../89/e6/6d/9b/article-89e66d9b8dd8f5c3f9aac6e6/README.md) et de dérivée temporelle de l’accélération. 〔1, 5, 2〕

## Sources

1. Minimum-Time Trajectory Generation for Wheeled Mobile Systems Using Bézier Curves with Constraints on Velocity, Acceleration and Jerk · PMC9959204 · 2026-12-31 · 2f4d3e06d4a136f254f9382f9c409a0e37b0ce5edb59bfc58ec39fdc0070806a — https://pmc-oa-opendata.s3.amazonaws.com/PMC9959204.1/PMC9959204.1.xml
2. Interactive design modeling of 3D styling combining Bezier curve and Harris corner point detection algorithm · PMC12002535 · 2026-12-31 · 58f02ee382baab5b10d82e76cf647bd6cd9f96a33073031e13ec96a185a3c60a — https://pmc-oa-opendata.s3.amazonaws.com/PMC12002535.1/PMC12002535.1.xml
3. Creating Digital Watermarks in Bitmap Images Using Lagrange Interpolation and Bezier Curves · PMC10607713 · 2026-12-31 · 9b594b6519afb4d88b45d9fdcfd2f87fc526452968aff3f8cb2eb3d22d49bb61 — https://pmc-oa-opendata.s3.amazonaws.com/PMC10607713.1/PMC10607713.1.xml
4. Bernstein Polynomial-Based Method for Solving Optimal Trajectory Generation Problems · PMC8915131 · 2026-12-31 · beaa3f6d0dc842789370cffe7ef5baec24dd0c83f5f17bfd92cce0d3c4486743 — https://pmc-oa-opendata.s3.amazonaws.com/PMC8915131.1/PMC8915131.1.xml
5. 3.3 Arc Length and Curvature - Calculus Volume 3 \| OpenStax · web-b0429ef21ca17c4b · 2026-12-31 · 89cd56c9f22f41b44535f9d6f8947ec71cbecc37f8e6cb49c92eeeabce95a217 — https://openstax.org/books/calculus-volume-3/pages/3-3-arc-length-and-curvature

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
