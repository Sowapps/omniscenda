# Entier naturel

[Catalogue](../../../../../README.md) · [Mathématiques](../../../../../navigation/mathematiques/README.md) · [Nombres](../../../../../navigation/mathematiques/nombres.md)

Les entiers naturels sont les nombres entiers qui servent à compter des objets ou à numéroter des positions. L’ensemble, noté ℕ, commence à zéro ou à un selon la convention choisie. Dans les deux cas, les entiers négatifs et les [fractions](../../../../../03/c8/c7/2b/article-03c8c72b42d682b45e7e8a4b/README.md) dont la valeur n’est pas entière en sont exclus. L’ensemble ℕ est infini. La somme et le produit de deux entiers naturels sont toujours des entiers naturels, alors que leur différence ou leur quotient ne l’est pas toujours. 〔1, 2, 3, 4〕

## Compter les objets

Une étagère vide contient zéro livre. Si l’on veut que le nombre de livres restants soit toujours un entier naturel, même lorsque l’étagère est vide, on choisit ici la convention qui inclut zéro. Il suffit alors d’ajouter un au compte chaque fois qu’on ajoute un livre. 〔1, 2〕

## Numéroter les rangs

Si l’on numérote des positions en donnant le numéro un à la première, les deux suivantes portent les numéros deux et trois. Dans chacune des deux conventions, le successeur d’un entier naturel n est n + 1. Préciser le premier entier retenu indique donc où commence la suite utilisée dans le problème. 〔1, 2〕

## Calculer sans sortir de l’ensemble

Additionner ou multiplier deux entiers naturels donne encore un entier naturel : on dit que ℕ est stable pour ces deux opérations. La soustraction et la division n’offrent pas cette garantie. Ainsi, 5 − 2 et 12/3 sont des entiers naturels, mais 3 − 5 et 3/12 n’en sont pas. Les ensembles de nombres plus vastes peuvent se comprendre comme des réponses successives à ces limites, conçues pour conserver les règles habituelles du calcul. Les entiers relatifs, qui comprennent aussi les entiers négatifs, rendent la soustraction toujours possible. Les [nombres rationnels](../../../../../46/e9/3e/58/article-46e93e58c4116f34d793b66e/README.md), c’est-à-dire les quotients de deux entiers, permettent en outre de diviser, sauf par zéro. Aucun rationnel n’a cependant un carré égal à 2, ce qui conduit à une nouvelle extension, celle des [nombres réels](../../../../../c8/2c/1b/fc/article-c82c1bfcfc57899acf0aa886/README.md). Chacun de ces ensembles contient les précédents : tout entier naturel est donc aussi un entier relatif, un rationnel et un réel. Cet enchaînement est une construction logique. Il ne décrit pas l’ordre dans lequel ces nombres sont apparus dans l’histoire. 〔4〕

## Démontrer par récurrence

Comment prouver qu’une propriété vaut pour tous les entiers, alors qu’on ne peut pas les examiner un par un ? Dans son article « Sur la nature du raisonnement mathématique », Henri Poincaré décrit la démonstration par récurrence. On établit d’abord le théorème pour n = 1. On montre ensuite que, s’il est vrai pour n − 1, il l’est aussi pour n. On conclut qu’il est vrai pour tous les entiers à partir de 1. Si l’on compte zéro parmi les entiers naturels, il faut aussi s’assurer que la propriété vaut pour lui. Les deux étapes sont indispensables. La première fournit un point de départ, la seconde fait passer d’un entier au suivant. Constater qu’une propriété est vraie pour un très grand nombre de cas ne suffit pas, car ces observations restent en nombre limité. Poincaré relie ce raisonnement à une autre propriété : dans une collection infinie d’entiers différents, il y en a toujours un plus petit que tous les autres. Il s’agit ici des entiers qui servent à compter, car la propriété serait fausse si l’on admettait tous les entiers négatifs. Poincaré voit dans la récurrence un instrument qui permet de passer du fini à l’infini, et il juge que la seule logique formelle ne peut pas franchir ce pas. Cette dernière thèse est une position philosophique ; la méthode de démonstration n’en dépend pas. 〔5〕

## Des nombres premiers sans fin

