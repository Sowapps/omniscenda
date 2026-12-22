# UTF-8

UTF-8 code chaque valeur scalaire Unicode sur un à quatre octets. Les valeurs de zéro à 127 gardent le même octet qu’en ASCII.

## Structure des suites

Dans une suite de plusieurs octets, les premiers bits du premier octet signalent combien d’octets composent la suite. Les octets qui suivent commencent tous par les deux bits 10.

## Suites exclues

Pour une valeur donnée, une suite plus longue que nécessaire est invalide. Les points de code U+D800 à U+DFFF, réservés aux substituts d’UTF-16, sont exclus de l’encodage direct en UTF-8.
