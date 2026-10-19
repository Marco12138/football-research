/* Observed-time geometry overlays, not trajectory simulation. Missing readings break curves. */
(function(root,factory){const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;else root.PressingDynamics=api;})(typeof window==='undefined'?globalThis:window,function(){
  'use strict';
  const COLORS={actual:'#236044',left:'#914272',right:'#b16813'};
  const short=id=>String(id).replace('Home-','H').replace('Away-','A').replace('Player','');
  function lane(reading,scenario,receiver){return reading?.judgment?.scenarios.find(s=>s.id===scenario)?.lanes.find(l=>l.receiver_id===receiver)||null;}
  function trace(readings,scenario,receiver){return readings.map(r=>{const l=lane(r,scenario,receiver);return Number.isFinite(l?.presser_clearance_m)?{t:r.timestamp,y:l.presser_clearance_m}:null;});}
  function bounds(c,receiver){const points=c.frames.flatMap(f=>f.players.filter(p=>[c.player_id,c.defender_id,receiver].includes(p.id)&&Number.isFinite(p.x)&&Number.isFinite(p.y)));
    if(!points.length)return{x:0,y:0,w:105,h:68};const xs=points.map(p=>p.x),ys=points.map(p=>p.y),left=Math.max(0,Math.min(...xs)-8),top=Math.max(0,Math.min(...ys)-8);
    return{x:left,y:top,w:Math.max(30,Math.min(105,Math.max(...xs)+8)-left),h:Math.max(26,Math.min(68,Math.max(...ys)+8)-top)};}
  function line(ctx,a,b,color,width,dashed=false){ctx.strokeStyle=color;ctx.lineWidth=width;ctx.setLineDash(dashed?[5,4]:[]);ctx.beginPath();ctx.moveTo(a.x,a.y);ctx.lineTo(b.x,b.y);ctx.stroke();ctx.setLineDash([]);}
  function label(ctx,value,q,w,h,color){value=globalThis.uiText?.(value)??value;const tw=ctx.measureText(value).width+8,x=Math.max(3,Math.min(w-tw-3,q.x)),y=Math.max(18,Math.min(h-6,q.y));ctx.fillStyle='rgba(255,255,255,.95)';ctx.fillRect(x,y-14,tw,19);ctx.fillStyle=color;ctx.fillText(value,x+4,y);}
  function overlay(canvas,projection,c,index,reading,scenario,receiver){
    const ctx=canvas.getContext('2d'),w=canvas.clientWidth,h=canvas.clientHeight,f=c.frames[index],p=projection.point;
    canvas.dataset.geometryState=reading?.status||'loading';canvas.dataset.geometryTime=f.timestamp;canvas.dataset.scenario=scenario;
    const s=reading?.judgment?.scenarios.find(v=>v.id===scenario);if(!s||s.status!=='ok')return;
    const ball=p({x:f.ball[0],y:f.ball[1]}),a=f.players.find(x=>x.id===c.player_id),d=f.players.find(x=>x.id===c.defender_id);
    ctx.save();ctx.font='12px system-ui';
    for(const l of s.lanes){const end=p({x:l.end[0],y:l.end[1]}),selected=l.receiver_id===receiver,color=l.lane_near_defender?'#bd354e':'#287967';
      if(selected){ctx.globalAlpha=.10;line(ctx,ball,end,color,3*projection.scale);}
      ctx.globalAlpha=selected?1:.28;line(ctx,ball,end,color,selected?3:1);const angle=Math.atan2(end.y-ball.y,end.x-ball.x);
      for(const sign of [-1,1])line(ctx,end,{x:end.x-8*Math.cos(angle+sign*.4),y:end.y-8*Math.sin(angle+sign*.4)},color,selected?3:1);
      ctx.globalAlpha=1;ctx.fillStyle='#287967';ctx.beginPath();ctx.arc(end.x,end.y,selected?5:3,0,2*Math.PI);ctx.fill();
      if(selected&&end.x>=0&&end.x<=w&&end.y>=0&&end.y<=h)label(ctx,short(l.receiver_id)+' 接应点',{x:end.x+8,y:end.y+23},w,h,'#246246');
    }
    if(a){const q=p(a);ctx.fillStyle='#c74c26';ctx.beginPath();ctx.arc(q.x,q.y,8,0,Math.PI*2);ctx.fill();}
    if(d){const q=p({x:s.presser_position[0],y:s.presser_position[1]});
      if(scenario!=='actual'){line(ctx,p(d),q,'#1469b6',1,true);ctx.setLineDash([4,3]);ctx.strokeStyle='#1469b6';ctx.lineWidth=2;ctx.strokeRect(q.x-10,q.y-10,20,20);ctx.setLineDash([]);label(ctx,'假设一步位置',{x:q.x+12,y:q.y-12},w,h,'#1469b6');}
      else{ctx.fillStyle='#1469b6';ctx.fillRect(q.x-7,q.y-7,14,14);}}
    ctx.fillStyle='#17251e';ctx.beginPath();ctx.arc(ball.x,ball.y,4,0,2*Math.PI);ctx.fill();ctx.restore();
  }
  function chart(canvas,c,index,readings,receiver,R){
    const {ctx,w,h}=R.context(canvas),first=c.frames[0].timestamp,last=c.frames.at(-1).timestamp,g=R.chartGeometry(w,h,first,last);
    const series=Object.keys(COLORS).map(key=>({key,values:trace(readings,key,receiver)}));
    const max=Math.max(3,...series.flatMap(s=>s.values.filter(Boolean).map(v=>v.y)))*1.1,y=value=>g.bottom-value/max*(g.bottom-g.top);
    ctx.font='11px system-ui';ctx.fillStyle='#66786e';
    for(const value of [0,1.5,max]){line(ctx,{x:g.left,y:y(value)},{x:g.right,y:y(value)},value===1.5?'#ab7c80':'#dbe3de',1,value===1.5);ctx.fillText(value.toFixed(1),3,y(value)+4);}
    for(const s of series){let previous=null;for(const v of s.values){if(v&&previous&&v.t-previous.t<=.08000001&&v.t>previous.t)line(ctx,{x:g.x(previous.t),y:y(previous.y)},{x:g.x(v.t),y:y(v.y)},COLORS[s.key],2);previous=v;}}
    for(const dt of [-1,0,1,2,3,4]){const t=c.timestamp+dt;if(t>=first-1e-6&&t<=last+1e-6)ctx.fillText(dt===0?(globalThis.uiText?.('起点')??'起点'):`${dt>0?'+':''}${dt}s`,g.x(t)-10,h-6);}
    line(ctx,{x:g.x(c.frames[index].timestamp),y:g.top},{x:g.x(c.frames[index].timestamp),y:g.bottom},'#263e32',1.5);
    canvas.dataset.receiver=receiver;canvas.dataset.frameIndex=index;
  }
  return {lane,trace,bounds,overlay,chart,COLORS};
});
