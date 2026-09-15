# 小范围研究诊断：方向、重建与单球员案例

## 〇、本次摘要

运行 `20260914-diagnostics-v1a`。基于 Metrica 3 场、SkillCorner 10 场，完成来源隔离的整场留出；新增方向 MSE、遮蔽重建、因果预处理敏感性与预定义案例，不改 Phase 2、RMSE 主指标或旧闸门。

## 一、数学模型与诊断

既有强基线与交互模型保持：

\[
\hat{\mathbf x}^{K_g}=\mathbf x+h\mathbf v+\beta_{v,g}h\mathbf v+\beta_{a,g}\frac{h^2}{2}\mathbf a_{past},\qquad
\hat{\mathbf x}^{full}=\hat{\mathbf x}^{K_g}+\sum_k\gamma_{k,g,s}\mathbf X_k.
\]

A 中交互系数在 K_g 的训练残差上拟合。C 先拟合状态条件化 K_gs，再拟合它的训练残差，不能混用旧系数。C 是探索性规格诊断，不是已冻结主配置。没有新增横纵两套拟合系数。

固定球场轴，不是沿瞬时速度的切向/法向：s=sign(goal_x−52.5)，R=diag(s,s)，点 q=R(x−[52.5,34])，向量 u'=Ru。x正向沿长轴朝本方球门，y取其正交方向（原生数组坐标系的正90度方向）。RᵀR=I，范数不变。Game 3 优先采用 EPTS 首半场方向并核验与因果校准一致；其余复用开场标定，标定帧不评价，未知不猜。

\[
\mathbf e=\hat{\mathbf x}-\mathbf x_{true},\quad
MSE_x=\frac1N\sum_i e_{ix}^2,\quad MSE_y=\frac1N\sum_i e_{iy}^2,\quad MSE_{2D}=MSE_x+MSE_y.
\]
\[
d_{ik}=e_{K,ik}^2-e_{full,ik}^2,\quad \Delta_{2D}=\bar d_x+\bar d_y,\quad c_x=\bar d_x/\Delta_{2D},\quad RMSE_{2D}=\sqrt{MSE_{2D}}.
\]

MSE与绝对改善单位m²，偏差/RMSE单位m。方向贡献允许负数，零分母为空。MSE改善率与RMSE改善率分开，方向RMSE不可相加。所有两臂及两种预处理使用相同行哈希。

平滑样条为每坐标最小化：
\[
\min_f\sum_j w_j[z_j-f(t_j)]^2+\lambda\int[f''(t)]^2dt.
\]
时间仅中心化，不缩放，一二阶导数保持m/s与m/s²。linear/cubic/smoothing为双侧事后重建；causal_local只用缺口前历史。lambda候选0.01/1，历史局部窗0.4/1s，由外折训练比赛的遮蔽位置损失选择。测试目标坐标不平滑、不裁剪。真实导数仅为完整供应商轨迹的局部二次参考；合成线性/恒加速度/正弦轨迹另列，噪声SD固定0与0.05m。

未增加归因可识别性主张。分项只是既有岭系数对应的位移修正，存在共线性，不能解释真实心理动机。

## 二、数据、冻结与划分

- 生效 A 协议的冻结提交：`a044a540ca5d5df86ad242dc2bc308538c3ca096`，2026-09-07T02:20:07+08:00；9月12日 C 协议仍待冻结。本轮追加 v1 与 v1a 不覆盖它们。
- 主时距1.0s，Metrica原生25Hz，SkillCorner10Hz；Games1/2含显式秒时间，Game3依据原生帧号和元数据帧率换算时间。时距核验没有排除行，但这不表示坐标无缺失。
- 当前共同有效评价量：450168球员-锚点；独立单位为 Metrica 3 场、SkillCorner 10 场，不是几十万独立样本。
- 归档各外折训练选尺度均为index2；逐折训练ID与未见留出比赛标记核验后复用，岭惩罚10。两种预处理均在训练折重新拟合。
- 供应商平滑参数unknown；二次平滑可能改变处理口径。Metrica缺检测标记记unknown；SkillCorner分别记录is_detected与供应商重建，不把22个坐标叫22个真实探测。
- `raw_input_audit.json` 是原始文件审计，`data_audit.json` 是适配后矩阵审计。保留原文件hash，不复制大型追踪文件。
- 折内2000次10秒时间块重采样，块分半场且同帧球员整体进出。区间是比赛内描述性稳定性，不包含供应商系统误差；尤其不以3场Metrica宣称比赛总体置信区间。

## 三、工程与接口

独立数学模块：`analytics/football_analytics/research_diagnostics.py`、`reconstruction_diagnostics.py`；真实运行入口 `scripts/run_research_diagnostics.py`；原始审计 `scripts/audit_diagnostic_inputs.py`。现有研究页追加三个结果区及案例查看，没有重构比赛页。

