# Football Interaction Analytics Platform 模型公式总表

> 更新日期：2026-09-07
> 口径：仅收录当前 `football-analytics` 代码中已实现或已作为对照保留的公式。“引力”“斥力”“流场”和“盯防边”均是数学代理，不是真实物理力、心理意图或战术因果。

## 一、符号表

| 符号 | 含义 |
| --- | --- |
| \(x_i(t)\in\mathbb{R}^2\) | 球员 \(i\) 在 \(t\) 时刻的二维位置 |
| \(v_i(t),a_i(t)\) | 球员速度和加速度向量 |
| \(g\) | 球场网格单元或网格点 |
| \(d(a,b)=\lVert a-b\rVert_2\) | 欧氏距离 |
| \(u(z)=z/(\lVert z\rVert_2+\varepsilon)\) | 向量 \(z\) 的单位方向 |
| \(R,\Theta\) | 盯防距离阈值和方向夹角阈值 |
| \(F_k\), \(\beta_k\) | 第 \(k\) 个可解释作用向量及其岭回归系数 |
| \(\Delta t\) | 预测时长 |
| \(\varepsilon\) | 防止除零的小正数 |

## 二、空间控制与运动场

| 编号 | 模型 | 公式 | 输入 → 输出 | 当前状态与证据边界 |
| --- | --- | --- | --- | --- |
| S1 | Interaction Field v1：高斯球员影响 | \(I_i(g)=\exp[-\tfrac12 r_i(g)^{q/2}]\)；各向同性时 \(r_i=d(x_i,g)^2/\sigma_i^2\)；\(\sigma_i=R_0[1+w_v\min(\lVert v_i\rVert/v_{max},1)]\)。有方向时，平行方差乘 \((1+w_d)\)。 | 球员位置，可选速度/方向 → 单球员标量影响层 | 完整保留的旧模型；默认 \(R_0=7m,q=2,w_v=w_d=0\)。是几何影响，不是到达概率。 |
| S2 | v1 队级优势场 | \(H(g)=\sum_{i\in home}I_i(g)\)，\(A(g)=\sum_{j\in away}I_j(g)\)，\(Adv_1(g)=\frac{H(g)-A(g)}{H(g)+A(g)+\varepsilon}\) | 两队球员影响层 → \([-1,1]\) 空间优势 | 仅表示相对空间影响，不是控球率或进球概率。 |
| S3 | Pitch Control v2：到达时间 | \(t_i(g)=\tau_i+d(x_i,g)/s_i\)；\(w_i(g)=e^{-\lambda t_i(g)}\)；\(P_i(g)=w_i(g)/\sum_jw_j(g)\) | 位置、反应时间 \(\tau_i\)、有效速度 \(s_i\) → 每人到达权重 | **当前空间控制主模型**。默认 \(\tau=0.4s,s=6m/s,\lambda=1.8\)；超过 25m 截断。参数来源必须标注 tracking、位置先验或全局默认。 |
| S4 | v2 队级控制力 | \(P_H(g)=\sum_{i\in home}P_i(g)\)，\(P_A(g)=\sum_{i\in away}P_i(g)\)，\(Adv_2(g)=P_H(g)-P_A(g)\) | 每人 \(P_i\) → 主队场、客队场、差值场 | 每格 \(\sum_iP_i=1\)，\(Adv_2\in[-1,1]\)。是到达时间软分配，未包含控球技术、身体姿态或传球飞行时间。 |
| S5 | 运动向量场 | \(w_i(g)=\exp[-\tfrac12(d(x_i,g)/R)^q]\)；\(U(g)=\frac{\sum_iw_i(g)v_{ix}}{\sum_iw_i(g)}\)；\(V(g)=\frac{\sum_iw_i(g)v_{iy}}{\sum_iw_i(g)}\) | 球员位置和速度 → 局部加权平均运动方向 | 默认 \(R=7m,q=2\)。是运动趋势聚合，不是流体力学速度场。 |

## 三、防守交互与位移预测

### 3.1 共用距离衰减

\[
g(d;s)=\frac{1}{1+d/s}
\]

\(s\) 是每个作用项的距离尺度。Phase 2 当前尺度为：球/持球人 18m、威胁对手 13m、队友 5m、球门侧 18m、阵型恢复 25m。

