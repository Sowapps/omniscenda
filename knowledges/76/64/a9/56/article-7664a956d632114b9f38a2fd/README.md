# RFC 9113 — Trames et multiplexage de HTTP/2

[Catalogue](../../../../../README.md) · [Informatique](../../../../../navigation/informatique/README.md) · [RFC](../../../../../navigation/informatique/rfc.md)

La RFC 9113 définit HTTP/2, qui exprime la sémantique commune de [HTTP](../../../../../4f/6d/c0/e0/article-4f6dc0e0a6a553b2c175708b/README.md) au moyen de trames binaires. Une connexion [TCP](../../../../../8d/3d/1f/39/article-8d3d1f399698be7cf9bc1d8d/README.md) peut porter plusieurs échanges simultanés, chacun sur son propre flux, et les champs HTTP sont compressés. Ce partage réduit le besoin d’ouvrir des connexions TCP en parallèle, mais une perte de paquets sur une connexion peut retarder tous les échanges qu’elle transporte. Le protocole est issu de SPDY, un protocole expérimental de Google, et sa première spécification, la RFC 7540, date de mai 2015. Son successeur, HTTP/3, conserve l’idée de flux multiples mais remplace TCP par un autre protocole de transport, QUIC. 〔1, 2, 3, 4, 5, 6, 7〕

## Révision de HTTP/2

Cette édition remplace les RFC 7540 et 8740 et déconseille désormais le mécanisme de signalement des priorités défini dans la RFC 7540. Les méthodes et les codes d’état conservent le sens défini par la [RFC 9110](../../../../../4e/db/88/73/article-4edb8873ee9bffdd431e287d/README.md), tandis que la [RFC 9112](../../../../../6b/1f/90/00/article-6b1f90003eb9f8a538fadb3c/README.md) spécifie la syntaxe des messages HTTP/1.1. 〔1, 2〕

## Transport d’une image

Dans l’exemple d’une réponse contenant une image [JPEG](../../../../../b1/36/64/b5/article-b13664b51f14622a08212faf/README.md), une trame HEADERS porte le code 200 et le type de contenu. Une trame DATA porte les octets de l’image, et son indicateur END\_STREAM marque la fin de l’envoi du serveur sur ce flux. 〔1, 2〕

## Ouverture de la connexion

Lorsque la connexion est protégée par [TLS](../../../../../0d/fc/92/ac/article-0dfc92aca02920fc93b90f67/README.md), le choix de HTTP/2 se fait pendant la négociation TLS, par le mécanisme ALPN de sélection du protocole applicatif. Sur une connexion TCP non chiffrée, un client qui sait déjà que le serveur accepte HTTP/2 peut lui envoyer directement le préambule de connexion, qui permet au serveur de reconnaître le protocole. 〔3〕

## Contrôle de flux

L’envoi des trames DATA est limité par un crédit exprimé en octets, appelé fenêtre de contrôle de flux. Deux fenêtres s’appliquent à ces données : celle du flux et celle de la connexion entière. La trame WINDOW\_UPDATE permet de renouveler le crédit. Si une réduction de la fenêtre d’un flux fait passer le crédit disponible sous zéro, l’émetteur doit attendre qu’il redevienne positif avant de reprendre l’envoi de données sur ce flux. 〔3〕

## Fermeture d’un flux

La trame RST\_STREAM permet d’interrompre un flux sans fermer la connexion. Si le client ou le serveur envoie cette trame sur un flux ouvert ou semi-fermé de son côté, il peut encore recevoir des trames que son interlocuteur avait envoyées ou mises en [file](../../../../../3d/ee/f1/6f/article-3deef16f545685c6e2f21a90/README.md) avant de traiter le signal d’interruption. Il doit traiter chaque trame tardive au minimum requis, puis l’écarter. Il doit notamment mettre à jour l’état de la compression des champs pour les trames HEADERS et PUSH\_PROMISE, et décompter le contenu des trames DATA de la fenêtre de contrôle de flux de la connexion. 〔3〕

## Envoi anticipé par le serveur

La norme prévoit un mode facultatif dans lequel le serveur anticipe une requête du client. Il annonce cette requête au moyen d’une trame PUSH\_PROMISE, puis peut en envoyer la réponse sur un flux distinct. Le client peut ainsi recevoir une ressource sans avoir à la demander lui-même, au prix d’un trafic potentiellement inutile si la ressource ne lui sert pas. 〔3, 4〕

