# RFC 1034 — Concepts et organisation du système de noms de domaine

[Catalogue](../../../../../README.md) · [Informatique](../../../../../navigation/informatique/README.md) · [RFC](../../../../../navigation/informatique/rfc.md)

La RFC 1034 présente le [DNS](../../../../../1f/0b/35/72/article-1f0b3572741d6b68cb3b9036/README.md) comme un espace de noms hiérarchique auquel sont associés des enregistrements de ressources. Elle décrit le rôle des serveurs de noms et des résolveurs, qui interrogent ces serveurs pour obtenir les données demandées par les applications. Une RFC (Request for Comments) est un document technique d’une série consacrée au fonctionnement d’[Internet](../../../../../5d/e5/70/dd/article-5de570dd7ee9a22e97a244f3/README.md). La RFC 1034 et la [RFC 1035](../../../../../0e/3b/0e/12/article-0e3b0e1296a45ad6c405d789/README.md) ont remplacé ensemble les premières spécifications du système de noms de domaine (DNS), parues en 1983 ; les deux textes définissent toujours la base du protocole, mais d’autres RFC en ont depuis modifié ou précisé certains points. 〔1, 2, 3, 4, 5〕

## Zones et délégations

Les données faisant autorité sont regroupées en zones. Lorsqu’une partie de l’arborescence est déléguée, les enregistrements NS de la zone parente désignent les serveurs de la zone déléguée. 〔1, 2〕

## Une recherche d’adresse

Dans un exemple de la RFC, une requête d’adresse pour BRL.MIL adressée à C.ISI.EDU reçoit un renvoi vers deux serveurs faisant autorité pour MIL. Ce scénario illustre la recherche par renvois successifs, dont les messages sont spécifiés dans le document compagnon, la RFC 1035. 〔1, 2〕

## Du fichier central au système réparti

Avant le DNS, la correspondance entre les noms des ordinateurs et leurs adresses numériques reposait sur un seul fichier texte, HOSTS.TXT. Il était tenu à jour par le Stanford Research Institute pour le réseau ARPANET, un prédécesseur d’Internet. Les machines du réseau en récupéraient chacune une copie. Ce procédé convenait à un petit réseau, mais supportait mal la croissance. Le volume de données à transmettre augmentait comme le carré du nombre de machines : chaque nouvel ordinateur allongeait le fichier et ajoutait un destinataire. Au début des années 1980, la gestion de cette table unique était devenue lente et lourde. Paul Mockapetris, de l’Information Sciences Institute de l’université de Californie du Sud, conçut le DNS en 1983. Selon l’historique donné par Wikipédia, Jon Postel lui avait demandé de trouver un compromis entre cinq propositions concurrentes, mais il créa un nouveau système. Les RFC 882 et 883 en donnèrent les spécifications d’origine en novembre 1983, puis la RFC 973 les mit à jour en janvier 1986. La RFC 1034 n’est donc pas l’acte de naissance du DNS : elle remplace, avec la RFC 1035, une description antérieure. Le changement essentiel est la répartition des données. Au lieu de copier partout une liste complète, on interroge le serveur chargé de la partie des noms qui nous intéresse. 〔3, 6〕

## Qui mène la recherche

Un nom de domaine se compose d’étiquettes séparées par des points. Pour trouver l’adresse de www.afnic.fr, par exemple, la recherche part de la fin du nom et descend dans la hiérarchie. Le programme de l’utilisateur ne fait généralement pas ce parcours lui-même. Un petit résolveur, le plus souvent intégré au [système d’exploitation](../../../../../ea/0e/fb/8d/article-ea0efb8d62200fbc5ce73187/README.md), transmet la question à un résolveur récursif, c’est-à-dire à un serveur qui se charge de la recherche complète. Si celui-ci ne dispose encore d’aucune information utile, il interroge un serveur de la racine, sommet de la hiérarchie, qui l’oriente vers les serveurs de « .fr ». Ces derniers l’orientent vers le serveur de l’Afnic, qui fournit l’adresse. Le résolveur la transmet alors à l’utilisateur. La RFC 1034 décrit un mode récursif, dans lequel le serveur agit pour le compte du client et lui rend soit la réponse, soit une erreur, jamais un simple renvoi. Ce service suppose que le client le demande et que le serveur accepte de le fournir. Dans l’exemple de l’Afnic, au contraire, les serveurs de la racine et de « .fr » se bornent à indiquer où poursuivre : c’est le résolveur qui pose les questions suivantes. Cette différence explique une ambiguïté courante. On appelle souvent « serveur DNS » aussi bien la machine qui détient les données officielles d’un domaine que celle qui les cherche pour autrui, alors que leurs rôles sont distincts, même si un même logiciel peut assurer les deux. 〔3, 6, 4〕

## La mémoire cache et ses délais

