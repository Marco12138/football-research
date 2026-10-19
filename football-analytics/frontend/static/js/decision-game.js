import {roundOrder,scoreboard,personalComparison} from './decision-game-core.mjs';
const $=id=>document.getElementById(`dg-${id}`),API='/api/football/research/decision-game',VERSION='decision-game-v1';
const state={catalog:null,order:[],index:0,session:null,seed:0,question:null,selection:null,records:[],started:0,assisted:false,ready:false,busy:false,revealed:false,generation:0,payload:null};
const text=(id,value)=>$(id).textContent=value,safe=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function historyRecords(){try{return JSON.parse(localStorage.getItem(VERSION)||'[]');}catch{return [];}}
function error(e){$('error').hidden=false;text('error',e.message||e);}
async function request(path,options={}){const r=await fetch(API+path,options),data=await r.json();if(!r.ok)throw Error(typeof data.detail==='string'?data.detail:JSON.stringify(data));return data;}
function send(type,extra={}){if(state.question)$('scene').contentWindow?.postMessage({type:`decision-game:${type}`,case_id:state.question.case_id,...extra},location.origin);}
function player(id){return state.question?.options.find(o=>o.id===id)?.name||({hold:'暂不传球',uncertain:'无法判断'})[id]||id;}
function refreshButton(){ $('submit').disabled=!state.selection||!state.ready||state.busy||state.revealed;$('submit').textContent=state.busy?'正在锁定…':'锁定选择，揭晓后续'; }
function choose(id){if(state.busy||state.revealed||state.payload||!state.question)return;state.selection=id;document.querySelectorAll('[data-choice]').forEach(b=>b.classList.toggle('selected',b.dataset.choice===id));send('focus',{player_id:id});text('selection',`当前选择：${player(id)}${state.ready?'':' · 观察到暂停点后可锁定'}`);refreshButton();}
function updateBoard(){const b=scoreboard(state.records);text('score',b.n?`本局一致 ${state.records.filter(r=>r.result.agreement===true).length} / ${b.n}`:'本局一致 —');$('board').innerHTML=b.rows.map(r=>`<div class="dg-board-row"><span>${r.label}</span><span class="dg-meter"><i style="width:${r.value==null?0:r.value*100}%"></i></span><b>${r.value==null?'—':(r.value*100).toFixed(0)+'%'}</b></div>`).join('')+`<p>可对照 ${b.n} 题 · 暂不传球／未判断 ${b.abstained} 题 · 全局辅助 ${b.assisted} 题 · 看过 ${b.repeated} 题</p>`;$('export').disabled=!state.records.length;}
async function loadRound(){
 const generation=++state.generation;state.question=null;state.selection=null;state.ready=false;state.revealed=false;state.busy=false;state.assisted=false;state.payload=null;
 $('error').hidden=true;$('pick').hidden=false;$('result').hidden=true;$('finish').hidden=true;$('playground').hidden=false;$('after').hidden=true;$('aid').disabled=true;text('aid','打开全局辅助');$('reason').value='';$('options').replaceChildren();refreshButton();
 text('phase','观察局面');text('selection','先看这一刻的局面。');text('round',`第 ${state.index+1} / ${state.order.length} 回合`);
 $('progress').innerHTML=state.order.map((_,i)=>`<span class="${i<state.index?'done':i===state.index?'active':''}"></span>`).join('');
 document.querySelectorAll('.dg-alternatives button').forEach(b=>{b.disabled=true;b.classList.remove('selected');});
 const q=await request(`/rounds/${state.order[state.index]}`);if(generation!==state.generation)return;state.question=q;state.started=performance.now();
 text('carrier',`${q.carrier_name} · 传球者视角`);text('context',`${q.source} · ${q.match_id} · ${Math.floor(q.t0/60)}:${(q.t0%60).toFixed(1).padStart(4,'0')}${historyRecords().some(r=>r.case_id===q.case_id)?' · 已看过':''}`);
 $('options').innerHTML=q.options.map(o=>`<button class="dg-option" data-choice="${safe(o.id)}" title="选择并看向${safe(o.name)}"><strong>${o.letter}</strong><span>${safe(o.name)}<small>#${o.number??'—'}${o.position_source==='provider_reconstructed'?' · 重建位置':''}</small></span></button>`).join('');
 document.querySelectorAll('[data-choice]').forEach(b=>{b.disabled=false;b.onclick=()=>choose(b.dataset.choice);});
 $('scene').src=`/research/player-view?lang=${window.currentLang()}&game=1&case_id=${encodeURIComponent(q.case_id)}`;
}
async function start(){if(state.busy)return;if(state.records.length&&state.records.length<state.order.length&&!confirm(window.uiText('开始新一局？已完成的选择仍保存在本机。')))return;state.seed=crypto.getRandomValues(new Uint32Array(1))[0];state.session=crypto.randomUUID();state.order=roundOrder(state.catalog.cases.map(c=>c.case_id),state.seed);state.index=0;state.records=[];updateBoard();await loadRound();}
window.addEventListener('message',e=>{
 if(e.origin!==location.origin||e.source!==$('scene').contentWindow||!state.question||e.data?.case_id!==state.question.case_id)return;
 if(e.data.type==='decision-game:status'){
   state.ready=e.data.timestamp===state.question.t0;state.assisted=state.assisted||e.data.assisted;$('aid').disabled=state.assisted;send('configure',{options:state.question.options});
   text('phase',state.revealed?'已揭晓 · 原始追踪回放':state.ready?'暂停点 · 轮到你选择':'观察中 · 尚未揭晓');refreshButton();
 }
 if(e.data.type==='decision-game:pick')choose(e.data.player_id);
});
$('aid').onclick=()=>{state.assisted=true;send('assist');$('aid').disabled=true;$('aid').textContent='全局辅助已记录';};
$('after').onclick=()=>send('after');
$('submit').onclick=async()=>{
 if(!state.question||!state.ready||!state.selection||state.busy||state.revealed)return;state.busy=true;refreshButton();const generation=state.generation;
 try{
  state.payload??={session_id:state.session,attempt_id:crypto.randomUUID(),input_sha256:state.question.input_sha256,selected_id:state.selection,reason:$('reason').value.trim(),elapsed_seconds:Math.min(86400,(performance.now()-state.started)/1000),assisted:state.assisted,seen_before:historyRecords().some(r=>r.case_id===state.question.case_id)};
  const publicMode=state.catalog.storage==='browser_only';
  const response=await request(`/rounds/${state.question.case_id}/${publicMode?'reveal':'answer'}`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(publicMode?{input_sha256:state.question.input_sha256}:state.payload)});if(generation!==state.generation)return;
  if(publicMode){response.result=personalComparison(response.evidence,state.payload.selected_id);response.record_id=state.payload.attempt_id;}
  const result=response.result;const record={...state.payload,case_id:state.question.case_id,source:state.question.source,match_id:state.question.match_id,revision:state.question.revision,version:VERSION,seed:state.seed,result,record_id:response.record_id,research_evidence:false};
  state.records.push(record);try{localStorage.setItem(VERSION,JSON.stringify([...historyRecords(),record]));}catch{error(publicMode?'浏览器无法保存历史；本局仍在当前页面，请导出后再关闭。记录未上传。':'选择已保存到本地服务；浏览器历史空间不足，请导出本局。');}
  state.revealed=true;$('pick').hidden=true;$('result').hidden=false;$('after').hidden=false;
  text('verdict',result.agreement===true?'你们选了同一人':result.agreement===false?'你看到了另一种选择':'保留判断，也是一条记录');
  $('actual').innerHTML=`<dt>你的选择</dt><dd>${safe(player(state.payload.selected_id))}</dd><dt>场上实际目标 · 供应商标签</dt><dd>${safe(result.actual_name||'未知')}</dd><dt>已发生的传球结果</dt><dd>${result.received===true?'供应商标记接到':result.received===false?'供应商未标记接到':'未知'}${result.lead_to_shot===true?' · 标记后续导向射门':''}</dd>`;
  const option=result.options.find(o=>o.id===state.payload.selected_id);
  $('readings').innerHTML=option?`<div class="dg-reading">你选的线路<strong>${option.lane_clearance_m==null?'未知':option.lane_clearance_m.toFixed(2)+' m'} 几何净空</strong>接应点最近防守者 ${option.receiver_clearance_m?.toFixed(2)??'未知'} m<br>向前 ${option.forward_m.toFixed(1)} m · 向中路 ${option.center_m.toFixed(1)} m</div>`:'<p class="dg-boundary">暂不传球和无法判断不计入传球目标一致率。</p>';
  $('details').innerHTML=result.rules.map(r=>`<div class="dg-rule">${r.label}<br><strong>${r.player_ids.map(id=>safe(player(id))).join(' / ')||'不可计算'}</strong></div>`).join('')+`<p>选项来自当前帧全部同队球员，不是厂商整个控球过程的选项并集。并列规则按均匀择一计参照。</p><p>标签来源：${safe(result.label_source)}</p>`;
  text('next',state.index===state.order.length-1?'查看本局对照':'下一回合');send('reveal',response.replay);updateBoard();
 }catch(e){error(e);}finally{state.busy=false;refreshButton();}
};
$('next').onclick=()=>{if(state.index+1<state.order.length){state.index++;loadRound().catch(error);$('playground').scrollIntoView({behavior:'smooth',block:'start'});}else{send('pause');$('playground').hidden=true;$('finish').hidden=false;const b=scoreboard(state.records);text('finish-summary',`完成 ${b.completed} 回合；${b.n} 次传球选择中 ${state.records.filter(r=>r.result.agreement===true).length} 次与比赛一致。${b.repeated} 题此前看过，${b.assisted} 题使用全局辅助。`);$('history').innerHTML=state.records.map((r,i)=>`<div class="dg-history-row"><span>${i+1}. ${safe(r.result.options.find(o=>o.id===r.selected_id)?.name||({hold:'暂不传球',uncertain:'无法判断'})[r.selected_id])}</span><span>${r.result.agreement===true?'与实际一致':r.result.agreement===false?'与实际不同':'未计分'}</span></div>`).join('');$('finish').scrollIntoView({behavior:'smooth'});}};
$('new').onclick=()=>start().catch(error);$('again').onclick=()=>start().catch(error);
$('export').onclick=()=>{const blob=new Blob([JSON.stringify({version:VERSION,session_id:state.session,seed:state.seed,case_order:state.order,records:state.records,scoreboard:scoreboard(state.records),research_evidence:false},null,2)],{type:'application/json'});const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=`decision-practice-${state.session}.json`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
$('clear-history').onclick=()=>{if(confirm(window.uiText('清除这个浏览器里的过往练习记录？已下载的文件和本地服务记录不受影响。'))){localStorage.removeItem(VERSION);text('privacy','这个浏览器的过往记录已清除；当前局仍可导出。');}};
async function init(){state.catalog=await request('');text('privacy',state.catalog.storage==='browser_only'?'个人选择、理由与成绩仅保存在此浏览器，不上传服务器。共用设备可清除历史。':'个人练习保存在本机与此浏览器，不进入科研评价。');$('new').disabled=false;await start();}
init().catch(error);
window.addEventListener('i18n:changed',()=>send('language',{lang:window.currentLang()}));
