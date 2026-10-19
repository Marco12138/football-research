# Bilingual Historical Report PDFs

## 0. Task

Add source-bound Chinese and English PDF downloads to the existing historical-report catalog, retaining Markdown and frozen research.

## 1. Model

No mathematical model, formula meaning, coefficient, baseline, data split, or scientific gate changed. This is a print-format addition, not new research validation. Historical findings, failures, corrections, and pending reviews retain their original context.

## 2. Inputs and Preservation

- The existing allowlist contains 19 historical reports and method notes, with 19 Chinese originals and 19 English Markdown editions.
- Each PDF is bound to the corresponding Markdown SHA-256, Chinese original SHA-256, and original figure hashes.
- All report prose and numeric precision are preserved. No original Markdown or source figure is edited.
- The 38 PDFs contain 144 pages, 58 tables, 44 rendered math blocks/expressions, and 20 embedded figures in total. Counts include both languages, not distinct experiments.
- Original figure labels are retained as published; no plotted results are redrawn or reinterpreted.
- Private opinions, practice records, raw match uploads, credentials, and browser test sessions are excluded.

## 3. Implementation

| File | Change |
| --- | --- |
| `scripts/build_report_pdfs.py:1` | Verify source hashes, parse structured Markdown, embed original figures, and preserve tables and headings. |
| `scripts/report_pdf.css:1` | Print typography, landscape wide-table reports, repeated table headers, intact decimal tokens, and page-safe equations. |
| `scripts/render_report_pdfs.cjs:1` | Network-disabled Chromium printing with MathML, embedded fonts, document outlines, tags, and page numbers. |
| `scripts/audit_report_pdfs.py:1` | Verify text, table decimals, images, page bounds, blank pages, and render all pages for inspection. |
| `frontend/static/research-reports/pdf-manifest.json:1` | Additive source/figure/PDF binding and per-edition audit results. |
| `public/report-pdfs/<sha256>/*.pdf` | 38 unchanged print editions, served as immutable static assets. |
| `backend/app/api/report_translations.py:40` | Optional PDF format and catalog metadata with integrity checks before ETag responses. |
| `frontend/static/js/report-downloads.js:1` | Current-language PDF links next to Markdown, including dynamically loaded batches. |
| `frontend/static/css/report-downloads.css:1` | Accessible inline download targets and mobile wrapping. |
| `tests/test_report_pdfs.py:1` | Completeness, hashes, bilingual download bytes, cache isolation, stale sources, and Markdown fallback. |
| `tests/report_pdfs_browser.cjs:1` | Real downloads and language switching at desktop/mobile sizes without personal-record writes. |
| `tests/report_downloads_browser.cjs:1` | Retain the existing Markdown regression while identifying its links separately from PDFs. |
| `scripts/prepare_report_pdf_release.py:1` | Isolated publication whitelist over the exact previously approved release. |
| `vercel.json:1` | Exclude PDFs from the Python bundle and route their content-addressed paths to static hosting. |
| `README.md:3` | Bilingual PDF access and reproduction documentation. |

The existing endpoint accepts an additive query parameter:

`GET /api/football/research/reports/{report_id}?lang=zh-CN|en&format=pdf`

Omitting `format` still returns the exact Markdown edition. The catalog adds `pdf_downloads` and `pdf_metadata` without removing old fields. Locally, cache tags are specific to language and format; changed sources, figures, or PDFs are rejected before returning 304. In Vercel, the endpoint verifies source and figure bindings, then returns a non-cached redirect to a content-addressed static PDF. The release audit and staged browser tests verify every static PDF hash before promotion. Missing PDF editions do not prevent original Markdown downloads.

The first staged deployment failed because embedding the PDFs in the Python function raised its bundle to 241.09 MB, above the 225 MB limit. No production domain was switched. Static hosting avoids loading downloadable documents into the compute bundle; changed PDF bytes require a different URL rather than invalidating an ambiguous shared cache key.

## 4. Verification

### Acceptance

Preserve source bytes and numeric precision; retain equations, headings, tables, figures, and boundaries; no clipped/blank pages; current-language real downloads; no private writes. These are engineering acceptance conditions, not scientific criteria.

### Executed Locally

- Full workspace suite: **560 passed**. Publication-clone and cloud checks are recorded in the separate publication receipt.
- All 38 PDFs passed text/numeric/figure/page-bound checks and were rendered to page images. Contact sheets for every edition and full-size formula/wide-table pages were inspected.
- PDF browser verification passed three affected routes at 1440x1000 and 390x844, both languages, all 38 file hashes per viewport, and four actual browser downloads.
- Existing Markdown regression passed five routes at both sizes, including dynamic experiment selection.
- No horizontal overflow, page/console errors, or non-GET requests occurred in these browser checks.
- Tests used isolated databases and ports 8039/8040, not the active review store or ports 8012/8021.

### Reproduction

Print dependencies are build-only: Pandoc 2.12, Playwright with Chrome, Poppler, pypdf, and Pillow. Normal website operation needs none of these print tools. Fonts used here include Arial, PingFang/Heiti for Chinese, and STIX/Cambria Math fallback; browser/font versions can change PDF bytes, so a rebuild requires renewed audit and a new PDF hash manifest.

```sh
python scripts/build_report_pdfs.py
node scripts/render_report_pdfs.cjs
python scripts/audit_report_pdfs.py
PYTHONPATH=/private/tmp/fia-event-geometry-deps python -m pytest tests -o addopts='' -q
TEST_BASE_URL=http://127.0.0.1:8039 node tests/report_pdfs_browser.cjs
TEST_BASE_URL=http://127.0.0.1:8039 node tests/report_downloads_browser.cjs
python scripts/prepare_report_pdf_release.py PREVIOUS_APPROVED_RELEASE NEW_ISOLATED_RELEASE
```

The local machine uses separate application and PDF-build Python environments. Poppler executables and the existing Node runtime must be on PATH; Playwright must be resolvable by Node.

### Resolved Layout Issues

- Explicit MathML conversion prevents raw display-math delimiters from appearing as prose.
- Equivalent fraction syntax is normalized only in print input for the bundled parser; original formulas are untouched.
- Tables and headings without preceding blank lines are parsed explicitly instead of merged into prose.
- Long decimal values cannot split within a number. Wide reports use landscape pages, preserving all digits and columns.
- PDF text checks normalize visually identical CJK radical mappings and ligatures. Digit checks preserve token boundaries rather than concatenating adjacent cells.

## 5. Not Done

- No original report, frozen protocol, research result, model default, source dataset, or original image changed.
- No new analysis, model training, independent scientific validation, or translation peer review took place.
- No Word editions or PDF/A archival-conformance certification were added.
- Screen-reader conformance is not certified, although PDFs include tags and document outlines.
- No personal practice, mentor feedback, or production database migration was included.
- The full historical interactive-case matrix was not manually replayed; automated regression and the affected download flows were tested.

## 6. Publication and Follow-up

Use the existing report index and select the site language before downloading. The same report offers Markdown and PDF. Publication is staged and checked before domain promotion; deployment identifiers and post-publication results belong in the separate publication receipt.

- [Chinese reports](https://football-research-neon.vercel.app/research/strong-kinematic-null?lang=zh-CN#historical-report-downloads)
- [English reports](https://football-research-neon.vercel.app/research/strong-kinematic-null?lang=en#historical-report-downloads)

Future source corrections require reviewed editions and regenerated PDFs, not silent changes to historical artifacts.
