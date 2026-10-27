import assert from 'node:assert/strict';
import {PassAudit} from '../frontend/static/js/pff-pass-audit.mjs';
class Element{constructor(){this.children=[];this.textContent='';this.classList={toggle(){}};}replaceChildren(){this.children=[];}append(...x){this.children.push(...x);}}
const nodes=new Map();globalThis.document={getElementById(id){if(!nodes.has(id))nodes.set(id,new Element());return nodes.get(id);},createElement(){return new Element();}};globalThis.window={};
let target=null;const ui=new PassAudit((cn,en)=>en,i=>target=i);
const replay={case:{case_id:'one'},parameters:{radius_m:15}};
ui.set({status:'ok',pre_frame_index:2,pre_native_frame:44,pre_time:1,event_gap_seconds:.01,actor_name:'A',receiver_name:'B',players:[],variants:{},version:'test'});
ui.render(replay,0);assert.match(nodes.get('pff-pass-summary').children[1].textContent,/Different/);
nodes.get('pff-pass-jump').onclick();assert.equal(target,2);
ui.draw({}, {}, 1); // No pre-frame overlay outside the explicit event comparison frame.
ui.set(null);ui.render(replay,0);assert.equal(nodes.get('pff-pass-jump').disabled,true);
assert.equal(window.pffPassAuditState.reviewStatus,'pending');assert.equal(window.pffPassAuditState.preIndex,undefined);
console.log('Pass audit frame, reset and pending-only state passed');