## Origine du protocole

Avec HTTP/1.1, normalisé une première fois en 1997, une connexion ne peut livrer qu’une réponse à la fois. Un client qui veut recevoir plusieurs réponses en parallèle doit donc ouvrir plusieurs connexions TCP. Google a annoncé SPDY au milieu de l’année 2009 pour réduire le temps de chargement des pages en s’attaquant à ce type de limite. Le groupe de travail HTTP de l’[IETF](../../../../../df/b1/ac/31/article-dfb1ac3143ac5953bd62cadf/README.md), l’organisme qui élabore les normes techniques d’[Internet](../../../../../5d/e5/70/dd/article-5de570dd7ee9a22e97a244f3/README.md), a ensuite pris SPDY comme point de départ. Un premier projet de HTTP/2 a paru en novembre 2012. Le résultat final s’en écarte sur plusieurs points, notamment la compression des champs. Google a annoncé en février 2015 l’abandon de SPDY dans Chrome au profit de HTTP/2. Cette filiation a été critiquée. Selon l’article de Wikipédia consacré à HTTP/2, le développeur Poul-Henning Kamp reproche à la norme un calendrier trop court, qui aurait écarté toute autre base que SPDY, ainsi qu’une complexité inutile. Il estime aussi que le contrôle de flux relève de TCP et n’aurait pas dû être repris dans HTTP/2. 〔5, 8〕

## Trames, numérotation des flux et abus des annulations

Chaque trame comporte des champs communs : la longueur de son contenu, son type, des indicateurs et l’identifiant du flux auquel elle appartient. Grâce à cet identifiant, les trames de plusieurs messages peuvent être entrelacées sur la connexion, puis réassemblées à l’arrivée. Le contenu d’une trame ne doit pas dépasser 16 384 octets, sauf si le destinataire a annoncé qu’il acceptait davantage. Une ressource volumineuse est donc normalement répartie entre plusieurs trames DATA. Les flux ouverts par le client portent des numéros impairs, ceux du serveur des numéros pairs. Le numéro zéro est réservé aux messages de contrôle qui concernent la connexion entière. Une requête et sa réponse occupent ensemble un seul flux, qui ne sert pas à un autre échange. Chaque extrémité peut limiter le nombre de flux simultanés que l’autre a le droit de créer. Aucune limite ne s’applique au départ, et la norme recommande de ne pas descendre au-dessous de 100, afin de ne pas restreindre inutilement le parallélisme. Ce plafond porte sur les flux simultanés, et non sur le nombre total de requêtes envoyées pendant la connexion. Cette distinction a une conséquence de sécurité. Selon la CISA, l’agence américaine de cybersécurité, une faille de HTTP/2 appelée « Rapid Reset », ou annulation rapide de flux (CVE-2023-44487), a été exploitée entre août et octobre 2023. Elle permet une attaque par déni de service, qui vise à empêcher un serveur de répondre normalement. D’après les analyses de Cloudflare et de Google, un client malveillant envoie un très grand nombre de requêtes et annule chacune d’elles aussitôt au moyen d’une trame RST\_STREAM. Un flux annulé ne compte plus dans le plafond : le client peut donc en ouvrir immédiatement un autre sans jamais dépasser la limite. Si le serveur tarde à libérer les ressources correspondantes, le travail s’accumule et peut le saturer. Cloudflare en conclut que le plafond de flux simultanés, quelle que soit sa valeur, ne suffit pas à empêcher cette attaque. L’entreprise surveille donc les annulations envoyées par les clients et ferme les connexions qui en abusent, sans interdire les annulations légitimes. Google préconise également de fermer la connexion entière en cas d’abus, plutôt que de bloquer seulement des requêtes isolées. 〔9, 8, 10, 11, 12〕

## Compression des champs et état partagé

