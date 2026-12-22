# RFC 9111 — Mise en cache des réponses HTTP

La RFC 9111 définit comment un cache HTTP conserve des réponses et dans quelles conditions il peut les réutiliser. Elle fixe aussi le sens des champs qui gouvernent cette réutilisation, notamment Cache-Control, Age et Expires.

## Durée de fraîcheur

Cette édition, publiée comme STD 98, remplace la RFC 7234 et s’appuie sur la sémantique HTTP de la RFC 9110. Dans une réponse, la directive max-age exprime une durée de fraîcheur en secondes. Une réponse conservée dont l’âge calculé est de 30 secondes est encore fraîche si sa durée de fraîcheur est de 60 secondes.

## Validation d’une réponse conservée

Lorsqu’il ne peut pas servir une réponse conservée, le cache peut interroger le serveur avec une requête conditionnelle fondée sur un validateur comme ETag. Une réponse 304 permet de mettre à jour les champs de la réponse conservée correspondante et de réutiliser son contenu.
