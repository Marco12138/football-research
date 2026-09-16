/* Read-only exploratory diagnostics; never select or promote a prediction model. */
(() => {
  'use strict';
  const root = '/api/football/evaluation/target-diagnostics';
  const el = id => document.getElementById(id);
  if (!el('td-status')) return;
  const number = (v, digits = 4) => Number.isFinite(v) ? v.toFixed(digits) : '不可用';
  const branch = {shared_raw: '共享参数 · 原始损失', shared_normalized: '共享参数 · 归一化损失', independent_raw: '各时距独立参数'};
  let data;
  function table(id, rows) {
    const body = el(id); body.replaceChildren();
    for (const cells of rows) {
      const tr = document.createElement('tr');
      for (const value of cells) { const td = document.createElement('td'); td.textContent = value; tr.append(td); }
      body.append(tr);
    }
  }
  function render() {
    const h = Number(el('td-horizon').value), model = el('td-model').value;
    table('td-training', data.training.filter(r => r.horizon_seconds === h && r.model === model).map(r =>
      [branch[r.branch] || r.branch, number(r.baseline_rmse), number(r.candidate_rmse), number(r.gain_pct, 3) + '%', r.folds]));
    table('td-environment', data.environment.filter(r => r.horizon_seconds === h && r.mode === 'offline_future_environment').map(r =>
      [r.baseline === 'K_gs,b' ? '状态条件化强基线＋截距' : '排除本人后的冻结锚点', number(r.baseline_rmse), number(r.candidate_rmse), number(r.gain_pct, 3) + '%', r.sample_count]));
  }
  async function load() {
    try {
      const response = await fetch(root);
      if (!response.ok) { el('td-status').textContent = response.status === 404 ? '诊断结果尚未就绪，原有研究结果仍可查看。' : '诊断读取失败，请稍后重试。'; return; }
      data = await response.json();
      el('td-context').textContent = `${data.source} · ${data.run_id} · 3场整场留出 · 协议 ${data.protocol_commit.slice(0, 7)} · 探索性 · 默认模型未改变`;
      el('td-profile').textContent = `${data.profile_summary.cells}个训练组×状态格；剖面拟合失败 ${data.profile_summary.fit_failures} 条。3秒留出剖面跨度中位数 ${number(data.profile_summary.median_3s_range_m)} 米，仅作描述。`;
      table('td-recovery', data.recovery.map(r => [number(r.kappa_true, 3), r.weights_true, number(r.noise_sigma_m, 2) + ' m', number(r.weight_l1_mean), number(100*r.vertex_rate, 1) + '%', `${r.completed} / ${r.runs}`]));
      el('td-scenarios').textContent = `按附近对手数、边线距离和球门距离分别分层，共 ${data.scenario_summary.rows} 行，${data.scenario_summary.insufficient_rows} 行样本不足或不可用。全部保留，不按显著性挑选，也不将对手密度称为单防或协防。`;
      const url = name => `${root}/${encodeURIComponent(data.run_id)}/files/${encodeURIComponent(name)}`;
      for (const filename of data.figures) {
        const img = document.createElement('img'); img.src = url(filename); img.loading = 'lazy'; img.className = 'target-result-image';
        img.alt = { 'training_comparison.png': '三个训练分支的真实留出误差', 'environment_comparison.png': '冻结与未来环境辅助误差', 'profile_ranges.png': '各格权重剖面跨度' }[filename];
        const link = document.createElement('a'); link.href = url(filename); link.target = '_blank'; link.rel = 'noopener';
        link.title = img.alt; link.append(img); el('td-images').append(link);
      }
      for (const filename of data.downloads) { const a = document.createElement('a'); a.href = url(filename); a.textContent = filename; el('td-downloads').append(a); }
      for (const message of data.limitations) { const li = document.createElement('li'); li.textContent = message; el('td-limitations').append(li); }
      el('td-report').href = url('report.md'); el('td-report').hidden = false;
      el('td-horizon').addEventListener('change', render); el('td-model').addEventListener('change', render);
      render(); el('td-results').hidden = false; el('td-status').textContent = '诊断已完成；旧结论与发布门槛保持不变。';
    } catch (_) { el('td-status').textContent = '诊断连接暂时不可用，原研究结果不受影响。'; }
  }
  load();
})();
