# Perspective cavalière

[Catalogue](../../../../../README.md) · [Mathématiques](../../../../../navigation/mathematiques/README.md) · [Géométrie](../../../../../navigation/mathematiques/geometrie.md)

La perspective cavalière est une [projection parallèle](../../../../../85/74/20/8a/article-8574208a9077595bdb6b4df8/README.md) oblique qui représente un volume sur un plan. Les droites qui relient les points de l’objet à leurs images sont parallèles entre elles et ne sont pas perpendiculaires au plan du dessin. Les faces parallèles à ce plan gardent leur forme et leurs proportions, tandis que la profondeur est représentée par un décalage dans une direction fixe sur le dessin, sans point de fuite. 〔1, 2, 3〕

## Le plan du dessin

Pour construire l’image d’un point, on trace par ce point une droite dans la direction de projection choisie. Son intersection avec le plan du dessin donne le point projeté. Sur une face parallèle à ce plan, tous les points subissent le même déplacement : la face est donc reproduite sans déformation. En revanche, les angles et les longueurs d’une face inclinée par rapport au plan ne se lisent pas nécessairement tels qu’ils sont dans l’espace. 〔3, 2〕

## Le tracé des fuyantes

Dans le dessin d’un volume présenté de face, les arêtes perpendiculaires au plan du dessin deviennent des segments appelés fuyantes, généralement tracés en diagonale. L’angle de fuite fixe leur inclinaison sur la feuille, par rapport à l’horizontale. Le coefficient de fuite fixe leur longueur : c’est le rapport entre la longueur dessinée dans cette direction et celle qu’aurait le même segment à l’échelle de la face frontale. Ces deux réglages sont distincts. Les usages du terme diffèrent : la notice francophone de Wikipédia décrit des tracés à profondeur réduite, tandis que sa notice anglophone sur les projections réserve le nom de projection cavalière au tracé sans réduction en profondeur et distingue la projection dite « cabinet », où cette profondeur est réduite de moitié. 〔1, 2〕

## Du croquis au dessin numérique

La méthode permet de suggérer le relief dans un croquis sans déformer une face choisie. Elle peut toutefois rendre la lecture ambiguë : un décalage destiné à marquer la profondeur peut être pris pour un changement de hauteur. Le même principe de construction se prête au dessin numérique. Le manuel de PGF/TikZ décrit un repère où l’on combine des déplacements suivant trois directions. Dans sa configuration par défaut, deux directions sont horizontale et verticale sur la feuille et la troisième est oblique : elle sert à décaler sur le dessin les points qui diffèrent par leur profondeur. 〔1, 2, 4〕

## Les autres projections

La projection orthogonale est également parallèle, mais les rayons y rencontrent le plan à angle droit. Elle conserve elle aussi la forme des faces parallèles au dessin : ce n’est donc pas cette conservation qui distingue les deux méthodes, mais la direction des rayons. En [perspective centrale](../../../../../39/26/96/10/article-39269610abf1a818740808cc/README.md), les rayons passent au contraire par un point de vue commun. Des arêtes parallèles dans l’espace peuvent alors sembler converger vers un point de fuite, et un objet dessiné plus loin apparaît plus petit. La perspective cavalière ne produit pas ce rétrécissement avec l’éloignement. 〔3, 2, 1〕

## Sources

1. Perspective cavalière — Wikipédia · web-db84403e886b6a8d · 2027-01-01 · 95acdc028f6728388b83db68513274e6f921bd960df54572fcbb9a2c0850816c — https://fr.wikipedia.org/wiki/Perspective\_cavali%C3%A8re
2. 3D projection - Wikipedia · web-4c0caa79395e72c5 · 2027-01-01 · 50d223af1c66cced83ae163ee9883611d6292703bd84bf056a650ea5d8d42d8c — https://en.wikipedia.org/wiki/3D\_projection
3. Projection -- from Wolfram MathWorld · web-a3a4fc33aff2695f · 2027-01-01 · cbb646e599ee3341e413b9c44f611ab23256a899f311e95db2999fba54759fd2 — https://mathworld.wolfram.com/Projection.html
4. Specifying Coordinates - PGF/TikZ Manual · web-fd3ced5a13fd8e4e · 2027-01-01 · eaa8bedef324b92ebc71bb5220bbac6d6c1853b7d9775fc8ce52f19fc89154df — https://tikz.dev/tikz-coordinates

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
