# JSON-RPC

[Catalogue](../../../../../README.md) · [Web](../../../../../navigation/web/README.md) · [Interfaces](../../../../../navigation/web/interfaces.md)

JSON-RPC est un protocole informatique d'appel de procédure à distance : il permet à un logiciel, le client, de demander à un autre système, le serveur, d'exécuter une opération appelée méthode. Son nom associe JSON, pour JavaScript Object Notation, le format de données dans lequel les messages sont écrits, et RPC, pour Remote Procedure Call, l'appel de procédure à distance. Proche du protocole XML-RPC, il se veut léger et ne définit que peu de types de données et de commandes. Il fixe la forme des messages et leurs règles de traitement, mais pas le moyen de les transporter. Sa version d'origine date de 2005 et la version 2.0 a été révisée en 2010. Le réseau Ethereum et le Language Server Protocol, entre autres, s'en servent. 〔1, 2, 3〕

## Le déroulement d'un appel

En général, un client veut appeler une seule méthode du système distant. Sa requête peut être accompagnée de paramètres, c'est-à-dire des valeurs dont la méthode a besoin. Selon la version du protocole, ils sont transmis dans un tableau, qui est une liste de valeurs, ou dans un objet, qui associe un nom à chaque valeur. Ils peuvent aussi être omis. La requête porte un identifiant, nommé « id », choisi par le client : une chaîne de caractères, un nombre ou, bien que ce soit déconseillé, la valeur nulle. Le serveur doit reprendre cet identifiant dans sa réponse. Le client sait ainsi à quelle demande correspond chaque réponse, ce qui est utile lorsque plusieurs appels sont en cours. Sur Ethereum, par exemple, la méthode eth\_estimateGas demande une estimation du « gas » nécessaire au déploiement d'un programme sur le réseau, autrement dit de la quantité de calcul à payer. Le client envoie la demande à un nœud, un ordinateur du réseau, et celui-ci renvoie l'estimation. 〔1, 4, 2〕

## Notifications et appels multiples

Certains messages n'appellent aucune réponse. JSON-RPC les nomme notifications. Dans la version 2.0, une notification se reconnaît à l'absence d'identifiant ; dans la version 1.0, l'identifiant était présent mais nul. Comme le serveur ne répond pas, ce message ne permet pas à lui seul au client de savoir si sa demande a été traitée. Le protocole permet également d'envoyer plusieurs appels au serveur, qui peut y répondre de façon asynchrone, c'est-à-dire sans que le client doive attendre chaque réponse avant de poursuivre. Les documents cités ici ne permettent pas de préciser les règles applicables aux appels regroupés dans un même message. 〔1, 4〕

## Le signalement des erreurs

Quand un appel échoue, un code numérique indique la nature du problème. La copie des règles du protocole publiée dans la documentation du logiciel Kerio Control énumère cinq codes précis. Le code -32700 signale un texte JSON invalide, que le serveur n'a pas pu analyser. Le code -32600 désigne un message qui est du JSON, mais pas une requête valide. Le code -32601 indique que la méthode n'existe pas ou n'est pas disponible, et le code -32602 que ses paramètres sont incorrects. Le code -32603 correspond à une erreur interne de JSON-RPC. S'y ajoute une plage, de -32099 à -32000, réservée aux erreurs de serveur que chaque logiciel définit lui-même. Leur sens exact dépend donc du logiciel employé, et il faut consulter sa documentation pour les interpréter. 〔4〕

## L'indépendance à l'égard du transport

JSON-RPC n'impose pas de canal de communication. Ses messages peuvent circuler par HTTP, le protocole du Web, par une connexion TCP, qui relie deux machines d'un réseau, ou même à l'intérieur d'un seul programme. Il est aussi dit « sans état » : le protocole lui-même ne prévoit pas de mémoire des échanges d'un appel à l'autre. Cette souplesse laisse des choix à ceux qui l'emploient. Une version de la spécification du Language Server Protocol, publiée par Microsoft, ajoute par exemple devant chaque contenu JSON-RPC un en-tête comparable à ceux de HTTP. Elle n'accepte en outre que l'encodage de caractères UTF-8 pour ce contenu. Ces règles appartiennent au Language Server Protocol, et non à JSON-RPC en général. 〔1, 2, 3〕

## L'évolution des versions

La chronologie donnée par Wikipédia fait remonter la version 1.0 à 2005. Un document de travail pour une version 1.1 suit en août 2006. Il ajoute les paramètres nommés, des codes d'erreur précis et des fonctions d'introspection, qui servent à interroger un service sur ce qu'il propose. Deux propositions concurrentes paraissent en mai et en juillet 2007. En décembre 2007, une proposition porte le numéro 1.2 ; une révision ultérieure de ce texte est rebaptisée 2.0. La proposition de spécification 2.0 est datée de mai 2009, et sa version révisée de mars 2010. Cette dernière est la plus récente de la chronologie. Les versions ne sont pas interchangeables dans tous leurs détails, comme le montre la façon différente de marquer une notification en 1.0 et en 2.0. Deux logiciels qui dialoguent doivent donc s'accorder sur la version employée. Le Language Server Protocol, par exemple, indique toujours « 2.0 » dans ses messages. 〔1, 3〕

