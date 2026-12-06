# Lit Review v2 workflow

## Project brief

Capture these fields before searching:

- topic and research questions;
- start and end years plus a cutoff date;
- eligible document types;
- technical focus or a request to infer routes from the candidate set;
- inclusion and exclusion criteria;
- search mode (`targeted` by default);
- output format and optional project location;
- supplied PDFs, DOI records, or seed references.

The default mode is a targeted evidence review. Record the source of every candidate family and a practical stopping rule in `search_log.csv`, and list the exported `record_id` values (`R01, R03-R06`) in `records_exported_or_added` so every candidate in `screening.csv` has traceable provenance. Do not report a fabricated total hit count when a search engine or venue page does not expose one.

## Screening

Pass A answers whether the paper is directly relevant and has a minimum evidence basis. If Pass A excludes a candidate (`pass_a_decision = exclude`), set `pass_b_decision = not_applicable` and record `pass_a_reason`. Pass B (`pass_a_decision = keep`) verifies publication type, year, method clarity, empirical results, duplicate or precursor relationships, and source checkability; if Pass B excludes a candidate, set `pass_b_decision = exclude` and explain why in `screening_reason`. Set `full_text_status` to `full_text`, `partial_text`, `abstract_only`, `metadata_only`, or `not_checked`.

## Evidence extraction and quality red lines

For every kept paper, fill `evidence_table.csv` following five mandatory quality rules:

1. **No cross-row boilerplate**: Record paper-specific `datasets` (e.g., `SPEED+`, `LibriSpeech test-clean`, or `not_verified (abstract only)`), `comparators`, `outcomes`, and `limitations`. Never paste one generic sentence across all rows.
2. **Distinct column roles**: Keep `method` (architecture/algorithm and training/adaptation protocol), `key_findings` (specific quantitative or qualitative results under stated conditions), and `citable_claim` (one bounded synthesis takeaway) distinct—never copy-paste the same text across all three columns.
3. **Strict `strong` locator gate**: Use `strong` only when accessible full-text sections, pages, tables, or figures were inspected, and cite them explicitly in `evidence_locator` (e.g., `Sec. 4.2, Table 3, pp. 6–7`). If only an abstract, highlights box, or metadata page was checked, you must set `evidence_strength = partial`—even when headline numbers appear in the abstract—and write both `verified:` and `not_verified:` blocks in `evidence_checked`:

```text
verified: Official title, venue, and abstract result (mean error 8.9 deg on HIL test).
not_verified: Full ablation table, dataset split sizes, and optimizer schedule.
```

4. **Independent methodological quality (4-point rubric)**: Rate `methodological_quality` (`high`, `moderate`, `low`, `unclear`) separately from `evidence_strength` across four criteria: (a) evaluation realism (real/field/hardware validation vs synthetic-only), (b) baseline and ablation completeness, (c) split/leakage and protocol transparency, and (d) error/uncertainty/limitation reporting. A fully open PDF with weak baselines and synthetic-only tests can be `strong` + `low`/`moderate`; a paywalled study with rigorous hardware-in-the-loop validation noted in the abstract can be `partial` + `moderate` (or `unclear`).
5. **Normalized route keys**: Set each row's `technical_route` to the exact canonical route name used in `evidence_matrix_by_route.csv`.

## Degraded-mode and paywall SOP

- **Real author names required**: Always extract actual author names (from publisher headers, DOI/Crossref metadata, DBLP, or official proceedings). Never write placeholders like `"Authors listed on Elsevier official record"`. If basic bibliographic identity (title, real authors, year, venue) cannot be verified from any authoritative source, exclude the record in Pass B (`unverifiable bibliographic record`).
- **Paywalled full text**: Set `full_text_status = abstract_only` (or `partial_text`), `evidence_strength = partial`, and mark uncheckable inner details explicitly as `not_verified (paywalled full text)` instead of inventing generic filler.
- **Unavailable bibliometric APIs**: Leave unverified numeric cells blank, record the attempted source and date, and set `bibliometric_status = not_verified` (or `partial` when `conference_tier` is verified from official proceedings while `citation_count` is unavailable; reserve `not_applicable` for cases where no indicator applies at all).

## Synthesis, deterministic sync, and lint

1. Register synthesis claims in `claim_registry.csv` before writing prose. Populate concrete `[ref] locator` pairs in `evidence_locators` (never `"See evidence_table.csv"`), claim-specific `sensitivity_without_partial`, and `contradicting_refs` / `boundary_conditions`.
2. Ensure every kept reference appears in at least one row of `evidence_matrix_by_route.csv`, and use `comparison_matrix.csv` / `conflict_matrix.csv` for protocol-checked comparisons and heterogeneity analysis.
3. Write `review_draft.md` citing every kept study individually in the analytical sections (do not mask uncited papers behind a single `[1]–[N]` catch-all range).
4. Run `scripts/sync_derived.py <project_dir>` to deterministically generate `reference_map.csv`, `claim_confidence.csv`, `coverage_audit.csv`, `metadata.json` counts, and the formatted `## 参考文献` / `## References` list in `review_draft.md`.
5. Run `scripts/review_lint.py <project_dir>` and resolve all errors and warnings before delivery.

See [references/mini-example.md](mini-example.md) for a two-study calibration example.

## Example starting prompt

```text
Start a targeted evidence review with lit-review-v2 (in Codex: $lit-review-v2).

Topic: [topic]
Years: [start–end]
Document types: journal / conference
Focus: [focus, or infer the main technical routes]
Inclusion: directly relevant, clear method, empirical result
Exclusion: review/commentary, duplicate, weakly related, no verifiable result
Search mode: targeted
Output format: Markdown
Project location: [optional; defaults to the current workspace]

Build the candidate set and search_log provenance, run two-stage screening, fill paper-specific evidence_table rows (decoupling evidence_strength from methodological_quality), synthesize normalized routes and conflicts, register claims with concrete locators, write the draft citing every kept paper, run sync_derived.py to populate derived tables and the reference list, and pass review_lint.py. Do not present the result as a systematic review.
```

## Publication-ready pass

Standard drafts already include a complete numbered reference list via `sync_derived.py`. An optional publication-ready editing pass can refine the formal title, structured abstract, keywords, section transitions, or journal-specific citation formatting while preserving `reference_map.csv` and claim boundaries.
