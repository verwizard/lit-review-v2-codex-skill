#!/usr/bin/env python3
"""Check structural, relational, and semantic consistency in a lit-review-v2 project."""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from datetime import date
from pathlib import Path

try:
    from schema import CSV_SCHEMAS, ENUM_SCHEMAS, OPTIONAL_FILES, REQUIRED_FILES
except ImportError:  # pragma: no cover - supports python -m scripts.review_lint
    from .schema import CSV_SCHEMAS, ENUM_SCHEMAS, OPTIONAL_FILES, REQUIRED_FILES

FENCED_CODE_RE = re.compile(r"```.*?```", re.DOTALL)
INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
# Avoid variable subscripts like x[0] and Markdown links/defs like [1](url) or [1]: url
REF_RE = re.compile(r"(?<![A-Za-z0-9_])\[(\d+)\](?!\s*[\(:])")
RANGE_RE = re.compile(
    r"(?<![A-Za-z0-9_])\[(\d+)\]\s*[–—-]\s*\[(\d+)\](?!\s*[\(:])"
    r"|(?<![A-Za-z0-9_])\[(\d+)\s*[–—-]\s*(\d+)\](?!\s*[\(:])"
)

DOI_RE = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/)?10\.\d{4,9}/\S+$", re.IGNORECASE)
PLACEHOLDER_AUTHOR_RE = re.compile(
    r"authors?\s+listed\s+on|official\s+record|\bsee\s+source\b|\bunknown\s+authors?\b|\btbd\b",
    re.IGNORECASE,
)
GENERIC_LOCATOR_RE = re.compile(
    r"^\s*(?:see\s+(?:evidence_table|table)|same\s+as\s+above|n/?a|tbd)\b",
    re.IGNORECASE,
)
ABSTRACT_LOCATOR_RE = re.compile(
    r"\b(?:abstract|highlights|metadata|title\s+page|landing\s+page)\b",
    re.IGNORECASE,
)
FULLTEXT_LOCATOR_RE = re.compile(
    r"\bpp?\.?\s*\d|\bpages?\s*\d|\bsec(?:tion)?s?\b|\btables?\b|\bfigs?\b|\bfigures?\b"
    r"|\beq(?:uation)?s?\b|\bappendix\b|\bchap(?:ter)?s?\b|\bfull\s*text\b|§"
    r"|第\s*[0-9一二三四五六七八九十]+\s*[节章页]|表\s*\d|图\s*\d",
    re.IGNORECASE,
)
REF_HEADING_RE = re.compile(r"^##\s+(?:参考文献|References)\s*$", re.MULTILINE)
NEXT_H2_RE = re.compile(r"^##\s+\S", re.MULTILINE)
ABBREV_DOT_RE = re.compile(
    r"\b(?:e\.g|i\.e|et\s+al|vs|cf|fig|figs|sec|secs|pp|vol|no|dr|prof|inc|ltd)\.",
    re.IGNORECASE,
)
SENTENCE_SPLIT_RE = re.compile(r"[。！？!?\n]+|\.(?=\s+|$)")
SYS_CLAIM_RE = re.compile(r"\bprisma\b|\bsystematic\s+review\b|系统综述|系统性综述|数据库穷尽", re.IGNORECASE)
NEGATION_RE = re.compile(
    r"\b(?:not|non-|never|neither|no|without|avoid|do\s+not|cannot|can't|rather\s+than|instead\s+of"
    r"|unlike|differ\w*|distinct|contrast\w*|contrary|short\s+of|lack\w*|absent|exclud\w*|disclaim\w*)\b"
    r"|不|非|未|无|并非|而非|有别于|区别|异于|避免|切勿|拒绝|免于|缺少|缺乏",
    re.IGNORECASE,
)

CORE_ERROR_ENUMS = {
    ("screening.csv", "final_decision"),
    ("screening.csv", "pass_a_decision"),
    ("screening.csv", "pass_b_decision"),
    ("evidence_table.csv", "evidence_strength"),
    ("bibliometrics.csv", "bibliometric_status"),
}
PAPER_SPECIFIC_EVIDENCE_COLS = (
    "datasets",
    "method",
    "comparators",
    "outcomes",
    "key_findings",
    "limitations",
    "citable_claim",
)


def cell(row: dict, column: str) -> str:
    """Return a stripped CSV value even if a malformed row has an empty cell."""
    return (row.get(column) or "").strip()


def read_rows(path: Path, fields: list[str], issues: list[dict]) -> list[dict]:
    if not path.exists():
        issues.append({"severity": "error", "file": path.name, "message": "missing required file"})
        return []
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            actual = reader.fieldnames or []
            missing = [field for field in fields if field not in actual]
            if missing:
                issues.append({"severity": "error", "file": path.name, "message": f"missing columns: {missing}"})
            return list(reader)
    except (OSError, UnicodeError, csv.Error) as exc:
        issues.append({"severity": "error", "file": path.name, "message": f"cannot read CSV: {exc}"})
        return []


def unique_check(rows: list[dict], column: str, filename: str, issues: list[dict]) -> None:
    values = [cell(row, column) for row in rows if cell(row, column)]
    seen: set[str] = set()
    duplicates: set[str] = set()
    for value in values:
        if value in seen:
            duplicates.add(value)
        seen.add(value)
    if duplicates:
        issues.append({"severity": "error", "file": filename, "message": f"duplicate {column}: {sorted(duplicates)}"})


