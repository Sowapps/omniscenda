# YAML

[Catalogue](../../../../../README.md) · [Informatique](../../../../../navigation/informatique/README.md) · [Formats](../../../../../navigation/informatique/formats.md)

YAML représente des données sous forme de valeurs simples, de séquences ordonnées et d’associations entre clés et valeurs. Dans le style par blocs de YAML 1.2.2, l’indentation se fait avec des espaces. Son nom est un acronyme récursif, c’est-à-dire qui se contient lui-même : « YAML Ain’t Markup Language », soit « YAML n’est pas un langage de balisage ». Ses auteurs l’ont conçu pour être facile à lire par des humains et utilisable avec de nombreux langages de programmation, par exemple pour des fichiers de configuration, des journaux d’événements ou des échanges de données entre programmes. 〔1, 2〕

## Niveaux et entrées

Le nombre d’espaces en début de ligne marque le niveau d’imbrication. Un tiret suivi d’un espace peut introduire une entrée de séquence. Dans une association simple, le signe deux-points suivi d’un espace sépare la clé de sa valeur. 〔1〕

## Portée de l’interdiction

Les tabulations sont interdites dans l’indentation pour éviter des lectures divergentes. Cette règle porte sur le retrait des blocs. 〔1〕

## Origine et versions

YAML est né de la rencontre de deux projets. Clark Evans et Oren Ben-Kiki participaient à une liste de discussion consacrée à la simplification de [XML](../../../../../1d/45/73/00/article-1d457300c940afb3bdbdc407/README.md), un langage de balisage. Ingy döt Net avait de son côté écrit pour le langage Perl un module qui enregistrait des données sous forme de texte. Un premier outil YAML a été programmé en Perl en 2001. En 2003, Ruby est devenu le premier langage à fournir un tel outil dans sa distribution de base. Les trois auteurs ont publié la spécification 1.0 au début de 2004, après trois ans de travail collectif. La version 1.1 a suivi en 2005, puis la version 1.2 en 2009. Cette dernière visait surtout la compatibilité avec [JSON](../../../../../ee/d6/d8/29/article-eed6d82935c6a9afe5e593e9/README.md), un autre format textuel de données. Elle a aussi retiré une bonne partie des règles qui attribuaient automatiquement un type aux valeurs et qui posaient problème. La révision 1.2.2 appartient à cette même version 1.2 du langage. 〔2, 3〕

## Commentaires, textes longs et renvois

