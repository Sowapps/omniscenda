# RFC 9114 HTTP/3 sur le transport QUIC

[Catalogue](../../../../../README.md) · [Informatique](../../../../../navigation/informatique/README.md) · [RFC](../../../../../navigation/informatique/rfc.md)

La RFC 9114 définit HTTP/3, la manière d’exprimer sur QUIC la sémantique [HTTP](../../../../../4f/6d/c0/e0/article-4f6dc0e0a6a553b2c175708b/README.md) décrite par la [RFC 9110](../../../../../4e/db/88/73/article-4edb8873ee9bffdd431e287d/README.md). Elle conserve le modèle de requête et de réponse et confie la gestion des flux au transport QUIC défini par la [RFC 9000](../../../../../0c/96/a5/6a/article-0c96a56a18c664ec12cc9a0e/README.md). QUIC circule sur [UDP](../../../../../63/f7/03/08/article-63f70308db84119ac82b21f3/README.md) et remplace ici [TCP](../../../../../8d/3d/1f/39/article-8d3d1f399698be7cf9bc1d8d/README.md), le protocole de transport employé par HTTP/2. Ce changement vise surtout à éviter qu’un paquet perdu bloque tous les échanges en cours, et il intègre le chiffrement [TLS](../../../../../0d/fc/92/ac/article-0dfc92aca02920fc93b90f67/README.md) au transport. 〔1, 2, 3, 4〕

## Un flux par échange

Le client ouvre un flux bidirectionnel pour chaque requête, et le serveur y envoie sa réponse. Plusieurs échanges peuvent progresser sur la même connexion, chacun sur son propre flux. 〔1, 2〕

## Annonce d’un service HTTP/3

Une origine peut signaler un point d’accès équivalent au moyen du champ de réponse Alt-Svc, défini par la RFC 7838. L’exemple du document annonce HTTP/3 avec l’identifiant h3 sur le port UDP 50781 du même hôte. 〔1, 2〕

## Effet d’un paquet perdu

HTTP/2 mêlait déjà plusieurs échanges sur une même connexion, mais TCP ne les distingue pas. Lorsqu’un paquet se perd ou arrive dans le désordre, tous les échanges actifs marquent donc un arrêt, même ceux que ce paquet ne concernait pas. On parle de blocage en tête de ligne. QUIC connaît les flux et assure la fiabilité de chacun séparément. Seuls les flux dont le paquet perdu contenait des données attendent la retransmission, tandis que les autres peuvent continuer. L’avantage a une limite : si un même paquet transporte des données de plusieurs flux, sa perte les bloque tous. La norme de QUIC conseille donc d’y placer aussi peu de flux que nécessaire, sans envoyer pour autant des paquets mal remplis. Les flux ne sont pas non plus indépendants en tout, car la régulation du débit face à l’encombrement du réseau reste commune à toute la connexion. 〔3, 5〕

## Trames et compression des en-têtes

À l’intérieur d’un flux, HTTP/3 découpe l’information en trames, ses unités de base. Les trames HEADERS et DATA forment l’essentiel des requêtes et des réponses : les premières portent les champs d’en-tête, les secondes le contenu. Ce qui concerne la connexion entière passe par un flux de contrôle distinct. Chaque côté y envoie d’abord une trame SETTINGS, qui annonce ses réglages propres à HTTP/3. Les en-têtes sont compressés. La méthode de HTTP/2, appelée HPACK, suppose que toutes les données arrivent dans un ordre unique, ce que QUIC ne garantit pas d’un flux à l’autre. HTTP/3 emploie donc une variante, QPACK. Un flux particulier y transporte toutes les modifications d’une table dynamique, à laquelle les en-têtes compressés peuvent se référer. Cette dépendance peut recréer une attente entre flux. L’émetteur dispose toutefois d’une marge de choix entre une compression plus efficace et un délai plus court. 〔3〕

## Sécurité, reprise rapide et changement de réseau

La première version de QUIC établit ses connexions avec TLS 1.3 ou une version ultérieure. Pour une adresse « https », le client doit vérifier que le certificat du serveur correspond bien au site demandé. La norme HTTP/3 juge la confidentialité et l’intégrité obtenues comparables à celles de TLS sur TCP. Le gain attendu porte plutôt sur le délai d’ouverture de la connexion. Un client qui a déjà communiqué avec un serveur peut parfois lui envoyer des données avant même d’avoir reçu sa réponse. Ce mode, nommé 0-RTT, fait gagner du temps, mais QUIC ne protège pas ces données contre le rejeu, c’est-à-dire leur renvoi par un attaquant qui les aurait interceptées. La norme HTTP/3 impose donc d’appliquer des mesures contre ce risque. QUIC repère aussi une connexion par des identifiants, et non par la seule adresse réseau. Elle peut ainsi se poursuivre quand l’adresse du client change. Dans cette version, seul le client peut déplacer la connexion vers un nouveau chemin réseau. 〔3, 5〕

