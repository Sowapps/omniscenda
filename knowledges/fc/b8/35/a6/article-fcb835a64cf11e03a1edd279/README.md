# SVG

[Catalogue](../../../../../README.md) · [Informatique](../../../../../navigation/informatique/README.md) · [Formats](../../../../../navigation/informatique/formats.md)

SVG utilise le langage de balisage [XML](../../../../../1d/45/73/00/article-1d457300c940afb3bdbdc407/README.md) pour décrire des graphiques en deux dimensions. Une même composition peut réunir des formes vectorielles, du texte et des images matricielles incorporées. Le sigle signifie Scalable Vector Graphics, soit « graphiques vectoriels redimensionnables ». Ce format a été adopté en 2001 comme recommandation du [World Wide Web Consortium](../../../../../98/ca/de/58/article-98cade58155cd017710310bf/README.md) (W3C), l’organisation qui élabore des normes pour le [Web](../../../../../ff/ba/b4/fd/article-ffbab4fdc5c21d34b15fc5a1/README.md), et peut servir à des dessins fixes comme à des documents animés ou interactifs. 〔1, 2, 3, 4〕

## Géométrie et styles

Les formes vectorielles sont définies par leur [géométrie](../../../../../18/45/6b/04/article-18456b04e39c2a2365570966/README.md). Le dessin peut ainsi être recalculé à différentes échelles à partir de la même description. Des styles peuvent définir l’apparence des éléments de la composition. 〔1〕

## Résolution des images incorporées

Une image matricielle conserve sa propre grille de pixels dans le document SVG. À l’agrandissement, cette partie du dessin reste limitée par la résolution de l’image incorporée. 〔1〕

## Un dessin écrit en texte

XML est un langage fondé sur du texte, dans lequel des balises nomment les éléments d’un document. Un dessin SVG peut donc être lu et modifié comme un texte. Dans un article de la revue Internet Archaeology mis à jour en 2006, Wright prend l’exemple d’un [cercle](../../../../../84/55/74/40/article-845574402774fe14f82c4733/README.md) : une balise indique la forme, et des valeurs précisent son rayon et son contour. Si l’on remplace un rayon de 50 par un rayon de 100, le cercle s’agrandit et garde ses autres caractéristiques. Le format sait aussi décrire des tracés plus complexes, notamment des [courbes de Bézier](../../../../../cb/e3/c3/2e/article-cbe3c32e7e60f30c04382206/README.md), c’est-à-dire des courbes définies mathématiquement par quelques points. Les coordonnées de ces tracés sont notées sous une forme abrégée. Selon l’historique publié par le groupe de travail SVG du W3C, des essais sur des fichiers simples avaient montré que cette notation réduisait nettement leur taille, même après compression. Ce résultat concerne l’écriture des tracés : il ne permet pas de conclure qu’un fichier SVG est toujours plus léger qu’une image en pixels. Le dessin vectoriel ne convient pas à tout. Wright considère les images matricielles, faites de pixels, comme le format le plus approprié pour les photographies. 〔3, 5〕

## Naissance du format

Le besoin d’un format vectoriel pour le Web est apparu tôt. En 1996, Chris Lilley, du W3C, a rédigé un document sur les exigences générales auxquelles il devrait répondre. En 1998, six propositions concurrentes ont été soumises au W3C, qui a alors créé un groupe de travail. Parmi elles figuraient PGML, présenté par Adobe et d’autres sociétés, et VML, issu de Microsoft. Les récits divergent sur la suite. Pour Wright, dans Internet Archaeology, le groupe a choisi de fusionner PGML et VML. L’historique du groupe de travail affirme au contraire qu’un nouveau langage a été conçu, en tirant des leçons de toutes les propositions sans en développer aucune. Il reconnaît toutefois des influences précises : le système de coordonnées doit beaucoup à PGML, et l’écriture compacte des tracés s’inspire de VML. Le W3C a annoncé la publication de SVG 1.0 comme recommandation le 5 septembre 2001. L’affichage direct par les navigateurs n’a pas été immédiat partout. Adobe a diffusé une visionneuse, puis plusieurs navigateurs, dont Opera, Firefox et Safari, ont pris le format en charge eux-mêmes. Microsoft a annoncé en 2009 qu’Internet Explorer 9 ferait de même. 〔5, 3, 2〕

## Versions de la norme

Une recommandation du W3C est une spécification jugée stable, examinée par les membres de l’organisation, qui sont favorables à sa large adoption. Après SVG 1.0, la version 1.1 a connu une seconde édition, devenue recommandation le 16 août 2011. Celle-ci intègre des corrections et rend le texte plus clair. SVG 2 s’appuie sur cette seconde édition et cherche à améliorer la précision et la facilité d’emploi du langage. Une « recommandation candidate » en a été publiée en octobre 2018. Ce stade précède la recommandation : le document pouvait encore être modifié ou remplacé. La charte du groupe de travail cite ensuite une version d’octobre 2026, sans fixer de date d’achèvement. Pour dépasser le stade de candidate, chaque fonction doit en principe exister dans au moins deux logiciels développés indépendamment et donnant des résultats compatibles, ce que des tests publics doivent permettre de vérifier. La charte précise que l’avancement de SVG 2 dépend aussi d’une participation accrue au groupe. La présence d’une fonction dans SVG 2 ne garantit donc pas que tous les logiciels la reconnaissent. 〔2, 6, 7, 4〕

## Animation, scripts et sécurité