Un croisillon (« \# ») annonce un commentaire, destiné au lecteur. S’il suit un autre élément, une espace doit l’en séparer. Un commentaire ne fait pas partie des données : un programme ne doit pas en tirer d’information. Pour un texte de plusieurs lignes, la barre verticale (« \| ») conserve les retours à la ligne. Le chevron (« &gt; ») les remplace en général par des espaces, sauf autour des lignes vides ou davantage indentées. Un même fichier peut contenir plusieurs documents. Trois tirets (« --- ») signalent le début d’un document et trois points (« ... ») peuvent en marquer la fin. YAML permet enfin de réutiliser un élément sans le recopier. On lui donne un nom, appelé ancre, précédé d’une esperluette (« &amp; »). On y renvoie ensuite par un alias, formé d’un astérisque (« \* ») et de ce nom. L’ancre doit apparaître avant l’alias, faute de quoi le document ne peut pas être chargé correctement. 〔2〕

## Le piège des types implicites

Une valeur écrite sans guillemets n’est pas forcément lue comme du texte. Le programme compare sa forme à des modèles et peut y reconnaître un nombre ou un booléen, c’est-à-dire une valeur vraie ou fausse. Le résultat dépend de la version de YAML et des règles suivies par le logiciel. Le document qui décrit les booléens pour YAML 1.1 admet « true » et « false », mais aussi « yes » et « no », « on » et « off », et même les initiales « y » et « n ». Dans le schéma recommandé par défaut pour YAML 1.2, seuls « true » et « false », avec quelques variantes de majuscules, sont reconnus comme booléens. Un « no » sans guillemets y reste du texte. Cette différence explique le « problème de la Norvège » : dans une liste de codes de pays, « NO » peut devenir la valeur « faux ». Le remède habituel consiste à mettre la valeur entre guillemets. Selon un article de blog technique qui décrit la situation en janvier 2026, des bibliothèques très utilisées, dont PyYAML pour le [langage Python](../../../../../e3/ca/8c/aa/article-e3ca8caa62dc0341a38c0cac/README.md), suivaient encore la version 1.1, tandis que d’autres appliquaient la version 1.2 par défaut. Un même fichier peut donc être interprété différemment d’un outil à l’autre. 〔2, 3, 4, 5〕

## Parenté avec JSON et usages

JSON était déjà, par coïncidence, presque entièrement inclus dans YAML lorsque les auteurs de YAML l’ont découvert, vers 2005. La version 1.2 a voulu rendre cette inclusion complète : un texte JSON doit pouvoir être lu comme du YAML. L’inverse n’est pas vrai. Les commentaires et les alias, par exemple, n’ont pas d’équivalent en JSON. Une conversion de YAML vers JSON peut donc perdre les premiers et remplacer les seconds par une copie de la valeur. YAML accepte aussi des clés qui ne sont pas du texte, ce que le modèle de données de JSON ne prévoit pas. YAML est très employé sur [Internet](../../../../../5d/e5/70/dd/article-5de570dd7ee9a22e97a244f3/README.md), notamment pour décrire des [interfaces de programmation](../../../../../06/80/bd/72/article-0680bd7226500bf10be4fd9b/README.md), qui permettent à des logiciels de communiquer entre eux. Il sert aussi à configurer [Kubernetes](../../../../../fd/b5/11/5d/article-fdb5115dc5e1aaed408b4882/README.md), un système qui déploie et gère des applications réparties en conteneurs, c’est-à-dire en unités logicielles isolées. Un fichier YAML peut y indiquer, par exemple, la mémoire et la puissance de calcul accordées à un conteneur. Un fichier correctement écrit peut néanmoins contenir un mauvais réglage : respecter la syntaxe ne garantit pas que la configuration soit sûre. 〔2, 3, 6, 7〕

## Sécurité lors de la lecture

Lire un fichier YAML d’origine inconnue peut être dangereux. Le format permet d’attacher à une valeur une étiquette, ou « tag », qui précise son type. Certains logiciels s’en servent pour créer des objets propres à un langage de programmation. La norme Internet qui définit le type de média « application/yaml », c’est-à-dire l’identifiant de ce format dans les échanges en ligne, avertit que l’interprétation des étiquettes peut déclencher l’exécution inattendue de code. Elle signale aussi le risque de boucle sans fin, car un alias peut renvoyer à un élément qui le contient. Le danger dépend de l’outil et de la fonction choisis. Dans PyYAML, la fonction courante « load » a longtemps été vulnérable. Ses développeurs ont commencé à la corriger en 2019, avec la version 5.1. L’éditeur de logiciels de sécurité Semgrep a ensuite testé plusieurs versions de PyYAML, plus d’un an et demi après la sortie de la version 5.4. Il a jugé la fonction « safe\_load » sûre dans toutes les versions publiées au moment de ses essais, et la classe « Loader » dangereuse dans toutes. La fonction « load » semblait résister aux attaques connues après la version 5.4, sans garantie contre des attaques encore inconnues. Ces résultats ne valent que pour cette bibliothèque Python. Ils ne permettent de juger ni les autres outils, ni les versions de PyYAML parues depuis ces essais. 〔2, 6, 8〕

## Fiche technique

- Indentation des blocs en YAML 1.2.2 — Espaces 〔1〕

## Sources

1. YAML Language Development Team · YAML 1.2.2 · Relevé documentaire du 21 décembre 2026 — https://yaml.org/spec/1.2.2/ — Chapters 2, 3 and 6.1
2. YAML Ain’t Markup Language (YAML™) revision 1.2.2 · web-f7eefb83f4459bb2 · 2026-12-26 · 2fe1bf40792df22ef8b8a5972a34c48e639969222e0bbae605aa9bb2ca85e9ab — https://yaml.org/spec/1.2.2/
3. YAML Ain’t Markup Language (YAML™) revision 1.2.2 · web-d39a2c80bf9c6149 · 2026-12-26 · 6a0832d35df405f5d90e75ee95364011697c10cc79b7511d674456a1d9aaf61b — https://yaml.org/spec/1.2.2/ext/changes/
4. Boolean Language-Independent Type for YAML™ Version 1.1 · web-5759d4cee12a9848 · 2026-12-26 · ca85ca4c96101f5b697d27f8f8c4fc8d0df147120061f83985de5e670cae2f25 — https://yaml.org/type/bool.html
5. YAML? That’s Norway problem · web-545534fefe85614d · 2026-12-26 · 11cf150af53351326e25de0ac7eeb8ab9f76e43c7f086d71636ca1f5ac405156 — https://lab174.com/blog/202601-yaml-norway/
6. RFC 9512: YAML Media Type · web-ee0daf25c9e33a92 · 2026-12-26 · da72715220934ed496128bac9326bff6724e461f6fc39b6b081a3bdcafb5156c — https://www.rfc-editor.org/rfc/rfc9512.html
7. Analyzing and mitigating (with LLMs) the security misconfigurations of Helm charts from Artifact Hub · PMC12227474 · 2026-12-26 · c0f0a17ad47eff46e96e3064c3d8e6e1ed9eb6cec8e8b512eef9c2ae6f393912 — https://pmc-oa-opendata.s3.amazonaws.com/PMC12227474.1/PMC12227474.1.xml
8. Fully loaded: testing vulnerable PyYAML versions \| Semgrep · web-d88ee0b72ceeb2b5 · 2026-12-26 · cc998a6a84d3a09f6d27a6a4dc77fbdccb4383feb86e139b99ef9a8bdfbcc138 — https://semgrep.dev/blog/2022/testing-vulnerable-pyyaml-versions/

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 1](revisions/1/README.md)
