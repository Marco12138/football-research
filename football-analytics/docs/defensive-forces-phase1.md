# Defensive Gravity/Repulsion Model — Phase 1

**Scope discipline: Metrica source layer only (Sample Games 1/2/3). All
samples, fitted coefficients, and conclusions below are valid only inside
this 3-game Metrica sample. No SkillCorner/StatsBomb data was mixed in.**

> Coordinate audit (Phase 2): Phase 1 converted normalized Metrica positions
> to the project's 120 x 80 display coordinates and then treated those values
> as metres. The official Metrica pitch is 105 x 68 metres. Phase 1 remains a
> preserved failed historical result and is not recomputed or promoted; Phase
> 2 corrects model-space geometry to 105 x 68 and converts only for display.

## 1. Data exploration findings

| Fact | Finding |
|---|---|
| Locations | `data/downloads/metrica/sample-game-{1,2,3}` |
| Format | Games 1/2: wide CSV (home/away tracking + events CSV). Game 3: EPTS FIFA (metadata XML + channel TXT + events JSON), parsed via the existing `metrica_epts` metadata |
| Frame rate | 25 fps for all three games (EPTS metadata declares 25; CSV timestamps confirm) |
| Coordinate system | Native 0–1, origin top-left; project standard = 120×80 m pitch, x=0 left. Tracking extends slightly beyond the lines (ball x ∈ [−5.5, 127.2]) |
| Identity | Anonymous shirt-number channels only (`Home-11`, …); no roster positions. Game 3 EPTS metadata lists 35 channels (17 Home / 18 Away incl. bench) |
| Registered players | 28 (G1), 26 (G2), 35 (G3) — more than 22 because substitutes occupy their own channels |
| On-pitch coverage | **Every observed frame carries a full 22 players** (occasionally 23 around substitution overlap in G1/G2). Per-player NaN fractions (0–0.84) reflect players entering/leaving, not dropouts of on-pitch players |
| Ball coverage | Ball observed 60.9% (G1), 59.0% (G2), 67.8% (G3) of frames — flight phases and out-of-play are missing; possession rule must tolerate gaps |

### Defensive-phase rule (reproducible, tracking-only)

1. Frame valid if ball observed.
2. Possession = team of the nearest on-pitch player to the ball when that
   distance ≤ **2.5 m** (among ball-observed frames, ~68% decide immediately;
   the rest are flight/loose phases).
3. Possession is **held** across undecided frames for at most 50 frames
   (2 s), then marked unknown.
4. A sample is *defensive* for player p when possession is decided, belongs
   to p's opponents, and p is an outfield player (goalkeeper excluded).

Decided-possession coverage: 60.7% (G1), 61.5% (G2), 69.2% (G3) of frames,
with Home/Away shares balanced (≈0.31/0.29, ≈0.32/0.30, ≈0.36/0.33).

### Position groups

Reused the project's `position_inference` geometric heuristic
(tracking-inferred provenance): per game 2 goalkeepers detected; outfield
lines split into center_back / fullback / midfielder / winger / forward.
Group counts per game in `outputs/defensive_forces/phase1.json`.

## 2. Literature alignment (brief)

- **Spearman pitch control (LaurieOnTracking Tutorials 3/4, Friends of
  Tracking)**: player arrival-time model with max speed, reaction time, and
  time-to-intercept; pitch control = probability surface of first arrival.
  We adopt the same physics vocabulary (speed caps, reaction lag) but use it
  as *features*, not as a generative arrival model.
- **Spearman et al. 2017, "Physics-Based Modeling of Pass Probabilities in
  Soccer" (MIT SSAC)** and **Spearman 2018 "Beyond Expected Goals"**: reaction-time
  and acceleration constraints on off-ball movement. Our `ENV_LAG_FRAMES`
  (0.8 s) and the metrica-layer speed caps come directly from this lineage.
- **Le, Carr, Yue & Lucey 2017, "Data-Driven Ghosting using Deep Imitation
  Learning"**: learns defensive positioning from tracking with deep imitation.
  Our linear force decomposition is the interpretable, low-capacity opposite:
  six hand-designed physics terms instead of a learned policy.

**Where we simplify**: no player-specific max-speed/acceleration curves
(group-level p75 caps only); linear (not deep) response model; environment
treated as exogenous during rollout (no multi-agent co-simulation); static
per-group coefficients (no game-state/context gating).

## 3. Model design

Target: velocity change of a defending player over the next 10 frames
(0.4 s): `dv = v(t+10) − v(t)`, with velocities from a 15-frame
moving-average smoothed central difference.

Prediction: `dv = Σ_k c_k · F_k` over six 2-D force terms
(`F_k = g(d)·u`, `g(d) = 1/(1+d/scale)`):

| Term | Direction | Scale | Meaning |
|---|---|---|---|
| damping | −v | — | velocity decay / friction |
| ball | → ball | 10 m | ball/possessor attraction |
| opponent | → nearest opponent | 5 m | marking |
| teammate | away from nearest teammate | 3 m | spacing / anti-bunching |
| cover | → midpoint(own goal, opponent nearest to our goal) | 10 m | goal-side cover of the danger lane |
| goal | → point 35% along own-goal→ball line | 10 m | ball-goal anchor station |