def strip_code(text: str) -> str:
    cleaned = FENCED_CODE_RE.sub(" ", text or "")
    return INLINE_CODE_RE.sub(" ", cleaned)


def _is_year_token(num: int, max_known_ref: int = 0) -> bool:
    return 1900 <= num <= 2099 and max_known_ref < 1900


def scan_citations(
    text: str,
    *,
    max_known_ref: int = 0,
    ignore_broad_threshold: int | None = None,
) -> tuple[set[int], list[tuple[str, str]]]:
    """Extract numeric citations and detect malformed ranges without code/link/year false positives."""
    cleaned = strip_code(text)
    values: set[int] = set()
    range_issues: list[tuple[str, str]] = []
    spans_to_mask: list[tuple[int, int]] = []

    for match in RANGE_RE.finditer(cleaned):
        start = int(match.group(1) or match.group(3))
        end = int(match.group(2) or match.group(4))
        raw = match.group(0)
        if _is_year_token(start, max_known_ref) and _is_year_token(end, max_known_ref):
            spans_to_mask.append(match.span())
            continue
        if start > end:
            range_issues.append(("error", f"reversed citation range: {raw}"))
            values.update((start, end))
        elif end - start > 100:
            range_issues.append(("warning", f"suspiciously wide citation range (>100): {raw}"))
            values.update((start, end))
        else:
            if ignore_broad_threshold is not None and (end - start + 1) > ignore_broad_threshold:
                spans_to_mask.append(match.span())
                continue
            values.update(range(start, end + 1))
        spans_to_mask.append(match.span())

    # Mask matched ranges so individual REF_RE doesn't re-add broad-masked endpoints
    if spans_to_mask:
        chars = list(cleaned)
        for s_idx, e_idx in spans_to_mask:
            for i in range(s_idx, e_idx):
                chars[i] = " "
        cleaned = "".join(chars)

    for match in REF_RE.finditer(cleaned):
        num = int(match.group(1))
        if _is_year_token(num, max_known_ref):
            continue
        values.add(num)

    return values, range_issues


def refs_in(text: str) -> set[int]:
    values, _ = scan_citations(text)
    return values


def expand_record_ids(expr: str, known_ids: set[str] | None = None) -> set[str]:
    ids: set[str] = set()
    if not expr:
        return ids
    if expr.strip().lower() in {"none", "n/a", "not_applicable", "0", "-"}:
        return ids

    def _resolve(prefix: str, num: int, width: int) -> str:
        candidate = f"{prefix}{num:0{width}d}" if width else f"{prefix}{num}"
        if known_ids and candidate not in known_ids:
            for pad in (2, 3, 0):
                alt = f"{prefix}{num:0{pad}d}" if pad else f"{prefix}{num}"
                if alt in known_ids:
                    return alt
        return candidate

    for token in re.split(r"[,;\s]+", expr.strip()):
        if not token:
            continue
        range_match = re.fullmatch(r"([A-Za-z]+)(\d+)\s*[–—-]\s*(?:[A-Za-z]+)?(\d+)", token)
        if range_match:
            prefix, s_raw, e_raw = range_match.group(1), range_match.group(2), range_match.group(3)
            start, end = int(s_raw), int(e_raw)
            width = len(s_raw) if s_raw.startswith("0") else 0
            if start <= end and end - start <= 500:
                for idx in range(start, end + 1):
                    ids.add(_resolve(prefix, idx, width))
            continue
        single_match = re.fullmatch(r"([A-Za-z]+)(\d+)", token)
        if single_match:
            prefix, n_raw = single_match.group(1), single_match.group(2)
            width = len(n_raw) if n_raw.startswith("0") else 0
            ids.add(_resolve(prefix, int(n_raw), width))
    return ids


def split_draft_sections(draft_text: str) -> tuple[str, str | None]:
    match = REF_HEADING_RE.search(draft_text)
    if not match:
        return draft_text, None
    prose_body = draft_text[: match.start()]
    after = draft_text[match.end() :]
    next_h2 = NEXT_H2_RE.search(after)
    if next_h2:
        ref_section = after[: next_h2.start()]
        prose_body = prose_body + "\n" + after[next_h2.start() :]
    else:
        ref_section = after
    return prose_body, ref_section


def validate_enums(
    rows: list[dict],
    filename: str,
    id_col: str,
    issues: list[dict],
) -> None:
    col_enums = ENUM_SCHEMAS.get(filename, {})
    for idx, row in enumerate(rows, start=1):
        row_label = cell(row, id_col) or f"row {idx}"
        for col, allowed in col_enums.items():
            val = cell(row, col)
            if not val:
                continue
            if val not in allowed:
                severity = "error" if (filename, col) in CORE_ERROR_ENUMS else "warning"
                issues.append(
                    {
                        "severity": severity,
                        "file": filename,
                        "message": f"{row_label} has invalid {col}='{val}' (allowed: {sorted(allowed)})",
                    }
                )


