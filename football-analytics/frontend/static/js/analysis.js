const root = document.getElementById("analysis-root");
const analysisId = root.dataset.analysisId;
const message = document.getElementById("analysis-message");
let analysisResult = null;
let activeMomentCategory = "all";
let activeMomentEventId = null;
let feedbackRows = [];
let analysisViewMode = new URLSearchParams(window.location.search).get("view") === "research"
  ? "research"
  : (window.localStorage.getItem("football-analysis-view") || "coach");
const pitchControlState = {eventId: null, payload: null};
const defensiveState = {
  payload: null,
  manifest: null,
  revision: null,
  anchorFrame: null,
  chunkCache: new Map(),
  chunkOffset: 0,
  frameIndex: 0,
  playing: false,
  timer: null,
};
const trajectoryState = {payload: null, loading: false};
const alignmentState = {payload: null, loading: false};
const animationState = {
  manifest: null,
  fullManifest: null,
  fullPosition: null,
  playbackMode: "full",
  denseSegment: null,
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
      `<span>${t("analysis.statusLine", {status: statusPill(status.status)})}</span><span>${t("analysis.revisionLine", {revision: status.revision})}</span>`;
    if (status.status === "failed") {
      message.textContent = status.error || t("common.analysisFailed");
      return;
    }
    if (status.status !== "completed") {
      message.textContent = t("common.analysisRunning");
      window.setTimeout(loadAnalysis, 1200);
      return;
    }
    const result = await apiFetch(`/api/football/analyses/${analysisId}/results/summary`);
    renderResult(result);
    await Promise.all([
      loadAnimationManifest(),
      loadDefensiveInteraction(result),
      loadEventValue(result),
    ]);
  } catch (error) {
    message.textContent = error.message;
  }
}

async function loadEventValue(result) {
  const section = document.getElementById("event-value-section");
  if (!section) return;
  try {
    const payload = await apiFetch(
      `/api/football/analyses/${analysisId}/event-value?revision=${result.revision}`,
    );
    renderEventValue(payload);
  } catch (error) {
    renderEventValue({available: false, reason: error.message});
  }
}

function renderEventValue(payload) {
  const gate = document.getElementById("event-value-gate");
  const summary = document.getElementById("event-value-summary");
  const boundary = document.getElementById("event-value-boundary");
  const teamWrap = document.getElementById("event-value-team-wrap");
  const actionsWrap = document.getElementById("event-value-actions-wrap");
  if (!payload.available) {
    gate.textContent = t("xt.unavailable");
    gate.classList.remove("success");
    summary.innerHTML = `<div class="metric"><span>${t("xt.status")}</span><strong>${t("common.insufficientData")}</strong></div>`;
    boundary.textContent = payload.reason || t("xt.unavailableReason");
    teamWrap.hidden = true;
    actionsWrap.hidden = true;
    return;
  }
  const validation = payload.validation || {};
  gate.textContent = validation.gate_pass ? t("xt.passed") : t("xt.experimental");
  gate.classList.toggle("success", Boolean(validation.gate_pass));
  const mode = payload.evaluation_mode === "held_out_model"
    ? t("xt.mode.heldOut")
    : t("xt.mode.global");
  summary.innerHTML = [
    [t("xt.mode"), mode],
    [t("xt.trainingMatches"), payload.training_match_count ?? t("common.insufficientData")],
    [t("xt.actions"), payload.action_count],
    [t("xt.auc"), formatNumber(validation.mean_roc_auc, 3)],
    [t("xt.lift"), formatNumber(validation.mean_top_quartile_lift, 2)],
  ].map(([label, value]) => `<div class="metric"><span>${label}</span><strong>${value}</strong></div>`).join("");
  document.getElementById("event-value-teams").innerHTML = (payload.team_summary || [])
    .map((row) => `<tr>
      <td>${escapeHtml(row.team || t("common.teamUnknown"))}</td>
      <td>${row.actions}</td>
      <td>${formatNumber(row.total_xt_added, 3)}</td>
      <td>${formatNumber(row.positive_xt_added, 3)}</td>
      <td>${formatNumber(row.pass_xt_added, 3)}</td>
      <td>${formatNumber(row.carry_xt_added, 3)}</td>
      <td>${formatNumber(row.shot_xt_added, 3)}</td>
    </tr>`).join("");
  document.getElementById("event-value-actions").innerHTML = (payload.top_actions || [])
    .map((row) => `<tr>
      <td>${escapeHtml(row.timestamp || "-")}</td>
      <td>${escapeHtml(row.player || t("common.playerUnknown"))}</td>
      <td>${escapeHtml(eventTypeLabel(row.action_type))}</td>
      <td>${formatNumber(row.start_xt, 3)}</td>
      <td>${formatNumber(row.end_xt, 3)}</td>
      <td class="${Number(row.xt_added) >= 0 ? "value-positive" : "value-negative"}">${formatNumber(row.xt_added, 3)}</td>
    </tr>`).join("");
  teamWrap.hidden = !(payload.team_summary || []).length;
  actionsWrap.hidden = !(payload.top_actions || []).length;
  boundary.textContent = t("xt.boundary");
}

async function loadDefensiveInteraction(result) {
  const panel = document.getElementById("defensive-interaction-panel");
  if (!panel) return;
  const datasetId = result?.match?.match_id || result?.data_quality?.dataset_id;
  if (!["metrica-sample-game-1", "metrica-sample-game-2", "metrica-sample-game-3"].includes(datasetId)) {
    panel.hidden = true;
    return;
  }
  panel.hidden = false;
  defensiveState.revision = result.revision;
  await fetchDefensiveInteraction();
}

async function fetchDefensiveInteraction(anchorFrame = null) {
  document.getElementById("defensive-status").textContent = t("defense.loading");
  try {
    const anchorQuery = anchorFrame === null ? "" : `&anchor_frame=${encodeURIComponent(anchorFrame)}`;
    const manifest = await apiFetch(
      `/api/football/analyses/${analysisId}/defensive-interaction/manifest?revision=${defensiveState.revision}${anchorQuery}`,
    );
    stopDefensivePlayback();
    defensiveState.manifest = manifest;
    defensiveState.anchorFrame = anchorFrame;
    defensiveState.chunkCache = new Map();
    defensiveState.chunkOffset = 0;
    defensiveState.frameIndex = 0;
    const timeline = document.getElementById("defensive-timeline");
    timeline.max = Math.max(0, manifest.total_frames - 1);
    timeline.value = 0;
    await loadDefensiveChunk(0);
    const payload = defensiveState.payload;
    populateDefensiveAnchors(manifest);
    populateDefensivePlayers(manifest);
    document.getElementById("defensive-limitations").innerHTML =
      (manifest.limitations || []).map((item) => `<li>${escapeHtml(item)}</li>`).join("");
    document.getElementById("defensive-status").textContent =
      t("defense.ready", {frames: manifest.frame_count});
    renderDefensiveEvaluation(manifest);
    renderDefensiveFrame();
    await fetchEventAlignment(payload.anchor_event?.frame_id);
    if (document.getElementById("defensive-view-mode").value === "trajectory") {
      await fetchTrajectoryComparison();
    }
  } catch (error) {
    document.getElementById("defensive-status").textContent = error.message;
  }
}

async function loadDefensiveChunk(chunkIndex) {
  const manifest = defensiveState.manifest;
  const descriptor = manifest?.chunks?.[chunkIndex];
  if (!descriptor) return false;
  let chunk = defensiveState.chunkCache.get(descriptor.chunk_id);
  if (!chunk) {
    chunk = await apiFetch(descriptor.url);
    defensiveState.chunkCache.set(descriptor.chunk_id, chunk);
  }
  defensiveState.chunkOffset = descriptor.start_index;
  defensiveState.payload = {...manifest, frames: chunk.frames};
  return true;
}

async function fetchEventAlignment(frameId) {
  const box = document.getElementById("event-alignment-quality");
  if (!box || frameId === undefined || frameId === null) return;
  alignmentState.loading = true;
  try {
    const query = new URLSearchParams({
      revision: String(defensiveState.revision),
      frame_id: String(frameId),
    });
    const payload = await apiFetch(
      `/api/football/analyses/${analysisId}/event-alignment?${query.toString()}`,
    );
    alignmentState.payload = payload;
    const summary = payload.summary || {};
    document.getElementById("event-alignment-summary").textContent = t(
      summary.quality_gate_passed ? "alignment.summaryPassed" : "alignment.summaryFailed",
      {rate: formatPercent(summary.match_rate), matched: summary.matched_event_count || 0},
    );
    const row = payload.selected_events?.[0];
    const distance = Number(row?.minimum_actor_ball_distance);
    const offset = Number(row?.offset_seconds);
    document.getElementById("event-alignment-current").textContent = row
      ? t("alignment.current", {
          status: t(`alignment.status.${row.alignment_status || "unavailable"}`),
          distance: Number.isFinite(distance) ? distance.toFixed(2) : "--",
          offset: Number.isFinite(offset) ? offset.toFixed(2) : "--",
        })
      : t("alignment.noCurrent");
    box.hidden = false;
  } catch (error) {
    alignmentState.payload = null;
    box.hidden = false;
    document.getElementById("event-alignment-summary").textContent = error.message;
    document.getElementById("event-alignment-current").textContent = t("alignment.noCurrent");
  } finally {
    alignmentState.loading = false;
  }
}

function populateDefensiveAnchors(payload) {
  const select = document.getElementById("defensive-anchor");
  const selected = String(payload.anchor_event?.frame_id || "");
  select.innerHTML = (payload.shot_anchors || []).map((shot) => {
    const goal = shot.is_goal ? ` · ${t("defense.goalTag")}` : "";
    const player = shot.player ? ` · ${shot.player}` : "";
    return `<option value="${shot.anchor_frame}">${formatMatchClock(shot.timestamp)} · ${escapeHtml(shot.team)}${escapeHtml(player)}${goal}</option>`;
  }).join("");
  if (selected) select.value = selected;
}

function populateDefensivePlayers(payload) {
  const ids = new Map();
  for (const player of payload.player_options || []) {
    if (player.id) ids.set(player.id, player.position_group || "unknown");
  }
  for (const frame of payload.frames || []) {
    for (const row of frame.forces || []) {
      if (!ids.has(row.player_id)) ids.set(row.player_id, row.position_group);
    }
  }
  const select = document.getElementById("defensive-player");
  select.innerHTML = [...ids.entries()].map(([id, group]) =>
    `<option value="${escapeHtml(id)}">${escapeHtml(id)} · ${escapeHtml(defensiveGroupLabel(group))}</option>`,
  ).join("");
  const preferred = payload.selected_defender_id;
  if (preferred && ids.has(preferred)) select.value = preferred;
}

async function fetchTrajectoryComparison() {
  if (document.getElementById("defensive-view-mode").value !== "trajectory") return;
  const status = document.getElementById("trajectory-status");
  const anchor = document.getElementById("defensive-anchor").value;
  const entityType = document.getElementById("trajectory-entity").value;
  const player = document.getElementById("trajectory-player").value
    || document.getElementById("defensive-player").value;
  const horizon = document.getElementById("trajectory-horizon").value;
  status.textContent = t("trajectory.loading");
  trajectoryState.loading = true;
  try {
    const query = new URLSearchParams({
      revision: String(defensiveState.revision),
      anchor_frame: anchor,
      entity_type: entityType,
      horizon_seconds: horizon,
    });
    if (entityType === "player" && player) query.set("entity_id", player);
    const payload = await apiFetch(
      `/api/football/analyses/${analysisId}/trajectory-comparison?${query.toString()}`,
    );
    trajectoryState.payload = payload;
    populateTrajectoryPlayers(payload);
    renderTrajectoryCalibrationStatus(payload);
    renderDefensiveFrame();
  } catch (error) {
    trajectoryState.payload = null;
    status.textContent = error.message;
    renderDefensiveFrame();
  } finally {
    trajectoryState.loading = false;
  }
}

function populateTrajectoryPlayers(payload) {
  const select = document.getElementById("trajectory-player");
  if (!select.options.length) {
    select.innerHTML = (payload.entity_options || []).map((player) =>
      `<option value="${escapeHtml(player.id)}">${escapeHtml(player.id)} · ${escapeHtml(player.team || "")}</option>`,
    ).join("");
  }
  if (payload.entity_type === "player") select.value = payload.entity_id;
}

function renderTrajectoryCalibrationStatus(payload) {
  const status = document.getElementById("trajectory-status");
  if (!payload?.entity_type) return;
  const entity = payload.entity_type === "ball" ? t("trajectory.ball") : payload.entity_id;
  const base = t("trajectory.ready", {
    entity,
    models: Object.keys(payload.predictions || {}).length,
  });
  const causalGate = payload.causal_phase2_evaluation?.gate;
  const causal = causalGate
    ? ` ${t(causalGate.passed ? "trajectory.causalPassed" : "trajectory.causalFailed")}`
    : "";
  const model = document.getElementById("trajectory-range-model").value;
  const row = payload.empirical_ranges?.[model]?.p80;
  if (!row) {
    status.textContent = `${base}${causal}`;
    return;
  }
  const coverage = Number(row.actual_coverage || 0) * 100;
  status.textContent = `${base}${causal} ${
    row.status === "passed_empirical_80_range"
      ? t("trajectory.calibrationPassed", {coverage: coverage.toFixed(1)})
      : t("trajectory.calibrationFailed", {coverage: coverage.toFixed(1)})
  }`;
}

