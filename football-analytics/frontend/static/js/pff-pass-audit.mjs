/* Retrospective event labels stay separate from current-frame network features. */
export class PassAudit {
  constructor(T, seek) { this.T=T;this.seek=seek;this.data=null; }
  set(data) { this.data=data; }
  render(replay,index) {
    const T=this.T,d=this.data,$=id=>document.getElementById(`pff-pass-${id}`);
    for(const id of ['summary','lanes','radii'])$(id).replaceChildren();
    $('jump').disabled=!Number.isInteger(d?.pre_frame_index);
    $('jump').onclick=()=>{if(Number.isInteger(d?.pre_frame_index))this.seek(d.pre_frame_index);};
    const line=(id,value)=>{const p=document.createElement('p');p.textContent=value;$(id).append(p);};
    const name=id=>{const p=d?.players?.find(p=>p.id===id);return p?`${p.name} #${p.shirt}`:id;};
    const m=v=>Number.isFinite(v)?`${v.toFixed(2)} m`:'—';
    const yes=v=>v===null||v===undefined?'—':v?T('是','Yes'):T('否','No');
    const region=r=>({interior:T('投影在线段内部','projection inside segment'),start_endpoint:T('投影在起点外，计端点距离','projection beyond start; endpoint distance'),end_endpoint:T('投影在接收端外，计端点距离','projection beyond receiver; endpoint distance')})[r]||'—';
    line('summary',d?`${d.actor_name||'—'} → ${d.receiver_name||'—'} · ${T('原始结果','Source outcome')} ${d.source_outcome||'—'}`:T('事件核对不可用，原回放保留','Event comparison unavailable; original replay retained'));
    if(d?.pre_frame_index!==null&&d?.pre_frame_index!==undefined)line('summary',`${T('固定传球前帧','Fixed pre-pass frame')} ${d.pre_native_frame} · ${T('早于事件','Before event')} ${d.event_gap_seconds.toFixed(4)} s · ${index===d.pre_frame_index?T('正在显示','Currently shown'):T('与当前回放帧不同','Different from the current replay frame')}`);
    if(d?.status!=='ok')line('summary',`${T('数据不足，未补造比较','Unavailable; comparison withheld')}: ${d?.status||'unavailable'}`);
    else{
      line('summary',`${T('身份依据：执行者ID；接收者为同队名单完整姓名唯一匹配。原事件盘未复读。','Identity: actor ID; receiver uniquely matched by full name in the same-team roster. Original event disk not reread.')}`);
      for(const [label,lane] of [[T('事件对儿：球员中心线','Event pair: player-centre segment'),d.actual_pair_lane],[T('球 → 事件接收者','Ball → event receiver'),d.ball_to_receiver_lane],[T('球 → 固定无球队友（假设）','Ball → fixed off-ball player (hypothetical)'),d.fixed_offball_lane?{nearest:d.fixed_offball_lane.nearest_opponent}:null]]){
        const q=lane?.nearest;
        line('lanes',`${label}: ${m(q?.distance_m)}${q?` · ${name(q.defender_id)} · ${region(q.region)}`:''}`);
      }
      line('lanes',`${T('传球前两人距离','Pre-pass pair distance')}: ${m(d.pair_distance_m)} · ${T('合格对手','Eligible opponents')}: ${d.eligible_opponent_count}`);
    }
    for(const r of [15,20]){
      const v=d?.variants?.[r],tr=document.createElement('tr');
      for(const text of [`${r} m`,yes(v?.edge_present),yes(v?.pair_bridge_full),yes(v?.pair_bridge_local),v?.alternative_path?v.alternative_path.map(name).join(' → '):v?T('无图上绕行','No graph bypass'):'—']){
        const td=document.createElement('td');td.textContent=text;tr.append(td);
      }
      tr.classList.toggle('selected',r===replay.parameters.radius_m);$('radii').append(tr);
    }
    window.pffPassAuditState={caseId:replay.case.case_id,status:d?.status,preIndex:d?.pre_frame_index,
      index,reviewStatus:'pending',version:d?.version,variants:d?.variants};
  }
  draw(ctx,view,index) {
    const d=this.data;if(d?.status!=='ok'||index!==d.pre_frame_index)return;
    const lane=d.actual_pair_lane;if(!lane?.start||!lane?.end)return;
    const a=lane.start.map((v,i)=>i?view.y(v):view.x(v)),b=lane.end.map((v,i)=>i?view.y(v):view.x(v));
    ctx.save();ctx.strokeStyle='#c43f18';ctx.fillStyle='#c43f18';ctx.lineWidth=3;ctx.setLineDash([]);
    ctx.beginPath();ctx.moveTo(...a);ctx.lineTo(...b);ctx.stroke();
    const angle=Math.atan2(b[1]-a[1],b[0]-a[0]);ctx.beginPath();ctx.moveTo(...b);
    ctx.lineTo(b[0]-9*Math.cos(angle-.45),b[1]-9*Math.sin(angle-.45));ctx.lineTo(b[0]-9*Math.cos(angle+.45),b[1]-9*Math.sin(angle+.45));ctx.closePath();ctx.fill();
    ctx.beginPath();ctx.arc(b[0],b[1],14,0,2*Math.PI);ctx.stroke();
    const q=lane.nearest,p=d.players.find(p=>p.id===q?.defender_id);
    if(q&&p){ctx.strokeStyle='#b94550';ctx.setLineDash([2,4]);ctx.lineWidth=2;ctx.beginPath();ctx.moveTo(view.x(p.x),view.y(p.y));ctx.lineTo(view.x(q.projection[0]),view.y(q.projection[1]));ctx.stroke();}
    ctx.restore();
  }
}
