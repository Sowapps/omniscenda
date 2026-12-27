# JPEG

[Catalogue](../../../../../README.md) · [Informatique](../../../../../navigation/informatique/README.md) · [Formats](../../../../../navigation/informatique/formats.md)

Le codage JPEG séquentiel de base compresse avec perte des images fixes en tons continus, qu’elles soient en couleurs ou en niveaux de gris. Le sigle JPEG vient de Joint Photographic Experts Group, le nom du groupe d’experts. La norme ne se limite pas au mode séquentiel de base : elle prévoit aussi un codage sans perte. 〔1, 2, 3, 4〕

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

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 1](revisions/1/README.md)
