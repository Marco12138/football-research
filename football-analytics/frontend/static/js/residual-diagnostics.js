/* Independent review answers are removed by the API, not merely hidden with CSS. */
(() => {
  'use strict';
  const el = id => document.getElementById(id);
  if (!el('rd-status')) return;
  const api = '/api/football/evaluation/residual-diagnostics';
  const modes = {in_sample:'训练内残差', leave_half_out:'半场交叉残差', leave_match_out:'整场交叉残差'};
  const models = {linear:'共享 h', quadratic:'共享 h²/2', per_horizon:'各时距独立', fixed:'固定比例 0.62', learned:'训练选择比例'};
  const number = x => Number.isFinite(x) ? x.toFixed(4) : '不可用';
  let data, reviewData, current, frame = 0, playing = false, timer, ticket = 0, busy = false;
  const canvas = el('rd-canvas'), ctx = canvas.getContext('2d');
  const qp = () => `reviewer_id=${encodeURIComponent(el('rd-reviewer').value)}`;
  const base = () => `${api}/${encodeURIComponent(data.run_id)}`;
  function rows(id, list) {
    el(id).replaceChildren();
    list.forEach(values => {
      const row = document.createElement('tr');
      values.forEach(value => { const cell = document.createElement('td'); cell.textContent = value; row.append(cell); });
      el(id).append(row);
    });
  }
  async function fetchJSON(url, options = {}) {
    const response = await fetch(url, options);
    let result;
    try { result = await response.json(); } catch (_) { throw new Error('响应读取失败，请稍后重试。'); }
    if (!response.ok) throw new Error(typeof result.detail === 'string' ? result.detail : '请求未完成，请核对输入后重试。');
    return result;
  }
  function renderResults() {
    const h = Number(el('rd-horizon').value), state = el('rd-state').value;
    const cover = data.kind === 'cover_ratio', comparison = cover ? el('rd-comparison').value : 'vs_K_gs_b';
    el('rd-comparison-heading').textContent = comparison === 'vs_fixed' ? '相对固定 0.62' : '相对强基线';
    const selected = r => r.horizon_seconds === h && r.state === state;
    rows('rd-table', data.summary.filter(r => selected(r) && r.comparison === comparison).map(r =>
      [modes[r.residual_mode], models[r.model], number(r.baseline_rmse), number(r.candidate_rmse), `${number(r.gain_pct)}%`, `${r.positive_folds}/${r.folds}`]));
    rows('rd-folds', data.folds.filter(r => r.horizon_seconds === h && r.model === (cover ? 'learned' : 'quadratic') && r.comparison === comparison).map(r =>
      [`${r.test_match} / ${modes[r.residual_mode]}（全状态）`, `${number(r.baseline_rmse)} / ${number(r.candidate_rmse)}`, `[${number(r.rmse_difference_ci_low)}, ${number(r.rmse_difference_ci_high)}]`, r.sample_count]));
    rows('rd-alignment', data.alignment.filter(r => r.first_horizon === 1 && r.second_horizon === 3).map(r =>
      [`${r.test_match} / ${modes[r.residual_mode]}`, `${number(r.median_angle_degrees)}°`, `${number(100*r.coverage)}%`, number(r.median_norm_ratio)]));
    rows('rd-legacy', data.legacy_summary.filter(r => r.state === state).map(r => [modes[r.residual_mode], `${number(r.gain_pct)}%`, `${r.positive_folds}/${r.folds}`]));
  }
  function stop() {
    playing = false; clearTimeout(timer); el('rd-play').querySelector('img').src = '/static/icons/play.svg'; el('rd-play').setAttribute('aria-label', '播放');
  }
  function draw() {
    if (!current || !current.frames.length) return;
    const f = current.frames[frame], sx = x => 24+x/105*1002, sy = y => 22+y/68*636;
    ctx.clearRect(0, 0, 1050, 680); ctx.fillStyle = '#f3f8f4'; ctx.fillRect(0, 0, 1050, 680);
    ctx.strokeStyle = '#90aa9b'; ctx.lineWidth = 2;
    ctx.strokeRect(sx(0), sy(0), sx(105)-sx(0), sy(68)-sy(0));
    ctx.beginPath(); ctx.moveTo(sx(52.5), sy(0)); ctx.lineTo(sx(52.5), sy(68)); ctx.stroke();
    ctx.beginPath(); ctx.ellipse(sx(52.5), sy(34), 9.15/105*1002, 9.15/68*636, 0, 0, Math.PI*2); ctx.stroke();
    [[0, 13.84, 16.5, 40.32], [88.5, 13.84, 16.5, 40.32]].forEach(([x,y,w,h]) => ctx.strokeRect(sx(x),sy(y),w/105*1002,h/68*636));
    const unit = 1050/Math.max(300, canvas.clientWidth), radius = 4*unit, font = 12*unit;
    const occupied = f.players.map(p => ({x:sx(p.x)-radius-2, y:sy(p.y)-radius-2, w:2*radius+4, h:2*radius+4}));
    const intersects = (a,b) => a.x < b.x+b.w && a.x+a.w > b.x && a.y < b.y+b.h && a.y+a.h > b.y;
    const ordered = [...f.players].sort((a,b) => Number(b.id === current.player_id)-Number(a.id === current.player_id));
    for (const p of ordered) {
      const target = p.id === current.player_id;
      const color = target ? '#985d13' : p.team === current.possession_team ? '#b4424a' : '#2875a8';
      ctx.fillStyle = color;
      ctx.beginPath(); ctx.arc(sx(p.x), sy(p.y), target ? radius*1.3 : radius, 0, Math.PI*2); ctx.fill();
      if (target) { ctx.strokeStyle = '#302414'; ctx.lineWidth = 2; ctx.stroke(); }
      ctx.font = `${target ? 'bold ' : ''}${font}px sans-serif`;
      const label = p.id.match(/\d+$/)?.[0] || p.id, w = ctx.measureText(label).width+4*unit, h = font+4*unit;
      let box;
      for (let ring=1; ring<=12 && !box; ring++) {
        for (const [dx,dy] of [[1,-1],[-1,-1],[1,1],[-1,1],[1,0],[-1,0],[0,-1],[0,1]]) {
          const candidate = {x:Math.max(4,Math.min(1046-w,sx(p.x)+dx*(radius+ring*font*.7)-(dx<0?w:dx===0?w/2:0))),
            y:Math.max(4,Math.min(676-h,sy(p.y)+dy*(radius+ring*font*.65)-(dy<0?h:dy===0?h/2:0))), w,h};
          if (!occupied.some(b => intersects(candidate,b))) { box = candidate; break; }
        }
      }
      if (box) {
        occupied.push(box); ctx.strokeStyle = color; ctx.lineWidth = .7*unit;
        ctx.beginPath(); ctx.moveTo(sx(p.x),sy(p.y)); ctx.lineTo(box.x+w/2,box.y+h/2); ctx.stroke();
        ctx.fillStyle = '#f3f8f4'; ctx.fillRect(box.x,box.y,w,h); ctx.fillStyle = color; ctx.textAlign = 'left';
        ctx.fillText(label,box.x+2*unit,box.y+font);
      }
    }
    if (f.ball) { ctx.fillStyle = '#161b18'; ctx.beginPath(); ctx.arc(sx(f.ball[0]), sy(f.ball[1]), 5, 0, Math.PI*2); ctx.fill(); }
    el('rd-timeline').value = frame;
    const gap = frame ? f.timestamp-current.frames[frame-1].timestamp : 0;
    el('rd-frame-time').textContent = `${f.timestamp.toFixed(3)} 秒 · ${frame+1}/${current.frames.length} 观测帧 · 可见${f.players.length}人${gap > .3 ? ` · 观测间隔${gap.toFixed(2)}秒` : ''}`;
  }
  function advance() {
    if (!playing || !current) return;
    const next = (frame+1)%current.frames.length;
    const delay = next ? Math.max(40, (current.frames[next].timestamp-current.frames[frame].timestamp)*1000) : 250;
    timer = setTimeout(() => { if (!playing) return; frame = next; draw(); advance(); }, delay);
  }
  async function loadReviews(keepCase) {
    const who = el('rd-reviewer').value;
    const result = await fetchJSON(`${base()}/reviews?reviewer_id=${who}`);
    if (who !== el('rd-reviewer').value) return false;
    reviewData = result;
    const summary = result.summary;
    const categories = {none:'未发现问题', unclear_pair:'无明确对位', possession_uncertain:'控球不确定', set_piece:'定位球', substitution:'换人', boundary:'边线', aerial_ball:'球在空中', missing_identity:'缺失 / 身份问题', other:'其他'};
    el('rd-review-breakdown').hidden = !summary.category_distribution;
    if (summary.category_distribution) {
      rows('rd-categories', Object.entries(categories).map(([key,name]) => [name, summary.category_distribution.reviewer_1[key], summary.category_distribution.reviewer_2[key]]));
      el('rd-disagreements').textContent = `至少一项判断存在分歧：${summary.disagreements.length}例。`;
    }
    const design = result.design_audit;
    const srs = summary.design === 'finite_pool_srs_v2';
    el('rd-design-audit').textContent = srs ? `设计预算：90个主评价样本，至少${design.critical_support_count}个支持才满足单侧下界70%的工程条件。${summary.statistics ? '主评价已完成' : '尚无实际支持率'}；30个重复评价只用于一致性。` : design.engineering_gate_reachable ? '当前抽样精度允许检验工程推进门，尚需真实独立评价。' :
      `设计审计：按冻结的保守区间，即使全部支持，下界最多${(design.best_possible_lower*100).toFixed(1)}%，达不到70%推进门。这60例用于问题诊断；未下调门槛，也不是已获得的支持率。`;
    el('rd-review-status').textContent = `已保存 ${summary.submitted_reviews}/${summary.required_reviews} 条独立初评 · ${summary.case_count}例 · ${summary.status === 'pending' ? '待复核，尚无主支持率结论' : summary.status === 'primary_complete' ? '主评价完成，重复评价仍待完成' : '复核完成'}`;
    if (summary.statistics && srs) {
      const s = summary.statistics;
      el('rd-review-status').textContent += ` · 主支持率${number(s.support*100)}% · 单侧95%下界${number(s.lower*100)}%、上界${number(s.upper*100)}% · 一致率${summary.agreement === null ? '待完成' : number(summary.agreement*100)+'%'} · κ ${number(summary.cohen_kappa)}`;
    } else if (summary.statistics) el('rd-review-status').textContent += ` · 复核者1 ${number(summary.statistics.reviewer_1.weighted_support*100)}% [${number(summary.statistics.reviewer_1.lower*100)}, ${number(summary.statistics.reviewer_1.upper*100)}] · 复核者2 ${number(summary.statistics.reviewer_2.weighted_support*100)}% [${number(summary.statistics.reviewer_2.lower*100)}, ${number(summary.statistics.reviewer_2.upper*100)}] · 一致率 ${number(summary.agreement*100)}% · κ ${number(summary.cohen_kappa)}`;
    const selected = keepCase || el('rd-case-select').value;
    el('rd-case-select').replaceChildren();
    result.cases.forEach((c, i) => {
      const option = document.createElement('option'); option.value = c.case_id;
      option.textContent = `${i+1}. ${c.match_id.replace('sample-game-', '比赛')} · ${c.player_id} · ${Number(c.timestamp).toFixed(2)}秒${c.submitted ? ' · 已评' : ''}`;
      el('rd-case-select').append(option);
    });
    if (result.cases.some(c => c.case_id === selected)) el('rd-case-select').value = selected;
    return true;
  }
  async function loadCase(reveal = false) {
    if (busy) return;
    const requestId = ++ticket, selected = el('rd-case-select').value;
    stop(); current = null; el('rd-case-workspace').hidden = true;
    try {
      const c = await fetchJSON(`${base()}/cases/${selected}?${qp()}&reveal=${reveal}`);
      if (requestId !== ticket) return;
      current = c; frame = c.frames.reduce((best, f, i) => Math.abs(f.timestamp-c.timestamp) < Math.abs(c.frames[best].timestamp-c.timestamp) ? i : best, 0);
      el('rd-form').reset(); el('rd-reveal-result').hidden = true;
      el('rd-opponent').disabled = true;
      el('rd-form-fields').disabled = c.review_submitted || c.status !== 'ready' || reviewData.review_storage?.enabled === false;
      el('rd-reveal').hidden = !c.review_submitted || reveal;
      el('rd-form-status').textContent = c.review_submitted ? '该复核者的独立初评已保存，不可覆盖。' : '初评尚未提交，算法选择未揭示。';
      if (reviewData.review_storage?.enabled === false) el('rd-form-status').textContent = reviewData.review_storage.message;
      el('rd-opponent').replaceChildren(new Option('未选择 / 无法判断', ''));
      c.opponents.forEach(p => el('rd-opponent').append(new Option(p.id, p.id)));
      el('rd-evidence').min = c.start_time; el('rd-evidence').max = c.end_time-.001; el('rd-evidence').value = c.timestamp;
      el('rd-timeline').max = Math.max(0, c.frames.length-1);
      el('rd-case-context').textContent = `Metrica · ${c.match_id} · ${c.player_id} · 第${c.period}半场 · 起点${c.timestamp.toFixed(3)}秒 · 控球队标签 ${c.possession_team} · revision ${c.revision}`;
      el('rd-quality').textContent = `原生${c.quality.native_fps}Hz，显示5Hz及起点；无插值 · 匿名稳定编号 · 供应商平滑未知 · 无同步视频`;
      if (reveal) {
        el('rd-reveal-result').textContent = `算法候选：${c.algorithm.opponent_id} · 人工选择：${c.own_review.chosen_opponent_id || '无明确对象'} · 起点距离${Number(c.algorithm.pair_distance_m).toFixed(2)}米 · 候选数${c.algorithm.candidate_count}。这是选择对照，不是有效性证明。`;
        el('rd-reveal-result').hidden = false;
      }
      el('rd-case-workspace').hidden = false; draw();
    } catch (error) { if (requestId === ticket) { el('rd-review-status').textContent = error.message; } }
  }
  async function saveReview(event) {
    event.preventDefault();
    if (!current || busy) return;
    busy = true; stop(); el('rd-save').disabled = true;
    const cid = current.case_id;
    const payload = {analysis_id:current.analysis_id, revision:current.revision, reviewer_id:el('rd-reviewer').value,
      chosen_opponent_id:el('rd-opponent').value || null, relation:el('rd-relation').value, possession:el('rd-possession').value,
      category:el('rd-category').value, secondary_categories:el('rd-secondary').value ? [el('rd-secondary').value] : [],
      evidence_time:Number(el('rd-evidence').value), notes:el('rd-notes').value, overinterpretation:el('rd-overinterpretation').value};
    el('rd-reviewer').disabled = true; el('rd-case-select').disabled = true;
    try {
      await fetchJSON(`${base()}/cases/${cid}/reviews`, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)});
      current.review_submitted = true; el('rd-form-fields').disabled = true; el('rd-reveal').hidden = false;
      el('rd-form-status').textContent = '独立初评已保存，原记录不会被覆盖。'; await loadReviews(cid);
    } catch (error) { el('rd-form-status').textContent = error.message; }
    finally { busy = false; el('rd-save').disabled = false; el('rd-reviewer').disabled = false; el('rd-case-select').disabled = false; }
  }
  async function load() {
    try {
      const requested = new URLSearchParams(location.search).get('residual_run');
      data = await fetchJSON(api+(requested ? `?run_id=${encodeURIComponent(requested)}` : ''));
      const index = await fetchJSON(`${api}/runs`);
      el('rd-run-select').replaceChildren(...index.runs.map(r => new Option(`${r.run_id} · ${r.kind === 'cover_ratio' ? '比例实验 / 90例复核' : '历史交叉拟合 / 60例复核'}`, r.run_id)));
      el('rd-run-select').value = data.run_id;
      el('rd-context').textContent = `Metrica · ${data.run_id} · 协议${data.protocol_commit.slice(0,7)} · 抽样${data.sampling_commit.slice(0,7)} · 3场整场留出`;
      if (data.kind === 'cover_ratio') {
        el('rd-title').textContent = '保护点比例与独立复核';
        el('rd-fold-caption').textContent = '逐场留出结果与配对区间';
        el('rd-comparison-label').hidden = false; el('rd-legacy-section').hidden = true; el('rd-cover-audit').hidden = false;
        el('rd-model-note').textContent = '单位：米；三场整场留出、等折平均。主比较为3秒训练选择比例对固定0.62；两臂均保留强基线K_gs,b与半场交叉残差。没有升级默认模型。';
        el('rd-cover-gate').textContent = data.investment_criterion_met ? '达到本轮预定工程投入条件，但S1人工门尚待完成，M2未启动，科学门槛未改变。' : '未达到预定工程投入条件；负面结果完整保留，不据此断言0.62最优，M2未启动。';
        rows('rd-cover-parameters', data.selected_parameters.map(r => [r.test_match, r.selected_lambda.toFixed(2), '仅外层训练比赛的3秒内层MSE']));
        rows('rd-cover-checks', data.offball_checks.map(r => [r.match_id, r.case_count, `${number(r.stable_all_frames*100)}%`, `${number(r.mutual_nearest*100)}%`]));
        rows('rd-engagement-checks', data.engagement_checks.map(r => [r.match_id, r.subset === 'target_detected' ? '执行者 / 目标均探测' : '全部可比位置', `${r.comparable ?? 0}/${r.events ?? 0}`, Number.isFinite(r.agreement) ? `${number(r.agreement*100)}%` : '不可用']));
        el('rd-design-note').textContent = `从1886个固定片段简单随机无放回抽90例，预分配主评价者；其中30例再由另一人独立评价。与旧60例重合${data.old_case_overlap}例，旧结果不合并。主评价全部完成后报告有限总体单侧95%界；下界≥70%可推进，上界<70%提示修定义，其余证据不足。重复30例单独报告一致性。没有同步视频或认证身份，不是战术意图真值或模型有效证明。`;
      }
      const url = name => `${base()}/files/${encodeURIComponent(name)}`;
      el('rd-report').href = url('report.md'); el('rd-report').hidden = false;
      data.figures.forEach(name => { const image = document.createElement('img'); image.src = url(name); image.loading = 'lazy'; image.alt = name === 'cover_ratio.png' ? '保护比例的逐场留出结果' : name === 'residual_comparison.png' ? '三种残差训练方式的留出误差对照' : '独立时距修正方向诊断'; el('rd-images').append(image); });
      data.downloads.forEach(name => { const a = document.createElement('a'); a.href = url(name); a.textContent = name; el('rd-downloads').append(a); });
      data.limitations.forEach(text => { const li = document.createElement('li'); li.textContent = text; el('rd-limitations').append(li); });
      renderResults(); el('rd-results').hidden = false; el('rd-status').textContent = '真实数据诊断完成；人工支持证据单独记录。';
      await loadReviews(); await loadCase();
    } catch (error) { el('rd-status').textContent = error.message; }
  }
  el('rd-horizon').addEventListener('change', renderResults); el('rd-state').addEventListener('change', renderResults);
  el('rd-comparison').addEventListener('change', renderResults);
  el('rd-run-select').addEventListener('change', () => { const url = new URL(location.href); url.searchParams.set('residual_run', el('rd-run-select').value); url.hash = 'residual-diagnostics-workspace'; location.href = url; });
  el('rd-case-select').addEventListener('change', () => loadCase());
  el('rd-reviewer').addEventListener('change', async () => { ++ticket; stop(); el('rd-case-workspace').hidden = true; try { if (await loadReviews()) await loadCase(); } catch (e) { el('rd-review-status').textContent = e.message; } });
  el('rd-prev').addEventListener('click', () => { stop(); frame = Math.max(0, frame-1); draw(); });
  el('rd-next').addEventListener('click', () => { stop(); if (current) frame = Math.min(current.frames.length-1, frame+1); draw(); });
  el('rd-play').addEventListener('click', () => { if (playing) stop(); else if (current?.frames.length > 1) { playing = true; el('rd-play').querySelector('img').src = '/static/icons/pause.svg'; el('rd-play').setAttribute('aria-label', '暂停'); advance(); } });
  el('rd-timeline').addEventListener('input', () => { stop(); frame = Number(el('rd-timeline').value); draw(); });
  el('rd-relation').addEventListener('change', () => { el('rd-opponent').disabled = el('rd-relation').value !== 'clear'; if (el('rd-opponent').disabled) el('rd-opponent').value = ''; });
  el('rd-form').addEventListener('submit', saveReview); el('rd-reveal').addEventListener('click', () => loadCase(true));
  document.addEventListener('visibilitychange', () => { if (document.hidden) stop(); });
  new ResizeObserver(draw).observe(canvas);
  load();
})();
