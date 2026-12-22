# RFC 5321 — Transport du courrier électronique par SMTP

La RFC 5321 spécifie le protocole de base qui transporte le courrier électronique entre systèmes sur Internet. Cette édition remplace la RFC 2821 et met à jour la RFC 1123.

## Enveloppe et contenu

Avec MAIL, le client fournit le chemin de retour, qui peut être vide pour certaines notifications. Une ou plusieurs commandes RCPT désignent les destinataires de l’enveloppe. Le client transmet le contenu après acceptation de DATA. La RFC 5322 définit la syntaxe des en-têtes et du corps du message. MIME permet de structurer ce corps.

## Choix du serveur de courrier

Le client SMTP recherche les enregistrements MX du domaine destinataire, dont le format est défini par la RFC 1035. Après résolution des éventuels alias, si la recherche DNS aboutit à une liste de MX vide, le client suppose un MX de préférence 0 visant le nom résolu. Entre deux hôtes annoncés avec des préférences de 10 et de 20, celui de préférence 10 est prioritaire.
