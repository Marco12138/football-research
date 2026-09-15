# 模型公式溯源：为什么是这个公式，它从哪里来

> 日期：2026-09-14
> 本文回答两个问题：**这个公式是怎么想到的？** **它参考了哪篇论文、借用了哪个领域的方法？**
> 文中所有文献均已逐条核实存在，关键引文已对照原文。第 7 节列出链接。

---

## 0. 先说结论

**这个公式不是从某一篇足球论文推出来的。**

它的直接来源，是导师会上"把引力方面的公式推一下"的类比建议。随后按足球直觉组装出若干作用项，再用线性回归拟合。**当时没有检索这类运动方程的文献**：仓库里现有的"文献对齐"（`docs/defensive-forces-phase1.md` 第 2 节）只引用了控球区域模型与数据驱动 ghosting，两者都不是描述球员加速度的运动方程。

回头核实后，结构上最接近的先例是：

| 层面 | 最接近的先例 |
| --- | --- |
| 整体框架 | 行人动力学的**社会力模型**（Helbing & Molnár 1995） |
| 足球中的阻力运动模型 | Fujimura & Sugihara 2005 |
| 足球中的防守者驱动项 | **攻防模型**（Brink et al. 2023；Narizuka & Yamazaki 2025） |
| 从数据识别作用项的拟合思路 | 候选项库上的回归（Brunton, Proctor & Kutz 2016） |
| 近距离软化 | N 体模拟中的 Plummer 软化 |

因此，对外的准确说法是：

> ✅ 我们采用一个**社会力类型**的防守行为模型，在强运动学基线之上检验空间作用项的净预测增量。
> ❌ 我们提出了足球引力模型。

"引力"只保留为帮助理解的直观类比。本项目可能的新意不在公式形式，而在评价方法上，见第 5 节。

---

## 1. 先分清三个版本的公式：代码里到底用的是哪一个

项目里目前有三个不同的"引力公式"在流通：

| 版本 | 出处 | 形式 | 是否实现 |
| --- | --- | --- | --- |
| ① 会议版 | 导师会议转写稿 | 软化幂律势 \(U\propto -r^{-1/2}\)，作用 \(\propto r^{-3/2}\) | **否** |
| ② 推导文档版 | `docs/model-derivation.md` 第 4、5 步 | \(U_{ij}=-G s_i m_j q_{ij}(r^2+\varepsilon^2)^{-p/2}\)，\(\mathbf F=-\nabla U\) | **否** |
| ③ **代码版** | `analytics/football_analytics/defensive_forces.py:556-557` | \(\mathbf F_k=\sum w\,\hat{\mathbf u}(\mathbf x_j-\mathbf x_i)\,g(d_{ij};s_k)\)，\(g(d;s)=\dfrac{1}{1+d/s}\) | **是** |

**代码版有三点与前两版不同：**

1. **作用大小直接由核函数给出，不经过势能求梯度。**代码里没有任何 \(U\)。
2. **衰减核是 \(1/(1+d/s)\)**，不是幂律，也不是社会力模型原文用的指数核。
3. **多个作用项带手工权重和排序**（`0.6/0.4`、威胁评分五项比例、取前 3 名、`0.62` 保护点），这些都不来自任何文献。

**一个值得知道的数学事实**：\(g(d;s)=\dfrac{s}{s+d}\) 在 \(d\to0\) 时有限（等于 1，所以不需要另加软化），在 \(d\gg s\) 时正比于 \(1/d\)。若把它当作纯中心力的大小，对应的势函数是

\[
U(d)=s\,\ln\!\left(1+\frac{d}{s}\right)+C ,
\]

即**软化的二维对数势**。二维平面上的牛顿引力正是 \(1/d\) 力、对数势，所以代码版在单纯的两点作用上恰好类似"二维引力"。但威胁对手项的权重还依赖对手到球、到球门的距离，并按排序取前 3 名，这些都破坏了中心性，所以整体模型**不能**写成某个势函数的梯度。

**需要同步的更正**：推导文档第 4、5 步分析的是版本 ②。该分析作为数学讨论仍然有效，但须注明它不是代码实现（已在该文档中加注）。

---

## 2. 逐项溯源

下表"代码形式"均指版本 ③。单因子增益取自强运动学零假设实验（Metrica / SkillCorner）。

