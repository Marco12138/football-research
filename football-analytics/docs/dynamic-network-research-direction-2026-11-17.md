# Dynamic support channels: a bounded research direction

Status: exploratory design memo, not a frozen protocol or new scientific result.
This presentation release changes no models, samples, review records or acceptance gates.

## 0. One question

Does the history of a support channel add information about the next observed
action beyond current geometry and past motion?

The working action task is next receiver within a fixed future window, with
explicit no-pass and unknown labels. Stable-control onsets must be defined from
current/history information before examining outcomes. Do not sample only
backwards from completed or successful passes. If the available labels support
only actual passes, rename the estimand as receiver choice conditional on a pass;
do not claim general action-choice prediction.

## 1. How the branches fit

1. Tracking supplies positions, native time, identity and causal motion estimates.
2. Graphs describe potential teammate connections, not actual pass availability.
3. Defender geometry describes clearance and endpoint pressure, not proven blocks.
4. History measures persistence and change rather than adding another force term.
5. Events label actual subsequent actions; reviewers judge proxy meaning.
6. Season profiles remain context. Any predictive context must predate the match.

Pitch control may later supply a separately tested spatial-competition feature.
Do not add it simultaneously with history in the first incremental comparison.
The existing strong kinematic null remains the required baseline for any future
position-prediction endpoint. It is not replaced by a weaker CV reference.

## 2. Candidate measurements

For a fixed eligible teammate set and declared scope:

\[
G_R(t)=(V(t),E_R(t)),\qquad
E_R(t)=\{(i,j):0<\|x_i(t)-x_j(t)\|\le R\},\quad R\in\{15,20\}\,\mathrm m.
\]

Report both radii; neither is a learned coverage guarantee. Full eligible graphs
and induced two-hop graphs are separate estimands. A full bridge retained locally
is local too, but a local bridge can have a bypass outside the displayed scope:

\[
B(G)\cap E(L)\subseteq B(L).
\]

Closed-segment defender clearance is

\[
u_d=\min\left(1,\max\left(0,
\frac{(d-a)\cdot(b-a)}{\|b-a\|^2}\right)\right),\qquad
c_{ab}(t)=\min_{d\in D(t)}\|d-a-u_d(b-a)\|.
\]

Retain the original, unclipped projection classification (start/interior/end).
Do not substitute this formula for the published interior-only exclusion rule.
Unknown defenders imply unknown clearance, not infinity. Zero-length endpoints
receive an explicit invalid status.

For a two-edge channel, define I_R(t) as both distance conditions being met. A
candidate historical duration on [t0-W,t0] is

\[
T_R=\sum_j(t_j-t_{j-1})q_j I_R(t_{j-1})I_R(t_j).
\]

Only intervals fully inside the historical window count. q_j requires continuous
native timestamps, stable identities and compatible source/quality states.
Missing intervals never contribute. This endpoint-based duration is an estimator,
not continuous observation between timestamps. The local 25 Hz prototype is not
silently generalized to another source. Clearance remains a separate continuous
reading; a low value does not remove a channel by scientific fiat.

Report changes in coordinates, visibility, quality gating, graph scope and radius
crossings separately. Such diagnostics are not causal attributions of tactics.

## 3. Proposed validation sequence

- Audit stable-control labels, receiver identity, failed passes, observation ends
  and missing coverage. Freeze eligible matches/onsets and exclusions first.
- Review the three already public counterexample candidates for measurement
  meaning. They are design examples, not fresh confirmation data.
- Begin on Metrica, separately by match. Admit SkillCorner only under an explicit
  detection and clock policy, as a separate replication source.
- PFF remains local-only and outside this experiment pending authorization and
  input-quality review. Reserved datasets remain unopened.
- Baseline 0: training-only action/receiver frequency under a declared eligible
  choice set. Baseline 1: current distance, clearance, endpoint pressure, context
  and historical causal motion. Model 2 adds current topology. Model 3 adds
  historical persistence/change to exactly the same rows and choice set.
- Start with a small regularized model. Do not simultaneously change label,
  geometry, model capacity and time window. Window, regularization search,
  source-quality mask and primary endpoint require a separate freeze.
- Whole-match outer holdout; training-only preprocessing/selection. Hash paired
  rows and report per-match probability loss, recall, coverage and exclusions.
- Include visibility/coverage controls: graph history must not win merely by
  revealing which players disappear from the camera.
- Future-data perturbations must leave onset features unchanged. Histories cannot
  cross periods, identity discontinuities or control episodes.
- Preserve all negative results and both radii. Selected clips cannot estimate
  population success rates. No new numerical success threshold is retrofitted here.

For a pre-specified loss L and M held-out matches, the primary incremental quantity
would be

\[
\Delta L=M^{-1}\sum_m(L_{\mathrm{geometry},m}-L_{\mathrm{history},m}).
\]

Also report the current-topology versus history difference. Match and within-match
block uncertainty are distinct; players from the same frame move together in any
block resampling. Three matches cannot establish broad professional generality.

## 4. Decision after measurement and review

If reliable labels or continuous histories are unavailable, stop at descriptive
network diagnostics. If history adds no stable held-out information, retain that
negative result rather than tune radius until it wins. If it adds information,
replicate the same protocol separately before considering opportunity value.

The conclusion would concern prediction of observed behaviour, not best-pass
quality, football intelligence, private intentions or counterfactual benefits.

## 5. Not done in this release

No fitting, parameter expansion, resampling, new data ingestion or reassessment of
frozen gates. No PFF coordinates, case readings, private paths, personal practice or
review records are published. No automatic opinion is entered. The uncommitted
local support-window prototype is not included in the public release.

## 6. Reading route

Public overview -> radius and clearance -> bridge scope -> recorded-pass
counterexamples -> historical duration -> incremental validation -> future value.
Each map node provides parallel Chinese/English definitions and evidence limits.