function renderDefensiveFrame() {
  const payload = defensiveState.payload;
  if (!payload?.frames?.length) return;
  const frame = payload.frames[defensiveState.frameIndex];
  FootballContext.renderContext(document.getElementById("defensive-model-context"), FootballContext.contextRows(analysisResult, payload, frame, "defensive"));
  const canvas = document.getElementById("defensive-interaction-canvas");
  const context = canvas.getContext("2d");
  drawPitchBackground(context, canvas.width, canvas.height);
  if (document.getElementById("defensive-layer-control").checked) {
    drawDefensiveControl(context, canvas, frame.pitch_control?.advantage);
  }
  drawPitchLines(context, canvas.width, canvas.height);
  drawDefensivePlayers(context, canvas, frame);
  const viewMode = document.getElementById("defensive-view-mode").value;
  const trajectoryMode = viewMode === "trajectory";
  const markingMode = viewMode === "marking";
  if (markingMode && document.getElementById("defensive-layer-marking").checked) {
    drawMarkingNetwork(context, canvas, frame);
  }
  if (!trajectoryMode && !markingMode && document.getElementById("defensive-layer-forces").checked) {
    drawDefensiveForces(context, canvas, frame);
  }
  if (!trajectoryMode && !markingMode && document.getElementById("defensive-layer-trajectories").checked) {
    drawDefensivePrediction(context, canvas, frame);
  }
  if (trajectoryMode) drawTrajectoryComparison(context, canvas);
  renderConfiguredDiagnostics(context, canvas, frame.prediction_comparison || null);
  const defensiveLegend = document.getElementById("defensive-color-legend");
  defensiveLegend.hidden = !document.getElementById("defensive-layer-control").checked;
  FootballField.renderLegend(defensiveLegend, "difference", null, {home: "Home", away: "Away"});
  if (frame.ball?.observed && frame.ball.location) {
    const ball = defensiveCanvasPoint(canvas, frame.ball.location);
    context.beginPath();
    context.arc(ball.x, ball.y, 5, 0, Math.PI * 2);
    context.fillStyle = "#ffffff";
    context.fill();
    context.strokeStyle = "#17212b";
    context.stroke();
  }
  document.getElementById("defensive-clock").textContent = formatMatchClock(frame.timestamp);
  document.getElementById("defensive-event").textContent = frame.event
    ? `${frame.event.type}${frame.event.subtype ? ` · ${frame.event.subtype}` : ""}`
    : t("replay.metaNoEvent");
  document.getElementById("defensive-state").textContent =
    t("defense.state", {state: defensiveStateLabel(frame.defensive_state)});
  document.getElementById("defensive-possession").textContent =
    t("defense.possession", {team: frame.possession_team || t("common.insufficientData"), source: defensiveSourceLabel(frame.possession_source)});
  const selected = selectedDefensiveForce(frame);
  document.getElementById("defensive-error").textContent = selected?.prediction_error_metres !== null
    && selected?.prediction_error_metres !== undefined
    ? t("defense.error", {metres: Number(selected.prediction_error_metres).toFixed(2)})
    : t("defense.errorUnavailable");
  document.getElementById("defensive-counter").textContent =
    `${defensiveState.chunkOffset + defensiveState.frameIndex + 1} / ${defensiveState.manifest?.total_frames || payload.frames.length}`;
  document.getElementById("defensive-timeline").value =
    defensiveState.chunkOffset + defensiveState.frameIndex;
  const markingFact = document.getElementById("defensive-marking-fact");
  markingFact.hidden = !markingMode;
  document.querySelector(".defensive-legend").hidden = markingMode || trajectoryMode;
  if (markingMode) {
    const network = frame.marking_network || {};
    markingFact.textContent = t("marking.frameFact", {
      edges: network.edge_count || 0,
      excluded: network.angle_unavailable_pair_count || 0,
    });
    renderMarkingExplanation(frame);
  } else {
    renderDefensiveExplanation(frame, selected);
  }
}

function drawMarkingNetwork(context, canvas, frame) {
  const selectedId = document.getElementById("defensive-player").value;
  const players = new Map((frame.players || []).map((player) => [player.id, player]));
  context.save();
  for (const edge of frame.marking_network?.edges || []) {
    const defender = players.get(edge.defender_id);
    const attacker = players.get(edge.attacker_id);
    if (!defender || !attacker) continue;
    const start = defensiveCanvasPoint(canvas, defender);
    const end = defensiveCanvasPoint(canvas, attacker);
    const selected = edge.defender_id === selectedId;
    context.beginPath();
    context.moveTo(start.x, start.y);
    context.lineTo(end.x, end.y);
    context.strokeStyle = selected ? "#ffd166" : "rgba(255,255,255,0.35)";
    context.lineWidth = selected ? (edge.is_primary ? 4 : 2.4) : 1.2;
    context.stroke();
  }
  context.restore();
}

function renderMarkingExplanation(frame) {
  document.getElementById("defensive-table-heading-1").textContent = t("marking.metric");
  document.getElementById("defensive-table-heading-2").textContent = t("marking.value");
  document.getElementById("defensive-table-heading-3").textContent = "";
  const selectedId = document.getElementById("defensive-player").value;
  const edges = (frame.marking_network?.edges || []).filter((edge) => edge.defender_id === selectedId);
  const primary = edges.find((edge) => edge.is_primary) || edges[0];
  const aggregate = defensiveState.payload?.marking_network || {};
  const metric = (aggregate.player_metrics || []).find((row) => row.defender_id === selectedId);
  document.getElementById("defensive-force-table").innerHTML = primary ? `
    <tr><td>${escapeHtml(t("marking.primaryTarget"))}</td><td colspan="2">${escapeHtml(primary.attacker_id)}</td></tr>
    <tr><td>${escapeHtml(t("marking.distance"))}</td><td colspan="2">${Number(primary.distance_metres).toFixed(2)} m</td></tr>
    <tr><td>${escapeHtml(t("marking.angle"))}</td><td colspan="2">${Number(primary.angle_degrees).toFixed(1)}°</td></tr>
    <tr><td>${escapeHtml(t("marking.duration"))}</td><td colspan="2">${Number(metric?.total_marking_seconds || 0).toFixed(2)} s</td></tr>
    <tr><td>${escapeHtml(t("marking.switches"))}</td><td colspan="2">${metric?.primary_target_switches || 0}</td></tr>
    <tr><td>${escapeHtml(t("marking.entropy"))}</td><td colspan="2">${Number(metric?.normalized_target_entropy || 0).toFixed(3)}</td></tr>
  ` : "";
  document.getElementById("defensive-dominant-force").textContent = primary
    ? t("marking.currentTarget", {player: primary.attacker_id})
    : t("marking.noEdge");
  document.getElementById("defensive-diagnosis").textContent = primary
    ? t("marking.diagnosis", {defender: selectedId, attacker: primary.attacker_id})
    : t("marking.noEdgeBoundary");
  document.getElementById("defensive-top-opponents").innerHTML = edges.length
    ? edges.map((edge) => `<span>${escapeHtml(edge.attacker_id)}</span>`).join("")
    : `<span>${escapeHtml(t("common.insufficientData"))}</span>`;
}

function drawTrajectoryComparison(context, canvas) {
  const payload = trajectoryState.payload;
  if (!payload?.actual?.length) return;
  const colors = {
    actual: "#24a866",
    constant_velocity: "#1f73c9",
    constant_acceleration: "#d89400",
    phase2: "#b04ad9",
    phase2_causal: "#1f8a5b",
  };
  drawTrajectoryPath(context, canvas, payload.actual, colors.actual, 4, []);
  for (const model of ["constant_velocity", "constant_acceleration", "phase2", "phase2_causal"]) {
    const path = payload.predictions?.[model];
    if (path?.length) drawTrajectoryPath(
      context,
      canvas,
      path,
      colors[model],
      3,
      model.startsWith("phase2") ? [8, 5] : [],
    );
  }
  const rangeModel = document.getElementById("trajectory-range-model").value;
  const endpoint = payload.predictions?.[rangeModel]?.at(-1);
  if (!endpoint) return;
  for (const level of [50, 80, 95]) {
    if (!document.getElementById(`trajectory-range-${level}`).checked) continue;
    const range = payload.empirical_ranges?.[rangeModel]?.[`p${level}`];
    if (!range?.radius) continue;
    const point = trajectoryCanvasPoint(canvas, endpoint);
    context.beginPath();
    context.arc(point.x, point.y, Number(range.radius) / 105 * canvas.width, 0, Math.PI * 2);
    context.fillStyle = `rgba(31, 115, 201, ${level === 50 ? 0.16 : level === 80 ? 0.10 : 0.06})`;
    context.fill();
    context.strokeStyle = range.status === "calibration_failed" ? "#b42318" : "#1f73c9";
    context.lineWidth = 1.5;
    context.setLineDash(range.status === "calibration_failed" ? [5, 4] : []);
    context.stroke();
    context.setLineDash([]);
  }
}

function drawTrajectoryPath(context, canvas, points, color, width, dash) {
  if (!points?.length) return;
  context.save();
  context.beginPath();
  points.forEach((point, index) => {
    const pixel = trajectoryCanvasPoint(canvas, point);
    if (index === 0) context.moveTo(pixel.x, pixel.y);
    else context.lineTo(pixel.x, pixel.y);
  });
  context.strokeStyle = color;
  context.lineWidth = width;
  context.setLineDash(dash);
  context.stroke();
  const endpoint = trajectoryCanvasPoint(canvas, points.at(-1));
  context.beginPath();
  context.arc(endpoint.x, endpoint.y, 5, 0, Math.PI * 2);
  context.fillStyle = color;
  context.fill();
  context.restore();
}

function trajectoryCanvasPoint(canvas, point) {
  return {
    x: Number(point.display_x) / 120 * canvas.width,
    y: Number(point.display_y) / 80 * canvas.height,
  };
}

function drawDefensiveControl(context, canvas, field) {
  FootballField.drawScalar(context, canvas, field, "difference");
}

function drawDefensivePlayers(context, canvas, frame) {
  const selectedId = document.getElementById("defensive-player").value;
  for (const player of frame.players || []) {
    const point = defensiveCanvasPoint(canvas, player);
    const selected = player.id === selectedId;
    context.beginPath();
    context.arc(point.x, point.y, selected ? 9 : 6.5, 0, Math.PI * 2);
    context.fillStyle = player.team === "Home" ? "#75b9ff" : "#ff8b8b";
    context.fill();
    context.lineWidth = selected ? 4 : 1.5;
    context.strokeStyle = selected ? "#ffd166" : "#ffffff";
    context.stroke();
    if (selected) {
      context.fillStyle = "rgba(17,27,36,0.86)";
      context.fillRect(point.x + 10, point.y - 18, context.measureText(player.name).width + 8, 17);
      context.fillStyle = "#ffffff";
      context.font = "11px sans-serif";
      context.fillText(player.name, point.x + 14, point.y - 6);
    }
  }
}

function drawDefensiveForces(context, canvas, frame) {
  const row = selectedDefensiveForce(frame);
  if (!row) return;
  const start = defensiveCanvasPoint(canvas, row.start);
  const colors = {
    ball_carrier: "#ffd166",
    threat_opponents: "#ff8b8b",
    teammate_repulsion: "#d6a3ff",
    goal_side: "#8dd3c7",
    formation_recovery: "#b3de69",
    damping: "#c7ccd1",
  };
  context.save();
  context.lineWidth = 1.5;
  for (const [name, vector] of Object.entries(row.components || {})) {
    context.strokeStyle = colors[name] || "#ffffff";
    context.fillStyle = colors[name] || "#ffffff";
    drawArrow(context, start.x, start.y, start.x + Number(vector[0]) * 12, start.y + Number(vector[1]) * 12);
  }
  context.strokeStyle = "#ffffff";
  context.fillStyle = "#ffffff";
  context.lineWidth = 3;
  drawArrow(context, start.x, start.y, start.x + Number(row.total[0]) * 12, start.y + Number(row.total[1]) * 12);
  context.restore();
}

function drawDefensivePrediction(context, canvas, frame) {
  const row = selectedDefensiveForce(frame);
  if (!row?.actual_end || !row?.model_end) return;
  const start = defensiveCanvasPoint(canvas, row.start);
  const actual = defensiveCanvasPoint(canvas, row.actual_end);
  const model = defensiveCanvasPoint(canvas, row.model_end);
  context.save();
  context.lineWidth = 3;
  context.strokeStyle = "#45d483";
  context.beginPath();
  context.moveTo(start.x, start.y);
  context.lineTo(actual.x, actual.y);
  context.stroke();
  context.setLineDash([7, 5]);
  context.strokeStyle = "#ffd166";
  context.beginPath();
  context.moveTo(start.x, start.y);
  context.lineTo(model.x, model.y);
  context.stroke();
  context.restore();
}

/** Draw only declared three-point comparisons; never infer a missing baseline. */
function renderConfiguredDiagnostics(context, canvas, payload) {
  const status = document.getElementById("configured-comparison-status");
  const bars = document.getElementById("configured-component-bars");
  bars.replaceChildren();
  const checked = FootballContext.validateComparison(payload);
  if (!checked.available) { status.textContent = checked.reason; return; }
  if (payload.analysis_id !== analysisId || payload.revision !== defensiveState.revision) {
    status.textContent = "配置化对照与当前分析或 revision 不符，未显示";
    return;
  }
  const meta = checked.metadata;
  status.textContent = `${meta.model_config_id} · ${FootballContext.comparisonLabel(meta)} · 基线：${meta.baseline_name} · ${payload.horizon_seconds} 秒 · 方形基线 / 圆形模型 / 十字真实终点`;
  context.save();
  for (const [key, color, shape] of [["baseline_end", "#154d9a", "square"], ["model_end", "#b1283c", "circle"], ["actual_end", "#116849", "cross"]]) {
    const point = payload[key];
    const x = point.x / 120 * canvas.width, y = point.y / 80 * canvas.height;
    context.strokeStyle = color; context.lineWidth = 3;
    context.beginPath();
    if (shape === "square") context.rect(x - 6, y - 6, 12, 12);
    else if (shape === "circle") context.arc(x, y, 6, 0, Math.PI * 2);
    else { context.moveTo(x - 7, y); context.lineTo(x + 7, y); context.moveTo(x, y - 7); context.lineTo(x, y + 7); }
    context.stroke();
  }
  context.restore();
  const components = payload.components || [];
  if (!components.length || !payload.component_unit || !(payload.component_scale > 0)) return;
  for (const row of components) {
    if (![row.x, row.y].every(v => typeof v === "number" && Number.isFinite(v))) continue;
    const line = document.createElement("div"); line.className = "model-component-row";
    const label = document.createElement("span"); label.textContent = `${row.name} · 模型修正量`;
    const meter = document.createElement("meter"); meter.min = 0; meter.max = payload.component_scale;
    const norm = Math.hypot(row.x, row.y); meter.value = norm;
    meter.setAttribute("aria-label", `${row.name} 模长 ${norm.toFixed(3)} ${payload.component_unit}`);
    const number = document.createElement("span");
    number.textContent = `(${row.x.toFixed(3)}, ${row.y.toFixed(3)}) ${payload.component_unit}${norm > payload.component_scale ? " · 超出条尺" : ""}`;
    line.append(label, meter, number); bars.append(line);
  }
}

