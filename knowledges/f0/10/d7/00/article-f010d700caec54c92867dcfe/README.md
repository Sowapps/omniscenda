# RFC 5322 — Format des messages de courrier électronique sur Internet

[Catalogue](../../../../../README.md) · [Informatique](../../../../../navigation/informatique/README.md) · [RFC](../../../../../navigation/informatique/rfc.md)

La RFC 5322 définit la syntaxe du contenu des messages électroniques textuels échangés entre systèmes. Cette édition remplace la RFC 2822 et met à jour la RFC 4021, consacrée à l’enregistrement des champs d’en-tête. Cette syntaxe commune permet à des logiciels et à des systèmes différents d’interpréter un même message de la même façon. Elle ne prouve toutefois pas l’identité de l’expéditeur affiché, dont l’adresse peut être falsifiée. 〔1, 2, 3〕

## Structure du message

Un message comporte une section d’en-têtes suivie, si un corps est présent, d’une ligne vide qui les sépare. Ce format concerne le contenu livré au destinataire, tandis que la [RFC 5321](../../../../../f4/0c/bf/b7/article-f40cbfb7db3242c080cc6fdb/README.md) décrit l’enveloppe utilisée pour le transport et la livraison par SMTP. 〔1〕

## Adresse proposée pour les réponses

Le champ facultatif Reply-To indique la ou les adresses suggérées pour une réponse. Dans l’exemple de l’annexe A.2, Mary Smith y propose une adresse différente de celle qui figure dans le champ From. 〔1〕

## Champs obligatoires et identifiant du message

Deux informations seulement sont exigées dans tous les en-têtes : la date d’origine du message et l’adresse de son auteur, inscrite dans le champ From. Du point de vue de la syntaxe, les autres champs sont facultatifs, y compris ceux qui nomment les destinataires ou l’objet. Un message sans objet peut donc être parfaitement conforme. Le champ From peut contenir plusieurs adresses si le message a plusieurs auteurs. Le champ Sender sert alors à désigner celui qui l’a réellement expédié. Un message peut aussi porter un identifiant, placé dans le champ Message-ID. Il ressemble à une adresse électronique entre chevrons, mais il désigne le message et non une personne. Le programme qui le crée doit garantir qu’il est unique au monde. Une méthode conseillée consiste à placer à droite du signe @ le nom de domaine de la machine, et à gauche une combinaison de la date, de l’heure et d’un autre élément unique sur cette machine. 〔4, 5〕

## Copie cachée et confidentialité

Le champ Bcc, ou copie cachée, contient les adresses de destinataires qui ne doivent pas être révélées aux autres. La norme admet plusieurs manières de l’employer. Le logiciel peut supprimer cette ligne de tous les exemplaires envoyés. Il peut aussi la retirer des exemplaires destinés aux personnes visibles et la conserver dans une copie distincte, réservée aux destinataires cachés. Enfin, un champ Bcc vide peut signaler qu’il y a eu des copies cachées, sans dire à qui. Chaque choix a ses risques. Si la ligne disparaît partout, rien n’avertit explicitement le destinataire caché de sa situation : en répondant à tous, il peut révéler qu’il a reçu le message. Si la copie distincte énumère tous les destinataires cachés, ceux-ci voient les adresses les uns des autres. La discrétion dépend donc du logiciel employé et du comportement des destinataires, et pas seulement de la présence du champ. 〔4〕

## Longueur des lignes et syntaxe ancienne

Chaque ligne d’un message doit compter au plus 998 caractères, sans les deux caractères de contrôle qui marquent sa fin. Il est en outre recommandé de ne pas dépasser 78 caractères. La première limite tient aux nombreux logiciels qui ne savent pas envoyer, recevoir ou stocker des lignes plus longues. La seconde évite que certains programmes d’affichage tronquent le texte ou le coupent mal. Ces limites portent sur chaque ligne, et non sur la longueur totale du message. Un champ d’en-tête trop long peut être réparti sur plusieurs lignes : c’est le repli. La coupure se place devant une espace ou une tabulation, aux endroits où la syntaxe l’autorise. Le logiciel qui lit le message réunit ensuite les morceaux pour interpréter le champ comme une seule ligne. Le format distingue aussi ce qu’un logiciel peut écrire de ce qu’il doit savoir lire. Certaines formes issues d’anciennes versions ou d’usages répandus sont dites obsolètes. Un projet de révision de la norme, distinct de l’édition décrite ici, en expose clairement le principe : il est interdit de les produire, mais un récepteur conforme doit les accepter. L’année écrite avec deux chiffres en est un exemple. Cette règle permet de lire des messages anciens sans perpétuer des formes sources d’erreurs. 〔4, 6〕

