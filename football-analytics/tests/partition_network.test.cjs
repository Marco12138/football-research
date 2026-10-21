/* Rendering contracts only; the test DOM never sends an opinion or network request. */
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
function setup(){
  const nodes=new Map(),element=()=>({dataset:{},hidden:false,checked:false,children:[],textContent:'',value:'',setAttribute(k,v){this[k]=v;},replaceChildren(...x){this.children=x;},addEventListener(){}});
  const buttons=['original','0.5','2'].map(v=>Object.assign(element(),{dataset:{pnVariant:v}}));
  const document={documentElement:{lang:'zh-CN'},getElementById(id){if(!nodes.has(id))nodes.set(id,element());return nodes.get(id);},querySelectorAll(){return buttons;}};
  const window={PassingStructure:{tr:(zh,en)=>document.documentElement.lang==='en'?en:zh}};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../frontend/static/js/partition-network.js'),'utf8'),{window,document,Option:class{constructor(text,value){this.text=text;this.value=value;}},fetch(){throw Error('No requests allowed in renderer');}});
  const P=window.PartitionNetwork;P.reset();return {P,document,buttons,$:id=>document.getElementById('pn-'+id)};
}
function row(){
  const e={id:'A|B',source:'A',target:'B',start:[10,10],end:[30,10],distance_m:20,crosses_partition:true,assessment_status:'observed_geometry_only',nearest_opponent:{defender_id:'D',distance_m:1,region:'interior'},nearest_interior:{defender_id:'D',distance_m:1}};
  const a={cut_size:1,excluded_ids:[],retained_crossing_ids:['A|B'],excluded_crossing_ids:[],bridge_ids:['A|B'],root_reachable_ids:['B'],lost_reachable_ids:[]};
  return {status:'ok',timestamp:10,carrier_id:'A',team:'Home',parameters:{grouping:'local',group_radius_m:15,edge_length_m:20},local_status:'ok',direction_source:'synthetic',graph:{nodes:[{id:'A',x:10,y:10,team:'Home',group:'A'},{id:'B',x:30,y:10,team:'Home',group:'B'}],opponents:[],centre:[10,10],edges:[e],group_a_ids:['A'],group_b_ids:['B'],variants:{original:a,'0.5':a,'2':{...a,cut_size:0,excluded_ids:['A|B'],retained_crossing_ids:[],excluded_crossing_ids:['A|B'],bridge_ids:[],root_reachable_ids:[],lost_reachable_ids:['B']}}}};
}
test('rule switch preserves timestamp, graph and selected edge; no refetch',()=>{
  const {P,buttons,$}=setup(),r=row(),before=JSON.stringify(r);let reloads=0;
  P.init(()=>P.render(r,true),()=>reloads++);P.render(r,true);const selected=P.selected,bounds=JSON.stringify(P.bounds(r));buttons[2].onclick();
  assert.equal(P.selected,selected);assert.equal(P.variant,'2');assert.equal(reloads,0);assert.equal(JSON.stringify(r),before);assert.equal(JSON.stringify(P.bounds(r)),bounds);
  assert.match($('summary').textContent,/保留 0.*排除 1/);assert.match($('context').textContent,/10.00/);
});
test('grouping and edge length stay independent and reset on case change',()=>{
  const {P,$}=setup();let reloads=0;P.init(()=>{},()=>reloads++);$('grouping').value='goal';$('grouping').onchange();
  assert.equal(P.parameters().group_radius_m,40);assert.equal(P.parameters().edge_length_m,20);assert.equal(reloads,1);
  $('length').value='15';$('length').onchange();assert.equal(P.parameters().group_radius_m,40);assert.equal(reloads,2);
  P.reset();assert.equal(P.parameters().grouping,'local');assert.equal(P.parameters().group_radius_m,15);assert.equal(P.variant,'original');assert.equal(P.selected,null);
});
test('unavailable and empty-group states do not reuse old conclusions',()=>{
  const {P,$}=setup();P.render(row(),true);P.render({status:'time_gap',timestamp:11,carrier_id:'A',parameters:{}},true);
  assert.equal($('edge').children.length,0);assert.equal($('edge').disabled,true);assert.match($('warning').textContent,/time_gap/);
  const r=row();r.graph.variants.original.cut_size=null;P.render(r,true);assert.match($('summary').textContent,/一组为空/);
});
test('English readings retain endpoint caveats and cutoff identities',()=>{
  const {P,$,document,buttons}=setup(),r=row();document.documentElement.lang='en';P.init(()=>P.render(r,true),()=>{});P.render(r,true);buttons[2].onclick();
  assert.match($('warning').textContent,/not a minimum cut/);assert.match($('edge-note').textContent,/endpoint pressure does not trigger/);assert.match($('reachable').textContent,/lost vs original: B/);
});