function selectedDefensiveForce(frame) {
  const id = document.getElementById("defensive-player").value;
  return (frame.forces || []).find((row) => row.player_id === id) || null;
}

function renderDefensiveExplanation(frame, selected) {
  const table = document.getElementById("defensive-force-table");
  if (!table) return;
  document.getElementById("defensive-table-heading-1").textContent = t("defense.term");
  document.getElementById("defensive-table-heading-2").textContent = t("defense.vectorMagnitude");
  document.getElementById("defensive-table-heading-3").textContent = t("defense.stateCoefficient");
  if (!selected) {
    table.innerHTML = "";
    document.getElementById("defensive-diagnosis").textContent = t("common.insufficientData");
    document.getElementById("defensive-dominant-force").textContent = "--";
    document.getElementById("defensive-top-opponents").innerHTML = "";
    return;
  }
  const forceNames = defensiveState.payload?.model?.force_names || Object.keys(selected.components || {});
  const fallbackCoefficients = defensiveCoefficients(selected.position_group, frame.defensive_state, forceNames);
  const rows = forceNames.map((name, index) => {
    const vector = selected.components?.[name] || [0, 0];
    return {
      name,
      magnitude: Math.hypot(Number(vector[0]) || 0, Number(vector[1]) || 0),
      coefficient: Number.isFinite(Number(selected.coefficients?.[name]))
        ? Number(selected.coefficients[name])
        : fallbackCoefficients[index],
    };
  });
  const dominant = [...rows].sort((a, b) => b.magnitude - a.magnitude)[0];
  table.innerHTML = rows.map((row) => `
    <tr${row.name === dominant?.name ? ' class="is-dominant"' : ""}>
      <td><span class="force-swatch force-${escapeHtml(row.name)}"></span>${escapeHtml(t(`defense.force.${row.name}`))}</td>
      <td>${row.magnitude.toFixed(4)}</td>
      <td>${row.coefficient === null ? t("common.insufficientData") : signedNumber(row.coefficient, 3)}</td>
    </tr>
  `).join("");
  document.getElementById("defensive-dominant-force").textContent = dominant
    ? t("defense.dominant", {term: t(`defense.force.${dominant.name}`)})
    : "--";
  document.getElementById("defensive-diagnosis").textContent = dominant
    ? t("defense.diagnosis", {
        player: selected.player_id,
        term: t(`defense.force.${dominant.name}`),
        state: defensiveStateLabel(frame.defensive_state),
      })
    : t("common.insufficientData");
  const opponents = selected.top_opponents || [];
  document.getElementById("defensive-top-opponents").innerHTML = opponents.length
    ? opponents.map((row) => `<span>${escapeHtml(row.player_name || row.player_id || t("common.insufficientData"))}</span>`).join("")
    : `<span>${escapeHtml(t("common.insufficientData"))}</span>`;
}

function defensiveCoefficients(group, state, forceNames) {
  const fit = defensiveState.payload?.model?.primary_phase2_fit || {};
  const values = fit.state_coefficients?.[`${group}|${state}`]
    || fit.group_coefficients?.[group]
    || [];
  return forceNames.map((_, index) => Number.isFinite(Number(values[index])) ? Number(values[index]) : null);
}

function renderDefensiveEvaluation(payload) {
  const evaluation = payload.evaluation || {};
  const gate = evaluation.gate || {};
  const gateNode = document.getElementById("defensive-gate");
  gateNode.textContent = gate.gate_pass ? t("defense.gatePassed") : t("defense.gateNotPassed");
  gateNode.className = `status-pill ${gate.gate_pass ? "completed" : "queued"}`;
  const heldOut = evaluation.selected_match_held_out_metrics || [];
  const metric = (model) => heldOut.find((row) => row.model === model)?.position_rmse;
  const cross = evaluation.cross_validation_one_second_mean_rmse || {};
  const metricaCausal = evaluation.metrica_causal || {};
  const metricaCausalRmse = metricaCausal.one_second_mean_rmse || {};
  const metricaCausalLine = metricaCausal.available
    ? `<span><b>${t("defense.metricaCausal")}</b>${formatRmse(metricaCausalRmse.constant_velocity)} → ${formatRmse(metricaCausalRmse.phase2)} · ${t("defense.relativeImprovement", {rate: formatPercent(metricaCausal.relative_improvement)})}</span>`
    : "";
  const skillcorner = evaluation.skillcorner_replication || {};
  const skillRmse = skillcorner.one_second_mean_rmse || {};
  const replicationLabel = skillcorner.causal
    ? "defense.skillcornerCausalReplication"
    : "defense.skillcornerReplication";
  const replicationLine = skillcorner.available
    ? `<span><b>${t(replicationLabel, {matches: skillcorner.match_count})}</b>${formatRmse(skillRmse.constant_velocity)} → ${formatRmse(skillRmse.phase2)} · ${t("defense.signAgreement", {rate: formatPercent(skillcorner.coefficient_sign_agreement_rate)})}</span>`
    : `<span><b>${t("defense.skillcornerReplicationPending")}</b></span>`;
  document.getElementById("defensive-evaluation-summary").innerHTML = `
    <span><b>${t("defense.selectedHeldOut")}</b>${formatRmse(metric("constant_velocity"))} → ${formatRmse(metric("phase2"))}</span>
    <span><b>${t("defense.crossValidation")}</b>${formatRmse(cross.constant_velocity)} → ${formatRmse(cross.phase2)}</span>
    ${metricaCausalLine}
    ${replicationLine}
  `;
  const ablations = evaluation.ablation || [];
  const full = ablations.find((row) => row.ablation === "full_phase2")?.position_rmse;
  document.getElementById("defensive-ablation-table").innerHTML = ablations.map((row) => {
    const delta = Number.isFinite(Number(full)) ? Number(row.position_rmse) - Number(full) : null;
    return `<tr${row.ablation === "full_phase2" ? ' class="is-baseline"' : ""}>
      <td>${escapeHtml(t(`defense.ablation.${row.ablation}`))}</td>
      <td>${formatRmse(row.position_rmse)}</td>
      <td>${delta === null ? "--" : signedNumber(delta, 4)}</td>
    </tr>`;
  }).join("");
}

function signedNumber(value, digits) {
  const number = Number(value);
  if (!Number.isFinite(number)) return "--";
  return `${number >= 0 ? "+" : ""}${number.toFixed(digits)}`;
}

function formatRmse(value) {
  const number = Number(value);
  return Number.isFinite(number) ? `${number.toFixed(4)} m` : "--";
}

function formatPercent(value) {
  const number = Number(value);
  return Number.isFinite(number) ? `${(number * 100).toFixed(1)}%` : "--";
}

function defensiveCanvasPoint(canvas, point) {
  return {x: Number(point.x ?? point[0]) / 120 * canvas.width, y: Number(point.y ?? point[1]) / 80 * canvas.height};
}

function defensiveStateLabel(value) {
  return t(`defense.state.${value || "unknown"}`);
}

function defensiveSourceLabel(value) {
  return t(`defense.source.${value || "unknown"}`);
}

function defensiveGroupLabel(value) {
  return t(`defense.group.${value || "unknown"}`);
}

async function setDefensiveFrame(index) {
  const total = defensiveState.manifest?.total_frames || 0;
  if (!total) return;
  const globalIndex = Math.max(0, Math.min(total - 1, Number(index)));
  const chunkIndex = defensiveState.manifest.chunks.findIndex(
    (chunk) => globalIndex >= chunk.start_index && globalIndex <= chunk.end_index,
  );
  if (chunkIndex < 0) return;
  const descriptor = defensiveState.manifest.chunks[chunkIndex];
  if (defensiveState.chunkOffset !== descriptor.start_index) {
    await loadDefensiveChunk(chunkIndex);
  }
  defensiveState.frameIndex = globalIndex - descriptor.start_index;
  renderDefensiveFrame();
}

function stopDefensivePlayback() {
  defensiveState.playing = false;
  window.clearTimeout(defensiveState.timer);
  defensiveState.timer = null;
  document.getElementById("defensive-play").textContent = t("replay.play");
}

function scheduleDefensiveFrame() {
  if (!defensiveState.playing) return;
  const frames = defensiveState.payload?.frames || [];
  const globalIndex = defensiveState.chunkOffset + defensiveState.frameIndex;
  const total = defensiveState.manifest?.total_frames || 0;
  if (globalIndex >= total - 1) {
    stopDefensivePlayback();
    return;
  }
  const current = frames[defensiveState.frameIndex];
  const localNext = frames[defensiveState.frameIndex + 1];
  const nextChunk = defensiveState.manifest?.chunks?.find(
    (chunk) => chunk.start_index === globalIndex + 1,
  );
  const speed = Number(document.getElementById("defensive-speed").value) || 1;
  const nextTimestamp = localNext?.timestamp ?? nextChunk?.start_timestamp;
  const delay = Number.isFinite(Number(nextTimestamp))
    ? Math.max(35, (Number(nextTimestamp) - Number(current.timestamp)) * 1000 / speed)
    : 35;
  defensiveState.timer = window.setTimeout(async () => {
    await setDefensiveFrame(globalIndex + 1);
    scheduleDefensiveFrame();
  }, delay);
}

function renderResult(result) {
  analysisResult = result;
  FootballContext.renderContext(document.getElementById("analysis-context"), FootballContext.contextRows(result));
  message.textContent = "";
  const match = result.match;
  document.getElementById("match-title").textContent = result.provenance?.historical_proxy
    ? t("analysis.historicalTitle", {home: match.home_team, away: match.away_team})
    : `${match.home_team} vs ${match.away_team}`;
  document.getElementById("match-meta").textContent = t("analysis.meta", {
    date: match.match_date || t("common.dateInsufficient"),
    segment: segmentLabel(result.segment.label),
    revision: result.revision,
  });
  const provenance = result.provenance || {};
  document.getElementById("historical-proxy-banner").hidden =
    !provenance.historical_proxy;
  document.getElementById("provenance-grid").innerHTML = [
    [t("provenance.provider"), provenance.provider || result.data_source || t("common.insufficientData")],
    [t("provenance.competition"), provenance.competition || match.competition || t("common.insufficientData")],
    [t("provenance.season"), provenance.season || match.season || t("common.insufficientData")],
    [t("provenance.dataLevel"), dataLevelLabel(provenance.data_level)],
    [t("provenance.license"), provenance.license_or_terms || t("common.insufficientData")],
    [t("provenance.distribution"), provenance.public_distribution_allowed ? t("provenance.publicAllowed") : t("provenance.private")],
  ].map(([label, value]) =>
    `<div class="definition"><span>${label}</span><strong>${value}</strong></div>`,
  ).join("");
  document.getElementById("model-link").hidden = !result.capabilities?.events;
  const providerEventCount = result.data_quality?.dynamic_event_rows
    || (!result.capabilities?.events
      ? result.data_quality?.native_event_rows
      : null);
  const providerEventLabel = result.data_quality?.dynamic_event_rows
    ? t("analysis.metric.dynamicEvents")
    : t("analysis.metric.nativeEvents");
  const standardEventsAvailable = Boolean(result.capabilities?.events);
  const continuousTracking = Boolean(result.capabilities?.continuous_tracking);
  document.getElementById("event-metrics-section")?.classList.toggle(
    "coach-unavailable",
    !standardEventsAvailable,
  );
  const metricItems = [
    [
      providerEventCount ? providerEventLabel : t("analysis.metric.events"),
      providerEventCount || result.metrics.event_count,
    ],
    [t("analysis.metric.passes"), standardEventsAvailable ? result.metrics.pass_count : t("common.insufficientData")],
    [t("analysis.metric.completedPasses"), standardEventsAvailable ? result.metrics.completed_pass_count : t("common.insufficientData")],
    [t("analysis.metric.shots"), standardEventsAvailable ? result.metrics.shot_count : t("common.insufficientData")],
    [
      continuousTracking ? t("analysis.metric.trackingFrames") : t("analysis.metric.freezeFrames"),
      result.interaction_field.frame_count_used ?? t("common.insufficientData"),
    ],
  ];
  document.getElementById("metric-band").innerHTML = metricItems
    .map(([label, value]) => `<div class="metric"><span>${label}</span><strong>${value}</strong></div>`)
    .join("");

  document.getElementById("team-metrics").innerHTML = result.metrics.teams
    .map((team) => `<tr>
      <td>${escapeHtml(team.team)}</td>
      <td>${metricValue(team.passes, standardEventsAvailable)}</td>
      <td>${standardEventsAvailable ? formatRate(team.pass_completion_rate) : t("common.insufficientData")}</td>
      <td>${metricValue(team.shots, standardEventsAvailable)}</td>
      <td>${metricValue(team.goals, standardEventsAvailable)}</td>
      <td>${standardEventsAvailable ? formatNumber(team.xg, 2) : t("common.insufficientData")}</td>
      <td>${metricValue(team.progressive_passes, standardEventsAvailable)}</td>
      <td>${metricValue(team.final_third_entries, standardEventsAvailable)}</td>
      <td>${metricValue(team.turnovers_leading_to_shot, standardEventsAvailable)}</td>
    </tr>`)
    .join("");
  document.getElementById("metric-definitions").innerHTML = [
    ["xG", t("analysis.metricDef.xg")],
    [t("analysis.col.progressive"), t("analysis.metricDef.progressive")],
    [t("analysis.col.finalThird"), t("analysis.metricDef.finalThird")],
    [t("analysis.col.turnoverShots"), t("analysis.metricDef.turnover")],
  ].map(([label, value]) =>
    `<div class="metric-definition"><strong>${label}</strong>${value}</div>`,
  ).join("");
  renderKeyMoments(
    result.metrics.key_moments || [],
    result.metrics.key_moment_research_cards || [],
  );
  renderCoachDecisionCards(result);
  renderPlayerProfiles(result.metrics.player_profiles || []);

  document.getElementById("visual-section").hidden = !result.visualizations.length;
  document.getElementById("visual-grid").innerHTML = result.visualizations
    .map((chart, index) => `<article class="visual-item ${index === result.visualizations.length - 1 ? "wide" : ""}">
      <h3>${escapeHtml(chartTitleLabel(chart.title))}</h3>
      <p>${escapeHtml(chartDescriptionLabel(chart.title, chart.description))}</p>
      <img src="${chart.url}" alt="${escapeHtml(chartTitleLabel(chart.title))}">
    </article>`)
    .join("");
  document.getElementById("summary-list").innerHTML = localizedFindings(result)
    .slice(0, 5)
    .map((item) => `<li>${escapeHtml(item)}</li>`).join("");
  document.getElementById("limitations-list").innerHTML = result.limitations
    .map((item) => `<li>${escapeHtml(limitationLabel(item))}</li>`).join("");
  renderEvidenceLevel(result);

  const field = result.interaction_field;
  const params = field.parameters || {};
  const definitions = [
    [
      t("field.available"),
      field.available
        ? t("field.availableYes")
        : field.frame_by_frame_available
          ? t("field.frameByFrame")
          : t("common.insufficientData"),
    ],
    [t("field.grid"), params.grid_x ? `${params.grid_x} × ${params.grid_y}` : t("common.insufficientData")],
    [t("field.influenceRadius"), params.influence_radius ?? t("common.insufficientData")],
    [t("field.framesUsed"), field.frame_count_used ?? t("common.insufficientData")],
    [t("field.homeAdvantage"), field.summary ? formatRate(field.summary.home_advantage_area_rate) : t("common.insufficientData")],
    [t("field.awayAdvantage"), field.summary ? formatRate(field.summary.away_advantage_area_rate) : t("common.insufficientData")],
    [t("field.speedObs"), field.data_support?.speed_observations ?? 0],
    [t("field.directionObs"), field.data_support?.direction_observations ?? 0],
  ];
  document.getElementById("field-summary").innerHTML = definitions
    .map(([label, value]) => `<div class="definition"><span>${label}</span><strong>${value}</strong></div>`)
    .join("");
}

