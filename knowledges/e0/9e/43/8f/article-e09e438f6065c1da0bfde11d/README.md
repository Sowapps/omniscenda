# PNG

[Catalogue](../../../../../README.md) · [Informatique](../../../../../navigation/informatique/README.md) · [Formats](../../../../../navigation/informatique/formats.md)

PNG représente une image par une grille de pixels. Sa compression est sans perte, ce qui permet de retrouver les valeurs codées des pixels après décompression. Le sigle PNG signifie Portable Network Graphics. Le format a été conçu comme solution de remplacement du GIF. Sa spécification est devenue le 1er octobre 1996 une recommandation du [W3C](../../../../../98/ca/de/58/article-98cade58155cd017710310bf/README.md), organisme qui élabore les standards du Web. En 2025, d’après les données du site CanIUse reprises par la Bibliothèque du Congrès des États-Unis, tous les grands navigateurs affichaient les images PNG. 〔1, 2, 5, 6〕

## Couleurs et opacité

Les pixels peuvent renvoyer à des couleurs dans une palette, prendre des niveaux de gris ou être décrits en couleurs vraies. Un canal alpha facultatif peut préciser leur opacité. 〔1〕

## Limites à l’agrandissement

La grille conserve les valeurs de l’image à sa résolution d’origine. Elle ne décrit pas la [géométrie](../../../../../18/45/6b/04/article-18456b04e39c2a2365570966/README.md) des contours. Agrandir l’image ne fait donc apparaître aucun détail supplémentaire dans les données enregistrées. 〔1〕

## Structure du fichier

Une signature placée au début du fichier permet de reconnaître le format. Elle est suivie de blocs : l’en-tête indique notamment la largeur et la hauteur en pixels, les blocs de données contiennent l’image compressée et un bloc final marque la fin du fichier. Si les pixels renvoient à une palette, un bloc contenant cette palette est obligatoire. Avant la compression, un filtre réversible peut transformer les données ligne par ligne pour les rendre plus faciles à compresser. Si le fichier est entrelacé, les pixels sont rangés de manière à permettre l’affichage d’un aperçu grossier, affiné au fur et à mesure de la lecture. 〔2, 3〕

## Informations complémentaires

Des blocs facultatifs peuvent contenir des annotations textuelles ou indiquer la taille et les proportions prévues des pixels. Ils peuvent aussi contenir un profil colorimétrique ICC, qui indique à quel espace de couleurs correspondent les valeurs enregistrées dans l’image. Pour une image à palette, un bloc facultatif peut préciser l’opacité par entrée de palette, sans canal alpha par pixel. 〔2, 3〕

## Animation

Le PNG d’origine ne prenait en charge que les images fixes. L’extension APNG ajoute une suite d’images et des indications sur le moment où elles doivent s’afficher. Un logiciel qui lit le PNG mais ne gère pas l’animation affiche l’image fixe enregistrée dans le fichier. Celle-ci ne correspond pas nécessairement à la première image de l’animation. 〔2〕

## Choix du format

Pour les images destinées au [Web](../../../../../ff/ba/b4/fd/article-ffbab4fdc5c21d34b15fc5a1/README.md), le guide MDN recommande le PNG notamment pour les captures d’écran, les schémas et les dessins au trait : les défauts que peut introduire une compression avec perte se remarquent facilement autour du texte et des contours nets. Selon le même guide, le [JPEG](../../../../../b1/36/64/b5/article-b13664b51f14622a08212faf/README.md) constitue souvent un bon format de repli pour les photographies sur le Web, car les détails éliminés par la compression y sont généralement moins perceptibles. 〔4〕

## Naissance du format

Le GIF, créé en 1987 par l’entreprise CompuServe, compresse les images par la méthode LZW. Or celle-ci faisait l’objet d’un brevet américain, accordé en décembre 1985 et passé aux mains de la société Unisys. Un responsable de CompuServe a affirmé que son entreprise ignorait la démarche d’Unisys lorsqu’elle avait choisi cette méthode. Le 28 décembre 1994, un accord entre les deux sociétés fut annoncé : des redevances seraient demandées aux auteurs de logiciels prenant en charge le GIF. L’annonce provoqua de vives protestations sur [Internet](../../../../../5d/e5/70/dd/article-5de570dd7ee9a22e97a244f3/README.md). Un groupe de travail informel, mené par Thomas Boutell, entreprit alors de concevoir un successeur libre de droits, plus performant et plus facile à étendre. Une première ébauche, encore appelée PBF, fut diffusée le 4 janvier 1995. Dès le 7 février, CompuServe annonça son soutien au PNG comme successeur désigné du GIF. Cette chronologie est rapportée par Greg Roelofs, qui a lui-même participé au projet, dans un récit rédigé en janvier 1997. Pour la compression, le groupe retint Deflate, un [algorithme](../../../../../19/f1/45/85/article-19f145857554f60ea0360329/README.md) conçu pour se passer des méthodes brevetées comme LZW. Il combine deux procédés : LZ77, qui remplace les suites de données déjà rencontrées par des renvois, et le codage de Huffman, qui attribue les codes les plus courts aux éléments les plus fréquents. Le brevet sur LZW a depuis expiré. La Bibliothèque du Congrès juge donc que l’objectif initial, disposer d’un remplaçant du GIF sans brevet, n’a plus guère d’importance. 〔5, 6〕

