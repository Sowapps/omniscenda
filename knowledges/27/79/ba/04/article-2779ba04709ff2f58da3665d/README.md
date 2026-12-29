# Ascenseur électrique à traction

[Catalogue](../../../../../README.md) · [Techniques](../../../../../navigation/techniques/README.md) · [Ascenseurs](../../../../../navigation/techniques/ascenseurs.md)

Un ascenseur électrique à traction déplace la cabine en faisant tourner une [poulie](../../../../../ed/dc/1d/a0/article-eddc1da0ee1348ab38e08651/README.md) motrice. Les éléments de suspension sont des câbles ou des courroies qui passent sur cette poulie et portent la cabine et le [contrepoids](../../../../../49/65/a7/d8/article-4965a7d8cf9ffb7b0f184431/README.md). Dans le montage à câbles, la poulie motrice entraîne les câbles par frottement. Selon une étude publiée en 2025 dans Scientific Reports, la traction est aujourd’hui le principal mode d’entraînement des ascenseurs. Son fonctionnement dépend de l’adhérence entre les câbles et la poulie, tandis que des dispositifs distincts interviennent en cas d’urgence ou de [vitesse](../../../../../b1/bf/da/27/article-b1bfda279b4e8b51560da730/README.md) excessive. 〔1, 2, 3, 4, 8, 9〕

## Mouvement de la cabine et du contrepoids

Lorsque la cabine se déplace verticalement dans la gaine, le contrepoids se déplace en sens opposé. Sa présence réduit l’énergie à fournir. 〔1, 2〕

## Liaison entre le moteur et la poulie

Dans une machine avec réducteur, celui-ci relie le moteur électrique à la poulie. Dans une machine sans réducteur, le moteur, le frein et la poulie de traction font partie du même ensemble. 〔1, 2〕

## Guidage dans la gaine

Les rails de guidage limitent les déplacements latéraux de la cabine et du contrepoids. Un désalignement des rails peut produire un signal vibratoire dans la cabine. 〔5〕

## Frein de la machine

Dans le frein à mâchoires étudié, la bobine de l’électroaimant libère les mâchoires lorsqu’elle est alimentée ; quand le courant est coupé, les ressorts les serrent. Lorsque le frein agit sur la poulie motrice, l’effort de freinage est transmis à la cabine par l’adhérence des câbles à la poulie. Dans l’étude « Analysis of motion characteristics and dynamic modeling of traction machine brakes stopping car », les auteurs rapportent que, dans les conditions étudiées, les câbles ont continué à glisser sur la poulie après l’arrêt de celle-ci, jusqu’à l’arrêt de la cabine. 〔6, 3〕

## Équilibrage et consommation

Le contrepoids peut être dimensionné pour équilibrer la cabine avec une partie de sa charge maximale. Le déséquilibre entre la cabine et le contrepoids dépend donc de la charge effectivement transportée. L’étude « Connected smart elevator systems for smart power and time saving » distingue la puissance en marche de la puissance en veille, qui reste non nulle dans les cas présentés. 〔4〕

## Surveillance de l’installation

Les vibrations mesurées pendant les trajets peuvent aider à repérer des anomalies de la machine de traction ou du guidage. Dans l’étude « Development of Rule-Based Diagnostic Automation Technology for Elevator Fault Diagnosis », les auteurs ont vérifié, sur un seul [ascenseur](../../../../../c3/94/5c/56/article-c3945c56e5be4461f4e4f913/README.md) en service, la reconnaissance de quatre cibles, et non le diagnostic de pannes. Parmi les familles de défauts qu’elle recense, l’étude « An Intelligent Micromachine Perception System for Elevator Fault Diagnosis » distingue les défauts du mécanisme de porte, de la traction et du guidage. 〔5, 7〕

## Adhérence et glissement des câbles

Les câbles reposent dans des gorges creusées à la périphérie de la poulie. De chaque côté, ils sont tendus différemment, selon le poids de la cabine et de ses occupants et selon celui du contrepoids. L’équation d’Euler-Eytelwein, utilisée dans une étude publiée en 2025 dans Scientific Reports, relie ces deux tensions au coefficient de frottement et à l’angle d’enroulement, c’est-à-dire à la portion de poulie que les câbles entourent. Cette étude distingue deux situations. Dans la première, une partie seulement du contact glisse : les câbles se décalent très lentement vers le côté le plus chargé, que la cabine monte ou descende. Ce glissement élastique n’empêche pas la poulie de les entraîner. Dans la seconde, il ne reste plus de zone sans glissement et les câbles patinent sur la poulie. Les auteurs ont aussi calculé la distance sur laquelle la cabine continue de glisser lors d’un arrêt. Dans leur modèle, elle diminue quand l’angle d’enroulement ou la masse de la cabine augmente, et elle s’allonge quand l’angle de la gorge augmente. Ces tendances valent pour les conditions modélisées et ne fournissent pas une distance d’arrêt applicable à tout ascenseur. 〔8〕

## Arrêt d’urgence et vitesse excessive

