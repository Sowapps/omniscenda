# RFC 9112 — Structure des messages et connexions en HTTP/1.1

[Catalogue](../../../../../README.md) · [Informatique](../../../../../navigation/informatique/README.md) · [RFC](../../../../../navigation/informatique/rfc.md)

La RFC 9112 définit la forme des requêtes et des réponses HTTP/1.1, leur lecture et la délimitation de leur corps. Elle décrit aussi la gestion des connexions sur lesquelles ces messages circulent. Un message comprend une ligne de départ, des lignes d’en-tête qui le décrivent et, s’il y a lieu, un corps qui transporte le contenu. Client, serveur et intermédiaires doivent en repérer les limites de la même façon, car un désaccord sur ce point peut ouvrir la voie à des attaques. 〔1, 2, 3, 4〕

## Place dans la famille HTTP

La norme STD 99 remplace les dispositions de la RFC 7230 sur les messages et les connexions HTTP/1.1. La [RFC 9110](../../../../../4e/db/88/73/article-4edb8873ee9bffdd431e287d/README.md) reprend le reste de la RFC 7230 et définit la sémantique commune, tandis que la [RFC 9111](../../../../../b2/18/f1/d0/article-b218f1d0a36ed9758fbee264/README.md) traite de la mise en cache. 〔1, 2〕

## Transmission d’un corps de taille inconnue

Le codage de transfert chunked permet d’envoyer un corps dont la taille totale est inconnue au départ en une suite de blocs, chacun précédé de sa longueur en octets écrite en hexadécimal. Un bloc de longueur zéro signale la fin des données, après quoi peuvent venir des champs de fin de message, puis une ligne vide. Le destinataire peut ainsi reconnaître la fin du message sur une connexion qui reste ouverte. 〔1, 2〕

## Anatomie d’une requête et d’une réponse

Un client, par exemple un navigateur, envoie une requête et le serveur renvoie une réponse. Les deux messages ont la même charpente : une ligne de départ, des lignes d’en-tête, une ligne vide qui clôt l’en-tête, puis un corps facultatif. Ils diffèrent par leur première ligne et par la manière de calculer la longueur du corps. La première ligne d’une requête indique dans l’ordre la méthode, c’est-à-dire l’action demandée, la cible et la version du protocole. « GET / HTTP/1.1 » demande ainsi la ressource située à la racine d’un site. Celle d’une réponse donne la version, un code de statut numérique et, facultativement, une courte formule qui l’explique. Le code 400, accompagné de la formule « Bad Request », signale par exemple une requête incorrecte. La norme conseille aux clients d’ignorer cette formule, qui peut être traduite, modifiée ou supprimée en chemin : c’est le code qui compte. Chaque ligne d’en-tête associe un nom, dont la casse est indifférente, à une valeur placée après deux-points. En HTTP/1.1, le champ Host est obligatoire dans toute requête. Il précise l’hôte visé, ce qui permet à un même serveur de répondre pour plusieurs noms de site. Si ce champ manque, figure plusieurs fois ou contient une valeur non valide, le serveur doit répondre par le code 400. 〔3, 5〕

## Longueur annoncée et indications contradictoires

Lorsque la taille du corps est connue d’avance, le champ Content-Length peut l’annoncer en octets, sous forme décimale. Le codage par blocs est, lui, signalé par un autre champ, Transfer-Encoding. Dans une requête, c’est la présence de l’un de ces deux champs qui indique qu’un corps suit. Pour une réponse, l’existence d’un corps dépend de la méthode de la requête et du code de statut. Si une réponse dotée d’un corps ne comporte ni Content-Length ni codage par blocs, sa fin est marquée par la fermeture de la connexion. Le client ne dispose alors d’aucune longueur annoncée pour vérifier que tout est arrivé. À l’inverse, un corps plus court que la valeur de Content-Length, ou privé de son bloc final de longueur zéro, est reconnu comme incomplet. Un message peut aussi contenir les deux champs à la fois. Transfer-Encoding l’emporte alors sur Content-Length. La norme explique ce choix par d’anciens logiciels qui ajoutaient une taille estimée à un envoi par blocs, pour alimenter des barres de progression. Face à une telle requête, un serveur peut la refuser ou se fier au seul Transfer-Encoding. Dans les deux cas, il doit fermer la connexion après sa réponse, afin d’éviter les attaques que cette ambiguïté rend possibles. 〔3〕

## Connexions persistantes et ordre des réponses

En HTTP/1.1, une connexion est persistante par défaut : elle peut servir à plusieurs échanges successifs, ce qui évite d’en ouvrir une nouvelle pour chacun. Le client ou le serveur peut annoncer qu’il va la fermer en envoyant l’option « close » dans le champ Connection. Cette réutilisation suppose que la longueur de chaque message soit connue autrement que par la fermeture. Elle suppose aussi que le corps précédent ait été lu en entier, faute de quoi le reste serait pris pour le message suivant. Le protocole n’attribue pas d’identifiant aux requêtes. Le client associe donc chaque réponse à sa requête d’après leur ordre sur la connexion. Il peut envoyer plusieurs requêtes sans attendre les réponses, pratique appelée « pipelining », mais le serveur doit répondre dans l’ordre où il les a reçues. Une réponse lente à préparer ou très volumineuse retarde alors les suivantes : c’est le blocage en tête de file. Pour contourner cette attente, les clients ouvrent couramment plusieurs connexions en parallèle vers le même serveur. Ce remède a un coût, car chaque connexion consomme des ressources du serveur. 〔3, 6〕