## Normes et éditions successives

La version 1.2 du PNG a été proposée comme norme internationale en 1999. Le W3C en a publié le texte en novembre 2003, sous le nom de deuxième édition. Un texte équivalent est devenu en mars 2004 la norme ISO/IEC 15948:2004. La troisième édition n’est devenue une recommandation du W3C que le 24 juin 2025, plus de vingt ans après la deuxième. Selon le site d’information InfoQ, elle est née d’un besoin lié aux sous-titres vidéo : leur luminosité, parfois excessive dans les scènes sombres, exigeait un format capable de gérer la haute dynamique, ou HDR. Cette technique permet de représenter une plus grande étendue de luminosités. Un nouveau bloc du fichier indique désormais comment interpréter les couleurs de ces images. La même édition intègre à la norme l’animation APNG, jusque-là extension non officielle proposée par Mozilla. Elle officialise aussi les [métadonnées](../../../../../a2/54/44/5d/article-a254445d87e5bbb2d5f752b0/README.md) Exif, qui peuvent par exemple mentionner les droits d’auteur ou les réglages de l’appareil photo. Ces ajouts sont conçus pour rester compatibles avec les logiciels existants. InfoQ relaie toutefois la remarque d’un internaute selon laquelle d’anciens programmes affichent des couleurs délavées. Il s’agit d’un témoignage isolé, et non d’une mesure. Le format sert aussi à la conservation à long terme. D’après une comparaison internationale mise à jour en 2025 et citée par la Bibliothèque du Congrès, plusieurs institutions, dont Bibliothèque et Archives nationales du Québec, classent la version 1.2 parmi les formats préférés ou acceptables. 〔6, 7, 8, 9〕

## Finesse des couleurs

La couleur ou l’opacité d’un pixel est codée par une ou plusieurs valeurs numériques. Plus chacune dispose de bits, plus les nuances peuvent être fines. En niveaux de gris, la spécification autorise 1, 2, 4, 8 ou 16 bits par valeur. En couleurs vraies, le rouge, le vert et le bleu reçoivent chacun 8 ou 16 bits. Lorsqu’un canal alpha accompagne les gris ou les couleurs vraies, le choix se limite également à 8 ou 16 bits par valeur. La palette obéit à une autre logique. Le pixel n’y contient qu’un numéro, qui renvoie à une couleur dont les trois composantes sont codées sur 8 bits. Cette représentation peut être plus économique, mais elle ne convient telle quelle qu’aux images comptant au plus 256 valeurs de pixel distinctes. Pour une image plus riche, il faut d’abord réduire le nombre de couleurs. Cette réduction fait perdre des nuances que la compression sans perte ne peut pas rétablir : elle ne préserve que les données qui lui sont confiées. Le PNG est par ailleurs mal adapté à certains travaux d’imprimerie. Adobe, citée par la Bibliothèque du Congrès, signale qu’il ne prend pas en charge le mode CMJN, fondé sur le cyan, le magenta, le jaune et le noir, ce qui peut compliquer le passage à l’impression. 〔9, 6〕

## Poids des fichiers

Une même image peut donner des fichiers PNG de tailles différentes sans qu’aucun pixel ne change, car les logiciels ne cherchent pas tous aussi longtemps la représentation la plus compacte. Certains outils, comme ZopfliPNG, sont spécialisés dans cette optimisation. D’autres formats sans perte peuvent faire mieux. Une étude publiée par Google, qui promeut son propre format WebP, a porté sur 12000 images PNG prélevées au hasard sur le Web. Elle conclut que la compression sans perte de WebP est supérieure de 23 % à celle de ZopfliPNG et de 42 % à celle de libpng, la bibliothèque logicielle de référence du PNG. Ces écarts décrivent l’ensemble des images testées et ne permettent pas de prévoir le gain pour une image donnée. Une étude publiée en 2023 dans la revue Entropy a comparé des méthodes sans perte sur 24 images de test en niveaux de gris. JPEG LS y obtient les fichiers les plus compacts, devant JPEG 2000. Le PNG arrive légèrement derrière la méthode expérimentale des auteurs. Ceux-ci le décrivent pourtant comme le format sans perte le plus répandu et notent que JPEG LS se rencontre rarement en pratique. Le taux de compression n’explique donc pas à lui seul le succès d’un format. Cet essai, limité à quelques images sans couleur, ne permet pas de conclure pour les captures d’écran ou les dessins. 〔10, 5, 11〕

## Intégrité et confidentialité