Un [nombre premier](../../../../../f2/9e/a9/c7/article-f29ea9c77041a2ea512f307b/README.md) est un entier naturel supérieur à un qui n’est divisible que par un et par lui-même. Dans les Éléments, son traité de mathématiques, le Grec Euclide démontre que les nombres premiers sont plus nombreux que toute quantité donnée de nombres premiers. Autrement dit, aucune liste finie ne peut les contenir tous. Sa preuve part de trois nombres premiers. Euclide prend le plus petit nombre divisible par chacun d’eux, puis lui ajoute un. Si le résultat est premier, il est nouveau. Sinon, il est divisible par un nombre premier. Or ce diviseur ne peut pas être l’un des trois de départ : il diviserait à la fois le nombre obtenu et celui d’avant l’ajout, donc aussi leur différence, qui vaut un. C’est impossible. Dans les deux cas, on trouve un nombre premier absent de la liste. Le même raisonnement vaut pour une liste finie de n’importe quelle longueur. Il ne dit pas que le nombre obtenu est toujours premier, mais seulement qu’il existe un nombre premier de plus. 〔6〕

## De l’unité grecque à la définition moderne

Le point de départ de la suite n’a pas toujours été discuté dans les termes actuels. Chez Euclide, un nombre est une multitude d’unités. Selon le commentaire qui accompagne l’édition en ligne de l’université Clark, il traite en général l’unité à part : les nombres proprement dits commencent alors à deux, même s’il lui arrive, rarement, de considérer un comme un nombre. Le philosophe stoïcien Chrysippe soutenait que un était bien un nombre, mais cette idée n’a pas été admise avant un certain temps. Le même commentaire souligne qu’Euclide n’énonce pas d’axiomes propres aux nombres, c’est-à-dire de règles de départ posées explicitement, et que ses successeurs ne l’ont pas fait non plus pendant plus de deux mille ans. Le mathématicien Richard Dedekind a ensuite défini les entiers naturels comme un ensemble comportant un élément particulier, un, et une [fonction](../../../../../0b/3e/fa/61/article-0b3efa61993d8635bc8f8d94/README.md) « successeur » qui associe à chaque nombre un autre nombre. Cette définition ne cherche pas à dire de quoi les nombres sont faits : elle décrit la manière dont ils s’enchaînent. Un élément de départ et un successeur ne suffisent pourtant pas, à eux seuls, à caractériser les entiers naturels : une suite qui reviendrait en boucle à son point de départ en posséderait aussi. Il faut donc y ajouter des conditions. Dedekind en a proposé en 1888, et le mathématicien italien Giuseppe Peano a publié en 1889 un système d’axiomes semblable. On le présente souvent aujourd’hui en cinq axiomes. Dans la version qui part de zéro, ils s’énoncent ainsi : – zéro est un entier naturel ; – le successeur d’un entier naturel est un entier naturel ; – zéro n’est le successeur d’aucun entier naturel ; – deux entiers naturels qui ont le même successeur sont égaux ; – si un ensemble d’entiers naturels contient zéro, ainsi que le successeur de chacun de ses éléments, il contient tous les entiers naturels. Le troisième axiome exclut la suite en boucle, car son point de départ y serait lui-même un successeur. Le quatrième empêche la suite de revenir plus loin sur l’un de ses éléments. Le dernier, appelé axiome de récurrence, garantit qu’en partant de zéro et en passant sans cesse au successeur, on n’oublie aucun entier naturel. C’est lui qui justifie la démonstration par récurrence. Dans la première version de son système, Peano partait de un et non de zéro. Il suffit de remplacer zéro par un dans ces énoncés pour obtenir l’autre convention. 〔7, 8, 9, 10〕

## La taille d’un ensemble infini

