# Three-season results foundation

20261020-season-continuity-v1

Completed: licensed fixtures/results and a rolling timeline. NOT completed: per-match shots, possession, passing or tactical-style validation.

|Season|Valid fixtures|W/D/L|GF/GA|Result points|League results|
|---|---|---|---|---|---|
|2023/24|34/34|28/6/0|89/24|90|306/306|
|2024/25|34/34|19/12/3|72/43|69|306/306|
|2025/26|34/34|17/8/9|68/47|59|294/306|

## Definitions
P_i = 3 I(GF_i > GA_i) + I(GF_i = GA_i). Mean = sum(z_i) / n_valid. Win% = 100 sum(I(win_i)) / n_valid. Clean-sheet% = 100 sum(I(GA_i=0)) / n_valid.
R_i = (z_i + ... + z_(i-4))/5. Requires five valid scheduled matches within one season. A separate prior-only value uses dates strictly before the selected match; same-date outcomes are excluded. No cross-season carry-over.

## Coverage and boundaries
All 102 team fixtures are retained, including every loss, draw and scoreless match. 12 ambiguous league rows are retained without score imputation.
2025/26 league reference is unavailable until the ambiguous score shorthand is resolved; the team itself has 34 explicit full-time scores. No ranking from incomplete league results.
Shots, possession, passes, crosses, xG, pressures and recoveries remain null, not zero. Annual official totals are not spread across matches. No goals-per-shot or xG efficiency can be computed.
Past-date filtering prevents using later outcomes, but the downloaded archive does not prove historical data availability. Timezone and provider revision history are unknown; no predictive claim is made.
All existing detailed analyses, league controls and counterexamples are unchanged. 2023/24 links only navigate to separately sourced StatsBomb evidence. Other seasons have no event replay.
This is a longitudinal results layer, not proof of a distinctive or stable playing style. No tests of significance, adjustment for strength, training, or private reviews.

## Source and reuse
[OpenFootball / CC0](https://github.com/openfootball/football.json/tree/e6744429ee395bc86f247348c6184bb08d4eb361). Fixed cached inputs, permission receipts and SHA256 are in sources.json and execution_freeze.json. Community-maintained, not an error-free official feed.
Official Bundesliga terms restrict automated use; no statistical pages were batch-collected. football-data.org lists a statistics add-on, but historical field coverage and entitlement are unverified. No purchase or account creation.

## Next step
Obtain a licensed three-season match-stat sample and a field-by-match coverage matrix before adding shots or possession. Never merge providers silently or overwrite frozen outputs.
