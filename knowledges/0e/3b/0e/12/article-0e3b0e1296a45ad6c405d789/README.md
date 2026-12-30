# RFC 1035 — Formats des messages et des enregistrements DNS

[Catalogue](../../../../../README.md) · [Informatique](../../../../../navigation/informatique/README.md) · [RFC](../../../../../navigation/informatique/rfc.md)

La RFC 1035 décrit les formats et les échanges du système de noms de domaine. Elle précise comment les requêtes, les réponses et les enregistrements sont représentés, en complément des concepts exposés dans la [RFC 1034](../../../../../50/b7/7b/39/article-50b77b3927f8fbb03e027a6a/README.md). Le protocole et le format des messages [DNS](../../../../../1f/0b/35/72/article-1f0b3572741d6b68cb3b9036/README.md) y trouvent toujours leur définition, même si certains termes ont changé de sens depuis 1987. Des spécifications ultérieures ont complété cette base, notamment pour admettre de plus grands messages et pour authentifier l’origine des données. 〔1, 2, 3, 4, 5〕

## Composition d’un message DNS

Un en-tête indique notamment si le message est une requête ou une réponse. La section de question identifie le nom, le type et la classe recherchés, tandis que les sections de réponse, d’autorité et d’informations supplémentaires contiennent des enregistrements de ressources lorsqu’elles sont remplies. 〔1, 2〕

## Recherche d’un nom à partir d’une adresse

Le domaine IN-ADDR.ARPA permet d’associer une adresse IPv4 à un nom d’hôte au moyen d’un enregistrement PTR. Pour l’adresse 10.2.0.52, l’exemple de la RFC montre que la recherche porte sur 52.0.2.10.IN-ADDR.ARPA, où les quatre octets de l’adresse apparaissent dans l’ordre inverse. 〔1, 2〕

## Contenu et durée de vie d’un enregistrement

Un enregistrement de ressource est l’unité d’information que transportent les réponses. Il commence par le nom de domaine concerné, suivi d’un type, qui donne le sens des données, et d’une classe, qui précise la famille à laquelle elles appartiennent. Viennent ensuite une durée de conservation, la longueur des données, puis les données elles-mêmes, dont le format dépend du type et de la classe. Ainsi, un enregistrement de type A et de classe IN, celle d’[Internet](../../../../../5d/e5/70/dd/article-5de570dd7ee9a22e97a244f3/README.md), contient une adresse de 4 octets. Il fournit donc l’adresse associée à un nom, alors qu’un enregistrement PTR conduit à un nom. La durée de conservation, appelée TTL, est exprimée en [secondes](../../../../../c1/f4/3f/19/article-c1f43f19f527c07e0954eb22/README.md). Selon la RFC 1035, elle indique combien de temps une copie peut être gardée en mémoire cache avant d’être écartée. Une valeur nulle y signifie que l’enregistrement ne sert qu’à l’échange en cours et ne doit pas être conservé. Ce mécanisme est utile aux serveurs dits récursifs, qui répondent à partir de leur cache ou interrogent d’autres serveurs pour obtenir la réponse finale. Il a une conséquence pratique : après une modification à la source, un cache peut encore fournir l’ancienne donnée tant que la durée prévue n’est pas écoulée. La RFC 8767 a depuis assoupli cette règle : un serveur récursif qui ne parvient pas à actualiser une donnée peut, à titre exceptionnel, la fournir encore après l’expiration de sa durée. Il s’agit d’éviter une panne lorsque les serveurs qui détiennent la donnée d’origine sont injoignables. 〔6, 3, 7〕

## Compression des noms répétés

Un même nom de domaine peut figurer plusieurs fois dans un message. Pour gagner de la place, la RFC 1035 permet de remplacer un nom entier, ou sa partie finale, par un pointeur : deux octets qui renvoient à l’endroit du message où ce nom est déjà écrit. Dans l’exemple de la RFC, F.ISI.ARPA est d’abord écrit en toutes lettres. Pour FOO.F.ISI.ARPA, il suffit alors d’écrire FOO, puis de renvoyer au nom précédent. Chaque élément d’un nom, appelé étiquette, est limité à 63 octets. Cette limite permet aux programmes de distinguer une étiquette d’un pointeur, car leurs deux premiers bits diffèrent. Un programme peut se passer de pointeurs dans les messages qu’il produit, mais il doit savoir lire ceux qu’il reçoit. Cette lecture demande des précautions. La RFC 9267, un mémoire technique consacré aux failles de plusieurs logiciels clients DNS, montre qu’un programme qui suit les pointeurs sans les vérifier peut tourner en boucle, si un pointeur renvoie à lui-même, ou lire hors des limites du message. Une telle erreur peut notamment provoquer une panne du logiciel. Ces cas concernent des programmes défectueux ; ils ne permettent pas d’estimer la part des logiciels touchés. 〔8, 9〕

## Taille des messages et transport

