# RFC 9111 — Mise en cache des réponses HTTP

[Catalogue](../../../../../README.md) · [Informatique](../../../../../navigation/informatique/README.md) · [RFC](../../../../../navigation/informatique/rfc.md)

La RFC 9111 définit comment un cache [HTTP](../../../../../4f/6d/c0/e0/article-4f6dc0e0a6a553b2c175708b/README.md) conserve des réponses et dans quelles conditions il peut les réutiliser. Elle fixe aussi le sens des champs qui gouvernent cette réutilisation, notamment Cache-Control, Age et Expires. La [mise en cache HTTP](../../../../../1b/c5/8a/b2/article-1bc58ab2d66c048622a3cd85/README.md) vise à améliorer les performances : réutiliser une réponse encore valable réduit l’attente et le trafic sur le réseau. Elle reste facultative, et les exigences de la norme visent surtout à empêcher qu’une réponse soit conservée ou réutilisée à tort. 〔1, 2, 3〕

## Durée de fraîcheur

Cette édition, publiée comme STD 98, remplace la RFC 7234 et s’appuie sur la sémantique HTTP de la [RFC 9110](../../../../../4e/db/88/73/article-4edb8873ee9bffdd431e287d/README.md). Dans une réponse, la directive max-age exprime une durée de fraîcheur en [secondes](../../../../../c1/f4/3f/19/article-c1f43f19f527c07e0954eb22/README.md). Une réponse conservée dont l’âge calculé est de 30 secondes est encore fraîche si sa durée de fraîcheur est de 60 secondes. 〔1, 2〕

## Validation d’une réponse conservée

Lorsqu’il ne peut pas servir une réponse conservée, le cache peut interroger le serveur avec une requête conditionnelle fondée sur un validateur comme ETag. Une réponse 304 permet de mettre à jour les champs de la réponse conservée correspondante et de réutiliser son contenu. 〔1, 2〕

## Caches privés et caches partagés

La norme distingue deux sortes de caches selon le nombre de personnes qu’ils servent. Un cache privé est réservé à un seul utilisateur ; celui du navigateur en est l’exemple courant. Il peut donc garder une page personnalisée, comme celle d’un compte. Un cache partagé réutilise les mêmes réponses pour plusieurs utilisateurs. Il se trouve le plus souvent sur un intermédiaire placé entre le client et le serveur d’origine, c’est-à-dire le serveur qui fait autorité sur le contenu. Les réseaux de diffusion de contenu, ou CDN, reposent sur des caches partagés répartis dans le monde. Ils cherchent à répondre depuis un point proche de l’internaute et à soulager ainsi le serveur d’origine. Cette distinction commande des règles plus strictes pour les caches partagés. Lorsqu’une requête contient le champ Authorization, qui transmet des informations d’authentification, un cache partagé ne peut pas réutiliser la réponse pour une autre requête, sauf si une directive de cette réponse l’y autorise. En revanche, la présence de Set-Cookie, le champ par lequel un serveur dépose un [cookie](../../../../../f0/e0/da/4f/article-f0e0da4f6a9e6bd9938fd14f/README.md), n’empêche pas à elle seule la mise en cache. La norme encourage donc les serveurs qui veulent maîtriser la conservation de ces réponses à l’indiquer avec Cache-Control. 〔3, 4, 5〕

## Directives et champs de contrôle

