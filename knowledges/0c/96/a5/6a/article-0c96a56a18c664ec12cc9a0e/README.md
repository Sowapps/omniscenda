# RFC 9000 QUIC version 1 sur UDP

[Catalogue](../../../../../README.md) · [Informatique](../../../../../navigation/informatique/README.md) · [RFC](../../../../../navigation/informatique/rfc.md)

La RFC 9000 définit le cœur de QUIC version 1, un protocole de transport dont les paquets circulent dans des datagrammes [UDP](../../../../../63/f7/03/08/article-63f70308db84119ac82b21f3/README.md). Une connexion peut porter plusieurs flux simultanés, chacun transmettant des octets dans l’ordre. HTTP/3 s’appuie sur QUIC pour transporter les échanges du [Web](../../../../../ff/ba/b4/fd/article-ffbab4fdc5c21d34b15fc5a1/README.md), mais QUIC fournit des mécanismes de transport distincts du protocole applicatif. Né d’une expérience menée chez Google, QUIC a ensuite été retravaillé et normalisé au sein de l’[Internet Engineering Task Force](../../../../../df/b1/ac/31/article-dfb1ac3143ac5953bd62cadf/README.md) (IETF), un organisme qui élabore des normes techniques d’[Internet](../../../../../5d/e5/70/dd/article-5de570dd7ee9a22e97a244f3/README.md). Il vise notamment à réduire les délais d’établissement et les attentes liées aux pertes, mais ses performances dépendent des conditions d’utilisation et certains réseaux bloquent le trafic UDP dont il a besoin. 〔1, 2, 3, 9, 10, 11, 12〕

## Périmètre de la version 1

Cette version respecte les propriétés communes aux versions de QUIC définies dans la RFC 8999. La RFC 9001 décrit l’intégration de [TLS](../../../../../0d/fc/92/ac/article-0dfc92aca02920fc93b90f67/README.md), tandis que la RFC 9002 traite de la détection des pertes et du contrôle de congestion. 〔1, 2〕

## Continuité lors d’un changement de chemin

Les identifiants de connexion permettent de poursuivre un échange sur un nouveau chemin réseau. Dans cette version, la migration est à l’initiative du client. Une connexion peut aussi se poursuivre lorsqu’un équipement de traduction d’adresses change le port UDP associé au client. 〔1, 2〕

## Établissement de la connexion

Le client et le serveur négocient les paramètres de transport en même temps qu’ils établissent la protection cryptographique de la connexion. Les messages de négociation TLS voyagent dans des trames QUIC, c’est-à-dire des unités d’information contenues dans les paquets. Lors d’une reprise de session, le mode 0‑RTT permet au client d’envoyer des données applicatives avant la fin de la négociation. Le serveur peut refuser cet envoi anticipé. Comme ces données peuvent être rejouées, c’est-à-dire présentées de nouveau au serveur, leur envoi en 0‑RTT exige que le protocole applicatif définisse les usages autorisés. Sans ces règles, le 0‑RTT peut encore transporter des trames QUIC, mais seulement si elles ne contiennent pas de données applicatives. 〔4, 5〕

## Sens des échanges et contrôle de flux

Dans un flux unidirectionnel, les données vont de l’extrémité qui ouvre le flux vers l’autre. Dans un flux bidirectionnel, les deux extrémités peuvent envoyer des données. QUIC limite le nombre de flux qu’une extrémité peut ouvrir. Pour les données, le récepteur annonce à l’émetteur des limites, par flux et pour l’ensemble de la connexion, puis peut les relever. Lorsque la limite applicable est atteinte, l’émetteur ne peut plus envoyer de nouvelles données dans le périmètre concerné. 〔4, 3〕

## Effet des pertes sur les flux

Lorsqu’un paquet est déclaré perdu, les informations encore nécessaires sont renvoyées dans un nouveau paquet portant un autre numéro. Ce numéro indique l’ordre d’envoi des paquets au sein d’un même espace de numérotation, tandis que la position des octets dans le flux détermine leur ordre de livraison. Un flux qui n’avait pas de données dans le paquet perdu n’a pas à attendre les octets manquants d’un autre flux. En revanche, la perte d’un paquet qui transportait des données de plusieurs flux peut retarder la livraison dans chacun de ces flux. Même les flux dont aucun octet n’a été perdu peuvent être ralentis : le contrôle de congestion limite la quantité de données que l’émetteur peut avoir en transit pour l’ensemble de la connexion. Le contrôle de flux, lui, applique les limites de données annoncées par le récepteur, par flux et pour l’ensemble de la connexion. 〔6, 4, 3〕

