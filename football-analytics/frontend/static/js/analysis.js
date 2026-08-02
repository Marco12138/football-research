const root = document.getElementById("analysis-root");
const analysisId = root.dataset.analysisId;
const message = document.getElementById("analysis-message");
let analysisResult = null;
let activeMomentCategory = "all";
let activeMomentEventId = null;
let feedbackRows = [];
const pitchControlState = {eventId: null, payload: null};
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
      `<span>状态：${statusPill(status.status)}</span><span>版本：${status.revision}</span>`;
    if (status.status === "failed") {
      message.textContent = status.error || "分析失败。";
      return;
    }
    if (status.status !== "completed") {
      message.textContent = "分析正在运行，页面会自动刷新。";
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
  analysisResult = result;
  message.textContent = "";
  const match = result.match;
  document.getElementById("match-title").textContent = result.provenance?.historical_proxy
    ? `2022 世界杯历史演示：${match.home_team} vs ${match.away_team}`
    : `${match.home_team} vs ${match.away_team}`;
  document.getElementById("match-meta").textContent =
    `${match.match_date || "日期数据不足"} · ${result.segment.label} · 版本 ${result.revision}`;
  const provenance = result.provenance || {};
  document.getElementById("historical-proxy-banner").hidden =
    !provenance.historical_proxy;
  document.getElementById("provenance-grid").innerHTML = [
    ["提供方", provenance.provider || result.data_source || "数据不足"],
    ["赛事", provenance.competition || match.competition || "数据不足"],
    ["赛季", provenance.season || match.season || "数据不足"],
    ["数据层级", dataLevelLabel(provenance.data_level)],
    ["许可 / 条款", provenance.license_or_terms || "数据不足"],
    ["分发状态", provenance.public_distribution_allowed ? "声明允许公开分发" : "私有 / 未声明"],
  ].map(([label, value]) =>
    `<div class="definition"><span>${label}</span><strong>${value}</strong></div>`,
  ).join("");
  document.getElementById("model-link").hidden = !result.capabilities?.events;
  const providerEventCount = result.data_quality?.dynamic_event_rows
    || (!result.capabilities?.events
      ? result.data_quality?.native_event_rows
      : null);
  const providerEventLabel = result.data_quality?.dynamic_event_rows
    ? "动态事件"
    : "原生事件记录";
  const standardEventsAvailable = Boolean(result.capabilities?.events);
  const continuousTracking = Boolean(result.capabilities?.continuous_tracking);
  const metricItems = [
    [
      providerEventCount ? providerEventLabel : "事件",
      providerEventCount || result.metrics.event_count,
    ],
    ["传球", standardEventsAvailable ? result.metrics.pass_count : "数据不足"],
    ["成功传球", standardEventsAvailable ? result.metrics.completed_pass_count : "数据不足"],
    ["射门", standardEventsAvailable ? result.metrics.shot_count : "数据不足"],
    [
      continuousTracking ? "位置数据帧" : "已用 360 帧",
      result.interaction_field.frame_count_used ?? "数据不足",
    ],
  ];
  document.getElementById("metric-band").innerHTML = metricItems
    .map(([label, value]) => `<div class="metric"><span>${label}</span><strong>${value}</strong></div>`)
    .join("");

  document.getElementById("team-metrics").innerHTML = result.metrics.teams
    .map((team) => `<tr>
      <td>${escapeHtml(team.team)}</td>
      <td>${metricValue(team.passes, standardEventsAvailable)}</td>
      <td>${standardEventsAvailable ? formatRate(team.pass_completion_rate) : "数据不足"}</td>
      <td>${metricValue(team.shots, standardEventsAvailable)}</td>
      <td>${metricValue(team.goals, standardEventsAvailable)}</td>
      <td>${standardEventsAvailable ? formatNumber(team.xg, 2) : "数据不足"}</td>
      <td>${metricValue(team.progressive_passes, standardEventsAvailable)}</td>
      <td>${metricValue(team.final_third_entries, standardEventsAvailable)}</td>
      <td>${metricValue(team.turnovers_leading_to_shot, standardEventsAvailable)}</td>
    </tr>`)
    .join("");
  document.getElementById("metric-definitions").innerHTML = [
    ["xG", "直接汇总事件自带的 StatsBomb xG；缺失时显示数据不足。"],
    ["渐进传球", "成功传球使距球门缩短至少 10 米，或首次进入进攻三区。"],
    ["进入进攻三区", "成功传球从 x＜80 越过 x=80，球场统一为 120×80。"],
    ["失误致射门", "一次失误后 15 秒内对手完成射门，归因给最近一次失误。"],
  ].map(([label, value]) =>
    `<div class="metric-definition"><strong>${label}</strong>${value}</div>`,
  ).join("");
  renderKeyMoments(
    result.metrics.key_moments || [],
    result.metrics.key_moment_research_cards || [],
  );
  renderPlayerProfiles(result.metrics.player_profiles || []);

  document.getElementById("visual-section").hidden = !result.visualizations.length;
  document.getElementById("visual-grid").innerHTML = result.visualizations
    .map((chart, index) => `<article class="visual-item ${index === result.visualizations.length - 1 ? "wide" : ""}">
      <h3>${escapeHtml(chartTitleLabel(chart.title))}</h3>
      <p>${escapeHtml(chartDescriptionLabel(chart.title, chart.description))}</p>
      <img src="${chart.url}" alt="${escapeHtml(chartTitleLabel(chart.title))}">
    </article>`)
    .join("");
  document.getElementById("summary-list").innerHTML = result.summary
    .slice(0, 5)
    .map((item) => `<li>${escapeHtml(item)}</li>`).join("");
  document.getElementById("limitations-list").innerHTML = result.limitations
    .map((item) => `<li>${escapeHtml(limitationLabel(item))}</li>`).join("");

  const field = result.interaction_field;
  const params = field.parameters || {};
  const definitions = [
    [
      "可用状态",
      field.available
        ? "可生成汇总分布"
        : field.frame_by_frame_available
          ? "可逐帧查看"
          : "数据不足",
    ],
    ["网格", params.grid_x ? `${params.grid_x} × ${params.grid_y}` : "数据不足"],
    ["影响半径", params.influence_radius ?? "数据不足"],
    ["使用帧数", field.frame_count_used ?? "数据不足"],
    ["主队优势区域", field.summary ? formatRate(field.summary.home_advantage_area_rate) : "数据不足"],
    ["客队优势区域", field.summary ? formatRate(field.summary.away_advantage_area_rate) : "数据不足"],
    ["速度观测", field.data_support?.speed_observations ?? 0],
    ["方向观测", field.data_support?.direction_observations ?? 0],
  ];
  document.getElementById("field-summary").innerHTML = definitions
    .map(([label, value]) => `<div class="definition"><span>${label}</span><strong>${value}</strong></div>`)
    .join("");
}

