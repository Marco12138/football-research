const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const path=require('node:path');

function setup(){
  const nodes=new Map(),element=()=>({dataset:{},hidden:false,children:[],textContent:'',value:'',
    setAttribute(k,v){this[k]=v;},replaceChildren(...items){this.children=items;}});
  const buttons=[15,20].map(r=>Object.assign(element(),{dataset:{rnRadius:String(r)}}));
  const document={documentElement:{lang:'zh-CN'},getElementById(id){if(!nodes.has(id))nodes.set(id,element());return nodes.get(id);},
    querySelectorAll(){return buttons;},createElement:element};
  const window={PassingStructure:{tr:(zh,en)=>document.documentElement.lang==='en'?en:zh}};
  const context={document,window,Option:class{constructor(text,value){this.text=text;this.value=value;}},
    fetch(){throw Error('Renderer must not submit requests or reviews');}};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../frontend/static/js/reception-network.js'),'utf8'),context);
  return {N:window.ReceptionNetwork,document,buttons,nodes};
}
function row(){
  const people=[{id:'A1',x:10,y:10,hop:0},{id:'A2',x:20,y:10,hop:1},{id:'A3',x:29,y:10,hop:2}];
  const edge={id:'A1|A2',source:'A1',target:'A2',distance_m:10,start:[10,10],end:[20,10],is_bridge:true,cut_off_ids:['A2','A3']};
  const a={status:'ok',nodes:people,edges:[edge],direct_ids:['A2'],second_ids:['A3'],bridge_count:1,full_node_count:3,outside_two_hops_count:0};
  return {status:'ok',timestamp:10,carrier_id:'A1',presser_id:'D1',quality:{observed_subgraph_only:true},local_status:'ok',nodes:people,
    ball_lanes:[{receiver_id:'A2',nearest_opponent:{defender_id:'D1',distance_m:.5,region:'start_endpoint'}}],
    networks:{15:a,20:{...a,edges:[{...edge,is_bridge:false,cut_off_ids:[]}],direct_ids:['A2','A3'],second_ids:[],bridge_count:0}}};
}
test('radius changes preserve selected connection and frame, never mutate server data',()=>{
  const {N,buttons,document}=setup(),r=row(),before=JSON.stringify(r);let paints=0;
  N.init(()=>{paints++;N.render(r,true,'A3');});N.render(r,true,'A3');
  assert.equal(N.radius,15);assert.equal(N.selected,'A1|A2');buttons[1].onclick();
  assert.equal(N.radius,20);assert.equal(N.selected,'A1|A2');assert.equal(paints,1);
  assert.match(document.getElementById('rn-context').textContent,/10.00 s/);
  assert.match(document.getElementById('rn-cut').textContent,/不是桥/);assert.equal(JSON.stringify(r),before);
});
test('case reset clears radius, selection and visible panel',()=>{
  const {N,buttons,document}=setup();N.init(()=>{});N.render(row(),true);buttons[1].onclick();N.reset();
  assert.equal(N.radius,15);assert.equal(N.selected,null);assert.equal(document.getElementById('rn-panel').hidden,true);
});
test('endpoint and incomplete coverage wording survive bilingual rendering',()=>{
  const {N,document}=setup();N.render(row(),true);
  assert.match(document.getElementById('rn-region').textContent,/不是内部垂足/);
  assert.match(document.getElementById('rn-quality').textContent,/观测子图/);
  document.documentElement.lang='en';N.render(row(),true);
  assert.match(document.getElementById('rn-region').textContent,/not an interior/);
});
test('unavailable frames clear old choices instead of reusing stale geometry',()=>{
  const {N,document}=setup();N.render(row(),true);N.render({status:'time_gap',networks:{},timestamp:11,carrier_id:'A1'},true);
  assert.equal(document.getElementById('rn-edge').children.length,0);
  assert.equal(document.getElementById('rn-edge').disabled,true);
  assert.match(document.getElementById('rn-status').textContent,/time_gap/);
});
test('camera bounds are independent of radius selection',()=>{
  const {N,buttons}=setup(),r=row();N.init(()=>{});const before=JSON.stringify(N.bounds(r));buttons[1].onclick();
  assert.equal(JSON.stringify(N.bounds(r)),before);assert.equal(N.bounds(null),null);
});
