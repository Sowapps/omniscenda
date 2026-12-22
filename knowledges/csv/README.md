# CSV

Le format CSV décrit par la RFC informative 4180 organise les données en enregistrements dont les champs sont séparés par des virgules. Un en-tête facultatif peut nommer ces champs.

## Champs entre guillemets

Un champ contenant une virgule, un saut de ligne ou un guillemet double devrait être entouré de guillemets doubles. À l’intérieur du champ ainsi délimité, chaque guillemet double d’origine est doublé.

## Lignes et enregistrements

Un saut de ligne à l’intérieur d’un champ peut faire occuper plusieurs lignes physiques à un seul enregistrement. Le nombre de champs devrait rester constant d’un enregistrement à l’autre.
