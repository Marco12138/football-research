"""Build the two read-only HTML fragments from the approved public Markdown."""
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs/reports/two-second-off-ball-runs.md"


def render():
    doc = json.loads(subprocess.check_output(["pandoc", str(DOC), "-t", "json"]))
    sections = {}
    active = None
    for block in doc["blocks"]:
        if block["t"] == "Header" and block["c"][0] == 2:
            title = block["c"][1][0]
            active = {"中文正文": "zh", "english-text": "en"}[title]
            sections[active] = []
        elif active:
            sections[active].append(block)
    if set(sections) != {"zh", "en"}:
        raise ValueError("Expected both public language sections")
    for lang, blocks in sections.items():
        html = subprocess.check_output(
            ["pandoc", "-f", "json", "-t", "html5", "--shift-heading-level-by=-1", "--mathml", "--wrap=none"],
            input=json.dumps({**doc, "blocks": blocks}).encode(),
        )
        (ROOT / f"frontend/templates/off_ball_body_{lang}.html").write_bytes(html)


if __name__ == "__main__":
    render()