def check_ref_column_group(
    text: str,
    ref_numbers: set[int],
    max_ref: int,
    filename: str,
    row_label: str,
    issues: list[dict],
) -> set[int]:
    mentioned, range_issues = scan_citations(text, max_known_ref=max_ref)
    for sev, msg in range_issues:
        issues.append({"severity": sev, "file": filename, "message": f"{row_label}: {msg}"})
    unknown = sorted(mentioned - ref_numbers)
    if unknown:
        issues.append({"severity": "error", "file": filename, "message": f"{row_label} cites unknown refs: {unknown}"})
    return mentioned


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project_dir")
    parser.add_argument("--output", help="Report path; defaults to review_lint_report.json in the project")
    args = parser.parse_args(argv)

    project = Path(args.project_dir).expanduser().resolve()
    issues: list[dict] = []
    rows: dict[str, list[dict]] = {}
    for filename, fields in CSV_SCHEMAS.items():
        if filename in OPTIONAL_FILES and not (project / filename).exists():
            rows[filename] = []
            continue
        rows[filename] = read_rows(project / filename, fields, issues)
    for filename in ("metadata.json", "review_draft.md"):
        if not (project / filename).exists():
            issues.append({"severity": "error", "file": filename, "message": "missing required file"})

    screening = rows["screening.csv"]
    evidence = rows["evidence_table.csv"]
    reference_map = rows["reference_map.csv"]
    claims = rows["claim_registry.csv"]
    claim_conf = rows["claim_confidence.csv"]
    search_log = rows["search_log.csv"]
    comparisons = rows["comparison_matrix.csv"]
    conflicts = rows["conflict_matrix.csv"]
    routes = rows["evidence_matrix_by_route.csv"]
    coverage_audit = rows["coverage_audit.csv"]
    bibliometrics = rows.get("bibliometrics.csv", [])

    # 1. Primary key uniqueness checks across all tables
    unique_check(screening, "record_id", "screening.csv", issues)
    unique_check(evidence, "record_id", "evidence_table.csv", issues)
    unique_check(evidence, "ref_no", "evidence_table.csv", issues)
    unique_check(reference_map, "ref_no", "reference_map.csv", issues)
    unique_check(reference_map, "record_id", "reference_map.csv", issues)
    unique_check(claims, "claim_id", "claim_registry.csv", issues)
    unique_check(claim_conf, "claim_id", "claim_confidence.csv", issues)
    unique_check(search_log, "search_id", "search_log.csv", issues)
    unique_check(comparisons, "comparison_id", "comparison_matrix.csv", issues)
    unique_check(conflicts, "conflict_id", "conflict_matrix.csv", issues)
    unique_check(routes, "route_id", "evidence_matrix_by_route.csv", issues)
    unique_check(routes, "technical_route", "evidence_matrix_by_route.csv", issues)
    unique_check(bibliometrics, "record_id", "bibliometrics.csv", issues)

    seen_cov_keys: set[tuple[str, str]] = set()
    dup_cov_keys: set[str] = set()
    for row in coverage_audit:
        key = (cell(row, "dimension"), cell(row, "value"))
        if key[0] or key[1]:
            if key in seen_cov_keys:
                dup_cov_keys.add(f"{key[0]}:{key[1]}")
            seen_cov_keys.add(key)
    if dup_cov_keys:
        issues.append(
            {
                "severity": "error",
                "file": "coverage_audit.csv",
                "message": f"duplicate (dimension, value) rows: {sorted(dup_cov_keys)}",
            }
        )

    # 2. Controlled vocabulary checks
    id_columns = {
        "screening.csv": "record_id",
        "evidence_table.csv": "record_id",
        "reference_map.csv": "record_id",
        "claim_registry.csv": "claim_id",
        "claim_confidence.csv": "claim_id",
        "search_log.csv": "search_id",
        "comparison_matrix.csv": "comparison_id",
        "conflict_matrix.csv": "conflict_id",
        "evidence_matrix_by_route.csv": "route_id",
        "bibliometrics.csv": "record_id",
    }
    for filename, id_col in id_columns.items():
        if rows.get(filename):
            validate_enums(rows[filename], filename, id_col, issues)

    # 3. Screening consistency, DOI syntax, and author placeholder checks
    for idx, row in enumerate(screening, start=1):
        rec_id = cell(row, "record_id") or f"row {idx}"
        decision = cell(row, "final_decision")
        if not decision:
            issues.append({"severity": "error", "file": "screening.csv", "message": f"{rec_id} is missing final_decision"})

        pass_a = cell(row, "pass_a_decision")
        pass_b = cell(row, "pass_b_decision")
        if decision == "keep":
            if (pass_a and pass_a != "keep") or (pass_b and pass_b != "keep"):
                issues.append(
                    {
                        "severity": "error",
                        "file": "screening.csv",
                        "message": f"{rec_id} has final_decision='keep' but pass_a='{pass_a}', pass_b='{pass_b}'",
                    }
                )
        elif decision == "exclude":
            if pass_a == "exclude" and pass_b == "exclude":
                issues.append(
                    {
                        "severity": "warning",
                        "file": "screening.csv",
                        "message": (
                            f"{rec_id} marks both pass_a_decision and pass_b_decision as 'exclude'; "
                            "use pass_b_decision='not_applicable' when excluded in Pass A, or pass_a_decision='keep' when excluded in Pass B"
                        ),
                    }
                )
            elif pass_a == "keep" and pass_b == "keep":
                issues.append(
                    {
                        "severity": "error",
                        "file": "screening.csv",
                        "message": f"{rec_id} has final_decision='exclude' despite pass_a='keep' and pass_b='keep'",
                    }
                )
            if not cell(row, "screening_reason") and not cell(row, "pass_a_reason"):
                issues.append({"severity": "warning", "file": "screening.csv", "message": f"{rec_id} excluded without a screening reason"})
            elif pass_b == "exclude" and not cell(row, "screening_reason"):
                issues.append({"severity": "warning", "file": "screening.csv", "message": f"{rec_id} excluded without a screening reason"})

        if not cell(row, "candidate_source"):
            issues.append({"severity": "warning", "file": "screening.csv", "message": f"{rec_id} has no candidate_source"})

        authors = cell(row, "authors")
        if authors and PLACEHOLDER_AUTHOR_RE.search(authors):
            sev = "error" if decision == "keep" else "warning"
            issues.append(
                {
                    "severity": sev,
                    "file": "screening.csv",
                    "message": f"{rec_id} uses placeholder authors ('{authors}'); record verified author names",
                }
            )

        doi = cell(row, "doi")
        if doi and not DOI_RE.match(doi):
            issues.append({"severity": "error", "file": "screening.csv", "message": f"{rec_id} has malformed DOI: {doi}"})

    all_screening_ids = {cell(row, "record_id") for row in screening if cell(row, "record_id")}
    keep_ids = {cell(row, "record_id") for row in screening if cell(row, "final_decision") == "keep"}
    evidence_ids = {cell(row, "record_id") for row in evidence if cell(row, "record_id")}

    missing_evidence = sorted(keep_ids - evidence_ids)
    if missing_evidence:
        issues.append({"severity": "error", "file": "evidence_table.csv", "message": f"kept records missing evidence: {missing_evidence}"})

    unknown_evidence = sorted(evidence_ids - keep_ids)
    if unknown_evidence:
        issues.append({"severity": "error", "file": "evidence_table.csv", "message": f"evidence for non-kept records: {unknown_evidence}"})

    map_ids = {cell(row, "record_id") for row in reference_map if cell(row, "record_id")}
    unknown_map = sorted(map_ids - keep_ids)
    if unknown_map:
        issues.append({"severity": "error", "file": "reference_map.csv", "message": f"references for non-kept records: {unknown_map}"})
    missing_map = sorted(keep_ids - map_ids)
    if missing_map:
        issues.append({"severity": "error", "file": "reference_map.csv", "message": f"kept records missing reference mapping: {missing_map}"})

    # 4. Search log provenance checks
    if screening and not search_log:
        issues.append({"severity": "warning", "file": "search_log.csv", "message": "screening has candidates but search_log.csv is empty"})
    elif search_log:
        logged_ids: set[str] = set()
        for row in search_log:
            logged_ids |= expand_record_ids(cell(row, "records_exported_or_added"), all_screening_ids)
        if logged_ids:
            unknown_logged = sorted(logged_ids - all_screening_ids)
            if unknown_logged:
                issues.append(
                    {
                        "severity": "error",
                        "file": "search_log.csv",
                        "message": f"records_exported_or_added cites unknown record_ids: {unknown_logged}",
                    }
                )
            unlogged = sorted(all_screening_ids - logged_ids)
            if unlogged:
                issues.append(
                    {
                        "severity": "warning",
                        "file": "search_log.csv",
                        "message": f"screening records missing from search_log.csv records_exported_or_added: {unlogged}",
                    }
                )
        elif len(screening) >= 2:
            issues.append(
                {
                    "severity": "warning",
                    "file": "search_log.csv",
                    "message": "search_log.csv has no records_exported_or_added values linking queries to screening record_ids",
                }
            )

    # 5. Evidence table boundary, locator, quality decoupling, and anti-boilerplate checks
    cloned_mkc_rows: list[str] = []
    for idx, row in enumerate(evidence, start=1):
        rec_id = cell(row, "record_id") or f"row {idx}"
        ev_ref_no = cell(row, "ref_no")
        if not ev_ref_no:
            issues.append(
                {
                    "severity": "error",
                    "file": "evidence_table.csv",
                    "message": f"{rec_id} is missing ref_no (run scripts/sync_derived.py --assign-missing-refs)",
                }
            )
        elif not re.fullmatch(r"\[\d+\]", ev_ref_no):
            issues.append({"severity": "error", "file": "evidence_table.csv", "message": f"{rec_id} has invalid ref_no: {ev_ref_no}"})
        strength = cell(row, "evidence_strength")
        locator = cell(row, "evidence_locator")
        if not strength:
            issues.append({"severity": "error", "file": "evidence_table.csv", "message": f"{rec_id} is missing evidence_strength"})
        elif strength == "partial":
            checked = cell(row, "evidence_checked").lower()
            has_verified = bool(re.search(r"(?<!not_)\bverified\s*:", checked))
            has_not_verified = bool(re.search(r"\bnot_verified\s*:", checked))
            if not has_verified or not has_not_verified:
                issues.append({"severity": "warning", "file": "evidence_table.csv", "message": f"{rec_id} partial evidence should separate verified and not_verified"})
        elif strength == "strong" and locator:
            if ABSTRACT_LOCATOR_RE.search(locator) and not FULLTEXT_LOCATOR_RE.search(locator):
                issues.append(
                    {
                        "severity": "error",
                        "file": "evidence_table.csv",
                        "message": (
                            f"{rec_id} is marked 'strong' but evidence_locator ('{locator}') only cites "
                            "abstract/highlights/metadata without full-text section, page, table, or figure locators"
                        ),
                    }
                )

        if not locator:
            issues.append({"severity": "warning", "file": "evidence_table.csv", "message": f"{rec_id} has no evidence_locator"})

        doi = cell(row, "doi")
        if doi and not DOI_RE.match(doi):
            issues.append({"severity": "error", "file": "evidence_table.csv", "message": f"{rec_id} has malformed DOI: {doi}"})

        m_txt, kf_txt, cc_txt = cell(row, "method"), cell(row, "key_findings"), cell(row, "citable_claim")
        if m_txt and m_txt == kf_txt == cc_txt:
            cloned_mkc_rows.append(rec_id)

    if cloned_mkc_rows:
        issues.append(
            {
                "severity": "warning",
                "file": "evidence_table.csv",
                "message": (
                    f"{len(cloned_mkc_rows)}/{len(evidence)} rows duplicate identical text across "
                    f"method, key_findings, and citable_claim (e.g. {cloned_mkc_rows[:5]})"
                ),
            }
        )

    if len(evidence) >= 4:
        for col in PAPER_SPECIFIC_EVIDENCE_COLS:
            non_empty = [cell(r, col) for r in evidence if cell(r, col)]
            if len(non_empty) >= 4 and len(set(non_empty)) == 1:
                issues.append(
                    {
                        "severity": "warning",
                        "file": "evidence_table.csv",
                        "message": f"column '{col}' repeats identical boilerplate text across all {len(non_empty)} rows",
                    }
                )

    if len(evidence) >= 5:
        strong_quals = {cell(r, "methodological_quality") for r in evidence if cell(r, "evidence_strength") == "strong" and cell(r, "methodological_quality")}
        partial_quals = {cell(r, "methodological_quality") for r in evidence if cell(r, "evidence_strength") == "partial" and cell(r, "methodological_quality")}
        if len(strong_quals) == 1 and len(partial_quals) == 1 and strong_quals != partial_quals:
            issues.append(
                {
                    "severity": "warning",
                    "file": "evidence_table.csv",
                    "message": (
                        "methodological_quality is 100% collinear with evidence_strength across all rows; "
                        "evaluate study design quality independently of full-text availability"
                    ),
                }
            )

    # 6. Reference map numbering and field-sync checks
    ref_numbers: set[int] = set()
    for idx, row in enumerate(reference_map, start=1):
        rm_label = cell(row, "record_id") or f"row {idx}"
        rm_ref = cell(row, "ref_no")
        match = re.fullmatch(r"\[(\d+)\]", rm_ref)
        if match:
            ref_numbers.add(int(match.group(1)))
        elif rm_ref:
            issues.append({"severity": "error", "file": "reference_map.csv", "message": f"{rm_label} has invalid ref_no: {row.get('ref_no')}"})
        else:
            issues.append({"severity": "error", "file": "reference_map.csv", "message": f"{rm_label} is missing ref_no"})
    max_ref = max(ref_numbers) if ref_numbers else 0

    map_row_by_record = {cell(row, "record_id"): row for row in reference_map if cell(row, "record_id")}
    for row in evidence:
        record_id = cell(row, "record_id")
        map_row = map_row_by_record.get(record_id)
        if map_row is None:
            issues.append({"severity": "error", "file": "reference_map.csv", "message": f"{record_id} missing from reference_map"})
            continue
        mapped_ref = cell(map_row, "ref_no")
        if mapped_ref != cell(row, "ref_no"):
            issues.append({"severity": "error", "file": "reference_map.csv", "message": f"{record_id} ref_no mismatch: evidence={cell(row, 'ref_no')}, map={mapped_ref}"})
        for shared_col in ("title", "year", "doi", "evidence_strength", "methodological_quality"):
            ev_val, mp_val = cell(row, shared_col), cell(map_row, shared_col)
            if ev_val and mp_val and ev_val != mp_val:
                issues.append(
                    {
                        "severity": "warning",
                        "file": "reference_map.csv",
                        "message": f"{record_id} {shared_col} differs from evidence_table.csv (run scripts/sync_derived.py)",
                    }
                )

    # 7. Comparison, conflict, route matrices, and claim registry/confidence checks
    for row in comparisons:
        comp_id = cell(row, "comparison_id") or "comparison row"
        for column in ("ref_a", "ref_b"):
            check_ref_column_group(cell(row, column), ref_numbers, max_ref, "comparison_matrix.csv", f"{comp_id}.{column}", issues)

    for row in conflicts:
        conf_id = cell(row, "conflict_id") or "conflict row"
        combined = " ".join(cell(row, key) for key in ("evidence_for", "evidence_against_or_boundary"))
        check_ref_column_group(combined, ref_numbers, max_ref, "conflict_matrix.csv", conf_id, issues)

    if routes:
        route_refs: set[int] = set()
        defined_routes = {cell(row, "technical_route") for row in routes if cell(row, "technical_route")}
        for row in routes:
            r_id = cell(row, "route_id") or "route row"
            route_refs |= check_ref_column_group(cell(row, "included_refs"), ref_numbers, max_ref, "evidence_matrix_by_route.csv", r_id, issues)
        missing_in_routes = sorted(ref_numbers - route_refs)
        if missing_in_routes:
            issues.append(
                {
                    "severity": "warning",
                    "file": "evidence_matrix_by_route.csv",
                    "message": f"kept refs omitted from all technical routes: {missing_in_routes}",
                }
            )
        unaligned_ev_routes = sorted(
            {
                f"{cell(r, 'record_id')}:{cell(r, 'technical_route')}"
                for r in evidence
                if cell(r, "technical_route") and cell(r, "technical_route") not in defined_routes
            }
        )
        if unaligned_ev_routes:
            issues.append(
                {
                    "severity": "warning",
                    "file": "evidence_matrix_by_route.csv",
                    "message": (
                        f"{len(unaligned_ev_routes)} evidence_table.csv rows use technical_route names "
                        f"not matching evidence_matrix_by_route.csv (e.g. {unaligned_ev_routes[:3]})"
                    ),
                }
            )
    elif len(keep_ids) >= 2:
        issues.append(
            {
                "severity": "warning",
                "file": "evidence_matrix_by_route.csv",
                "message": "multiple kept records exist but evidence_matrix_by_route.csv is empty",
            }
        )

    for row in claims:
        c_id = cell(row, "claim_id") or "claim row"
        combined = " ".join(cell(row, key) for key in ("supporting_refs", "contradicting_refs", "evidence_locators"))
        check_ref_column_group(combined, ref_numbers, max_ref, "claim_registry.csv", c_id, issues)
        loc = cell(row, "evidence_locators")
        if not loc or GENERIC_LOCATOR_RE.search(loc):
            issues.append(
                {
                    "severity": "warning",
                    "file": "claim_registry.csv",
                    "message": f"{c_id} has empty or generic evidence_locators ('{loc}'); record concrete '[ref] section/page/table' locators",
                }
            )
        if cell(row, "claim_type") == "conflict" and not cell(row, "contradicting_refs") and not cell(row, "boundary_conditions"):
            issues.append(
                {
                    "severity": "warning",
                    "file": "claim_registry.csv",
                    "message": f"{c_id} has claim_type='conflict' without contradicting_refs or boundary_conditions",
                }
            )

    if len(claims) >= 3:
        sens_vals = [cell(r, "sensitivity_without_partial") for r in claims if cell(r, "sensitivity_without_partial")]
        if len(sens_vals) >= 3 and len(set(sens_vals)) == 1:
            issues.append(
                {
                    "severity": "warning",
                    "file": "claim_registry.csv",
                    "message": "all claim rows copy identical sensitivity_without_partial text; assess claim-specific sensitivity",
                }
            )

    expected_conf_fields = CSV_SCHEMAS["claim_confidence.csv"]
    expected_conf = [{f: cell(r, f) for f in expected_conf_fields} for r in claims]
    actual_conf = [{f: cell(r, f) for f in expected_conf_fields} for r in claim_conf]
    if expected_conf != actual_conf:
        issues.append(
            {
                "severity": "error",
                "file": "claim_confidence.csv",
                "message": "claim_confidence.csv is out of sync with claim_registry.csv (run scripts/sync_derived.py)",
            }
        )

    # 8. Coverage audit reconciliation
    actual_strong = sum(1 for row in evidence if cell(row, "evidence_strength") == "strong")
    actual_partial = sum(1 for row in evidence if cell(row, "evidence_strength") == "partial")
    if coverage_audit:
        by_dim: dict[str, list[dict]] = {}
        for idx, row in enumerate(coverage_audit, start=1):
            dim = cell(row, "dimension") or f"row_{idx}"
            by_dim.setdefault(dim, []).append(row)
            try:
                n_rec = int(cell(row, "n_records"))
                n_kp = int(cell(row, "n_keep"))
                n_st = int(cell(row, "n_strong"))
                n_pt = int(cell(row, "n_partial"))
                sh = float(cell(row, "share_keep") or "0")
            except ValueError as exc:
                issues.append({"severity": "error", "file": "coverage_audit.csv", "message": f"row {idx} ({dim}) has non-numeric count/share: {exc}"})
                continue
            if min(n_rec, n_kp, n_st, n_pt) < 0 or sh < 0:
                issues.append({"severity": "error", "file": "coverage_audit.csv", "message": f"row {idx} ({dim}) has negative count/share"})
            if n_st + n_pt != n_kp:
                issues.append(
                    {
                        "severity": "error",
                        "file": "coverage_audit.csv",
                        "message": f"{dim}={cell(row, 'value')}: n_strong ({n_st}) + n_partial ({n_pt}) != n_keep ({n_kp})",
                    }
                )
            if n_kp > n_rec:
                issues.append(
                    {
                        "severity": "error",
                        "file": "coverage_audit.csv",
                        "message": f"{dim}={cell(row, 'value')}: n_keep ({n_kp}) > n_records ({n_rec})",
                    }
                )

        for dim, dim_rows in by_dim.items():
            try:
                sum_rec = sum(int(cell(r, "n_records")) for r in dim_rows)
                sum_kp = sum(int(cell(r, "n_keep")) for r in dim_rows)
                sum_st = sum(int(cell(r, "n_strong")) for r in dim_rows)
                sum_pt = sum(int(cell(r, "n_partial")) for r in dim_rows)
                sum_sh = sum(float(cell(r, "share_keep") or "0") for r in dim_rows)
            except ValueError:
                continue
            if sum_kp != len(keep_ids) or sum_st != actual_strong or sum_pt != actual_partial:
                issues.append(
                    {
                        "severity": "warning",
                        "file": "coverage_audit.csv",
                        "message": (
                            f"dimension '{dim}' sums (keep={sum_kp}, strong={sum_st}, partial={sum_pt}) "
                            f"differ from project totals (keep={len(keep_ids)}, strong={actual_strong}, partial={actual_partial})"
                        ),
                    }
                )
            if dim in {"publication_year", "venue", "venue_group", "document_type"} and sum_rec != len(screening):
                issues.append(
                    {
                        "severity": "warning",
                        "file": "coverage_audit.csv",
                        "message": f"dimension '{dim}' sum(n_records)={sum_rec} differs from screening candidate_count={len(screening)}",
                    }
                )
            if len(keep_ids) > 0 and abs(sum_sh - 1.0) > 0.02:
                issues.append(
                    {
                        "severity": "warning",
                        "file": "coverage_audit.csv",
                        "message": f"dimension '{dim}' sum(share_keep)={sum_sh:.3f} does not sum to ~1.0",
                    }
                )
    elif len(keep_ids) >= 2:
        issues.append(
            {
                "severity": "warning",
                "file": "coverage_audit.csv",
                "message": "multiple kept records exist but coverage_audit.csv is empty (run scripts/sync_derived.py)",
            }
        )

    # 9. Bibliometrics relational and semantic checks
    if bibliometrics:
        bio_ids = {cell(row, "record_id") for row in bibliometrics if cell(row, "record_id")}
        unknown_bio = sorted(bio_ids - keep_ids)
        if unknown_bio:
            issues.append({"severity": "error", "file": "bibliometrics.csv", "message": f"bibliometrics for non-kept records: {unknown_bio}"})
        missing_bio = sorted(keep_ids - bio_ids)
        if missing_bio:
            issues.append({"severity": "warning", "file": "bibliometrics.csv", "message": f"kept records missing bibliometrics: {missing_bio}"})
        for row in bibliometrics:
            rec_id = cell(row, "record_id") or "bibliometrics row"
            bio_ref = cell(row, "ref_no")
            map_row = map_row_by_record.get(rec_id)
            if map_row and bio_ref and bio_ref != cell(map_row, "ref_no"):
                issues.append(
                    {
                        "severity": "error",
                        "file": "bibliometrics.csv",
                        "message": f"{rec_id} ref_no mismatch: bibliometrics={bio_ref}, reference_map={cell(map_row, 'ref_no')}",
                    }
                )
            status = cell(row, "bibliometric_status")
            if not status:
                issues.append({"severity": "error", "file": "bibliometrics.csv", "message": f"{rec_id} is missing bibliometric_status"})
            vtype = cell(row, "venue_type").lower()
            jif = cell(row, "journal_impact_factor")
            cas = cell(row, "cas_quartile")
            ctier = cell(row, "conference_tier")
            citation = cell(row, "citation_count")
            if ("conference" in vtype or "workshop" in vtype) and (jif or cas):
                issues.append(
                    {
                        "severity": "error",
                        "file": "bibliometrics.csv",
                        "message": f"{rec_id} conference/workshop record must not populate journal_impact_factor or cas_quartile",
                    }
                )
            if status == "not_applicable" and any((jif, cas, ctier, citation)):
                issues.append(
                    {
                        "severity": "warning",
                        "file": "bibliometrics.csv",
                        "message": (
                            f"{rec_id} has bibliometric_status='not_applicable' despite populated tier/metric fields; "
                            "use 'partial' when conference_tier is verified while citation_count is unverified"
                        ),
                    }
                )
            if citation and (not citation.isdigit() or int(citation) < 0):
                issues.append({"severity": "error", "file": "bibliometrics.csv", "message": f"{rec_id} has invalid citation_count: {citation}"})
            if citation and not cell(row, "citation_as_of"):
                issues.append({"severity": "warning", "file": "bibliometrics.csv", "message": f"{rec_id} has citation_count without citation_as_of"})

    # 10. Metadata JSON counts (fixing 0-bypass bug) and final_year_complete check
    metadata: dict = {}
    metadata_path = project / "metadata.json"
    if metadata_path.exists():
        try:
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            meta_mode = metadata.get("search_mode")
            if meta_mode is not None and meta_mode not in {"targeted", "systematic"}:
                issues.append(
                    {
                        "severity": "error",
                        "file": "metadata.json",
                        "message": f"invalid search_mode='{meta_mode}' (allowed: ['systematic', 'targeted'])",
                    }
                )
            expected = {
                "candidate_count": len(screening),
                "keep_count": len(keep_ids),
                "exclude_count": sum(1 for row in screening if cell(row, "final_decision") == "exclude"),
                "strong_count": actual_strong,
                "partial_count": actual_partial,
            }
            for key, actual in expected.items():
                declared = metadata.get(key)
                if isinstance(declared, int) and declared != actual:
                    issues.append(
                        {
                            "severity": "warning",
                            "file": "metadata.json",
                            "message": f"{key}={declared} but current rows imply {actual} (run scripts/sync_derived.py)",
                        }
                    )
            end_year = metadata.get("end_year")
            cutoff_raw = metadata.get("cutoff_date")
            fyc = metadata.get("final_year_complete")
            if isinstance(end_year, int) and isinstance(cutoff_raw, str) and cutoff_raw and isinstance(fyc, bool):
                try:
                    cutoff = date.fromisoformat(cutoff_raw)
                    expected_fyc = cutoff.year > end_year or (
                        cutoff.year == end_year and cutoff.month == 12 and cutoff.day == 31
                    )
                    if fyc != expected_fyc:
                        issues.append(
                            {
                                "severity": "warning",
                                "file": "metadata.json",
                                "message": f"final_year_complete={fyc} contradicts end_year={end_year} and cutoff_date={cutoff_raw}",
                            }
                        )
                except ValueError:
                    issues.append({"severity": "error", "file": "metadata.json", "message": f"invalid cutoff_date: {cutoff_raw}"})
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            issues.append({"severity": "error", "file": "metadata.json", "message": f"invalid JSON: {exc}"})

    # 11. Draft citations, range masking, rendered bibliography, and systematic-claim boundary
    draft_path = project / "review_draft.md"
    if draft_path.exists():
        try:
            draft_text = draft_path.read_text(encoding="utf-8")
            cited_all, draft_range_issues = scan_citations(draft_text, max_known_ref=max_ref)
            for sev, msg in draft_range_issues:
                issues.append({"severity": sev, "file": "review_draft.md", "message": msg})
            unknown = sorted(cited_all - ref_numbers)
            if unknown:
                issues.append({"severity": "error", "file": "review_draft.md", "message": f"draft cites unknown refs: {unknown}"})

            prose_body, ref_section = split_draft_sections(draft_text)
            prose_cited, _ = scan_citations(prose_body, max_known_ref=max_ref)

            if len(ref_numbers) >= 2 and (prose_cited or len(prose_body.splitlines()) > 12):
                uncited = sorted(ref_numbers - prose_cited)
                if uncited:
                    issues.append(
                        {
                            "severity": "warning",
                            "file": "review_draft.md",
                            "message": f"kept refs never cited in review_draft.md prose: {uncited}",
                        }
                    )
                elif len(ref_numbers) >= 6:
                    broad_threshold = max(5, len(ref_numbers) // 2)
                    specific_cited, _ = scan_citations(
                        prose_body,
                        max_known_ref=max_ref,
                        ignore_broad_threshold=broad_threshold,
                    )
                    masked_only = sorted(ref_numbers - specific_cited)
                    if masked_only:
                        issues.append(
                            {
                                "severity": "warning",
                                "file": "review_draft.md",
                                "message": (
                                    f"kept refs only covered by a broad catch-all range (>{broad_threshold} refs) "
                                    f"and never cited specifically in prose: {masked_only}"
                                ),
                            }
                        )

                ref_list_cited = scan_citations(ref_section or "", max_known_ref=max_ref)[0] if ref_section else set()
                missing_bib = sorted(ref_numbers - ref_list_cited)
                if missing_bib:
                    issues.append(
                        {
                            "severity": "warning",
                            "file": "review_draft.md",
                            "message": (
                                f"review_draft.md is missing rendered reference list entries for {len(missing_bib)} kept refs "
                                "(run scripts/sync_derived.py)"
                            ),
                        }
                    )

            if metadata.get("search_mode", "targeted") == "targeted":
                cleaned_prose = ABBREV_DOT_RE.sub(lambda m: m.group(0).replace(".", "_"), strip_code(prose_body))
                for sentence in SENTENCE_SPLIT_RE.split(cleaned_prose):
                    if SYS_CLAIM_RE.search(sentence) and not NEGATION_RE.search(sentence):
                        issues.append(
                            {
                                "severity": "error",
                                "file": "review_draft.md",
                                "message": (
                                    "targeted review draft mentions systematic review / PRISMA / exhaustive coverage "
                                    f"without explicit negation: '{sentence.strip()[:90]}'"
                                ),
                            }
                        )
                        break
        except (OSError, UnicodeError) as exc:
            issues.append({"severity": "error", "file": "review_draft.md", "message": f"cannot read draft: {exc}"})

    errors = sum(1 for issue in issues if issue["severity"] == "error")
    warnings = sum(1 for issue in issues if issue["severity"] == "warning")
    report = {
        "project_dir": str(project),
        "status": "pass" if errors == 0 else "fail",
        "summary": {"errors": errors, "warnings": warnings},
        "checks": {
            "screening_rows": len(screening),
            "evidence_rows": len(evidence),
            "reference_rows": len(reference_map),
            "claim_rows": len(claims),
            "route_rows": len(routes),
            "conflict_rows": len(conflicts),
            "coverage_audit_rows": len(coverage_audit),
            "required_files": len(REQUIRED_FILES),
        },
        "issues": issues,
    }
    report_path = Path(args.output).expanduser().resolve() if args.output else project / "review_lint_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if errors == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
