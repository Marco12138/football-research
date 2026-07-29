const root = document.getElementById("analysis-root");
const analysisId = root.dataset.analysisId;
const message = document.getElementById("analysis-message");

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
  } catch (error) {
    message.textContent = error.message;
  }
}

function renderResult(result) {
  message.textContent = "";
  const match = result.match;
  document.getElementById("match-title").textContent = `${match.home_team} vs ${match.away_team}`;
  document.getElementById("match-meta").textContent =
    `${match.match_date || "Date unavailable"} · ${result.segment.label} · Revision ${result.revision}`;
  const metricItems = [
    ["Events", result.metrics.event_count],
    ["Passes", result.metrics.pass_count],
    ["Completed", result.metrics.completed_pass_count],
    ["Shots", result.metrics.shot_count],
    ["360 frames used", result.interaction_field.frame_count_used ?? "Unavailable"],
  ];
  document.getElementById("metric-band").innerHTML = metricItems
    .map(([label, value]) => `<div class="metric"><span>${label}</span><strong>${value}</strong></div>`)
    .join("");

  document.getElementById("team-metrics").innerHTML = result.metrics.teams
    .map((team) => `<tr><td>${team.team}</td><td>${team.passes}</td><td>${team.completed_passes}</td><td>${formatRate(team.pass_completion_rate)}</td><td>${team.shots}</td><td>${team.goals}</td><td>${team.touch_proxy_events}</td></tr>`)
    .join("");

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
    ["Availability", field.available ? "Available" : "Unavailable"],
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

loadAnalysis();
