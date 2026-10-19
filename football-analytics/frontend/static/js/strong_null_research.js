const strongNullState = {payload: null};

const MODEL_LABELS = {
  constant_velocity: "CV",
  damping_only: "CV + 阻尼",
  raw_ca: "裸 CA",
  shrunk_ca: "收缩 CA",
  general_kinematic: "通用运动学",
  phase1_interaction: "Phase 1",
  phase2_interaction: "Phase 2",
};
const FACTOR_LABELS = {
  ball_carrier: "持球人与球",
  threat_opponents: "威胁对手",
  teammate_repulsion: "队友间距",
  goal_side: "球门侧保护",
  formation_recovery: "阵型恢复",
};

function strongEscape(value) {
  return String(value ?? "").replaceAll("&", "&amp;").replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;").replaceAll('"', "&quot;").replaceAll("'", "&#039;");
}

function strongPercent(value, digits = 2) {
  return value === null || value === undefined ? "--" : `${(Number(value) * 100).toFixed(digits)}%`;
}

function strongMetres(value, digits = 3) {
  return value === null || value === undefined ? "--" : `${Number(value).toFixed(digits)} m`;
}

function strongGate(title, passed, detail) {
  return `<article class="research-gate ${passed ? "passed" : "pending"}"><div><h3>${strongEscape(title)}</h3><span class="status-pill ${passed ? "completed" : "queued"}">${passed ? "通过" : "未通过 / 待完成"}</span></div><p>${strongEscape(detail)}</p></article>`;
}

function drawBars(canvas, rows, labelKey, valueKey, {baseline = null, percent = false} = {}) {
  const ratio = window.devicePixelRatio || 1;
  const width = Math.max(320, canvas.clientWidth || 900);
  const height = Number(canvas.dataset.displayHeight || canvas.getAttribute("height")) || 360;
  canvas.dataset.displayHeight = String(height);
  canvas.style.width = "100%";
  canvas.style.height = `${height}px`;
  canvas.width = Math.round(width * ratio);
  canvas.height = Math.round(height * ratio);
  const context = canvas.getContext("2d");
  context.scale(ratio, ratio);
  context.clearRect(0, 0, width, height);
  const left = width < 560 ? 122 : 180;
  const right = 64;
  const top = 26;
  const rowHeight = (height - top - 26) / Math.max(rows.length, 1);
  const values = rows.map((row) => Number(row[valueKey]) || 0);
  const minimum = Math.min(0, ...values);
  const maximum = Math.max(...values, baseline || 0, 0.0001);
  const range = maximum - minimum || 1;
  const x = (value) => left + ((value - minimum) / range) * (width - left - right);
  context.font = "12px system-ui, sans-serif";
  rows.forEach((row, index) => {
    const y = top + index * rowHeight + rowHeight * 0.18;
    const value = Number(row[valueKey]) || 0;
    const zero = x(0);
    const end = x(value);
    context.fillStyle = value >= 0 && percent ? "#b34a3c" : "#2d6a82";
    context.fillRect(Math.min(zero, end), y, Math.max(2, Math.abs(end - zero)), rowHeight * 0.48);
    context.fillStyle = "#17232d";
    context.textAlign = "right";
    context.fillText(window.uiText(String(row[labelKey])), left - 10, y + rowHeight * 0.38, left - 18);
    context.textAlign = value >= 0 ? "left" : "right";
    const formatted = percent ? strongPercent(value) : value.toFixed(3);
    context.fillText(formatted, end + (value >= 0 ? 7 : -7), y + rowHeight * 0.38);
  });
  if (baseline !== null) {
    context.strokeStyle = "#d0a322";
    context.lineWidth = 2;
    context.beginPath();
    context.moveTo(x(baseline), top - 8);
    context.lineTo(x(baseline), height - 18);
    context.stroke();
  }
}