接口前缀 `/api/football/research-diagnostics`：列出run、读取结果、读取case（默认盲化）、保存reviews、下载允许列表内CSV/PNG。run UUID是analysis_id，revision=1，case_id绑定来源/比赛/稳定ID/半场/时间。复用ModelFeedbackRecord与AnalysisRepository，扩展字段存入原有JSON，不迁移数据库。

两导师首次评价隐藏模型名称、分项、得分和极端组，案例列表顺序独立于抽样组。本人初评前服务端拒绝展开；初评不可覆盖。导师编号仅为本地工作流标识，不是身份认证；还没有完成真实双盲研究。

## 四、结果与边界

### 4.1 事前问题与判据

本轮问增量沿哪个固定方向体现、预处理改变是否移动答案。它不是检验新通过阈值。沿用旧RMSE闸门，新增MSE分解、case可读性与光滑图表不会使闸门通过。v1a是在v1结果已可见后形成的执行补充，不追认确认性。

### 4.2 A逐场留出（rate为小数，不是百分数字符）

| source | match_id | sample_count | baseline_rmse_2d | candidate_rmse_2d | gain_mse_x | gain_mse_y | gain_rmse_rate |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Metrica | sample-game-1 | 28313 | 0.688431 | 0.677401 | 0.012404 | 0.002661 | 0.016022 |
| Metrica | sample-game-2 | 28775 | 0.742601 | 0.734222 | 0.008471 | 0.003903 | 0.011283 |
| Metrica | sample-game-3 | 38340 | 0.773986 | 0.769115 | 0.003896 | 0.003621 | 0.006293 |
| SkillCorner | 1886347 | 36820 | 0.741253 | 0.733539 | 0.007525 | 0.003852 | 0.010407 |
| SkillCorner | 1899585 | 33730 | 0.770056 | 0.762502 | 0.008713 | 0.002863 | 0.009809 |
| SkillCorner | 1925299 | 39450 | 0.678545 | 0.670766 | 0.006374 | 0.004123 | 0.011465 |
| SkillCorner | 1953632 | 36040 | 0.745352 | 0.741621 | 0.002246 | 0.003302 | 0.005006 |
| SkillCorner | 1996435 | 35910 | 0.738768 | 0.730410 | 0.009505 | 0.002775 | 0.011314 |
| SkillCorner | 2006229 | 36440 | 0.737499 | 0.732633 | 0.003991 | 0.003161 | 0.006597 |
| SkillCorner | 2011166 | 31200 | 0.777591 | 0.771014 | 0.006897 | 0.003289 | 0.008459 |
| SkillCorner | 2013725 | 36530 | 0.777859 | 0.771567 | 0.006750 | 0.002999 | 0.008089 |
| SkillCorner | 2015213 | 37190 | 0.761450 | 0.753885 | 0.007811 | 0.003653 | 0.009935 |
| SkillCorner | 2017461 | 31430 | 0.782285 | 0.772913 | 0.011141 | 0.003434 | 0.011980 |

### 4.3 分来源折均与预处理敏感性

下表为等权比赛均值，不跨来源合池；longitudinal_share是折均绝对方向改善之比，不是作用因果占比。

| source | comparison | preprocessing | baseline_rmse_2d | candidate_rmse_2d | gain_rmse_rate | gain_mse_x | gain_mse_y | longitudinal_share |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Metrica | A | causal_0.4s | 0.827320 | 0.817248 | 0.012327 | 0.011464 | 0.004909 | 0.700154 |
| Metrica | A | original_0.2s | 0.735006 | 0.726913 | 0.011200 | 0.008257 | 0.003395 | 0.708626 |
| Metrica | C_exploratory | causal_0.4s | 0.824422 | 0.814653 | 0.011992 | 0.010327 | 0.005514 | 0.651939 |
| Metrica | C_exploratory | original_0.2s | 0.732450 | 0.724579 | 0.010922 | 0.007453 | 0.003852 | 0.659269 |
| SkillCorner | A | causal_0.4s | 0.858222 | 0.849497 | 0.010175 | 0.010227 | 0.004677 | 0.686211 |
| SkillCorner | A | original_0.2s | 0.751066 | 0.744085 | 0.009306 | 0.007095 | 0.003345 | 0.679598 |
| SkillCorner | C_exploratory | causal_0.4s | 0.854724 | 0.846301 | 0.009864 | 0.009768 | 0.004565 | 0.681500 |
| SkillCorner | C_exploratory | original_0.2s | 0.748115 | 0.741412 | 0.008972 | 0.006711 | 0.003275 | 0.672010 |

原0.2s处理下，A的纵向贡献约占Metrica 71%、SkillCorner 68%。这是球场轴误差分解，不等同加减速/转向分解，也不是“球比人重要”。0.4s窗下相对改善略大，但两臂绝对RMSE更差，不能据此升级算法。C结果仅作匹配残差重拟合的探索性对照。

