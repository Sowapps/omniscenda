# Compas de navigation

[Catalogue](../../../../../README.md) · [Techniques](../../../../../navigation/techniques/README.md) · [Instruments](../../../../../navigation/techniques/instruments.md)

Le compas de navigation est un instrument de bord qui indique le cap : l’angle mesuré dans le plan horizontal, dans le sens horaire, du nord de référence à la direction vers laquelle pointe l’avant du navire ou de l’aéronef. À bord d’un navire, cette indication sert notamment à tenir un cap. Selon le type d’instrument, le repère est le nord magnétique ou le nord géographique. 〔1, 2, 3, 4〕

## Cap et nords de référence

Le nord géographique, ou nord vrai, est défini par l’axe de rotation terrestre. Le nord magnétique correspond à la direction de la composante horizontale du champ magnétique terrestre au lieu où se trouve l’instrument. L’angle entre ces deux directions s’appelle la déclinaison magnétique. Il dépend du lieu : pour rapporter au nord vrai un cap mesuré par rapport au nord magnétique, il faut tenir compte de la déclinaison locale. Cette correction est distincte de celle de la déviation, un écart de l’indication dû aux perturbations magnétiques à proximité de l’instrument. 〔1, 2〕

## Du compas magnétique au gyrocompas

Dans un compas magnétique classique, un élément aimanté s’oriente sous l’effet du champ terrestre. Un compas électronique peut mesurer ce même champ avec des capteurs appelés magnétomètres ; la mesure de l’inclinaison de l’appareil permet alors de ramener les mesures au plan horizontal. La déviation a pris une importance accrue avec les navires en fer. Des méthodes de compensation ont été mises au point au milieu du XIXe siècle ; à bord, on a notamment ajouté des dispositifs magnétiques pour atténuer les perturbations. Le gyrocompas, lui, ne se fonde pas sur le champ magnétique : il repère le nord vrai grâce à la rotation terrestre, détectée par un gyroscope. Il en existe notamment des modèles à [fibre optique](../../../../../38/a9/23/b2/article-38a923b261fb244e71776641/README.md). 〔2, 1〕

## Indication et tenue du cap à bord

Le cap renseigne sur l’orientation du navire, non sur la direction de son déplacement effectif : le [vent](../../../../../d5/79/4b/50/article-d5794b5001d9382743411ebe/README.md) et les courants peuvent écarter le navire de la route voulue. Le barreur peut s’aider du compas pour tenir le cap. Certains récepteurs de navigation par satellite sont conçus pour mesurer le cap : on parle alors de compas satellitaires. Dans une étude publiée en 2019 dans Sensors, des chercheurs ont comparé, à bord d’un navire hydrographique dans le golfe de Gdańsk, un gyrocompas classique, un gyrocompas à fibre optique et un compas satellitaire. Les relevés analysés ont été effectués sur des caps stables proches de l’est et de l’ouest, des orientations que les auteurs jugent favorables à la réduction des erreurs des trois appareils. Après filtrage des enregistrements, la précision des trois appareils a paru comparable aux auteurs de l’étude. Cette comparaison ne vaut pas pour toutes les conditions de navigation. Les auteurs envisagent d’utiliser les indications d’un gyrocompas ou d’un compas satellitaire pour le pilotage automatique, à condition de disposer d’une seconde source de cap pour détecter les défaillances. Dans un aéronef équipé d’un indicateur de cap gyroscopique non asservi, le pilote recale périodiquement cet instrument sur le cap lu au compas magnétique pour corriger sa dérive. Dans certains systèmes, un capteur magnétique fournit au contraire une référence qui permet de corriger automatiquement l’indication. 〔3, 4〕

## Sources

1. A MEMS traveling-wave micromotor-based miniature gyrocompass · PMC11836240 · 2027-01-01 · 47e4605fbbf5173e550a6b9a41e9882c493e19eb0b2938ee3ae0d957be6975eb — https://pmc-oa-opendata.s3.amazonaws.com/PMC11836240.1/PMC11836240.1.xml
2. Digital Magnetic Compass Integration with Stationary, Land-Based Electro-Optical Multi-Sensor Surveillance System · PMC6806335 · 2027-01-01 · 6270245e2fbe790327ee00249e9d61526a08352e1f901d9f4c7a02d4aa123dcb — https://pmc-oa-opendata.s3.amazonaws.com/PMC6806335.1/PMC6806335.1.xml
3. The Compass Error Comparison of an Onboard Standard Gyrocompass, Fiber-Optic Gyrocompass (FOG) and Satellite Compass · PMC6514979 · 2027-01-01 · ae931c6a59acf050284af1b9940d4d544bdd7a7c7010bb437400472fb4523184 — https://pmc-oa-opendata.s3.amazonaws.com/PMC6514979.1/PMC6514979.1.xml
4. Heading indicator - Wikipedia · web-08d0c4148d79fd45 · 2027-01-01 · 55b34d378e13910984e4ca0d40bc4fd261a441b156bbf8e6b3487a207824f568 — https://en.wikipedia.org/wiki/Heading\_indicator

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
