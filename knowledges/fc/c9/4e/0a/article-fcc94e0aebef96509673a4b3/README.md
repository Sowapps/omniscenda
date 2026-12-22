# RFC 9114 HTTP/3 sur le transport QUIC

[Catalogue](../../../../../README.md) · [Informatique](../../../../../navigation/informatique/README.md) · [RFC](../../../../../navigation/informatique/rfc.md)

La RFC 9114 définit HTTP/3, la manière d’exprimer sur QUIC la sémantique HTTP décrite par la RFC 9110. Elle conserve le modèle de requête et de réponse et confie la gestion des flux au transport QUIC défini par la RFC 9000. 〔1, 2〕

## Un flux par échange

Le client ouvre un flux bidirectionnel pour chaque requête, et le serveur y envoie sa réponse. Plusieurs échanges peuvent progresser sur la même connexion, chacun sur son propre flux. 〔1, 2〕

## Annonce d’un service HTTP/3

Une origine peut signaler un point d’accès équivalent au moyen du champ de réponse Alt-Svc, défini par la RFC 7838. L’exemple du document annonce HTTP/3 avec l’identifiant h3 sur le port UDP 50781 du même hôte. 〔1, 2〕

## Fiche technique

- Date de publication — juin 2022 〔1〕

## Sources

1. RFC Editor (IETF) — HTTP/3 · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc9114.txt — En-tête, §§ 1–2, 4.1 et 12.1, entrées HTTP et QUIC-TRANSPORT
2. RFC Editor (IETF) — HTTP/3 · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc9114.txt — §§ 3.1.1 et 12.1, entrée ALTSVC

## Articles liés

- [RFC 9000 QUIC version 1 sur UDP](../../../../../0c/96/a5/6a/article-0c96a56a18c664ec12cc9a0e/README.md)

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
