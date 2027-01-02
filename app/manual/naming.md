# Review a subject slug

A slug is the readable segment of a knowledge page's address. Use this review for a first publication, an import, or a correction. Give the author and independent reviewer the same evidence and checklist. The author supplies the intended subject, supported names and classification. OS applies the versioned rules. Start with the [shared terminology guide](terminology.md).

## Six checks

1. **Identity.** Write one sentence defining the subject and cite the source passage that identifies it. Compare alternative names for that subject and other meanings of the same name. Distinguish an individual, a class and the discipline that studies it.
2. **Type reuse.** Look up the applicable type, synonyms and classification references. Record whether the input is missing, the resolver missed a known type, the evidence is ambiguous, or the vocabulary lacks the class. A generic record label leaves that diagnosis open. For an organism, verify the taxon and rank against a suitable reference.
3. **Discriminating criteria.** Keep the required type and all mandatory identifiers. For each extra qualifier, name the competing meaning or documented rule that requires it. Test the candidate without that qualifier and record the distinction lost. Drop redundant descriptions. Keep required facts even on an empty instance.
4. **Established usage in each language.** Apply the shared guide to the title, type and qualifiers separately in French and English. Check that the two results identify the same subject. A shared spelling can be deliberate. Inspect the selected wording before treating a missing variant as a defect.
5. **Uniqueness and stability.** Compare normalized candidates with primary slugs, reservations and historical aliases in each language. Review both reader and export projections and the 64-character limit for new qualified slugs. For portable naming, compare the subject alone, with homonyms in reverse order and on a second installation. After a correction, follow the new and former links to the same subject and verify rollback on a practice copy. Reject any reassignment. If the candidate is too long, try a documented short name with every required qualifier intact. Keep existing ownership if evidence or rights are insufficient.
6. **Review result.** For each subject, language and criterion, record passed, failed, unresolved or inapplicable with a reason and the evidence or observation. Report any collision separately from a wording or translation defect. A missing check or unresolved fallback keeps the review open. Keep acquisition and established route ownership in place while the correction is pending.

## Work through a case

Before the independent subject check, OS normalizes a proposed descriptive class using the [reviewed reductions](class-reductions.json). A reduction applies only to a whole class, never to the subject title or a substring. Its destination must be a registered bilingual type. Add an entry only if removing the qualifier preserves the required class for that use. For instance, [GBIF](https://www.gbif.org/taxon/FN46) places Apis mellifera in Insecta. Social behaviour adds no taxonomic rank. Retain the original suggestion in the writer's private record and show the actual candidate to the reviewer.

Treat these examples as decisions to check against the active rules and ownership preview.

- **Mercure / Mercury.** A definition of the planet and a definition of the element with symbol Hg describe different subjects. Compare illustrative candidates such as `mercure-planete` and `mercure-element-chimique`, or `mercury-planet` and `mercury-chemical-element`. Removing the types leaves the same candidate within each language. Check the registered labels and actual preview before deciding. A passage on Mercury's perihelion advance describes a separate subject from the planet itself.
- **Titanic.** The James Cameron film and the film released in 1997 describe the same subject in the case set. Check the cited release year and the film type together. “Film” alone leaves other films with that title unresolved. A second spelling of the same subject does not earn another owner.
- **Saint-Aubin.** The cases for Jura and Aube give distinct Insee codes, 39476 and 10334. Check each code against the matching commune in an official citation. A place name alone, a postal code or contradictory evidence leaves the candidate unresolved. Keep the required commune identifiers even if only one Saint-Aubin is present.

Use the [reader manual](reader.md#address-changes) for authorized corrections. Use the separate [type proposal procedure](reader.md#type-proposals) when the evidence establishes a missing class.
