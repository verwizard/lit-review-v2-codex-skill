#!/usr/bin/env python3
"""Deterministically synchronize derived files and counts in a lit-review-v2 project."""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter
from datetime import date
from pathlib import Path

try:
    from schema import CSV_SCHEMAS
except ImportError:  # pragma: no cover - supports python -m scripts.sync_derived
    from .schema import CSV_SCHEMAS

REF_HEADING_RE = re.compile(r"^(##\s+(?:参考文献|References)\s*)$", re.MULTILINE)
NEXT_H2_RE = re.compile(r"^##\s+\S", re.MULTILINE)
CJK_RE = re.compile(r"[\u4e00-\u9fff]")


def cell(row: dict, column: str) -> str:
    return (row.get(column) or "").strip()


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv_rows(path: Path, fieldnames: list[str], rows: list[dict[str, object]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in fieldnames})


def parse_ref_num(ref_no: str) -> int | None:
    match = re.fullmatch(r"\[(\d+)\]", (ref_no or "").strip())
    return int(match.group(1)) if match else None


def assign_missing_ref_nos(evidence: list[dict[str, str]]) -> bool:
    """Assign sequential [N] numbers to any evidence rows missing ref_no."""
    used = {num for row in evidence if (num := parse_ref_num(cell(row, "ref_no"))) is not None}
    next_num = (max(used) + 1) if used else 1
    changed = False
    for row in evidence:
        if not cell(row, "ref_no"):
            while next_num in used:
                next_num += 1
            row["ref_no"] = f"[{next_num}]"
            used.add(next_num)
            next_num += 1
            changed = True
    return changed


def build_reference_map(
    screening: list[dict[str, str]],
    evidence: list[dict[str, str]],
) -> list[dict[str, str]]:
    screening_by_id = {cell(row, "record_id"): row for row in screening if cell(row, "record_id")}
    keep_ids = {rec_id for rec_id, row in screening_by_id.items() if cell(row, "final_decision") == "keep"}
    mapped: list[tuple[tuple[int, str], dict[str, str]]] = []
    for ev in evidence:
        rec_id = cell(ev, "record_id")
        if not rec_id or (screening_by_id and rec_id not in keep_ids):
            continue
        sc = screening_by_id.get(rec_id, {})
        ref_no = cell(ev, "ref_no")
        num = parse_ref_num(ref_no)
        sort_key = (num if num is not None else 10**9, rec_id)
        version_rel = cell(sc, "version_relation") or "independent"
        mapped.append(
            (
                sort_key,
                {
                    "ref_no": ref_no,
                    "record_id": rec_id,
                    "study_id": cell(ev, "study_id") or cell(sc, "study_id"),
                    "cite_key": cell(ev, "cite_key"),
                    "title": cell(ev, "title") or cell(sc, "title"),
                    "authors": cell(ev, "authors") or cell(sc, "authors"),
                    "year": cell(ev, "year") or cell(sc, "year"),
                    "venue": cell(ev, "venue") or cell(sc, "venue"),
                    "doi": cell(ev, "doi") or cell(sc, "doi"),
                    "version_relation": version_rel,
                    "evidence_strength": cell(ev, "evidence_strength"),
                    "methodological_quality": cell(ev, "methodological_quality"),
                    "source_url": cell(ev, "source_url") or cell(sc, "source_url"),
                },
            )
        )
    mapped.sort(key=lambda item: item[0])
    return [item[1] for item in mapped]


def build_claim_confidence(claims: list[dict[str, str]]) -> list[dict[str, str]]:
    fields = CSV_SCHEMAS["claim_confidence.csv"]
    return [{field: cell(row, field) for field in fields} for row in claims]


def format_share(n_keep: int, total_keep: int) -> str:
    if total_keep <= 0:
        return "0.000"
    return f"{n_keep / total_keep:.3f}"