## Informations visibles sur le réseau

Pour les paquets que QUIC protège en intégrité et chiffre, la protection de l’intégrité couvre tout le paquet, en-tête compris, tandis que le chiffrement n’en couvre qu’une partie. Cette description ne vaut pas pour tous les paquets : les paquets de négociation de version ne sont ni protégés en intégrité ni chiffrés. Même lorsque les données sont chiffrées, certaines caractéristiques du trafic restent observables : dans leur étude sur la classification du trafic QUIC, les auteurs de Balancing Complexity and Performance in Convolutional Neural Network Models for QUIC Traffic Classification utilisent notamment la taille des paquets et le délai écoulé depuis le paquet précédent. 〔4, 7, 8〕

## Origine du protocole et choix d’UDP

Avant QUIC, les échanges sécurisés du Web reposaient couramment sur [TCP](../../../../../8d/3d/1f/39/article-8d3d1f399698be7cf9bc1d8d/README.md), le protocole de transport qui livre les octets dans un ordre unique, complété par TLS pour le chiffrement. Avec HTTP/2, plusieurs ressources peuvent partager une même connexion TCP, mais la perte d’un segment, c’est-à-dire d’un morceau de cette suite d’octets, peut faire attendre toutes les autres. La négociation de TLS allongeait aussi l’ouverture de la connexion. Le projet QUIC cherchait à réduire ces attentes, en particulier le temps de chargement des pages. Modifier TCP à grande échelle est difficile, car il est intégré au noyau des [systèmes d’exploitation](../../../../../ea/0e/fb/8d/article-ea0efb8d62200fbc5ce73187/README.md), leur partie centrale. Des équipements intermédiaires, comme les pare-feu et les traducteurs d’adresses, peuvent en outre bloquer un protocole qu’ils ne reconnaissent pas. QUIC construit donc ses fonctions de transport au-dessus d’UDP, que ces équipements savent généralement traiter. Il peut ainsi être intégré à une application sans attendre une mise à jour du système ou du réseau. Le chiffrement d’une grande partie des informations de contrôle évite aussi que ces équipements se mettent à dépendre de leur format, ce qui figerait le protocole. Le travail de l’IETF a séparé nettement le transport, QUIC, de l’application, HTTP/3, et remplacé le mécanisme cryptographique d’origine par TLS 1.3. Selon un récit publié par l’entreprise Fastly et signé par l’un des responsables de la rédaction des documents, cette normalisation a demandé près de cinq ans. 〔10, 13, 12, 9〕

## Protection contre les attaques par amplification

Un attaquant peut envoyer un petit message à un serveur en indiquant faussement l’adresse d’une victime comme adresse d’expédition. Si le serveur répond par un volume bien plus grand, c’est la victime qui le reçoit : on parle d’attaque par amplification. La principale défense de QUIC consiste à vérifier que le correspondant peut réellement recevoir des paquets à l’adresse qu’il annonce. Tant que cette vérification n’a pas abouti, la norme interdit au serveur d’envoyer à cette adresse plus de trois fois le nombre d’octets qu’il en a reçus. Cette règle borne l’effet d’une attaque ; elle n’empêche pas tout envoi vers une adresse usurpée. Elle a aussi une contrepartie : un serveur qui atteint la limite doit attendre de nouveaux paquets du client avant de poursuivre. Pour éviter que chacun attende l’autre après une perte, le client est tenu d’envoyer un paquet de relance au bout d’un certain délai. 〔14〕

## Obstacles du réseau et solution de repli

