const root = document.getElementById("analysis-root");
const analysisId = root.dataset.analysisId;
const message = document.getElementById("analysis-message");
const animationState = {
  manifest: null,
  chunkCache: new Map(),
  inFlight: new Map(),
  chunkIndex: 0,
  frameIndex: 0,
  playing: false,
  timer: null,
  clipStart: null,
  clipEnd: null,
  lastFailedChunk: null,
};

async function loadAnalysis() {
  try {
    const status = await apiFetch(`/api/football/analyses/${analysisId}`);
    document.getElementById("task-status").innerHTML =
      `<span>Status: ${statusPill(status.status)}</span><span>Revision: ${status.revision}</span>`;
    if (status.status === "failed") {
      message.textContent = status.error || "Analysis failed.";
      return;
    }
    if (status.status !== "completed") {
      message.textContent = "Analysis is running. This page will refresh automatically.";
      window.setTimeout(loadAnalysis, 1200);
      return;
    }
    const result = await apiFetch(`/api/football/analyses/${analysisId}/results`);
    renderResult(result);
    await loadAnimationManifest();
  } catch (error) {
    message.textContent = error.message;
  }
}

function renderResult(result) {
  message.textContent = "";
  const match = result.match;
  document.getElementById("match-title").textContent = result.provenance?.historical_proxy
    ? `World Cup 2022 — Historical Proxy: ${match.home_team} vs ${match.away_team}`
    : `${match.home_team} vs ${match.away_team}`;
  document.getElementById("match-meta").textContent =
    `${match.match_date || "Date unavailable"} · ${result.segment.label} · Revision ${result.revision}`;
  const provenance = result.provenance || {};
  document.getElementById("historical-proxy-banner").hidden =
    !provenance.historical_proxy;
  document.getElementById("provenance-grid").innerHTML = [
    ["Provider", provenance.provider || result.data_source || "Unavailable"],
    ["Competition", provenance.competition || match.competition || "Unavailable"],
    ["Season", provenance.season || match.season || "Unavailable"],
    ["Data level", provenance.data_level || "Unavailable"],
    ["License / terms", provenance.license_or_terms || "Unavailable"],
    ["Distribution", provenance.public_distribution_allowed ? "Allowed by declaration" : "Private / not declared"],
  ].map(([label, value]) =>
    `<div class="definition"><span>${label}</span><strong>${value}</strong></div>`,
  ).join("");
  document.getElementById("model-link").hidden = !result.capabilities?.events;
  const providerEventCount = result.data_quality?.dynamic_event_rows
    || (!result.capabilities?.events
      ? result.data_quality?.native_event_rows
      : null);
  const providerEventLabel = result.data_quality?.dynamic_event_rows
    ? "Dynamic events"
    : "Native event rows";
  const standardEventsAvailable = Boolean(result.capabilities?.events);
  const continuousTracking = Boolean(result.capabilities?.continuous_tracking);
  const metricItems = [
    [
      providerEventCount ? providerEventLabel : "Events",
      providerEventCount || result.metrics.event_count,
    ],
    ["Passes", standardEventsAvailable ? result.metrics.pass_count : "Unavailable"],
    ["Completed", standardEventsAvailable ? result.metrics.completed_pass_count : "Unavailable"],
    ["Shots", standardEventsAvailable ? result.metrics.shot_count : "Unavailable"],
    [
      continuousTracking ? "Tracking frames" : "360 frames used",
      result.interaction_field.frame_count_used ?? "Unavailable",
    ],
  ];
  document.getElementById("metric-band").innerHTML = metricItems
    .map(([label, value]) => `<div class="metric"><span>${label}</span><strong>${value}</strong></div>`)
    .join("");

  document.getElementById("team-metrics").innerHTML = result.metrics.teams
    .map((team) => `<tr><td>${team.team}</td><td>${standardEventsAvailable ? team.passes : "Unavailable"}</td><td>${standardEventsAvailable ? team.completed_passes : "Unavailable"}</td><td>${standardEventsAvailable ? formatRate(team.pass_completion_rate) : "Unavailable"}</td><td>${standardEventsAvailable ? team.shots : "Unavailable"}</td><td>${standardEventsAvailable ? team.goals : "Unavailable"}</td><td>${standardEventsAvailable ? team.touch_proxy_events : "Unavailable"}</td></tr>`)
    .join("");

  document.getElementById("visual-section").hidden = !result.visualizations.length;
  document.getElementById("visual-grid").innerHTML = result.visualizations
    .map((chart, index) => `<article class="visual-item ${index === result.visualizations.length - 1 ? "wide" : ""}">
      <h3>${chart.title}</h3>
      <p>${chart.description}</p>
      <img src="${chart.url}" alt="${chart.title}">
    </article>`)
    .join("");
  document.getElementById("summary-list").innerHTML = result.summary.map((item) => `<li>${item}</li>`).join("");
  document.getElementById("limitations-list").innerHTML = result.limitations.map((item) => `<li>${item}</li>`).join("");

  const field = result.interaction_field;
  const params = field.parameters || {};
  const definitions = [
    [
      "Availability",
      field.available
        ? "Aggregate available"
        : field.frame_by_frame_available
          ? "Frame-by-frame available"
          : "Unavailable",
    ],
    ["Grid", params.grid_x ? `${params.grid_x} × ${params.grid_y}` : "Unavailable"],
    ["Influence radius", params.influence_radius ?? "Unavailable"],
    ["Frames", field.frame_count_used ?? "Unavailable"],
    ["Home advantage area", field.summary ? formatRate(field.summary.home_advantage_area_rate) : "Unavailable"],
    ["Away advantage area", field.summary ? formatRate(field.summary.away_advantage_area_rate) : "Unavailable"],
    ["Speed observations", field.data_support?.speed_observations ?? 0],
    ["Direction observations", field.data_support?.direction_observations ?? 0],
  ];
  document.getElementById("field-summary").innerHTML = definitions
    .map(([label, value]) => `<div class="definition"><span>${label}</span><strong>${value}</strong></div>`)
    .join("");
}

