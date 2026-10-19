import * as THREE from '/static/vendor/three/0.180.0/three.module.js';
import {displayFrame,clock,finiteViewPoint} from './player-view-core.mjs';
import {createPlayer,posePlayer,createPitch,createBall,disposePresentation} from './player-presentation.js';
import {gaitDistances,PRESENTATION} from './player-presentation-core.mjs';

const $=id=>document.getElementById(`pv-${id}`), API='/api/football/research/player-view';
const state={catalog:null,case:null,frames:[],index:0,observer:null,yaw:0,pitch:-.10,playing:false,
  assisted:false,phase:'observe',lock:null,rules:null,reveal:null,lastTick:0,elapsed:0,generation:0,gaits:[]};
const world={scene:null,renderer:null,camera:null,people:new Map(),labels:new Map(),goals:[],ball:null};
const game={enabled:!!document.querySelector('[data-game-embed]'),options:[],selected:null,lastNotice:''};
const COLORS=[0x126da1,0xd64f42];
const name=id=>state.case?.roster[id]?.name||id||'未知';
const number=id=>state.case?.roster[id]?.number??'';
const text=(id,value)=>{$(id).textContent=value;};
const safe=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
async function request(path,options={}){const response=await fetch(API+path,options);const value=await response.json();if(!response.ok)throw Error(typeof value.detail==='string'?value.detail:JSON.stringify(value.detail));return value;}
function fail(e){text('error',e.message||String(e));}
const binding=()=>new URLSearchParams({observer_id:state.lock.binding.observer_id,token:state.lock.token,assisted:String(state.lock.binding.assisted),...(state.rules?{receipt:state.rules.rules_receipt}:{})});
function teamIndex(team){return state.case.teams.findIndex(t=>t.id===team);}
function attackSign(){const p=state.frames[state.index]?.players.find(p=>p.id===state.observer);return state.case?.teams.find(t=>t.id===p?.team)?.attack_sign||1;}
function nativeFrame(){return state.frames[state.index];}