Chaque enregistrement de ressource comporte notamment un type, qui indique la nature de l’information, des données et une durée de vie, appelée TTL (time to live). Une adresse n’est qu’une des informations possibles. La durée de vie sert à la mise en cache. Un résolveur récursif conserve les réponses obtenues et peut les réutiliser sans interroger de nouveau les autres serveurs. Le TTL fixe en principe la durée maximale de cette conservation ; il n’oblige pas à garder la donnée jusqu’au bout. Ce mécanisme a une contrepartie. Lorsqu’un enregistrement change, les copies déjà en cache ne sont pas corrigées aussitôt. Pendant un certain temps, deux utilisateurs peuvent donc recevoir des réponses différentes selon le résolveur qu’ils emploient, sans qu’il y ait forcément une panne. La RFC 8767, publiée en 2020 et consacrée à l’emploi de données expirées, a assoupli la règle issue des RFC 1034 et 1035. Si les serveurs faisant autorité ne répondent pas, par exemple à cause d’une attaque ou d’un problème de réseau, un résolveur peut exceptionnellement utiliser une donnée expirée. Ce texte suggère de garder ces données de 1 à 3 jours après leur expiration. Il recommande aussi de plafonner à 7 jours les durées de vie reçues. Le pari est qu’une information un peu ancienne, souvent inchangée, vaut mieux que l’absence de réponse ; elle peut néanmoins être périmée. 〔3, 4, 5〕

## Sécurité et vie privée

Selon une étude de synthèse sur le DNS et les objets connectés, ni la sécurité ni la vie privée n’ont été prises en compte lors du premier déploiement du système. Deux problèmes différents se posent. Le premier concerne l’authenticité. Une réponse DNS traditionnelle ne porte pas de signature cryptographique, ce qui ouvre la voie à des attaques. Les extensions DNSSEC permettent d’ajouter des signatures aux enregistrements. Le contrôle suit la hiérarchie : la racine est considérée comme fiable, puis chaque niveau se porte garant du niveau inférieur. Le destinataire peut ainsi vérifier l’origine des données et l’absence de modification en chemin. Le second concerne la confidentialité, que DNSSEC n’assure pas. Dans le fonctionnement classique, les questions circulent en clair. De plus, le nom complet est envoyé à chaque étape, même à un serveur de la racine qui n’a besoin que de la terminaison « .fr ». Une technique appelée minimisation du nom demandé permet au résolveur de ne transmettre que la partie utile. Le DNS sur TLS, apparu comme norme en 2016, chiffre quant à lui la connexion qui transporte les échanges. Ces protections se complètent sans tout résoudre. Même si la connexion est chiffrée, le résolveur récursif connaît en général à la fois les noms demandés et l’adresse du client : l’utilisateur doit donc lui faire confiance. 〔6, 3〕

## Lire ce texte aujourd’hui

La RFC 1034 reste utile pour comprendre l’architecture du DNS, mais elle ne suffit plus à en décrire le fonctionnement actuel. Le système est désormais défini par des dizaines de RFC, qui ajoutent des fonctions ou corrigent des règles antérieures. Le protocole d’origine se prêtait mal à l’ajout de fonctions. En 1999, la RFC 2671 a introduit un mécanisme d’extension, EDNS, qui permet notamment d’échanger des messages plus volumineux. Elle a ensuite été remplacée par la RFC 6891. Un document de la série peut donc être lui-même remplacé, tandis que d’autres se contentent de modifier un point d’un texte qui reste en vigueur. Le vocabulaire a également évolué. La RFC 9499, un glossaire du DNS publié en 2024 et issu d’un consensus au sein de l’[Internet Engineering Task Force](../../../../../df/b1/ac/31/article-dfb1ac3143ac5953bd62cadf/README.md), l’organisme qui élabore ces normes, avertit que certains termes des RFC 1034 et 1035 n’ont plus tout à fait le sens qu’ils avaient en 1987. Ce glossaire reprend les anciennes définitions lorsqu’elles font toujours consensus et en propose de nouvelles lorsque ce consensus a changé. Pour une question technique précise, il faut donc lire le texte de 1987 avec ses mises à jour. 〔4, 3, 5〕

## Fiche technique

- Date de publication — novembre 1987 〔1〕

## Sources

1. RFC Editor, Domain Names — Concepts and Facilities · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc1034.txt — En-tête et § 1, § 2.4, § 4.2.1 et § 6.2.6
2. RFC Editor, Domain Names — Implementation and Specification · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc1035.txt — En-tête et § 1, § 3.3.12, § 3.5 et § 4.1
3. Domain Name System - Wikipedia · web-99682f94557ee005 · 2026-12-26 · 0a04f9acbcc6bf3dcc626018dda53c5e5aa4bc927d15f16c193d5e2f01504ed5 — https://en.wikipedia.org/wiki/Domain\_Name\_System
4. RFC 9499: DNS Terminology · web-aed13dacdadc9f65 · 2026-12-26 · 75ee897223d10f1d067a1853656c5ea92e52b3f6a00cefc0e6b7297035b6bf52 — https://www.rfc-editor.org/rfc/rfc9499.html
5. RFC 8767: Serving Stale Data to Improve DNS Resiliency · web-2005f3c7b3cafbd6 · 2026-12-26 · c89cdd459cec9cac878df3d48ece85886d0d7f7bd1c995027f283f6b108db3dd — https://www.rfc-editor.org/rfc/rfc8767.html
6. DNS for IoT: A Survey · PMC10181686 · 2026-12-26 · f1cce554e803792f18d1446b8912a9f8fac5860da90693e72f6ae69f1faf499d — https://pmc-oa-opendata.s3.amazonaws.com/PMC10181686.1/PMC10181686.1.xml

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 1](revisions/1/README.md)
