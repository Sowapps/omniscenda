# Annotation bio-informatique

[Catalogue](../../../../../README.md) · [Bio-informatique](../../../../../navigation/bio-informatique/README.md) · [Méthodes et ressources](../../../../../navigation/bio-informatique/methodes-et-ressources.md)

L’annotation bio-informatique consiste à repérer des éléments dans une séquence biologique et à leur associer des informations sur leur organisation ou leur fonction. Cette démarche d’analyse s’applique aussi bien à des génomes entiers qu’à des séquences de protéines. Dans un génome, on distingue deux volets complémentaires : l’annotation structurale décrit où se trouvent les éléments et comment ils sont organisés, tandis que l’annotation fonctionnelle indique ce que l’on sait ou ce que l’on suppose de leur rôle. 〔1, 2, 3〕

## Repérage et organisation des éléments

Sur un génome assemblé, l’annotation structurale délimite, par exemple, les régions correspondant à des gènes. Elle peut aussi localiser des promoteurs, des régions d’ADN qui permettent le démarrage de la transcription, c’est-à-dire la production d’un ARN à partir de l’ADN. L’annotation décrit également l’organisation des transcrits des gènes. Lors de l’épissage, les introns sont retirés de l’ARN précurseur ; les exons retenus se retrouvent dans le transcrit mature. Un même gène peut donner plusieurs formes de transcrits selon les segments conservés. Dans ce contexte, le mot « structurale » désigne donc l’organisation le long de la séquence, et non la forme d’une molécule dans l’espace. Pour établir cette organisation, on peut combiner des prédictions tirées de la séquence elle-même, des comparaisons avec des séquences déjà connues et des observations expérimentales de l’ARN. Le consortium GENCODE décrit, pour les génomes humain et murin, une démarche qui associe analyses informatiques et examen par des spécialistes. Le repérage, la description et le classement d’une région s’éclairent alors mutuellement, plutôt que de former des étapes strictement séparées. 〔1, 4, 5, 2, 6〕

## Attribution d’une fonction

Localiser un gène ou un segment de protéine ne suffit pas à savoir à quoi il sert. Une annotation fonctionnelle peut décrire le rôle d’un ARN qui n’est pas traduit en protéine : un ARN ribosomique, par exemple, participe à la fabrication des protéines. Pour une protéine, l’annotation peut préciser la réaction qu’elle catalyse ou le processus biologique auquel elle participe. Dans la base UniProt, des spécialistes examinent les publications scientifiques et rattachent leurs résultats aux fiches des protéines concernées. L’information peut être rédigée en texte libre ou exprimée à l’aide d’un vocabulaire normalisé, comme la Gene Ontology, qui permet de décrire des fonctions comparables avec les mêmes termes. Pour les protéines peu étudiées, la base peut proposer une fonction par comparaison avec des protéines mieux connues. Une telle attribution reste une prédiction pour la protéine annotée, même si la fonction a été observée expérimentalement chez la protéine de référence. Dans leur étude de 2021 sur la zostère marine, les auteurs ont ainsi attribué au moins une fonction possible à 20 665 des 21 483 gènes codant des protéines (96,2 %) à partir de ressemblances avec des protéines connues. Ce pourcentage mesure la couverture de l’annotation par similarité, non la part des fonctions démontrées chez la zostère. 〔1, 5, 3, 6〕

## Révision et diffusion

Une annotation peut changer sans que la séquence de référence soit modifiée : de nouvelles observations peuvent faire apparaître des transcrits manquants ou conduire à revoir les limites d’un élément. GENCODE illustre ce travail dans la durée. Lancé en 2003 pour annoter une partie du génome humain de référence, le projet a étendu son champ à l’ensemble de ce génome en 2007, puis au génome de référence de la souris en 2012. Le consortium a notamment décrit l’ajout de formes de transcrits issues de l’épissage alternatif après le réexamen ciblé de certains gènes humains à partir de nouvelles données sur l’ARN. Les versions successives de l’annotation GENCODE sont diffusées notamment dans des navigateurs génomiques, qui permettent de consulter les annotations en regard de la séquence de référence. Ces révisions comptent aussi pour les travaux qui réutilisent les annotations : une erreur peut se transmettre à des analyses ultérieures. 〔2, 1〕

## Sources

1. Review on the Computational Genome Annotation of Sequences Obtained by Next-Generation Sequencing · PMC7565776 · 2026-12-30 · e1169da2e4eb4bb584808b9ed791dc29225c50fbce0fd3176801b8d6f91e4bc6 — https://pmc-oa-opendata.s3.amazonaws.com/PMC7565776.1/PMC7565776.1.xml
2. GENCODE reference annotation for the human and mouse genomes · PMC6323946 · 2026-12-30 · 53e06d0e0ddd25b019e8053c188a20ff04f386af670debd35b0d739d80ebc493 — https://pmc-oa-opendata.s3.amazonaws.com/PMC6323946.1/PMC6323946.1.xml
3. UniProt: the Universal Protein Knowledgebase in 2025 · PMC11701636 · 2026-12-30 · 49cde7516c4d9d0e4e7b8fc01c94bc52864a1c987714becdf732472640031ca8 — https://pmc-oa-opendata.s3.amazonaws.com/PMC11701636.1/PMC11701636.1.xml
4. 15.3 Eukaryotic Transcription - Biology 2e \| OpenStax · web-ee8bd30506a7f165 · 2026-12-30 · 54bbda9358a444695e37edca6c0960668787505bd637dd3688cf0e0761fefdbb — https://openstax.org/books/biology-2e/pages/15-3-eukaryotic-transcription
5. 15.4 RNA Processing in Eukaryotes - Biology 2e \| OpenStax · web-e388d5fe3d53c627 · 2026-12-30 · 08da43a099e175f012cebecda859fe1e969a890cb49286a6436a061467ab4515 — https://openstax.org/books/biology-2e/pages/15-4-rna-processing-in-eukaryotes
6. Improved chromosome-level genome assembly and annotation of the seagrass, Zostera marina (eelgrass) · PMC8482049 · 2026-12-30 · 854b668c1fcf1fedf888d3734066ba919664e3b7b5114b00711ceeb7ce653fef — https://pmc-oa-opendata.s3.amazonaws.com/PMC8482049.1/PMC8482049.1.xml

## Versions et données

- [Fiche structurée (JSON)](record.json)
- [Historique (JSON)](history.json)