function buildScene(){
  disposePresentation(world.scene);world.scene=new THREE.Scene();world.goals=createPitch(world.scene,state.case.pitch);
  world.people.clear();world.labels.clear();$('labels').replaceChildren();
  world.ball=createBall();world.scene.add(world.ball.root);
  for(const [id,p] of Object.entries(state.case.roster))addPerson(id,p);
  for(const key of ['goal-left','goal-right','ball']){const el=document.createElement('span');el.className='pv-name goal';$('labels').append(el);world.labels.set(key,el);}
}
function addPerson(id,p){
  const color=COLORS[teamIndex(p.team)]||0x777777;
  const player=createPlayer(color,p.number);world.scene.add(player.root);world.people.set(id,player);
  const el=document.createElement('span');el.className='pv-name';el.textContent=`${p.number??''} ${p.name}`;$('labels').append(el);world.labels.set(id,el);
}
function initializeRenderer(){
  try{
    if(new URLSearchParams(location.search).has('no_webgl'))throw Error('QA fallback');
    world.renderer=new THREE.WebGLRenderer({antialias:true,preserveDrawingBuffer:true});
    world.renderer.setPixelRatio(Math.min(devicePixelRatio,2));world.renderer.outputColorSpace=THREE.SRGBColorSpace;
    world.renderer.toneMapping=THREE.ACESFilmicToneMapping;world.renderer.toneMappingExposure=1.05;
    world.renderer.shadowMap.enabled=true;world.renderer.shadowMap.type=THREE.PCFSoftShadowMap;
    world.camera=new THREE.PerspectiveCamera(60,1,.06,220);$('scene').prepend(world.renderer.domElement);
    new ResizeObserver(resize).observe($('scene'));
  }catch(e){$('fallback').hidden=false;world.renderer=null;text('warning','三维不可用：已回退二维观测回放。');}
}
function resize(){if(!world.renderer)return;const w=$('scene').clientWidth,h=$('scene').clientHeight;world.renderer.setSize(w,h);world.camera.aspect=w/h;world.camera.fov=THREE.MathUtils.radToDeg(2*Math.atan(Math.tan(Math.PI/4)/(w/h)));world.camera.updateProjectionMatrix();}
function setObserver(id,resetDirection=true){if(!state.case)return;state.observer=id;$('observer').value=id;if(resetDirection){state.yaw=attackSign()>0?0:Math.PI;state.pitch=-.10;}render();}
function drawMap(frame,canvas,full=false){
  const c=canvas.getContext('2d'),w=canvas.width,h=canvas.height,L=state.case.pitch.length,W=state.case.pitch.width,pad=8;
  const px=x=>pad+x/L*(w-2*pad),py=y=>pad+y/W*(h-2*pad);
  c.fillStyle='#e8eee6';c.fillRect(0,0,w,h);c.strokeStyle='#6a876e';c.lineWidth=1;
  c.strokeRect(pad,pad,w-pad*2,h-pad*2);c.beginPath();c.moveTo(px(L/2),pad);c.lineTo(px(L/2),h-pad);c.stroke();
  c.beginPath();c.ellipse(px(L/2),py(W/2),9.15/L*(w-2*pad),9.15/W*(h-2*pad),0,0,Math.PI*2);c.stroke();
  const obs=frame.players.find(p=>p.id===state.observer);if(!obs)return;
  c.fillStyle='#36513f';c.font='10px sans-serif';c.textAlign='left';c.fillText(window.uiText(attackSign()>0?'本方':'对方'),pad+2,h/2-6);c.textAlign='right';c.fillText(window.uiText(attackSign()>0?'对方':'本方'),w-pad-2,h/2-6);c.textAlign='left';
  c.fillStyle='#efc65a45';c.beginPath();c.moveTo(px(obs.x),py(obs.y));for(let a=state.yaw-Math.PI/4;a<=state.yaw+Math.PI/4+.01;a+=.08)c.lineTo(px(obs.x+24*Math.cos(a)),py(obs.y+24*Math.sin(a)));c.closePath();c.fill();
  const people=full?frame.players:frame.players.filter(p=>p.id===state.observer);
  for(const p of people){c.fillStyle=p.id===state.observer?'#e7a912':`#${(COLORS[teamIndex(p.team)]||0x777777).toString(16)}`;c.beginPath();c.arc(px(p.x),py(p.y),p.id===state.observer?4:3,0,Math.PI*2);c.fill();if(full&&canvas===$('fallback')){c.font='12px sans-serif';c.fillText(`${number(p.id)} ${name(p.id)}`,px(p.x)+5,py(p.y)-5);}}
  if(full&&frame.ball){c.fillStyle='#202d28';c.beginPath();c.arc(px(frame.ball.x),py(frame.ball.y),3,0,Math.PI*2);c.fill();}
}
const ray=new THREE.Raycaster(),target=new THREE.Vector3();let occupied=[];
function labelAt(id,point,objects=[]){
  const el=world.labels.get(id);if(!el)return;
  const anchor=point.clone();if(!['goal-left','goal-right','ball'].includes(id))anchor.y-=.2;
  const delta=anchor.sub(world.camera.position),distance=delta.length();
  ray.set(world.camera.position,delta.normalize());const obstructed=objects.length&&ray.intersectObjects(objects,true).some(hit=>hit.distance<distance-.35);
  target.copy(point).project(world.camera);
  let visible=$('label-toggle').checked&&target.z>-1&&target.z<1&&Math.abs(target.x)<.98&&Math.abs(target.y)<.96&&!obstructed;
  el.hidden=!visible;if(visible){const x=(target.x*.5+.5)*$('scene').clientWidth,y=(-target.y*.5+.5)*$('scene').clientHeight;el.style.left=`${x}px`;el.style.top=`${y}px`;
    const w=el.offsetWidth,h=el.offsetHeight,r={left:x-w/2-3,right:x+w/2+3,top:y-h-3,bottom:y+3};
    visible=r.left>=2&&r.right<$('scene').clientWidth-2&&!occupied.some(a=>r.left<a.right&&r.right>a.left&&r.top<a.bottom&&r.bottom>a.top);
    if(visible)occupied.push(r);el.hidden=!visible;
  }
}
function render(alpha=0){
  if(!state.case||!state.frames.length)return;
  const renderStart=performance.now();
  const raw=nativeFrame(),next=state.frames[state.index+1],frame=displayFrame(raw,next,alpha,state.case.nominal_interval_s,$('interpolate').checked&&state.playing);
  const obs=frame.players.find(p=>p.id===state.observer),L=state.case.pitch.length,W=state.case.pitch.width;
  text('time',clock(raw.timestamp));text('frame',`${state.index+1} / ${state.frames.length}`);$('timeline').value=state.index;
  text('mode',frame.display_interpolated?'显示补间 · 测量仍取原帧':'原始观测帧');text('view-name',name(state.observer));
  const prev=state.frames[state.index-1],gap=prev?raw.timestamp-prev.timestamp:0;
  let warning=!obs?'所选球员本帧缺测；视角暂停。':gap>2*state.case.nominal_interval_s+1e-6?`观测间隔 ${gap.toFixed(2)} 秒，中间运动未知。`:'';
  if(!world.renderer)warning='三维不可用：二维观测回放。'+warning;
  if(raw.control?.reason?.includes('跳变'))warning+=' 球坐标跳变，不连接或吸附。';
  text('warning',warning);text('map-label',state.assisted?'全局辅助 · 已记录':'有限视角');
  drawMap(frame,$('map'),state.assisted);
  if(world.renderer&&obs){
    const roots=[];
    for(const [id,obj] of world.people){
      const p=frame.players.find(p=>p.id===id);obj.root.visible=!!p&&id!==state.observer;
      if(!p||id===state.observer){world.labels.get(id).hidden=true;continue;}
      obj.root.position.set(p.x-L/2,0,p.y-W/2);roots.push(obj.root);
      const v=raw.motion?.[id],speed=v?Math.hypot(...v):0;
      const gait=state.gaits[state.index]?.[id];
      obj.body.rotation.y=gait?.heading??((state.case.teams.find(t=>t.id===p.team)?.attack_sign||1)*Math.PI/2);
      const native=raw.players.find(q=>q.id===id),extra=frame.display_interpolated&&native?Math.hypot(p.x-native.x,p.y-native.y):0;
      posePlayer(obj,speed,(gait?.distance||0)+extra,!!gait?.continuous,p.position_source==='provider_reconstructed');
    }
    world.camera.position.set(obs.x-L/2,PRESENTATION.eyeHeight,obs.y-W/2);
    world.camera.lookAt(world.camera.position.clone().add(new THREE.Vector3(Math.cos(state.yaw)*Math.cos(state.pitch),Math.sin(state.pitch),Math.sin(state.yaw)*Math.cos(state.pitch))));
    if(frame.ball){const b=frame.ball;world.ball.root.visible=true;world.ball.root.position.set(b.x-L/2,0,b.y-W/2);world.ball.sphere.visible=b.z!=null;world.ball.sphere.position.y=b.z??0;world.ball.ring.position.y=.03;}else world.ball.root.visible=false;
    world.renderer.render(world.scene,world.camera);
    const bounds=$('scene').getBoundingClientRect();occupied=[...$('scene').querySelectorAll('.pv-hud,.pv-minimap,#pv-warning')].filter(el=>el.textContent.trim()).map(el=>{const r=el.getBoundingClientRect();return {left:r.left-bounds.left-3,right:r.right-bounds.left+3,top:r.top-bounds.top-3,bottom:r.bottom-bounds.top+3};});
    for(const p of [...frame.players].sort((a,b)=>Math.hypot(a.x-obs.x,a.y-obs.y)-Math.hypot(b.x-obs.x,b.y-obs.y))){if(p.id===state.observer)continue;const label=world.labels.get(p.id);label.className=`pv-name ${p.team!==obs.team?'opponent':''} ${game.enabled&&game.selected===p.id?'game-selected':''}`;label.style.backgroundColor=`#${COLORS[teamIndex(p.team)].toString(16)}`;
      if(game.enabled){const option=game.options.find(o=>o.id===p.id);label.textContent=`${option?option.letter+' · ':'对手 · '}${number(p.id)} ${name(p.id)}`;label.style.backgroundColor=`#${COLORS[teamIndex(p.team)].toString(16)}`;world.people.get(p.id).marker.material.color.set(game.selected===p.id?0xf0c551:COLORS[teamIndex(p.team)]);label.onclick=option?()=>parent.postMessage({type:'decision-game:pick',case_id:state.case.case_id,player_id:p.id},location.origin):null;}
      labelAt(p.id,new THREE.Vector3(p.x-L/2,1.85,p.y-W/2),roots.filter(r=>r!==world.people.get(p.id).root));}
    world.goals.forEach(g=>{const id=g.sign<0?'goal-left':'goal-right';world.labels.get(id).textContent=g.sign===attackSign()?'对方球门':'本方球门';labelAt(id,new THREE.Vector3(g.x,3,0),roots);});
    if(frame.ball){world.labels.get('ball').textContent=frame.ball.z==null?'球 · 高度未知':`球 · ${frame.ball.z.toFixed(2)} m`;labelAt('ball',new THREE.Vector3(frame.ball.x-L/2,(frame.ball.z??0)+.45,frame.ball.y-W/2),roots);}else world.labels.get('ball').hidden=true;
  }else if(!world.renderer){const c=$('fallback');c.width=$('scene').clientWidth*2;c.height=$('scene').clientHeight*2;const visible=state.assisted?frame:{...frame,players:frame.players.filter(p=>obs&&(p.id===obs.id||finiteViewPoint(p,obs,state.yaw))),ball:obs&&frame.ball&&finiteViewPoint(frame.ball,obs,state.yaw)?frame.ball:null};drawMap(visible,c,true);}
  if(!obs){state.playing=false;text('play','▶');for(const el of world.labels.values())el.hidden=true;}
  const control=raw.control,dist=raw.ball&&obs?Math.hypot(raw.ball.x-obs.x,raw.ball.y-obs.y).toFixed(2):'未知';
  text('possession',`供应商持球：${control?.provider_player_id?name(control.provider_player_id):'未知'} ｜ 近球代理：${control?.geometric_player_id?name(control.geometric_player_id):'未知'} ｜ ${control?.reason||'归属未知'} ｜ 观察者距球 ${dist} m`);
  if(state.phase==='revealed'&&raw.geometry)showRules(raw.geometry,true);
  window.__PLAYER_VIEW_QA__={caseId:state.case.case_id,observer:state.observer,index:state.index,timestamp:raw.timestamp,frameCount:state.frames.length,
    phase:state.phase,assisted:state.assisted,inputHash:state.inputHash,renderer:!!world.renderer,positions:frame.players.map(p=>({id:p.id,x:p.x,y:p.y})),
    nativePositions:raw.players.map(p=>({id:p.id,x:p.x,y:p.y})),ball:frame.ball,geometryHash:state.rules?.judgment_id,presentationVersion:PRESENTATION.version,
    avatarRig:world.renderer?[...world.people].filter(([id,o])=>o.root.visible).map(([id,o])=>({id,bones:o.mesh.skeleton.bones.length,pose:o.mesh.userData.pose,bodyYaw:o.body.rotation.y})):[],
    meshPositions:world.renderer?[...world.people].filter(([id,o])=>o.root.visible).map(([id,o])=>({id,x:o.root.position.x+L/2,y:o.root.position.z+W/2})):[],
    camera:world.renderer?{x:world.camera.position.x+L/2,y:world.camera.position.z+W/2,height:world.camera.position.y}:null,
    renderMilliseconds:performance.now()-renderStart,drawCalls:world.renderer?.info.render.calls,triangles:world.renderer?.info.render.triangles};
  if(game.enabled){const notice={type:'decision-game:status',case_id:state.case.case_id,timestamp:raw.timestamp,t0:state.case.t0,assisted:state.assisted,phase:state.phase,playing:state.playing};const key=JSON.stringify(notice);if(key!==game.lastNotice){game.lastNotice=key;parent.postMessage(notice,location.origin);}}
}
function showRules(g,dynamic=false){
  const prefix=dynamic?'当前观测':'锁定起点';
  const roles={carrier:'持球代理',support:'无球队友',defender:'防守者',unknown:'归属不明'};
  $('rules').innerHTML=`<p>${prefix} · ${safe(name(g.observer_id))} · ${roles[g.observer_role]||'不可用'}<br>边线距离 ${g.sideline_distance_m?.toFixed(2)??'未知'} m</p>`+
    (g.lanes||[]).map((r,i)=>`<div class="pv-lane ${r.lane_near||r.receiver_near?'warn':''}"><strong>${i+1}. ${safe(name(r.receiver_id))} · 几何净空 ${r.geometric_clearance_m.toFixed(2)} m</strong><span>线路 ${r.lane_clearance_m.toFixed(2)} m · 接应点 ${r.receiver_clearance_m.toFixed(2)} m</span><span>向前 ${r.delta_x_m.toFixed(1)} m · 向中路 ${r.delta_center_m.toFixed(1)} m</span><span>过去1秒线路变化 ${r.lane_change_1s_m==null?'未知':r.lane_change_1s_m.toFixed(2)+' m'}${g.observer_role==='defender'?` · 你距线路 ${r.observer_lane_distance_m.toFixed(2)} m`:''}</span><span>${r.lane_near?'线路邻近防守者；':''}${r.receiver_near?'接应点邻近防守者；':''}${r.position_source==='provider_reconstructed'?'接应位置为供应商重建':''}</span></div>`).join('')+(!g.lanes?.length?'<p>当前持球归属或位置不足，未生成接应排序。</p>':'')+
    `<details><summary>周边关系（${g.relations?.length||0}人）</summary>${(g.relations||[]).map(r=>`<div class="pv-lane">${safe(name(r.player_id))} · ${r.team_relation==='teammate'?'队友':'对手'}<br>${r.distance_m.toFixed(1)} m · 进攻轴方位 ${r.bearing_attack_degrees.toFixed(0)}° · 边线 ${r.sideline_distance_m.toFixed(1)} m${r.position_source==='provider_reconstructed'?' · 重建':''}</div>`).join('')}</details>`;
  if(dynamic&&state.rules){const frozen=state.rules.geometry;$('rules').insertAdjacentHTML('afterbegin',`<details><summary>锁定判断 · ${safe(name(frozen.observer_id))} · ${clock(frozen.timestamp)}</summary>${frozen.lanes.map(r=>`<p>${safe(name(r.receiver_id))}：线路 ${r.lane_clearance_m.toFixed(2)} m；接应点 ${r.receiver_clearance_m.toFixed(2)} m</p>`).join('')||'起点归属不足，未生成排序。'}</details>`);}
}
function resetWorkflow(){state.phase='observe';state.lock=null;state.rules=null;state.reveal=null;state.assisted=false;state.playing=false;state.elapsed=0;$('assist').checked=false;$('assist').disabled=false;$('form').hidden=false;$('saved').hidden=true;for(const id of ['rules','outcome','keyframes','quality','error'])text(id,'');$('unlock').disabled=true;$('reveal').disabled=true;$('lock').disabled=false;text('choice','');$('choice').value='';$('reason').value='';text('play','▶');for(const stage of ['observe','rules','reveal'])$(`stage-${stage}`).classList.toggle('active',stage==='observe');}
async function loadCase(id){
  const generation=++state.generation;resetWorkflow();game.options=[];game.selected=null;game.lastNotice='';state.case=null;state.frames=[];window.__PLAYER_VIEW_QA__=null;$('observer').disabled=true;text('context','正在读取原始片段…');
  for(const key of ['prev','play','next','pause-point','direction','motion','timeline','lock'])$(key).disabled=true;
  const value=await request(`/${id}/origin`);if(generation!==state.generation)return;
  state.case=value.packet;state.inputHash=value.input_sha256;state.frames=value.packet.frames;state.gaits=gaitDistances(state.frames,state.case.nominal_interval_s);state.index=0;
  $('timeline').max=state.frames.length-1;
  $('observer').replaceChildren(...Object.values(state.case.roster).map(p=>{const o=document.createElement('option');o.value=p.id;o.textContent=`${p.team===state.case.teams[0].id?'主队':'客队'} · ${p.number??''} ${p.name}`;return o;}));
  if(!world.renderer){state.assisted=true;$('assist').checked=true;$('assist').disabled=true;}
  buildScene();resize();state.observer=state.case.carrier_id;setObserver(state.observer);$('observer').disabled=false;
  for(const key of ['prev','play','next','pause-point','direction','motion','timeline','lock'])$(key).disabled=false;
  text('context',`${state.case.source} · ${state.case.match_id} · 第${state.case.period}半场 · 暂停 ${clock(state.case.t0)} · revision ${state.case.revision} · ${state.case.pitch.length}×${state.case.pitch.width} m · ${state.case.model_version}`);
  text('storage',state.catalog.read_only?'公网只读：个人选择与依据仅保存在此浏览器。':'本地独立复核记录；不会上传私人意见。');
  const url=new URL(location.href);url.searchParams.set('case_id',id);history.replaceState(null,'',url);
  if(game.enabled){state.playing=true;text('play','Ⅱ');}
}
function populateCases(initial){const entries=state.catalog.cases.filter(c=>c.source===$('source').value);$('case').replaceChildren(...entries.map(c=>{const o=document.createElement('option');o.value=c.case_id;o.textContent=`${c.match_id} · ${clock(c.t0)} · ${c.carrier_id}`;return o;}));$('case').value=entries.some(c=>c.case_id===initial)?initial:entries[0].case_id;return loadCase($('case').value);}

