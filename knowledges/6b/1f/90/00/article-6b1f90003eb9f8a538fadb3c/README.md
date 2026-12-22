# RFC 9112 — Structure des messages et connexions en HTTP/1.1

[Catalogue](../../../../../README.md) · [Informatique](../../../../../navigation/informatique/README.md) · [RFC](../../../../../navigation/informatique/rfc.md)

La RFC 9112 définit la forme des requêtes et des réponses HTTP/1.1, leur lecture et la délimitation de leur corps. Elle décrit aussi la gestion des connexions sur lesquelles ces messages circulent. 〔1, 2〕

## Place dans la famille HTTP

La norme STD 99 remplace les dispositions de la RFC 7230 sur les messages et les connexions HTTP/1.1. La RFC 9110 reprend le reste de la RFC 7230 et définit la sémantique commune, tandis que la RFC 9111 traite de la mise en cache. 〔1, 2〕

## Transmission d’un corps de taille inconnue

Le codage de transfert chunked permet d’envoyer un corps dont la taille totale est inconnue au départ en une suite de blocs, chacun précédé de sa longueur en octets écrite en hexadécimal. Un bloc de longueur zéro signale la fin des données, après quoi peuvent venir des champs de fin de message, puis une ligne vide. Le destinataire peut ainsi reconnaître la fin du message sur une connexion qui reste ouverte. 〔1, 2〕

## Fiche technique

- Date de publication — juin 2022 〔1〕

## Sources

1. RFC Editor, RFC 9112 — HTTP/1.1 · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc9112.txt — En-tête, résumé, § 1 et § 13.1
2. RFC Editor, RFC 9112 — HTTP/1.1 · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc9112.txt — § 7.1, description et grammaire de chunked

## Articles liés

- [RFC 9110 — Sémantique commune de HTTP](../../../../../4e/db/88/73/article-4edb8873ee9bffdd431e287d/README.md)

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
