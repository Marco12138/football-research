# Research overview publication

## 0. Summary

Add a read-only bilingual research map under Models & Validation, connecting
questions, mathematical definitions, data capabilities and existing public cases.
Converge the next question without starting a new experiment.

## 1. Mathematics

No mathematical model, fitted coefficient, default, prediction or frozen result
changes. Twenty-one representative expressions are display transcriptions, with
natural-language interpretations. Existing concept chapters retain their longer
derivations and report links. The public map preserves the offline map's eight
branches and 38 topics but omits private inventory details and filesystem paths.

The proposed next comparison is

\[
\Delta L=M^{-1}\sum_m(L_{\mathrm{geometry},m}-L_{\mathrm{history},m}).
\]

This is a design quantity, not an observed gain. See
`docs/dynamic-network-research-direction-2026-11-17.md:1` for inputs, historical
duration, baseline sequence, labels, uncertainty and stop conditions. No new
identifiability estimate or parameter fit is applicable in this content release.

## 2. Data

No new observations are read, trained on or shipped. Existing public case IDs are
navigation links only; the map does not fetch their coordinates. Metrica,
SkillCorner, StatsBomb, IMPECT and score-only sources remain distinct. Historical
results are explicitly described as historical and exploratory, not rerun.

PFF public-use permission is unconfirmed. Only general method descriptions and
already-public source-code links are included: no PFF clips, coordinates,
case-level readings, inventories or private paths. Personal practice and human
reviews are not accessed. Reserved matches are not opened.

## 3. Architecture

| Path | Change |
| --- | --- |
| `backend/app/research_overview.py:1` | Curated bilingual content and localization, 38 nodes |
| `backend/app/main.py:314` | Additive read-only `/research/overview` route |
| `frontend/templates/research_overview.html:1` | Overview flow, expandable tree and detail surface |
| `frontend/static/js/research-overview.js:1` | Hash navigation, lazy MathML, related readings and full-language reload |
| `frontend/static/css/research-overview.css:1` | Responsive tree/detail layout and status styling |
| `frontend/templates/base.html:29` | First Models & Validation entry |
| `frontend/static/js/model-navigation.js:14` | Preserve overview title and language-specific URL |
| `tests/test_research_overview.py:1` | Content, localization, privacy, route and read-only tests |
| `tests/research_overview_browser.cjs:1` | All nodes/formulas, language switch and desktop/mobile checks |
| `release/public-manifest.json:1` | New allowlist revision and seven explicit runtime deltas |
| `.vercelignore:1` and repository `.vercelignore:1` | Regenerated default-deny upload rules |

No API payload or database schema changes. The original dirty worktree and its
local support-window prototype remain untouched. Runtime publication is exported
from committed Git objects, not from uncommitted files.

## 4. Purpose and checks

No new scientific preregistration or success threshold. Functional requirements:
complete Chinese/English bodies, valid mathematics, stable case links, visible
evidence states and no personal/PFF-data requests.

Local browser QA: 38 nodes x two languages x two viewport widths = 152 visits;
21 mathematical expressions x four views = 84 render checks. Widths 1440 and
390 pixels. Language switching preserves the selected topic. Zero document-width
overflow, JavaScript errors, foreign-origin requests or write requests in overview
QA. Screenshots were inspected, not only DOM flags. A global navigation-style
collision found during visual inspection was corrected and regression-tested.

Full Python/JavaScript regression in local Python 3.13, NumPy 2.1.3, SciPy 1.15.3:
826 collected, 812 passed, 13 skipped, 1 failed. All six new tests and the eight
existing concept-guide tests passed. The 13 skips require intentionally absent
private PFF excerpts. The existing failure is
`tests/test_target_diagnostics.py:42`: fitted gamma values
0.40000067757548907 versus 0.3999994378379485 differ by about 1.24e-6 against a
1e-6 tolerance. The identical failure was reproduced in the unchanged original
worktree and with single-thread BLAS settings. It is not fixed or hidden by this
presentation release; neither model code nor its test tolerance was altered.
One existing Starlette/httpx deprecation warning remains.

Executed local checks:

```sh
python -m pytest tests/test_research_overview.py tests/test_model_guide.py -q
NODE_BINARY=node python -m pytest tests -q --junitxml=/tmp/fia-overview-regression-node.xml
node tests/research_overview_browser.cjs
python scripts/public_release.py rules
git diff --check
```

