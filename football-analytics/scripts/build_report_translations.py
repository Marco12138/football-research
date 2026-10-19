"""Build additive English reports without rewriting frozen research artifacts."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
AUTHORING = ROOT / "docs/translations/reports"
PUBLISHED = ROOT / "frontend/static/research-reports"
ORIGIN = "https://football-research-neon.vercel.app"


def digest(raw: bytes) -> str:
    """Identify exact source or translated bytes."""
    return hashlib.sha256(raw).hexdigest()


def build() -> dict:
    """Copy numeric tables and equations verbatim; translate prose independently."""
    registry = json.loads((AUTHORING / "registry.json").read_text())
    terms = json.loads((AUTHORING / "table-terms.json").read_text())
    published = []
    for entry in registry:
        source = ROOT / entry["source"]
        raw = source.read_bytes()
        text = raw.decode("utf-8")
        template = (AUTHORING / (entry["id"] + ".md")).read_text()
        tables = re.findall(r"(?m)^\|.*(?:\n\|.*)*", text)
        math = re.findall(r"\\\[.*?\\\]", text, re.S)
        code = re.findall(r"```.*?```", text, re.S)

        def table(match: re.Match) -> str:
            """Retain every numeric cell, row order, and precision."""
            original = tables[int(match[1])]
            lines = []
            for line in original.splitlines():
                cells = line.split("|")
                lines.append("|".join(terms.get(c.strip(), c.strip()) for c in cells))
            return "\n".join(lines)

        body = re.sub(r"\{\{table:(\d+)\}\}", table, template)
        body = re.sub(r"\{\{math:(\d+)\}\}", lambda m: math[int(m[1])], body)
        body = re.sub(r"\{\{code:(\d+)\}\}", lambda m: code[int(m[1])], body)
        if re.search(r"[\u3400-\u9fff]|\{\{", body):
            raise ValueError("Untranslated text or unresolved marker: " + entry["id"])
        if len(re.findall(r"\{\{table:", template)) != len(tables):
            raise ValueError("All original tables must be retained: " + entry["id"])
        source_sha = digest(raw)
        note = ("> English translation of a frozen historical report, not a new experiment or a change to its gate. "
                "Dates, pending reviews, and pass/fail statements describe the original run. "
                "No new validation, model fitting, or private review records are included.\n> "
                f"[Original Chinese report]({ORIGIN}/api/football/research/reports/{entry['id']}?lang=zh-CN). "
                f"Source SHA-256: `{source_sha}`. Translation release: `2026-10-19`.\n\n")
        heading, remainder = body.split("\n", 1)
        result = (heading + "\n\n" + note + remainder.lstrip()).encode()
        target = PUBLISHED / "en" / (entry["id"] + ".md")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(result)
        published.append(entry | {"source_sha256": source_sha, "english_sha256": digest(result),
                                  "english": "en/" + target.name})
        if source.read_bytes() != raw:
            raise ValueError("Frozen report changed during translation")
    manifest = {"version": "20261019-report-translations-v1", "reports": published,
                "originals_unchanged": True, "translation_only": True}
    (PUBLISHED / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    return manifest


if __name__ == "__main__":
    print(json.dumps({"translated_reports": len(build()["reports"])}))
