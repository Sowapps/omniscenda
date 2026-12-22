# RFC 9111 — Mise en cache des réponses HTTP

[Catalogue](../../../../../README.md) · [Informatique](../../../../../navigation/informatique/README.md) · [RFC](../../../../../navigation/informatique/rfc.md)

La RFC 9111 définit comment un cache HTTP conserve des réponses et dans quelles conditions il peut les réutiliser. Elle fixe aussi le sens des champs qui gouvernent cette réutilisation, notamment Cache-Control, Age et Expires. 〔1, 2〕

## Durée de fraîcheur

Cette édition, publiée comme STD 98, remplace la RFC 7234 et s’appuie sur la sémantique HTTP de la RFC 9110. Dans une réponse, la directive max-age exprime une durée de fraîcheur en secondes. Une réponse conservée dont l’âge calculé est de 30 secondes est encore fraîche si sa durée de fraîcheur est de 60 secondes. 〔1, 2〕

## Validation d’une réponse conservée

Lorsqu’il ne peut pas servir une réponse conservée, le cache peut interroger le serveur avec une requête conditionnelle fondée sur un validateur comme ETag. Une réponse 304 permet de mettre à jour les champs de la réponse conservée correspondante et de réutiliser son contenu. 〔1, 2〕

## Fiche technique

- Date de publication — juin 2022 〔1〕

## Sources

1. RFC Editor, RFC 9111 — HTTP Caching · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc9111.txt — En-tête, résumé, § 3–4, § 4.2–4.2.3, § 5.1–5.3 et § 9.1
2. RFC Editor, RFC 9111 — HTTP Caching · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc9111.txt — § 4.3–4.3.1 et § 4.3.3–4.3.4

## Articles liés

- [RFC 9110 — Sémantique commune de HTTP](../../../../../4e/db/88/73/article-4edb8873ee9bffdd431e287d/README.md)

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
