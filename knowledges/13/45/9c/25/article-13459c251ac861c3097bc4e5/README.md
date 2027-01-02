# Instrument de mesure

[Catalogue](../../../../../README.md) · [Techniques](../../../../../navigation/techniques/README.md) · [Instruments](../../../../../navigation/techniques/instruments.md)

En métrologie, un instrument de mesure est un dispositif utilisé pour effectuer des mesures, seul ou avec des accessoires. La grandeur que l’on cherche à mesurer, appelée mesurande, se distingue de l’objet mesuré : une balance, par exemple, donne une indication de la masse d’une charge. Un instrument utilisable seul constitue à lui seul un système de mesure. Un tel système peut aussi réunir plusieurs éléments, dont un ou plusieurs instruments. 〔1, 2, 3, 4〕

## De l’indication au résultat

La grandeur recherchée n’est pas toujours celle que l’instrument indique. Dans un exemple présenté en 2024 dans la revue Sensors, un micromètre sert à mesurer la hauteur et le diamètre d’un [cylindre](../../../../../3d/e5/27/26/article-3de52726b17a932febc368c2/README.md). Le volume est ensuite obtenu par calcul à partir de ces dimensions. Le micromètre fournit donc les données de départ, et non le volume lui-même. L’incertitude du résultat peut provenir à la fois de l’instrument et du modèle qui relie ses indications à la grandeur recherchée. 〔3〕

## Instruments et accessoires

Dans un système de mesure, les éléments n’ont pas tous la même fonction. Un instrument indicateur fournit une indication, tandis qu’une mesure matérialisée représente une valeur, comme une masse étalon de valeur connue utilisée pour étalonner une balance. Un montage optique étudié en 2023 dans Sensors combine les images de deux caméras pour effectuer des mesures dans l’espace. Chaque sous-ensemble de prise de vue comprend une caméra étalonnée séparément et un éclairage à LED intégré au sous-ensemble. Les cibles réfléchissantes photographiées par les caméras sont disposées à l’extérieur de ces sous-ensembles. Les essais ont été menés en laboratoire, dans des conditions destinées à limiter les effets de la température, de l’humidité et des vibrations. 〔1, 4, 5〕

## Étalonnage et conditions de mesure

D’après le Vocabulaire international de métrologie, l’étalonnage s’effectue dans des conditions spécifiées. Il établit d’abord une relation entre les valeurs fournies par les étalons et les indications correspondantes, en tenant compte des incertitudes des unes et des autres. Il utilise ensuite cette relation pour établir comment obtenir un résultat de mesure à partir d’une indication. Dans l’exemple du capteur de force présenté par l’institut américain de métrologie NIST, une courbe d’étalonnage sert, avec les données d’incertitude associées, à obtenir une valeur mesurée et son incertitude à partir d’une indication. L’étalonnage ne modifie pas en lui-même les réglages de l’instrument : c’est le rôle de l’ajustage. Dans une étude publiée en 2020 dans Data in Brief, les auteurs ont étalonné une balance numérique avec des masses étalons dans un laboratoire de l’Universidad del Atlántico, à Barranquilla, en Colombie. Ils ont comparé quatre méthodes : montée puis descente de la charge avec retour à zéro ; montée puis descente sans retour à zéro ; montée seule ; descente seule. Ils ont aussi surveillé la température et la pression pour tenir compte de la poussée de l’[air](../../../../../0a/0a/e0/0f/article-0a0ae00ff69d8198bbd3f2d2/README.md) sur les masses. Les erreurs et les incertitudes ont été estimées pour cette balance dans ces conditions d’essai, et non pour l’ensemble des balances numériques. 〔6, 7, 4〕

## Évolution des pratiques

Dans sa rétrospective, le NIST situe au début des années 1950 une étape de ses travaux sur la qualité des mesures. Les termes « fidélité » et « exactitude », couramment employés pour décrire cette qualité, n’avaient pas de sens communément admis. Le statisticien Churchill Eisenhart a cherché à leur donner une base statistique dans le contexte des étalonnages. Les pratiques décrites par l’institut ont ensuite associé l’usage d’étalons de contrôle à l’analyse statistique pour suivre le processus de mesure et quantifier son incertitude par rapport à une référence. Les certificats conservent les résultats de l’étalonnage. Une étude publiée en 2024 dans Sensors propose de structurer les certificats numériques pour permettre aux logiciels non seulement de lire les données, mais aussi de distinguer leur rôle, par exemple de relier une composante de l’incertitude à l’instrument qui en est la source. Il s’agit d’une méthode proposée et testée par les auteurs, et non d’une propriété de tous les certificats numériques. 〔7, 3〕

## Sources

1. \[VIM3\] 3.1 measuring instrument · web-f404ee579780fbdf · 2027-01-01 · 2ead468af762d8b17d5c130bebab5361c027abf2aabd2ec2d44e3561e1f36b61 — https://jcgm.bipm.org/vim/en/3.1.html
2. \[VIM3\] 3.2 measuring system · web-e27e5366b76c368c · 2027-01-01 · eb6a3454e690a4de279b78ed58de8b79e97aef66c5fdcccdca4fb01d09d30113 — https://jcgm.bipm.org/vim/en/3.2.html
3. Design and Implementation of an Ontology for Measurement Terminology in Digital Calibration Certificates · PMC11207306 · 2027-01-01 · b8c9ca2af9840233b377d88471f76df92c4b1b7c8900c2de3520b21741d5bcbc — https://pmc-oa-opendata.s3.amazonaws.com/PMC11207306.1/PMC11207306.1.xml
4. Uncertainty analysis of a non-automatic weighing instrument from calibration data on scales according to the SIM guide · PMC7593520 · 2027-01-01 · 1c25f05adeaa25ad3e480f4bf00d76322e4c44442307558f619fbf96f5d983e4 — https://pmc-oa-opendata.s3.amazonaws.com/PMC7593520.1/PMC7593520.1.xml
5. Calibration Procedure of a Multi-Camera System: Process Uncertainty Budget · PMC9864742 · 2027-01-01 · fd0849ba8267be780a470952720dc2e86de30da991a290b01cb765e759b8e733 — https://pmc-oa-opendata.s3.amazonaws.com/PMC9864742.1/PMC9864742.1.xml
6. \[VIM3\] 2.39 calibration · web-3b4b6721cea21d4f · 2027-01-01 · 88ed6b1c79a97e1e4c527118242b40ef54a2babeeb77125969dcd37144d12e0f — https://jcgm.bipm.org/vim/en/2.39.html
7. Statistics and Measurements · PMC4865283 · 2027-01-01 · a59c00d561922a3cd121e5254d42a4260e2a2fd8120a66c88c02bd909e9a54a4 — https://pmc-oa-opendata.s3.amazonaws.com/PMC4865283.1/PMC4865283.1.xml

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
