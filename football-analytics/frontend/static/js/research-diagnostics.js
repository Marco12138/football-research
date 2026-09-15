/* Additive diagnostic workspace; it owns no match replay or model defaults. */
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const categories = {data_identity:"数据缺失 / 身份问题", smoothing_derivative:"平滑或求导敏感", abrupt_motion:"急停急转外推失败", state_uncertain:"状态切换或不明", anchor_bias:"阵型 / 球门侧锚点偏差", interaction_bias:"对手 / 队友作用偏差", unobserved_context:"未观测情境", undetermined:"无法判断"};
  const methods = {linear:"线性插值",cubic:"穿点三次样条",smoothing:"惩罚平滑样条",causal_local:"历史局部拟合"};
  let data = null, current = null, index = 0, timer = null, generation = 0;
  const num = (v, digits=4) => v === "" || v === null || v === undefined ? "—" : Number(v).toFixed(digits);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  async function request(url, options) {
    const response = await fetch(url, options);
    if (!response.ok) { const body = await response.json(); throw new Error(typeof body.detail === "string" ? body.detail : "请求未通过校验"); }
    return response.json();
  }
  const base = () => `/api/football/research-diagnostics/${encodeURIComponent($("diag-run").value)}`;
  function renderTables() {
    if (!data) return;
    const source = $("diag-source").value, comparison = $("diag-comparison").value;
    const rows = data.directional.filter(r => r.source === source && r.comparison === comparison && r.state === "all" && r.position_group === "all");
    $("diag-directions").innerHTML = rows.map(r => `<tr><td>${esc(r.match_id)}</td><td>${num(r.baseline_mse_x)} / ${num(r.baseline_mse_y)}</td><td>${num(r.candidate_mse_x)} / ${num(r.candidate_mse_y)}</td><td>${num(r.gain_mse_x)} / ${num(r.gain_mse_y)}</td><td>${num(r.baseline_rmse_2d)} / ${num(r.candidate_rmse_2d)}</td></tr>`).join("");
    $("diag-sensitivity").innerHTML = data.sensitivity.filter(r => r.source === source && r.comparison === comparison).map(r => `<tr><td>${esc(r.match_id)}</td><td>${esc(r.preprocessing)}</td><td>${num(r.baseline_rmse_2d)}</td><td>${num(r.candidate_rmse_2d)}</td><td>${num(Number(r.gain_rmse_rate)*100,2)}%</td></tr>`).join("");
    const groups = new Map();
    for (const row of data.reconstruction.filter(r => r.source === source)) {
      const key = `${row.method}:${row.gap_seconds}`;
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(row);
    }
    $("diag-reconstruction").innerHTML = [...groups.values()].map(rows => {
      const r = rows[0], valid = rows.filter(v => v.status === "ok"), failed = rows.length-valid.length;
      const rmse = valid.length ? Math.sqrt(valid.reduce((a,v) => a+Number(v.position_mse),0)/valid.length) : null;
      return `<tr><td>${esc(methods[r.method] || r.method)}</td><td>${r.mode === "causal_prediction" ? "仅历史预测" : "事后重建"}</td><td>${esc(r.gap_seconds)}</td><td>${rows.length}</td><td>${num(failed/rows.length*100,1)}%</td><td>${num(rmse)}</td></tr>`;
    }).join("");
    for(const [id,kind] of [["diag-direction-image","directional"],["diag-paired-image","paired"]]) {
      $(id).hidden=data.manifest.phase!=="completed";
      if(data.manifest.phase==="completed") $(id).src=`${base()}/files/${kind}_${source}.png`;
      else $(id).removeAttribute("src");
    }
    for (const [id,file] of [["direction","directional_errors.csv"],["reconstruction","reconstruction_metrics.csv"],["sensitivity","preprocessing_sensitivity.csv"]]) {
      $("diag-download-"+id).href = `${base()}/files/${file}`;
    }
  }
  function stop() { if (timer) clearInterval(timer); timer = null; $("diag-play").textContent = "播放"; }
  async function loadCase(reveal=false) {
    stop(); const ticket = ++generation;
    if (!$("diag-case").value) {current=null;$("diag-case-canvas").getContext("2d").clearRect(0,0,1050,680);$("diag-save").disabled=true;$("diag-reveal").disabled=true;$("diag-case-context").textContent="案例尚未生成";return;}
    try {
      const response = await request(`${base()}/cases/${$("diag-case").value}?reviewer_id=${$("diag-reviewer").value}&reveal=${reveal}`);
      if (ticket !== generation) return;
      current = response; index = 0;
      $("diag-time").max = Math.max(0,current.frames.length-1); $("diag-time").value = "0";
      $("diag-reveal").disabled = !current.review_submitted;
      $("diag-save").disabled = current.review_submitted;
      $("diag-review-status").textContent = current.review_submitted ? "初评已保存，不可覆盖；可展开作用项。" : "待独立初评";
      $("diag-notes").value = "";
      $("diag-category").value = "";$("diag-secondary").value = "";
      $("diag-case-context").textContent = `${current.source} · ${current.match_id} · ${current.player_id} · 半场 ${current.period} · revision ${current.revision} · ${current.protocol_id} · ${current.blinded ? "独立盲评" : "A 原规格 / 探索性分项"}`;
      draw();
    } catch(error) { $("diag-review-status").textContent = error.message; }
  }
  function draw() {
    if (!current?.frames.length) return;
    const canvas = $("diag-case-canvas"), ctx = canvas.getContext("2d"), f = current.frames[index];
    ctx.clearRect(0,0,canvas.width,canvas.height);
    ctx.fillStyle="#f5f9f6"; ctx.fillRect(0,0,1050,680);
    ctx.strokeStyle="#90a699"; ctx.lineWidth=2; ctx.strokeRect(12,12,1026,656);
    ctx.beginPath(); ctx.moveTo(525,12);ctx.lineTo(525,668);ctx.stroke();
    ctx.beginPath();ctx.arc(525,340,91.5,0,Math.PI*2);ctx.stroke();
    ctx.strokeRect(12,145,161,390);ctx.strokeRect(877,145,161,390);
    const point = p => [12+p[0]/105*1026,12+p[1]/68*656];
    ctx.strokeStyle="#394e43";ctx.lineWidth=3;ctx.beginPath();
    const intervals=current.observed_trajectory.slice(1).map((r,i)=>r.timestamp-current.observed_trajectory[i].timestamp).filter(v=>v>0).sort((a,b)=>a-b);
    const nativeInterval=intervals[Math.floor(intervals.length/2)] || .1;
    for (const [i,r] of current.observed_trajectory.entries()) { const p=point(r.position); i && r.timestamp-current.observed_trajectory[i-1].timestamp<=nativeInterval*1.5 ? ctx.lineTo(...p) : ctx.moveTo(...p); } ctx.stroke();
    const a=current.blinded?f.prediction_a:f.baseline,b=current.blinded?f.prediction_b:f.candidate;
    $("diag-case-legend").textContent=current.blinded ? "深绿：原始轨迹与起点 · 黑：未来观测 · 蓝：预测 A · 红：预测 B" : "深绿：原始轨迹与起点 · 黑：未来观测 · 蓝：强运动学基线 · 红：交互模型";
    for (const [p,color,label] of [[f.actual_start,"#28352d","起点"],[f.actual_end,"#111111","观测"],[a,"#2c6da1",current.blinded?"预测 A":"强基线"],[b,"#bf4d53",current.blinded?"预测 B":"交互模型"]]) {
      const q=point(p);ctx.fillStyle=color;ctx.beginPath();ctx.arc(...q,7,0,2*Math.PI);ctx.fill();
    }
    // Inset exposes sub-metre endpoint differences without scaling model values.
    const zoom=$("diag-endpoint-canvas"),zc=zoom.getContext("2d"),cx=300,cy=120,scale=70,truth=f.actual_end;
    zc.clearRect(0,0,600,260);zc.strokeStyle="#c8d0cb";zc.strokeRect(1,1,598,258);
    zc.strokeStyle="#394e43";zc.lineWidth=2;zc.beginPath();zc.moveTo(20,240);zc.lineTo(20+scale,240);zc.stroke();
    for(const [p,color] of [[truth,"#111111"],[a,"#2c6da1"],[b,"#bf4d53"]]) {const x=cx+(p[0]-truth[0])*scale,y=cy+(p[1]-truth[1])*scale;zc.fillStyle=color;zc.beginPath();zc.arc(x,y,6,0,Math.PI*2);zc.fill();}
    $("diag-clock").textContent=`${f.timestamp.toFixed(3)} s → ${f.target_timestamp.toFixed(3)} s`;
    $("diag-evidence").value=f.timestamp.toFixed(3); $("diag-evidence").min=current.start_time; $("diag-evidence").max=current.end_time+1;
    $("diag-case-quality").textContent=`原生轨迹；${f.provider_detected === null ? "供应商检测标记未知" : f.provider_detected ? "锚点：供应商探测" : "锚点：供应商重建"}；不平滑留出目标，不裁剪评价坐标。`;
    $("diag-case-details").hidden=current.blinded;
    if(!current.blinded) {
      const names={ball_carrier:"球与持球人",threat_opponents:"威胁对手",teammate_repulsion:"队友间距",goal_side:"球门侧保护",formation_recovery:"阵型恢复"};
      const groups={representative:"分层随机案例",largest:"较大改善极端案例",smallest:"较小改善极端案例"};
      $("diag-case-details").innerHTML=`<p>${esc(groups[current.sampling_group])} · 基线纵横误差 ${f.baseline_direction_error.map(v=>v.toFixed(3)).join(" / ")} m；模型 ${f.candidate_direction_error.map(v=>v.toFixed(3)).join(" / ")} m</p><table><thead><tr><th>位移修正分量（探索性）</th><th>纵向 m</th><th>横向 m</th></tr></thead><tbody>${current.component_names.map((name,i)=>`<tr><td>${esc(names[name] || name)}</td><td>${num(f.components_goal_axes[i][0],3)}</td><td>${num(f.components_goal_axes[i][1],3)}</td></tr>`).join("")}</tbody></table>`;
    }
  }
  function step(delta) {if(!current?.frames.length)return;index=(index+delta+current.frames.length)%current.frames.length;$("diag-time").value=index;draw();}
  async function loadRun() {
    try {
      data=await request(base());
      $("diag-status").textContent=`${data.manifest.run_id} · ${data.manifest.phase} · ${data.manifest.held_out_matches ?? 0} 场留出 · 新诊断未改变旧门槛`;
      $("diag-case").innerHTML=data.cases.map(c=>`<option value="${esc(c.case_id)}">${esc(c.source)} / ${esc(c.match_id)} / ${esc(c.player_id)} / ${num(c.start_time,1)}s</option>`).join("");
      $("diag-review-summary").textContent=data.review_summary.paired_cases ? `双人复核 ${data.review_summary.paired_cases} 例 · 一致率 ${num(data.review_summary.agreement*100,1)}% · 小样本描述` : "待两位导师独立复核";
      renderTables();await loadCase();
    } catch(error) {$("diag-status").textContent=error.message;}
  }
  $("diag-review-form").addEventListener("submit",async e=>{
    e.preventDefault();if(!current)return;
    try {
      await request(`${base()}/cases/${current.case_id}/reviews`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({analysis_id:current.analysis_id,revision:current.revision,reviewer_id:$("diag-reviewer").value,category:$("diag-category").value,secondary_categories:$("diag-secondary").value?[$("diag-secondary").value]:[],evidence_time:Number($("diag-evidence").value),notes:$("diag-notes").value,overinterpretation:$("diag-overinterpretation").value})});
      await loadCase();
    } catch(error) {$("diag-review-status").textContent=error.message;}
  });
  for(const [key,name] of Object.entries(categories)) for(const id of ["diag-category","diag-secondary"]) {const option=document.createElement("option");option.value=key;option.textContent=name;$(id).append(option);}
  $("diag-run").onchange=loadRun;$("diag-source").onchange=renderTables;$("diag-comparison").onchange=renderTables;
  $("diag-case").onchange=()=>loadCase();$("diag-reviewer").onchange=()=>loadCase();$("diag-reveal").onclick=()=>loadCase(true);
  $("diag-prev").onclick=()=>{stop();step(-1);};$("diag-next").onclick=()=>{stop();step(1);};
  $("diag-time").oninput=e=>{stop();index=Number(e.target.value);draw();};
  $("diag-play").onclick=()=>{if(timer){stop();return;}timer=setInterval(()=>step(1),1000);$("diag-play").textContent="暂停";};
  request("/api/football/research-diagnostics").then(payload=>{
    $("diag-run").innerHTML=payload.runs.map(r=>`<option value="${esc(r.run_id)}">${esc(r.run_id)} · ${esc(r.phase)}</option>`).join("");
    const ready=payload.runs.find(r=>r.phase==="completed");if(ready)$("diag-run").value=ready.run_id;
    if(payload.runs.length)loadRun();else $("diag-status").textContent="尚无诊断运行记录";
  }).catch(error=>{$("diag-status").textContent=error.message;});
})();