Chaque bloc d’un fichier PNG se termine par une somme de contrôle, un nombre calculé à partir de son contenu. Si le résultat ne correspond plus lors de la lecture, le logiciel peut en déduire que les données ont été altérées par accident. Ce contrôle ne renseigne pas sur ce qui a pu être ajouté après la fin de l’image. La faille aCropalypse, référencée CVE-2023-21036, a montré le risque que cela représente. Des outils de retouche enregistraient l’image recadrée par-dessus l’ancienne sans raccourcir le fichier. Une partie des données d’origine subsistait alors après le bloc final. La plupart des logiciels ignorent ces restes, mais une personne malveillante pouvait s’en servir pour reconstituer partiellement l’image de départ, par exemple une adresse que l’on croyait avoir coupée. Selon l’entreprise Cloudflare, le défaut touchait l’éditeur de captures Markup des téléphones Google Pixel, à partir du Pixel 3, et l’outil de capture de [Windows](../../../../../50/74/70/75/article-50747075d67578d24e74ec08/README.md). Il venait de ces logiciels et non de la compression du PNG : l’outil de Windows était concerné aussi bien avec le JPEG. Réencoder l’image à partir de ses seuls pixels visibles élimine ces restes, mais ne protège pas les copies déjà diffusées. 〔9, 12〕

## Fiche technique

- Compression de l’image PNG — Sans perte 〔1〕

## Sources

1. W3C · PNG Specification · Relevé documentaire du 21 décembre 2026 — https://www.w3.org/TR/REC-png-multi.html — Abstract, Introduction, Data representation
2. Portable Network Graphics (PNG) Specification (Third Edition) · web-b47ff32ca90c3033 · 2026-12-26 · a3ac82bb9eb8664b93961a2a9ff6def3d70e3a9f63d92721143c1f391d04edec — https://www.w3.org/TR/2025/REC-png-3-20250624/
3. Portable Network Graphics (PNG) Specification (Second Edition) · web-5013b7f89f945078 · 2026-12-26 · 65b50834b63dffd30eea76b0bc81e9ef07539a842fca970f6274245958e488d6 — https://www.w3.org/TR/2003/REC-PNG-20031110/
4. Image file type and format guide - Media \| MDN · web-f5bfe176dabfc1d9 · 2026-12-26 · c0f51d04132dce7096523b56cecdae18afed29cf09ac3cf7e2d0f3457cd3cd3c — https://developer.mozilla.org/en-US/docs/Web/Media/Guides/Formats/Image\_types
5. History of PNG · web-2e22403d9a570409 · 2026-12-27 · 6dfd4baa4993d4e6842bcb7e1ad7413065f83d390ef333a8179cfa6818dc964f — https://www.libpng.org/pub/png/pnghist.html
6. Portable Network Graphics · web-5b4b7304d9105681 · 2026-12-27 · 2ada1e5fdfe0d7af80664d5c9776104eaafc308fe7d3ec2bfa702ec7e031df87 — https://www.loc.gov/preservation/digital/formats/fdd/fdd000153.shtml
7. Portable Network Graphics (PNG) Specification (Third Edition) publication history \| Standards \| W3C · web-2ab75afb694b1589 · 2026-12-27 · 3479b502fb3aa718c52896089123e1f196387636ddd46bc533422b812e6871be — https://www.w3.org/standards/history/png-3/
8. Third Edition of PNG Specification Released, Adds HDR and Official APNG Support - InfoQ · web-2affa27d8d98d916 · 2026-12-27 · de3fe74c89fd50bbb390b3c38eb16964eb705778838c77a87b06a917bd5384bf — https://www.infoq.com/news/2025/08/png-3-hdr-animated-png-support/
9. Portable Network Graphics (PNG) Specification (Third Edition) · web-2d7da59c62eed10c · 2026-12-27 · a3ac82bb9eb8664b93961a2a9ff6def3d70e3a9f63d92721143c1f391d04edec — https://www.w3.org/TR/png-3/
10. Lossless and Transparency Encoding in WebP \| Google for Developers · web-4bd213d995d4184b · 2026-12-27 · e13fd1287f5e1eb0eb382b1a0902156e29f9d42ea432d1b99eb213b44d6e5356 — https://developers.google.com/speed/webp/docs/webp\_lossless\_alpha\_study
11. FLoCIC: A Few Lines of Code for Raster Image Compression · PMC10047997 · 2026-12-27 · 322c1b0287b560e5a67928837c229020912ccd4c8a697e9f939e4792b46ab349 — https://pmc-oa-opendata.s3.amazonaws.com/PMC10047997.1/PMC10047997.1.xml
12. How Cloudflare Images addressed the aCropalypse vulnerability \| Cloudflare Blog · web-99705df3c5283406 · 2026-12-27 · a968dc929f9d3278cff8b03d3c358b12e8ec76a8e4e2a0dff7f14ddfd05fc3f8 — https://blog.cloudflare.com/how-cloudflare-images-addressed-the-acropalypse-vulnerability

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 2](revisions/2/README.md)
- [Version 1](revisions/1/README.md)
