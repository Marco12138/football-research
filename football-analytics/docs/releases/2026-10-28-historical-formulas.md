# Historical specialist pages: readable mathematical definitions

## 0. Summary

Release `20261028-historical-formulas-v1` adds Chinese and English readings with
optional standard mathematical notation to historical specialist result views.
It changes presentation only, not a model, dataset, protocol or evidence gate.

## 1. Mathematics

No mathematical model changed. The new display registry contains 31 reviewed
definitions in 15 expandable groups. For example, the directional-error view
retains the original definition

\[
\mathrm{MSE}_{2D}=\frac1N\sum_i(e_{ix}^2+e_{iy}^2)
=\mathrm{MSE}_x+\mathrm{MSE}_y.
\]

Its reading explains the common row denominator, square-metre unit, sign of the
paired gain and the distinction from RMSE. Negative gains are not clipped.
Display changes do not replace raw report notation or numerical outputs.

Definitions were checked against these existing implementations:

| Definitions | Calculation source |
| --- | --- |
| Directional errors and gain | `analytics/football_analytics/research_diagnostics.py` |
| Linear/cubic/smoothing reconstruction, historical local fitting | `analytics/football_analytics/reconstruction_diagnostics.py` |
| Equal-match target loss and weight recovery | `analytics/football_analytics/target_dynamics.py`, `target_diagnostics.py` |
| Linear/quadratic response and scaled ridge loss | `analytics/football_analytics/temporal_response.py` |
| Residual cross-fitting and correction direction | `analytics/football_analytics/residual_diagnostics.py` |
| Clock differences, eligibility denominators and finite-grid sensitivity | `analytics/football_analytics/clock_audit.py`, `cover_ratio.py` |
| Marking edges, density and entropy | `analytics/football_analytics/marking_network.py`, `scripts/evaluate_marking_network.py` |
| Recall, log loss, Brier, macro F1 and training-prior scores | `analytics/football_analytics/rare_action.py`, `event_geometry.py` |
| Bridges and endpoint minimum cuts | `analytics/football_analytics/pass_network.py` |

The descriptions explicitly distinguish offline reconstruction from causal
features; reference derivatives from independently observed truth; prior-adjusted
scores from calibrated probabilities; and graph reachability from feasible
passes. Historical A/C labels retain their batch-specific status. A future-context
oracle is not presented as a guaranteed mathematical upper bound.

## 2. Data

No data was added, refitted, reselected or evaluated as a new scientific result.
No analytics, backend, data, frozen output, preregistration or original report
file was changed. Existing bilingual Markdown and PDF downloads are retained.
PFF observation files, local clips, personal practice records, review opinions
and databases remain outside the explicit release allowlist.

## 3. Architecture

- `frontend/static/js/historical-math.js`: explicit bilingual display definitions;
  no network requests, storage calls, task changes or review submissions.
- `frontend/static/js/readable-math.js`: retains expression-open state on language
  changes, using the existing pinned local MathML renderer.
- Ten template surfaces attach the new groups: strong baseline, directional and
  reconstruction diagnostics, target diagnostics, temporal response, residuals,
  clock audit, marking network, rare actions, team-profile geometry and pass-network
  panel. Several are sections of the existing research page, not new routes.
- Temporal/residual table labels use natural-language time-response names;
  target-recovery headings explain weight error. Parameter IDs remain traceable.
- Existing bilingual navigation-label handling also refreshes the static concept
  links and comparison notes; language changes no longer leave those in Chinese.
- A Chinese entropy-label typo is corrected. Result values and statuses remain
  untouched. New groups are collapsed by default with keyboard-accessible summaries.

No API or schema changed. No user-facing page or scientific model was added.

## 4. Verification

Commands run from the application root unless stated otherwise:

```sh
env PYTHONPATH=/tmp/fia-bridge-scope-deps:/tmp/fia-event-geometry-deps NODE_BINARY=/Applications/ChatGPT.app/Contents/Resources/cua_node/bin/node /Library/Frameworks/Python.framework/Versions/3.13/bin/python3 -m pytest tests --junitxml=/tmp/fia-historical-math-tests.xml
python3 scripts/public_release.py rules
git diff --check
git diff --numstat -- football-analytics/analytics football-analytics/backend football-analytics/outputs football-analytics/data football-analytics/docs/preregistration football-analytics/docs/reports
```