function renderCoachDecisionCards(result) {
  const container = document.getElementById("coach-decision-cards");
  if (!container) return;
  const moments = (
    result.metrics.brief_key_moments
    || result.metrics.key_moment_research_cards
    || []
  ).slice(0, 3);
  if (!moments.length) {
    container.innerHTML = `<p class="muted">${t("coach.noMoments")}</p>`;
    return;
  }
  container.innerHTML = moments.map((moment, index) => {
    const reasons = (moment.reason_labels || []).slice(0, 3)
      .map((reason) => reasonLabel(reason));
    return `<article class="coach-decision-card">
      <div class="coach-decision-card-head">
        <span class="coach-decision-rank">${String(index + 1).padStart(2, "0")}</span>
        <span class="coach-decision-time">${escapeHtml(moment.clock || formatMatchClock(moment.elapsed_seconds))}</span>
        <span class="status-pill neutral">${t("moment.ruleScore")} ${formatScore(moment.importance_score)}</span>
      </div>
      <h3>${escapeHtml(categoryLabel(moment.category_label || moment.event_type))}</h3>
      <p class="coach-decision-player">${escapeHtml(moment.team || t("common.teamUnknown"))} · ${escapeHtml(moment.player || t("common.playerUnknown"))}</p>
      <dl class="coach-decision-copy">
        <div><dt>${t("coach.observation")}</dt><dd>${escapeHtml(momentSummaryLabel(moment.summary || "", moment.reason_labels))}</dd></div>
        <div><dt>${t("coach.evidence")}</dt><dd>${escapeHtml(reasons.join("、") || eventDetailLabel(moment.detail || ""))}</dd></div>
        <div><dt>${t("coach.trainingQuestion")}</dt><dd>${escapeHtml(coachTrainingQuestion(moment))}</dd></div>
      </dl>
      <button type="button" class="primary coach-replay-button" data-event-id="${escapeHtml(moment.event_id)}">${t("coach.openReplay")}</button>
    </article>`;
  }).join("");
  container.querySelectorAll(".coach-replay-button").forEach((button) => {
    button.addEventListener("click", () => {
      const moment = moments.find((item) => item.event_id === button.dataset.eventId);
      if (!moment) return;
      playKeyMoment(moment, button);
      document.getElementById("animation-section")?.scrollIntoView({behavior: "smooth", block: "start"});
    });
  });
}

function coachTrainingQuestion(moment) {
  const codes = new Set(moment.reason_codes || []);
  if (codes.has("turnover_leading_to_shot")) return t("coach.question.transition");
  if (codes.has("goal") || codes.has("shot")) return t("coach.question.shot");
  if (codes.has("progressive_pass") || codes.has("final_third_entry")) return t("coach.question.progression");
  if (codes.has("interaction_field_change")) return t("coach.question.space");
  return t("coach.question.default");
}

function renderEvidenceLevel(result) {
  const continuousTracking = Boolean(result.capabilities?.continuous_tracking);
  const freezeFrames = Number(result.interaction_field?.frame_count_used || 0) > 0;
  const label = continuousTracking
    ? t("coach.evidenceLevel.tracking")
    : freezeFrames
      ? t("coach.evidenceLevel.freezeFrame")
      : t("coach.evidenceLevel.events");
  const evidence = document.getElementById("coach-evidence-level");
  if (evidence) evidence.querySelector("strong").textContent = label;
  const badge = document.getElementById("evidence-drawer-badge");
  if (badge) badge.textContent = label;
}

function setAnalysisView(view, {updateUrl = true, scroll = false} = {}) {
  analysisViewMode = view === "research" ? "research" : "coach";
  root.classList.toggle("analysis-mode-coach", analysisViewMode === "coach");
  root.classList.toggle("analysis-mode-research", analysisViewMode === "research");
  root.dataset.analysisView = analysisViewMode;
  document.querySelectorAll("[data-analysis-view]").forEach((button) => {
    const active = button.dataset.analysisView === analysisViewMode;
    button.classList.toggle("active", active);
    button.setAttribute("aria-pressed", active ? "true" : "false");
  });
  window.localStorage.setItem("football-analysis-view", analysisViewMode);
  if (updateUrl) {
    const url = new URL(window.location.href);
    if (analysisViewMode === "research") url.searchParams.set("view", "research");
    else url.searchParams.delete("view");
    window.history.replaceState({}, "", url);
  }
  if (scroll) root.scrollIntoView({behavior: "smooth", block: "start"});
}

function metricValue(value, available = true) {
  return available && value !== null && value !== undefined ? value : t("common.insufficientData");
}

function formatNumber(value, digits = 2) {
  return value === null || value === undefined || Number.isNaN(Number(value))
    ? t("common.insufficientData")
    : Number(value).toFixed(digits);
}

function renderKeyMoments(moments, researchCards = []) {
  renderMomentResearchCards(researchCards.length ? researchCards : moments);
  renderFullMomentIndex(moments);
}

function renderMomentResearchCards(moments) {
  const container = document.getElementById("research-cards");
  const selected = moments
    .filter((moment) => momentMatchesCategory(moment, activeMomentCategory))
    .slice(0, 5);
  if (!selected.length) {
    container.innerHTML = `<p class="muted">${t("moment.emptyCategory")}</p>`;
    return;
  }
  container.innerHTML = selected.map((moment) => {
    const reviews = reviewsForMoment(moment);
    const reasonLabels = (moment.reason_labels || []).slice(0, 4);
    const reviewLabel = reviews.length
      ? t("moment.reviewedSuffix", {rating: feedbackRatingLabel(reviews[0].rating), count: reviews.length})
      : t("moment.notReviewed");
    return `
      <article class="research-card-shell">
      <button type="button" class="research-card ${activeMomentEventId === moment.event_id ? "active" : ""}"
        data-event-id="${escapeHtml(moment.event_id)}">
        <span class="research-card-head">
          <span class="research-time">${escapeHtml(moment.clock)}</span>
          <span class="research-score"><strong>${formatScore(moment.importance_score)}</strong><small>${t("moment.ruleScore")}</small></span>
        </span>
        <span class="research-card-title">${escapeHtml(moment.category_label ? categoryLabel(moment.category_label) : eventTypeLabel(moment.event_type))}</span>
        <span class="research-card-player">${escapeHtml(moment.team || t("common.teamUnknown"))} · ${escapeHtml(moment.player || t("common.playerUnknown"))}</span>
        <span class="research-reasons">
          ${reasonLabels.map((reason) => `<i>${escapeHtml(reasonLabel(reason))}</i>`).join("")}
        </span>
        <span class="research-summary">${escapeHtml(momentSummaryLabel(moment.summary || "", moment.reason_labels))}</span>
        <span class="research-review ${reviews.length ? "reviewed" : ""}">${escapeHtml(reviewLabel)}</span>
      </button>
      ${moment.event_type === "Shot" ? `<button type="button" class="pitch-control-trigger" data-event-id="${escapeHtml(moment.event_id)}">${t("moment.renderPitchControl")}</button>` : ""}
      </article>
    `;
  }).join("");
  container.querySelectorAll(".research-card").forEach((button) => {
    button.addEventListener("click", () => {
      const moment = moments.find(
        (item) => item.event_id === button.dataset.eventId,
      );
      if (moment) playKeyMoment(moment, button);
    });
  });
  container.querySelectorAll(".pitch-control-trigger").forEach((trigger) => {
    trigger.addEventListener("click", () => {
      const moment = moments.find((item) => item.event_id === trigger.dataset.eventId);
      if (moment) openPitchControl(moment);
    });
  });
}

async function openPitchControl(moment) {
  const panel = document.getElementById("pitch-control-panel");
  pitchControlState.eventId = moment.event_id;
  panel.hidden = false;
  document.getElementById("pitch-control-status").textContent =
    t("pc.computing", {clock: moment.clock});
  panel.scrollIntoView({behavior: "smooth", block: "nearest"});
  await loadPitchControl();
}

async function loadPitchControl() {
  if (!pitchControlState.eventId || !analysisResult) return;
  const status = document.getElementById("pitch-control-status");
  const query = new URLSearchParams({
    revision: String(analysisResult.revision),
    model_version: document.getElementById("pitch-control-model").value,
    impute_missing: document.getElementById("pitch-control-impute").checked ? "true" : "false",
  });
  status.textContent = t("pc.loadingFrames");
  try {
    const payload = await apiFetch(
      `/api/football/analyses/${analysisId}/keyframes/${encodeURIComponent(pitchControlState.eventId)}/pitch-control?${query.toString()}`,
    );
    pitchControlState.payload = payload;
    renderPitchControlPanel(payload);
  } catch (error) {
    status.textContent = error.message;
  }
}

function renderPitchControlPanel(payload) {
  const status = document.getElementById("pitch-control-status");
  if (!payload.available) {
    status.textContent = t("pc.insufficient", {reason: payload.reason || t("pc.noSnapshot")});
    return;
  }
  document.getElementById("pitch-control-visible").textContent =
    t("pc.visible", {visible: payload.visible_player_count, total: payload.total_expected});
  document.getElementById("pitch-control-observed").textContent =
    t("pc.observed", {
      observed: payload.observed_player_count ?? payload.visible_player_count,
      visible: payload.visible_player_count,
    });
  document.getElementById("pitch-control-source").textContent =
    t("pc.source", {source: calibrationSourceLabel(payload.calibration_source)});
  const frame = payload.frames?.[0] || {};
  document.getElementById("pitch-control-frame-source").textContent =
    t("pc.frameSource", {source: frameSourceLabel(frame.frame_source)});
  document.getElementById("pitch-control-event").textContent =
    t("pc.event", {
      clock: formatPreciseClock(frame.elapsed_seconds),
      type: eventTypeLabel(frame.event_type),
      player: frame.player || t("common.playerUnknown"),
    });
  const playerSelect = document.getElementById("pitch-control-player");
  playerSelect.innerHTML = payload.players.map((player, index) => {
    let label = player.name
      ? `${player.name}${player.jersey_number ? ` #${player.jersey_number}` : ""}`
      : t("pc.anonymousPlayer", {index: index + 1});
    if (player.imputed) {
      const uncertainty = Number(player.uncertainty_radius);
      label += Number.isFinite(uncertainty) && uncertainty > 0
        ? t("pc.roleUncertainty", {radius: uncertainty.toFixed(1)})
        : t("pc.historicalEstimate");
    }
    return `<option value="${escapeHtml(player.id)}">${escapeHtml(label)}</option>`;
  }).join("");
  document.getElementById("pitch-control-limitations").innerHTML =
    (payload.limitations || []).slice(0, 5)
      .map((item) => `<li>${escapeHtml(limitationLabel(item))}</li>`).join("");
  const fallbackCells = Number(payload.quality?.reach_fallback_cell_count || 0);
  const extrapolatedCount = Math.max(
    0,
    Number(payload.visible_player_count || 0) - Number(payload.observed_player_count ?? payload.visible_player_count ?? 0),
  );
  const imputedPlayers = (payload.players || []).filter((player) => player.imputed);
  const roleImputed = imputedPlayers.filter(
    (player) => player.imputation_method === "role_model",
  );
  const uncertaintyValues = roleImputed
    .map((player) => Number(player.uncertainty_radius))
    .filter((value) => Number.isFinite(value) && value > 0);
  const uncertaintyText = uncertaintyValues.length
    ? t("pc.statusUncertainty", {
      min: Math.min(...uncertaintyValues).toFixed(1),
      max: Math.max(...uncertaintyValues).toFixed(1),
    })
    : "";
  status.textContent = payload.imputed_player_count
    ? t("pc.statusImputed", {count: payload.imputed_player_count, role: roleImputed.length, uncertainty: uncertaintyText})
    : extrapolatedCount
      ? t("pc.statusExtrapolated", {count: extrapolatedCount})
    : fallbackCells
      ? t("pc.statusFallback", {count: fallbackCells})
      : t("pc.statusDone");
  renderPitchControlCanvas();
}

