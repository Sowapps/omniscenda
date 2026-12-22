# RFC 8259 Format d’échange de données JSON

La RFC 8259 définit la syntaxe de JSON, un format textuel d’échange de données indépendant du langage de programmation. Cette édition remplace la RFC 7159, corrige des erreurs et précise les conditions d’interopérabilité.

## Une valeur au niveau racine

Un texte JSON représente une valeur, qui peut être un objet, un tableau ou une valeur scalaire. Le document montre ainsi que le booléen true peut constituer à lui seul un texte JSON valide.

## Encodage des échanges ouverts

Les échanges entre systèmes qui ne font pas partie d’un écosystème fermé utilisent UTF-8, défini par la RFC 3629. Cette exigence d’encodage figure parmi les changements apportés à la RFC 7159.

## Objets, tableaux et valeurs

Un objet, délimité par des accolades, associe des noms de type chaîne à des valeurs. Deux-points séparent chaque nom de sa valeur, et une virgule sépare les membres. Entre crochets, un tableau contient une suite ordonnée de valeurs séparées par des virgules. Les valeurs scalaires sont les chaînes, les nombres, true, false et null. Dans une chaîne entre guillemets doubles, il faut échapper les guillemets doubles, les barres obliques inverses et les caractères de contrôle.

## Limites de lecture

Les noms d’un objet devraient être uniques. Selon l’analyseur, un doublon peut entraîner un rejet ou être interprété différemment, par exemple en conservant la dernière valeur. Les analyseurs peuvent limiter la taille du texte, la profondeur d’imbrication, la longueur des chaînes ainsi que la plage et la précision des nombres. Les entiers de −(2^53−1) à 2^53−1 sont représentables exactement en binary64. Un nombre comme 1E400 peut dépasser la plage prise en charge.
