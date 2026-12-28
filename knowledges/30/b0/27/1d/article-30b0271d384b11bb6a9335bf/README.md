# CSV

[Catalogue](../../../../../README.md) · [Informatique](../../../../../navigation/informatique/README.md) · [Formats](../../../../../navigation/informatique/formats.md)

Le format CSV décrit par la RFC informative 4180 organise les données en enregistrements dont les champs sont séparés par des virgules. Un en-tête facultatif peut nommer ces champs. Le sigle vient de l’anglais « comma-separated values », c’est-à-dire « valeurs séparées par des virgules ». Ce format de texte brut sert couramment à échanger des tableaux entre des logiciels différents, mais il en existe de nombreuses variantes et il n’indique pas si une valeur est un nombre ou du texte. 〔1, 2, 3, 4〕

## Champs entre guillemets

Un champ contenant une virgule, un saut de ligne ou un guillemet double devrait être entouré de guillemets doubles. À l’intérieur du champ ainsi délimité, chaque guillemet double d’origine est doublé. 〔1〕

## Lignes et enregistrements

Un saut de ligne à l’intérieur d’un champ peut faire occuper plusieurs lignes physiques à un seul enregistrement. Le nombre de champs devrait rester constant d’un enregistrement à l’autre. 〔1〕

## Origine et mise par écrit

La pratique est plus ancienne que l’ordinateur personnel. Selon l’article de Wikipédia en anglais consacré au format, un compilateur d’IBM pour le langage de programmation Fortran acceptait dès 1972 des données dont les valeurs étaient séparées par des virgules. Le même article situe l’usage de l’abréviation CSV au plus tard en 1983. Il signale aussi que le manuel de l’ordinateur Osborne Executive, vendu avec le tableur SuperCalc, décrivait déjà l’emploi de guillemets pour conserver une virgule à l’intérieur d’une valeur. Le format s’est donc répandu avant d’être décrit dans un document de référence. La RFC 4180, publiée en 2005, a cherché à consigner les pratiques suivies par la plupart des logiciels de l’époque. Elle devait aussi servir de référence pour enregistrer « text/csv », l’étiquette qui permet notamment à un serveur web d’annoncer qu’il envoie un fichier CSV. Son statut informatif explique qu’elle serve de point de repère sans être une norme obligatoire. Le [W3C](../../../../../98/ca/de/58/article-98cade58155cd017710310bf/README.md), organisme qui élabore des standards du web, écrit d’ailleurs qu’il n’existe pas de norme pour le CSV. Un projet de révision de la RFC a été rédigé pour tenir compte des usages plus récents ; ce projet n’a pas, à lui seul, la valeur d’une RFC publiée. 〔2, 3, 4〕

## Variantes et encodage

Dans l’usage, le terme CSV est parfois étendu à tout fichier texte dont les valeurs sont délimitées par un signe, quel qu’il soit. Le projet de révision de la RFC 4180 conserve la virgule, mais avertit que certaines applications emploient un autre séparateur, en particulier avec d’autres langues que l’anglais. Le point-virgule en est un exemple courant pour un lecteur francophone. Selon la documentation du langage de programmation R, une variante du CSV l’emploie dans des pays où la virgule sert de séparateur décimal. L’article de Wikipédia en [français](../../../../../21/37/91/58/article-21379158fd4b927223a49c24/README.md) l’associe aussi aux réglages français des tableurs. La langue ne suffit pourtant pas à déterminer le signe utilisé, qui doit être vérifié pour chaque fichier. Si le logiciel de lecture attend un autre signe que celui du fichier, il ne peut pas répartir correctement les valeurs dans les colonnes. L’encodage, c’est-à-dire la correspondance entre les caractères et les octets enregistrés, est une autre source de difficultés. Le format ne prévoit pas de moyen d’indiquer dans le fichier l’encodage choisi. Le W3C recommande [UTF-8](../../../../../3a/30/e7/b0/article-3a30e7b01697bff36a735c69/README.md) et demande, si un autre encodage est utilisé, de le signaler dans l’en-tête technique qui accompagne l’envoi du fichier sur le web. Certains logiciels placent au début du fichier une marque d’ordre des octets, souvent appelée BOM. D’autres savent l’interpréter, mais elle peut aussi perturber la lecture. La fin de ligne varie également. Elle peut être codée par un retour chariot suivi d’un saut de ligne, ou par un seul de ces deux caractères de commande. Le projet de révision autorise les logiciels à reconnaître ces différentes formes. 〔4, 3, 2, 5, 6〕

## Types de données et valeurs absentes

Un fichier CSV contient des suites de caractères, sans indication de leur nature. Rien n’y distingue le nombre 1 du texte « 1 ». Les guillemets ne règlent pas la question : dans le modèle de données tabulaires du W3C, leur présence autour d’une valeur ne change pas celle-ci. C’est donc le logiciel de lecture, ou une description fournie à part, qui détermine s’il faut y voir un nombre, une date ou du texte. Un champ vide est tout aussi ambigu. Certains logiciels, comme des bases de données, distinguent une valeur vide d’une valeur nulle, c’est-à-dire absente. Le projet de révision de la RFC ne fixe aucune notation commune pour cette dernière. Les personnes qui échangent un fichier ont donc intérêt à convenir d’un signe. L’interprétation automatique par un tableur peut altérer des données. Avec ses réglages par défaut, Microsoft Excel est connu pour transformer certains noms de [gènes](../../../../../c7/c4/64/6e/article-c7c4646ec597ee4642225135/README.md) en dates ou en nombres. Mark Ziemann, Yotam Eren et Assam El-Osta ont examiné les fichiers Excel joints à des articles parus de 2005 à 2015 dans 18 revues scientifiques. Parmi les articles accompagnés de listes de gènes dans ce format, 19,6 %, soit environ un cinquième, contenaient de telles erreurs. Cette proportion vaut pour les revues et la période étudiées ; elle ne décrit pas la situation actuelle. Elle porte en outre sur des fichiers Excel : elle illustre le risque lié aux conversions, mais ne mesure pas la fréquence des erreurs dans les fichiers CSV. 〔2, 4, 3, 7, 8〕

