/* Display adapter for existing frame packets. No model, fetch, or review writes. */
(() => {
  'use strict';
  const $ = id => document.getElementById('nr-' + id);
  const tr = (zh, en) => window.PassingStructure.tr(zh, en);
  const short = id => String(id ?? '?').replace('Home-', 'H').replace('Away-', 'A').replace('Player', '');
  const number = x => Number.isFinite(x) ? x.toFixed(2) : '—';
  const R = String.raw;
  const definitions = {
    network: [R`\{i,j\}\in E_L\iff i\ne j,\quad \|\mathbf x_i-\mathbf x_j\|\le L;\qquad V_2=\{i:d_G(s,i)\le2\}`,
      '同队两人当前间距不超过连接长度，才有一条几何边。直接接应是一跳，第二层接应是最短两跳；两跳节点可能在中心圆外。这里的距离都是米，跳数不是时间，也不是实际传球次数。',
      'A geometric edge joins two teammates when their current distance is within the edge limit. Direct outlets are one hop away; second-hop outlets have shortest distance two and can lie outside the centre circle. Spatial distances are metres; hops are neither time nor recorded passes.'],
    bridge: [R`e\in E:\quad e\in B(G)\iff c(G-e)>c(G);\qquad G_2=G[V_2]`,
      '桥必须是图中已有的边：只移除该边、保留所有节点，若连通分量数增加，它就是桥。完整观测图和两跳诱导子图分别检验；局部没有绕行不代表全图没有绕行。图中缺人时，结论也只对这些有效观测节点成立。',
      'A bridge must be an existing edge: remove only that edge, retaining all nodes; it is a bridge if the number of components increases. Test the full observed graph separately from the induced two-hop graph. No local bypass does not imply no full-graph bypass. Missing players limit the claim to eligible observed nodes.'],
    lane: [R`u_0=\frac{(\mathbf d-\mathbf a)\cdot(\mathbf b-\mathbf a)}{\|\mathbf b-\mathbf a\|^2},\quad u=\min(1,\max(0,u_0)),\quad \mathbf q=\mathbf a+u(\mathbf b-\mathbf a),\quad c=\min_{d\in D}\|\mathbf d-\mathbf q_d\|`,
      '把每名有效对手的位置投影到所选线段，投影超出两端时取最近端点。净空取其中最小距离，单位米。球到接应者与两名队友中心连线是两种不同线段；本读数包含端点，不替换旧内部投影规则。重合端点或没有有效对手时不可计算。',
      'Project each eligible opponent onto the selected segment, clamping beyond either end to the nearest endpoint. Clearance is the smallest such distance in metres. Ball-to-receiver and teammate-centre segments differ. This reading includes endpoints and does not replace the legacy interior-projection rule. Coincident endpoints or no eligible opponents make it unavailable.']
  };
  const symbols = {
    network: ['符号对应：xᵢ、xⱼ为同帧队友坐标（米）；L为15或20米连接长度；E为边集合；s为原持球者；d_G为最短图跳数；V₂为两跳内节点。对手不参与这里的建边。', 'Symbols: xᵢ and xⱼ are same-frame teammate coordinates (m); L is the 15 or 20 m edge limit; E is the edge set; s is the original carrier; d_G is shortest graph-hop distance; V₂ contains nodes within two hops. Opponents do not define these edges.'],
    bridge: ['符号对应：G为当前有效队友图；e为所选边；c为连通分量数；B为桥集合；G−e只移除该边；G[V₂]为两跳节点的诱导子图。此判定只用图结构，不用实际传球结果。', 'Symbols: G is the current eligible teammate graph; e is the selected edge; c counts components; B is the bridge set; G−e removes only that edge; G[V₂] is the induced two-hop graph. The test uses graph structure, not recorded pass outcomes.'],
    lane: ['符号对应：a、b为画面青线的起终点；d为对手坐标；D为有效对手集合；u₀为投影比例，u限制在0到1；q为最近点；c为最短距离（米）。除队友坐标外，还需对手坐标；球路读数另需球坐标与原近球资格。', 'Symbols: a and b are the cyan segment endpoints; d is an opponent position; D is the eligible opponent set; u₀ is the projection ratio, clamped to u between 0 and 1; q is the nearest point; c is minimum distance (m). Opponent coordinates are required; ball-to-receiver readings additionally require ball coordinates and original control eligibility.']
  };
  let concept = 'network', repaint = () => {}, latest = null, formulaKey = '';

  function snapshot(row, mode, selection, radius, variant = 'original') {
    if (row?.status !== 'ok') return null;
    const reception = mode === 'reception';
    const graph = reception ? row.networks?.[String(radius)] : row.graph;
    if (!graph || (reception && graph.status !== 'ok')) return null;
    const edge = graph.edges.find(e => e.id === selection) || null;
    const rule = reception ? null : graph.variants?.[variant];
    if (!reception && !rule) return null;
    const scopes = reception ? graph.bridge_scopes : null;
    const ballSegment = reception && edge?.source === row.carrier_id;
    const lane = ballSegment ? row.ball_lanes?.find(l => l.receiver_id === edge.target) : edge;
    const retained = edge ? (reception || !rule.excluded_ids.includes(edge.id)) : null;
    const fullBridge = edge && retained ? (reception ? edge.is_bridge : rule.bridge_ids.includes(edge.id)) : null;
    const localBridge = edge && scopes ? scopes.local_bridge_ids.includes(edge.id) : null;
    const near = lane?.nearest_opponent || null;
    return {row, graph, edge, mode, variant, scopes, retained, fullBridge, localBridge, near,
      source: ballSegment ? 'ball' : 'players',
      start: ballSegment ? lane?.start : edge?.start, end: ballSegment ? lane?.end : edge?.end,
      limit: reception ? radius : row.parameters.edge_length_m,
      teammates: reception ? graph.full_node_count : graph.nodes.length,
      opponents: reception ? row.nodes.filter(n => n.team !== row.team).length : graph.opponents.length,
      bypass: scopes?.bypass_routes.find(r => r.edge_id === edge?.id),
      alternatives: reception && edge ? [15,20].map(r => {
        const g = row.networks?.[String(r)], e = g?.edges.find(e => e.id === edge.id);
        return {radius:r, available:g?.status==='ok', present:!!e, bridge:e?.is_bridge};
      }) : []};
  }
  function bridgeName(value) {
    return value === null || value === undefined ? tr('不适用／缺失', 'Not applicable / unavailable') : value ? tr('是桥', 'bridge') : tr('不是桥', 'not a bridge');
  }
  function render(row, mode, selection, radius, variant, context) {
    if (!$('panel')) return;
    const active = ['reception','partition'].includes(mode);
    $('panel').hidden = !active; latest = null;
    if (!active) return;
    const data = snapshot(row, mode, selection, radius, variant);
    latest = data;
    $('panel').dataset.frame = row?.frame_index ?? '';
    $('panel').dataset.inputHash = row?.input_sha256 || '';
    $('context').textContent = `Metrica · ${context.match_id} · ${context.case_id} · ` +
      tr(`${context.period == null ? '半场未知' : `第${context.period}半场`} · ${number(row?.timestamp)}秒 · 原生帧`, `Period ${context.period ?? 'unknown'} · ${number(row?.timestamp)} s · native frame`);
    document.querySelectorAll('[data-nr-concept]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.nrConcept === concept)));
    const key = concept + document.documentElement.lang;
    if (key !== formulaKey) { window.ReadableMath.mount($('formula'), definitions[concept]); formulaKey = key; }
    $('guide').href = `/research/models?chapter=${concept==='bridge'?'bridge-scope':'passing-network'}&lang=${document.documentElement.lang==='en'?'en':'zh-CN'}`;
    const e = data?.edge, g = data?.graph;
    $('pair').textContent = e ? `${short(e.source)} ↔ ${short(e.target)} · ${number(e.distance_m)} m` : tr('当前没有所选连接', 'No selected connection');
    $('source').textContent = data ? tr(
      `同一帧的米制坐标、球队及比赛内匿名编号；有效同队 ${data.teammates}/11，对手 ${data.opponents}/11。供应商平滑未知，无同步视频；有效坐标不等于逐人视频核验。`,
      `Same-frame metric coordinates, teams and match-local anonymous IDs; ${data.teammates}/11 eligible teammates and ${data.opponents}/11 opponents. Provider smoothing is unknown; no synchronized video. Eligible coordinates are not individual video verification.`) :
      tr('当前帧尚未加载或未通过原有数据条件，不沿用上一帧读数。', 'Current frame is unloaded or fails existing eligibility; previous readings are not reused.');
    $('comparison').textContent = '';
    $('scope').textContent = data ? tr(
      `当前连接长度 ${data.limit}米；${mode==='reception'?'两跳显示，桥按完整观测队友图判定。':`分组半径 ${row.parameters.group_radius_m}米，线路规则 ${variant==='original'?'原图':variant+'米内部邻近'}。`}`,
      `Current edge limit ${data.limit} m; ${mode==='reception'?'two-hop display, bridges tested on the full observed teammate graph.':`grouping radius ${row.parameters.group_radius_m} m, lane rule ${variant==='original'?'original':variant+' m interior proximity'}.`}`) : tr('数据不足', 'Insufficient data');
    if (concept === 'network') {
      $('value').textContent = data ? mode==='reception' ? tr(
        `${g.direct_ids.length}个直接接应，${g.second_ids.length}个第二层接应；所选间距 ${number(e?.distance_m)}米，连接上限 ${data.limit}米。`,
        `${g.direct_ids.length} direct and ${g.second_ids.length} second-hop outlets; selected distance ${number(e?.distance_m)} m, limit ${data.limit} m.`) : tr(
        `完整观测图 ${g.nodes.length}人；所选连接${e ? data.retained?'在当前规则下保留':'被当前规则排除':'缺失'}。分组半径与连接长度分别控制分组和建边。`,
        `Full observed graph: ${g.nodes.length} players; selected connection ${e ? data.retained?'retained':'rule-excluded':'missing'}. Group radius and edge limit control different operations.`) : '—';
      $('animation').textContent = mode==='reception' ? tr(
        '橙色中心是起点持球者；绿色实心点为一跳，紫色空心点为两跳。白色描边突出当前所选连接。圆只标距离，不表示传球成功范围。',
        'Orange centre: original carrier; green filled dots: one hop; purple hollow dots: two hops. A white outline highlights the selected edge. The circle marks distance, not successful-pass coverage.') : tr(
        '绿色与蓝色节点对应固定分区；棕色线跨组，灰线在组内。虚线表示当前规则排除，不是已被断下的传球。',
        'Green and blue nodes mark fixed groups; brown edges cross groups and grey edges stay within groups. Dashed exclusions are rule decisions, not observed interceptions.');
      $('limits').textContent = tr('不能由15／20米判断覆盖了90%的选择、真实接球意图、最佳传球或动作成功率。球离开中心球员后，这仍是原球员中心网络。',
        '15/20 m does not establish 90% choice coverage, intended recipients, optimal passes or success probabilities. After the ball leaves, the graph remains centred on the original player.');
    } else if (concept === 'bridge') {
      $('value').textContent = data ? tr(`完整观测图：${bridgeName(data.fullBridge)}；两跳局部图：${bridgeName(data.localBridge)}。`,
        `Full observed graph: ${bridgeName(data.fullBridge)}; two-hop graph: ${bridgeName(data.localBridge)}.`) : '—';
      if (data?.bypass) $('comparison').textContent = tr('全图静态绕行：', 'Static full-graph bypass: ') + data.bypass.node_ids.map(short).join(' → ') + tr('。包含两跳范围外节点，不是已发生传球。', '. Includes nodes outside two hops; not recorded passes.');
      else if (data?.alternatives.length) $('comparison').textContent = data.alternatives.map(a => `${a.radius} m: ` + (!a.available?tr('不可用','unavailable'):!a.present?tr('这条连接不存在','edge absent'):bridgeName(a.bridge))).join(' · ') + tr('；同一帧，只改变长度规则。', '; same frame, only the edge limit changes.');
      $('animation').textContent = tr('连线上的金色标记是当前完整观测图的桥。图只显示两跳时，局部看似唯一的连接可能在画面外绕行；不能凭画面裁剪判桥。分区模式使用当前线路规则图，局部桥对照不可用。',
        'Gold edge marks indicate bridges in the current full observed graph. A two-hop crop may hide bypasses; the crop cannot decide bridge status. Partition mode uses the current rule graph; its two-hop comparison is unavailable.');
      $('limits').textContent = tr('桥是结构性质，不是防守成功、必选传球或战术价值。缺人、改变图范围或阈值都能改变桥；固定分区跨组边数也不等于最小割。',
        'A bridge is structural, not defensive success, a mandatory pass or tactical value. Missing players, scope and thresholds can change bridges. A fixed-partition crossing count is not a minimum cut.');
    } else {
      const near = data?.near, region = {interior:tr('内部垂足','interior projection'),start_endpoint:tr('起点端邻近','start-end proximity'),end_endpoint:tr('终点端邻近','end-end proximity')};
      $('value').textContent = near ? tr(`最近对手 ${short(near.defender_id)}，${number(near.distance_m)}米 · ${region[near.region]}。`,
        `Nearest opponent ${short(near.defender_id)}: ${number(near.distance_m)} m · ${region[near.region]}.`) : tr('当前线路净空不可计算；近球资格、线段或对手坐标可能缺失。', 'Current clearance unavailable: control eligibility, segment or opponent coordinates may be missing.');
      $('scope').textContent += ' ' + (data?.source==='ball' ? tr('本读数：球 → 接应者，需原近球资格有效。', 'This reading: ball → receiver, requiring the original control eligibility.') : tr('本读数：两名队友中心之间的假设线段。', 'This reading: hypothetical teammate-centre segment.'));
      $('animation').textContent = tr('青色测量线连接所选起终点；红色虚线从最近对手连到线段最近点，小圆圈是最近点。端点邻近可表示贴身压力，不能直接说成通道内拦截。',
        'The cyan measurement line joins the selected endpoints. Red dashes join the nearest opponent to the nearest segment point, marked by a small circle. Endpoint proximity can reflect close pressure, not an interior interception.');
      $('limits').textContent = tr('当前距离没有考虑球速、起脚延迟、球高度、身体朝向或防守者未来运动。距离小不证明封堵，距离大不保证可传；实际传球结果仍需单独事件与人工核对。',
        'Current distance omits ball speed, release delay, height, body orientation and future defender motion. Small clearance is not a block; large clearance is not pass feasibility. Recorded outcomes require separate event and human checks.');
    }
    $('hash').textContent = tr('输入版本：','Input version: ') + (row?.version || '—') + ' · SHA256 ' + (row?.input_sha256 || '—');
    $('symbols').textContent = tr(...symbols[concept]);
  }
  function overlay(canvas, projection) {
    if (concept !== 'lane' || !latest?.near || !latest.start || !latest.end) return;
    const nodes = latest.mode==='reception' ? latest.row.nodes : latest.graph.opponents;
    const defender = nodes.find(n => n.id === latest.near.defender_id);
    if (!defender) return;
    const p = projection.point, ctx = canvas.getContext('2d');
    const a=p({x:latest.start[0],y:latest.start[1]}),b=p({x:latest.end[0],y:latest.end[1]}),d=p(defender),q=p({x:latest.near.closest_point[0],y:latest.near.closest_point[1]});
    ctx.save();ctx.strokeStyle='#088397';ctx.lineWidth=2;ctx.setLineDash([7,4]);ctx.beginPath();ctx.moveTo(a.x,a.y);ctx.lineTo(b.x,b.y);ctx.stroke();
    ctx.strokeStyle='#bd354e';ctx.setLineDash([3,3]);ctx.beginPath();ctx.moveTo(d.x,d.y);ctx.lineTo(q.x,q.y);ctx.stroke();ctx.setLineDash([]);
    ctx.fillStyle='#fff';ctx.beginPath();ctx.arc(q.x,q.y,4,0,Math.PI*2);ctx.fill();ctx.stroke();ctx.restore();
  }
  function init(callback) {
    repaint = callback;
    const requested = new URLSearchParams(location.search).get('concept');
    if (Object.hasOwn(definitions,requested)) concept=requested;
    document.querySelectorAll('[data-nr-concept]').forEach(b => b.onclick=()=>{concept=b.dataset.nrConcept;repaint();});
  }
  function reset() {latest=null;if($('panel'))$('panel').hidden=true;}
  window.NetworkReading = {definitions,snapshot,render,overlay,init,reset};
})();
