# JPEG

[Catalogue](../../../../../README.md) · [Informatique](../../../../../navigation/informatique/README.md) · [Formats](../../../../../navigation/informatique/formats.md)

Le codage JPEG séquentiel de base compresse avec perte des images fixes en tons continus, qu’elles soient en couleurs ou en niveaux de gris. Le sigle JPEG vient de Joint Photographic Experts Group, le nom du groupe d’experts. La norme ne se limite pas au mode séquentiel de base : elle prévoit aussi un codage sans perte. Le JPEG avec perte convient bien aux photographies, mais moins aux captures d’écran, aux schémas et aux dessins au trait, dont les bords nets supportent mal ses altérations. Le comité JPEG décrit toujours sa norme d’origine comme le format d’images fixes le plus répandu. 〔1, 2, 3, 4, 9, 10〕

## Codage et restitution

Ce mode emploie, parmi ses opérations, la transformée en cosinus discrète, appelée DCT. Au décodage, la récupération de toutes les informations de départ n’est pas garantie. Cette propriété est décrite ici pour le mode séquentiel de base. 〔1, 2〕

## Effet du réenregistrement

Après modification d’une photographie, l’enregistrer de nouveau avec une compression JPEG avec perte peut dégrader davantage les données de l’image. Ce risque vient du nouveau codage lors de l’enregistrement. 〔1, 2〕

## Blocs et quantification

Dans le mode JPEG séquentiel de base, chaque composante de l’image est traitée par blocs de 8 × 8 échantillons. La transformée en cosinus discrète (DCT) décrit chaque bloc par un coefficient qui traduit son niveau moyen et d’autres qui représentent des variations plus ou moins rapides d’un point à l’autre. La quantification divise ces coefficients par les valeurs correspondantes d’une table, puis arrondit les résultats à l’entier le plus proche. C’est à cette étape que se perd l’essentiel de l’information. Le codage de Huffman représente ensuite plus compactement les valeurs obtenues sans les modifier. Au décodage, les coefficients quantifiés sont récupérés par décodage de Huffman, puis déquantifiés à l’aide de la table de quantification. La transformée inverse reconstitue ensuite les blocs, sans rétablir les détails perdus à l’arrondi. 〔5, 6, 4〕

## Traitement de la couleur

Pour les images en couleurs, JFIF définit une représentation appelée YCbCr : Y décrit la luminosité de l’image, tandis que Cb et Cr portent l’information de couleur. L’encodeur peut conserver moins d’échantillons pour Cb et Cr sans réduire la résolution de Y. Ce sous-échantillonnage est facultatif et distinct de la quantification des coefficients. 〔6, 4, 7〕

## Taille et qualité visuelle

Le réglage de qualité agit sur les tables de quantification. Une quantification plus grossière tend à réduire la taille du fichier, au prix d’une restitution généralement moins fidèle. Les défauts visibles varient selon le contenu. L’étude JPEG Image Enhancement with Pre-Processing of Color Reduction and Smoothing présente un traitement appliqué avant la compression pour atténuer deux défauts distincts : les blocs parasites rouges et les faux contours, qui font apparaître des séparations visibles dans un dégradé. Les auteurs rapportent avoir atténué les faux contours dans leurs exemples de ciel. Dans un autre exemple, ils attribuent un faux contour à leur propre traitement. 〔4, 6, 8〕

## Données du fichier

Dans le mode séquentiel de base, des marqueurs et des en-têtes structurent le flux comprimé. Ils indiquent notamment les dimensions de l’image et donnent des informations sur les tables de Huffman utilisées pour le décodage. JFIF, pour JPEG File Interchange Format, est une spécification d’échange de fichiers JPEG : distincte du système de codage, elle définit notamment la représentation des composantes de couleur décrite plus haut. 〔5, 6, 7〕

## Naissance de la norme

Selon le comité JPEG, la norme a été créée en 1992, au terme d’un processus engagé en 1986. Elle porte deux références, car elle est publiée à la fois comme norme internationale ISO/IEC 10918 et, pour sa partie centrale, comme recommandation T.81 de l’Union internationale des télécommunications (UIT). On la présente souvent comme une spécification unique. Elle réunit en réalité plusieurs parties et plusieurs modes de codage. La première partie fixe le cœur technique. D’autres portent sur les essais de conformité, sur des extensions ou sur le format d’échange JFIF. Dans l’usage courant, le mot JPEG désigne aussi bien cette norme que les fichiers qui l’appliquent, reconnaissables à leur extension .jpg ou .jpeg. 〔10, 11〕