async function loadAnimationManifest() {
  stopPlayback();
  animationState.manifest = null;
  animationState.chunkCache.clear();
  animationState.inFlight.clear();
  animationState.chunkIndex = 0;
  animationState.frameIndex = 0;
  animationState.clipStart = null;
  animationState.clipEnd = null;
  const animationMessage = document.getElementById("animation-message");
  const retry = document.getElementById("retry-animation");
  retry.hidden = true;
  setAnimationControlsDisabled(true);
  try {
    animationMessage.textContent = "Loading animation manifest…";
    const manifest = await apiFetch(
      `/api/football/analyses/${analysisId}/animation/manifest`,
    );
    if (!manifest.total_frames || !manifest.chunks?.length) {
      throw new Error("Animation has no usable frames.");
    }
    animationState.manifest = manifest;
    configureCapabilities(manifest);
    document.getElementById("frame-timeline").max = String(manifest.total_frames - 1);
    document.getElementById("frame-timeline").value = "0";
    document.getElementById("home-team-label").textContent = manifest.teams.home;
    document.getElementById("away-team-label").textContent = manifest.teams.away;
    document.getElementById("data-mode-badge").textContent =
      manifest.data_mode === "continuous_tracking"
        ? "Continuous tracking"
        : "Event snapshots";
    document.getElementById("fps-badge").textContent =
      manifest.estimated_fps
        ? `${manifest.estimated_fps} fps estimated`
        : "Frame rate not applicable";
    const smoothing = manifest.model_parameters?.kinematics?.position_smoothing;
    document.getElementById("smoothing-badge").textContent =
      smoothing ? `Smoothing: ${smoothing}` : "Speed smoothing unavailable";
    await selectChunk(0, 0);
    setAnimationControlsDisabled(false);
    animationMessage.textContent =
      `${manifest.total_frames} frames available in ${manifest.chunks.length} chunks.`;
    prefetchChunk(1);
    await loadFeedback();
  } catch (error) {
    animationMessage.textContent = error.message;
    retry.hidden = false;
    setAnimationControlsDisabled(true);
  }
}

