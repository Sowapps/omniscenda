# RFC 9110 — Sémantique commune de HTTP

[Catalogue](../../../../../README.md) · [Informatique](../../../../../navigation/informatique/README.md) · [RFC](../../../../../navigation/informatique/rfc.md)

La RFC 9110 définit le sens des échanges HTTP indépendamment de la version utilisée. Elle précise notamment le rôle des méthodes, des codes d’état et des champs, ainsi que la signification des URI de schéma http et https. 〔1, 2〕

## Répartition des spécifications

La norme STD 97 remplace les RFC 2818, 7231, 7232, 7233, 7235, 7538, 7615 et 7694, reprend les dispositions de la RFC 7230 indépendantes de la syntaxe des messages et de la gestion des connexions HTTP/1.1, et met à jour la RFC 3864. La RFC 9112 reprend les dispositions restantes de la RFC 7230, tandis que la RFC 9111 définit la mise en cache. 〔1, 2〕

## Vérification d’une représentation

Lors d’une requête GET conditionnelle, le champ If-None-Match peut porter l’étiquette ETag d’une représentation déjà conservée par le client. Si la comparaison faible établit une correspondance avec l’étiquette de la représentation sélectionnée, le serveur d’origine renvoie une réponse 304 sans contenu. 〔1, 2〕

## Fiche technique

- Date de publication — juin 2022 〔1〕

## Sources

1. RFC Editor, RFC 9110 — HTTP Semantics · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc9110.txt — En-tête, résumé, § 1.2–1.4 et § 19.1–19.2
2. RFC Editor, RFC 9110 — HTTP Semantics · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc9110.txt — § 8.8.3, § 13.1.2 et § 15.4.5

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
