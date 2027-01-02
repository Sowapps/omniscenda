# Nombre rationnel

[Catalogue](../../../../../README.md) · [Mathématiques](../../../../../navigation/mathematiques/README.md) · [Nombres](../../../../../navigation/mathematiques/nombres.md)

Un nombre rationnel est un nombre qui peut s’écrire p/q, où p et q sont des entiers et q est différent de zéro. L’ensemble de ces nombres se note ℚ. Cette écriture permet d’exprimer la valeur exacte d’une part obtenue par un partage en portions égales. On peut additionner, soustraire, multiplier et diviser les nombres rationnels entre eux sans jamais sortir de ℚ, à la seule condition de ne pas diviser par zéro. Leur écriture décimale s’arrête ou finit par répéter sans fin le même groupe de chiffres, ce qui les distingue des [nombres irrationnels](../../../../../1e/1c/61/ba/article-1e1c61bada82036e0fe25ee4/README.md), comme √2, qu’aucune [fraction](../../../../../03/c8/c7/2b/article-03c8c72b42d682b45e7e8a4b/README.md) d’entiers ne peut exprimer exactement. 〔1, 2, 3, 4, 5〕

## Partager une longueur

Si l’on partage une longueur de trois [mètres](../../../../../5d/a7/65/ee/article-5da765ee39ffac074e923321/README.md) en quatre parties égales, chaque partie mesure exactement 3/4 m. Cette longueur peut aussi s’écrire 0,75 m. Le dénominateur indique ici le nombre de parties égales entre lesquelles on répartit la longueur de départ. 〔1, 2〕

## Reconnaître le même quotient

Les fractions 6/8 et 3/4 représentent le même nombre. On passe de la première à la seconde en divisant le numérateur et le dénominateur par deux. Les entiers eux-mêmes sont rationnels, puisque chacun peut s’écrire avec le dénominateur 1. Ainsi, −2 s’écrit −2/1 et zéro s’écrit 0/1. 〔1, 2〕

## Égalité et calcul des fractions

Deux fractions a/b et c/d, dont les dénominateurs ne sont pas nuls, désignent le même nombre exactement lorsque a × d = b × c. Cette règle permet de vérifier leur égalité sans les simplifier. Elle sert aussi à définir rigoureusement les rationnels : un nombre rationnel est alors l’ensemble de toutes les fractions égales entre elles, et chacune d’elles suffit à le représenter. La somme de a/b et de c/d est (a × d + b × c)/(b × d). On ramène ainsi les deux fractions à un dénominateur commun avant d’ajouter les numérateurs ; additionner séparément les numérateurs et les dénominateurs ne donne pas, en général, la somme. Le produit est plus direct : (a × c)/(b × d). Dans les deux cas, le nombre obtenu ne dépend pas de la fraction choisie pour représenter chaque rationnel. La somme, la différence et le produit de deux rationnels sont toujours rationnels. Leur quotient l’est aussi, pourvu que le diviseur ne soit pas zéro. Les entiers n’ont pas cette dernière propriété, puisque le quotient de deux entiers n’est pas toujours un entier. Les mathématiciens disent que ℚ est un corps, c’est-à-dire un ensemble où ces quatre opérations sont possibles et obéissent aux règles habituelles du calcul. C’est aussi un corps ordonné : on peut y ranger les nombres du plus petit au plus grand, d’une manière compatible avec l’addition et la multiplication. 〔6, 3〕

## Une écriture décimale finie ou périodique

Un nombre est rationnel si et seulement si son écriture décimale s’arrête ou devient périodique, c’est-à-dire répète indéfiniment le même groupe de chiffres à partir d’un certain rang. Ainsi, 1/3 s’écrit 0,333… et 3227/555 s’écrit 5,8144144144…, où le groupe 144 revient sans fin. La division posée explique cette répétition. Quand on divise par 74, par exemple, le reste ne peut prendre que 74 valeurs, de 0 à 73. Si le reste 0 apparaît, la division s’arrête. Sinon, un reste déjà rencontré finit par revenir, et les mêmes chiffres se succèdent alors dans le même ordre. Le raisonnement vaut pour tout autre diviseur entier non nul. On peut prévoir le résultat à partir de la fraction irréductible, celle dont le numérateur et le dénominateur n’ont plus de diviseur commun autre que 1. L’écriture décimale est finie si le dénominateur n’a pas d’autre facteur premier que 2 et 5 ; elle est périodique dans tous les autres cas. Une écriture finie, sauf celle de zéro, peut d’ailleurs toujours être remplacée par une écriture qui se termine par une suite infinie de 9 : 0,999… et 1 sont deux écritures du même nombre, et non deux nombres très proches. Cette distinction dépend de la base de numération. Le nombre 1/10 s’écrit simplement 0,1 en base 10, mais son écriture est périodique en base 2, celle qu’emploient les ordinateurs. La documentation du [langage Python](../../../../../e3/ca/8c/aa/article-e3ca8caa62dc0341a38c0cac/README.md) signale que, sur la majorité des machines, un tel nombre dit « à virgule flottante » est donc enregistré sous la forme d’une valeur très voisine, et non de 1/10 exactement. Le nombre reste rationnel : c’est son enregistrement avec une quantité limitée de chiffres qui est approché. 〔4, 6, 7〕