Une panne de courant ou l’ouverture du circuit électrique de sécurité pendant un trajet déclenche un freinage d’urgence. L’étude publiée en 2025 dans Scientific Reports indique un temps de réponse du frein d’environ 200 ms avant que celui-ci commence à arrêter la poulie. Elle distingue deux façons d’immobiliser la cabine. L’action indirecte passe par le frein de la machine, qui arrête la poulie, puis par l’adhérence des câbles. L’action directe utilise un serre-câbles, qui pince les câbles eux-mêmes. Ces moyens servent aussi lorsque la cabine monte trop vite ou se déplace de façon intempestive. Ces deux méthodes agissent par l’intermédiaire des câbles. Un autre principe consiste à retenir la cabine sur ses rails de guidage. Selon la notice d’Encyclopedia.com, l’inventeur américain Elisha Otis a conçu en 1853 un appareil dont le ressort se coinçait dans les rails dès que le câble n’était plus tendu. La même notice décrit le limiteur de vitesse des ascenseurs modernes comme un perfectionnement de ce dispositif : des masses s’écartent sous l’effet de la force centrifuge lorsque la cabine dépasse une vitesse fixée. L’écartement des masses ne suffit pas à arrêter la cabine : il déclenche d’autres organes. Un document technique de la Mine Safety and Health Administration, l’administration américaine chargée de la sécurité des mines, décrit cet enchaînement pour les ascenseurs de mine. Le limiteur est entraîné par son propre câble, attaché à la cabine. Si celle-ci descend trop vite, il fait d’abord couper l’alimentation du moteur et serrer le frein, généralement à 115 % de la vitesse normale. Vers 125 %, ses mâchoires serrent le câble du limiteur. Ce câble, une fois retenu, fait remonter des coins montés sur la cabine, qui viennent se bloquer contre les rails et empêchent la cabine de continuer à descendre. Le système est notamment prévu pour le cas où les câbles qui portent la cabine se rompent. L’article « Ascenseur » de Wikipédia nomme « parachute » ce frein placé sur la cabine, qui saisit les rails. Ces seuils, donnés pour des ascenseurs de mine, ne valent pas nécessairement pour tous les appareils. Cette description n’indique pas non plus la distance nécessaire pour arrêter la cabine sur ses rails. 〔8, 9, 10, 11〕

## Portes et commande automatique

La notice d’Encyclopedia.com, qui mentionne la situation du secteur en 2006, présente la séparation entre portes extérieures, du côté des paliers, et portes intérieures, du côté de la cabine, comme un élément essentiel de sécurité. Elle indique que la plupart des portes ont des détecteurs électriques qui les rouvrent si quelque chose se trouve entre elles. La plupart des cabines disposent aussi d’un téléphone, d’un bouton d’alarme et d’un éclairage de secours. Toujours selon cette notice, le principe du déplacement a peu changé, alors que la commande a été profondément transformée. Des microprocesseurs ont progressivement remplacé les anciens systèmes électromécaniques. L’ascenseur peut être programmé pour assurer un service rapide avec un nombre réduit de cabines. Il peut également évaluer le poids transporté et, lorsque la cabine est pleine, ne plus répondre aux appels des paliers. Une cabine peut donc passer devant un étage sans s’y arrêter alors qu’elle fonctionne normalement. Ces fonctions dépendent de l’équipement et de la programmation de chaque installation. 〔9〕

## Contrôle technique en France

En France, l’Agence nationale pour l’information sur le logement (ANIL) explique, dans une analyse des règles issues des textes de 2012, que le propriétaire d’un ascenseur doit faire réaliser un contrôle technique tous les cinq ans. Ce contrôle vérifie que les dispositifs de sécurité sont présents et en bon état. Il sert aussi à repérer les défauts dangereux pour les personnes ou nuisibles au fonctionnement. La réglementation présentée vise les appareils qui desservent de manière permanente les bâtiments à une vitesse supérieure à 0,15 m/s ; elle exclut les appareils de chantier. Le contrôle ne se confond pas avec l’entretien. Il est confié à une personne ou à un organisme habilité, choisi par le propriétaire. Le contrat qu’ils concluent fixe les conditions dans lesquelles l’entreprise d’entretien accompagne le contrôleur. L’intervention de cette entreprise pendant le contrôle doit aussi être assurée, comme le prévoit le contrat d’entretien. Un rapport est remis au propriétaire. Toute personne ayant un titre d’occupation dans l’immeuble, par exemple un locataire, a le droit de le consulter. Cette analyse décrit le droit français à une période donnée et ne vaut pas pour les autres pays. Ces obligations ne permettent pas, à elles seules, de chiffrer le risque d’accident pour un passager. 〔12〕

## Origines et essor

