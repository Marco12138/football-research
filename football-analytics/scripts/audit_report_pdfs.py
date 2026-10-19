"""Check every PDF page, report token, table value, and embedded figure."""
from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import subprocess
import unicodedata
import xml.etree.ElementTree as ET

from PIL import Image, ImageDraw
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "tmp/pdfs/research-reports"
PUBLISHED = ROOT / "frontend/static/research-reports"


def normalized(value: str) -> str:
    """Ignore PDF line wraps and typographic ligatures, not words or digits."""
    # Chromium's embedded CJK font maps these identical glyphs to radicals.
    radicals = str.maketrans("⻅⻆⻓⻔⻘⻚⻛⻜⻬", "见角长门青页风飞齐")
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", value).translate(radicals)).replace("−", "-").replace("\u200b", "").replace("ǁ", "‖")


def audit() -> dict:
    """Fail before publication on lost values, missing text, or clipped page content."""
    build = json.loads((WORK / "rendered.json").read_text())
    editions, failures = [], []
    renders = WORK / "pages"
    renders.mkdir(exist_ok=True)
    for entry in build["editions"]:
        path = PUBLISHED / entry["pdf"]
        reader = PdfReader(path)
        text = "\n".join(page.extract_text() for page in reader.pages)
        compact = normalized(text)
        missing = sorted({word for word in entry["content_tokens"]
                          if normalized(word) not in compact and len(normalized(word)) > 1})
        numeric_text = unicodedata.normalize("NFKC", text).replace("−", "-")
        decimals = Counter(re.findall(r"[-+]?\d+\.\d+", numeric_text))
        required = Counter(n for n in entry["table_numbers"] if "." in n)
        missing_numbers = {n: count - decimals[n] for n, count in required.items() if decimals[n] < count}
        images = sum(len(page.images) for page in reader.pages)
        blank = [i + 1 for i, page in enumerate(reader.pages) if len(page.extract_text().strip()) < 45]
        xml = subprocess.run(["pdftotext", "-bbox", str(path), "-"], capture_output=True, check=True).stdout
        root = ET.fromstring(xml)
        escaped = []
        for index, page in enumerate(root.findall(".//{*}page"), 1):
            width, height = float(page.get("width")), float(page.get("height"))
            for word in page.findall(".//{*}word"):
                if (float(word.get("xMin")) < 12 or float(word.get("xMax")) > width - 12
                        or float(word.get("yMin")) < 12 or float(word.get("yMax")) > height - 12):
                    escaped.append({"page": index, "text": word.text})
        prefix = renders / entry["filename"]
        for stale in renders.glob(entry["filename"] + "-*.png"):
            stale.unlink()
        subprocess.run(["pdftoppm", "-scale-to", "1000", "-png", str(path), str(prefix)],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        pages = sorted(renders.glob(entry["filename"] + "-*.png"))
        columns = min(3, len(pages))
        thumb_width, thumb_height = 440, 640
        sheet = Image.new("RGB", (columns * thumb_width, ((len(pages) + columns - 1) // columns) * thumb_height), "white")
        draw = ImageDraw.Draw(sheet)
        for index, image_path in enumerate(pages):
            image = Image.open(image_path).convert("RGB")
            image.thumbnail((thumb_width - 16, thumb_height - 35))
            x, y = (index % columns) * thumb_width, (index // columns) * thumb_height
            draw.text((x + 8, y + 5), entry["filename"] + " / " + str(index + 1), fill="black")
            sheet.paste(image, (x + 8, y + 28))
        sheet.save(WORK / (entry["filename"] + ".contact.png"))
        qa = {"pages": len(reader.pages), "images": images, "missing_text": missing,
              "missing_numbers": missing_numbers, "blank_pages": blank, "out_of_page_text": escaped}
        print(entry["filename"], json.dumps(qa, ensure_ascii=False))
        if missing or missing_numbers or blank or escaped or images < entry["counts"]["images"]:
            failures.append(entry["filename"])
        editions.append({k: v for k, v in entry.items() if k not in {"content_tokens", "table_numbers"}}
                        | {"pages": len(reader.pages), "quality": qa})
    result = {k: v for k, v in build.items() if k != "editions"} | {"editions": editions, "failures": failures}
    (WORK / "audit.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    if failures:
        raise SystemExit("PDF audit failed: " + ", ".join(failures))
    (PUBLISHED / "pdf-manifest.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return result


if __name__ == "__main__":
    result = audit()
    print(json.dumps({"editions": len(result["editions"]), "pages": sum(e["pages"] for e in result["editions"])}))
