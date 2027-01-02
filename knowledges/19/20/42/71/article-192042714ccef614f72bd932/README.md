# Sismomètre

[Catalogue](../../../../../README.md) · [Techniques](../../../../../navigation/techniques/README.md) · [Instruments](../../../../../navigation/techniques/instruments.md)

Le sismomètre mesure le mouvement du sol en comparant celui d’un support solidaire du sol à celui d’une masse qui tend à rester immobile par inertie. Relié à un système d’enregistrement, il forme un sismographe, dont le tracé s’appelle un sismogramme. En comparant les enregistrements de plusieurs stations, les sismologues peuvent localiser un séisme. 〔1, 2, 3, 4, 5〕

## Directions et périodes

Une station triaxiale enregistre les composantes nord-sud, est-ouest et verticale. Selon le modèle large bande, les périodes enregistrées s’étendent typiquement de 0,01 à 120 [secondes](../../../../../c1/f4/3f/19/article-c1f43f19f527c07e0954eb22/README.md), parfois davantage. 〔1, 2, 3〕

## Précision de la sensibilité

En 2015, Ringler et ses collègues ont estimé l’erreur sur la sensibilité en milieu de bande à ±6 % avec un niveau de confiance de 99 %, à partir des amplitudes verticales de microséismes de périodes de 4 à 8 secondes mesurées par des capteurs large bande colocalisés du réseau IRIS/USGS. 〔1, 2, 3〕

## Du mouvement de la masse au signal électrique

Dans un modèle simple, la masse est suspendue à des ressorts dans un boîtier qui suit les secousses du sol. La plupart des sismomètres modernes fonctionnent de façon électromagnétique. Ressources naturelles Canada décrit un montage où un gros aimant permanent sert de masse, tandis que le boîtier porte des enroulements de fil fin. Le déplacement du boîtier par rapport à l’aimant fait naître dans la bobine de faibles signaux électriques, qui peuvent ensuite être numérisés. La masse et son ressort ont toutefois une fréquence propre, à laquelle ils oscillent plus facilement. Autour de cette fréquence, l’instrument réagit fortement : c’est la résonance. Le signal brut n’est donc pas une copie exacte du mouvement du sol, et il faut tenir compte de la réponse de l’appareil. L’amortissement, qui dissipe une partie de l’énergie de la masse, intervient aussi dans cette réponse. Certains sismomètres sont dits asservis. Un circuit y mesure le déplacement de la masse et lui applique une force qui s’oppose à ce déplacement. Le signal de commande de cette force permet alors d’estimer l’[accélération](../../../../../89/e6/6d/9b/article-89e66d9b8dd8f5c3f9aac6e6/README.md) du sol. Dans une simulation numérique publiée par la revue Geoscientific Instrumentation, Methods and Data Systems, qui porte sur un sismomètre asservi conçu pour des ondes très lentes, ce procédé supprime la résonance et réduit nettement le mouvement de la masse sur une large bande de fréquences. Aux fréquences élevées, la force suit moins bien l’accélération du sol, car la boucle de commande a une rapidité limitée. Ces résultats proviennent d’un modèle et non d’essais sur un appareil construit. 〔5, 6〕

## Des instruments adaptés aux séismes proches, lointains ou violents

Les [ondes sismiques](../../../../../52/69/eb/f8/article-5269ebf840f90c6381d4d4e2/README.md) faiblissent en se propageant, et les plus rapides à vibrer s’atténuent le plus. Un séisme proche et un séisme lointain ne sollicitent donc pas l’instrument de la même manière. Les appareils à courte période, sensibles aux ondes qui vibrent plusieurs fois par seconde, servent à enregistrer les séismes locaux. Les appareils à longue période répondent à des ondes plus lentes et servent aux événements éloignés. Les instruments à large bande remplissent les deux fonctions. La sensibilité a une contrepartie. Selon Ressources naturelles Canada, certains sismographes à courte période amplifient le mouvement du sol plusieurs centaines de milliers de fois et détectent des mouvements bien trop faibles pour être ressentis. Lors d’un fort séisme proche, le mouvement peut en revanche dépasser leur capacité d’enregistrement. On emploie alors des instruments pour mouvements forts, qui amplifient moins de 100 fois et sont généralement sensibles à l’accélération du sol. Les modèles traditionnels ne se déclenchaient que lors d’une forte secousse. Certains modèles numériques peuvent transmettre leurs données en continu. 〔5〕

## Ce que révèlent les enregistrements

Après un séisme, les ondes P, ou primaires, arrivent les premières à la station. Elles compriment et dilatent la roche dans leur direction de propagation. Les ondes S, ou secondaires, secouent la roche latéralement et avancent à un peu plus de la moitié de la [vitesse](../../../../../b1/bf/da/27/article-b1bfda279b4e8b51560da730/README.md) des ondes P. L’intervalle entre les deux arrivées, comparé à des tables de temps de trajet, donne la distance entre la station et le séisme. Cette distance ne suffit pas à situer l’épicentre, c’est-à-dire le point de la surface situé à la verticale du foyer. Le foyer est l’endroit où la roche commence à se rompre et d’où partent les vibrations. La méthode la plus simple consiste à tracer sur un globe, autour de plusieurs stations, des arcs dont le rayon correspond à la distance calculée. L’épicentre se trouve à leur point de rencontre. L’Institut d’études géologiques des États-Unis (USGS) précise que les trois composantes d’une seule station renseignent sur la direction générale de la source, sur la magnitude du séisme et sur le caractère du mouvement, mais qu’il faut d’autres stations pour une localisation précise. Une horloge est indispensable au dispositif, puisque la méthode repose sur des heures d’arrivée. 〔4, 5〕

## Bruit de fond et protection de l’instrument