| 编号 | 模型/作用项 | 公式 | 解释 | 状态 |
| --- | --- | --- | --- | --- |
| D1 | 防守位移统一形式 | \(\Delta\hat v_i=\sum_{k=1}^{K}\beta_{k,r,s}F_{ik}\)；\(\hat x_i(t+\Delta t)=x_i(t)+[v_i(t)+\Delta\hat v_i]\Delta t\) | \(r\) 为位置组，\(s\) 为防守状态；样本不足时回退位置组系数。 | Phase 1/2 共用位移预测框架。 |
| D2 | 岭回归估计 | \(\hat\beta=(X^TX+\alpha I)^{-1}X^Ty\) | x/y 方向样本纵向堆叠，无截距。Phase 2 默认 \(\alpha=10\)。 | 低容量、可消融的线性模型。 |
| D3 | 速度阻尼 | \(F_{damp}=-v_i\) | 球员当前速度的衰减倾向。 | Phase 1/2 均使用。 |
| D4 | 持球人组合吸引 | \(F_{carrier}=0.6\,g(d_{ib};s_b)u(x_b-x_i)+0.4\,g(d_{ic};s_b)u(x_c-x_i)\) | \(b\) 为球，\(c\) 为距球最近对手。 | Phase 2 使用；是局部牵制代理。 |
| D5 | 威胁对手牵制 | \(q_{ij}=g(d_{ij};s_o)[0.35+0.20g(d_{jb};15)+0.20g(d_{jg};30)+0.15\min(a_{ij}/2.5,1)+0.10I_j]\)；\(a_{ij}=1/(0.4+d_{ij}/6)\)；\(F_{opp}=\sum_{j\in Top3}\tilde q_{ij}g(d_{ij};s_o)u(x_j-x_i)\) | 按防守距离、距球、距球门、到达代理和是否更靠近球门排序前 3 名对手。 | Phase 2 使用；不能识别真实盯人指令。 |
| D6 | 队友间距排斥 | \(F_{mate}=\frac{1}{\min(n_m-1,3)}\sum_{m\ne i}u(x_i-x_m)g(d_{im};s_m)^2\) | 近距离队友产生更强的分离倾向。 | Phase 2 使用。 |
| D7 | 球门侧保护 | \(x_{cover}=x_{goal}+0.62(x_{danger}-x_{goal})\)；\(F_{goal}=g(d(x_i,x_{cover});s_g)u(x_{cover}-x_i)\) | 返回最高排名威胁对手与本方球门之间的保护点。 | Phase 2 消融中的主要贡献类别之一。 |
| D8 | 阵型位置恢复 | \(x_{form}=[\rho_rL,\,median(y_{mates})]\)（攻守方向镜像）；\(F_{form}=g(d(x_i,x_{form});s_f)u(x_{form}-x_i)\) | \(\rho_r\) 是位置组的深度先验。 | Phase 2 消融中的主要贡献类别之一。 |
| D9 | Phase 1 六项 | \(F=[-v,F_{ball},F_{nearest\ opp},F_{nearest\ mate},F_{cover},F_{goal-anchor}]\) | 环境向量滞后 0.8s，按位置组拟合。 | **历史失败对照，仅保留证据，不是当前主模型。** |
| D10 | 防守状态门控 | \(\beta_{k,r,s}=\beta_k(\text{position group}=r,\text{state}=s)\) | \(s\in\{高位压迫,中低位,防守转换,禁区防守\}\)；小样本回退 \(\beta_{k,r}\)。 | **严格因果 Phase 2 为当前防守位移主模型**；只使用当前及历史信息。 |

### 3.2 强运动学零假设与嵌套交互检验

| 编号 | 模型/指标 | 公式 | 解释 | 状态 |
| --- | --- | --- | --- | --- |
| D11 | CV 终点残差 | \(e_i(t,h)=x_i(t+h)-x_i(t)-h\hat v_i(t)\) | \(\hat v_i(t)\) 只由 \([t-0.2,t]\) 历史位置估计。 | 新验证协议的共同目标。 |
| D12 | 通用纯运动学零假设 | \(\hat e_i^{kin}=\beta_{v,r}h\hat v_i+\beta_{a,r}h^2\hat a_i^{past}/2\)；\(\hat x_i^{kin}=x_i+h\hat v_i+\hat e_i^{kin}\) | 同时学习速度收缩与过去加速度；\(\hat a_i^{past}\) 只由过去 1 秒速度估计。 | **当前交互增量的主基线**。 |
| D13 | 嵌套 Phase 2 | \(\hat e_i^{full}=\hat e_i^{kin}+\sum_{k\in\mathcal I}\gamma_{k,r,s}hF_{ik}(t)\) | \(\mathcal I\) 只含五类空间项；阻尼已进入零假设，不重复计算。 | 两来源完整比赛留出；严格总闸门未通过。 |
| D14 | 净交互增量 | \(\Delta_{int}=[RMSE(M_{kin})-RMSE(M_{full})]/RMSE(M_{kin})\) | 只能在相同样本、相同外层留出折上比较。 | Metrica 折均 1.12%；SkillCorner 折均 0.93%。 |
| D15 | 切向/法向残差 | \(e_{\parallel}=e\cdot\hat v\)；\(e_{\perp}=e\cdot[-\hat v_y,\hat v_x]^T\) | 分别观察沿运动方向的变速误差与垂直方向的转向误差。 | 机制诊断，不替代主 RMSE。 |

