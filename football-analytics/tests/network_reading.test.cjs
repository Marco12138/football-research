const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const path=require('node:path');

function setup(){
  const elements=new Map(),make=()=>({hidden:false,dataset:{},textContent:'',href:'',setAttribute(k,v){this[k]=v;}});
  const buttons=['network','bridge','lane'].map(c=>Object.assign(make(),{dataset:{nrConcept:c}}));
  const document={documentElement:{lang:'zh-CN'},getElementById(id){if(!elements.has(id))elements.set(id,make());return elements.get(id);},querySelectorAll(){return buttons;}};
  const window={PassingStructure:{tr:(zh,en)=>document.documentElement.lang==='en'?en:zh},ReadableMath:{mount(node,entry){node.entry=entry;}}};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../frontend/static/js/network-reading.js'),'utf8'),{document,window,location:{search:''},URLSearchParams});
  return {N:window.NetworkReading,document,buttons,get:id=>document.getElementById('nr-'+id)};
}
function row(){
  const near={defender_id:'D',distance_m:.7,region:'start_endpoint',closest_point:[10,10]};
  const edge={id:'A|B',source:'A',target:'B',start:[10,10],end:[22,10],distance_m:12,is_bridge:true,nearest_opponent:{...near,distance_m:1.2}};
  const g={status:'ok',full_node_count:3,nodes:[],edges:[edge],direct_ids:['B'],second_ids:['C'],bridge_scopes:{local_bridge_ids:['A|B'],bypass_routes:[]}};
  return {status:'ok',frame_index:4,timestamp:15.04,carrier_id:'A',team:'home',input_sha256:'test',version:'v1',nodes:[{id:'D',team:'away'}],
    ball_lanes:[{receiver_id:'B',start:[10.5,10],end:[22,10],nearest_opponent:near}],networks:{15:g,20:{...g,edges:[{...edge,is_bridge:false}]}}};
}
const context={match_id:'synthetic',case_id:'test',period:1};

test('uses server same-frame graph, preserves inputs and distinguishes line endpoints',()=>{
  const {N}=setup(),r=row(),before=JSON.stringify(r),s=N.snapshot(r,'reception','A|B',15);
  assert.equal(s.limit,15);assert.equal(s.fullBridge,true);assert.equal(s.source,'ball');assert.equal(s.near.distance_m,.7);
  assert.equal(s.edge.distance_m,12);assert.equal(s.edge.nearest_opponent.distance_m,1.2);
  assert.equal(JSON.stringify(r),before);
});
test('same selected edge changes bridge with radius, not timestamp',()=>{
  const {N}=setup(),r=row();const a=N.snapshot(r,'reception','A|B',15),b=N.snapshot(r,'reception','A|B',20);
  assert.equal(a.fullBridge,true);assert.equal(b.fullBridge,false);assert.equal(a.row.timestamp,b.row.timestamp);
});
test('local-only bridge does not become a full bridge',()=>{
  const {N}=setup(),r=row();r.networks[20].bridge_scopes={local_bridge_ids:['A|B'],bypass_routes:[{edge_id:'A|B',node_ids:['A','X','B']}]};
  const s=N.snapshot(r,'reception','A|B',20);assert.equal(s.fullBridge,false);assert.equal(s.localBridge,true);assert.equal(s.bypass.node_ids[1],'X');
});
test('missing ball eligibility never substitutes a teammate-centre distance',()=>{
  const {N}=setup(),r=row();r.ball_lanes=[];const s=N.snapshot(r,'reception','A|B',15);
  assert.equal(s.near,null);assert.equal(s.start,undefined);assert.equal(s.fullBridge,true);
});
test('excluded edge is not reported as a non-bridge and partition scope stays distinct',()=>{
  const {N}=setup(),r=row();r.parameters={edge_length_m:20,group_radius_m:15};r.graph={nodes:[{}],opponents:[],edges:r.networks[15].edges,variants:{'2':{excluded_ids:['A|B'],bridge_ids:[]}}};
  const s=N.snapshot(r,'partition','A|B',15,'2');assert.equal(s.fullBridge,null);assert.equal(s.retained,false);assert.equal(s.localBridge,null);assert.equal(s.limit,20);
});
test('failed frame clears live value rather than retaining old readings',()=>{
  const {N,get}=setup();N.render(row(),'reception','A|B',15,'original',context);
  N.render({status:'time_gap',timestamp:16,frame_index:5},'reception','A|B',15,'original',context);
  assert.equal(get('value').textContent,'—');assert.equal(get('panel').dataset.frame,5);assert.equal(get('panel').dataset.inputHash,'');
  assert.match(get('source').textContent,/不沿用上一帧/);
  N.render(undefined,'reception','A|B',15,'original',{...context,period:undefined});
  assert.match(get('context').textContent,/半场未知/);assert.doesNotMatch(get('context').textContent,/undefined/);
});
test('concept and language switches keep frame and preserve explicit limits',()=>{
  const {N,buttons,document,get}=setup(),r=row();N.init(()=>N.render(r,'reception','A|B',15,'original',context));
  buttons[2].onclick();assert.match(get('value').textContent,/起点端邻近/);assert.equal(get('panel').dataset.frame,4);
  document.documentElement.lang='en';N.render(r,'reception','A|B',15,'original',context);
  assert.match(get('value').textContent,/start-end proximity/);assert.match(get('limits').textContent,/not a block/);assert.match(get('source').textContent,/unknown/);
  assert.match(get('guide').href,/lang=en/);assert.equal(get('panel').dataset.frame,4);
});
test('reset and old replay mode hide explanation',()=>{
  const {N,get}=setup();N.render(row(),'reception','A|B',15,'original',context);N.reset();assert.equal(get('panel').hidden,true);
  N.render(row(),'off','A|B',15,'original',context);assert.equal(get('panel').hidden,true);
});
test('all three definitions have bilingual readings and valid standard mathematics',()=>{
  const {N}=setup(),katex=require('../frontend/static/vendor/katex/0.16.22/katex.min.js');
  assert.equal(Object.keys(N.definitions).length,3);
  for(const entry of Object.values(N.definitions)){
    assert.match(entry[1],/[\u4e00-\u9fff]/);assert.doesNotMatch(entry[2],/[\u4e00-\u9fff]/);
    assert.match(katex.renderToString(entry[0],{output:'mathml',strict:'error',throwOnError:true,trust:false}),/<math/);
  }
});
test('future outcomes are not inputs to the display snapshot',()=>{
  const {N}=setup(),r=row(),a=N.snapshot(r,'reception','A|B',15);r.future={receiver:'X',success:true};
  const b=N.snapshot(r,'reception','A|B',15);assert.equal(a.fullBridge,b.fullBridge);assert.deepEqual(a.near,b.near);assert.deepEqual(a.alternatives,b.alternatives);
});
