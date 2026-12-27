# RFC 9113 — Trames et multiplexage de HTTP/2

[Catalogue](../../../../../README.md) · [Informatique](../../../../../navigation/informatique/README.md) · [RFC](../../../../../navigation/informatique/rfc.md)

La RFC 9113 définit HTTP/2, qui exprime la sémantique commune de [HTTP](../../../../../4f/6d/c0/e0/article-4f6dc0e0a6a553b2c175708b/README.md) au moyen de trames binaires. Une connexion [TCP](../../../../../8d/3d/1f/39/article-8d3d1f399698be7cf9bc1d8d/README.md) peut porter plusieurs échanges simultanés, chacun sur son propre flux, et les champs HTTP sont compressés. Ce partage réduit le besoin d’ouvrir des connexions TCP en parallèle, mais une perte de paquets sur une connexion peut retarder tous les échanges qu’elle transporte. 〔1, 2, 3, 4〕

## Révision de HTTP/2

Cette édition remplace les RFC 7540 et 8740 et déconseille désormais le mécanisme de signalement des priorités défini dans la RFC 7540. Les méthodes et les codes d’état conservent le sens défini par la [RFC 9110](../../../../../4e/db/88/73/article-4edb8873ee9bffdd431e287d/README.md), tandis que la [RFC 9112](../../../../../6b/1f/90/00/article-6b1f90003eb9f8a538fadb3c/README.md) spécifie la syntaxe des messages HTTP/1.1. 〔1, 2〕

## Transport d’une image

Dans l’exemple d’une réponse contenant une image [JPEG](../../../../../b1/36/64/b5/article-b13664b51f14622a08212faf/README.md), une trame HEADERS porte le code 200 et le type de contenu. Une trame DATA porte les octets de l’image, et son indicateur END\_STREAM marque la fin de l’envoi du serveur sur ce flux. 〔1, 2〕

## Ouverture de la connexion

Lorsque la connexion est protégée par [TLS](../../../../../0d/fc/92/ac/article-0dfc92aca02920fc93b90f67/README.md), le choix de HTTP/2 se fait pendant la négociation TLS, par le mécanisme ALPN de sélection du protocole applicatif. Sur une connexion TCP non chiffrée, un client qui sait déjà que le serveur accepte HTTP/2 peut lui envoyer directement le préambule de connexion, qui permet au serveur de reconnaître le protocole. 〔3〕

## Contrôle de flux

L’envoi des trames DATA est limité par un crédit exprimé en octets, appelé fenêtre de contrôle de flux. Deux fenêtres s’appliquent à ces données : celle du flux et celle de la connexion entière. La trame WINDOW\_UPDATE permet de renouveler le crédit. Si une réduction de la fenêtre d’un flux fait passer le crédit disponible sous zéro, l’émetteur doit attendre qu’il redevienne positif avant de reprendre l’envoi de données sur ce flux. 〔3〕

## Fermeture d’un flux

La trame RST\_STREAM permet d’interrompre un flux sans fermer la connexion. Si le client ou le serveur envoie cette trame sur un flux ouvert ou semi-fermé de son côté, il peut encore recevoir des trames que son interlocuteur avait envoyées ou mises en file avant de traiter le signal d’interruption. Il doit traiter chaque trame tardive au minimum requis, puis l’écarter. Il doit notamment mettre à jour l’état de la compression des champs pour les trames HEADERS et PUSH\_PROMISE, et décompter le contenu des trames DATA de la fenêtre de contrôle de flux de la connexion. 〔3〕

## Envoi anticipé par le serveur

La norme prévoit un mode facultatif dans lequel le serveur anticipe une requête du client. Il annonce cette requête au moyen d’une trame PUSH\_PROMISE, puis peut en envoyer la réponse sur un flux distinct. Le client peut ainsi recevoir une ressource sans avoir à la demander lui-même, au prix d’un trafic potentiellement inutile si la ressource ne lui sert pas. 〔3, 4〕

## Fiche technique

- Date de publication — juin 2022 〔1〕

## Sources

1. RFC Editor, RFC 9113 — HTTP/2 · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc9113.txt — En-tête, statut du document, § 1–2, § 8.3.1–8.3.2 et § 12.1–12.2
2. RFC Editor, RFC 9113 — HTTP/2 · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc9113.txt — § 8.1 et § 8.8.4, exemple de réponse avec corps
3. RFC 9113: HTTP/2 · web-cbe47a4a521ee89c · 2026-12-26 · df5a65a455e7060a7e23a361f7bd7ce7bca2685d246b687623ce2c7068d80d42 — https://www.rfc-editor.org/rfc/rfc9113.html
4. HTTP/2 - Wikipedia · web-143aa57492591721 · 2026-12-26 · cafe3f2caec06d8a446825ea36225201eae55136245bf03b1f0cdfe828e78f3c — https://en.wikipedia.org/wiki/HTTP/2

## Articles liés

- [RFC 9110 — Sémantique commune de HTTP](../../../../../4e/db/88/73/article-4edb8873ee9bffdd431e287d/README.md)

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 1](revisions/1/README.md)
