/* Stable-identity observed paths. No smoothing, rematching or missing-frame interpolation. */
(function(root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.WidePressureReplay = api;
})(typeof window === 'undefined' ? globalThis : window, function() {
  'use strict';
  const STYLE = Object.freeze({carrier:'#c74c26',defender:'#1469b6',ball:'#17251e',pitch:'#edf4ec',line:'#91af95'});
  const CONFIG = Object.freeze({maxGapSeconds:0.08000001,ballJumpSpeedMps:40,ballTrailSeconds:0.8,actionWindowSeconds:3});
  const finite = p => p && Number.isFinite(p.x) && Number.isFinite(p.y);
  const dist = (a,b) => Math.hypot(a.x-b.x,a.y-b.y);
  const player = (f,id) => (f?.players||[]).find(p=>p.id===id && finite(p)) || null;
  const ball = f => Array.isArray(f?.ball) && f.ball.length>=2 && f.ball.every(Number.isFinite) ? {x:f.ball[0],y:f.ball[1]} : null;
  const signed = x => `${x>=0?'+':''}${x.toFixed(2)}`;
  const short = id => String(id).replace('Player','').replace('Home-','H').replace('Away-','A');

  function series(c,id) {
    return c.frames.map((f,index)=>{const p=id==='ball'?ball(f):player(f,id);return p?{...p,index,t:f.timestamp-c.timestamp}:null;});
  }
  function segments(points, maxSpeed=Infinity, maxGap=CONFIG.maxGapSeconds) {
    const result=[];let last=null,part=[];
    for(const p of points){
      const dt=last && p?p.t-last.t:0;
      if(!p || !last || dt<=0 || dt>maxGap || dist(p,last)/dt>maxSpeed){if(part.length)result.push(part);part=[];}
      if(p)part.push(p);
      last=p;
    }
    if(part.length)result.push(part);
    return result;
  }
  function bounds(c) {
    const pts=[...series(c,c.player_id),...series(c,c.defender_id)].filter(Boolean);
    if(!pts.length)return {x:0,y:0,w:105,h:68};
    const xs=pts.map(p=>p.x),ys=pts.map(p=>p.y);
    const x=(Math.min(...xs)+Math.max(...xs))/2,y=(Math.min(...ys)+Math.max(...ys))/2;
    return {x:x-Math.max(22,Math.max(...xs)-Math.min(...xs)+12)/2,y:y-Math.max(16,Math.max(...ys)-Math.min(...ys)+10)/2,
      w:Math.max(22,Math.max(...xs)-Math.min(...xs)+12),h:Math.max(16,Math.max(...ys)-Math.min(...ys)+10)};
  }
  function projection(box,width,height,pad=24) {
    const scale=Math.min((width-2*pad)/box.w,(height-2*pad)/box.h);
    const ox=(width-box.w*scale)/2,oy=(height-box.h*scale)/2;
    return {scale,point:p=>({x:ox+(p.x-box.x)*scale,y:oy+(p.y-box.y)*scale}),
      box:{x:box.x-ox/scale,y:box.y-oy/scale,w:width/scale,h:height/scale}};
  }
  function metrics(c,index) {
    const f=c.frames[index],a=player(f,c.player_id),d=player(f,c.defender_id),b=ball(f);
    const near=b?f.players.filter(finite).map(p=>({id:p.id,distance:dist(p,b)})).sort((x,y)=>x.distance-y.distance||x.id.localeCompare(y.id))[0]:null;
    return {pairDistance:a&&d?dist(a,d):null,ballDistance:a&&b?dist(a,b):null,nearest:near||null,
      relativeTime:f.timestamp-c.timestamp,carrier:a,defender:d,ball:b};
  }
  function observations(c,index) {
    const start=c.frames.findIndex(f=>Math.abs(f.timestamp-c.timestamp)<1e-6),now=metrics(c,index);
    if(start<0||now.relativeTime<-.000001)return {status:'before_or_missing_origin',now};
    const initial=metrics(c,start),a=initial.carrier,b=now.carrier;
    return {status:'observed',now,initial,
      distanceChange:initial.pairDistance===null||now.pairDistance===null?null:now.pairDistance-initial.pairDistance,
      longitudinal:a&&b?b.x-a.x:null,
      towardCentre:a&&b?Math.abs(a.y-34)-Math.abs(b.y-34):null,
      overlapping:now.pairDistance!==null&&now.pairDistance<1e-9};
  }
  function ballStatus(c,index) {
    const f=c.frames[index],b=ball(f),prev=index?c.frames[index-1]:null,a=ball(prev);
    if(!b)return {kind:'missing',text:'球坐标缺失：本帧不显示球，不补位。'};
    if(prev&&!a)return {kind:'reappeared',text:'球在缺测后重新出现；中间球路未知，已断开。'};
    if(!prev)return {kind:'observed',text:'球位置来自原始追踪坐标。'};
    const dt=f.timestamp-prev.timestamp,distance=a?dist(a,b):null;
    if(dt<=0||dt>CONFIG.maxGapSeconds)return {kind:'gap',text:`观测时间缺口 ${dt.toFixed(2)} 秒；未连接球路。`};
    if(distance/dt>CONFIG.ballJumpSpeedMps)return {kind:'jump',distance,dt,apparentSpeed:distance/dt,
      text:`球坐标待核对：${dt.toFixed(2)} 秒移动 ${distance.toFixed(2)} 米；原始数据跳变，未平滑。`};
    return {kind:'observed',text:`相邻球坐标移动 ${distance.toFixed(2)} 米 / ${dt.toFixed(2)} 秒`};
  }
  function prepare(c) {
    return {carrier:series(c,c.player_id),defender:series(c,c.defender_id),ball:series(c,'ball'),bounds:bounds(c),
      issues:c.frames.map((_,i)=>({...ballStatus(c,i),index:i})).filter(x=>['jump','reappeared','gap'].includes(x.kind)),
      missing:c.frames.filter(f=>!ball(f)).length};
  }
  function context(canvas) {
    const w=canvas.clientWidth||1000,h=canvas.clientHeight||640,dpr=typeof devicePixelRatio==='number'?devicePixelRatio:1;
    if(canvas.width!==Math.round(w*dpr)||canvas.height!==Math.round(h*dpr)){canvas.width=Math.round(w*dpr);canvas.height=Math.round(h*dpr);}
    const ctx=canvas.getContext('2d');ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,w,h);
    ctx.font='12px system-ui, sans-serif';ctx.lineCap='round';ctx.lineJoin='round';return {ctx,w,h};
  }
  function line(ctx,a,b,color,width=1) {ctx.strokeStyle=color;ctx.lineWidth=width;ctx.beginPath();ctx.moveTo(a.x,a.y);ctx.lineTo(b.x,b.y);ctx.stroke();}
  function pitch(ctx,p,w,h) {
    ctx.fillStyle='#e2e8df';ctx.fillRect(0,0,w,h);
    const a=p.point({x:0,y:0});ctx.fillStyle=STYLE.pitch;ctx.fillRect(a.x,a.y,105*p.scale,68*p.scale);
    ctx.strokeStyle=STYLE.line;ctx.lineWidth=1.2;ctx.strokeRect(a.x,a.y,105*p.scale,68*p.scale);
    line(ctx,p.point({x:52.5,y:0}),p.point({x:52.5,y:68}),STYLE.line);
    const centre=p.point({x:52.5,y:34});ctx.beginPath();ctx.arc(centre.x,centre.y,9.15*p.scale,0,Math.PI*2);ctx.stroke();
    for(const x of [0,88.5]){const q=p.point({x,y:13.84});ctx.strokeRect(q.x,q.y,16.5*p.scale,40.32*p.scale);}
    for(const x of [0,99.5]){const q=p.point({x,y:24.84});ctx.strokeRect(q.x,q.y,5.5*p.scale,18.32*p.scale);}
  }
  function path(ctx,points,p,color,width,alpha=1,speed=Infinity) {
    ctx.save();ctx.strokeStyle=color;ctx.lineWidth=width;ctx.globalAlpha=alpha;
    for(const part of segments(points,speed)){ctx.beginPath();part.forEach((v,i)=>{const q=p.point(v);i?ctx.lineTo(q.x,q.y):ctx.moveTo(q.x,q.y);});ctx.stroke();}
    ctx.restore();
  }
  function marker(ctx,q,color,square=false,r=7,hollow=false) {
    ctx.beginPath();square?ctx.rect(q.x-r,q.y-r,2*r,2*r):ctx.arc(q.x,q.y,r,0,Math.PI*2);
    ctx.fillStyle=hollow?'#ffffff':color;ctx.fill();ctx.strokeStyle=hollow?color:'#ffffff';ctx.lineWidth=hollow?2:2.5;ctx.stroke();
  }
  function textBox(ctx,text,x,y,w,h,color='#182920') {
    text=globalThis.uiText?.(text)??text;
    const tw=ctx.measureText(text).width+12,px=Math.max(4,Math.min(w-tw-4,x)),py=Math.max(20,Math.min(h-10,y));
    ctx.fillStyle='rgba(255,255,255,.94)';ctx.fillRect(px,py-15,tw,21);ctx.fillStyle=color;ctx.fillText(text,px+6,py);
  }
  function draw(canvas,c,index,prepared,options={}) {
    const {ctx,w,h}=context(canvas),box=options.box||(options.view==='full'?{x:0,y:0,w:105,h:68}:prepared.bounds);
    const p=projection(box,w,h),f=c.frames[index],m=metrics(c,index),t0=c.frames.reduce((best,f,i)=>Math.abs(f.timestamp-c.timestamp)<Math.abs(c.frames[best].timestamp-c.timestamp)?i:best,0);
    pitch(ctx,p,w,h);
    for(const v of f.players){if(!finite(v)||[c.player_id,c.defender_id].includes(v.id))continue;
      const q=p.point(v);marker(ctx,q,v.team===c.team?'#bfaaa2':'#a2b5c4',v.team!==c.team,4);}
    for(const [key,color,square] of [['carrier',STYLE.carrier,false],['defender',STYLE.defender,true]]){
      const points=prepared[key];
      if(options.fullTrail)path(ctx,points,p,color,3,.27);
      path(ctx,points.slice(0,index+1),p,color,3.2);
      if(points[t0])marker(ctx,p.point(points[t0]),color,square,4,true);
      const now=m[key];if(now){const q=p.point(now);marker(ctx,q,color,square,options.view==='full'?8:(key==='carrier'?13:10));}
    }
    if(m.carrier&&m.defender){const a=p.point(m.carrier),d=p.point(m.defender);line(ctx,a,d,'#415846',1);}
    // Label the fixed pair on opposite sides; no nearest-player identity remapping.
    if(m.carrier){const q=p.point(m.carrier);textBox(ctx,`${short(c.player_id)} · 起点持球者`,q.x-120,q.y-25,w,h,STYLE.carrier);}
    if(m.defender){const q=p.point(m.defender);textBox(ctx,`${short(c.defender_id)} · 固定防守者`,q.x+15,q.y+29,w,h,STYLE.defender);}
    const ballPoints=prepared.ball.slice(0,index+1).map(v=>v&&v.t>=m.relativeTime-CONFIG.ballTrailSeconds?v:null);
    path(ctx,ballPoints,p,STYLE.ball,1.5,.6,CONFIG.ballJumpSpeedMps);
    if(m.ball){const q=p.point(m.ball),inside=q.x>=8&&q.x<=w-8&&q.y>=8&&q.y<=h-8;
      if(inside){marker(ctx,q,STYLE.ball,false,4.5);ctx.strokeStyle=STYLE.ball;ctx.lineWidth=1;ctx.beginPath();ctx.arc(q.x,q.y,8,0,Math.PI*2);ctx.stroke();
        textBox(ctx,'球',q.x-40,q.y+19,w,h);}
      else textBox(ctx,'球在近景外 · 见全场定位',12,h-40,w,h);
    }
    const status=ballStatus(c,index);
    if(status.kind==='jump'&&index>0&&ball(c.frames[index-1])){const q=p.point(ball(c.frames[index-1]));
      if(q.x>8&&q.x<w-8&&q.y>8&&q.y<h-8){marker(ctx,q,'#4e5551',false,5,true);textBox(ctx,'上一球位置',q.x-75,q.y-20,w,h);}
      else textBox(ctx,'上一球位置在近景外',12,24,w,h);
    }
    textBox(ctx,'进攻方向 →',w-114,24,w,h);
    const scaleMetres=options.view==='full'?10:5;line(ctx,{x:16,y:h-19},{x:16+scaleMetres*p.scale,y:h-19},'#38503e',2);
    ctx.fillStyle='#38503e';ctx.fillText(`${scaleMetres} m`,16,h-27);
    canvas.dataset.frameIndex=index;canvas.dataset.ballState=status.kind;canvas.dataset.view=options.view||'focus';
    return {projection:p,metrics:m,status};
  }
  function minimap(canvas,c,index,box) {
    const {ctx,w,h}=context(canvas),p=projection({x:0,y:0,w:105,h:68},w,h,5);pitch(ctx,p,w,h);
    const a=p.point({x:box.x,y:box.y});ctx.strokeStyle='#587158';ctx.lineWidth=1.2;ctx.setLineDash([3,3]);ctx.strokeRect(a.x,a.y,box.w*p.scale,box.h*p.scale);ctx.setLineDash([]);
    const m=metrics(c,index);
    if(m.carrier)marker(ctx,p.point(m.carrier),STYLE.carrier,false,3);
    if(m.defender)marker(ctx,p.point(m.defender),STYLE.defender,true,3);
    if(m.ball)marker(ctx,p.point(m.ball),STYLE.ball,false,2.5);
  }
  function chartGeometry(width,height,first,last) {
    return {left:38,right:width-15,top:16,bottom:height-28,x:t=>38+(t-first)/(last-first||1)*(width-53)};
  }
  function nearestFrame(c,ratio) {
    const time=c.frames[0].timestamp+Math.max(0,Math.min(1,ratio))*(c.frames.at(-1).timestamp-c.frames[0].timestamp);
    return c.frames.reduce((best,f,i)=>Math.abs(f.timestamp-time)<Math.abs(c.frames[best].timestamp-time)?i:best,0);
  }
  function distanceChart(canvas,c,index) {
    const {ctx,w,h}=context(canvas),first=c.frames[0].timestamp-c.timestamp,last=c.frames.at(-1).timestamp-c.timestamp,g=chartGeometry(w,h,first,last);
    const rows=c.frames.map((f,i)=>{const m=metrics(c,i);return m.pairDistance===null?null:{t:m.relativeTime,y:m.pairDistance,x:0};});
    const max=Math.max(4,...rows.filter(Boolean).map(v=>v.y))*1.12,y=v=>g.bottom-v/max*(g.bottom-g.top);
    ctx.fillStyle='#f0f4ef';ctx.fillRect(g.x(0),g.top,g.x(CONFIG.actionWindowSeconds)-g.x(0),g.bottom-g.top);
    ctx.fillStyle='#617167';ctx.font='11px system-ui';
    for(const v of [0,max/2,max]){line(ctx,{x:g.left,y:y(v)},{x:g.right,y:y(v)},'#dfe5df');ctx.fillText(`${v.toFixed(1)}`,4,y(v)+4);}
    for(const t of [-1,0,1,2,3,4]){if(t<first-.001||t>last+.001)continue;ctx.fillText(t===0?(globalThis.uiText?.('起点')??'起点'):`${t>0?'+':''}${t}s`,g.x(t)-10,h-8);}
    for(const part of segments(rows)){ctx.beginPath();ctx.strokeStyle=STYLE.defender;ctx.lineWidth=2;
      part.forEach((v,i)=>i?ctx.lineTo(g.x(v.t),y(v.y)):ctx.moveTo(g.x(v.t),y(v.y)));ctx.stroke();}
    const t=c.frames[index].timestamp-c.timestamp;line(ctx,{x:g.x(t),y:g.top},{x:g.x(t),y:g.bottom},'#243e2c',1.5);
    if(rows[index])marker(ctx,{x:g.x(t),y:y(rows[index].y)},STYLE.defender,false,4);
  }
  return {STYLE,CONFIG,player,ball,series,segments,bounds,projection,context,pitch,metrics,observations,ballStatus,prepare,draw,minimap,distanceChart,nearestFrame,chartGeometry,signed};
});