def build_coverage_audit(
    screening: list[dict[str, str]],
    evidence: list[dict[str, str]],
    metadata: dict,
) -> list[dict[str, object]]:
    if not screening:
        return []

    ev_by_id = {cell(r, "record_id"): r for r in evidence if cell(r, "record_id")}
    keep_rows = [r for r in screening if cell(r, "final_decision") == "keep"]
    total_keep = len(keep_rows)

    start_year = metadata.get("start_year")
    end_year = metadata.get("end_year")
    cutoff_date = metadata.get("cutoff_date", "")
    final_year_complete = metadata.get("final_year_complete", True)

    audit_rows: list[dict[str, object]] = []

    # 1. publication_year across all screening candidates
    years = sorted({cell(r, "year") or "unknown" for r in screening})
    for yr in years:
        bucket = [r for r in screening if (cell(r, "year") or "unknown") == yr]
        kept = [r for r in bucket if cell(r, "final_decision") == "keep"]
        n_strong = sum(1 for r in kept if cell(ev_by_id.get(cell(r, "record_id"), {}), "evidence_strength") == "strong")
        n_partial = sum(1 for r in kept if cell(ev_by_id.get(cell(r, "record_id"), {}), "evidence_strength") == "partial")
        flag = ""
        notes = ""
        if yr.isdigit():
            yr_int = int(yr)
            if isinstance(start_year, int) and isinstance(end_year, int) and (yr_int < start_year or yr_int > end_year):
                flag = "outside_window"
                notes = f"Outside target window ({start_year}–{end_year})."
            elif isinstance(end_year, int) and yr_int == end_year and not final_year_complete:
                flag = "incomplete_year"
                notes = f"{yr} incomplete at cutoff {cutoff_date}." if cutoff_date else f"{yr} incomplete year."
        audit_rows.append(
            {
                "dimension": "publication_year",
                "value": yr,
                "n_records": len(bucket),
                "n_keep": len(kept),
                "n_strong": n_strong,
                "n_partial": n_partial,
                "share_keep": format_share(len(kept), total_keep),
                "flag": flag,
                "notes": notes,
            }
        )

    # 2. venue across all screening candidates (collapse singleton venues when >6 distinct venues)
    venue_counts = Counter(cell(r, "venue") or "unknown" for r in screening)
    collapse_singletons = len(venue_counts) > 6
    major_venues = sorted(
        [v for v, cnt in venue_counts.items() if not (collapse_singletons and cnt == 1)],
        key=lambda v: (-venue_counts[v], v),
    )
    venue_buckets: list[tuple[str, list[dict[str, str]]]] = [
        (v, [r for r in screening if (cell(r, "venue") or "unknown") == v]) for v in major_venues
    ]
    if collapse_singletons:
        singleton_rows = [r for r in screening if venue_counts[cell(r, "venue") or "unknown"] == 1]
        if singleton_rows:
            venue_buckets.append(("other venues", singleton_rows))

    for venue_label, bucket in venue_buckets:
        kept = [r for r in bucket if cell(r, "final_decision") == "keep"]
        n_strong = sum(1 for r in kept if cell(ev_by_id.get(cell(r, "record_id"), {}), "evidence_strength") == "strong")
        n_partial = sum(1 for r in kept if cell(ev_by_id.get(cell(r, "record_id"), {}), "evidence_strength") == "partial")
        share = (len(kept) / total_keep) if total_keep > 0 else 0.0
        flag = ""
        notes = ""
        if venue_label != "other venues" and len(kept) >= 3 and share >= 0.25:
            flag = "venue_concentration"
            notes = "Single-venue concentration >= 25% of kept studies."
        audit_rows.append(
            {
                "dimension": "venue",
                "value": venue_label,
                "n_records": len(bucket),
                "n_keep": len(kept),
                "n_strong": n_strong,
                "n_partial": n_partial,
                "share_keep": format_share(len(kept), total_keep),
                "flag": flag,
                "notes": notes,
            }
        )

    # 3. evidence_strength across kept studies
    total_strong = sum(1 for r in keep_rows if cell(ev_by_id.get(cell(r, "record_id"), {}), "evidence_strength") == "strong")
    total_partial = sum(1 for r in keep_rows if cell(ev_by_id.get(cell(r, "record_id"), {}), "evidence_strength") == "partial")
    audit_rows.append(
        {
            "dimension": "evidence_strength",
            "value": "strong",
            "n_records": total_strong,
            "n_keep": total_strong,
            "n_strong": total_strong,
            "n_partial": 0,
            "share_keep": format_share(total_strong, total_keep),
            "flag": "",
            "notes": "",
        }
    )
    partial_share = (total_partial / total_keep) if total_keep > 0 else 0.0
    audit_rows.append(
        {
            "dimension": "evidence_strength",
            "value": "partial",
            "n_records": total_partial,
            "n_keep": total_partial,
            "n_strong": 0,
            "n_partial": total_partial,
            "share_keep": format_share(total_partial, total_keep),
            "flag": "partial_heavy" if partial_share > 0.50 else "",
            "notes": "Over 50% of kept studies rely on bounded partial evidence." if partial_share > 0.50 else "",
        }
    )
    return audit_rows


def format_reference_entry(row: dict[str, str]) -> str:
    ref_no = cell(row, "ref_no")
    authors = cell(row, "authors") or "Unknown authors"
    year = cell(row, "year") or "n.d."
    title = cell(row, "title") or "Untitled"
    venue = cell(row, "venue")
    doi = cell(row, "doi")
    url = cell(row, "source_url")
    strength = cell(row, "evidence_strength")

    parts = [f"{ref_no} {authors} ({year}). {title}."]
    if venue:
        parts.append(f"*{venue}*.")
    if doi:
        clean_doi = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", doi)
        parts.append(f"DOI: https://doi.org/{clean_doi}")
    elif url:
        parts.append(f"URL: {url}")
    if strength == "partial":
        parts.append("[partial evidence]")
    return " ".join(parts)


