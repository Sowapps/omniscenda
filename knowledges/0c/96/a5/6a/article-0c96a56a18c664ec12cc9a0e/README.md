# RFC 9000 QUIC version 1 sur UDP

[Catalogue](../../../../../README.md) · [Informatique](../../../../../navigation/informatique/README.md) · [RFC](../../../../../navigation/informatique/rfc.md)

La RFC 9000 définit le cœur de QUIC version 1, un protocole de transport dont les paquets circulent dans des datagrammes [UDP](../../../../../63/f7/03/08/article-63f70308db84119ac82b21f3/README.md). Une connexion peut porter plusieurs flux simultanés, chacun transmettant des octets dans l’ordre. HTTP/3 s’appuie sur QUIC pour transporter les échanges du [Web](../../../../../ff/ba/b4/fd/article-ffbab4fdc5c21d34b15fc5a1/README.md), mais QUIC fournit des mécanismes de transport distincts du protocole applicatif. 〔1, 2, 3〕

## Périmètre de la version 1

Cette version respecte les propriétés communes aux versions de QUIC définies dans la RFC 8999. La RFC 9001 décrit l’intégration de [TLS](../../../../../0d/fc/92/ac/article-0dfc92aca02920fc93b90f67/README.md), tandis que la RFC 9002 traite de la détection des pertes et du contrôle de congestion. 〔1, 2〕

## Continuité lors d’un changement de chemin

Les identifiants de connexion permettent de poursuivre un échange sur un nouveau chemin réseau. Dans cette version, la migration est à l’initiative du client. Une connexion peut aussi se poursuivre lorsqu’un équipement de traduction d’adresses change le port UDP associé au client. 〔1, 2〕

## Établissement de la connexion

Le client et le serveur négocient les paramètres de transport en même temps qu’ils établissent la protection cryptographique de la connexion. Les messages de négociation TLS voyagent dans des trames QUIC, c’est-à-dire des unités d’information contenues dans les paquets. Lors d’une reprise de session, le mode 0‑RTT permet au client d’envoyer des données applicatives avant la fin de la négociation. Le serveur peut refuser cet envoi anticipé. Comme ces données peuvent être rejouées, c’est-à-dire présentées de nouveau au serveur, leur envoi en 0‑RTT exige que le protocole applicatif définisse les usages autorisés. Sans ces règles, le 0‑RTT peut encore transporter des trames QUIC, mais seulement si elles ne contiennent pas de données applicatives. 〔4, 5〕

## Sens des échanges et contrôle de flux

Dans un flux unidirectionnel, les données vont de l’extrémité qui ouvre le flux vers l’autre. Dans un flux bidirectionnel, les deux extrémités peuvent envoyer des données. QUIC limite le nombre de flux qu’une extrémité peut ouvrir. Pour les données, le récepteur annonce à l’émetteur des limites, par flux et pour l’ensemble de la connexion, puis peut les relever. Lorsque la limite applicable est atteinte, l’émetteur ne peut plus envoyer de nouvelles données dans le périmètre concerné. 〔4, 3〕

## Effet des pertes sur les flux

Lorsqu’un paquet est déclaré perdu, les informations encore nécessaires sont renvoyées dans un nouveau paquet portant un autre numéro. Ce numéro indique l’ordre d’envoi des paquets au sein d’un même espace de numérotation, tandis que la position des octets dans le flux détermine leur ordre de livraison. Un flux qui n’avait pas de données dans le paquet perdu n’a pas à attendre les octets manquants d’un autre flux. En revanche, la perte d’un paquet qui transportait des données de plusieurs flux peut retarder la livraison dans chacun de ces flux. Même les flux dont aucun octet n’a été perdu peuvent être ralentis : le contrôle de congestion limite la quantité de données que l’émetteur peut avoir en transit pour l’ensemble de la connexion. Le contrôle de flux, lui, applique les limites de données annoncées par le récepteur, par flux et pour l’ensemble de la connexion. 〔6, 4, 3〕

## Informations visibles sur le réseau

Pour les paquets que QUIC protège en intégrité et chiffre, la protection de l’intégrité couvre tout le paquet, en-tête compris, tandis que le chiffrement n’en couvre qu’une partie. Cette description ne vaut pas pour tous les paquets : les paquets de négociation de version ne sont ni protégés en intégrité ni chiffrés. Même lorsque les données sont chiffrées, certaines caractéristiques du trafic restent observables : dans leur étude sur la classification du trafic QUIC, les auteurs de Balancing Complexity and Performance in Convolutional Neural Network Models for QUIC Traffic Classification utilisent notamment la taille des paquets et le délai écoulé depuis le paquet précédent. 〔4, 7, 8〕

## Fiche technique

- Date de publication — mai 2021 〔1〕

## Sources

1. RFC Editor (IETF) — QUIC: A UDP-Based Multiplexed and Secure Transport · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc9000.txt — En-tête, §§ 1–2 et 23.1, entrées QUIC-INVARIANTS, QUIC-TLS et QUIC-RECOVERY
2. RFC Editor (IETF) — QUIC: A UDP-Based Multiplexed and Secure Transport · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc9000.txt — §§ 1, 9.2–9.4
3. RFC 9114: HTTP/3 · web-374dd5c3c9993994 · 2026-12-26 · 9295268c32dacf5298a199016f95d75a7c649f83450eb38905c12de6cd12cd66 — https://www.rfc-editor.org/rfc/rfc9114.html
4. RFC 9000: QUIC: A UDP-Based Multiplexed and Secure Transport · web-d9d82e5868bf0f37 · 2026-12-26 · 2606485275c113d6d153d4e7144d8ea56e2dcdd899ccc3659531a40e392f2445 — https://www.rfc-editor.org/rfc/rfc9000.html
5. RFC 9001: Using TLS to Secure QUIC \| RFC Editor · web-3d2a87b455cecf71 · 2026-12-26 · 31a8e90086ee5ab006fd4cd27e55ea89fb73af0660e464dde3e5cd06da5a7274 — https://www.rfc-editor.org/info/rfc9001/
6. RFC 9002: QUIC Loss Detection and Congestion Control \| RFC Editor · web-8f1917396b549491 · 2026-12-26 · 84f56c13d8b940a73d37a137f6cde433418c98dc7882cdbe89bfb1b441e1a8ba — https://www.rfc-editor.org/info/rfc9002/
7. RFC 8999: Version-Independent Properties of QUIC · web-e5af78311e29360d · 2026-12-26 · 675f84c98b15511c50e5761a668ad9578a2696e24d00f0f2a9da444e18be0937 — https://www.rfc-editor.org/rfc/rfc8999.html
8. Balancing Complexity and Performance in Convolutional Neural Network Models for QUIC Traffic Classification · PMC12349536 · 2026-12-26 · 14d6863fdbd6be1cf7a88e9a8b1397b0e7194f05562e855513e40d18b3371370 — https://pmc-oa-opendata.s3.amazonaws.com/PMC12349536.1/PMC12349536.1.xml

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 1](revisions/1/README.md)
