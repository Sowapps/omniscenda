# Mode statistique

[Catalogue](../../../../../README.md) · [Mathématiques](../../../../../navigation/mathematiques/README.md) · [Statistiques](../../../../../navigation/mathematiques/statistiques.md)

Dans une série discrète, un mode est une valeur qui atteint l’effectif maximal, c’est-à-dire le plus grand nombre d’occurrences dans la série. Avec la moyenne et la médiane, le mode sert à situer les valeurs d’une variable. Il ne coïncide pas toujours avec elles, et une même distribution peut avoir plusieurs modes. 〔1, 2, 3〕

## Repérer les fréquences

Le mode répond à la question de la valeur la plus fréquente. Dans la série 1, 1, 2, 3, 3, les valeurs 1 et 3 apparaissent chacune deux fois et sont toutes deux des modes. La valeur centrale, 2, apparaît une seule fois. 〔1〕

## Lire un histogramme

Pour une mesure quasi continue sans valeurs répétées, on peut chercher la classe dominante dans un histogramme à classes de même largeur. La classe qui ressort dépend du découpage choisi. L’interpréter comme une valeur précise qui se répète serait trompeur. 〔1〕

## Le mode d’une loi de probabilité

Le mot s’applique aussi aux modèles théoriques, et pas seulement aux données relevées. Une loi de probabilité décrit alors comment les valeurs possibles d’une variable aléatoire se répartissent. Lorsque cette loi a une densité, c’est-à-dire une courbe dont l’aire donne les probabilités, l’Encyclopedia of Mathematics appelle mode tout point où la densité est maximale. Il s’agit de l’emplacement du sommet sur l’axe des valeurs, et non de la hauteur de la courbe. Pour une loi discrète, dont on peut ranger les valeurs possibles dans l’ordre croissant, la même encyclopédie retient un critère de voisinage : une valeur est un mode si sa probabilité est au moins égale à celle de la valeur qui la précède et à celle de la valeur qui la suit. Pris à la lettre, ce critère est plus large que celui de l’effectif maximal. Un sommet local peut le remplir même si une valeur plus éloignée est encore plus probable. Devant un énoncé qui parle de plusieurs modes, il faut donc savoir si l’auteur compte seulement les valeurs les plus élevées de toute la distribution ou chacun de ses sommets. 〔2〕

## Comparer mode, médiane et moyenne

La moyenne est la somme des valeurs divisée par leur nombre ; la médiane partage les valeurs ordonnées en deux moitiés. Quand une distribution est symétrique et n’a qu’un mode, celui-ci se confond avec la médiane et avec la moyenne, si cette dernière existe. Une distribution symétrique à deux modes se comporte autrement : ses deux modes diffèrent de la moyenne et de la médiane. L’asymétrie peut séparer les trois mesures. Le manuel Introductory Statistics d’OpenStax l’illustre avec deux petites séries. Dans la première, 4, 5, 6, 6, 6, 7, 7, 7, 7, 8, étirée vers les petites valeurs, la moyenne vaut 6,3, la médiane 6,5 et le mode 7. Dans la seconde, 6, 7, 7, 7, 7, 8, 8, 8, 9, 10, étirée vers les grandes valeurs, le mode est encore 7, mais la médiane vaut 7,5 et la moyenne 7,7. Dans ces deux cas, la moyenne s’écarte le plus du mode, du côté où la série s’étire. Cet ordre n’est pas une loi générale. Le manuel indique que la moyenne est souvent inférieure à la médiane quand la distribution s’étire vers la gauche, et souvent supérieure quand elle s’étire vers la droite. Il précise que cette relation connaît des exceptions, surtout dans les données discrètes. On ne peut donc pas déduire à coup sûr la forme d’une distribution du seul classement de ces mesures. Le mode s’applique aussi à des données qualitatives, c’est-à-dire à des catégories plutôt qu’à des nombres. Dans la liste rouge, rouge, rouge, vert, vert, jaune, violet, noir, bleu, le même manuel donne pour mode « rouge », la valeur la plus fréquente. La moyenne suppose d’additionner des nombres et la médiane de ranger les valeurs dans l’ordre : pour des catégories sans ordre, comme ces couleurs, le mode est donc la seule de ces trois mesures utilisable. 〔2, 3, 4〕