function drawLine(canvas, horizons, values) {
  const ratio = window.devicePixelRatio || 1;
  const width = Math.max(320, canvas.clientWidth || 900);
  const height = Number(canvas.dataset.displayHeight || canvas.getAttribute("height")) || 360;
  canvas.dataset.displayHeight = String(height);
  canvas.style.width = "100%";
  canvas.style.height = `${height}px`;
  canvas.width = Math.round(width * ratio);
  canvas.height = Math.round(height * ratio);
  const context = canvas.getContext("2d");
  context.scale(ratio, ratio);
  context.clearRect(0, 0, width, height);
  const box = {left: 58, right: width - 24, top: 24, bottom: height - 48};
  const minY = Math.min(0, ...values);
  const maxY = Math.max(0, ...values);
  const rangeY = maxY - minY || 1;
  const x = (value) => box.left + (value - horizons[0]) / (horizons.at(-1) - horizons[0]) * (box.right - box.left);
  const y = (value) => box.bottom - (value - minY) / rangeY * (box.bottom - box.top);
  context.strokeStyle = "#bec8d1";
  context.beginPath(); context.moveTo(box.left, y(0)); context.lineTo(box.right, y(0)); context.stroke();
  context.strokeStyle = "#b34a3c"; context.lineWidth = 2.5; context.beginPath();
  horizons.forEach((value, index) => index ? context.lineTo(x(value), y(values[index])) : context.moveTo(x(value), y(values[index])));
  context.stroke();
  context.font = "12px system-ui, sans-serif";
  horizons.forEach((value, index) => {
    context.fillStyle = "#b34a3c"; context.beginPath(); context.arc(x(value), y(values[index]), 4, 0, Math.PI * 2); context.fill();
    context.fillStyle = "#53616e"; context.textAlign = "center"; context.fillText(`${value}s`, x(value), box.bottom + 22);
    context.fillText(values[index].toFixed(3), x(value), y(values[index]) - 10);
  });
}

