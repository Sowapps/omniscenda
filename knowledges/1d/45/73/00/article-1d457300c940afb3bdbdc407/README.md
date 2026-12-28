# XML

[Catalogue](../../../../../README.md) · [Informatique](../../../../../navigation/informatique/README.md) · [Formats](../../../../../navigation/informatique/formats.md)

XML représente le contenu d’un document au moyen d’éléments délimités par des balises. Un document XML bien formé possède exactement un élément racine. Le sigle XML signifie « Extensible Markup Language », ou « langage de balisage extensible ». Dérivé de SGML, un langage de balisage plus général, XML a été conçu pour faciliter le traitement et l’échange de documents sur le [Web](../../../../../ff/ba/b4/fd/article-ffbab4fdc5c21d34b15fc5a1/README.md). Le [World Wide Web Consortium](../../../../../98/ca/de/58/article-98cade58155cd017710310bf/README.md) (W3C), organisme qui publie des spécifications pour le Web, en a fait une recommandation en 1998. XML sert aussi bien à transporter des données entre logiciels qu’à structurer des textes destinés à des lecteurs. 〔1, 2, 9, 10〕

## Contenu et balises

Un élément peut contenir du texte et des éléments enfants. Quand il possède une balise ouvrante et une balise fermante, leurs noms doivent correspondre. Un élément vide peut s’écrire sous forme abrégée, avec une barre oblique avant le chevron fermant. 〔1〕

## Imbrication et validité

Un élément enfant doit se fermer avant l’élément qui le contient. La bonne formation ne suffit pas à garantir la conformité à une définition de type de document. 〔1〕

## Attributs et encodage

Un élément peut porter des attributs : chacun associe un nom à une valeur. Dans la balise, cette valeur est délimitée par des guillemets simples ou doubles. L’ordre des attributs dans la balise n’a pas de signification. L’encodage, qui détermine comment les caractères sont représentés dans le fichier, peut être indiqué dans une déclaration. Sauf indication fournie par le protocole de transport, si le document ne comporte ni déclaration d’encodage ni marque d’ordre des octets en tête, l’encodage attendu est [UTF-8](../../../../../3a/30/e7/b0/article-3a30e7b01697bff36a735c69/README.md). 〔2〕

## Vocabulaires et schémas

XML ne fixe pas de liste universelle de noms d’éléments : chaque format fondé sur XML peut définir un vocabulaire adapté à son usage. Lorsqu’un document combine plusieurs vocabulaires, les espaces de noms XML permettent de distinguer des éléments ou des attributs de même nom en les rattachant à des espaces distincts. Pour vérifier qu’un document respecte les règles d’un format, on peut employer un schéma XSD, qui décrit sa structure et peut aussi imposer des types de valeurs, par exemple une date ou un nombre entier. Un analyseur XML peut reconnaître la structure du document sans pour autant savoir ce que les éléments représentent pour l’application. 〔3, 4, 5, 6〕

## Publication et échange

Dans les fichiers de PubMed Central au format JATS, un format de balisage d’articles scientifiques, JATSdecoder peut extraire séparément les [métadonnées](../../../../../a2/54/44/5d/article-a254445d87e5bbb2d5f752b0/README.md) (par exemple le titre), le résumé et le corps du texte, à condition que ces informations soient présentes et balisées de façon exploitable. Le modèle JATS pour la publication autorise notamment un article sans corps de texte. Dans le corpus de PubMed Central analysé dans l’étude sur JATSdecoder, l’outil extrait le texte par section, sans distinguer les sections des sous-sections, car leur balisage n’est pas uniforme. Dans un autre domaine, le format phyloXML sert à stocker et à transmettre des arbres évolutifs avec des données associées, comme la longueur des branches ou les noms des taxons, c’est-à-dire des groupes d’organismes. 〔7, 8, 5〕

## Origine et versions