## Caractères, pièces jointes et stockage

Dans ce format de base, les champs d’en-tête s’écrivent avec les caractères US-ASCII, un jeu réduit qui ne comprend pas les lettres accentuées. Un procédé de codage permet néanmoins de représenter d’autres caractères : le nom du jeu utilisé, la méthode de codage et le texte codé sont inscrits à la suite, puis le logiciel de lecture peut reconstituer le texte. Les documents cités ici ne permettent pas de préciser dans quelles conditions des en-têtes peuvent contenir directement des lettres accentuées, sans ce codage. La norme traite le corps comme de simples lignes de texte, dont elle n’interprète pas le contenu. Les pièces jointes relèvent d’un ensemble de règles complémentaires, appelé MIME, qui permet de les inclure dans le message. Le format concerne surtout les messages en transit et n’impose pas la façon de les conserver. Dans un billet consacré aux formats de courriel, la Bibliothèque du Congrès des États-Unis le compare au tronc d’un arbre dont les formats de stockage seraient les branches. Les fichiers EML conservent en général un message chacun, alors que ceux de la famille MBOX réunissent tous les messages d’un dossier. 〔6, 5, 2〕

## Fiabilité de l’expéditeur affiché

L’adresse visible dans le champ From peut différer de celle qui figure sur l’enveloppe de transport. Cet écart a des usages légitimes, comme les alias, mais il facilite aussi l’usurpation d’identité. Un message bien formé n’est donc pas nécessairement authentique. Des protocoles distincts ajoutent des contrôles. SPF et DKIM authentifient des noms de domaine, sans être directement liés à celui du champ From. DMARC s’appuie sur eux pour vérifier ce domaine précis. Son propriétaire publie la politique qu’il souhaite voir appliquée aux messages qui échouent au contrôle, mais le serveur destinataire n’est pas tenu de la suivre. La spécification de DMARC reconnaît ses limites : elle ne traite ni les domaines visuellement proches d’un nom connu, ni les noms trompeurs affichés à côté de l’adresse. L’interprétation de la syntaxe compte également. Un message ne doit comporter qu’un seul champ From. Or, au moment de l’étude « Weak Links in Authentication Chains », certains services acceptaient des messages qui en contenaient plusieurs. L’adresse contrôlée pouvait alors différer de l’adresse affichée. Ses auteurs ont testé 30 services de messagerie et 23 logiciels de courrier, tous vulnérables à au moins une partie des attaques essayées. Ils ont signalé les failles aux fournisseurs de services concernés. Leur résultat vaut pour les produits et les versions testés, et non pour leur état actuel. Il ne mesure pas la fréquence des usurpations et ne dit pas si les failles ont été corrigées depuis. 〔5, 3〕

## Fiche technique

- Date de publication — octobre 2008 〔1〕

## Sources

1. RFC Editor, Internet Message Format · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc5322.txt — En-tête et résumé, § 1.1, § 2.1, § 3.6.2, § 7.2 et annexe A.2
2. Shaking the Email Format Family Tree \| The Signal · web-a55600dfa07b89e3 · 2026-12-26 · 3e7f979bd4c768669bfc4f4e6a3f98959c29824d20e3da9af88390a8110d1350 — https://blogs.loc.gov/thesignal/2014/04/shaking-the-email-format-family-tree/
3. RFC 9989: Domain-Based Message Authentication, Reporting, and Conformance (DMARC) \| RFC Editor · web-260113ed24b875d2 · 2026-12-26 · a523b1f38735d14b2539f90bbfa194f3f0f5d1fa0ff79e2436c0036f4cf64ec4 — https://www.rfc-editor.org/info/rfc9989/
4. RFC 5322 - Internet Message Format · web-60a784b1da95198e · 2026-12-26 · ac8db18929187e22b84ec185c39596183dc72f8be806ad86cb520c2808d1d9bb — https://greenbytes.de/tech/specs/rfc5322.html
5. \[2011.08420\] Weak Links in Authentication Chains: A Large-scale Analysis of Email Sender Spoofing Attacks · web-9d93934668599b7b · 2026-12-26 · 40464eb5219d03af0c2c6c19687ee2c31d506ea5096e053171f2e79d9f6dfdaa — https://ar5iv.labs.arxiv.org/html/2011.08420
6. Internet Message Format · web-94651877775b9a2c · 2026-12-26 · bcea29e1ff13530125b237686ba73c8e282e84eec90f4a9ecf677a8847ca8017 — https://www.ietf.org/archive/id/draft-ietf-emailcore-rfc5322bis-12.html

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
- [Version 1](revisions/1/README.md)
