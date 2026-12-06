# Project schemas

The initializer creates these files with the following columns. Keep the columns stable so `sync_derived.py`, `review_lint.py`, and later updates can read the project.

## Source files (populated during screening, extraction, and synthesis)

```text
screening.csv:
record_id,study_id,title,authors,year,venue,document_type,doi,source_url,candidate_source,retrieval_date,version_relation,pass_a_decision,pass_a_reason,pass_b_decision,screening_reason,full_text_status,final_decision

evidence_table.csv:
record_id,study_id,ref_no,cite_key,title,authors,year,venue,doi,technical_route,research_question,study_type,datasets,method,comparators,outcomes,key_findings,limitations,review_relevance,evidence_strength,evidence_direction,evidence_checked,evidence_locator,methodological_quality,quality_flags,comparison_validity,citable_claim,source_url

claim_registry.csv:
claim_id,claim_type,claim,supporting_refs,contradicting_refs,boundary_conditions,confidence,partial_dependency,sensitivity_without_partial,evidence_locators,draft_section

search_log.csv:
search_id,search_mode,source,query_or_seed,search_date,start_year,end_year,filters,hit_count,records_exported_or_added,stopping_rule_note,notes

comparison_matrix.csv:
comparison_id,ref_a,ref_b,target_outcome,dataset,split,metric,adaptation_protocol,extra_data_comparable,model_scale_comparable,comparison_validity,reason

conflict_matrix.csv:
conflict_id,question,evidence_for,evidence_against_or_boundary,comparison_validity,likely_heterogeneity,synthesis,confidence

evidence_matrix_by_route.csv:
route_id,technical_route,included_refs,shared_technical_idea,synthesized_evidence,main_metrics,advantages,limitations,applicability_boundary,main_heterogeneity,confidence
```

`bibliometrics.csv` (optional for legacy projects; created for new projects):

```text
record_id,study_id,ref_no,venue,venue_type,journal_impact_factor,impact_factor_year,impact_factor_source,cas_quartile,cas_quartile_year,cas_quartile_source,conference_tier,conference_tier_source,citation_count,citation_source,citation_as_of,bibliometric_status,notes
```

## Deterministic derived files (generated via `scripts/sync_derived.py`)

Run `python scripts/sync_derived.py <project_dir>` after populating source tables and drafting prose. Do not hand-maintain duplicate rows when the script can project them deterministically:

```text
reference_map.csv:
ref_no,record_id,study_id,cite_key,title,authors,year,venue,doi,version_relation,evidence_strength,methodological_quality,source_url

claim_confidence.csv:
claim_id,claim,supporting_refs,confidence,partial_dependency,sensitivity_without_partial

coverage_audit.csv:
dimension,value,n_records,n_keep,n_strong,n_partial,share_keep,flag,notes
```

`sync_derived.py` also updates `candidate_count`, `keep_count`, `exclude_count`, `strong_count`, `partial_count`, and `final_year_complete` in `metadata.json`, and renders the numbered `## 参考文献` / `## References` list in `review_draft.md`.

## Controlled vocabularies and key column contracts

| File | Column | Allowed values / contract |
| :--- | :--- | :--- |
| `screening.csv` | `pass_a_decision` | `keep`, `exclude` |
| `screening.csv` | `pass_b_decision` | `keep`, `exclude`, `not_applicable` (use `not_applicable` when already excluded in Pass A) |
| `screening.csv` | `final_decision` | `keep`, `exclude` |
| `screening.csv` | `full_text_status` | `full_text`, `partial_text`, `abstract_only`, `metadata_only`, `not_checked` (do not put `strong`/`partial` here) |
| `screening.csv` | `version_relation` | `independent`, `primary_version`, `preprint_of_published`, `conference_precursor`, `extended_journal_version`, `duplicate` |
| `search_log.csv` | `search_mode` | `targeted`, `systematic` |
| `search_log.csv` | `records_exported_or_added` | Comma-separated IDs or ranges matching `screening.csv` (e.g., `R01, R03-R06`); every candidate should trace to a search/seed row |
| `evidence_table.csv` | `technical_route` | Normalized route key that exactly matches a `technical_route` row in `evidence_matrix_by_route.csv` |
| `evidence_table.csv` | `evidence_strength` | `strong` (full-text method + result verified), `partial` (abstract, metadata, or bounded excerpt only) |
| `evidence_table.csv` | `evidence_locator` | Concrete source location (`Sec. 4.2, Table 3, pp. 6–7`); `strong` rows must not cite only `abstract`/`highlights` |
| `evidence_table.csv` | `methodological_quality` | `high`, `moderate`, `low`, `unclear` (evaluated independently of `evidence_strength`; legacy `higher` accepted) |
| `evidence_table.csv` | `evidence_direction` | `supportive`, `mixed`, `contradictory`, `inconclusive`, `neutral` |
| `evidence_table.csv` | `comparison_validity` | `comparable`, `partially_comparable`, `not_comparable` |
| `claim_registry.csv` | `claim_type` | `route`, `comparison`, `conflict`, `boundary`, `limitation`, `coverage`, `safety`, `methodological`, `other` |
| `claim_registry.csv` | `confidence` | `high`, `moderate`, `low` (also used in `conflict_matrix.csv` and `evidence_matrix_by_route.csv`) |
| `claim_registry.csv` | `partial_dependency` | `none`, `low`, `medium`, `high` |
| `claim_registry.csv` | `evidence_locators` | Concrete `[ref] locator` pairs (e.g., `[1] Table 2, p. 5; [2] abstract`), never `"See evidence_table.csv"` |
| `comparison_matrix.csv` | `extra_data_comparable`, `model_scale_comparable` | `yes`, `no`, `partially`, `unclear`, `not_applicable` |
| `bibliometrics.csv` | `venue_type` | `journal`, `conference`, `workshop`, `conference/workshop`, `book_chapter`, `preprint`, `other` |
| `bibliometrics.csv` | `bibliometric_status` | `verified` (all applicable indicators checked), `partial` (e.g., `conference_tier` verified but `citation_count` unverified), `not_verified` (none checked), `not_applicable` (only when no indicator applies at all) |

Use `not_verified` when a bibliometric indicator cannot be checked from an authoritative source. Do not infer journal metrics (`journal_impact_factor`, `cas_quartile`) for conference or workshop papers. Citation counts must include `citation_as_of` because they change over time.