function metricValue(value, available = true) {
  return available && value !== null && value !== undefined ? value : "数据不足";
}

function formatNumber(value, digits = 2) {
  return value === null || value === undefined || Number.isNaN(Number(value))
    ? "数据不足"
    : Number(value).toFixed(digits);
}

function dataLevelLabel(value) {
  return {
    events: "事件数据",
    events_and_freeze_frames: "事件 + 360 定格位置",
    continuous_tracking: "连续位置数据",
    aggregate_statistics: "汇总统计",
  }[value] || value || "数据不足";
}

function chartTitleLabel(value) {
  return {
    "Event map": "足球场事件图",
    "Football event map": "足球场事件图",
    "足球场事件图": "足球场事件图",
    "Touch heatmap": "触球热力图",
    "Touch proxy heatmap": "触球热力图",
    "触球热力图": "触球热力图",
    "Pass network": "传球网络",
    "Completed-pass network": "成功传球网络",
    "成功传球网络": "成功传球网络",
    "Shot map": "射门图",
    "射门图": "射门图",
    "Interaction Field v1": "场面控制力分布",
    "场面控制力分布": "场面控制力分布",
  }[value] || value;
}

function chartDescriptionLabel(title, fallback) {
  return {
    "Event map": "展示所选时段内双方有坐标的事件位置，用于快速识别比赛活动区域。",
    "Football event map": "展示所选时段内主队有坐标的持球事件位置。",
    "足球场事件图": "展示所选时段内主队有坐标的持球事件位置。",
    "Touch heatmap": "以事件中的持球动作作为触球代理，展示球队主要活动区域。",
    "Touch proxy heatmap": "以事件中的持球动作作为触球代理，展示球队主要活动区域。",
    "触球热力图": "以事件中的持球动作作为触球代理，展示球队主要活动区域。",
    "Pass network": "节点为球员平均触球位置，连线为至少两次成功传球的组合。",
    "Completed-pass network": "节点为球员平均触球位置，连线为至少两次成功传球的组合。",
    "成功传球网络": "节点为球员平均触球位置，连线为至少两次成功传球的组合。",
    "Shot map": "展示双方射门位置、结果与数据源自带 xG。",
    "射门图": "展示双方射门位置、结果与数据源自带 xG。",
    "Interaction Field v1": "基于可见球员位置的实验性场面控制力分布，不等同真实控球率。",
    "场面控制力分布": "基于可见球员位置的实验性场面控制力分布，不等同真实控球率。",
  }[title] || fallback;
}

