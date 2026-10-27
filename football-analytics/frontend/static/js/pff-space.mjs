/* Raw-frame geometry overlays. Camera and display selections never change inputs. */
export class SpaceOverlay {
  constructor(redraw, language) {
    this.redraw=redraw;this.T=language;this.cache=new Map();this.pending=new Set();this.errors=new Map();this.epoch=0;
    this.$=id=>document.getElementById(`pff-${id}`);
    this.$('pitch').addEventListener('pointermove',e=>this.inspect(e));
    this.$('pitch').addEventListener('click',e=>this.inspect(e));
    for(const el of [...document.querySelectorAll('[name=space-layer]'),this.$('space-cut')])el.addEventListener('change',()=>this.redraw());
  }
  mode(){return document.querySelector('[name=space-layer]:checked').value;}
  active(){return this.mode()!=='off'||this.$('space-cut').checked;}
  key(start){return `${start}:${this.replay.parameters.include_estimated}:${this.$('space-cut').checked}`;}
  data(index){return this.cache.get(this.key(Math.floor(index/8)*8))?.frames.find(f=>f.frame_index===index);}
  request(start){
    if(start>=this.replay.frame_count)return;
    const key=this.key(start);if(this.pending.has(key)||this.cache.has(key)||this.errors.has(key))return;
    this.pending.add(key);const epoch=this.epoch;
    const q=new URLSearchParams({start,include_estimated:this.replay.parameters.include_estimated,include_cut:this.$('space-cut').checked});
    fetch(`/api/football/research/pff-local/cases/${encodeURIComponent(this.replay.case.case_id)}/space?${q}`,{cache:'no-store',credentials:'same-origin'})
      .then(async r=>{if(!r.ok)throw new Error(`HTTP ${r.status}`);return r.json();})
      .then(data=>{if(epoch===this.epoch)this.cache.set(key,data);})
      .catch(error=>{if(epoch===this.epoch)this.errors.set(key,error.message);})
      .finally(()=>{if(epoch===this.epoch){this.pending.delete(key);this.redraw();}});
  }
  prepare(replay,index){
    if(this.replay!==replay){this.epoch++;this.cache.clear();this.pending.clear();this.errors.clear();this.selected=null;}
    this.replay=replay;this.index=index;
    if(!this.active()||replay.parameters.layer!=='raw')return;
    const start=Math.floor(index/8)*8;this.request(start);this.request(start+8);
  }
  ready(index){
    if(!this.active()||this.replay?.parameters.layer!=='raw')return true;
    const start=Math.floor(index/8)*8;this.request(start);return !!this.data(index)||this.errors.has(this.key(start));
  }
  inspect(event){
    if(!this.view||!this.current)return;
    const rect=this.$('pitch').getBoundingClientRect(),v=this.view,g=this.current.grid;
    const x=(event.clientX-rect.left-v.x(0))/v.scale,y=(event.clientY-rect.top-v.y(0))/v.scale;
    if(Math.abs(x)>g.length/2||Math.abs(y)>g.width/2)return;
    const i=Math.min(g.nx-1,Math.floor((x+g.length/2)/g.dx)),j=Math.min(g.ny-1,Math.floor((y+g.width/2)/g.dy));
    this.selected=j*g.nx+i;this.redraw();
  }
  color(mode,value){
    if(mode==='support')return ['#d4e9df','#dfd6eb','#e0e3e6'][value]||'#e0e3e6';
    if(value===null||value===undefined)return '#e0e3e6';
    if(mode==='clearance'){
      const t=Math.max(0,Math.min(1,value/10)),a=t<.5?[213,128,129]:[243,230,171],b=t<.5?[243,230,171]:[124,196,186],u=t<.5?t*2:(t-.5)*2;
      return `rgb(${a.map((x,i)=>Math.round(x+(b[i]-x)*u)).join(',')})`;
    }
    const t=Math.max(0,Math.min(1,value/4));return `rgb(${[100,160,214].map((x,i)=>Math.round(x+([236,235,227][i]-x)*t)).join(',')})`;
  }
  legend(){
    const T=this.T,mode=this.mode(),box=this.$('space-legend');box.replaceChildren();
    const items=mode==='clearance'?[[0,'0 m'],[5,'5 m'],[10,'≥10 m']]:mode==='arrival'?[[0,'0 s'],[2,'2 s'],[4,'≥4 s']]:mode==='support'?[[0,T('最近对手：可见','Nearest opponent: visible')],[1,T('最近对手：估计','Nearest opponent: estimated')],[2,T('未知','Unknown')]]:[];
    for(const [value,label] of items){const span=document.createElement('span'),swatch=document.createElement('i');swatch.style.background=this.color(mode,value);span.append(swatch,document.createTextNode(label));box.append(span);}
    const note=document.createElement('span');note.textContent=mode==='clearance'?T('颜色在10m封顶，读数不截断','Color capped at10m; readings uncapped'):mode==='arrival'?T('几何到达时间 ≠ 可传概率','Geometric arrival time ≠ pass probability'):mode==='support'?T('来源分区，不是可见区域边界','Provenance regions, not camera boundaries'):T('保留原始回放','Original replay retained');box.append(note);
  }
  draw(ctx,view){
    this.legend();this.view=view;this.current=null;
    const T=this.T,raw=this.replay.parameters.layer==='raw',row=raw&&this.active()?this.data(this.index):null;
    this.$('space-reading').replaceChildren();this.$('cut-reading').textContent='';
    const error=this.errors.get(this.key(Math.floor(this.index/8)*8));
    if(!row){this.$('space-status').textContent=!raw?T('平滑列回放：新空间图暂停，避免与原始坐标混用。','Smoothed replay: new raw-coordinate fields withheld.'):!this.active()?T('空间图已关闭。','Space field off.'):error?T('空间图暂不可用：','Space data unavailable: ')+error:T('正在读取当前原生帧；不沿用上一帧空间图。','Loading the current native frame; no stale field shown.');this.publish(null);return;}
    this.current=row;const g=row.grid,mode=this.mode(),values=mode==='clearance'?row.clearance_m:mode==='arrival'?row.arrival_seconds:row.support;
    const sc=row.support_counts;
    this.$('space-status').textContent=`${T('对手依据','Opponent inputs')}: ${sc.visible_opponents} ${T('可见','visible')} / ${sc.estimated_opponents} ${T('估计','estimated')} · ${T('接应者','Receivers')} ${sc.eligible_receivers} · ${T('原生帧','Native frame')} ${row.native_frame} · `+
      (row.status==='ok'?T('局部可见不代表完整；净空不是安全承诺。','Partial observations only; clearance is not safety.'):T('本帧部分读数不可用，原始点位与状态保留。','Some readings unavailable; original points and status retained.'));
    ctx.save();ctx.beginPath();ctx.rect(view.x(-g.length/2),view.y(-g.width/2),g.length*view.scale,g.width*view.scale);ctx.clip();
    ctx.imageSmoothingEnabled=false;
    if(mode!=='off')for(let k=0;k<g.nx*g.ny;k++){
      const i=k%g.nx,j=Math.floor(k/g.nx),x=view.x(g.x[i]-g.dx/2),y=view.y(g.y[j]-g.dy/2),w=g.dx*view.scale,h=g.dy*view.scale;
      ctx.fillStyle=this.color(mode,values?.[k]??null);ctx.fillRect(x,y,w+.3,h+.3);
      if(row.support[k]!==0){ctx.strokeStyle=row.support[k]===1?'rgba(105,70,135,.23)':'rgba(70,80,90,.28)';ctx.lineWidth=.7;ctx.beginPath();ctx.moveTo(x,y+h);ctx.lineTo(x+w,y);ctx.stroke();}
    }
    const cut=row.minimum_cut;
    if(this.$('space-cut').checked){
      if(cut.status==='ok'){
        ctx.strokeStyle='#702170';ctx.lineWidth=3;ctx.setLineDash([]);
        for(const [a,b] of cut.segments){ctx.beginPath();ctx.moveTo(view.x(a[0]),view.y(a[1]));ctx.lineTo(view.x(b[0]),view.y(b[1]));ctx.stroke();}
        const s=cut.source_cell;ctx.strokeStyle='#702170';ctx.lineWidth=2;ctx.strokeRect(view.x(g.x[s%g.nx]-g.dx/2),view.y(g.y[Math.floor(s/g.nx)]-g.dy/2),g.dx*view.scale,g.dy*view.scale);
        this.$('cut-reading').textContent=`${T('紫线：最小割','Purple: minimum cut')} · ${cut.capacity_m2.toFixed(2)} m² · ${T('源侧 / 汇侧格数','Source / sink cells')} ${cut.source_partition_cells} / ${cut.sink_partition_cells} · `+(cut.terminal_local_cut?T('端点退化：围住球或球门，不解释为防线。','Terminal-local degeneration: not a defensive line.'):T('人工容量下的图分隔，不是经验证的防线。','Graph separation under artificial capacities, not a validated defensive line.'));
      }else this.$('cut-reading').textContent=T('最小割不可用：','Minimum cut unavailable: ')+({frame_unavailable:T('当前帧资格／质量不足','frame eligibility/quality'),direction_unknown:T('进攻方向未知','direction unknown'),ball_unavailable:T('球缺失、估计未启用或质量暂缓','ball missing, excluded or estimated'),opponents_unavailable:T('没有合格对手位置','no eligible opponents'),ball_outside_pitch:T('球在边界外','ball outside pitch'),source_in_goal_terminal:T('球与球门终点重合','source is a target')})[cut.status];
    }
    if(this.selected===null){const p=this.replay.frames[this.index].players.find(p=>p.id===this.replay.case.assessment.roles.offball);if(p){const i=Math.min(g.nx-1,Math.max(0,Math.floor((p.x+g.length/2)/g.dx))),j=Math.min(g.ny-1,Math.max(0,Math.floor((p.y+g.width/2)/g.dy)));this.selected=j*g.nx+i;}}
    if(this.selected!==null){const k=this.selected,x=g.x[k%g.nx],y=g.y[Math.floor(k/g.nx)];ctx.strokeStyle='#28373c';ctx.lineWidth=2;ctx.setLineDash([3,3]);ctx.strokeRect(view.x(x-g.dx/2),view.y(y-g.dy/2),g.dx*view.scale,g.dy*view.scale);ctx.setLineDash([]);this.reading(row,k);}
    ctx.restore();this.publish(row);
  }
  reading(row,k){
    const T=this.T,g=row.grid,format=(v,u)=>Number.isFinite(v)?`${v.toFixed(2)} ${u}`:T('不可计算','Unavailable');
    const name=index=>{const p=row.roster[index];return p?`${p.name} #${p.shirt}`:T('未知','Unknown');};
    const counts=row.support_counts;
    const items=[
      [T('候选位置（米）','Candidate (metres)'),`${g.x[k%g.nx].toFixed(1)}, ${g.y[Math.floor(k/g.nx)].toFixed(1)}`],
      [T('对手净空','Opponent clearance'),format(row.clearance_m?.[k],'m')],
      [T('最近纳入对手','Nearest included opponent'),name(row.opponent_index?.[k])],
      [T('名义最早接应者','Nominal earliest receiver'),name(row.receiver_index?.[k])],
      [T('接应者到达','Receiver arrival'),format(row.arrival_seconds?.[k],'s')],
      [T('对手到达','Opponent arrival'),format(row.defender_seconds?.[k],'s')],
      [T('对手−队友时间差','Opponent minus teammate'),format(row.arrival_margin_seconds?.[k],'s')],
      [T('最近列出对手来源','Nearest listed opponent source'),[T('可见（不等于无误差）','Visible, not error-free'),T('估计（斜线区）','Estimated (hatched)'),T('未知','Unknown')][row.support[k]]],
      [T('质量排除 / 至少未知对手','Quality excluded / unknown opponents ≥'),`${counts.quality_excluded_ids.length} / ${counts.unknown_or_missing_opponents_at_least}`]
    ];
    const box=this.$('space-reading');for(const [key,value] of items){const div=document.createElement('div'),dt=document.createElement('dt'),dd=document.createElement('dd');dt.textContent=key;dd.textContent=value;div.append(dt,dd);box.append(div);}
  }
  publish(row){window.pffSpaceState={frameIndex:this.index,loaded:!!row,mode:this.mode(),cutRequested:this.$('space-cut').checked,cutStatus:row?.minimum_cut.status,cutTerminalLocal:row?.minimum_cut.terminal_local_cut,selected:this.selected,status:row?.status,inputHash:row?.input_sha256,sourceLayer:'raw',reviewWrites:0};}
}