Les directives de Cache-Control répondent à deux questions distinctes : la réponse peut-elle être conservée, et peut-elle être réutilisée sans consulter le serveur ? Placée dans une réponse, no-store interdit de la conserver, dans un cache privé comme dans un cache partagé. La directive private, employée sans argument, interdit seulement la conservation par un cache partagé. Malgré son nom, no-cache n’interdit pas le stockage. Sans argument, elle impose de faire valider la réponse par le serveur avant chaque réutilisation. La directive must-revalidate est moins stricte : elle n’exige cette validation qu’une fois la réponse périmée, c’est-à-dire lorsque sa durée de fraîcheur est dépassée. Quant à s-maxage, elle fixe une durée de fraîcheur destinée aux caches partagés, qui doivent eux aussi faire valider la réponse une fois celle-ci périmée. Des règles de priorité évitent les ambiguïtés. Si max-age est présente, le champ Expires, qui donne une date d’expiration, doit être ignoré. Si des directives se contredisent, la norme recommande d’appliquer la plus restrictive. Cette édition déclare par ailleurs obsolète le champ Warning, qui portait des avertissements purement indicatifs et que les caches n’ajoutaient pas en pratique. Ces directives ne garantissent pas la confidentialité. À propos de no-store dans une requête, la norme avertit qu’un cache malveillant ou compromis peut ne pas la respecter et que les communications peuvent être écoutées. 〔3, 4〕

## Choix et invalidation des réponses

Pour retrouver une réponse, le cache utilise une clé. Elle comprend au minimum la méthode de la requête, par exemple GET pour obtenir une ressource, et l’adresse demandée. Beaucoup de caches ne conservent que les réponses à GET et peuvent donc se contenter de l’adresse. Une même adresse peut toutefois fournir plusieurs versions d’un contenu, par exemple selon la compression acceptée par le navigateur. Le serveur signale alors, dans le champ Vary, les champs de requête à comparer. Si leurs valeurs diffèrent de celles de la requête d’origine, le cache ne peut pas servir la réponse conservée sans la faire revalider. Une réponse encore fraîche peut aussi devenir fausse parce que la ressource vient d’être modifiée. Les méthodes telles que PUT, POST ou DELETE, dites non sûres car elles peuvent changer l’état du serveur, doivent toujours être transmises à celui-ci. Si le serveur répond sans erreur, le cache par lequel passe l’échange doit invalider ce qu’il conserve pour l’adresse visée : il le supprime ou le marque comme devant être validé avant tout nouvel usage. Cette obligation ne porte que sur les caches qui reçoivent la réponse. Une copie détenue ailleurs, par exemple dans le navigateur d’une autre personne, peut donc rester en service jusqu’à la fin de sa durée de fraîcheur. 〔3, 6〕

## Fraîcheur estimée et réponses périmées

Un serveur n’indique pas toujours de durée de fraîcheur. Le cache peut alors en estimer une, à condition que le type de réponse le permette ou que la réponse soit explicitement déclarée stockable, par exemple avec la directive public. Si la date de dernière modification est connue, la norme encourage à ne pas dépasser une fraction du temps écoulé depuis cette date et cite 10 % comme réglage typique. L’absence de consigne ne signifie donc pas que rien ne sera conservé. Cette estimation est interdite lorsqu’une expiration explicite est fournie. Le cas n’a rien de marginal : dans les données du Web Almanac de 2021, une étude de HTTP Archive, 25,1 % des requêtes mobiles n’utilisaient ni Cache-Control ni Expires. Ce chiffre décrit les pages étudiées cette année-là et ne permet pas de connaître la situation actuelle. Une réponse périmée n’est pas forcément effacée. En principe, le cache la fait valider avant de la réutiliser. Il peut néanmoins la servir telle quelle s’il est déconnecté, c’est-à-dire incapable de joindre le serveur, ou si le client ou le serveur l’a explicitement permis. Cette tolérance disparaît si une directive l’interdit. Avec must-revalidate, un cache déconnecté doit ainsi renvoyer une erreur, normalement le code 504, plutôt que l’ancienne réponse. 〔3, 6〕

## Risques pour la sécurité et la vie privée