| 作用项 | 代码形式（摘要） | 最接近的先例 | 相同之处 | 不同之处 / 借用了什么假设 | 单因子增益 |
| --- | --- | --- | --- | --- | ---: |
| 速度阻尼 | \(-\mathbf v\)；强零假设中并入 \(\beta_v\) | Helbing & Molnár 式 (2) 松弛项 \((v^0\mathbf e-\mathbf v)/\tau\)；Fujimura & Sugihara 与速度成正比的阻力；攻防模型 \(-\mathbf v/\tau\) | 都是"速度趋向某个期望值"的一阶松弛 | 社会力模型松弛向**朝目的地的期望速度**，我们松弛向零、目标方向另由锚点项承担；且 \(\beta_v\) 混入了速度估计器时滞，不能直接当作物理阻尼 | 并入基线 |
| 球 / 持球人吸引 | \(0.6\,g\,\hat{\mathbf u}_{球}+0.4\,g\,\hat{\mathbf u}_{持球人}\) | Helbing & Molnár 式 (6) 吸引效应；攻防模型中防守者指向进攻者的 \(\mathbf e_{da}\) | 指向目标对象的吸引方向 | 攻防模型用**恒定驱动力大小** \(f_d\)、只取方向，我们用距离衰减；`0.6/0.4` 无文献依据 | 0.28% / 0.16% |
| 威胁对手牵制 | 威胁评分排序取前 3 名，按评分加权的衰减吸引 | **未找到直接先例**。其中"到达代理"思想来自控球区域模型（Taki & Hasegawa 2000；Spearman et al. 2017） | — | 多对手、按评分排序并截断的吸引形式属于本项目自行设计 | 0.17% / 0.10% |
| 队友间距排斥 | \(\sum \hat{\mathbf u}(\mathbf x_i-\mathbf x_m)\,g^2\)，除以 \(\min(n-1,3)\) | Helbing & Molnár 式 (3) 排斥势 \(-\nabla V(b)\)，原文模拟取指数势；Couzin et al. 2002 的排斥区 | 近距离个体互相推开 | 原文等势线是沿运动方向拉长的椭圆（依赖对方速度），我们是圆形、平方衰减、带归一化 | 0.11% / 0.07% |
| 球门侧保护 | 指向 \(\mathbf x_{goal}+0.62(\mathbf x_{danger}-\mathbf x_{goal})\) | **攻防模型防守者方程中的指向球门项** \(\beta_d\mathbf e_{dg}\)；社会力模型式 (1) 朝目的地方向 | 防守者受"守住球门"方向驱动 | 攻防模型直接指向球门并与指向进攻者的方向加权合成；我们构造一个两者之间的保护点，比例 `0.62` 为手工设定 | **0.76% / 0.49%** |
| 阵型位置恢复 | 指向 \([\rho_r L,\ \mathrm{median}(y_{队友})]\) | 社会力模型式 (1) 朝目的地的期望方向 | 存在一个随时间变化的"目标位置" | 目标位置由位置组深度先验与队友横向中位数构造，属于本项目设计 | 0.37% / 0.29% |
| 距离衰减核 | \(g(d;s)=1/(1+d/s)\) | 社会力模型原文模拟用指数 \(e^{-b/\sigma}\)；N 体模拟用 Plummer 软化 \((r^2+\varepsilon^2)^{-3/2}\) | 近距离有限、远距离衰减 | **核函数族从未做过比较**，经验径向剖面 `radial_profile.csv` 也尚未查看 | — |
| 线性叠加 | 各项相加 | **Helbing & Molnár 式 (9) 明确写为假设**：“我们将假设它们的总效应是所有效应之和，就像力那样” | 同一假设 | 我们的数据给出温和反证：单因子增益之和 1.69%，全模型仅 1.10% | — |
| 拟合方式 | 在候选作用项上做分组岭回归 | Brunton et al. 2016（候选函数库上回归导数、稀疏选择）；Johansson et al. 2007（用视频追踪数据校准社会力参数） | 从轨迹数据反推作用项系数 | 我们是线性、总体层面、单步 1 秒终点预测，并以强运动学零假设为基线做留一比赛检验；攻防模型是逐事件积分方程、非线性优化 | — |

### 2.1 两处原文细节，对我们直接有用

**"力"是动机的度量，不是物理力。**社会力模型原文第 II 节写道：社会力"不是环境施加在行人身体上的力，而是描述行动动机的量……行人表现得**好像**受到外力作用"。这个概念源自 Lewin 1951 年社会心理学的场论。这就是"行为响应代理"这一说法的原始出处，引用时可以直接对应。

