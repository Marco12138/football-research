/** Display-only helpers. No returned interpolation is ever submitted as model evidence. */
export function continuity(a,b,dt,nominal,maxSpeed=12){
  return !!(a&&b&&dt>0&&dt<=nominal*2+1e-7&&a.position_source===b.position_source&&Math.hypot(b.x-a.x,b.y-a.y)/dt<=maxSpeed);
}
export function displayFrame(a,b,alpha,nominal,enabled){
  if(!enabled||!b||a.period!==b.period)return a;
  const dt=b.timestamp-a.timestamp, mix=(p,q)=>({...p,x:p.x+(q.x-p.x)*alpha,y:p.y+(q.y-p.y)*alpha});
  const players=a.players.map(p=>{const q=b.players.find(q=>q.id===p.id);return continuity(p,q,dt,nominal)?mix(p,q):p;});
  // Touch timing is incomplete in both sources; the ball always stays on its native observation.
  return {...a,players,ball:a.ball,display_interpolated:true};
}
export function clock(t){const minutes=Math.floor(t/60);return `${String(minutes).padStart(2,'0')}:${(t%60).toFixed(2).padStart(5,'0')}`;}
export function angleDifference(a,b){return Math.atan2(Math.sin(a-b),Math.cos(a-b));}
export function finiteViewPoint(p,observer,yaw,fov=Math.PI/2){return Math.abs(angleDifference(Math.atan2(p.y-observer.y,p.x-observer.x),yaw))<=fov/2;}