function limitationLabel(value) {
  const known = {
    "Touch counts are event-based proxies rather than optical tracking touches.":
      "触球数来自事件动作代理，不等同于光学追踪记录的全部触球。",
    "This revision describes one selected interval and does not establish long-term player ability.":
      "本结果只描述所选比赛时段，不能据此判断球员长期能力。",
    "The rule-based summary does not use a generative AI model.":
      "当前小结由确定性规则生成，不使用生成式人工智能。",
    "This is a scalar influence model, not a physical fluid-flow field.":
      "场面控制力分布是标量影响模型，不是真实的物理流体场。",
    "StatsBomb 360 is an event-time visible-area snapshot, not continuous tracking.":
      "StatsBomb 360 是事件时刻的可见区域定格位置，不是连续追踪。",
    "The model has not been calibrated as a professional player-evaluation standard.":
      "该模型尚未校准为职业球员评价标准。",
    "StatsBomb 360 was not supplied; position and Interaction Field views are unavailable.":
      "未提供 StatsBomb 360，因此球员站位和场面控制力分布不可用。",
    "Lineups were not supplied; the player list is inferred from event actors.":
      "未提供完整阵容，球员名单仅从事件参与者推断。",
  };
  if (known[value]) return known[value];
  if (value.includes("event-time freeze")) {
    return "位置数据是事件时刻的定格画面，不是连续追踪，不能还原完整跑动过程。";
  }
  if (value.includes("scalar pitch-control estimate")) {
    return "场面控制力是标量估计，不是真实物理流体场。";
  }
  if (value.includes("calculated independently")) {
    return "每个关键帧独立计算，帧与帧之间不插值控制力。";
  }
  if (value.includes("non-actor freeze-frame points")) {
    return "除事件执行者外，多数定格位置点没有稳定球员身份或姓名。";
  }
  if (value.includes("not inferred from anonymous")) {
    return "匿名事件快照不推断球员速度、朝向或连续轨迹。";
  }
  if (value.includes("Global movement defaults")) {
    return "缺少 tracking 或阵容位置证据的球员使用全局移动参数，并已标注来源。";
  }
  if (value.includes("broadcast-view extrapolations")) {
    return "部分球员位置来自广播画面外推断，其个人控制范围是估计值；队级合成公式未改变。";
  }
  if (value.includes("expected on-field players are visible")) {
    return value.replace(
      /Only (\d+) of 22 expected on-field players are visible in this frame\./,
      "当前帧只真实可见 $1/22 名在场球员。",
    );
  }
  if (value.includes("all players exceeded max_reach")) {
    return value.replace(
      /At (\d+) grid cells all players exceeded max_reach; the nearest player was retained only to preserve probability normalization\./,
      "$1 个网格离全部可见球员均超过最大作用距离，仅保留最近球员以维持概率归一。",
    );
  }
  if (value.includes("imputation was requested but not applied")) {
    return "已请求缺位补全，但匿名 360 点无法跨快照可靠关联，因此没有执行补位。";
  }
  if (value.includes("tactical position estimates")) {
    return "镜头外补位是战术合理性估计，不是真实位置还原；补位点均使用虚线和低透明度。";
  }
  if (value.includes("Role imputer library is unavailable")) {
    return "本机没有通过门槛的战术结构模型，当前仅可使用 L0 历史位置基线。";
  }
  if (value.includes("StatsBomb downstream gate")) {
    return "战术结构模型尚未通过 StatsBomb 下游回归门槛，已自动回退 L0。";
  }
  if (value.includes("velocity") || value.includes("speed")) {
    return "当前数据缺少可靠速度信息，速度相关图层不可用或仅供实验观察。";
  }
  if (value.includes("orientation") || value.includes("direction")) {
    return "当前数据缺少球员朝向信息，方向权重不能被真实观测验证。";
  }
  return value;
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
    container.innerHTML = '<p class="muted">当前分类没有可评分的研究片段。</p>';
    return;
  }
  container.innerHTML = selected.map((moment) => {
    const reviews = reviewsForMoment(moment);
    const reasonLabels = (moment.reason_labels || []).slice(0, 4);
    const reviewLabel = reviews.length
      ? `${feedbackRatingLabel(reviews[0].rating)} · ${reviews.length}条`
      : "尚未复核";
    return `
      <article class="research-card-shell">
      <button type="button" class="research-card ${activeMomentEventId === moment.event_id ? "active" : ""}"
        data-event-id="${escapeHtml(moment.event_id)}">
        <span class="research-card-head">
          <span class="research-time">${escapeHtml(moment.clock)}</span>
          <span class="research-score"><strong>${formatScore(moment.importance_score)}</strong><small>规则评分</small></span>
        </span>
        <span class="research-card-title">${escapeHtml(moment.category_label || eventTypeLabel(moment.event_type))}</span>
        <span class="research-card-player">${escapeHtml(moment.team || "球队未知")} · ${escapeHtml(moment.player || "球员未知")}</span>
        <span class="research-reasons">
          ${reasonLabels.map((reason) => `<i>${escapeHtml(reason)}</i>`).join("")}
        </span>
        <span class="research-summary">${escapeHtml(moment.summary || "建议结合比赛画面复核。")}</span>
        <span class="research-review ${reviews.length ? "reviewed" : ""}">${escapeHtml(reviewLabel)}</span>
      </button>
      ${moment.event_type === "Shot" ? `<button type="button" class="pitch-control-trigger" data-event-id="${escapeHtml(moment.event_id)}">控制力渲染</button>` : ""}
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
    `正在计算 ${moment.clock} 的独立控制力图层…`;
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
  status.textContent = "正在读取关键帧并计算控制力…";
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
    status.textContent = `数据不足：${payload.reason || "该事件没有可用位置快照"}`;
    return;
  }
  document.getElementById("pitch-control-visible").textContent =
    `可见球员 ${payload.visible_player_count}/${payload.total_expected}`;
  document.getElementById("pitch-control-observed").textContent =
    `实测球员 ${payload.observed_player_count ?? payload.visible_player_count}/${payload.visible_player_count}`;
  document.getElementById("pitch-control-source").textContent =
    `参数来源：${calibrationSourceLabel(payload.calibration_source)}`;
  const frame = payload.frames?.[0] || {};
  document.getElementById("pitch-control-frame-source").textContent =
    `帧来源：${frameSourceLabel(frame.frame_source)}`;
  document.getElementById("pitch-control-event").textContent =
    `关键事件：${formatPreciseClock(frame.elapsed_seconds)} ${eventTypeLabel(frame.event_type)} · ${frame.player || "球员未知"}`;
  const playerSelect = document.getElementById("pitch-control-player");
  playerSelect.innerHTML = payload.players.map((player, index) => {
    let label = player.name
      ? `${player.name}${player.jersey_number ? ` #${player.jersey_number}` : ""}`
      : `匿名可见球员 ${index + 1}`;
    if (player.imputed) {
      const uncertainty = Number(player.uncertainty_radius);
      label += Number.isFinite(uncertainty) && uncertainty > 0
        ? ` · 战术推测 ±${uncertainty.toFixed(1)}米`
        : " · 历史位置推测";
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
    ? `；角色模型不确定度 ${Math.min(...uncertaintyValues).toFixed(1)}–${Math.max(...uncertaintyValues).toFixed(1)} 米`
    : "";
  status.textContent = payload.imputed_player_count
    ? `已明确标记 ${payload.imputed_player_count} 名战术推测位置，其中 ${roleImputed.length} 名来自角色模型${uncertaintyText}；补位速度按 70% 处理。`
    : extrapolatedCount
      ? `${extrapolatedCount} 名球员为画面外推断位置，个人位置以低透明度虚线标记；队级公式保持不变。`
    : fallbackCells
      ? `${fallbackCells} 个远离全部可见球员的网格使用最近球员归一化回退，详见限制说明。`
      : "关键帧控制力计算完成。";
  renderPitchControlCanvas();
}

function calibrationSourceLabel(value) {
  return {
    tracking: "tracking 实测标定",
    position_prior: "位置先验",
    global_default: "全局默认",
  }[value] || "数据不足";
}

function frameSourceLabel(value) {
  return {
    tracking: "连续 tracking 观测",
    statsbomb_360: "StatsBomb 360 定格位置",
    embedded_shot_freeze_frame: "shot.freeze_frame 回退",
  }[value] || value || "数据不足";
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
  drawPitchControlField(context, canvas, field, colorMode);
  drawPitchLines(context, canvas.width, canvas.height);
  drawPitchControlPlayers(context, canvas, payload.players);
  drawPitchControlEvent(context, canvas, payload.frames?.[0]);
}

function drawPitchControlField(context, canvas, field, colorMode) {
  drawPitchBackground(context, canvas.width, canvas.height);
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
      const color = scalarColor(Number(field[row][column]) || 0, colorMode);
      const offset = (row * columns + column) * 4;
      image.data[offset] = color[0];
      image.data[offset + 1] = color[1];
      image.data[offset + 2] = color[2];
      image.data[offset + 3] = color[3];
    }
  }
  offscreenContext.putImageData(image, 0, 0);
  context.drawImage(offscreen, 0, 0, canvas.width, canvas.height);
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
      context.fillText(`补位 ${index + 1}`, point.x + 10, point.y - 9);
    } else if (player.observed === false) {
      context.fillStyle = "#ffffff";
      context.fillText(`推断 ${index + 1}`, point.x + 10, point.y - 9);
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
  document.getElementById("moment-index-count").textContent =
    String(selected.length);
  if (!selected.length) {
    container.innerHTML = '<p class="muted">当前分类没有可回看的事件。</p>';
    return;
  }
  container.innerHTML = selected.map((moment) => `
    <button type="button" class="moment-item ${activeMomentEventId === moment.event_id ? "active" : ""}"
      data-moment-id="${escapeHtml(moment.moment_id)}" data-event-id="${escapeHtml(moment.event_id)}">
      <span class="moment-time">${escapeHtml(moment.clock)}</span>
      <span class="moment-copy">
        <strong>${escapeHtml(moment.category_label)} · ${escapeHtml(moment.player || "球员未知")}</strong>
        <span>${escapeHtml(moment.team || "球队未知")} · ${escapeHtml(eventDetailLabel(moment.detail || ""))}</span>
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
      "回放数据尚未加载完成，关键事件已保留在索引中。";
    return;
  }
  stopPlayback();
  activeMomentEventId = moment.event_id || null;
  document.getElementById("feedback-target").textContent =
    `当前评价目标：${moment.clock} ${moment.category_label || eventTypeLabel(moment.event_type)} · ${moment.player || "球员未知"}。`;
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
    document.getElementById("play-pause").textContent = "暂停";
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
  animationMessage.textContent = `正在读取 ${moment.clock} 前后的全部真实事件快照…`;
  const payload = await apiFetch(
    `/api/football/analyses/${analysisId}/dense-segment?${query.toString()}`,
  );
  if (!payload.available || !payload.frames?.length) {
    animationMessage.textContent =
      `高密度片段数据不足：${payload.reason || "当前时间窗没有可用位置快照"}，已返回全场抽样回放。`;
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
    `高密度片段 ${formatMatchClock(payload.window_start)}–${formatMatchClock(payload.window_end)}`;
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
  animationMessage.textContent =
    `高密度事件快照模式：${payload.frame_count} 个真实快照，完整保留 ${payload.event_chain.length} 条事件。`;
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
    ["真实快照", payload.frame_count],
    ["不同观测时间", payload.distinct_timestamp_count],
    ["最大观测间隔", formatSeconds(payload.maximum_gap_seconds)],
    ["平均观测间隔", formatSeconds(payload.average_gap_seconds)],
    [
      "每帧可见球员",
      coverage.visible_player_count_min === null
        ? "数据不足"
        : `${coverage.visible_player_count_min}–${coverage.visible_player_count_max}`,
    ],
    [
      "执行者姓名覆盖",
      coverage.actor_name_coverage_rate === null
        ? "数据不足"
        : `${(coverage.actor_name_coverage_rate * 100).toFixed(0)}%`,
    ],
    [
      "匿名球员观测点",
      coverage.anonymous_player_observation_count
        ?? coverage.anonymous_player_count
        ?? 0,
    ],
    ["shot.freeze_frame 回退", coverage.shot_freeze_frame_fallback_count ?? 0],
    ["连续 tracking", coverage.continuous_tracking ? "是" : "否"],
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
        event.recipient ? `接球：${event.recipient}` : null,
        event.shot_outcome ? `结果：${event.shot_outcome}` : null,
        event.xg !== null ? `xG ${Number(event.xg).toFixed(3)}` : null,
        event.possession_id !== null ? `控球 ${event.possession_id}` : null,
      ].filter(Boolean).join(" · ");
      return `
        <button type="button" class="dense-event-item" data-dense-event-id="${escapeHtml(event.event_id)}">
          <span class="dense-event-clock">${escapeHtml(formatPreciseClock(event.elapsed_seconds))}</span>
          <span class="dense-event-copy">
            <strong>${escapeHtml(event.stage_label || eventTypeLabel(event.event_type))}</strong>
            <span>${escapeHtml(details || "事件信息有限")}</span>
            ${event.has_replay_frame ? '<span class="snapshot-badge">有真实快照</span>' : ""}
          </span>
        </button>
      `;
    }).join("")
    : '<p class="muted">当前时间窗没有事件记录。</p>';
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
  document.getElementById("clip-range").textContent = "未选择片段";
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
    `已返回全场抽样回放，共 ${animationState.manifest.total_frames} 帧。`;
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
    `关键片段 ${formatMatchClock(animationState.clipStart)}–${formatMatchClock(animationState.clipEnd)}`;
  await jumpToTime(animationState.clipStart);
  document.getElementById("animation-message").textContent =
    `当前事件缺少可用高密度快照，正在使用全场抽样回放。`;
}