## 四、轨迹基线与足球触球重置

| 编号 | 方法 | 公式 | 当前用途/结论 |
| --- | --- | --- | --- |
| T1 | 静止基线 | \(\hat x(t+\Delta t)=x(t)\) | 最低参照。 |
| T2 | Constant Velocity | \(\hat x(t+\Delta t)=x(t)+\hat v_t\Delta t\) | 保留为简单历史基线。\(\hat v_t\) 由起点前 0.2s 的中心化时间 OLS 估计，只读历史位置。 |
| T3 | 最近 1s 线性拟合 | \(\hat x(t+\Delta t)=x(t)+\hat v_{1s}\Delta t\) | 更平滑但当前误差高于短窗 CV。 |
| T4 | Constant Acceleration | \(v_T=clip_{\lVert\cdot\rVert\le v_{max}}(v+a\Delta t)\)；\(\hat x=x+\tfrac12(v+v_T)\Delta t\) | 裸 CA 噪声较大；新协议另以自由 \(\beta_a\) 的收缩 CA 与自由 \((\beta_v,\beta_a)\) 通用运动学比较。 |
| T5 | 严格因果速度 OLS | \(\hat v=\frac{n\sum t_kx_k-(\sum t_k)(\sum x_k)}{n\sum t_k^2-(\sum t_k)^2}\)（x/y 分别拟合） | 时间在每个 period 内中心化，去除重复/缺失，速度按向量模长截断。 |
| T6 | 足球在线 CV | \(\hat b(t+\Delta t)=b(t)+\hat v_b(t)\Delta t\) | 只使用预测起点之前球位置；属可在线使用的基线。 |
| T7 | 已观测触球重置 | \(\hat b(T)=b(t_{last\ touch})+\hat v_b(t_{last\ touch})(T-t_{last\ touch})\) | 使用预测窗内已发生的未来触球，只是回顾性误差上界诊断，**不得表述为在线预测**。 |

## 五、经验不确定性与评价指标

| 编号 | 指标 | 公式 | 解释 |
| --- | --- | --- | --- |
| E1 | 经验预测半径 | \(r_q(\Delta t)=Quantile_q(\{\lVert\hat x_n(T)-x_n(T)\rVert\}_{train})\) | \(q\in\{0.5,0.8,0.95\}\)；只用训练比赛残差估计，不是参数置信区间。 |
| E2 | 留出覆盖率 | \(Coverage_q=\frac1N\sum_n\mathbb{1}[e_n\le r_q]\) | 80% 半径只在留出覆盖率位于 75%–85% 时称为“80% 经验预测范围”。 |
| E3 | ADE | \(ADE=\frac{1}{NT}\sum_{n,t}\lVert\hat x_{nt}-x_{nt}\rVert\) | 全轨迹各时点平均误差。 |
| E4 | FDE | \(FDE=\frac1N\sum_n\lVert\hat x_{nT}-x_{nT}\rVert\) | 最终预测点平均误差。 |
| E5 | RMSE | \(RMSE=\sqrt{\frac1N\sum_ne_{nT}^2}\) | 对较大终点误差更敏感。 |
| E6 | 方向夹角误差 | \(\theta=\arccos\frac{\Delta\hat x\cdot\Delta x}{\lVert\Delta\hat x\rVert\lVert\Delta x\rVert}\) | 仅对非退化位移计算。 |
| E7 | 速度 MAE | \(MAE_v=\frac1N\sum_n|\lVert\Delta\hat x_n\rVert/\Delta t-\lVert\Delta x_n\rVert/\Delta t|\) | 比较预测与真实平均速度。 |
| E8 | 轨迹失效率 | \(MissRate=\frac1N\sum_n\mathbb{1}[e_{nT}>c]\) | 球员 \(c=2m\)，足球 \(c=5m\)；只看终点。 |
| E9 | 时间步超阈率 | \(StepExceed=\frac1{NT}\sum_{n,t}\mathbb{1}[e_{nt}>c]\) | 与轨迹失效率分开报告。 |
| E10 | 模型相对改善 | \(Improvement(B,M)=(RMSE_B-RMSE_M)/RMSE_B\) | 必须明确基线 \(B\)。当前 Phase 2 主结论使用通用运动学 \(B=M_{kin}\)，不是 CV。 |