function configureCapabilities(manifest) {
  const capabilities = manifest.capabilities || {};
  const display = document.getElementById("display-mode");
  for (const option of display.options) {
    if (["vector", "scalar_vector"].includes(option.value)) {
      option.disabled = !capabilities.vector_field;
    }
  }
  if (!capabilities.vector_field && ["vector", "scalar_vector"].includes(display.value)) {
    display.value = capabilities.scalar_field ? "scalar" : "positions";
  }
  document.getElementById("layer-vector").disabled = !capabilities.vector_field;
  document.getElementById("layer-vector").title = capabilities.vector_field
    ? ""
    : unsupportedReason(manifest, "vector_field");
  document.getElementById("layer-trails").disabled = !capabilities.trails;
  document.getElementById("layer-labels").disabled = !capabilities.labels;
  const teamView = document.getElementById("team-view");
  for (const option of teamView.options) {
    if (["home", "away"].includes(option.value)) {
      option.disabled = !capabilities.team_fields;
    }
  }
  if (!capabilities.team_fields) teamView.value = "difference";
}

function unsupportedReason(manifest, feature) {
  const row = manifest.quality?.unsupported?.find((item) => item.feature === feature);
  if (row) return row.reason;
  if (feature === "vector_field") {
    return manifest.data_mode === "event_snapshot"
      ? "Event snapshots have no continuous velocity observations."
      : "Tracking quality does not support reliable velocity aggregation.";
  }
  return "Current data does not support this layer.";
}

async function fetchChunk(index, force = false, silent = false) {
  const manifest = animationState.manifest;
  if (!manifest || index < 0 || index >= manifest.chunks.length) {
    throw new Error("Animation chunk index is outside the manifest.");
  }
  const descriptor = manifest.chunks[index];
  if (!force && animationState.chunkCache.has(descriptor.chunk_id)) {
    return animationState.chunkCache.get(descriptor.chunk_id);
  }
  if (!force && animationState.inFlight.has(descriptor.chunk_id)) {
    return animationState.inFlight.get(descriptor.chunk_id);
  }
  const animationMessage = document.getElementById("animation-message");
  if (!silent) animationMessage.textContent = `Loading chunk ${index + 1} / ${manifest.chunks.length}…`;
  const request = apiFetch(descriptor.url)
    .then((payload) => {
      animationState.chunkCache.set(descriptor.chunk_id, payload);
      trimChunkCache();
      animationState.lastFailedChunk = null;
      document.getElementById("retry-animation").hidden = true;
      return payload;
    })
    .catch((error) => {
      animationState.lastFailedChunk = index;
      if (!silent) {
        animationMessage.textContent = `Chunk failed: ${error.message}`;
        document.getElementById("retry-animation").hidden = false;
      }
      throw error;
    })
    .finally(() => animationState.inFlight.delete(descriptor.chunk_id));
  animationState.inFlight.set(descriptor.chunk_id, request);
  return request;
}

function trimChunkCache() {
  const manifest = animationState.manifest;
  if (!manifest) return;
  while (animationState.chunkCache.size > 3) {
    const candidates = [...animationState.chunkCache.keys()];
    const currentId = manifest.chunks[animationState.chunkIndex]?.chunk_id;
    const removable = candidates.find((id) => id !== currentId);
    if (!removable) break;
    animationState.chunkCache.delete(removable);
  }
}

function prefetchChunk(index) {
  if (!animationState.manifest || index >= animationState.manifest.chunks.length) return;
  fetchChunk(index, false, true).catch(() => {});
}

async function selectChunk(chunkIndex, frameIndex) {
  const payload = await fetchChunk(chunkIndex);
  animationState.chunkIndex = chunkIndex;
  animationState.frameIndex = Math.max(
    0,
    Math.min(payload.frames.length - 1, frameIndex),
  );
  renderAnimationFrame();
  prefetchChunk(chunkIndex + 1);
}

function currentChunk() {
  const manifest = animationState.manifest;
  if (!manifest) return null;
  const descriptor = manifest.chunks[animationState.chunkIndex];
  return animationState.chunkCache.get(descriptor.chunk_id) || null;
}

function currentFrame() {
  return currentChunk()?.frames[animationState.frameIndex] || null;
}

function globalFrameIndex() {
  const manifest = animationState.manifest;
  if (!manifest) return 0;
  const before = manifest.chunks
    .slice(0, animationState.chunkIndex)
    .reduce((sum, chunk) => sum + chunk.frame_count, 0);
  return before + animationState.frameIndex;
}

async function goToGlobalFrame(index) {
  const manifest = animationState.manifest;
  if (!manifest) return;
  const bounded = Math.max(0, Math.min(manifest.total_frames - 1, index));
  let remaining = bounded;
  for (let chunkIndex = 0; chunkIndex < manifest.chunks.length; chunkIndex += 1) {
    const count = manifest.chunks[chunkIndex].frame_count;
    if (remaining < count) {
      await selectChunk(chunkIndex, remaining);
      return;
    }
    remaining -= count;
  }
}

