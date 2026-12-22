# RFC 1034 — Concepts et organisation du système de noms de domaine

[Catalogue](../../../../../README.md) · [Informatique](../../../../../navigation/informatique/README.md) · [RFC](../../../../../navigation/informatique/rfc.md)

La RFC 1034 présente le DNS comme un espace de noms hiérarchique auquel sont associés des enregistrements de ressources. Elle décrit le rôle des serveurs de noms et des résolveurs, qui interrogent ces serveurs pour obtenir les données demandées par les applications. 〔1, 2〕

## Zones et délégations

Les données faisant autorité sont regroupées en zones. Lorsqu’une partie de l’arborescence est déléguée, les enregistrements NS de la zone parente désignent les serveurs de la zone déléguée. 〔1, 2〕

## Une recherche d’adresse

Dans un exemple de la RFC, une requête d’adresse pour BRL.MIL adressée à C.ISI.EDU reçoit un renvoi vers deux serveurs faisant autorité pour MIL. Ce scénario illustre la recherche par renvois successifs, dont les messages sont spécifiés dans le document compagnon, la RFC 1035. 〔1, 2〕

## Fiche technique

- Date de publication — novembre 1987 〔1〕

## Sources

1. RFC Editor, Domain Names — Concepts and Facilities · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc1034.txt — En-tête et § 1, § 2.4, § 4.2.1 et § 6.2.6
2. RFC Editor, Domain Names — Implementation and Specification · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc1035.txt — En-tête et § 1, § 3.3.12, § 3.5 et § 4.1

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