The allowlist initially verifies 1,245 files / 150,546,124 bytes. All historical
runtime files outside the seven explicit deltas retain their approved hashes.
Actual remote function size and the exact candidate must pass existing release
gates before promotion. Publication evidence is appended after verification.

## 5. Not done

- No action prediction, dynamics fitting, new feature computation or new dataset.
- No changes to frozen comparison A/C/E or existing research task states.
- No silent publication of the local duration prototype or private mind-map manifest.
- No new human review; no automatic practice or opinion record.
- No claim that the full regression suite is all green: the existing numerical
  failure above remains unresolved and needs a separate environment/model audit.

## 6. Next

Audit onset/receiver/no-pass/unknown labels and valid histories; then freeze the
dynamic-network comparison. Start with current geometry and causal motion, add
current topology, then add history on identical whole-match holdout rows.
Do not add pitch control or more force terms simultaneously. If labels or history
do not support the task, retain descriptive diagnostics instead of forcing a model.

## 7. Publication receipt

Published to <https://football-research-neon.vercel.app/research/overview?lang=zh-CN>
with complete English at the same route using `lang=en`.

- Runtime commit: `0769bdaa154e209cd57d9900638e568c0c7f9310` on GitHub `main`.
- Deployment: `dpl_2MUYBCbuhq472wyUcainY9egiBuL`.
- Exact candidate: `https://football-research-feq58at4h-marco12138s-projects.vercel.app`.
- Manifest SHA-256: `d03cf210fd9830e9be662b304d54c9565b962cc91ad9f94a7eb0b793bbd1674a`.
- Function: 230,688,662 uncompressed bytes, below the 232,783,872-byte gate.
- 1,195 approved application files verified remotely; zero missing, changed,
  unexpected, private or external-symlink files.
- [Branch CI](https://github.com/Marco12138/football-research/actions/runs/44103195873)
  and [main CI](https://github.com/Marco12138/football-research/actions/runs/44103868987)
  passed the existing allowlist and Linux function-budget workflow. These checks
  do not erase the separately reported local numerical regression failure.
- All 42 existing read-only candidate HTTP checks passed, including original
  replay chunks, bilingual Markdown/PDF integrity, PFF rejection and review-read
  rejection. No opinion or practice write occurred.
- Candidate browser verification repeated all 152 node visits and 84 formula
  checks at both sizes/languages. Protected candidate responses were delivered
  through the caller's existing authenticated CLI, with no protection setting
  change, token export or shared access link.
- The exact tested candidate was promoted without rebuilding. The public domain
  returned the same manifest and integrity receipt. Direct unauthenticated
  production browser QA repeated all four overview views successfully.
- The original second-case reception replay also passed in all four production
  views: same-frame 15/20 m switching, teammate connections, previous/next frames,
  playback, prior modes and case reset. Canvas colour diversity ranged from
  162 to 230 sampled colours; no page overflow or browser errors. Human review
  controls stayed unavailable and no private-opinion request was made.

The first attempt to run that existing replay browser test against an empty
local-mode store could not open its native-source workspace. Repeating against
the isolated, serverless-mode public package used the frozen public packets and
passed; production passed too. No private source files were imported to make it
work. Both local QA stores were isolated from real opinions.

The previous production deployment `dpl_CYzYty6YoAB8vCV4wEGfmAJYsZ8Q` is retained
as the rollback target. Documentation and the candidate-browser transport helper
are committed in a follow-up without altering the deployed runtime inventory.
The bounded production error-log query returned zero records for
2026-11-17 14:17:08 to 14:32:08 UTC; this is not continuous monitoring.

Additional executed publication commands:

```sh
python football-analytics/scripts/public_release.py stage --ref 0769bda --destination /tmp/fia-overview-release-20261117
python football-analytics/scripts/public_release.py init-build --destination /tmp/fia-overview-release-20261117
vercel deploy --prod --skip-domain --scope marco12138s-projects --yes
python football-analytics/scripts/public_release.py check-live --url CANDIDATE_URL
python football-analytics/scripts/verify_public_candidate.py --url CANDIDATE_URL --report /tmp/fia-overview-candidate-smoke.json
BASE_URL=CANDIDATE_URL VERCEL_CLI=vercel node tests/research_overview_browser.cjs
git push origin 0769bda:main
vercel promote CANDIDATE_URL --scope marco12138s-projects --timeout 3m
BASE_URL=https://football-research-neon.vercel.app node tests/research_overview_browser.cjs
TEST_BASE_URL=https://football-research-neon.vercel.app node tests/reception_network_browser.cjs
```