async function changeFrame(delta) {
  const chunk = currentChunk();
  const manifest = animationState.manifest;
  if (!chunk || !manifest) return;
  const target = animationState.frameIndex + delta;
  if (target >= 0 && target < chunk.frames.length) {
    animationState.frameIndex = target;
    renderAnimationFrame();
    return;
  }
  if (delta > 0 && animationState.chunkIndex < manifest.chunks.length - 1) {
    await selectChunk(animationState.chunkIndex + 1, 0);
  } else if (delta < 0 && animationState.chunkIndex > 0) {
    const previous = await fetchChunk(animationState.chunkIndex - 1);
    await selectChunk(animationState.chunkIndex - 1, previous.frames.length - 1);
  }
}

async function jumpToTime(seconds) {
  const manifest = animationState.manifest;
  if (!manifest || !Number.isFinite(seconds)) return;
  let chunkIndex = manifest.chunks.findIndex(
    (chunk) => seconds >= chunk.start_time && seconds <= chunk.end_time,
  );
  if (chunkIndex < 0) {
    chunkIndex = seconds < manifest.start_time ? 0 : manifest.chunks.length - 1;
  }
  const chunk = await fetchChunk(chunkIndex);
  let nearest = 0;
  let distance = Number.POSITIVE_INFINITY;
  chunk.frames.forEach((frame, index) => {
    const candidate = Math.abs(Number(frame.timestamp) - seconds);
    if (candidate < distance) {
      distance = candidate;
      nearest = index;
    }
  });
  await selectChunk(chunkIndex, nearest);
}

function renderAnimationFrame() {
  const manifest = animationState.manifest;
  const frame = currentFrame();
  if (!manifest || !frame) return;
  const canvas = document.getElementById("interaction-animation");
  const context = canvas.getContext("2d");
  drawPitchBackground(context, canvas.width, canvas.height);
  const displayMode = document.getElementById("display-mode").value;
  const showScalar = ["scalar", "scalar_vector"].includes(displayMode)
    && document.getElementById("layer-scalar").checked;
  const showVector = ["vector", "scalar_vector"].includes(displayMode)
    && document.getElementById("layer-vector").checked;
  if (showScalar) drawScalarField(context, canvas, frame);
  if (document.getElementById("layer-pitch").checked) {
    drawPitchLines(context, canvas.width, canvas.height);
  }
  if (document.getElementById("layer-trails").checked) {
    drawTrails(context, canvas, frame);
  }
  drawPlayers(context, canvas, frame.players, manifest.teams);
  if (document.getElementById("layer-ball").checked && frame.ball) {
    drawBall(context, canvas, frame.ball);
  }
  if (showVector && frame.vector_field) {
    drawVectorField(context, canvas, frame.vector_field);
  }
  if (document.getElementById("layer-event").checked && frame.event) {
    drawEventMarker(context, canvas, frame);
  }

  const globalIndex = globalFrameIndex();
  document.getElementById("frame-timeline").value = String(globalIndex);
  document.getElementById("frame-clock").textContent = formatMatchClock(frame.timestamp);
  document.getElementById("frame-event").textContent = frame.event
    ? [
      frame.event.team,
      frame.event.player,
      frame.event.event_type,
      frame.event.phase ? `Phase: ${frame.event.phase}` : null,
    ].filter(Boolean).join(" · ")
    : "Tracking frame";
  document.getElementById("frame-counter").textContent =
    `Frame ${globalIndex + 1} / ${manifest.total_frames}`;
  const observationBadge = document.getElementById("observation-badge");
  observationBadge.textContent = frame.is_interpolated ? "Interpolated frame" : "Observed frame";
  observationBadge.className = `status-pill ${frame.is_interpolated ? "interpolated" : "observed"}`;
}

function drawPitchBackground(context, width, height) {
  context.clearRect(0, 0, width, height);
  context.fillStyle = "#173f2d";
  context.fillRect(0, 0, width, height);
}

