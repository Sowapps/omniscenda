# Imagerie satellitaire

[Catalogue](../../../../../README.md) · [Climat](../../../../../navigation/climat/README.md) · [Observations](../../../../../navigation/climat/observations.md)

L’imagerie satellitaire est une technique de télédétection qui produit des images de la surface de la Terre, des océans et de l’atmosphère à partir de mesures effectuées depuis l’espace. Le satellite est la plateforme ; le capteur embarqué est l’instrument qui recueille le signal ; l’image est le produit dans lequel ces mesures sont organisées dans l’espace. Selon l’instrument et l’orbite, les images peuvent servir aussi bien à suivre un phénomène rapide dans une région qu’à comparer de vastes territoires sur plusieurs années. 〔1, 2, 3, 4〕

## Capteurs et signaux

Un capteur passif reçoit un rayonnement sans en émettre pour éclairer la scène. Les instruments optiques peuvent mesurer la lumière du Soleil réfléchie par la surface dans plusieurs bandes, c’est-à-dire plusieurs intervalles de longueurs d’onde, dont certains dans le proche infrarouge. Les différences de réflexion d’une bande à l’autre aident à distinguer les types de couverture du sol. Cette observation en lumière réfléchie dépend de l’éclairage solaire et les nuages peuvent masquer le sol. En infrarouge thermique, un capteur passif mesure le rayonnement émis par la surface ou l’atmosphère plutôt que la lumière solaire réfléchie. Il peut donc aussi produire des images la nuit. Par exemple, les images de l’imageur des satellites GOES-R dans l’infrarouge thermique permettent d’estimer la température au sommet des nuages, de jour comme de nuit. Un radar imageur est un capteur actif : il émet des micro-ondes et mesure la part du signal renvoyée vers lui. Le radar à synthèse d’ouverture peut ainsi produire des images de jour comme de nuit, y compris à travers les nuages. L’intensité du retour dépend notamment de la rugosité et de l’humidité de la surface : une image radar ne représente donc pas les mêmes propriétés qu’une image en lumière réfléchie. 〔4, 5, 6〕

## Orbite et résolution

L’orbite détermine en partie les régions accessibles au capteur et le rythme des observations. Sur une orbite proche des pôles, comme celle des satellites Landsat, les passages successifs se font à des longitudes différentes. À l’inverse, un satellite géostationnaire comme ceux de la série météorologique GOES-R reste au-dessus de la même région de la Terre et peut en fournir des images à intervalles rapprochés. La résolution spatiale décrit la finesse du détail observable ; la résolution spectrale, la finesse avec laquelle les longueurs d’onde sont distinguées ; la résolution temporelle, le rythme auquel une même zone peut être observée. La fréquence des passages ne garantit toutefois pas une série d’images optiques exploitables : les nuages peuvent cacher une zone pendant plusieurs passages. 〔1, 2, 4, 5〕

## Des mesures aux images

Les mesures sont représentées sur une grille de pixels, les éléments d’une image. Pour rendre comparables des observations du même lieu à des dates différentes, les traitements peuvent corriger la géométrie des images et tenir compte des perturbations dues à l’atmosphère. Ainsi, dans l’archive suisse décrite en 2021 dans Scientific Data, les données optiques de Sentinel-2 font l’objet d’un repérage des nuages et de leurs ombres. Un modèle estime aussi la réflectance de surface, c’est-à-dire la fraction du rayonnement solaire que celle-ci réfléchit. Les couleurs affichées ne sont pas nécessairement mesurées directement. Pour le produit météorologique GeoColor, par exemple, les données d’un autre instrument servent à estimer une composante verte qui n’est pas mesurée directement par l’imageur de GOES-R. Une image dont les couleurs cherchent à restituer un aspect naturel peut donc déjà être le résultat d’une reconstruction. 〔4, 5, 2〕

## Archives et suivi des changements

Lancé en 1972, Landsat 1 a inauguré une série américaine d’observations des terres émergées. La mise à disposition gratuite des données Landsat par l’Institut d’études géologiques des États-Unis à partir de 2008 a facilité l’analyse de longues séries d’images. Une étude publiée en 2017 dans PLoS ONE a ainsi établi des cartes annuelles de la couverture du sol pour l’Afrique continentale de 2000 à 2015. Les classes de ces cartes étaient estimées par un modèle à partir des données satellitaires ; elles ne constituaient pas un relevé direct du terrain. Les comparaisons avec d’autres cartes n’ont porté que sur certaines classes, leurs catégories n’étant pas toutes équivalentes. À l’échelle de quelques minutes, les images répondent à d’autres besoins. Dans le golfe du Mexique, une étude publiée en 2019 dans Sensors a combiné les observations rapprochées de l’imageur météorologique GOES-R et celles d’instruments spécialisés dans la couleur de l’eau. Les séquences d’images ainsi estimées, espacées d’environ 5 minutes, ont servi à suivre le déplacement de fronts, c’est-à-dire de limites entre masses d’eau. L’imageur météorologique seul n’avait pas les caractéristiques spectrales d’un instrument conçu pour observer la couleur de l’océan. 〔1, 5, 3, 2〕

## Sources

1. Landsat Satellite Missions \| U.S. Geological Survey · web-cf9eeb6bc97f2653 · 2027-01-01 · e4a01a85a66eb9bb3aed227c1e85b51d8fd911395ef99602a7030c0646470d77 — https://www.usgs.gov/landsat-missions/landsat-satellite-missions
2. Observing the Ocean Submesoscale with Enhanced-Color GOES-ABI Visible Band Data · PMC6767312 · 2027-01-01 · 010b284a30bc473120ae4f88e7e2603fe51aa0e2e4d5e34db281ef9a09290291 — https://pmc-oa-opendata.s3.amazonaws.com/PMC6767312.1/PMC6767312.1.xml
3. Mapping land cover change over continental Africa using Landsat and Google Earth Engine cloud computing · PMC5617164 · 2027-01-01 · 15eef897a80afa4f1f601a0073a169c3e7e700e3c94e45374e3df8593c02d892 — https://pmc-oa-opendata.s3.amazonaws.com/PMC5617164.1/PMC5617164.1.xml
4. Deep Learning-Based Fusion of Optical, Radar, and LiDAR Data for Advancing Land Monitoring · PMC12390276 · 2027-01-01 · 53a7066ad50e2295ed6b0267f3dcf5f5cb14e812d8f8589d2b3f14abef032c7b — https://pmc-oa-opendata.s3.amazonaws.com/PMC12390276.1/PMC12390276.1.xml
5. The Swiss data cube, analysis ready data archive using earth observations of Switzerland · PMC8575969 · 2027-01-01 · a4cf78e49cd17b39e1ef8daba52eb9f692d3d1262d40d6bd5575292a44d03422 — https://pmc-oa-opendata.s3.amazonaws.com/PMC8575969.1/PMC8575969.1.xml
6. Advanced Baseline Imager (ABI) \| NESDIS \| National Environmental Satellite, Data, and Information Service · web-e2381709f7714a57 · 2027-01-01 · 28c9512960efdb9d9cab19acf0fd2e40b2b798ae77d30bfb233c6f4830101fd3 — https://www.nesdis.noaa.gov/our-satellites/currently-flying/goes-east-west/advanced-baseline-imager-abi

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
