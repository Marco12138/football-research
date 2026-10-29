/* Read-only archived pre-pass explanation; no new geometry, timeline or review writes. */
(() => {
  'use strict';
  const $=id=>document.getElementById('pf-'+id), tr=(zh,en)=>window.PassingStructure.tr(zh,en);
  const short=id=>String(id??'?').replace('Home-','H').replace('Away-','A').replace('Player','');
  const num=n=>Number.isFinite(n)?n.toFixed(2):'—', count=n=>Number.isInteger(n)?String(n):'—';
  const R=String.raw;
  const definitions={
    cut:[
      [R`A=\{i:\|\mathbf x_i-\mathbf c\|\le R\},\quad B=V\setminus A,\quad C(A)=|\delta(A)|`,
        '先以原持球者或对方球门为中心划定两组，再数当前规则图中跨组的边。分组半径与15／20米连接长度是两个参数；任一组为空时，分区读数不适用。',
        'Partition around the original carrier or opposing goal, then count crossing edges in the current rule graph. Group radius and the 15/20 m edge limit are separate parameters; an empty group makes the partition reading unavailable.'],
      [R`\delta(S)=\{ij\in E:i\in S,j\notin S\},\qquad\kappa(s,t)=\min_{S:\,s\in S,\ t\notin S}|\delta(S)|`,
        '传球人到接球人的最小割，是让两人断开至少需要移除的边数，每条边容量为一。它在所有分开两人的分组中取最小值，不是直接把圆圈的跨组边数当答案。原本不可达时为零，身份或位置缺失时不可用。',
        'The passer-to-receiver minimum cut is the fewest unit-capacity edges whose removal disconnects the pair. Minimize over all separating partitions, not just the displayed circle. Already disconnected means zero; missing identities or positions mean unavailable.']
    ],
    paths:[
      [R`G'=G-\{st\},\qquad\mathcal P_{\le3}=\{P:s\leadsto t\text{ simple in }G',\ |P|\le3\}`,
        '若直连存在，先移除它，再找传球人到接球人的不重复节点路径。最多列出三步以内的前五条；总条数包含全部三步内路径。没有三步内路径，仍可能有更长绕行。',
        'Remove the direct edge if present, then find paths with no repeated node. Display at most five paths of up to three edges; the count includes all routes within this bound. No short path does not rule out a longer bypass.'],
      [R`\ell(P)=\sum_{(i,j)\in P}\|\mathbf x_i-\mathbf x_j\|\ [\mathrm m],\qquad st\in E:\ st\text{ is a bridge}\iff s\not\leftrightarrow_{G'}t`,
        '路径长度是同一出球前帧中各段距离之和，不是球飞行距离或用时。按步数、长度、编号排序，不按战术质量排序。只有原图中已有的直连，才可用移除后无绕行判定它是桥。',
        'Length sums segments at one pre-pass instant; it is neither ball flight nor travel time. Sort by hops, length and IDs, never tactical quality. Only an existing direct edge can be called a bridge when its removal leaves no bypass.']
    ]
  };
  let concept='cut', repaint=()=>{}, formulaKey='';

  function snapshot(packet,comparisonId,parameters,variant,frameIndex,pathIndex){
    const c=packet?.comparisons.find(c=>c.evidence.comparison_id===comparisonId);
    const n=c?.networks.find(n=>['grouping','group_radius_m','edge_length_m'].every(k=>n.parameters[k]===parameters?.[k]));
    const v=n?.variants?.[variant], valid=!!v?.pair&&Number.isInteger(v.edge_connectivity);
    return {packet,evidence:c?.evidence,network:n,topology:v,valid,
      same:Number.isInteger(n?.frame_index)&&frameIndex===n.frame_index,
      path:valid&&Number.isInteger(pathIndex)?v.paths[pathIndex]||null:null,
      rows:c?.networks.filter(r=>r.parameters.grouping===parameters?.grouping&&r.parameters.group_radius_m===parameters?.group_radius_m)
        .flatMap(r=>['original','0.5','2'].map(rule=>({limit:r.parameters.edge_length_m,rule,topology:r.variants?.[rule],status:r.status})))||[]};
  }
  function render(packet,comparisonId,parameters,variant,frameIndex,pathIndex,active){
    if(!$('panel'))return;
    $('panel').hidden=!active;if(!active)return;
    const d=snapshot(packet,comparisonId,parameters,variant,frameIndex,pathIndex),n=d.network,v=d.topology,e=d.evidence;
    $('panel').dataset.inputHash=n?.geometry_input_sha256||'';
    $('panel').dataset.sameFrame=String(d.same);
    $('panel').dataset.status=d.valid?'ok':v?.status||n?.status||'loading';
    document.querySelectorAll('[data-pf-concept]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.pfConcept===concept)));
    const key=concept+document.documentElement.lang;
    if(key!==formulaKey){definitions[concept].forEach((entry,i)=>window.ReadableMath.mount($('formula-'+i),entry));formulaKey=key;}
    $('context').textContent=packet?`Metrica · ${packet.match_id} · ${packet.case_id} · ${packet.version}`:tr('传球对照尚未加载。','Pass comparison not loaded.');
    $('clock').textContent=n?tr(`本区固定在出球前 ${num(n.timestamp)} 秒；事件 ${num(e.event_time)} 秒。${d.same?'动画与读数同帧。':'当前动画是另一时刻，紫色路径已隐藏；请定位出球前帧。'}`,
      `Fixed at ${num(n.timestamp)} s before the ${num(e.event_time)} s event. ${d.same?'Animation and readings share this frame.':'Animation is at another instant; purple paths are hidden. Return to the pre-pass frame.'}`):tr('不沿用上一案例的读数。','Previous-case readings are not reused.');
    $('jump').disabled=!Number.isInteger(n?.frame_index);
    $('pair').textContent=e?`${short(packet.carrier_id)} → ${short(e.receiver_id)} · `+tr('事件记录中的传球双方','recorded passer/receiver pair'):'—';
    $('source').textContent=n?.snapshot?tr(
      `同一出球前帧：${n.snapshot.nodes.length}名有效队友、${n.snapshot.opponents.length}名对手的105×68米坐标与稳定匿名编号；事件提供传球人、接球人和时钟。球坐标用于原近球资格，不用于队友中心图的边长。供应商检测标记不可用、平滑未知，无同步视频。`,
      `Same pre-pass frame: 105×68 m coordinates and stable anonymous IDs for ${n.snapshot.nodes.length} eligible teammates and ${n.snapshot.opponents.length} opponents. Events supply passer, receiver and clock. Ball coordinates support original control eligibility, not teammate-centre edge lengths. Provider detection flags are unavailable, smoothing unknown; no synchronized video.`):tr('缺少可比较的出球前帧；保留失败状态，不换帧或补造接球人。','No comparable pre-pass frame; retain failure without replacing the frame or inventing a receiver.');
    const rule=variant==='original'?tr('原图','original graph'):tr(`${variant}米内部邻近排除`,`${variant} m interior-proximity exclusion`);
    $('scope').textContent=n?tr(`分组：${parameters.grouping==='local'?'原持球者周围':'对方球门周围'} R=${parameters.group_radius_m}米；连接长度 L=${parameters.edge_length_m}米；${rule}。`,
      `Grouping: around ${parameters.grouping==='local'?'the original carrier':'the opposing goal'}, R=${parameters.group_radius_m} m; edge limit L=${parameters.edge_length_m} m; ${rule}.`):'';
    if(concept==='cut'){
      $('value').textContent=d.valid?tr(`固定分区跨组边数：${count(v.crossing_count)}；传球双方 s–t 最小割：${v.edge_connectivity}条边。`,
        `Fixed-partition crossing count: ${count(v.crossing_count)}; passer-to-receiver s–t minimum cut: ${v.edge_connectivity} edges.`):tr('不可计算：','Unavailable: ')+(n?.status||'loading');
      $('detail').textContent=d.valid?v.crosses_partition===null?tr('一组为空：不能比较这个固定分区与最小割。','An empty group prevents this fixed-partition comparison.'):!v.crosses_partition?tr('传球双方同组：画面分区不是分开这两人的 s–t 割，两个数不能按同一含义比较。','The pair is in the same group: the displayed partition is not an s–t cut separating them.'):tr('双方跨组：固定分区提供一个候选割，最小割不大于它；相等也不证明这脚传球是最佳选择。','The pair crosses groups: this partition supplies a candidate cut, so the minimum cut is no larger; equality does not make this the best pass.'):'';
      $('animation').textContent=tr('绿／蓝点表示两组，棕色边跨组，金色菱形表示桥。橙色箭头标事件双方的当前位置连线。当前没有绘制具体 s–t 最小割边集，不能把所有棕边或实际传球直接称为“最小割选择”。',
        'Green/blue nodes mark groups, brown edges cross them, and gold diamonds mark bridges. The orange arrow identifies the event pair at current positions. No specific s–t minimum-cut edge set is drawn: neither all brown edges nor the recorded pass is automatically a minimum-cut choice.');
      $('proof').textContent=tr('1. 删除固定分区的全部跨组边，两组间便没有路径。2. 只有双方分处两组时，这才是 s–t 候选割。3. 单位容量最大流－最小割定理使最小割等于边互不重复路径的最大条数；现有后端精确求该数，不运行随机收缩，也未判定实际传球属于哪些最小割。',
        '1. Removing all crossing edges disconnects the fixed groups. 2. This is an s–t candidate cut only if the pair lies in different groups. 3. Unit-capacity max-flow/min-cut equates the minimum cut with the maximum number of edge-disjoint paths. The existing backend solves the count exactly, without randomized contraction or testing membership of the actual edge in every minimum cut.');
    }else{
      $('value').textContent=d.valid?tr(`移除直连后${v.alternative_exists?'仍可达':'不可达'}；最短绕行 ${count(v.shortest_alternative_hops)}步；三步内 ${count(v.bounded_path_count)}条，列出 ${v.paths.length}条。`,
        `After direct-edge removal: ${v.alternative_exists?'connected':'disconnected'}; shortest bypass ${count(v.shortest_alternative_hops)} hops; ${count(v.bounded_path_count)} routes within three hops, ${v.paths.length} listed.`):tr('路径不可计算，不将缺失记成零条。','Paths unavailable; missing data is not zero routes.');
      $('detail').textContent=d.path?d.path.node_ids.map(short).join(' → ')+` · ${d.path.hops} `+tr('步','hops')+` · ${num(d.path.length_m)} m`:tr('尚未选择替代路径；上方菜单保留“只看实际连接”，不自动推荐第一条。','No alternative selected; the menu keeps “Actual pair only” and does not automatically recommend its first route.');
      if(d.valid&&!v.edge_retained)$('detail').textContent+=' '+tr('实际直连不存在或被当前规则排除，不能把它判为桥。','The actual direct edge is absent or rule-excluded; it cannot be classified as a bridge.');
      $('animation').textContent=tr('在上方菜单选择路径，再定位出球前帧：紫色虚线依次连接中间队友。所有段取同一时刻，不是已发生的连续传球。离开这帧，路径自动隐藏；橙色箭头与事件球路也不是逐帧飞行轨迹。',
        'Select a route above and return to the pre-pass frame: purple dashes connect intermediate teammates. All legs come from one instant, not a recorded pass sequence. Routes hide away from that frame; neither the orange pair arrow nor event endpoints are frame-by-frame ball flight.');
      $('proof').textContent=tr('1. 若移除已有直连后仍有绕行，加回直连便形成环。2. 删除该直连仍连通其两端，所以不是桥；没有绕行的已有直连才是桥。3. 只枚举三步内路径不能证明全图不可达；全图可达性和最短步数另算。',
        '1. A surviving bypass plus the existing direct edge forms a cycle. 2. Its endpoints stay connected after removal, so it is not a bridge; no bypass makes an existing edge a bridge. 3. Enumerating three-hop routes cannot establish full-graph disconnection; full reachability and shortest hops are computed separately.');
    }
    $('limits').textContent=tr('图只检查同一帧的位置，未包含球速、起脚延迟、球高度、身体朝向和逐次传递时球员的未来位置。各段同时存在，不代表按顺序传球时仍存在；共用中间队友也不等于独立出球机会。邻近不等于封堵，可达不等于实际可传，不判断最佳传球。',
      'The graph checks one instant, without ball speed, release delay, height, body orientation or future player positions during sequential passes. Simultaneous edges need not survive in sequence; shared intermediate teammates are not independent options. Proximity is not a block, reachability is not pass feasibility, and no best pass is judged.');
    $('comparison').textContent=d.rows.map(r=>`${r.limit}m / ${r.rule==='original'?tr('原图','original'):r.rule+'m'}: `+(Number.isInteger(r.topology?.edge_connectivity)?`C=${count(r.topology.crossing_count)}, κ=${r.topology.edge_connectivity}, `+tr('短路径','short paths')+`=${r.topology.bounded_path_count}`:tr('不可用','unavailable'))).join('；');
    $('symbols').textContent=tr('x为同帧坐标（米），c为分组中心，R为分组半径，L为建边长度；V、E为有效节点与当前规则边；A、B为固定分组，δ为跨组边集，C为其边数；s、t为事件双方，κ为单位容量最小割；G′移除直连，P为简单路径，|P|为步数，ℓ为长度。',
      'x: same-frame coordinates (m); c: group centre; R: group radius; L: edge limit; V/E: eligible nodes/current rule edges; A/B: fixed groups; δ: crossing-edge set; C: its count; s/t: event pair; κ: unit-capacity minimum cut; G′: direct edge removed; P: simple path; |P|: hops; ℓ: length.');
    $('hash').textContent=tr('几何输入 SHA256：','Geometry input SHA256: ')+(n?.geometry_input_sha256||'—')+' · '+tr('源片段 SHA256：','Source clip SHA256: ')+(packet?.source_sha256||'—');
    const label=e?.label_source==='frozen_provider_event_evidence'?tr('已冻结供应商事件','frozen provider event'):e?.label_source||tr('未知','unknown');
    const alignment=e?.event_alignment==='ok'?tr('通过原对齐条件','passes original alignment conditions'):e?.event_alignment||tr('未知','unknown');
    const outcome=e?.outcome==='same_team_transfer'?tr('同队转移记录，非人工确认','same-team transfer record, not manually confirmed'):!e?.outcome||e.outcome==='unknown'?tr('未知','unknown'):e.outcome;
    $('evidence').textContent=e?tr(`事件来源：${label}；对齐：${alignment}；原始结果：${outcome}。接球人只在揭晓后用于查询，不改变出球前图。未保存人工意见，原反例、歧义与退化结果均保留。`,
      `Event source: ${label}; alignment: ${alignment}; original outcome: ${outcome}. The receiver is queried only after reveal, never changing the pre-pass graph. No human opinion is saved; counterexamples, ambiguities and degeneracy remain retained.`):'';
  }
  function init(callback){
    repaint=callback;const requested=new URLSearchParams(location.search).get('passconcept');
    if(Object.hasOwn(definitions,requested))concept=requested;
    document.querySelectorAll('[data-pf-concept]').forEach(b=>b.onclick=()=>{concept=b.dataset.pfConcept;repaint();});
    if($('jump'))$('jump').onclick=()=>document.getElementById('pc-before').click();
  }
  function reset(){if($('panel')){$('panel').hidden=true;$('panel').dataset.inputHash='';}}
  window.PassFormulaReading={definitions,snapshot,render,init,reset};
})();
