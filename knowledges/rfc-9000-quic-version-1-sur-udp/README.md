# RFC 9000 QUIC version 1 sur UDP

La RFC 9000 définit le cœur de QUIC version 1, un protocole de transport dont les paquets circulent dans des datagrammes UDP. Une connexion peut porter plusieurs flux simultanés, chacun transmettant des octets dans l’ordre.

## Périmètre de la version 1

Cette version respecte les propriétés communes aux versions de QUIC définies dans la RFC 8999. La RFC 9001 décrit l’intégration de TLS, tandis que la RFC 9002 traite de la détection des pertes et du contrôle de congestion.

## Continuité lors d’un changement de chemin

Les identifiants de connexion permettent de poursuivre un échange sur un nouveau chemin réseau. Dans cette version, la migration est à l’initiative du client. Une connexion peut aussi se poursuivre lorsqu’un équipement de traduction d’adresses change le port UDP associé au client.