function drawScalarField(context, canvas, frame) {
  const teamView = document.getElementById("team-view").value;
  const field = frame.scalar_fields?.[teamView] || frame.scalar_fields?.difference;
  if (!field?.length || !field[0]?.length) return;
  const rows = field.length;
  const columns = field[0].length;
  const offscreen = document.createElement("canvas");
  offscreen.width = columns;
  offscreen.height = rows;
  const offscreenContext = offscreen.getContext("2d");
  const image = offscreenContext.createImageData(columns, rows);
  for (let row = 0; row < rows; row += 1) {
    for (let column = 0; column < columns; column += 1) {
      const value = Number(field[row][column]) || 0;
      const offset = (row * columns + column) * 4;
      const color = scalarColor(value, teamView);
      image.data[offset] = color[0];
      image.data[offset + 1] = color[1];
      image.data[offset + 2] = color[2];
      image.data[offset + 3] = color[3];
    }
  }
  offscreenContext.putImageData(image, 0, 0);
  context.save();
  context.imageSmoothingEnabled = true;
  context.drawImage(offscreen, 0, 0, canvas.width, canvas.height);
  context.restore();
}

function scalarColor(value, teamView) {
  if (teamView === "home") {
    return [48, 132, 232, Math.round(30 + 185 * Math.max(0, Math.min(1, value)))];
  }
  if (teamView === "away") {
    return [237, 91, 91, Math.round(30 + 185 * Math.max(0, Math.min(1, value)))];
  }
  const bounded = Math.max(-1, Math.min(1, value));
  return bounded >= 0
    ? [48, 132, 232, Math.round(30 + 175 * Math.abs(bounded))]
    : [237, 91, 91, Math.round(30 + 175 * Math.abs(bounded))];
}

function drawPitchLines(context, width, height) {
  context.save();
  context.strokeStyle = "rgba(255,255,255,0.82)";
  context.lineWidth = 2;
  context.strokeRect(2, 2, width - 4, height - 4);
  context.beginPath();
  context.moveTo(width / 2, 0);
  context.lineTo(width / 2, height);
  context.stroke();
  context.beginPath();
  context.arc(width / 2, height / 2, height * 0.125, 0, Math.PI * 2);
  context.stroke();
  context.strokeRect(0, height * 0.21, width * 0.16, height * 0.58);
  context.strokeRect(width * 0.84, height * 0.21, width * 0.16, height * 0.58);
  context.restore();
}

function drawPlayers(context, canvas, players, teams) {
  const teamView = document.getElementById("team-view").value;
  const showLabels = document.getElementById("layer-labels").checked;
  const visiblePlayers = [];
  for (const player of players) {
    if (teamView === "home" && player.team_name !== teams.home) continue;
    if (teamView === "away" && player.team_name !== teams.away) continue;
    if (player.position_valid === false) continue;
    const point = toCanvasPoint(canvas, player);
    context.beginPath();
    context.arc(point.x, point.y, player.keeper ? 9 : 7, 0, Math.PI * 2);
    context.fillStyle = player.team_name === teams.home ? "#75b9ff" : "#ff8b8b";
    context.fill();
    context.lineWidth = player.actor ? 4 : 2;
    context.strokeStyle = player.actor ? "#ffd166" : "#ffffff";
    context.stroke();
    visiblePlayers.push({ player, point });
  }
  if (!showLabels) return;

  const occupied = [];
  context.font = "11px sans-serif";
  for (const { player, point } of visiblePlayers) {
    const rawPlayerId = String(player.player_id ?? "");
    const playerLabel = player.player_name
      || (!["", "None", "null", "undefined"].includes(rawPlayerId)
        ? rawPlayerId
        : null);
    if (!playerLabel) continue;
    const width = context.measureText(playerLabel).width + 8;
    const height = 16;
    const candidates = [
      { x: point.x + 10, y: point.y - 18 },
      { x: point.x + 10, y: point.y + 5 },
      { x: point.x - width - 10, y: point.y - 18 },
      { x: point.x - width - 10, y: point.y + 5 },
      { x: point.x - width / 2, y: point.y - 28 },
      { x: point.x - width / 2, y: point.y + 12 },
    ];
    const chosen = candidates.find((candidate) => {
      const rect = { ...candidate, width, height };
      const inside = rect.x >= 2 && rect.y >= 2
        && rect.x + rect.width <= canvas.width - 2
        && rect.y + rect.height <= canvas.height - 2;
      return inside && !occupied.some((other) => rectanglesOverlap(rect, other));
    }) || candidates[0];
    const rect = { ...chosen, width, height };
    occupied.push(rect);
    context.fillStyle = "rgba(17, 27, 36, 0.78)";
    context.fillRect(rect.x, rect.y, rect.width, rect.height);
    context.fillStyle = "#ffffff";
    context.fillText(playerLabel, rect.x + 4, rect.y + 12);
  }
}

