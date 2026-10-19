"""Prepare faithful, self-contained print HTML from the frozen report registry."""
from __future__ import annotations

import argparse
import base64
import hashlib
import html
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
PUBLISHED = ROOT / "frontend/static/research-reports"


def sha(path: Path) -> str:
    """Hash source bytes, not rendered or normalized text."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pandoc(text: str, source: str, target: str) -> str:
    """Use the structured Markdown parser and fail on conversion warnings."""
    result = subprocess.run(
        ["pandoc", "--from=" + source, "--to=" + target, "--mathml", "--wrap=none"],
        input=text, text=True, capture_output=True, check=True,
    )
    if result.stderr.strip():
        raise ValueError(result.stderr)
    return result.stdout


def prepare(destination: Path, selected: str | None = None) -> dict:
    """Preserve all document blocks, embed approved figures, and record input hashes."""
    manifest = json.loads((PUBLISHED / "manifest.json").read_text())
    css = (ROOT / "scripts/report_pdf.css").read_text()
    destination.mkdir(parents=True, exist_ok=True)
    editions = []
    for entry in manifest["reports"]:
        if selected and entry["id"] != selected:
            continue
        original = ROOT / entry["source"]
        if sha(original) != entry["source_sha256"]:
            raise ValueError("Changed original: " + entry["id"])
        source_figures = {
            Path(ref).name: (original.parent / ref).resolve()
            for ref in re.findall(r"!\[[^\]]*\]\(([^)]+)\)", original.read_text())
        }
        for lang in ("zh-CN", "en"):
            source = original if lang == "zh-CN" else PUBLISHED / entry["english"]
            expected = entry["source_sha256"] if lang == "zh-CN" else entry["english_sha256"]
            if sha(source) != expected:
                raise ValueError("Changed edition: " + entry["id"])
            text = source.read_text()
            display_math = re.findall(r"\\\[(.*?)\\\]", text, re.S)
            inline_math = re.findall(r"\\\((.*?)\\\)", text, re.S)
            printable = re.sub(r"\\\[(.*?)\\\]", lambda m: "\n$$\n" + m[1].strip() + "\n$$\n", text, flags=re.S)
            printable = re.sub(r"\\\((.*?)\\\)", lambda m: "$" + m[1] + "$", printable, flags=re.S)
            printable = re.sub(r"(?m)^\|.*(?:\n\|.*)*", lambda m: "\n\n" + m[0] + "\n\n", printable)
            ast = json.loads(pandoc(printable, "markdown+lists_without_preceding_blankline-blank_before_header", "json"))
            counts = {"tables": 0, "table_rows": 0, "images": 0, "math": 0, "headings": 0}
            figures = []
            table_numbers = []
            content_tokens = []

            def visit(value: object) -> None:
                """Resolve image objects without rewriting any report prose or values."""
                if isinstance(value, dict):
                    kind = value.get("t")
                    if kind == "Image":
                        ref = value["c"][-1][0]
                        figure = source_figures.get(Path(ref).name)
                        if figure is None or not figure.is_file() or not figure.is_relative_to(ROOT / "outputs"):
                            raise ValueError("Unknown report image: " + ref)
                        raw = figure.read_bytes()
                        value["c"][-1][0] = "data:image/png;base64," + base64.b64encode(raw).decode()
                        figures.append({"source": str(figure.relative_to(ROOT)), "sha256": sha(figure)})
                        counts["images"] += 1
                    elif kind == "Table":
                        counts["tables"] += 1
                    elif kind == "Header":
                        counts["headings"] += 1
                    elif kind == "Math":
                        counts["math"] += 1
                        # Equivalent TeX spelling for the bundled texmath parser.
                        value["c"][1] = re.sub(
                            r"\{([^{}]*?)\\over(?![A-Za-z])([^{}]*?)\}",
                            lambda m: r"\frac{" + m[1] + "}{" + m[2] + "}",
                            value["c"][1],
                        )
                        return
                    elif kind == "Str":
                        content_tokens.append(value["c"])
                    elif kind == "Code":
                        content_tokens.append(value["c"][-1])
                    for child in value.values():
                        visit(child)
                elif isinstance(value, list):
                    for child in value:
                        visit(child)

            visit(ast)
            if counts["math"] < len(display_math) + len(inline_math):
                raise ValueError("A source equation was not parsed: " + entry["id"])
            if counts["tables"] != len(re.findall(r"(?m)^\|.*(?:\n\|.*)*", text)):
                raise ValueError("A source table was not parsed: " + entry["id"])
            if counts["headings"] != len(re.findall(r"(?m)^#{1,6} +", text)):
                raise ValueError("A source heading was not parsed: " + entry["id"])
            for table in re.findall(r"(?m)^\|.*(?:\n\|.*)*", text):
                counts["table_rows"] += len(table.splitlines()) - 1
                table_numbers.extend(re.findall(r"[-+]?\d+(?:\.\d+)?", table))
            body = pandoc(json.dumps(ast), "json", "html5")
            if "merror" in body:
                raise ValueError("Math conversion error: " + entry["id"])
            title = entry["title_zh" if lang == "zh-CN" else "title_en"]
            note = ("历史报告打印版；保留原始结论与研究边界，不代表新的验证。"
                    if lang == "zh-CN" else
                    "Historical report print edition. Original findings and limitations are retained; this is not new validation.")
            original_url = f"https://football-research-neon.vercel.app/api/football/research/reports/{entry['id']}?lang={lang}"
            document = (
                f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8">'
                f'<title>{html.escape(title)}</title><style>{css}</style></head><body>'
                '<header class="print-brand">FOOTBALL INTERACTION ANALYTICS</header>'
                f'<aside class="edition-note">{note}</aside><main>{body}</main>'
                '<section class="provenance"><h2>' + ("版本与来源" if lang == "zh-CN" else "Edition and source") + '</h2>'
                f'<p>Report: {entry["id"]} · Language: {lang} · PDF: 2026-10-19</p>'
                f'<p>Markdown SHA-256: <code>{expected}</code></p>'
                f'<p>Chinese source SHA-256: <code>{entry["source_sha256"]}</code></p>'
                f'<p><a href="{original_url}">' + ("下载对应Markdown原件" if lang == "zh-CN" else "Download the corresponding Markdown edition")
                + '</a></p></section></body></html>'
            )
            filename = f"{entry['id']}.{lang}"
            (destination / (filename + ".html")).write_text(document)
            editions.append({"id": entry["id"], "lang": lang, "filename": filename,
                             "markdown_sha256": expected, "source_sha256": entry["source_sha256"],
                             "source": str(source.relative_to(ROOT)), "title": title,
                             "counts": counts, "figures": figures, "table_numbers": table_numbers,
                             "content_tokens": content_tokens})
    result = {"version": "20261019-report-pdf-v1", "reports_version": manifest["version"],
              "renderer": "Pandoc MathML + Chromium print", "editions": editions}
    (destination / "inputs.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=ROOT / "tmp/pdfs/research-reports")
    parser.add_argument("--report")
    args = parser.parse_args()
    print(json.dumps({"prepared": len(prepare(args.work, args.report)["editions"])}))
