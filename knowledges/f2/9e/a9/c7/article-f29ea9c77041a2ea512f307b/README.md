# Nombre premier

[Catalogue](../../../../../README.md) · [Mathématiques](../../../../../navigation/mathematiques/README.md) · [Nombres](../../../../../navigation/mathematiques/nombres.md)

En [arithmétique](../../../../../4c/e0/2b/82/article-4ce02b820fdebda3e23e5223/README.md), un nombre premier est un [entier naturel](../../../../../8a/9e/09/8f/article-8a9e098fd885fb4e2234c875/README.md) strictement supérieur à 1 dont les seuls diviseurs positifs sont 1 et lui-même. Il existe une infinité de nombres premiers. Leur rôle tient notamment à la multiplication : tout entier supérieur à 1 se décompose en facteurs premiers d’une seule façon, à l’ordre des facteurs près. 〔1, 2, 3〕

## Diviseurs et nombres composés

Un diviseur positif d’un entier est un entier positif qui le divise sans reste. Ainsi, 7 est premier : seuls 1 et 7 le divisent. À l’inverse, 9 est composé, car il s’écrit 3 × 3. Parmi les entiers supérieurs à 1, être composé revient à pouvoir s’écrire comme le produit de deux entiers eux-mêmes supérieurs à 1. Le seul premier pair est 2 : tout entier pair plus grand est divisible par 2 sans lui être égal. Quant à 1, il n’est ni premier ni composé : il n’a qu’un seul diviseur positif. 〔1, 2〕

## Décomposition en facteurs premiers

Dans une décomposition en facteurs premiers, un même facteur peut apparaître plusieurs fois. Par exemple, 12 s’écrit 2 × 2 × 3 : le théorème fondamental de l’arithmétique garantit qu’aucun autre choix de facteurs premiers ne donne 12, sauf à changer leur ordre. L’exclusion de 1 permet de conserver cet énoncé sans exception supplémentaire : si 1 était premier, on pourrait l’ajouter autant de fois qu’on le voudrait à un produit sans en changer la valeur. 〔1, 2〕

## La démonstration d’Euclide

Dans les Éléments, Euclide prend le plus petit multiple commun des nombres premiers donnés et lui ajoute 1. La division du nombre obtenu par chacun de ces premiers laisse un reste de 1. Si ce nombre est premier, il ne figurait pas dans la liste ; s’il est composé, aucun de ses diviseurs premiers ne figurait dans la liste non plus. Le raisonnement vaut pour toute liste finie non vide de nombres premiers : aucune liste finie ne peut donc les contenir tous. 〔3〕

## Calcul et usages

Le crible d’Ératosthène permet de lister tous les nombres premiers jusqu’à une borne fixée. On écrit les entiers de 2 à cette borne. On commence par garder 2 et barrer ses multiples plus grands que lui ; on passe ensuite au premier entier non barré qui suit et on recommence. Les nombres qui subsistent sont les nombres premiers de la liste. Un test de primalité répond à une autre question : il détermine si un entier donné est premier, sans avoir à dresser toute la liste. Les nombres premiers interviennent aussi en informatique, notamment dans certains systèmes de chiffrement, comme RSA. 〔4, 1, 2〕

## Répartition parmi les entiers

Le théorème des nombres premiers, démontré indépendamment en 1896 par Jacques Hadamard et Charles-Jean de La Vallée Poussin, décrit la répartition des nombres premiers à grande échelle. Quand x tend vers l’infini, le rapport entre le nombre de nombres premiers inférieurs ou égaux à x et la quantité x/ln(x) tend vers 1. Ici, ln(x) désigne le logarithme naturel de x. Il en découle que la proportion de nombres premiers parmi les entiers positifs jusqu’à x tend vers zéro. Cette loi de comptage ne dit pas où se trouve chaque nombre premier. L’existence d’une infinité de paires de nombres premiers séparés par deux unités reste une conjecture, dite des nombres premiers jumeaux. 〔1, 2, 5〕

## Sources

1. Nombre premier — Wikipédia · web-95d0f123ba293d9d · 2026-12-31 · 3321d3d9e23c88c233c37a01508ef35b3e22016a701855dc04c66d7f6e7f1c17 — https://fr.wikipedia.org/wiki/Nombre\_premier
2. Prime Number -- from Wolfram MathWorld · web-5d797b95734fe5fb · 2026-12-31 · 576ffff3ddb45f471589f2354bb2b78ec599f64c8908be61ce32cec9dd325c1f — https://mathworld.wolfram.com/PrimeNumber.html
3. Euclid's Elements, Book IX, Proposition 20 · web-1123e5b3607f94a9 · 2026-12-31 · 08b6118e08b0407bcc0480521dbf4b075966c180ea41d6ee04c4f8f36f30a8fd — https://mathcs.clarku.edu/\~djoyce/java/elements/bookIX/propIX20.html
4. Sieve of Eratosthenes -- from Wolfram MathWorld · web-538db33649f63b45 · 2026-12-31 · ac1c3eed1ee768e3e370632d1a0a34ef66ef380eaa8200f90f0b7cee6444bf5f — https://mathworld.wolfram.com/SieveofEratosthenes.html
5. Prime Number Theorem -- from Wolfram MathWorld · web-e4e0e5a7774fa016 · 2026-12-31 · 2339bb6ee54a4b046429e21ebd27e331db5454ad4d3f330518cd41b75e3b00b4 — https://mathworld.wolfram.com/PrimeNumberTheorem.html

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
