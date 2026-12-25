# Acceptance scenarios for application acquisition

Before integrating acquisition changes, the supervisor reconciles the relevant target, decision, test and observed outcome for every affected row. Run the V1 suites on the committed application. These named regression cases must remain discoverable. Changing a test to accept a contrary outcome requires an explicit change of intent recorded before implementation.

| Operator or failure scenario | Expected result | V1 regression |
| --- | --- | --- |
| The initial author omits a source assessment | Keep the failed receipt, return the problem to its author and require fresh evidence before both opinions | agent-research.test_return_incorrect_initial_reference_to_author |
| A technical interruption outlasts one alert channel | Preserve each delivery independently through repair and replay | study-creation.test_incident_replay_and_independent_delivery |
| The writer repeats an identical rejected answer | Keep both charges and suspend repeated automatic work for diagnosis | agent-research.test_repeated_rejected_response_retains_both_attempts |
| The same intake is started twice | One routing turn, immutable child limits and a shared pilot ceiling | batch.test_scoped_pilots |
| A subject already exists | Report the collision before model dispatch | study-creation.test_creation_collision_prevents_dispatch |
| A new subject is accepted | First edition, decision and export agree | study-creation.test_creation_through_cli_and_handoff |
| A reviewer asks for corrections and a validator raises another issue | The writer receives both findings in sequence. New independent votes apply only to the corrected edition | study.test_two_corrections_one_publication |
| The writer lacks evidence | Retain every finding, close only a settled attempt and return to research | study.test_missing_evidence_goes_back_to_research |
| The description is inadequate | Return its reason to the writer independently of the rest of the article | study.test_correct_incomplete_lead_before_review |
| The same rejected article is returned | Stop duplicate spending and preserve unfinished work | study.test_no_retry_of_identical_draft |
| Final approval is missing | No article or handoff | study-creation.test_creation_refusal_prevents_article_and_handoff |
| A source cannot be reused | Exclude it and record the reason | study.test_no_drafting_on_warning |
| A publisher changes a cited document | Recheck the entire selection | investigation.test_rebind_requires_entire_supplied_selection |
| A report exceeds a public media limit | Use bounded research decoding only | report-pdf.test_public_measurement_and_conversion_keep_the_sixteen_page_cap |
| An observation fails transiently | Retry the observation without a second model turn | provider.test_recovers_with_one_read_only_retry_and_one_authorized_turn |
| Programme preparation loses a receipt | Confirm each original effect without duplicating any of them | study-recovery.test_lost_replies_at_every_step |
| A provider fails before submission | Reconcile only an acknowledged attempt with no publication effect | study.test_failed_dispatch_receipt |
| Dispatch loses its terminal receipt | Preserve the unresolved debit | investigation.test_interrupted |
| An existing article is enriched | Keep the prior edition and verify the resulting introduction | study.test_delivery |
| One dossier includes a sibling topic | Restrict the worker to its own route | batch.test_no_other_subject_in_scope |
| A survey has no new links | Reuse the real observations without a duplicate dispatch | batch.test_survey_without_extra_leads |
| An address is new but its passage is duplicated | Require a topical non-duplicate passage | investigation.test_no_repeated_evidence |
| A correction notice competes with relevant reports | Seek complementary studies and exclude notice titles | scholar.test_focused_complement |
| An archive object looks eligible but its metadata disagrees | Reject uncertain version, licence or identity | scholar.test_identity_rights_and_exclusions |
| A reviewer paraphrases a required question | Treat the missing answer as unresolved | study.test_paraphrase_cannot_discharge_a_question |
| The application rejects a completed source request before submission | Reconcile only the confirmed charge without a result | study.test_recover_rejected_source_turn |
| A long exact title yields no candidate | Search the same terms without requiring phrase order, retain both receipts | scholar.test_unordered_retry_after_empty_search |
| Parent reservation succeeds but the child write fails | Preserve the caps and finish the same allocation once | batch.test_spare_capacity_after_a_hold |
| Four tentative links compete with one opened citation | Prioritize the opened address during both preflight and repair | investigation.test_confirmed_links_before_speculation |
| A scientific bibliography contains unsafe or ambiguous links | Keep only unambiguous accession leads | scholar.test_bibliography_uses_only_unambiguous_labels |
| A second programme uses an active or renewed window | Deduct settled requests exactly once | study.test_settled_rounds_and_renewal |
| Prior citations fill an archive batch | Follow untried reviewer links without losing existing citations | study-diagnostics.test_fresh_referral_after_full_archive_batch |
| A navigation page shares a generic term with a compound title | Keep specific references ahead of incidental words | study-diagnostics.test_single_generic_term_cannot_displace_a_specific_reference |
| A prior passage and a new one match an objection | Count only the new one and keep both for independent review | study-diagnostics.test_forecast_matches_new_passages_only |
| Reopening a ledger changes dictionary insertion order | Keep relevant unseen links ahead of older ones | study-diagnostics.test_no_url_order_bias_or_already_seen_priority |
| Forecasting would exhaust the next link selection | Reuse the selection priority until the research round changes | study-diagnostics.test_forecast_does_not_demote_its_own_links |
| An authorized public revision needs studies without a batch | Query the approved public title alone and preserve the original commission | study-diagnostics.test_only_approved_existing_title_reaches_unrouted_literature_search |
| A reviewer changes a question from optional to essential or back | Trace each change by exact question and preserve unknowns for edited questions | study-diagnostics.test_scope_transition_requires_same_question |
| A useful reference follows menus and attempted URLs | Offer the unvisited citation and distinguish missing address from unsuccessful request | study-diagnostics.test_useful_citation_after_navigation_and_prose |
| A sitemap fails but the publisher directory works | Keep both observations and discover eligible pages | study-diagnostics.test_separate_sitemap_and_page_failure |
| A configured client answers without searching | No fabricated web result or second charge | study-diagnostics.test_no_search_receipt_no_leads |
| An old reference count survives a rewrite | Separate the latest role opinions without private payloads | study-diagnostics.test_read_only_offline_and_no_false_completion |
| Only the evidence stage can be funded | Keep the verified result and resume without reassessment after an authorized amendment | study-diagnostics.test_staged_correction_can_resume_without_repeating_assessment |
| A changed passage documents uncertainty | Recheck the relevant finding without an automatic editorial vote | study-diagnostics.test_reassess_objection_with_new_basis_without_approval |

Live acceptance includes the app's own research and request breakdown, review of completeness and sources, independent validation, publication receipt, repository transfer, regenerated Markdown, search and rendered history. Compare the fixed result with independent general and specialized references. Record shortcomings separately for lead, article, structured data and related subjects. Record actual time, turns, tokens, compactions if observable, quota windows, and remaining work. A simulated result proves only the corresponding scenario.
