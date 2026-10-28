/* Audited display transcriptions only. Never parsed as model inputs or applied to reports. */
(() => {
 'use strict';
 const R=String.raw;
 const chapters={
 'clock-audit':[
  [R`\delta=t_{\mathrm{native}}(p,f)-t_{\mathrm{event}}\quad[\mathrm{s}]`,'时间差＝同半场、同帧编号的追踪时间－事件时间，单位为秒。','Time difference = tracking time for the same period and frame minus event time, in seconds.'],
  [R`I=\mathbf1\{|\delta|\le\varepsilon\}`,'只有帧编号唯一，且时间差的绝对值不超过容差，才记为时钟匹配。','Count a clock match only for a unique frame key and an absolute time difference within tolerance.']],
 'strong-baseline':[
  [R`\hat{\mathbf x}_K(t+h)=\mathbf x(t)+h\mathbf v(t)+\beta_vh\mathbf v(t)+\frac{\beta_a h^2}{2}\mathbf a_{\mathrm{past}}(t)+\mathbf b`,'基线预测＝当前位置＋惯性位移＋速度修正＋历史加速度修正＋截距。参数来自训练比赛，分组和回退口径见下方说明。','Baseline prediction = current position + inertial displacement + velocity correction + past-acceleration correction + intercept. Parameters come from training matches; grouping and fallbacks are specified below.'],
  [R`\mathbf e_K=\mathbf x_{\mathrm{true}}(t+h)-\hat{\mathbf x}_K(t+h),\qquad\hat{\mathbf x}_{\mathrm{full}}=\hat{\mathbf x}_K+\sum_k\theta_k h\mathbf F_k(t)`,'交互模型在强基线之上累加各作用项的修正；这里拟合的残差为真实位置减基线预测。','The interaction model adds weighted component corrections to the strong baseline. Here the fitted residual is truth minus baseline prediction.']],
 'directional-errors':[
  [R`\mathbf e=\hat{\mathbf x}-\mathbf x_{\mathrm{true}},\qquad\mathrm{MSE}_{2D}=\frac1N\sum_i(e_{ix}^2+e_{iy}^2)=\mathrm{MSE}_x+\mathrm{MSE}_y\quad[\mathrm{m}^2]`,'每例先计算预测减真实的误差。纵向和横向误差分别平方，在同一批样本上取平均；两者相加才是二维均方误差，不再除以二。','For each case, subtract truth from prediction. Average the squared longitudinal and lateral errors over identical rows; their sum is 2D MSE, with no further division by two.'],
  [R`\Delta\mathrm{MSE}_{2D}=\Delta\mathrm{MSE}_x+\Delta\mathrm{MSE}_y,\quad\mathrm{RMSE}_{2D}=\sqrt{\mathrm{MSE}_{2D}},\quad Q^TQ=I\Rightarrow\|Q\mathbf e\|^2=\|\mathbf e\|^2`,'两个方向的均方误差改善可以相加；均方根误差不能直接相加。正交坐标变换不改变误差长度。','Directional MSE improvements add, but directional RMSEs do not. An orthogonal coordinate change preserves error length.']],
 'target-dynamics':[
  [R`\mathbf p^*=\sum_k w_k\mathbf p_k,\quad w_k\ge0,\quad\sum_k w_k=1;\qquad\dot{\mathbf x}=\mathbf v,\quad\dot{\mathbf v}=-\gamma\mathbf v+\kappa(\mathbf p^*-\mathbf x)`,'目标点是各锚点的非负加权平均。速度随阻尼和朝目标点的偏移变化；权重不是球员真实注意力。','The target is a nonnegative weighted average of anchors. Velocity changes through damping and target displacement; weights are not observed attention.'],
  [R`\begin{bmatrix}\mathbf x(t+h)-\mathbf p^*\\\mathbf v(t+h)\end{bmatrix}=e^{hA}\begin{bmatrix}\mathbf x(t)-\mathbf p^*\\\mathbf v(t)\end{bmatrix},\qquad A=\begin{bmatrix}0&1\\-\kappa&-\gamma\end{bmatrix}`,'锚点冻结时，用矩阵指数推进位置偏移和速度。冻结目标不等于预测了未来环境。','With frozen anchors, the matrix exponential advances target-relative position and velocity. Freezing the target is not predicting the future environment.']],
 'parameter-diagnostics':[
  [R`L_{\mathrm{profile}}(w)=\min_{\gamma,\kappa,\ldots}L(\gamma,\kappa,w,\ldots),\qquad J_{ij}=\frac{\partial\hat y_i}{\partial\theta_j}`,'固定权重，再重新优化其余参数，得到剖面损失；雅可比矩阵记录预测对各参数的小幅变化有多敏感。','Fix weights and re-optimize other parameters to obtain profile loss. The Jacobian measures prediction sensitivity to parameter changes.'],
  [R`H_{\mathrm{GN}}=2J^TWJ,\qquad\sigma_{\min}(J)=0`,'最小奇异值为零时，至少有一个局部一阶参数方向无法被观测区分；这不等于已经确定有限样本中的估计精度。','A zero smallest singular value leaves at least one local first-order parameter direction unobserved; it does not establish finite-sample precision.']],
 'temporal-response':[
  [R`\delta\hat{\mathbf x}(h)=g(h)F\theta,\qquad g_{\mathrm{linear}}(h)=h,\quad g_{\mathrm{quadratic}}(h)=\frac{h^2}{2}`,'同一组空间作用项分别按时间的一次方或二次方累积。改变的是时间响应，不是新增空间信息。','The same spatial components accumulate linearly or quadratically in time. This changes the time response, not the spatial information.'],
  [R`\theta_{\mathrm{shared}}=\frac{\sum_h g(h)^2\theta_h}{\sum_h g(h)^2}`,'仅在设计矩阵和权重相同、满秩且没有岭惩罚时，共享系数才等于按时间响应平方加权的各时距系数。','Only with a common design and weights, full rank and no ridge penalty is the shared coefficient the response-squared weighted average of horizon-specific coefficients.']],
 'residual-crossfit':[
  [R`r_i^{\mathrm{OOF}}=y_i-\hat K_{\mathcal T\setminus B(i)}(z_i),\qquad\sum_b\mathbf1\{i\in B_b\}=1`,'每行残差来自没有训练过该时间块的基线；每行只能归属一个留出块。','Each residual comes from a baseline not trained on its block; each row belongs to exactly one held-out block.'],
  [R`\hat\theta=\underset{\theta}{\arg\min}\left\{\sum_i w_i\|r_i^{\mathrm{OOF}}-g(h)F_i\theta\|^2+\alpha\|S\theta\|^2\right\}`,'选择作用项系数，让交叉拟合残差与模型修正之间的加权平方差尽量小，同时加入既定岭惩罚。','Choose component coefficients to minimize weighted squared differences between cross-fitted residuals and corrections, with the specified ridge penalty.']],
 'passing-network':[
  [R`r^*=\min\{r:G_r\text{ is connected}\}=\max_{e\in T_{\mathrm{MST}}}\ell(e)\quad[\mathrm m]`,'临界连通半径是让队友图刚好连通的最小距离，等于欧氏最小生成树上最长边的长度。连通不等于实际可传。','The critical radius is the smallest distance making the teammate graph connected, equal to its Euclidean minimum spanning tree’s longest edge. Connectivity is not pass feasibility.'],
  [R`a=\frac{(\mathbf d-\mathbf b)\cdot(\mathbf r-\mathbf b)}{\|\mathbf r-\mathbf b\|^2},\quad u^*=\min(1,\max(0,a)),\quad c=\|\mathbf d-\mathbf b-u^*(\mathbf r-\mathbf b)\|\quad[\mathrm m]`,'把防守者投影到传球线段，超出端点时取最近端点，再量到该点的距离。这个连续线段口径不能替换旧版只看线段内部投影的口径。','Project the defender onto the pass segment, clamp to its endpoints and measure the distance. This segment convention must not replace the legacy internal-projection convention.']],
 'coordinate-quality':[
  [R`v_{\mathrm{record}}=\frac{\|\mathbf x(t)-\mathbf x(t_{\mathrm{prev\ record}})\|}{t-t_{\mathrm{prev\ record}}}\quad[\mathrm{m/s}]`,'记录间速度＝相邻记录的位置变化÷记录时间差；重复保持帧会影响这个量。','Record-to-record speed = position change divided by the record time gap; held coordinates affect this reading.'],
  [R`v_{\mathrm{update}}=\frac{\|\mathbf x(t)-\mathbf x(t_{\mathrm{prev\ update}})\|}{t-t_{\mathrm{prev\ update}}}\quad[\mathrm{m/s}]`,'更新间速度改用上一次真正改变坐标的时刻作为参照；它仍然是数据质量读数，不是真实运动的自动证明。','Update-to-update speed uses the last actual coordinate change; it remains a quality diagnostic, not automatic proof of real motion.'],
  [R`E_R(t)=\{(i,j):0<\|\mathbf x_i(t)-\mathbf x_j(t)\|\le R\},\qquad R\in\{15,20\}\ \mathrm m`,'两名队友位置不同、且间距不超过所选15米或20米时，图中才连接一条边。','Connect distinct teammate positions only when their distance is within the selected 15 or 20 metres.']],
 'bridge-scope':[
  [R`E_R=\{(i,j):0<\|\mathbf x_i-\mathbf x_j\|\le R\},\qquad R\in\{15,20\}\ \mathrm m`,'先按同一距离阈值构建完整队友图；局部图与全图使用相同的节点资格和边定义。','Build the full teammate graph using one distance threshold; local and full graphs share node eligibility and edge definitions.'],
  [R`L=G_R[\{v:d_{G_R}(s,v)\le2\}],\qquad B(G)=\{e:k(G-e)>k(G)\}`,'局部图取离研究起点最多两跳的节点及它们之间的所有边。删除某条边使连通分量增多，它才是该作用域中的桥。','The local induced graph contains nodes within two hops of the root and all their mutual edges. An edge is a bridge only if its deletion increases components in that scope.'],
  [R`B(G_R)\cap E(L)\subseteq B(L),\qquad B(L)\setminus B(G_R)`,'全图的桥只要仍在局部图中，就仍是桥；反过来不成立。局部独有的桥可能在全图中存在绕行，所以必须同时报告图范围。','A full-graph bridge retained locally remains a bridge, but not conversely. A local-only bridge can have a full-graph bypass, so the graph scope must be reported.']]
 };
 const extra={
  legacyK:[R`\hat{\mathbf e}^{\mathrm{kin}}=\beta_vh\mathbf v+\frac{\beta_a h^2}{2}\mathbf a^{\mathrm{past}}`,'历史规格的运动学修正＝速度修正＋历史加速度修正。两者都只用当前及此前的轨迹，不能与带截距的新规格混为一谈。','The historical kinematic correction combines velocity and past acceleration, using only current and earlier trajectories. It is distinct from later intercept specifications.'],
  legacyI:[R`\hat{\mathbf e}^{\mathrm{full}}=\hat{\mathbf e}^{\mathrm{kin}}+\sum_k\gamma_{k,r,s}X_{ik}`,'在同一运动学修正上加上按位置组、状态加权的空间作用项。只有相对匹配的强基线仍有改善，才称预测增量。','Add spatial components weighted by role and state to the same kinematic correction. Predictive gain is measured only against the matched strong baseline.'],
  frozenTarget:[chapters['target-dynamics'][0][0],'位置变化率是速度；速度变化率由阻尼和朝目标点的偏移决定。起点冻结目标，阻尼单位为每秒、目标强度单位为每平方秒，参数跨1、2、3秒共享。锚点为既有阵型点、球和最高威胁对手；权重不是真实注意力。','Position changes at velocity; velocity changes through damping and displacement toward a frozen initial target. Damping has units of inverse seconds and target strength inverse squared seconds; parameters are shared across 1, 2 and 3 seconds. Anchors are the existing formation point, ball and highest-threat opponent; weights are not observed attention.'],
  bridge:[R`e\in B(G)\iff k(G-e)>k(G)`,'删掉一条连接后，图中互不连通的部分变多，这条连接就是该图中的桥。','An edge is a bridge in this graph if removing it increases the number of connected components.'],
  groups:[R`A=\{i:\|\mathbf x_i-\mathbf c\|\le R\},\quad B=V\setminus A`,'以研究中心为圆心，半径内的球员归入第一组，其余球员归入第二组。','Players within the selected radius of the study centre form the first group; all remaining players form the second.'],
  cut:[R`E=\{ij:\|\mathbf x_i-\mathbf x_j\|\le L\},\quad C(A)=|\{ij\in E:i\in A,j\in B\}|`,'先按连接长度上限建图，再统计跨越两个固定分组的边数；这不是寻找全局最小割。','Build edges under the length limit, then count edges crossing the two fixed groups. This does not optimize a global minimum cut.'],
  exclusion:[R`E_\tau=\{ij\in E:\nexists d\text{ observed},\ 0<u_d<1,\ c_d\le\tau\}`,'假设删边规则只检查投影在线段内部的已观测对手，距离不超过所选阈值才排除连接。邻近不等于实际封堵。','Hypothetical exclusion checks only observed opponents whose projections are strictly inside the segment and within the selected threshold. Proximity is not an observed block.'],
  internal:[R`u=\frac{(\mathbf d-\mathbf b)\cdot(\mathbf r-\mathbf b)}{\|\mathbf r-\mathbf b\|^2},\quad c=\|\mathbf d-\mathbf b-u(\mathbf r-\mathbf b)\|,\quad0<u<1`,'原版线路从球到接应点，只计算投影严格在线段内部的对手距离。1.5米内标记邻近，不称为封死线路。','The legacy lane runs from ball to outlet and uses only strictly internal defender projections. Within 1.5 metres is marked nearby, not blocked.'],
  rank:[R`S=\min(c_{\mathrm{lane}},c_{\mathrm{receiver}},10\,\mathrm m)`,'几何净空排序取线路净空、接应点净空和10米三者中的最小值。只保留3至35米的接应点，每帧独立计算，不预测未来或更改起点排名。','Geometric clearance ranking takes the minimum of lane clearance, receiver clearance and 10 metres. Outlets lie 3–35 metres away; each frame is evaluated independently without forecasting or changing the initial ranking.'],
  support:[R`M_a=\sum_{c\in C}w_c\,s\,\frac{\sum_m n_{a,mc}}{\sum_m d_{a,mc}},\quad\Delta=M_a-M_b,\quad w_c=\frac{R_c}{\sum_{c\in C}R_c}`,'每个共同情境内先汇总分子、分母求指标，再按固定参照权重加权。两组差值为前者减后者；没有共同支持的情境不补造。','Pool numerators and denominators within each supported context, then average with fixed reference weights. Subtract group b from a; unsupported contexts are not invented.'],
  historical:[R`s(d)=\frac{P(<d)+6}{N(<d)+4},\quad M_a=\sum_{c\in C}w_c\,s\,\frac{\sum_m n_{a,mc}}{\sum_m d_{a,mc}},\quad\Delta=M_{2023}-M_{2015}`,'赛前积分代理仅用比赛日期之前的积分与场数，并加上既定收缩量。赛季指标先在共同情境内求比率，再加权比较；差值为2023赛季减2015赛季。','The prematch points proxy uses only earlier dates plus the specified shrinkage. Season metrics pool ratios in common contexts before weighting; the difference is 2023 minus 2015.'],
  clock:[R`t_{\mathrm{input}}\le t_{\mathrm{available}}<t_{\mathrm{kickoff}}`,'评级的输入截止时间不得晚于评级可获得的时间，而且两者都必须早于开球。','The rating input cutoff must not follow its availability time; both must precede kickoff.'],
  spread:[R`D=\max_i x_i-\min_i x_i,\quad W=\max_i y_i-\min_i y_i,\quad r_c=\sqrt{\frac1N\sum_i\|\mathbf x_i-\bar{\mathbf x}\|^2}`,'纵深为最前与最后位置之差，宽度为最左与最右位置之差；质心半径是各球员到平均位置距离平方的均方根。缺员时仅描述观测子图，缺口不连线；变化仅用同一身份、连续且近球资格有效的约一秒历史。','Depth and width are the longitudinal and lateral extremes. Centroid radius is the root mean squared distance to the average position. With missing players, this describes only the observed subgraph; gaps break curves, and changes use about one second of continuous, identity-stable, control-eligible history.'],
  viewlane:[R`a=\frac{(\mathbf d-\mathbf b)\cdot(\mathbf r-\mathbf b)}{\|\mathbf r-\mathbf b\|^2},\quad u=\min(1,\max(0,a)),\quad c=\|\mathbf d-\mathbf b-u(\mathbf r-\mathbf b)\|`,'本页用防守者到完整传球线段的最短距离，包含端点；不改旧版内部投影口径。1.5米线路邻近与2米接应邻近均为探索阈值，净空顺序不是决策质量。','This view uses the shortest defender-to-segment distance including endpoints, leaving the legacy internal-projection convention unchanged. The 1.5 m lane and 2 m receiver thresholds are exploratory; clearance order is not decision quality.'],
  rolling:[R`R_i=\frac{z_i+z_{i-1}+z_{i-2}+z_{i-3}+z_{i-4}}5`,'滚动值取当前及此前四场的五场平均，不跨赛季；历史不足或数据缺失时保持不可用。','The rolling value averages this match and the preceding four, without crossing seasons; insufficient or missing history stays unavailable.']
 };
 let library;
 const mounted=new Map();
 function ready(){return library||(library=new Promise((resolve,reject)=>{if(window.katex){resolve();return;}const s=document.createElement('script');s.src='/static/vendor/katex/0.16.22/katex.min.js';s.onload=resolve;s.onerror=()=>{library=null;s.remove();reject(Error('Math renderer unavailable'));};document.head.append(s);}));}
 const en=()=>window.currentLang?.()==='en';
 function mount(node,entry){
  if(!node||!entry)return;node.dataset.userContent='';node.dataset.readableMath='';
  const wasOpen=node.querySelector(':scope > details')?.open || false;
  mounted.set(node,entry);node.removeAttribute('data-ps-zh');node.removeAttribute('data-ps-en');
  const reading=document.createElement('p'),detail=document.createElement('details'),summary=document.createElement('summary'),expression=document.createElement('div');
  reading.className='math-reading';reading.textContent=entry[en()?2:1];detail.className='math-detail';summary.textContent=en()?'Mathematical expression':'查看数学表达式';expression.className='math-expression';expression.tabIndex=0;expression.setAttribute('aria-label',reading.textContent);
  detail.append(summary,expression);node.replaceChildren(reading,detail);
  const render=()=>ready().then(()=>window.katex.render(entry[0],expression,{output:'mathml',displayMode:true,throwOnError:true,trust:false,strict:'error'})).catch(()=>{expression.textContent=en()?'Typesetting unavailable; the definition above is unchanged. Close and reopen to retry.':'排版暂不可用，上方定义保持不变。关闭后重新展开可重试。';});
  detail.addEventListener('toggle',()=>{if(detail.open)render();});
  detail.open=wasOpen;
 }
 function annotate(root=document){
  const selectors=['#rn-panel details p','#pn-reading details p','.pl-method p','.pv-method p','#ps-series details p','.sc-formula','#sp-content details p','#cs-content details p','#sr-content details p','.strong-methods .method-grid p','#target-dynamics-workspace details p'];
  for(const node of root.querySelectorAll(selectors.join(','))){
   if(node.dataset.readableMath!==undefined)continue;const value=node.textContent.trim();let entry;
   if(value.startsWith('dx/dt'))entry=extra.frozenTarget;
   else if(value.startsWith('êkin'))entry=extra.legacyK;
   else if(value.startsWith('êfull'))entry=extra.legacyI;
   else if(value.startsWith('bridge(e)'))entry=extra.bridge;
   else if(value.startsWith('eᵢⱼ'))entry=[R`e_{ij}\in E_R\iff\|\mathbf x_i-\mathbf x_j\|_2\le R,\quad R\in\{15,20\}\ \mathrm m`,'队友间距不超过所选的15米或20米时建立几何连接；这不是实际可传的保证。','Create a geometric connection within the selected 15 or 20 metres; this does not guarantee pass feasibility.'];
   else if(value.startsWith('A={'))entry=extra.groups;
   else if(value.startsWith('E={'))entry=extra.cut;
   else if(value.startsWith('Eτ='))entry=extra.exclusion;
   else if(value.startsWith('u₀ =')||value.startsWith('u=((')||value.startsWith('u = clip'))entry=chapters['passing-network'][1];
   else if(value.startsWith('线路距离 c')||value.startsWith('Lane distance c'))entry=extra.viewlane;
   else if(value.startsWith('连通半径 r*')||value.startsWith('Connectivity radius r*'))entry=[chapters['passing-network'][0][0],'临界连通半径等于最小生成树上最长边的长度；橙色表示并列最长连接，不是实际传球，也不是已证明的战术弱点。','The critical radius is the minimum spanning tree’s longest edge; orange marks tied longest links, not actual passes or proven tactical weaknesses.'];
   else if(value.startsWith('纵深=max')||value.startsWith('Depth=max'))entry=extra.spread;
   else if(value.startsWith('线路是球b')||value.startsWith('The lane'))entry=extra.internal;
   else if(value.startsWith('起点排序 S')||value.startsWith('Initial ranking S'))entry=extra.rank;
   else if(value.startsWith('Mₐ ='))entry=extra.support;
   else if(value.startsWith('s(d) ='))entry=extra.historical;
   else if(value.startsWith('t_input'))entry=extra.clock;
   else if(value.startsWith('Rᵢ ='))entry=extra.rolling;
   if(entry){node.dataset.mathEntry=entry[0];mount(node,entry);}
  }
 }
 function refresh(){
  const article=document.querySelector('[data-math-chapter]'),entries=chapters[article?.dataset.mathChapter];
  if(entries)article.querySelectorAll('.mg-formula').forEach((n,i)=>mount(n,entries[i]));
  document.querySelectorAll('.pn-formula').forEach((n,i)=>mount(n,chapters['passing-network'][i]));
  for(const [node,entry]of mounted){if(node.isConnected)mount(node,entry);else mounted.delete(node);}
  annotate();
 }
 window.ReadableMath={chapters,extra,mount,ready};
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',refresh);else refresh();
 addEventListener('i18n:changed',refresh);
 let pending=false;
 const observer=new MutationObserver(records=>{if(pending||!records.some(r=>[...r.addedNodes].some(n=>n.nodeType===1&&!n.closest?.('[data-readable-math]'))))return;pending=true;requestAnimationFrame(()=>{pending=false;annotate();});});
 observer.observe(document.body,{subtree:true,childList:true});
})();