Un document SVG peut contenir des animations décrites directement par des balises, dites déclaratives. Il peut aussi contenir des scripts, de petits programmes qui modifient le dessin ou réagissent aux actions de l’utilisateur. Le même fichier ne se comporte donc pas de la même façon selon la manière dont il est affiché. Lorsqu’une page Web l’insère comme une simple image, avec l’élément [HTML](../../../../../fb/a7/32/14/article-fba73214e60ba237adbf99cd/README.md) « img », la spécification de SVG prévoit un mode restreint. Les scripts, l’interactivité et l’accès à des fichiers externes y sont désactivés, tandis que les animations déclaratives peuvent rester actives. Il s’agit du comportement demandé aux logiciels, non d’un constat sur chacun d’eux. Le risque est différent quand le fichier est ouvert directement dans un navigateur ou intégré à une page sans isolement : ses scripts peuvent alors s’exécuter. Cloudflare, une entreprise qui vend des services de sécurité, décrit des campagnes d’hameçonnage, c’est-à-dire des tentatives de vol d’informations par tromperie, qui exploitent cette possibilité. Des fichiers SVG joints à des courriels y redirigent la victime vers un site frauduleux ou contiennent eux-mêmes une fausse page. Ces observations proviennent de sa propre surveillance et ne mesurent pas la part des fichiers SVG malveillants. Elles montrent qu’un fichier SVG reçu d’un inconnu ne doit pas être tenu pour inoffensif du seul fait qu’il ressemble à une image. 〔4, 8, 9〕

## Texte et accessibilité

Lors de la publication de SVG 1.0, en 2001, le W3C soulignait que le texte contenu dans un graphique, par exemple dans un logo ou un schéma, pouvait être recherché, indexé et affiché en plusieurs langues. Il y voyait un avantage pour l’accessibilité, c’est-à-dire pour l’usage du Web par des personnes handicapées, et pour l’internationalisation. Les formes elles-mêmes peuvent recevoir une courte description grâce à l’élément « title ». D’après la documentation MDN, consacrée aux techniques du Web, cette description n’est pas dessinée avec le graphique, mais les navigateurs l’affichent généralement dans une infobulle. Si un texte déjà visible décrit l’élément, MDN recommande plutôt d’y renvoyer au moyen de l’attribut « aria-labelledby ». Ces moyens ne rendent pas un dessin accessible à eux seuls : encore faut-il que son auteur les emploie et que la description soit utile. 〔2, 10〕

## Fiche technique

- Langage de balisage utilisé par SVG — XML 〔1〕

## Sources

1. W3C · About SVG · Relevé documentaire du 21 décembre 2026 — https://www.w3.org/Graphics/SVG/About — 2d Graphics in XML
2. World Wide Web Consortium Issues Scalable Vector Graphics (SVG) 1.0 as a Recommendation \| 2001 \| Press releases \| W3C · web-4a9c8cb07522a98b · 2026-12-26 · 85301d4d82b98872ff2c9f7c51b152a0d0ac1e66b590279cd9adff44f4ad7df9 — https://www.w3.org/press-releases/2001/svg1/
3. Internet Archaeol. 20. Wright. Scalable Vector Graphics (SVG) and Archaeology · web-cd7e17149b23213e · 2026-12-26 · 01cce20a07428574a9fef287476fd35567f1845b55ced322362e73e3ad440ac0 — https://intarch.ac.uk/journal/issue20/1/3.2.html
4. Scalable Vector Graphics (SVG) Working Group Charter · web-11b720378246a9eb · 2026-12-26 · e4afe03fe2a20e13c2602627fdd9bf83465cdf9fe8f43fd2458d0d6e49179757 — https://www.w3.org/2026/11/svgwg-charter.html
5. Secret Origin of SVG - SVG · web-83becada02abdc13 · 2026-12-26 · 273e142280f9f847536cc82b947e0f5217128e4e1485aba896223bd1086633f4 — https://www.w3.org/Graphics/SVG/WG/wiki/Secret\_Origin\_of\_SVG
6. Scalable Vector Graphics (SVG) 1.1 (Second Edition) · web-e0d50dd6b04ca275 · 2026-12-26 · c558313b7129c2c6b75aacd282cc28a6c3e2f61d36b7fdd8cb02452330e1f1a9 — https://www.w3.org/TR/2011/REC-SVG11-20110816/
7. Scalable Vector Graphics (SVG) 2 · web-d411ff93ef2808f0 · 2026-12-26 · 462109d31d230c4345071b99a70ac06253453551f92409f2eddc64d49f00bca9 — https://www.w3.org/TR/2018/CR-SVG2-20181004/
8. Conformance Criteria — SVG 2 · web-b89279521eead0d2 · 2026-12-26 · d320f04b3ec9cfc531f82b641ab23ef245595c10f463c1a3968bf4c1ca61f687 — https://www.w3.org/TR/SVG/conform.html
9. SVGs: the hacker’s canvas \| Cloudflare · web-b3196e28f270938f · 2026-12-26 · c6a53ee59e910b16663ab4007b966f5cde35173951225adecea50b7cd67080ed — https://www.cloudflare.com/cloudforce-one/research/svgs-the-hackers-canvas/
10. &lt;title&gt; — the SVG accessible name element - SVG \| MDN · web-175906f04d33a036 · 2026-12-26 · 122a14e49c5222bdce12daab76d861f65d6b1109368999cf5caf843a31a0f76c — https://developer.mozilla.org/en-US/docs/Web/SVG/Reference/Element/title

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 1](revisions/1/README.md)
