"""Automated package specification and doc-code consistency tests for lit-review-v2."""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
if str(PACKAGE_ROOT) not in sys.path:
    sys.path.insert(0, str(PACKAGE_ROOT))

from scripts.schema import CSV_SCHEMAS, ENUM_SCHEMAS

LEGACY_ENUM_ALIASES = {
    ("claim_registry.csv", "confidence"): {"higher"},
    ("claim_confidence.csv", "confidence"): {"higher"},
    ("conflict_matrix.csv", "confidence"): {"higher"},
    ("evidence_matrix_by_route.csv", "confidence"): {"higher"},
    ("claim_registry.csv", "partial_dependency"): {"moderate"},
    ("claim_confidence.csv", "partial_dependency"): {"moderate"},
    ("evidence_table.csv", "methodological_quality"): {"higher"},
    ("reference_map.csv", "methodological_quality"): {"higher"},
}


def parse_simple_yaml(raw: str) -> dict:
    """Parse flat and one-level nested YAML key/value mappings using only the stdlib."""
    data: dict = {}
    current_map: str | None = None
    for line in raw.splitlines():
        if not line.strip() or line.strip().startswith("#"):
            continue
        if re.match(r"^\s+", line) and current_map is not None:
            k, _, v = line.strip().partition(":")
            data[current_map][k.strip()] = v.strip().strip('"').strip("'")
        else:
            k, _, v = line.partition(":")
            key = k.strip()
            val = v.strip()
            if val == "":
                data[key] = {}
                current_map = key
            else:
                data[key] = val.strip('"').strip("'")
                current_map = None
    return data


def load_skill_frontmatter() -> tuple[dict, str]:
    text = (PACKAGE_ROOT / "SKILL.md").read_text(encoding="utf-8")
    parts = re.split(r"^---\s*$", text, maxsplit=2, flags=re.MULTILINE)
    if len(parts) < 3:
        raise AssertionError("SKILL.md is missing valid '---' YAML frontmatter delimiters")
    return parse_simple_yaml(parts[1]), parts[2]


class SkillSpecTests(unittest.TestCase):
    def test_skill_md_frontmatter_meets_open_spec(self) -> None:
        fm, _ = load_skill_frontmatter()
        name = fm.get("name", "")
        self.assertTrue(1 <= len(name) <= 64)
        self.assertRegex(name, r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
        self.assertTrue(
            PACKAGE_ROOT.name == name or PACKAGE_ROOT.name.startswith(f"{name}-"),
            f"Directory '{PACKAGE_ROOT.name}' should match skill name '{name}' (or repo checkout '{name}-*')",
        )

        desc = fm.get("description", "")
        self.assertTrue(1 <= len(desc) <= 1024)
        self.assertTrue(desc.startswith("Builds "), "description should use third-person present tense")
        self.assertRegex(desc, r"[\u4e00-\u9fff]", "description should include Chinese trigger anchors")
        self.assertIn("Use when", desc)
        self.assertIn("Do not use", desc)

        self.assertTrue(fm.get("license"))
        self.assertTrue((PACKAGE_ROOT / "LICENSE").is_file())

        compat = fm.get("compatibility", "")
        self.assertTrue(1 <= len(compat) <= 500)

        meta = fm.get("metadata", {})
        self.assertIsInstance(meta, dict)
        self.assertRegex(meta.get("version", ""), r"^\d+\.\d+\.\d+$")
        self.assertTrue(meta.get("author"))
        self.assertTrue(meta.get("short-description"))

    def test_skill_md_is_concise_and_free_of_hardcoded_years(self) -> None:
        text = (PACKAGE_ROOT / "SKILL.md").read_text(encoding="utf-8")
        lines = text.splitlines()
        self.assertLessEqual(len(lines), 150, f"SKILL.md grew too long ({len(lines)} lines)")
        self.assertEqual(
            re.findall(r"\b202[4-9]\b", text),
            [],
            "SKILL.md should avoid hardcoded calendar years that cause temporal rot",
        )

    def test_internal_markdown_links_resolve_and_stay_shallow(self) -> None:
        files_to_check = [PACKAGE_ROOT / "SKILL.md", *sorted((PACKAGE_ROOT / "references").glob("*.md"))]
        for md_path in files_to_check:
            text = md_path.read_text(encoding="utf-8")
            for match in re.finditer(r"\[([^\]]+)\]\(([^)]+)\)", text):
                target = match.group(2)
                if target.startswith(("http://", "https://", "mailto:", "#")):
                    continue
                rel = target.split("#")[0]
                resolved = (md_path.parent / rel).resolve()
                self.assertTrue(
                    resolved.exists(),
                    f"Broken link '{target}' in {md_path.relative_to(PACKAGE_ROOT)}",
                )
                if md_path.name == "SKILL.md" and rel.startswith("references/"):
                    self.assertEqual(
                        len(Path(rel).parts),
                        2,
                        f"Reference link '{rel}' in SKILL.md should stay one level deep",
                    )

    def test_openai_yaml_aligns_with_skill_md(self) -> None:
        fm, _ = load_skill_frontmatter()
        openai_raw = (PACKAGE_ROOT / "agents" / "openai.yaml").read_text(encoding="utf-8")
        openai_cfg = parse_simple_yaml(openai_raw)
        iface = openai_cfg.get("interface", {})
        self.assertIsInstance(iface, dict)
        self.assertTrue(iface.get("display_name"))
        self.assertEqual(iface.get("short_description"), fm["metadata"]["short-description"])
        self.assertIn(f"${fm['name']}", iface.get("default_prompt", ""))

    def test_schemas_md_columns_exact_match_schema_py(self) -> None:
        schemas_md = (PACKAGE_ROOT / "references" / "schemas.md").read_text(encoding="utf-8")
        for filename, code_cols in CSV_SCHEMAS.items():
            match = re.search(rf"{re.escape(filename)}:\s*\n([^\n]+)", schemas_md)
            if not match:
                match = re.search(rf"`{re.escape(filename)}`.*?```text\s*\n([^\n]+)", schemas_md, flags=re.S)
            self.assertIsNotNone(match, f"Could not find column list for {filename} in references/schemas.md")
            doc_cols = [c.strip() for c in match.group(1).split(",")]
            self.assertEqual(code_cols, doc_cols, f"Column mismatch for {filename} between schema.py and schemas.md")

    def test_enum_schemas_documented_in_schemas_md(self) -> None:
        schemas_md = (PACKAGE_ROOT / "references" / "schemas.md").read_text(encoding="utf-8")
        for filename, col_map in ENUM_SCHEMAS.items():
            for col, allowed in col_map.items():
                self.assertIn(f"`{col}`", schemas_md, f"Enum column '{col}' ({filename}) missing from schemas.md")
                legacy = LEGACY_ENUM_ALIASES.get((filename, col), set())
                for val in sorted(allowed - legacy):
                    self.assertIn(
                        f"`{val}`",
                        schemas_md,
                        f"Enum value '{val}' for {filename}.{col} missing from schemas.md",
                    )

    def test_changelog_records_current_version(self) -> None:
        fm, _ = load_skill_frontmatter()
        version = fm["metadata"]["version"]
        changelog = (PACKAGE_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertIn(f"## [{version}]", changelog)


if __name__ == "__main__":
    unittest.main()