Un cache prolonge la vie des données au-delà de l’échange qui les a produites ; la norme demande donc de protéger son contenu comme une information sensible. Elle décrit notamment l’empoisonnement de cache : un attaquant parvient à y introduire une réponse malveillante, qu’un cache partagé peut ensuite distribuer à de nombreuses personnes. La tromperie de cache, présentée en 2017, vise au contraire à faire conserver des données privées. La victime est attirée vers une adresse piégée que le serveur et le cache interprètent différemment. Le premier renvoie une page personnelle, le second la prend pour un fichier ordinaire et la garde ; l’attaquant n’a plus qu’à la demander. Environ deux ans après cette présentation, l’étude « Cached and Confused » a testé 340 sites très fréquentés, choisis dans le classement de popularité Alexa, et en a trouvé 25 vulnérables. Ses auteurs ont aussi vu des pages conservées malgré no-store. Selon eux, ce constat laisse penser que des administrateurs de sites utilisent des réglages de cache qui passent outre les consignes jointes aux réponses. Cet échantillon n’était pas représentatif de l’ensemble du [Web](../../../../../ff/ba/b4/fd/article-ffbab4fdc5c21d34b15fc5a1/README.md), et ses résultats ne disent rien de l’état actuel de ces sites. Le temps de réponse peut également trahir une visite passée, car une ressource déjà en cache arrive plus vite. La norme mentionne une parade : ajouter à la clé l’identité du site d’où vient la demande. Chrome a annoncé une séparation de ce type à partir de sa version 86. En contrepartie, une ressource commune à deux sites peut devoir être téléchargée deux fois. Chrome a fait état d’une hausse d’environ 3,6 % du taux de recherches infructueuses dans le cache et d’environ 4 % de la part des octets chargés depuis le réseau. Il jugeait en revanche modeste, d’environ 0,3 %, l’effet sur le délai d’affichage du premier contenu d’une page. Ces mesures proviennent de l’éditeur du navigateur et ne valent pas pour les autres, dont le fonctionnement diffère. 〔3, 5, 7〕

## Fiche technique

- Date de publication — juin 2022 〔1〕

## Sources

1. RFC Editor, RFC 9111 — HTTP Caching · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc9111.txt — En-tête, résumé, § 3–4, § 4.2–4.2.3, § 5.1–5.3 et § 9.1
2. RFC Editor, RFC 9111 — HTTP Caching · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc9111.txt — § 4.3–4.3.1 et § 4.3.3–4.3.4
3. RFC 9111 - HTTP Caching · web-600131975f61487b · 2026-12-26 · 40a3d732617c84d176ef5dff78248de8a5455da6e1e906ab64677acfc2aba795 — https://datatracker.ietf.org/doc/html/rfc9111
4. HTTP caching - HTTP \| MDN · web-382c09809271189d · 2026-12-26 · e408001ab054e8772616416839883870f28028d5b4196c810456a089177936e5 — https://developer.mozilla.org/en-US/docs/Web/HTTP/Guides/Caching
5. \[1912.10190\] Cached and Confused: Web Cache Deception in the Wild · web-a96a4b71cb646285 · 2026-12-26 · 11e7a831988adc1267b0859d4c18a5a6d79b1c7bd88faf1d3b3541725e9bbbbd — https://ar5iv.labs.arxiv.org/html/1912.10190
6. Caching \| 2021 \| The Web Almanac by HTTP Archive · web-86d0a015bed74079 · 2026-12-26 · e820a36f891122da56594bdabd3c7c813296ef53e46e8bde4c33a7e725052adf — https://almanac.httparchive.org/en/2021/caching
7. Gaining security and privacy by partitioning the cache \| Blog \| Chrome for Developers · web-eae5c0002599bbe6 · 2026-12-26 · 430d2b03090719fa87476fe1ac57af4a62537597e7faa8c13dfcef1edd119200 — https://developer.chrome.com/blog/http-cache-partitioning

## Articles liés

- [RFC 9110 — Sémantique commune de HTTP](../../../../../4e/db/88/73/article-4edb8873ee9bffdd431e287d/README.md)

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 1](revisions/1/README.md)
