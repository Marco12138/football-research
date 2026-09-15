/* Rendering-only transforms; no model inference or temporal interpolation. */
(function (root) {
  "use strict";
  const STYLE = Object.freeze({
    home: [33, 102, 172], away: [178, 24, 43], neutral: [245, 245, 240],
    differenceLevels: [-.75, -.5, -.25, 0, .25, .5, .75],
    positiveLevels: [.25, .5, .75], vectorLogPixels: 10, vectorReference: 5,
  });

  /** Interpolate RGB while keeping opacity constant for all finite values. */
  function scalarColor(value, mode = "difference", maximum = 1) {
    if (value === null || value === undefined || !Number.isFinite(Number(value))) return [0, 0, 0, 0];
    const v = Number(value);
    const signed = mode === "difference";
    const weight = Math.min(1, Math.max(0, signed ? Math.abs(v) : v / maximum));
    const end = mode === "away" || (signed && v < 0) ? STYLE.away : STYLE.home;
    return [...STYLE.neutral.map((c, i) => Math.round(c + weight * (end[i] - c))), 255];
  }

  /** Trace fixed-level contours on spatial grid triangles, not temporal samples. */
  function contourSegments(field, levels) {
    const segments = [];
    const rows = field.length, columns = field[0]?.length || 0;
    for (let y = 0; y < rows - 1; y++) for (let x = 0; x < columns - 1; x++) {
      const points = [[x, y], [x + 1, y], [x + 1, y + 1], [x, y + 1]];
      const values = points.map(([px, py]) => field[py]?.[px]);
      if (values.some(v => v === null || v === undefined || !Number.isFinite(Number(v)))) continue;
      for (const triangle of [[0, 1, 2], [0, 2, 3]]) for (const level of levels) {
        const hits = [];
        for (let e = 0; e < 3; e++) {
          const a = triangle[e], b = triangle[(e + 1) % 3];
          const va = Number(values[a]), vb = Number(values[b]);
          if ((va < level) === (vb < level)) continue;
          const fraction = (level - va) / (vb - va);
          hits.push(points[a].map((v, axis) => v + fraction * (points[b][axis] - v)));
        }
        if (hits.length === 2 && Math.hypot(hits[0][0] - hits[1][0], hits[0][1] - hits[1][1]) > 1e-10) {
          segments.push({level, start: hits[0], end: hits[1]});
        }
      }
    }
    return segments;
  }

  /** Paint cells without smoothing; contour spacing stays constant across frames. */
  function drawScalar(context, canvas, field, mode = "difference", maximum = 1) {
    if (!field?.length || !field[0]?.length) return false;
    const rows = field.length, columns = field[0].length;
    const tile = document.createElement("canvas");
    tile.width = columns; tile.height = rows;
    const tileContext = tile.getContext("2d");
    const image = tileContext.createImageData(columns, rows);
    for (let y = 0; y < rows; y++) for (let x = 0; x < columns; x++) {
      image.data.set(scalarColor(field[y]?.[x], mode, maximum), (y * columns + x) * 4);
    }
    tileContext.putImageData(image, 0, 0);
    context.save();
    context.imageSmoothingEnabled = false;
    context.drawImage(tile, 0, 0, canvas.width, canvas.height);
    const levels = mode === "difference" ? STYLE.differenceLevels : maximum === 1 ? STYLE.positiveLevels : [2, 4, 6, 8, 10];
    for (const segment of contourSegments(field, levels)) {
      context.beginPath();
      context.strokeStyle = segment.level === 0 ? "rgba(25,40,45,.65)" : "rgba(25,40,45,.27)";
      context.lineWidth = segment.level === 0 ? 1.2 : .7;
      context.moveTo(segment.start[0] / (columns - 1) * canvas.width, segment.start[1] / (rows - 1) * canvas.height);
      context.lineTo(segment.end[0] / (columns - 1) * canvas.width, segment.end[1] / (rows - 1) * canvas.height);
      context.stroke();
    }
    context.restore();
    return true;
  }

  /** Map vector norm to a monotone logarithmic glyph length without saturation. */
  function vectorGlyph(u, v, width = 960) {
    if (u === null || v === null || !Number.isFinite(Number(u)) || !Number.isFinite(Number(v))) return null;
    const magnitude = Math.hypot(Number(u), Number(v));
    if (magnitude < 1e-10) return null;
    const length = STYLE.vectorLogPixels * Math.log1p(magnitude) * width / 960;
    return {magnitude, length, dx: Number(u) / magnitude * length, dy: Number(v) / magnitude * length};
  }

  /** Build a color legend with safe text and a fixed, numeric domain. */
  function renderLegend(element, mode, version, teams = {}, maximum = 1) {
    if (!element) return;
    element.replaceChildren();
    const label = document.createElement("span");
    const probability = version === "v2";
    label.textContent = mode === "difference"
      ? `${teams.away || "客队"} ← 优势差（无量纲） → ${teams.home || "主队"}`
      : `${(mode === "away" ? teams.away : teams.home) || (mode === "away" ? "客队" : "主队")} · ${probability ? "模型控制概率" : maximum > 1 ? "高斯影响叠加" : "归一化影响值"}（无量纲）`;
    const scale = document.createElement("div"); scale.className = "field-color-scale";
    const limits = mode === "difference" ? [-1, 0, 1] : [0, maximum / 2, maximum];
    scale.style.background = `linear-gradient(to right, ${limits.map(v => `rgb(${scalarColor(v, mode, maximum).slice(0, 3).join(",")})`).join(",")})`;
    const ticks = document.createElement("div"); ticks.className = "field-color-ticks";
    limits.forEach(v => { const span = document.createElement("span"); span.textContent = String(v); ticks.append(span); });
    const note = document.createElement("small");
    note.textContent = `固定色域 · 等值线间隔 ${maximum > 1 ? "2" : "0.25"} · 缺失格不填值`;
    element.append(label, scale, ticks, note);
  }

  const api = {STYLE, scalarColor, contourSegments, drawScalar, vectorGlyph, renderLegend};
  root.FootballField = api;
  if (typeof module !== "undefined") module.exports = api;
})(globalThis);
