/* Read-only comparison UI: no local or public human opinions are submitted. */
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
function setup(){
  const elements=new Map(),make=()=>({dataset:{},hidden:false,disabled:false,value:'',textContent:'',children:[],setAttribute(k,v){this[k]=v;},append(x){this.children.push(x);},replaceChildren(...c){this.children=c;if(c[0]&&'value'in c[0])this.value=c[0].value;}});
  const document={documentElement:{lang:'zh-CN'},getElementById(id){if(!elements.has(id))elements.set(id,make());return elements.get(id);},createElement:make};
  const requests=[],window={PassingStructure:{tr:(zh,en)=>document.documentElement.lang==='en'?en:zh}};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../frontend/static/js/pass-network.js'),'utf8'),{window,document,Option:class{constructor(text,value){this.text=text;this.value=value;}},fetch(url){return new Promise(resolve=>requests.push({url,resolve}));}});
  const Q=window.PassNetwork;Q.init(()=>{});Q.reset();return {Q,$:id=>document.getElementById('pc-'+id),requests,document};
}
const params={grouping:'local',group_radius_m:15,edge_length_m:20};
function data(id='case'){
  const variant={status:'retained',is_bridge:true,crosses_partition:false,crossing_count:1,edge_connectivity:1,paths:[],bounded_path_count:0,alternative_exists:false,shortest_alternative_hops:null,pair:{id:'a|b',source:'a',target:'b',distance_m:10}};
  return {case_id:id,match_id:'synthetic',carrier_id:'a',version:'test',comparisons:[{evidence:{comparison_id:'event',event_time:11,receiver_id:'b',outcome:'unknown'},networks:[{parameters:params,frame_index:2,timestamp:10.96,variants:{original:variant,'0.5':variant,'2':variant}}]}]};
}
test('loading clicks are disabled and guarded; no early jump',async()=>{
  const {Q,$,requests}=setup();let jumps=[];
  Q.init(()=>{});const pending=Q.load({run:'r',caseId:'case',receipt:'receipt',frames:[{timestamp:10},{timestamp:11}],jump:(...args)=>jumps.push(args)});
  assert.equal($('before').disabled,true);$('before').onclick();assert.equal(jumps.length,0);
  requests[0].resolve({ok:true,json:async()=>data()});await pending;Q.render(0,true,params,'original');
  $('before').onclick();assert.equal(jumps[0][0],2);assert.equal(jumps[0][1],'a|b');
  assert.match($('clock').textContent,/其他时刻/);Q.render(2,true,params,'original');assert.match($('clock').textContent,/同帧/);
  assert.equal(requests.length,1);assert.match(requests[0].url,/pass-network\?/);
});
test('case change clears state and discards a late old response',async()=>{
  const {Q,$,requests}=setup();const context=id=>({run:'r',caseId:id,receipt:'r',frames:[],jump(){}});
  const first=Q.load(context('first'));const second=Q.load(context('second'));
  requests[1].resolve({ok:true,json:async()=>data('second')});await second;
  requests[0].resolve({ok:true,json:async()=>data('first')});await first;
  assert.equal(Q.selected(params).frame_index,2);Q.reset();assert.equal(Q.selected(params),undefined);assert.equal($('panel').hidden,true);assert.equal($('event').children.length,0);
});
test('rule changes preserve the evidence frame and show English boundaries',async()=>{
  const {Q,$,requests,document}=setup();const pending=Q.load({run:'r',caseId:'case',receipt:'r',frames:[],jump(){}});
  requests[0].resolve({ok:true,json:async()=>data()});await pending;document.documentElement.lang='en';
  Q.render(2,true,params,'original');Q.render(2,true,params,'2');
  assert.match($('clock').textContent,/10.96 s.*share this frame/);assert.match($('review').textContent,/neither fills nor saves/);assert.equal(requests.length,1);
});