Force features are read from the environment **0.8 s (20 frames) before**
the response window (reaction lag, motivated by the metrica-layer calibrated
reaction-time medians of ~1.2–1.8 s; a lag sweep on the training games shows
explained variance rising monotonically to ~0.8 s). All frames are oriented
so the defending team defends x=0 (goalkeeper-side mirroring, same
convention as `position_inference`).

Fit: ridge (α=1) per position group, stacked x/y rows, no intercept.
Speed constraint: simulated velocity magnitude clamped to the group's
metrica-layer `effective_speed.p75` from `var/calibration_library.json`
(CB 4.87, FB 4.55, MF 5.59, W 4.44, FW 5.16 m/s — the highest quantile the
metrica layer publishes).

## 4. Fitted coefficients (train: Games 1+2; n = 13k–119k per group)

| Group | damping | ball | opponent | teammate | cover | goal |
|---|---|---|---|---|---|---|
| center_back | −0.011 | −0.269 | +0.047 | −0.195 | −0.012 | +0.059 |
| fullback | −0.003 | −0.194 | +0.010 | −0.198 | −0.031 | +0.099 |
| midfielder | −0.003 | −0.236 | +0.004 | −0.196 | +0.073 | −0.024 |
| winger | +0.004 | −0.192 | −0.044 | −0.133 | −0.214 | +0.242 |
| forward | +0.011 | −0.147 | +0.005 | −0.119 | −0.207 | +0.181 |

Highlights (within-metrica, descriptive only): the teammate-repulsion and
ball terms dominate everywhere; the marking (opponent) term is clearly
positive only for center backs; wingers/forwards lean on the goal-anchor and
away from the cover point — consistent with pressing/attacking roles during
the inferred defensive phases. The negative ball coefficient is an artifact
of collinearity with the cover/goal-anchor terms (both are ball-driven
directions); reading it as "defenders flee the ball" would be wrong — see
Limitations.

## 5. Validation and gate result — **GATE FAILED**

Setup: fit Games 1+2 → test Game 3; 1 s (25-frame) rollout per defensive
sample; environment (ball/teammates/opponents) taken from ground-truth
frames, defender's own state simulated with the 0.8 s reaction lag and speed
cap; baseline = dead reckoning (constant initial smoothed velocity).

| Group | n | RMSE model (m) | RMSE dead reckoning (m) | Gate |
|---|---|---|---|---|
| center_back | 5828 | 0.857 | 0.823 | ✗ |
| fullback | 9047 | 0.974 | 0.845 | ✗ |
| midfielder | 16345 | 0.940 | 0.931 | ✗ |
| winger | 2856 | 1.080 | 0.920 | ✗ |
| forward | 4054 | 0.896 | 0.838 | ✗ |

**The gate (every group's model RMSE must beat dead reckoning) does not
pass.** Supporting diagnostics: single-step (0.4 s) dv R² is 0.01–0.05 on
the test game even with the reaction lag; coefficient shrinkage tuned on the
training rollout never beats dead reckoning either. The failure is real, not
a tuning artifact. An earlier lag-free variant was worse (e.g. center_back
0.975 vs 0.848), so the reaction lag is retained as the better phase-1
model.

## 6. Limitations

- **Metrica-only, 3 anonymous games**: no cross-source validity claimed;
  coefficients describe this sample, not football in general.
- Static linear response explains only ~1–5% of 0.4 s velocity-change
  variance — defensive movement at this horizon is dominated by intent /
  game state not encoded in geometric force terms.
- Feature collinearity (ball vs cover vs goal anchor) makes individual
  coefficients unstable in sign; only magnitudes relative to teammates'
  term are trustworthy.
- Possession rule is geometric (nearest ≤2.5 m), not event-validated;
  flight phases inherit stale possession for up to 2 s.
- Rollout treats the environment as exogenous ground truth; real simulation
  requires co-evolving all 22 players.
- Position groups are tracking-inferred; winger group is tiny (n≈3–13
  players per game).

## 7. Next steps (phase 2 candidates)

1. Context-gated or per-player hierarchical model (state = pressing /
  block / transition) instead of one static coefficient vector.
2. Acceleration-space targets with heavier smoothing and per-player
  calibration (Spearman-style), evaluated on arrival-time error rather than
  0.4 s dv.
3. Learn the residual (e.g. gradient boosting) on top of the force terms,
  keeping the physics terms as the interpretable baseline.
4. Validate possession phases against Metrica event data (PASS/BALL LOST
  team attributions) before trusting segment boundaries.

## Artifacts

- Model/analysis code: `analytics/football_analytics/defensive_forces.py`
- Evaluation entry: `scripts/evaluate_defensive_forces.py`
- Results JSON: `outputs/defensive_forces/phase1.json`
- Tests: `tests/test_defensive_forces.py`
