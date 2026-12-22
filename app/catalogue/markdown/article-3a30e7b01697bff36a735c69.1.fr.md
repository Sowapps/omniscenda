# UTF-8

[Catalogue](../../../../../README.md) · [Informatique](../../../../../navigation/informatique/README.md) · [Encodages](../../../../../navigation/informatique/encodages.md)

UTF-8 code chaque valeur scalaire Unicode sur un à quatre octets. Les valeurs de zéro à 127 gardent le même octet qu’en ASCII. 〔1〕

## Structure des suites

Dans une suite de plusieurs octets, les premiers bits du premier octet signalent combien d’octets composent la suite. Les octets qui suivent commencent tous par les deux bits 10. 〔1〕

## Suites exclues

Pour une valeur donnée, une suite plus longue que nécessaire est invalide. Les points de code U+D800 à U+DFFF, réservés aux substituts d’UTF-16, sont exclus de l’encodage direct en UTF-8. 〔1〕

## Fiche technique

- Longueur d’une valeur scalaire Unicode en UTF-8 — 1 à 4 octets 〔1〕

## Sources

1. RFC Editor · RFC 3629 · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/info/rfc3629/ — Sections 1, 3 and 4

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
