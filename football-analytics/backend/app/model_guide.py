"""Reviewed bilingual concept cards; mathematical derivations are not empirical validation."""
from __future__ import annotations
from copy import deepcopy


def pair(zh: str, en: str) -> dict[str, str]:
    """Keep full parallel bodies, never translate scientific statements at runtime."""
    return {"zh-CN": zh, "en": en}


CHAPTERS = [
    {"id": "clock-audit", "title": pair("01 数据与时钟：先确认比较的是同一时刻", "01 Data and clocks: compare the same instant"),
     "concept": pair("事件时间、原生帧时间和加载行号不是同一个概念。先对齐半场与帧身份，再核对时间差。", "Event time, native frame time and loaded row index are different concepts. Match period and frame identity before checking clock differences."),
     "formula": ["δ = t_native(period, frame_id) − t_event  [s]", "clock_match = 1{|δ| ≤ ε}  only when the frame key is unique"],
     "symbols": pair("δ是时间差；ε是该审计协议的容差，不是任意挑的精度。重复帧键、缺失时间或非有限值必须另列状态，不能视为δ=0。", "δ is the clock difference; ε is the audit protocol tolerance. Duplicate frame keys, missing clocks and non-finite values receive separate statuses, never δ=0."),
     "derivation": [pair("用(半场,帧ID)建立映射；键唯一才能确定原生时间。行序号不能代替供应商帧ID。", "Index by (period, frame ID); only a unique key identifies native time. A row index is not a provider frame ID."),pair("对唯一匹配直接相减得到δ，按已登记ε分类。它是定义与数据审计规则，不是证明两套设备同步的定理。", "Subtract matched timestamps to obtain δ and apply the registered ε. This is a definition and audit rule, not a theorem proving device synchronization."),pair("比较最终进入评价的锚点×球员分母；加载帧数的异常比例不能直接当作评价样本异常比例。", "Audit the actual anchor-by-player evaluation denominator. An anomaly rate over loaded frames is not automatically an anomaly rate over evaluation samples.")],
     "application": pair("先判断某脚传球对应哪张追踪快照；状态转换来源也需核查，不能只对齐展示动画。", "Identify the tracking snapshot for a pass and audit the source of state transitions, not just animation alignment."),
     "boundary": pair("供应商重建位置不是实测位置；时间对齐也不证明位置准确。来源分开，未知预处理保留unknown。", "Provider-reconstructed coordinates are not direct detections; clock agreement does not establish spatial accuracy. Keep sources separate and unknown preprocessing explicit."),
     "report": "clock-audit", "target": "clock-audit-workspace", "source": "analytics/football_analytics/clock_audit.py:43"},
    {"id": "strong-baseline", "title": pair("02 强运动学基线：交互必须越过哪条线", "02 Strong kinematic baseline: the reference to beat"),
     "concept": pair("先用历史速度和加速度解释位移，再问空间特征是否增加整场留出信息。A、C、E是不同口径，不能只换分母而保留旧交互系数。", "Explain displacement using past velocity and acceleration before asking whether spatial features add whole-match held-out information. A, C and E are different specifications; changing a baseline requires refitting its interaction residuals."),
     "formula": ["x̂_K(t+h) = x(t) + h v(t) + β_v h v(t) + β_a h² a_past(t)/2 + b", "e_K = x_true(t+h) − x̂_K(t+h);   x̂_full = x̂_K + Σₖ θₖ h Fₖ(t)"],
     "symbols": pair("x单位米，h单位秒；v、a只用t及历史。β为训练折系数。A按位置组拟合K，交互按位置组×状态；C两臂均按位置组×状态；E另含训练折联合拟合的球门坐标系截距b。A/C中b=0。式中b须转换回同一坐标系。", "x is in metres and h in seconds; v and a use only information up to t. Coefficients are fitted on training folds. A uses position-group K and group-by-state interactions; C conditions both arms on group-by-state; E adds a jointly trained goal-coordinate intercept b. A/C set b=0; b must be transformed back to the prediction coordinates."),
     "derivation": [pair("以CV位置x+hv为参照，把真实终点减去CV，得到残差目标。设计列为hv与h²a/2，分别允许速度修正和加速度收缩。", "Subtract the CV endpoint x+hv from the true endpoint. Design columns hv and h²a/2 allow velocity correction and acceleration shrinkage."),pair("仅含标准化受罚列时，岭回归正规方程为(ZᵀWZ+αI)β=ZᵀWy，α>0保证唯一解。E另有不受惩罚的方向截距，使用对应分块惩罚矩阵，不把αI直接套到截距上。分格不足按原代码回退。", "For standardized penalized columns, ridge normal equations are (ZᵀWZ+αI)β=ZᵀWy; α>0 yields a unique solution. E additionally has unpenalized directional intercepts and uses a block penalty, not αI on those intercepts. Sparse cells retain existing fallbacks."),pair("CV对应βv=βa=b=0；裸CA对应βv=b=0、βa=1。这是模型嵌套，不证明某个模型在留出比赛更优。交互必须在同一基线的剩余残差上拟合。", "CV is βv=βa=b=0; raw CA is βv=b=0, βa=1. Nesting is algebraic, not proof of held-out superiority. Fit interactions to the residual of the exact same baseline.")],
     "application": pair("判断空间因素是否比纯运动学多解释一些位移；不把系数直接叫球员注意力或心理原因。", "Test incremental displacement information beyond kinematics; do not label coefficients as attention or psychological causes."),
     "boundary": pair("预测稳定不等于归因可识别；共线特征、训练口径与小样本必须一起报告。历史A结果仍是A，不自动升级为C或E。", "Stable prediction does not imply identifiable attribution. Report collinearity, fitting specification and small samples. Historical A findings remain A, not silently C or E."),
     "report": "target-feasibility", "target": "comparison-correction-section", "source": "analytics/football_analytics/strong_kinematic_null.py:220"},
    {"id": "directional-errors", "title": pair("03 轨迹与方向误差：改善来自哪里", "03 Trajectories and directional errors: where gains arise"),
     "concept": pair("在同一批有效样本上，将误差投影到朝本方球门的纵轴及其正交横轴。它是解释坐标约定，不是增加两套拟合系数。", "Use identical valid samples and project errors onto the defended-goal longitudinal axis and its orthogonal lateral axis. This is an interpretation convention, not two extra fitted coefficient sets."),
     "formula": ["e = x̂ − x_true;   MSE₂D = N⁻¹Σᵢ(e_ix² + e_iy²) = MSE_x + MSE_y  [m²]", "ΔMSE₂D = ΔMSE_x + ΔMSE_y;   RMSE₂D = √MSE₂D;   ‖Qe‖² = ‖e‖² if QᵀQ = I"],
     "symbols": pair("Q是由球队、半场及已知方向决定的正交变换；方向未知不猜。Δ为基线减候选，同一样本配对。负贡献保留，分母为零不算比例。", "Q is an orthogonal transform from known team/period direction; unknown direction is not guessed. Δ means baseline minus candidate on paired rows. Negative contributions remain; ratios with zero denominators are unavailable."),
     "derivation": [pair("展开二维欧氏范数平方并交换求和，即得MSE可加性。不能把RMSE_x与RMSE_y相加。", "Expand the squared Euclidean norm and interchange sums to obtain MSE additivity. RMSE_x and RMSE_y cannot be added."),pair("由QᵀQ=I，(Qe)ᵀ(Qe)=eᵀe，所以旋转保持总误差，不改变预测能力。", "Since QᵀQ=I, (Qe)ᵀ(Qe)=eᵀe. Rotation preserves total error and cannot improve prediction by itself."),pair("离线重建可用双侧观测，因果预测只用历史。两臂同样预处理并重新拟合，留出终点不平滑、不裁剪。", "Offline reconstruction may use observations on both sides; causal prediction uses history only. Refit both arms with identical preprocessing and never smooth or clip held-out targets.")],
     "application": pair("区分回撤方向与横向移动的残差；检查缺口、求导和重建是否改变结论。", "Separate longitudinal and lateral residuals and test whether gaps, differentiation or reconstruction change conclusions."),
     "boundary": pair("MSE改善率不是RMSE改善率。时间块重采样保持同帧球员共同进出，不能把行数当比赛数。", "MSE improvement is not RMSE improvement. Time-block resampling keeps same-frame players together; rows are not independent matches."),
     "report": "research-diagnostics", "target": "diagnostics-workspace", "source": "analytics/football_analytics/research_diagnostics.py:59"},
    {"id": "target-dynamics", "title": pair("04 目标动力学：目标与惯性怎样结合", "04 Target dynamics: combining targets and inertia"),
     "concept": pair("用结构锚点的凸组合表示候选目标，同时保留当前速度。模型是假设，不是已知球员意图。", "Represent a candidate target as a convex combination of structural anchors while retaining current velocity. This is a model assumption, not observed intent."),
     "formula": ["p* = Σₖ wₖ pₖ,  wₖ≥0, Σₖwₖ=1;   ẋ=v,   v̇=−γv+κ(p*−x)", "[x(t+h)−p*, v(t+h)]ᵀ = exp(hA)[x(t)−p*, v(t)]ᵀ;   A = [[0,1],[−κ,−γ]]"],
     "symbols": pair("γ单位s⁻¹，κ单位s⁻²；p*在预测窗内冻结，h单位秒。方程对每个坐标成立。w不是“看某对象的注意力百分比”。", "γ has units s⁻¹, κ s⁻²; p* is frozen over the forecast and h is in seconds. The equation applies coordinate-wise. w is not a percentage of attention to an object."),
     "derivation": [pair("令y=x−p*；冻结p*时，ẏ=v、v̇=−κy−γv，是常系数线性系统。", "Set y=x−p*. With p* frozen, ẏ=v and v̇=−κy−γv form a constant-coefficient linear system."),pair("矩阵指数满足d exp(hA)/dh=A exp(hA)，且exp(0A)=I，因而满足方程及初值。代码使用等价的过阻尼、临界、欠阻尼闭式以稳定计算。", "The matrix exponential satisfies d exp(hA)/dh=A exp(hA), with exp(0A)=I, hence solves the ODE and initial condition. Code uses equivalent overdamped, critical and underdamped closed forms."),pair("γ=κ=0退化为CV；κ=0但γ>0保留阻尼运动。数学可解不代表其目标假设符合足球轨迹。", "γ=κ=0 gives CV; κ=0 with γ>0 retains damped motion. Mathematical solvability does not validate the target assumption against football trajectories.")],
     "application": pair("在1、2、3秒比较结构目标与强运动学基线，并查看冻结环境的局限。", "Compare structural targets with strong kinematics at1,2,3seconds and examine frozen-environment limitations."),
     "boundary": pair("冻结未来目标、学习权重的边界解和共享参数代价都要诊断。不能把小κ解释为球员不看球。", "Audit frozen targets, boundary weight estimates and shared-parameter costs. A small κ does not mean a player ignores the ball."),
     "report": "target-feasibility", "target": "target-dynamics-workspace", "source": "analytics/football_analytics/target_dynamics.py:33"},
    {"id": "parameter-diagnostics", "title": pair("05 参数与环境：可拟合不等于可解释", "05 Parameters and environment: fitting is not identification"),
     "concept": pair("分别检查结构可识别性、有限样本精度与环境冻结代价。参数数值稳定不保证不同参数能被数据区分。", "Separate structural identifiability, finite-sample precision and the cost of freezing the environment. Stable fitted values do not guarantee distinguishable parameters."),
     "formula": ["L_profile(w) = min_(γ,κ,...) L(γ,κ,w,...);   J_ij = ∂ŷ_i/∂θ_j", "H_GN = 2JᵀWJ;   σ_min(J)=0 ⇒ at least one local first-order direction is unobserved"],
     "symbols": pair("J为预测对参数的雅可比；W为既定损失权重。H_GN是高斯牛顿近似，不是任意非线性损失的精确Hessian。", "J is the prediction Jacobian and W the fixed loss weights. H_GN is the Gauss–Newton approximation, not the exact Hessian of every nonlinear loss."),
     "derivation": [pair("局部扰动δθ时，预测变化约Jδθ。若Jδθ=0，则这一阶近似下输出不变，存在局部区分困难。", "For a local perturbation δθ, prediction changes approximately by Jδθ. If Jδθ=0, outputs are unchanged to first order, indicating local distinguishability problems."),pair("平方误差的二阶近似含δθᵀJᵀWJδθ。小奇异值意味着平坦方向，但不能单靠它声称任何样本量都不可识别。", "The quadratic error approximation contains δθᵀJᵀWJδθ. Small singular values indicate flat directions, not impossibility of identification at every sample size."),pair("剖面损失重优化其余参数；合成恢复检验估计器；块自助描述有限样本波动。环境oracle使用未来锚点，只是额外信息参照，并不保证误差一定更低。", "Profile loss reoptimizes other parameters; synthetic recovery checks the estimator; block resampling describes finite-sample variation. An environment oracle uses future anchors as a privileged-information reference, not a guaranteed lower error bound.")],
     "application": pair("判断阵型权重接近1究竟是明确证据，还是弱曲率下的边界解；不直接解释为战术偏好。", "Determine whether a near-unit formation weight is informative or a boundary solution under weak curvature, rather than a tactical preference."),
     "boundary": pair("oracle不是可部署预测，剖面平坦也不是没有真实战术结构。诊断与预测指标分开报告。", "An oracle is not deployable prediction; a flat profile is not evidence that tactical structure does not exist. Keep diagnostics separate from predictive metrics."),
     "report": "target-diagnostics", "target": "target-diagnostics-workspace", "source": "analytics/football_analytics/target_diagnostics.py"},
    {"id": "temporal-response", "title": pair("06 时间响应：线性与二次修正", "06 Temporal response: linear and quadratic corrections"),
     "concept": pair("固定空间特征，比较修正随预测时距的增长形式。共享系数与逐时距系数回答不同问题。", "Hold spatial features fixed and compare how corrections grow with forecast horizon. Shared and horizon-specific coefficients answer different questions."),
     "formula": ["δx̂(h) = g(h)Fθ;   g_linear(h)=h;   g_quadratic(h)=h²/2", "θ_shared = (Σ_h g_h² θ_h)/(Σ_h g_h²)  [common design/weights, full rank, no ridge only]"],
     "symbols": pair("θh指单独拟合y_h≈g_hFθh所得系数。若改定义为y_h≈Fηh，则分子是Σg_hηh。两种定义不能混写。实际代码还含等比赛权重、训练缩放与岭惩罚。", "θh is fitted separately using y_h≈g_hFθh. If instead y_h≈Fηh, the numerator is Σg_hηh. Do not mix definitions. Actual code additionally uses equal-match weights, training scaling and ridge penalties."),
     "derivation": [pair("在标注的简化条件下，逐时距正规方程为g_h²FᵀWFθh=g_hFᵀWy_h。", "Under the stated simplified conditions, the per-horizon normal equation is g_h²FᵀWFθh=g_hFᵀWy_h."),pair("对h求和，并与共享正规方程比较；公共满秩矩阵FᵀWF可消去，得到g²加权平均。", "Sum over h and compare with the shared normal equation. Cancel the common full-rank matrix FᵀWF to obtain the g²-weighted mean."),pair("因此长时距可能主导共享损失，但这不证明两个模型在3秒必然打平。该恒等式不直接等同实际带岭实现。", "Longer horizons may dominate shared loss, but this does not prove that models must tie at3seconds. This identity is not the exact ridge implementation." )],
     "application": pair("解释时间形状对照设计，报告各时距结果而不是只看一个终点。", "Interpret temporal-response experiments and report every horizon instead of a single endpoint."),
     "boundary": pair("看过结果后选择指数p只能称描述；力学解释需要额外验证，不能因二次较好就证明真实受力。", "Selecting an exponent after seeing results is descriptive. Better quadratic performance does not prove physical forces."),
     "report": "temporal-response", "target": "temporal-response-workspace", "source": "analytics/football_analytics/temporal_response.py:16"},
    {"id": "residual-crossfit", "title": pair("07 残差交叉拟合：谁看过这一行", "07 Residual cross-fitting: who has seen this row?"),
     "concept": pair("交互项既可拟合基线训练内残差，也可拟合内层留出残差。两者是不同学习流程，不可在同一结果上事后混用。", "Interactions can fit in-sample baseline residuals or inner-held-out residuals. These are different learning procedures, not interchangeable labels for one result."),
     "formula": ["r_i^OOF = y_i − K̂_(train minus B(i))(z_i);   Σ_b 1{i∈B_b}=1", "θ̂ = argmin_θ Σ_i w_i ‖r_i^OOF − g(h)F_iθ‖² + α‖Sθ‖²"],
     "symbols": pair("B(i)是训练集内部包含i的比赛或半场块；外层留出比赛始终不进入任何拟合。S为训练侧缩放，α为冻结规则的正则项。", "B(i) is an inner training match or period block containing i. The outer held-out match enters no fitting. S is training-derived scaling and α follows the frozen regularization rule."),
     "derivation": [pair("先按完整比赛分外层训练/测试；只在训练比赛内部建不相交的内层块。", "First split outer training/test by whole match, then form disjoint inner blocks inside training matches only."),pair("每次仅用补集拟合K，在当前块产生残差；检查每行恰好被内层留出预测一次。", "Fit K on the complement and produce residuals on the held block; verify exactly one inner-held-out prediction per row."),pair("交互用这些残差拟合，外层测试应用训练侧最终K和交互。它减少训练内残差适配，不保证无偏、独立或必然提升留出性能。", "Fit interactions to these residuals and evaluate the final training-side K and interaction on the outer test. This reduces in-sample residual adaptation but does not guarantee unbiasedness, independence or improvement." )],
     "application": pair("检查微小交互增益是否依赖基线已看过训练行；负结果并列保留。", "Check whether small interaction gains depend on a baseline seeing the same training rows; retain negative results alongside prior runs."),
     "boundary": pair("半场块并不是新比赛；3场比赛仍是3个比赛层推断单位。未执行的协议不能称已完成。", "Period blocks are not extra matches;3games remain3match-level inferential units. A protocol not executed is not a completed experiment."),
     "report": "residual-crossfit", "target": "residual-diagnostics-workspace", "source": "analytics/football_analytics/residual_diagnostics.py:14"},
    {"id": "passing-network", "title": pair("08 接应网络：连接瓶颈与线路邻近", "08 Passing networks: bottlenecks and lane proximity"),
     "concept": pair("同队球员是节点；当前位置定义距离图。连通半径、MST连接骨架与持球者的局部出球图是不同读数，不等于真实传球网络或最小割选择。", "Teammates are nodes and current positions define a distance graph. Connectivity radius, MST backbone and carrier-local outlets are distinct readings, not observed pass networks or min-cut choices."),
     "formula": ["r* = min{r : G_r connected} = max_(e∈MST) length(e)  [m]", "u* = clip(((d−b)·(r−b))/‖r−b‖²,0,1);   c = ‖d−b−u*(r−b)‖  [m]"],
     "symbols": pair("至少两个有效同队节点、完全无向欧氏图。b为球、r为当前接应位置、d为对手。身份缺失不拼接；b=r时本实现返回不可用。", "Assume at least two valid teammates and a complete undirected Euclidean graph. b is the ball, r the current receiver position and d an opponent. Missing identities are not stitched; b=r returns unavailable."),
     "derivation": [pair("令MST最长边为L，半径L图包含整棵树，故r*≤L。删去一条最长边得到两分量。", "Let L be the longest MST edge. The radius-L graph contains the tree, hence r*≤L. Remove a longest edge to form two components."),pair("若r<L还能连通，必有更短边连接两分量。换边将降低树总长度，与MST最小性矛盾，所以r*≥L，两者相等。最长边并列时都保留。", "If r<L still connects the graph, a shorter edge crosses the two components. Replacing the deleted edge lowers tree length, a contradiction. Thus r*≥L and equality holds. Retain all tied longest edges."),pair("线段距离最小化q(u)=‖d−b−u(r−b)‖²。求导得无约束投影；q为凸二次式，约束[0,1]下将投影截断即得最小值。", "Minimize q(u)=‖d−b−u(r−b)‖². Differentiation gives the unconstrained projection; convexity means clipping to[0,1] gives the segment minimum."),pair("两项证明只说明算法计算了什么。20米图可能不连通，全局最小割可能隔离一个人；不由此推断持球者应该传给谁。", "These proofs establish what the algorithms compute. A20m graph may disconnect and a global min-cut may isolate one player; neither identifies whom the carrier should pass to.")],
     "application": pair("先读定义，再查看起点/传球前/原事件的对照，检查对手邻近线路时仍传出的反例。", "Read the definitions, then compare origin/pre-pass/provider-event evidence and review passes recorded despite nearby defenders."),
     "boundary": pair("部分覆盖只是观测子图；r*变化不单由逼抢造成。原100例未核实；本轮24例Metrica不是其复现，不报告最佳传球准确率。", "Partial coverage is only an observed subgraph; changes in r* are not caused solely by pressing. The earlier100cases remain unverified. The24Metrica clips are not a replication or an optimal-pass accuracy study."),
     "report": None, "target": None, "source": "analytics/football_analytics/passing_structure.py:47"},
]


