# Historical research pages: complete bilingual presentation

## 0. Summary

Complete the English presentation of existing specialist research pages without changing scientific inputs, models, frozen results or personal records. This is a presentation release, not a new experiment or a change in evidence level.

## 1. Mathematical Model

No model changes. All formulas, numerical values, comparison labels, units and evidence qualifications retain their original meaning. In particular, failed gates remain failed, exploratory results remain exploratory, and Metrica and SkillCorner remain separate sources. Translation does not turn geometric rankings into action quality, causal effects or football-intelligence scores.

## 2. Data

No new data, training, sampling, fitting or evaluation. Historical downloadable reports and frozen machine artifacts retain their original bytes and language. The new English wording is a presentation catalog, not an overwritten research output. Release preparation verifies unchanged hashes for all previously approved `analytics/`, `outputs/` and `data/` files.

The review workflow remains unchanged: private opinions are not machine translations, research evidence or public release assets. Browser-only public practice and review storage remain browser-only.

## 3. Architecture

### Catalogs and shared presentation

- `frontend/static/i18n/research.json`: historical research methods, chart descriptions, tables, limitations and review forms.
- `frontend/static/i18n/research-replay.json`: wide-area possession, pressing, player-view and practice interfaces.
- `frontend/static/i18n/research-dynamic.json`: source/horizon/state-dependent summaries, frame readings, unavailable states and numerical templates.
- `backend/app/i18n.py`: load the explicit catalogs into the existing bilingual bootstrap.
- `frontend/static/js/content-i18n.js`: preserve original text nodes for round-trip switching; translate dynamic attributes and image alternatives; bound nested template expansion; keep values and units separate from text. No remote translation service or HTML replacement is used.

### Views

Covered entry points:

1. `/research/strong-kinematic-null`: strong-null, clock, frozen target, target diagnostics, temporal response, both residual-diagnostic batches, and directional/reconstruction diagnostics.
2. `/research/marking-network`.
3. `/research/wide-pressure`.
4. `/research/pressing-lab`.
5. `/research/player-view`.
6. `/research/decision-game`.

Canvas labels use the same translation catalog. Language changes redraw the active presentation without changing the selected case, frame, observer or locked input hash. The practice iframe receives a same-origin, case-bound language message instead of reloading. Saved user text is explicitly excluded from translation.

### Storage and API

No schema or scientific API changes. No database migration. No personal records are added to GitHub or deployment files. `prepare_research_i18n_release.py` builds from the previous approved file manifest plus an explicit presentation whitelist.

## 4. Verification

This is UI acceptance, not a preregistered research result. Acceptance requires both languages, dynamic selectors, chart labels, readable mobile layout, no new browser errors, preserved replay state, and no private-opinion submissions during public QA.

Reproduction commands (use the project's installed Python/Node runtimes):

```bash
python -m pytest tests -o addopts='' -q
node tests/research_i18n_runtime.cjs
TEST_BASE_URL=http://127.0.0.1:8037 TEST_PUBLIC_READ_ONLY=1 node tests/research_i18n_browser.cjs
TEST_BASE_URL=http://127.0.0.1:8037 node tests/rare_action_browser.cjs
python scripts/prepare_research_i18n_release.py <previous-approved-release> <new-empty-path>
```

Local QA runs on an isolated port and runtime directory; it does not restart 8012 or 8021. Detailed final counts, deployment identity and public checks are recorded in the accompanying publication receipt after release verification.

## 5. Not Done

- No re-estimation of results or upgrade of the default model.
- No rewriting of frozen Chinese Markdown, CSV, JSON or report images. Existing static chart images are checked for successful rendering; live captions and alternatives are bilingual.
- No translation of names, identifiers, raw source enum values or private free-text judgments.
- No publication of local databases, browser history, reviewer answers or practice records.
- No redesign of the platform or replacement of its navigation architecture.

## 6. Next

Future specialist features should add their English body and dynamic templates in the same change, including failure states and research boundaries. Keep this browser matrix as a regression test so English support cannot regress to navigation-only coverage.