SGML, normalisé au niveau international en 1986, permettait déjà de définir des jeux de balises lisibles par des humains et des machines. En 1996, Jon Bosak, de l’entreprise Sun Microsystems, releva le défi lancé par Dan Connolly, du W3C : en tirer une forme adaptée au Web. Un premier document de travail parut le 14 novembre 1996 et la recommandation XML 1.0 le 10 février 1998. Dans son communiqué de 1998, le W3C présente XML comme un sous-ensemble de SGML, plus facile à comprendre et à mettre en œuvre, mais toujours indépendant des fournisseurs de logiciels. La spécification a ensuite été corrigée par éditions successives, sans changer de numéro de version. La plus récente que mentionne l’historique du W3C, la cinquième, date du 26 novembre 2008. Il existe aussi une version XML 1.1, qui admet notamment davantage de caractères dans les noms de balises que les règles d’origine de XML 1.0. Le guide Effective XML, dont la page diffusée par ibiblio ne porte pas de date, conseille de rester à XML 1.0, sauf pour écrire les noms de balises ou d’attributs dans quelques langues que les règles d’origine ne couvraient pas, comme le mongol ou l’amharique. Le contenu du document, lui, peut être rédigé dans ces langues sans recourir à XML 1.1. Le guide explique que beaucoup d’outils conçus pour XML 1.0 rejettent les documents XML 1.1. Cet avis reflète la situation au moment de sa rédaction. La cinquième édition de XML 1.0 a en effet assoupli les règles sur ces noms : selon le W3C, elle apporte ainsi le principal avantage pratique qui, jusque-là, imposait de passer à XML 1.1. 〔11, 9, 12, 13, 14〕

## Lecture par les programmes

Pour exploiter un document XML, un logiciel passe généralement par un analyseur, le composant qui lit les balises et en restitue la structure. Le tutoriel [Java](../../../../../0c/5c/a2/83/article-0c5ca2836c8c474d83f82bf2/README.md) d’Oracle distingue plusieurs façons de procéder. Avec le modèle [DOM](../../../../../fd/03/f2/a1/article-fd03f2a1084fb5d7f1dbf4d8/README.md), l’analyseur construit en mémoire un arbre qui représente tout le document. Le programme peut le parcourir et le modifier, ce qui convient par exemple à un éditeur interactif. Avec l’interface SAX, l’analyseur signale au programme chaque balise ou portion de texte à mesure qu’il la rencontre. Il ne construit pas d’arbre et demande donc beaucoup moins de mémoire, mais le programme ne peut pas revenir en arrière. SAX convient surtout quand le traitement d’un élément ne dépend pas de ceux qui le précèdent. Une troisième approche, illustrée en Java par StAX, avance aussi dans un seul sens, mais c’est le programme qui demande l’élément suivant quand il en a besoin. Il lui est ainsi plus facile de traiter différemment les diverses parties du document. Le choix dépend donc de la taille du fichier et de l’opération voulue : modifier la structure ou simplement lire les données. 〔15〕

## Usages et présentation

La Bibliothèque du Congrès des États-Unis répartit les documents XML en deux grandes catégories. Les uns sont centrés sur les données : commandes commerciales, dossiers de patients, entrées d’annuaire ou métadonnées, c’est-à-dire des informations qui décrivent d’autres contenus. Les autres sont centrés sur le texte : livres divisés en chapitres, manuels d’utilisation ou fils d’actualité. XML sert aussi de base à des formats spécialisés, comme [SVG](../../../../../fc/b8/35/a6/article-fcb835a64cf11e03a1edd279/README.md) pour les images vectorielles, décrites par des formes plutôt que par des points, ou VoiceXML pour les applications vocales. Les balises d’un vocabulaire XML indiquent la structure du contenu, pas nécessairement son apparence. Pour l’afficher sur le Web, on peut lui associer une feuille de style, écrite par exemple en [CSS](../../../../../77/f3/56/d2/article-77f356d21011ed66427eda33/README.md), qui en règle la présentation. Le langage XSLT permet, lui, de transformer un contenu XML, et XQuery d’interroger des bases de données XML. Ces langages font l’objet de spécifications distinctes : ils complètent XML sans en faire partie. 〔10, 11〕

## Traitement des gros fichiers