function renderPitchControlCanvas() {
  const payload = pitchControlState.payload;
  if (!payload?.available) return;
  const canvas = document.getElementById("pitch-control-canvas");
  const context = canvas.getContext("2d");
  const view = document.getElementById("pitch-control-view").value;
  const playerLabel = document.getElementById("pitch-control-player-label");
  playerLabel.hidden = view !== "player";
  let field = payload.advantage_field;
  let colorMode = "difference";
  if (view === "home") {
    field = payload.home_field;
    colorMode = "home";
  } else if (view === "away") {
    field = payload.away_field;
    colorMode = "away";
  } else if (view === "player") {
    const selectedId = document.getElementById("pitch-control-player").value;
    const selected = payload.players.find((player) => String(player.id) === selectedId)
      || payload.players[0];
    field = selected?.layers?.control || [];
    colorMode = selected?.team === analysisResult.match.home_team ? "home" : "away";
  }
  const colorMaximum = payload.parameters?.model_version === "v1" && ["home", "away"].includes(view) ? 11 : 1;
  drawPitchControlField(context, canvas, field, colorMode, colorMaximum);
  FootballField.renderLegend(document.getElementById("pitch-control-color-legend"), colorMode, payload.parameters?.model_version, {
    home: analysisResult.match.home_team, away: analysisResult.match.away_team,
  }, colorMaximum);
  drawPitchLines(context, canvas.width, canvas.height);
  drawPitchControlPlayers(context, canvas, payload.players);
  drawPitchControlEvent(context, canvas, payload.frames?.[0]);
}

function drawPitchControlField(context, canvas, field, colorMode, maximum = 1) {
  drawPitchBackground(context, canvas.width, canvas.height);
  FootballField.drawScalar(context, canvas, field, colorMode, maximum);
}

function drawPitchControlPlayers(context, canvas, players) {
  context.save();
  context.font = "11px sans-serif";
  players.forEach((player, index) => {
    const point = toCanvasPoint(canvas, player);
    context.beginPath();
    context.arc(point.x, point.y, player.keeper ? 9 : 7, 0, Math.PI * 2);
    context.fillStyle = player.team === analysisResult.match.home_team ? "#75b9ff" : "#ff8b8b";
    const estimatedPosition = player.imputed || player.observed === false;
    context.globalAlpha = estimatedPosition ? 0.42 : 1;
    context.fill();
    context.setLineDash(estimatedPosition ? [4, 3] : []);
    context.lineWidth = player.actor ? 4 : 2;
    context.strokeStyle = player.actor ? "#ffd166" : "#ffffff";
    context.stroke();
    context.setLineDash([]);
    if (player.name) {
      context.fillStyle = "#ffffff";
      const uncertainty = Number(player.uncertainty_radius);
      const suffix = player.imputed && Number.isFinite(uncertainty) && uncertainty > 0
        ? ` · ±${uncertainty.toFixed(1)}m`
        : "";
      context.fillText(`${player.name}${suffix}`, point.x + 10, point.y - 9);
    } else if (player.imputed) {
      context.fillStyle = "#ffffff";
      context.fillText(t("pc.imputedTag", {index: index + 1}), point.x + 10, point.y - 9);
    } else if (player.observed === false) {
      context.fillStyle = "#ffffff";
      context.fillText(t("pc.extrapolatedTag", {index: index + 1}), point.x + 10, point.y - 9);
    }
  });
  context.restore();
}

function drawPitchControlEvent(context, canvas, frame) {
  if (!frame?.ball || !frame?.event_end) return;
  const start = toCanvasPoint(canvas, frame.ball);
  const end = toCanvasPoint(canvas, frame.event_end);
  context.save();
  context.strokeStyle = "#ffd166";
  context.fillStyle = "#ffd166";
  context.lineWidth = 3;
  drawArrow(context, start.x, start.y, end.x, end.y);
  context.restore();
}

function renderFullMomentIndex(moments) {
  const container = document.getElementById("key-moments");
  const selected = moments
    .filter((moment) => momentMatchesCategory(moment, activeMomentCategory))
    .slice()
    .sort((first, second) =>
      Number(first.elapsed_seconds) - Number(second.elapsed_seconds)
      || String(first.moment_id).localeCompare(String(second.moment_id)),
    );
  document.getElementById("moment-index-summary").textContent =
    t("animation.indexSummary", {count: selected.length});
  if (!selected.length) {
    container.innerHTML = `<p class="muted">${t("moment.emptyIndex")}</p>`;
    return;
  }
  container.innerHTML = selected.map((moment) => `
    <button type="button" class="moment-item ${activeMomentEventId === moment.event_id ? "active" : ""}"
      data-moment-id="${escapeHtml(moment.moment_id)}" data-event-id="${escapeHtml(moment.event_id)}">
      <span class="moment-time">${escapeHtml(moment.clock)}</span>
      <span class="moment-copy">
        <strong>${escapeHtml(categoryLabel(moment.category_label))} · ${escapeHtml(moment.player || t("common.playerUnknown"))}</strong>
        <span>${escapeHtml(moment.team || t("common.teamUnknown"))} · ${escapeHtml(eventDetailLabel(moment.detail || ""))}</span>
      </span>
    </button>
  `).join("");
  container.querySelectorAll(".moment-item").forEach((button) => {
    button.addEventListener("click", () => {
      const moment = moments.find(
        (item) => item.moment_id === button.dataset.momentId,
      );
      if (moment) playKeyMoment(moment, button);
    });
  });
}

function momentMatchesCategory(moment, category) {
  if (category === "all") return true;
  const categories = moment.categories || [moment.category];
  return categories.includes(category);
}

function reviewsForMoment(moment) {
  const elapsed = Number(moment.elapsed_seconds);
  return feedbackRows.filter((row) => {
    if (row.frame_id && String(row.frame_id) === String(moment.event_id)) {
      return true;
    }
    return !row.frame_id
      && row.start_time !== null
      && elapsed >= Number(row.start_time)
      && elapsed <= Number(row.end_time ?? row.start_time);
  });
}

function formatScore(value) {
  const score = Number(value);
  return Number.isFinite(score) ? score.toFixed(1) : "0.0";
}

async function playKeyMoment(moment, button) {
  if (!animationState.manifest) {
    document.getElementById("animation-message").textContent =
      t("replay.awaitingManifest");
    return;
  }
  stopPlayback();
  activeMomentEventId = moment.event_id || null;
  document.getElementById("feedback-target").textContent =
    t("replay.feedbackTarget", {
      clock: moment.clock,
      category: moment.category_label ? categoryLabel(moment.category_label) : eventTypeLabel(moment.event_type),
      player: moment.player || t("common.playerUnknown"),
    });
  document.querySelectorAll("[data-event-id]").forEach((item) => {
    item.classList.toggle(
      "active",
      item.dataset.eventId === String(activeMomentEventId),
    );
  });
  if (button) button.classList.add("active");
  try {
    const enteredDenseMode = await enterDenseSegment(moment);
    if (!enteredDenseMode) {
      await playFullKeyMoment(moment);
    }
    animationState.playing = true;
    document.getElementById("play-pause").textContent = t("replay.pause");
    scheduleNextFrame();
  } catch (error) {
    document.getElementById("animation-message").textContent = error.message;
  }
}

function selectedMomentWindow() {
  const raw = String(document.getElementById("moment-window").value || "10:2");
  const [beforeRaw, afterRaw] = raw.split(":");
  const before = Number(beforeRaw);
  const after = Number(afterRaw ?? beforeRaw);
  return {
    before: Number.isFinite(before) ? before : 10,
    after: Number.isFinite(after) ? after : 2,
  };
}

async function enterDenseSegment(moment) {
  if (!moment.event_id || !analysisResult?.capabilities?.events) return false;
  if (animationState.playbackMode === "full") {
    animationState.fullPosition = {
      globalIndex: globalFrameIndex(),
      timestamp: Number(currentFrame()?.timestamp),
    };
  }
  const {before, after} = selectedMomentWindow();
  const query = new URLSearchParams({
    revision: String(analysisResult.revision),
    event_id: String(moment.event_id),
    before_seconds: String(before),
    after_seconds: String(after),
  });
  const animationMessage = document.getElementById("animation-message");
  animationMessage.textContent = t("replay.readingSnapshots", {clock: moment.clock});
  const payload = await apiFetch(
    `/api/football/analyses/${analysisId}/dense-segment?${query.toString()}`,
  );
  if (!payload.available || !payload.frames?.length) {
    animationMessage.textContent = t("replay.denseInsufficient", {
      reason: payload.reason || t("replay.noSnapshotInWindow"),
    });
    return false;
  }

  const denseManifest = denseManifestFromPayload(payload);
  const denseChunk = {
    analysis_id: analysisId,
    revision: payload.revision,
    chunk_id: denseManifest.chunks[0].chunk_id,
    frames: payload.frames.map((frame) => ({
      ...frame,
      scalar_fields: frame.scalar_field,
    })),
  };
  animationState.chunkCache.set(denseChunk.chunk_id, denseChunk);
  animationState.manifest = denseManifest;
  animationState.playbackMode = "dense";
  animationState.denseSegment = payload;
  animationState.chunkIndex = 0;
  animationState.frameIndex = 0;
  animationState.clipStart = Number(payload.window_start);
  animationState.clipEnd = Number(payload.window_end);
  document.getElementById("loop-segment").checked = true;
  document.getElementById("clip-range").textContent =
    t("replay.denseClip", {start: formatMatchClock(payload.window_start), end: formatMatchClock(payload.window_end)});
  configurePlaybackHeader(denseManifest);
  configureCapabilities(denseManifest);
  document.getElementById("frame-timeline").max =
    String(denseManifest.total_frames - 1);
  document.getElementById("frame-timeline").value = "0";
  renderDensePanels(payload);
  const anchorIndex = denseChunk.frames.findIndex((frame) =>
    (frame.linked_event_ids || [frame.event_id]).includes(
      String(payload.anchor_event_id),
    ),
  );
  await selectChunk(0, Math.max(0, anchorIndex));
  animationMessage.textContent = t("replay.denseMode", {
    frames: payload.frame_count,
    events: payload.event_chain.length,
  });
  return true;
}

function denseManifestFromPayload(payload) {
  const chunkId = [
    "dense",
    payload.anchor_event_id,
    payload.before_seconds,
    payload.after_seconds,
    payload.revision,
  ].join("-");
  return {
    analysis_id: analysisId,
    revision: payload.revision,
    data_mode: "dense_event_snapshot",
    total_frames: payload.frame_count,
    start_time: payload.window_start,
    end_time: payload.window_end,
    estimated_fps: null,
    teams: payload.teams,
    grid: payload.grid,
    model_parameters: payload.model_parameters,
    capabilities: {
      positions: true,
      ball: true,
      scalar_field: true,
      team_fields: true,
      labels: true,
      events: true,
      vector_field: false,
      trails: false,
    },
    quality: {
      ...payload.coverage,
      unsupported: [
        {feature: "vector_field", reason: "event_snapshot_no_velocity"},
        {feature: "trails", reason: "anonymous_snapshot_players"},
      ],
    },
    limitations: payload.limitations,
    chunks: [{
      chunk_id: chunkId,
      frame_count: payload.frame_count,
      start_time: payload.frames[0].elapsed_seconds,
      end_time: payload.frames[payload.frames.length - 1].elapsed_seconds,
      inline: true,
    }],
  };
}

function renderDensePanels(payload) {
  document.getElementById("return-full-playback").hidden = false;
  document.getElementById("dense-mode-note").hidden = false;
  document.getElementById("full-event-index").hidden = true;
  document.getElementById("dense-event-panel").hidden = false;
  const coverage = payload.coverage || {};
  const quality = [
    [t("dense.quality.realSnapshots"), payload.frame_count],
    [t("dense.quality.distinctTimes"), payload.distinct_timestamp_count],
    [t("dense.quality.maxGap"), formatSeconds(payload.maximum_gap_seconds)],
    [t("dense.quality.avgGap"), formatSeconds(payload.average_gap_seconds)],
    [
      t("dense.quality.visiblePlayers"),
      coverage.visible_player_count_min === null
        ? t("common.insufficientData")
        : `${coverage.visible_player_count_min}–${coverage.visible_player_count_max}`,
    ],
    [
      t("dense.quality.actorNames"),
      coverage.actor_name_coverage_rate === null
        ? t("common.insufficientData")
        : `${(coverage.actor_name_coverage_rate * 100).toFixed(0)}%`,
    ],
    [
      t("dense.quality.anonymousPoints"),
      coverage.anonymous_player_observation_count
        ?? coverage.anonymous_player_count
        ?? 0,
    ],
    [t("dense.quality.freezeFallback"), coverage.shot_freeze_frame_fallback_count ?? 0],
    [t("dense.quality.continuousTracking"), coverage.continuous_tracking ? t("common.yes") : t("common.no")],
  ];
  const container = document.getElementById("dense-quality");
  container.hidden = false;
  container.innerHTML = quality.map(([label, value]) => `
    <div class="dense-quality-item">
      <span>${escapeHtml(label)}</span>
      <strong>${escapeHtml(value)}</strong>
    </div>
  `).join("");
  renderDenseEventChain(payload.event_chain || []);
}

