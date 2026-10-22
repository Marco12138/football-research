/** Fit provider coordinates without changing their scale, orientation or origin. */
export function pitchViewport(width, height, length, pitchWidth, focus = [], scope = 'full') {
  let cx = 0, cy = 0, spanX = length + 8, spanY = pitchWidth + 8;
  if (scope === 'local' && focus.length) {
    const xs = focus.map(p => p.x), ys = focus.map(p => p.y);
    cx = (Math.min(...xs) + Math.max(...xs)) / 2;
    cy = (Math.min(...ys) + Math.max(...ys)) / 2;
    spanX = Math.max(42, Math.max(...xs) - Math.min(...xs) + 22);
    spanY = Math.max(36, Math.max(...ys) - Math.min(...ys) + 22);
  }
  const top = 46, bottom = 26, side = 18;
  const scale = Math.min((width - 2 * side) / spanX, (height - top - bottom) / spanY);
  return {scale, x: x => width / 2 + (x - cx) * scale,
    y: y => top + (height - top - bottom) / 2 + (y - cy) * scale};
}

/** Draw conventional markings; dimensions are schematic, not surveyed line positions. */
export function drawPitchMarkings(ctx, view, length, width) {
  const {x: X, y: Y, scale} = view;
  const rect = (x, y, w, h) => ctx.strokeRect(X(x), Y(y), w * scale, h * scale);
  const arc = (x, y, radius, start = 0, end = 2 * Math.PI) => {
    ctx.beginPath();ctx.arc(X(x), Y(y), radius * scale, start, end);ctx.stroke();
  };
  const spot = (x, y) => {ctx.beginPath();ctx.arc(X(x), Y(y), Math.max(1.5, .12 * scale), 0, 2 * Math.PI);ctx.fill();};
  ctx.strokeStyle = '#8ca89d';ctx.fillStyle = '#8ca89d';ctx.lineWidth = 1.2;ctx.setLineDash([]);
  rect(-length / 2, -width / 2, length, width);
  ctx.beginPath();ctx.moveTo(X(0), Y(-width / 2));ctx.lineTo(X(0), Y(width / 2));ctx.stroke();
  arc(0, 0, 9.15);spot(0, 0);
  const angle = Math.acos(5.5 / 9.15);
  for (const side of [-1, 1]) {
    rect(side < 0 ? -length / 2 : length / 2 - 16.5, -20.16, 16.5, 40.32);
    rect(side < 0 ? -length / 2 : length / 2 - 5.5, -9.16, 5.5, 18.32);
    rect(side < 0 ? -length / 2 - 2 : length / 2, -3.66, 2, 7.32);
    const penaltyX = side * (length / 2 - 11);
    spot(penaltyX, 0);
    arc(penaltyX, 0, 9.15, side < 0 ? -angle : Math.PI - angle,
      side < 0 ? angle : Math.PI + angle);
  }
  arc(-length / 2, -width / 2, 1, 0, Math.PI / 2);
  arc(length / 2, -width / 2, 1, Math.PI / 2, Math.PI);
  arc(length / 2, width / 2, 1, Math.PI, 1.5 * Math.PI);
  arc(-length / 2, width / 2, 1, 1.5 * Math.PI, 2 * Math.PI);
}