## Description des données dans un fichier séparé

Pour compenser ces manques, on peut accompagner le fichier CSV de [métadonnées](../../../../../a2/54/44/5d/article-a254445d87e5bbb2d5f752b0/README.md), c’est-à-dire d’informations qui décrivent les données. Un groupe de travail du W3C a élaboré à cette fin des recommandations, publiées en décembre 2015 selon Wikipédia. Elles définissent un modèle de tableau dans lequel des annotations peuvent s’ajouter aux données, par exemple pour décrire leur type. Ces informations peuvent se trouver dans un second fichier, au format [JSON](../../../../../ee/d6/d8/29/article-eed6d82935c6a9afe5e593e9/README.md), un format de texte structuré. Un logiciel compatible peut le chercher à une adresse construite à partir de celle du fichier CSV. Le tableau reste ainsi un simple fichier texte. Le modèle du W3C ne prévoit pas lui-même de format pour insérer des métadonnées dans le CSV, en dehors des titres de colonnes placés dans l’en-tête. Une autre initiative, Frictionless Data, propose un ensemble comparable, le Tabular Data Package, qui associe au CSV une description des types et de la structure. Elle a aussi défini une manière de décrire les variantes d’un fichier, comme son séparateur ou ses règles de guillemets. Ces solutions n’ont d’effet que si le logiciel utilisé sait lire la description. Un programme qui l’ignore ne voit que le texte du tableau. 〔2, 4〕

## Formules et sécurité

Un fichier CSV est du texte, mais un tableur peut traiter une partie de ce texte comme une instruction. Le catalogue CWE, qui recense des types de faiblesses informatiques et que gère l’organisation américaine MITRE, décrit ce problème. Lorsqu’une cellule commence par le signe égal, le tableur peut y voir une formule et exécuter un lien ou une autre commande. Le risque apparaît notamment quand une application exporte en CSV des informations saisies par des inconnus sans les contrôler. Une personne malveillante peut alors y glisser une formule, qui agira à l’ouverture du fichier par quelqu’un d’autre. Parmi les conséquences possibles, le catalogue cite la lecture de données et l’exécution de commandes non autorisées. Il ne chiffre pas la fréquence de cette faiblesse. Selon la même source, retirer le signe égal initial ou ne pas exécuter les formules de provenance douteuse gêne ces attaques. Ces précautions réduisent le danger, sans garantir une protection complète. Le contenu d’un fichier CSV de source inconnue mérite donc d’être examiné comme du texte avant toute ouverture dans un tableur. 〔9〕

## Fiche technique

- Séparateur de champs selon la RFC 4180 — Virgule 〔1〕

## Sources

1. RFC Editor · RFC 4180 · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/info/rfc4180/ — Section 2, definition of the CSV format
2. Comma-separated values - Wikipedia · web-4847f1604e6218d6 · 2026-12-26 · 0fc9c56ab9894521a56b319c1c8a20d8efda422d3f385aac21de222338ba0499 — https://en.wikipedia.org/wiki/Comma-separated\_values
3. Common Format and MIME Type for Comma-Separated Values (CSV) Files · web-1ac4881e612d4632 · 2026-12-26 · 05f902624c4f76d892cf33372395edfbf59b439835cdcfc0427e5b8158daa4af — https://www.ietf.org/archive/id/draft-shafranovich-rfc4180-bis-03.html
4. Model for Tabular Data and Metadata on the Web · web-e8b15bb5639b51b5 · 2026-12-26 · e55d28c7805c1573129336a8ae11c189e6ad48886993693799ce0d49b92feb93 — https://www.w3.org/TR/tabular-data-model/
5. R: Data Input · web-92dc370350caf2da · 2026-12-26 · 7e78a3c55e62b2cc6b5cdd2e303603edee0cdd1e423dc2286f168e1de913e8ee — https://stat.ethz.ch/R-manual/R-devel/library/utils/html/read.table.html
6. Comma-separated values — Wikipédia · web-1ef70f36ada67ec7 · 2026-12-26 · 52ecd5078071ca012325cc05de83509630588aec4b66b8b69df68be5262fef8b — https://fr.wikipedia.org/wiki/Comma-separated\_values
7. Gene name errors are widespread in the scientific literature - Universität Würzburg · web-37839d7a21e64459 · 2026-12-26 · c8bdd66460e89259202871b43d5950d7dbbbc289a549604f5dc13a60ded83524 — https://www.uni-wuerzburg.de/aktuelles/pressemitteilungen/single/news/gene-name-errors-are-widespread-in-the-scientific-literature/
8. Gene name errors are widespread in the scientific literature · PMC4994289 · 2026-12-26 · 93409d8d57fed267d70e09fd9811cf2121bd7959d7495022b66420a95b9e9c42 — https://pmc-oa-opendata.s3.amazonaws.com/PMC4994289.1/PMC4994289.1.xml
9. CWE - CWE-1236: Improper Neutralization of Formula Elements in a CSV File (5.1) · web-53f1477d20c9e961 · 2026-12-26 · 0dc635b87960def4254e79d8b6485046eef67ca11727de4b6dd9eeb405079275 — https://cwe.mitre.org/data/definitions/1236

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 1](revisions/1/README.md)