function renderDenseEventChain(events) {
  const container = document.getElementById("dense-event-chain");
  container.innerHTML = events.length
    ? events.map((event) => {
      const details = [
        event.team,
        event.player,
        event.recipient ? t("dense.event.recipient", {name: event.recipient}) : null,
        event.shot_outcome ? t("dense.event.outcome", {outcome: event.shot_outcome}) : null,
        event.xg !== null ? `xG ${Number(event.xg).toFixed(3)}` : null,
        event.possession_id !== null ? t("dense.event.possession", {id: event.possession_id}) : null,
      ].filter(Boolean).join(" · ");
      return `
        <button type="button" class="dense-event-item" data-dense-event-id="${escapeHtml(event.event_id)}">
          <span class="dense-event-clock">${escapeHtml(formatPreciseClock(event.elapsed_seconds))}</span>
          <span class="dense-event-copy">
            <strong>${escapeHtml(event.stage_label ? stageLabel(event.stage_label) : eventTypeLabel(event.event_type))}</strong>
            <span>${escapeHtml(details || t("dense.event.limited"))}</span>
            ${event.has_replay_frame ? `<span class="snapshot-badge">${t("dense.event.snapshot")}</span>` : ""}
          </span>
        </button>
      `;
    }).join("")
    : `<p class="muted">${t("dense.event.empty")}</p>`;
  container.querySelectorAll("[data-dense-event-id]").forEach((button) => {
    button.addEventListener("click", () => {
      jumpToDenseEvent(button.dataset.denseEventId).catch((error) => {
        document.getElementById("animation-message").textContent = error.message;
      });
    });
  });
}

async function jumpToDenseEvent(eventId) {
  const payload = animationState.denseSegment;
  if (!payload) return;
  const frameIndex = payload.frames.findIndex((frame) =>
    (frame.linked_event_ids || [frame.event_id]).includes(String(eventId)),
  );
  const chainEvent = payload.event_chain.find(
    (event) => String(event.event_id) === String(eventId),
  );
  if (frameIndex >= 0) {
    await selectChunk(0, frameIndex);
  } else if (chainEvent) {
    await jumpToTime(Number(chainEvent.elapsed_seconds));
  }
}

async function returnToFullPlayback() {
  if (!animationState.fullManifest) return;
  stopPlayback();
  animationState.manifest = animationState.fullManifest;
  animationState.playbackMode = "full";
  animationState.denseSegment = null;
  animationState.clipStart = null;
  animationState.clipEnd = null;
  document.getElementById("loop-segment").checked = false;
  document.getElementById("clip-range").textContent = t("replay.noClip");
  document.getElementById("return-full-playback").hidden = true;
  document.getElementById("dense-mode-note").hidden = true;
  document.getElementById("dense-quality").hidden = true;
  document.getElementById("dense-event-panel").hidden = true;
  document.getElementById("full-event-index").hidden = false;
  configurePlaybackHeader(animationState.manifest);
  configureCapabilities(animationState.manifest);
  document.getElementById("frame-timeline").max =
    String(animationState.manifest.total_frames - 1);
  const position = animationState.fullPosition;
  await goToGlobalFrame(position?.globalIndex || 0);
  document.getElementById("animation-message").textContent =
    t("replay.backToFull", {frames: animationState.manifest.total_frames});
}

async function playFullKeyMoment(moment) {
  if (animationState.playbackMode === "dense") {
    await returnToFullPlayback();
  }
  const manifest = animationState.manifest;
  const {before, after} = selectedMomentWindow();
  const target = Number(moment.elapsed_seconds);
  animationState.clipStart = Math.max(
    Number(manifest.start_time ?? target),
    target - before,
  );
  animationState.clipEnd = Math.min(
    Number(manifest.end_time ?? target),
    target + after,
  );
  document.getElementById("loop-segment").checked = true;
  document.getElementById("clip-range").textContent =
    t("replay.keyClip", {start: formatMatchClock(animationState.clipStart), end: formatMatchClock(animationState.clipEnd)});
  await jumpToTime(animationState.clipStart);
  document.getElementById("animation-message").textContent =
    t("replay.fullFallback");
}

function renderPlayerProfiles(profiles) {
  const select = document.getElementById("player-select");
  if (!profiles.length) {
    select.innerHTML = `<option value="">${t("player.unsupported")}</option>`;
    select.disabled = true;
    renderPlayerProfile(null);
    return;
  }
  const teams = [...new Set(profiles.map((profile) => profile.team))];
  select.innerHTML = teams.map((team) => {
    const options = profiles
      .map((profile, index) => ({profile, index}))
      .filter(({profile}) => profile.team === team)
      .map(({profile, index}) =>
        `<option value="${index}">${escapeHtml(profile.player_name)}</option>`,
      ).join("");
    return `<optgroup label="${escapeHtml(team)}">${options}</optgroup>`;
  }).join("");
  select.disabled = false;
  select.onchange = () => renderPlayerProfile(profiles[Number(select.value)]);
  renderPlayerProfile(profiles[Number(select.value) || 0]);
}

function renderPlayerProfile(profile) {
  const canvas = document.getElementById("player-heatmap");
  const context = canvas.getContext("2d");
  drawPitchBackground(context, canvas.width, canvas.height);
  if (!profile) {
    drawPitchLines(context, canvas.width, canvas.height);
    document.getElementById("player-pass-directions").innerHTML =
      `<p class="muted">${t("common.insufficientData")}</p>`;
    document.getElementById("player-key-events").innerHTML =
      `<p class="muted">${t("common.insufficientData")}</p>`;
    return;
  }
  drawPlayerHeatmap(context, canvas, profile.touch_points || []);
  drawPitchLines(context, canvas.width, canvas.height);
  const directions = profile.pass_directions || [];
  const maximum = Math.max(1, ...directions.map((row) => row.attempted));
  document.getElementById("player-pass-directions").innerHTML = directions
    .map((row) => `
      <div class="direction-row">
        <span>${escapeHtml(passDirectionLabel(row.label))}</span>
        <div class="direction-track"><div class="direction-fill" style="width:${row.attempted / maximum * 100}%"></div></div>
        <span class="direction-value">${row.completed}/${row.attempted}</span>
      </div>
    `).join("");
  const keyEvents = profile.key_events || [];
  document.getElementById("player-key-events").innerHTML = keyEvents.length
    ? keyEvents.map((event) => `
      <button type="button" class="player-event" data-event-id="${escapeHtml(event.event_id || "")}">
        <span class="event-clock">${escapeHtml(event.clock)}</span>
        <span class="event-kind">${escapeHtml(playerEventLabel(event.label))}</span>
        <span>${escapeHtml(eventDetailLabel(event.detail || ""))}</span>
      </button>
    `).join("")
    : `<p class="muted">${t("player.noEvents")}</p>`;
  document.querySelectorAll("#player-key-events .player-event").forEach(
    (button) => {
      button.addEventListener("click", () => {
        const event = keyEvents.find(
          (item) => String(item.event_id) === button.dataset.eventId,
        );
        if (event) playLinkedPlayerEvent(event, profile, button);
      });
    },
  );
}

function playLinkedPlayerEvent(event, profile, button) {
  const research = analysisResult?.metrics?.key_moment_research_cards || [];
  const index = analysisResult?.metrics?.key_moments || [];
  const linked = research.find((item) => item.event_id === event.event_id)
    || index.find((item) => item.event_id === event.event_id)
    || {
      event_id: event.event_id,
      elapsed_seconds: event.elapsed_seconds,
      clock: event.clock,
      category_label: event.label,
      category: event.category,
      categories: [event.category],
      team: event.team || profile.team,
      player: event.player || profile.player_name,
      event_type: event.event_type,
    };
  playKeyMoment(linked, button);
}

function drawPlayerHeatmap(context, canvas, points) {
  const columns = 18;
  const rows = 12;
  const bins = Array.from({length: rows}, () => Array(columns).fill(0));
  points.forEach((point) => {
    const x = Math.min(columns - 1, Math.max(0, Math.floor(point.x / 120 * columns)));
    const y = Math.min(rows - 1, Math.max(0, Math.floor(point.y / 80 * rows)));
    bins[y][x] += 1;
  });
  const maximum = Math.max(1, ...bins.flat());
  const cellWidth = canvas.width / columns;
  const cellHeight = canvas.height / rows;
  bins.forEach((row, y) => row.forEach((value, x) => {
    if (!value) return;
    const intensity = value / maximum;
    context.fillStyle = `rgba(239, 68, 68, ${0.16 + intensity * 0.72})`;
    context.fillRect(x * cellWidth, y * cellHeight, cellWidth, cellHeight);
  }));
  context.save();
  context.fillStyle = "rgba(255,255,255,0.82)";
  points.forEach((point) => {
    context.beginPath();
    context.arc(point.x / 120 * canvas.width, point.y / 80 * canvas.height, 2.2, 0, Math.PI * 2);
    context.fill();
  });
  context.restore();
}

async function loadAnimationManifest() {
  stopPlayback();
  animationState.manifest = null;
  animationState.fullManifest = null;
  animationState.fullPosition = null;
  animationState.playbackMode = "full";
  animationState.denseSegment = null;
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
    animationMessage.textContent = t("replay.loadingIndex");
    const manifest = await apiFetch(
      `/api/football/analyses/${analysisId}/animation/manifest`,
    );
    if (!manifest.total_frames || !manifest.chunks?.length) {
      throw new Error(t("replay.noFrames"));
    }
    animationState.manifest = manifest;
    animationState.fullManifest = manifest;
    document.getElementById("return-full-playback").hidden = true;
    document.getElementById("dense-mode-note").hidden = true;
    document.getElementById("dense-quality").hidden = true;
    document.getElementById("dense-event-panel").hidden = true;
    document.getElementById("full-event-index").hidden = false;
    configureCapabilities(manifest);
    document.getElementById("frame-timeline").max = String(manifest.total_frames - 1);
    document.getElementById("frame-timeline").value = "0";
    configurePlaybackHeader(manifest);
    await selectChunk(0, 0);
    setAnimationControlsDisabled(false);
    animationMessage.textContent = t("replay.manifestSummary", {
      frames: manifest.total_frames,
      chunks: manifest.chunks.length,
    });
    prefetchChunk(1);
    await loadFeedback();
  } catch (error) {
    animationMessage.textContent = error.message;
    retry.hidden = false;
    setAnimationControlsDisabled(true);
  }
}

function configurePlaybackHeader(manifest) {
  document.getElementById("home-team-label").textContent = manifest.teams.home;
  document.getElementById("away-team-label").textContent = manifest.teams.away;
  const dataModeKey = {
    continuous_tracking: "dataMode.continuous_tracking",
    dense_event_snapshot: "dataMode.dense_event_snapshot",
    event_snapshot: "dataMode.event_snapshot",
  }[manifest.data_mode];
  document.getElementById("data-mode-badge").textContent =
    dataModeKey ? t(dataModeKey) : t("dataMode.default");
  document.getElementById("fps-badge").textContent =
    manifest.estimated_fps
      ? t("replay.fpsEstimate", {fps: manifest.estimated_fps})
      : t("replay.fpsNotApplicable");
  const smoothing = manifest.model_parameters?.kinematics?.position_smoothing;
  document.getElementById("smoothing-badge").textContent =
    manifest.data_mode === "dense_event_snapshot"
      ? t("replay.noInterpolation")
      : smoothing
        ? t("replay.smoothing", {value: smoothing})
        : t("replay.smoothingInsufficient");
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
  if (!capabilities.trails) {
    document.getElementById("layer-trails").checked = false;
  }
  document.getElementById("layer-labels").disabled = !capabilities.labels;
  const imputeToggle = document.getElementById("animation-impute");
  if (imputeToggle) {
    const imputeSupported = manifest.data_mode === "event_snapshot";
    imputeToggle.disabled = !imputeSupported;
    if (!imputeSupported) imputeToggle.checked = false;
    imputeToggle.title = imputeSupported
      ? t("replay.imputeTitleOn")
      : t("replay.imputeTitleOff");
  }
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
  if (row) return limitationLabel(row.reason);
  if (feature === "vector_field") {
    return ["event_snapshot", "dense_event_snapshot"].includes(manifest.data_mode)
      ? t("replay.noVelocity")
      : t("replay.lowQualityVelocity");
  }
  return t("replay.unsupportedLayer");
}

function animationImputeEnabled() {
  return Boolean(
    document.getElementById("animation-impute")?.checked
    && animationState.playbackMode === "full"
    && animationState.manifest?.data_mode === "event_snapshot"
  );
}

function chunkCacheKey(descriptor) {
  return animationImputeEnabled()
    ? `${descriptor.chunk_id}|imputed`
    : descriptor.chunk_id;
}