Un sismomètre enregistre aussi un bruit de fond, qui peut masquer les séismes faibles. L’activité humaine, la circulation et les vents forts produisent surtout du bruit à haute fréquence. L’environnement immédiat agit également sur l’appareil : la température peut déformer son bâti, les variations de pression créent des mouvements d’air qui perturbent la masse suspendue, et l’humidité altère l’électronique. On choisit donc des sites calmes et on isole les capteurs. Lorsqu’une station doit être installée dans un lieu bruyant, on la place généralement dans un forage. Une étude menée en Mongolie-Intérieure, en Chine, a comparé 35 paires de sismomètres à large bande installés côte à côte, l’un sous une enceinte de protection, l’autre sans. Les capteurs sous enceinte étaient des instruments sismographiques, les autres des capteurs destinés à l’alerte sismique précoce : une part de l’écart pourrait donc tenir aux instruments. À 0,02 Hz, donc pour des oscillations très lentes, le bruit était en moyenne plus faible sous enceinte de 3,5 dB pour la composante est-ouest et de 2,2 dB pour la composante verticale. Le décibel (dB) est une unité logarithmique qui exprime ici un rapport entre deux niveaux de bruit. Les médianes n’étaient que de 1 dB et de 0 dB : l’écart moyen ne se retrouve donc pas partout. Les auteurs observent encore une réduction entre 0,05 et 0,1 Hz, mais pratiquement aucune entre 0,1 et 40 Hz. Dans cette étude, l’avantage associé à l’enceinte concerne donc surtout les ondes lentes, et non le bruit rapide. Ces valeurs décrivent les stations étudiées et ne s’appliquent pas d’office à d’autres sites ou à d’autres enceintes. 〔7〕

## Des premiers détecteurs aux enregistreurs

Au IIe siècle, le savant chinois Zhang Heng conçut un sismoscope, appareil qui signale une secousse sans en enregistrer la durée ni la force. Aucun exemplaire ni aucune illustration n’en subsiste. D’après les descriptions, une bille tombait de la gueule d’un des huit dragons fixés sur un récipient de bronze et indiquait la direction du séisme. Un pendule actionnait probablement le mécanisme, mais ce point reste une supposition. Le passage à l’enregistrement s’est fait par étapes. En 1855, le physicien italien Luigi Palmieri créa un appareil électromagnétique : une secousse déplaçait du mercure, qui fermait un circuit électrique et arrêtait une horloge. L’heure du séisme se trouvait ainsi enregistrée. En 1875, son compatriote Filippo Cecchi inventa un dispositif, peu sensible, qui enregistrait au cours du temps le mouvement de pendules par rapport au sol. Le 22 février 1880, John Milne, James Ewing et Thomas Gray, des ingénieurs britanniques qui travaillaient au Japon, enregistrèrent un petit séisme à Yokohama sur une plaque de verre tournante couverte de suie. L’historienne Allison Marsh, dans la revue IEEE Spectrum, leur attribue le premier sismogramme. Elle juge cependant difficile de désigner l’inventeur du premier sismographe moderne, titre auquel Cecchi peut aussi prétendre. 〔8〕

## Fiche technique

- Erreur sur la sensibilité en milieu de bande, étude IRIS/USGS de 2015 à 99 % de confiance — ±6 % 〔1〕

## Sources

1. USGS · Ringler et al., 2015 · Relevé documentaire du 21 décembre 2026 — https://www.usgs.gov/publications/uncertainty-estimates-broadband-seismometer-sensitivities-using-microseisms — Abstract, microseisms, IRIS/USGS
2. USGS · Seismographs, Keeping Track of Earthquakes · Relevé documentaire du 21 décembre 2026 — https://www.usgs.gov/programs/earthquake-hazards/seismographs-keeping-track-earthquakes — Mass, supporting structure and three station components
3. USGS · Monitoring Earthquakes in Hawaii · Relevé documentaire du 21 décembre 2026 — https://www.usgs.gov/observatories/hvo/science/monitoring-earthquakes-hawaii — Broadband seismometers
4. Seismographs - Keeping Track of Earthquakes \| U.S. Geological Survey · web-43c423f3ec2182ac · 2026-12-26 · 9d6bcb85ef91cfe757f885637b7973354bbd49a3b602ade63b814c7c64c354f0 — https://www.usgs.gov/programs/earthquake-hazards/seismographs-keeping-track-earthquakes
5. How we record earthquakes · web-16a95480ea757036 · 2026-12-26 · 10587640eb9b2e931369f767d7720bcb44bd0eaa3e15d381bd6b942adc0f5483 — https://earthquakescanada.nrcan.gc.ca/info-gen/smeters-smetres/seismograph-en.php
6. GI - Causal and uncertainty-aware digital-twin framework for ultra–low-noise geoscientific inertial sensors · web-0cd9dfa4bd68a76d · 2026-12-26 · f5bf0c8adbcf04c9de5399db9934542b3b16b84fda7d5cd71f0ea058827cec5e — https://gi.copernicus.org/articles/15/195/2026/
7. Noise reduction characteristics of broadband seismometer enclosures · PMC12725591 · 2026-12-26 · f66831e61ce5dd5615c6c389a7c4973ae85170df75043fadc8a20c318e942bd1 — https://pmc-oa-opendata.s3.amazonaws.com/PMC12725591.1/PMC12725591.1.xml
8. Taking the Measure of the Earthquake That Destroyed Tokyo - IEEE Spectrum · web-f16bfff1336b43a6 · 2026-12-26 · 33e723ab0e228eae4ecdbc3fba264663580e418d61b47ddade8aec88b50ab8e6 — https://spectrum.ieee.org/earthquake-detection

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 1](revisions/1/README.md)