Les champs HTTP, qui accompagnent les requêtes et les réponses pour les décrire, sont compressés dans un format appelé HPACK. Celui-ci s’appuie sur deux tables auxquelles les champs encodés peuvent renvoyer. La table statique, fixée d’avance par la norme, contient des champs courants, le plus souvent sans valeur associée. La table dynamique est modifiée au fil des échanges et sert notamment aux champs qui se répètent. Lorsqu’un champ figure déjà dans l’une des tables avec la même valeur, un simple renvoi à cette entrée peut le représenter. HPACK emploie aussi un code de Huffman fixe, c’est-à-dire une correspondance établie à l’avance entre les symboles et leur forme codée. SPDY utilisait au contraire une compression qui s’adaptait au flux de données. L’abandon de cette méthode contribue à réduire le risque d’attaques exploitant la compression elle-même, comme celle connue sous le nom de CRIME. Il s’agit d’une réduction du risque, et non d’une garantie. La table dynamique impose une contrainte : l’expéditeur et le destinataire doivent garder un état de compression cohérent pendant toute la connexion. Un serveur peut refuser des champs trop volumineux en répondant par le code 431, mais il doit tout de même les traiter pour rester synchronisé, à moins de fermer la connexion. HPACK dépend aussi de l’ordre des trames, qui est le même pour tous les flux d’une connexion HTTP/2. Comme HTTP/3 ne dispose pas de cet ordre global, il utilise une version modifiée, QPACK. 〔13, 5, 7, 9〕

## Recul de l’envoi anticipé dans les navigateurs

L’envoi anticipé par le serveur figure toujours dans la norme, mais il a été peu adopté. L’équipe de Chrome a annoncé sa désactivation par défaut à partir de la version 106 de ce navigateur, puis dans les autres navigateurs fondés sur Chromium. Selon cette annonce, 1,25 % des sites utilisant HTTP/2 y recouraient, une part tombée à 0,7 % lors d’une analyse plus récente. L’équipe ajoute que les analyses disponibles donnaient des résultats mitigés, sans gain net clair et avec, dans de nombreux cas, une baisse des performances. Il s’agit du bilan de l’éditeur qui a pris la décision. Chrome présente comme solution de remplacement la réponse 103 Early Hints. Le serveur envoie cette réponse provisoire avant la réponse définitive et y signale des ressources probablement utiles. Le navigateur décide alors s’il doit les demander, par exemple selon qu’il les possède déjà ou non dans son cache. 〔14, 6, 9〕

## Diffusion et arrivée du successeur

L’édition 2024 du Web Almanac, une étude de HTTP Archive fondée sur un vaste échantillon de sites, indique que le document [HTML](../../../../../fb/a7/32/14/article-fba73214e60ba237adbf99cd/README.md) principal de 21 à 22 % des pages d’accueil observées était encore chargé en HTTP/1.1, contre 34 % en 2022. Les autres passaient par HTTP/2 ou HTTP/3, que l’étude regroupe dans ce calcul. Celui-ci ne tient pas compte des autres ressources de la page, comme les images ou les scripts, qui peuvent être chargées avec une version différente. Lorsque l’étude compte toutes les requêtes, la part de HTTP/2 et HTTP/3 réunis est plus élevée encore. Ces chiffres ne donnent donc pas la part de HTTP/2 seul. L’étude voit dans les réseaux de diffusion de contenu, des intermédiaires qui servent des ressources pour le compte des sites, l’un des principaux moteurs de cette progression : moins de 4 % des requêtes qu’ils traitaient utilisaient HTTP/1.1, contre jusqu’à 29 % des autres requêtes. HTTP/3 répond à une faiblesse de HTTP/2. TCP ignore la séparation entre les flux : lorsqu’un paquet manque, il bloque aussi les échanges que cette perte ne concerne pas. QUIC, qui fonctionne au-dessus du protocole [UDP](../../../../../63/f7/03/08/article-63f70308db84119ac82b21f3/README.md), gère lui-même les flux et assure la fiabilité de chacun séparément. La norme qui définit HTTP/3 y voit une possibilité d’améliorer les performances, ce qui ne garantit pas un gain dans tous les cas. HTTP/2 garde un rôle de solution de repli. La plupart des navigateurs modernes ne tentent pas HTTP/3 lors de leur première visite sur un domaine, car le serveur ou le réseau peut ne pas l’accepter et l’attente pourrait durer plusieurs [secondes](../../../../../c1/f4/3f/19/article-c1f43f19f527c07e0954eb22/README.md). Ce comportement rend aussi l’usage réel de HTTP/3 difficile à mesurer. 〔6, 7〕

## Fiche technique

- Date de publication — juin 2022 〔1〕

## Sources