$('source').onchange=()=>populateCases().catch(fail);$('case').onchange=()=>loadCase($('case').value).catch(fail);
$('observer').onchange=()=>{setObserver($('observer').value);if(state.phase==='revealed')refreshRelations().catch(fail);};
async function refreshRelations(){
  const generation=state.generation,observer=state.observer,frames=[];
  for(let start=0;start<state.frames.length;start+=25){const chunk=await request(`/${state.case.case_id}/frames?${binding()}&start=${start}&limit=25&view_observer_id=${encodeURIComponent(observer)}`);if(generation!==state.generation||observer!==state.observer)return;frames.push(...chunk.frames);}
  state.frames=frames;state.gaits=gaitDistances(frames,state.case.nominal_interval_s);render();
}
$('timeline').oninput=()=>{state.playing=false;state.elapsed=0;state.index=Number($('timeline').value);text('play','▶');render();};
$('prev').onclick=()=>{state.playing=false;state.index=Math.max(0,state.index-1);state.elapsed=0;text('play','▶');render();};
$('next').onclick=()=>{state.playing=false;state.index=Math.min(state.frames.length-1,state.index+1);state.elapsed=0;text('play','▶');render();};
$('pause-point').onclick=()=>{state.index=state.frames.findIndex(f=>f.timestamp===state.case.t0);state.playing=false;state.elapsed=0;text('play','▶');render();};
$('play').onclick=()=>{if(state.index===state.frames.length-1){state.index=0;state.elapsed=0;}state.playing=!state.playing;text('play',state.playing?'Ⅱ':'▶');};
$('direction').onclick=()=>{state.yaw=attackSign()>0?0:Math.PI;render();};
$('motion').onclick=()=>{const v=nativeFrame()?.motion?.[state.observer];if(v&&Math.hypot(...v)>.25){state.yaw=Math.atan2(v[1],v[0]);render();}else text('warning','当前历史运动方向不可用或球员近静止。');};
$('look-ball')?.addEventListener('click',()=>{const b=nativeFrame()?.ball,p=nativeFrame()?.players.find(p=>p.id===state.observer);if(!b||!p){text('warning','本帧球或观察者位置缺失。');return;}state.yaw=Math.atan2(b.y-p.y,b.x-p.x);state.pitch=Math.atan2((b.z??0)-PRESENTATION.eyeHeight,Math.hypot(b.x-p.x,b.y-p.y));render();});
$('assist').onchange=()=>{if($('assist').checked){state.assisted=true;$('assist').disabled=true;render();}};
$('label-toggle').onchange=()=>render();
$('map').onclick=e=>{if(!state.assisted)return;const box=$('map').getBoundingClientRect(),x=(e.clientX-box.left)/box.width*315,y=(e.clientY-box.top)/box.height*204;
  const pts=nativeFrame().players.map(p=>({p,d:Math.hypot(8+p.x/state.case.pitch.length*299-x,8+p.y/state.case.pitch.width*188-y)})).sort((a,b)=>a.d-b.d);if(pts[0]?.d<14){setObserver(pts[0].p.id);if(state.phase==='revealed')refreshRelations().catch(fail);}};