function renderStrongNull() {
  const payload = strongNullState.payload;
  const source = document.getElementById("strong-source").value;
  const horizon = Number(document.getElementById("strong-horizon").value);
  const factor = document.getElementById("strong-factor").value;
  const position = document.getElementById("strong-position").value;
  const metrica = payload.sources.Metrica;
  const skill = payload.sources.SkillCorner;
  document.getElementById("strong-metrica-effect").textContent = strongPercent(metrica.mean_relative_improvement);
  document.getElementById("strong-skillcorner-effect").textContent = strongPercent(skill.mean_relative_improvement);
  document.getElementById("strong-positive-folds").textContent = `${metrica.positive_folds}/3 · ${skill.positive_folds}/10`;
  document.getElementById("strong-gate").textContent = payload.strict_primary_gate_passed ? "通过" : "未通过";
  document.getElementById("strong-null-release").textContent = payload.publication_correction?.notice || "历史数字为 A 原规格口径；更正数据暂不可用，不推定 C 结果或切换默认模型。";
  renderComparisonCorrection(payload.publication_correction);

  const modelRows = payload.horizon_comparison.filter((row) => row.source === source && Math.abs(Number(row.horizon_seconds) - horizon) < 1e-6);
  const ordered = Object.keys(MODEL_LABELS).map((name) => modelRows.find((row) => row.model === name)).filter(Boolean);
  drawBars(document.getElementById("strong-baseline-chart"), ordered.map((row) => ({...row, label: MODEL_LABELS[row.model]})), "label", "mean_rmse", {baseline: ordered.find((row) => row.model === "general_kinematic")?.mean_rmse});
  document.getElementById("strong-model-table").innerHTML = ordered.map((row) => `<tr><td><strong>${strongEscape(MODEL_LABELS[row.model])}</strong></td><td>${Number(row.mean_rmse).toFixed(3)} m</td><td>${Number(row.mean_tangential_rmse).toFixed(3)} m</td><td>${Number(row.mean_normal_rmse).toFixed(3)} m</td><td class="${Number(row.improvement_vs_general_kinematic) > 0 ? "value-positive" : Number(row.improvement_vs_general_kinematic) < 0 ? "value-negative" : ""}">${strongPercent(row.improvement_vs_general_kinematic)}</td></tr>`).join("");

  const alignmentByMatch = Object.fromEntries(
    (payload.alignment_sensitivity?.rows || []).map((row) => [String(row.game_id), row])
  );
  document.getElementById("strong-fold-table").innerHTML = Object.entries(payload.sources[source].folds).map(([matchId, row]) => {
    const interval = row.within_match_block_rmse_difference_ci || [];
    const alignment = alignmentByMatch[matchId]?.event_tracking_match_rate;
    return `<tr><td><strong>${strongEscape(matchId)}</strong></td><td>${strongMetres(row.general_kinematic_rmse)}</td><td>${strongMetres(row.phase2_interaction_rmse)}</td><td class="${row.relative_improvement > 0 ? "value-positive" : "value-negative"}">${strongPercent(row.relative_improvement)}</td><td>${interval.length === 2 ? `${strongMetres(interval[0], 4)} 至 ${strongMetres(interval[1], 4)}` : "未计算"}</td><td>${alignment === undefined ? "不适用 / 未提供" : strongPercent(alignment, 1)}</td></tr>`;
  }).join("");

  const factors = payload.single_factor_comparison.filter((row) => row.source === source).map((row) => ({...row, factor: row.model.replace("factor_", ""), label: FACTOR_LABELS[row.model.replace("factor_", "")] || row.model}));
  drawBars(document.getElementById("strong-factor-chart"), factors, "label", "mean_improvement", {percent: true});
  const selectedFactor = factors.find((row) => row.factor === factor);
  document.getElementById("strong-factor-strip").innerHTML = selectedFactor ? `<span><strong>${strongEscape(FACTOR_LABELS[factor])}</strong> 单独加入后平均改善 ${strongPercent(selectedFactor.mean_improvement)}</span><span>${selectedFactor.positive_folds}/${selectedFactor.fold_count} 个留出折同向</span><span>证据等级：探索性单因子</span>` : "当前筛选没有结果。";

  const scaling = payload.h_scaling.find((row) => row.source === source && row.term === factor && row.position_group === position);
  if (scaling) {
    drawLine(document.getElementById("strong-scaling-chart"), scaling.horizons, scaling.mean_coefficients);
    document.getElementById("strong-scaling-note").textContent = `线性过原点 R² = ${scaling.through_origin_r2 === null ? "数据不足" : Number(scaling.through_origin_r2).toFixed(3)}。${scaling.supports_constant_acceleration_shape ? "该位置组与因子符合预设的 h 线性形状，但这只是机制一致性证据。" : "该位置组与因子未达到 R²≥0.70，不能用恒加速度故事解释。"}`;
  }

  const stream = payload.stream_decimation.sources[source];
  const uncertainty = payload.uncertainty.filter((row) => row.model === "phase2_interaction" && Number(row.nominal_coverage) === 0.8);
  document.getElementById("strong-gates").innerHTML = [
    strongGate(`${source} 实用效应`, payload.sources[source].gates.practical_effect, `预注册要求平均改善至少 1%；当前为 ${strongPercent(payload.sources[source].mean_relative_improvement)}。`),
    strongGate("留出折方向", payload.sources[source].gates.fold_direction, `${payload.sources[source].positive_folds}/${payload.sources[source].match_count} 个完整比赛留出折为正。`),
    strongGate("锚点抽稀", payload.sources[source].gates.anchor_thinning, `每 5 个锚点保留率 ${strongPercent(payload.sources[source].stride_five_retention)}。`),
    strongGate("全帧流抽稀", true, `探索性结果：stride 5 保留率 ${strongPercent(stream.stride_5_retention)}；历史窗口随帧率调整，不能单独证明或排除平滑伪影。`),
    strongGate("拟合修正置换", payload.sources[source].gates.exploratory_fitted_correction_permutation, "1,000 次时间错位修正置换通过，仅作探索性证伪。"),
    strongGate("严格原始环境置换", payload.sources[source].gates.strict_raw_environment_permutation, "预注册要求直接错位攻击环境并重算特征；当前尚未完成，因此严格总闸门保持关闭。"),
  ].join("");
  document.getElementById("strong-uncertainty-table").innerHTML = uncertainty.map((row) => `<tr><td>${strongEscape(row.source)}</td><td>${Number(row.horizon_seconds).toFixed(1)} 秒</td><td>${Number(row.mean_radius_metres).toFixed(3)} m</td><td>${strongPercent(row.mean_actual_coverage, 1)}</td><td>${row.passed_cells}/${row.cell_count}${row.passed_cells === row.cell_count ? " · 通过" : " · 部分未通过"}</td></tr>`).join("");
  document.getElementById("strong-limitations").innerHTML = payload.limitations.map((item) => `<li>${strongEscape(item)}</li>`).join("");
}

