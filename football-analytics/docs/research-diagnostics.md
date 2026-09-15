# 方向、轨迹重建与单球员案例诊断

## 当前结果

本轮是追加式探索诊断，不更换 Phase 2、RMSE 主指标或冻结门槛。完整逐场结果见
[运行报告](../outputs/research_diagnostics/20260914-diagnostics-v1a/report.md)，
[执行与一致性校验](../outputs/research_diagnostics/20260914-diagnostics-v1a/verification.json)。

已运行 Metrica 3 场、SkillCorner 10 场整场留出，分别为 95,428 与 354,740 个共同有效球员锚点；主时距 1 秒。比赛是推断单位，球员行不是独立比赛。

| 来源 | 强基线 RMSE | 交互模型 RMSE | 相对强基线的 RMSE 改善 | 纵向绝对 MSE 改善 | 横向绝对 MSE 改善 |
| --- | --- | --- | --- | --- | --- |
| Metrica 留出折均 | 0.735006 m | 0.726913 m | 1.1200% | 0.008257 m² | 0.003395 m² |
| SkillCorner 留出折均 | 0.751066 m | 0.744085 m | 0.9306% | 0.007095 m² | 0.003345 m² |

各列分别按比赛等权平均，未跨来源合池；平均改善率不等于用两列平均 RMSE 再求比。纵向改善占总绝对 MSE 改善约 71%/68%，它是固定球场轴分解，不是切向/法向，也不是“球与人的作用占比”。把历史速度窗从 0.2 秒改为预定义的 0.4 秒并重新拟合两臂后，相对增量略升，但两臂绝对 RMSE 均变差。因此没有升级预处理算法。

负面结果未删除：A 口径下 Metrica Game 3 的 `box_defense` 在 2,030 个留出锚点上，RMSE 相对强基线恶化 0.0723%，绝对 MSE 改善为 −0.001042 m²；另有三条分组记录的纵向改善为负。历史局部拟合在 Game 3 的一个 1 秒遮蔽片段位置 RMSE 达 6.480415 m，该片段及其参数选择均保留。计算成功不等于重建准确。

## 生效口径与数学定义

已核实原 A 协议冻结提交 `a044a540ca5d5df86ad242dc2bc308538c3ca096`。A 的强运动学基线为位置组条件化的 $K_g$，交互系数在其训练残差上按位置组与状态拟合。C 先拟合 $K_{gs}$，再拟合相匹配残差；2026-09-12 的 C 协议仍待冻结，本轮只作为探索性敏感性，不替代 A。

$$
\hat{\mathbf{x}}_{K_g}=\mathbf{x}+h\mathbf{v}
+\beta_{v,g}h\mathbf{v}+\beta_{a,g}\frac{h^2}{2}\mathbf{a}_{past},
\qquad
\hat{\mathbf{x}}_{full}=\hat{\mathbf{x}}_{K_g}+\sum_k\gamma_{k,g,s}\mathbf{X}_k.
$$

$\mathbf X_k$ 是既有力项乘时距后的位移修正特征，没有新增两套横纵拟合系数。

采用 105×68 米模型坐标，$s=\operatorname{sign}(goal_x-52.5)$，$R=\operatorname{diag}(s,s)$；点坐标变为 $R(\mathbf{x}-[52.5,34])$，速度、误差和作用分量变为 $R\mathbf{u}$。纵向正向指向本方球门，横向取原生数组坐标中的正交正方向，$R^TR=I$。

$$
\mathbf e=\hat{\mathbf x}-\mathbf x_{true},\quad
MSE_x=N^{-1}\sum_i e_{ix}^2,\quad
MSE_y=N^{-1}\sum_i e_{iy}^2,\quad
MSE_{2D}=MSE_x+MSE_y.
$$
$$
d_{ik}=e_{K,ik}^2-e_{full,ik}^2,\quad
\Delta_{2D}=\bar d_x+\bar d_y,\quad
RMSE_{2D}=\sqrt{MSE_{2D}}.
$$

负贡献保留，零分母缺失，方向 RMSE 不相加。区间为 2,000 次、10 秒、分半场整块重采样；同帧球员整体进入/退出。它描述比赛内稳定性，不覆盖供应商误差或三场比赛之外的总体不确定性。

## 轨迹处理证据

- 312 个预定义缺口，四种方法共 1,248 条留出结果。所有方法使用相同掩码，参数只在其他训练比赛选择；本次符合资格的片段无计算失败，不代表任意片段可重建。
- 线性插值、穿点三次样条、惩罚平滑样条使用缺口两侧观测，标为 `offline_reconstruction`；局部二次拟合只用历史，标为 `causal_prediction`。
- 平滑样条逐坐标求解 $\min_f\sum_jw_j[z_j-f(t_j)]^2+\lambda\int[f''(t)]^2dt$。时间中心化且不缩放，导数单位保持 m/s、m/s²；候选 $\lambda\in\{0.01,1\}$，历史窗候选 0.4/1 秒。
- 真实数据导数只称参考估计。另有 25/10 Hz 解析轨迹、预定义 0/0.05 米噪声的独立合成实验，不能与真实比赛误差混报。
- Games 1/2 使用秒时间字段；Game 3 时间由原生帧号和元数据 25 Hz 换算，不冒称逐帧原始时间戳。Game 3 球门方向优先用明确元数据，并要求与旧模型因果标定一致，否则中止。
- SkillCorner 有稳定身份但含供应商重建坐标。重建遮蔽实验要求完整检测上下文；原 A 预测评价保留既有口径，并记录检测标记。Metrica 缺少检测标记记 unknown，不自动置 true。两来源供应商平滑参数均未知。
- 原始审计中 SkillCorner 有效半场时间记录内，空球员坐标帧占每场 18.96%–34.20%；有限坐标的检测占比为 51.16%–65.80%。固定 10 Hz 时间网格不能消除这种坐标覆盖缺口。
- 原始文件审计与适配后审计分开保存。没有重复、乱序记录不等于坐标无缺失，更不等于无噪声真值。未对 StatsBomb 360 匿名快照补轨迹。

