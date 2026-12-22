# RFC 5322 — Format des messages de courrier électronique sur Internet

[Catalogue](../../../../../README.md) · [Informatique](../../../../../navigation/informatique/README.md) · [RFC](../../../../../navigation/informatique/rfc.md)

La RFC 5322 définit la syntaxe du contenu des messages électroniques textuels échangés entre systèmes. Cette édition remplace la RFC 2822 et met à jour la RFC 4021, consacrée à l’enregistrement des champs d’en-tête. 〔1〕

## Structure du message

Un message comporte une section d’en-têtes suivie, si un corps est présent, d’une ligne vide qui les sépare. Ce format concerne le contenu livré au destinataire, tandis que la RFC 5321 décrit l’enveloppe utilisée pour le transport et la livraison par SMTP. 〔1〕

## Adresse proposée pour les réponses

Le champ facultatif Reply-To indique la ou les adresses suggérées pour une réponse. Dans l’exemple de l’annexe A.2, Mary Smith y propose une adresse différente de celle qui figure dans le champ From. 〔1〕

## Fiche technique

- Date de publication — octobre 2008 〔1〕

## Sources

1. RFC Editor, Internet Message Format · Relevé documentaire du 21 décembre 2026 — https://www.rfc-editor.org/rfc/rfc5322.txt — En-tête et résumé, § 1.1, § 2.1, § 3.6.2, § 7.2 et annexe A.2

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