L’ascenseur est plus ancien que son moteur électrique. La notice d’Encyclopedia.com rappelle que la vapeur servait déjà à actionner des appareils de levage vers 1800 et que plusieurs usines européennes utilisaient des [ascenseurs hydrauliques](../../../../../f0/40/7d/bf/article-f0407dbff912e6f9a3695935/README.md) en 1830. Dans ces derniers, un piston poussait la cabine : le procédé était sûr, mais lent et limité en hauteur. Suspendre la cabine à un câble permettait d’aller plus vite, au prix d’un risque de rupture auquel répondait le dispositif d’Otis. Toujours selon la notice, celui-ci installa en 1857, dans un grand magasin de New York, le premier ascenseur commercial pour passagers. La même source attribue à l’Allemand Werner von Siemens le premier ascenseur électrique, construit en 1880, et situe à New York, en 1889, le premier ascenseur électrique commercial pour passagers. Elle ne dit pas comment ces deux appareils étaient entraînés : ces dates marquent l’arrivée de l’électricité, pas nécessairement celle de la poulie à adhérence. La notice date de 1904 l’apparition de la machine sans réducteur, qui a permis des vitesses plus élevées. Ces progrès ont accompagné la construction en hauteur. D’après la notice, les grands immeubles urbains ne dépassaient guère cinq ou six étages avant l’ascenseur, car leurs occupants devaient monter à pied. L’ascenseur était prêt à desservir les bâtiments à ossature de fer apparus dans les années 1880. 〔9〕

## Fiche technique

- Éléments de suspension — Câbles ou courroies 〔1〕

## Sources

1. Otis · The Basic Workings of a Lift · Relevé documentaire du 21 décembre 2026 — https://www.otis.com/en/uk/w/the-basic-workings-of-a-lift — Traction lifts, hoistway and drive
2. Otis · High-Rise Elevator Safety Systems · Relevé documentaire du 21 décembre 2026 — https://www.otis.com/ar-EG/tools-resources/high-rise-safety-systems — Gearless machine
3. Analysis of motion characteristics and dynamic modeling of traction machine brakes stopping car · PMC12103496 · 2026-12-26 · 2fed26b41845cdd403cee6118e3ad36746cdcc23ca060318508e76cdc43bdf59 — https://pmc-oa-opendata.s3.amazonaws.com/PMC12103496.1/PMC12103496.1.xml
4. Connected smart elevator systems for smart power and time saving · PMC11335754 · 2026-12-26 · 68ef7bd9f48ed37b949dcb83832e9da89c6e208455b286b13c746b9dd675e822 — https://pmc-oa-opendata.s3.amazonaws.com/PMC11335754.1/PMC11335754.1.xml
5. Development of Rule-Based Diagnostic Automation Technology for Elevator Fault Diagnosis · PMC12788203 · 2026-12-26 · ded6cc3b108d32bcfbab2e57c4bec262b70bac142a09f1947ab16acdcf4acb87 — https://pmc-oa-opendata.s3.amazonaws.com/PMC12788203.1/PMC12788203.1.xml
6. Sensor-Based Air-Gap Monitoring of Elevator Brakes via RMS-Envelope-Guided Transient Impact Extraction and RBF-SVM · PMC13417011 · 2026-12-26 · 289af89be740b1145eca15af7996478fe5ba3a070a78c2a9bd856ec7e323e6ae — https://pmc-oa-opendata.s3.amazonaws.com/PMC13417011.1/PMC13417011.1.xml
7. An Intelligent Micromachine Perception System for Elevator Fault Diagnosis · PMC13118304 · 2026-12-26 · 1286ce9d2f1034d86d874aa57dfd0325d5410dd14bc12b273b18beed7a500be4 — https://pmc-oa-opendata.s3.amazonaws.com/PMC13118304.1/PMC13118304.1.xml
8. Analysis of motion characteristics and dynamic modeling of traction machine brakes stopping car · PMC12103496 · 2026-12-27 · 2fed26b41845cdd403cee6118e3ad36746cdcc23ca060318508e76cdc43bdf59 — https://pmc-oa-opendata.s3.amazonaws.com/PMC12103496.1/PMC12103496.1.xml
9. Elevator \| Encyclopedia.com · web-9e966b201ad1b675 · 2026-12-27 · 4f78bff502a6940ceee09aae0395ba9d7c5f1f177afb09ffc2756debcfaaefa0 — https://www.encyclopedia.com/science/encyclopedias-almanacs-transcripts-and-maps/elevator
10. Mine Safety and Health Administration (MSHA) - Safety and Health Information -Safe Electrical Design of Mine Elevator Control Systems · web-985a5d203db91791 · 2026-12-27 · dba7ed017e356a7c6758f2f5732ebad7d6b9609fb677495bf0316daedc0b4fb1 — https://arlweb.msha.gov/s&amp;hinfo/paper7.htm
11. Ascenseur — Wikipédia · web-ad17133e20ab2016 · 2026-12-27 · 5f8781e1a3b7fc725812c15a21fdd6f2aafc818143b5be47e43cac6931cd8d59 — https://fr.wikipedia.org/wiki/Ascenseur
12. Sécurité, entretien et contrôle technique des ascenseurs - ANIL · web-04cd8f1972984d92 · 2026-12-27 · a3bdd5bd4184b204aa0bbbfe782dc0558225f5ddf788fda9ff823cb6393e8578 — https://www.anil.org/documentation-experte/analyses-juridiques-jurisprudence/analyses-juridiques/analyses-juridiques-2004/securite-entretien-et-controle-technique-des-ascenseurs

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 2](revisions/2/README.md)
- [Version 1](revisions/1/README.md)