Les spécifications d’origine autorisent deux protocoles de transport : [UDP](../../../../../63/f7/03/08/article-63f70308db84119ac82b21f3/README.md), qui envoie des messages sans établir de connexion, et [TCP](../../../../../8d/3d/1f/39/article-8d3d1f399698be7cf9bc1d8d/README.md), qui en établit une. Elles préfèrent UDP pour les requêtes ordinaires, mais y limitent les messages à 512 octets. Quand une réponse ne tient pas dans la taille admise, le serveur la signale comme tronquée. Le client est alors invité à recommencer avec TCP pour la recevoir en entier, au prix d’un délai supplémentaire. En 1999, l’extension EDNS(0) a permis à chaque machine d’annoncer la taille maximale des messages UDP qu’elle peut recevoir ; sa spécification a été remplacée en 2013. Les valeurs courantes se situent entre 512 et 4096 octets. Annoncer une grande taille ne garantit toutefois pas la réception : un message trop volumineux pour une liaison du réseau est découpé en fragments, que certains pare-feu bloquent. TCP n’est donc pas un simple recours facultatif. Les normes DNS actuelles exigent sa prise en charge par les logiciels, et la RFC 9210, qui s’adresse aux opérateurs, déconseille de le bloquer. Son usage restait pourtant minoritaire dans l’exemple que cite ce document : en 2014, TCP représentait une très petite part du trafic DNS reçu par les serveurs racine, situés au sommet de la hiérarchie des noms. Cette observation ne décrit ni les autres serveurs ni la situation présente. 〔4, 10〕

## Authentification des données avec DNSSEC

Recevoir une réponse au bon format ne suffit pas à prouver d’où viennent les données. Un ensemble d’extensions, DNSSEC, ajoute cette possibilité : les données d’un domaine sont accompagnées de signatures numériques, que les serveurs chargés de la résolution peuvent vérifier. La protection suppose donc deux actions distinctes, la signature du domaine et la validation de la réponse. La RFC 9364, publiée en 2023, présente DNSSEC comme la meilleure pratique actuelle pour authentifier l’origine des données DNS. Elle reconnaît aussi que son adoption restait limitée plus de 15 ans après la publication de la spécification de DNSSEC. Elle cite des estimations alors récentes selon lesquelles moins de 10 % des noms de domaine utilisés pour des sites web étaient signés, et environ un tiers seulement des requêtes adressées aux résolveurs récursifs étaient validées. Ces deux proportions ne mesurent pas la même chose et ne peuvent pas être additionnées. La situation varie selon le niveau de la hiérarchie. Toujours selon ce document, presque tous les domaines de premier niveau, c’est-à-dire ceux qui terminent les noms, comme « .fr », étaient alors signés. Cela ne signifie pas que les domaines enregistrés sous eux l’étaient également. 〔5, 3〕

## Fiche technique

- Date de publication — novembre 1987 〔1〕

## Sources

1. RFC Editor, Domain Names — Implementation and Specification · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc1035.txt — En-tête et § 1, § 3.3.12, § 3.5 et § 4.1
2. RFC Editor, Domain Names — Concepts and Facilities · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc1034.txt — En-tête et § 1, § 2.4, § 4.2.1 et § 6.2.6
3. RFC 9499: DNS Terminology · web-aed13dacdadc9f65 · 2026-12-26 · 75ee897223d10f1d067a1853656c5ea92e52b3f6a00cefc0e6b7297035b6bf52 — https://www.rfc-editor.org/rfc/rfc9499.html
4. RFC 9210: DNS Transport over TCP - Operational Requirements · web-73af252fa582c907 · 2026-12-26 · f0534be92183ed66263295245a66609a5789a595cf404695a42d4026a54474af — https://www.rfc-editor.org/rfc/rfc9210.html
5. RFC 9364: DNS Security Extensions (DNSSEC) · web-be862305dd98e4d3 · 2026-12-26 · d828334c8dba33c88ec4bb1c8c8c5a72b0764b3fc8119dbeb5e8c6f7560a5634 — https://www.rfc-editor.org/rfc/rfc9364.html
6. 4.1.3. Resource record format · web-25344d280c425e32 · 2026-12-26 · 753c07a50ad3e591c481759959e6a5eee2d8ac7e0f44cc1ce02609deb409c338 — https://freesoft.org/CIE/RFC/1035/42.htm
7. RFC 8767: Serving Stale Data to Improve DNS Resiliency · web-2005f3c7b3cafbd6 · 2026-12-26 · c89cdd459cec9cac878df3d48ece85886d0d7f7bd1c995027f283f6b108db3dd — https://www.rfc-editor.org/rfc/rfc8767.html
8. 4.1.4. Message compression · web-0d147b0f0cfa299a · 2026-12-26 · 5ff14c4f7be529da73b0bb0a54812b40bbf800eaf296f0bb081977d43878d358 — https://freesoft.org/CIE/RFC/1035/43.htm
9. RFC 9267: Common Implementation Anti-Patterns Related to Domain Name System (DNS) Resource Record (RR) Processing · web-eb1d38f41e1460b9 · 2026-12-26 · 5b8a8875c0d66d0fcc598442d9e7c101f0eb3338e4747c092190c82eed46c2fb — https://www.rfc-editor.org/rfc/rfc9267.html
10. RFC 9210: DNS Transport over TCP - Operational Requirements \| RFC Editor · web-1c345cfad8733d26 · 2026-12-26 · 9da4a4b61c1ae3b3ddfef219c2c5ff8e4fdf0c333b03b6d65241a990d5750418 — https://www.rfc-editor.org/info/rfc9210/

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 1](revisions/1/README.md)
