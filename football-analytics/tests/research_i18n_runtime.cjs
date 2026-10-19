/* Translation templates are presentation-only; no model inputs are changed. */
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
const root=path.resolve(__dirname,'..'),catalog={};
for(const file of ['content.json','research.json','research-replay.json','research-dynamic.json'])for(const [source,en] of Object.entries(JSON.parse(fs.readFileSync(path.join(root,'frontend/static/i18n',file),'utf8'))))catalog['literal.'+source]={'zh-CN':source,en};
let lang='en';const context={I18N_BOOTSTRAP:catalog,currentLang:()=>lang,addEventListener(){},MutationObserver:class{observe(){}disconnect(){}},document:{readyState:'loading',addEventListener(){}},Map,WeakMap,Set};context.window=context;
vm.createContext(context);vm.runInContext(fs.readFileSync(path.join(root,'frontend/static/js/content-i18n.js'),'utf8'),context);
const samples=[
 ['Metrica · C 对齐重拟合 · 探索性','Metrica · C: aligned refitting · Exploratory'],
 ['3/3 · 部分未通过','3/3 · Some cells failed'],
 ['1.05米 → 0.95米；缩小0.10米','1.05 m → 0.95 m; Closed by 0.10 m'],
 ['Away-27 (7.50米)，Away-20 (8.54米)','Away-27 (7.50 m), Away-20 (8.54 m)'],
 ['向前9.32米；远离中路2.70米','Forward 9.32 m; Away from centre 2.70 m'],
 ['Home-10（不同人，轨迹身份保持不变）','Home-10 (different player; tracked identity unchanged)'],
 ['供应商持球标签与当前近球几何不一致','Provider possession label conflicts with current near-ball geometry'],
 [' · 有限视角 · 本浏览器保存',' · Limited view · Saved in this browser'],
 ['已保存 0/120 条独立初评 · 90例 · 待复核，尚无主支持率结论','0/120 independent initial reviews saved · 90 cases · Pending review; no primary support-rate conclusion'],
 ['观测间隔 5.10 秒，中间运动未知。','Observation gap 5.10 s; intermediate motion unknown.'],
 ['保护比例的逐场留出结果','Per-match held-out protection-ratio results'],
 ['冻结结果 abc123 -0.0211%','冻结结果 abc123 -0.0211%'],
];
for(const [source,expected] of samples)assert.equal(context.uiText(source),expected,source);
lang='zh-CN';for(const [source] of samples)assert.equal(context.uiText(source),source);
console.log(JSON.stringify({templates:samples.length,roundtrip:true}));