## Deux exemples d'utilisation

Ethereum est un réseau pair à pair, donc formé de machines reliées directement entre elles, sur lequel circule une cryptomonnaie, l'Ether. Selon la documentation d'ethereum.org, tous les logiciels clients de ce réseau mettent en œuvre une spécification fondée sur JSON-RPC. Une application dispose ainsi, d'après elle, d'un ensemble uniforme de méthodes, quel que soit le client interrogé. Cette page traite toutefois surtout d'une catégorie de logiciels, les clients dits « d'exécution ». Une autre catégorie, les clients dits « de consensus », a aussi sa propre interface, documentée à part, qui permet notamment de consulter des informations sur le nœud. La page ne permet donc pas de conclure que les deux catégories offrent les mêmes méthodes. Ethereum ajoute à JSON-RPC ses conventions, comme l'écriture des quantités en hexadécimal, c'est-à-dire en base seize. Des bibliothèques permettent aussi aux développeurs de ne pas rédiger eux-mêmes les requêtes JSON-RPC. Le Language Server Protocol organise des échanges entre un client et un serveur, notamment au sujet de documents texte. Ses requêtes, réponses et notifications sont décrites avec JSON-RPC. Dans la version de sa spécification citée ici, les paramètres, s'il y en a, devraient être des objets, sans que les tableaux soient interdits dans les messages personnalisés. Une notification particulière sert à annuler une requête en cours, mais le serveur doit tout de même répondre à cette requête. Dans les deux cas, JSON-RPC fournit la forme commune des messages, tandis que le système qui l'emploie définit les méthodes et leur sens. Ces deux exemples ne suffisent pas à mesurer la diffusion générale du protocole. 〔5, 2, 3〕

## La sécurité des services exposés

JSON-RPC ne fournit pas directement de moyen de vérifier l'identité de l'appelant ni ses droits. Cette protection doit donc être assurée autour du protocole, par exemple dans la configuration du logiciel qui reçoit les appels. Une étude diffusée sur arXiv montre ce qui peut arriver sur Ethereum lorsqu'elle manque. Certains clients mal configurés acceptaient des appels venus de n'importe quelle machine, sans authentification. Des attaquants pouvaient alors déclencher des transferts de cryptomonnaie au nom du titulaire du compte. Pour les observer, les auteurs ont exposé pendant six mois un leurre sur le port 8545, le point d'accès réseau habituel de ce service, et ont enregistré de véritables tentatives de vol. En sondant des nœuds publics d'Ethereum, ils ont aussi estimé que 7 % d'entre eux restaient vulnérables au moment de l'étude. Ce résultat concerne ce seul réseau à cette période et ne vaut pas pour l'ensemble des services JSON-RPC. Selon les auteurs, un changement de configuration du client suffit à corriger le problème. 〔1, 5〕

## Sources

1. JSON-RPC - Wikipedia · web-0b27c1050aef1862 · 2026-12-28 · f0b98dbeb7c83c8f9b0a1658f9eb70dabdb503072bf9f47af95e52e38d8f3a97 — https://en.wikipedia.org/wiki/JSON-RPC
2. JSON-RPC API \| ethereum.org · web-3f929d534aab405b · 2026-12-28 · 1cfbbcecb4430bcfb0d7db7a1aac0c1a186833bf704554454fd138e24585cba0 — https://ethereum.org/developers/docs/apis/json-rpc/
3. Specification · web-2e5411c3a448ab4d · 2026-12-28 · d6458a1b55b16566a06dd1f64aefb0604074e5146fa65ffbd8e5cf105cf49fe3 — https://microsoft.github.io/language-server-protocol/specifications/specification-3-16/
4. Administration API for Kerio Control: Main Page · web-d236e242c09837b5 · 2026-12-28 · c441d5ad44d2c505acdd904e857c513139dff8e30dcb28d2f255b4541a891ead — https://manuals.gfi.com/en/kerio/api/control/reference/jsonrpc\_specification.html
5. \[1904.01981\] Towards a First Step to Understand the Cryptocurrency Stealing Attack on Ethereum · web-30b15c18e585bb33 · 2026-12-28 · 723cf6bd0815ea3895bf72af513653ebae86e7dc2d320112ba99b81087dd9f57 — https://ar5iv.arxiv.org/html/1904.01981

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
