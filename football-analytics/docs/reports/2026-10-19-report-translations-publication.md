# Historical Report Translations: Publication Receipt

## 0. Task

Publish 19 additive English editions of historical reports and method notes, with current-language downloads and unchanged Chinese originals.

## 1. Model

No model, formula, coefficient, training, evaluation, or gate changed. A translation is not a new experiment. Historical pass/fail and pending-review statements retain their original meaning.

## 2. Data and Preservation

- Nineteen English Markdown editions are bound to exact Chinese source SHA-256 hashes.
- All original numeric table tokens, precision, and row counts are retained.
- The release preserves 952 pre-existing analysis, data, and output files byte for byte.
- No new matches, data batches, personal practice, private review records, or credentials were published.
- Release manifest SHA-256: `9fedf8d68352fca6737dc6cf7f19533981a7c6d4842327879eb015c6bc10438f`.

## 3. Implementation

| File | Change |
| --- | --- |
| `scripts/build_report_translations.py:1` | Deterministic source-bound English assembly, table retention, and untranslated-prose checks. |
| `docs/translations/reports/registry.json:1` | Explicit source and download-alias registry. |
| `docs/translations/reports/table-terms.json:1` | English table terminology without numeric changes. |
| `docs/translations/reports/*.md:1` | Nineteen authored English report templates. |
| `frontend/static/research-reports/manifest.json:1` | Source and English hashes for each edition. |
| `frontend/static/research-reports/en/*.md:1` | Nineteen published English editions. |
| `backend/app/api/report_translations.py:12` | Read-only catalog and language-specific downloads; hash checks before conditional responses. |
| `backend/app/main.py:1` | Register the additive report router. |
| `frontend/static/js/report-downloads.js:1` | Current-language links, including late-loaded experiment batches. |
| `frontend/static/css/report-downloads.css:1` | Responsive list wrapping and click spacing. |
| `frontend/templates/base.html:10` | Load download styles and language-link script. |
| `frontend/templates/strong_null_research.html:123` | Historical-report index in the existing research page. |
| `frontend/static/i18n/research.json:1` | Bilingual index labels. |
| `tests/test_report_translations.py:1` | Byte preservation, tables, language, hashes, version mismatch, and packaging tests. |
| `tests/report_downloads_browser.cjs:1` | Desktop/mobile downloads and language/batch switching. |
| `scripts/prepare_report_translation_release.py:1` | Whitelisted release staging over the previously approved build. |
| `vercel.json:1`, app/root `.vercelignore:1` | Runtime report inclusion and a report-only historical-run exception. |
| `README.md:7` | Public Chinese and English download index links. |

New endpoints:

- `GET /api/football/research/reports`
- `GET /api/football/research/reports/{report_id}?lang=en|zh-CN`

Existing endpoints remain unchanged. Chinese downloads are exact original bytes. Source changes reject stale translations with HTTP 409, even when a request carries an old ETag.

## 4. Executed Verification and Publication

### Acceptance Criteria

Preserve originals and frozen results; translate complete report prose and limitations; retain table numbers; update links with page language; validate real downloads and mobile layout; publish no personal records. This is presentation QA, not a scientific preregistration.

### Actual Results

- Workspace full suite: **553 passed**, 24.18 seconds.
- Isolated publication-branch full suite: **500 passed**, 22.83 seconds. These suites overlap and must not be added together.
- Local download QA, staged cloud QA, and anonymous production QA each passed five routes at 1440x1000 and 390x844.
- Each cloud run checked all 19 reports in both languages at both viewport sizes, against the catalog hashes, plus real browser downloads of both language editions.
- Language round trips and dynamically selected residual-experiment runs retained the correct language links.
- No horizontal overflow, browser console/page errors, or non-GET requests in these checks.
- The existing bilingual research-page regression passed locally for strong-null and marking-network pages at both sizes.
- Desktop and mobile download screenshots were visually inspected.
- Deploy-tool dry inspection found all 19 original and English files; the excluded original Leverkusen v1 directory contributes only its report, not tables or match files.
- Production health returned OK; the page footer reports `4fd6a6664396`.
- The deployment-specific error-level log query for the preceding 30 minutes returned no entries; continuous monitoring was not audited.

Commands, with the existing Python/Node runtimes on PATH:

```sh
PYTHONPATH=/private/tmp/fia-event-geometry-deps python -m pytest tests -o addopts='' -q
TEST_BASE_URL=http://127.0.0.1:8038 node tests/report_downloads_browser.cjs
TEST_BASE_URL=https://football-research-neon.vercel.app node tests/report_downloads_browser.cjs
python scripts/prepare_report_translation_release.py PREVIOUS_APPROVED_RELEASE NEW_ISOLATED_RELEASE
vercel deploy --dry --json --prod --scope marco12138s-projects
vercel deploy --prod --skip-domain --scope marco12138s-projects
vercel promote https://football-research-4mmsc6gnu-marco12138s-projects.vercel.app --scope marco12138s-projects
```

The protected candidate used an authenticated temporary browser session. Production checks used no authentication or bypass. Test sessions wrote no personal opinions.

### Resolved Publication Problems

An initial candidate exceeded Vercel's 256-character inclusion-pattern limit. The final pattern is 254 characters. A later candidate omitted one original v1 report because its entire historical run was excluded. A report-only exception fixed this without opening its data tables or matches. Both defects were caught before formal-domain promotion.

### Deployment

- Formal URL: https://football-research-neon.vercel.app
- Target/status: production / READY.
- Deployment: `dpl_Fuo8MKqPfS4SzGZQ6jiVBN8cdZRs`.
- Candidate: https://football-research-4mmsc6gnu-marco12138s-projects.vercel.app
- Runtime commit: `4fd6a66643965987f32c58bf8f96d98f90c1d670`.
- GitHub: `Marco12138/football-research`, existing private repository and main branch.
- Rollback reference: `dpl_2AjRd7rxWiNxZzzsiRNjKQWD2PeT`.
- The same tested staged production build was promoted, not rebuilt.

## 5. Not Done

- No historical results, original Chinese prose, source datasets, or frozen protocols were rewritten.
- No PDF or Word editions were generated; reports remain Markdown with the original public figures.
- No private-practice upload, new review, or production database migration occurred.
- Full scientific re-evaluation and independent translation peer review were not performed.
- The full older interactive-case matrix was not rerun in this translation-only iteration; existing automated regressions and the affected page/download workflows were checked.
- Continuous monitoring and log-drain configuration were not changed.

## 6. Follow-up

New English editions must bind to a reviewed source hash. Any future correction should be a new explicitly versioned edition, not an unannounced rewrite of a historical result. Download links follow the selected page language.

- [English downloads](https://football-research-neon.vercel.app/research/strong-kinematic-null?lang=en#historical-report-downloads)
- [Chinese originals](https://football-research-neon.vercel.app/research/strong-kinematic-null?lang=zh-CN#historical-report-downloads)
