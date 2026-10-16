import assert from 'node:assert/strict';
import {displayFrame,continuity} from '../frontend/static/js/player-view-core.mjs';
const p={id:'a',x:1,y:2,position_source:'provider_detected'};
const a={timestamp:1,period:1,players:[p],ball:{x:1,y:2,z:1,position_source:'provider_detected'},control:{carrier_id:'a',status:'geometry_proxy'}};
const b=structuredClone(a);b.timestamp=1.1;b.players[0].x=2;b.ball.x=2;b.ball.z=2;
const raw=JSON.stringify(a);assert.equal(displayFrame(a,b,.5,.1,false),a);
assert.equal(displayFrame(a,b,.5,.1,true).players[0].x,1.5);assert.equal(displayFrame(a,b,.5,.1,true).ball.z,1);
assert.equal(JSON.stringify(a),raw);
for(const mutate of [q=>q.period=2,q=>q.timestamp=2,q=>q.players[0].id='b',q=>q.players[0].position_source='provider_reconstructed',q=>q.players[0].x=40]){
 const q=structuredClone(b);mutate(q);assert.equal(displayFrame(a,q,.5,.1,true).players[0].x,1);
}
const c=structuredClone(b);c.control.carrier_id='b';assert.equal(displayFrame(a,c,.5,.1,true).ball.x,1);
assert.equal(continuity(null,p,.1,.1),false);
console.log('Display interpolation provenance and native isolation passed');
