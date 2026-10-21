# Lane evidence and concept-first reading: release verification

## 0. Summary

The passing-network research direction now connects definitions and proofs to frozen pass evidence and local-only human review. No predictive model, scientific gate or old result was changed.

## 1. Mathematics and concept audit

The existing readings remain

\[
r^*=\max_{e\in T_{MST}}\ell(e),\quad
u^*=\operatorname{clip}_{[0,1]}\frac{(d-b)^\top(r-b)}{\|r-b\|^2},\quad
c=\|d-b-u^*(r-b)\|.
\]

The MST exchange proof and convex projection derivation establish graph/distance properties, not pass success, optimal decisions or pressing causality. Eight bilingual chapters cover the current Models & Validation menu. The audit corrects distinctions between A/C/E baselines, unpenalized intercepts, shared-horizon coefficient definitions and privileged-information oracle diagnostics. Other historical research families have not received a new full mathematical revalidation in this release.

References: `backend/app/model_guide.py:1`, `frontend/templates/model_guide.html:1`, `docs/model-guide-audit-2026-10-21.md:1`.

## 2. Data and results

- New batch: `outputs/structure_diagnostics/20261021-lane-evidence-v1`.
- Source: 24 already-viewed Metrica clips from 3 games. No new training/test estimate.
- 17 pass/possible-failed-pass evidence records; 12 comparable strict pre-event readings; 3 incomplete-position readings; 2 unknown receivers; 7 retained no-pass-evidence cases.
- 3 proximity-plus-recorded-pass counterexample candidates, not proved successful passes or failed pressing. All formal reviews remain pending.
- Strict pre-event timestamp precedes the provider event by no more than0.08s. Future receiver identity is used only for retrospective matching, not origin feature construction.
- Earlier100-case SkillCorner min-cut experiment remains **unverified**. No executable script, matching100-case manifest or per-case artifacts were located in accessible source and fetched history. This is not proof of nonexistence elsewhere.

## 3. Implementation and publication

- `analytics/football_analytics/lane_evidence.py:1`: causal-origin vs strict-pre-event comparison, explicit failure rows, version/content binding.
- `backend/app/api/lane_evidence.py:1`: comparison, exact-byte artifacts with content ETags and private immutable local feedback.
- `frontend/static/js/lane-evidence.js:1`, `frontend/templates/lane_evidence_panel.html:1`: original replay jump linkage, unknown labels and counterexamples; public review unavailable.
- `frontend/templates/passing_network.html:1`, `frontend/templates/base.html:25`: independent direction and concept-first navigation.
- `scripts/prepare_lane_evidence_release.py:1`: verified-base, explicit-file publication;994 old data/public artifacts unchanged byte-for-byte. No review database, raw download or personal record included.

Public entry points:
- https://football-research-neon.vercel.app/research/models?chapter=passing-network&lang=zh-CN
- https://football-research-neon.vercel.app/research/passing-network?lang=zh-CN

Deployment `dpl_jRyxfAp3R8Ai78QZeXLdem2qL4PN` was staged in production without domain assignment, verified and then promoted without rebuilding. Exact build: https://football-research-385an0amo-marco12138s-projects.vercel.app . Runtime code commit: `bf78c2f25fc71c33c8dacdf19a817bd21772f0b6`; function55.59MB. Public version endpoint confirms `bf78c2f25fc7`, model digest unchanged at `6f7359a307f0`.

Release-manifest SHA256: `1796b90423dc1b7288ebda00cba3155048d8233a04b03d708b602823d96be5a3`.

The subsequent verification commit only adds QA evidence and a test wait-condition guard for the transient empty document during language navigation. It changes no deployed application code. The existing automatic Git-build packaging problem is not claimed fixed; this release uses the verified whitelist path.

## 4. Verification

- Full original workspace: **652 passed,0 skipped**. Clean publication checkout: **599 passed,0 skipped**. These overlap and must not be summed. One dependency deprecation warning remains.
- Local/staged/public browser:1440px and390px, Chinese and English. All24 cases listed,3 counterexamples selectable, strict pre-event jump at3841.64s selects Home-8, canvas nonblank, case reset works. All8 chapters and their report/application links checked; actual language-button switching checked; no console/page errors or horizontal overflow.
- Old structure replay:4 desktop/mobile/language combinations locally and on the exact staged build passed. Original pressing replay:desktop/mobile locally passed. Other public pages (team-style, player-view, decision-game, pressing-lab) returned200; this is availability, not exhaustive feature QA.
- Staged and anonymous production API:24/24 comparisons exactly match the frozen batch;8 artifact hashes verified;24/24 private review reads rejected. No opinion POSTs were sent to production. Public lock calls return pre-existing immutable machine receipts, not visitor opinions.
- Content ETag/304 verified on the deployed batch. Data/version hashes, not request path alone, bind comparison and review records.
- Local review save/read-back and immutable-first-opinion browser test passed in a disposable8047 database. It contains synthetic QA only. The real local review service runs at http://127.0.0.1:8048/research/passing-network?lang=zh-CN with a separate ignored `var/lane-evidence-private` store; its feedback count was verified as0. Existing8012/8021 services were not modified.
- Visual inspection caught and fixed inherited mobile navigation nowrap/order. The first staged test also caught a test-only navigation wait race; its guard was fixed and all four combinations rerun successfully.

Commands executed: `python scripts/build_lane_evidence.py`; `python -m pytest tests -q -o addopts=`; `node tests/lane_evidence_browser.cjs`; `node tests/lane_review_browser.cjs`; `node tests/passing_structure_browser.cjs`; `node tests/pressing_lab_browser.cjs`; `python tests/verify_lane_evidence_public.py <base> <receipt>`; whitelist staging and Vercel staged-production promotion. The actual Python3.13 and bundled Node runtimes were used; exact paths are environment details, not business-code dependencies.

Safe receipts and selected screenshots: `docs/verification/lane-evidence-20261021/`. No authentication cookies or private review contents are included.

## 5. Not done

- No verification of the old100-case claims; no reuse of their percentages as established results.
- No optimal-pass model, causal pressing claim, calibrated success probability or player rating.
- No new expert opinions, no automatic label correction, no new scientific pass gate.
- No replacement of frozen models/results, no anonymous trajectory reconstruction, no synchronized video.
- No merging of the dirty original checkout or wholesale publication of its uncommitted work.

## 6. Next

Review the12 comparable passages, especially the3 retained counterexample candidates, using independent reviewer IDs and specific evidence timestamps. Resolve alignment and interpretation before considering any predictive extension. Obtain the original100-case executable evidence for a separate verification batch; leave the present status unverified until then.
