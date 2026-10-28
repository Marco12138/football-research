/* Event-only season evidence. No interpolation, personal records or tracking inference. */
(()=>{'use strict';
 const api='/api/football/research/team-style', $=id=>document.getElementById(id);
 let summary=null,current=null,frame=0,timer=null,offset=0,total=0,requestVersion=0,activeRequests=0,caseRequest=0;
 const labels={leading:'领先',drawing:'平局',trailing:'落后',shot:'形成射门',no_shot:'未形成射门',own_action:'5秒内出现本队控球动作',no_own_action:'5秒内未见本队控球动作',incomplete:'窗口不完整',development:'前22场',temporal_holdout:'后12场'};
 const types={Pass:'传球',Carry:'带球',Shot:'射门',Pressure:'压迫',Duel:'对抗',Interception:'拦截','Ball Receipt*':'接球','Ball Recovery':'球权恢复',Block:'封堵',Dispossessed:'失球',Miscontrol:'停球失误','Foul Committed':'犯规','Foul Won':'被犯规'};
 const fmt=(v,n=2)=>v==null?'无有效分母':Number(v).toFixed(n);
 const el=(tag,text,cls)=>{const e=document.createElement(tag);if(text!=null)e.textContent=text;if(cls)e.className=cls;return e;};
 async function get(path){activeRequests++;$('ts-loading').hidden=false;try{const r=await fetch(api+path);if(!r.ok)throw Error(`事件证据加载失败 (${r.status})，请稍后重试。`);return await r.json();}finally{activeRequests--;$('ts-loading').hidden=activeRequests===0;}}
 function fail(e){$('ts-error').hidden=false;$('ts-error').textContent=e.message;}
 function time(e){return `${e.minute??0}:${String(e.second??0).padStart(2,'0')}`;}
 function matchup(m){return `${m.home} ${m.score.join('–')} ${m.away}`;}
 function metricView(){const context=$('ts-context').value;for(const kind of ['style','efficiency']){
  const box=$('ts-'+kind);box.replaceChildren();for(const m of summary.metrics.filter(m=>m.kind===kind)){
   const r=summary.strata.find(r=>r.context===context&&r.metric===m.metric),item=el('div',null,'ts-metric'),title=el('span',m.label),value=el('strong',fmt(r?.value));
   const link=el('button',m.label+' ↗','ts-feature-link');link.onclick=()=>{$('tc-feature').dataset.requestedMetric=m.metric;return window.ResearchSections.reveal('tc-features').then(()=>dispatchEvent(new CustomEvent('teamstyle:select-feature',{detail:{metric:m.metric}})));};title.replaceChildren(link);title.append(el('small',r?`分母 ${fmt(r.denominator,0)} · ${r.matches} 场有该情境`:'当前数据无此情境'));value.append(el('small',m.unit));item.append(title,value);window.TeamFormula?.mount(item,'statsbomb',m.metric);box.append(item);
  }
 }}
 function setupCanvas(id){const c=$(id),r=c.getBoundingClientRect(),d=devicePixelRatio||1;c.width=Math.round(r.width*d);c.height=Math.round(r.height*d);const x=c.getContext('2d');x.scale(d,d);return [x,r.width,r.height];}
 function trend(){if(!summary)return;const [ctx,w,h]=setupCanvas('ts-trend'),key=$('ts-metric').value,m=summary.metrics.find(m=>m.metric===key),rows=summary.matches.map(p=>summary.match_metrics.find(r=>r.match_id===p.match_id&&r.metric===key));
  const values=rows.map(r=>r.value).filter(v=>v!=null),max=Math.max(...values)*1.12||1,left=45,right=20,top=15,bottom=32,xx=i=>left+i*(w-left-right)/33,yy=v=>h-bottom-v/max*(h-top-bottom);
  ctx.font='11px sans-serif';ctx.fillStyle='#66756d';ctx.strokeStyle='#dce3df';for(let i=0;i<=4;i++){const v=max*i/4,y=yy(v);ctx.beginPath();ctx.moveTo(left,y);ctx.lineTo(w-right,y);ctx.stroke();ctx.fillText(fmt(v,1),0,y+4);}
  let n=0,d=0,previous=null;ctx.strokeStyle='#7b8580';ctx.lineWidth=1.5;rows.forEach((r,i)=>{if(d){const p=[xx(i),yy(n/d*r.scale)];if(previous){ctx.beginPath();ctx.moveTo(...previous);ctx.lineTo(...p);ctx.stroke();}previous=p;}n+=r.numerator;d+=r.denominator;});
  rows.forEach((r,i)=>{if(r.value==null)return;ctx.fillStyle=i<22?'#b44148':'#217c9c';ctx.beginPath();ctx.arc(xx(i),yy(r.value),3.5,0,2*Math.PI);ctx.fill();if(i%5===0||i===33){ctx.fillStyle='#55685f';ctx.fillText(String(i+1),xx(i)-5,h-10);}});
  ctx.setLineDash([4,4]);ctx.strokeStyle='#8e9e95';ctx.beginPath();ctx.moveTo((xx(21)+xx(22))/2,top);ctx.lineTo((xx(21)+xx(22))/2,h-bottom);ctx.stroke();ctx.setLineDash([]);ctx.fillStyle='#475d51';ctx.fillText(m.unit,w-90,12);
 }
 function caseButton(c,m){const b=el('button',null,'ts-case');b.dataset.caseId=c.case_id;b.dataset.role=c.evidence_role||'';b.setAttribute('aria-pressed',String(current?.case.case_id===c.case_id));b.append(el('strong',`${time(c)} · ${c.player||'未知执行者'}`),el('small',`${m.date} · ${m.home===summary.team?m.away:m.home} · ${labels[c.state]||c.state}`),el('small',`${labels[c.result]||c.result} · ${labels[m.split]}`));b.onclick=()=>openCase(c.case_id).catch(fail);return b;}
 function examples(){const theme=$('ts-theme').value;const pressure=theme==='high_pressure';$('ts-positive-title').textContent=pressure?'随后出现本队控球动作':'形成射门';$('ts-negative-title').textContent=pressure?'未观察到后续控球 · 反例':'未形成射门 · 反例';$('ts-evidence-note').textContent=pressure?'相同5秒窗口，是否出现本队后续控球动作；不声称压力导致夺回球权。':theme==='long_sequence'?`至少 ${summary.thresholds.long_sequence_pass_threshold} 次传球，阈值仅由前22场确定。示例按时间顺序跨比赛轮转。`:'成功传球或带球进入前场外侧三分之一；同时保留没有形成射门的回合。';for(const [id,role] of [['ts-positive','supporting_example'],['ts-negative','counterexample']]){const box=$(id);box.replaceChildren();for(const c of summary.examples.filter(c=>c.theme===theme&&c.evidence_role===role))box.append(caseButton(c,c));}}
 async function index(){const ticket=++requestVersion,p=await get(`/matches/${$('ts-match').value}/episodes?offset=${offset}&limit=18&outcome=${encodeURIComponent($('ts-outcome').value)}`);if(ticket!==requestVersion)return;total=p.total;$('ts-index').replaceChildren(...p.items.map(c=>caseButton(c,p.match)));$('ts-page-label').textContent=total?`${offset+1}–${Math.min(offset+18,total)} / ${total}`:'没有符合条件的片段';$('ts-page-prev').disabled=offset===0;$('ts-page-next').disabled=offset+18>=total;}
 function pause(){if(timer)clearTimeout(timer);timer=null;$('ts-play').textContent='▶';}
 function step(i){frame=Math.max(0,Math.min(current.events.length-1,i));$('ts-frame').value=frame;draw();}
 function play(){if(!current)return;if(timer){pause();return;}if(frame>=current.events.length-1)step(0);$('ts-play').textContent='Ⅱ';const tick=()=>{if(frame>=current.events.length-1){pause();return;}const a=current.events[frame],b=current.events[frame+1],gap=(b.seconds??0)-(a.seconds??0);timer=setTimeout(()=>{step(frame+1);tick();},Math.max(250,gap*1000)/Number($('ts-speed').value));};tick();}
 async function openCase(id,feature=false){
  pause();const ticket=++caseRequest,data=await get((feature==='cross'?'/cross-season/cases/':feature?'/context/cases/':'/cases/')+encodeURIComponent(id));if(ticket!==caseRequest)return;
  current=data;frame=0;$('ts-replay').hidden=false;$('ts-case-title').textContent=matchup(data.match);
  $('ts-case-sub').textContent=`${time(data.case)} · ${data.case.role_label||labels[data.case.result]||'片段'} · ${labels[data.match.split]||data.match.split} · ${id}`;
  $('tc-case-reading').hidden=!data.case.metric;$('tc-case-reading').textContent=data.case.measurement||'';
  $('ts-event-source').href=`https://github.com/statsbomb/open-data/blob/${data.source_commit}/data/events/${data.match.match_id}.json`;
  $('ts-frame').max=Math.max(0,data.events.length-1);$('ts-frame').value=0;
  renderChain();
  document.querySelectorAll('[data-case-id]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.caseId===id)));
  const params=new URLSearchParams(location.search);for(const key of ['feature_case','case_id','cross_case'])params.delete(key);params.set(feature==='cross'?'cross_case':feature?'feature_case':'case_id',id);history.replaceState(null,'','?'+params);
  await window.ResearchSections.reveal('ts-evidence');draw();$('ts-replay').scrollIntoView({block:'start',behavior:'smooth'});
 }
 function renderChain(){
  if(!current)return;const en=window.currentLang?.()==='en';
  $('ts-chain').replaceChildren(...current.events.map((e,i)=>{const li=el('li'),focus=current.case.focus_ids?.includes(e.event_id),b=el('button',`${focus?'● ':''}${time(e)} ${en?e.type:types[e.type]||e.type} · ${e.player||e.team}${e.recipient?' → '+e.recipient:''}${e.outcome?' · '+e.outcome:''}`);b.dataset.focus=String(!!focus);b.onclick=()=>{pause();step(i);};li.append(b);return li;}));
 }
 function draw(){if(!current)return;const en=window.currentLang?.()==='en';const [c,w,h]=setupCanvas('ts-pitch'),pad=18,s=Math.min((w-2*pad)/120,(h-2*pad)/80),ox=(w-120*s)/2,oy=(h-80*s)/2,p=(x,y)=>[ox+x*s,oy+y*s];c.fillStyle='#edf4ed';c.fillRect(0,0,w,h);
  const metric=current.case.metric;
  if(metric==='wide_entry_pct'){c.fillStyle='#dce9bd';for(const y of [0,160/3])c.fillRect(...p(80,y),40*s,80/3*s);}
  if(['high_pressure_pct','defensive_height'].includes(metric)){c.fillStyle='#f3e1df';c.fillRect(...p(80,0),40*s,80*s);}
  c.strokeStyle='#92aa97';c.lineWidth=1;const rect=(x,y,ww,hh)=>c.strokeRect(ox+x*s,oy+y*s,ww*s,hh*s);rect(0,0,120,80);rect(0,18,18,44);rect(102,18,18,44);rect(0,30,6,20);rect(114,30,6,20);c.beginPath();c.moveTo(...p(60,0));c.lineTo(...p(60,80));c.stroke();c.beginPath();c.arc(...p(60,40),9.15*s,0,Math.PI*2);c.stroke();
  c.setLineDash([4,4]);c.beginPath();c.moveTo(...p(80,0));c.lineTo(...p(80,80));c.stroke();c.setLineDash([]);
  c.fillStyle='#586c5d';c.font='11px sans-serif';c.fillText(en?'Leverkusen →':'勒沃库森 →',ox+6,oy+12);c.fillText('Data: StatsBomb Open Data',ox+4,oy+80*s-5);
  function action(e,active){
   if(!e.start)return;const transform=q=>e.team===summary.team?q:[120-q[0],80-q[1]],start=p(...transform(e.start)),color=e.team===summary.team?'#b64049':'#23799b',focus=current.case.focus_ids?.includes(e.event_id);
   c.save();c.globalAlpha=active?1:.23;c.fillStyle=color;c.strokeStyle=color;c.lineWidth=focus?3.5:2;
   c.beginPath();c.arc(...start,active?5:2.5,0,2*Math.PI);c.fill();
   if(focus&&active){c.beginPath();c.arc(...start,10,0,2*Math.PI);c.stroke();}
   if(e.end){const end=p(...transform(e.end));if(e.type==='Carry')c.setLineDash([5,3]);c.beginPath();c.moveTo(...start);c.lineTo(...end);c.stroke();c.setLineDash([]);const a=Math.atan2(end[1]-start[1],end[0]-start[0]);c.beginPath();c.moveTo(...end);c.lineTo(end[0]-8*Math.cos(a-.4),end[1]-8*Math.sin(a-.4));c.lineTo(end[0]-8*Math.cos(a+.4),end[1]-8*Math.sin(a+.4));c.closePath();c.fill();}
   if(active){c.font='12px sans-serif';c.fillStyle='#273d31';const name=e.player||e.team,tw=c.measureText(name).width;c.fillText(name,Math.max(4,Math.min(w-tw-4,start[0]+8)),Math.max(15,start[1]-9));}
   c.restore();
  }
  if(metric)for(const e of current.events.slice(0,frame))action(e,false);
  const e=current.events[frame];action(e,true);
  // Each action is drawn independently; no player identities or motion are inferred between events.
  const gap=frame&&e.seconds!=null&&current.events[frame-1].seconds!=null?e.seconds-current.events[frame-1].seconds:null;$('ts-frame-label').textContent=`${frame+1} / ${current.events.length}`;$('ts-now').textContent=`${time(e)} · ${en?e.type:types[e.type]||e.type} · ${e.player||e.team}${e.xg!=null?' · xG '+fmt(e.xg,3):''} · ${en?'Pre-event score':'事件前比分'} ${e.score_before.join('–')}${gap!=null?' · '+(en?'Event gap ':'事件间隔 ')+fmt(gap,3)+(en?' s':'秒'):''}${!e.start?' · '+(en?'No valid start location':'无有效起点坐标'):''}`;[...$('ts-chain').querySelectorAll('button')].forEach((b,i)=>b.setAttribute('aria-current',String(i===frame)));
 }
 async function init(){summary=await get('');$('ts-meta').textContent=`34场 · ${summary.totals.events.toLocaleString()} 条事件 · ${summary.totals.possessions.toLocaleString()} 个本队回合 · 版本 ${summary.source_commit.slice(0,12)}`;for(const m of summary.metrics){$('ts-metric').append(new Option(m.label,m.metric));const tr=el('tr');[m.label,fmt(m.development),fmt(m.temporal_holdout),fmt(m.change),m.change_interval?.map(v=>fmt(v)).join(' 至 ')||'不可用'].forEach(v=>tr.append(el('td',v)));$('ts-validation-body').append(tr);}for(const m of summary.matches)$('ts-match').append(new Option(`${m.date} ${m.home} ${m.score.join(':')} ${m.away}`,m.match_id));$('ts-quality').textContent=`34场比分逐事件复算与比赛元数据一致：${summary.matches.filter(m=>m.quality.score_matches_metadata).length}/34。缺少射门xG：${summary.matches.reduce((n,m)=>n+m.quality.missing_shot_xg,0)}。后12场开始于 ${summary.matches[22].date}。`;$('ts-limitations').replaceChildren(...summary.limitations.map(t=>el('li',t)));metricView();trend();examples();const id=new URLSearchParams(location.search).get('case_id');const fid=new URLSearchParams(location.search).get('feature_case');if(fid)await openCase(fid,true);else if(id)await openCase(id);}
 $('ts-context').onchange=metricView;$('ts-metric').onchange=trend;$('ts-theme').onchange=examples;for(const id of ['ts-match','ts-outcome'])$(id).onchange=()=>{offset=0;index().catch(fail);};$('ts-page-prev').onclick=()=>{offset=Math.max(0,offset-18);index().catch(fail);};$('ts-page-next').onclick=()=>{offset+=18;index().catch(fail);};$('ts-prev').onclick=()=>{pause();step(frame-1);};$('ts-next').onclick=()=>{pause();step(frame+1);};$('ts-play').onclick=play;$('ts-frame').oninput=()=>{pause();step(Number($('ts-frame').value));};addEventListener('resize',()=>{trend();draw();});addEventListener('teamstyle:feature',e=>openCase(e.detail.caseId,true).catch(fail));$('ts-speed').onchange=()=>{if(timer){pause();play();}};init().catch(fail);
 let indexLoaded=false;$('ts-index-details').addEventListener('toggle',()=>{if($('ts-index-details').open&&!indexLoaded){indexLoaded=true;index().catch(e=>{indexLoaded=false;fail(e);});}});
 addEventListener('teamstyle:cross-case',e=>openCase(e.detail.caseId,'cross').catch(fail));
 async function restoreCrossCase(){
  const id=new URLSearchParams(location.search).get('cross_case');if(!id)return;
  for(let attempt=0;!summary&&attempt<100;attempt++)await new Promise(resolve=>setTimeout(resolve,100));
  if(!summary)throw Error('Season replay initialization unavailable');
  await openCase(id,'cross');
 }
 restoreCrossCase().catch(fail);
 addEventListener('i18n:changed',()=>{renderChain();draw();});
})();
