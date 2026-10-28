/* Reviewed historical display definitions. No data fetching, fitting or state writes. */
(() => {
  'use strict';
  const R = String.raw;
  // Each entry is [standard notation, Chinese reading, English reading].
  const definitions = {
    error: [R`\mathbf e_i=\hat{\mathbf x}_i-\mathbf x_i,\quad \mathrm{MSE}_x=\frac{1}{N}\sum_i e_{ix}^2,\quad \mathrm{MSE}_y=\frac{1}{N}\sum_i e_{iy}^2,\quad \mathrm{MSE}_{2D}=\mathrm{MSE}_x+\mathrm{MSE}_y`,
      '误差先取预测位置减观测位置。纵向、横向分别平方并在同一批有效样本上平均，两项相加得到二维均方误差，单位为平方米，不再除以二。纵向正方向朝本方球门，横向使用同一正交坐标约定。',
      'Error is predicted minus observed position. Average squared longitudinal and lateral errors over the same valid rows, then add them for 2D mean squared error in square metres, without dividing by two. Positive longitudinal direction points toward the defended goal, with a consistent orthogonal lateral axis.'],
    gain: [R`d_i=\|\mathbf e_{K,i}\|^2-\|\mathbf e_{I,i}\|^2,\quad \Delta\mathrm{MSE}=\frac1N\sum_i d_i=\Delta\mathrm{MSE}_x+\Delta\mathrm{MSE}_y`,
      '每例配对改善＝强基线的误差长度平方减交互模型的误差长度平方；平均后是绝对均方误差改善。正值表示交互模型误差较小，负值保留。两个方向的改善可相加，不能把方向均方根误差相加。',
      'Paired improvement subtracts the interaction model’s squared error length from the strong baseline’s squared error length. Its mean is the absolute MSE improvement. Positive means lower interaction-model error; negative values are retained. Directional MSE gains add, but directional RMSEs do not.'],
    bias: [R`\bar e_x=\frac1N\sum_i e_{ix},\quad \bar e_y=\frac1N\sum_i e_{iy},\quad q_x=\frac{\Delta\mathrm{MSE}_x}{\Delta\mathrm{MSE}_{2D}}`,
      '有符号平均误差保留偏向哪一侧的信息。方向贡献占比用该方向改善除以总改善，允许为负或超过百分之百；总改善接近零时不可计算，不能凑成全为正的贡献。',
      'Signed mean error retains the direction of bias. A directional contribution divides that direction’s MSE gain by the total gain; it may be negative or exceed one hundred percent. A near-zero total makes the share unavailable, not a positive contribution to be manufactured.'],
    rmse: [R`\mathrm{RMSE}=\sqrt{\frac1N\sum_i\|\hat{\mathbf x}_i-\mathbf x_i\|^2},\qquad g=100\left(1-\frac{\mathrm{RMSE}_{\mathrm{candidate}}}{\mathrm{RMSE}_{\mathrm{reference}}}\right)\%`,
      '均方根误差：先把每个预测点到观测点的距离平方、平均，再开平方，单位为米。相对改善用参照误差减候选误差，再除以参照误差；负值表示变差。参照为零时不定义改善率。参照模型以所在表格为准，不能统一读成相对匀速。',
      'RMSE is the square root of the mean squared distance between predicted and observed positions, in metres. Relative gain divides reference-minus-candidate RMSE by reference RMSE; negative means worse. It is undefined for a zero reference. Use the reference named in each table, not an assumed constant-velocity baseline.'],
    folds: [R`\bar g=\frac1M\sum_{m=1}^M g_m,\quad \Delta_m=\mathrm{RMSE}_{K,m}-\mathrm{RMSE}_{I,m}`,
      '等折改善先在每场留出比赛分别算改善率，再给每场相同权重取平均；不等于用两个总体平均误差直接求比例。区块区间按同一比赛内的原生时间块配对重抽，同帧球员一起进出，描述比赛内稳定性，不把大量帧当成大量独立比赛。',
      'Equal-fold gain averages match-specific held-out gains with equal match weights; it is not the ratio of two overall mean errors. Block intervals resample paired native-time blocks within a match, moving same-frame players together. They describe within-match stability, not a large number of independent matches.'],
    coverage: [R`\hat c=\frac1N\sum_i\mathbf1\{\|\mathbf e_i\|\le r_i\},\qquad \bar r=\frac1N\sum_i r_i`,
      '实际覆盖率＝观测终点落在对应经验半径内的样本数除以有效样本数；平均半径按这些半径取平均，单位米。半径来自训练侧残差；表中的半径不是直径，也不是参数置信区间。已有通过状态仍由原协议决定。',
      'Observed coverage is the fraction of valid endpoints inside their assigned empirical radii. Mean radius averages those radii in metres. Radii come from training-side residuals; a radius is not a diameter or a parameter confidence interval. Existing pass statuses remain governed by the original protocol.'],
    comparison: [R`A:K_g\ \mathrm{vs.}\ K_g+I_g,\qquad C:K_{gs}\ \mathrm{vs.}\ K_{gs}+I_{gs}`,
      '本历史诊断中的A是原规格比较；C是将基线条件化与残差拟合相匹配的探索性比较。位置组用g、既有防守状态用s表示。字母对应本批次的记录，不自动成为当前默认模型，也不替换原页面的协议状态。',
      'In this historical diagnostic, A is the original comparison and C is the exploratory comparison with matched baseline conditioning and residual fitting. Here g denotes position group and s the existing defensive state. These labels belong to this batch, not an automatically promoted default or a replacement for its recorded protocol status.'],
    linear: [R`\hat z(t)=(1-u)z(t_a)+u z(t_b),\quad u=\frac{t-t_a}{t_b-t_a},\quad t_a\le t\le t_b`,
      '线性重建按时间比例连接缺口两端。它读取右端的未来位置，只能用于事后补段诊断，不能成为起点预测特征；原生低频记录本身不自动算缺失。',
      'Linear reconstruction joins gap endpoints in proportion to elapsed time. The right endpoint uses future information, so this is an offline gap diagnostic, not a prediction-time feature. Native low-frequency sampling is not automatically missing data.'],
    cubic: [R`f_j(t)=a_j+b_j(t-t_j)+c_j(t-t_j)^2+d_j(t-t_j)^3,\quad f(t_j)=z_j`,
      '穿点三次样条在相邻已保留观测间使用三次多项式，拼接处的一、二阶导数连续，并穿过保留的观测。该诊断采用原实现的边界条件；穿过观测不代表消除了供应商噪声。',
      'Interpolating cubic splines use piecewise cubic polynomials, continuous first and second derivatives at joins, and pass through retained observations. This diagnostic keeps the implementation’s original boundary conditions. Interpolation does not remove provider noise.'],
    smoothing: [R`\hat f=\underset f{\arg\min}\left[\sum_j w_j\{z_j-f(t_j)\}^2+\lambda\int\{f''(t)\}^2\,dt\right]`,
      '平滑样条在贴近已保留坐标与抑制曲线弯折之间折中，各坐标分别拟合。现有诊断的观测权重相同；平滑强度只在训练比赛选择。双侧平滑是事后重建，不能平滑留出目标来降低误差。',
      'A smoothing spline balances fit to retained coordinates against curvature, fitting each coordinate separately. The existing diagnostic uses equal observation weights and selects smoothing strength on training matches only. Two-sided smoothing is offline reconstruction, not a way to smooth held-out targets and lower error.'],
    causalLocal: [R`\hat f(t)=a+b(t-t_0)+c(t-t_0)^2,\quad \hat f'(t)=b+2c(t-t_0),\quad \hat f''(t)=2c`,
      '历史局部拟合只读缺口起点之前窗口内的坐标，拟合二次多项式后向前外推。时间以秒中心化而不缩放，位置、速度、加速度单位分别为米、米每秒、米每平方秒。真实轨迹派生导数只是参考估计，不是独立测得的真值。',
      'Historical local fitting reads only coordinates before the gap origin, fits a quadratic and extrapolates. Time is centred in seconds, not rescaled; position, velocity and acceleration use metres, metres per second and metres per second squared. Derivatives from real trajectories are reference estimates, not independent ground truth.'],
    reconstructionScore: [R`\mathrm{RMSE}_{\mathrm{display}}=\sqrt{\frac1J\sum_{j\in\mathcal V}\mathrm{MSE}_j},\quad f_{\mathrm{fail}}=\frac{J_{\mathrm{all}}-J}{J_{\mathrm{all}}},\quad J=|\mathcal V|`,
      '重建表先算每个成功缺口的二维均方误差，再对成功缺口等权平均并开平方；失败率仍以全部尝试缺口为分母。没有成功缺口时位置误差不可用，不把失败记录删掉，也不是按缺口内帧数加权。',
      'The reconstruction table averages each successful gap’s 2D MSE equally and takes the square root. Failure rate still uses all attempted gaps. With no successful gaps, position error is unavailable; failures remain recorded. This is not a frame-count-weighted pooled error.'],
    velocity: [R`\hat v=\frac{\sum_j(t_j-\bar t)(z_j-\bar z)}{\sum_j(t_j-\bar t)^2},\qquad t_j\le t_0`,
      '因果速度在历史窗口内，把坐标对真实时间做直线拟合，斜率就是该方向速度。窗口、速度截断和缺失规则沿用所在批次；改变预处理时，两臂都重拟合，不能把新特征套入旧系数。',
      'Causal velocity fits a line to coordinates against real historical timestamps; its slope is velocity along that axis. Window, clipping and missing-data rules remain batch-specific. When preprocessing changes, both arms are refitted; new features must not be inserted into old coefficients.'],
    targetLoss: [R`L=\frac1H\sum_h a_h\sum_i\omega_i\|\hat{\mathbf x}_i(h)-\mathbf x_i(h)\|^2,\qquad\omega_i=\frac1{M n_{m(i)}}`,
      '目标动力学训练损失先在每场比赛内平均二维平方误差，再按比赛等权、按时距加权。原始损失给各时距相同权重；归一化分支的时距权重来自训练侧内部验证，不读外层留出答案。共享或独立参数是表中已有分支，不是本轮新拟合。',
      'Target-dynamics loss averages 2D squared error within matches, weights matches equally and then weights horizons. Raw loss weights horizons equally; normalized weights come from inner validation on training matches, not outer holdouts. Shared or independent parameters are existing branches, not new fits.'],
    profile: [R`L_{\mathrm{profile}}(\mathbf w)=\min_{\gamma,\kappa}L(\gamma,\kappa,\mathbf w),\quad D_w=\sum_k|\hat w_k-w_k|`,
      '剖面损失固定一组锚点权重、重新优化阻尼与目标强度。合成恢复的权重误差是各权重绝对误差之和，无量纲；它不同于位置误差。平坦剖面或边界权重不能直接解释为真实注意力，合成噪声也不是供应商误差标定。',
      'Profile loss fixes anchor weights and re-optimizes damping and target strength. Synthetic weight error sums absolute weight differences and is dimensionless, not a position error. Flat profiles or boundary weights are not observed attention, and synthetic noise is not provider-error calibration.'],
    environment: [R`\dot{\mathbf x}=\mathbf v,\qquad\dot{\mathbf v}=-\gamma\mathbf v+\kappa\{\mathbf p^*_{\mathrm{observed}}(t)-\mathbf x\}`,
      '未来环境辅助仍用同一运动方程，但按该诊断分支更新未来观测环境的锚点，不把被预测球员重置到真实位置。它故意使用未来信息，只作离线敏感性参照；不是可部署预测，也不保证构成数学上界。',
      'Future-environment assistance keeps the motion equation but updates anchors using future observed context according to the diagnostic branch, without resetting the predicted player to truth. It intentionally uses future information as an offline sensitivity reference, not a deployable forecast or a guaranteed mathematical upper bound.'],
    temporal: [R`\delta\hat{\mathbf x}_i(h)=g(h)\sum_k\theta_k\mathbf F_{ik},\qquad g_{\mathrm L}(h)=h,\quad g_{\mathrm Q}(h)=\frac{h^2}{2}`,
      '线性响应把同一空间修正按预测秒数放大；二次响应按预测秒数的平方再除以二放大。每臂的一组系数在一、二、三秒之间共享，系数单位随响应形式变化；本实验没有改变空间输入，也没有证明是真实物理加速度。',
      'Linear response scales the spatial correction by the horizon in seconds; quadratic response scales it by half the squared horizon. Each arm shares coefficients across one, two and three seconds, with response-dependent coefficient units. The spatial inputs are unchanged; this is not proof of physical acceleration.'],
    temporalFit: [R`\hat\theta=\underset\theta{\arg\min}\left\{\sum_i\frac{\omega_i}{H}\sum_h\|\mathbf r_i(h)-g(h)F_i\theta\|^2+\alpha\|S\theta\|^2\right\},\quad\omega_i=\frac N{M n_{m(i)}}`,
      '拟合时让各训练比赛总权重相同，再跨时距累积残差拟合误差，并保留原岭惩罚。特征尺度矩阵只由训练数据计算。残差究竟来自训练内、留半场还是留整场，由当前研究批次与表格决定，不能混用。',
      'Fitting gives equal total weight to training matches, accumulates residual-fit error across horizons and retains the original ridge penalty. Feature scales are computed from training data only. Whether residuals are in-sample, leave-half-out or leave-match-out is specified by the selected batch and table, not interchangeable.'],
    crossfit: [R`\mathbf r_i^{\mathrm{in}}=\mathbf y_i-\hat K_{\mathcal T}(z_i),\qquad\mathbf r_i^{\mathrm{out}}=\mathbf y_i-\hat K_{\mathcal T\setminus B(i)}(z_i)`,
      '训练内残差用见过该行的基线计算；交叉残差则由没有训练过该行所在半场或比赛的基线计算。每行只获得一次折外预测。外层整场留出不变；交叉拟合是残差训练口径，不是增加了独立比赛数。',
      'In-sample residuals use a baseline trained on that row. Cross-fitted residuals use a baseline excluding its half or match, with one out-of-fold prediction per row. Outer match holdouts stay unchanged; cross-fitting changes residual training, not the number of independent matches.'],
    alignment: [R`\phi_i=\arccos\frac{\mathbf c_{i,1}\cdot\mathbf c_{i,3}}{\|\mathbf c_{i,1}\|\|\mathbf c_{i,3}\|},\qquad q_i=\frac{\|\mathbf c_{i,3}\|}{\|\mathbf c_{i,1}\|}`,
      '对同一起点，比较独立拟合的一秒与三秒位移修正的夹角和长度比。两者长度都至少一厘米才纳入，表格报告夹角中位数、长度比中位数及覆盖率。这里比较预测修正，不是球员真实受力方向。',
      'At the same origin, compare the angle and length ratio of independently fitted one- and three-second displacement corrections. Include only origins where both lengths are at least one centimetre. Tables report median angle, median ratio and coverage, not observed physical-force directions.'],
    clock: [R`\delta=t_{\mathrm{tracking}}(p,f)-t_{\mathrm{event}},\qquad |\delta|\le0.1\ \mathrm s`,
      '在同半场及帧编号下，追踪时间减事件时间就是时钟差；本历史审计用十分之一秒容差，并先核对帧键可比性。对抗起点与身体动作起点分开检查；通过一种字段不等于自动修复另一字段，也不证明供应商标签在线可得。',
      'For the same period and frame, clock difference is tracking time minus event time. This historical audit uses a tenth-of-a-second tolerance after checking frame-key comparability. Engagement and physical-action starts are checked separately; one passing field neither repairs the other nor proves online availability of provider labels.'],
    denominators: [R`\frac SN=\frac VN\frac SV,\qquad 0\le S\le V\le N`,
      '全部帧中保持同一对象的比例＝仍有候选资格的比例乘以有资格时保持同一对象的比例。全部帧、合格帧、同一对象帧是三个不同分母层次；失去资格不等于切换对象。这些是轨迹规则统计，不是人工确认的盯防准确率；分母为零时比例不可用。',
      'Same-target share among all frames equals eligibility share times same-target share among eligible frames. All, eligible and same-target frames define different denominators; losing eligibility is not a target switch. These are trajectory-rule statistics, not human-confirmed marking accuracy; zero denominators make ratios unavailable.'],
    grid: [R`U_{\mathrm{seen}}=100\left(1-\frac{\min_{\lambda\in\Lambda}\mathrm{RMSE}_{\mathrm{validation}}(\lambda)}{\mathrm{RMSE}_{\mathrm{validation}}(0.62)}\right)\%`,
      '有限网格已见收益是在该内层验证场上，拿已试过比例中误差最低的一个与固定比例对比。它读取了验证结果，只描述已见网格敏感性，不是未来收益保证，也不是外层两场重拟合的数学上界；原负结果和投入门不变。',
      'The seen-grid gain compares the lowest validation error among tried ratios with the fixed ratio on that inner validation match. It uses observed validation results and describes grid sensitivity, not guaranteed future gain or a mathematical upper bound for outer refitting on two matches. Original failures and investment gates are unchanged.'],
    marking: [R`a_{ij}=\mathbf1\{d_{ij}\le R,\ \|\mathbf v_i\|\ge v_{\min},\ \|\mathbf v_j\|\ge v_{\min},\ \theta_{ij}\le\Theta\},\quad\theta_{ij}=\arccos\frac{\mathbf v_i\cdot\mathbf v_j}{\|\mathbf v_i\|\|\mathbf v_j\|}`,
      '先按当前来源规则选出坐标可用的攻防球员；距离不超过阈值、双方速度都达到下限、运动方向夹角不超过阈值时才建立代理边。速度不足或缺失时不猜朝向。这是邻近且同向运动的代理，不是真实盯人指令；使用的是速度方向，不是头部朝向。',
      'Apply the source’s coordinate-availability rules first. A proxy edge requires a distance within threshold, both speeds above the floor and a motion-direction angle within threshold. Missing or slow motion does not yield an invented direction. This is a proximity and co-motion proxy, not a marking instruction; motion direction is not head orientation.'],
    density: [R`\rho_t=\frac{|E_t|}{|D_t|\,|A_t|},\quad\bar\rho_m=\frac1{T_m}\sum_t\rho_t,\quad\bar\rho=\frac1M\sum_m\bar\rho_m`,
      '每帧边密度＝代理边数除以当帧可用防守者数与进攻者数的乘积；没有可比配对的帧不定义密度。先对比赛内有效快照平均，再对比赛等权平均，不是把所有配对直接混在一个分母里。归一化仍不能消除来源和可见性差异。',
      'Snapshot density divides proxy edges by available defenders times available attackers; no possible pairs means unavailable density. Average valid snapshots within matches, then weight matches equally, rather than pooling every pair into one denominator. Normalization does not remove provider or visibility differences.'],
    entropy: [R`p_{ij}=\frac{T_{ij}}{\sum_k T_{ik}},\qquad H_i=-\frac{\sum_{j:p_{ij}>0}p_{ij}\log p_{ij}}{\log\max(2,A)}`,
      '用防守者与各目标累计代理边时间的占比描述目标分配，再计算归一化熵。分母中的目标数是该聚合窗口内所有出现过边的进攻者总数，不是每名防守者各自的目标数；一名球员可能同时有多条边，所以累计边时间不等于独占盯防时间。',
      'Target allocation uses each defender’s pair-edge duration shares to calculate normalized entropy. The denominator counts all attackers appearing on any edge in the aggregation window, not each defender’s own distinct targets. Concurrent edges mean cumulative edge duration is not exclusive marking time.'],
    rareRates: [R`\mathrm{Recall}=\frac{TP}{TP+FN},\quad\mathrm{Precision}=\frac{TP}{TP+FP},\quad\mathrm{FPR}=\frac{FP}{FP+TN}`,
      '召回率问：真实属于该类的动作有多少被识别；精确率问：预测为该类的动作有多少正确；误报率问：真实不属于该类的动作有多少被误判。各自分母不同，没有分母时不可用。这里的少数类仍是冻结的射门或过人合并记录，不是所有比赛动作或球员意图。',
      'Recall asks how many actual positives were found; precision asks how many predicted positives were correct; false-positive rate asks how many actual negatives were misclassified. Denominators differ and empty denominators are unavailable. The rare class remains the frozen combined shot-or-dribble record, not all match actions or player intent.'],
    probability: [R`\mathrm{LogLoss}=-\frac1N\sum_i\log\max(p_{i,y_i},10^{-15}),\quad\mathrm{Brier}=\frac1N\sum_i\sum_k(p_{ik}-\mathbf1\{y_i=k\})^2`,
      '对数损失看给真实记录类别分配了多少概率，越小越好；原实现为避免对零取对数保留既定下限。Brier分数把各类别概率与真实类别指示的平方差相加再按样本平均，不再除以类别数。实际动作概率不是决策质量或反事实收益。',
      'Log loss evaluates probability assigned to the recorded class; lower is better, with the implementation’s existing floor preventing a logarithm of zero. Brier score sums squared probability errors across classes, then averages samples, without dividing by class count. Action probabilities are not decision quality or counterfactual value.'],
    macroF1: [R`F_{1,k}=\frac{2TP_k}{2TP_k+FP_k+FN_k},\qquad\mathrm{MacroF1}=\frac1C\sum_{k=1}^C F_{1,k}`,
      '宏平均F1先分别计算各冻结类别的精确率与召回折中，再对类别等权平均；原实现对真实和预测都没有记录的类别记零，类别集合不临时缩小。逐场留出表与合并行描述分开读，不能把接球条数当成独立比赛数。',
      'Macro F1 calculates each frozen class’s precision-recall balance, then weights classes equally. The original implementation assigns zero when a class has neither actual nor predicted records; the class set is not reduced after seeing results. Read held-out match tables separately from pooled-row descriptions; receptions are not independent matches.'],
    prior: [R`\pi_k=\frac1M\sum_m\frac{n_{mk}}{n_m},\qquad s_{ik}=\frac{p_{ik}/\pi_k}{\sum_j p_{ij}/\pi_j}`,
      '代价敏感对照先在每场训练比赛计算类别频率，再等比赛平均。把原预测概率除以该训练频率后重新归一，仅用于比较不同决策口径；这些读数不是重新标定的概率，不使用留出频率，也不改变默认预测。',
      'The cost-sensitive comparison averages per-match class frequencies over training matches, divides original probabilities by those frequencies and renormalizes. These are diagnostic decision scores, not recalibrated probabilities. Held-out frequencies are not used and default predictions do not change.'],
    bridgeCut: [R`e=st\in E:\ e\in B(G)\iff s\not\leftrightarrow t\text{ in }G-e;\qquad\kappa(s,t)=\min_{S:s\in S,\ t\notin S}|\delta_G(S)|`,
      '对图中已经存在的直连，删除后两端不再相通，它才是桥。指定起终点的连接数，是把两点分开至少要删除的边数，采用单位容量精确计算；它不是任意固定分区的跨组边总数。以上都以同一帧、同一节点和线路规则为前提，图上可达不等于实际可传。',
      'An existing direct edge is a bridge if its endpoints become disconnected when it is removed. Endpoint connectivity is the minimum number of unit-capacity edges whose removal separates the chosen endpoints, solved exactly; it is not the crossing-edge count for an arbitrary fixed partition. Keep the frame, node scope and lane rules fixed. Graph reachability is not pass feasibility.']
  };
  const groups = {
    errors: ['误差、单位与改善怎样计算', 'How errors, units and gains are calculated', ['error','gain','bias','rmse']],
    reconstruction: ['四种轨迹处理与重建表的含义', 'Four trajectory methods and the reconstruction table', ['linear','cubic','smoothing','causalLocal','reconstructionScore']],
    velocity: ['历史速度如何计算', 'How historical velocity is calculated', ['velocity']],
    comparison: ['本历史批次的比较标识', 'Comparison labels in this historical batch', ['comparison']],
    target: ['训练损失与权重恢复的定义', 'Training loss and weight recovery', ['targetLoss','profile']],
    environment: ['为什么未来环境辅助不是预测', 'Why future-environment assistance is not a forecast', ['environment']],
    temporal: ['线性与二次响应的数学含义', 'Linear and quadratic response definitions', ['temporal','temporalFit']],
    residual: ['训练残差、交叉残差与修正方向', 'In-sample residuals, cross-fitting and correction direction', ['crossfit','alignment']],
    clock: ['时钟差与三种分母', 'Clock differences and three denominators', ['clock','denominators','grid']],
    marking: ['代理边、边密度与目标熵', 'Proxy edges, density and target entropy', ['marking','density','entropy']],
    scores: ['召回、概率评分与类别平均', 'Recall, probability scores and class averaging', ['rareRates','probability','macroF1']],
    prior: ['训练频率调整的含义', 'What training-prior adjustment means', ['prior']],
    bridge: ['桥与指定起终点最小割', 'Bridges and endpoint-specific minimum cuts', ['bridgeCut']],
    summary: ['误差、等折平均与区间的读法', 'Reading errors, equal-fold means and intervals', ['rmse','folds']],
    coverage: ['经验半径与实际覆盖率', 'Empirical radius and observed coverage', ['coverage']]
  };
  const language = () => window.currentLang?.() === 'en' ? 1 : 0;
  function render(root = document) {
    if (!window.ReadableMath) return;
    root.querySelectorAll('[data-history-math]').forEach(node => {
      const group = groups[node.dataset.historyMath];
      if (!group) return;
      const lang = language(), previous = node.querySelector(':scope > details');
      if (node.dataset.historyLanguage === String(lang)) return;
      const open = previous?.open || false;
      const expressions = new Set([...node.querySelectorAll('[data-history-entry]')]
        .filter(n => n.querySelector('details')?.open).map(n => n.dataset.historyEntry));
      node.dataset.userContent = ''; node.dataset.historyLanguage = String(lang);
      const details = document.createElement('details'), summary = document.createElement('summary');
      details.className = 'historical-math'; summary.textContent = group[lang];
      details.append(summary);
      for (const key of group[2]) {
        const item = document.createElement('div'); item.className = 'historical-math-entry';
        item.dataset.historyEntry = key;
        window.ReadableMath.mount(item, definitions[key]);
        if (expressions.has(key)) item.querySelector('details').open = true;
        details.append(item);
      }
      details.open = open; node.replaceChildren(details);
    });
  }
  window.HistoricalMath = {definitions, groups, render};
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', () => render());
  else render();
  addEventListener('i18n:changed', () => render());
})();
