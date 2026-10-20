/* Read-only source gates: availability is never a style result. */
(()=>{'use strict';
 const root=document.getElementById('sr-content'),api='/api/football/research/team-style/source-readiness';
 const el=(tag,text)=>{const node=document.createElement(tag);if(text!=null)node.textContent=text;return node;};
 let data,error;
 function render(){
  const en=window.currentLang?.()==='en',lang=en?'en':'zh',t=(zh,english)=>en?english:zh;
  document.getElementById('sr-nav').textContent=t('近四季数据准入','Recent-season data readiness');
  root.replaceChildren();
  if(!data){root.append(el('p',error?t('来源清点暂不可用，请稍后重试。','Source audit unavailable. Please retry later.'):t('正在核对来源清点…','Checking source audit…')));return;}
  root.removeAttribute('role');
  root.append(el('h2',t('第二个完整联赛赛季：还缺什么？','A second complete league season: what is missing?')),
   el('p',t('最近四个完整赛季：2022/23、2023/24、2024/25、2025/26。2022/23开季略早于滚动四年边界；未截取赛季，也未纳入尚未结束的2026/27。','Four latest completed seasons: 2022/23, 2023/24, 2024/25, 2025/26. The first starts slightly before the rolling four-year boundary; no season is truncated and incomplete 2026/27 is excluded.')));
  const status=el('p',t('来源清点完成；跨赛季验证仍阻断。现有单队历史比较不构成勒沃库森独有风格的证据。','Source audit complete; cross-season validation remains blocked. The existing team-only historical comparison does not establish a distinctive Leverkusen style.'));status.id='sr-status';status.className='sr-status';root.append(status);
  const counts=el('div');counts.className='sr-counts';
  for(const [n,label]of [[data.existing_full_event_seasons,t('已有完整事件赛季','existing complete event season')],[data.new_event_seasons_admitted,t('新增准入赛季','new admitted seasons')],[data.external_ratings_admitted,t('准入外部评级','admitted external ratings')]]){const p=el('span');p.append(el('strong',n),document.createTextNode(label));counts.append(p);}root.append(counts);
  root.append(el('p',t('最具体的获取线索：IMPECT官方客户接口列有2022/23德甲，但完整覆盖、数据授权及与现有V3版本的可比性仍待确认。我们没有调用受限接口，也没有购买数据。','Most concrete acquisition lead: IMPECT’s official customer API lists 2022/23 Bundesliga. Full coverage, data rights and compatibility with the existing V3 baseline remain unverified. No restricted API call or purchase was made.')));
  for(const category of ['events','rating','other']){
   root.append(el('h3',category==='events'?t('逐事件赛季','Event seasons'):category==='rating'?t('赛前实力评级','Prematch ratings'):t('可核对赛程，不可替代事件','Results sources, not event substitutes')));
   for(const source of data.sources.filter(s=>category==='other'?!['events','rating'].includes(s.kind):s.kind===category)){
    const season=source.season.startsWith('through ')?t('更新截至 ','through ')+source.season.slice(8):source.season==='unverified'?t('未核实','unverified'):source.season==='recent seasons'?t('近期赛季','recent seasons'):source.season;
    const details=el('details');details.dataset.source=source.id;details.append(el('summary',`${source.name} · ${season}`));
    const list=el('dl');for(const [key,title]of [['coverage',t('覆盖','Coverage')],['rights',t('授权','Rights')],['time',t('时间／口径','Time / definition')]])list.append(el('dt',title),el('dd',source[key][lang]));
    const a=el('a',t('核对官方来源','Inspect official source'));a.href=source.url;a.target='_blank';a.rel='noopener';details.append(list,a);root.append(details);
   }
  }
  const criteria=el('details');criteria.id='sr-criteria';criteria.append(el('summary',t('取得数据后，怎样才可启动验证？','What is required before validation can start?')),
   el('p',t('覆盖：18队、306个唯一比赛、每队34场，且事件文件实际完整。授权：研究与公开衍生展示均有依据。口径：两季同定义；V3与V5须匹配导出或两季统一重算。','Coverage: 18 teams, 306 unique fixtures, 34 games per team and complete usable event files. Rights: documented research and public-derivative use. Definitions: matched exports or both seasons recomputed under one version; do not splice V3 and V5.')),
   el('p','t_input ≤ t_available < t_kickoff'),
   el('p',t('评级必须在开赛前已可得，输入截止时间也在此前；时区和回修语义须明确。仅有日期时不能假定当天评级可用。赛季末积分不能用于赛前控制；历史积分代理不冒充外部评级。','Ratings and their input cutoff must precede kickoff, with known timezone and revision semantics. A date alone cannot prove same-day availability. Final-season points cannot control prematch ability; historical points proxies are not external ratings.')),
   el('p',t('统计验证方案尚未冻结生效。数据准入后、查看新季指标差异前，再冻结同档规则、共同支持、权重、主指标和区间方法；保留全部失败与反例。','The statistical validation protocol is not active or frozen. After admission and before inspecting new-season differences, freeze peer rules, common support, weights, primary metrics and interval methods; retain all failures and counterexamples.')));root.append(criteria);
  const links=el('div');links.className='entry-actions';for(const [name,title]of [[en?'report.en.md':'report.md',t('审计报告 · Markdown','Audit report · Markdown')],['admission.csv',t('准入缺口 CSV','Admission gaps CSV')],['coverage.csv',t('赛程覆盖 CSV','Calendar coverage CSV')],['failures.csv',t('失败记录 CSV','Failed checks CSV')],['protocol.md',t('准入规则与阻断草案','Admission rules & blocked draft (Chinese original)')],['source_receipts.json',t('来源与哈希 JSON','Sources & hashes JSON')]]){const a=el('a',title);a.href=api+'/files/'+name;links.append(a);}root.append(links);
  root.append(el('p',t('本次只核验列明的官方来源；未找到可准入数据不等于全球不存在。旧结果、历史片段和反例保持不变。','This audit covers the listed official sources, not every possible dataset. No admitted source does not mean no data exist. Legacy results, clips and counterexamples are unchanged.')),el('p',data.run_id+' · '+data.checked_at.slice(0,10)));
 }
 render();fetch(api).then(async response=>{if(!response.ok)throw Error(String(response.status));return response.json();}).then(value=>{data=value;render();}).catch(()=>{error=true;render();});addEventListener('i18n:changed',render);
})();
