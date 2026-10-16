/** Display-only pose settings; never used by the analysis or prediction API. */
export const PRESENTATION = Object.freeze({
  version: 'player-presentation-v2', eyeHeight: 1.70, horizontalFov: 90,
  stopSpeed: .25, maximumDisplaySpeed: 12, strideLength: 2.6,
});

/** Accumulate only valid, past native displacements for a reproducible gait phase. */
export function gaitDistances(frames, interval) {
  const result = [], totals = new Map(), headings = new Map();
  frames.forEach((frame, index) => {
    const previous = frames[index - 1], dt = previous ? frame.timestamp - previous.timestamp : 0;
    const old = new Map((previous?.players || []).map(p => [p.id, p]));
    const entries = {};
    for (const p of frame.players) {
      const q = old.get(p.id), distance = q ? Math.hypot(p.x - q.x, p.y - q.y) : 0;
      const continuous = !!q && frame.period === previous.period && dt > 0 && dt <= 2 * interval + 1e-7
        && p.position_source === q.position_source && Number.isFinite(distance)
        && distance / dt <= PRESENTATION.maximumDisplaySpeed;
      const total = continuous ? (totals.get(p.id) || 0) + distance : 0;
      const motion=frame.motion?.[p.id],moving=motion?.every(Number.isFinite)&&Math.hypot(...motion)>PRESENTATION.stopSpeed;
      const heading=moving?Math.atan2(motion[0],motion[1]):continuous?(headings.get(p.id)??null):null;
      headings.set(p.id,heading);totals.set(p.id, total); entries[p.id] = {distance: total, continuous,heading};
    }
    for (const id of totals.keys()) if (!entries[id]) {totals.delete(id);headings.delete(id);}
    result.push(entries);
  });
  return result;
}

/** Procedural joint angles, not measured body pose. No root translation is returned. */
export function runningPose(speed, distance, continuous) {
  const active = continuous && Number.isFinite(speed) && speed > PRESENTATION.stopSpeed;
  const pace = active ? Math.min(1, speed / 7) : 0;
  const phase = active && Number.isFinite(distance) ? distance / PRESENTATION.strideLength * Math.PI * 2 : 0;
  const amplitude = pace * .68;
  return {
    active, lean: pace * .10, bounce: active ? .018 * pace * (1 - Math.cos(phase * 2)) : 0,
    legs: [0, Math.PI].map(offset => ({
      hip: -Math.sin(phase + offset) * amplitude,
      knee: active ? .10 + pace * .95 * Math.max(0, -Math.sin(phase + offset)) : .035,
      ankle: active ? .08 * Math.sin(phase + offset) : -.035,
    })),
    arms: [0, Math.PI].map(offset => ({
      shoulder: Math.sin(phase + offset) * amplitude * .68,
      elbow: -.18 - pace * .8,
    })),
  };
}
