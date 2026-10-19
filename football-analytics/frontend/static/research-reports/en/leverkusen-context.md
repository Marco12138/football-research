# Schedule context and feature-level evidence v2

> English translation of a frozen historical report, not a new experiment or a change to its gate. Dates, pending reviews, and pass/fail statements describe the original run. No new validation, model fitting, or private review records are included.
> [Original Chinese report](https://football-research-neon.vercel.app/api/football/research/reports/leverkusen-context?lang=zh-CN). Source SHA-256: `c3b095aa4cd7b6ff6f47c8a253d5bcbc2556eba917878e0081e998d53d75558b`. Translation release: `2026-10-19`.

Additive exploratory research; the old model/original profile is unchanged. No tactical causality is claimed.

## Data coverage

Football-Data: 306 matches, 18 teams. StatsBomb: 34 Leverkusen event matches. Scores link in 34/34 matches.

Leverkusen shot totals agree across sources in 14/34 matches; the counts are not mixed.

## Same-source league reference

The table standardizes Leverkusen and the other 17 teams to common schedule-context cells. It is not score-state adjustment.

|Metric|Leverkusen raw|Leverkusen standardized|Other teams standardized|Difference: 95% interval|Reference coverage|
|---|---:|---:|---:|---|---:|
|Shots per match|18.0294|17.974598930481285|13.342313925538598|[2.3306731006014973, 6.80757012579387]|100.0%|
|Shots conceded per match|8.2941|8.576426024955436|13.93149428793704|[-6.894415657349359, -3.624469275222614]|100.0%|
|Shots-on-target share|39.4780|41.01273599425093|36.28935984182029|[1.872467849155429, 8.30159137870469]|100.0%|
|Goals per 100 shots|14.5188|15.016641854261563|11.74237156266748|[0.9354285284110755, 7.294159868132497]|100.0%|

## Score state and opponent-strength strata

cohort-v2: the first 22 matches define reference exposure; the last 12 are a descriptive comparison only. Differences are later minus earlier.

|Feature|Raw difference|Common-context standardized difference|95% interval|Reference coverage|Valid resamples|
|---|---:|---:|---|---:|---:|
|Forward-pass share|0.13455603362962876|1.0137887689777898|[-0.6311805387479108, 2.982986552090503]|72.8%|795/1000|
|Passes per possession chain|0.09602266157937223|-0.09743895793072355|[-1.3319544561219863, 1.2276926096504837]|70.6%|795/1000|
|Wide share of final-third entries|4.762569522923172|3.330798525813748|[-3.0371651045374186, 8.40043326168297]|70.5%|795/1000|
|High-pressure-event share|6.667346406209223|4.713548068133555|[-2.3987034722506393, 10.400375185822044]|72.4%|795/1000|
|Mean longitudinal defensive-action location|3.84350648260925|2.525954350741543|[-3.191102726640639, 6.670548725902069]|71.5%|795/1000|
|Pressure events per 100 opponent passes|1.2819383951559864|-1.9804916056009318|[-6.249295176904541, 3.09010385410152]|65.8%|795/1000|
|Shots per 100 chains|2.646854787700722|0.4978035902716833|[-4.19823318984839, 5.800186788172895]|70.6%|795/1000|
|Known xG per 100 chains|0.33065659504837885|0.5189137098805978|[-0.3551114833451801, 1.3792911811776145]|70.6%|795/1000|
|Mean xG among shots with xG|0.00165515812687074|0.021677908056919423|[-0.035037719600917734, 0.04787494035928286]|71.4%|795/1000|
|Pass completion|0.7084453330941187|0.3440831528274231|[-1.2708830523996852, 2.0994090661378895]|72.8%|795/1000|
|Shots conceded per 100 opponent chains|1.039476741419227|1.7157094029008366|[-4.136749142050058, 5.646296407075232]|68.7%|795/1000|
|xG conceded per 100 opponent chains|0.08172050875894743|0.2908459580352065|[-0.2384775326563573, 0.6664290562007077]|68.7%|795/1000|

## Clips and limitations

Twelve features have 96 display slots covering 61 distinct time slices. All candidate counts and insufficient statuses are archived.

- StatsBomb has only these 34 Leverkusen matches for the season. The 12 passing/pressure/xG features lack a full-league same-definition event reference in this report.
- The four league metrics are compared only within Football-Data, not mixed with StatsBomb shot counts.
- Prematch points rate is a strength proxy. Insufficient history is unknown, not final ranking or true latent ability.
- Standardization compares only contexts with common exposure. Low coverage cannot support extrapolation and does not constitute causal control.
- Event-before/after stratification uses cohort-v2: chain numerators and denominators share the origin state. The old v1a table is retained.
- The full league lacks eventwise score state, so league standardization cannot remove score effects.
- Cases are retrospective selections by predefined rules. A/B does not mean good/bad; no prediction accuracy is reported.
- Clips are discrete event-coordinate sequences, without synchronized video or continuous player/ball trajectories.

Sources: StatsBomb Open Data; Football-Data.co.uk. Original external CSVs remain local; only derived statistics and source hashes are published.
