# 实际传球、分区网络与可选路径：三例本地诊断

## 〇、本次任务一句话摘要

在原回放中增加揭晓后的实际传球结构对照，检验桥、跨组连接与替代路径是否随显示规则改变，不预测最佳传球，不自动填写人工评价。

## 一、数学模型变更

没有修改 Phase 2、预测模型、原分区算法或冻结判断。新增只读查询。

给定出球前的观测同队节点，连接图为

\[
G_L=(V,E_L),\quad E_L=\{ij:\|x_i-x_j\|\le L\},\quad L\in\{15,20\}\ \mathrm m.
\]

分组半径与连接长度独立：

\[
A_R=\{i:\|x_i-c\|\le R\},\quad B_R=V\setminus A_R,
\quad C_R=|\delta(A_R)|.
\]

持球者中心分组使用 R=15/20m；对方球门中心分组使用 R=30/40/50m。圈外节点和门将不删除。空组的跨组比较为不适用，不当作0。

三档线路规则是原图、内部邻近不超过0.5m排除、内部邻近不超过2m排除。端点压力不触发排除：

\[
u=\frac{(d-a)^\top(b-a)}{\|b-a\|^2},\quad
c_d=\|d-a-\operatorname{clip}(u,0,1)(b-a)\|.
\]

仅存在满足 \(0<u<1,c_d\le\tau\) 的观测对手时排除该边。最近端点对手和最近内部对手独立报告。此排除只是探索性几何规则，不是观测到的成功封堵。

实际传球人 s、接球人 t 的身份只在揭晓后用于查询，不用于建图：

\[
e=(s,t)\text{ is a bridge}\iff e\in E\ \land\ t\notin\mathrm{Reach}_{G-e}(s).
\]

证明：若移除e后仍有s到t路径，该路径与e组成环，删除e不使端点断开；反之，若无该路径，则删除e使端点分属不同连通分量。不存在或规则排除的边，桥状态记N/A而不是“桥”。

新增单位容量的精确端点连接数：

\[
\kappa(s,t)=\min_{S:s\in S,t\notin S}|\delta(S)|.
\]

它是最少需要移除多少条图边才能断开这两个端点，不等于固定分区的 C_R，更不是防守成功概率。

可选路径在G-e中枚举简单路径，最多三条边、两名中间队友；按步数、总长度、稳定编号排序，最多展示5条，并报告全部有界路径数量与不限制步数的最短替代路径。数学可达性只对同一瞬间的图成立，不证明几秒后的连传可行。没有新拟合参数、条件数或训练改善。

## 二、数据与三例结果

使用既有 Metrica Game 2、Game 3 的三个候选反例，共两场、三条传球记录，不是三场独立检验。每例126个原生观测帧，25Hz、105×68m、稳定匿名编号。没有新增训练集或留出集；所有结果都是已看过案例的探索性复盘。

固定严格早于事件的最后一帧，各相差0.04s。未搜索更有利的帧。共计算90行配置对照。源文件、代码及协议哈希均核对一致；供应商平滑、球高度和同步视频未知，不推测触球脚或意图。

### 第一例：Home-6 → Home-4，不是实际传给Home-8

- 案例 `81f26dd0c73b35ecfbf8`；Game2；事件571.12s，前帧571.08s。
- 既有讨论中的Home-8是一条关注的候选线路；原事件实际接球者是Home-4。两者必须分开。原第一动作标签仍为持球推进代理，之后出现此传球证据，不改写旧标签。
- 实际两人距离5.26m；Away-19距球员中心线段1.58m，投影位于从传球人起算的8.6%处。原球到接球者线段距离为1.43m，二者不是同一线段。
- 原图和0.5m规则均保留实际边，15/20m图均不是桥；2m规则排除实际边，并使两端不连通。不能把这项规则结论写成实际封堵成功。
- 原图的替代连接之一是 H6→H8→H4，总长17.36m。它只是同帧结构路径，记录的实际传球仍是H6→H4。
- 待人工判断：Away-19主要施压持球人还是实际通道？近起点的内部垂足是否有战术意义？事件接球与结果是否能确认？结果仍为unknown，不改填成功。

