# Project Plan

## Current MVP

The current milestone proves that the project can legally and reproducibly load one recent elite match from StatsBomb Open Data and produce a first football visualization.

Completed scope:

1. Download and cache matches, events, lineups, and StatsBomb 360 JSON files.
2. Flatten core event fields into a pandas DataFrame.
3. Validate the target match identity.
4. Summarize event and pass counts.
5. Plot Bayer Leverkusen completed passes against Borussia Dortmund.

## Next Stage

The next stage will connect event data and StatsBomb 360 freeze frames to:

1. player-location context around passes and pressures;
2. pressure and pass-lane risk features;
3. event-moment spatial threat;
4. disturbance-style comparisons before and after key actions.

This should remain distinct from continuous tracking analysis unless true tracking data is added later.
