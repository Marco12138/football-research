/* Read-only diagnostics on the existing native timeline. */
export class DynamicStructure {
  constructor(T, seek) { this.T=T; this.seek=seek; this.data=null; this.row=null; }
  set(data) { this.data=data; this.row=null; }
  render(replay,index) {
    const T=this.T, $=id=>document.getElementById(`pff-dynamic-${id}`);
    const row=this.data?.frames[index];this.row=row;
    for(const id of ['movement','lane','membership','radii','edges','jumps'])$(id).replaceChildren();
    const status={reference_only:T('对照起点：尚无历史变化','Reference point: no earlier comparison'),
      time_or_identity_gap:T('时间或身份中断，停止跨段比较','Time or identity gap; no cross-gap comparison'),
      unavailable:T('当前数据不足，未补造变化','Unavailable; no invented change')};
    $('status').textContent=row?.comparison_status==='ok'?
      `${T('回看','Lookback')} ${row.elapsed_seconds.toFixed(3)} s · ${T('原生帧','Native frame')} ${replay.frames[row.reference_index].native_frame} → ${row.native_frame} · ${replay.parameters.layer==='raw'?T('原始列','Raw'):T('平滑列对照，非真实跑动证明','Smoothed comparison, not proven movement')}`:
      status[row?.comparison_status]||T('诊断暂不可用，原回放保留','Diagnostics unavailable; replay retained');
    const name=id=>{const p=replay.frames[index].players.find(p=>p.id===id);return id==='__ball__'?T('球','Ball'):p?`#${p.shirt}`:id;};
    const n=v=>Number.isFinite(v)?v.toFixed(2):'—';
    const edge=id=>id.split('|').map(name).join(' ↔ ');
    const line=(target,text)=>{const p=document.createElement('p');p.textContent=text;$(target).append(p);};
    const signed=v=>Number.isFinite(v)?`${v>=0?'+':''}${v.toFixed(2)} m`:'—';
    const change=c=>c?.status==='ok'?`+${c.added.length} / −${c.removed.length}`:'—';
    for(const m of row?.movements||[])line('movement',`${name(m.id)} · ${m.status==='ok'?`${n(m.distance_m)} m ${T('净位移','displacement')}${m.source==='ESTIMATED'?T('（估计位置）',' (estimated)'):''}`:T('来源／质量变化，不连轨迹','Source/quality changed; no connecting trail')}`);
    const lane=row?.lane;
    line('lane',`${T('显示集合','Displayed set')}: ${n(lane?.display_before?.distance_m)} → ${n(lane?.display_after?.distance_m)} m`);
    line('lane',`${T('持续可用对手','Continuous eligible opponents')} (${lane?.common_count??0}): ${n(lane?.common_before?.distance_m)} → ${n(lane?.common_after?.distance_m)} m · ${signed(lane?.common_delta_m)}`);
    if(lane?.common_before&&lane?.common_after)line('lane',`${T('共同集合最近对手','Nearest in common set')}: ${name(lane.common_before.defender_id)} → ${name(lane.common_after.defender_id)}`);
    const reasons={visibility_change:T('可见性改变','Visibility changed'),data_quality:T('质量暂缓','Quality hold'),
      identity_or_position_missing:T('身份／坐标缺口','Identity/coordinate gap'),ball_source_or_quality_changed:T('球来源／质量变化','Ball source/quality changed')};
    for(const m of row?.membership_changes||[]){
      const p=replay.frames[index].players.find(p=>p.id===m.id);
      line('membership',`${p?`${p.name} #${p.shirt}`:name(m.id)}: ${m.reasons.map(r=>reasons[r]||r).join(' / ')}`);
    }
    if(!row?.membership_changes.length)line('membership',row?.comparison_status==='ok'?T('区间内未发现来源或质量变化','No source/quality changes in interval'):T('等待有效对照','Waiting for a valid comparison'));
    for(const radius of [15,20]){
      const g=row?.graphs[String(radius)],tem=row?.temporal[String(radius)],tr=document.createElement('tr');
      for(const value of [`${radius} m`,g?`${g.direct_count} / ${g.second_count}`:'—',g?.bridge_scopes?`${g.bridge_scopes.full_bridge_ids.length} / ${g.bridge_scopes.local_bridge_ids.length}`:'—',change(tem?.full_display_change),change(tem?.full_common_change)]){
        const td=document.createElement('td');td.textContent=value;tr.append(td);
      }
      tr.classList.toggle('selected',radius===replay.parameters.radius_m);$('radii').append(tr);
    }
    const rc=row?.radius_comparison_full;
    $('radius-note').textContent=rc?.status==='ok'?`${T('同一帧完整可用图15 → 20米','Same-frame full eligible graph15 →20m')}: ${T('新增','added')} ${rc.added.length} ${T('条连接；原有边不再为全图桥','edges; retained edges losing full-graph bridge status')} ${rc.ceased_bridge.length}。${T('这是规则变化，不是球员移动。','A rule change, not player movement.')}`:'';
    const selected=row?.temporal[String(replay.parameters.radius_m)];
    for(const e of selected?.full_edge_readings||[])line('edges',`${edge(e.edge_id)} · ${n(e.before_m)} → ${n(e.after_m)} m · ${T('完整图：记录位移越过当前半径','Full graph: recorded movement crosses radius')}`);
    for(const e of (selected?.edge_readings||[]).filter(e=>e.cause==='two_hop_scope_change'))line('edges',`${edge(e.edge_id)} · ${n(e.before_m)} → ${n(e.after_m)} m · ${T('仅两跳范围改变，非本边越界','Only the two-hop scope changed, not this edge crossing')}`);
    for(const id of selected?.full_common_change?.ceased_bridge||[])line('edges',`${edge(id)} · ${T('连接保留，但替代路径出现，不再为完整图桥','Edge retained; alternate route removes full-graph bridge status')}`);
    for(const id of selected?.full_common_change?.became_bridge||[])line('edges',`${edge(id)} · ${T('连接保留，替代路径消失，成为完整图桥','Edge retained; loss of alternate route creates a full-graph bridge')}`);
    if(!$('edges').childElementCount)line('edges',T('共同集合未见可解释的拓扑变化，或缺少有效对照。','No common-cohort topology change, or comparison unavailable.'));
    const jump=(label,i)=>{if(i<0)return;const b=document.createElement('button');b.type='button';b.textContent=label;b.onclick=()=>this.seek(i);$('jumps').append(b);};
    if(row?.reference_index!==null&&row?.reference_index!==undefined)jump(T('对照起点','Reference time'),row.reference_index);
    jump(T('首个可见性变化','First visibility change'),this.data?.frames.findIndex(f=>f.membership_changes.some(m=>m.reasons.includes('visibility_change')))??-1);
    jump(T('首个距离越界','First radius crossing'),this.data?.frames.findIndex(f=>f.temporal[String(replay.parameters.radius_m)]?.edge_readings.some(e=>e.cause==='distance_threshold_crossing'))??-1);
    jump(T('首个桥口径差异','First bridge-scope difference'),this.data?.frames.findIndex(f=>f.graphs[String(replay.parameters.radius_m)]?.bridge_scopes?.local_only_bridge_ids.length)??-1);
    window.pffDynamicState={caseId:replay.case.case_id,index,reference:row?.reference_index,status:row?.comparison_status,
      radius:replay.parameters.radius_m,reviewStatus:'pending',layer:replay.parameters.layer,version:this.data?.version};
  }
  draw(ctx,view) {
    const row=this.row;if(row?.comparison_status!=='ok')return;
    const checkbox=document.getElementById('pff-dynamic-ghost');if(!checkbox?.checked)return;
    const colors={carrier:'#117c57',offball:'#176dcc',defender:'#b94550'};
    ctx.save();ctx.lineWidth=1.8;ctx.setLineDash([3,3]);
    for(const m of row.movements){
      if(m.status!=='ok')continue;
      const x=view.x(m.start[0]),y=view.y(m.start[1]);ctx.strokeStyle=colors[m.role];
      ctx.beginPath();ctx.arc(x,y,10,0,Math.PI*2);ctx.stroke();
    }
    ctx.restore();
  }
}
