# RFC 5321 — Transport du courrier électronique par SMTP

[Catalogue](../../../../../README.md) · [Informatique](../../../../../navigation/informatique/README.md) · [RFC](../../../../../navigation/informatique/rfc.md)

La RFC 5321 spécifie le protocole de base qui transporte le courrier électronique entre systèmes sur [Internet](../../../../../5d/e5/70/dd/article-5de570dd7ee9a22e97a244f3/README.md). Cette édition remplace la RFC 2821 et met à jour la RFC 1123. Un message peut passer par plusieurs relais avant d’atteindre le serveur de destination. SMTP sert à acheminer le courrier, non à consulter les messages déjà déposés dans une boîte. 〔1, 2〕

## Enveloppe et contenu

Avec MAIL, le client fournit le chemin de retour, qui peut être vide pour certaines notifications. Une ou plusieurs commandes RCPT désignent les destinataires de l’enveloppe. Le client transmet le contenu après acceptation de DATA. La [RFC 5322](../../../../../f0/10/d7/00/article-f010d700caec54c92867dcfe/README.md) définit la syntaxe des en-têtes et du corps du message. MIME permet de structurer ce corps. 〔1〕

## Choix du serveur de courrier

Le client SMTP recherche les enregistrements MX du domaine destinataire, dont le format est défini par la [RFC 1035](../../../../../0e/3b/0e/12/article-0e3b0e1296a45ad6c405d789/README.md). Après résolution des éventuels alias, si la recherche [DNS](../../../../../1f/0b/35/72/article-1f0b3572741d6b68cb3b9036/README.md) aboutit à une liste de MX vide, le client suppose un MX de préférence 0 visant le nom résolu. Entre deux hôtes annoncés avec des préférences de 10 et de 20, celui de préférence 10 est prioritaire. 〔1〕

## Du logiciel de messagerie au relais

Lorsqu’il soumet un message par SMTP, le logiciel de messagerie se connecte au serveur sortant indiqué dans sa configuration. Lors d’un relais, le serveur qui a reçu le message devient lui-même client SMTP : il ouvre une nouvelle connexion pour transmettre le courrier au serveur suivant. La recherche des enregistrements MX sert à choisir le serveur de courrier du domaine destinataire ; un relais peut aussi être configuré pour passer par un serveur intermédiaire. La consultation de la boîte relève d’autres protocoles, tels qu’IMAP ou POP. 〔2〕

## Responsabilité après acceptation

Lorsqu’un serveur accepte le message, il prend en charge la suite de son acheminement. Cette acceptation ne prouve donc pas que le message est arrivé dans la boîte du destinataire : le serveur peut n’être qu’un relais. Il lui revient d’assurer la livraison ou de signaler l’échec s’il ne peut pas s’en acquitter. 〔2〕

## Livraison différée

Un échec temporaire ne met pas nécessairement fin à l’acheminement : le serveur expéditeur peut conserver le message en file d’attente et tenter de nouveau de le transmettre. La documentation de Postfix illustre ce mécanisme : quand une destination reste indisponible, le gestionnaire de file d’attente la marque comme indisponible et le courrier qui lui est destiné passe en file d’attente différée. Un délai est associé à chaque message reporté. Lors du parcours de la file différée, Postfix ne remet le message en file active pour une nouvelle tentative qu’une fois ce délai écoulé. 〔2, 3〕

## Extensions du protocole

Le mécanisme d’extension de SMTP permet à un serveur d’annoncer les fonctions supplémentaires qu’il prend en charge. Ces extensions peuvent notamment ajouter des paramètres aux commandes de l’enveloppe. L’authentification SMTP en est un exemple : elle permet de contrôler qui est autorisé à utiliser un serveur pour relayer du courrier, mais ne garantit pas à elle seule que l’adresse d’expédition affichée appartient à l’utilisateur authentifié. 〔2〕

## Fiche technique

- Date de publication — octobre 2008 〔1〕

## Sources

1. RFC Editor, Simple Mail Transfer Protocol · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc5321.txt — En-tête et résumé, § 1.1–1.2, § 2.3.1, § 2.3.9, § 3.3, § 4.1.1.2 et § 5.1
2. Simple Mail Transfer Protocol - Wikipedia · web-ed1690dff4a82c62 · 2026-12-26 · a7d28019c5ad2749db781735d3bc4e7335a421498afef3a50e09d533c938119c — https://en.wikipedia.org/wiki/Simple\_Mail\_Transfer\_Protocol
3. Postfix Bottleneck Analysis · web-16a3889686d2da7d · 2026-12-26 · c3cfb1e273d73e15d8e2c25c39b53308d800563631886adbf19f87cd5d11786e — https://www.postfix.org/QSHAPE\_README.html

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 1](revisions/1/README.md)
