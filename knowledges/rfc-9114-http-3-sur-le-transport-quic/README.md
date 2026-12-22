# RFC 9114 HTTP/3 sur le transport QUIC

La RFC 9114 définit HTTP/3, la manière d’exprimer sur QUIC la sémantique HTTP décrite par la RFC 9110. Elle conserve le modèle de requête et de réponse et confie la gestion des flux au transport QUIC défini par la RFC 9000.

## Un flux par échange

Le client ouvre un flux bidirectionnel pour chaque requête, et le serveur y envoie sa réponse. Plusieurs échanges peuvent progresser sur la même connexion, chacun sur son propre flux.

## Annonce d’un service HTTP/3

Une origine peut signaler un point d’accès équivalent au moyen du champ de réponse Alt-Svc, défini par la RFC 7838. L’exemple du document annonce HTTP/3 avec l’identifiant h3 sur le port UDP 50781 du même hôte.
