# RFC 3986 Syntaxe générique et résolution des URI

[Catalogue](../../../../../README.md) · [Informatique](../../../../../navigation/informatique/README.md) · [RFC](../../../../../navigation/informatique/rfc.md)

La RFC 3986 définit une grammaire commune aux identifiants de ressources uniformes, appelés URI. Elle décrit aussi comment déterminer l’URI cible d’une référence relative à partir d’un URI de base. 〔1, 2〕

## Portée de la grammaire

La syntaxe commune distingue le schéma, l’autorité, le chemin, la requête et le fragment. Cette édition remplace les RFC 1808, 2396 et 2732 et met à jour la RFC 1738 pour la syntaxe générique. Les règles propres à chaque schéma relèvent de sa spécification. 〔1, 2〕

## Résolution d’un lien relatif

Dans l’exemple de la RFC, la référence ../g appliquée à la base http://a/b/c/d;p?q donne http://a/b/g. Le segment .. fait remonter d’un niveau dans le chemin de base après retrait de son dernier segment. 〔1, 2〕

## Fiche technique

- Date de publication — janvier 2005 〔1〕

## Sources

1. RFC Editor (IETF) — Uniform Resource Identifier (URI): Generic Syntax · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc3986.txt — En-tête, résumé et §§ 1, 3 et 5
2. RFC Editor (IETF) — Uniform Resource Identifier (URI): Generic Syntax · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc3986.txt — §§ 5.2.3–5.2.4 et 5.4.1, exemple ../g

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
