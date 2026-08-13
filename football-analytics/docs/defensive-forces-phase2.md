# 防守交互作用模型 Phase 2 实验记录

## 研究范围

第一层实验只使用 Metrica Sports Sample Games 1、2、3。三场比赛均为 25 Hz
连续 tracking，球队与球员为匿名编号。第二层实验使用 10 场 SkillCorner
A-League 开源广播 tracking，按独立来源重新选择尺度、拟合系数并留一验证。
两个来源不合并样本、系数或误差，因此各自结论仍受各自数据边界约束，不能直接
推广为职业球员评价。

Phase 1 的失败结果继续保留在 `phase1.json`。Phase 2 不修改旧结果，而是修正
坐标单位、控球识别和比赛状态表达后，建立新的低容量对照实验。

## 数据与坐标审计

- 模型空间：Metrica 官方球场 `105 x 68` 米。
- 网页展示空间：`120 x 80`，只在 API 输出时转换。
- 网格分辨率：`2 x 2` 米，仅代表数值计算精度，不是球员影响半径。
- 速度：由连续 tracking 在米制空间内估计。
- 球员身份：匿名球衣通道，不猜测真实姓名。
- 位置组：由 tracking 几何位置推断，来源标记为 `tracking_inferred`。

## 事件优先控球

控球先使用同步 Metrica 事件区间中的 PASS、CARRY、RECOVERY、SHOT 和 SET
PIECE。BALL LOST 只标记自身事件区间，不向未来传播。事件未覆盖的帧只在最近
球员距球不超过 2.5 米时使用距离回退，其余帧保持未知。

| 比赛 | 事件与距离可比帧一致率 | 距离回退率 | 未确定率 |
| --- | ---: | ---: | ---: |
| Sample Game 1 | 73.01% | 30.67% | 42.44% |
| Sample Game 2 | 76.01% | 28.70% | 42.38% |
| Sample Game 3 | 89.30% | 0.86% | 33.13% |

未确定帧不会被静默指定给某支球队，也不会进入防守样本。

## 模型定义

目标是在当前帧预测防守球员在 `0.2 / 0.4 / 1.0` 秒后的二维位置。模型先计算
当前速度，再以六类可解释向量估计速度修正：

1. `damping`：与当前速度相反的衰减项。
2. `ball_carrier`：足球与最近可能持球人的组合吸引。
3. `threat_opponents`：按防守距离、距球距离、距球门距离和到达时间代理排序的
   三名主要威胁对手。
4. `teammate_repulsion`：近距离队友之间的连续衰减分离项。
5. `goal_side`：回到威胁球员与本方球门之间的保护位置。
6. `formation_recovery`：按位置组深度与本队横向中位位置回归阵型。

距离项采用连续衰减，尺度只在训练比赛 1+2 上选择。最终尺度为：球/持球人
18 米、威胁对手 13 米、队友 5 米、球门侧保护 18 米、阵型恢复 25 米。

每个位置组先拟合岭回归系数，再按高位压迫、中低位防守、防守转换和禁区防守
建立状态系数。某个“位置组 x 状态”训练样本少于 250 时，明确回退到该位置组
系数，不生成无依据的小样本系数。

## 无时间泄漏验证

主检验固定为 Sample Games 1+2 训练、Sample Game 3 测试。补充验证使用按整场
留一的三折方案：1+2→3、1+3→2、2+3→1。没有随机打散帧；同一比赛的相邻帧
不会同时落入训练集和测试集。距离尺度也只从每折训练数据选择。

对照模型包括静止、匀速、仅持球人吸引、仅最近对手、Phase 1 静态项和 Phase 2。

## 独立测试结果

| 预测时长 | 匀速 RMSE | Phase 1 RMSE | Phase 2 RMSE | Phase 2 相对匀速改善 |
| --- | ---: | ---: | ---: | ---: |
| 0.2 秒 | 0.0543 m | 0.0540 m | 0.0539 m | 0.68% |
| 0.4 秒 | 0.1431 m | 0.1415 m | 0.1406 m | 1.73% |
| 1.0 秒 | 0.7713 m | 0.7489 m | 0.7436 m | 3.59% |

三折留一验证的 1 秒平均 RMSE：匀速 0.7410 米、Phase 1 0.7195 米、Phase 2
0.7105 米。预先设定的门槛要求 Phase 2 同时在独立 Game 3 和三折平均上优于
匀速基线，本次两项均通过。

这只是三场样例内预测误差的小幅改善，不是因果效应，也不证明模型具备外部效度。

## 消融结果

