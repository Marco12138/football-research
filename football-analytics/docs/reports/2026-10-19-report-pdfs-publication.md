# Bilingual Report PDF Publication Receipt

## 0. Task

Publish the 38 verified Chinese/English PDF editions with current-language download links, preserving Markdown, frozen research, and private records.

## 1. Model

No model, formula meaning, dataset, scientific gate, or result changed. Production still reports model-code digest `6f7359a307f0`, identical to the prior release. PDF formatting is not new scientific validation.

## 2. Published Content

- 19 reports in two languages: 38 PDFs, 144 pages, 58 tables, 44 math expressions/blocks, and 20 original embedded figures. Counts include both languages.
- Original Chinese Markdown, English Markdown, and figure bytes are unchanged.
- The release retains 972 previously approved research/data/translation files byte-for-byte. No new match data batch is included.
- PDF source binding, original source hash, figure hashes, PDF hashes, content audit, and page audit are recorded in `frontend/static/research-reports/pdf-manifest.json`.
- Personal practice, mentor opinions, uploads, runtime databases, and credentials are excluded.

## 3. Architecture and Release

| Item | Verified value |
| --- | --- |
| Repository | `Marco12138/football-research` (existing private repository) |
| Application commit | `9d48c620c715834827219d277250ab1128ca2887` |
| Initial PDF commit | `c9eb228fa2ca211cf60839288c34a61aa8d5277c` |
| Deployment | `dpl_C5asoMAX8p2qEKH9zuYsezcqkbbi` |
| Staged URL | `https://football-research-9hyw5xu34-marco12138s-projects.vercel.app` |
| Production | `https://football-research-neon.vercel.app` |
| Release | `20261019-report-pdfs-v2` |
| Release manifest SHA-256 | `1aa78c9e96e3cc209bf85f0f3aa11005d68aebaac3dfe2664e919fbb824d392c` |
| Status | READY, promoted after staged checks |

Files and responsibilities are listed in `docs/reports/2026-10-19-report-pdfs.md:22`. The publication increment adds `public/report-pdfs/<sha256>/<report>.<language>.pdf`; `vercel.json:1` serves these assets outside the Python function. `backend/app/api/report_translations.py:80` verifies source bindings before a non-cached cloud redirect. Local downloads still verify the PDF bytes directly.

The first staged build exceeded the 225 MB function limit (241.09 MB). It was not promoted. The corrected build serves the same PDF bytes as static assets and completed successfully. This was a packaging change, not a report-content reduction. The pre-existing formal domain stayed on the prior release during staged verification.

## 4. Verification

- Full workspace: **560 tests passed**; isolated publication clone: **507 tests passed**. These suites overlap and must not be added together.
- All 38 PDF hashes match the layout-audited artifacts. Source text, numeric precision, headings, tables, equations, and figures passed checks. Every edition's rendered contact sheet and selected full-size formula/wide-table pages were inspected.
- Staged and anonymous production PDF checks: all 38 editions at each of 1440x1000 and 390x844; 76 hash checks and four actual browser downloads per run.
- PDF UI routes: `strong-kinematic-null`, `team-style`, `pressing-lab`, both languages and sizes.
- Staged and anonymous production Markdown checks: 19 bilingual reports, five routes, both sizes, real downloads, and late-loaded experiment links. Routes also include `wide-pressure` and `marking-network`.
- Browser checks reported no horizontal overflow, console/page errors, or non-GET requests. No production review/practice record was written.
- Production `/api/football/version` returns `9d48c620c715` and the unchanged model-code digest.
- Deployment error-log queries during verification returned no matching error records. This is a bounded check, not continuous monitoring or a new logging integration.

Executed commands, with local runtime paths omitted:

```sh
python -m pytest tests -o addopts='' -q
TEST_BASE_URL=http://127.0.0.1:8040 node tests/report_pdfs_browser.cjs
python scripts/prepare_report_pdf_release.py PREVIOUS_APPROVED_RELEASE ISOLATED_RELEASE
vercel deploy --dry --json --prod --scope marco12138s-projects
vercel deploy --prod --skip-domain --yes --scope marco12138s-projects
TEST_BASE_URL=STAGED_URL node tests/report_pdfs_browser.cjs
TEST_BASE_URL=STAGED_URL node tests/report_downloads_browser.cjs
git push origin HEAD:main
vercel promote STAGED_URL --yes --scope marco12138s-projects
TEST_BASE_URL=https://football-research-neon.vercel.app node tests/report_pdfs_browser.cjs
TEST_BASE_URL=https://football-research-neon.vercel.app node tests/report_downloads_browser.cjs
vercel logs STAGED_URL --level error --since 15m --no-follow
```

Staged access used the existing deployment authorization; its temporary cookie was removed. Production checks used no login or authorization cookie. Local checks used an isolated database and port 8040, not active review stores.

## 5. Not Done

- No old research artifact, default model, protocol, private feedback, or database was changed.
- No new experiments, scientific validation, peer review of translations, Word editions, PDF/A certification, or screen-reader compliance certification were performed.
- Not every historical replay was manually rerun; regression tests and the affected report-download paths were checked.
- Continuous monitoring, log drains, and alerting were not added or reconfigured.

## 6. Access and Future Corrections

- [Chinese report downloads](https://football-research-neon.vercel.app/research/strong-kinematic-null?lang=zh-CN#historical-report-downloads)
- [English report downloads](https://football-research-neon.vercel.app/research/strong-kinematic-null?lang=en#historical-report-downloads)

Open the historical-report section and select PDF or Markdown. Future corrections require reviewed source editions, a new PDF layout audit, and new content-addressed URLs. Do not silently overwrite a published PDF or reinterpret a historical gate.
