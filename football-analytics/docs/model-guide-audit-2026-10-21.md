# Model guide audit / 概念阅读路线审查

## Scope

This release adds eight bilingual chapters covering the existing **Models & Validation** menu. It does not certify every historical result or silently replace a frozen comparison. The learning order is: data/clock definitions, strong baseline, directional errors, target dynamics, parameter diagnostics, temporal response, residual cross-fitting, passing networks. Each chapter links to its evidence report, application and adjacent chapters. Other research families (team-season profiles, marking networks, event classification) retain their own reports; a platform-wide mathematical revalidation is **not completed** here.

## Reviewed statements

| Chapter | Implementation checked | Mathematical status / correction |
|---|---|---|
| Clock audit | `analytics/football_analytics/clock_audit.py:43` | Timestamp subtraction is an audit definition, not proof of spatial accuracy. Unique period/frame keys required. |
| Strong null | `analytics/football_analytics/strong_kinematic_null.py:220`, `kinematic_closeout.py` | CV/CA nesting is algebraic. A, C and E remain distinct. E's directional intercept is not penalized; the displayed simple ridge equation applies to standardized penalized columns, not an invented penalty on E's intercept. |
| Directional errors | `analytics/football_analytics/research_diagnostics.py:59` | Orthogonal norm invariance and squared-error additivity proven on identical paired rows. RMSE components are not additive. |
| Target dynamics | `analytics/football_analytics/target_dynamics.py:33` | Matrix exponential solves the frozen-target linear ODE. This does not prove target weights are attention or that targets stay fixed in matches. |
| Parameter diagnostics | `analytics/football_analytics/target_diagnostics.py:27` | Gauss–Newton matrix is an approximation. First-order rank loss is not a universal finite-sample impossibility claim. Future-environment oracle is a privileged-information diagnostic, not a guaranteed error bound. |
| Temporal response | `analytics/football_analytics/temporal_response.py:34` | Shared coefficient identity requires common design/weights, full rank and no ridge. Different definitions of per-horizon coefficients give different numerators. The actual ridge fit is not this simplified identity. |
| Cross-fitting | `analytics/football_analytics/residual_diagnostics.py:14` | Each row must get exactly one inner-held-out residual. This is a procedure, not proof of unbiasedness or improvement. Period folds do not create more independent matches. |
| Passing network | `analytics/football_analytics/passing_structure.py:47` | MST exchange argument proves connectivity radius equality; convex projection proves point-to-segment distance. Neither proves tactical weakness, causality or optimal passing. |

## Publication boundaries

- No model coefficients, default model, frozen output or old pass-ranking formula changes.
- Existing report numbers are not copied into concept pages as universal conclusions. Readers must inspect the linked report's source, sample, specification and evidence status.
- The old 100-case SkillCorner experiment is still **unverified**. Accessible source filenames/content and fetched Git history did not supply its script, case manifest and per-case results. Absence in this search is not proof it never existed elsewhere.
- New lane evidence is exploratory on 24 already-seen Metrica clips. Complete failures, unknown labels and counterexample candidates remain visible.
- Local reviews are private, namespaced and tied to immutable evidence hashes. Public review writes and reads are disabled. Browser QA uses a separate disposable database, not real expert records.

## Verification

Automated tests check translated body completeness, reading order, implementation references, concept-before-application rendering and the temporal identity under its stated assumptions. Browser checks cover Chinese/English, desktop/mobile, formulas, case navigation and replay linkage. Final counts and deployment hashes are recorded separately in the release receipt; this file does not predeclare those checks passed.
