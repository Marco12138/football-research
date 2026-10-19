# Dynamic pressing lanes: assumptions, formulas, and modeling rationale

## 1. What is being computed?

This is not real attraction and does not directly evaluate football intelligence. It addresses three checkable geometric questions:

1. Which support lanes are near the principal defender now?
2. If that defender shifts one metre left or right, which lanes change in geometric clearance?
3. Does the receiver ordering recorded at the origin agree with the subsequently observed event choice?

The same calculation reads real Metrica tracking frame by frame to form a changing geometric display. It is dynamic visualization, not a dynamical simulation of future player responses. Origin judgments and retrospective framewise readings remain separate; the latter never overwrite the former.

## 2. Inputs, coordinates, and candidates

The pitch is 105 by 68 metres, attacking toward positive x. Ball b(t), origin carrier a(t), fixed principal defender d(t), same-team receiver candidates r_j(t), and other defenders d_i(t) retain stable real identities, without nearest-neighbor identity matching.

The receiver set is:

\[
\mathcal R(t)=\{j:\ j\ne a,\ j\text{ is on the origin carrier's team},\ 3\leq\|r_j(t)-b(t)\|\leq35\ \mathrm m\}.
\]

Only finite, in-pitch candidate coordinates are used. Out-of-bounds hypothetical positions are not clipped. Origin OLS velocity uses the preceding 0.2 seconds; missing/discontinuous history is unknown. Supplier smoothing is unknown.

## 3. Pass-lane geometry

For the ball-to-receiver segment, q_j=r_j-b. Defender projection and perpendicular distance are:

{{math:1}}

Only 0<u<1 is inside the segment. Otherwise, that defender is excluded from this version's lane-perpendicular distance, but remains in receiver-distance calculations. With interior defenders:

{{math:2}}

- Lane distance at most 1.5 metres is flagged nearby and drawn red; it does not mean certain interception.
- Receiver distance at most 2 metres flags a nearby opponent.
- With no interior opponent, lane distance is explicitly missing/not applicable. Ranking uses a capped value of 10 metres rather than inventing an actual distance.

Interpretable origin ranking:

{{math:3}}

Ties use stable IDs. This asks which receiver has larger geometric clearance conditional on passing, not pass-success probability or whether passing, carrying, or shooting is better. Forward and central displacement remain descriptive:

{{math:4}}

## 4. One-step comparison

Three hypotheses change only the principal defender's position:

{{math:5}}

Recompute c, L, R, and S; record lanes entering/leaving proximity bands and clearance changes:

{{math:6}}

This is a single-factor static sensitivity comparison, holding the ball, receivers, and other opponents fixed. Left/right mean screen up/down when attacking right, not preferred foot, body side, or team strong/weak side. The model does not predict whether the step can be completed in time or simulate others' responses; it is not tactical counterfactual benefit.

## 5. From static to dynamic

At each native time t_k, compute F_k=Geometry(positions(t_k),history<=t_k) independently. Do not interpolate player positions, clearance curves, or a supposed flow field. Only real, temporally continuous stable-ID trajectories are connected; curves break at gaps.

Dynamic receiver lanes are drawn only while the fixed origin carrier still meets the near-ball proxy:

{{math:7}}

This is instantaneous geometry, not proof of possession. If the ball leaves, another player is closer, several players contest it, or the ball is missing/jumps, lane judgments pause while raw trajectories remain visible. The ball is not snapped to feet and the carrier is not silently replaced.

Relative closing speed uses the causal historical OLS slope:

{{math:8}}

Positive means the distance is shrinking. The 12 metres/second vector-norm limit affects readings, not ranking. A time gap over 0.08 seconds or apparent ball speed over 40 metres/second makes relevant current readings unavailable. These are inherited engineering warnings, not proof that data below the limits are error-free.

## 6. Judge first, reveal later

The origin package excludes future actions and whole-clip statistics. Save judgments for the three scenarios and input/code/protocol hashes before separately requesting future frames. The public site uses machine judgments fixed before release; transient server cache is not called durable private storage, and personal opinions are not public.

Replay keyframes include the origin, retrospectively observed closest approach, provisional pre-action, action time, and clip end. The last four may use subsequent data only for retrospective navigation, never as origin inputs. Dynamic readings are labeled current-frame; the original judgment stays origin-locked.

## 7. Parameters, verification, and unanswered questions

All thresholds come from an additive exploratory protocol or existing engineering rules. No training or hit-rate-driven tuning occurred on these cases. Native data are Metrica Sports Sample Data: three repeatedly viewed matches and 24 fixed clips, with no synchronized video and unknown supplier smoothing.

Engineering checks cover future invariance; preservation of all frames in order; unique identity binding; no invented lanes during missing/separated states; dynamic recomputation not overwriting origin records; and content-hash cache invalidation after data correction.

This cannot answer preferred-foot discomfort, team strong/weak-side ability, real pressing intent, choices caused by pressing, returns on unchosen actions, or football-intelligence scores. There is no velocity/ball-flight interception model or new held-out match prediction score. First review whether lane readings describe typical pressing, then separately freeze a prediction-training protocol.

Data: [Metrica Sports Sample Data](https://github.com/metrica-sports/sample-data).
