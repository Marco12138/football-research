const briefRoot = document.getElementById("brief-root");
const briefAnalysisId = briefRoot.dataset.analysisId;
const briefMessage = document.getElementById("brief-message");

async function loadBrief() {
  try {
    const status = await apiFetch(`/api/football/analyses/${briefAnalysisId}`);
    if (status.status === "failed") {
      throw new Error(status.error || "分析失败。");
    }
    if (status.status !== "completed") {
      briefMessage.textContent = "分析正在运行，简报会自动刷新。";
      window.setTimeout(loadBrief, 1200);
      return;
    }
    const result = await apiFetch(
      `/api/football/analyses/${briefAnalysisId}/results`,
    );
    renderBrief(result);
  } catch (error) {
    briefMessage.textContent = error.message;
  }
}

function renderBrief(result) {
  const match = result.match;
  document.getElementById("brief-title").textContent =
    `${match.home_team} vs ${match.away_team}`;
  document.getElementById("brief-meta").textContent =
    `${match.match_date || "日期数据不足"} · ${result.segment.label} · 版本 ${result.revision}`;
  document.getElementById("brief-home-team").textContent = match.home_team;
  document.getElementById("brief-away-team").textContent = match.away_team;
  document.getElementById("brief-home-score").textContent =
    match.home_score ?? "–";
  document.getElementById("brief-away-score").textContent =
    match.away_score ?? "–";

  document.getElementById("brief-core-metrics").innerHTML =
    result.metrics.teams.map((team) => `<tr>
      <td>${escapeBrief(team.team)}</td>
      <td>${formatRate(team.pass_completion_rate)}</td>
      <td>${briefValue(team.shots)}</td>
      <td>${briefNumber(team.xg)}</td>
      <td>${briefValue(team.progressive_passes)}</td>
      <td>${briefValue(team.final_third_entries)}</td>
      <td>${briefValue(team.turnovers_leading_to_shot)}</td>
    </tr>`).join("");

  const halfRows = (result.metrics.halves || []).flatMap((half) =>
    half.teams.map((team) => ({...team, half: half.label})),
  );
  document.getElementById("brief-half-metrics").innerHTML = halfRows.length
    ? halfRows.map((team) => `<tr>
        <td>${escapeBrief(team.half)}</td>
        <td>${escapeBrief(team.team)}</td>
        <td>${briefValue(team.shots)}</td>
        <td>${briefNumber(team.xg)}</td>
        <td>${briefValue(team.progressive_passes)}</td>
        <td>${briefValue(team.final_third_entries)}</td>
      </tr>`).join("")
    : '<tr><td colspan="6">当前数据不支持上下半场对比</td></tr>';

  const preferred = ["成功传球网络", "射门图", "场面控制力分布"];
  const selected = preferred
    .map((title) => result.visualizations.find((chart) => chart.title === title))
    .filter(Boolean);
  const figures = (selected.length ? selected : result.visualizations).slice(0, 3);
  document.getElementById("brief-figures").innerHTML = figures.length
    ? figures.map((chart) => `<figure>
        <img src="${chart.url}" alt="${escapeBrief(briefChartTitle(chart.title))}">
        <figcaption>${escapeBrief(briefChartTitle(chart.title))}</figcaption>
      </figure>`).join("")
    : '<p class="muted">当前数据没有可用图表。</p>';

  document.getElementById("brief-findings").innerHTML = result.summary
    .slice(0, 5)
    .map((item) => `<li>${escapeBrief(item)}</li>`).join("");
  const moments = (
    result.metrics.brief_key_moments
    || result.metrics.key_moment_research_cards
    || []
  ).slice(0, 3);
  document.getElementById("brief-moments").innerHTML = moments.length
    ? moments.map((moment) =>
      `<li>
        <strong>${escapeBrief(moment.clock)} ${escapeBrief(moment.category_label)} · ${briefScore(moment.importance_score)}分（规则评分）</strong>
        <span>${escapeBrief(moment.player || "球员未知")} · ${escapeBrief((moment.reason_labels || []).slice(0, 3).join("、") || briefEventDetail(moment.detail || ""))}</span>
      </li>`,
    ).join("")
    : "<li>当前数据没有可评分的关键时刻。</li>";
  document.getElementById("brief-limitations").innerHTML = result.limitations
    .slice(0, 3)
    .map((item) => `<li>${escapeBrief(briefLimitation(item))}</li>`).join("");
  const provenance = result.provenance || {};
  document.getElementById("brief-source").textContent =
    `数据来源：${provenance.provider || result.data_source || "数据不足"} · ${provenance.source_url || "本地导入"} · 场面控制力分布为实验模型`;
  briefMessage.textContent = "";
}

function briefValue(value) {
  return value === null || value === undefined ? "数据不足" : value;
}

function briefNumber(value) {
  return value === null || value === undefined ? "数据不足" : Number(value).toFixed(2);
}

function briefScore(value) {
  const score = Number(value);
  return Number.isFinite(score) ? score.toFixed(1) : "0.0";
}

function briefChartTitle(title) {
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
  }[title] || title;
}

function briefLimitation(value) {
  return {
    "Touch counts are event-based proxies rather than optical tracking touches.":
      "触球数来自事件动作代理，不等同于光学追踪的全部触球。",
    "This revision describes one selected interval and does not establish long-term player ability.":
      "本结果只描述所选比赛时段，不能据此判断球员长期能力。",
    "The rule-based summary does not use a generative AI model.":
      "本场小结由确定性规则生成，不使用生成式人工智能。",
    "This is a scalar influence model, not a physical fluid-flow field.":
      "场面控制力分布是标量影响模型，不是真实的物理流体场。",
    "StatsBomb 360 is an event-time visible-area snapshot, not continuous tracking.":
      "StatsBomb 360 是事件时刻的可见区域定格位置，不是连续追踪。",
    "Speed and orientation weights have no effect when those observations are absent.":
      "数据缺少速度或朝向观测时，相应模型权重不会生效。",
    "The model has not been calibrated as a professional player-evaluation standard.":
      "该模型尚未校准为职业球员评价标准。",
  }[value] || value;
}

function briefEventDetail(value) {
  return {
    Goal: "进球",
    Saved: "被扑出",
    "Off T": "射偏",
    Blocked: "被封堵",
    Wayward: "偏离目标",
    Post: "击中门框",
  }[value] || value;
}

function escapeBrief(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

document.getElementById("print-brief").addEventListener("click", () => window.print());
loadBrief();
