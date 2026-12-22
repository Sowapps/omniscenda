# RFC 5322 — Format des messages de courrier électronique sur Internet

La RFC 5322 définit la syntaxe du contenu des messages électroniques textuels échangés entre systèmes. Cette édition remplace la RFC 2822 et met à jour la RFC 4021, consacrée à l’enregistrement des champs d’en-tête.

## Structure du message

Un message comporte une section d’en-têtes suivie, si un corps est présent, d’une ligne vide qui les sépare. Ce format concerne le contenu livré au destinataire, tandis que la RFC 5321 décrit l’enveloppe utilisée pour le transport et la livraison par SMTP.

## Adresse proposée pour les réponses

Le champ facultatif Reply-To indique la ou les adresses suggérées pour une réponse. Dans l’exemple de l’annexe A.2, Mary Smith y propose une adresse différente de celle qui figure dans le champ From.