## Première connexion et repli sur TCP

Un navigateur qui ne connaît pas encore un site commence en général par HTTP/2 ou HTTP/1.1. L’annonce Alt-Svc n’arrive qu’avec une réponse, si bien que HTTP/3 ne sert le plus souvent qu’à partir d’une connexion ultérieure. Un enregistrement [DNS](../../../../../1f/0b/35/72/article-1f0b3572741d6b68cb3b9036/README.md) de type HTTPS peut supprimer ce détour : le navigateur y lit les protocoles acceptés au moment où il cherche l’adresse du site, et peut essayer HTTP/3 dès la première connexion. La prise en charge par le serveur ne garantit pas l’usage du protocole. Certains réseaux bloquent UDP, et la norme HTTP/3 recommande au client d’essayer une version de HTTP fondée sur TCP quand la connexion QUIC échoue. Des navigateurs mettent aussi plusieurs connexions en concurrence et gardent la gagnante, qui peut être en HTTP/2. Un même site peut donc être consulté avec des versions différentes selon le réseau et le moment. 〔3, 6〕

## Adoption et performances mesurées

Selon le Web Almanac, rapport fondé sur les données du projet HTTP Archive, environ 18 % des sites de son échantillon annonçaient HTTP/3 en juin 2022. Deux ans plus tard, la part atteignait 26 % pour les visites simulées sur ordinateur et 28 % sur mobile. Seules 7 % et 9 % des pages environ, respectivement, ont pourtant été chargées avec ce protocole. L’écart tient surtout à la méthode : chaque page est ouverte avec un navigateur neuf, qui n’a encore reçu aucune annonce Alt-Svc. Ces chiffres ne mesurent donc pas la part de HTTP/3 dans la navigation courante. Le rapport attribue par ailleurs environ 85 % des réponses HTTP/3 observées à des réseaux de diffusion de contenu, des intermédiaires qui servent les pages pour le compte des sites. Le gain de vitesse n’est pas systématique. L’étude « Measuring HTTP/3: Adoption and Performance », réalisée avant la publication de la norme, a comparé les versions de HTTP sur des milliers de sites. Elle relève des bénéfices nets pour HTTP/3 lorsque la latence, c’est-à-dire le délai de transmission, est élevée ou que le débit est faible. En cas de fortes pertes de paquets, HTTP/3 et HTTP/2 se valent à peu près, alors que la conception des flux pouvait laisser espérer un avantage. Dans plusieurs cas testés, certains sites ont même été plus lents avec HTTP/3. Ces essais utilisaient uniquement Google Chrome, sans cache ni connexion préalable, et des versions encore précoces du protocole. Ils ne permettent pas de prédire le gain d’un site actuel ni celui de visites répétées. 〔6, 4〕

## Fiche technique

- Date de publication — juin 2022 〔1〕

## Sources

1. RFC Editor (IETF) — HTTP/3 · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc9114.txt — En-tête, §§ 1–2, 4.1 et 12.1, entrées HTTP et QUIC-TRANSPORT
2. RFC Editor (IETF) — HTTP/3 · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc9114.txt — §§ 3.1.1 et 12.1, entrée ALTSVC
3. RFC 9114: HTTP/3 · web-374dd5c3c9993994 · 2026-12-26 · 9295268c32dacf5298a199016f95d75a7c649f83450eb38905c12de6cd12cd66 — https://www.rfc-editor.org/rfc/rfc9114.html
4. \[2102.12358\] Measuring HTTP/3: Adoption and Performance · web-e3d369cc204b9d56 · 2026-12-26 · 9d8f4b9fde1033783c544c31b1056e78f134c5deeaa07e444a993ed934712453 — https://ar5iv.labs.arxiv.org/html/2102.12358
5. RFC 9000: QUIC: A UDP-Based Multiplexed and Secure Transport · web-d9d82e5868bf0f37 · 2026-12-26 · 2606485275c113d6d153d4e7144d8ea56e2dcdd899ccc3659531a40e392f2445 — https://www.rfc-editor.org/rfc/rfc9000.html
6. HTTP \| 2024 \| The Web Almanac by HTTP Archive · web-19d300a0621bd180 · 2026-12-26 · 2105958e57c0bfeb602b3ccfd172daaf836c45e7a000e28f7be9e9daa1446cb5 — https://almanac.httparchive.org/en/2024/http

## Articles liés

- [RFC 9000 QUIC version 1 sur UDP](../../../../../0c/96/a5/6a/article-0c96a56a18c664ec12cc9a0e/README.md)

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 1](revisions/1/README.md)