La taille des fichiers peut devenir un obstacle. Une étude publiée en 2015 dans PLoS ONE l’illustre en spectrométrie de masse, une technique d’analyse chimique employée ici pour étudier les [protéines](../../../../../72/5f/4b/42/article-725f4b428c55c3520ec52d19/README.md). Les formats XML de ce domaine, comme mzML, offrent un moyen ouvert et normalisé d’échanger les mesures, mais leurs fichiers peuvent atteindre des dizaines de gigaoctets. Le logiciel OpenMS chargeait auparavant toutes les données en mémoire : un fichier de 50 Go exigeait au moins 50 Go de mémoire. Les auteurs, qui ont eux-mêmes développé la solution décrite, ont ajouté à OpenMS une lecture au fil du fichier et un index donnant accès directement à une mesure. Pour des accès très fréquents, ils proposent aussi une copie binaire, plus rapide à relire. Ils la recommandent seulement comme fichier intermédiaire, et non pour la conservation à long terme, car elle risque de ne pas être utilisable sur tous les types de [processeurs](../../../../../fc/33/e9/bd/article-fc33e9bd8154afd9e9f6472e/README.md). Ces résultats concernent des mesures scientifiques très volumineuses, et non l’ensemble des usages de XML. Ils ne permettent pas de dire si XML est plus lent ou plus encombrant que [JSON](../../../../../ee/d6/d8/29/article-eed6d82935c6a9afe5e593e9/README.md), un autre format textuel d’échange de données. 〔16〕

## Risques de sécurité

Un document XML peut faire appel à des entités, des noms que l’analyseur remplace par un contenu. Ce contenu peut être externe, c’est-à-dire situé hors du document. Si un logiciel accepte un fichier d’origine douteuse et va chercher les entités externes qu’il désigne, un attaquant peut en tirer parti. Selon OWASP, une organisation consacrée à la sécurité des applications, cette attaque, appelée injection d’entité externe ou XXE, peut révéler des fichiers locaux, amener le serveur à émettre des requêtes à la place de l’attaquant ou épuiser ses ressources. Même sans contenu externe, le remplacement d’entités peut produire un volume de données excessif et bloquer le service. Le guide d’OWASP recommande de désactiver, chaque fois que possible, les définitions de type de document (DTD), où les entités sont déclarées. Si l’application en a besoin, il conseille de bloquer les entités et les DTD externes et de limiter le remplacement des entités. Les réglages par défaut varient d’un analyseur à l’autre : le danger dépend donc du logiciel et de sa configuration, et pas seulement du document reçu. Bloquer les entités externes ne protège pas non plus contre toutes les attaques par saturation. 〔17〕

## Fiche technique

- Éléments racines d’un document XML bien formé — 1 〔1〕

## Sources