## 六、盯人网络与网络指标

| 编号 | 指标 | 公式 | 证据边界 |
| --- | --- | --- | --- |
| N1 | 瞬时盯防代理边 | \(A_{ij}(t)=\mathbb{1}[d_{ij}\le R,\theta_{ij}\le\Theta,\lVert v_i\rVert\ge v_{min},\lVert v_j\rVert\ge v_{min}]\) | 默认 \(R=5m,\Theta=30^\circ,v_{min}=0.5m/s\)。低速时方向不可判，不生成边但明确计数。 |
| N2 | 累计盯防时长 | \(T_{ij}=\sum_tA_{ij}(t)\Delta t_t\) | 基于离散快照的时长近似，不是人工真值标注。 |
| N3 | 目标分配概率 | \(p_{ij}=T_{ij}/\sum_kT_{ik}\) | 反映防守者的代理关系时间如何分配。 |
| N4 | 归一化目标熵 | \(H_i=-\sum_jp_{ij}\log p_{ij}/\log N_{opp}\) | 高熵表示关系更分散，不代表防守质量更高。 |
| N5 | 防守者相似性 | \(S_{ab}=\frac{T_a\cdot T_b}{\lVert T_a\rVert\lVert T_b\rVert}\) | \(T_a,T_b\) 是两名防守者的目标-时长向量。 |
| N6 | 协同盯防时长 | \(C_{ab,j}=\sum_t\mathbb{1}[j=primary_a(t)=primary_b(t)]\Delta t_t\) | 两名防守者同时将同一进攻者标为主要目标的时长近似。 |

## 七、其他规则化模型

| 编号 | 模型 | 公式 | 边界 |
| --- | --- | --- | --- |
| R1 | 关键时刻规则分数 | \(Score(e)=\sum_k w_kI_k(e)+20\,xG(e)+\min[10,40\Delta IF(e)]\) | 其中进球 50、射门 10、失误后 15s 内形成射门 25、渐进传球 12、进入进攻三区 10、控球链最终射门 8、定位球 4。这是透明排序分，**不是机器学习概率**。 |
| R2 | 场面控制力变化 | \(\Delta IF(e)=mean_g|Adv_t(g)-Adv_{t-1}(g)|\) | 只在相邻观测场形状一致时计算；不是进球威胁的训练模型。 |
| R3 | L1 角色结构补位 | \(\hat o=(Z^TZ+\lambda I)^{-1}Z^TO\)；\(\hat x_{role}=centroid_{visible}+\hat o\) | 仅用 SkillCorner `is_detected=true` 遮罩样本学习位置组偏移。补位必须标记 `imputed=true`，是战术合理性估计，不是真实画外位置重建。 |

## 八、当前使用状态总结

| 模型 | 项目中的定位 |
| --- | --- |
| Pitch Control v2 | 当前默认空间控制模型 |
| Interaction Field v1 | 保留用于对照和回归验证 |
| 严格因果 Phase 2 | 当前防守位移候选模型；相对强运动学零假设为小幅正增量，但跨来源严格闸门未通过 |
| Phase 1 | 失败门槛记录，不删除、不宣称成功 |
| CV | 简单历史基线，不再是交互项的最终零假设 |
| 通用运动学 | 当前交互增量的主基线，学习速度收缩与历史加速度 |
| 裸 CA / 收缩 CA | 同样本基线阶梯；收缩 CA 优于裸 CA，但仍弱于通用运动学 |
| 触球重置 | 回顾性条件诊断，不是在线预测 |
| 盯人网络 | 中观/宏观结构描述层，暂无人工盯防真值 |
| 关键时刻分数 | 可复现的规则化研究索引，不是预测概率 |
| xG | 直接读取数据源字段，项目当前没有自训 xG 模型 |
| xT | 已实现 StatsBomb 事件动作链基线并完成整场留出；与 tracking 交互主线分层报告 |
| VAEP / EPV | 当前未进入本系统的验证主线，不列为已实现模型 |

## 九、主要代码来源

- `analytics/football_analytics/interaction_field/model.py`
- `analytics/football_analytics/interaction_field/pitch_control.py`
- `analytics/football_analytics/interaction_field/vector.py`
- `analytics/football_analytics/defensive_forces.py`
- `analytics/football_analytics/defensive_forces_phase2.py`
- `analytics/football_analytics/trajectory_baseline.py`
- `analytics/football_analytics/strong_kinematic_null.py`
- `analytics/football_analytics/causal_context.py`
- `analytics/football_analytics/touch_aware_ball.py`
- `analytics/football_analytics/marking_network.py`
- `analytics/football_analytics/metrics/key_moments.py`