Game 3 的 1 秒独立测试中，完整 Phase 2 RMSE 为 0.7436 米。移除持球人项为
0.7443，移除威胁对手项为 0.7446，移除队友分离项为 0.7451，移除球门侧保护
和阵型恢复为 0.7550，关闭状态门控为 0.7470。完整模型在该折最优，其中球门侧
保护与阵型恢复贡献最明显。完整三折数据见 `ablation.csv`。

## SkillCorner 独立复现

固定开源版本实际包含 10 场比赛，而非早期目录中已接入的 4 场。SkillCorner
追踪频率为 10 Hz，原生球场长度在 104–106 米之间；每场先等比例归一到统一的
`105 x 68` 米模型空间。预测时域按秒定义为 0.2、0.4、1.0 秒，不把 10 Hz 帧
误当作 Metrica 的 25 Hz 帧。

控球优先使用 `phases_of_play` 的球队区间，未覆盖帧才使用 2.5 米严格距离回退。
位置组来自 SkillCorner roster。广播画面内 `is_detected=true` 与供应商画面外
外推位置始终分开记录；总体结果使用供应商发布的完整广播追踪，另报告目标后卫
当前与未来端点均被镜头检测的质量分层。

10 折整场留一的 1 秒平均 RMSE 如下：

| 口径 | 匀速 RMSE | Phase 1 RMSE | Phase 2 RMSE | Phase 2 相对匀速改善 |
| --- | ---: | ---: | ---: | ---: |
| 全部供应商位置 | 0.8194 m | 0.7990 m | 0.7879 m | 3.84% |
| 目标后卫两端均实测 | 0.9288 m | 0.9004 m | 0.8868 m | 4.52% |

预先指定比赛 `2017461` 的 Phase 2 RMSE 为 0.8057 米，匀速为 0.8436 米，
改善 4.49%。预设门槛要求预指定比赛和 10 折平均同时优于匀速，两项均通过。
实测端点子样本的绝对 RMSE 更高，反映该子样本的运动难度和选择构成不同，不能
解释为镜头实测位置比外推位置质量更差。

独立拟合后共有 30 个“位置组 x 力项”系数可比较，符号一致率为 70.0%。六组
消融的跨来源排序 Spearman 相关为 0.943；两个来源中，移除球门侧保护与阵型
恢复都造成最大误差上升。系数符号并非全部复现，特别是部分接近零的小系数会
跨过零点，因此不能把单个系数方向表述为稳定战术规律。

完整证据见：

- `outputs/defensive_forces_skillcorner/phase2_skillcorner.json`
- `outputs/defensive_forces_skillcorner/cross_validation.csv`
- `outputs/defensive_forces_skillcorner/ablation.csv`
- `outputs/defensive_forces_skillcorner/cross_source_signs.csv`
- `outputs/defensive_forces_skillcorner/cross_source_ablation_ranking.csv`

## 关键序列

Sample Game 3 默认选取 18:21 的 Away `Player27` 进球前 8 秒。现在 Sample
Games 1/2/3 均使用对应整场留出折的模型，并提供完整射门下拉索引：Game 1 与
Game 2 各 24 脚射门，用户可将任一射门帧设为片段锚点。每帧仍来自 25 Hz
tracking 的真实观测索引，不补插位置。页面同时显示观测球员、足球、到达时间
控制力网格、所选防守球员的六类作用分量，以及 0.4 秒后的实测与模型预测终点。

## 产物

- `outputs/defensive_forces/phase2.json`
- `outputs/defensive_forces/cross_validation.csv`
- `outputs/defensive_forces/ablation.csv`
- `outputs/defensive_forces/key_sequence.json`
- `outputs/defensive_forces/key_sequence.png`
- `outputs/defensive_forces/sequences/`
- `outputs/defensive_forces_skillcorner/phase2_skillcorner.md`
- `GET /api/football/analyses/{analysis_id}/defensive-interaction`

## 局限性

1. Metrica 只有三场匿名样例，位置组也来自几何推断；SkillCorner 虽扩展到
   10 场，但仍来自同一联赛和同一广播追踪供应商。
2. 事件优先控球仍有 33% 至 42% 帧无法确定，并使用少量明确标记的距离回退。
3. 作用箭头是回归特征分解，不是测得的物理力或因果机制。
4. 预测使用当前观测环境，不是 22 人联合生成式仿真。
5. SkillCorner 画面外位置包含供应商外推，实测端点分层也不能保证周围 21 人
   全部为镜头实测。
6. 通过门槛和较高消融排序一致性只支持继续研究，不支持球员排名或职业级决策。

下一步应预注册系数符号和消融排序的判断阈值，并由教练对状态分类与主要威胁
对象进行盲审。此后再考虑 EPV 或反事实模拟；在外部验证前不增加复杂残差模型。
