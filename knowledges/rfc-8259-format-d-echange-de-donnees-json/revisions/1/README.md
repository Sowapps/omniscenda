# RFC 8259 Format d’échange de données JSON

La RFC 8259 définit la syntaxe de JSON, un format textuel d’échange de données indépendant du langage de programmation. Cette édition remplace la RFC 7159, corrige des erreurs et précise les conditions d’interopérabilité.

## Une valeur au niveau racine

Un texte JSON représente une valeur, qui peut être un objet, un tableau ou une valeur scalaire. Le document montre ainsi que le booléen true peut constituer à lui seul un texte JSON valide.

## Encodage des échanges ouverts

Les échanges entre systèmes qui ne font pas partie d’un écosystème fermé utilisent UTF-8, défini par la RFC 3629. Cette exigence d’encodage figure parmi les changements apportés à la RFC 7159.
