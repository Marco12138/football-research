/* Deterministic read-only comparison. This page cannot promote a fitted model. */
(() => {
  'use strict';
  const el = id => document.getElementById(id);
  if (!el('tr-status')) return;
  const root = '/api/football/evaluation/temporal-response';
  const names = {linear_vs_K_gs_b: '强基线 → 加 h 项', quadratic_vs_K_gs_b: '强基线 → 加 h²/2 项', quadratic_vs_linear: '加 h 项 → 加 h²/2 项'};
  const number = v => Number.isFinite(v) ? v.toFixed(4) : '不可用';
  const status = v => v === 'ok' ? '足量' : '样本不足';
  let data;
  function table(id, rows) {
    el(id).replaceChildren();
    for (const values of rows) {
      const tr = document.createElement('tr');
      for (const value of values) { const td = document.createElement('td'); td.textContent = value; tr.append(td); }
      el(id).append(tr);
    }
  }
  function render() {
    const h = Number(el('tr-horizon').value), state = el('tr-state').value;
    const chosen = r => r.horizon_seconds === h && r.state === state;
    table('tr-summary', data.summary.filter(chosen).map(r => [names[r.comparison], number(r.baseline_rmse), number(r.candidate_rmse), number(r.gain_pct)+'%', `${r.positive_folds ?? 0} / ${r.folds}`, status(r.status)]));
    table('tr-folds', data.folds.filter(chosen).map(r => [r.test_match.replace('sample-game-', '比赛 '), names[r.comparison], `${number(r.baseline_rmse)} / ${number(r.candidate_rmse)}`, `[${number(r.rmse_difference_ci_low)}, ${number(r.rmse_difference_ci_high)}]`, r.sample_count, status(r.status)]));
  }
  async function load() {
    try {
      const response = await fetch(root);
      if (!response.ok) { el('tr-status').textContent = '时间响应结果暂不可用，旧研究结果不受影响。'; return; }
      data = await response.json();
      el('tr-context').textContent = `Metrica · ${data.run_id} · 协议 ${data.protocol_commit.slice(0, 7)} · K_gs,b 固定基线 · 3场整场留出`;
      el('tr-offball-note').textContent = `${data.sample_count.toLocaleString()}个共同起点中，${data.qualified_origins.toLocaleString()}个符合条件；清单在本轮拟合前保存并哈希。`;
      table('tr-offball', data.offball.map(r => [r.match_id.replace('sample-game-', '比赛 '), r.common_origins, r.qualified_origins, r.ambiguous_origins]));
      const url = name => `${root}/${encodeURIComponent(data.run_id)}/files/${encodeURIComponent(name)}`;
      for (const name of data.figures) {
        const a = document.createElement('a'); a.href = url(name); a.target = '_blank'; a.rel = 'noopener';
        const img = document.createElement('img'); img.src = url(name); img.loading = 'lazy'; img.className = 'target-result-image';
        img.alt = name === 'temporal_rmse.png' ? '三场留出等折平均预测误差' : '逐场二次时间响应相对线性响应的配对增量'; a.append(img); el('tr-images').append(a);
      }
      for (const name of data.downloads) { const a = document.createElement('a'); a.href = url(name); a.textContent = name; el('tr-downloads').append(a); }
      for (const text of data.limitations) { const li = document.createElement('li'); li.textContent = text; el('tr-limitations').append(li); }
      el('tr-report').href = url('report.md'); el('tr-report').hidden = false;
      el('tr-horizon').addEventListener('change', render); el('tr-state').addEventListener('change', render);
      render(); el('tr-results').hidden = false; el('tr-status').textContent = '诊断完成，未改变默认模型或旧发布门槛。';
    } catch (_) { el('tr-status').textContent = '诊断连接失败，请稍后重试；旧研究结果保留。'; }
  }
  load();
})();
