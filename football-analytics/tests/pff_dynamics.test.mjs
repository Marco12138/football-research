import assert from 'node:assert/strict';
import {DynamicStructure} from '../frontend/static/js/pff-dynamics.mjs';

class Element {
  constructor(){this.children=[];this.textContent='';this.classList={toggle(){}};}
  replaceChildren(){this.children=[];}
  append(...items){this.children.push(...items);}
  get childElementCount(){return this.children.length;}
}
const nodes=new Map();
globalThis.document={getElementById(id){if(!nodes.has(id))nodes.set(id,new Element());return nodes.get(id);},createElement(){return new Element();}};
globalThis.window={};
const change={status:'ok',added:[],removed:[],became_bridge:[],ceased_bridge:[]};
const graph={edges:[],bridge_ids:[],direct_count:1,second_count:0};
const frames=Array.from({length:3},(_,i)=>({frame_index:i,native_frame:i,time:i,reference_index:0,elapsed_seconds:i,
  comparison_status:i?'ok':'reference_only',graphs:{15:graph,20:graph},radius_comparison:change,
  movements:[],membership_changes:[],temporal:{15:{common_change:change,edge_readings:i===2?[{edge_id:'a|b',before_m:15.1,after_m:14.9,cause:'distance_threshold_crossing'}]:[]},
    20:{common_change:change,edge_readings:i===1?[{edge_id:'a|b',before_m:20.1,after_m:19.9,cause:'distance_threshold_crossing'}]:[]}}}));
let target=null;
const ui=new DynamicStructure((cn,en)=>en,i=>target=i);
ui.set({frames,version:'test'});
const replay={case:{case_id:'synthetic'},parameters:{radius_m:15,layer:'raw'},frames:frames.map(f=>({...f,players:[]}))};
ui.render(replay,2);
nodes.get('pff-dynamic-jumps').children.find(b=>b.textContent==='First radius crossing').onclick();
assert.equal(target,2);
replay.parameters.radius_m=20;ui.render(replay,2);
nodes.get('pff-dynamic-jumps').children.find(b=>b.textContent==='First radius crossing').onclick();
assert.equal(target,1);
assert.equal(window.pffDynamicState.index,2);
assert.equal(window.pffDynamicState.reviewStatus,'pending');
ui.set(null);ui.render(replay,0);
assert.equal(nodes.get('pff-dynamic-jumps').children.length,0);
assert.match(nodes.get('pff-dynamic-status').textContent,/unavailable/);
console.log('Dynamic UI native index, radius-specific navigation and unavailable reset passed');
