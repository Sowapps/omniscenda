# Énergie potentielle gravitationnelle

[Catalogue](../../../../../README.md) · [Physique](../../../../../navigation/physique/README.md) · [Principes](../../../../../navigation/physique/principes.md)

En mécanique classique, l’énergie potentielle gravitationnelle est l’énergie potentielle d’un système due à l’attraction gravitationnelle entre les corps qui le composent. Elle dépend de leur disposition, et non de leur mouvement. La même notion sert à décrire un objet soulevé près de la surface terrestre et un satellite dont la distance à la [Terre](../../../../../73/f6/58/7b/article-73f6587bf3db0c986127be53/README.md) varie, mais le calcul n’emploie pas la même approximation aux deux échelles. 〔1〕

## Travail et choix du zéro

La gravitation newtonienne est une force conservative : son travail entre deux configurations ne dépend pas du trajet suivi. La variation de l’énergie potentielle est l’opposé de ce travail. Quand deux corps se rapprochent sous l’effet de leur attraction, la [gravitation](../../../../../00/2d/e8/65/article-002de865a5a9f5259d8747be/README.md) fournit un travail positif et l’énergie potentielle diminue. Si la gravitation seule travaille, cette diminution est compensée par une augmentation égale de l’énergie cinétique, l’énergie du mouvement. Leur somme constitue alors l’énergie mécanique et reste constante. La valeur de l’énergie potentielle dépend du choix d’une configuration de référence. Fixer le zéro ailleurs ajoute la même constante à toutes les valeurs sans changer l’écart entre deux configurations ni le travail de la gravitation. 〔1〕

## Deux corps ponctuels

Dans le modèle newtonien, deux corps ponctuels sont traités comme si leur masse était concentrée en un point. La force d’attraction décroît comme l’inverse du carré de leur distance, tandis que leur énergie potentielle, avec le zéro choisi à séparation infinie, s’écrit U = −GMm/r. G est la constante de gravitation, M et m sont les masses et r est la distance qui les sépare. Le signe négatif signifie qu’à toute distance finie l’énergie est inférieure à celle des corps infiniment éloignés. La même expression s’applique à deux corps à symétrie sphérique dont la distance entre les centres est supérieure à la somme de leurs rayons ; r désigne alors cette distance. 〔2, 1, 3〕

## Champ uniforme près du sol

Dans une région assez petite près de la surface de la Terre, on peut traiter le champ de pesanteur comme uniforme. Pour un objet de masse m, la variation d’énergie potentielle s’écrit alors ΔU = mgΔh, où g désigne l’intensité du champ et Δh la variation d’altitude, comptée positivement vers le haut. À altitude constante, le déplacement ne change pas l’énergie potentielle dans ce modèle. Cette approximation est utile tant que g change peu sur le déplacement étudié ; sur des distances plus grandes, notamment pour étudier un satellite, il faut tenir compte de la variation du champ. 〔1, 3〕

## Potentiel et contributions par paires

Dans un champ donné, le potentiel gravitationnel décrit chaque point de l’espace indépendamment de l’objet qu’on y place. C’est l’énergie potentielle d’une masse test, assez petite pour ne pas modifier le champ, divisée par sa masse, avec le même choix de référence. Le potentiel s’exprime donc en joules par kilogramme, et non en joules. Par superposition, le potentiel créé en un point par plusieurs masses est la somme de leurs potentiels en ce point. On en déduit l’énergie potentielle totale d’un système de masses ponctuelles en imaginant qu’on les amène une à une depuis l’infini. Chaque masse ajoutée apporte une énergie égale à sa masse multipliée par le potentiel créé à son emplacement par les seules masses déjà en place. Chaque paire apparaît ainsi une seule fois, à l’ajout de son second membre, et aucun terme ne représente l’interaction d’une masse avec elle-même. 〔3〕

## Orbites, échappement et simulations

Un corps lié par la gravitation ne tombe pas nécessairement sur l’autre : il peut rester en orbite. Dans le modèle d’un petit objet lancé vers l’extérieur depuis une planète, sans frottement ni propulsion après le lancement, la vitesse minimale d’échappement correspond à une énergie mécanique nulle si le zéro de l’énergie potentielle est fixé à l’infini. Au seuil, la [vitesse](../../../../../b1/bf/da/27/article-b1bfda279b4e8b51560da730/README.md) tend vers zéro à mesure que l’objet s’éloigne indéfiniment. Pour simuler le mouvement de nombreuses particules, le logiciel REBOUND calcule les forces gravitationnelles entre elles. Une de ses méthodes approche la force exercée par un groupe de particules éloignées à partir de sa masse totale et de son centre de masse. Dans leur article de présentation de REBOUND, Hanno Rein et Shang-Fei Liu évaluent la précision de cette méthode en comparant la force obtenue sur chaque particule à celle calculée par somme directe. L’essai porte sur 1 000 particules de masses différentes, réparties au hasard dans une boîte et maintenues à des positions fixes. Dans un essai distinct, Rein et Liu utilisent une simulation inspirée de l’anneau A de [Saturne](../../../../../3d/98/9b/65/article-3d989b659ee06d6d46f38b81/README.md) pour évaluer les performances de REBOUND et l’efficacité de la parallélisation, qui répartit le calcul entre plusieurs unités de traitement. 〔1, 4〕

## Sources

1. 13.3 Gravitational Potential Energy and Total Energy - University Physics Volume 1 \| OpenStax · web-1a5e6d376f24b75b · 2026-12-31 · df1b2eb816bf7d27a53345b11319248638a4f9433194dc67d611db912f2b4c6c — https://openstax.org/books/university-physics-volume-1/pages/13-3-gravitational-potential-energy-and-total-energy
2. 13.1 Newton's Law of Universal Gravitation - University Physics Volume 1 \| OpenStax · web-0d6cca11e2742f66 · 2026-12-31 · 5bbf57339bd0e01d9ee5433b32b1fcf57a08e74bbffc8b6618d21516da7931fb — https://openstax.org/books/university-physics-volume-1/pages/13-1-newtons-law-of-universal-gravitation
3. Gravitational potential - Wikipedia · web-711d682aacb4372a · 2026-12-31 · d6afdbae566c675bdfaf0c32dc07e42ebd3d3d99ed8833121a148791f2765999 — https://en.wikipedia.org/wiki/Gravitational\_potential
4. \[1110.4876\] REBOUND: An open-source multi-purpose N-body code for collisional dynamics · web-b7f88a4176e1d9a2 · 2026-12-31 · 8abae1efffcc7ee8d88763ed856051448463ed2b88a900a79dc31f49fafbb035 — https://ar5iv.labs.arxiv.org/html/1110.4876

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
