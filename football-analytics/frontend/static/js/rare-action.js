/* Descriptive diagnostic panels; no writes, model training or adaptive thresholds. */
(() => {
  const $=id=>document.getElementById('ra-'+id),f=(v,n=3)=>v==null?'—':Number(v).toFixed(n),pct=v=>f(v*100,2)+'%';
  const en=()=>window.currentLang?.()==='en',b=(zh,eng)=>en()?eng:zh;
  const names={frequency:'Training frequency',events:'E',events_visibility:'E+Q',events_geometry:'E+Q+G'};
  let data;
  function row(id,values){const tr=document.createElement('tr');values.forEach(v=>{const td=document.createElement('td');td.textContent=v;tr.append(td);});$(id).append(tr);}
  function render(){
    if(!data)return;['subtypes','priors-body','all','external-scores','folds','kpis','exports'].forEach(id=>$(id).replaceChildren());
    $('status').textContent=b(`${data.run_id} · 原结果不变 · 外部名单先冻结 · 默认模型未升级`,`${data.run_id} · Original results preserved · External fixtures locked first · Default unchanged`);
    const o=data.original,d=o.decisions.find(r=>r.arm==='events_geometry'&&r.mode==='original_argmax');
    for(const [label,value] of [[b('原留出少数类召回','Original held-out rare recall'),pct(d.rare_recall)],[b('标签规则不一致','Provider-label rule mismatches'),o.raw_checks_failed],[b('未参与设计的新比赛','Previously unused matches'),data.external.completed_matches+'/'+data.external.locked_matches]]){
      const el=document.createElement('div'),strong=document.createElement('strong'),span=document.createElement('span');strong.textContent=value;span.textContent=label;el.append(strong,span);$('kpis').append(el);
    }
    o.subtypes.forEach(r=>row('subtypes',[r.type,r.all_raw_actions_31_matches,r.represented,r.correct,pct(r.correct/r.represented),r.confusion.other_pass||0]));
    $('label-reading').textContent=b(`按UUID、事件类型、同人同回合及时间窗核对，规则不一致 ${o.raw_checks_failed} 条。射门和过人的漏判程度不同，不能用合并均值掩盖。`, `UUID, event type, actor, possession and lead-time checks found ${o.raw_checks_failed} rule mismatches. Shot and Dribble errors differ; the combined average hides this.`);
    for(const r of o.decisions){const mode=r.mode==='original_argmax'?b('原最大概率决策','Original argmax'):b('仅训练频率调整','Training-prior adjustment');
      row('all',[names[r.arm],mode,pct(r.rare_recall),pct(r.rare_precision),f(r.rare_auc),f(r.rare_average_precision)]);
      if(r.arm==='events_geometry')row('priors-body',[mode,pct(r.rare_recall),pct(r.rare_precision),pct(r.rare_false_positive_rate),r.predicted_rare_n]);
    }
    $('model-reading').textContent=b(`训练内召回 ${pct(o.training_mean.rare_recall)}，原留出召回 ${pct(d.rare_recall)}；留出 AUC ${f(d.rare_auc)}，AP ${f(d.rare_average_precision)}，类别频率参照 ${pct(d.rare_prevalence)}。有排序信息，不等于可靠识别。`, `Training recall ${pct(o.training_mean.rare_recall)}, held-out recall ${pct(d.rare_recall)}; held-out AUC ${f(d.rare_auc)}, AP ${f(d.rare_average_precision)}, prevalence baseline ${pct(d.rare_prevalence)}. Ranking information does not imply reliable identification.`);
    const c=data.external.comparison;
    $('external-reading').textContent=c?b(`新比赛中，局部几何相对仅事件的等比赛 log-loss 减少 ${f(c.difference,4)}；${c.positive_matches}/${c.matches}场为正，95%比赛配对区间 [${c.interval.map(v=>f(v,4)).join(', ')}]。`, `On new matches, geometry reduces equal-match log-loss versus events only by ${f(c.difference,4)}; positive in ${c.positive_matches}/${c.matches}, descriptive 95% paired-match interval [${c.interval.map(v=>f(v,4)).join(', ')}].`):b('没有可评分的新比赛。','No scorable new matches.');
    data.external.scores.forEach(r=>row('external-scores',[names[r.arm],f(r.log_loss,4),f(r.brier,4),f(r.macro_f1,4),pct(r.pooled.rare_recall),`${r.matches} / ${r.n}`]));
    const rare=data.external.scores.find(r=>r.arm==='events_geometry')?.pooled;
    $('external-warning').textContent=rare?b(`新比赛仍然失败的部分：射门／过人只识别 ${rare.confusion[2][2]}/${rare.rare_n}，召回 ${pct(rare.rare_recall)}。总体迁移收益没有解决少数类识别问题。`, `Retained external failure: only ${rare.confusion[2][2]}/${rare.rare_n} shots/dribbles identified, recall ${pct(rare.rare_recall)}. Overall transfer gains do not solve rare-action identification.`):'';
    for(const q of data.external.alignment){const a=data.external.folds.find(r=>r.match_id===q.match_id&&r.arm==='events'),g=data.external.folds.find(r=>r.match_id===q.match_id&&r.arm==='events_geometry');row('folds',[q.match_id,a?.n||0,f(a?.log_loss,4),f(g?.log_loss,4),a&&g?f(a.log_loss-g.log_loss,4):'—',q.quarantined?'quarantined':q.error||'UUID '+pct(q.uuid_join_rate)]);}
    for(const file of ['protocol.md','external_inventory.csv','label_audit.csv','decision_diagnostics.csv','external_evaluation.csv','external_alignment.csv','case_manifest.csv']){const a=document.createElement('a');a.href='/api/football/research/rare-actions/files/'+file;a.textContent=file;$('exports').append(a);}
  }
  fetch('/api/football/research/rare-actions').then(async r=>{if(!r.ok)throw Error('Research unavailable: '+r.status);data=await r.json();render();}).catch(e=>{$('status').textContent=e.message;});
  window.addEventListener('i18n:changed',render);
})();
