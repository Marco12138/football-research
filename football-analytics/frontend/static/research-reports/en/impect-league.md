# Same-season, full-league event comparison

> English translation of a frozen historical report, not a new experiment or a change to its gate. Dates, pending reviews, and pass/fail statements describe the original run. No new validation, model fitting, or private review records are included.
> [Original Chinese report](https://football-research-neon.vercel.app/api/football/research/reports/impect-league?lang=zh-CN). Source SHA-256: `67cc81001f49bcc4f236b7b491d182c314f77e5fc3b7a0632a87a08f19f5903b`. Translation release: `2026-10-19`.

This iteration adds an exploratory analysis of all 18 teams using a common IMPECT definition. It is not prediction training or causal identification.

There are 306 matches, 34 per team, and 939,200 events. Each source file was verified; final scores were externally checked for 306/306 matches.

|Metric|Leverkusen raw|Other teams raw|Context-adjusted Leverkusen|Context-adjusted other teams|Difference: 95% interval|Coverage|Valid resamples|
|---|---:|---:|---:|---:|---|---:|---:|
|Forward-pass share|59.375|63.875|59.555287121657315|63.61304159258892|[-4.852710135833157, -2.9515553920526174]|75.3%|548|
|Mean pass length|14.231|17.227|14.13231224959662|17.210351706375487|[-3.3507821425191433, -2.699149011200188]|75.3%|548|
|Wide share of final-third-entry passes|54.373|50.220|53.519999528866826|50.195269244483576|[-0.385579976486809, 6.722652752347467]|70.9%|619|
|High-recovery share|21.214|15.744|21.43108964446259|14.961795911342342|[3.1944315174222746, 8.566763893613828]|75.7%|548|
|Mean recovery location|46.565|41.902|47.19300523032956|41.260829966562056|[4.062809282530333, 7.355741457215549]|75.7%|548|
|Crosses as a share of passes|2.632|3.216|2.72548137150782|3.057623913220306|[-0.7204848926932349, -0.017987823697788917]|75.3%|548|
|Supplier-defined successful-pass share|83.617|73.272|83.39701501732569|73.32892998671717|[7.639151436270892, 11.213507965754197]|75.3%|548|
|Mean shot distance|16.594|16.280|17.021352103093292|16.425595043246737|[-0.3063398722713746, 1.2934880577223309]|72.0%|591|

## Complete boundaries

- This is a new specification recomputed for 18 teams with IMPECT, not other teams appended to old StatsBomb denominators.
- All eight features are exploratory descriptions. The 95% intervals are not multiplicity-adjusted confirmation; neither team uniqueness nor tactical causality is claimed.
- Prior score, home/away, and prematch points rate address only part of context. Red cards, lineups, fixture density, and other factors are uncontrolled.
- Supplier successful passes require receiving-teammate pressure below 80. NEUTRAL is not SUCCESS; this is not StatsBomb completion rate.
- Recovery location is not defensive-line height or pressing frequency. Shot distance is not shot value or an efficiency score.
- Different suppliers for the same match are not independent-match replication. Event data cannot invent continuous runs or invisible opponents.
- Raw IMPECT data are local-research-only and are not uploaded to GitHub or the website. Public derived statistics acknowledge IMPECT.
- Earlier StatsBomb feature clips and counterexamples remain conceptual illustrations, not original IMPECT event records.

## Cross-scale research

- Team event profiles provide pre-origin action-habit priors, not the best current choice.
- In matchable games, compare event-only information against events plus observed geometry, scoring against subsequent real actions.
- Check whether directional predictions from local rules recur in more matches, retaining clips that contradict them.

No training has occurred and there is no new prediction accuracy. Full formulas, prior strata, and parameters are in the original `protocol.md`.

Data: IMPECT. https://github.com/ImpectAPI/open-data
