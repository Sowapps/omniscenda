# RFC 5321 — Transport du courrier électronique par SMTP

[Catalogue](../../../../../README.md) · [Informatique](../../../../../navigation/informatique/README.md) · [RFC](../../../../../navigation/informatique/rfc.md)

La RFC 5321 spécifie le protocole de base qui transporte le courrier électronique entre systèmes sur Internet. Cette édition remplace la RFC 2821 et met à jour la RFC 1123. 〔1〕

## Enveloppe et contenu

Avec MAIL, le client fournit le chemin de retour, qui peut être vide pour certaines notifications. Une ou plusieurs commandes RCPT désignent les destinataires de l’enveloppe. Le client transmet le contenu après acceptation de DATA. La RFC 5322 définit la syntaxe des en-têtes et du corps du message. MIME permet de structurer ce corps. 〔1〕

## Choix du serveur de courrier

Le client SMTP recherche les enregistrements MX du domaine destinataire, dont le format est défini par la RFC 1035. Après résolution des éventuels alias, si la recherche DNS aboutit à une liste de MX vide, le client suppose un MX de préférence 0 visant le nom résolu. Entre deux hôtes annoncés avec des préférences de 10 et de 20, celui de préférence 10 est prioritaire. 〔1〕

## Fiche technique

- Date de publication — octobre 2008 〔1〕

## Sources

1. RFC Editor, Simple Mail Transfer Protocol · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc5321.txt — En-tête et résumé, § 1.1–1.2, § 2.3.1, § 2.3.9, § 3.3, § 4.1.1.2 et § 5.1

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
