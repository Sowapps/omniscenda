# RFC 9000 QUIC version 1 sur UDP

[Catalogue](../../../../../README.md) · [Informatique](../../../../../navigation/informatique/README.md) · [RFC](../../../../../navigation/informatique/rfc.md)

La RFC 9000 définit le cœur de QUIC version 1, un protocole de transport dont les paquets circulent dans des datagrammes UDP. Une connexion peut porter plusieurs flux simultanés, chacun transmettant des octets dans l’ordre. 〔1, 2〕

## Périmètre de la version 1

Cette version respecte les propriétés communes aux versions de QUIC définies dans la RFC 8999. La RFC 9001 décrit l’intégration de TLS, tandis que la RFC 9002 traite de la détection des pertes et du contrôle de congestion. 〔1, 2〕

## Continuité lors d’un changement de chemin

Les identifiants de connexion permettent de poursuivre un échange sur un nouveau chemin réseau. Dans cette version, la migration est à l’initiative du client. Une connexion peut aussi se poursuivre lorsqu’un équipement de traduction d’adresses change le port UDP associé au client. 〔1, 2〕

## Fiche technique

- Date de publication — mai 2021 〔1〕

## Sources

1. RFC Editor (IETF) — QUIC: A UDP-Based Multiplexed and Secure Transport · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc9000.txt — En-tête, §§ 1–2 et 23.1, entrées QUIC-INVARIANTS, QUIC-TLS et QUIC-RECOVERY
2. RFC Editor (IETF) — QUIC: A UDP-Based Multiplexed and Secure Transport · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc9000.txt — §§ 1, 9.2–9.4

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
