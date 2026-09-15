/* Evidence context is read from each payload, never inferred from a release plan. */
(function (root) {
  "use strict";
  const COMPARISONS = Object.freeze({
    A: "A · 原规格：位置组基线 / 旧完整模型",
    B: "B · 状态基线 / 旧完整模型",
    C: "C · 状态基线 / 对齐重拟合模型",
  });

  /** Resolve a declared comparison; unknown labels never inherit C by default. */
  function comparisonLabel(metadata = {}) {
    const code = metadata.comparison_code;
    if (!code) return "未声明；不按模型名称推定 A/B/C";
    return COMPARISONS[code] || `${code} · ${metadata.comparison_definition || "定义未提供"}`;
  }

  /** Describe current frame quality without conflating visibility and detection. */
  function qualityLabel(result, frame) {
    if (!frame) return `${result.capabilities?.continuous_tracking ? "连续位置数据" : "事件数据"} · 当前帧尚未载入`;
    const players = (frame.players || []).filter(p => p.position_valid !== false);
    const observed = players.filter(p => p.observed === true && !p.imputed).length;
    const reconstructed = players.filter(p => p.observed === false || p.imputed).length;
    const unknown = players.length - observed - reconstructed;
    return `有效 ${players.length} 人 · 标记观测 ${observed} · 重建/补位 ${reconstructed} · 状态未知 ${unknown}`;
  }

  /** Build independent context for a scalar display and trajectory comparison. */
  function contextRows(result = {}, manifest = {}, frame = null, kind = "scalar") {
    const params = manifest.model_parameters?.scalar_field || result.interaction_field?.parameters || {};
    const metadata = manifest.model_context || result.model_context || {};
    const version = params.model_version;
    const scalarModel = version
      ? `${version} · ${version === "v2" ? `到达时间场 λ=${params.lambda_ ?? "?"}` : version === "v1" ? `高斯影响场 半径=${params.influence_radius ?? "?"}` : "标量模型"} · 网格 ${params.grid_x ?? "?"}×${params.grid_y ?? "?"}`
      : "未声明模型版本";
    const start = manifest.start_time ?? manifest.chunks?.[0]?.start_timestamp ?? result.segment?.start_second;
    const end = manifest.end_time ?? manifest.chunks?.at(-1)?.end_timestamp ?? result.segment?.end_second;
    const windowText = start != null && end != null ? `${Number(start).toFixed(2)}–${Number(end).toFixed(2)} 秒` : (result.segment?.label || "全场 / 区间未提供");
    return [
      ["数据源", manifest.source || result.provenance?.provider || result.data_source || "未声明"],
      ["比赛", `${result.match?.home_team || "主队未知"} vs ${result.match?.away_team || "客队未知"}`],
      ["片段", `${windowText}${frame?.timestamp != null ? ` · 当前 ${Number(frame.timestamp).toFixed(3)} 秒` : ""}`],
      ["revision", String(manifest.revision ?? result.revision ?? "未声明")],
      ["模型配置", kind === "scalar" ? scalarModel : (metadata.model_config_id || "历史防守模型 · 配置 ID 未声明")],
      ["比较口径", kind === "scalar" ? "不适用：场值不是轨迹 RMSE 改善率" : comparisonLabel(metadata)],
      ["基线", kind === "scalar" ? "无预测基线；主客队场相减" : (metadata.baseline_name || "未声明")],
      ["数据质量", qualityLabel(result, frame)],
    ];
  }

  /** Render safe, compact definition rows in either coach or research view. */
  function renderContext(element, rows) {
    if (!element) return;
    element.replaceChildren();
    for (const [label, value] of rows) {
      const cell = document.createElement("div");
      const dt = document.createElement("dt"), dd = document.createElement("dd");
      dt.textContent = label; dd.textContent = String(value);
      cell.append(dt, dd); element.append(cell);
    }
  }

  /** Require a declared configuration and three finite endpoints before drawing. */
  function validateComparison(payload) {
    if (!payload) return {available: false, reason: "未提供配置化对照数据；等待对应模型产物接入"};
    const meta = payload.model_context || {};
    if (!meta.model_config_id || !meta.baseline_name || !meta.comparison_code || !meta.comparison_definition || payload.revision == null) {
      return {available: false, reason: "配置、revision 或比较定义不完整，未绘制预测对照"};
    }
    if (payload.coordinate_system !== "display_120x80" || !(payload.horizon_seconds > 0)) {
      return {available: false, reason: "坐标系统或预测时距未声明"};
    }
    const points = [payload.baseline_end, payload.model_end, payload.actual_end];
    if (points.some(p => !p || ![p.x, p.y].every(v => typeof v === "number" && Number.isFinite(v)))) {
      return {available: false, reason: "基线、模型或真实终点缺失，不推算补齐"};
    }
    return {available: true, metadata: meta};
  }

  const api = {comparisonLabel, contextRows, renderContext, validateComparison};
  root.FootballContext = api;
  if (typeof module !== "undefined") module.exports = api;
})(globalThis);