**视野各向异性。**原文式 (7) 引入方向权重：处在运动方向视野（角度 \(2\varphi\)）之外的作用乘以 \(0<c<1\)。原文**没有**明说"不满足牛顿第三定律"，但由于权重取决于每个人自己的运动方向，两人之间的作用天然不对称。引用时应这样表述，不能说原文写了。

这一点给了我们一个**有文献依据的可检验假设**：旋度检验中检出的非梯度成分（目前仅为线索），可能来自"防守者对身前与身后对手反应强度不同"。各向异性权重使作用不再只依赖相对位置，从而可以产生非梯度结构。这比"势能框架错了"更具体，也更容易检验。

### 2.2 原作者自己划定的适用范围

社会力模型原文表 I 把行为分为两类：**简单、标准情境下的自动反应**适合用社会力模型，**复杂、新情境下的决策**适合用决策理论模型。

如果把这个分类带到足球里，一个可检验的推论是：交互增益应当在"结构化、可预期"的防守移动中较大，在"需要临场决策"的对抗中较小。**这只是由原作者适用范围推出的假设，不是对我们现有分层结果的解释**——现有状态标签只看球的纵向位置，并不测量情境复杂度。

---

## 3. 与足球领域最接近的三篇工作对照

| | Brink et al. 2023；Narizuka & Yamazaki 2025 | 本项目 |
| --- | --- | --- |
| 研究对象 | 持球人与**最近一名**防守者，盘带事件 | **所有**防守者、所有锚点时刻 |
| 作用项 | 阻力、指向球门、指向对手 | 阻尼（并入基线）、球/持球人、威胁对手、队友、球门侧、阵型 |
| 防守者方程 | \(\dot{\mathbf v}_d=-\dfrac{\mathbf v_d}{\tau_d}+f_d\dfrac{\beta_d\mathbf e_{dg}+\mathbf e_{da}}{\|\beta_d\mathbf e_{dg}+\mathbf e_{da}\|}\) | 1 秒终点残差 \(=\sum_k\gamma_k hF_k\) |
| 作用大小 | **恒定**驱动力 \(f_d\)，只合成方向 | 随距离衰减 |
| 参数层级 | 逐事件、逐球员（用于刻画个人技能与风格） | 按位置组 × 状态（总体层面） |
| 求解方式 | 积分运动方程生成轨迹，非线性优化 | 线性岭回归 |
| 基线 | 无独立的运动学零假设 | 强运动学零假设 + 留一比赛 |
| 评价指标 | 归一化轨迹误差，阈值 0.1 | 留出比赛终点 RMSE 增量 |
| 数据 | MLS；J1 联赛 306 场 | 公开数据 13 场 |

**第三篇**是同一团队 2026 年 7 月的 Yamazaki et al.，提出的不是作用力公式，而是一条**行为原则**：防守者试图**最小化自己与进攻者未来的相对速度**，进攻者则设法抢先破坏这一目标。

这给了我们一个**竞争假设**：防守者是被对手"吸引"，还是在"匹配对手的速度"？两者对 1 秒位移的预测不同，可以在同一批留出样本上比较。

---

## 4. 这个公式从导师建议到代码的实际演变

按时间顺序如实记录，便于向两位导师说明：

1. **导师会议**：导师建议从"引力"角度推公式。学生以匀速外推为零假设，对残差做泰勒展开得到加速度，再按"作用 = 势能负梯度"写出软化幂律势（版本 ①）。
2. **Phase 1**：实现六个手工设计的作用项与线性拟合，环境滞后 0.8 秒。**失败**，保留为历史对照。
3. **Phase 2**：改为版本 ③ 的五类作用项，加入状态分组。相对匀速外推报告约 4.5% 改善。
4. **强运动学零假设**（2026-09-07）：基线加入可学习速度收缩与历史加速度后，交互项净增量降至约 1%。其中大部分原先被算作"引力"的改善，实际由运动学解释。
5. **推导文档**（2026-09-08）：写出版本 ②，用于检验势能结构假设。它讨论的是一个可能的模型，**不是**代码实现。
6. **本文**（2026-09-14）：首次系统检索同领域与跨领域先例。

---

## 5. 新意需要重新定位

**已有先例、不能算作本项目新意的：**

