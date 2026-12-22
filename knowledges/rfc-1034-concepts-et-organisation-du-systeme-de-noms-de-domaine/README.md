# RFC 1034 — Concepts et organisation du système de noms de domaine

La RFC 1034 présente le DNS comme un espace de noms hiérarchique auquel sont associés des enregistrements de ressources. Elle décrit le rôle des serveurs de noms et des résolveurs, qui interrogent ces serveurs pour obtenir les données demandées par les applications.

## Zones et délégations

Les données faisant autorité sont regroupées en zones. Lorsqu’une partie de l’arborescence est déléguée, les enregistrements NS de la zone parente désignent les serveurs de la zone déléguée.

## Une recherche d’adresse

Dans un exemple de la RFC, une requête d’adresse pour BRL.MIL adressée à C.ISI.EDU reçoit un renvoi vers deux serveurs faisant autorité pour MIL. Ce scénario illustre la recherche par renvois successifs, dont les messages sont spécifiés dans le document compagnon, la RFC 1035.