function renderPlayerProfiles(profiles) {
  const select = document.getElementById("player-select");
  if (!profiles.length) {
    select.innerHTML = '<option value="">当前数据不支持球员视图</option>';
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
      '<p class="muted">数据不足</p>';
    document.getElementById("player-key-events").innerHTML =
      '<p class="muted">数据不足</p>';
    return;
  }
  drawPlayerHeatmap(context, canvas, profile.touch_points || []);
  drawPitchLines(context, canvas.width, canvas.height);
  const directions = profile.pass_directions || [];
  const maximum = Math.max(1, ...directions.map((row) => row.attempted));
  document.getElementById("player-pass-directions").innerHTML = directions
    .map((row) => `
      <div class="direction-row">
        <span>${escapeHtml(row.label)}</span>
        <div class="direction-track"><div class="direction-fill" style="width:${row.attempted / maximum * 100}%"></div></div>
        <span class="direction-value">${row.completed}/${row.attempted}</span>
      </div>
    `).join("");
  const keyEvents = profile.key_events || [];
  document.getElementById("player-key-events").innerHTML = keyEvents.length
    ? keyEvents.map((event) => `
      <button type="button" class="player-event" data-event-id="${escapeHtml(event.event_id || "")}">
        <span class="event-clock">${escapeHtml(event.clock)}</span>
        <span class="event-kind">${escapeHtml(event.label)}</span>
        <span>${escapeHtml(eventDetailLabel(event.detail || ""))}</span>
      </button>
    `).join("")
    : '<p class="muted">该球员在所选时段没有射门、失误或被过记录。</p>';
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

function eventDetailLabel(value) {
  return {
    Goal: "进球",
    Saved: "被扑出",
    "Off T": "射偏",
    Blocked: "被封堵",
    Wayward: "偏离目标",
    Post: "击中门框",
    Pass: "传球未成功",
    Miscontrol: "停球失误",
    Dispossessed: "被断球",
    Error: "明确失误",
  }[value] || value;
}

function eventTypeLabel(value) {
  return {
    Pass: "传球",
    Shot: "射门",
    Carry: "带球",
    Dribble: "过人",
    Pressure: "施压",
    Miscontrol: "停球失误",
    Dispossessed: "被断球",
    "Ball Receipt*": "接球",
    "Goal Keeper": "门将动作",
  }[value] || value;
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
    animationMessage.textContent = "正在加载回放索引…";
    const manifest = await apiFetch(
      `/api/football/analyses/${analysisId}/animation/manifest`,
    );
    if (!manifest.total_frames || !manifest.chunks?.length) {
      throw new Error("当前数据没有可用的回放帧。");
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
    animationMessage.textContent =
      `共 ${manifest.total_frames} 帧，分为 ${manifest.chunks.length} 个片段。`;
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
  document.getElementById("data-mode-badge").textContent = {
    continuous_tracking: "连续位置数据",
    dense_event_snapshot: "高密度事件快照模式",
    event_snapshot: "全场抽样回放",
  }[manifest.data_mode] || "事件时刻定格位置";
  document.getElementById("fps-badge").textContent =
    manifest.estimated_fps
      ? `估计 ${manifest.estimated_fps} 帧/秒`
      : "不适用连续帧率";
  const smoothing = manifest.model_parameters?.kinematics?.position_smoothing;
  document.getElementById("smoothing-badge").textContent =
    manifest.data_mode === "dense_event_snapshot"
      ? "快照之间不插值"
      : smoothing
        ? `位置平滑：${smoothing}`
        : "速度平滑数据不足";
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
      ? "用角色模型把每帧补全到 22 人，补位以虚线低透明度标记"
      : "仅 StatsBomb 360 事件快照回放支持缺位补全。";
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
      ? "事件定格位置没有连续速度观测。"
      : "当前位置数据质量不足以稳定汇总速度。";
  }
  return "当前数据不支持这一图层。";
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
    throw new Error("回放片段编号超出可用范围。");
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
  if (!silent) animationMessage.textContent = `正在加载片段 ${index + 1} / ${manifest.chunks.length}…`;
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
        animationMessage.textContent = `片段加载失败：${error.message}`;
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
  const canvas = document.getElementById("interaction-animation");
  const context = canvas.getContext("2d");
  drawPitchBackground(context, canvas.width, canvas.height);
  const displayMode = document.getElementById("display-mode").value;
  const showScalar = ["scalar", "scalar_vector"].includes(displayMode)
    && document.getElementById("layer-scalar").checked;
  const showVector = ["vector", "scalar_vector"].includes(displayMode)
    && document.getElementById("layer-vector").checked;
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
      frame.event.phase ? `阶段：${frame.event.phase}` : null,
    ].filter(Boolean).join(" · ")
    : "位置数据帧";
  const visiblePlayers = frame.players.filter(
    (player) => player.position_valid !== false,
  );
  const observedPlayers = visiblePlayers.filter((player) => !player.imputed);
  const imputedCount = visiblePlayers.length - observedPlayers.length;
  const namedPlayers = visiblePlayers.filter(
    (player) => Boolean(player.player_name),
  );
  document.getElementById("frame-name-coverage").textContent =
    `可确认姓名 ${namedPlayers.length} / ${visiblePlayers.length}`;
  const observedElement = document.getElementById("frame-observed-count");
  if (imputedCount || animationImputeEnabled()) {
    observedElement.hidden = false;
    observedElement.textContent = imputedCount
      ? `本帧实测 ${observedPlayers.length}/22 · 虚线补位 ${imputedCount} 名`
      : `本帧实测 ${observedPlayers.length}/22`;
  } else {
    observedElement.hidden = true;
  }
  document.getElementById("frame-source").textContent =
    `帧来源：${frameSourceLabel(frame.frame_source)}`;
  const gapElement = document.getElementById("frame-gap");
  const gap = Number(frame.gap_from_previous_seconds);
  if (Number.isFinite(gap)) {
    gapElement.textContent = gap > Number(animationState.denseSegment?.gap_warning_seconds || 1.5)
      ? `观测间隔 ${gap.toFixed(3)} 秒，中间运动未知`
      : `与上一观测帧间隔 ${gap.toFixed(3)} 秒`;
    gapElement.classList.toggle(
      "gap-warning",
      gap > Number(animationState.denseSegment?.gap_warning_seconds || 1.5),
    );
  } else {
    gapElement.textContent = animationState.playbackMode === "dense"
      ? "片段首个真实快照"
      : "观测间隔：按抽样索引";
    gapElement.classList.remove("gap-warning");
  }
  const qualityElement = document.getElementById("frame-quality");
  if (frame.quality_notes?.length) {
    qualityElement.textContent =
      `位置覆盖提示：当前仅 ${observedPlayers.length} 名实测可见球员`;
    qualityElement.classList.add("gap-warning");
  } else {
    qualityElement.textContent = imputedCount
      ? `位置覆盖：实测 ${observedPlayers.length} 名 + 虚线补位 ${imputedCount} 名`
      : `位置覆盖：${visiblePlayers.length} 名可见球员`;
    qualityElement.classList.remove("gap-warning");
  }
  document.getElementById("frame-counter").textContent =
    `帧 ${globalIndex + 1} / ${manifest.total_frames}`;
  const observationBadge = document.getElementById("observation-badge");
  observationBadge.textContent = frame.is_interpolated ? "插值帧" : "观测帧";
  observationBadge.className = `status-pill ${frame.is_interpolated ? "interpolated" : "observed"}`;
  highlightDenseEventChain(frame.linked_event_ids || [frame.event_id]);
}