## Des longueurs sans fraction exacte

Toutes les longueurs ne s’expriment pas par un nombre rationnel. Dans un triangle rectangle dont les deux côtés de l’angle droit mesurent 1, le théorème de Pythagore donne à l’hypoténuse, le plus grand côté, la longueur √2, le nombre positif dont le carré vaut 2. Or √2 est irrationnel. La preuve classique procède par l’absurde. Supposons que √2 soit égal à une fraction irréductible m/n. En élevant au carré, on obtient m² = 2n². Le carré de m est donc pair, et m l’est aussi, car le carré d’un nombre impair est impair. On peut alors écrire m = 2k, où k est un entier, ce qui conduit à n² = 2k². Le nombre n est donc pair à son tour. Mais deux nombres pairs sont divisibles par 2 : la fraction n’était pas irréductible. L’hypothèse de départ se contredit, et aucune fraction ne convient. On peut néanmoins approcher √2, comme tout [nombre réel](../../../../../c8/2c/1b/fc/article-c82c1bfcfc57899acf0aa886/README.md), d’aussi près qu’on le souhaite par des rationnels. Les nombres réels comprennent les rationnels et les irrationnels, parmi lesquels figure aussi π. Il est parfois très difficile de savoir à quelle catégorie un nombre appartient. L’Encyclopedia of Mathematics indique ainsi qu’on ignore si la somme e + π est rationnelle, e étant un autre irrationnel célèbre, la base des [logarithmes](../../../../../fd/7f/4f/6b/article-fd7f4f6bb6a31faef00ccc0e/README.md) naturels. 〔5, 3, 6〕

## Un ensemble dense mais dénombrable

Entre deux rationnels différents, il en existe toujours un autre, et donc une infinité. Contrairement à un entier, un rationnel n’a ainsi pas de successeur immédiat. Les rationnels sont également présents aussi près que l’on veut de n’importe quel nombre réel. On dit que ℚ est dense dans l’ensemble des réels. Cela ne signifie pas qu’il le remplit : les irrationnels, comme √2, n’en font pas partie. Malgré cette abondance, on peut numéroter tous les rationnels à l’aide des [entiers naturels](../../../../../8a/9e/09/8f/article-8a9e098fd885fb4e2234c875/README.md), sans en oublier : ℚ est dit dénombrable. Pour les rationnels positifs, il suffit de classer les fractions selon la somme de leur numérateur et de leur dénominateur, puis, à somme égale, selon leur numérateur. Chaque somme ne correspond qu’à un nombre fini de fractions, si bien que chacune finit par avoir son tour. On écarte enfin les fractions qui ne sont pas irréductibles, afin de ne compter chaque nombre qu’une fois. Cette liste ne suit pas l’ordre de grandeur des nombres. L’ensemble ℚ entier, avec zéro et les nombres négatifs, est lui aussi dénombrable. L’ensemble des réels, lui, ne peut pas être numéroté de cette façon. En ce sens précis, presque tous les réels sont irrationnels, même si les rationnels sont en nombre infini et présents partout sur la droite numérique. 〔3, 6〕

## Des fractions égyptiennes aux rapports d’Euclide

