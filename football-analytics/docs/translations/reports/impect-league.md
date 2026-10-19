# Same-season, full-league event comparison

This iteration adds an exploratory analysis of all 18 teams using a common IMPECT definition. It is not prediction training or causal identification.

There are 306 matches, 34 per team, and 939,200 events. Each source file was verified; final scores were externally checked for 306/306 matches.

{{table:0}}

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