## Interpréter plusieurs sommets

Une distribution à un seul mode est dite unimodale. Avec deux modes, elle est bimodale ; le terme multimodale s’emploie lorsqu’il y en a davantage. Ce vocabulaire décrit une forme, sans en donner la cause. Deux sommets peuvent toutefois fournir une piste. En psychologie, des chercheurs examinent les distributions parce que la bimodalité résulte souvent, selon une note méthodologique intitulée « Good things peak in pairs », de deux processus à l’origine des données observées. Cette remarque concerne l’étude des processus cognitifs. Elle ne signifie pas que toute distribution à deux sommets révèle deux mécanismes ou deux groupes. Dans une telle situation, un résumé par la seule moyenne peut masquer l’essentiel : si la distribution est symétrique, la moyenne ne correspond à aucun des deux modes. Indiquer les deux modes et montrer la distribution renseigne mieux sur sa forme. 〔2, 5, 3〕

## Tester la bimodalité

Compter les sommets à l’œil ne suffit pas toujours, et des outils statistiques cherchent à évaluer si une distribution a un ou deux modes. La note « Good things peak in pairs » en examine un, le coefficient de bimodalité. Il se calcule à partir de la taille de l’échantillon, de l’asymétrie et de l’excès de kurtosis, un autre indicateur de la forme de la distribution. On le compare à 5/9, soit environ 0,555, valeur attendue pour une distribution uniforme. Un résultat supérieur oriente vers la bimodalité, un résultat inférieur vers l’unimodalité. Ce repère peut tromper. Les auteurs ont construit quatre distributions fictives de 100 valeurs chacune. L’une d’elles n’a visiblement qu’un mode, mais sa forte asymétrie fait dépasser le seuil au coefficient, qui la classe à tort comme bimodale. Son score est même plus élevé que celui d’une distribution voisine qui a clairement deux modes. L’exemple montre que l’erreur est possible ; il n’en mesure pas la fréquence dans des données réelles. Le test du dip, proposé par Hartigan et Hartigan, recherche plutôt les écarts par rapport à une forme unimodale. La note rapporte qu’une comparaison de Freeman et Dale, parue en 2013, lui était globalement favorable, tout en reconnaissant une utilité au coefficient. Aucun des deux outils n’est parfait : chacun peut manquer une vraie bimodalité ou en signaler une à tort. Les auteurs conseillent donc de les employer ensemble. Si leurs résultats divergent, ils recommandent d’examiner séparément l’asymétrie et la kurtosis, ainsi que l’allure de la distribution. 〔5〕

## Fiche technique

- Critère du mode empirique — Effectif maximal 〔1〕

## Sources

1. NIST · Measures of Location · Relevé documentaire du 22 décembre 2026 — https://www.itl.nist.gov/div898/handbook/eda/section3/eda351.htm — Mode et histogramme
2. Mode - Encyclopedia of Mathematics · web-f993e54dd52d1be5 · 2026-12-26 · 1cdfe037da7ded48d2640a3d4de26ce2b0a1e9346c2e05268cd834a9716025da — https://encyclopediaofmath.org/wiki/Mode
3. Search · web-b882b4eee3fc0a89 · 2026-12-26 · 55b73a75c39fc3137e481e64ce2676520946913303d2f4deeb00953690d22e49 — https://openstax.org/books/introductory-statistics/pages/2-6-skewness-and-the-mean-median-and-mode
4. Search · web-a9118a6daeb994a8 · 2026-12-26 · a1b91cb52819f0fa2d52fff717537fbbb3e675e840849d20248ea6f7a6820090 — https://openstax.org/books/introductory-statistics/pages/2-5-measures-of-the-center-of-the-data
5. Good things peak in pairs: a note on the bimodality coefficient · PMC3791391 · 2026-12-26 · 20cc6774f5e9e3ef76355de7966e8b6de3f68296bb57b6db11269433bd54e971 — https://pmc-oa-opendata.s3.amazonaws.com/PMC3791391.1/PMC3791391.1.xml

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 1](revisions/1/README.md)