- 用运动方程与作用力描述球员运动（Fujimura & Sugihara 2005 起）；
- 防守者受"指向球门"和"指向进攻者"两个方向驱动（Brink et al. 2023）；
- 从追踪数据拟合这类作用参数（行人领域 Johansson et al. 2007；足球领域 Brink et al. 2023）；
- 把"力"解释为动机而非物理作用（Helbing & Molnár 1995；Lewin 1951）。

**可能是新意、但仍需与导师及更完整的文献检索确认的：**

1. 把社会力类型作用项从一对一盘带，扩展到**所有防守者、所有时刻**，并纳入多对手、队友与阵型锚点；
2. **在强运动学基线之上**测量这些作用项的净预测增量（约 1%），而非只报告轨迹拟合误差；
3. 评价方法本身：完整比赛留出、预注册、条件化对齐比较、供应商探测与重建口径。

**提醒**：第 1 条是否真的新，取决于是否已有团队做过多球员版本。本文只检索了最接近的工作，**不等于完整综述**。

---

## 6. 需要同步修正的地方

| 位置 | 问题 | 处理 |
| --- | --- | --- |
| `docs/defensive-forces-phase1.md:54` | 引为 Spearman 2018 "Beyond Ghosting"，**题目错误** | 已更正为 "Beyond Expected Goals" |
| `docs/model-derivation.md` 第 4、5 步 | 分析的是版本 ②，未说明不是代码实现 | 已加注 |
| 对外称呼 | "足球引力模型" | 改为"社会力类型的防守行为模型"或"空间交互位移修正" |
| 文献对齐 | 缺社会力模型与攻防模型 | 论文相关工作一节应补入第 2、3 节所列文献 |

---

## 7. 参考文献（均已核实）

**整体框架与跨领域先例**

1. Helbing, D., & Molnár, P. (1995). Social force model for pedestrian dynamics. *Physical Review E*, 51, 4282. https://doi.org/10.1103/PhysRevE.51.4282 ；预印本 arXiv:cond-mat/9805244（本文引文均对照此版原文）
2. Johansson, A., Helbing, D., & Shukla, P. K. (2007). Specification of the social force pedestrian model by evolutionary adjustment to video tracking data. *Advances in Complex Systems*, 10(supp02), 271–288. https://doi.org/10.1142/S0219525907001355
3. Couzin, I. D., Krause, J., James, R., Ruxton, G. D., & Franks, N. R. (2002). Collective memory and spatial sorting in animal groups. *Journal of Theoretical Biology*, 218(1), 1–11.
4. Brunton, S. L., Proctor, J. L., & Kutz, J. N. (2016). Discovering governing equations from data by sparse identification of nonlinear dynamical systems. *PNAS*, 113(15), 3932–3937. https://doi.org/10.1073/pnas.1517384113
5. Lewin, K. (1951). *Field Theory in Social Science*. Harper & Brothers.（经 Helbing & Molnár 原文参考文献 [25] 核实）
6. Plummer 软化形式 \(F=Gm_1m_2\mathbf r/(r^2+\varepsilon^2)^{3/2}\)：见 *Monthly Notices of the Royal Astronomical Society* 487(1), 1227 关于最优引力软化长度的论文。

**足球领域**

7. Fujimura, A., & Sugihara, K. (2005). Geometric analysis and quantitative evaluation of sport teamwork. *Systems and Computers in Japan*, 36, 49–58. https://doi.org/10.1002/scj.20254
8. Brink, et al. (2023). Measuring skill via player dynamics in football dribbling. *Scientific Reports*, 13, 19004. https://doi.org/10.1038/s41598-023-45914-6
9. Narizuka, T., & Yamazaki, I. (2025). Evaluating soccer player movements using the attacker-defender model. arXiv:2512.22596.
10. Yamazaki, I., Goto, H., Otoguro, K., Nishimori, H., Shiraishi, M., & Narizuka, T. (2026). A behavioral principle underlying attacker-defender interactions in soccer. arXiv:2607.05845.
11. Taki, T., & Hasegawa, J. (2000). Visualization of dominant region in team games and its application to teamwork analysis. *Computer Graphics International 2000*, 227–235.
12. Spearman, W., Basye, A., Dick, G., Hotovy, R., & Pop, P. (2017). Physics-based modeling of pass probabilities in soccer. *MIT Sloan Sports Analytics Conference*.
13. Spearman, W. (2018). Beyond expected goals. *MIT Sloan Sports Analytics Conference*.
14. Le, H. M., Carr, P., Yue, Y., & Lucey, P. (2017). Data-driven ghosting using deep imitation learning. *MIT Sloan Sports Analytics Conference*.
