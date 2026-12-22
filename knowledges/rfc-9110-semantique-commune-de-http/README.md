# RFC 9110 — Sémantique commune de HTTP

La RFC 9110 définit le sens des échanges HTTP indépendamment de la version utilisée. Elle précise notamment le rôle des méthodes, des codes d’état et des champs, ainsi que la signification des URI de schéma http et https.

## Répartition des spécifications

La norme STD 97 remplace les RFC 2818, 7231, 7232, 7233, 7235, 7538, 7615 et 7694, reprend les dispositions de la RFC 7230 indépendantes de la syntaxe des messages et de la gestion des connexions HTTP/1.1, et met à jour la RFC 3864. La RFC 9112 reprend les dispositions restantes de la RFC 7230, tandis que la RFC 9111 définit la mise en cache.

## Vérification d’une représentation

Lors d’une requête GET conditionnelle, le champ If-None-Match peut porter l’étiquette ETag d’une représentation déjà conservée par le client. Si la comparaison faible établit une correspondance avec l’étiquette de la représentation sélectionnée, le serveur d’origine renvoie une réponse 304 sans contenu.
