# RFC 1035 — Formats des messages et des enregistrements DNS

[Catalogue](../../../../../README.md) · [Informatique](../../../../../navigation/informatique/README.md) · [RFC](../../../../../navigation/informatique/rfc.md)

La RFC 1035 décrit les formats et les échanges du système de noms de domaine. Elle précise comment les requêtes, les réponses et les enregistrements sont représentés, en complément des concepts exposés dans la RFC 1034. 〔1, 2〕

## Composition d’un message DNS

Un en-tête indique notamment si le message est une requête ou une réponse. La section de question identifie le nom, le type et la classe recherchés, tandis que les sections de réponse, d’autorité et d’informations supplémentaires contiennent des enregistrements de ressources lorsqu’elles sont remplies. 〔1, 2〕

## Recherche d’un nom à partir d’une adresse

Le domaine IN-ADDR.ARPA permet d’associer une adresse IPv4 à un nom d’hôte au moyen d’un enregistrement PTR. Pour l’adresse 10.2.0.52, l’exemple de la RFC montre que la recherche porte sur 52.0.2.10.IN-ADDR.ARPA, où les quatre octets de l’adresse apparaissent dans l’ordre inverse. 〔1, 2〕

## Fiche technique

- Date de publication — novembre 1987 〔1〕

## Sources

1. RFC Editor, Domain Names — Implementation and Specification · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc1035.txt — En-tête et § 1, § 3.3.12, § 3.5 et § 4.1
2. RFC Editor, Domain Names — Concepts and Facilities · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc1034.txt — En-tête et § 1, § 2.4, § 4.2.1 et § 6.2.6

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
