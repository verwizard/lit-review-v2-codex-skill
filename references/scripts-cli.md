# Script CLI Reference

All helper scripts use only the Python standard library and run from any working directory when invoked via `<skill_dir>/scripts/<script_name>.py`. Skip these scripts for brief inline questions that do not need a persisted review folder.

## 1. Initialize a blank project (`init_review_project.py`)

```bash
python "<skill_dir>/scripts/init_review_project.py" \
  --output "<project_dir>" \
  --topic "<topic>" \
  --start-year <YYYY> \
  --end-year <YYYY> \
  --cutoff-date <YYYY-MM-DD> \
  [--search-mode targeted|systematic] \
  [--lang auto|zh|en] \
  [--review-type "<custom review label>"]
```

- Refuses to overwrite a non-empty `--output` directory (exit code non-zero).
- `--search-mode`: defaults to `targeted`. Use `systematic` only when the user supplies a reproducible systematic-search protocol and complete export records.
- `--lang`: defaults to `auto` (selects Chinese headings when `--topic` contains CJK characters, otherwise English headings). Pass `zh` or `en` to force draft heading language.
- Writes `metadata.json` (computing `final_year_complete` from `--cutoff-date` and `--end-year`), UTF-8-BOM (`utf-8-sig`) CSV headers for all tables in `scripts/schema.py`, and a language-matched `review_draft.md` skeleton.

## 2. Synchronize derived tables and bibliography (`sync_derived.py`)

```bash
python "<skill_dir>/scripts/sync_derived.py" "<project_dir>" [--assign-missing-refs] [--no-draft-refs]
```

Run after filling source tables (`screening.csv`, `evidence_table.csv`, `claim_registry.csv`, `bibliometrics.csv`) and drafting `review_draft.md`:

- `--assign-missing-refs`: assigns sequential `[N]` numbers (continuing past the highest existing `ref_no`) to any `evidence_table.csv` rows with an empty `ref_no`, preserving old numbers during incremental updates, and syncs `ref_no` into `bibliometrics.csv`.
- Deterministically regenerates `reference_map.csv`, `claim_confidence.csv`, and `coverage_audit.csv`.
- Recomputes `candidate_count`, `keep_count`, `exclude_count`, `strong_count`, `partial_count`, and `final_year_complete` in `metadata.json`.
- Renders or updates the numbered `## 参考文献` / `## References` section in `review_draft.md` (preserving any trailing `## ` sections such as appendices) unless `--no-draft-refs` is passed.

## 3. Validate structural and semantic rules (`review_lint.py`)

```bash
python "<skill_dir>/scripts/review_lint.py" "<project_dir>" [--output "<report_json_path>"]
```

- Defaults `--output` to `<project_dir>/review_lint_report.json` and prints the JSON report to stdout.
- **Exit code `0` (`status: "pass"`)**: zero `error` issues. Inspect and resolve `warning` items (such as constant-column boilerplate, multi-column text cloning, missing route/search provenance, catch-all citation masking, or missing rendered references) before final delivery.
- **Exit code `1` (`status: "fail"`)**: one or more structural, relational, or boundary `error` issues (missing files/columns, broken foreign keys, unknown/reversed citations, `strong` rows citing only abstracts, placeholder kept authors, malformed DOIs, out-of-sync `claim_confidence.csv`, or un-negated PRISMA/systematic claims in `targeted` mode).
- Scope note: deterministic lint verifies internal consistency and evidence boundary annotations; source truth still depends on accurate inspection of the underlying papers.