## Affichage progressif et codage sans perte

Le mode progressif repose lui aussi sur la DCT et reste un codage avec perte. Il se distingue du mode séquentiel de base par l’ordre des données. Le mode de base code les blocs l’un après l’autre. Le mode progressif code d’abord, pour tous les blocs, les coefficients occupant une même position, puis passe aux positions suivantes. La différence se voit surtout quand le téléchargement est lent. Une image de base s’affiche de haut en bas à mesure que les données arrivent. Une image progressive apparaît vite en entier, d’abord floue, puis se précise. D’après le guide web.dev de Google, le fichier progressif est presque toujours un peu plus petit, sauf pour les très petites images, mais son décodage demande un peu plus de calcul. Le codage sans perte prévu par la norme d’origine a connu un sort différent. La Bibliothèque du Congrès des États-Unis indique que peu de logiciels l’ont pris en charge et qu’il a vite été supplanté par JPEG-LS, une norme distincte dont la première partie date de 1999. Un fichier JPEG ordinaire ne doit donc pas être supposé sans perte. 〔12, 11, 9〕

## Images adaptées et limites d’emploi

Une photographie contient beaucoup de dégradés et de détails fins. La perte de certains de ces détails y passe souvent inaperçue. La Bibliothèque du Congrès estime que les réglages habituels du JPEG avec perte réduisent la taille des fichiers dans un rapport de 10:1 à 20:1. Ce n’est qu’un ordre de grandeur, puisque le résultat dépend des paramètres choisis. Les captures d’écran, les logos et les schémas posent un autre problème : le flou et les franges colorées se remarquent nettement autour des lettres et des contours. La documentation MDN, destinée aux développeurs web, conseille pour ces images un codage sans perte, par exemple le format [PNG](../../../../../e0/9e/43/8f/article-e09e438f6065c1da0bfde11d/README.md). Celui-ci reproduit exactement les données qu’il reçoit. Convertir en PNG une image déjà enregistrée en JPEG avec perte ne fait donc pas revenir les détails disparus. Le JPEG courant ne gère pas non plus la transparence. Pour un logo qui doit laisser voir l’arrière-plan d’une page, il faut un format doté de cette fonction, comme PNG. 〔12, 9, 11, 13〕

## Métadonnées et vie privée

Un fichier JPEG peut contenir autre chose que l’image. Des segments réservés aux applications accueillent des informations annexes, appelées [métadonnées](../../../../../a2/54/44/5d/article-a254445d87e5bbb2d5f752b0/README.md). Le standard Exif, employé par les appareils photo numériques et les téléphones, y place des renseignements sur la prise de vue. Selon l’article de Wikipédia en anglais consacré à Exif, ces données peuvent révéler l’heure de la photographie, le numéro d’identification de l’appareil et, si celui-ci dispose d’un récepteur GPS, le lieu exact. L’auteur de la photo ne le sait pas toujours. Le même article précise que certains services en ligne effacent ces informations lors de la publication, tandis que d’autres les conservent. Mieux vaut donc ne pas compter sur un effacement automatique avant de diffuser une image sensible. Les métadonnées ne sont toutefois pas une preuve certaine, car elles peuvent être ajoutées après coup sur un ordinateur, comme c’est possible pour la position. 〔12, 14〕

## Formats concurrents et succession

Des formats plus récents visent des fichiers plus légers à qualité comparable. La documentation MDN indique que les images WebP avec perte sont en moyenne de 25 à 35 % plus petites que des images JPEG visuellement proches. Elle attribue aussi à AVIF une bien meilleure compression que celle du JPEG. Ces deux formats acceptent la transparence et l’animation. Leur prise en charge est toutefois moins ancienne, et la documentation MDN recommande de prévoir une version JPEG ou PNG pour les navigateurs qui ne les lisent pas. Le comité JPEG propose de son côté JPEG XL, une norme distincte malgré son nom. Il affirme qu’elle offre une qualité et une compression nettement supérieures à celles du JPEG d’origine ; ce jugement vient de l’organisme qui l’a élaborée. Elle permet aussi de convertir un fichier JPEG existant en un fichier plus petit, à partir duquel le fichier de départ peut être reconstitué à l’identique. Cette conversion n’ajoute donc aucune perte, mais elle ne répare pas celles du premier enregistrement. D’après MDN, tous les navigateurs ne lisent pas encore JPEG XL. La large compatibilité du JPEG reste ainsi l’un de ses principaux atouts. 〔9, 13, 15〕

## Fiche technique