function rectanglesOverlap(first, second) {
  return !(
    first.x + first.width < second.x
    || second.x + second.width < first.x
    || first.y + first.height < second.y
    || second.y + second.height < first.y
  );
}

function drawBall(context, canvas, ball) {
  if (ball.position_valid === false) return;
  const point = toCanvasPoint(canvas, ball);
  context.beginPath();
  context.arc(point.x, point.y, 4.5, 0, Math.PI * 2);
  context.fillStyle = "#ffffff";
  context.fill();
  context.strokeStyle = "#17212b";
  context.lineWidth = 1.5;
  context.stroke();
}

function drawVectorField(context, canvas, field) {
  const rows = field.u?.length || 0;
  const columns = field.u?.[0]?.length || 0;
  if (!rows || !columns) return;
  context.save();
  context.strokeStyle = "rgba(255,255,255,0.82)";
  context.fillStyle = "rgba(255,255,255,0.82)";
  context.lineWidth = 1.2;
  for (let row = 0; row < rows; row += 2) {
    for (let column = 0; column < columns; column += 2) {
      const u = Number(field.u[row][column]) || 0;
      const v = Number(field.v[row][column]) || 0;
      const magnitude = Number(field.magnitude[row][column]) || 0;
      if (magnitude < 0.05) continue;
      const startX = column / Math.max(columns - 1, 1) * canvas.width;
      const startY = row / Math.max(rows - 1, 1) * canvas.height;
      const scale = Math.min(24, 7 + magnitude * 2);
      const endX = startX + u / magnitude * scale;
      const endY = startY + v / magnitude * scale;
      drawArrow(context, startX, startY, endX, endY);
    }
  }
  context.restore();
}

function drawArrow(context, startX, startY, endX, endY) {
  const angle = Math.atan2(endY - startY, endX - startX);
  context.beginPath();
  context.moveTo(startX, startY);
  context.lineTo(endX, endY);
  context.stroke();
  context.beginPath();
  context.moveTo(endX, endY);
  context.lineTo(endX - 5 * Math.cos(angle - Math.PI / 6), endY - 5 * Math.sin(angle - Math.PI / 6));
  context.lineTo(endX - 5 * Math.cos(angle + Math.PI / 6), endY - 5 * Math.sin(angle + Math.PI / 6));
  context.closePath();
  context.fill();
}

function drawTrails(context, canvas, frame) {
  const manifest = animationState.manifest;
  if (!manifest?.capabilities?.trails) return;
  const seconds = Number(document.getElementById("trail-length").value);
  const earliest = Number(frame.timestamp) - seconds;
  const histories = new Map();
  for (const payload of animationState.chunkCache.values()) {
    for (const candidate of payload.frames) {
      if (
        candidate.period !== frame.period
        || candidate.timestamp < earliest
        || candidate.timestamp > frame.timestamp
      ) continue;
      for (const player of candidate.players) {
        if (!player.player_id || player.position_valid === false) continue;
        const key = `${player.team_name}:${player.player_id}`;
        if (!histories.has(key)) histories.set(key, []);
        histories.get(key).push(candidate.timestamp === frame.timestamp
          ? {...player, timestamp: candidate.timestamp}
          : {...player, timestamp: candidate.timestamp});
      }
    }
  }
  context.save();
  context.lineWidth = 2;
  for (const points of histories.values()) {
    points.sort((a, b) => a.timestamp - b.timestamp);
    if (points.length < 2) continue;
    context.strokeStyle = points[0].team_name === manifest.teams.home
      ? "rgba(117,185,255,0.48)"
      : "rgba(255,139,139,0.48)";
    context.beginPath();
    points.forEach((point, index) => {
      const canvasPoint = toCanvasPoint(canvas, point);
      if (index === 0) context.moveTo(canvasPoint.x, canvasPoint.y);
      else context.lineTo(canvasPoint.x, canvasPoint.y);
    });
    context.stroke();
  }
  context.restore();
}

