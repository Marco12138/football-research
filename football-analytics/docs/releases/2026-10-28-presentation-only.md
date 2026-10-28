# Presentation-only release

## 0. Summary

Release `20261028-presentation-only-v1` makes navigation, long research pages and
mathematical definitions easier to read. It does not change a scientific model,
frozen result, review, task state or publication permission.

## 1. Mathematics

No mathematical model changed. Display transcriptions add bilingual prose before
an optional typeset expression. For example, a reported percentage retains
`100 * numerator / denominator`; its numerator and denominator now appear as
human-readable quantities in a MathML fraction. Undefined denominators remain
unavailable, not zero. The 24 provider-specific metric definitions are unchanged.

All 10 existing model-guide chapters (23 expressions) have reviewed mathematical
transcriptions and Chinese/English readings. Additional web definitions cover
line distance, bridges, fixed partitions, connectivity radius, common-support
standardization, prematch timing, rolling means and historical prediction models.
The legacy internal-projection distance and the continuous segment distance remain
distinct. Historical A and later intercept specifications are not relabeled.

KaTeX 0.16.22 is pinned, bundled locally under its MIT license, and loaded only
when a mathematical expression is expanded. It emits native MathML, not raw TeX.
Long expressions scroll inside their own container. Frozen Markdown/PDF downloads,
raw APIs and model parameter identifiers are not rewritten.

## 2. Data and evidence

No new dataset, prediction, training run, recalibration or statistical comparison.
The existing approved event/tracking exports and all frozen output hashes remain
unchanged. Negative findings, unavailable states, original comparison labels and
source boundaries remain in the pages. Expansion is a display action, not a task
state transition or an evidence-gate change.

PFF observations, local clips, individual audit exports, screenshots, practice
records, human opinions and databases are excluded from both Git and deployment.
PFF authorization is still unconfirmed. The user's dirty source checkouts were
not overwritten; work was performed in the clean release worktree.

## 3. Presentation architecture

| Files | Change |
| --- | --- |
| `frontend/templates/base.html`, `static/css/navigation.css`, `static/js/navigation.js`, `static/js/model-navigation.js` | Plain-language bilingual navigation subtitles; mobile in-flow menu and keyboard/focus handling |
| `frontend/static/js/research-sections.js`, `static/css/presentation.css` | Native disclosures, deep-link opening, module deduplication, retry for script-load failures, mobile chapter directory |
| `frontend/templates/team_style.html`, `strong_null_research.html` | Defer seven team-profile and six supplemental research modules until the corresponding section opens |
| `frontend/static/js/team-style.js`, `team-context.js` | Preserve the requested metric across first lazy loading; reveal the existing clip player; defer the full clip index |
| `frontend/templates/model_guide.html`, `static/js/readable-math.js`, `team-formulas.js`, `season-continuity.js` | Plain-language readings, optional typeset formulas and derivations, human-readable metric fractions |
| `frontend/static/i18n/content.json`, `messages.json` | Bilingual navigation and lazy-section headings |
| `frontend/static/vendor/katex/0.16.22`, `public/static/vendor/katex/0.16.22` | Matching local and public math renderer plus license; public copy is static-only in the release allowlist |
| `tests/test_presentation.py` | 14 presentation, syntax, bilingual and typesetting contracts |
| `release/public-manifest.json`, app/root `.vercelignore` | Explicit presentation assets only; regenerated default-deny publication rules |

Existing APIs and task/review handlers are unchanged. Supplemental display
modules still use their original endpoint and error logic. Script download
failures offer retry; this is not a new universal API retry mechanism.

## 4. Verification

Local server: `http://127.0.0.1:8064`, isolated temporary runtime directory.
The user's existing 8012/8021 services were not modified. Commands:

```sh
env PYTHONPATH=/tmp/fia-bridge-scope-deps:/tmp/fia-event-geometry-deps NODE_BINARY=/Applications/ChatGPT.app/Contents/Resources/cua_node/bin/node /Library/Frameworks/Python.framework/Versions/3.13/bin/python3 -m pytest tests --junitxml=/tmp/fia-presentation-tests.xml
python3 football-analytics/scripts/public_release.py rules
git diff --check
git diff --name-only -- football-analytics/backend football-analytics/analytics football-analytics/outputs football-analytics/data football-analytics/docs/preregistration
```

The full suite passed 780 tests with 13 private-fixture skips and one existing
AnyIO deprecation warning. Skipped tests are not represented as executed PFF
real-data validation. All registered guide expressions compile as strict MathML.

