# Coordinate updates and network-quality diagnostics

Version: coordinate-cadence-v1. Public scope: code and methodology, without unlicensed PFF match coordinates, private practice or human reviews.

## Two time intervals

$$v_{record}=\frac{\|x_t-x_{t-1}\|}{t-t_{-1}},\quad v_{update}=\frac{\|x_t-x_{previous\ update}\|}{t-t_{previous\ update}}.$$

Repeated XY adds no new position. If a provider updates every two records, using one record interval doubles the increment rate. This conditional identity does not establish a common acquisition mechanism for all held records.

Use update intervals only after at least three past cycles with equal native step counts, durations within20%of their historical median, and a matching current cycle of at most0.1seconds. Otherwise retain record-increment concerns. Decisions use current and past data only. Gaps, identity or visibility changes reset cadence. Player12m/s and ball40m/s limits screen concerns; they are not measured physical velocities. Held rows do not clear a suspect update. Two normal updates release the quality hold, without retroactively validating the original point.

## Four network-change categories

1. **Radius threshold:** teammate distance crosses15or20metres. Show both distances, without smoothing topology or claiming an infeasible pass.
2. **Visibility or identity:** detection becomes estimation, identity changes or coordinates disappear. This is not evidence of tactical movement.
3. **Data quality:** suspect jumps, time anomalies and recovery change admissible entities. Preserve source points and withhold only affected connections; suspend the graph when its centre is affected.
4. **Two-hop scope:** a lost root connection can remove downstream nodes even when a downstream edge itself has not crossed the threshold.

$$E_R(t)=\{(i,j):0<\|x_i(t)-x_j(t)\|\leq R\},\qquad R\in\{15,20\}\mathrm m.$$

Bridges are properties of the current admissible local graph only. Raw and smoothed coordinates are not independent sources. Unknown provider smoothing is not established causal input. The ball is never snapped to a player's feet.

## Reading path

Read Data and Clocks, then Passing Networks, then inspect the local coordinate diagnostics. Existing licensed public replays remain available. This iteration's PFF excerpts remain local. There is no new training, prediction, automatic review or model-validity claim.