1. RFC Editor, RFC 9113 — HTTP/2 · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc9113.txt — En-tête, statut du document, § 1–2, § 8.3.1–8.3.2 et § 12.1–12.2
2. RFC Editor, RFC 9113 — HTTP/2 · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc9113.txt — § 8.1 et § 8.8.4, exemple de réponse avec corps
3. RFC 9113: HTTP/2 · web-cbe47a4a521ee89c · 2026-12-26 · df5a65a455e7060a7e23a361f7bd7ce7bca2685d246b687623ce2c7068d80d42 — https://www.rfc-editor.org/rfc/rfc9113.html
4. HTTP/2 - Wikipedia · web-143aa57492591721 · 2026-12-26 · cafe3f2caec06d8a446825ea36225201eae55136245bf03b1f0cdfe828e78f3c — https://en.wikipedia.org/wiki/HTTP/2
5. HTTP/2 - Wikipedia · web-143aa57492591721 · 2026-12-27 · 5e74d6aed3849d98bcb632430b15a72def8670e4417bc6d6c3254800389643f0 — https://en.wikipedia.org/wiki/HTTP/2
6. HTTP \| 2024 \| The Web Almanac by HTTP Archive · web-19d300a0621bd180 · 2026-12-27 · c5da44f6c9891013637d0ef4628ed10b85ae21c46dea0ca01ca51c04221601ca — https://almanac.httparchive.org/en/2024/http
7. RFC 9114: HTTP/3 · web-374dd5c3c9993994 · 2026-12-27 · 9295268c32dacf5298a199016f95d75a7c649f83450eb38905c12de6cd12cd66 — https://www.rfc-editor.org/rfc/rfc9114.html
8. HTTP/2 – O’Reilly · web-ca692cbb3a924151 · 2026-12-27 · 4b80483c3b3743789017e1a0c08a4ea8f7bb1df896b02937714bf9b0e1cc3e99 — https://www.oreilly.com/content/http2-a-new-excerpt/
9. RFC 9113: HTTP/2 · web-cbe47a4a521ee89c · 2026-12-27 · df5a65a455e7060a7e23a361f7bd7ce7bca2685d246b687623ce2c7068d80d42 — https://www.rfc-editor.org/rfc/rfc9113.html
10. HTTP/2 Rapid Reset: deconstructing the record-breaking attack \| Cloudflare Blog · web-1ff3d03a03f45c54 · 2026-12-27 · 2982b7dc6f3fef70d033858fd4d64d6b0fd25f2285821098d1de426e2d587879 — https://blog.cloudflare.com/technical-breakdown-http2-rapid-reset-ddos-attack/
11. How it works: The novel HTTP/2 ‘Rapid Reset’ DDoS attack \| Google Cloud Blog · web-70a64facdc412f40 · 2026-12-27 · dde05dcbfd8b19b0107c4eef24d266fe1278c0c12703b4a98a7347c0ecba92aa — https://cloud.google.com/blog/products/identity-security/how-it-works-the-novel-http2-rapid-reset-ddos-attack
12. HTTP/2 Rapid Reset Vulnerability, CVE-2023-44487 \| CISA · web-1842381342dd6d5a · 2026-12-27 · bc88f7b660acfb99a3cc5dbaa9ab9d1f90236f3e5febbf9fcc0d054cee8029e6 — https://www.cisa.gov/news-events/alerts/2023/10/10/http2-rapid-reset-vulnerability-cve-2023-44487
13. RFC 7541 - HPACK: Header Compression for HTTP/2 · web-d9edb166fdb438aa · 2026-12-27 · 9a351afc0717e01ad6bfef030b55696fb23cd535f3ded0a4cd3689785f3ec44f — https://httpwg.org/specs/rfc7541.html
14. Remove HTTP/2 Server Push from Chrome \| Blog \| Chrome for Developers · web-c5a8b2b72ba60c38 · 2026-12-27 · 12c631237e296ba033685d15596fe111574123c0a4520b225efd8eb946d62679 — https://developer.chrome.com/blog/removing-push?hl=en

## Articles liés

- [RFC 9110 — Sémantique commune de HTTP](../../../../../4e/db/88/73/article-4edb8873ee9bffdd431e287d/README.md)

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 2](revisions/2/README.md)
- [Version 1](revisions/1/README.md)