function drawEventMarker(context, canvas, frame) {
  if (!frame.ball) return;
  const point = toCanvasPoint(canvas, frame.ball);
  context.save();
  context.strokeStyle = "#ffd166";
  context.lineWidth = 3;
  context.beginPath();
  context.arc(point.x, point.y, 13, 0, Math.PI * 2);
  context.stroke();
  context.restore();
}

function toCanvasPoint(canvas, point) {
  const grid = animationState.manifest?.grid || {pitch_length: 120, pitch_width: 80};
  return {
    x: point.x / grid.pitch_length * canvas.width,
    y: point.y / grid.pitch_width * canvas.height,
  };
}

function setAnimationControlsDisabled(disabled) {
  [
    "previous-frame", "play-pause", "next-frame", "frame-timeline",
    "playback-speed", "display-mode", "team-view", "jump-time",
    "jump-time-button", "segment-length", "set-segment", "loop-segment",
  ].forEach((id) => {
    const element = document.getElementById(id);
    if (element) element.disabled = disabled;
  });
}

function stopPlayback() {
  animationState.playing = false;
  if (animationState.timer) window.clearTimeout(animationState.timer);
  animationState.timer = null;
  const button = document.getElementById("play-pause");
  if (button) button.textContent = "Play";
}

function togglePlayback() {
  if (!animationState.manifest) return;
  animationState.playing = !animationState.playing;
  document.getElementById("play-pause").textContent =
    animationState.playing ? "Pause" : "Play";
  if (animationState.playing) scheduleNextFrame();
  else if (animationState.timer) window.clearTimeout(animationState.timer);
}

function scheduleNextFrame() {
  if (!animationState.playing) return;
  const frame = currentFrame();
  const chunk = currentChunk();
  const speed = Number(document.getElementById("playback-speed").value);
  let delay = 500 / speed;
  if (animationState.manifest.data_mode === "continuous_tracking" && frame && chunk) {
    const next = chunk.frames[animationState.frameIndex + 1];
    if (next) {
      delay = Math.max(16, Math.min(500, (next.timestamp - frame.timestamp) * 1000 / speed));
    } else {
      delay = Math.max(16, 1000 / (animationState.manifest.estimated_fps || 10) / speed);
    }
  }
  animationState.timer = window.setTimeout(async () => {
    try {
      const current = currentFrame();
      if (
        document.getElementById("loop-segment").checked
        && animationState.clipEnd !== null
        && current
        && current.timestamp >= animationState.clipEnd
      ) {
        await jumpToTime(animationState.clipStart);
      } else {
        const before = globalFrameIndex();
        await changeFrame(1);
        if (before === globalFrameIndex()) {
          if (animationState.clipStart !== null && document.getElementById("loop-segment").checked) {
            await jumpToTime(animationState.clipStart);
          } else {
            stopPlayback();
            return;
          }
        }
      }
      scheduleNextFrame();
    } catch (error) {
      stopPlayback();
      document.getElementById("animation-message").textContent = error.message;
      document.getElementById("retry-animation").hidden = false;
    }
  }, delay);
}

function setClipStart() {
  const frame = currentFrame();
  if (!frame) return;
  animationState.clipStart = Number(frame.timestamp);
  animationState.clipEnd = animationState.clipStart
    + Number(document.getElementById("segment-length").value);
  document.getElementById("clip-range").textContent =
    `Clip ${formatMatchClock(animationState.clipStart)}–${formatMatchClock(animationState.clipEnd)}`;
}

function formatMatchClock(seconds) {
  const safeSeconds = Math.max(0, Number(seconds) || 0);
  const minute = Math.floor(safeSeconds / 60);
  const second = Math.floor(safeSeconds % 60);
  const tenths = Math.floor((safeSeconds % 1) * 10);
  return `${String(minute).padStart(2, "0")}:${String(second).padStart(2, "0")}.${tenths}`;
}

