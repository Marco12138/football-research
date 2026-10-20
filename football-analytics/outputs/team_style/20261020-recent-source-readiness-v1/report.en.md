# Recent Bundesliga source readiness

20261020-recent-source-readiness-v1

Audit complete; cross-season validation BLOCKED. No new style result or model fit.

Scope: four most recent completed seasons, 2022/23–2025/26; 2022/23 starts slightly before the rolling four-year boundary. Incomplete 2026/27 and historical 2015/16 are excluded.

One existing full event season; ZERO new admitted event seasons and ZERO admitted external rating feeds. No team-history substitution for distinctive style.

## IMPECT Open Data

306 games, 18 teams, 34 each; the public catalog contains only this baseline season.

Restricted research terms; attribution required, no raw redistribution or commercial use.

Catalog version V3; retrospective calculation dates do not establish prematch rating availability.

[Official source](https://github.com/ImpectAPI/open-data)

## IMPECT Customer API

Official SDK example lists Bundesliga 2022/23 iteration 518; no entitled catalog or 306 event files obtained. Full 2024/25 and 2025/26 coverage remains unverified.

Customer data entitlement required; the MIT SDK license does not license match data. No restricted API was called.

Current SDK supports V5, not V3. Require matched-version exports and a definition audit for both seasons.

[Official source](https://github.com/ImpectAPI/impectPy)

## StatsBomb Open Data

Bundesliga catalog still has 2015/16 and 2023/24 only. Of the recent seasons, 34 Leverkusen games in 2023/24, not a 306-game league.

Official terms and attribution apply. Historical inputs stay local and old derived results remain unchanged.

A shared JSON schema does not prove identical collection definitions, Pressure/Carry annotation or xG versions.

[Official source](https://github.com/statsbomb/open-data)

## DFL / Sportec IDSSE

Authorized open set: 2 Bundesliga and 5 second-division games. No multi-gigabyte tracking download; not a complete season.

Figshare data: CC BY 4.0; the paper confirms DFL authorization.

A different provider and definition system, useful for independent methods work but not filling IMPECT season gaps.

[Official source](https://doi.org/10.6084/m9.figshare.28196177)

## FiveThirtyEight SPI

Official update cutoff: 2023-06-13, before the 2023/24 baseline. The CSV URL returned HTTP 200 news HTML, not data.

Repository data default: CC BY 4.0. Licensing does not establish current file availability.

Documentation defines spi1/spi2 as prematch ratings, but the historical file and two-season coverage are unverified.

[Official source](https://github.com/fivethirtyeight/data/tree/master/soccer-spi)

## ClubElo

Historical HTTPS probe timed out, HTTP returned 502, and /API redirected home. These path failures do not prove data absence.

Bulk research and public-derivative rights unverified; no third-party repacks or access-control bypass.

Historical publication timing, same-day result updates, timezone and revision policy remain unknown.

[Official source](https://clubelo.com/)

## IMPECT Squad Ratings

The SDK lists squad ratings, coefficients and match predictions; no historical output obtained.

Customer data and public-derivative permissions must be established separately.

Season ratings are not automatically historical prematch ratings; require as-of/version evidence. Event-derived ratings are not exogenous ability.

[Official source](https://github.com/ImpectAPI/impectPy)

## football-data.co.uk

Scores, shot totals and odds are not league event streams or ground-truth team ability.

Current terms restrict automated/product use; this run read terms only and acquired no new odds.

Opening and closing odds have different semantics; licensed use would still require timestamp verification.

[Official source](https://www.football-data.co.uk/data)

## OpenFootball

Four seasons each have 306 fixtures, 18 teams with 34 games. The first three have complete ft fields; 2025/26 has 294 explicit ft records and 12 unverified shorthand scores. Not events or external ratings.

CC0, verified LICENSE.md at the pinned commit.

Earlier-date results could support a separately registered causal proxy; none was built here and it would not be exogenous strength.

[Official source](https://github.com/openfootball/football.json)

## Next admission requirements

Request IMPECT matched-version exports: baseline 2023/24 plus a complete 2022/23, 2024/25 or 2025/26 season; 306 unique fixtures, 18 teams, 34 games each. V3/V5 cannot be silently joined. If both seasons need re-exporting, retain the V3 result and use a new batch.

Request explicit research/public-derivative rights, schema/version changes and archived prematch ratings with publication and input-cutoff timestamps. No provider was contacted, no subscription purchased, and no authentication bypassed.

Rating condition: t_input <= t_available < t_kickoff, with known timezone. A date without publication semantics is insufficient. A retrospective points proxy or season-final rank is not an external prematch rating.

## What is not concluded

No claim of stable or unique Leverkusen style, no new effect sizes, no source pooling, no selection based on new-season outcomes. Existing clips, counterexamples, failed runs and private reviews are unchanged. The search covers listed official sources, not every possible dataset. Statistical validation remains a blocked draft, not a frozen active protocol.

## Reproduction and failures

Run scripts/audit_recent_sources.py in a new destination, then --complete-catalog; scripts/build_source_readiness.py builds from hash-verified receipts and refuses overwrites. The initial IMPECT filename probe returned 404; the documented matches_743.json path succeeded in an additive receipt. Network failures and HTML redirects remain in failures.csv.
