---
name: lit-review-v2
description: "Builds targeted, evidence-traceable literature reviews (定向证据文献综述) from a research topic, paper set, PDF folder, DOI list, or prior review project after a cutoff date (增量更新). Use when tasks require two-stage screening (文献筛选), paper-level evidence tables (证据表), claim-to-source locators, technical-route synthesis, protocol-aware conflict analysis, or review lint. Do not use for single-paper reading notes, brief informal Q&A, citation-style reformatting only, or database-exhaustive PRISMA systematic reviews unless the user supplies a complete systematic-search protocol and export."
license: MIT
compatibility: "Requires Python >= 3.10 (standard library only) for optional project scripts; literature search and PDF inspection rely on host agent web/file tools."
metadata:
  version: "2.1.0"
  author: "overwizard ma (@verwizard)"
  short-description: "Evidence-traceable targeted literature reviews"
---

# Lit Review v2

Use this skill for a structured evidence review whose important claims can be traced to specific papers and evidence locations. It supports a new review, a review started from supplied papers or DOI records, and an incremental update after a previous search cutoff.

## Invocation

Activate by skill name `lit-review-v2` (for example `$lit-review-v2` in Codex, `/lit-review-v2` where slash-skill invocation is supported, or automatic routing in Agent Skills hosts). Always resolve helper scripts relative to this skill's directory rather than assuming the active workspace is the skill root.

## Required boundaries

- Call the result a **targeted evidence review** when the candidate set comes from curated seeds, targeted web searches, or selected venues. Do not claim systematic-review coverage, PRISMA counts, or database-exhaustive retrieval unless the user supplies a reproducible systematic-search protocol and its complete records.
- Never invent a paper, DOI, result, dataset, quotation, or evidence locator. If only an abstract, metadata page, or partial PDF was checked, label the record `partial` and separate `verified` from `not_verified` content.
- Do not rank results across papers solely because they report the same metric. Check dataset, split, adaptation protocol, extra training data, label budget, ensemble use, model scale, and compute constraints first.
- Keep evidence strength separate from methodological quality. A paper can be well designed but only partially verifiable from the available source.

## Workflow

1. Define the topic, years, document types, focus, inclusion criteria, exclusion criteria, search mode, cutoff date, output format, and project location. If required scope information is missing, ask the user concise questions before starting the file-backed review. If the user does not specify a project location, create the project under the current workspace using a topic-derived directory name and tell the user where it was created. If the user supplies PDFs, DOI records, or a reference list, treat them as the seed candidate set.
2. Create or update the project with [scripts/init_review_project.py](scripts/init_review_project.py) when a file-backed project is useful. Record candidate provenance and every search/update family in `search_log.csv`.
3. Run Pass A for topical relevance and a minimum evidence requirement. Run Pass B for document type, method clarity, experimental results, duplicate/version relations, and evidence availability. Preserve a reason for every exclusion in `screening.csv`.
4. Read each kept paper far enough to fill paper-specific rows in `evidence_table.csv` (never repeat one generic boilerplate string across rows or copy identical text across `method`, `key_findings`, and `citable_claim`): dataset, method, comparators, outcomes, key findings, limitations, review relevance, evidence strength, direction, checked content, and a concrete `evidence_locator` such as `Sec. 4, p. 6, Table 3` (`strong` requires full-text locators, never abstract-only).
5. Register synthesis claims in `claim_registry.csv` with concrete `[ref] locator` pairs before writing narrative. Record supporting and contradicting references, boundary conditions, confidence, and claim-specific partial sensitivity. Use `comparison_matrix.csv` for cross-paper comparisons that pass protocol checks.
6. Synthesize normalized technical routes and conflicts in `evidence_matrix_by_route.csv` and `conflict_matrix.csv` (aligning `technical_route` names with `evidence_table.csv` and covering all kept studies). Preserve heterogeneity instead of forcing a single ranking.
7. Write `review_draft.md` citing every kept study individually in the analytical prose. Run [scripts/sync_derived.py](scripts/sync_derived.py) to deterministically populate `reference_map.csv`, `claim_confidence.csv`, `coverage_audit.csv`, `metadata.json` counts, and the rendered reference list in `review_draft.md`, then run [scripts/review_lint.py](scripts/review_lint.py) and resolve all errors and warnings before delivery.

Read [references/workflow.md](references/workflow.md) for quality red lines and paywall fallback SOP, [references/schemas.md](references/schemas.md) for controlled vocabularies and schemas, [references/mini-example.md](references/mini-example.md) for a two-study calibration example, and [references/scripts-cli.md](references/scripts-cli.md) for CLI flags and exit codes. Use the scripts only when a file-backed project or deterministic lint is useful; ordinary inline answers do not need empty CSV files.

## Deliverables

The standard project contains:

- `metadata.json` and `search_log.csv` for scope, provenance, and stopping rules;
- `screening.csv` for two-stage decisions and reasons;
- `evidence_table.csv` for paper-level evidence;
- `reference_map.csv`, `claim_registry.csv`, and `claim_confidence.csv` for traceable synthesis;
- `comparison_matrix.csv`, `conflict_matrix.csv`, and `evidence_matrix_by_route.csv` for valid comparisons and route-level synthesis;
- `coverage_audit.csv` for coverage and concentration checks;
- `bibliometrics.csv` for optional, dated venue and citation annotations (created for new projects; legacy projects may omit it);
- `review_draft.md` for the narrative draft and rendered reference list;
- `review_lint_report.json` for the final consistency report.

When the user requests bilingual terminology, write technical terms in the narrative as `English term（中文术语）` on first and subsequent uses where clarity benefits; preserve official paper titles and venue names.

## Inputs for an update

For an existing project, preserve old `ref_no` values, search only after the supplied cutoff, append new eligible studies, and update the screening, evidence, claim, route, conflict, and draft files together. Mark any `end_year` not yet concluded as of `cutoff_date` (`final_year_complete: false`) as incomplete in metadata and prose.