document.getElementById("play-pause").addEventListener("click", togglePlayback);
document.getElementById("previous-frame").addEventListener("click", () => changeFrame(-1));
document.getElementById("next-frame").addEventListener("click", () => changeFrame(1));
document.getElementById("frame-timeline").addEventListener("input", (event) => {
  goToGlobalFrame(Number(event.target.value)).catch((error) => {
    document.getElementById("animation-message").textContent = error.message;
  });
});
document.getElementById("jump-time-button").addEventListener("click", () => {
  jumpToTime(Number(document.getElementById("jump-time").value)).catch((error) => {
    document.getElementById("animation-message").textContent = error.message;
  });
});
document.getElementById("set-segment").addEventListener("click", setClipStart);
[
  "display-mode", "team-view", "layer-labels", "layer-ball", "layer-trails",
  "layer-scalar", "layer-vector", "layer-pitch", "layer-event", "trail-length",
].forEach((id) => {
  document.getElementById(id).addEventListener("change", renderAnimationFrame);
});
document.getElementById("retry-animation").addEventListener("click", async () => {
  if (animationState.lastFailedChunk === null) {
    await loadAnimationManifest();
    return;
  }
  try {
    await fetchChunk(animationState.lastFailedChunk, true);
    await selectChunk(animationState.lastFailedChunk, 0);
  } catch (_) {
    // The visible status already contains the actionable retry error.
  }
});

document.getElementById("tracking-upload-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const uploadMessage = document.getElementById("tracking-upload-message");
  const data = new FormData(form);
  data.set(
    "interpolate_short_gaps",
    form.elements.interpolate_short_gaps.checked ? "true" : "false",
  );
  uploadMessage.textContent = "Validating tracking and building chunks…";
  try {
    const response = await apiFetch(
      `/api/football/analyses/${analysisId}/tracking`,
      {method: "POST", body: data},
    );
    uploadMessage.textContent =
      `${response.quality.total_frame_count} frames imported; ${response.quality.estimated_fps || "unknown"} fps.`;
    await loadAnimationManifest();
  } catch (error) {
    uploadMessage.textContent = error.message;
  }
});

async function loadFeedback() {
  const manifest = animationState.manifest;
  if (!manifest) return;
  try {
    const payload = await apiFetch(
      `/api/football/analyses/${analysisId}/model-feedback?revision=${manifest.revision}`,
    );
    const rows = payload.feedback || [];
    document.getElementById("feedback-count").textContent =
      `${rows.length} review${rows.length === 1 ? "" : "s"}`;
    document.getElementById("feedback-body").innerHTML = rows.length
      ? rows.map((row) => `<tr>
          <td>${escapeHtml(feedbackTargetLabel(row))}</td>
          <td>${escapeHtml(feedbackRatingLabel(row.rating))}</td>
          <td>${escapeHtml(row.notes || "—")}</td>
          <td>${escapeHtml(new Date(row.created_at).toLocaleString())}</td>
        </tr>`).join("")
      : '<tr><td colspan="4" class="muted">No reviews saved.</td></tr>';
  } catch (error) {
    document.getElementById("feedback-message").textContent = error.message;
  }
}

function feedbackTargetLabel(row) {
  if (row.start_time !== null && row.end_time !== null) {
    return `${formatMatchClock(row.start_time)}–${formatMatchClock(row.end_time)}`;
  }
  return row.frame_id ? `Frame ${row.frame_id}` : formatMatchClock(row.start_time);
}

function feedbackRatingLabel(value) {
  return {
    matches_tactical_intuition: "Matches tactical intuition",
    partially_matches: "Partially matches",
    does_not_match: "Does not match",
    insufficient_data: "Insufficient data",
  }[value] || value;
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

document.getElementById("feedback-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const frame = currentFrame();
  const manifest = animationState.manifest;
  const feedbackMessage = document.getElementById("feedback-message");
  if (!frame || !manifest) {
    feedbackMessage.textContent = "Load an animation frame before saving feedback.";
    return;
  }
  const form = event.currentTarget;
  const hasClip = animationState.clipStart !== null && animationState.clipEnd !== null;
  const payload = {
    revision: manifest.revision,
    frame_id: frame.frame_id ? String(frame.frame_id) : null,
    start_time: hasClip ? animationState.clipStart : null,
    end_time: hasClip ? animationState.clipEnd : null,
    model_parameters: manifest.model_parameters || {},
    rating: form.elements.rating.value,
    notes: form.elements.notes.value || null,
  };
  feedbackMessage.textContent = "Saving review…";
  try {
    await apiFetch(`/api/football/analyses/${analysisId}/model-feedback`, {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(payload),
    });
    form.elements.notes.value = "";
    feedbackMessage.textContent =
      "Review saved as qualitative evidence, not automatic validation.";
    await loadFeedback();
  } catch (error) {
    feedbackMessage.textContent = error.message;
  }
});

loadAnalysis();
