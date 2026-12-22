# RFC 9113 — Trames et multiplexage de HTTP/2

La RFC 9113 définit HTTP/2, qui exprime la sémantique commune de HTTP au moyen de trames binaires. Une connexion TCP peut porter plusieurs échanges simultanés, chacun sur son propre flux, et les champs HTTP sont compressés.

## Révision de HTTP/2

Cette édition remplace les RFC 7540 et 8740 et déconseille désormais le mécanisme de signalement des priorités défini dans la RFC 7540. Les méthodes et les codes d’état conservent le sens défini par la RFC 9110, tandis que la RFC 9112 spécifie la syntaxe des messages HTTP/1.1.

## Transport d’une image

Dans l’exemple d’une réponse contenant une image JPEG, une trame HEADERS porte le code 200 et le type de contenu. Une trame DATA porte les octets de l’image, et son indicateur END_STREAM marque la fin de l’envoi du serveur sur ce flux.