`directional_errors.csv`另有逐状态、位置组、有符号偏差和区间；不足记录保留。状态名称只是既有球纵向带与转换窗口规则，并非人工确认压迫。

### 4.4 同掩码遮蔽重建

312个固定缺口，4种方法，1248条留出方法记录。下表与网页一致，先等权平均片段MSE再开方；不是直接平均片段RMSE。同来源、同掩码比较；已选片段共0条失败记录。资格筛选限制了适用总体，不能由此推断任意缺失片段都能重建。

| 来源 | 方法 | 缺口秒 | 片段数 | 失败数 | 等片段MSE开方m | 速度参考误差m/s | 加速度参考误差m/s² |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Metrica | causal_local | 0.2 | 24 | 0 | 0.244766 | 0.524828 | 1.618517 |
| Metrica | causal_local | 0.4 | 24 | 0 | 0.471125 | 0.684174 | 1.689354 |
| Metrica | causal_local | 1.0 | 24 | 0 | 1.415932 | 1.221996 | 1.871325 |
| Metrica | cubic | 0.2 | 24 | 0 | 0.005151 | 0.060759 | 0.923940 |
| Metrica | cubic | 0.4 | 24 | 0 | 0.010731 | 0.054809 | 0.662255 |
| Metrica | cubic | 1.0 | 24 | 0 | 0.036581 | 0.087159 | 0.676671 |
| Metrica | linear | 0.2 | 24 | 0 | 0.010964 | 0.096360 | 1.623034 |
| Metrica | linear | 0.4 | 24 | 0 | 0.030726 | 0.151244 | 1.503460 |
| Metrica | linear | 1.0 | 24 | 0 | 0.150286 | 0.332198 | 1.491423 |
| Metrica | smoothing | 0.2 | 24 | 0 | 0.020483 | 0.058947 | 0.560867 |
| Metrica | smoothing | 0.4 | 24 | 0 | 0.019679 | 0.063546 | 0.575557 |
| Metrica | smoothing | 1.0 | 24 | 0 | 0.089199 | 0.136306 | 0.743138 |
| SkillCorner | causal_local | 0.2 | 80 | 0 | 0.023973 | 0.174430 | 0.845867 |
| SkillCorner | causal_local | 0.4 | 80 | 0 | 0.058803 | 0.280066 | 1.041076 |
| SkillCorner | causal_local | 1.0 | 80 | 0 | 0.326064 | 0.746275 | 1.521762 |
| SkillCorner | cubic | 0.2 | 80 | 0 | 0.006868 | 0.031769 | 0.333360 |
| SkillCorner | cubic | 0.4 | 80 | 0 | 0.009482 | 0.034713 | 0.375458 |
| SkillCorner | cubic | 1.0 | 80 | 0 | 0.025156 | 0.061207 | 0.383254 |
| SkillCorner | linear | 0.2 | 80 | 0 | 0.019794 | 0.076389 | 1.510867 |
| SkillCorner | linear | 0.4 | 80 | 0 | 0.047608 | 0.161664 | 1.495190 |
| SkillCorner | linear | 1.0 | 80 | 0 | 0.192274 | 0.394554 | 1.518322 |
| SkillCorner | smoothing | 0.2 | 80 | 0 | 0.013832 | 0.019897 | 0.282024 |
| SkillCorner | smoothing | 0.4 | 80 | 0 | 0.021430 | 0.030431 | 0.324424 |
| SkillCorner | smoothing | 1.0 | 80 | 0 | 0.063272 | 0.097475 | 0.446787 |

三次穿点样条的误差很小，说明它能接近这些供应商已处理轨迹上的遮蔽坐标，不代表原始身体位置真值准确。双侧重建用未来端点，不能部署为因果预测输入。惩罚平滑在部分导数参考误差上更小，不能因此宣称更接近真实加速度。

### 4.5 单球员与导师复核

每来源计划8例状态分层随机代表样本+最大2例/最小2例极端诊断，实际共24例，生成时全部待导师复核。固定4秒片段至少3锚点，极端排序依据片段平均配对平方改善，排除重叠及每场超额；不是单帧幸运值。资格池、掩码与代表清单在预测前已保存hash，极端组明确结果驱动。

