# Historical Research Reports: Additive English Editions

## 0. Task

Provide English downloads for 19 already-public historical reports and method notes, preserving Chinese originals and frozen scientific results byte for byte.

## 1. Mathematical Model

No model changes. Numeric tables and displayed equations are copied from the frozen source wherever applicable; explicit English table-label translations preserve every numeric token and precision. English prose translates the full report, including negative results, pending reviews, and limitations. Historical passage statements remain historical, not renewed evidence.

## 2. Data

No training, evaluation, new matches, or private reviews. The publication registry binds each English edition to a Chinese source SHA-256 and a separate translation SHA-256. Source providers, sample counts, splits, and old claims are preserved as reported, not recomputed.

## 3. Architecture

- `scripts/build_report_translations.py`: deterministic assembly, source-table retention, and untranslated-text rejection.
- `docs/translations/reports/`: authored English templates, source registry, and table-label terminology.
- `frontend/static/research-reports/`: published English Markdown and immutable edition manifest.
- `backend/app/api/report_translations.py`: allowlisted, read-only language downloads, version checks and per-content ETags.
- `frontend/static/js/report-downloads.js`: current-language download links, including late-loaded experiment versions, without resetting model/replay state.
- `frontend/templates/strong_null_research.html`: compact historical-report download index in the existing research page.
- Tests cover exact original bytes, table precision, stale-source rejection, deterministic rebuild, language switching and actual browser downloads.

API: `GET /api/football/research/reports` and `GET /api/football/research/reports/{report_id}?lang=en|zh-CN`. Existing report endpoints are unchanged. Chinese responses return exact original bytes. English responses are rejected if either source or translation no longer matches its manifest. Version checks precede conditional 304 responses. Figure links resolve to the unchanged published PNG endpoints.

## 4. Verification

This is a presentation/translation iteration, not a preregistered scientific experiment. Acceptance requires all original table numbers preserved, original hashes unchanged, complete English prose, language-specific download links, desktop/mobile usability, and no personal writes. Test and deployment receipts are recorded after execution, separately from frozen research.

## 5. What Was Not Done

- No research rerun, changed gate, updated model default, or retrospective confirmation.
- Frozen protocols, CSV/JSON data, original figures, and source code identifiers are not translated or edited.
- No private practice history, review database, authentication artifact, or supplier raw-data payload is published.
- No new PDF/Word conversion. Downloads remain Markdown; images remain the original public figures.
- Historical reports are translated as historical documents. Subsequent corrections are not silently rewritten into them.

## 6. Next Steps

Use the language-specific downloads for external research reading. New report editions should be added with a new reviewed source hash; a changed source must not silently inherit an old translation. Do not treat a translated historical gate as the current scientific status.
