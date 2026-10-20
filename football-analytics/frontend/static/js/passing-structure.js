/* Snapshot graphs share the existing replay clock; camera and radius never alter evidence. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.PassingStructure=api;})(typeof window==='undefined'?globalThis:window,function(){
  'use strict';
  const PALETTE=['#087f8c','#ac3b61','#6957a5','#b06b16','#367434','#4c617d'];
  const el=id=>document.getElementById('ps-'+id),en=()=>globalThis.currentLang?.()==='en',tr=(zh,eng)=>en()?eng:zh;
  const short=id=>String(id).replace('Home-','H').replace('Away-','A'),number=x=>Number.isFinite(x)?x.toFixed(2):'—';
  function groups(row,radius){
    const ids=row.nodes.filter(p=>p.team===row.team).map(p=>p.id).sort(),adj=new Map(ids.map(id=>[id,[]]));
    // Thresholding any MST has the same components as the full Euclidean radius graph.
    for(const e of row.structure?.mst||[])if(e.distance_m<=radius){adj.get(e.source).push(e.target);adj.get(e.target).push(e.source);}
    const seen=new Set(),parts=[];for(const id of ids){if(seen.has(id))continue;const stack=[id],part=[];seen.add(id);while(stack.length){const a=stack.pop();part.push(a);for(const b of adj.get(a)){if(!seen.has(b)){seen.add(b);stack.push(b);}}}parts.push(part.sort());}return parts;
  }
  function line(ctx,a,b,color,width=2,dashed=false){ctx.beginPath();ctx.strokeStyle=color;ctx.lineWidth=width;ctx.setLineDash(dashed?[3,4]:[]);ctx.moveTo(a.x,a.y);ctx.lineTo(b.x,b.y);ctx.stroke();ctx.setLineDash([]);}
  function marker(ctx,p,color,r=5,square=false){ctx.fillStyle=color;ctx.strokeStyle='#fff';ctx.lineWidth=1.8;ctx.beginPath();square?ctx.rect(p.x-r,p.y-r,r*2,r*2):ctx.arc(p.x,p.y,r,0,Math.PI*2);ctx.fill();ctx.stroke();}
  function overlay(canvas,projection,row,mode,radius,receiver,ball){
    canvas.dataset.structureMode=mode;canvas.dataset.structureTime=row?.timestamp??'';
    if(!row?.structure||mode==='off')return;
    const ctx=canvas.getContext('2d'),p=projection.point,nodes=new Map(row.nodes.map(n=>[n.id,n])),parts=groups(row,radius);
    const color=id=>PALETTE[parts.findIndex(g=>g.includes(id))%PALETTE.length]||'#718877';
    ctx.save();
    if(mode==='mst'||mode==='radius')for(const e of row.structure.mst){
      if(mode==='radius'&&e.distance_m>radius)continue;
      line(ctx,p(nodes.get(e.source)),p(nodes.get(e.target)),mode==='mst'?(e.bottleneck?'#c16d09':'#367b81'):color(e.source),e.bottleneck&&mode==='mst'?4:2);
    }
    if(mode==='local'&&row.local_status==='ok')for(const l of row.lanes){
      const selected=l.receiver_id===receiver,a=p({x:l.start[0],y:l.start[1]}),b=p({x:l.end[0],y:l.end[1]}),c=l.near_lane||l.near_receiver?'#be3456':'#178079';
      ctx.globalAlpha=selected?1:.32;line(ctx,a,b,c,selected?3.5:1.2);const angle=Math.atan2(b.y-a.y,b.x-a.x);
      for(const sign of [-1,1])line(ctx,b,{x:b.x-8*Math.cos(angle+sign*.4),y:b.y-8*Math.sin(angle+sign*.4)},c,selected?3:1);ctx.globalAlpha=1;
      if(selected){const d=nodes.get(row.presser_id);if(d){const dx=l.end[0]-l.start[0],dy=l.end[1]-l.start[1],u=Math.max(0,Math.min(1,((d.x-l.start[0])*dx+(d.y-l.start[1])*dy)/(dx*dx+dy*dy)));line(ctx,p(d),p({x:l.start[0]+u*dx,y:l.start[1]+u*dy}),'#1469b6',2,true);}}
    }
    for(const n of row.nodes){const own=n.team===row.team,isCarrier=n.id===row.carrier_id,isPresser=n.id===row.presser_id;
      marker(ctx,p(n),isCarrier?'#c74c26':isPresser?'#1469b6':own?(mode==='radius'?color(n.id):'#207b76'):'#8c9fa8',isCarrier||isPresser?8:n.id===receiver?7:4,!own);
    }
    const labels=mode==='mst'?new Set(row.structure.mst.filter(e=>e.bottleneck).flatMap(e=>[e.source,e.target])):new Set([receiver]);
    ctx.font='11px system-ui';for(const id of labels){const n=nodes.get(id);if(!n)continue;const q=p(n);if(q.x<0||q.y<0||q.x>canvas.clientWidth||q.y>canvas.clientHeight)continue;
      const name=short(id),tw=ctx.measureText(name).width+8,x=Math.max(3,Math.min(canvas.clientWidth-tw-3,q.x+7)),y=Math.max(14,Math.min(canvas.clientHeight-5,q.y+18));ctx.fillStyle='#fffffff2';ctx.fillRect(x,y-12,tw,17);ctx.fillStyle='#273b33';ctx.fillText(name,x+4,y);}
    if(Array.isArray(ball)&&ball.length===2&&ball.every(Number.isFinite)){const q=p({x:ball[0],y:ball[1]});marker(ctx,q,'#17251e',4.5);ctx.strokeStyle='#17251e';ctx.lineWidth=1;ctx.beginPath();ctx.arc(q.x,q.y,8,0,Math.PI*2);ctx.stroke();}
    ctx.restore();
  }
  function localize(){if(typeof document==='undefined')return;document.querySelectorAll('[data-ps-zh]').forEach(n=>{n.textContent=en()?n.dataset.psEn:n.dataset.psZh;});if(el('report'))el('report').href='/api/football/research/pressing-lab/structure-audit/'+(en()?'report.en.md':'report.md');}
  const reasons={carrier_separated:['球已离开起点持球者，暂停出球图。','Ball separated from the original carrier; outlet graph paused.'],ambiguous_control:['近球归属不明确，暂停出球图。','Ambiguous near-ball control; outlet graph paused.'],missing_ball:['球坐标缺失，未补画线路。','Missing ball position; no invented lanes.'],ball_jump:['原始球坐标跳点，暂停线路判断。','Raw ball-coordinate jump; lane readings paused.'],time_gap:['时间缺口或重复时钟。','Time gap or duplicate clock.'],incomplete_positions:['位置覆盖不足，线路净空不可判定。','Incomplete positions; lane clearance unavailable.']};
  function render(row,mode,radius,receiver,caseId){
    el('radius-control').hidden=mode!=='radius';el('radius-value').textContent=Number(radius).toFixed(1)+' m';el('reading').hidden=mode==='off';el('series').hidden=mode==='off';
    if(mode==='off')return;
    if(!row){el('message').textContent=tr('正在读取结构…','Loading structure…');el('metrics').replaceChildren();return;}
    const s=row.structure,q=row.quality,l=row.lanes.find(x=>x.receiver_id===receiver),parts=groups(row,radius);
    el('context').textContent=`Metrica · ${row.timestamp.toFixed(2)}s · ${short(row.carrier_id)} · ${caseId} · ${row.version}`;
    el('metrics').replaceChildren(...[[tr('连通半径 r*','Connectivity r*'),s?.radius_m],[tr('纵深 / 米','Depth / m'),s?.depth_m],[tr('宽度 / 米','Width / m'),s?.width_m],[tr('质心半径 / 米','Centroid RMS / m'),s?.centroid_rms_m]].map(([label,value])=>{const n=document.createElement('div'),a=document.createElement('span'),b=document.createElement('strong');a.textContent=label;b.textContent=number(value)+(Number.isFinite(value)?' m':'');n.append(a,b);return n;}));
    el('message').textContent=mode==='radius'?tr(`${radius.toFixed(1)}米内：${parts.length}个连通组；阈值不改变r*。`,`Within ${radius.toFixed(1)}m: ${parts.length} components; r* is unchanged.`):tr('距离瓶颈：','Distance bottleneck: ')+(s?.mst.filter(e=>e.bottleneck).map(e=>`${short(e.source)} ↔ ${short(e.target)}`).join(' / ')||'—');
    el('local').textContent=row.local_status!=='ok'?tr(...(reasons[row.local_reason]||['当前出球图不可用；失败保留。','Outlet graph unavailable; failure retained.'])):l?tr(`${short(receiver)}：线路净空${number(l.clearance_m)}m，接应点净空${number(l.receiver_clearance_m)}m；最近线路对手${short(l.nearest_defender_id)}。`,`${short(receiver)}: lane clearance ${number(l.clearance_m)}m; receiver clearance ${number(l.receiver_clearance_m)}m; nearest lane opponent ${short(l.nearest_defender_id)}.`):tr('选择接应者查看局部线路。','Select a receiver to inspect the local lane.');
    el('history').textContent=l&&Number.isFinite(l.presser_change_m)?tr(`过去${row.history_seconds.toFixed(2)}秒，固定防守者距线路变化${l.presser_change_m>=0?'+':''}${number(l.presser_change_m)}m；负值为接近，不能单独归因于逼抢。`,`Over ${row.history_seconds.toFixed(2)}s, fixed defender-to-lane distance changed ${l.presser_change_m>=0?'+':''}${number(l.presser_change_m)}m. Negative means closer, not a causal pressing effect.`):tr('连续有效历史不足：不补算1秒变化。','Insufficient eligible history: no invented1s change.');
    el('quality').textContent=tr(`同队${q.team_count??0}/11，对手${q.opponent_count??0}；全部角色含门将，不猜角色。${q.complete_team?'':'仅观测子图。'}供应商平滑与检测标记未知；位置不是无噪声真值。`,`Teammates ${q.team_count??0}/11; opponents ${q.opponent_count??0}. All roles included, no guessed goalkeeper. ${q.complete_team?'':'Observed subgraph only. '}Provider smoothing/detection flags unknown; positions are not noise-free truth.`);
    el('legend').textContent=(mode==='local'?tr('红：线路或接应点邻近对手；青：未触发邻近。蓝色虚线是距离，不是轨迹。','Red: opponent near lane/receiver; teal: no proximity flag. Blue dotted line is a distance, not a trajectory.'):tr('青色连接骨架；橙色最长边。距离分组按颜色区分。','Teal backbone; orange longest links. Group colours denote components.'))+tr(' 曲线：橙线 r*，青线所选线路净空，单位米；缺失断线。',' Curves: orange r*, teal selected-lane clearance, metres; missing observations break curves.');
  }
  function chart(canvas,rows,index,receiver,R){
    const {ctx,w,h}=R.context(canvas),available=rows.filter(Boolean);if(!available.length)return;
    const first=available[0].timestamp,last=available.at(-1).timestamp,g=R.chartGeometry(w,h,first,last),max=Math.max(1,...available.map(r=>r.structure?.radius_m||0),...available.map(r=>r.lanes.find(l=>l.receiver_id===receiver)?.clearance_m||0))*1.1;
    const y=v=>g.bottom-v/max*(g.bottom-g.top);ctx.font='11px system-ui';ctx.fillStyle='#5e6e64';
    for(const v of [0,max/2,max]){line(ctx,{x:g.left,y:y(v)},{x:g.right,y:y(v)},'#dbe4de',1);ctx.fillText(v.toFixed(1),2,y(v)+4);}
    for(const [read,color] of [[r=>r.status==='ok'?r.structure?.radius_m:null,'#bc6d10'],[r=>r.lanes.find(l=>l.receiver_id===receiver)?.clearance_m,'#118279']]){let prev=null;for(const r of rows){const v=r&&read(r);if(Number.isFinite(v)&&prev&&r.timestamp-prev.t>0&&r.timestamp-prev.t<=.08000001)line(ctx,{x:g.x(prev.t),y:y(prev.v)},{x:g.x(r.timestamp),y:y(v)},color,2);prev=Number.isFinite(v)?{t:r.timestamp,v}:null;}}
    if(rows[index])line(ctx,{x:g.x(rows[index].timestamp),y:g.top},{x:g.x(rows[index].timestamp),y:g.bottom},'#253c30',1.5);
    ctx.fillText(first.toFixed(2)+' s',g.left,h-5);ctx.fillText(last.toFixed(2)+' s',Math.max(g.left,w-80),h-5);canvas.dataset.frameIndex=index;
  }
  return {groups,overlay,render,chart,localize,tr};
});
