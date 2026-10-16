import assert from 'node:assert/strict';
import {gaitDistances,runningPose,PRESENTATION} from '../frontend/static/js/player-presentation-core.mjs';

const frame=(timestamp,x=0,source='detected',period=1)=>({timestamp,period,players:[{id:'one',x,y:0,position_source:source}]});
const frames=[frame(0),frame(.1,.3),frame(.2,.6),frame(.3,.9)];
const original=JSON.stringify(frames),series=gaitDistances(frames,.1);
assert.equal(JSON.stringify(frames),original);
assert.ok(Math.abs(series[2].one.distance-.6)<1e-12);
const changed=[...frames.slice(0,3),frame(.3,19)];
assert.deepEqual(gaitDistances(changed,.1).slice(0,3),series.slice(0,3));
for(const bad of [frame(.1,20),frame(0,.2),frame(-1,.2),frame(2,.2),frame(.1,.3,'provider_reconstructed'),frame(.1,.3,'detected',2),frame(.1,NaN)]){
  const entry=gaitDistances([frames[0],bad],.1)[1].one;assert.equal(entry.continuous,false);assert.equal(entry.distance,0);
}
assert.equal(gaitDistances([frames[0],{timestamp:.1,period:1,players:[]},frame(.2,.3)],.1)[2].one.continuous,false);
const headings=gaitDistances([{...frame(0),motion:{one:[1,0]}},{...frame(.1,.1),motion:{one:[0,0]}},{...frame(.2,.1),motion:{one:[0,2]}}],.1);
assert.equal(headings[1].one.heading,Math.PI/2);assert.equal(headings[2].one.heading,0);
assert.equal(gaitDistances([{...frame(.1,.1),motion:{one:[0,0]}}],.1)[0].one.heading,null);
for(const [speed,continuous] of [[0,true],[.1,true],[5,false],[NaN,true]]){
  assert.equal(runningPose(speed,2,continuous).active,false);
  assert.deepEqual(runningPose(speed,2,continuous),runningPose(0,0,false));
}
const pose=runningPose(5,.7,true);assert.equal(pose.active,true);assert.notEqual(pose.legs[0].hip,pose.legs[1].hip);
assert.ok(pose.arms[0].elbow<0);assert.ok(pose.legs.some(p=>p.knee>.2));
assert.equal('root' in pose,false);assert.equal(PRESENTATION.eyeHeight,1.7);
assert.deepEqual(runningPose(5,.7,true),pose);
console.log('Presentation gait: causal, deterministic, discontinuity-safe, no root motion.');