let pointer=null;
$('scene').addEventListener('pointerdown',e=>{if(e.target.closest('.pv-minimap'))return;pointer={x:e.clientX,y:e.clientY,id:e.pointerId};$('scene').setPointerCapture(e.pointerId);});
$('scene').addEventListener('pointermove',e=>{if(!pointer||e.pointerId!==pointer.id)return;state.yaw+=(e.clientX-pointer.x)*.005;state.pitch=Math.max(-1.5,Math.min(.65,state.pitch-(e.clientY-pointer.y)*.004));pointer.x=e.clientX;pointer.y=e.clientY;render();});
$('scene').addEventListener('pointerup',()=>pointer=null);$('scene').addEventListener('pointercancel',()=>pointer=null);
window.addEventListener('message',event=>{
  if(!game.enabled||event.origin!==location.origin||event.source!==parent||!state.case)return;
  const message=event.data;if(!message||message.case_id!==state.case.case_id)return;
  if(message.type==='decision-game:language'&&['en','zh-CN'].includes(message.lang)){window.setLang(message.lang);return;}
  if(message.type==='decision-game:configure'){game.options=message.options||[];render();}
  if(message.type==='decision-game:focus'){
    if(['hold','uncertain'].includes(message.player_id)){game.selected=null;render();return;}
    const point=nativeFrame().players.find(p=>p.id===message.player_id),observer=nativeFrame().players.find(p=>p.id===state.observer);
    if(point&&observer&&game.options.some(o=>o.id===point.id)){game.selected=point.id;state.yaw=Math.atan2(point.y-observer.y,point.x-observer.x);state.pitch=-.08;render();}
  }
  if(message.type==='decision-game:assist'){$('assist').checked=true;$('assist').dispatchEvent(new Event('change'));}
  if(message.type==='decision-game:reveal'&&Array.isArray(message.frames)&&message.frames.length){
    state.frames=message.frames;state.gaits=gaitDistances(state.frames,state.case.nominal_interval_s);state.case.roster=message.roster;state.phase='revealed';state.index=state.frames.findIndex(f=>f.timestamp===state.case.t0);state.elapsed=0;state.playing=false;$('timeline').max=state.frames.length-1;text('play','▶');render();
  }
  if(message.type==='decision-game:after'&&state.phase==='revealed'){state.index=state.frames.findIndex(f=>f.timestamp===state.case.t0);state.elapsed=0;state.playing=true;text('play','Ⅱ');}
  if(message.type==='decision-game:pause'){state.playing=false;text('play','▶');render();}
});
$('form').onsubmit=async e=>{e.preventDefault();try{
  const generation=state.generation;
  const observation={reviewer_id:$('reviewer').value.trim(),choice:$('choice').value.trim(),reason:$('reason').value.trim()};
  if(!Object.values(observation).every(Boolean))throw Error('请填写复核者、选择与依据。');
  if(nativeFrame().timestamp!==state.case.t0)throw Error('请先到既定复盘暂停点保存观察。');
  $('lock').disabled=true;
  const viewing={yaw:state.yaw,pitch:state.pitch,display_interpolation:$('interpolate').checked};
  const value=await request(`/${state.case.case_id}/lock`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({input_sha256:state.inputHash,observer_id:state.observer,assisted:state.assisted,...(state.catalog.read_only?{}:{...observation,viewing_conditions:viewing})})});
  if(generation!==state.generation)return;
  if(state.catalog.read_only)localStorage.setItem(`fia-player-view:${state.case.run_id}:${state.case.case_id}:${Date.now()}`,JSON.stringify({...value,...observation,viewing_conditions:viewing,stage:'pre_reveal'}));
  state.lock=value;$('form').hidden=true;$('saved').hidden=false;
  const opinion=document.createElement('span');opinion.dataset.userContent='true';opinion.textContent=`${name(state.observer)} · ${observation.choice}。${observation.reason}`;
  const status=document.createElement('span');status.textContent=` · ${state.assisted?'辅助复核':'有限视角'} · ${state.catalog.read_only?'本浏览器保存':'本地已保存'}`;
  $('saved').replaceChildren(opinion,status);$('unlock').disabled=false;$('assist').disabled=true;
  }catch(e){$('lock').disabled=false;fail(e);}};
