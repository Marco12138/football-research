const analyses = [
  { id: "dd103238-f891-4d91-9978-8bb5dd9b12eb", label: "勒沃库森 1–1 多特蒙德 · 德甲 2023/24" },
  { id: "6754b5ca-bb8c-41c9-8363-f0f5cb553dce", label: "葡萄牙 2–1 捷克 · Euro 2024" }
];

const figures = [
  { id: "interaction_field", title: "场面控制力分布", caption: "基于 200 个 StatsBomb 360 事件时刻定格画面聚合，只用于定位值得复盘的空间区域。" },
  { id: "event_map", title: "足球场事件图", caption: "展示所选全场时段内有坐标的持球事件位置。" },
  { id: "touch_heatmap", title: "触球热力图", caption: "以事件中的持球动作作为触球代理，呈现球队主要活动区域。" },
  { id: "pass_network", title: "成功传球网络", caption: "节点为球员平均触球位置，连线表示至少两次成功传球的组合。" },
  { id: "shot_map", title: "双方射门图", caption: "展示双方射门位置、结果及数据源自带的 xG。" }
];

const state = {
  analysisId: analyses[0].id,
  result: null,
  animation: null,
  frameIndex: 0,
  timer: null,
  playing: false,
  figureIndex: 0
};

const $ = selector => document.querySelector(selector);
const formatNumber = value => Number(value || 0).toLocaleString("zh-CN");
const escapeHtml = value => String(value ?? "—").replace(/[&<>'"]/g, char => ({"&":"&amp;","<":"&lt;",">":"&gt;","'":"&#39;",'"':"&quot;"}[char]));

function formatClock(seconds) {
  const safe = Math.max(0, Number(seconds || 0));
  const minutes = Math.floor(safe / 60);
  const remainder = safe - minutes * 60;
  return `${String(minutes).padStart(2, "0")}:${remainder.toFixed(1).padStart(4, "0")}`;
}

async function loadAnalysis(analysisId) {
  stopPlayback();
  state.analysisId = analysisId;
  state.frameIndex = 0;
  document.body.classList.add("loading");
  try {
    const base = `/data/${analysisId}`;
    const [resultResponse, animationResponse] = await Promise.all([
      fetch(`${base}/result.json`),
      fetch(`${base}/animation.json`)
    ]);
    if (!resultResponse.ok || !animationResponse.ok) throw new Error("分析快照加载失败");
    state.result = await resultResponse.json();
    state.animation = await animationResponse.json();
    renderAll();
  } catch (error) {
    $("#moment-list").innerHTML = `<p class="boundary-note">${escapeHtml(error.message)}。请稍后刷新页面。</p>`;
  } finally {
    document.body.classList.remove("loading");
  }
}

function renderAll() {
  renderOverview();
  renderPriorities();
  renderMoments();
  renderReplay();
  renderFigures();
  renderPlayers();
  renderFindings();
}

function renderPriorities() {
  const moments = (state.result.metrics.key_moment_research_cards || []).slice(0, 3);
  const container = $("#priority-cards");
  if (!moments.length) {
    container.innerHTML = `<p class="boundary-note">当前数据没有可评分的关键时刻。</p>`;
    return;
  }
  container.innerHTML = moments.map((moment, index) => `
    <article class="priority-card">
      <div class="priority-card-head"><span>${String(index + 1).padStart(2, "0")}</span><strong>${escapeHtml(moment.clock)}</strong><small>${Number(moment.importance_score || 0).toFixed(1)} 规则评分</small></div>
      <h3>${escapeHtml(moment.category_label || moment.event_type || "关键事件")}</h3>
      <p class="priority-player">${escapeHtml(moment.team)} · ${escapeHtml(moment.player)}</p>
      <dl>
        <div><dt>发生了什么</dt><dd>${escapeHtml(moment.summary || "建议结合前后事件复核。")}</dd></div>
        <div><dt>为什么值得看</dt><dd>${escapeHtml((moment.reason_labels || []).slice(0, 3).join("、") || "规则筛选为高优先级片段")}</dd></div>
        <div><dt>训练复核</dt><dd>${escapeHtml(trainingQuestion(moment))}</dd></div>
      </dl>
      <button type="button" class="priority-replay" data-index="${index}">回看这个片段</button>
    </article>`).join("");
  container.onclick = event => {
    const button = event.target.closest(".priority-replay");
    if (!button) return;
    const index = Number(button.dataset.index);
    selectMoment(index, moments);
    document.getElementById("replay").scrollIntoView({behavior: "smooth", block: "start"});
  };
}

function trainingQuestion(moment) {
  const codes = new Set(moment.reason_codes || []);
  if (codes.has("turnover_leading_to_shot")) return "复核丢球后的第一反应、纵深保护和延缓进攻是否及时。";
  if (codes.has("goal") || codes.has("shot")) return "复核射门前的禁区保护、持球压力和第二落点责任。";
  if (codes.has("progressive_pass") || codes.has("final_third_entry")) return "复核推进线路为何被打开，以及中后场能否更早封锁。";
  if (codes.has("interaction_field_change")) return "复核动作前后阵型间距与弱侧保护是否同步。";
  return "结合前后动作复核站位、沟通和下一步选择。";
}
function renderOverview() {
  const { match, metrics } = state.result;
  $("#match-title").innerHTML = `${escapeHtml(match.home_team)} <span>${match.home_score}–${match.away_score}</span> ${escapeHtml(match.away_team)}`;
  $("#match-meta").textContent = `${match.match_date || "日期未知"} · ${match.competition || "赛事未知"} ${match.season || ""} · 全场 · match_id ${match.match_id}`;
  $("#kpi-events").textContent = formatNumber(metrics.event_count);
  $("#kpi-passes").textContent = formatNumber(metrics.pass_count);
  $("#kpi-completed").textContent = formatNumber(metrics.completed_pass_count);
  $("#kpi-shots").textContent = formatNumber(metrics.shot_count);
  $("#kpi-frames").textContent = formatNumber(state.animation.frame_count_used);
  $("#team-metrics").innerHTML = metrics.teams.map(team => `
    <tr><th>${escapeHtml(team.team)}</th><td>${team.passes}</td><td>${(team.pass_completion_rate * 100).toFixed(1)}%</td><td>${team.shots}</td><td>${team.goals}</td><td>${team.xg.toFixed(2)}</td><td>${team.progressive_passes}</td><td>${team.final_third_entries}</td></tr>`).join("");
  $("#csv-download").href = `/data/${state.analysisId}/key_moments.csv`;
  $("#report-download").href = `/data/${state.analysisId}/report.md`;
}

function renderMoments() {
  const moments = (state.result.metrics.key_moment_research_cards || []).slice(0, 5);
  const list = $("#moment-list");
  list.innerHTML = moments.map((moment, index) => `
    <button class="moment-button${index === 0 ? " active" : ""}" data-index="${index}" role="listitem">
      <span class="moment-time">${escapeHtml(moment.clock)}</span>
      <span class="moment-main"><strong>${escapeHtml(moment.category_label)} · ${escapeHtml(moment.player)}</strong><span>${escapeHtml(moment.team)}</span></span>
      <span class="moment-score"><strong>${moment.importance_score.toFixed(1)}</strong><small>规则评分</small></span>
    </button>`).join("");
  list.onclick = event => {
    const button = event.target.closest(".moment-button");
    if (button) selectMoment(Number(button.dataset.index), moments);
  };
  if (moments.length) selectMoment(0, moments);
}

function selectMoment(index, moments = state.result.metrics.key_moment_research_cards.slice(0, 5)) {
  const moment = moments[index];
  document.querySelectorAll(".moment-button").forEach((button, i) => button.classList.toggle("active", i === index));
  $("#moment-detail").innerHTML = `
    <p class="eyebrow">${escapeHtml(moment.clock)} · ${escapeHtml(moment.category_label)}</p>
    <h3>${escapeHtml(moment.player)}</h3>
    <p><strong>${escapeHtml(moment.team)}</strong> · ${moment.importance_score.toFixed(2)} 规则评分</p>
    <div class="reason-list">${(moment.reason_labels || []).slice(0, 5).map(reason => `<span>${escapeHtml(reason)}</span>`).join("")}</div>
    <p>${escapeHtml(moment.summary)}</p>
    <small>此处展示规则化复盘建议，不构成模型有效性证明。</small>`;
  const nearest = nearestFrameIndex(moment.elapsed_seconds);
  if (nearest >= 0) {
    state.frameIndex = nearest;
    renderReplayFrame();
  }
}

function nearestFrameIndex(elapsedSeconds) {
  const frames = state.animation?.frames || [];
  if (!frames.length) return -1;
  let best = 0;
  let distance = Infinity;
  frames.forEach((frame, index) => {
    const current = Math.abs(frame.elapsed_seconds - elapsedSeconds);
    if (current < distance) { best = index; distance = current; }
  });
  return best;
}

function drawPitch(ctx, width, height) {
  ctx.clearRect(0, 0, width, height);
  ctx.fillStyle = "#174a34";
  ctx.fillRect(0, 0, width, height);
  ctx.strokeStyle = "rgba(255,255,255,.78)";
  ctx.lineWidth = 2;
  ctx.strokeRect(12, 12, width - 24, height - 24);
  ctx.beginPath(); ctx.moveTo(width / 2, 12); ctx.lineTo(width / 2, height - 12); ctx.stroke();
  ctx.beginPath(); ctx.arc(width / 2, height / 2, height * 0.115, 0, Math.PI * 2); ctx.stroke();
  const boxW = width * 0.14, boxH = height * 0.5;
  ctx.strokeRect(12, (height - boxH) / 2, boxW, boxH);
  ctx.strokeRect(width - 12 - boxW, (height - boxH) / 2, boxW, boxH);
}

function renderReplay() {
  const frames = state.animation.frames || [];
  $("#replay-range").max = Math.max(0, frames.length - 1);
  $("#replay-range").value = state.frameIndex;
  $("#replay-model").textContent = `${state.animation.parameters.model_version || "v1"} · ${state.animation.model_name || "Interaction Field"}`;
  renderReplayFrame();
}

function renderReplayFrame() {
  const frames = state.animation?.frames || [];
  const frame = frames[state.frameIndex];
  if (!frame) return;
  const canvas = $("#replay-canvas");
  const ctx = canvas.getContext("2d");
  const width = canvas.width, height = canvas.height;
  drawPitch(ctx, width, height);

  const field = frame.advantage_field || [];
  const rows = field.length;
  const cols = rows ? field[0].length : 0;
  if (rows && cols) {
    const cellW = (width - 24) / cols;
    const cellH = (height - 24) / rows;
    field.forEach((row, y) => row.forEach((value, x) => {
      const alpha = Math.min(0.55, Math.abs(value) * 0.55);
      ctx.fillStyle = value >= 0 ? `rgba(210,56,48,${alpha})` : `rgba(38,104,168,${alpha})`;
      ctx.fillRect(12 + x * cellW, 12 + y * cellH, cellW + 0.5, cellH + 0.5);
    }));
  }

  const sx = x => 12 + (Number(x) / 120) * (width - 24);
  const sy = y => 12 + (Number(y) / 80) * (height - 24);
  const home = state.animation.teams.home;
  (frame.players || []).forEach(player => {
    ctx.beginPath();
    ctx.fillStyle = player.team === home ? "#f6d253" : "#62b3ea";
    ctx.strokeStyle = "#10231a";
    ctx.lineWidth = 2;
    ctx.arc(sx(player.x), sy(player.y), player.actor ? 9 : 6, 0, Math.PI * 2);
    ctx.fill(); ctx.stroke();
  });
  if (frame.ball) {
    ctx.beginPath(); ctx.fillStyle = "#ffffff"; ctx.strokeStyle = "#111"; ctx.arc(sx(frame.ball.x), sy(frame.ball.y), 4.5, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
  }
  if (frame.ball && frame.event_end) {
    ctx.beginPath(); ctx.strokeStyle = "#ffffff"; ctx.lineWidth = 2.5; ctx.moveTo(sx(frame.ball.x), sy(frame.ball.y)); ctx.lineTo(sx(frame.event_end.x), sy(frame.event_end.y)); ctx.stroke();
  }
  $("#replay-time").textContent = formatClock(frame.elapsed_seconds);
  $("#replay-event").textContent = `${frame.event_team || "球队未知"} · ${frame.event_player || "执行者未知"}${frame.event_recipient ? ` → ${frame.event_recipient}` : ""} · ${frame.event_type || "事件"}`;
  $("#replay-frame").textContent = `${state.frameIndex + 1} / ${frames.length}`;
  $("#replay-players").textContent = `${(frame.players || []).length} 人`;
  $("#replay-range").value = state.frameIndex;
}

function playbackStep() {
  if (!state.playing) return;
  const frames = state.animation.frames || [];
  if (state.frameIndex >= frames.length - 1) state.frameIndex = 0;
  else state.frameIndex += 1;
  renderReplayFrame();
  const speed = Number($("#replay-speed").value || 1);
  const current = frames[state.frameIndex];
  const next = frames[state.frameIndex + 1];
  const observedGap = next ? Math.max(0.25, Math.min(1.5, next.elapsed_seconds - current.elapsed_seconds)) : 0.5;
  state.timer = window.setTimeout(playbackStep, observedGap * 1000 / speed);
}

function stopPlayback() {
  state.playing = false;
  if (state.timer) window.clearTimeout(state.timer);
  state.timer = null;
  const button = $("#replay-play");
  if (button) button.textContent = "播放";
}

function renderFigures() {
  const tabs = $("#figure-tabs");
  tabs.innerHTML = figures.map((figure, index) => `<button class="${index === state.figureIndex ? "active" : ""}" role="tab" data-index="${index}">${figure.title}</button>`).join("");
  tabs.onclick = event => {
    const button = event.target.closest("button");
    if (button) { state.figureIndex = Number(button.dataset.index); renderFigure(); }
  };
  renderFigure();
}

function renderFigure() {
  const figure = figures[state.figureIndex];
  document.querySelectorAll(".figure-tabs button").forEach((button, index) => button.classList.toggle("active", index === state.figureIndex));
  $("#figure-image").src = `/data/${state.analysisId}/figures/${figure.id}.png`;
  $("#figure-image").alt = figure.title;
  $("#figure-title").textContent = figure.title;
  $("#figure-caption").textContent = figure.caption;
}

function renderPlayers() {
  const profiles = state.result.metrics.player_profiles || [];
  $("#player-select").innerHTML = profiles.map((profile, index) => `<option value="${index}">${escapeHtml(profile.player_name)} · ${escapeHtml(profile.team)}</option>`).join("");
  $("#player-select").onchange = event => renderPlayer(Number(event.target.value));
  if (profiles.length) renderPlayer(0);
}

function renderPlayer(index) {
  const profile = state.result.metrics.player_profiles[index];
  if (!profile) return;
  $("#player-name").textContent = profile.player_name;
  $("#player-team").textContent = `${profile.team} · ${(profile.touch_points || []).length} 次持球事件代理`;
  const maximum = Math.max(1, ...(profile.pass_directions || []).map(item => item.attempted));
  $("#pass-directions").innerHTML = (profile.pass_directions || []).map(item => `
    <div class="direction-item"><span>${escapeHtml(item.label)}</span><span class="direction-track"><i class="direction-fill" style="width:${item.attempted / maximum * 100}%"></i></span><strong>${item.completed}/${item.attempted}</strong></div>`).join("");
  $("#player-events").innerHTML = (profile.key_events || []).slice(0, 12).map(event => `<p><strong>${escapeHtml(event.clock)}</strong> · ${escapeHtml(event.label)} · ${escapeHtml(event.detail)}</p>`).join("") || "<p>当前数据没有个人关键事件。</p>";
  drawPlayerTouches(profile.touch_points || []);
}

function drawPlayerTouches(points) {
  const canvas = $("#player-canvas");
  const ctx = canvas.getContext("2d");
  drawPitch(ctx, canvas.width, canvas.height);
  const sx = x => 12 + (Number(x) / 120) * (canvas.width - 24);
  const sy = y => 12 + (Number(y) / 80) * (canvas.height - 24);
  points.forEach(point => {
    ctx.beginPath(); ctx.fillStyle = "rgba(244,196,68,.16)"; ctx.arc(sx(point.x), sy(point.y), 13, 0, Math.PI * 2); ctx.fill();
    ctx.beginPath(); ctx.fillStyle = "rgba(255,255,255,.58)"; ctx.arc(sx(point.x), sy(point.y), 2.5, 0, Math.PI * 2); ctx.fill();
  });
}

function renderFindings() {
  const findings = Array.isArray(state.result.summary)
    ? state.result.summary
    : (state.result.summary?.findings || []);
  $("#findings").innerHTML = findings.slice(0, 4).map((finding, index) => `<li><span>${String(index + 1).padStart(2, "0")}</span><p>${escapeHtml(finding)}</p></li>`).join("");
}

function bindControls() {
  $("#match-select").innerHTML = analyses.map(item => `<option value="${item.id}">${item.label}</option>`).join("");
  $("#match-select").onchange = event => loadAnalysis(event.target.value);
  $("#replay-prev").onclick = () => { stopPlayback(); state.frameIndex = Math.max(0, state.frameIndex - 1); renderReplayFrame(); };
  $("#replay-next").onclick = () => { stopPlayback(); state.frameIndex = Math.min((state.animation?.frames.length || 1) - 1, state.frameIndex + 1); renderReplayFrame(); };
  $("#replay-play").onclick = () => {
    state.playing = !state.playing;
    $("#replay-play").textContent = state.playing ? "暂停" : "播放";
    if (state.playing) playbackStep(); else stopPlayback();
  };
  $("#replay-range").oninput = event => { stopPlayback(); state.frameIndex = Number(event.target.value); renderReplayFrame(); };
  document.querySelectorAll("[data-view]").forEach(button => {
    button.onclick = () => setView(button.dataset.view);
  });
}

function setView(view) {
  const research = view === "research";
  document.body.classList.toggle("research-mode", research);
  document.body.classList.toggle("coach-mode", !research);
  document.querySelectorAll("[data-view]").forEach(button => {
    const active = button.dataset.view === (research ? "research" : "coach");
    button.classList.toggle("active", active);
    button.setAttribute("aria-pressed", active ? "true" : "false");
  });
  window.localStorage.setItem("football-public-view", research ? "research" : "coach");
}

bindControls();
setView(window.localStorage.getItem("football-public-view") || "coach");
loadAnalysis(state.analysisId);
