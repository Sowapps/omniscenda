# Géométrie projective

[Catalogue](../../../../../README.md) · [Mathématiques](../../../../../navigation/mathematiques/README.md) · [Géométrie](../../../../../navigation/mathematiques/geometrie.md)

La géométrie projective est la branche de la géométrie qui étudie les espaces projectifs et les propriétés des figures qui restent inchangées sous les transformations projectives. Issue de l’étude de la perspective, elle porte notamment sur les relations entre points, droites et plans. Ainsi, l’alignement de points est préservé, alors que les longueurs et les angles ne le sont pas en général. 〔1, 2〕

## Espaces projectifs et points à l’infini

On peut construire le plan projectif réel à partir d’un plan ordinaire en ajoutant un point à l’infini pour chaque direction de droite. Deux droites parallèles distinctes partagent le point à l’infini qui représente leur direction commune. L’ensemble de ces points forme la droite à l’infini. Dans le plan ainsi complété, deux droites distinctes se rencontrent donc toujours en un point unique, que ce point appartienne ou non au plan de départ. La construction n’est pas limitée au plan. Ainsi, les points de l’espace projectif réel de dimension trois peuvent être représentés par les droites passant par l’origine d’un espace vectoriel réel de dimension quatre. Dans le plan projectif, les coordonnées dites homogènes traduisent une idée analogue : un point est donné par les proportions entre ses coordonnées, et non par leurs valeurs absolues. Dans le plan projectif réel, on le représente par trois coordonnées réelles qui ne sont pas toutes nulles. Multiplier toutes ses coordonnées par un même nombre non nul ne change donc pas le point représenté. 〔1, 3, 4〕

## Transformations et invariants

Une transformation projective envoie le plan projectif sur lui-même : chaque point du plan est l’image d’un unique point de départ. Elle conserve l’incidence, c’est-à-dire notamment le fait qu’un point appartienne à une droite. Si des droites passent par un même point, leurs images passent par l’image de ce point. En revanche, des droites parallèles dans le plan de départ n’ont pas nécessairement des images parallèles : leur point commun, initialement à l’infini, peut être envoyé sur un point ordinaire. Les invariants ne se réduisent pas à ces relations d’appartenance. Le birapport est un nombre associé à quatre points distincts pris dans un ordre donné sur une même droite. Lorsque les points sont tous à distance finie, on l’exprime comme un quotient de deux rapports de longueurs orientées, c’est-à-dire comptées avec un signe. La transformation peut changer les longueurs sans changer la valeur de ce quotient. Par exemple, pour les points A, B, C et P pris dans cet ordre, le birapport s’écrit (CA/CB)/(PA/PB) avec cette convention. Si P est le point à l’infini de la droite, le rapport PA/PB tend vers 1 quand P s’éloigne indéfiniment, et le birapport vaut alors CA/CB. 〔1, 3〕

## Dualité entre points et droites

Dans le plan projectif, le principe de dualité permet de passer d’un énoncé d’incidence à un autre en échangeant les points et les droites : « un point appartient à une droite » devient « une droite passe par un point ». L’énoncé selon lequel deux points distincts déterminent une droite unique a donc pour dual celui selon lequel deux droites distinctes se coupent en un point unique. Dans le plan projectif réel, le théorème de Desargues donne un exemple où l’énoncé dual est aussi la réciproque du théorème. Le théorème et sa réciproque sont énoncés pour deux triangles dont les sommets correspondants sont distincts et dont les côtés correspondants sont portés par des droites distinctes. Si les droites qui joignent les sommets correspondants passent par un même point, alors les intersections des droites portant les côtés correspondants sont alignées. Par dualité, cet alignement implique à son tour que les droites joignant les sommets correspondants passent par un même point. Dans l’espace projectif de dimension trois, la dualité échange les points et les plans ; le dual d’une droite est encore une droite, pas nécessairement la même. 〔1, 4〕

## De la perspective à une discipline

Les recherches sur la représentation en perspective à la Renaissance ont conduit à étudier les projections centrales, dans lesquelles les rayons de projection passent tous par un même point. La géométrie projective s’est constituée en discipline autonome au début du XIXe siècle. Dans son Traité des propriétés projectives des figures, Jean-Victor Poncelet fait un usage systématique des éléments à l’infini et développe l’étude des figures sans s’appuyer sur la mesure des longueurs ou des angles. Une autre approche se développe avec Möbius et Plücker, qui introduisent des systèmes de coordonnées homogènes permettant de traiter les problèmes projectifs par le calcul algébrique. En 1872, dans son programme d’Erlangen, Felix Klein situe la géométrie projective dans une classification plus générale : chaque géométrie est caractérisée par un ensemble de transformations et par ce qu’elles laissent invariant. 〔1〕

## Applications aux images

En vision par ordinateur, la géométrie projective sert à relier des images prises de points de vue différents. Lorsqu’on observe une même surface plane, une transformation appelée homographie relie les positions correspondantes dans les images. Dans une étude publiée dans Sensors en 2025, les auteurs utilisent cette relation pour guider une caméra montée sur un robot. Ils estiment l’homographie à partir de points correspondants dans l’image courante et l’image recherchée, puis en déduisent un signal d’erreur pour corriger le mouvement de la caméra. Les projections peuvent également servir à repérer des objets dans l’espace à partir de plusieurs vues. Une autre étude publiée dans Sensors en 2025 a combiné une radiographie de face et une radiographie de profil, dont les paramètres de projection étaient connus, pour estimer la position de repères vertébraux dans l’espace. L’évaluation portait sur des jeux de données du rachis lombaire et thoracique : elle concernait la localisation des repères, non le bénéfice clinique du procédé. 〔2, 5〕

## Sources

1. Frege on intuition and objecthood in projective geometry · PMC8668857 · 2027-01-01 · ef5045c5d5b500fed19931f098852c0e8104cab9611e5673a0fda0d795b0e0c1 — https://pmc-oa-opendata.s3.amazonaws.com/PMC8668857.1/PMC8668857.1.xml
2. Geometry-Constrained Learning-Based Visual Servoing with Projective Homography-Derived Error Vector · PMC12031260 · 2027-01-01 · 4eaa06a97d92aa4bdcfd379e1eb500072399be496be85bcac3bdddb74a0e0ff3 — https://pmc-oa-opendata.s3.amazonaws.com/PMC12031260.1/PMC12031260.1.xml
3. Realism and the point at infinity: The end of the line? · PMC10465383 · 2027-01-01 · 3d7b2e0fe12d522454c764c02ffa2720bcfe80c58b6365bd8a5c48fed045314b — https://pmc-oa-opendata.s3.amazonaws.com/PMC10465383.1/PMC10465383.1.xml
4. Action of the Euclidean versus projective group on an agent’s internal space in curiosity driven exploration · PMC11742296 · 2027-01-01 · 0e92d4f5af4ff8e57b49c043d1f0fb817477bd06124d34aefd2961177988ce3b — https://pmc-oa-opendata.s3.amazonaws.com/PMC11742296.1/PMC11742296.1.xml
5. A Projective-Geometry-Aware Network for 3D Vertebra Localization in Calibrated Biplanar X-Ray Images · PMC11858964 · 2027-01-01 · a747d2469e96c4a7fc90fe96efa081802ddd8127b8ef871483ffdb5dd949ceb9 — https://pmc-oa-opendata.s3.amazonaws.com/PMC11858964.1/PMC11858964.1.xml

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
