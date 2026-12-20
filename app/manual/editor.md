# Edit relations and page composition

Open a draft you own in the contribution workspace and follow **Relations and needs** or **Composition**. The views use the office session, language and domain. Sign in with your personal key through the office shell. The same browser session provides access to the authorized operations.

| View | Permission and starting point |
| --- | --- |
| `/contribute/{id}/relations` | L01 on an editable draft. L02 saves answers. L03 and A19 together submit a saved gap. P05 supplies suggestions for attached evidence IDs. |
| `/contribute/{id}/composition` | C01 on your proposal. C02 previews and saves composition on a draft or changes-requested proposal. |
| **Media editions** within Composition | C04 reads authorized edition metadata. C03 declares an edition against trusted local custody. |

## Relations and needs

1. Select the applicable subject types and choose **Load questions for these types**. The common questions are always present. Existing answers stay attached to their question while you work. Saving replaces the recorded answers for the selected questionnaire.
2. Choose an answer for each question you reviewed. Describe the scope checked and the reason for the answer. Save a partial review by leaving unfinished questions unanswered.
3. For a finding, choose a mention, relation or classification. Record the identity explanation and an exact subject ID for a known subject, candidate IDs for an ambiguity, or a gap qualification and question. For gaps, assess impact, uncertainty, cost, granularity and follow-up. For an asserted relation or classification to a known subject, or for a supported absence, cite independently authenticated retained evidence attached to the draft. Enter the evidence ID and an exact citation locator.
4. Save the answers with a reason. The response identifies the resulting draft revision and any questions still unanswered.
5. For a saved gap marked **Investigate**, select it under **Request investigation**, enter a reason and submit it explicitly. The receipt gives a private request ID. Further review, prioritization and launch follow the acquisition workflow.

The questionnaire uses the current draft revision. If another edit wins, the form keeps its working values until you confirm a reload. Review the current answers before trying again. A successful save updates the draft while publication still depends on the proposal decision.

## Composition

1. Start from the attached composition or the trusted baseline provided for the proposal. Edit the title and add blocks at the top level, inside a section or inside a layout. Use **Move up** and **Move down** to reorder siblings or **Move into** to change the parent. Fill each group with at least one block.
2. Write paragraphs and headings in French, English or both. Use page inclusions for whole pages or keyed blocks, and reference lists for configured groups or related collections. Supply exact source identifiers. Choose supported content providers for the page's subject binding.
3. To add a figure, provide the media asset and rendition IDs. Look up an edition with C04. An empty edition field leaves the previous compatible pin or the current edition to server selection. Enter a revision for an exact pin. A fragment uses a page, region or time range and an exact edition. Supply alternative text for informative figures. The server verifies media and permissions during preview.
4. Enter a reason and choose **Preview**. The preview shows the authoring structure, references, media pins and affected surfaces. Referenced content and media appear as labeled placeholders. The public reader resolves their content during projection.
5. Choose **Save this composition** to apply that exact preview. Editing any field requires a fresh preview. If another tab changes the proposal or a trusted dependency changes, the server can reject the operation. Your working copy stays visible. Preview again after dependent data are corrected, or reload the current draft when ready to abandon the local edits.

After saving either view, use **Track draft** and run the normal proposal check again before submission.

## Declare a local media edition

Use **Media editions** to look up an asset or declare a new revision. For creation use expected revision 0. For an update use the current edition revision and submit the full rendition list. Supply the trusted local rendition and rights evidence IDs with exact revisions, the license, flags, and validity interval as Unix seconds. Include the approved parent edition and rendition for a derivative. A declaration records metadata. The trusted custody workflow provisions the underlying file and evidence.
