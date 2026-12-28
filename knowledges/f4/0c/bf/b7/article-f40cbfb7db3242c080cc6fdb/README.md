# RFC 5321 — Transport du courrier électronique par SMTP

[Catalogue](../../../../../README.md) · [Informatique](../../../../../navigation/informatique/README.md) · [RFC](../../../../../navigation/informatique/rfc.md)

La RFC 5321 spécifie le protocole de base qui transporte le courrier électronique entre systèmes sur [Internet](../../../../../5d/e5/70/dd/article-5de570dd7ee9a22e97a244f3/README.md). Cette édition remplace la RFC 2821 et met à jour la RFC 1123. Un message peut passer par plusieurs relais avant d’atteindre le serveur de destination. SMTP sert à acheminer le courrier, non à consulter les messages déjà déposés dans une boîte. Avec SMTP, le client, qui envoie le message, et le serveur, qui le reçoit, dialoguent au moyen de commandes et de réponses numériques. Dans sa forme d’origine, ce protocole ne prévoyait ni authentification ni chiffrement ; des extensions ont ensuite ajouté ces protections, sans qu’elles soient appliquées partout. 〔1, 2, 4, 5, 6〕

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

## Un dialogue de commandes et de réponses

Un projet de révision de la RFC 5321, diffusé par l’[IETF](../../../../../df/b1/ac/31/article-dfb1ac3143ac5953bd62cadf/README.md), l’organisme qui élabore ces normes, décrit en détail les échanges entre les deux machines. Le client se présente par la commande EHLO ou HELO avant de transmettre un message. Le serveur répond à chaque commande par un code de trois chiffres, généralement suivi d’un texte. Le code s’adresse au logiciel ; le texte est surtout destiné aux personnes. Le premier chiffre indique la nature de la réponse et, sauf extension convenue entre les deux machines, va de 2 à 5. Quatre codes en donnent un exemple. Le code 250 confirme qu’une demande est acceptée. Le code 354, renvoyé après DATA, est une réponse intermédiaire : le serveur attend le texte du message. Le code 450 signale un refus temporaire, par exemple lorsque le serveur est momentanément indisponible. Le code 521 signale un refus permanent, celui d’une machine qui n’assure pas de service SMTP. Un logiciel qui ne connaît pas un code peut ainsi décider de la suite d’après son premier chiffre. Le client marque la fin du contenu par une ligne ne comportant qu’un point. Le serveur accepte alors le message ou le refuse. S’il répond 250, les erreurs découvertes plus tard doivent être signalées par un message électronique. La commande QUIT sert à clore la session. 〔4〕

## Les traces du trajet

Selon le même projet de révision, chaque serveur SMTP qui accepte un message, pour le relayer ou pour le livrer, inscrit une ligne « Received » au début des données. Cette ligne indique la machine qui a envoyé le message, celle qui l’a reçu, ainsi que la date et l’heure de réception. Un message relayé en porte donc plusieurs, la plus récente étant placée au-dessus des précédentes. Hormis l’ajout de telles traces et une éventuelle détection des boucles d’acheminement, un simple relais ne doit ni examiner ni modifier les en-têtes et le corps. Les lignes « Received » aident ainsi à reconstituer un trajet, mais elles ne certifient pas l’identité de l’auteur : le même document rappelle que SMTP permet de fabriquer des messages qui semblent venir de quelqu’un d’autre. 〔4〕

## Ports et dépôt des messages

Un port est un numéro qui oriente une connexion vers un service donné d’une machine. D’après l’article de Wikipédia en anglais consacré à SMTP, les serveurs de courrier communiquent généralement entre eux par le port 25. Pour déposer un message à envoyer, les logiciels de messagerie utilisent plutôt les ports 587 ou 465, même si beaucoup de fournisseurs acceptent encore le dépôt par le port 25. Cette séparation distingue deux rôles. Le serveur de dépôt reçoit le courrier de ses propres utilisateurs et leur demande de s’authentifier ; le serveur de transfert échange du courrier avec d’autres serveurs. Le même logiciel peut assurer les deux fonctions. Selon la même source, de nombreux fournisseurs d’accès bloquent les connexions sortantes de leurs clients vers le port 25, surtout pour limiter le courrier indésirable. Le port 465 est associé à une connexion chiffrée, tandis que le port 587 peut être utilisé avec ou sans chiffrement. La RFC 8314, telle que la résume cet article, recommande de toujours chiffrer le dépôt et la consultation du courrier avec [TLS](../../../../../0d/fc/92/ac/article-0dfc92aca02920fc93b90f67/README.md), un protocole qui protège les données pendant leur transmission. 〔5〕

## Origines et évolution de la norme

L’article de Wikipédia en anglais fait remonter les origines de SMTP à 1980, à partir de procédés employés depuis 1971 sur ARPANET, un réseau précurseur d’Internet. La RFC 821 fait partie des premières spécifications dont la norme actuelle conserve des éléments ; la plupart des fonctions anciennes sont restées inchangées, selon le projet de révision de la RFC 5321. Faute d’authentification, les premiers serveurs étaient des « relais ouverts » : ils pouvaient transmettre le courrier de n’importe qui, ce qui a facilité l’envoi de courrier indésirable. Des chiffres de l’Internet Mail Consortium, rapportés par Wikipédia, évaluent la part des relais ouverts à 55 % des serveurs de courrier en 1998 et à moins de 1 % en 2002. Entre-temps, deux spécifications publiées en 1998 et en 1999 avaient introduit le dépôt distinct des messages et l’authentification SMTP. Cette succession ne prouve pas qu’elles expliquent à elles seules la baisse : de nombreux fournisseurs ont aussi bloqué les relais ouverts. Le projet de révision doit remplacer la RFC 5321 et intégrer plusieurs textes complémentaires, dont celui qui permet à un domaine d’indiquer qu’il ne reçoit pas de courrier. Ce projet ne permet pas, à lui seul, de savoir si la nouvelle norme a été publiée. 〔5, 4〕

