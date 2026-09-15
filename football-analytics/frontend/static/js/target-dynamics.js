/* Read-only exploratory research; observed tracking is never replaced by predictions. */
(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const root = '/api/football/evaluation/target-dynamics';
  const names = {cv: 'CV辅助参照', strong_intercept: '状态条件化强基线＋截距', region: '阵型目标', ball_only: '仅球目标', opponent_only: '仅威胁对手', multi_anchor: '多锚点目标'};
  const states = {high_press: '高位状态', mid_low_block: '中低位状态', defensive_transition: '防守转换', box_defense: '禁区侧状态'};
  let summary, selectedCase, timer = null, requestVersion = 0;
  const number = (v, digits = 4) => Number.isFinite(v) ? v.toFixed(digits) : '不足';

  function row(parent, values) {
    const tr = document.createElement('tr');
    for (const value of values) { const td = document.createElement('td'); td.textContent = value; tr.append(td); }
    parent.append(tr);
  }
  function updateTables() {
    $('target-closeout-table').replaceChildren();
    for (const r of summary.closeout_summary.filter(r => r.state === 'all' && r.source === $('target-closeout-source').value)) {
      row($('target-closeout-table'), [r.comparison, summary.comparison_definitions[r.comparison].join(' → '), number(r.baseline_rmse)+' m', number(r.candidate_rmse)+' m', number(r.absolute_gain_metres, 6)+' m', number(r.mean_fold_gain_pct, 3)+'%', `${r.positive_folds}/${r.folds}`]);
    }
    const horizon = Number($('target-horizon').value);
    $('target-model-table').replaceChildren();
    const order = ['cv', 'strong_intercept', 'region', 'ball_only', 'opponent_only', 'multi_anchor'];
    for (const r of summary.target_summary.filter(r => r.state === 'all' && r.baseline === 'strong_intercept' && r.horizon_seconds === horizon).sort((a, b) => order.indexOf(a.model)-order.indexOf(b.model))) {
      row($('target-model-table'), [names[r.model], number(r.candidate_rmse)+' m', number(r.mean_fold_gain_pct, 3)+'%', number(r.absolute_gain_metres)+' m']);
    }
    const r = summary.target_summary.find(r => r.state === 'all' && r.baseline === 'region' && r.horizon_seconds === horizon);
    $('target-investment').textContent = `${horizon}秒多锚点相对阵型目标：${number(r.mean_fold_gain_pct, 3)}%，绝对改善 ${number(r.absolute_gain_metres)} m。3秒追加投入门槛${summary.investment_gate_passed ? '达到，仍需独立验证' : '未达到，暂停扩大模型'}；科学门槛未通过。`;
  }
  function stop() { if (timer) clearTimeout(timer); timer = null; setPlaying(false); }
  function setPlaying(playing) {
    const button = $('target-case-play');
    button.setAttribute('aria-label', playing ? '暂停案例' : '播放案例');
    button.title = playing ? '暂停案例' : '播放案例';
    button.querySelector('img').src = `/static/icons/${playing ? 'pause' : 'play'}.svg`;
  }
  function draw() {
    if (!selectedCase) return;
    const canvas = $('target-case-canvas'), ctx = canvas.getContext('2d');
    const sx = canvas.width/105, sy = canvas.height/68;
    ctx.clearRect(0, 0, canvas.width, canvas.height); ctx.fillStyle = '#edf5ef'; ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.strokeStyle = '#a8b7ab'; ctx.lineWidth = 2;
    ctx.strokeRect(2, 2, canvas.width-4, canvas.height-4); ctx.strokeRect(0, 13.84*sy, 16.5*sx, 40.32*sy); ctx.strokeRect((105-16.5)*sx, 13.84*sy, 16.5*sx, 40.32*sy);
    ctx.beginPath(); ctx.moveTo(canvas.width/2, 0); ctx.lineTo(canvas.width/2, canvas.height); ctx.stroke();
    ctx.beginPath(); ctx.arc(canvas.width/2, canvas.height/2, 9.15*sx, 0, Math.PI*2); ctx.stroke();
    const index = Number($('target-case-time').value), time = selectedCase.times[index];
    $('target-case-clock').textContent = `${time.toFixed(2)} 秒`;
    for (const [key, color, dash] of [['cv', '#929a9d', [8, 6]], [$('target-case-model').value, '#1677b8', [5, 4]], ['observed', '#17282e', []]]) {
      const points = selectedCase.trajectories[key]; if (!points) continue;
      ctx.strokeStyle = color; ctx.lineWidth = key === 'observed' ? 4 : 3; ctx.setLineDash(dash); ctx.beginPath();
      points.slice(0, index+1).forEach((p, i) => i ? ctx.lineTo(p[0]*sx, p[1]*sy) : ctx.moveTo(p[0]*sx, p[1]*sy)); ctx.stroke(); ctx.setLineDash([]);
      const p = points[index]; ctx.fillStyle = color; ctx.beginPath(); ctx.arc(p[0]*sx, p[1]*sy, 6, 0, Math.PI*2); ctx.fill();
    }
    selectedCase.strong_endpoints.forEach((p, i) => {
      if (selectedCase.horizons[i] > time) return;
      ctx.strokeStyle = '#2b8b50'; ctx.lineWidth = 3; ctx.beginPath(); ctx.arc(p[0]*sx, p[1]*sy, 8, 0, Math.PI*2); ctx.stroke();
    });
  }
  async function selectCase() {
    stop(); const token = ++requestVersion;
    $('target-case-caption').textContent = '读取原生轨迹…';
    try {
      const response = await fetch(`${root}/${summary.run_id}/cases/${$('target-case-select').value}`);
      if (!response.ok) throw new Error('案例暂不可用');
      const data = await response.json(); if (token !== requestVersion) return;
      selectedCase = data; $('target-case-time').max = data.times.length-1; $('target-case-time').value = 0;
      $('target-case-caption').textContent = `${data.source} · ${data.match_id} · ${data.player_id} · 第${data.period}半场 ${data.timestamp.toFixed(2)}秒 · ${states[data.state]} · revision ${data.revision} · 待人工复核`;
      draw();
    } catch (error) { if (token === requestVersion) $('target-case-caption').textContent = error.message; }
  }
  function play() {
    if (timer) { stop(); return; } if (!selectedCase) return;
    setPlaying(true);
    function tick() {
      const index = Number($('target-case-time').value), last = selectedCase.times.length-1;
      $('target-case-time').value = index === last ? 0 : index+1; draw();
      const next = Number($('target-case-time').value);
      const delay = next < last ? (selectedCase.times[next+1]-selectedCase.times[next])*1000 : 500;
      timer = setTimeout(tick, delay);
    }
    timer = setTimeout(tick, 40);
  }
  async function load() {
    if (!$('target-status')) return;
    try {
      const response = await fetch(root); if (!response.ok) throw new Error('本次实验尚未发布，原有研究结果不受影响。');
      summary = await response.json(); $('target-status').textContent = summary.evidence_label; $('target-results').hidden = false;
      $('target-context').textContent = `运行 ${summary.run_id} · revision ${summary.revision} · 协议 ${summary.protocol_commit.slice(0, 7)} · 真实米制坐标 · 默认模型未更换`;
      for (const text of summary.limitations) { const li = document.createElement('li'); li.textContent = text; $('target-limitations').append(li); }
      const files = `${root}/${summary.run_id}/files/`;
      $('target-report-link').href = files+'report.md'; $('target-report-link').hidden = false;
      $('target-rmse-image').src = files+'target_rmse.png';
      for (const [file, title] of [['target_evaluation.csv', '逐场与状态结果'], ['closeout_evaluation.csv', 'A–E收尾结果'], ['target_parameters.csv', '训练参数'], ['case_manifest.csv', '预定案例清单']]) {
        const a = document.createElement('a'); a.href = files+file; a.textContent = title; $('target-downloads').append(a);
      }
      for (const c of summary.cases) { const option = document.createElement('option'); option.value = c.case_id; option.textContent = `${c.match_id} · ${c.player_id} · ${states[c.state]}`; $('target-case-select').append(option); }
      updateTables(); await selectCase();
    } catch (error) { $('target-status').textContent = error.message; }
  }
  $('target-closeout-source')?.addEventListener('change', updateTables);
  $('target-horizon')?.addEventListener('change', updateTables);
  $('target-case-select')?.addEventListener('change', selectCase);
  $('target-case-model')?.addEventListener('change', draw);
  $('target-case-time')?.addEventListener('input', () => { stop(); draw(); });
  $('target-case-play')?.addEventListener('click', play);
  window.addEventListener('pagehide', stop); load();
})();
