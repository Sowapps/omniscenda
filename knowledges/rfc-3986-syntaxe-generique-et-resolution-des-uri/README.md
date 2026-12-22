# RFC 3986 Syntaxe générique et résolution des URI

La RFC 3986 définit une grammaire commune aux identifiants de ressources uniformes, appelés URI. Elle décrit aussi comment déterminer l’URI cible d’une référence relative à partir d’un URI de base.

## Portée de la grammaire

La syntaxe commune distingue le schéma, l’autorité, le chemin, la requête et le fragment. Cette édition remplace les RFC 1808, 2396 et 2732 et met à jour la RFC 1738 pour la syntaxe générique. Les règles propres à chaque schéma relèvent de sa spécification.

## Résolution d’un lien relatif

Dans l’exemple de la RFC, la référence ../g appliquée à la base http://a/b/c/d;p?q donne http://a/b/g. Le segment .. fait remonter d’un niveau dans le chemin de base après retrait de son dernier segment.