function frameSourceLabel(value) {
  return {
    tracking: "连续 tracking 观测",
    statsbomb_360: "StatsBomb 360 定格位置",
    embedded_shot_freeze_frame: "shot.freeze_frame 回退",
    continuous_tracking: "连续 tracking 观测",
  }[value] || (value ? String(value) : "原回放数据");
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
        ? "补位"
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
  if (button) button.textContent = "播放";
}

function togglePlayback() {
  if (!animationState.manifest) return;
  animationState.playing = !animationState.playing;
  document.getElementById("play-pause").textContent =
    animationState.playing ? "暂停" : "播放";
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
    `片段 ${formatMatchClock(animationState.clipStart)}–${formatMatchClock(animationState.clipEnd)}`;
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
  return Number.isFinite(number) ? `${number.toFixed(3)} 秒` : "数据不足";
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
    ? "正在按角色模型补全每帧缺位球员…"
    : "已恢复仅实测快照。";
  try {
    await selectChunk(animationState.chunkIndex, animationState.frameIndex);
    const chunk = currentChunk();
    if (enabled && chunk?.imputation) {
      const info = chunk.imputation;
      const methodLabel = {
        role_model: "角色模型",
        dead_reckoning: "历史位置死推",
      }[info.primary_method] || "角色模型";
      animationMessage.textContent = info.applied
        ? `本片段已明确标记 ${info.imputed_player_total} 个战术推测位置（${methodLabel}，补位速度按 70% 处理）。`
        : "本片段阵容或身份证据不足，未执行补位。";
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
  uploadMessage.textContent = "正在校验位置数据并建立回放片段…";
  try {
    const response = await apiFetch(
      `/api/football/analyses/${analysisId}/tracking`,
      {method: "POST", body: data},
    );
    uploadMessage.textContent =
      `已导入 ${response.quality.total_frame_count} 帧；估计帧率 ${response.quality.estimated_fps || "未知"}。`;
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
    document.getElementById("feedback-count").textContent =
      `${rows.length} 条评价`;
    document.getElementById("feedback-body").innerHTML = rows.length
      ? rows.map((row) => `<tr class="feedback-row" data-feedback-id="${escapeHtml(row.feedback_id)}">
          <td>${escapeHtml(feedbackTargetLabel(row))}</td>
          <td>${escapeHtml(feedbackRatingLabel(row.rating))}</td>
          <td>${escapeHtml(row.notes || "—")}</td>
          <td>${escapeHtml(new Date(row.created_at).toLocaleString())}</td>
        </tr>`).join("")
      : '<tr><td colspan="4" class="muted">暂无人工评价。</td></tr>';
    document.querySelectorAll(".feedback-row").forEach((tableRow) => {
      tableRow.addEventListener("click", () => {
        const row = rows.find(
          (item) => item.feedback_id === tableRow.dataset.feedbackId,
        );
        if (row) playFeedbackRecord(row, tableRow);
      });
    });
    renderMomentResearchCards(
      analysisResult?.metrics?.key_moment_research_cards || [],
    );
  } catch (error) {
    document.getElementById("feedback-message").textContent = error.message;
  }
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
      "这条旧评价缺少可跳转的时间信息。";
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
    `评价片段 ${formatMatchClock(animationState.clipStart)}–${formatMatchClock(animationState.clipEnd)}`;
  await jumpToTime(start);
}

function feedbackTargetLabel(row) {
  if (row.start_time !== null && row.end_time !== null) {
    return `${formatMatchClock(row.start_time)}–${formatMatchClock(row.end_time)}`;
  }
  return row.frame_id ? `帧 ${row.frame_id}` : formatMatchClock(row.start_time);
}

function feedbackRatingLabel(value) {
  return {
    matches_tactical_intuition: "符合战术直觉",
    partially_matches: "部分符合",
    does_not_match: "不符合",
    insufficient_data: "数据不足",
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
    feedbackMessage.textContent = "请先加载一个回放帧，再保存评价。";
    return;
  }
  const form = event.currentTarget;
  const hasClip = animationState.clipStart !== null && animationState.clipEnd !== null;
  const payload = {
    revision: manifest.revision,
    frame_id: activeMomentEventId
      || (frame.frame_id ? String(frame.frame_id) : null),
    start_time: hasClip
      ? animationState.clipStart
      : Number(frame.timestamp),
    end_time: hasClip
      ? animationState.clipEnd
      : Number(frame.timestamp),
    model_parameters: manifest.model_parameters || {},
    rating: form.elements.rating.value,
    notes: form.elements.notes.value || null,
  };
  feedbackMessage.textContent = "正在保存评价…";
  try {
    await apiFetch(`/api/football/analyses/${analysisId}/model-feedback`, {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(payload),
    });
    form.elements.notes.value = "";
    feedbackMessage.textContent =
      "评价已保存为定性复核证据，不代表模型已自动验证。";
    await loadFeedback();
  } catch (error) {
    feedbackMessage.textContent = error.message;
  }
});

loadAnalysis();