### 第二例：Away-19 → Away-18，桥地位依赖15/20m尺度

- 案例 `5ad41431ee0760790fb6`；Game3；事件851.00s，前帧850.96s。
- 两人距离9.82m；Home-9距线段1.19m，但投影在传球人端外侧（u=-0.028）。最近内部对手Home-7距线段15.69m。因此两档内部排除规则都保留实际边。
- L=15m：三档规则下均为桥，移除直连后无替代路径。
- L=20m：三档规则下均不再是桥。原图有6条不超过三步的替代路径；0.5m/2m各剩2条。
- 例如 A19→A20→A18，分段16.19m、6.55m，总长22.74m；两个内部距离约14.88m、16.17m。它解释为什么20m图出现绕接，不代表这条连传实际可行或优于直接传球。
- 冻结动作结果为同队转移记录，不是人工确认的逼抢成败。待你判断Home-9是否主要造成贴身压力，以及几何上出现的A20出口是否有实战意义。

### 第三例：Home-7 → Home-8，排除短连接仍可能存在长绕接

- 案例 `1b40e8895a7d08f3e750`；Game2；事件3841.68s，前帧3841.64s。
- 两人距离11.07m；Away-26在内部距线段1.12m，投影位于从传球人起算的15.7%。原球到接球者线段距离1.15m。
- 原图和0.5m图中，实际连接不是桥；2m规则会排除它。原事件仍记录了传球，但结果unknown、原标签存在同时动作歧义，不宣布封堵失败或传球成功。
- L=15m、2m规则：端点不连通；L=20m、2m规则：仍有5步绕接，却没有三步以内替代路径。页面明确区分“没有短路线”和“完全失联”。
- 持球者中心R=15/20m时此边是组内边；球门中心R=50m时才跨组，且不是唯一跨组边。R=30m时组为空，保留N/A。
- 待人工判断：实际球是否越过/绕过了防守者？线段与实际球路是否可比较？无球高度和视频，不能仅凭距离下结论。

### 可复核读数表

下表固定持球者中心R=15m，改变单边长度L；替代条数均指删除直连后不超过3步的路径。0.5/2不是成功概率。

| 案例 | L | 原图：桥 / 替代条数 | 0.5m：桥 / 替代条数 | 2m：实际边 / 替代条数 |
|---|---:|---|---|---|
| 1 | 15 | 否 / 7 | 否 / 3 | 排除 / 0 |
| 1 | 20 | 否 / 9 | 否 / 4 | 排除 / 0 |
| 2 | 15 | 是 / 0 | 是 / 0 | 保留且是桥 / 0 |
| 2 | 20 | 否 / 6 | 否 / 2 | 保留但不是桥 / 2 |
| 3 | 15 | 否 / 1 | 否 / 1 | 排除 / 0 |
| 3 | 20 | 否 / 7 | 否 / 3 | 排除 / 0（仍有5步路径） |

这三脚球在持球者中心R=15/20m分组中都属于组内，不能包装成“实际传球都穿越分组瓶颈”。完整90行包括球门分组和不适用情况，见批次CSV。

## 三、架构与文件

| 文件 / 行号 | 变更 |
|---|---|
| `analytics/football_analytics/pass_network.py:19` | 新增端点桥、连接数与有界替代路径只读查询 |
| `analytics/football_analytics/pass_network.py:67` | 严格前帧与全配置对照，保留失败 |
| `backend/app/api/lane_evidence.py:65` | 新GET接口，复用既有锁定/揭晓权限与内容ETag |
| `frontend/static/js/pass-network.js:1` | 新对照、逐例入口、跳帧和静态路径覆盖层 |
| `frontend/static/js/partition-network.js:33` | 加载期间保留所选边；102行新增selectEdge；不改算法 |
| `frontend/static/js/pressing-lab.js:10` | 复用既有帧状态与播放；连接新面板 |
| `frontend/templates/pass_network_panel.html:1` | 六格比较、概念公式和边界，中英文 |
| `frontend/static/css/pass-network.css:1` | 响应式排版，不重做原页面 |
| `frontend/templates/pressing_lab.html:44` | 加入面板及版本化资源 |
| `scripts/build_pass_network.py:26` | 先冻结输入哈希，再生成追加批次；禁止覆盖 |
| `tests/test_pass_network.py:1` | 新数学、因果、失败、API与真实三例测试 |
| `tests/pass_network.test.cjs:1` | 新前端加载、过期响应、跳帧和语言测试 |