Deux ensembles ont la même taille lorsqu’on peut associer leurs éléments un à un, sans en oublier ni en utiliser un deux fois. Pour les ensembles finis, ce principe confirme l’intuition : une partie qui laisse de côté au moins un élément est toujours plus petite que le tout. Pour ℕ, il réserve une surprise. En associant chaque entier naturel à son double, on obtient une correspondance parfaite entre tous les entiers naturels et les seuls nombres pairs. Les pairs ne sont donc pas moins nombreux en ce sens, bien qu’ils ne forment qu’une partie de l’ensemble. La taille de ℕ, notée ℵ0 et lue « aleph zéro », est la plus petite des tailles infinies. On qualifie ℕ d’infini dénombrable. Le mot peut tromper, car personne ne pourrait achever de compter tous ces nombres. Il existe aussi des ensembles infinis plus grands, dits indénombrables. Tous les penseurs n’acceptent pas de traiter ℕ comme une totalité achevée. Selon l’Internet Encyclopedia of Philosophy, les finitistes reconnaissent une règle finie qui produit chaque numéral à partir du précédent, mais contestent qu’elle fasse exister un ensemble infini. Le mathématicien Brouwer, qui n’était pas finitiste, admettait lui aussi une règle permettant d’ajouter toujours de nouveaux éléments, sans admettre l’ensemble infini déjà constitué. Le désaccord porte ici sur l’existence de cet ensemble, et non sur la règle qui prolonge la suite. 〔3〕

## Fiche technique

- Plus petit entier naturel — Zéro ou un selon la convention 〔1〕

## Sources

1. Eric W. Weisstein · Natural Number · Wolfram MathWorld · Relevé documentaire du 22 décembre 2026 — https://mathworld.wolfram.com/NaturalNumber.html — Premiers paragraphes, tableau des conventions et successeur
2. OpenStax · Elementary Algebra, 1.9 The Real Numbers · Mathematics LibreTexts · Relevé documentaire du 22 décembre 2026 — https://math.libretexts.org/Bookshelves/Algebra/Elementary\_Algebra\_1e\_%28OpenStax%29/01%3A\_Foundations/1.09%3A\_The\_Real\_Numbers — Identify Rational and Irrational Numbers, Real Numbers, résumé et exercices
3. The Infinite \| Internet Encyclopedia of Philosophy · web-773c90fddc96e350 · 2026-12-26 · f6695ac8682c512d14a4c154232796fe88f39b9d9d3fc5b1fd1617713d528f41 — https://iep.utm.edu/infinite/
4. Math 1010 on-line - Numbers · web-1798cbaaf13e3834 · 2026-12-26 · 4f5b49360557b2ef2546a23f6fac920db0a0965461a9253ed8552f2aaf351348 — https://www.math.utah.edu/online/1010/numbers/
5. Sur la nature du raisonnement mathématique (Poincaré) - Wikisource · web-cd4666a12a3b317e · 2026-12-26 · 057c5cd44f86a3c1794f6b507cfa49a92d3a6834c26ebf68449227cb3e0d698e — https://fr.wikisource.org/wiki/Sur\_la\_nature\_du\_raisonnement\_math%C3%A9matique\_(Poincar%C3%A9)
6. Euclid's Elements, Book IX, Proposition 20 · web-1123e5b3607f94a9 · 2026-12-26 · 08b6118e08b0407bcc0480521dbf4b075966c180ea41d6ee04c4f8f36f30a8fd — https://mathcs.clarku.edu/\~djoyce/java/elements/bookIX/propIX20.html
7. Euclid's Elements, Book VII, Definitions 1 and 2 · web-d04ac77e31bdafe6 · 2026-12-26 · bfdceccf2d0698e7ea1a2b1e7d9dca9429bffd16b24948c43d71a2e936ac8eb6 — https://mathcs.clarku.edu/\~djoyce/elements/bookVII/defVII1.html
8. Peano's Axioms -- from Wolfram MathWorld · web-e78f75caf13aba70 · 2026-12-26 · 2bc45a4d706b84ceeb4ed4ff20c54c8d02a48b625fe38276852e565408ba90dd — https://mathworld.wolfram.com/PeanosAxioms.html
9. Peano axioms - Encyclopedia of Mathematics · web-a88a1b7b680d62f2 · 2026-12-26 · 988259268342d183ef41dd228a31fcc38921623f82e1105657923c3ba1576ac7 — https://encyclopediaofmath.org/wiki/Peano\_axioms
10. Peano axioms - Wikipedia · web-2fded5c4fb1f4c88 · 2026-12-26 · 36ec6a7fb1d2bf49bc571fbd786bfb60a945a03d1d81342928140b6d40bf639a — https://en.wikipedia.org/wiki/Peano\_axioms

## Articles liés

- [Nombre réel](../../../../../c8/2c/1b/fc/article-c82c1bfcfc57899acf0aa886/README.md)

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 1](revisions/1/README.md)
