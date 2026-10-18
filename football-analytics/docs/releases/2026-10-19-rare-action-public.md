# Rare-action diagnostics: publication receipt

Date: 2026-10-19. This receipt records engineering verification, not a new scientific pass gate.

## Frozen evidence and source

- Protocol: `2555464`; external fixture selection: `dc5e913`; implementation/results: `f87d807834f831555466e6cf82dc367905cd439f`.
- Private repository: `https://github.com/Marco12138/football-research`, `main`.
- Research batch: `20261019-rare-action-v1`. All 47 manifest-listed artifact hashes remained unchanged after publication.
- Release whitelist: `scripts/prepare_rare_action_release.py`. Previous approved release plus explicit additions only; no uploads, databases, raw downloads, credentials or personal review/practice records.
- Derived CSVs retain the original UTF-8 BOM/CRLF bytes for spreadsheet compatibility and hash preservation. Git's default whitespace checker flags CRLF; source-only whitespace checking passed. No frozen artifact was reformatted to hide that warning.

## Deployment

- Final deployment: `dpl_D8oX5rJ2fjTN6MJRFVPybiyQSTVw`.
- Verified staging URL: `https://football-research-mneqngsrg-marco12138s-projects.vercel.app`.
- Public entry: `https://football-research-neon.vercel.app/research/rare-actions?lang=zh-CN`.
- English entry: `https://football-research-neon.vercel.app/research/rare-actions?lang=en`.
- Source footer: `f87d807`; function bundle: 55.35 MB. Build emitted the dependency-optimization notice, then completed successfully. Runtime error-log query returned no entries during acceptance.
- Deployment was first created with `--prod --skip-domain`; the verified exact deployment was promoted afterward. Production access was verified without an authorization cookie.
- Isolated local QA remains on port8036; pre-existing8012/8021 services were not changed.

## Verification

| Scope | Result |
|---|---|
| Current workspace complete pytest suite | 519 passed, no skipped tests |
| Isolated GitHub checkout complete pytest suite | 466 passed; checkout contains the approved published test inventory, not all unpublished workspace tests |
| New diagnostics, local/staging/public | All12 cases, origin/reveal, frame controls, CN/EN switching, keyboard/hover/mobile menus, CSV download |
| Existing event/geometry bridge, local and final staging | All16 cases, both evaluation schemes, frame playback and download |
| Same-league comparison, local | 8 metrics,18 teams, desktop/mobile rendering |
| Dynamic season-page English, local | 8 league metrics,12 feature selections,3 themes, no remaining Chinese text in the inspected rendered bodies |
| Existing 3D decision game, final staging | 5 rounds each on desktop/mobile, touch camera, WebGL fallback, export/reset, future fence; zero personal payloads sent |
| Layout and console | 1440×1000 and390×844; no horizontal page overflow, new console errors or diagnostic write requests |
| Public result integrity | Summary HTTP200;3 exported CSVs exactly match local frozen bytes; non-whitelisted model download HTTP404 |

Public export SHA256:

```text
label_audit.csv          cb1a9a73d77b573b766ee12f9481c736b5300b882057cbe92c60bf3da161b326
external_evaluation.csv  1551be9876c8f751ab81c690d554e855d3ab223658b91568da7c4d663d2afb11
case_manifest.csv        951218d8e9bac512343bb9a4a2c9755a6627b4178ac15f83939d7973783ff791
```

Commands actually executed (Python/Node executables resolved from the local runtime; sklearn was supplied through the isolated offline dependency directory):

```bash
python scripts/build_rare_action.py freeze
# Protocol and fixture commits preceded result evaluation.
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python scripts/build_rare_action.py run
python -m pytest -q
python -m pytest --collect-only -q -o addopts=''
python scripts/prepare_rare_action_release.py PREVIOUS_APPROVED_RELEASE NEW_RELEASE
TEST_BASE_URL=http://127.0.0.1:8036 node tests/rare_action_browser.cjs
TEST_BASE_URL=http://127.0.0.1:8036 node tests/event_geometry_browser.cjs
TEST_BASE_URL=http://127.0.0.1:8036 node tests/league_events_browser.cjs
# Protected staged runs used a temporary authorized cookie jar, never committed.
TEST_BASE_URL=STAGED_URL TEST_PUBLIC_READ_ONLY=1 node tests/decision_game_browser.cjs
vercel deploy --prod --skip-domain --yes --scope marco12138s-projects --env FOOTBALL_ANALYTICS_GIT_COMMIT=f87d807
vercel promote football-research-mneqngsrg-marco12138s-projects.vercel.app --yes --scope marco12138s-projects
TEST_BASE_URL=https://football-research-neon.vercel.app node tests/rare_action_browser.cjs
git push origin HEAD:main
```

## Remaining boundaries

No default model upgrade or complex classifier. Rare recall remains17/654 in the original31-match held-out population and2/190 in the locked10-match external population. Label-record consistency is not expert intent validation; all12 cases remain pending human review. The external batch is a cross-competition transfer, not additional Bundesliga evidence, and the prior-use claim is bounded by the frozen research registry. Older private cache files that timed out were not altered.

Bilingual completion covers the new diagnostic page, the season/team-style page and its dynamic features, plus shared navigation. Historical specialist experiment reports have not all been translated; this release must not be described as fully bilingual across every legacy report. Private opinions remain excluded.
