/* Read-only evidence presentation; does not change model, sampling or review gates. */
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  if (!$("clock-audit-workspace")) return;
  const number = (v) => v == null ? "不可计算" : Number(v).toLocaleString("zh-CN");
  const percent = (v) => v == null ? "不可计算" : `${(100 * v).toFixed(2)}%`;
  const game = (s) => String(s).replace("sample-game-", "Game ");
  function rows(id, data) {
    $(id).replaceChildren(...data.map((cells) => {
      const tr = document.createElement("tr");
      cells.forEach((value) => { const td = document.createElement("td"); td.textContent = String(value); tr.append(td); });
      return tr;
    }));
  }
  async function load() {
    const run = new URLSearchParams(location.search).get("clock_run");
    const response = await fetch(`/api/football/evaluation/clock-audit${run ? `?run_id=${encodeURIComponent(run)}` : ""}`);
    if (!response.ok) throw new Error(response.status === 404 ? "时间审计尚未发布，历史研究与复核保持可用。" : "时间审计读取失败，请稍后重试。");
    const data = await response.json();
    const base = `/api/football/evaluation/clock-audit/${encodeURIComponent(data.run_id)}`;
    const t = data.totals;
    $("ca-context").textContent = `${data.run_id} · SkillCorner 10场只读审计 / Metrica 3场旧表复算 · 协议 ${data.protocol_commit.slice(0, 7)} · 数据版本 ${data.data_revision.slice(0, 12)} · 默认模型未变`;
    $("ca-events").textContent = number(t.events);
    $("ca-physical").textContent = `${number(t.physical_start_only)} / ${number(t.events)}`;
    $("ca-invariance").textContent = `${t.dependency_passed_matches} / 10 场`;
    $("ca-finding").textContent = `${number(t.physical_start_only)}条事件仅身体动作起点通过原0.1秒检查；这提示字段语义差异，不是自动修复了旧失配。${number(t.neither_start_matches)}条两种起点均不匹配，${number(t.unavailable)}条不可比较，全部保留。`;
    $("ca-risk").textContent = `状态输入仍待处理：${number(t.phase_missing_end_collapses)}个阶段终点缺失回退、${number(t.state_active_transition_from_previous_period)}帧跨半场转换残留、${number(t.state_outside_pitch_distance_fallback)}帧球出界距离控球回退。本轮仅登记，不改旧结果；S4须另行冻结输入契约。`;
    rows("ca-clocks", data.matches.map((r) => [r.match_id, r.events, r.engagement_start_matches, r.physical_start_only, r.neither_start_matches, r.unavailable]));
    rows("ca-phases", data.matches.map((r) => [r.match_id, `${r.phase_issues} / ${r.phase_count}`, r.phase_missing_end_collapses, r.phase_interior_conflicts, r.phase_shared_boundaries,
      r.horizons.find((h) => h.seconds === 1).incorrect_duration_pairs, r.state_row_elapsed_disagreement]));
    $("ca-time-note").textContent = `加载后共${number(t.loaded_rows)}帧；1秒索引端点时长不符${number(t.incorrect_duration_pairs_1s)}对（不等同于有效预测样本数）。跨半场活动转换${number(t.state_active_transition_from_previous_period)}帧；球出界仍用距离控球回退${number(t.state_outside_pitch_distance_fallback)}帧。供应商在线标签可得性：未知。`;
    rows("ca-denominators", data.offball_denominators.map((r) => [game(r.match_id), number(r.total_frames), number(r.eligible_frames), number(r.same_frames), percent(r.same_over_all), percent(r.eligible_over_all), percent(r.same_over_eligible)]));
    rows("ca-grid", data.inner_grid_envelope.map((r) => [game(r.outer_test), game(r.inner_train), game(r.inner_validation), r.best_lambda, `${r.gain_percent.toFixed(6)}%`]));
    const gains = data.inner_grid_envelope.map((r) => r.gain_percent).sort((a, b) => a-b);
    $("ca-grid-note").textContent = `六格最大已见收益${Math.max(...gains).toFixed(6)}%，中位${((gains[2]+gains[3])/2).toFixed(6)}%。小幅敏感性不等于统计等效，也不能把旧单因子增益拼接为本次消融证据。`;
    $("ca-denominator-figure").src = `${base}/figures/offball_denominators.png`;
    $("ca-report-link").href = `${base}/exports/report.md`;
    $("ca-report-link").hidden = false;
    const titles = {"event_clock_checks.csv": "全部事件时间明细", "phase_checks.csv": "阶段边界检查", "timestamp_quality.csv": "原生时距检查", "state_checks.csv": "状态窗口检查",
      "state_dependency.json": "依赖与特征哈希", "offball_denominators.csv": "S1分母表", "inner_grid_profile.csv": "S2完整网格剖面", "manifest.json": "执行与文件哈希"};
    $("ca-downloads").replaceChildren(...Object.entries(titles).map(([file, title]) => {
      const a = document.createElement("a"); a.href = `${base}/exports/${file}`; a.textContent = title; return a;
    }));
    $("ca-limitations").replaceChildren(...data.limitations.map((text) => {const li = document.createElement("li"); li.textContent = text; return li;}));
    $("ca-results").hidden = false;
    $("ca-status").textContent = "审计已完成；未授权新的模型实验。";
  }
  load().catch((error) => {$("ca-status").textContent = error.message;});
})();
