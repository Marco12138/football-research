/* Shared native-observation drawing for research review workspaces. No interpolation. */
(() => {
  'use strict';
  function draw(canvas, current, frame, options = {}) {
    if (!current?.frames?.length) return;
    const f = current.frames[frame], ctx = canvas.getContext('2d');
    const sx = x => 24+x/105*1002, sy = y => 22+y/68*636;
    ctx.clearRect(0, 0, 1050, 680); ctx.fillStyle = '#f3f8f4'; ctx.fillRect(0, 0, 1050, 680);
    ctx.strokeStyle = '#90aa9b'; ctx.lineWidth = 2;
    ctx.strokeRect(sx(0), sy(0), sx(105)-sx(0), sy(68)-sy(0));
    ctx.beginPath(); ctx.moveTo(sx(52.5), sy(0)); ctx.lineTo(sx(52.5), sy(68)); ctx.stroke();
    ctx.beginPath(); ctx.ellipse(sx(52.5), sy(34), 9.15/105*1002, 9.15/68*636, 0, 0, Math.PI*2); ctx.stroke();
    [[0,13.84,16.5,40.32], [88.5,13.84,16.5,40.32]].forEach(([x,y,w,h]) => ctx.strokeRect(sx(x),sy(y),w/105*1002,h/68*636));
    const unit = 1050/Math.max(300, canvas.clientWidth), radius = 4*unit, font = 12*unit;
    const occupied = f.players.map(p => ({x:sx(p.x)-radius-2, y:sy(p.y)-radius-2, w:2*radius+4, h:2*radius+4}));
    const intersects = (a,b) => a.x < b.x+b.w && a.x+a.w > b.x && a.y < b.y+b.h && a.y+a.h > b.y;
    const ordered = [...f.players].sort((a,b) => Number(b.id === current.player_id)-Number(a.id === current.player_id));
    for (const p of ordered) {
      const target = p.id === current.player_id, defender = p.id === options.defenderId;
      const color = target ? '#985d13' : p.team === current.possession_team ? '#b4424a' : '#2875a8';
      ctx.fillStyle = color;
      ctx.beginPath();
      if (defender) ctx.rect(sx(p.x)-radius,sy(p.y)-radius,2*radius,2*radius);
      else ctx.arc(sx(p.x), sy(p.y), target ? radius*1.3 : radius, 0, Math.PI*2);
      ctx.fill();
      if (target || defender) { ctx.strokeStyle = '#302414'; ctx.lineWidth = 2; ctx.stroke(); }
      ctx.font = `${target ? 'bold ' : ''}${font}px sans-serif`;
      const label = p.id.match(/\d+$/)?.[0] || p.id, w = ctx.measureText(label).width+4*unit, h = font+4*unit;
      let box;
      for (let ring=1; ring<=12 && !box; ring++) {
        for (const [dx,dy] of [[1,-1],[-1,-1],[1,1],[-1,1],[1,0],[-1,0],[0,-1],[0,1]]) {
          const candidate = {x:Math.max(4,Math.min(1046-w,sx(p.x)+dx*(radius+ring*font*.7)-(dx<0?w:dx===0?w/2:0))),
            y:Math.max(4,Math.min(676-h,sy(p.y)+dy*(radius+ring*font*.65)-(dy<0?h:dy===0?h/2:0))),w,h};
          if (!occupied.some(b => intersects(candidate,b))) { box = candidate; break; }
        }
      }
      if (box) {
        occupied.push(box); ctx.strokeStyle = color; ctx.lineWidth = .7*unit;
        ctx.beginPath(); ctx.moveTo(sx(p.x),sy(p.y)); ctx.lineTo(box.x+w/2,box.y+h/2); ctx.stroke();
        ctx.fillStyle = '#f3f8f4'; ctx.fillRect(box.x,box.y,w,h); ctx.fillStyle = color; ctx.textAlign = 'left';
        ctx.fillText(label,box.x+2*unit,box.y+font);
      }
    }
    if (f.ball) { ctx.fillStyle = '#161b18'; ctx.beginPath(); ctx.arc(sx(f.ball[0]),sy(f.ball[1]),5,0,Math.PI*2); ctx.fill(); }
    if (options.attackDirection) { ctx.fillStyle = '#30473c'; ctx.font = `${font}px sans-serif`; ctx.fillText(window.uiText('进攻 →'),sx(45),sy(66)); }
  }
  function delay(frames, current, next, speed = 1) {
    return next ? Math.max(1,(frames[next].timestamp-frames[current].timestamp)*1000/speed) : 250;
  }
  window.ObservedReplay = {draw, delay};
})();