def get_model_guide(lang: str = "zh-CN", chapter: str = "strong-baseline") -> dict:
    """Return a localized immutable reading route; reject invented chapter identifiers."""
    language = "en" if lang == "en" else "zh-CN"
    def localize(value):
        """Localize only explicit bilingual dictionaries, preserving formulas and IDs."""
        if isinstance(value, dict):
            return value[language] if set(value) == {"zh-CN", "en"} else {k:localize(v) for k,v in value.items()}
        if isinstance(value, list): return [localize(v) for v in value]
        return value
    chapters = localize(deepcopy(CHAPTERS))
    index = next((i for i,c in enumerate(chapters) if c["id"] == chapter), None)
    if index is None: raise KeyError(chapter)
    current = chapters[index]
    current["report_url"] = (f"/api/football/research/reports/{current['report']}?lang={language}" if current["report"] else
        "/api/football/research/passing-network/artifacts/"+("report.en.md" if language == "en" else "report.md"))
    current["application_url"] = (f"/research/strong-kinematic-null?lang={language}#{current['target']}" if current["target"] else f"/research/passing-network?lang={language}")
    return {"lang":language,"chapters":chapters,"chapter":current,"previous":chapters[index-1] if index else None,
            "next":chapters[index+1] if index+1<len(chapters) else None}