$('unlock').onclick=async()=>{try{const generation=state.generation,value=await request(`/${state.case.case_id}/rules?${binding()}`);if(generation!==state.generation)return;state.rules=value;state.phase='rules';showRules(state.rules.geometry);$('reveal').disabled=false;$('unlock').disabled=true;$('stage-rules').classList.add('active');}catch(e){fail(e);}};
$('reveal').onclick=async()=>{try{
  $('reveal').disabled=true;const generation=state.generation,meta=await request(`/${state.case.case_id}/reveal?${binding()}`);let frames=[];
  if(generation!==state.generation)return;
  for(let start=0;start<meta.frame_count;start+=25){const chunk=await request(`/${state.case.case_id}/frames?${binding()}&start=${start}&limit=25`);if(generation!==state.generation)return;frames.push(...chunk.frames);}
  state.reveal=meta;state.phase='revealed';state.frames=frames;state.gaits=gaitDistances(frames,state.case.nominal_interval_s);state.case.roster=meta.roster;$('timeline').max=frames.length-1;$('stage-reveal').classList.add('active');$('assist').disabled=state.assisted;
  const outcome=meta.outcome,action={pass:'传球',carry:'持球推进',unknown:'无法判断',none:'窗口内无目标动作',other:'其他动作'};
  text('outcome',outcome.targeted_name?`供应商目标：${outcome.targeted_name}；接到球：${outcome.received?'是':'否或未知'}。仅作为后续标签。`:`下一动作：${action[outcome.action]||outcome.action||'未知'}；来源：${outcome.action_source||outcome.source||'未知'}；结果：${outcome.outcome||'未知'}。`);
  text('quality',`${state.case.selection_note} 原始帧 ${meta.frame_count}；每帧 ${meta.quality.minimum_players}–${meta.quality.maximum_players} 人；球高已知 ${meta.quality.ball_height_frames} 帧；最大间隔 ${meta.quality.maximum_gap_s.toFixed(3)} s。检测来源：${JSON.stringify(meta.quality.position_sources)}。`);
  $('keyframes').replaceChildren(...meta.keyframes.map(k=>{const b=document.createElement('button');b.textContent=k.label;b.onclick=()=>{state.index=k.index;state.elapsed=0;state.playing=false;text('play','▶');render();};return b;}));render();
  }catch(e){$('reveal').disabled=false;fail(e);}};
function tick(now){const dt=Math.min(.25,(now-state.lastTick)/1000||0);state.lastTick=now;
  if(state.playing&&state.frames.length){state.elapsed+=dt*Number($('speed').value);let next=state.frames[state.index+1];while(next&&state.elapsed>=next.timestamp-nativeFrame().timestamp){state.elapsed-=next.timestamp-nativeFrame().timestamp;state.index++;next=state.frames[state.index+1];}
    if(!next){state.playing=false;state.elapsed=0;text('play','▶');}render(next?state.elapsed/(next.timestamp-nativeFrame().timestamp):0);}
  requestAnimationFrame(tick);
}
async function init(){initializeRenderer();state.catalog=await request('');const initial=new URLSearchParams(location.search).get('case_id'),item=state.catalog.cases.find(c=>c.case_id===initial);if(item)$('source').value=item.source;await populateCases(initial);requestAnimationFrame(tick);}
init().catch(fail);
window.addEventListener('i18n:changed',()=>render());
