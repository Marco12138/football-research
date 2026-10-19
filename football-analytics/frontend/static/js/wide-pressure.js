/* First-stage label review. Predictions and automatically populated judgments are absent. */
(() => {
  'use strict';
  const el = id => document.getElementById(`wp-${id}`), api = '/api/football/research/wide-pressure';
  const names = {pass:'传球',carry:'持球推进代理',other:'其他明确动作',no_action:'窗口内无目标动作',unknown:'无法判断'};
  const replay = window.WidePressureReplay;
  let data, current, prepared, reviews, frame = 0, playing = false, timer, ticket = 0, saving = false, view = 'focus';
  const base = () => `${api}/${encodeURIComponent(data.run_id)}`;
  const who = () => el('reviewer').value;
  const number = n => Number.isFinite(n) ? n.toFixed(2) : '未知';
  async function json(url, options = {}) {
    const res = await fetch(url, options), body = await res.json();
    if (!res.ok) throw new Error(typeof body.detail === 'string' ? body.detail : '请求未完成，请核对必填项。');
    return body;
  }
  function table(id, values) {
    el(id).replaceChildren(...values.map(v => {
      const row = document.createElement('tr');
      v.forEach(text => {const td = document.createElement('td');td.textContent = text ?? '不可用';row.append(td);});
      return row;
    }));
  }
  function paragraph(parent, text) {
    const p = document.createElement('p');p.textContent = text;parent.append(p);
  }
  function stop() {
    playing = false;clearTimeout(timer);el('play').setAttribute('aria-label','播放');el('play').querySelector('img').src = '/static/icons/play.svg';
  }
  function reading() {
    const o=replay.observations(current,frame),m=o.now,format=v=>v===null?'未知':`${v.toFixed(2)}米`;
    el('reading-time').textContent=`起点至当前 ${replay.signed(m.relativeTime)} 秒${m.relativeTime>3.001?' · 已在动作窗后':''}`;
    el('pair-warning').hidden=!o.overlapping;
    el('pair-warning').textContent=o.overlapping?'本帧两人的原始坐标重合，间距读数需复核，不能解释为身体重叠或压迫成功。':'';
    if(o.status!=='observed'){
      el('reading-time').textContent='起点前上下文 / 起点缺测';
      ['distance','movement','ball'].forEach(k=>el(`read-${k}`).textContent='不作起点后变化判断');return;
    }
    const delta=o.distanceChange;
    el('read-distance').textContent=delta===null?'两人位置缺测，不能计算距离变化':
      `${format(o.initial.pairDistance)} → ${format(m.pairDistance)}；${Math.abs(delta)<.005?'与起点相同':`${delta>0?'拉开':'缩小'}${format(Math.abs(delta))}`}`;
    el('read-movement').textContent=o.longitudinal===null?'起点或当前球员位置缺测':
      `${Math.abs(o.longitudinal)<.005?'纵向未移动':`${o.longitudinal>0?'向前':'后退'}${format(Math.abs(o.longitudinal))}`}；${Math.abs(o.towardCentre)<.005?'中路距离不变':`${o.towardCentre>0?'向中路':'远离中路'}${format(Math.abs(o.towardCentre))}`}`;
    el('read-ball').textContent=m.ballDistance===null?'当前球坐标缺失，无法判断人球关系':
      `球距此人：起点${format(o.initial.ballDistance)}，当前${format(m.ballDistance)}。${replay.ballStatus(current,frame).kind==='jump'?'当前球坐标可疑，暂停判断。':''}`;
  }
  function draw() {
    if (!current) return;
    const rendered=replay.draw(el('canvas'),current,frame,prepared,{view,fullTrail:el('full-trail').checked});
    replay.minimap(el('minimap'),current,frame,rendered.projection.box);
    replay.distanceChart(el('distance-chart'),current,frame);
    const m=rendered.metrics;
    el('distance').textContent=m.pairDistance===null?'未观测':`${m.pairDistance.toFixed(2)} m`;
    el('ball-distance').textContent=m.ballDistance===null?'未观测':`${m.ballDistance.toFixed(2)} m`;
    el('relative-time').textContent=`${replay.signed(m.relativeTime)} s`;
    el('phase').textContent=m.relativeTime<-.001?'起点前上下文':m.relativeTime<=3.001?'动作观察窗':'动作窗后上下文';
    el('ball-context').textContent=m.nearest?`当前距球最近：${m.nearest.id} (${m.nearest.distance.toFixed(2)} m) · 几何关系，非控球认定`:'本帧没有可定位的球';
    const identity=current.identity_audit?.rows?.[frame];
    el('defender-context').textContent=identity?.nearest_defender_id?
      `固定对位：${current.defender_id} · 当前最近：${identity.nearest_defender_id}${identity.nearest_differs_from_fixed?'（不同人，轨迹身份保持不变）':''} · 第一、第二防守者距离差 ${number(identity.defender_margin_m)}米${identity.defender_rank_sensitive?' · 距离接近，排序可能敏感':''}`:
      '当前防守距离排序不可用，仍保留起点对位身份。';
    const audit=current.identity_audit?.summary;
    el('identity-audit').textContent=audit?`全窗口 ${audit.frame_count} 帧中，当前最近人与固定防守者不同 ${audit.nearest_differs_frames} 帧；距离排序敏感 ${audit.rank_sensitive_frames} 帧；球缺测 ${audit.missing_ball_frames} 帧。`:'此案例暂无身份审计。';
    el('ball-warning').textContent=rendered.status.text;
    el('ball-warning').classList.toggle('is-warning',rendered.status.kind!=='observed');
    reading();
    const f = current.frames[frame], gap = frame ? f.timestamp-current.frames[frame-1].timestamp : 0;
    el('timeline').value = frame;
    el('frame-time').textContent = `${f.timestamp.toFixed(3)} 秒 · 起点${(f.timestamp-current.timestamp)>=0?'+':''}${(f.timestamp-current.timestamp).toFixed(2)}秒 · ${frame+1}/${current.frames.length} 原生帧 · ${f.players.length}人${gap>.080001?` · 缺口${gap.toFixed(2)}秒，未补帧`:''}`;
  }
  function advance() {
    if (!playing || !current) return;
    if(frame===current.frames.length-1){
      if(!el('loop').checked){stop();el('play-state').textContent='片段结束 · 已暂停';return;}
      el('play-state').textContent='片段结束 · 即将回到开头（不是球的移动）';
      timer=setTimeout(()=>{if(!playing)return;frame=0;draw();el('play-state').textContent='已回到片段开头';advance();},1600);return;
    }
    const next = frame+1;
    timer = setTimeout(() => {
      if(!playing)return;
      frame=next;draw();
      const status=replay.ballStatus(current,frame),previous=replay.ballStatus(current,frame-1);
      if(el('stop-issues').checked && (['jump','reappeared','gap'].includes(status.kind)||(status.kind==='missing'&&previous.kind!=='missing'))){
        stop();el('play-state').textContent='球坐标需复核 · 已暂停';return;
      }
      el('play-state').textContent='播放中';advance();
    },window.ObservedReplay.delay(current.frames,frame,next,Number(el('speed').value)));
  }
  function jump(index) {stop();frame=index;el('play-state').textContent='已暂停';draw();}
  async function loadReviews(selected) {
    const identity = who(), value = await json(`${base()}/reviews?reviewer_id=${identity}`);
    if (identity !== who()) return false;
    reviews = value;
    el('review-count').textContent = value.read_only ? '公开只读 · 人工评价未公开 · 未启动训练' : `已评 ${value.submitted}/${value.expected} · ${value.status === 'pending'?'待复核':'初评完成'} · 未启动训练`;
    el('reviewer').disabled=Boolean(value.read_only);
    el('case-select').replaceChildren(...value.cases.map((c,i) => new Option(`${i+1}. ${c.match_id.replace('sample-game-','比赛')} · ${c.player_id} · ${c.timestamp.toFixed(2)}秒 · ${c.side==='left'?'左':'右'}路${c.submitted?' · 已评':''}`,c.case_id)));
    if(value.cases.some(c=>c.case_id===selected))el('case-select').value=selected;
    return true;
  }
  async function loadCase(reveal = false) {
    const id = ++ticket, selected = el('case-select').value, identity = who();
    stop();current=null;el('case-workspace').hidden=true;
    if(!selected)return;
    try {
      const c = await json(`${base()}/cases/${selected}?reviewer_id=${identity}&reveal=${reveal}`);
      if(id!==ticket || identity!==who())return;
      current=c;prepared=replay.prepare(c);frame=c.frames.reduce((best,f,i)=>Math.abs(f.timestamp-c.timestamp)<Math.abs(c.frames[best].timestamp-c.timestamp)?i:best,0);
      el('read-end').disabled=!c.frames.some(f=>Math.abs(f.timestamp-c.timestamp-3)<1e-6);
      el('carrier-id').textContent=c.player_id;el('defender-id').textContent=c.defender_id;
      el('play-state').textContent='持球起点 · 已暂停';
      el('ball-audit-title').textContent=`球坐标质量：${prepared.issues.filter(i=>i.kind==='jump').length} 处可疑跳点 · ${prepared.missing} 帧缺测`;
      el('ball-audit').replaceChildren(...prepared.issues.map(issue=>{const button=document.createElement('button');button.type='button';
        button.textContent=`${replay.signed(c.frames[issue.index].timestamp-c.timestamp)}s · ${issue.text}`;button.addEventListener('click',()=>jump(issue.index));return button;}));
      el('form').reset();el('fields').disabled=c.review_submitted || !reviews.storage_enabled;
      el('form-status').textContent=c.review_submitted?'该导师初评已保存，不可覆盖。':'待复核；算法动作与依据尚未揭示。';
      if(!reviews.storage_enabled)el('form-status').textContent=reviews.notice || '本轮仅支持本地持久化，当前无法保存。';
      el('reveal').hidden=!c.review_submitted || reveal;
      el('evidence').hidden=!reveal;el('evidence').replaceChildren();
      if(reveal){
        const l=c.label;
        paragraph(el('evidence'),`算法暂定：${names[l.action]} · 来源 ${l.action_source} · 时刻 ${number(l.action_time)}秒。人工初评：${names[c.own_review.manual_action]}。`);
        paragraph(el('evidence'),`原事件：${l.raw_event_type||'无'} / ${l.raw_subtype||'无'}；结果：${l.outcome}。纵向推进 ${number(l.delta_x_m)}米；向中路 ${number(l.delta_center_m)}米。终点不代表意图落点。`);
        paragraph(el('evidence'),`歧义 / 覆盖依据：${l.reasons.join('、')||'未检出规则冲突，但仍需人工判断'}`);
        l.evidence.forEach(e=>paragraph(el('evidence'),`${number(e.timestamp)}秒 ${e.type} ${e.subtype} · ${e.alignment_status} · ${e.event_id}`));
      }
      el('timeline').max=c.frames.length-1;el('evidence-time').min=c.start_time;el('evidence-time').max=c.end_time;el('evidence-time').value=c.timestamp;
      el('case-context').textContent=`${c.match_id} · ${c.team} ${c.player_id} · 第${c.period}半场 · 起点 ${c.timestamp.toFixed(3)}秒 · ${c.side==='left'?'左':'右'}边路 · revision ${c.revision}`;
      el('quality').textContent=`原生 ${c.quality.native_fps} Hz · 无插值 · 105×68米 · 匿名比赛内编号 · 无同步视频 · 供应商平滑未知`;
      el('features').replaceChildren();
      const features={'主要防守者':c.defender_id,'最近距离':`${number(c.defender_distance_m)}米`,'第二防守者':`${c.second_defender_id||'未知'} / ${number(c.second_defender_distance_m)}米`,
        '相对接近速度':`${number(c.closing_speed_mps)}米/秒`,'接应队友':c.support_players.map(p=>`${p.id} (${number(p.distance_m)}米)`).join('，')||'未知',
        '角色 / 来源':`${c.role} / ${c.role_source}`,'方向来源':c.direction_source,'筛选依据':'历史最近球几何；压力尚未验证'};
      Object.entries(features).forEach(([k,v])=>{const dt=document.createElement('dt'),dd=document.createElement('dd');dt.textContent=k;dd.textContent=v;el('features').append(dt,dd);});
      el('case-workspace').hidden=false;draw();
    }catch(e){if(id===ticket)el('review-count').textContent=e.message;}
  }
  async function save(event) {
    event.preventDefault();if(!current || saving)return;
    stop();saving=true;el('save').disabled=true;el('reviewer').disabled=true;el('case-select').disabled=true;
    const c=current,payload={analysis_id:c.analysis_id,revision:c.revision,match_id:c.match_id,protocol_sha256:c.protocol_sha256,reviewer_id:who(),
      evidence_time:Number(el('evidence-time').value),notes:el('notes').value,raw_subtype:el('subtype').value};
    ['is_possession','is_pressure','is_one_v_one','action_clear','manual_action'].forEach(k=>payload[k]=el(k).value);
    try {
      await json(`${base()}/cases/${c.case_id}/reviews`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
      el('fields').disabled=true;el('reveal').hidden=false;el('form-status').textContent='独立初评已保存；没有改变任何研究门槛或启动训练。';
      await loadReviews(c.case_id);
    } catch(e) {el('form-status').textContent=e.message;}
    finally{saving=false;el('save').disabled=false;el('reviewer').disabled=false;el('case-select').disabled=false;}
  }
  async function load() {
    try {
      const requested=new URLSearchParams(location.search).get('run_id');
      data=await json(api+(requested?`?run_id=${encodeURIComponent(requested)}`:''));
      el('context').textContent=`${data.run_id} · revision ${data.revision} · 协议 ${data.protocol_sha256.slice(0,12)} · 抽样 ${data.sample_sha256.slice(0,12)} · 冻结样本 / 探索性`;
      el('publication').textContent=data.publication?.notice || '本地独立复核；未启动预测训练。';
      el('status').textContent=`三场共 ${data.candidate_count} 个去重起点；${data.review_case_count} 个标签盲选案例。${data.status==='partial'?'部分比赛失败，见审计。':''}`;
      table('funnel',data.funnel.map(f=>[f.match_id,f.raw_candidate_frames,f.stable_candidate_frames,f.coordinate_direction_clock_valid_frames,f.deduplicated_episodes]));
      table('labels',data.funnel.map(f=>[f.match_id,...Object.keys(names).map(k=>f.label_counts[k]),f.direction_available]));
      data.tracking_audit.forEach(a=>{
        paragraph(el('audits'),`${a.match_id}：${a.rows??0} 追踪行，${a.event_count??0} 事件；事件时钟 ${JSON.stringify(a.event_alignment||a.errors)}；未匹配执行者 ${a.events_without_actor??'未知'}。`);
        paragraph(el('audits'),`事件类型：${JSON.stringify(a.event_types||{})}`);
      });
      data.funnel.forEach(f=>paragraph(el('audits'),`${f.match_id} 标签原因：${JSON.stringify(f.label_reasons)}；明确失败传球 ${f.failed_passes}；可能失败传球 ${f.possible_failed_passes}。`));
      data.limitations.forEach(t=>{const li=document.createElement('li');li.textContent=t;el('limitations').append(li);});
      ['report.md','protocol.md','config.json','freeze.json','screening_summary.csv','tracking_audit.json','sample_freeze.json','review_template.csv'].forEach(name=>{
        const a=document.createElement('a');a.href=`${base()}/files/${name}`;a.textContent=name;el('downloads').append(a);
      });
      el('report').href=`${base()}/files/report.md`;el('report').hidden=false;el('results').hidden=false;
      await loadReviews(new URLSearchParams(location.search).get('case_id'));await loadCase();
    }catch(e){el('status').textContent=e.message;}
  }
  el('case-select').addEventListener('change',()=>loadCase());
  el('reviewer').addEventListener('change',async()=>{++ticket;stop();el('case-workspace').hidden=true;try{if(await loadReviews(el('case-select').value))await loadCase();}catch(e){el('review-count').textContent=e.message;}});
  el('prev').addEventListener('click',()=>{if(current)jump(Math.max(0,frame-1));});
  el('next').addEventListener('click',()=>{if(current)jump(Math.min(current.frames.length-1,frame+1));});
  el('play').addEventListener('click',()=>{if(playing){stop();el('play-state').textContent='已暂停';}else if(current){
    if(frame===current.frames.length-1){frame=0;draw();el('play-state').textContent='从片段开头重新播放';}else el('play-state').textContent='播放中';
    playing=true;el('play').setAttribute('aria-label','暂停');el('play').querySelector('img').src='/static/icons/pause.svg';advance();}});
  el('timeline').addEventListener('input',()=>{if(current)jump(Number(el('timeline').value));});
  el('origin').addEventListener('click',()=>{if(current)jump(current.frames.reduce((best,f,i)=>Math.abs(f.timestamp-current.timestamp)<Math.abs(current.frames[best].timestamp-current.timestamp)?i:best,0));});
  el('read-origin').addEventListener('click',()=>el('origin').click());
  el('read-end').addEventListener('click',()=>{if(current){const i=current.frames.findIndex(f=>Math.abs(f.timestamp-current.timestamp-3)<1e-6);if(i>=0)jump(i);}});
  ['focus','full'].forEach(mode=>el(mode).addEventListener('click',()=>{view=mode;['focus','full'].forEach(k=>el(k).setAttribute('aria-pressed',String(k===view)));draw();}));
  el('full-trail').addEventListener('change',draw);
  el('distance-chart').addEventListener('click',event=>{if(!current)return;const r=el('distance-chart').getBoundingClientRect(),g=replay.chartGeometry(r.width,r.height,0,1);
    jump(replay.nearestFrame(current,(event.clientX-r.left-g.left)/(g.right-g.left)));});
  el('speed').addEventListener('change',()=>{if(playing){clearTimeout(timer);advance();}});
  el('reveal').addEventListener('click',()=>loadCase(true));el('form').addEventListener('submit',save);
  document.addEventListener('visibilitychange',()=>{if(document.hidden)stop();});new ResizeObserver(draw).observe(el('canvas'));
  window.addEventListener('i18n:changed',draw);
  load();
})();