function renderComparisonCorrection(correction) {
  const note = document.getElementById("comparison-correction-note");
  if (!correction) { note.textContent = "口径更正数据未提供；历史 A 结果不得称为 C。"; return; }
  note.textContent = `${correction.correction_id} · 已有留出行的探索性汇总 · 区间为比赛层重采样绝对改善，不重新拟合；逐场区间未重算。`;
  document.getElementById("comparison-correction-summary").innerHTML = correction.summaries.filter(r => r.state === "__all__").map(row => {
    const definition = correction.definitions[row.comparison];
    const ci = row.match_bootstrap_gain_ci;
    return `<tr><td>${strongEscape(row.source)} · ${strongEscape(row.comparison)} ${strongEscape(definition.label)}</td><td>${strongEscape(definition.baseline)} → ${strongEscape(definition.candidate)}</td><td>${strongMetres(row.baseline_rmse, 5)}</td><td>${strongMetres(row.candidate_rmse, 5)}</td><td>${strongMetres(row.absolute_gain_metres, 5)}</td><td>${row.mean_fold_gain_pct?.toFixed(3) ?? "--"}%</td><td>${ci ? `${strongMetres(ci[0], 5)} 至 ${strongMetres(ci[1], 5)}` : "不足"}</td></tr>`;
  }).join("");
  document.getElementById("comparison-correction-rows").innerHTML = correction.rows.map(row => `<tr><td>${strongEscape(row.source)} / ${strongEscape(row.test_match)}</td><td>${strongEscape(row.state)} / ${strongEscape(row.comparison)}</td><td>${strongMetres(row.baseline_rmse, 5)}</td><td>${strongMetres(row.candidate_rmse, 5)}</td><td>${strongMetres(row.absolute_gain_metres, 5)}</td><td>${row.gain_pct?.toFixed(3) ?? "--"}%</td><td>${strongEscape(row.status)} / ${row.rows}</td></tr>`).join("");
  document.getElementById("comparison-correction-limitations").innerHTML = correction.limitations.map(text => `<li>${strongEscape(text)}</li>`).join("");
}

async function loadStrongNull() {
  const message = document.getElementById("strong-null-message");
  try {
    strongNullState.payload = await apiFetch("/api/football/evaluation/strong-kinematic-null");
    renderStrongNull();
    message.textContent = "";
  } catch (error) {
    message.textContent = error.message;
  }
}

["strong-source", "strong-horizon", "strong-factor", "strong-position"].forEach((id) => document.getElementById(id)?.addEventListener("change", renderStrongNull));
window.addEventListener("resize", () => strongNullState.payload && renderStrongNull());
window.addEventListener("i18n:changed", () => strongNullState.payload && renderStrongNull());
loadStrongNull();
