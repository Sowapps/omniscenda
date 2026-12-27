# PNG

[Catalogue](../../../../../README.md) · [Informatique](../../../../../navigation/informatique/README.md) · [Formats](../../../../../navigation/informatique/formats.md)

PNG représente une image par une grille de pixels. Sa compression est sans perte, ce qui permet de retrouver les valeurs codées des pixels après décompression. Le sigle PNG signifie Portable Network Graphics. Le format a été conçu comme solution de remplacement du GIF. 〔1, 2〕

## Couleurs et opacité

Les pixels peuvent renvoyer à des couleurs dans une palette, prendre des niveaux de gris ou être décrits en couleurs vraies. Un canal alpha facultatif peut préciser leur opacité. 〔1〕

## Limites à l’agrandissement

La grille conserve les valeurs de l’image à sa résolution d’origine. Elle ne décrit pas la géométrie des contours. Agrandir l’image ne fait donc apparaître aucun détail supplémentaire dans les données enregistrées. 〔1〕

## Structure du fichier

Une signature placée au début du fichier permet de reconnaître le format. Elle est suivie de blocs : l’en-tête indique notamment la largeur et la hauteur en pixels, les blocs de données contiennent l’image compressée et un bloc final marque la fin du fichier. Si les pixels renvoient à une palette, un bloc contenant cette palette est obligatoire. Avant la compression, un filtre réversible peut transformer les données ligne par ligne pour les rendre plus faciles à compresser. Si le fichier est entrelacé, les pixels sont rangés de manière à permettre l’affichage d’un aperçu grossier, affiné au fur et à mesure de la lecture. 〔2, 3〕

## Informations complémentaires

Des blocs facultatifs peuvent contenir des annotations textuelles ou indiquer la taille et les proportions prévues des pixels. Ils peuvent aussi contenir un profil colorimétrique ICC, qui indique à quel espace de couleurs correspondent les valeurs enregistrées dans l’image. Pour une image à palette, un bloc facultatif peut préciser l’opacité par entrée de palette, sans canal alpha par pixel. 〔2, 3〕

## Animation

Le PNG d’origine ne prenait en charge que les images fixes. L’extension APNG ajoute une suite d’images et des indications sur le moment où elles doivent s’afficher. Un logiciel qui lit le PNG mais ne gère pas l’animation affiche l’image fixe enregistrée dans le fichier. Celle-ci ne correspond pas nécessairement à la première image de l’animation. 〔2〕

## Choix du format

Pour les images destinées au [Web](../../../../../ff/ba/b4/fd/article-ffbab4fdc5c21d34b15fc5a1/README.md), le guide MDN recommande le PNG notamment pour les captures d’écran, les schémas et les dessins au trait : les défauts que peut introduire une compression avec perte se remarquent facilement autour du texte et des contours nets. Selon le même guide, le [JPEG](../../../../../b1/36/64/b5/article-b13664b51f14622a08212faf/README.md) constitue souvent un bon format de repli pour les photographies sur le Web, car les détails éliminés par la compression y sont généralement moins perceptibles. 〔4〕

## Fiche technique

- Compression de l’image PNG — Sans perte 〔1〕

## Sources

1. W3C · PNG Specification · Relevé documentaire du 21 décembre 2026 — https://www.w3.org/TR/REC-png-multi.html — Abstract, Introduction, Data representation
2. Portable Network Graphics (PNG) Specification (Third Edition) · web-b47ff32ca90c3033 · 2026-12-26 · a3ac82bb9eb8664b93961a2a9ff6def3d70e3a9f63d92721143c1f391d04edec — https://www.w3.org/TR/2025/REC-png-3-20250624/
3. Portable Network Graphics (PNG) Specification (Second Edition) · web-5013b7f89f945078 · 2026-12-26 · 65b50834b63dffd30eea76b0bc81e9ef07539a842fca970f6274245958e488d6 — https://www.w3.org/TR/2003/REC-PNG-20031110/
4. Image file type and format guide - Media \| MDN · web-f5bfe176dabfc1d9 · 2026-12-26 · c0f51d04132dce7096523b56cecdae18afed29cf09ac3cf7e2d0f3457cd3cd3c — https://developer.mozilla.org/en-US/docs/Web/Media/Guides/Formats/Image\_types

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 1](revisions/1/README.md)
