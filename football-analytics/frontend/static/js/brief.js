const briefRoot = document.getElementById("brief-root");
const briefAnalysisId = briefRoot.dataset.analysisId;
const briefMessage = document.getElementById("brief-message");
let briefResult = null;

async function loadBrief() {
  try {
    const status = await apiFetch(`/api/football/analyses/${briefAnalysisId}`);
    if (status.status === "failed") {
      throw new Error(status.error || t("common.analysisFailed"));
    }
    if (status.status !== "completed") {
      briefMessage.textContent = t("brief.running");
      window.setTimeout(loadBrief, 1200);
      return;
    }
    const result = await apiFetch(
      `/api/football/analyses/${briefAnalysisId}/results/summary`,
    );
    briefResult = result;
    renderBrief(result);
  } catch (error) {
    briefMessage.textContent = error.message;
  }
}

function renderBrief(result) {
  const match = result.match;
  document.getElementById("brief-title").textContent =
    `${match.home_team} vs ${match.away_team}`;
  document.getElementById("brief-meta").textContent = t("analysis.meta", {
    date: match.match_date || t("common.dateInsufficient"),
    segment: segmentLabel(result.segment.label),
    revision: result.revision,
  });
  document.getElementById("brief-home-team").textContent = match.home_team;
  document.getElementById("brief-away-team").textContent = match.away_team;
  document.getElementById("brief-home-score").textContent =
    match.home_score ?? "–";
  document.getElementById("brief-away-score").textContent =
    match.away_score ?? "–";

  const standardEventsAvailable = Boolean(result.capabilities?.events);
  document.querySelector(".brief-metrics").hidden = !standardEventsAvailable;
  document.getElementById("brief-core-metrics").innerHTML =
    result.metrics.teams.map((team) => `<tr>
      <td>${escapeBrief(team.team)}</td>
      <td>${standardEventsAvailable ? formatRate(team.pass_completion_rate) : t("common.insufficientData")}</td>
      <td>${standardEventsAvailable ? briefValue(team.shots) : t("common.insufficientData")}</td>
      <td>${standardEventsAvailable ? briefNumber(team.xg) : t("common.insufficientData")}</td>
      <td>${standardEventsAvailable ? briefValue(team.progressive_passes) : t("common.insufficientData")}</td>
      <td>${standardEventsAvailable ? briefValue(team.final_third_entries) : t("common.insufficientData")}</td>
      <td>${standardEventsAvailable ? briefValue(team.turnovers_leading_to_shot) : t("common.insufficientData")}</td>
    </tr>`).join("");

  const halfRows = (result.metrics.halves || []).flatMap((half) =>
    half.teams.map((team) => ({...team, half: half.label})),
  );
  document.getElementById("brief-half-metrics").innerHTML = halfRows.length
    ? halfRows.map((team) => `<tr>
        <td>${escapeBrief(halfLabel(team.half))}</td>
        <td>${escapeBrief(team.team)}</td>
        <td>${briefValue(team.shots)}</td>
        <td>${briefNumber(team.xg)}</td>
        <td>${briefValue(team.progressive_passes)}</td>
        <td>${briefValue(team.final_third_entries)}</td>
      </tr>`).join("")
    : `<tr><td colspan="6">${t("brief.halvesUnsupported")}</td></tr>`;

  const preferred = ["成功传球网络", "射门图", "场面控制力分布"];
  const selected = preferred
    .map((title) => result.visualizations.find((chart) => chart.title === title))
    .filter(Boolean);
  const figures = (selected.length ? selected : result.visualizations).slice(0, 2);
  document.getElementById("brief-figures").innerHTML = figures.length
    ? figures.map((chart) => `<figure>
        <img src="${chart.url}" alt="${escapeBrief(chartTitleLabel(chart.title))}">
        <figcaption>${escapeBrief(chartTitleLabel(chart.title))}</figcaption>
      </figure>`).join("")
    : `<p class="muted">${t("brief.noCharts")}</p>`;

  const findings = localizedFindings(result).slice(0, 3);
  document.getElementById("brief-findings").innerHTML = findings.length
    ? findings.map((item) => `<li>${escapeBrief(item)}</li>`).join("")
    : `<li>${t("brief.noFindings")}</li>`;
  const moments = (
    result.metrics.brief_key_moments
    || result.metrics.key_moment_research_cards
    || []
  ).slice(0, 3);
  const reasonJoiner = (window.currentLang?.() || "zh-CN") === "en" ? ", " : "、";
  document.getElementById("brief-moments").innerHTML = moments.length
    ? moments.map((moment) => {
      const reasons = (moment.reason_labels || []).slice(0, 3)
        .map((reason) => reasonLabel(reason));
      return `<li>
        <strong>${escapeBrief(moment.clock)} ${escapeBrief(categoryLabel(moment.category_label))} · ${t("brief.scoreSuffix", {score: briefScore(moment.importance_score)})}</strong>
        <span>${escapeBrief(moment.player || t("common.playerUnknown"))} · ${escapeBrief(reasons.join(reasonJoiner) || eventDetailLabel(moment.detail || ""))}</span>
        <em>${escapeBrief(briefTrainingQuestion(moment))}</em>
      </li>`;
    }).join("")
    : `<li>${t("brief.noMoments")}</li>`;
  document.getElementById("brief-limitations").innerHTML = result.limitations
    .slice(0, 3)
    .map((item) => `<li>${escapeBrief(limitationLabel(item))}</li>`).join("");
  const provenance = result.provenance || {};
  document.getElementById("brief-source").textContent = t("brief.source", {
    provider: provenance.provider || result.data_source || t("common.insufficientData"),
    url: provenance.source_url || t("brief.localImport"),
  });
  briefMessage.textContent = "";
}

function briefTrainingQuestion(moment) {
  const codes = new Set(moment.reason_codes || []);
  if (codes.has("turnover_leading_to_shot")) return t("coach.question.transition");
  if (codes.has("goal") || codes.has("shot")) return t("coach.question.shot");
  if (codes.has("progressive_pass") || codes.has("final_third_entry")) return t("coach.question.progression");
  if (codes.has("interaction_field_change")) return t("coach.question.space");
  return t("coach.question.default");
}

function briefValue(value) {
  return value === null || value === undefined ? t("common.insufficientData") : value;
}

function briefNumber(value) {
  return value === null || value === undefined
    ? t("common.insufficientData")
    : Number(value).toFixed(2);
}

function briefScore(value) {
  const score = Number(value);
  return Number.isFinite(score) ? score.toFixed(1) : "0.0";
}

function escapeBrief(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

window.addEventListener("i18n:changed", () => {
  if (briefResult) renderBrief(briefResult);
});

document.getElementById("print-brief").addEventListener("click", () => window.print());
loadBrief();