def sync_draft_references(draft_text: str, reference_map: list[dict[str, str]]) -> str:
    if not reference_map:
        return draft_text

    entries_block = "\n".join(format_reference_entry(row) for row in reference_map)
    match = REF_HEADING_RE.search(draft_text)
    if match:
        heading = match.group(1).strip()
        after_heading = draft_text[match.end() :]
        next_h2 = NEXT_H2_RE.search(after_heading)
        replacement = f"{heading}\n\n{entries_block}\n"
        if next_h2:
            return draft_text[: match.start()] + replacement + "\n" + after_heading[next_h2.start() :]
        return draft_text[: match.start()] + replacement

    heading = "## 参考文献" if CJK_RE.search(draft_text) else "## References"
    trimmed = draft_text.rstrip()
    return f"{trimmed}\n\n{heading}\n\n{entries_block}\n"


def update_metadata_counts(
    metadata: dict,
    screening: list[dict[str, str]],
    evidence: list[dict[str, str]],
) -> dict:
    updated = dict(metadata)
    updated["candidate_count"] = len(screening)
    updated["keep_count"] = sum(1 for r in screening if cell(r, "final_decision") == "keep")
    updated["exclude_count"] = sum(1 for r in screening if cell(r, "final_decision") == "exclude")
    updated["strong_count"] = sum(1 for r in evidence if cell(r, "evidence_strength") == "strong")
    updated["partial_count"] = sum(1 for r in evidence if cell(r, "evidence_strength") == "partial")

    end_year = updated.get("end_year")
    cutoff_raw = updated.get("cutoff_date")
    if isinstance(end_year, int) and isinstance(cutoff_raw, str) and cutoff_raw:
        try:
            cutoff = date.fromisoformat(cutoff_raw)
            updated["final_year_complete"] = cutoff.year > end_year or (
                cutoff.year == end_year and cutoff.month == 12 and cutoff.day == 31
            )
        except ValueError:
            pass
    return updated


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project_dir", help="Path to the lit-review-v2 project directory")
    parser.add_argument(
        "--assign-missing-refs",
        action="store_true",
        help="Assign sequential [N] numbers to evidence_table.csv rows that have an empty ref_no",
    )
    parser.add_argument(
        "--no-draft-refs",
        action="store_true",
        help="Do not render or update the reference list section in review_draft.md",
    )
    args = parser.parse_args(argv)

    project = Path(args.project_dir).expanduser().resolve()
    if not project.is_dir():
        raise SystemExit(f"Project directory does not exist: {project}")

    screening_path = project / "screening.csv"
    evidence_path = project / "evidence_table.csv"
    claims_path = project / "claim_registry.csv"
    metadata_path = project / "metadata.json"
    draft_path = project / "review_draft.md"

    screening = read_csv_rows(screening_path)
    evidence = read_csv_rows(evidence_path)
    claims = read_csv_rows(claims_path)

    if args.assign_missing_refs and assign_missing_ref_nos(evidence):
        write_csv_rows(evidence_path, CSV_SCHEMAS["evidence_table.csv"], evidence)

    metadata: dict = {}
    if metadata_path.exists():
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    metadata = update_metadata_counts(metadata, screening, evidence)
    if metadata_path.exists():
        metadata_path.write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    reference_map = build_reference_map(screening, evidence)
    write_csv_rows(project / "reference_map.csv", CSV_SCHEMAS["reference_map.csv"], reference_map)

    bib_path = project / "bibliometrics.csv"
    if bib_path.exists():
        bib_rows = read_csv_rows(bib_path)
        if bib_rows:
            ref_by_id = {row["record_id"]: row["ref_no"] for row in reference_map if row.get("record_id") and row.get("ref_no")}
            bib_changed = False
            for brow in bib_rows:
                mapped_ref = ref_by_id.get(cell(brow, "record_id"))
                if mapped_ref and cell(brow, "ref_no") != mapped_ref:
                    brow["ref_no"] = mapped_ref
                    bib_changed = True
            if bib_changed:
                write_csv_rows(bib_path, CSV_SCHEMAS["bibliometrics.csv"], bib_rows)

    claim_confidence = build_claim_confidence(claims)
    write_csv_rows(project / "claim_confidence.csv", CSV_SCHEMAS["claim_confidence.csv"], claim_confidence)

    coverage_audit = build_coverage_audit(screening, evidence, metadata)
    write_csv_rows(project / "coverage_audit.csv", CSV_SCHEMAS["coverage_audit.csv"], coverage_audit)

    if not args.no_draft_refs and draft_path.exists() and reference_map:
        draft_text = draft_path.read_text(encoding="utf-8")
        synced_draft = sync_draft_references(draft_text, reference_map)
        if synced_draft != draft_text:
            draft_path.write_text(synced_draft, encoding="utf-8")

    summary = {
        "project_dir": str(project),
        "synced": {
            "reference_map_rows": len(reference_map),
            "claim_confidence_rows": len(claim_confidence),
            "coverage_audit_rows": len(coverage_audit),
            "candidate_count": metadata["candidate_count"],
            "keep_count": metadata["keep_count"],
            "draft_references_updated": bool(not args.no_draft_refs and draft_path.exists() and reference_map),
        },
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
