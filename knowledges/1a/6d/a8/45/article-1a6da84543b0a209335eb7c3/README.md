# Suite de Fibonacci

[Catalogue](../../../../../README.md) · [Mathématiques](../../../../../navigation/mathematiques/README.md) · [Nombres](../../../../../navigation/mathematiques/nombres.md)

La suite de Fibonacci est une suite infinie d’entiers qui commence par 0 et 1. Chaque terme suivant est la somme des deux précédents. Les premiers termes sont 0, 1, 1, 2, 3, 5, 8 et 13. 〔1〕

## Termes initiaux et récurrence

On note Fₙ le terme de rang n, en commençant la numérotation à 0. La définition s’écrit F₀ = 0, F₁ = 1 et Fₙ₊₂ = Fₙ₊₁ + Fₙ pour tout entier n ≥ 0. C’est une récurrence d’ordre deux : pour poursuivre la suite, il suffit de connaître les valeurs aux deux rangs précédents. La règle d’addition ne fixe pas à elle seule les premiers termes ; ce sont les valeurs initiales qui déterminent quelle suite on obtient. 〔1〕

## Croissance et nombre d’or

La formule de Binet permet d’obtenir un terme à partir de son rang, sans calculer d’abord tous les termes précédents. Elle s’écrit Fₙ = (φⁿ − ψⁿ)/√5, où φ = (1 + √5)/2 est le nombre d’or et ψ = (1 − √5)/2. Comme φ est supérieur à l’unité et que ψ est compris entre −1 et 0, la puissance de φ gouverne la croissance des termes, tandis que celle de ψ tend vers zéro. Le quotient d’un terme par le précédent, lorsque celui-ci n’est pas nul, se rapproche ainsi du nombre d’or à mesure que le rang augmente. 〔2, 3〕

## Construction géométrique

On peut représenter les termes positifs de la suite par les longueurs des côtés de carrés assemblés en [rectangle](../../../../../6a/90/db/1a/article-6a90db1ad56111a67a3a5807/README.md). On commence par deux carrés de même taille, puis on ajoute à chaque étape un carré dont le côté a la longueur du grand côté du rectangle obtenu jusque-là. Des quarts de [cercle](../../../../../84/55/74/40/article-845574402774fe14f82c4733/README.md) tracés dans les carrés se raccordent pour former la spirale de Fibonacci. Celle-ci approche la spirale d’or sans se confondre avec elle : sa courbure est constante sur chaque arc et change quand deux arcs de rayons différents se rejoignent. Les deux premiers arcs ont le même rayon, si bien que leur raccord ne présente pas de saut de courbure. La courbure de la spirale d’or, elle, varie continûment. 〔3〕

## Disposition des fleurs

La phyllotaxie étudie la disposition des organes végétaux. Dans un capitule de gerbera, c’est-à-dire un ensemble de petites fleurs serrées sur un même support, ces fleurs peuvent dessiner deux familles de spirales qui s’enroulent en sens opposés. Une étude publiée en 2022 dans le Journal of Experimental Botany décrit chez le gerbera hybride (Gerbera hybrida) 34 spirales dans un sens et 55 dans l’autre, deux termes consécutifs de la suite. Ce motif n’est pas universel : des dispositions qui ne suivent pas la suite sont aussi connues chez les plantes terrestres. 〔4, 5〕

## Sources

1. On a problem of Pillai with Fibonacci numbers and powers of 3 · PMC7319295 · 2026-12-30 · 21bbe790cbb1bc9692bab420f7fce0a5877619d06d8edd823be39282ea38684b — https://pmc-oa-opendata.s3.amazonaws.com/PMC7319295.1/PMC7319295.1.xml
2. On a variant of Pillai’s problem involving S-units and Fibonacci numbers · PMC9287265 · 2026-12-30 · 263bc6950f1921d69b6042291c7925d9e1cfb3fffb2ceb25b9aecec8c2536346 — https://pmc-oa-opendata.s3.amazonaws.com/PMC9287265.1/PMC9287265.1.xml
3. Golden spiral or Fibonacci spiral: Which is more beautiful and why? · PMC11005508 · 2026-12-30 · da4fd955e78a53f827a9c9b2b20bdc37fabe328e337c5ae746e78b01112169b9 — https://pmc-oa-opendata.s3.amazonaws.com/PMC11005508.1/PMC11005508.1.xml
4. Phyllotaxis without symmetry: what can we learn from flower heads? · PMC9162182 · 2026-12-30 · 17b0569b447c1d10b8ea73c05219e11dbef3b065f7b225c225811a7720e50625 — https://pmc-oa-opendata.s3.amazonaws.com/PMC9162182.1/PMC9162182.1.xml
5. Evolutionary origins of Fibonacci phyllotaxis in land plants · PMC10955312 · 2026-12-30 · 87326a80142134e2ad4cdce081c1cd24d33b37404a2ff96bf41a47376f8bc959 — https://pmc-oa-opendata.s3.amazonaws.com/PMC10955312.1/PMC10955312.1.xml

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
