const researchMessage = document.getElementById("research-message");

const METRICA_ANALYSES = {
  "sample-game-1": "4d91e44e-9e3e-411d-a9cb-238c1498fc1e",
  "sample-game-2": "e352ad30-2657-4b45-bce0-1a29d8ff49fb",
  "sample-game-3": "261d970b-f5f5-4c1d-9f59-e0bcc9365c58",
};

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function researchPercent(value, digits = 1) {
  return value === null || value === undefined ? "--" : `${(Number(value) * 100).toFixed(digits)}%`;
}

function researchNumber(value, digits = 3) {
  return value === null || value === undefined ? "--" : Number(value).toFixed(digits);
}

function researchClock(seconds) {
  const value = Number(seconds) || 0;
  const minutes = Math.floor(value / 60);
  const remainder = (value % 60).toFixed(2).padStart(5, "0");
  return `${minutes}:${remainder}`;
}

function gateRow(title, passed, detail) {
  const status = passed ? t("research.gate.passed") : t("research.gate.pending");
  return `<article class="research-gate ${passed ? "passed" : "pending"}">
    <div><h3>${escapeHtml(title)}</h3><span class="status-pill ${passed ? "completed" : "queued"}">${escapeHtml(status)}</span></div>
    <p>${escapeHtml(detail)}</p>
  </article>`;
}

function stabilityDetail(row) {
  if (!row) return t("research.noEvidence");
  return t("research.gate.stabilityDetail", {
    rank: row.rank_stability_passed ? t("research.gate.passed") : t("research.gate.pending"),
    entropy: row.entropy_stability_passed ? t("research.gate.passed") : t("research.gate.pending"),
  });
}

function limitationLabel(value) {
  const key = {
    "No frame-level human marking labels are available.": "research.limit.noLabels",
    "Edges are threshold-based behavioural proxies, not tactical intent or causal proof.": "research.limit.proxy",
    "Providers remain source-isolated.": "research.limit.sources",
    "Cross-layer confirmatory analysis remains blocked until the human construct-validity gate passes.": "research.limit.blocked",
  }[value];
  return key ? t(key) : value;
}

function renderResearch(payload) {
  const summaries = payload.source_summary || {};
  const visibility = payload.visibility_normalization?.sources || {};
  const sourceRows = Object.entries(summaries);
  document.getElementById("research-match-count").textContent = sourceRows.reduce(
    (total, [, row]) => total + Number(row.game_count || 0), 0,
  );
  const metricaEntropy = Number(summaries.Metrica?.mean_normalized_entropy);
  const skillEntropy = Number(summaries.SkillCorner?.mean_normalized_entropy);
  document.getElementById("research-entropy-gap").textContent =
    Number.isFinite(metricaEntropy) && Number.isFinite(skillEntropy)
      ? Math.abs(metricaEntropy - skillEntropy).toFixed(3)
      : "--";
  const switches = (payload.target_switch_alignment || []).reduce(
    (total, row) => total + Number(row.switch_count || 0), 0,
  );
  document.getElementById("research-switch-count").textContent = switches;
  const validity = payload.construct_validity || {};
  document.getElementById("research-review-count").textContent =
    `${validity.eligible_review_count || 0} / ${validity.minimum_reviews || 0}`;

  document.getElementById("research-source-body").innerHTML = sourceRows.map(([source, row]) => {
    const normalized = visibility[source] || {};
    return `<tr><td><strong>${escapeHtml(source)}</strong></td><td>${row.game_count || 0}</td><td>${researchNumber(normalized.mean_available_players, 1)}</td><td>${researchNumber(row.mean_edges_per_snapshot, 2)}</td><td>${researchPercent(row.mean_edge_density, 2)}</td><td>${researchNumber(row.mean_normalized_entropy, 3)}</td></tr>`;
  }).join("");
  const comparison = payload.visibility_normalization?.comparison || {};
  document.getElementById("research-visibility-note").textContent = comparison.available
    ? t("research.visibilityFinding", {
        raw: researchPercent(comparison.raw_edge_relative_gap),
        density: researchPercent(comparison.edge_density_relative_gap),
      })
    : t("research.noEvidence");

  const stability = payload.threshold_stability || {};
  const prereg = payload.cross_layer_preregistration || {};
  document.getElementById("research-gates").innerHTML = [
    gateRow(t("research.gate.metrica"), Boolean(stability.Metrica?.overall_stability_passed), stabilityDetail(stability.Metrica)),
    gateRow(t("research.gate.skillcorner"), Boolean(stability.SkillCorner?.overall_stability_passed), stabilityDetail(stability.SkillCorner)),
    gateRow(t("research.gate.human"), Boolean(validity.gate_passed), t("research.gate.humanDetail", {
      current: validity.eligible_review_count || 0,
      minimum: validity.minimum_reviews || 12,
      rate: researchPercent(validity.minimum_positive_rate ?? 0.7, 0),
    })),
    gateRow(t("research.gate.crossLayer"), prereg.status !== "blocked_by_construct_validity_gate", prereg.primary_hypothesis || t("research.noEvidence")),
  ].join("");

  document.getElementById("research-switch-body").innerHTML = (payload.target_switch_alignment || []).map((row) => `
    <tr><td>${escapeHtml(row.game_id)}</td><td>${row.switch_count}</td><td>${researchPercent(row.observed_near_event_rate)}</td><td>${researchPercent(row.random_time_rate_mean)}</td><td>${researchNumber(row.observed_to_random_lift, 2)}x</td></tr>
  `).join("");

  document.getElementById("research-candidate-body").innerHTML = (payload.construct_validity_candidates || []).map((row) => {
    const analysisId = METRICA_ANALYSES[row.game_id];
    const link = analysisId
      ? `<a class="button secondary compact-button" href="/analyses/${analysisId}">${escapeHtml(t("research.openReview"))}</a>`
      : "";
    return `<tr><td>${escapeHtml(row.game_id)}</td><td>${researchClock(row.timestamp)}</td><td>${escapeHtml(`${row.event_type}${row.event_subtype ? ` · ${row.event_subtype}` : ""}`)}</td><td>${row.edge_count || 0}</td><td><span class="status-pill queued">${escapeHtml(t("research.review.pending"))}</span></td><td>${link}</td></tr>`;
  }).join("");

  document.getElementById("research-prereg").textContent = prereg.status === "blocked_by_construct_validity_gate"
    ? t("research.prereg.blocked")
    : t("research.prereg.ready");
  document.getElementById("research-limitations").innerHTML = (payload.limitations || [])
    .map((item) => `<li>${escapeHtml(limitationLabel(item))}</li>`).join("");
}

let researchPayload;
async function loadResearch() {
  researchMessage.textContent = t("research.loading");
  try {
    const payload = await apiFetch("/api/football/evaluation/marking-network-validity");
    researchPayload = payload;
    renderResearch(payload);
    researchMessage.textContent = "";
  } catch (error) {
    researchMessage.textContent = error.message;
  }
}

window.addEventListener("i18n:changed", () => researchPayload && renderResearch(researchPayload));
loadResearch();