## Usurpation d’adresse et chiffrement

Deux risques sont à distinguer : la falsification de l’expéditeur et la lecture du message pendant son transport. Sur le premier point, le projet de révision de la RFC 5321 reconnaît que même un utilisateur peu expérimenté peut créer un message trompeur en s’adressant directement à un serveur. Il n’accorde une très grande confiance à l’origine d’un message qu’aux méthodes de bout en bout qui portent sur le message lui-même, comme les signatures numériques de PGP ou de S/MIME. D’autres mécanismes permettent au serveur qui reçoit un message de contrôler le domaine d’expédition. Selon l’article de Wikipédia en anglais consacré à DMARC, SPF vérifie que l’adresse IP du serveur expéditeur, c’est-à-dire son numéro sur le réseau, est autorisée par le propriétaire du domaine indiqué dans la commande MAIL. DKIM permet de signer des parties du message ; la clé publique nécessaire au contrôle de cette signature se trouve dans le DNS. DMARC exige qu’au moins un de ces deux contrôles réussisse pour un domaine qui concorde avec celui de l’expéditeur affiché. Le propriétaire du domaine peut aussi y indiquer que faire en cas d’échec, par exemple rejeter le message ou le mettre en quarantaine. DMARC ne détermine toutefois pas directement si un message est indésirable ou frauduleux. Une étude présentée à la conférence IMC, consacrée à la mesure d’Internet, a examiné l’adoption de ces mécanismes et du chiffrement. Elle porte sur les serveurs du million de domaines les plus visités selon le classement Alexa et sur plus d’un an de connexions avec Gmail. Les grands fournisseurs, dont Gmail, Yahoo et Outlook, chiffraient et authentifiaient les messages de leur propre initiative. En revanche, parmi plus de 700 000 autres serveurs SMTP, seuls 35 % configuraient correctement le chiffrement et 1,1 % publiaient une politique DMARC. Ces résultats décrivent la période étudiée, non la situation actuelle. Le résumé de l’étude ne précise pas les dates de cette période : ces taux ne permettent donc pas de dire quelle part des serveurs est protégée aujourd’hui. L’étude relève aussi une faiblesse du chiffrement : pour permettre un déploiement progressif, les règles de SMTP favorisent la transmission en clair plutôt que l’échec de l’envoi. Un attaquant placé sur le réseau peut en profiter pour empêcher le chiffrement, ou falsifier les enregistrements MX pour détourner le courrier. Dans sept pays, plus de 20 % des messages destinés à Gmail arrivaient en clair à cause d’attaquants présents sur le réseau, selon les auteurs. 〔4, 6, 7〕

## Fiche technique

- Date de publication — octobre 2008 〔1〕

## Sources

1. RFC Editor, Simple Mail Transfer Protocol · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc5321.txt — En-tête et résumé, § 1.1–1.2, § 2.3.1, § 2.3.9, § 3.3, § 4.1.1.2 et § 5.1
2. Simple Mail Transfer Protocol - Wikipedia · web-ed1690dff4a82c62 · 2026-12-26 · a7d28019c5ad2749db781735d3bc4e7335a421498afef3a50e09d533c938119c — https://en.wikipedia.org/wiki/Simple\_Mail\_Transfer\_Protocol
3. Postfix Bottleneck Analysis · web-16a3889686d2da7d · 2026-12-26 · c3cfb1e273d73e15d8e2c25c39b53308d800563631886adbf19f87cd5d11786e — https://www.postfix.org/QSHAPE\_README.html
4. Simple Mail Transfer Protocol · web-97519b30c44d8af1 · 2026-12-27 · c0d14470d12e7f9a392cf4c6a6a5bc8c334b4df9015621cd2eae2ffe79080aed — https://www.ietf.org/archive/id/draft-ietf-emailcore-rfc5321bis-44.html
5. Simple Mail Transfer Protocol - Wikipedia · web-7c4ef110f95bd096 · 2026-12-27 · 7a45d06adad105493e7e3878ad141e7f2d8d25905d2e8670f3919627fc15c31b — https://en.wikipedia.org/wiki/SMTP
6. Neither snow nor rain nor mitm . . . an empirical analysis of email delivery security \| IMC publication · web-8afa0f79e68745d8 · 2026-12-27 · 533abd1044fb0a83f7b7c5319e548c67523a4ee8229b5837dc23bb35e8be7e65 — https://elie.net/publication/neither-snow-nor-rain-nor-mitm-an-empirical-analysis-of-email-delivery-security
7. DMARC - Wikipedia · web-de598abb05c1cf15 · 2026-12-27 · 8f7789270e9c969d8c33df44f35102e62d3117372b07ef11a18d08fd4dad097b — https://en.wikipedia.org/wiki/DMARC

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 2](revisions/2/README.md)
- [Version 1](revisions/1/README.md)