- Compression JPEG séquentielle de base par DCT — Avec perte 〔1〕

## Sources

1. Library of Congress · JPEG DCT Compression Encoding, Baseline · Relevé documentaire du 21 décembre 2026 — https://international.loc.gov/preservation/digital/formats/fdd/fdd000149.shtml — FDD 000149, Identification and description
2. Library of Congress · The Signal · Relevé documentaire du 21 décembre 2026 — https://blogs.loc.gov/thesignal/2013/06/what-people-are-asking-about-personal-digital-archiving/?loclr=blogsig%2F — Personal Digital Archiving, part 1, JPEG compression
3. A Novel Multimedia Player for International Standard—JPEG Snack · PMC10051470 · 2026-12-26 · 583779695673b28f5b554dd91b85636fe503ae486dd4117b6ecf06f751d1be2f — https://pmc-oa-opendata.s3.amazonaws.com/PMC10051470.1/PMC10051470.1.xml
4. Improved JPEG Coding by Filtering 8 × 8 DCT Blocks · PMC8321347 · 2026-12-26 · 7a2dd64a5c3259c3026ec3f17ebadf8af077aa5b46574fb9ff80720d5a5d7117 — https://pmc-oa-opendata.s3.amazonaws.com/PMC8321347.1/PMC8321347.1.xml
5. Image Classification in JPEG Compression Domain for Malaria Infection Detection · PMC9145442 · 2026-12-26 · 7cbf9f49fe992c2db01d38e291a46a3f977982518e7a9be57ee078896af2214f — https://pmc-oa-opendata.s3.amazonaws.com/PMC9145442.1/PMC9145442.1.xml
6. A Lightweight Multi-Branch Network for Double JPEG Compression Detection · PMC13807311 · 2026-12-26 · 265fac8ad2aebdef095c6c9037a6126d3a111af6621c2233c77e5a3874f24ff4 — https://pmc-oa-opendata.s3.amazonaws.com/PMC13807311.1/PMC13807311.1.xml
7. JPEG - JPEG 1 · web-01b9980a2de3a111 · 2026-12-26 · 69669d2de7837de707c0af2ccc05d9bbb6fc3b73860d9688d029edf44ecd5e3b — https://jpeg.org/jpeg/
8. JPEG Image Enhancement with Pre-Processing of Color Reduction and Smoothing · PMC10649892 · 2026-12-26 · c307b5d9a1fd2728d586020eea398f6ef9fdb474ab3d243078d4c37d7a8adab3 — https://pmc-oa-opendata.s3.amazonaws.com/PMC10649892.1/PMC10649892.1.xml
9. Image file type and format guide - Media \| MDN · web-943d5e6d326cd33c · 2026-12-27 · c0f51d04132dce7096523b56cecdae18afed29cf09ac3cf7e2d0f3457cd3cd3c — https://developer.mozilla.org/en-US/docs/Web/Media/Guides/Formats/Image\_types
10. JPEG - JPEG 1 · web-6fc395a80f15aa78 · 2026-12-27 · 69669d2de7837de707c0af2ccc05d9bbb6fc3b73860d9688d029edf44ecd5e3b — https://jpeg.org/jpeg/index.html
11. Image formats: JPEG \| web.dev · web-104a0ee6f069d608 · 2026-12-27 · 5c4a6f15eb4248043bda436d820c1b808b30426424da8f9681033c93a225e625 — https://web.dev/learn/images/jpeg
12. JPEG Image Encoding Family · web-cca60ca980374ea6 · 2026-12-27 · c6e4c10503a2c7a5a6ba5984cb48ffb11226699ab07620799027d0260d8ae9df — https://www.loc.gov/preservation/digital/formats/fdd/fdd000017.shtml
13. Choose the right image format \| Articles \| web.dev · web-64949300dd165526 · 2026-12-27 · 4dfbdeb188dc3c602e72b6fce12c3d9ee8765b3a372f0402f25ec5562755ea78 — https://web.dev/articles/choose-the-right-image-format
14. Exif - Wikipedia · web-fb7d56fdd8448560 · 2026-12-27 · 7086a8ae5981c8342d08e2a661e1a9d952421fca76a624423bcd3a941f3e9437 — https://en.wikipedia.org/wiki/Exif
15. JPEG - JPEG XL · web-dc00c3a3e675117c · 2026-12-27 · df61361be2e4de9b150b0ea65c421233df9d18f5754b6665c9029a8fa509c7ac — https://jpeg.org/jpegxl/

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 2](revisions/2/README.md)
- [Version 1](revisions/1/README.md)