async function fetchChunk(index, force = false, silent = false) {
  const manifest = animationState.manifest;
  if (!manifest || index < 0 || index >= manifest.chunks.length) {
    throw new Error(t("replay.chunkOutOfRange"));
  }
  const descriptor = manifest.chunks[index];
  const cacheKey = chunkCacheKey(descriptor);
  if (!force && animationState.chunkCache.has(cacheKey)) {
    return animationState.chunkCache.get(cacheKey);
  }
  if (!force && animationState.inFlight.has(cacheKey)) {
    return animationState.inFlight.get(cacheKey);
  }
  const animationMessage = document.getElementById("animation-message");
  if (!silent) animationMessage.textContent = t("replay.loadingChunk", {current: index + 1, total: manifest.chunks.length});
  const url = animationImputeEnabled()
    ? `${descriptor.url}&impute_missing=true`
    : descriptor.url;
  const request = apiFetch(url)
    .then((payload) => {
      animationState.chunkCache.set(cacheKey, payload);
      trimChunkCache();
      animationState.lastFailedChunk = null;
      document.getElementById("retry-animation").hidden = true;
      return payload;
    })
    .catch((error) => {
      animationState.lastFailedChunk = index;
      if (!silent) {
        animationMessage.textContent = t("replay.chunkFailed", {message: error.message});
        document.getElementById("retry-animation").hidden = false;
      }
      throw error;
    })
    .finally(() => animationState.inFlight.delete(cacheKey));
  animationState.inFlight.set(cacheKey, request);
  return request;
}