1. W3C · Extensible Markup Language 1.0 · Relevé documentaire du 21 décembre 2026 — https://www.w3.org/TR/xml/ — Fifth Edition, sections 2.1, 2.8 and 3
2. Extensible Markup Language (XML) 1.0 (Fifth Edition) · web-87eecebcfdad7bea · 2026-12-26 · f58a4b9e1e5b8bac13fb55c4e5c7c8c5e2c176aa45ee68e2f1ab2498511927ec — https://www.w3.org/TR/2008/REC-xml-20081126/
3. Efficient processing of complex XSD using Hive and Spark · PMC8384044 · 2026-12-26 · 0591c2a67dab4748f139afb2e284294d69d916e3044cfd0c8d761dda44b67fa8 — https://pmc-oa-opendata.s3.amazonaws.com/PMC8384044.1/PMC8384044.1.xml
4. Namespaces in XML 1.0 (Third Edition) · web-f7275f55fde751c7 · 2026-12-26 · b4a649e5fdab9852d68eca21442481599164949bcdee5549f2ec7e38fb3cd3a8 — https://www.w3.org/TR/REC-xml-names/
5. phyloXML: XML for evolutionary biology and comparative genomics · PMC2774328 · 2026-12-26 · 7c07dff6450633fed936a77dc5a903de381e8257495d90ae319caa89df17f6e2 — https://pmc-oa-opendata.s3.amazonaws.com/PMC2774328.1/PMC2774328.1.xml
6. XML Schema Part 2: Datatypes Second Edition · web-31315a28d02c4c69 · 2026-12-26 · 980de872aa2c50013d5202176eb85eef3f183a7df635fdcb6b4aa34c1c12eb72 — https://www.w3.org/TR/xmlschema-2/
7. Software review: The JATSdecoder package—extract metadata, abstract and sectioned text from NISO-JATS coded XML documents; Insights to PubMed central’s open access database · PMC8542361 · 2026-12-26 · bc43c0e0f32d1b13b131461b3e0ba170acb92db958fcf7e921f3008165c4a957 — https://pmc-oa-opendata.s3.amazonaws.com/PMC8542361.1/PMC8542361.1.xml
8. Element: Article · web-d5d061bd0b2f6afa · 2026-12-26 · 18db9670068298622394396821f2f1f56ecb2bd6581a8b57b4307140aa0d2225 — https://jats.nlm.nih.gov/publishing/tag-library/1.3/element/article.html
9. The World Wide Web Consortium Issues XML 1.0 as a W3C Recommendation \| 1998 \| Press releases \| W3C · web-b1a858b020693dc4 · 2026-12-27 · 15ee99c38ae532085ff91e086fb9516e1910904f782eedf0697f7999d74b999d — https://www.w3.org/press-releases/1998/xml10-rec/
10. XML (Extensible Markup Language) · web-abadb4f649473713 · 2026-12-27 · c71ceb304abcd7e953524c4e88591a1dc5695dbbf1be93467c3c73ddc58d1760 — https://www.loc.gov/preservation/digital/formats/fdd/fdd000075.shtml
11. W3C XML is Ten\! \| 2008 \| Press releases \| W3C · web-7268d7a26bfac9cd · 2026-12-27 · 64d90a0779dc4b6f622c6eef9af2570cacb63a19750bc1c6ce50fda27d53c82f — https://www.w3.org/press-releases/2008/xml10/
12. Extensible Markup Language (XML) 1.0 (Fifth Edition) publication history \| Standards \| W3C · web-7277a21fe9ad7420 · 2026-12-27 · e44cdcd84d65d50e6b745b0f47d92646904691e9390fd016d4a7c031c088082f — https://www.w3.org/standards/history/xml/
13. 3. Stay with XML 1.0 · web-7d84ae2a7ca956a3 · 2026-12-27 · 74ab59e6e1681276dd384c759ca06c947395c23e2caeaea0d55ab78865ac5f52 — https://www.ibiblio.org/xml/books/effectivexml/chapters/03.html
14. Extensible Markup Language (XML) 1.0 (Fifth Edition) · web-87eecebcfdad7bea · 2026-12-27 · f58a4b9e1e5b8bac13fb55c4e5c7c8c5e2c176aa45ee68e2f1ab2498511927ec — https://www.w3.org/TR/2008/REC-xml-20081126/
15. When to Use SAX (The Java™ Tutorials &gt; Java API for XML Processing (JAXP) &gt; Simple API for XML) · web-8a140bd795f07ec4 · 2026-12-27 · a5baafeb6937897503b4eb9b884612d29013130021eeb03f8e710e5cd857354c — https://docs.oracle.com/javase/tutorial/jaxp/sax/when.html
16. Fast and Efficient XML Data Access for Next-Generation Mass Spectrometry · PMC4416046 · 2026-12-27 · 554de8a2f15904062e99ae2120a647b06379f775cb3e2905cbd59de4c737ac31 — https://pmc-oa-opendata.s3.amazonaws.com/PMC4416046.1/PMC4416046.1.xml
17. XML External Entity Prevention - OWASP Cheat Sheet Series · web-ca73bb196d8573ef · 2026-12-27 · 911b2a3974b03d618085e678fe42be1a90652188ecbcdbad71a522e57e957e25 — https://cheatsheetseries.owasp.org/cheatsheets/XML\_External\_Entity\_Prevention\_Cheat\_Sheet.html

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 2](revisions/2/README.md)
- [Version 1](revisions/1/README.md)
