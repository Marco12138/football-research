/* Local-only native replay. Presentation never alters observation coordinates. */
import {pitchViewport, drawPitchMarkings} from './pff-pitch-layout.mjs';
import {SpaceOverlay} from './pff-space.mjs';
import {DynamicStructure} from './pff-dynamics.mjs';
import {PassAudit} from './pff-pass-audit.mjs';
(() => {
  'use strict';
  const $ = id => document.getElementById(`pff-${id}`);
  const zh = document.documentElement.lang !== 'en';
  const T = (cn, en) => zh ? cn : en;
  const color = {carrier:'#117c57', offball:'#176dcc', defender:'#b94550', bridge:'#a86a06'};
  const api = '/api/football/research/pff-local';
  let catalog, replay, index=0, playing=false, accumulated=0, last=0, generation=0;
  const fmt = (v, digits=2) => Number.isFinite(v) ? (Math.abs(v)<.5*10**(-digits)?0:v).toFixed(digits) : T('未知','Unknown');
  const metres = v => Number.isFinite(v) ? `${fmt(v)} m` : T('不可计算','Unavailable');
  const xy = p => p ? [p.x,p.y] : null;
  const dist = (a,b) => a && b ? Math.hypot(a[0]-b[0],a[1]-b[1]) : null;
  const roleLabel = role => ({carrier:T('固定近球代理','Fixed near-ball proxy'),offball:T('固定无球队友','Fixed off-ball teammate'),defender:T('固定邻近对手','Fixed nearby opponent')})[role];
  const frame = () => replay?.frames[index];
  const roles = () => replay?.case.assessment.roles;
  const player = (id, f=frame()) => f?.players.find(p=>p.id===id);
  const short = id => {if(id==='__ball__')return T('球','Ball');const p=player(id);return p ? `#${p.shirt}` : id;};
  const visibleLabel = v => v==='VISIBLE' ? T('可见','Visible') : v==='ESTIMATED' ? T('估计','Estimated') : T('缺失／未知','Missing / unknown');
  const causeLabel = value => ({visibility_or_identity_change:T('可见性／身份变化','Visibility / identity'),data_quality_change:T('数据质量暂缓／恢复','Quality gating / recovery'),distance_threshold_crossing:T('连接距离越过阈值','Radius crossing'),two_hop_scope_change:T('两跳范围改变','Two-hop scope')})[value]||value;
  const space = new SpaceOverlay(()=>{if(replay)render();},T);
  const dynamics = new DynamicStructure(T,i=>seek(i));
  const passAudit = new PassAudit(T,i=>seek(i));

  async function read(url) {
    const response = await fetch(url, {cache:'no-store',credentials:'same-origin'});
    if (!response.ok) throw new Error(T('本地片段不可用，请确认服务已启用且审计文件完整。','Local excerpt unavailable. Check opt-in and audited files.')+` (${response.status})`);
    return response.json();
  }

  function pause() { playing=false; accumulated=0; $('play').textContent='▶'; }

  async function load(reset=false) {
    pause(); const token=++generation;
    const oldTime=reset ? null : frame()?.time;
    document.querySelector('.pff-workspace').setAttribute('aria-busy','true');
    for(const id of ['play','prev','next','timeline','start','origin','event','warning'])$(id).disabled=true;
    $('loading').hidden=false; $('error').hidden=true;
    const params=new URLSearchParams({radius:document.querySelector('[name=radius]:checked').value,
      layer:$('layer').value,centre:$('centre').value,include_estimated:String($('estimated').checked)});
    try {
      const data=await read(`${api}/cases/${encodeURIComponent($('case').value)}?${params}`);
      if(token!==generation)return;
      const dynamicParams=new URLSearchParams({layer:params.get('layer'),centre:params.get('centre'),include_estimated:params.get('include_estimated')});
      const diagnostic=await read(`${api}/cases/${encodeURIComponent($('case').value)}/dynamics?${dynamicParams}`).catch(()=>null);
      if(token!==generation)return;
      const passParams=new URLSearchParams({layer:params.get('layer'),include_estimated:params.get('include_estimated')});
      const passData=await read(`${api}/cases/${encodeURIComponent($('case').value)}/pass-audit?${passParams}`).catch(()=>null);
      if(token!==generation)return;
      dynamics.set(diagnostic);
      passAudit.set(passData);
      replay=data; index=oldTime===null ? closest(roles().origin_time) : closest(oldTime);
      const c=replay.case;
      $('match').textContent=`${c.metadata.teams.home.join('/')} — ${c.metadata.teams.away.join('/')}`;
      $('event-note').textContent=T('后验事件：','Observed event: ')+`${c.actor_name} → ${c.receiver_name} · ${T('原始结果','Source outcome')} ${c.pass_outcome}`;
      $('timeline').max=replay.frames.length-1;
      $('warning').hidden=!replay.frames.some(f=>f.warnings.includes('coordinate_jump'));
      $('provenance').textContent=`${replay.version} · ${replay.case.case_id} · ${replay.frame_count} ${T('原生记录','native records')} · SHA-256 ${replay.source_sha256.slice(0,16)} · ${T('人工评价：待复核，未写入','Human review: pending, no writes')}`;
      const url=new URL(location.href);url.searchParams.set('case_id',c.case_id);history.replaceState(null,'',url);
      render();
    } catch(error) {
      if(token!==generation)return;
      replay=null; $('error').textContent=error.message; $('error').hidden=false;
      const canvas=$('pitch');canvas.getContext('2d').clearRect(0,0,canvas.width,canvas.height);
    } finally {
      if(token===generation){
        $('loading').hidden=true;document.querySelector('.pff-workspace').setAttribute('aria-busy','false');
        for(const id of ['play','prev','next','timeline','start','origin','event','warning'])$(id).disabled=!replay;
      }
    }
  }

  function closest(time) {
    return replay.frames.reduce((best,f,i)=>Math.abs(f.time-time)<Math.abs(replay.frames[best].time-time)?i:best,0);
  }

  function setup(canvas) {
    const rect=canvas.getBoundingClientRect(),dpr=Math.min(devicePixelRatio||1,2);
    if(canvas.width!==Math.round(rect.width*dpr)||canvas.height!==Math.round(rect.height*dpr)){
      canvas.width=Math.round(rect.width*dpr);canvas.height=Math.round(rect.height*dpr);
    }
    const ctx=canvas.getContext('2d');ctx.setTransform(dpr,0,0,dpr,0,0);
    return {ctx,w:rect.width,h:rect.height};
  }

  function drawPitch() {
    const f=frame();if(!f)return;
    $('pitch').parentElement.dataset.scope=$('scope').value;
    const {ctx,w,h}=setup($('pitch'));ctx.clearRect(0,0,w,h);ctx.fillStyle='#edf4f1';ctx.fillRect(0,0,w,h);
    const [L,W]=replay.case.metadata.pitch_dimensions[0];
    const origin=replay.frames[closest(roles().origin_time)];
    const focus=['carrier','offball','defender'].map(r=>player(roles()[r],origin)).filter(Boolean);
    const view=pitchViewport(w,h,L,W,focus,$('scope').value);
    const {scale,x:X,y:Y}=view;
    const line=(a,b,stroke,width=1,dash=[])=>{ctx.strokeStyle=stroke;ctx.lineWidth=width;ctx.setLineDash(dash);ctx.beginPath();ctx.moveTo(X(a[0]),Y(a[1]));ctx.lineTo(X(b[0]),Y(b[1]));ctx.stroke();ctx.setLineDash([]);};
    space.draw(ctx,view);
    drawPitchMarkings(ctx,view,L,W);
    if($('scope').value==='full'){
      const starts=replay.case.metadata.home_team_start_left;
      const known=starts?.length===1&&typeof starts[0]==='boolean'&&[1,2].includes(f.period);
      const homeLeft=known&&(f.period===1?starts[0]:!starts[0]);
      const names=known?[homeLeft?'home':'away',homeLeft?'away':'home'].map(k=>replay.case.metadata.teams[k].join('/')):
        [T('左侧','Left'),T('右侧','Right')];
      ctx.fillStyle='#526d62';ctx.font='11px system-ui';ctx.textAlign='center';
      names.forEach((name,i)=>ctx.fillText(`${name} ${T('球门','goal')}`,X((i?1:-1)*(L/2-10)),Y(-W/2)-10));
      ctx.textAlign='start';
    }
    const centre=player(roles()[replay.parameters.centre_role]);
    if(centre&&$('network').checked){ctx.setLineDash([5,6]);ctx.strokeStyle='#8ca79c';ctx.beginPath();ctx.arc(X(centre.x),Y(centre.y),replay.parameters.radius_m*scale,0,Math.PI*2);ctx.stroke();ctx.setLineDash([]);}
    const fullScope=$('bridge-scope').value==='full';
    if($('network').checked&&f.graph)for(const e of (fullScope?f.graph.full_edges:f.graph.edges)){
      const a=player(e.source),b=player(e.target);if(!a||!b)continue;
      const bridge=fullScope?e.full_bridge:e.local_bridge;
      line(xy(a),xy(b),e.local_only_bridge?'#8c4e8e':bridge?color.bridge:e.direct?'#5b91b5':'#a4b6b9',bridge?2.7:e.direct?1.7:1,e.uses_estimated?[3,5]:e.local_only_bridge?[6,3]:[]);
    }
    if($('trails').checked)for(const role of ['carrier','offball','defender']){
      for(let j=1;j<=index;j++){
        const a=replay.frames[j-1],b=replay.frames[j];if(f.time-a.time>2||b.breaks[role])continue;
        const p=player(roles()[role],a),q=player(roles()[role],b);if(!p||!q)continue;
        ctx.globalAlpha=.35+.65*(1-(f.time-b.time)/2);line(xy(p),xy(q),color[role],role==='carrier'?1.5:3.2);
      }
    }
    ctx.globalAlpha=1;
    dynamics.draw(ctx,view);
    passAudit.draw(ctx,view,index);
    if(f.lane){line(f.lane.start,f.lane.end,'#536e82',1.4,[5,5]);const d=f.lane.fixed_defender,p=player(roles().defender);
      if(d&&p){line(xy(p),d.projection,color.defender,1.8,[2,3]);ctx.fillStyle=color.defender;ctx.beginPath();ctx.arc(X(d.projection[0]),Y(d.projection[1]),3,0,Math.PI*2);ctx.fill();}}
    const used=[], pendingLabels=[];
    function label(text,x,y,tone){
      ctx.font='600 11px system-ui';const tw=ctx.measureText(text).width+8,th=18;
      for(const [dx,dy] of [[9,-22],[9,7],[-tw-9,-22],[-tw-9,7],[9,-42],[9,26]]){
        const lx=x+dx,ly=y+dy;if(lx<4||ly<32||lx+tw>w-4||ly+th>h-5)continue;
        if(used.some(b=>lx<b.x+b.w&&lx+tw>b.x&&ly<b.y+b.h&&ly+th>b.y))continue;
        ctx.fillStyle='rgba(255,255,255,.94)';ctx.fillRect(lx,ly,tw,th);ctx.fillStyle=tone;ctx.fillText(text,lx+4,ly+13);used.push({x:lx,y:ly,w:tw,h:th});break;
      }
    }
    const depth=new Map((f.graph?.nodes||[]).map(p=>[p.id,p.depth]));
    const fullIds=new Set((f.graph?.full_nodes||[]).map(p=>p.id));
    const ordered=[...f.players].sort((a,b)=>Number(Object.values(roles()).includes(a.id))-Number(Object.values(roles()).includes(b.id)));
    for(const p of ordered){
      const x=X(p.x),y=Y(p.y);if(x<0||x>w||y<0||y>h)continue;
      const role=['carrier','offball','defender'].find(r=>roles()[r]===p.id);
      const tone=role?color[role]:p.team===replay.case.side?'#698b9f':'#ad8589',r=role?7:4.5;
      const visible=p.visibility==='VISIBLE';ctx.fillStyle=visible?tone:'#edf4f1';ctx.strokeStyle=tone;ctx.lineWidth=role?2:1.5;
      ctx.beginPath();if(p.team===replay.case.side)ctx.arc(x,y,r,0,Math.PI*2);else ctx.rect(x-r,y-r,r*2,r*2);ctx.fill();ctx.stroke();
      if(f.quality_excluded_ids?.includes(p.id)){ctx.strokeStyle='#b26d00';ctx.lineWidth=2;ctx.setLineDash([2,3]);ctx.beginPath();ctx.arc(x,y,r+5,0,Math.PI*2);ctx.stroke();ctx.setLineDash([]);}
      const eventRole=index===passAudit.data?.pre_frame_index&&passAudit.data?.status==='ok'?(p.id===passAudit.data.receiver.id?T('事件接收者','event receiver'):p.id===passAudit.data.actor.id?T('传球者','passer'):null):null;
      if(eventRole)pendingLabels.push({priority:-1,args:[`#${p.shirt} ${eventRole}`,x,y,'#c43f18']});
      if(role){ctx.strokeStyle=tone;ctx.globalAlpha=.23;ctx.beginPath();ctx.arc(x,y,12,0,Math.PI*2);ctx.stroke();ctx.globalAlpha=1;
        pendingLabels.push({priority:0,args:[`#${p.shirt} ${role==='offball'?T('无球','off-ball'):role==='defender'?T('对手','opponent'):T('近球','proxy')}${visible?'':'*'}`,x,y,tone]});
      }else if(depth.has(p.id))pendingLabels.push({priority:2,args:[`#${p.shirt} · ${depth.get(p.id)}`,x,y,tone]});
      else if($('bridge-scope').value==='full'&&fullIds.has(p.id))pendingLabels.push({priority:3,args:[`#${p.shirt}`,x,y,tone]});
    }
    const b=f.ball;if(b?.xy){ctx.fillStyle=b.visibility==='VISIBLE'?'#fff':'#edf4f1';ctx.strokeStyle='#202a2c';ctx.lineWidth=1.8;ctx.beginPath();ctx.arc(X(b.xy[0]),Y(b.xy[1]),4,0,Math.PI*2);ctx.fill();ctx.stroke();pendingLabels.push({priority:1,args:[T('球','Ball'),X(b.xy[0]),Y(b.xy[1]),'#202a2c']});}
    pendingLabels.sort((a,b)=>a.priority-b.priority).forEach(item=>label(...item.args));
    ctx.fillStyle='rgba(237,244,241,.95)';ctx.fillRect(0,0,w,29);ctx.fillStyle='#50665f';ctx.font='11px system-ui';
    ctx.fillText(`${$('scope').value==='local'?T('局部','Local'):T('全场','Full pitch')} · ${L} × ${W} m · ${replay.parameters.radius_m} m · ${T('供应商坐标','Provider coordinates')}`,10,19);
  }

  function drawTrend() {
    const {ctx,w,h}=setup($('trend'));ctx.clearRect(0,0,w,h);
    const fs=replay.frames,start=fs[0].time,end=fs.at(-1).time;
    const values=fs.flatMap(f=>[f.pair_distance_m,f.lane?.fixed_defender?.distance_m]).filter(Number.isFinite);
    const maximum=Math.max(5,Math.ceil(Math.max(0,...values)/5)*5);
    const X=t=>38+(w-52)*(t-start)/(end-start),Y=v=>h-28-(h-44)*v/maximum;
    ctx.font='11px system-ui';ctx.strokeStyle='#d9e3e2';ctx.fillStyle='#63777a';
    for(let k=0;k<=2;k++){const y=Y(maximum*k/2);ctx.beginPath();ctx.moveTo(38,y);ctx.lineTo(w-14,y);ctx.stroke();ctx.fillText(fmt(maximum*k/2,1),3,y+4);}
    for(const [fn,tone] of [[f=>f.pair_distance_m,color.offball],[f=>f.lane?.fixed_defender?.distance_m,color.defender]]){
      ctx.strokeStyle=tone;ctx.lineWidth=1.8;ctx.beginPath();let connected=false;
      for(const f of fs){const v=fn(f);if(!Number.isFinite(v)||f.warnings.length){connected=false;continue;}
        if(!connected)ctx.moveTo(X(f.time),Y(v));else ctx.lineTo(X(f.time),Y(v));connected=true;}
      ctx.stroke();
    }
    for(const f of fs.filter(f=>f.warnings.includes('coordinate_jump'))){ctx.fillStyle='rgba(194,110,11,.25)';ctx.fillRect(X(f.time)-2,10,4,h-38);}
    ctx.strokeStyle='#263d3e';ctx.setLineDash([3,3]);ctx.beginPath();ctx.moveTo(X(frame().time),8);ctx.lineTo(X(frame().time),h-25);ctx.stroke();ctx.setLineDash([]);
    ctx.fillStyle='#63777a';ctx.fillText(`${fmt(start-replay.case.event_time,2)} s`,38,h-8);ctx.fillText(`${fmt(end-replay.case.event_time,2)} s`,Math.max(80,w-70),h-8);
  }

  function render() {
    if(!replay)return;
    space.prepare(replay,index);
    const f=frame(),g=f.graph;
    $('timeline').value=index;
    $('time').textContent=`${T('事件','Event')} ${fmt(f.time-replay.case.event_time,3)} s · ${index+1}/${replay.frame_count} · ${T('比赛','Match')} ${fmt(f.clock,3)} s`;
    $('mode').textContent=`${replay.parameters.include_estimated?T('含估计对照，不是全员真值','Including estimates, not complete ground truth'):T('网络仅用可见位置','Visible positions only')} · ${f.visible_player_count} ${T('可见','visible')} / ${f.estimated_player_count} ${T('估计','estimated')}`;
    $('roles').replaceChildren();
    for(const role of ['carrier','offball','defender']){
      const p=player(roles()[role]),div=document.createElement('div'),name=document.createElement('strong'),info=document.createElement('small');
      div.className=`pff-role ${role}`;name.textContent=p?`${p.name} · #${p.shirt}`:roles()[role];info.textContent=`${roleLabel(role)} · ${visibleLabel(p?.visibility)}`;div.append(name,info);$('roles').append(div);
    }
    const fixed=f.lane?.fixed_defender,nearest=f.lane?.nearest_opponent;
    const region= fixed?({interior:T('线段内部','Segment interior'),start_endpoint:T('靠近球端','Near ball endpoint'),end_endpoint:T('靠近接应端','Near receiver endpoint')})[fixed.region]:T('缺少依据','Unavailable');
    const metrics=[[T('无球—对手距离','Pair distance'),metres(f.pair_distance_m)],
      [T('固定对手—线路','Fixed opponent to lane'),metres(fixed?.distance_m)],
      [T('最近对手—线路','Nearest opponent to lane'),metres(nearest?.distance_m)],
      [T('近球代理—球','Proxy to ball'),metres(f.carrier_ball_distance_m)],
      [T('直接 / 第二层','Direct / second layer'),g?`${g.direct_count} / ${g.second_count}`:'—'],
      [T('全图桥 / 两跳桥','Full / two-hop bridges'),g?`${g.bridge_scopes.full_bridge_ids.length} / ${g.bridge_scopes.local_bridge_ids.length}`:'—']];
    $('metrics').replaceChildren();for(const [key,value] of metrics){const div=document.createElement('div'),dt=document.createElement('dt'),dd=document.createElement('dd');dt.textContent=key;dd.textContent=value;div.append(dt,dd);$('metrics').append(div);}
    const categories=f.change_categories||[];
    $('change').textContent=(categories.length?categories.map(causeLabel).join(' · '):f.change_status==='no_comparable_previous'?T('暂无可比较的上一帧网络。','No comparable previous graph.'):T('连接集合未改变。','Edge set unchanged.'))+` ${T('固定对手位置：','Fixed opponent: ')}${region}。`;
    $('edge-changes').replaceChildren();
    for(const e of f.edge_changes||[]){const li=document.createElement('li');li.textContent=`${e.edge_id.split('|').map(short).join(' ↔ ')} · ${e.change==='added'?T('新增','added'):T('移出','removed')} · ${metres(e.before_distance_m)} → ${metres(e.after_distance_m)} · R=${e.radius_m} m · ${e.causes.map(causeLabel).join(' / ')}`;$('edge-changes').append(li);}
    $('cadence').replaceChildren();
    for(const role of ['carrier','offball','defender']){
      const d=f.coordinate_diagnostics?.[roles()[role]]?.raw;if(!d)continue;
      const item=document.createElement('div'),title=document.createElement('strong'),detail=document.createElement('span');
      title.textContent=`${short(roles()[role])} · ${d.repeated_xy?T('原始XY保持','Raw XY held'):d.status==='coordinate_update'?T('原始坐标更新','Raw update'):d.status==='suspected_jump'?T('位移率疑点','Rate concern'):T('节奏重新确认','Cadence reset')}`;
      detail.textContent=d.repeated_xy?T('没有新增坐标，不证明真实静止。','No new XY; not proof of physical stillness.'):
        `${T('行间隔','Record interval')} ${fmt(d.record_dt_seconds,4)} s · ${T('更新间隔','Update interval')} ${fmt(d.update_dt_seconds,4)} s · ${T('逐行','Record')} ${fmt(d.record_rate_mps)} / ${T('更新','update')} ${fmt(d.update_rate_mps)} m/s · ${d.cadence_supported?T('历史节奏支持','Past cadence supported'):T('节奏依据不足','Insufficient cadence evidence')}`;
      if(d.quality_hold)detail.textContent+=T(' · 数据待核实，暂缓接入网络',' · Quality hold; excluded from graph');
      item.append(title,detail);$('cadence').append(item);
    }
    $('bridges').replaceChildren();
    const scopes=g?.bridge_scopes;
    $('bridge-note').textContent=scopes?`${T('主口径：完整可用队友图','Primary scope: full eligible teammate graph')} · ${scopes.full_node_ids.length} ${T('人，不代表全员真值','players, not complete truth')} · ${T('两跳内','within two hops')} ${scopes.local_node_ids.length} · ${T('仅局部为桥','local-only bridges')} ${scopes.local_only_bridge_ids.length}`:T('桥对照不可用','Bridge comparison unavailable');
    for(const id of (scopes?.full_bridge_ids||[])){const li=document.createElement('li');li.textContent=`${id.split('|').map(short).join(' ↔ ')} · ${T('完整可用图的桥','Bridge in the full eligible graph')}${scopes.outside_local_bridge_ids.includes(id)?T('（两跳外）',' (outside two hops)'):''}`;$('bridges').append(li);}
    for(const route of (scopes?.bypass_routes||[])){const li=document.createElement('li');li.textContent=`${route.edge_id.split('|').map(short).join(' ↔ ')} · ${T('仅两跳图为桥；全图绕行','Two-hop-only bridge; full-graph bypass')}: ${route.node_ids.map(short).join(' → ')} · ${T('不保证实际可传','not guaranteed feasible')}`;$('bridges').append(li);}
    for(const id of f.quality_excluded_ids||[]){
      const data=f.coordinate_diagnostics[id],d=data.raw.quality_hold?data.raw:data.selected;
      const li=document.createElement('li');li.textContent=`${short(id)} · ${d.cadence_supported?T('更新周期仍超阈值','Update-cycle rate exceeds threshold'):d.repeated_xy?T('疑点后的保持帧，尚未解除','Held after concern; not cleared'):T('节奏未确认，保留逐行疑点','Unconfirmed cadence; record-rate concern retained')} · ${fmt(d.decision_rate_mps)} m/s`;$('edge-changes').append(li);
    }
    const isCounter=replay.case.assessment.status!=='quality_candidate';
    $('quality').classList.toggle('warning',f.quality_excluded_ids?.length>0||f.status!=='ok');
    $('quality').textContent=f.quality_excluded_ids?.length?`${T('数据疑点：','Data concerns: ')}${f.quality_excluded_ids.map(short).join(', ')}。`+T('保留原位置，暂停相关轨迹与连接；其他有效连接保留。疑似异常不等于已证实跳点，平滑不能替代核验。','Source points remain; affected trails and edges are withheld, other valid edges remain. A concern is not a proven jump; smoothing is not verification.'):
      f.status==='before_role_selection'?T('身份固定点之前：仅作历史背景回看，不计算这组事后固定角色的网络读数。','Before role selection: retrospective context only; fixed-role graph readings are withheld.'):
      f.status!=='ok'?T('当前网络数据不足或时间／身份异常，未补造读数。','Insufficient geometry or a time/identity anomaly; no invented readings.'):
      (isCounter?T('旧告警反例保留：保持帧造成的逐行速率放大已单独核对，不再据此熄灭网络。','Legacy-warning case retained: cadence-related record-rate inflation is checked separately, not used alone to blank the graph. '):T('候选可见连续片段。','Candidate visible continuous excerpt. '))+T('球独立显示；固定近球代理不代表此刻仍然持球。','Ball displayed independently; the fixed near-ball proxy is not confirmed current possession.');
    dynamics.render(replay,index);passAudit.render(replay,index);drawPitch();drawTrend();
    window.pffNetworkState={caseId:replay.case.case_id,index,time:f.time,playing,radius:replay.parameters.radius_m,layer:replay.parameters.layer,includeEstimated:replay.parameters.include_estimated,centre:replay.parameters.centre_role,status:f.status,bridges:g?.bridge_ids||[],bridgeScopes:g?.bridge_scopes,bridgeScope:$('bridge-scope').value,frameCount:replay.frame_count,reviewStatus:'pending'};
  }

  function seek(i) {pause();if(!replay)return;index=Math.max(0,Math.min(replay.frames.length-1,i));render();}
  $('prev').onclick=()=>seek(index-1);$('next').onclick=()=>seek(index+1);
  $('timeline').oninput=()=>seek(Number($('timeline').value));
  $('play').onclick=()=>{if(!replay)return;if(playing)pause();else{if(index===replay.frames.length-1)index=0;playing=true;accumulated=0;$('play').textContent='Ⅱ';}render();};
  $('start').onclick=()=>seek(0);$('origin').onclick=()=>replay&&seek(closest(roles().origin_time));
  $('event').onclick=()=>replay&&seek(closest(replay.case.event_time));
  $('warning').onclick=()=>replay&&seek(replay.frames.findIndex(f=>f.warnings.includes('coordinate_jump')));
  $('case').onchange=()=>load(true);
  for(const el of [$('layer'),$('centre'),$('estimated'),...document.querySelectorAll('[name=radius]')])el.onchange=()=>load(false);
  for(const id of ['scope','trails','network','bridge-scope'])$(id).onchange=render;
  $('dynamic-ghost').onchange=render;
  window.addEventListener('resize',render);
  // Static labels are server-localized; reload the same case after a language switch.
  window.addEventListener('i18n:changed',()=>{pause();location.reload();});
  function tick(now){
    const delta=last?(now-last)/1000:0;last=now;
    if(playing&&replay){accumulated+=Math.min(delta,.1)*Number($('speed').value);let moved=false;
      while(index<replay.frames.length-1){const dt=replay.frames[index+1].time-replay.frames[index].time;
        if(dt<=0){pause();break;}if(accumulated<dt)break;
        if(!space.ready(index+1)){accumulated=0;break;}
        accumulated-=dt;index++;moved=true;}
      if(index===replay.frames.length-1)pause();if(moved)render();}
    requestAnimationFrame(tick);
  }
  requestAnimationFrame(tick);
  read(api).then(data=>{
    catalog=data;for(const [i,c] of data.cases.entries()){const o=document.createElement('option');o.value=c.case_id;o.textContent=`${i+1}. ${c.metadata.teams.home.join('/')} — ${c.metadata.teams.away.join('/')} · ${c.assessment.status==='quality_candidate'?T('候选','Candidate'):T('跳变反例','Jump counterexample')}`;$('case').append(o);}
    const requested=new URL(location.href).searchParams.get('case_id');if(data.cases.some(c=>c.case_id===requested))$('case').value=requested;
    return load(true);
  }).catch(error=>{$('error').textContent=error.message;$('error').hidden=false;$('loading').hidden=true;});
})();
