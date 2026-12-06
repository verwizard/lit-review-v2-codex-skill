# Changelog

All notable changes to `lit-review-v2` will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [2.1.0] - 2026-12-06

### Added
- **Deterministic derived-artifact sync (`scripts/sync_derived.py`)**: Deterministically generates `reference_map.csv`, `claim_confidence.csv`, and `coverage_audit.csv`, updates `metadata.json` counts and `final_year_complete`, supports `--assign-missing-refs` (syncing `bibliometrics.csv` as well), and idempotently renders the numbered `## 参考文献` / `## References` list in `review_draft.md`.
- **Controlled vocabularies (`scripts/schema.py` & `references/schemas.md`)**: Shared `ENUM_SCHEMAS` across 10 project CSVs plus explicit separation between source tables and auto-derived artifacts.
- **Gold calibration example (`references/mini-example.md`)**: Domain-neutral 2-kept + 1-excluded synthetic example demonstrating decoupled `evidence_strength` vs `methodological_quality`, paywalled `verified`/`not_verified` separation, distinct column roles, and concrete claim locators.
- **Agent CLI reference (`references/scripts-cli.md`)**: Concise runtime CLI flags, CWD-independent invocation patterns, and exit codes separated from human installation instructions.
- **Package specification self-tests (`tests/test_skill_spec.py`)**: 7 zero-dependency unit tests guarding open-standard frontmatter, progressive-disclosure length, link integrity, `agents/openai.yaml` alignment, `schema.py` ↔ `schemas.md` column & enum sync, and `CHANGELOG.md` version tracking.
- **Cross-OS & multi-agent installation guide (`README.md`)**: Quick-reference installation table for Codex, Antigravity, Claude Code, and Cursor on Windows, macOS, and Linux.
- **GitHub Actions CI (`.github/workflows/test.yml`)**: Automated cross-OS (`ubuntu-latest`, `windows-latest`) test workflow running all script and Skill-spec unit tests on Python 3.10 and 3.12.

### Changed
- **Open-standard `SKILL.md` alignment**: Added `license`, `compatibility`, `metadata.version`, and `metadata.author`; upgraded `description` to third-person voice with bilingual EN/ZH trigger anchors and explicit routing-level negative boundaries; made `## Invocation` cross-platform neutral with relative script links; removed hardcoded `2026` year text.
- **Semantic & anti-boilerplate `scripts/review_lint.py`**:
  - Added full validation coverage for `conflict_matrix.csv`, `evidence_matrix_by_route.csv`, `claim_confidence.csv`, and `coverage_audit.csv` (13/13 project files checked).
  - Fixed `metadata.json` zero-count bypass bug and `refs_in()` false positives on bracketed years (`[2024]`, `[2024–2026]`), inline/fenced code, variable subscripts (`x[0]`), and Markdown links (`[1](url)`), plus reversed range detection (`[5]–[2]`).
  - Added red-line checks blocking `strong` records with abstract-only locators, placeholder kept authors, malformed DOIs, conference `journal_impact_factor` entries, missing `ref_no`, and un-negated PRISMA/systematic claims in `targeted` mode (with abbreviation-safe sentence splitting).
  - Added anti-boilerplate warnings for constant-column collapse, `method == key_findings == citable_claim` cloning, 100% strength–quality collinearity, missing `search_log.csv` provenance, omitted technical routes, generic claim locators, catch-all citation range masking, and missing rendered references.
- **Upgraded `scripts/init_review_project.py`**: Added `--search-mode targeted|systematic`, `--lang auto|zh|en` for pure-language draft skeletons, and `utf-8-sig` (UTF-8 BOM) CSV headers for clean Windows Excel opening.
- **Expanded `tests/test_scripts.py`**: Grew from 6 to 24 automated tests covering `init_review_project.py`, `sync_derived.py`, and all `review_lint.py` rules (31 total tests including `test_skill_spec.py`).

### Removed
- Removed `references/installation.md` (human installation guidance merged into `README.md`; agent runtime CLI docs moved to `references/scripts-cli.md`).

## [2.0.0] - 2026-10-09

### Added
- Initial release of `lit-review-v2` with `SKILL.md`, `agents/openai.yaml`, `scripts/schema.py`, `scripts/init_review_project.py`, `scripts/review_lint.py`, `references/workflow.md`, `references/schemas.md`, `README.md`, and 6 core unit tests.