## Attaques nées d’une lecture divergente

Un site peut placer devant son serveur un intermédiaire, par exemple pour répartir la charge. Si les deux ne situent pas la fin d’une requête au même endroit, un attaquant peut dissimuler une seconde requête dans un message d’apparence anodine. Cette technique s’appelle la contrebande de requêtes, ou « request smuggling ». Les octets laissés de côté peuvent être rattachés à la requête d’un autre utilisateur, ce qui provoque une réponse inattendue. Si l’intermédiaire conserve des réponses en cache, il peut aussi en associer une à la mauvaise requête et la resservir ensuite. Le désaccord porte le plus souvent sur la longueur du corps, mais il peut aussi venir de la lecture de la première ligne ou des en-têtes. Les auteurs de l’étude « The HTTP Garden » soulignent que les normes HTTP/1.1 laissent, sauf exceptions, le destinataire libre d’interpréter un message mal formé. Avec leur outil de test, ils disent avoir découvert et signalé plus de 100 défauts de lecture dans des serveurs web répandus. Ils en jugent 39 exploitables, et 68 des défauts signalés avaient été corrigés au moment de leur article. Ces nombres décrivent les logiciels examinés et ne permettent pas d’estimer la part des sites vulnérables. Le protocole [HTTPS](../../../../../cf/20/54/1c/article-cf20541c8fb33e7066412009/README.md) protège la confidentialité et l’intégrité des échanges avec le serveur. Selon la société de sécurité PortSwigger, il n’empêche pas pour autant cette attaque. Elle propose notamment de n’employer que HTTP/2 entre l’intermédiaire et le serveur, ou de ne pas réutiliser les connexions qui les relient. 〔3, 5, 4, 7〕

## Usage face aux versions plus récentes

HTTP/2 conserve la sémantique de HTTP, c’est-à-dire le sens des requêtes et des réponses, mais les transmet autrement. Les messages y sont découpés selon un format binaire, et chaque échange dispose de son propre flux au sein d’une connexion partagée. Une réponse bloquée n’empêche donc pas les autres d’avancer à ce niveau. Une attente peut toutefois subsister dans [TCP](../../../../../8d/3d/1f/39/article-8d3d1f399698be7cf9bc1d8d/README.md), le protocole de transport sous-jacent. HTTP/1.1 reste employé à côté des versions plus récentes. Dans les relevés du Web Almanac, publication du projet HTTP Archive, 21 à 22 % des pages d’accueil étaient chargées en HTTP/1.1 en 2024, contre 34 % en 2022. Ces pourcentages concernent le document principal de la page. Pour l’ensemble des requêtes, l’écart est net selon l’hébergement : HTTP/1.1 représentait en 2024 moins de 4 % des requêtes servies par des réseaux de diffusion de contenu, qui relaient les sites à grande échelle, mais jusqu’à 29 % des autres. Ces mesures proviennent de chargements de pages web effectués avec un navigateur au profil vierge. Elles ne renseignent pas sur les échanges HTTP hors de ce cadre, par exemple entre un intermédiaire et le serveur placé derrière lui. 〔6, 8〕

## Fiche technique

- Date de publication — juin 2022 〔1〕

## Sources

1. RFC Editor, RFC 9112 — HTTP/1.1 · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc9112.txt — En-tête, résumé, § 1 et § 13.1
2. RFC Editor, RFC 9112 — HTTP/1.1 · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc9112.txt — § 7.1, description et grammaire de chunked
3. RFC 9112 - HTTP/1.1 · web-16d64ba35f05aa95 · 2026-12-26 · b7b76992d8661781911c5e6f133af735da39a9a4e8c914afcc0342037c1633c6 — https://datatracker.ietf.org/doc/html/rfc9112.html
4. \[2405.17737\] The HTTP Garden: Discovering Parsing Vulnerabilities in HTTP/1.1 Implementations by Differential Fuzzing of Request Streams · web-fa170fd806d767ee · 2026-12-26 · 12c2d7f731cc5cea749c8c0b63c9930629ac60b33ff3df0fb1f4372f855bd70e — https://ar5iv.labs.arxiv.org/html/2405.17737
5. RFC 9110 - HTTP Semantics · web-e61513ef7f9b31da · 2026-12-26 · db31a5e09b606b0b655c6a860c8436899a2b0d9311c9cbc4f660a911a928648f — https://datatracker.ietf.org/doc/html/rfc9110
6. RFC 9113 - HTTP/2 · web-f1fb9554a6bf531e · 2026-12-26 · a363a902ff4fac76de77cb4d699026e38fe64ccce4e7713f8cccbc7d16a7f638 — https://datatracker.ietf.org/doc/html/rfc9113
7. HTTP Desync Attacks: Request Smuggling Reborn \| PortSwigger Research · web-49e62b96a35572cb · 2026-12-26 · 2cb86749bd5205a1fd04c6d778fc4501629acb7492d4ca56551a19385b985c13 — https://portswigger.net/research/http-desync-attacks-request-smuggling-reborn
8. HTTP \| 2024 \| The Web Almanac by HTTP Archive · web-19d300a0621bd180 · 2026-12-26 · d47303db25222eff3a57945feb652d4bf8c6e47bb7e9f25560706461dedaff60 — https://almanac.httparchive.org/en/2024/http

## Articles liés

- [RFC 9110 — Sémantique commune de HTTP](../../../../../4e/db/88/73/article-4edb8873ee9bffdd431e287d/README.md)

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 1](revisions/1/README.md)
