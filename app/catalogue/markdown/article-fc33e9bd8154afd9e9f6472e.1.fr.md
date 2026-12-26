# Processeur

[Catalogue](../../../../../README.md) · [Informatique](../../../../../navigation/informatique/README.md) · [Matériel](../../../../../navigation/informatique/materiel.md)

En informatique, le processeur central, ou CPU, est le composant électronique qui exécute les instructions des programmes. Il effectue notamment des calculs et des opérations logiques, et commande des échanges avec les périphériques. Il se distingue de la mémoire principale, qui sert à stocker des instructions et des données. Dans la plupart des ordinateurs modernes, le processeur central prend la forme d’un microprocesseur, généralement réalisé sur une seule puce. Celle-ci peut réunir plusieurs unités de traitement, appelées cœurs. 〔1, 2〕

## Des circuits séparés à la puce

Avant le microprocesseur, même de petits ordinateurs pouvaient nécessiter plusieurs cartes portant de nombreux circuits intégrés. L’intégration du processeur sur une ou quelques puces a contribué à réduire le coût du calcul. Les modèles à une seule puce ont aussi réduit le nombre de connexions électriques susceptibles de tomber en panne. L’article « Microprocessor » de Wikipédia indique que l’Intel 4004, conçu pour Busicom, a été commercialisé en 1971. Il distingue ce lancement commercial du débat sur l’attribution de l’invention du microprocesseur. La miniaturisation et la standardisation ont étendu l’usage des processeurs bien au-delà des ordinateurs, jusque dans les automobiles et les téléphones. 〔1, 2〕

## Exécution des instructions

Dans le cycle d’instruction, le processeur lit une instruction en mémoire, la décode pour déterminer l’opération demandée, puis l’exécute. Le compteur ordinal est le registre qui indique l’adresse de la prochaine instruction à lire. Lors du décodage, une partie de l’instruction désigne souvent l’opération, tandis que d’autres bits peuvent préciser les valeurs à traiter ou l’endroit où les trouver. Le jeu d’instructions définit les opérations que le logiciel peut demander au processeur, par exemple additionner des nombres, les comparer ou poursuivre le programme à un autre endroit. Le résultat peut être placé dans un registre, petite mémoire interne rapidement accessible, ou écrit en mémoire principale. 〔1〕

## Cadence, mémoire et parallélisme

Dans la plupart des processeurs, un signal d’horloge cadence les opérations. Sa fréquence ne suffit pas à comparer les performances : selon la conception du processeur, le débit d’instructions par cycle peut varier. Le pipeline, ou exécution en chaîne, fait se chevaucher les étapes de traitement d’instructions successives. Certains cœurs disposent de plusieurs unités d’exécution et peuvent traiter en parallèle des instructions qui ne dépendent pas les unes des autres. Une autre forme de parallélisme consiste à répartir les tâches entre plusieurs cœurs. Enfin, lorsque le processeur doit attendre des données ou des instructions, ses unités de calcul peuvent rester inoccupées. Les mémoires caches réduisent cette attente en conservant près des cœurs des copies d’informations de la mémoire principale dans des mémoires plus petites et plus rapides. 〔1〕

## Calcul embarqué et circuits spécialisés

Un processeur peut partager le traitement avec un circuit spécialisé. Dans l’étude « FPGA-Microprocessor Based Sensor for Faults Detection in Induction Motors Using Time-Frequency and Machine Learning Methods », les auteurs ont associé un microprocesseur ARM et un FPGA, un circuit dont la logique est reconfigurable, sur une même carte pour diagnostiquer des défauts de moteurs asynchrones. Leur dispositif analyse des images infrarouges et des mesures de courant pour distinguer le fonctionnement normal de plusieurs types de défauts. Les essais de diagnostic ont utilisé les données de deux bancs d’essai. Les auteurs rapportent séparément que certains algorithmes se sont exécutés plus vite sur les modules spécialisés du FPGA que sur le microprocesseur ARM du même système. La comparaison porte sur ces traitements et ce montage, non sur la vitesse des FPGA et des processeurs en général. 〔3〕

## Sources

1. Central processing unit - Wikipedia · web-da895a704499d9d7 · 2026-12-26 · 5b5ff247ac84673aeb98c687a755dfa9fdbacdd5bcb570c307f0f736edb9c26d — https://en.wikipedia.org/wiki/Central\_processing\_unit
2. Microprocessor - Wikipedia · web-cc7645904cee06a3 · 2026-12-26 · bb4998a2a67f8fe0fb99ca2464a5861c8410e34ceecd5c5e61f2d6190f5a6d1a — https://en.wikipedia.org/wiki/Microprocessor
3. FPGA-Microprocessor Based Sensor for Faults Detection in Induction Motors Using Time-Frequency and Machine Learning Methods · PMC11054184 · 2026-12-26 · a2bf1f21d5db74411356c8a129f755e43574ee238f79eeb4434797f95a85500e — https://pmc-oa-opendata.s3.amazonaws.com/PMC11054184.1/PMC11054184.1.xml

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
