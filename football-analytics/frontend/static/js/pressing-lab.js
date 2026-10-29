/* Origin responses contain no future frames. Reveal is a separate, receipt-gated request. */
(() => {
  'use strict';
  const el=id=>document.getElementById(`pl-${id}`),api='/api/football/research/pressing-lab',R=window.WidePressureReplay,D=window.PressingDynamics;
  const labels={actual:'实际站位',left:'左侧一步',right:'右侧一步'},short=id=>String(id).replace('Home-','H').replace('Away-','A').replace('Player','');
  const fmt=x=>Number.isFinite(x)?x.toFixed(2):'未处于线段内部';
  let catalog,packet,packetHash,receipt,outcome,prepared,scenario='actual',receiver,frame=0,timer,playing=false,ticket=0,download;
  let dynamic=[],dynamicReady=false,dynamicScenario='actual',dynamicReceiver,replayView='lanes';
  const G=window.PassingStructure,N=window.ReceptionNetwork,ps=id=>document.getElementById('ps-'+id);
  const P=window.PartitionNetwork,Q=window.PassNetwork,NR=window.NetworkReading;
  let partitionRows=[],partitionTicket=0;
  if(P){
    const option=new Option('分区与线路敏感性','partition');option.dataset.psZh='分区与线路敏感性';option.dataset.psEn='Partition and lane sensitivity';ps('mode').append(option);
    document.querySelector('.pl-outcome-grid .pl-reading').prepend(document.getElementById('pn-reading-template').content.cloneNode(true));
  }
  let structureRows=[],structureMode='off',structureReady=false;
  let receptionRows=[],receptionLoading=false,receptionReady=false;
  const base=()=>`${api}/${encodeURIComponent(catalog.run_id)}/cases/${encodeURIComponent(el('case').value)}`;
  async function json(url,options={}) {
    const response=await fetch(url,options),data=await response.json();
    if(!response.ok)throw Error(typeof data.detail==='string'?data.detail:'请核对输入后重试。');
    return data;
  }
  const post=(url,data)=>json(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
  function stop(){playing=false;clearTimeout(timer);el('play').setAttribute('aria-label','播放');el('play').querySelector('img').src='/static/icons/play.svg';}
  function line(ctx,a,b,color,width=2,dashed=false){ctx.strokeStyle=color;ctx.lineWidth=width;ctx.setLineDash(dashed?[5,4]:[]);ctx.beginPath();ctx.moveTo(a.x,a.y);ctx.lineTo(b.x,b.y);ctx.stroke();ctx.setLineDash([]);}
  function marker(ctx,p,color,size,square=false){ctx.fillStyle=color;ctx.strokeStyle='#fff';ctx.lineWidth=2;ctx.beginPath();square?ctx.rect(p.x-size,p.y-size,size*2,size*2):ctx.arc(p.x,p.y,size,0,Math.PI*2);ctx.fill();ctx.stroke();}
  function text(ctx,label,x,y,w,h,color='#234637'){
    label=window.uiText(label);
    const width=ctx.measureText(label).width+10,left=Math.max(3,Math.min(w-width-3,x)),top=Math.max(18,Math.min(h-5,y));
    ctx.fillStyle='rgba(255,255,255,.96)';ctx.fillRect(left,top-14,width,19);ctx.fillStyle=color;ctx.fillText(label,left+5,top);
  }
  function drawOrigin(){
    if(!packet)return;
    const origin=packet.origin,f=origin.frames.at(-1),s=packet.judgment.scenarios.find(x=>x.id===scenario);
    if(!s)return;
    const {ctx,w,h}=R.context(el('pitch')),actual=packet.judgment.scenarios[0];
    const points=[...actual.lanes.map(l=>({x:l.end[0],y:l.end[1]})),...f.players.filter(p=>[origin.player_id,origin.defender_id].includes(p.id)),{x:f.ball[0],y:f.ball[1]}];
    const xs=points.map(p=>p.x),ys=points.map(p=>p.y),x0=Math.max(-2,Math.min(...xs)-8),y0=Math.max(-2,Math.min(...ys)-8);
    const box={x:x0,y:y0,w:Math.max(24,Math.min(107,Math.max(...xs)+8)-x0),h:Math.max(22,Math.min(70,Math.max(...ys)+8)-y0)};
    const projection=R.projection(box,w,h,20),p=projection.point,ball=p({x:f.ball[0],y:f.ball[1]});
    R.pitch(ctx,projection,w,h);
    const lanes=s.status==='ok'?s.lanes:actual.lanes;
    for(const lane of lanes){const end=p({x:lane.end[0],y:lane.end[1]}),selected=lane.receiver_id===receiver,color=lane.lane_near_defender?'#bd354e':'#287967';
      if(selected){ctx.save();ctx.globalAlpha=.12;line(ctx,ball,end,color,packet.parameters.lane_threshold_m*2*projection.scale);ctx.restore();}
      ctx.save();ctx.globalAlpha=selected?1:.35;line(ctx,ball,end,color,selected?3:1.3);
      const angle=Math.atan2(end.y-ball.y,end.x-ball.x);line(ctx,end,{x:end.x-9*Math.cos(angle-.4),y:end.y-9*Math.sin(angle-.4)},color,selected?3:1);line(ctx,end,{x:end.x-9*Math.cos(angle+.4),y:end.y-9*Math.sin(angle+.4)},color,selected?3:1);ctx.restore();}
    for(const player of f.players){if([origin.player_id,origin.defender_id].includes(player.id))continue;
      const q=p(player),support=lanes.some(l=>l.receiver_id===player.id);marker(ctx,q,support?'#287967':player.team===origin.team?'#879e91':'#718da3',support?5:4,player.team!==origin.team);
      if(support)text(ctx,short(player.id),q.x+7,q.y-8,w,h);}
    const presser=f.players.find(x=>x.id===origin.defender_id),carrier=f.players.find(x=>x.id===origin.player_id);
    const d=p({x:s.presser_position[0],y:s.presser_position[1]}),a=p(carrier);
    if(scenario!=='actual'){const old=p(presser);ctx.strokeStyle='#1469b6';ctx.lineWidth=1;ctx.setLineDash([3,3]);ctx.strokeRect(old.x-8,old.y-8,16,16);ctx.setLineDash([]);line(ctx,old,d,'#1469b6',1,true);}
    marker(ctx,d,'#1469b6',9,true);marker(ctx,a,'#c74c26',10);marker(ctx,ball,'#14291f',3);
    text(ctx,`${short(origin.player_id)} 持球者`,a.x-90,a.y-20,w,h,'#b84724');
    text(ctx,`${short(origin.defender_id)} ${scenario==='actual'?'防守者':'假设位置'}`,d.x+10,d.y+26,w,h,'#1469b6');
    text(ctx,'进攻方向 →',w-112,22,w,h);text(ctx,'球',ball.x-25,ball.y+24,w,h);
    const scale=5*projection.scale;line(ctx,{x:16,y:h-18},{x:16+scale,y:h-18},'#315041',2);text(ctx,'5 m',16,h-27,w,h);
    el('pitch').dataset.scenario=scenario;el('pitch').dataset.cutoff=origin.timestamp;
    el('scenario-note').textContent=scenario==='actual'?'实际起点位置；阴影为所选线路的固定1.5米邻近带。':`${labels[scenario]}：只把蓝色防守者移向画面${scenario==='left'?'上':'下'}侧1米。虚线位置为实际起点，不是跑动轨迹。${s.status!=='ok'?s.reason:''}`;
  }
  function renderJudgment(){
    const j=packet.judgment,s=j.scenarios.find(v=>v.id===scenario),idList=ids=>ids?.length?ids.map(short).join('、'):'没有';
    document.querySelectorAll('[data-scenario]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.scenario===scenario)));
    el('blocked').textContent=s?.status==='ok'?idList(s.near_lanes):s?.reason||j.reason;
    el('changes').textContent=s?.status==='ok'?`新增邻近：${idList(s.newly_near_lanes)}；离开邻近带：${idList(s.released_lanes)}`:'方案不可计算';
    el('choice').textContent=s?.first_choice_id?`${short(s.first_choice_id)} 的起点几何净空最高`:'没有足够数据提出接应人假设';
    el('comparison').replaceChildren(...j.scenarios.map(v=>{
      const row=v.lanes.find(l=>l.receiver_id===receiver),node=document.createElement('article'),h=document.createElement('h3'),strong=document.createElement('strong'),note=document.createElement('p'),change=document.createElement('p');
      h.textContent=labels[v.id];strong.textContent=row?Number.isFinite(row.presser_clearance_m)?`${row.presser_clearance_m.toFixed(2)} m`:'不在线段内':'不可用';
      note.textContent=row?`主要防守者距线路 · ${row.presser_near_lane?'处于1.5米邻近带内':'未处于1.5米邻近带内'}`:v.reason;
      change.textContent=row?`全体对手综合净空 ${row.geometric_clearance_score_m.toFixed(2)} m；相对实际 ${row.clearance_change_m>=0?'+':''}${row.clearance_change_m.toFixed(2)} m`:'越界或无候选，不补猜';node.append(h,strong,note,change);return node;
    }));
    el('lanes').replaceChildren(...(s?.lanes||[]).map(l=>{const row=document.createElement('tr');
      [l.receiver_id,`${fmt(l.lane_clearance_m)}${l.lane_clearance_m===null?'':' m'}${l.nearest_lane_defender_id?' · '+short(l.nearest_lane_defender_id):''}`,`${fmt(l.receiver_clearance_m)} m`,`${l.delta_x_m.toFixed(1)} / ${l.delta_center_m.toFixed(1)} m`].forEach(value=>{const td=document.createElement('td');td.textContent=value;row.append(td);});return row;}));
    const focused=s?.lanes.find(l=>l.receiver_id===receiver);
    el('focus').textContent=focused?`当前关注 ${short(receiver)}：${focused.presser_near_lane?'蓝色防守者处于该传球线路的邻近带内':'蓝色防守者未处于该线路的邻近带内'}。`:'当前方案数据不足。';
    drawOrigin();
  }
  async function loadCase(){
    window.LaneEvidence?.reset();
    Q?.reset();
    NR?.reset();
    const current=++ticket;stop();packet=null;receipt=null;outcome=null;scenario='actual';dynamic=[];dynamicReady=false;dynamicScenario='actual';dynamicReceiver=null;replayView='lanes';el('workspace').hidden=true;el('after').hidden=true;
    structureRows=[];structureReady=false;structureMode='off';ps('mode').value='off';ps('reading').hidden=true;ps('series').hidden=true;ps('loading').textContent='';ps('radius-control').hidden=true;G.localize();
    receptionRows=[];receptionLoading=false;receptionReady=false;N.reset();
    partitionRows=[];partitionTicket++;P?.reset();
    el('dynamic-scenario').value='actual';el('dynamic-scenario').disabled=false;el('view').value='lanes';el('play').disabled=true;el('keyframes').replaceChildren();
    el('reveal').disabled=true;el('lock').disabled=false;el('export').hidden=true;el('review').reset();el('save').disabled=false;
    el('lock-status').textContent=catalog?.publication.read_only?'已发布批次判断待确认 · 后续数据未加载':'尚未保存 · 后续数据未加载';el('review-status').textContent='待人工复核 · 不自动填写';
    el('status').textContent='正在读取起点观测…';
    try{const response=await json(`${base()}/origin`);if(current!==ticket)return;packet=response.packet;packetHash=response.packet_sha256;
      const o=packet.origin,j=packet.judgment;
      el('context').textContent=`${o.match_id.replace('sample-game-','比赛 ')} · 第${o.period}半场 · ${o.timestamp.toFixed(2)}秒 · ${o.side==='left'?'左':'右'}边路`;
      el('cutoff').textContent=`只到 ${o.timestamp.toFixed(2)} 秒`;el('pair').textContent=`${o.player_id} 对 ${o.defender_id}`;
      el('motion').textContent=`历史接近速度：${Number.isFinite(j.closing_speed_mps)?j.closing_speed_mps.toFixed(2)+'米/秒（正值为接近）':'数据不足'}。`;
      el('provenance').textContent=`${packet.model_version} · 起点输入 ${packet.input_sha256.slice(0,12)} · 协议 ${packet.protocol_sha256.slice(0,12)} · 未改变既有模型与复核门槛`;
      if(j.status!=='ok'){el('status').textContent=j.reason||'此案例无法形成有效线路候选。';return;}
      const lanes=j.scenarios[0].lanes,nearest=lanes.filter(l=>Number.isFinite(l.presser_clearance_m)).sort((a,b)=>a.presser_clearance_m-b.presser_clearance_m||a.receiver_id.localeCompare(b.receiver_id))[0];
      el('receiver').replaceChildren(...lanes.map(l=>new Option(l.receiver_id,l.receiver_id)));el('receiver').value=nearest?.receiver_id||lanes[0].receiver_id;receiver=el('receiver').value;
      el('workspace').hidden=false;el('status').textContent=`${j.visible_player_count} 名起点可见球员 · ${j.candidate_count} 个接应点 · 未来帧尚未请求`;
      const url=new URL(location.href);url.searchParams.set('case_id',o.case_id);history.replaceState(null,'',url);renderJudgment();
    }catch(e){if(current===ticket)el('status').textContent=e.message;}
  }
  async function freeze(){
    const current=ticket;el('lock').disabled=true;
    try{const result=await post(`${base()}/lock`,{packet_sha256:packetHash});if(current!==ticket)return;receipt=result;el('reveal').disabled=false;
      el('lock-status').textContent=result.storage?'已核对发布批次的固定判断 · 可以揭示后续（不写私人记录）':'三种方案已在本地存档 · 可以揭示后续';
      if(download)URL.revokeObjectURL(download);download=URL.createObjectURL(new Blob([JSON.stringify({receipt,packet},null,2)],{type:'application/json'}));el('export').href=download;el('export').hidden=false;
    }catch(e){if(current===ticket){el('lock-status').textContent=e.message;el('lock').disabled=false;}}
  }
  function drawReplay(){
    if(!outcome)return;const c=outcome.replay;
    const active=structureMode!=='off',reception=structureMode==='reception',partition=structureMode==='partition',networkView=reception||partition;
    el('replay').dataset.structureActive=String(active);el('replay').dataset.receptionActive=String(reception);el('replay').dataset.partitionActive=String(partition);el('after').dataset.partitionActive=String(partition);
    el('dynamic-scenario').parentElement.hidden=active;
    el('dynamic-receiver').parentElement.hidden=networkView;
    el('view').parentElement.hidden=networkView;
    el('dynamic-lanes').closest('dl').hidden=networkView;
    document.querySelector('.pl-outcome-grid .pl-reading > .pl-stage').hidden=networkView;
    for(const n of [document.querySelector('.pl-chart-title'),el('dynamic-chart'),el('dynamic-chart').nextElementSibling,el('dynamic-status'),el('dynamic-status').nextElementSibling])n.hidden=active;
    N.render(receptionRows[frame],reception,dynamicReceiver);
    P?.render(partitionRows[frame],partition);
    Q?.render(frame,partition,P?.parameters(),P?.variant);
    NR?.render(partition?partitionRows[frame]:receptionRows[frame],structureMode,partition?P.selected:N.selected,N.radius,P?.variant,{match_id:c.match_id,case_id:c.case_id,period:c.frames[frame].period??c.period??packet.origin.period});
    const rendered=R.draw(el('replay'),c,frame,prepared,{view:replayView,fullTrail:false,box:partition?P.bounds(partitionRows[frame]):reception?N.bounds(receptionRows[frame]):replayView==='lanes'?D.bounds(c,dynamicReceiver):null}),o=outcome.outcome,reading=dynamic[frame];
    if(o.event_line&&c.frames[frame].timestamp>=o.label.action_time){const ctx=el('replay').getContext('2d'),p=rendered.projection.point,
      a=p({x:o.event_line.start[0],y:o.event_line.start[1]}),b=p({x:o.event_line.end[0],y:o.event_line.end[1]});line(ctx,a,b,'#96591e',2,true);}
    if(structureMode==='off')D.overlay(el('replay'),rendered.projection,c,frame,reading,dynamicScenario,dynamicReceiver);
    else if(reception)N.overlay(el('replay'),rendered.projection,receptionRows[frame]);
    else if(partition){
      P.overlay(el('replay'),rendered.projection,partitionRows[frame]);
      Q?.overlay(el('replay'),rendered.projection,partitionRows[frame]);
      if(o.event_line&&c.frames[frame].timestamp>=o.label.action_time){const ctx=el('replay').getContext('2d'),p=rendered.projection.point,
        a=p({x:o.event_line.start[0],y:o.event_line.start[1]}),b=p({x:o.event_line.end[0],y:o.event_line.end[1]});line(ctx,a,b,'#96591e',3,true);}
    }
    else G.overlay(el('replay'),rendered.projection,structureRows[frame],structureMode,Number(ps('radius').value),dynamicReceiver,c.frames[frame].ball);
    if(networkView)NR?.overlay(el('replay'),rendered.projection);
    G.render(structureRows[frame],networkView?'off':structureMode,Number(ps('radius').value),dynamicReceiver,c.case_id);
    if(structureMode!=='off'&&!networkView)G.chart(ps('chart'),structureRows,frame,dynamicReceiver,R);
    D.chart(el('dynamic-chart'),c,frame,dynamic,dynamicReceiver,R);
    const s=reading?.judgment?.scenarios.find(v=>v.id===dynamicScenario),l=D.lane(reading,dynamicScenario,dynamicReceiver);
    el('dynamic-status').textContent=reading?`${reading.timestamp.toFixed(2)}秒 · ${reading.status==='ok'&&s?.status==='ok'?(dynamicScenario==='actual'?'实际观测几何':'假设一步，其他位置冻结'):s?.reason||reading.reason}`:dynamicReady?'本帧无读数':'正在加载真实帧读数…';
    const names=ids=>ids?.length?ids.map(short).join('、'):'没有';
    el('dynamic-lanes').textContent=s?.status==='ok'?names(s.near_lanes):'暂停判断';
    el('dynamic-distance').textContent=l?Number.isFinite(l.presser_clearance_m)?`${l.presser_clearance_m.toFixed(2)} m · ${short(dynamicReceiver)}`:'投影不在线段内部':reading?.status==='ok'?'该接应者当前不在3–35米候选内':'不可计算';
    el('dynamic-changes').textContent=s?.status==='ok'?`新增邻近 ${names(s.newly_near_lanes)}；离开邻近带 ${names(s.released_lanes)}`:'不根据缺测或失去近球关系补猜';
    el('keyframes').querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',String(Number(b.dataset.frame)===frame)));
    el('timeline').value=frame;el('replay-status').textContent=`${c.frames[frame].timestamp.toFixed(2)}秒 · 起点 ${R.signed(c.frames[frame].timestamp-c.timestamp)}秒 · ${frame+1}/${c.frames.length} 原生观测帧`;
    el('ball-status').textContent=rendered.status.text+' · 棕色虚线若出现，为供应商事件起终点连线，不是球飞行轨迹。';
  }
  function jump(index){stop();frame=index;drawReplay();}
  function advance(){if(!playing||!outcome||!dynamicReady)return;const c=outcome.replay;if(frame===c.frames.length-1){stop();return;}
    timer=setTimeout(()=>{if(!playing)return;frame++;drawReplay();if(R.ballStatus(c,frame).kind!=='observed'){stop();return;}advance();},window.ObservedReplay.delay(c.frames,frame,frame+1,Number(el('speed').value)));}
  async function loadStructure(current){
    ps('loading').textContent=G.tr('结构读数加载中，原回放仍可用…','Loading structure; original replay remains available…');
    const c=outcome.replay;let start=0;
    try{while(start!==null){const chunk=await json(`${base()}/structure?judgment_id=${receipt.judgment_id}&start=${start}&limit=25`);if(current!==ticket)return;
      if(chunk.start!==start||chunk.total_frames!==c.frames.length||chunk.frames.length!==chunk.stop-chunk.start)throw Error('Structure chunk mismatch');
      for(const row of chunk.frames){if(row.timestamp!==c.frames[row.frame_index].timestamp)throw Error('Structure clock mismatch');structureRows[row.frame_index]=row;}
      start=chunk.next_start;drawReplay();}
      structureReady=true;ps('loading').textContent=G.tr(`${structureRows.length}帧 · 不抽样 · 结构诊断，非最佳传球预测`,`${structureRows.length} native frames · no sampling · structure, not optimal-pass prediction`);
      if(new URLSearchParams(location.search).get('structure')==='1'&&new URLSearchParams(location.search).get('network')!=='1'&&structureMode==='off'){ps('mode').value='mst';ps('mode').dispatchEvent(new Event('change'));}drawReplay();
    }catch(e){if(current===ticket)ps('loading').textContent=G.tr('结构暂不可用；原回放不受影响：','Structure unavailable; original replay unaffected: ')+e.message;}
  }
  async function loadReception(current){
    if(receptionLoading||receptionReady||!outcome)return;receptionLoading=true;
    const c=outcome.replay;let start=0;
    try{while(start!==null){const chunk=await json(`${base()}/reception-network?judgment_id=${receipt.judgment_id}&start=${start}&limit=25`);if(current!==ticket)return;
      if(chunk.start!==start||chunk.total_frames!==c.frames.length||chunk.frames.length!==chunk.stop-chunk.start)throw Error('Reception chunk mismatch');
      for(const row of chunk.frames){if(row.timestamp!==c.frames[row.frame_index].timestamp)throw Error('Reception clock mismatch');receptionRows[row.frame_index]=row;}
      start=chunk.next_start;drawReplay();}
      receptionReady=true;drawReplay();
    }catch(e){if(current===ticket)document.getElementById('rn-status').textContent=G.tr('网络加载失败：','Network loading failed: ')+e.message;}
    finally{if(current===ticket)receptionLoading=false;}
  }
  async function loadPartition(){
    if(!P||!outcome)return;
    const current=ticket,request=++partitionTicket,c=outcome.replay,params=P.parameters();partitionRows=[];drawReplay();
    const loading=document.getElementById('pn-loading');loading.textContent=G.tr('同帧三种规则加载中…','Loading three same-frame rules…');
    const query=new URLSearchParams({...params,judgment_id:receipt.judgment_id});
    try{let start=0;while(start!==null){
      const chunk=await json(`${base()}/partition-network?${query}&start=${start}&limit=25`);
      if(current!==ticket||request!==partitionTicket)return;
      if(chunk.start!==start||chunk.total_frames!==c.frames.length||chunk.frames.length!==chunk.stop-chunk.start)throw Error('Partition chunk mismatch');
      for(const row of chunk.frames){if(row.timestamp!==c.frames[row.frame_index].timestamp)throw Error('Partition clock mismatch');partitionRows[row.frame_index]=row;}
      start=chunk.next_start;drawReplay();
    }loading.textContent=G.tr(`${partitionRows.length}个原生帧 · 三种规则共用坐标 · 未改旧模型`,`${partitionRows.length} native frames · shared coordinates across rules · old model unchanged`);
    }catch(e){if(current===ticket&&request===partitionTicket)loading.textContent=G.tr('分区加载失败：','Partition load failed: ')+e.message;}
  }
  async function reveal(){
    if(!receipt)return;const current=ticket;el('reveal').disabled=true;
    try{const result=await json(`${base()}/outcome?judgment_id=${receipt.judgment_id}`);if(current!==ticket)return;outcome=result;
      const c=result.replay,o=result.outcome,l=o.label;prepared=R.prepare(c);frame=c.frames.findIndex(f=>Math.abs(f.timestamp-c.timestamp)<1e-6);
      el('after').hidden=false;el('timeline').max=c.frames.length-1;
      const actionNames={pass:'传球',carry:'持球推进代理',other:'其他明确动作',no_action:'窗口内无目标动作',unknown:'无法判断'};
      el('actual').textContent=`后续暂定记录：${actionNames[l.action]}${o.observed_receiver_id?' → '+o.observed_receiver_id:''}${Number.isFinite(l.action_time)?'，起点后 '+(l.action_time-c.timestamp).toFixed(2)+' 秒':''}。`;
      el('agreement').textContent={match:'实际接球者与起点首选一致。',different:`实际接球者不是起点首选，在原候选中排第 ${o.observed_receiver_rank}。`,outside_candidate_set:'实际接球者不在起点3–35米候选内，保留为候选覆盖不足。',not_applicable:'本例没有可核对的原事件传球接球者，不计算命中。'}[o.comparison_status];
      el('label-source').textContent=`标签来源：${l.action_source==='original_event'?'原始事件':l.action_source==='tracking_displacement_rule'?'追踪位移规则':'未知或混合规则'}；状态：暂定。歧义：${l.reasons.join('、')||'仍待人工复核'}。`;
      el('action-time').disabled=!Number.isFinite(l.action_time);el('evidence').min=c.frames[0].timestamp;el('evidence').max=c.frames.at(-1).timestamp;el('evidence').value=l.action_time??c.timestamp;
      dynamicReceiver=receiver;const ids=[...new Set(c.frames[frame].players.filter(p=>p.team===c.team&&p.id!==c.player_id).map(p=>p.id))].sort();
      el('dynamic-receiver').replaceChildren(...ids.map(id=>new Option(id,id)));el('dynamic-receiver').value=dynamicReceiver;
      el('keyframes').replaceChildren(...result.keyframes.map(k=>{const b=document.createElement('button');b.type='button';b.dataset.frame=k.frame_index;b.textContent=`${k.labels.join(' / ')} · ${R.signed(k.timestamp-c.timestamp)}s`;b.addEventListener('click',()=>jump(k.frame_index));return b;}));
      el('review').hidden=catalog.publication.read_only;el('public-note').hidden=!catalog.publication.read_only;
      Q?.load({run:catalog.run_id,caseId:c.case_id,receipt:receipt.judgment_id,frames:c.frames,jump:(index,id)=>{if(id)P?.selectEdge(id);jump(index);el('replay').scrollIntoView({behavior:'smooth',block:'center'});}});
      window.LaneEvidence?.load({run:catalog.run_id,caseId:c.case_id,receipt:receipt.judgment_id,frames:c.frames,jump:(time,id)=>{
        if(id&&ids.includes(id)){dynamicReceiver=id;el('dynamic-receiver').value=id;}
        if(structureMode!=='reception'){structureMode='local';ps('mode').value='local';}replayView='lanes';el('view').value='lanes';
        const index=c.frames.reduce((best,f,i)=>Math.abs(f.timestamp-time)<Math.abs(c.frames[best].timestamp-time)?i:best,0);
        jump(index);el('replay').scrollIntoView({behavior:'smooth',block:'center'});
      }});
      el('status').textContent='后续已揭示 · 起点判断保持原样 · 未训练或重算参数';drawReplay();el('after').scrollIntoView({behavior:'smooth',block:'start'});
      loadStructure(current);
      if(new URLSearchParams(location.search).get('network')==='1'&&ps('mode').querySelector('option[value="reception"]')){ps('mode').value='reception';ps('mode').dispatchEvent(new Event('change'));}
      if(P&&new URLSearchParams(location.search).get('partition')==='1'){ps('mode').value='partition';ps('mode').dispatchEvent(new Event('change'));}
      let start=0;while(start!==null){const chunk=await json(`${base()}/dynamics?judgment_id=${receipt.judgment_id}&start=${start}&limit=${result.dynamic_chunk_size}`);if(current!==ticket)return;
        if(chunk.start!==start||chunk.total_frames!==c.frames.length||chunk.frames.length!==chunk.stop-chunk.start)throw Error('动态分块不连续，已停止播放。');
        for(const row of chunk.frames){if(row.timestamp!==c.frames[row.frame_index].timestamp)throw Error('动态读数与原始时间不一致。');dynamic[row.frame_index]=row;}start=chunk.next_start;drawReplay();}
      dynamicReady=true;el('play').disabled=false;drawReplay();
    }catch(e){if(current===ticket){el('lock-status').textContent=e.message;el('reveal').disabled=false;}}
  }
  async function reviewStatus(){if(!receipt||!el('reviewer').value)return;const current=ticket,reviewer=el('reviewer').value;
    try{const data=await json(`${base()}/reviews?judgment_id=${receipt.judgment_id}&reviewer_id=${encodeURIComponent(reviewer)}`);if(current!==ticket||reviewer!==el('reviewer').value)return;
      el('save').disabled=data.status==='saved';el('review-status').textContent=data.status==='saved'?'此复核者的意见已保存，不覆盖。':'待人工复核';
    }catch(e){if(current===ticket&&reviewer===el('reviewer').value)el('review-status').textContent=e.message;}}
  async function saveReview(event){event.preventDefault();if(!receipt||!outcome)return;el('save').disabled=true;const current=ticket;
    try{await post(`${base()}/reviews`,{judgment_id:receipt.judgment_id,reviewer_id:el('reviewer').value,rating:el('rating').value,notes:el('notes').value,evidence_time:Number(el('evidence').value)});
      if(current===ticket)el('review-status').textContent='意见已保存，仅为本地探索性讨论，不改变旧初评或模型门槛。';
    }catch(e){if(current===ticket){el('review-status').textContent=e.message;el('save').disabled=false;}}}
  el('case').addEventListener('change',loadCase);el('receiver').addEventListener('change',()=>{receiver=el('receiver').value;renderJudgment();});
  document.querySelectorAll('[data-scenario]').forEach(b=>b.addEventListener('click',()=>{scenario=b.dataset.scenario;renderJudgment();}));
  el('lock').addEventListener('click',freeze);el('reveal').addEventListener('click',reveal);
  el('prev').addEventListener('click',()=>{if(outcome)jump(Math.max(0,frame-1));});el('next').addEventListener('click',()=>{if(outcome)jump(Math.min(outcome.replay.frames.length-1,frame+1));});
  el('timeline').addEventListener('input',()=>jump(Number(el('timeline').value)));
  el('play').addEventListener('click',()=>{if(playing){stop();return;}if(!outcome||!dynamicReady)return;if(frame===outcome.replay.frames.length-1)frame=0;playing=true;el('play').setAttribute('aria-label','暂停');el('play').querySelector('img').src='/static/icons/pause.svg';advance();});
  el('speed').addEventListener('change',()=>{if(playing){clearTimeout(timer);advance();}});
  el('action-time').addEventListener('click',()=>{if(outcome){const t=outcome.outcome.label.action_time;const i=outcome.replay.frames.reduce((best,f,i)=>Math.abs(f.timestamp-t)<Math.abs(outcome.replay.frames[best].timestamp-t)?i:best,0);jump(i);}});
  el('dynamic-scenario').addEventListener('change',()=>{dynamicScenario=el('dynamic-scenario').value;drawReplay();});
  el('dynamic-receiver').addEventListener('change',()=>{dynamicReceiver=el('dynamic-receiver').value;drawReplay();});
  el('view').addEventListener('change',()=>{replayView=el('view').value;drawReplay();});
  ps('mode').addEventListener('change',()=>{structureMode=ps('mode').value;if(structureMode!=='off'){replayView=structureMode==='local'?'lanes':'full';el('view').value=replayView;dynamicScenario='actual';el('dynamic-scenario').value='actual';}el('dynamic-scenario').disabled=structureMode!=='off';if(structureMode==='reception')loadReception(ticket);if(structureMode==='partition')loadPartition();drawReplay();});
  N.init(drawReplay);
  NR?.init(drawReplay);
  Q?.init(drawReplay);
  P?.init(drawReplay,loadPartition);
  ps('radius').addEventListener('input',drawReplay);
  ps('chart').addEventListener('click',event=>{if(!outcome||!structureReady)return;const rect=event.currentTarget.getBoundingClientRect(),g=R.chartGeometry(rect.width,rect.height,0,1);jump(R.nearestFrame(outcome.replay,(event.clientX-rect.left-g.left)/(g.right-g.left)));});
  el('dynamic-chart').addEventListener('click',event=>{if(!outcome)return;const rect=event.currentTarget.getBoundingClientRect(),g=R.chartGeometry(rect.width,rect.height,0,1);jump(R.nearestFrame(outcome.replay,(event.clientX-rect.left-g.left)/(g.right-g.left)));});
  el('review').addEventListener('submit',saveReview);el('reviewer').addEventListener('change',reviewStatus);
  document.addEventListener('visibilitychange',()=>{if(document.hidden)stop();});new ResizeObserver(()=>{drawOrigin();drawReplay();}).observe(el('pitch'));
  window.addEventListener('i18n:changed',()=>{G.localize();if(structureReady)ps('loading').textContent=G.tr(`${structureRows.length}帧 · 不抽样 · 结构诊断，非最佳传球预测`,`${structureRows.length} native frames · no sampling · structure, not optimal-pass prediction`);drawOrigin();drawReplay();});
  G.localize();
  (async()=>{try{catalog=await json(api);el('case').replaceChildren(...catalog.cases.map((c,i)=>new Option(`${i+1}. ${c.match_id.replace('sample-game-','比赛 ')} · ${c.player_id} · ${c.timestamp.toFixed(2)}秒`,c.case_id)));
    const requested=new URLSearchParams(location.search).get('case_id');if(catalog.cases.some(c=>c.case_id===requested))el('case').value=requested;await loadCase();
  }catch(e){el('status').textContent=e.message;}})();
})();