| source | match_id | player_id | period | start_time | sampling_group | case_id |
| --- | --- | --- | --- | --- | --- | --- |
| Metrica | sample-game-3 | Away-Player26 | 2 | 3628.0 | representative | 7c658847438868db16fb |
| Metrica | sample-game-2 | Home-10 | 1 | 2516.0 | representative | bec52ee762a5945e7af6 |
| Metrica | sample-game-1 | Home-5 | 1 | 952.0 | representative | 9f35881457bb3bc69f6d |
| Metrica | sample-game-1 | Home-7 | 2 | 4552.0 | representative | 0ca2967e0452d27975c5 |
| Metrica | sample-game-2 | Away-15 | 1 | 900.0 | representative | fbcf7613fd6633cbc679 |
| Metrica | sample-game-2 | Away-23 | 1 | 648.0 | representative | 6b9ce3159ac8c89eb0bc |
| Metrica | sample-game-3 | Home-Player8 | 1 | 1056.0 | representative | a240307ec89a43b2b372 |
| Metrica | sample-game-1 | Away-15 | 2 | 3948.0 | representative | b3c25af6151153ea136e |
| SkillCorner | 2011166 | 50977 | 1 | 156.0 | representative | dfe992a06d5cecbfa329 |
| SkillCorner | 1886347 | 38673 | 1 | 656.0 | representative | a0e1794eee01829d9f47 |
| SkillCorner | 1886347 | 33697 | 1 | 2408.0 | representative | 6247984b0932eef0b446 |
| SkillCorner | 1886347 | 51649 | 1 | 2168.0 | representative | ed899653d9bff17a9c3c |
| SkillCorner | 2017461 | 14736 | 1 | 884.0 | representative | 485866427df33986abf7 |
| SkillCorner | 1925299 | 560989 | 1 | 1220.0 | representative | 22c4b63c9ae34473306b |
| SkillCorner | 1925299 | 560987 | 1 | 880.0 | representative | b8c27cf043c597127bb0 |
| SkillCorner | 1899585 | 799092 | 2 | 3080.0 | representative | 3c5b0322d0bf30122dd6 |
| Metrica | sample-game-2 | Home-7 | 2 | 3020.0 | largest | c756eeb36ab9bf006e16 |
| Metrica | sample-game-2 | Home-8 | 1 | 2668.0 | smallest | f09d09425b2cb8c6979a |
| Metrica | sample-game-1 | Home-10 | 1 | 1736.0 | largest | 51edfe533901f4a7e0d3 |
| Metrica | sample-game-1 | Home-8 | 1 | 1408.0 | smallest | ace36be3f6c59513adc2 |
| SkillCorner | 1953632 | 51668 | 2 | 3164.0 | largest | 1b793aa67ed612a18b6b |
| SkillCorner | 1996435 | 18573 | 2 | 3680.0 | smallest | 4de3cc21710a463f9616 |
| SkillCorner | 2015213 | 957737 | 2 | 5560.0 | largest | 9d6c91321802c3dda17d |
| SkillCorner | 1953632 | 34423 | 2 | 3940.0 | smallest | 844053a16fdf8b3e2efe |

八类主/辅分类见review_template和协议。无真实人工评价，一致率/kappa为空。若真实双人评价足够，κ=(P_o−P_e)/(1−P_e)，P_e=Σ_c p_1c p_2c；仍受小样本与分类基率影响。测试数据库中的自动化保存不计研究证据。

## 五、本次没有做什么

- 不修改Phase2六力结构、主指标、默认模型或旧通过阈值；C待冻结，未执行严格环境置换、九场新复现或新kernel。
- 只执行1s预测时距与0.2/0.4/1s遮蔽缺口，没有扩成多时距模型筛选；历史窗0.4s是固定敏感性，不是寻找最优窗。
- 没有独立光学真值或供应商平滑核；原数据导数只作参考，Metrica无检测标记不被补成true。
- 未完成两导师真实复核、身份认证或对抗性盲化安全；成功/失败原因仍待核实，不自动填。
- 没有全新匹配算法、360匿名补轨迹、数据库迁移、公网部署或更换现有8012服务。

## 六、下一步与复现

先请两位导师独立完成24例初评，检查负面案例是否更多指向状态/锚点还是轨迹处理；再结合已有严格置换协议判断下一步，不因案例“看起来合理”宣布交互有效。

```bash
python -m pip install -e '.[research,test]'
python scripts/run_research_diagnostics.py --run-id NEW_UNIQUE_RUN_ID
python scripts/audit_diagnostic_inputs.py outputs/research_diagnostics/NEW_UNIQUE_RUN_ID
python scripts/summarize_research_diagnostics.py outputs/research_diagnostics/NEW_UNIQUE_RUN_ID
python -m pytest -rs
```

新run拒绝覆盖。固定文件来源/代码/参数/抽样hash见manifest；协议补充与执行复核见同目录verification.json。原始数据留在data/downloads，不上传大型原始文件。

来源说明：[Metrica](https://github.com/metrica-sports/sample-data)、[SkillCorner](https://github.com/SkillCorner/opendata)；平滑目标函数使用[SciPy官方实现](https://docs.scipy.org/doc/scipy/reference/generated/scipy.interpolate.make_smoothing_spline.html)。