QUIC ne fonctionne pas partout. Applicability of the QUIC Transport Protocol, document de l’IETF consacré à son emploi par les applications, cite des mesures selon lesquelles entre 3 % et 5 % des réseaux bloquent tout le trafic UDP. Ces valeurs viennent de deux travaux distincts, que ce document désigne par un nom suivi de l’année abrégée, Trammell16 et Swett16. Elles ne décrivent donc pas nécessairement la situation actuelle. Une application doit accepter l’échec de la connexion sur ces réseaux ou prévoir un autre transport. Pour le Web, le repli se fait vers TLS sur TCP. La communication peut rester chiffrée, mais davantage d’informations de contrôle sont exposées aux modifications dans le réseau, et TCP ne fournit pas lui-même de flux multiples. Le même document demande d’éviter un repli vers un protocole non sécurisé. L’inactivité pose une autre difficulté. Les deux extrémités peuvent annoncer chacune une durée maximale sans activité ; la plus courte s’applique alors à la connexion. Mais les équipements intermédiaires ont leurs propres délais et oublient généralement un échange UDP plus vite qu’un échange TCP. D’après une étude de 2010 citée par ce document de l’IETF, une application doit envisager que cette mémoire disparaisse après seulement trente secondes de silence. 〔12, 14〕

## Performances selon les conditions d’utilisation

QUIC n’est pas toujours plus rapide que TCP. Un article de la conférence SIGCOMM’17 (l’année y est abrégée) présentant son déploiement dans des services de Google, connu ici par le compte rendu du blog the morning paper, rapporte une baisse de la latence, c’est-à-dire du délai de réponse, pour la recherche et la vidéo. Le gain vient surtout d’une ouverture de connexion plus rapide. Les interruptions de lecture des vidéos diminuent également. En contrepartie, QUIC demandait alors environ deux fois plus de travail au [processeur](../../../../../fc/33/e9/bd/article-fc33e9bd8154afd9e9f6472e/README.md) que TCP associé à TLS. Ces résultats portent sur une version antérieure à la norme. Une étude diffusée sur arXiv, QUIC is not Quick Enough over Fast Internet, examine les connexions à haut débit, au-delà de 500 Mbit/s dans ses expériences. Elle y mesure avec QUIC et HTTP/3 un débit inférieur de 45,2 % au maximum à celui obtenu avec TCP, TLS et HTTP/2. Cet écart vaut pour les logiciels testés par les auteurs ; il ne permet pas de savoir ce qu’il en est avec les versions actuelles. Il grandit avec la capacité de la liaison. Les auteurs l’attribuent surtout au travail de l’appareil qui reçoit les données : il doit traiter davantage de paquets, et les accusés de réception, qui confirment leur arrivée, sont produits par l’application plutôt que par le noyau du système. Ils proposent notamment de regrouper les paquets reçus avant leur traitement. Ces deux travaux ne se contredisent pas : le premier observe surtout des délais dans des services en exploitation, le second des débits sur des liaisons rapides. Ni l’un ni l’autre ne permet d’annoncer un gain ou une perte valable pour toutes les connexions. 〔10, 11, 13〕

## Diffusion sur le Web et version suivante

L’usage de HTTP/3 donne une indication de la diffusion de QUIC. Dans son bilan de 2025, l’entreprise Cloudflare, qui achemine le trafic de nombreux sites, indique que 21 % des requêtes reçues par son réseau utilisaient HTTP/3, contre 50 % pour HTTP/2 et 29 % pour les versions HTTP/1.x. Ces parts avaient très peu changé depuis 2024. Elles comptent des requêtes adressées à une seule entreprise, et non le volume total de données sur Internet. Elles ne mesurent pas non plus les autres usages de QUIC, conçu d’abord pour le Web mais utilisable par des applications plus variées. Une version 2 a été définie dans un document de l’IETF intitulé QUIC Version 2. Malgré son nom, elle n’apporte aucune capacité nouvelle aux applications et n’est pas destinée à remplacer la version 1, dont elle ne diffère que par des détails. Elle sert surtout à mettre en pratique la négociation entre versions et à éviter que des équipements du réseau ne tiennent les caractéristiques de la première pour immuables. Elle offre aussi un modèle des changements minimaux nécessaires pour créer une autre version. 〔15, 12, 16〕

## Fiche technique

- Date de publication — mai 2021 〔1〕

## Sources

