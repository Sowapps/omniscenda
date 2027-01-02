# Projection de Mercator

[Catalogue](../../../../../README.md) · [Géographie](../../../../../navigation/geographie/README.md) · [Repérage](../../../../../navigation/geographie/reperage.md)

La projection de Mercator est une projection cartographique cylindrique conforme : elle représente la surface terrestre sur un plan en conservant les angles au voisinage de chaque point. Présentée par Gerardus Mercator en 1569 sur une [carte](../../../../../ca/b6/52/28/article-cab65228172ff9bc3dd5e5f2/README.md) du monde destinée aux navigateurs, elle se distingue par le tracé rectiligne des routes à cap constant. 〔1, 2, 3〕

## Un quadrillage conforme

Les méridiens, lignes de longitude, deviennent des droites verticales régulièrement espacées. Les parallèles, lignes de latitude, deviennent des droites horizontales de même longueur que l’équateur représenté. Sur le globe, les parallèles raccourcissent à mesure qu’on s’approche des pôles : les dessiner tous de même longueur revient donc à étirer de plus en plus la carte d’est en ouest. Dans une légende de sa carte, Mercator explique qu’il compense cet étirement en écartant progressivement les parallèles vers les pôles. À un point donné, l’échelle est ainsi la même dans toutes les directions, ce qui conserve les angles en ce point et les formes à l’échelle infinitésimale. L’échelle varie toutefois d’une latitude à l’autre. 〔1, 2, 4〕

## Le tracé des routes maritimes

Une loxodromie est une route qui garde le même angle avec la direction du nord géographique. Sur une carte de Mercator, le navigateur peut tracer un segment entre deux points et en lire le cap par rapport aux méridiens. Ce tracé rectiligne facilite la lecture du cap. La projection est couramment utilisée pour les cartes marines. La ligne droite sur la carte ne doit toutefois pas être confondue avec le plus court trajet sur le globe : une loxodromie ne donne généralement pas ce trajet. 〔4, 1, 3〕

## Les superficies et les pôles

La conservation des angles n’entraîne pas celle des superficies. Plus une région est éloignée de l’équateur, plus sa surface est agrandie par rapport à celle des régions équatoriales. Le Groenland apparaît ainsi plus grand que l’[Amérique du Sud](../../../../../6e/a4/72/21/article-6ea47221502c9d7254d216af/README.md), bien que sa superficie réelle soit bien moindre. Le quadrillage s’étend indéfiniment à l’approche des pôles : aucun des deux ne peut figurer sur une carte de Mercator. Ces déformations rendent la projection mal adaptée à un planisphère destiné à comparer les superficies. 〔1, 3〕

## La variante des cartes en ligne

Le Web Mercator est une variante largement employée par les services de [cartographie](../../../../../18/80/86/15/article-188086154602f297962cb06b/README.md) en ligne. Il applique les formules de la projection sur une [sphère](../../../../../29/29/41/d9/article-292941d9f6883d00a23e7184/README.md) à des coordonnées définies sur un ellipsoïde, un modèle légèrement aplati de la [Terre](../../../../../73/f6/58/7b/article-73f6587bf3db0c986127be53/README.md). Pour ces coordonnées, il n’hérite donc pas exactement des propriétés de la projection de Mercator classique : il ne conserve pas rigoureusement les angles locaux et ne représente pas, en général, les loxodromies par des droites. 〔5, 1〕

## Sources

1. Mercator—ArcMap \| Documentation · web-b387ae8c219e2bc8 · 2026-12-30 · 534b3827dab16f6d5ba8a29a9a64a6bc32959bae4c7cd53ca14a5af85f020545 — https://desktop.arcgis.com/en/arcmap/latest/map/projections/mercator.htm
2. Mercator 1569 world map - Wikipedia · web-36d991dd616bdfa3 · 2026-12-30 · 03a070635f9d78cf831bdabc4f9197bddb0478bd951c2049e2682514effa0ca3 — https://en.wikipedia.org/wiki/Mercator\_1569\_world\_map
3. Mercator — PROJ 9.9.1 documentation · web-8ec282badd59ce90 · 2026-12-30 · 562eaeeb1a8c4f70172104a594c0cc5d4815ca7f3c0bbb44ff2ae75a5dd24d05 — https://proj.org/en/stable/operations/projections/merc.html
4. Mercator projection - Wikipedia · web-411d5cfeb2a3f4b4 · 2026-12-30 · 7bfd5739aa94a8d1c1066b10da7953712a483d182c921ea66a49da01d414c07a — https://en.wikipedia.org/wiki/Mercator\_projection
5. Web Mercator / Pseudo Mercator — PROJ 9.9.1 documentation · web-d171810c62fe0a74 · 2026-12-30 · 73c53c5a439c188f3c49e65304fe0e82e47bd795d25b833af3ed3a24c88929bc — https://proj.org/en/stable/operations/projections/webmerc.html

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
