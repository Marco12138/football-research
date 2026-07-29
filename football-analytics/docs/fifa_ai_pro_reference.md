# FIFA Football AI Pro: Public Reference and Project Implications

## What FIFA has publicly confirmed

FIFA describes Football AI Pro as a generative AI knowledge assistant for the
48 teams at the 2026 World Cup. Public material says it combines structured
match data, including event and tracking data, with the FIFA Football Language,
video, and other sources to support pre- and post-match analysis.

FIFA also states that 16 optical tracking cameras in each tournament stadium
produce more than 150 million tracking data points per match. Those observations
support 3D recreation and are incorporated into Football AI Pro. This is a much
richer identity and motion source than public StatsBomb 360 event snapshots.

Separately, FIFA's 2026 Power Rankings use Enhanced Football Intelligence data
to report player scores in attacking, creativity, and defending; goalkeepers
are assessed in possession and goal defending. FIFA's public launch article
does not disclose the formulas, feature weights, calibration data, or validation
protocols behind those scores.

The FIFA Technical Study Group combines these data products with review by
football experts, analysts, data engineers, and data scientists. This supports
a human-in-the-loop research design, but does not make any single public
heuristic model equivalent to FIFA's internal system.

## What this project can responsibly adopt

1. **Identity provenance**
   Player names are displayed only when the source contains a stable identity
   mapping. Continuous tracking CSV provides `player_id` and `player_name`.
   Public StatsBomb 360 does not identify ordinary freeze-frame players, so only
   the event actor can be named from the linked event.

2. **Multiple evidence layers**
   Events, positions, scalar spatial influence, and motion vectors remain
   separate layers. The interface may overlay them, but the API retains their
   different meanings and availability.

3. **Football language and expert review**
   Human reviewers can save tactical assessments tied to an immutable revision,
   frame or interval, and exact model parameters. A future taxonomy can align
   these notes with stable football concepts before any learned model is added.

4. **Category-level reporting without hidden imitation**
   Future outputs may group evidence into attacking, creativity, defending, and
   goalkeeper categories. They must not reproduce or claim compatibility with
   FIFA Power Rankings unless FIFA publishes sufficient methodology and the
   project performs independent calibration.

5. **Performance architecture proportional to evidence**
   The platform uses a lightweight manifest and chunked position/field payloads.
   It does not imitate a full 150-million-point match pipeline using a six-frame
   sample.

## Public sources

- [FIFA: World Cup 2026 innovation and Football AI Pro](https://inside.fifa.com/innovation/news/offside-decisions-referee-body-cams-innovation-world-cup-2026)
- [FIFA: Power Rankings launch](https://inside.fifa.com/innovation/media-releases/power-rankings-aramco-world-cup-2026)
- [FIFA: 2026 Technical Study Group](https://football-technology.fifa.com/talent-development/technical-study-group/media-releases/technical-study-group-fifa-world-cup-2026)

Last reviewed: 2026-07-30.