1. RFC Editor (IETF) — QUIC: A UDP-Based Multiplexed and Secure Transport · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc9000.txt — En-tête, §§ 1–2 et 23.1, entrées QUIC-INVARIANTS, QUIC-TLS et QUIC-RECOVERY
2. RFC Editor (IETF) — QUIC: A UDP-Based Multiplexed and Secure Transport · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc9000.txt — §§ 1, 9.2–9.4
3. RFC 9114: HTTP/3 · web-374dd5c3c9993994 · 2026-12-26 · 9295268c32dacf5298a199016f95d75a7c649f83450eb38905c12de6cd12cd66 — https://www.rfc-editor.org/rfc/rfc9114.html
4. RFC 9000: QUIC: A UDP-Based Multiplexed and Secure Transport · web-d9d82e5868bf0f37 · 2026-12-26 · 2606485275c113d6d153d4e7144d8ea56e2dcdd899ccc3659531a40e392f2445 — https://www.rfc-editor.org/rfc/rfc9000.html
5. RFC 9001: Using TLS to Secure QUIC \| RFC Editor · web-3d2a87b455cecf71 · 2026-12-26 · 31a8e90086ee5ab006fd4cd27e55ea89fb73af0660e464dde3e5cd06da5a7274 — https://www.rfc-editor.org/info/rfc9001/
6. RFC 9002: QUIC Loss Detection and Congestion Control \| RFC Editor · web-8f1917396b549491 · 2026-12-26 · 84f56c13d8b940a73d37a137f6cde433418c98dc7882cdbe89bfb1b441e1a8ba — https://www.rfc-editor.org/info/rfc9002/
7. RFC 8999: Version-Independent Properties of QUIC · web-e5af78311e29360d · 2026-12-26 · 675f84c98b15511c50e5761a668ad9578a2696e24d00f0f2a9da444e18be0937 — https://www.rfc-editor.org/rfc/rfc8999.html
8. Balancing Complexity and Performance in Convolutional Neural Network Models for QUIC Traffic Classification · PMC12349536 · 2026-12-26 · 14d6863fdbd6be1cf7a88e9a8b1397b0e7194f05562e855513e40d18b3371370 — https://pmc-oa-opendata.s3.amazonaws.com/PMC12349536.1/PMC12349536.1.xml
9. QUIC version 1 is officially formalized, and QUIC deployments will now move away from using temporary draft versions to the newly minted version 1. \| Fastly · web-55e3f6929e5aa278 · 2026-12-27 · ecf4b48007e8166947c5a7edb2300d07ace03e68a296fdff6bfa72e96db7995a — https://www.fastly.com/blog/quic-is-now-rfc-9000
10. The QUIC transport protocol: design and Internet-scale deployment – the morning paper · web-1a7c491be71767a3 · 2026-12-27 · 5a4e7b2fade4411a509bdacf6d709f74f57ba71d6fb6c5e3367d16e3c0fb628f — https://blog.acolyer.org/2017/10/26/the-quic-transport-protocol-design-and-internet-scale-deployment/
11. \[2310.09423\] QUIC is not Quick Enough over Fast Internet · web-5b649d6c2dd7951b · 2026-12-27 · bc316fcfe1db36eed56dacbd3631d7d5cd9bf48756ba53bf8ab228c42f8ef96e — https://ar5iv.labs.arxiv.org/html/2310.09423
12. RFC 9308: Applicability of the QUIC Transport Protocol · web-d4694d8a01d57dc1 · 2026-12-27 · 7af390818ae1607881ff0fd97068593feb493e7719d51fc0cb2b51052fc3202e — https://www.rfc-editor.org/rfc/rfc9308.html
13. QUIC, a multiplexed transport over UDP · web-a78ee2f1e442378e · 2026-12-27 · 7477a0d8c6b9db67c450c69defa43e3704eec150a0379a8b1f20c8ac35a12cfa — https://www.chromium.org/quic/
14. RFC 9000 - QUIC: A UDP-Based Multiplexed and Secure Transport · web-11c016719f31d117 · 2026-12-27 · bbf17e84c3db0eb3a2f1446978bbfba3f48a1d324a4d990dcdb8f20ca7580673 — https://datatracker.ietf.org/doc/html/rfc9000
15. The 2025 Cloudflare Radar Year in Review- the rise of AI, post-quantum, and record-breaking DDoS attacks \| Cloudflare Blog · web-e782b7a612ec8758 · 2026-12-27 · 79cf709f600afd836935e2be79cf11b93dba3fb635cdf45687aefa48e8cb2731 — https://blog.cloudflare.com/radar-2025-year-in-review
16. RFC 9369: QUIC Version 2 · web-d2c87a3d1bf12cc1 · 2026-12-27 · ae5405af4249c42a97d7266edaedb37fb58b42c48939fcb6990d0e4ce7bd52c3 — https://www.rfc-editor.org/rfc/rfc9369.html

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 2](revisions/2/README.md)
- [Version 1](revisions/1/README.md)
