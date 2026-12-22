# CSV

[Catalogue](../../../../../README.md) · [Informatique](../../../../../navigation/informatique/README.md) · [Formats](../../../../../navigation/informatique/formats.md)

Le format CSV décrit par la RFC informative 4180 organise les données en enregistrements dont les champs sont séparés par des virgules. Un en-tête facultatif peut nommer ces champs. 〔1〕

## Champs entre guillemets

Un champ contenant une virgule, un saut de ligne ou un guillemet double devrait être entouré de guillemets doubles. À l’intérieur du champ ainsi délimité, chaque guillemet double d’origine est doublé. 〔1〕

## Lignes et enregistrements

Un saut de ligne à l’intérieur d’un champ peut faire occuper plusieurs lignes physiques à un seul enregistrement. Le nombre de champs devrait rester constant d’un enregistrement à l’autre. 〔1〕

## Fiche technique

- Séparateur de champs selon la RFC 4180 — Virgule 〔1〕

## Sources

1. RFC Editor · RFC 4180 · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/info/rfc4180/ — Section 2, definition of the CSV format

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