Browser checks covered 1440-pixel desktop and 390-pixel mobile, collapsed menus,
English/Chinese body and summary switching, deep links, first-click metric
selection, clip opening and next-event playback. All six supplemental research
modules expanded without script errors. Mobile formulas no longer occupy the
narrow metric-title column; the fraction occupies a full row. No page-width
overflow or application-console errors were found in these checked views.

A first-load feature-selection problem was found during QA and corrected by
retaining the requested metric before deferred initialization. Versioned URLs
prevent the modified presentation scripts from mixing with cached older copies.
No manual opinion was submitted during QA.

Publication is staged from committed allowlisted Git objects. The exact candidate
must pass runtime inventory, private-route denial, report-hash and browser checks
before promotion. Final deployment identifiers are appended in a separate receipt.

## 5. Not done

- No model, formula semantics, training, frozen protocol or scientific gate change.
- No task queue, review persistence, authentication or backend error-policy change.
- No broad homepage or analysis-page redesign, and no new scientific comparison.
- No rewrite of frozen downloadable reports, JSON exports or original raw files.
- No disclosure of PFF observations or private review/practice records.
- No claim that every possible historical dynamic sentence was manually inspected;
  automated expression checks and representative browser flows are distinguished.

## 6. Next

Keep the verified presentation release separate from scientific iterations.
Any future onboarding redesign should preserve the same source, comparison and
evidence labels. Further formula coverage can be appended to the explicit display
registry without editing the analysis implementations or historical publications.

## 7. Publication receipt

Published on 2026-10-28 after candidate verification; the runtime code commit is
`00a8d4faa2abcf5edbc4236fddc83a2acdbdabcd`. The following documentation-only
receipt does not imply a different deployed runtime.

- GitHub: `https://github.com/Marco12138/football-research`; main was fast-forwarded,
  without force-pushing or changing the user's dirty working copies.
- Production: `https://football-research-neon.vercel.app`.
- Immutable build: `https://football-research-49u3cc8us-marco12138s-projects.vercel.app`.
- Deployment ID: `dpl_Ce9AsRUfJ1881qK4H6WqCQHPqV8d`.
- CI passed: `https://github.com/Marco12138/football-research/actions/runs/40676163140`.
- Candidate regression: 42 checks passed. Final complete test run: 780 passed,
  13 skipped, one existing AnyIO deprecation warning.

The public release-status endpoint matched the verified candidate manifest:
`1abbca9e711e36cc47a7758cc3255b4497f911ff46cdf55e058401b2d14602a7`.
All 1,184 approved application files were verified, with zero missing, changed,
unexpected or private files and zero external symlinks. The uncompressed immutable
function measured 230,688,487 bytes against a 232,783,872-byte release limit
(2,095,385 bytes remaining). Runtime-downloaded dependencies are outside that
measurement. The source stage contained 1,234 explicit allowlisted paths.

PFF page, catalog, dynamics, pass-audit and space requests returned HTTP 404;
private review access returned HTTP 403. Existing bilingual Markdown/PDF report
requests returned HTTP 200 with unchanged report hashes. No personal practice or
human review was written during this release's QA.

The original pressing replay was checked in the candidate at 15 m and 20 m,
including a next-frame action. Production was then checked directly at 390-pixel
mobile and 1440-pixel desktop widths: collapsed navigation/directory, readable
metric fractions, expandable guide formulas and retained evidence boundaries.
There was no page-width overflow in these views and no captured application
console error. The production runtime log query returned zero error records in
the checked ten-minute window; persistent monitoring and longer-term performance
were not audited. An initial production navigation exceeded the browser's short
navigation timeout before successfully loading; no quantitative speedup is claimed.

Deployment commands used the clean stage root, not its application subdirectory:

```sh
python3 football-analytics/scripts/public_release.py stage --ref 00a8d4f --destination /tmp/fia-presentation-final-20261028
vercel promote https://football-research-49u3cc8us-marco12138s-projects.vercel.app --scope marco12138s-projects --timeout 3m
vercel logs https://football-research-49u3cc8us-marco12138s-projects.vercel.app --scope marco12138s-projects --query 'level:error' --since 10m --limit 10
```

An initial CLI call from the wrong staging directory created a temporary
`football-analytics` Vercel project instead of using the existing project binding.
That new project was removed immediately. Its allowlisted source contained no
PFF observations or personal records; the existing `football-research` project
and production domain were not changed by that attempt. A fresh stage then used
the correct binding. The first correctly bound candidate was held back to fix an
English capability notice; only the final, reverified candidate was promoted.

The prior production deployment remains the rollback reference:
`dpl_DzpQidCh1pQ1w619BZKNiEvdTDxh` at
`https://football-research-qbhk7f5pi-marco12138s-projects.vercel.app`.
