# RFC 9113 — Trames et multiplexage de HTTP/2

[Catalogue](../../../../../README.md) · [Informatique](../../../../../navigation/informatique/README.md) · [RFC](../../../../../navigation/informatique/rfc.md)

La RFC 9113 définit HTTP/2, qui exprime la sémantique commune de HTTP au moyen de trames binaires. Une connexion TCP peut porter plusieurs échanges simultanés, chacun sur son propre flux, et les champs HTTP sont compressés. 〔1, 2〕

## Révision de HTTP/2

Cette édition remplace les RFC 7540 et 8740 et déconseille désormais le mécanisme de signalement des priorités défini dans la RFC 7540. Les méthodes et les codes d’état conservent le sens défini par la RFC 9110, tandis que la RFC 9112 spécifie la syntaxe des messages HTTP/1.1. 〔1, 2〕

## Transport d’une image

Dans l’exemple d’une réponse contenant une image JPEG, une trame HEADERS porte le code 200 et le type de contenu. Une trame DATA porte les octets de l’image, et son indicateur END\_STREAM marque la fin de l’envoi du serveur sur ce flux. 〔1, 2〕

## Fiche technique

- Date de publication — juin 2022 〔1〕

## Sources

1. RFC Editor, RFC 9113 — HTTP/2 · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc9113.txt — En-tête, statut du document, § 1–2, § 8.3.1–8.3.2 et § 12.1–12.2
2. RFC Editor, RFC 9113 — HTTP/2 · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc9113.txt — § 8.1 et § 8.8.4, exemple de réponse avec corps

## Articles liés

- [RFC 9110 — Sémantique commune de HTTP](../../../../../4e/db/88/73/article-4edb8873ee9bffdd431e287d/README.md)

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
