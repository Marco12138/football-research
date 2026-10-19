# SkillCorner clock semantics and S1/S2 denominator audit

> English translation of a frozen historical report, not a new experiment or a change to its gate. Dates, pending reviews, and pass/fail statements describe the original run. No new validation, model fitting, or private review records are included.
> [Original Chinese report](https://football-research-neon.vercel.app/api/football/research/reports/clock-audit?lang=zh-CN). Source SHA-256: `69e01ae687d0f1b4cc974a21e166af9cec2bd1da455af8c19ec21d235645ce19`. Translation release: `2026-10-19`.

## 0. Task

A read-only audit of dynamic events, phase labels, and native-time dependencies. All previous scores are retained with appended interpretation.

## 1. Mathematical specification

\[\delta_e^{eng}=t_{track}(f_{eng})-t_{event},\quad\delta_e^{phys}=t_{track}(f_{phys})-t_{event}.\]

Both are checked against the previous audit's 0.1-second tolerance. Do not choose the smaller difference as a repair or fit an offset.

\[S/N=(V/N)(S/V),\quad G_{a\to b}^{grid}=100\left(1-\frac{\min_{\lambda\in\Lambda} RMSE_b(M_{a,\lambda})}{RMSE_b(M_{a,0.62})}\right).\]

N is all frames, V is eligible frames, and S is frames retaining the origin object. The grid envelope describes already-seen one-match-training/one-match-validation combinations; it is not an outer-fold upper bound after refitting on two matches.

## 2. Data and dependencies

Ten SkillCorner matches: 642687 raw rows and 591357 rows retained by the existing loader. Supplier smoothing and online label availability are unknown.

Audit protocol commit: `8dc1ad76489ee41d779a08bdc32e71d8e8699075`. Input/code SHA-256 hashes are in `execution_freeze.json`. Sources are not pooled; the nine reserved matches were not accessed.

Existing state inference uses frame intervals in phases_of_play, with a 2.5-metre nearest-player fallback where missing. Dynamic-event fields do not directly determine state.

## 3. Implementation and verification scope

The auditor calls the original adapters and research loader. It perturbs only dynamic-event times, frame numbers, and downstream outcomes, then compares all loaded arrays, possession provenance, and actual research-feature hashes at at most 64 predetermined origins.

Inputs and sampled features are unchanged for 10/10 matches, covering 5300 player origins. This is not exhaustive prediction verification or proof of causality in the supplier's generation algorithm.

## 4. Actual findings

All figures below describe data, not held-out model gains.

|Match|On-ball engagements|Engagement-start match|Physical-start-only match|Neither matches|Incomparable|Phase issues|Single-frame fallback|
|---|---:|---:|---:|---:|---:|---:|---:|
|1886347|937|612|325|0|0|1|1|
|1899585|929|641|288|0|0|1|1|
|1925299|930|630|300|0|0|1|1|
|1953632|782|482|300|0|0|1|1|
|1996435|1055|702|353|0|0|1|1|
|2006229|900|588|312|0|0|1|1|
|2011166|770|555|215|0|0|0|0|
|2013725|954|653|301|0|0|0|0|
|2015213|833|528|305|0|0|0|0|
|2017461|821|570|251|0|0|0|0|

Of 8911 events, 5961 match the engagement start, 2950 match only the physical start, 0 match neither, and 0 are incomparable.

Within-phase overlaps with different possession teams total 0 frame occurrences; shared possession-change boundaries total 1691 frame occurrences and are reported separately.

Existing one-second index endpoints have 0 duration mismatches. Transition-state row-count/time-window disagreement is 0 frames; active transitions across halves affect 2 frames; distance-based possession fallback is still used on 19130 out-of-bounds-ball frames.

Denominators, per-half detail, and horizons 0.2/0.4/1/2/3 seconds are in the CSV files. All time pairs cannot be treated as valid prediction samples.

![Clock semantics](https://football-research-neon.vercel.app/api/football/evaluation/clock-audit/20260922-clock-semantics-v1/figures/event_clock_semantics.png)

### S1 denominator supplement

|Match|N|V|S|S/N|V/N|S/V|
|---|---:|---:|---:|---:|---:|---:|
|sample-game-1|88200|46617|44496|50.45%|52.85%|95.45%|
|sample-game-2|86692|44579|42828|49.40%|51.42%|96.07%|
|sample-game-3|108000|59043|56805|52.60%|54.67%|96.21%|

![Off-ball denominators](https://football-research-neon.vercel.app/api/football/evaluation/clock-audit/20260922-clock-semantics-v1/figures/offball_denominators.png)

### S2 finite-grid supplement

Across six inner validation cells, the maximum already-seen best gain is 0.041319%, and the median is 0.009103%. This does not establish that the 0.5% engineering gate was necessarily unreachable.

Original S2 Metrica whole-match holdout results are retained: learned versus fixed-0.62 full correction has equal-fold gains of -0.009725%/-0.016392%/-0.021116% at 1/2/3 seconds. They were not re-estimated here.

A finite, relatively flat grid does not prove ratio equivalence or independent efficacy of the goal-side term. Older single-factor numbers are not combined into a current ablation conclusion.

## 5. What this iteration did not do

- This is a read-only exploratory audit of ten existing SkillCorner matches, not training or held-out prediction performance. For three Metrica matches, only old CSVs are recalculated.
- Physical activity onset and engagement-contact onset have different semantics. The smaller difference is not selected row by row; old label-agreement rates are not corrected.
- Invariance to dynamic-event perturbation verifies only this client's dependencies. Online causality of supplier phase-label generation remains unknown.
- Native-time, phase-boundary, and fallback issues are recorded, not repaired. Preprocessing, labels, prediction targets, and old models are unchanged.
- Same-object/eligible-frame rates measure rule-conditioned persistence, not marking ground truth. Losing eligibility is not equivalent to substitution or identity error.
- The six-cell inner envelope covers only seen train/validation pairs and a finite grid, not outer refitting or the continuous parameter space.
- The 90 primary cases contain 85 single-candidate and 5 multiple-candidate cases. The old 60 are not pooled; validity rates are not computed without human judgments.
- S3/S4, P3/P5, and the nine-match reserve were not run. Neither model defaults nor engineering/scientific gates were changed.

## 6. Next steps

Establish a common event-semantics contract and same-sample scope of phase/time anomalies before separately freezing S4. Completing an audit does not automatically authorize fitting. Ninety primary judgments and 30 repeats await genuine supervisors and a qualified storage gateway.

## Sources

- [Official SkillCorner open-data repository](https://github.com/SkillCorner/opendata)
- [Dynamic Events field specification, pages 27-28](https://26560301.fs1.hubspotusercontent-eu1.net/hubfs/26560301/Guides/Dynamic%20Events/20250216%20-%20Dynamic%20Events%20CSV%20Specifications.pdf)
- [Phases of Play field specification, page 6](https://26560301.fs1.hubspotusercontent-eu1.net/hubfs/26560301/Guides/Phases%20of%20Play/20250216%20-%20Phases%20of%20Play%20CSV%20Specifications.pdf)

Supplier documentation explains distinct fields; current online documentation is not assumed to fit every raw-file version automatically.
