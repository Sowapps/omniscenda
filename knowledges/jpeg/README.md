# JPEG

Le codage JPEG séquentiel de base compresse avec perte des images fixes en tons continus, qu’elles soient en couleurs ou en niveaux de gris.

## Codage et restitution

Ce mode emploie, parmi ses opérations, la transformée en cosinus discrète, appelée DCT. Au décodage, la récupération de toutes les informations de départ n’est pas garantie. Cette propriété est décrite ici pour le mode séquentiel de base.

## Effet du réenregistrement

Après modification d’une photographie, l’enregistrer de nouveau avec une compression JPEG avec perte peut dégrader davantage les données de l’image. Ce risque vient du nouveau codage lors de l’enregistrement.
