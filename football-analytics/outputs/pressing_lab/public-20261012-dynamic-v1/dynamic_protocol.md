# Pressing dynamics display v1: additive exploratory protocol

- Date: 2026-10-12 (Europe/London).
- Scope: the same 24 previously inspected Metrica cases. No fitting, resampling, new performance gate or default model change.
- Preserve the 2026-10-11 origin judgment and its parameters. Dynamic readings are separate retrospective geometry evaluated independently at each real timestamp, not predicted trajectories or physical flow.
- Use native 105 x 68 metre observations and stable IDs. Do not interpolate, reassign identities, reconstruct the ball, or smooth future points into a current reading.
- At time t, features use only frames at or before t. The fixed pair remains the origin carrier and origin defender; never silently rebind the pair.
- A current near-ball proxy requires the origin carrier to be the unique nearest player within 2 m and at least 0.25 m nearer than the second player. These are reused wide-pressure engineering thresholds, not observed possession truth. Otherwise suspend lane claims and keep the real replay.
- Missing coordinates, nonincreasing clocks, gaps above 0.08000001 s, or apparent ball speed above 40 m/s are unavailable for the affected reading. The last threshold is the existing playback warning, not a ball-speed quality certification. Retain failures and all frames.
- At each eligible frame repeat exactly the three static scenarios: actual, screen-up 1 m, screen-down 1 m. Other players stay fixed. No simulation of their response. Recompute candidate eligibility from that frame, without future targets.
- Retrospective keyframes: origin, observed closest fixed-pair distance, last frame strictly before the provisional action time, nearest action frame, window end. Deduplicate identical indices and combine labels. These markers are unavailable until reveal and are never origin features.
- Chunk at most 25 consecutive frames per response; no frame subsampling. Content/version hashes bind chunks to data, parameters and code; never reuse a cache after source changes.
- Public release: publish a new immutable machine-judgment bundle, generated from origin-only inputs before building dynamic checks. Do not upload private human reviews or runtime databases. Public reveal acknowledges this published record, not a new private or durable visitor submission. Public human review remains unavailable; local records continue independently.
- Verification: future-suffix mutation invariance for every frame; original origin packet unchanged; deterministic keyframes; chunk concatenation equals all frames; no claims after separation or missing ball; browser timeline/keyframe/receiver/scenario linkage and no future request before reveal; local independent test review; public read-only rejection; unchanged old playback.
- Scientific status: demonstration on previously seen cases. No accuracy, decision quality, strong/weak-side ability or causal pressing-effect claim. No confirmation gate passes because the animation looks smoother.