L’usage des fractions est bien plus ancien que la définition actuelle des rationnels. Le papyrus Rhind, texte mathématique égyptien écrit par le scribe Ahmès entre 1650 et 1550 avant notre ère environ, contient une table consacrée aux nombres de la forme 2/n. Chacun y est décomposé en une somme de fractions unitaires différentes, c’est-à-dire de fractions de numérateur 1. Une telle table était utile aux multiplications et aux divisions comportant des fractions, car les méthodes égyptiennes reposaient notamment sur des doublements. La façon dont les décompositions ont été choisies reste discutée. Les Éléments d’Euclide, mathématicien grec de l’[Antiquité](../../../../../e1/ff/33/eb/article-e1ff33ebe87fcc290724caca/README.md), abordent la question par la [géométrie](../../../../../18/45/6b/04/article-18456b04e39c2a2365570966/README.md). Deux grandeurs de même nature, par exemple deux longueurs, y sont dites commensurables lorsqu’une même grandeur est contenue un nombre entier de fois dans chacune. La proposition 5 du livre X démontre que de telles grandeurs ont entre elles le rapport d’un nombre à un nombre, c’est-à-dire d’un entier à un entier ; la proposition 6 établit la réciproque. En langage moderne, ce rapport est un nombre rationnel. Le vocabulaire peut tromper. Selon le commentaire de David Joyce, éditeur en ligne du texte, Euclide emploie pour les lignes un mot traduit par « rationnel » dans un sens plus large que le nôtre. Il l’applique même à la diagonale d’un carré dont le côté sert de référence, alors que le rapport de cette diagonale au côté est, pour nous, un nombre irrationnel. 〔8, 9, 10, 11, 5〕

## Fiche technique

- Écriture fractionnaire — Quotient de deux entiers dont le dénominateur est non nul 〔1〕

## Sources

1. Eric W. Weisstein · Rational Number · Wolfram MathWorld · Relevé documentaire du 22 décembre 2026 — https://mathworld.wolfram.com/RationalNumber.html — Définition initiale par les quotients
2. OpenStax · Elementary Algebra, 1.9 The Real Numbers · Mathematics LibreTexts · Relevé documentaire du 22 décembre 2026 — https://math.libretexts.org/Bookshelves/Algebra/Elementary\_Algebra\_1e\_%28OpenStax%29/01%3A\_Foundations/1.09%3A\_The\_Real\_Numbers — Identify Rational and Irrational Numbers, Real Numbers, résumé et exercices
3. Rational number - Wikipedia · web-5a750e39913f919f · 2026-12-26 · e4fcdb44b887707bccab5a59646dea908e0d029b2cf56abfa2e87b6a50a06111 — https://en.wikipedia.org/wiki/Rational\_number
4. Repeating decimal - Wikipedia · web-9d08e5fcded5419a · 2026-12-26 · 64be6a1af7021b90f40736a32127a516da92b317df3ba97902ceca7053d7fe91 — https://en.wikipedia.org/wiki/Repeating\_decimal
5. Square Root of Two is Irrational · web-1051ed1411832bbd · 2026-12-26 · e8e1a8d51ba04368033899c6fc3c71530e210577f695d2e39cc117d24ae8f010 — https://math.hmc.edu/funfacts/square-root-of-two-is-irrational/
6. Rational number - Encyclopedia of Mathematics · web-c9f9782e47608f2e · 2026-12-26 · 928f1c3719bdb04a3fcdb372003154bf31c819625d46bea22bb87c541a42a786 — https://encyclopediaofmath.org/wiki/Rational\_number
7. 15. Arithmétique en nombres à virgule flottante : problèmes et limites — Documentation Python 3.11.18 · web-8e5f46f6047982b7 · 2026-12-26 · a21f85119a7ac3c9c2ae6b576b264474e50402ef4116e3540c49dc6406a90f41 — https://docs.python.org/fr/3.11/tutorial/floatingpoint.html
8. Rhind Mathematical Papyrus 2/n table - Wikipedia · web-b75131f8a9cff4a9 · 2026-12-26 · 46eee29e078ebd3e0729318980363bb8ce8af74c5f0b95da874801dbbeb718e2 — https://en.wikipedia.org/wiki/Rhind\_Mathematical\_Papyrus\_2/n\_table
9. History of Mathematics: Recto table · web-6d439131034f05cb · 2026-12-26 · 8cb1c11c6776dc30edb137a9d24590a0b691bc530729ae35fdbd630a44ce9040 — https://mathcs.clarku.edu/\~djoyce/ma105/2byn.html
10. Euclid's Elements, Book X, Proposition 5 · web-c80c13ca9b289ab5 · 2026-12-26 · 9c4eef3a2c7206e5a1d1209c5ba049a21b9ae3c328ee1a7db119415b426d07ae — https://mathcs.clarku.edu/\~djoyce/elements/bookX/propX5.html
11. Euclid's Elements, Book X, Definitions I · web-91c4f8f238839254 · 2026-12-26 · 251127965f1a0da9637f7763d937f3a2247e82252c942441bbb4850cf7d1fb73 — https://mathcs.clarku.edu/\~djoyce/elements/bookX/defX.I.html

## Articles liés

- [Nombre réel](../../../../../c8/2c/1b/fc/article-c82c1bfcfc57899acf0aa886/README.md)

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 1](revisions/1/README.md)