新增接口：`GET /api/football/research/passing-network/{source_run}/cases/{case_id}/pass-network?judgment_id=...`。
字段含前帧时间/索引、source与implementation哈希、各配置variants、pair距离与邻近、is_bridge、crosses_partition、crossing_count、sole_crossing_edge、edge_connectivity、alternative_exists、shortest_alternative_hops及paths。既有API和评价schema不变。

新产物：`outputs/structure_diagnostics/20261021-pass-network-v1/`，包含三例JSON、`comparison.csv`、`summary.json`、`freeze.json`、`protocol.md`、`manifest.json`。完整帧沿用既有回放，不复制原始整场数据。

## 四、目的、判据与验证

本轮问题是“同一实际传球的结构结论对显示规则是否敏感”，不是“哪条传球更好”。追加协议在新批次计算前保存，性质始终为探索性；没有新增预测通过门槛、训练/测试改善或统计显著性。

实际命令（在项目根目录，依赖来自本机既有环境）：

```sh
PYTHONPATH=/tmp/fia-graph-deps:/tmp/fia-event-geometry-deps:analytics python3 scripts/build_pass_network.py
PYTHONPATH=/tmp/fia-graph-deps:/tmp/fia-event-geometry-deps:analytics MPLCONFIGDIR=/tmp/fia-partition-mpl NODE_BINARY=/Users/hamiltonyoung/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node python3 -m pytest tests -q -rs -o addopts=
node --test tests/pass_network.test.cjs tests/partition_network.test.cjs tests/reception_network.test.cjs
```

验收：696项Python测试通过，0跳过；12项前端单元测试通过。只有既有Starlette/AnyIO弃用警告。测试数量不是独立科学样本数。

实际浏览器验证三例切换、严格前帧定位、15/20m、两种分组、三档规则、替代路径选择、逐帧/播放、返回旧回放、中英文正文、桌面和390×844窗口。手机文档实际内容宽375、scrollWidth375，无横向页面溢出；比较表仅在自身容器滚动。初测发现提前点击加载按钮与缓存旧选择接口两个问题，均修复；最终独立页控制台无error/warn。

人工评价使用隔离临时数据库；查询 `football_model_feedback` 为0行。仅保存原机器起点判断，不保存虚构用户意见，不触碰正式评价库。源文件与批次所有哈希通过，原模型摘要仍为 `6f7359a307f0`。

本地地址端口8054，不影响8012、8021、8049、8051。示例：
`http://127.0.0.1:8054/research/pressing-lab?lang=zh-CN&case_id=5ad41431ee0760790fb6&partition=1`。

## 五、本次没有做什么

- 没有预测最佳传球、拟合图权重、计算成功概率、用路径多少评价球商。
- 没有把同时刻图路径当作真实或可行连传，没有补球高、身体朝向、缺测位置或连续球轨迹。
- 没有复现旧100例实验，旧百分比仍未核实，不进入本轮证据。
- 没有真实人工复核，三例全部pending；第一例既有Home-8讨论不自动转换成实际Home-4传球的评价。
- 没有部署公网或推送GitHub；本轮先按请求提供本地逐例分析。未覆盖工作区已有未提交改动、旧报告或冻结结果。

## 六、下一步

先按第1→2→3例人工检查：近端压力/通道内部邻近、事件与追踪对齐、实际接球是否清楚。可选路径只用于询问接应结构，不据此改标签。只有你实际提交的意见才进入复核记录；此后再决定是否需要更完整的球路证据或另行定义、冻结预测实验。
