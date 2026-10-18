/* Immutable, paired out-of-fold predictions and explicitly revealed snapshots. */
(() => {
  "use strict";
  const $=id=>document.getElementById("eg-"+id);
  if(!$("pitch"))return;
  const base=$("pitch").dataset.api||"/api/football/research/team-style/bridge";
  const names={frequency:"训练动作频率",events:"仅事件 E",events_visibility:"事件＋可见性 E+Q",events_geometry:"事件＋可见性＋局部几何 E+Q+G"};
  const groups={representative:"训练前抽样",geometry_helps:"几何增益极端例",geometry_hurts:"几何反例",diagnostic:"诊断片段"};
  const types={"Ball Receipt*":"接球",Pass:"传球",Carry:"带球",Shot:"射门",Dribble:"过人",Pressure:"压迫","Ball Recovery":"夺回",Block:"封堵",Duel:"对抗"};
  let summary,current,chain=[],index=0,timer=null,requestId=0,playing=false;
  const number=(v,n=4)=>v===null||v===undefined?"—":Number(v).toFixed(n);
  const text=(id,value)=>{$(id).textContent=value;};
  function cell(row,value){const c=document.createElement("td");c.textContent=value;row.append(c);return c;}
  function row(target,values){const r=document.createElement("tr");values.forEach(v=>cell(r,v));target.append(r);return r;}
  async function get(path){const r=await fetch(base+path);if(!r.ok)throw new Error("研究证据读取失败："+r.status);return r.json();}
  function error(e){text("error",e.message||String(e));$("error").hidden=false;stop();}
  function stop(){clearTimeout(timer);timer=null;playing=false;text("play","▶");}
  function scores(){
    const scheme=$("scheme").value,values=summary.scores.filter(r=>r.scheme===scheme);
    $("scores").replaceChildren();
    values.forEach(r=>row($("scores"),[names[r.arm],number(r.log_loss),number(r.brier),number(r.macro_f1),r.matches]));
    const c=summary.contrasts.find(r=>r.scheme===scheme&&r.baseline==="events");
    text("reading",c?`加入局部几何后，等比赛 log-loss 差值为 ${number(c.difference)}（正值表示误差下降）；${c.positive_matches}/${c.matches}场方向为正。95%比赛配对描述区间 [${c.interval.map(v=>number(v)).join("，")}]。`:"当前划分没有完整结果。");
    const q=summary.contrasts.find(r=>r.scheme===scheme&&r.baseline==="events_visibility");
    text("visibility",q?`控制可见球员数和可见区域后，几何额外差值 ${number(q.difference)}；${q.positive_matches}/${q.matches}场为正。它不能排除镜头选择偏差，也不证明逼抢导致动作改变。`:"可见性对照未完成。");
    const d=summary.class_diagnostics.find(r=>r.scheme===scheme&&r.arm==="events_geometry");
    if(d)text("class-warning",`保留的不足：射门／过人召回仅 ${number(d.recall[2]*100,1)}%，无目标动作记录召回 ${number(d.recall[3]*100,1)}%（留出行合并描述）。整体概率误差下降，不等于每类动作都能识别；不建议用于自动评价决策。`);
    $("folds").replaceChildren();
    summary.folds.filter(r=>r.scheme===scheme&&r.arm==="events").forEach(a=>{
      const b=summary.folds.find(r=>r.scheme===scheme&&r.match_id===a.match_id&&r.arm==="events_geometry");
      if(b)row($("folds"),[a.match_id,a.n,number(a.log_loss),number(b.log_loss),number(a.log_loss-b.log_loss),b.recall.map(v=>v===null?"缺失":number(v*100,1)+"%").join(" / ")]);
    });
  }
  function setFrame(i){index=Math.max(0,Math.min(chain.length-1,i));$("frame").value=index;draw();
    $("chain").querySelectorAll("button").forEach((b,j)=>b.setAttribute("aria-current",String(j===index)));
  }
  function play(){if(!chain.length)return;playing=true;text("play","Ⅱ");
    const next=(index+1)%chain.length;
    const gap=next===0?.6:Math.max(.15,chain[next].seconds-chain[index].seconds);
    timer=setTimeout(()=>{setFrame(next);if(playing)play();},gap*1000/Number($("speed").value));
  }
  function draw(){
    if(!current||!chain.length)return;
    const canvas=$("pitch"),box=canvas.getBoundingClientRect(),dpr=Math.min(devicePixelRatio||1,2);
    canvas.width=Math.max(300,Math.round(box.width*dpr));canvas.height=Math.round(canvas.width*2/3);
    const ctx=canvas.getContext("2d"),W=canvas.width,H=canvas.height,pad=24*dpr,s=Math.min((W-2*pad)/120,(H-2*pad)/80),ox=(W-120*s)/2,oy=(H-80*s)/2;
    ctx.fillStyle="#e8f1eb";ctx.fillRect(0,0,W,H);ctx.strokeStyle="#6f9480";ctx.lineWidth=dpr;
    const line=(a,b,color="#6f9480",width=dpr)=>{ctx.strokeStyle=color;ctx.lineWidth=width;ctx.beginPath();ctx.moveTo(ox+a[0]*s,oy+a[1]*s);ctx.lineTo(ox+b[0]*s,oy+b[1]*s);ctx.stroke();};
    const rect=(x,y,w,h)=>ctx.strokeRect(ox+x*s,oy+y*s,w*s,h*s);
    rect(0,0,120,80);line([60,0],[60,80]);ctx.beginPath();ctx.arc(ox+60*s,oy+40*s,9.15*s,0,Math.PI*2);ctx.stroke();
    rect(0,18,18,44);rect(102,18,18,44);rect(0,30,6,20);rect(114,30,6,20);rect(-2,36,2,8);rect(120,36,2,8);
    const e=chain[index],same=e.team===current.origin.team,xy=p=>same?p:[120-p[0],80-p[1]],snap=e.snapshot;
    ctx.font=`${11*dpr}px system-ui`;ctx.textAlign="left";ctx.fillStyle="#345747";ctx.fillText(window.uiText?.("起点球队进攻 →")||"起点球队进攻 →",ox,Math.max(14*dpr,oy-8*dpr));
    if(snap){
      const polygon=snap.visible_area||[];ctx.beginPath();
      for(let i=0;i<polygon.length;i+=2){const p=xy([polygon[i],polygon[i+1]]);if(i===0)ctx.moveTo(ox+p[0]*s,oy+p[1]*s);else ctx.lineTo(ox+p[0]*s,oy+p[1]*s);}
      ctx.closePath();ctx.fillStyle="rgba(15,116,101,.06)";ctx.fill();ctx.strokeStyle="#498b7b";ctx.setLineDash([4*dpr,4*dpr]);ctx.stroke();ctx.setLineDash([]);
      snap.players.forEach(p=>{
        const a=xy(p.location),x=ox+a[0]*s,y=oy+a[1]*s,r=(p.actor?5.8:4.2)*dpr,ours=same?p.teammate:!p.teammate;
        ctx.fillStyle=p.actor?"#f0bd22":ours?"#007e92":"#b74a63";ctx.strokeStyle=p.actor?"#664e00":"#fff";ctx.lineWidth=1.2*dpr;ctx.beginPath();
        if(p.keeper){ctx.moveTo(x,y-r*1.4);ctx.lineTo(x+r*1.4,y);ctx.lineTo(x,y+r*1.4);ctx.lineTo(x-r*1.4,y);ctx.closePath();}
        else if(ours||p.actor)ctx.arc(x,y,r,0,Math.PI*2);else ctx.rect(x-r,y-r,2*r,2*r);
        ctx.fill();ctx.stroke();
      });
    }
    if(e.start&&e.end){const a=xy(e.start),b=xy(e.end);line(a,b,"#8d6022",2*dpr);const angle=Math.atan2(b[1]-a[1],b[0]-a[0]),r=1.7;
      line(b,[b[0]-r*Math.cos(angle-.5),b[1]-r*Math.sin(angle-.5)],"#8d6022",2*dpr);line(b,[b[0]-r*Math.cos(angle+.5),b[1]-r*Math.sin(angle+.5)],"#8d6022",2*dpr);}
    if(e.start){const a=xy(e.start);ctx.beginPath();ctx.arc(ox+a[0]*s,oy+a[1]*s,2.7*dpr,0,2*Math.PI);ctx.fillStyle="#fff";ctx.fill();ctx.strokeStyle="#263b32";ctx.stroke();}
    const gap=index?e.seconds-chain[index-1].seconds:0;
    text("now",`${e.timestamp} · ${types[e.type]||e.type} · ${e.player||"执行者未知"} · ${snap?snap.players.length+"名可见球员":"无360，未补球员位置"}${gap>0?" · 距前一事件 "+number(gap,3)+" 秒":""}${gap>1.5?"；中间运动未知":""}`);
  }
  async function selectCase(){
    const token=++requestId;stop();current=null;chain=[];$("error").hidden=true;$("reveal").disabled=true;
    $("playback").hidden=true;$("outcome").hidden=true;$("chain").hidden=true;$("chain").replaceChildren();$("probabilities").replaceChildren();
    text("case-meta","正在读取起点…");text("geometry","");text("now","");
    const ctx=$("pitch").getContext("2d");ctx.clearRect(0,0,$("pitch").width,$("pitch").height);
    try{
      const value=await get("/cases/"+$("case").value);if(token!==requestId)return;
      current=value;chain=[value.origin];index=0;
      text("case-meta",`${groups[value.group]} · ${value.home} vs ${value.away} · ${value.date} · 第${value.origin.period}半场 ${value.origin.timestamp} · ${value.origin.player}`);
      const labels=value.class_order.map(k=>summary.class_names[k]);
      labels.forEach((label,i)=>{const tr=row($("probabilities"),[label,...["events","events_visibility","events_geometry"].map(a=>number(value.prediction[a][i]*100,1)+"%")]);
        ["events","events_visibility","events_geometry"].forEach((a,j)=>{if(value.prediction[a][i]===Math.max(...value.prediction[a]))tr.children[j+1].classList.add("eg-max");});});
      const f=value.features;text("geometry",`起点读数：最近对手 ${number(f.nearest_opponent,1)}，最近队友 ${number(f.nearest_teammate,1)}，线路平均净空 ${number(f.mean_lane_clearance,1)}（供应商坐标单位）。可见队友 ${f.visible_teammates}，对手 ${f.visible_opponents}。这些是客观几何，不是因果归因。`);
      $("reveal").disabled=false;text("reveal","揭晓后续");draw();
    }catch(e){if(token===requestId)error(e);}
  }
  async function reveal(){
    const token=requestId,id=current?.case_id;if(!id)return;$("reveal").disabled=true;
    try{const value=await get("/cases/"+id+"/reveal");if(token!==requestId)return;
      chain=value.chain;index=Math.max(0,chain.findIndex(e=>e.event_id===id));$("frame").max=chain.length-1;
      $("playback").hidden=false;$("outcome").hidden=false;$("chain").hidden=false;
      text("outcome",`真实记录：${summary.class_names[value.label]}；${value.target_outcome||"没有结果字段"}。该例log-loss差 ${number(value.paired_improvement)}，${value.paired_improvement>0?"几何臂更低":"仅事件臂更低"}。`);
      if(value.diagnostic_group){const labels={missed_shot:'射门漏判',missed_dribble:'过人漏判',false_positive:'少数类误报',true_positive:'少数类正确例',external_miss:'新比赛漏判'};const note=document.createElement('small');note.textContent=' 诊断组：'+(labels[value.diagnostic_group]||value.diagnostic_group);$("outcome").append(note);}
      $("chain").replaceChildren();chain.forEach((e,i)=>{const li=document.createElement("li"),b=document.createElement("button");b.type="button";b.dataset.target=String(e.event_id===value.target_id);b.textContent=`${e.timestamp} · ${types[e.type]||e.type} · ${e.player||"未知"}${e.event_id===value.target_id?" · 目标动作":""}`;b.onclick=()=>{stop();setFrame(i);};li.append(b);$("chain").append(li);});
      text("reveal","已揭晓");setFrame(index);
    }catch(e){if(token===requestId){error(e);$("reveal").disabled=false;}}
  }
  if($("scheme"))$("scheme").onchange=scores;$("case").onchange=selectCase;$("reveal").onclick=reveal;
  $("prev").onclick=()=>{stop();setFrame(index-1);};$("next").onclick=()=>{stop();setFrame(index+1);};
  $("frame").oninput=()=>{stop();setFrame(Number($("frame").value));};$("play").onclick=()=>playing?stop():play();
  $("speed").onchange=()=>{if(playing){stop();play();}};new ResizeObserver(draw).observe($("pitch"));document.addEventListener("visibilitychange",()=>{if(document.hidden)stop();});
  get("").then(value=>{
    summary=value;const g=value.eligibility;
    if(!g){value.cases.forEach(c=>{const o=document.createElement('option');o.value=c.event_id;o.textContent=`[${groups[c.group]}] ${c.match} · ${c.timestamp} · ${c.player}`;$("case").append(o);});return selectCase();}
    text("status",`${value.run_id} · 样本准入通过；探索支持条件：${value.exploratory_support?"满足（不等于确认性证明）":"未满足，保留失败结果"}。拟合失败折 ${value.failures.length}。`);
    [["可评分比赛",g.matches+"/"+g.audited_matches],["共同接球起点",g.samples.toLocaleString()],["UUID失配隔离",g.unscorable_matches.length+"场"]].forEach(([label,n])=>{const d=document.createElement("div"),s=document.createElement("strong"),l=document.createElement("span");s.textContent=n;l.textContent=label;d.append(s,l);$("kpis").append(d);});
    value.inventory.forEach(r=>row($("inventory"),[r.source+" / "+r.match_id,r.events??"—",r.uuid_join_rate!=null?number(r.uuid_join_rate*100,1)+"% UUID":r.historical_alignment_rate!=null?number(r.historical_alignment_rate*100,1)+"% 历史审计":"不可用",r.quarantined?"UUID失配，整场隔离":r.scorable?r.scorable+"例":r.reason||r.experiment_status||"无评分样本"]));
    value.limitations.forEach(s=>{const li=document.createElement("li");li.textContent=s;$("limitations").append(li);});
    value.cases.filter(c=>c.status==="ready").forEach(c=>{const o=document.createElement("option");o.value=c.event_id;o.textContent=`[${groups[c.group]}] ${c.match} · ${c.timestamp} · ${c.player}`;$("case").append(o);});
    scores();return selectCase();
  }).catch(error);
  window.addEventListener('i18n:changed',draw);
})();
