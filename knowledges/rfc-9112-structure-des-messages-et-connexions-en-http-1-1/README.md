# RFC 9112 — Structure des messages et connexions en HTTP/1.1

La RFC 9112 définit la forme des requêtes et des réponses HTTP/1.1, leur lecture et la délimitation de leur corps. Elle décrit aussi la gestion des connexions sur lesquelles ces messages circulent.

## Place dans la famille HTTP

La norme STD 99 remplace les dispositions de la RFC 7230 sur les messages et les connexions HTTP/1.1. La RFC 9110 reprend le reste de la RFC 7230 et définit la sémantique commune, tandis que la RFC 9111 traite de la mise en cache.

## Transmission d’un corps de taille inconnue

Le codage de transfert chunked permet d’envoyer un corps dont la taille totale est inconnue au départ en une suite de blocs, chacun précédé de sa longueur en octets écrite en hexadécimal. Un bloc de longueur zéro signale la fin des données, après quoi peuvent venir des champs de fin de message, puis une ligne vide. Le destinataire peut ainsi reconnaître la fin du message sur une connexion qui reste ouverte.
