from __future__ import annotations

import csv
import json
import shutil
import subprocess
import sys
import unittest
import uuid
from contextlib import contextmanager
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
if str(PACKAGE_ROOT) not in sys.path:
    sys.path.insert(0, str(PACKAGE_ROOT))

from scripts.schema import CSV_SCHEMAS, OPTIONAL_FILES
from scripts.review_lint import refs_in, scan_citations


def write_csv(project: Path, filename: str, rows: list[dict[str, object]]) -> None:
    path = project / filename
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_SCHEMAS[filename])
        writer.writeheader()
        writer.writerows(rows)


def empty_row(filename: str) -> dict[str, object]:
    return {field: "" for field in CSV_SCHEMAS[filename]}


def create_fixture(
    project: Path,
    *,
    evidence_strength: str = "strong",
    evidence_checked: str = "Full fixture source checked.",
    include_evidence: bool = True,
    include_reference_map: bool = True,
    include_bibliometrics: bool = True,
    draft: str = "# Fixture review\n",
    metadata_overrides: dict[str, object] | None = None,
) -> None:
    project.mkdir(parents=True, exist_ok=True)

    screening = empty_row("screening.csv")
    screening.update(
        {
            "record_id": "R01",
            "study_id": "S01",
            "title": "Fixture study",
            "authors": "Fixture author",
            "year": "2026",
            "venue": "Fixture venue",
            "document_type": "journal paper",
            "candidate_source": "fixture",
            "retrieval_date": "2026-01-01",
            "pass_a_decision": "keep",
            "pass_b_decision": "keep",
            "final_decision": "keep",
        }
    )
    write_csv(project, "screening.csv", [screening])

    if include_evidence:
        evidence = empty_row("evidence_table.csv")
        evidence.update(
            {
                "record_id": "R01",
                "study_id": "S01",
                "ref_no": "[1]",
                "cite_key": "Fixture2026",
                "title": "Fixture study",
                "authors": "Fixture author",
                "year": "2026",
                "venue": "Fixture venue",
                "technical_route": "fixture route",
                "evidence_strength": evidence_strength,
                "evidence_checked": evidence_checked,
                "evidence_locator": "fixture locator",
                "methodological_quality": "moderate",
            }
        )
        write_csv(project, "evidence_table.csv", [evidence])
    else:
        write_csv(project, "evidence_table.csv", [])

    if include_reference_map:
        reference = empty_row("reference_map.csv")
        reference.update(
            {
                "ref_no": "[1]",
                "record_id": "R01",
                "study_id": "S01",
                "cite_key": "Fixture2026",
                "title": "Fixture study",
                "authors": "Fixture author",
                "year": "2026",
                "venue": "Fixture venue",
                "version_relation": "independent",
                "evidence_strength": evidence_strength,
                "methodological_quality": "moderate",
            }
        )
        write_csv(project, "reference_map.csv", [reference])
    else:
        write_csv(project, "reference_map.csv", [])

    for filename in CSV_SCHEMAS:
        if filename in {"screening.csv", "evidence_table.csv", "reference_map.csv"}:
            continue
        if filename in OPTIONAL_FILES and not include_bibliometrics:
            continue
        if filename == "search_log.csv":
            search = empty_row(filename)
            search.update(
                {
                    "search_id": "Q01",
                    "search_mode": "targeted",
                    "source": "fixture",
                    "query_or_seed": "fixture query",
                    "search_date": "2026-01-01",
                    "start_year": "2026",
                    "end_year": "2026",
                    "stopping_rule_note": "fixture stop",
                }
            )
            write_csv(project, filename, [search])
        else:
            write_csv(project, filename, [])

    metadata = {
        "name": project.name,
        "topic": "Fixture topic",
        "start_year": 2026,
        "end_year": 2026,
        "cutoff_date": "2026-12-31",
        "candidate_count": 1,
        "keep_count": 1,
        "exclude_count": 0,
        "strong_count": 1 if evidence_strength == "strong" else 0,
        "partial_count": 1 if evidence_strength == "partial" else 0,
    }
    metadata.update(metadata_overrides or {})
    (project / "metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    (project / "review_draft.md").write_text(draft, encoding="utf-8")


def run_lint(project: Path) -> tuple[int, dict]:
    report_path = project / "test_lint_report.json"
    result = subprocess.run(
        [
            sys.executable,
            str(PACKAGE_ROOT / "scripts" / "review_lint.py"),
            str(project),
            "--output",
            str(report_path),
        ],
        cwd=PACKAGE_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    return result.returncode, json.loads(report_path.read_text(encoding="utf-8"))


@contextmanager
def temporary_directory():
    """Use a UUID directory for restricted Windows runtimes."""
    directory = PACKAGE_ROOT / f".test-tmp-{uuid.uuid4().hex}"
    directory.mkdir()
    try:
        yield str(directory)
    finally:
        shutil.rmtree(directory, ignore_errors=True)


class ReviewLintTests(unittest.TestCase):
    def test_reference_ranges_expand_and_unknown_range_refs_fail(self) -> None:
        self.assertEqual(refs_in("[1]–[3], [7]"), {1, 2, 3, 7})
        self.assertEqual(refs_in("[1-3], [7]"), {1, 2, 3, 7})
        with temporary_directory() as directory:
            project = Path(directory) / "range-fixture"
            create_fixture(project, draft="# Fixture review\nClaim [1]–[3].\n")
            code, report = run_lint(project)
        self.assertEqual(code, 1)
        self.assertTrue(
            any(
                issue["file"] == "review_draft.md"
                and "unknown refs" in issue["message"]
                for issue in report["issues"]
            )
        )

    def test_partial_evidence_requires_both_labels(self) -> None:
        with temporary_directory() as directory:
            incomplete = Path(directory) / "incomplete"
            create_fixture(
                incomplete,
                evidence_strength="partial",
                evidence_checked="not_verified: fixture details were not checked.",
            )
            code_incomplete, report_incomplete = run_lint(incomplete)

            complete = Path(directory) / "complete"
            create_fixture(
                complete,
                evidence_strength="partial",
                evidence_checked=(
                    "verified: fixture abstract checked. "
                    "not_verified: full table not checked."
                ),
            )
            code_complete, report_complete = run_lint(complete)

        self.assertEqual(code_incomplete, 0)
        self.assertTrue(
            any("partial evidence should separate" in issue["message"] for issue in report_incomplete["issues"])
        )
        self.assertEqual(code_complete, 0)
        self.assertFalse(
            any("partial evidence should separate" in issue["message"] for issue in report_complete["issues"])
        )

    def test_missing_evidence_mapping_is_an_error(self) -> None:
        with temporary_directory() as directory:
            project = Path(directory) / "missing-evidence"
            create_fixture(project, include_evidence=False)
            code, report = run_lint(project)
        self.assertEqual(code, 1)
        self.assertTrue(any("kept records missing evidence" in issue["message"] for issue in report["issues"]))

    def test_missing_reference_mapping_is_an_error(self) -> None:
        with temporary_directory() as directory:
            project = Path(directory) / "missing-reference"
            create_fixture(project, include_reference_map=False)
            code, report = run_lint(project)
        self.assertEqual(code, 1)
        self.assertTrue(
            any("kept records missing reference mapping" in issue["message"] for issue in report["issues"])
        )

    def test_legacy_project_without_bibliometrics_passes(self) -> None:
        with temporary_directory() as directory:
            project = Path(directory) / "legacy"
            create_fixture(project, include_bibliometrics=False)
            code, report = run_lint(project)
        self.assertEqual(code, 0)
        self.assertEqual(report["summary"], {"errors": 0, "warnings": 0})

    def test_metadata_count_mismatch_is_a_warning(self) -> None:
        with temporary_directory() as directory:
            project = Path(directory) / "metadata-mismatch"
            create_fixture(project, metadata_overrides={"candidate_count": 2})
            code, report = run_lint(project)
        self.assertEqual(code, 0)
        self.assertTrue(
            any(
                issue["file"] == "metadata.json" and "candidate_count=2" in issue["message"]
                for issue in report["issues"]
            )
        )

    def test_metadata_zero_count_no_longer_bypasses_populated_project(self) -> None:
        with temporary_directory() as directory:
            project = Path(directory) / "metadata-zero-bypass"
            create_fixture(project, metadata_overrides={"candidate_count": 0, "keep_count": 0})
            code, report = run_lint(project)
        self.assertEqual(code, 0)
        self.assertTrue(
            any(
                issue["file"] == "metadata.json" and "candidate_count=0" in issue["message"]
                for issue in report["issues"]
            )
        )

    def test_citation_scanner_ignores_years_code_links_and_flags_reversed_ranges(self) -> None:
        sample = (
            "Published in [2024] and [2024–2026]; inline `x[0]` and arr[2]; "
            "link [3](https://example.com) vs valid refs [1]–[2], [4]."
        )
        self.assertEqual(refs_in(sample), {1, 2, 4})
        _, range_issues = scan_citations("Bad range [5]–[2].")
        self.assertTrue(any(sev == "error" and "reversed citation range" in msg for sev, msg in range_issues))

    def test_strong_evidence_with_abstract_only_locator_is_an_error(self) -> None:
        with temporary_directory() as directory:
            bad = Path(directory) / "strong-abstract-only"
            create_fixture(bad, evidence_strength="strong")
            ev_rows = [
                {
                    **empty_row("evidence_table.csv"),
                    "record_id": "R01",
                    "study_id": "S01",
                    "ref_no": "[1]",
                    "cite_key": "Fixture2026",
                    "title": "Fixture study",
                    "authors": "Fixture author",
                    "year": "2026",
                    "venue": "Fixture venue",
                    "technical_route": "fixture route",
                    "evidence_strength": "strong",
                    "evidence_checked": "Full official source checked.",
                    "evidence_locator": "abstract/highlights",
                    "methodological_quality": "moderate",
                }
            ]
            write_csv(bad, "evidence_table.csv", ev_rows)
            code_bad, report_bad = run_lint(bad)

            good = Path(directory) / "strong-with-pages"
            create_fixture(good, evidence_strength="strong")
            ev_rows[0]["evidence_locator"] = "abstract; pp. 12–15, Table 2"
            write_csv(good, "evidence_table.csv", ev_rows)
            code_good, _ = run_lint(good)

        self.assertEqual(code_bad, 1)
        self.assertTrue(any("marked 'strong' but evidence_locator" in i["message"] for i in report_bad["issues"]))
        self.assertEqual(code_good, 0)

    def test_placeholder_authors_and_targeted_systematic_claim_fail(self) -> None:
        with temporary_directory() as directory:
            project = Path(directory) / "placeholder-and-prisma"
            create_fixture(
                project,
                draft="# Review\nThis paper presents a PRISMA systematic review of the field [1].\n",
                metadata_overrides={"search_mode": "targeted"},
            )
            sc = empty_row("screening.csv")
            sc.update(
                {
                    "record_id": "R01",
                    "study_id": "S01",
                    "title": "Fixture study",
                    "authors": "Authors listed on Elsevier official record",
                    "year": "2026",
                    "venue": "Fixture venue",
                    "document_type": "journal paper",
                    "candidate_source": "fixture",
                    "retrieval_date": "2026-01-01",
                    "pass_a_decision": "keep",
                    "pass_b_decision": "keep",
                    "final_decision": "keep",
                }
            )
            write_csv(project, "screening.csv", [sc])
            code, report = run_lint(project)

            negated = Path(directory) / "negated-disclaimer"
            create_fixture(
                negated,
                draft="# Review\nThis is a targeted evidence review, not a systematic review or PRISMA study [1].\n",
                metadata_overrides={"search_mode": "targeted"},
            )
            code_neg, report_neg = run_lint(negated)

        self.assertEqual(code, 1)
        self.assertTrue(any("placeholder authors" in i["message"] for i in report["issues"]))
        self.assertTrue(any("mentions systematic review / PRISMA" in i["message"] for i in report["issues"]))
        self.assertEqual(code_neg, 0)
        self.assertEqual(report_neg["summary"]["errors"], 0)

    def test_anti_boilerplate_and_previously_unchecked_matrices(self) -> None:
        with temporary_directory() as directory:
            project = Path(directory) / "matrix-and-boilerplate"
            create_fixture(project)
            # Corrupt conflict_matrix, evidence_matrix_by_route, claim_confidence, and coverage_audit
            conflict = empty_row("conflict_matrix.csv")
            conflict.update({"conflict_id": "H01", "evidence_for": "[99]", "comparison_validity": "partially_comparable", "confidence": "moderate"})
            write_csv(project, "conflict_matrix.csv", [conflict])

            route = empty_row("evidence_matrix_by_route.csv")
            route.update({"route_id": "T01", "technical_route": "other route", "included_refs": "[88]", "confidence": "moderate"})
            write_csv(project, "evidence_matrix_by_route.csv", [route])

            claim = empty_row("claim_registry.csv")
            claim.update(
                {
                    "claim_id": "C01",
                    "claim_type": "route",
                    "claim": "Test claim",
                    "supporting_refs": "[1]",
                    "confidence": "moderate",
                    "partial_dependency": "low",
                    "sensitivity_without_partial": "Unchanged.",
                    "evidence_locators": "See evidence_table.csv locators",
                }
            )
            write_csv(project, "claim_registry.csv", [claim])
            # Leave claim_confidence.csv empty -> out of sync error!

            cov = empty_row("coverage_audit.csv")
            cov.update(
                {
                    "dimension": "publication_year",
                    "value": "2026",
                    "n_records": "1",
                    "n_keep": "1",
                    "n_strong": "0",
                    "n_partial": "0",
                    "share_keep": "1.0",
                }
            )
            write_csv(project, "coverage_audit.csv", [cov])

            code, report = run_lint(project)

        self.assertEqual(code, 1)
        files_with_errors = {i["file"] for i in report["issues"] if i["severity"] == "error"}
        self.assertIn("conflict_matrix.csv", files_with_errors)
        self.assertIn("evidence_matrix_by_route.csv", files_with_errors)
        self.assertIn("claim_confidence.csv", files_with_errors)
        self.assertIn("coverage_audit.csv", files_with_errors)
        self.assertTrue(
            any(i["file"] == "claim_registry.csv" and "generic evidence_locators" in i["message"] for i in report["issues"])
        )

    def test_sync_derived_populates_tables_and_passes_lint_cleanly(self) -> None:
        with temporary_directory() as directory:
            project = Path(directory) / "sync-e2e"
            init_res = subprocess.run(
                [
                    sys.executable,
                    str(PACKAGE_ROOT / "scripts" / "init_review_project.py"),
                    "--output",
                    str(project),
                    "--topic",
                    "Synthetic Calibration Topic",
                    "--start-year",
                    "2025",
                    "--end-year",
                    "2026",
                    "--cutoff-date",
                    "2026-10-01",
                ],
                cwd=PACKAGE_ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(init_res.returncode, 0, init_res.stderr)

            # Blank initialized project passes lint with 0 errors and 0 warnings
            blank_code, blank_report = run_lint(project)
            self.assertEqual(blank_code, 0)
            self.assertEqual(blank_report["summary"], {"errors": 0, "warnings": 0})

            # Populate 2 kept + 1 excluded studies without manual derived tables
            s1 = {
                **empty_row("screening.csv"),
                "record_id": "R01",
                "study_id": "S01",
                "title": "Graph Estimation on Synthetic Benchmarks",
                "authors": "Lin Chen; Priya Nair",
                "year": "2025",
                "venue": "CVPR",
                "document_type": "conference paper",
                "doi": "10.1000/cvpr.2025.01",
                "candidate_source": "Q01 proceedings",
                "retrieval_date": "2026-10-01",
                "version_relation": "independent",
                "pass_a_decision": "keep",
                "pass_a_reason": "Relevant empirical method.",
                "pass_b_decision": "keep",
                "screening_reason": "Full text verified.",
                "full_text_status": "full_text",
                "final_decision": "keep",
            }
            s2 = {
                **s1,
                "record_id": "R02",
                "study_id": "S02",
                "title": "Hardware Validation of Graph Estimation",
                "authors": "Marco Rossi; Hannah Weber",
                "year": "2026",
                "venue": "IJRR",
                "document_type": "journal paper",
                "doi": "10.1000/ijrr.2026.02",
                "full_text_status": "abstract_only",
            }
            s3 = {
                **s1,
                "record_id": "R03",
                "study_id": "S03",
                "title": "Unrelated Control Note",
                "authors": "Kenji Sato",
                "year": "2025",
                "venue": "arXiv",
                "document_type": "preprint",
                "doi": "",
                "pass_a_decision": "exclude",
                "pass_a_reason": "Out of scope.",
                "pass_b_decision": "not_applicable",
                "screening_reason": "",
                "full_text_status": "abstract_only",
                "final_decision": "exclude",
            }
            write_csv(project, "screening.csv", [s1, s2, s3])

            write_csv(
                project,
                "search_log.csv",
                [
                    {
                        **empty_row("search_log.csv"),
                        "search_id": "Q01",
                        "search_mode": "targeted",
                        "source": "Official venues",
                        "query_or_seed": "graph estimation",
                        "search_date": "2026-10-01",
                        "start_year": "2025",
                        "end_year": "2026",
                        "records_exported_or_added": "R01-R03",
                        "stopping_rule_note": "Route saturation.",
                    }
                ],
            )

            e1 = {
                **empty_row("evidence_table.csv"),
                "record_id": "R01",
                "study_id": "S01",
                "ref_no": "",
                "cite_key": "Chen2025",
                "title": s1["title"],
                "authors": s1["authors"],
                "year": "2025",
                "venue": "CVPR",
                "doi": s1["doi"],
                "technical_route": "graph-regularized estimation",
                "datasets": "SynthBench-10k",
                "method": "Dual-branch ResNet-34 with graph Laplacian regularization.",
                "comparators": "ResNet-34 and PointNet++",
                "outcomes": "Mean L2 error (mm), latency (ms)",
                "key_findings": "12.1 mm L2 error at 9.2 ms GPU latency.",
                "limitations": "Synthetic renders only.",
                "evidence_strength": "strong",
                "evidence_direction": "supportive",
                "evidence_checked": "Full PDF checked.",
                "evidence_locator": "Sec. 3.2, Table 2, p. 6",
                "methodological_quality": "moderate",
                "comparison_validity": "partially_comparable",
                "citable_claim": "Graph regularization lowers synthetic error over CNN baselines.",
            }
            e2 = {
                **e1,
                "record_id": "R02",
                "study_id": "S02",
                "ref_no": "",
                "cite_key": "Rossi2026",
                "title": s2["title"],
                "authors": s2["authors"],
                "year": "2026",
                "venue": "IJRR",
                "doi": s2["doi"],
                "datasets": "LabRig-Real (split not_verified)",
                "method": "Graph keypoint estimator with M-estimator.",
                "comparators": "Single-frame PnP",
                "outcomes": "Translation error (mm), convergence (%)",
                "key_findings": "14.8 mm error and 96.4% convergence on LabRig-Real.",
                "limitations": "Paywalled ablation details.",
                "evidence_strength": "partial",
                "evidence_checked": "verified: Official abstract result. not_verified: Full ablation table.",
                "evidence_locator": "Publisher abstract page",
                "methodological_quality": "high",
                "citable_claim": "Bounded abstract evidence supports hardware feasibility on LabRig-Real.",
            }
            write_csv(project, "evidence_table.csv", [e1, e2])

            write_csv(
                project,
                "evidence_matrix_by_route.csv",
                [
                    {
                        **empty_row("evidence_matrix_by_route.csv"),
                        "route_id": "T01",
                        "technical_route": "graph-regularized estimation",
                        "included_refs": "[1], [2]",
                        "shared_technical_idea": "Graph constraints on learned features.",
                        "confidence": "moderate",
                    }
                ],
            )
            write_csv(
                project,
                "claim_registry.csv",
                [
                    {
                        **empty_row("claim_registry.csv"),
                        "claim_id": "C01",
                        "claim_type": "route",
                        "claim": "Graph estimation shows synthetic and bounded hardware gains.",
                        "supporting_refs": "[1], [2]",
                        "boundary_conditions": "Unmatched benchmarks.",
                        "confidence": "moderate",
                        "partial_dependency": "medium",
                        "sensitivity_without_partial": "Removing [2] drops hardware evidence.",
                        "evidence_locators": "[1] Table 2, p. 6; [2] abstract",
                        "draft_section": "4",
                    }
                ],
            )
            write_csv(
                project,
                "bibliometrics.csv",
                [
                    {
                        **empty_row("bibliometrics.csv"),
                        "record_id": "R01",
                        "study_id": "S01",
                        "ref_no": "[1]",
                        "venue": "CVPR",
                        "venue_type": "conference",
                        "conference_tier": "CORE A*",
                        "bibliometric_status": "partial",
                    },
                    {
                        **empty_row("bibliometrics.csv"),
                        "record_id": "R02",
                        "study_id": "S02",
                        "ref_no": "[2]",
                        "venue": "IJRR",
                        "venue_type": "journal",
                        "bibliometric_status": "not_verified",
                    },
                ],
            )
            (project / "review_draft.md").write_text(
                "# Synthetic Calibration Topic\n\n"
                "This targeted evidence review (not a systematic review) synthesizes [1] and [2].\n",
                encoding="utf-8",
            )

            sync_res = subprocess.run(
                [
                    sys.executable,
                    str(PACKAGE_ROOT / "scripts" / "sync_derived.py"),
                    str(project),
                    "--assign-missing-refs",
                ],
                cwd=PACKAGE_ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(sync_res.returncode, 0, sync_res.stderr)

            code, report = run_lint(project)
            draft_after = (project / "review_draft.md").read_text(encoding="utf-8")

        self.assertEqual(code, 0, json.dumps(report, indent=2))
        self.assertEqual(report["summary"], {"errors": 0, "warnings": 0})
        self.assertIn("## References", draft_after)
        self.assertIn("[1] Lin Chen; Priya Nair (2025).", draft_after)
        self.assertIn("[partial evidence]", draft_after)

    def test_contrasted_systematic_disclaimers_with_abbreviations_pass(self) -> None:
        with temporary_directory() as directory:
            project = Path(directory) / "tricky-negations"
            create_fixture(
                project,
                draft=(
                    "# Review\n"
                    "本报告为定向证据综述，有别于系统综述，亦无法等同于数据库穷尽检索。[1]\n"
                    "Unlike a systematic review (see e.g. Page et al. PRISMA 2020 statement), "
                    "this study uses targeted seeds [1].\n"
                ),
                metadata_overrides={"search_mode": "targeted"},
            )
            code, report = run_lint(project)
        self.assertEqual(code, 0, json.dumps(report, indent=2))
        self.assertEqual(report["summary"]["errors"], 0)

    def test_empty_ref_no_reports_direct_error(self) -> None:
        with temporary_directory() as directory:
            project = Path(directory) / "empty-ref-no"
            create_fixture(project)
            ev = empty_row("evidence_table.csv")
            ev.update(
                {
                    "record_id": "R01",
                    "study_id": "S01",
                    "ref_no": "",
                    "title": "Fixture study",
                    "authors": "Fixture author",
                    "year": "2026",
                    "venue": "Fixture venue",
                    "evidence_strength": "strong",
                    "evidence_checked": "Checked.",
                    "evidence_locator": "p. 3",
                }
            )
            write_csv(project, "evidence_table.csv", [ev])
            code, report = run_lint(project)
        self.assertEqual(code, 1)
        self.assertTrue(
            any(
                i["file"] == "evidence_table.csv" and "missing ref_no" in i["message"]
                for i in report["issues"]
            )
        )


class InitProjectTests(unittest.TestCase):
    def _run_init(self, *extra_args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(PACKAGE_ROOT / "scripts" / "init_review_project.py"), *extra_args],
            cwd=PACKAGE_ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )

    def test_init_auto_detects_zh_and_en_templates_and_writes_utf8_bom(self) -> None:
        with temporary_directory() as directory:
            zh_proj = Path(directory) / "zh-proj"
            res_zh = self._run_init(
                "--output",
                str(zh_proj),
                "--topic",
                "航天器视觉相对位姿估计",
                "--start-year",
                "2024",
                "--end-year",
                "2026",
                "--cutoff-date",
                "2026-10-09",
            )
            self.assertEqual(res_zh.returncode, 0, res_zh.stderr)
            zh_draft = (zh_proj / "review_draft.md").read_text(encoding="utf-8")
            self.assertIn("# 航天器视觉相对位姿估计：定向证据综述", zh_draft)
            self.assertIn("## 摘要", zh_draft)
            self.assertIn("## 参考文献", zh_draft)
            # Verify UTF-8 BOM on generated CSV
            raw_bytes = (zh_proj / "screening.csv").read_bytes()
            self.assertTrue(raw_bytes.startswith(b"\xef\xbb\xbf"))
            zh_meta = json.loads((zh_proj / "metadata.json").read_text(encoding="utf-8"))
            self.assertFalse(zh_meta["final_year_complete"])

            en_proj = Path(directory) / "en-proj"
            res_en = self._run_init(
                "--output",
                str(en_proj),
                "--topic",
                "Spacecraft Relative Pose Estimation",
                "--start-year",
                "2024",
                "--end-year",
                "2025",
                "--cutoff-date",
                "2025-12-31",
            )
            self.assertEqual(res_en.returncode, 0, res_en.stderr)
            en_draft = (en_proj / "review_draft.md").read_text(encoding="utf-8")
            self.assertIn("# Spacecraft Relative Pose Estimation: Targeted Evidence Review", en_draft)
            self.assertIn("## Abstract", en_draft)
            self.assertIn("## References", en_draft)
            en_meta = json.loads((en_proj / "metadata.json").read_text(encoding="utf-8"))
            self.assertTrue(en_meta["final_year_complete"])

    def test_init_explicit_lang_override(self) -> None:
        with temporary_directory() as directory:
            proj_zh = Path(directory) / "override-zh"
            res_zh = self._run_init(
                "--output",
                str(proj_zh),
                "--topic",
                "Vision Transformer Pose",
                "--start-year",
                "2024",
                "--end-year",
                "2026",
                "--lang",
                "zh",
            )
            self.assertEqual(res_zh.returncode, 0, res_zh.stderr)
            self.assertIn("## 摘要", (proj_zh / "review_draft.md").read_text(encoding="utf-8"))

            proj_en = Path(directory) / "override-en"
            res_en = self._run_init(
                "--output",
                str(proj_en),
                "--topic",
                "多模态位姿估计",
                "--start-year",
                "2024",
                "--end-year",
                "2026",
                "--lang",
                "en",
            )
            self.assertEqual(res_en.returncode, 0, res_en.stderr)
            self.assertIn("## Abstract", (proj_en / "review_draft.md").read_text(encoding="utf-8"))

    def test_init_systematic_mode_allows_prisma_terminology(self) -> None:
        with temporary_directory() as directory:
            proj = Path(directory) / "sys-proj"
            res = self._run_init(
                "--output",
                str(proj),
                "--topic",
                "Clinical Sensor Fusion",
                "--start-year",
                "2020",
                "--end-year",
                "2025",
                "--cutoff-date",
                "2026-01-15",
                "--search-mode",
                "systematic",
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            meta = json.loads((proj / "metadata.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["search_mode"], "systematic")
            self.assertEqual(meta["review_type"], "protocol-backed systematic review")
            self.assertTrue(meta["final_year_complete"])

            # Populate PRISMA prose in systematic mode -> must pass without targeted-mode error
            (proj / "review_draft.md").write_text(
                "# Clinical Sensor Fusion: Protocol-Backed Systematic Review\n\n"
                "This PRISMA systematic review follows a registered protocol.\n",
                encoding="utf-8",
            )
            code, report = run_lint(proj)
            self.assertEqual(code, 0, json.dumps(report, indent=2))
            self.assertEqual(report["summary"]["errors"], 0)

    def test_init_rejects_inverted_year_range(self) -> None:
        with temporary_directory() as directory:
            proj = Path(directory) / "bad-years"
            res = self._run_init(
                "--output",
                str(proj),
                "--topic",
                "Topic",
                "--start-year",
                "2026",
                "--end-year",
                "2024",
            )
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("--start-year must be <= --end-year", res.stderr)

    def test_init_rejects_invalid_cutoff_date(self) -> None:
        with temporary_directory() as directory:
            proj = Path(directory) / "bad-cutoff"
            res = self._run_init(
                "--output",
                str(proj),
                "--topic",
                "Topic",
                "--start-year",
                "2024",
                "--end-year",
                "2026",
                "--cutoff-date",
                "2026-13-40",
            )
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("Invalid --cutoff-date", res.stderr)

    def test_init_refuses_non_empty_output_directory(self) -> None:
        with temporary_directory() as directory:
            proj = Path(directory) / "non-empty"
            proj.mkdir(parents=True)
            (proj / "existing.txt").write_text("keep me", encoding="utf-8")
            res = self._run_init(
                "--output",
                str(proj),
                "--topic",
                "Topic",
                "--start-year",
                "2024",
                "--end-year",
                "2026",
            )
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("Refusing to overwrite", res.stderr)


class SyncAndEdgeCaseTests(unittest.TestCase):
    def test_sync_derived_three_run_idempotency_and_appendix_preservation(self) -> None:
        with temporary_directory() as directory:
            project = Path(directory) / "idempotent-proj"
            create_fixture(
                project,
                draft=(
                    "# 综述标题\n\n"
                    "正文讨论了研究 [1]。\n\n"
                    "## 参考文献\n\n"
                    "旧占位说明。\n\n"
                    "## 附录\n\n"
                    "附录内容必须完整保留。\n"
                ),
            )
            snapshots: list[str] = []
            for _ in range(3):
                res = subprocess.run(
                    [sys.executable, str(PACKAGE_ROOT / "scripts" / "sync_derived.py"), str(project)],
                    cwd=PACKAGE_ROOT,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(res.returncode, 0, res.stderr)
                snapshots.append((project / "review_draft.md").read_text(encoding="utf-8"))

            self.assertEqual(snapshots[0], snapshots[1])
            self.assertEqual(snapshots[1], snapshots[2])
            self.assertIn("[1] Fixture author (2026). Fixture study.", snapshots[2])
            self.assertIn("## 附录\n\n附录内容必须完整保留。", snapshots[2])

    def test_bibliometrics_conference_jif_error_and_status_warnings(self) -> None:
        with temporary_directory() as directory:
            project = Path(directory) / "bib-checks"
            create_fixture(project)
            bib = empty_row("bibliometrics.csv")
            bib.update(
                {
                    "record_id": "R01",
                    "study_id": "S01",
                    "ref_no": "[1]",
                    "venue": "CVPR",
                    "venue_type": "conference",
                    "journal_impact_factor": "9.5",
                    "conference_tier": "CORE A*",
                    "citation_count": "12",
                    "citation_as_of": "",
                    "bibliometric_status": "not_applicable",
                }
            )
            write_csv(project, "bibliometrics.csv", [bib])
            code, report = run_lint(project)

        self.assertEqual(code, 1)
        messages = [i["message"] for i in report["issues"] if i["file"] == "bibliometrics.csv"]
        self.assertTrue(any("must not populate journal_impact_factor" in m for m in messages))
        self.assertTrue(any("bibliometric_status='not_applicable' despite populated" in m for m in messages))
        self.assertTrue(any("citation_count without citation_as_of" in m for m in messages))

    def test_search_log_unknown_record_error_missing_warning_and_zero_pad_resolution(self) -> None:
        with temporary_directory() as directory:
            bad_proj = Path(directory) / "search-bad"
            create_fixture(bad_proj)
            write_csv(
                bad_proj,
                "search_log.csv",
                [
                    {
                        **empty_row("search_log.csv"),
                        "search_id": "Q01",
                        "search_mode": "targeted",
                        "source": "DB",
                        "query_or_seed": "q",
                        "records_exported_or_added": "R99",
                    }
                ],
            )
            code_bad, report_bad = run_lint(bad_proj)

            pad_proj = Path(directory) / "search-pad"
            create_fixture(pad_proj)
            write_csv(
                pad_proj,
                "search_log.csv",
                [
                    {
                        **empty_row("search_log.csv"),
                        "search_id": "Q01",
                        "search_mode": "targeted",
                        "source": "DB",
                        "query_or_seed": "q",
                        "records_exported_or_added": "R1",
                    }
                ],
            )
            code_pad, report_pad = run_lint(pad_proj)

        self.assertEqual(code_bad, 1)
        self.assertTrue(any("unknown record_ids: ['R99']" in i["message"] for i in report_bad["issues"]))
        self.assertTrue(any("missing from search_log.csv" in i["message"] for i in report_bad["issues"]))
        self.assertEqual(code_pad, 0)
        self.assertEqual(report_pad["summary"], {"errors": 0, "warnings": 0})

    def test_duplicate_primary_keys_malformed_doi_and_corrupt_metadata_json(self) -> None:
        with temporary_directory() as directory:
            project = Path(directory) / "corrupt-proj"
            create_fixture(project)
            sc = empty_row("screening.csv")
            sc.update(
                {
                    "record_id": "R01",
                    "study_id": "S01",
                    "title": "Study",
                    "authors": "Real Author",
                    "year": "2026",
                    "venue": "Venue",
                    "doi": "not-a-valid-doi",
                    "candidate_source": "seed",
                    "pass_a_decision": "keep",
                    "pass_b_decision": "keep",
                    "final_decision": "keep",
                }
            )
            # Write duplicate R01 rows with malformed DOI
            write_csv(project, "screening.csv", [sc, sc])
            (project / "metadata.json").write_text("{broken json", encoding="utf-8")
            code, report = run_lint(project)

        self.assertEqual(code, 1)
        self.assertTrue(any("duplicate record_id" in i["message"] for i in report["issues"]))
        self.assertTrue(any("malformed DOI" in i["message"] for i in report["issues"]))
        self.assertTrue(any(i["file"] == "metadata.json" and "invalid JSON" in i["message"] for i in report["issues"]))


if __name__ == "__main__":
    unittest.main()
