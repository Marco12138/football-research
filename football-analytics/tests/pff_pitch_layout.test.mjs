import assert from 'node:assert/strict';
import {pitchViewport, drawPitchMarkings} from '../frontend/static/js/pff-pitch-layout.mjs';

for(const [w,h] of [[1050,580],[870,480],[351,390],[296,390]]){
  for(const length of [104,105]){
    const v=pitchViewport(w,h,length,68);
    assert(v.x(-length/2-2)>0 && v.x(length/2+2)<w);
    assert(v.y(-34)>46 && v.y(34)<h-26);
    assert(Math.abs((v.x(10)-v.x(0))-(v.y(10)-v.y(0)))<1e-9);
    assert(Math.abs(v.x(0)-w/2)<1e-9);
    const commands=[];
    const ctx=new Proxy({}, {get:(_,key)=>(...args)=>commands.push([key,...args]),set:()=>true});
    drawPitchMarkings(ctx,v,length,68);
    assert.equal(commands.filter(c=>c[0]==='strokeRect').length,7);
    assert.equal(commands.filter(c=>c[0]==='arc').length,10);
    const goals=commands.filter(c=>c[0]==='strokeRect'&&Math.abs(c[3]/v.scale-2)<1e-9);
    assert.equal(goals.length,2);
    for(const [,x,y,r] of commands.filter(c=>c[0]==='arc')){
      assert(Number.isFinite(x)&&Number.isFinite(y)&&r>0);
    }
  }
}
const focus=[{x:-20,y:10},{x:-5,y:7}], original=JSON.stringify(focus);
assert(pitchViewport(1050,580,105,68,focus,'local').scale>pitchViewport(1050,580,105,68,focus,'full').scale);
assert.equal(JSON.stringify(focus),original);
console.log('Full-pitch bounds, markings, aspect ratio and local-view regression passed.');