## 案例与真实人工复核

固定种子 20260914；每来源 8 例状态分层代表样本与 4 例极端诊断，共 24 例。代表清单、候选池及掩码先于预测保存哈希。极端按 4 秒片段平均配对平方改善排序，稳定破同分，排除时间重叠并限制每场配额。极端案例不是有效率估计样本。

两个导师编号分别提交不可覆盖的首次评价，隐藏模型名、得分及极端组；完成本人初评后才能展开作用项。首次评价分类：数据/身份、平滑/求导、急停急转、状态不明、锚点偏差、交互偏差、未观测情境、无法判断。可填辅助分类、依据、证据时间和过度解释判断。分类是待核实解释。

当前 24 例全部待真实复核，48 条双导师评价模板为空。没有人工数据就不计算一致率或 kappa；测试保存使用独立 QA 数据库，不计入研究证据。导师编号只是本地工作流标识，尚无账户认证，不能声称完成对抗性双盲。

## 文件与接口

| 文件入口 | 职责 |
| --- | --- |
| `analytics/football_analytics/research_diagnostics.py:59` | 坐标、方向指标、区块区间、A/C 残差拟合、案例与一致率 |
| `analytics/football_analytics/reconstruction_diagnostics.py:22` | 四种重建、时间审计、参考导数与失败记录 |
| `scripts/run_research_diagnostics.py:202` | 真实训练/留出、先抽样再预测、哈希及输出 |
| `scripts/audit_diagnostic_inputs.py:20` | 原始文件审计，不用清洗后数组冒充原始质量 |
| `scripts/summarize_research_diagnostics.py:21` | 从冻结输出生成完整六节报告 |
| `scripts/verify_research_diagnostics.py:29` | 追加执行证据、冻结文件与数值一致性校验 |
| `backend/app/api/research_diagnostics.py:19` | 新增诊断接口与服务端首次盲化 |
| `backend/app/main.py:65` | 注册诊断路由，原分析接口不变 |
| `frontend/templates/strong_null_research.html:107` | 原研究页追加诊断入口 |
| `frontend/templates/research_diagnostics.html:1` | 三个结果区与案例复核 |
| `frontend/static/js/research-diagnostics.js:1` | 过滤、案例播放、独立终点放大与评价保存 |
| `frontend/static/css/research-diagnostics.css:1` | 桌面/移动布局 |
| `pyproject.toml:24` | 可选 research 依赖 |
| `tests/test_research_diagnostics.py:1` | 数学、时间、因果、抽样与元数据测试 |
| `tests/test_research_diagnostics_api.py:1` | 绑定、盲化、保存、错误路径与原页面测试 |
| `tests/research_diagnostics_browser.cjs:1` | 真页面过滤、播放、下载、盲评与移动尺寸验收 |

接口前缀 `/api/football/research-diagnostics`：`GET /`、`GET /{run_id}`、`GET /{run_id}/cases/{case_id}`、`POST /{run_id}/cases/{case_id}/reviews`、`GET /{run_id}/files/{filename}`。复用原人工评价存储的 JSON 字段，不迁移数据库。`analysis_id` 是诊断 run UUID，`revision=1`，并绑定 `case_id`。

结果目录包含用户要求的五张 CSV、逐样本 Parquet、4 张图、原始/适配后审计、参数选择、合成诊断、24 个案例 JSON、manifest、报告及执行校验。完整路径和 SHA-256 见该 run 的清单。

## 运行与验证

在项目目录运行：

```bash
python -m pip install -e '.[research,test]'
python scripts/run_research_diagnostics.py --run-id NEW_UNIQUE_RUN_ID
python scripts/audit_diagnostic_inputs.py outputs/research_diagnostics/NEW_UNIQUE_RUN_ID
python scripts/summarize_research_diagnostics.py outputs/research_diagnostics/NEW_UNIQUE_RUN_ID
NODE_BINARY=/path/to/node python -m pytest -rs
```

本机实际运行使用 `runtime-venv-20260812/bin/python`，完整绝对命令写入运行 `verification.json`。没有数据时需先按现有数据目录说明准备三个 Metrica 与十个 SkillCorner 输入，不自动下载或扩大比赛。

本轮新服务运行在 **8013**，现有 **8012** 未停止或替换：
[打开本地诊断](http://127.0.0.1:8013/research/strong-kinematic-null#diagnostics-workspace)。
258 项完整测试通过；浏览器验证桌面 1440×1000、移动 390×844、24 例、CSV、播放/逐帧和隔离 QA 保存，无控制台错误。人工研究数据库评价数仍为 0。

未部署公网、未同步 GitHub，未执行新九场或严格置换，未升级 C 或默认模型。下一步是导师独立复核与已有门槛核验，不因图形更直观追加有效性主张。