function trimChunkCache() {
  const manifest = animationState.manifest;
  if (!manifest) return;
  while (animationState.chunkCache.size > 3) {
    const candidates = [...animationState.chunkCache.keys()];
    const currentDescriptor = manifest.chunks[animationState.chunkIndex];
    const currentId = currentDescriptor ? chunkCacheKey(currentDescriptor) : null;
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
  return animationState.chunkCache.get(chunkCacheKey(descriptor)) || null;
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
  FootballContext.renderContext(document.getElementById("analysis-context"), FootballContext.contextRows(analysisResult, manifest, frame));
  const canvas = document.getElementById("interaction-animation");
  const context = canvas.getContext("2d");
  drawPitchBackground(context, canvas.width, canvas.height);
  const displayMode = document.getElementById("display-mode").value;
  const showScalar = ["scalar", "scalar_vector"].includes(displayMode)
    && document.getElementById("layer-scalar").checked;
  const showVector = ["vector", "scalar_vector"].includes(displayMode)
    && document.getElementById("layer-vector").checked;
  const teamView = document.getElementById("team-view").value;
  const legend = document.getElementById("animation-color-legend");
  legend.hidden = !showScalar || !frame.scalar_fields;
  const scalarParameters = manifest.model_parameters?.scalar_field || analysisResult?.interaction_field?.parameters || {};
  FootballField.renderLegend(legend, teamView, scalarParameters.model_version, manifest.teams);
  const vectorLegend = document.getElementById("animation-vector-legend");
  vectorLegend.hidden = !showVector;
  const units = frame.vector_field?.units || manifest.model_parameters?.kinematics?.units?.velocity;
  vectorLegend.textContent = frame.vector_field
    ? `运动趋势向量 · ${units === "metres_per_second" ? "m/s" : "单位未声明"} · 对数长度 L = 10 ln(1 + |v|)（960像素画布） · 参考值 5 → 17.9像素 · 非真实位移`
    : "当前帧没有可用向量，不推断运动";
  if (showScalar) drawScalarField(context, canvas, frame);
  if (frame.visible_area) {
    drawVisibleArea(context, canvas, frame.visible_area);
  }
  if (document.getElementById("layer-pitch").checked) {
    drawPitchLines(context, canvas.width, canvas.height);
  }
  if (document.getElementById("layer-trails").checked) {
    drawTrails(context, canvas, frame);
  }
  if (
    animationState.playbackMode === "dense"
    && document.getElementById("layer-event").checked
  ) {
    drawDenseBallRoute(context, canvas, frame);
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
      eventPlayerLabel(frame.event),
      eventTypeLabel(frame.event.event_type),
      frame.event.phase ? t("replay.phase", {phase: frame.event.phase}) : null,
    ].filter(Boolean).join(" · ")
    : t("replay.positionFrame");
  const visiblePlayers = frame.players.filter(
    (player) => player.position_valid !== false,
  );
  const observedPlayers = visiblePlayers.filter((player) => !player.imputed);
  const imputedCount = visiblePlayers.length - observedPlayers.length;
  const namedPlayers = visiblePlayers.filter(
    (player) => Boolean(player.player_name),
  );
  document.getElementById("frame-name-coverage").textContent =
    t("replay.nameCoverage", {named: namedPlayers.length, visible: visiblePlayers.length});
  const observedElement = document.getElementById("frame-observed-count");
  if (imputedCount || animationImputeEnabled()) {
    observedElement.hidden = false;
    observedElement.textContent = imputedCount
      ? t("replay.observedWithImputed", {observed: observedPlayers.length, imputed: imputedCount})
      : t("replay.observedOnly", {observed: observedPlayers.length});
  } else {
    observedElement.hidden = true;
  }
  document.getElementById("frame-source").textContent =
    t("pc.frameSource", {source: frameSourceLabel(frame.frame_source)});
  const gapElement = document.getElementById("frame-gap");
  const gap = Number(frame.gap_from_previous_seconds);
  if (Number.isFinite(gap)) {
    const gapWarning = gap > Number(animationState.denseSegment?.gap_warning_seconds || 1.5);
    gapElement.textContent = gapWarning
      ? t("replay.gapUnknown", {gap: gap.toFixed(3)})
      : t("replay.gap", {gap: gap.toFixed(3)});
    gapElement.classList.toggle("gap-warning", gapWarning);
  } else {
    gapElement.textContent = animationState.playbackMode === "dense"
      ? t("replay.firstSnapshot")
      : t("replay.gapSampled");
    gapElement.classList.remove("gap-warning");
  }
  const qualityElement = document.getElementById("frame-quality");
  if (frame.quality_notes?.length) {
    qualityElement.textContent =
      t("replay.qualityWarning", {count: observedPlayers.length});
    qualityElement.classList.add("gap-warning");
  } else {
    qualityElement.textContent = imputedCount
      ? t("replay.coverageImputed", {observed: observedPlayers.length, imputed: imputedCount})
      : t("replay.coverage", {count: visiblePlayers.length});
    qualityElement.classList.remove("gap-warning");
  }
  document.getElementById("frame-counter").textContent =
    t("replay.frameCounter", {current: globalIndex + 1, total: manifest.total_frames});
  const observationBadge = document.getElementById("observation-badge");
  observationBadge.textContent = frame.is_interpolated ? t("replay.interpolated") : t("replay.observed");
  observationBadge.className = `status-pill ${frame.is_interpolated ? "interpolated" : "observed"}`;
  highlightDenseEventChain(frame.linked_event_ids || [frame.event_id]);
}

function highlightDenseEventChain(eventIds) {
  const activeIds = new Set((eventIds || []).map(String));
  document.querySelectorAll("[data-dense-event-id]").forEach((button) => {
    button.classList.toggle(
      "active",
      activeIds.has(String(button.dataset.denseEventId)),
    );
  });
}

function drawVisibleArea(context, canvas, visibleArea) {
  if (!Array.isArray(visibleArea) || visibleArea.length < 3) return;
  context.save();
  context.fillStyle = "rgba(255,255,255,0.035)";
  context.strokeStyle = "rgba(255,255,255,0.38)";
  context.lineWidth = 1;
  context.beginPath();
  visibleArea.forEach((point, index) => {
    const canvasPoint = toCanvasPoint(canvas, point);
    if (index === 0) context.moveTo(canvasPoint.x, canvasPoint.y);
    else context.lineTo(canvasPoint.x, canvasPoint.y);
  });
  context.closePath();
  context.fill();
  context.stroke();
  context.restore();
}

function drawDenseBallRoute(context, canvas, frame) {
  const events = animationState.denseSegment?.event_chain || [];
  context.save();
  for (const event of events) {
    if (
      Number(event.elapsed_seconds) > Number(frame.elapsed_seconds)
      || !event.start_location
      || !event.end_location
    ) continue;
    const start = toCanvasPoint(canvas, event.start_location);
    const end = toCanvasPoint(canvas, event.end_location);
    if (event.event_type === "Pass") {
      context.strokeStyle = "rgba(255, 209, 102, 0.55)";
      context.fillStyle = "rgba(255, 209, 102, 0.55)";
      context.lineWidth = 2;
      drawArrow(context, start.x, start.y, end.x, end.y);
    } else if (event.event_type === "Carry") {
      context.strokeStyle = "rgba(255, 255, 255, 0.46)";
      context.lineWidth = 2;
      context.beginPath();
      context.moveTo(start.x, start.y);
      context.lineTo(end.x, end.y);
      context.stroke();
    } else if (event.event_type === "Shot") {
      context.strokeStyle = "rgba(255, 120, 89, 0.72)";
      context.fillStyle = "rgba(255, 120, 89, 0.72)";
      context.lineWidth = 2.5;
      drawArrow(context, start.x, start.y, end.x, end.y);
    }
  }
  context.restore();
}

function drawPitchBackground(context, width, height) {
  context.clearRect(0, 0, width, height);
  context.fillStyle = "#dbe9e1";
  context.fillRect(0, 0, width, height);
}

function drawScalarField(context, canvas, frame) {
  const teamView = document.getElementById("team-view").value;
  const field = frame.scalar_fields?.[teamView] || frame.scalar_fields?.difference;
  FootballField.drawScalar(context, canvas, field, teamView);
}

function scalarColor(value, teamView) {
  return FootballField.scalarColor(value, teamView);
}

function drawPitchLines(context, width, height) {
  context.save();
  context.strokeStyle = "rgba(30,48,43,0.85)";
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
    const estimatedPosition = player.imputed === true || player.observed === false;
    context.beginPath();
    context.arc(point.x, point.y, player.keeper ? 9 : 7, 0, Math.PI * 2);
    context.fillStyle = player.team_name === teams.home ? "#75b9ff" : "#ff8b8b";
    context.globalAlpha = estimatedPosition ? 0.42 : 1;
    context.fill();
    context.setLineDash(estimatedPosition ? [4, 3] : []);
    context.lineWidth = player.actor ? 4 : 2;
    context.strokeStyle = player.actor ? "#ffd166" : "#ffffff";
    context.stroke();
    context.setLineDash([]);
    context.globalAlpha = 1;
    visiblePlayers.push({ player, point });
  }
  if (!showLabels) return;

  const occupied = [];
  context.font = "11px sans-serif";
  for (const { player, point } of visiblePlayers) {
    const rawPlayerId = String(player.player_id ?? "");
    const baseLabel = player.player_name
      || (player.imputed
        ? t("pc.imputedBase")
        : (!["", "None", "null", "undefined"].includes(rawPlayerId)
          ? rawPlayerId
          : null));
    if (!baseLabel) continue;
    const uncertainty = Number(player.uncertainty_radius);
    const playerLabel = player.imputed && Number.isFinite(uncertainty) && uncertainty > 0
      ? `${baseLabel} · ±${uncertainty.toFixed(1)}m`
      : baseLabel;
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
  context.strokeStyle = "#172c27";
  context.fillStyle = "#172c27";
  context.lineWidth = 1.2;
  for (let row = 0; row < rows; row += 2) {
    for (let column = 0; column < columns; column += 2) {
      const glyph = FootballField.vectorGlyph(field.u[row]?.[column], field.v?.[row]?.[column], canvas.width);
      if (!glyph) continue;
      const startX = column / Math.max(columns - 1, 1) * canvas.width;
      const startY = row / Math.max(rows - 1, 1) * canvas.height;
      const endX = startX + glyph.dx;
      const endY = startY + glyph.dy;
      drawArrow(context, startX, startY, endX, endY);
    }
  }
  context.restore();
}

function drawArrow(context, startX, startY, endX, endY) {
  const angle = Math.atan2(endY - startY, endX - startX);
  const head = Math.min(5, Math.hypot(endX - startX, endY - startY) / 3);
  context.beginPath();
  context.moveTo(startX, startY);
  context.lineTo(endX, endY);
  context.stroke();
  context.beginPath();
  context.moveTo(endX, endY);
  context.lineTo(endX - head * Math.cos(angle - Math.PI / 6), endY - head * Math.sin(angle - Math.PI / 6));
  context.lineTo(endX - head * Math.cos(angle + Math.PI / 6), endY - head * Math.sin(angle + Math.PI / 6));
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
  context.fillStyle = "#ffd166";
  context.lineWidth = 3;
  if (frame.event?.event_type === "Pass" && frame.event.end_location) {
    const target = toCanvasPoint(canvas, frame.event.end_location);
    drawArrow(context, point.x, point.y, target.x, target.y);
    context.beginPath();
    context.arc(target.x, target.y, 6, 0, Math.PI * 2);
    context.stroke();
  } else if (frame.event?.event_type === "Carry" && frame.event.end_location) {
    const target = toCanvasPoint(canvas, frame.event.end_location);
    context.beginPath();
    context.moveTo(point.x, point.y);
    context.lineTo(target.x, target.y);
    context.stroke();
  } else if (frame.event?.event_type === "Shot" && frame.event.end_location) {
    const target = toCanvasPoint(canvas, frame.event.end_location);
    context.strokeStyle = "#ff7859";
    context.fillStyle = "#ff7859";
    drawArrow(context, point.x, point.y, target.x, target.y);
  }
  context.beginPath();
  context.arc(point.x, point.y, 13, 0, Math.PI * 2);
  context.stroke();
  context.restore();
}

function eventPlayerLabel(event) {
  if (!event?.player) return null;
  return event.recipient
    ? `${event.player} → ${event.recipient}`
    : event.player;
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
    "animation-impute",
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
  if (button) button.textContent = t("replay.play");
}

function togglePlayback() {
  if (!animationState.manifest) return;
  animationState.playing = !animationState.playing;
  document.getElementById("play-pause").textContent =
    animationState.playing ? t("replay.pause") : t("replay.play");
  if (animationState.playing) scheduleNextFrame();
  else if (animationState.timer) window.clearTimeout(animationState.timer);
}

function scheduleNextFrame() {
  if (!animationState.playing) return;
  const frame = currentFrame();
  const chunk = currentChunk();
  const speed = Number(document.getElementById("playback-speed").value);
  let delay = 500 / speed;
  if (
    ["continuous_tracking", "dense_event_snapshot"].includes(
      animationState.manifest.data_mode,
    )
    && frame
    && chunk
  ) {
    const next = chunk.frames[animationState.frameIndex + 1];
    if (next) {
      const maximumDelay = animationState.manifest.data_mode === "dense_event_snapshot"
        ? 6000
        : 500;
      const minimumDelay = animationState.manifest.data_mode === "dense_event_snapshot"
        ? 120
        : 16;
      delay = Math.max(
        minimumDelay,
        Math.min(
          maximumDelay,
          (next.timestamp - frame.timestamp) * 1000 / speed,
        ),
      );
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
        const advanced = currentFrame();
        if (
          document.getElementById("loop-segment").checked
          && animationState.clipEnd !== null
          && advanced
          && advanced.timestamp > animationState.clipEnd
        ) {
          await jumpToTime(animationState.clipStart);
        }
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
    t("replay.clip", {start: formatMatchClock(animationState.clipStart), end: formatMatchClock(animationState.clipEnd)});
}

function formatMatchClock(seconds) {
  const safeSeconds = Math.max(0, Number(seconds) || 0);
  const minute = Math.floor(safeSeconds / 60);
  const second = Math.floor(safeSeconds % 60);
  const tenths = Math.floor((safeSeconds % 1) * 10);
  return `${String(minute).padStart(2, "0")}:${String(second).padStart(2, "0")}.${tenths}`;
}

function formatPreciseClock(seconds) {
  const safeSeconds = Math.max(0, Number(seconds) || 0);
  const minute = Math.floor(safeSeconds / 60);
  const second = safeSeconds - minute * 60;
  return `${String(minute).padStart(2, "0")}:${second.toFixed(3).padStart(6, "0")}`;
}

function formatSeconds(value) {
  const number = Number(value);
  return Number.isFinite(number)
    ? t("dense.seconds", {value: number.toFixed(3)})
    : t("common.insufficientData");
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
document.getElementById("return-full-playback").addEventListener(
  "click",
  () => returnToFullPlayback().catch((error) => {
    document.getElementById("animation-message").textContent = error.message;
  }),
);
document.querySelectorAll(".moment-filter").forEach((button) => {
  button.addEventListener("click", () => {
    activeMomentCategory = button.dataset.category;
    document.querySelectorAll(".moment-filter").forEach(
      (item) => item.classList.toggle("active", item === button),
    );
    renderKeyMoments(
      analysisResult?.metrics?.key_moments || [],
      analysisResult?.metrics?.key_moment_research_cards || [],
    );
  });
});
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
document.getElementById("pitch-control-model").addEventListener("change", () => {
  loadPitchControl();
});
document.getElementById("pitch-control-impute").addEventListener("change", () => {
  loadPitchControl();
});
document.getElementById("animation-impute").addEventListener("change", async () => {
  if (!animationState.manifest) return;
  const enabled = document.getElementById("animation-impute").checked;
  animationState.chunkCache.clear();
  animationState.inFlight.clear();
  const animationMessage = document.getElementById("animation-message");
  animationMessage.textContent = enabled
    ? t("replay.imputing")
    : t("replay.imputeOff");
  try {
    await selectChunk(animationState.chunkIndex, animationState.frameIndex);
    const chunk = currentChunk();
    if (enabled && chunk?.imputation) {
      const info = chunk.imputation;
      const methodKey = {
        role_model: "replay.imputeMethod.role_model",
        dead_reckoning: "replay.imputeMethod.dead_reckoning",
      }[info.primary_method] || "replay.imputeMethod.role_model";
      animationMessage.textContent = info.applied
        ? t("replay.imputeApplied", {count: info.imputed_player_total, method: t(methodKey)})
        : t("replay.imputeNotApplied");
    }
  } catch (error) {
    animationMessage.textContent = error.message;
  }
});
document.getElementById("pitch-control-view").addEventListener("change", () => {
  renderPitchControlCanvas();
});
document.getElementById("pitch-control-player").addEventListener("change", () => {
  renderPitchControlCanvas();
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
  uploadMessage.textContent = t("tracking.validating");
  try {
    const response = await apiFetch(
      `/api/football/analyses/${analysisId}/tracking`,
      {method: "POST", body: data},
    );
    uploadMessage.textContent = t("tracking.imported", {
      frames: response.quality.total_frame_count,
      fps: response.quality.estimated_fps || t("tracking.fpsUnknown"),
    });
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
    feedbackRows = rows;
    renderFeedbackRows(rows);
    renderMomentResearchCards(
      analysisResult?.metrics?.key_moment_research_cards || [],
    );
  } catch (error) {
    document.getElementById("feedback-message").textContent = error.message;
  }
}

function renderFeedbackRows(rows) {
  const locale = (window.currentLang?.() || "zh-CN") === "en" ? "en-US" : "zh-CN";
  document.getElementById("feedback-count").textContent =
    t("feedback.count", {count: rows.length});
  document.getElementById("feedback-body").innerHTML = rows.length
    ? rows.map((row) => `<tr class="feedback-row" data-feedback-id="${escapeHtml(row.feedback_id)}">
        <td>${escapeHtml(feedbackTargetLabel(row))}</td>
        <td>${escapeHtml(feedbackRatingLabel(row.rating))}</td>
        <td>${escapeHtml(row.notes || "—")}</td>
        <td>${escapeHtml(new Date(row.created_at).toLocaleString(locale))}</td>
      </tr>`).join("")
    : `<tr><td colspan="4" class="muted">${t("feedback.empty")}</td></tr>`;
  document.querySelectorAll(".feedback-row").forEach((tableRow) => {
    tableRow.addEventListener("click", () => {
      const row = rows.find(
        (item) => item.feedback_id === tableRow.dataset.feedbackId,
      );
      if (row) playFeedbackRecord(row, tableRow);
    });
  });
}

async function playFeedbackRecord(row, tableRow) {
  const research = analysisResult?.metrics?.key_moment_research_cards || [];
  const index = analysisResult?.metrics?.key_moments || [];
  const linked = [...research, ...index].find(
    (moment) => String(moment.event_id) === String(row.frame_id),
  );
  if (linked) {
    await playKeyMoment(linked, tableRow);
    return;
  }
  const start = Number(row.start_time);
  if (!Number.isFinite(start)) {
    document.getElementById("feedback-message").textContent =
      t("feedback.missingTime");
    return;
  }
  stopPlayback();
  animationState.clipStart = start;
  animationState.clipEnd = Number.isFinite(Number(row.end_time))
    ? Number(row.end_time)
    : start;
  document.getElementById("loop-segment").checked =
    animationState.clipEnd > animationState.clipStart;
  document.getElementById("clip-range").textContent =
    t("replay.feedbackClip", {start: formatMatchClock(animationState.clipStart), end: formatMatchClock(animationState.clipEnd)});
  await jumpToTime(start);
}

function feedbackTargetLabel(row) {
  if (row.start_time !== null && row.end_time !== null) {
    return `${formatMatchClock(row.start_time)}–${formatMatchClock(row.end_time)}`;
  }
  return row.frame_id
    ? t("feedback.frameLabel", {id: row.frame_id})
    : formatMatchClock(row.start_time);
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
    feedbackMessage.textContent = t("feedback.loadFrameFirst");
    return;
  }
  const form = event.currentTarget;
  const hasClip = animationState.clipStart !== null && animationState.clipEnd !== null;
  const markingReview = document.getElementById("defensive-view-mode")?.value === "marking"
    && defensiveState.payload?.frames?.length
    ? defensiveState.payload.frames[defensiveState.frameIndex]
    : null;
  const modelParameters = {...(manifest.model_parameters || {})};
  if (markingReview) {
    modelParameters.review_context = "marking_construct_validity";
    modelParameters.marking_network = {
      frame_id: markingReview.frame_id,
      timestamp: markingReview.timestamp,
      edge_count: markingReview.marking_network?.edge_count || 0,
      edge_density: markingReview.marking_network?.edge_density ?? null,
      possible_pair_count: markingReview.marking_network?.possible_pair_count || 0,
      edges: markingReview.marking_network?.edges || [],
    };
  }
  const payload = {
    revision: manifest.revision,
    frame_id: markingReview?.frame_id || activeMomentEventId
      || (frame.frame_id ? String(frame.frame_id) : null),
    start_time: markingReview ? Number(markingReview.timestamp) : hasClip
      ? animationState.clipStart
      : Number(frame.timestamp),
    end_time: markingReview ? Number(markingReview.timestamp) : hasClip
      ? animationState.clipEnd
      : Number(frame.timestamp),
    model_parameters: modelParameters,
    rating: form.elements.rating.value,
    notes: form.elements.notes.value || null,
  };
  feedbackMessage.textContent = t("feedback.saving");
  try {
    await apiFetch(`/api/football/analyses/${analysisId}/model-feedback`, {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(payload),
    });
    form.elements.notes.value = "";
    feedbackMessage.textContent = t("feedback.saved");
    await loadFeedback();
  } catch (error) {
    feedbackMessage.textContent = error.message;
  }
});

document.getElementById("defensive-previous").addEventListener("click", () => {
  stopDefensivePlayback();
  setDefensiveFrame(defensiveState.chunkOffset + defensiveState.frameIndex - 1);
});
document.getElementById("defensive-next").addEventListener("click", () => {
  stopDefensivePlayback();
  setDefensiveFrame(defensiveState.chunkOffset + defensiveState.frameIndex + 1);
});
document.getElementById("defensive-play").addEventListener("click", async () => {
  if (!defensiveState.payload?.frames?.length) return;
  if (defensiveState.playing) {
    stopDefensivePlayback();
    return;
  }
  if (defensiveState.chunkOffset + defensiveState.frameIndex >= defensiveState.manifest.total_frames - 1) {
    await setDefensiveFrame(0);
  }
  defensiveState.playing = true;
  document.getElementById("defensive-play").textContent = t("replay.pause");
  scheduleDefensiveFrame();
});
document.getElementById("defensive-timeline").addEventListener("input", (event) => {
  stopDefensivePlayback();
  setDefensiveFrame(event.currentTarget.value);
});
document.getElementById("defensive-player").addEventListener("change", (event) => {
  renderDefensiveFrame();
  const trajectoryPlayer = document.getElementById("trajectory-player");
  if (trajectoryPlayer.options.length) trajectoryPlayer.value = event.currentTarget.value;
  if (document.getElementById("defensive-view-mode").value === "trajectory") {
    fetchTrajectoryComparison();
  }
});
document.getElementById("defensive-anchor").addEventListener("change", (event) => {
  fetchDefensiveInteraction(Number(event.currentTarget.value));
});
for (const id of ["defensive-layer-control", "defensive-layer-forces", "defensive-layer-trajectories", "defensive-layer-marking"]) {
  document.getElementById(id).addEventListener("change", renderDefensiveFrame);
}
document.getElementById("defensive-view-mode").addEventListener("change", (event) => {
  const enabled = event.currentTarget.value === "trajectory";
  document.getElementById("trajectory-controls").hidden = !enabled;
  if (enabled) fetchTrajectoryComparison();
  else renderDefensiveFrame();
});
document.getElementById("trajectory-entity").addEventListener("change", (event) => {
  const ballMode = event.currentTarget.value === "ball";
  document.getElementById("trajectory-player-label").hidden = ballMode;
  if (ballMode) {
    document.getElementById("trajectory-horizon").value = "0.4";
    document.getElementById("trajectory-range-model").value = "constant_velocity";
  }
  fetchTrajectoryComparison();
});
document.getElementById("trajectory-player").addEventListener("change", fetchTrajectoryComparison);
document.getElementById("trajectory-horizon").addEventListener("change", fetchTrajectoryComparison);
document.getElementById("trajectory-range-model").addEventListener("change", () => {
  renderTrajectoryCalibrationStatus(trajectoryState.payload || {});
  renderDefensiveFrame();
});
for (const level of [50, 80, 95]) {
  document.getElementById(`trajectory-range-${level}`).addEventListener("change", renderDefensiveFrame);
}
document.querySelectorAll("[data-analysis-view]").forEach((button) => {
  button.addEventListener("click", () => setAnalysisView(button.dataset.analysisView, {scroll: true}));
});
document.getElementById("open-research-view")?.addEventListener("click", () => {
  setAnalysisView("research", {scroll: true});
});

// Re-render all dynamic sections in the newly selected language without
// losing playback or analysis state.
window.addEventListener("i18n:changed", () => {
  if (analysisResult) renderResult(analysisResult);
  if (animationState.manifest) {
    configurePlaybackHeader(animationState.manifest);
    configureCapabilities(animationState.manifest);
    renderAnimationFrame();
  }
  if (animationState.denseSegment) {
    renderDensePanels(animationState.denseSegment);
  }
  if (pitchControlState.payload) {
    renderPitchControlPanel(pitchControlState.payload);
  }
  if (defensiveState.payload) {
    populateDefensivePlayers(defensiveState.payload);
    renderDefensiveFrame();
  }
  renderFeedbackRows(feedbackRows);
  const playButton = document.getElementById("play-pause");
  if (playButton) {
    playButton.textContent = animationState.playing ? t("replay.pause") : t("replay.play");
  }
});

setAnalysisView(analysisViewMode, {updateUrl: false});
loadAnalysis();
