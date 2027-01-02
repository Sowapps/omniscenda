# Projection parallèle

[Catalogue](../../../../../README.md) · [Mathématiques](../../../../../navigation/mathematiques/README.md) · [Géométrie](../../../../../navigation/mathematiques/geometrie.md)

En géométrie de l’espace, la projection parallèle associe à chaque point son image sur un plan fixe, appelé plan de projection. L’image est le point où la droite menée par le point de départ dans une direction fixe non parallèle au plan coupe ce plan. Toutes les droites de projection ont la même direction, contrairement à celles d’une [projection centrale](../../../../../ab/17/4d/04/article-ab174d04578239b1d8f97850/README.md), qui passent par un même point. 〔1, 2, 3〕

## Intersection avec le plan

Lorsque la direction de projection n’est pas parallèle au plan, la droite de projection le rencontre en un seul point. Si le point de départ appartient déjà au plan, cette intersection est le point lui-même. En revanche, avec une direction parallèle au plan, la droite ne le rencontre pas si le point de départ est à l’extérieur, et elle y est entièrement contenue si le point en fait partie. Dans les deux cas, l’intersection ne définit pas d’image unique. 〔1, 2, 3〕

## Projections orthogonale et oblique

La projection est orthogonale lorsque les droites de projection sont perpendiculaires au plan : l’image d’un point est alors le pied de la perpendiculaire menée de ce point au plan. Elle est dite oblique lorsque les droites traversent le plan sans lui être perpendiculaires. C’est donc l’orientation de la direction de projection par rapport au plan, et non celle de l’objet représenté, qui distingue ces deux cas. 〔1, 4〕

## Parallélisme et profondeur

Tous les points d’une même droite de projection ont la même image, puisque leur droite rencontre le plan au même endroit. Une seule image ne permet donc pas de retrouver la position du point de départ le long de cette droite. Des droites parallèles qui ne suivent pas la direction de projection donnent des droites images de même direction ; celles-ci peuvent se confondre. Si les droites suivent la direction de projection, chacune se réduit à un point. Une figure située dans un plan parallèle au plan de projection conserve sa forme et ses dimensions : tous ses points sont déplacés de la même façon jusqu’au plan image. Cela ne signifie pas que les longueurs et les angles d’une figure orientée autrement soient conservés. 〔1, 2〕

## Dessin technique et vision par ordinateur

En dessin technique, les projections orthogonales d’un même objet, par exemple de face, de dessus et de côté, donnent des informations complémentaires qu’une seule vue ne fournit pas. Le dessin oblique permet de garder une face dans ses proportions tout en montrant la profondeur de l’objet : la face choisie est parallèle au plan du dessin. On peut choisir l’inclinaison des arêtes qui s’éloignent de cette face et l’échelle à laquelle ces arêtes sont représentées. Dans leur article « Aircraft Pose Estimation Based on Geometry Structure Features and Line Correspondences » (Sensors, 2019), les auteurs utilisent une projection orthogonale assortie d’un facteur d’échelle pour approximer la projection en perspective de la caméra dans leur méthode d’estimation de la pose d’un avion. Ils justifient cette approximation par le fait que les dimensions de l’avion sont petites par rapport à sa distance moyenne à la caméra. 〔4, 1, 5, 6〕

## Sources

1. Parallel projection - Wikipedia · web-fc460a27da15b4e4 · 2027-01-02 · bbe827d0ca1370c28dce7ece889557d8d1933f2368291225b6aab0f608252d5e — https://en.wikipedia.org/wiki/Parallel\_projection
2. Line–plane intersection - Wikipedia · web-1c873d3f72299ee3 · 2027-01-02 · f46ba8b2d42fddacc82ba2464aa4c9ffe86c071735d2d189352eec7ac7616f98 — https://en.wikipedia.org/wiki/Line%E2%80%93plane\_intersection
3. 2.5 Equations of Lines and Planes in Space - Calculus Volume 3 \| OpenStax · web-81b29852f6cbc163 · 2027-01-02 · 53e5fac83a3fa9b679b000fbc91825806069efbd944379986b15e75a24e8de5a — https://openstax.org/books/calculus-volume-3/pages/2-5-equations-of-lines-and-planes-in-space
4. Orthographic projection - Wikipedia · web-acb3fd43d3e5c3ce · 2027-01-02 · 508d47c1752d1bafbcf010c307c533f741dea132119729e150365070e4dc6d39 — https://en.wikipedia.org/wiki/Orthographic\_projection
5. Visualization – Basic Blueprint Reading · web-cbb025ea45719e2e · 2027-01-02 · 019d85e145abeed5b130684c541911c8579a0cd84f36004f31d9d1c8771639c9 — https://openoregon.pressbooks.pub/blueprint/chapter/unit-2-visualization/
6. Aircraft Pose Estimation Based on Geometry Structure Features and Line Correspondences · PMC6539904 · 2027-01-02 · 313eeb1ef0a3ddca12485981ee2207f4e2d53ab09eb1207296c0e729c64e9af0 — https://pmc-oa-opendata.s3.amazonaws.com/PMC6539904.1/PMC6539904.1.xml

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