The full suite passed 796 tests, with 13 private-fixture skips and one existing
AnyIO deprecation warning. The presentation suite contains 30 checks, including
strict typesetting for every new definition, bilingual completeness, registered
template groups, JavaScript syntax and absence of state-changing display calls.

Local browser verification used port 8065 and an isolated temporary runtime
directory, leaving the user's 8012/8021 services untouched. Desktop 1440 px and
mobile 390 px checks covered every new definition group across the strong-baseline
specialist sections, marking, rare actions, team-profile geometry and pass-network
panel. Formulas rendered as MathML, language changes retained open state, and
no page-width overflow was found in those views. Long formulas scroll inside
their own focusable container. No application console error was captured in the
completed flows. A local read-only production-mode run was used for frozen
pressing snapshots because the isolated writable runtime lacks private source
cases; this is not evidence of private-data validation.

The existing pass replay was checked at 15 and 20 metres, with its original
negative cases and proximity-not-blockage limits. No human opinion was submitted.
The exact staged build must pass runtime and privacy checks before promotion;
deployment identifiers are recorded below only after verification.

## 5. Not done

- No training, scientific recalculation, altered comparison or new gate pass.
- No rewrite of frozen reports, downloadable PDFs, raw formula strings in APIs or
  original result archives. Model/configuration IDs remain literal identifiers.
- No broad navigation redesign, replacement replay or review-storage change.
- No PFF data or personal records published, and no evaluation auto-filled.
- This audit covers the listed specialist surfaces and explicit formula registry,
  not a claim that every free-text sentence in every historical artifact was edited.

## 6. Next

Use the same explicit, source-checked registry when another historical definition
needs a readable web explanation. Scientific changes remain separate iterations.

## 7. Publication receipt

- Runtime commit: `c93c7f1f230f079d083f33b70507139c0c5d3a04`, pushed to the
  release branch and fast-forwarded to GitHub `main`. No dirty user checkout was
  reset or included. GitHub allowlist/function-budget CI passed in
  [run 40763031264](https://github.com/Marco12138/football-research/actions/runs/40763031264).
- Deployment: `dpl_4T3C8fR3CHhzcRxNpHtQymSopBTw`, initially staged without the
  public-domain switch at
  `https://football-research-8s81usqfx-marco12138s-projects.vercel.app`.
- All 42 read-only candidate checks passed before promotion, including replay
  chunks, bilingual Markdown/PDF downloads, PFF route rejection (404) and private
  pressing-review access rejection (403). No opinions or practice records were
  submitted. The immutable runtime audit found 1,185 approved files, zero missing,
  changed, unexpected or private files, and zero external symlinks.
- Runtime function size: 230,688,273 bytes against the existing 232,783,872-byte
  release budget; remaining headroom 2,095,599 bytes. This is limited headroom,
  not permission to add large assets to the next release.
- Manifest SHA-256:
  `50b3a6e12bb7cbfff212ca676b6b8e98f6c64d83408d70536e590b7cbd748512`.
  The same hash and successful audit were verified on the public domain after
  promotion to `https://football-research-neon.vercel.app`.
- Candidate and production browser checks confirmed Chinese/English readings,
  MathML typesetting, preserved disclosure state and no page-width overflow at
  1,440 px and 390 px. Long expressions retain their own horizontal scrolling.
  No application console errors appeared in the completed production flows.
- Vercel's native CLI stalled during the first candidate verification attempt.
  The attempt was stopped and all checks were rerun successfully using the
  official Node CLI path (`VERCEL_CLI_USE_NATIVE_BINARY=0`). Deployment protection
  and application code were not weakened to work around the transport issue.
- A bounded production-error query returned zero records for
  2026-10-28 20:24:11 to 20:34:11 UTC. This is a point-in-time check, not ongoing
  monitoring or a claim about earlier traffic.
- Rollback deployment retained: `dpl_Ce9AsRUfJ1881qK4H6WqCQHPqV8d`.
  This receipt is documentation-only; the deployed runtime remains commit
  `c93c7f1`.

Key implementation locations at the runtime commit: display registry
`frontend/static/js/historical-math.js:2`, group mounting at `:121`, expression
state preservation in `frontend/static/js/readable-math.js:62`, responsive styles
in `frontend/static/css/presentation.css:7`, asset inclusion in
`frontend/templates/base.html:60`, and registry tests in
`tests/test_presentation.py:118`.
