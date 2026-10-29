const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../frontend/static/js/pass-formula-reading.js'),'utf8');
const params={grouping:'local',group_radius_m:15,edge_length_m:20};
function setup(){
  const nodes=new Map(),make=()=>({dataset:{},textContent:'',hidden:false,disabled:false,setAttribute(k,v){this[k]=v;},click(){this.onclick?.();}});
  const buttons=['cut','paths'].map(c=>({...make(),dataset:{pfConcept:c}}));
  const document={documentElement:{lang:'zh-CN'},getElementById(id){if(!nodes.has(id))nodes.set(id,make());return nodes.get(id);},querySelectorAll(){return buttons;}};
  const mounted=[],window={PassingStructure:{tr:(a,b)=>document.documentElement.lang==='en'?b:a},ReadableMath:{mount(n,e){mounted.push(e);}}};
  vm.runInNewContext(source,{window,document,URLSearchParams,location:{search:''}});
  return {api:window.PassFormulaReading,$:id=>document.getElementById('pf-'+id),document,buttons,mounted};
}
function packet(overrides={}){
  const topology={pair:{source:'s',target:'t'},crossing_count:3,crosses_partition:false,edge_connectivity:2,edge_retained:true,alternative_exists:true,shortest_alternative_hops:2,bounded_path_count:1,paths:[{node_ids:['s','u','t'],hops:2,length_m:25}],...overrides};
  return {match_id:'synthetic',case_id:'test',version:'v1',source_sha256:'source',carrier_id:'s',comparisons:[{evidence:{comparison_id:'event',event_time:11,receiver_id:'t',outcome:'unknown'},networks:[15,20].map(l=>({parameters:{...params,edge_length_m:l},timestamp:10.96,frame_index:2,status:'ok',geometry_input_sha256:'geometry',snapshot:{nodes:[{},{}],opponents:[{}]},variants:{original:topology,'0.5':topology,'2':topology}}))}]};
}
test('same-frame archived values and six rule rows are read unchanged',()=>{
  const {api}=setup(),p=packet(),before=JSON.stringify(p),d=api.snapshot(p,'event',params,'2',2,0);
  assert.equal(d.same,true);assert.equal(d.topology.crossing_count,3);assert.equal(d.topology.edge_connectivity,2);
  assert.equal(d.path.length_m,25);assert.equal(d.rows.length,6);assert.equal(JSON.stringify(p),before);
});
test('fixed partition in same group is not presented as pair minimum cut',()=>{
  const {api,$}=setup();api.render(packet(),'event',params,'original',2,null,true);
  assert.match($('detail').textContent,/双方同组/);assert.match($('value').textContent,/3.*2条边/);
  assert.match($('animation').textContent,/没有绘制具体/);
});
test('zero disconnected and missing data remain different',()=>{
  const {api,$}=setup();api.render(packet({edge_connectivity:0,alternative_exists:false}),'event',params,'original',2,null,true);
  assert.match($('value').textContent,/0条边/);
  api.render(null,null,params,'original',2,null,true);
  assert.equal($('panel').dataset.inputHash,'');assert.match($('value').textContent,/不可计算/);assert.doesNotMatch($('value').textContent,/0条/);
});
test('empty groups and excluded direct edges do not become bridges',()=>{
  const {api,$,buttons}=setup();let p=packet({crossing_count:null,crosses_partition:null,edge_retained:false});
  const render=()=>api.render(p,'event',params,'2',2,null,true);api.init(render);render();assert.match($('detail').textContent,/一组为空/);
  buttons[1].click();assert.match($('detail').textContent,/不能把它判为桥/);assert.match($('detail').textContent,/不自动推荐/);
});
test('long bypass and empty short-path list do not mean disconnected',()=>{
  const {api,$,buttons}=setup(),p=packet({paths:[],bounded_path_count:0,shortest_alternative_hops:4});
  api.init(()=>api.render(p,'event',params,'original',2,null,true));buttons[1].click();
  assert.match($('value').textContent,/仍可达.*4步.*0条/);assert.match($('proof').textContent,/不能证明全图不可达/);
});
test('moving replay preserves pre-pass readings and warns paths hidden',()=>{
  const {api,$}=setup(),p=packet();api.render(p,'event',params,'original',3,0,true);
  assert.equal($('panel').dataset.sameFrame,'false');assert.match($('clock').textContent,/10.96.*另一时刻/);
  assert.equal(api.snapshot(p,'event',params,'original',3,0).path.length_m,25);
});
test('concept/language switching does not change evidence and jump reuses old control',()=>{
  const {api,$,buttons,document}=setup(),p=packet(),before=JSON.stringify(p);let jumps=0;
  document.getElementById('pc-before').onclick=()=>jumps++;
  api.init(()=>api.render(p,'event',params,'original',2,0,true));buttons[1].click();$('jump').click();
  document.documentElement.lang='en';buttons[0].click();assert.match($('limits').textContent,/reachability is not pass feasibility/);
  assert.equal(jumps,1);assert.equal(JSON.stringify(p),before);api.reset();assert.equal($('panel').hidden,true);assert.equal($('panel').dataset.inputHash,'');
});
test('four bilingual expressions render as strict MathML',()=>{
  const katex=require('../frontend/static/vendor/katex/0.16.22/katex.min.js'),{api}=setup();
  for(const entries of Object.values(api.definitions))for(const [tex,zh,en]of entries){assert.ok(zh.length>30&&en.length>30);assert.match(katex.renderToString(tex,{output:'mathml',throwOnError:true,strict:'error',trust:false}),/<math/);}
});
test('known actual outcome never changes structural snapshot',()=>{
  const {api}=setup(),p=packet(),before=api.snapshot(p,'event',params,'original',2,null);p.comparisons[0].evidence.outcome='failed';p.future_frames=[{timestamp:99}];
  const after=api.snapshot(p,'event',params,'original',2,null);
  assert.deepEqual(after.topology,before.topology);assert.equal(after.network.geometry_input_sha256,'geometry');
});
