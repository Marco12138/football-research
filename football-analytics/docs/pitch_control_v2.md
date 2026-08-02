# Interaction Field v2：基于到达时间的场面控制力

## 研究定位

v2 用球员到达网格所需的估计时间替代 v1 的统一高斯距离衰减。它仍是一个
实验性标量空间分配模型，不是真实流体流场，也不是经过职业比赛验证的球员
评价标准。v1 完整保留，既有分析结果与 API 字段不改变；新分析默认使用 v2，
关键帧接口仍可即时切换 v1/v2。

## 数学定义

对某一真实观测帧、网格 cell 和每名可见球员 `i`：

```text
t_i(cell) = reaction_time_i + distance(player_i, cell) / effective_speed_i
w_i(cell) = exp(-lambda * t_i(cell))
P_i(cell) = w_i(cell) / sum_j(w_j(cell))

P_home(cell) = sum P_i(cell), i in home
P_away(cell) = sum P_i(cell), i in away
advantage(cell) = P_home(cell) - P_away(cell)
```

每格所有球员的 `P_i` 之和为 1，`advantage` 位于 `[-1, 1]`。距离超过
`max_reach` 的球员权重置零。若一个网格离所有可见球员都超过
`max_reach`，为同时保持概率归一，系统只在该格保留最近球员，并通过
`reach_fallback_cell_count` 和 `limitations` 显式报告，不能把这一区域解释为
充分观测的真实控制。

默认参数：

| 参数 | 默认值 | 含义 |
| --- | ---: | --- |
| `grid_x`, `grid_y` | 60, 40 | 120×80 米球场上的网格精度 |
| `reaction_time` | 0.4 s | 无个体证据时的反应时间 |
| `effective_speed` | 6.0 m/s | 无个体证据时的有效移动速度 |
| `lambda_` | 1.8 | softmax 温度；经调参集选择和独立集闸门验证 |
| `max_reach` | 25 m | 单名球员影响拖尾的截断距离 |
| `key_frame_full_render` | true | 关键帧不使用全场 `max_frames` 抽样 |
| `prior_strength` | 20 | 标定库中位数的等效样本权重 |
| `min_detected_samples` | 5 | 球员进入 tracking 标定所需的最少实测位置数 |

## 三档参数来源

### tracking 实测标定

有稳定 `player_id` 的连续 tracking 时，先用既有平滑流程处理位置，再以球员
速度分布的 85 分位估计 `effective_speed`。`reaction_time` 使用从低于
0.5 m/s 到首次高于 2 m/s 的时间差中位数。速度样本少于 5 个或加速样本少于
2 个时，该参数分别回退到位置先验或全局默认；输出仍保留样本数。

对于带 `is_detected` 的 SkillCorner 数据，平滑、位置差分、速度分位数和反应
时间识别只使用实测位置。画面外推断位置完全排除，但其数量会随球员标定返回。
实测位置少于 5 个时整名球员降级，并显式记录原因。

### 位置先验

StatsBomb 360 没有连续速度。只有事件执行者能由事件记录绑定阵容位置；普通
360 点多数匿名，只有 `keeper=true` 可提供门将位置证据。映射常量位于
`config.py` 的 `POSITION_GROUP_BY_NAME` 与 `POSITION_GROUP_PRIORS`：

| 位置组 | reaction_time | effective_speed |
| --- | ---: | ---: |
| 前锋 | 0.3 s | 6.0 m/s |
| 边锋/边前卫 | 0.3 s | 7.0 m/s |
| 中场/边后卫 | 0.4 s | 6.0 m/s |
| 中卫 | 0.5 s | 5.0 m/s |
| 门将 | 0.5 s | 5.0 m/s |

### 全局默认

没有 tracking、阵容位置或门将标记时，使用 0.4 s 和 6.0 m/s。响应中的
`calibration_source`、`calibration_provenance.source_counts` 及每名球员的
`calibration.source` 均会标明证据层级。

## 本机标定库融合

完成的本机 tracking revision 可按位置组聚合为
`var/calibration_library.json`。球员本 revision 参数与库中位数按
`(n * match + k * library) / (n + k)` 融合，其中 `n` 是对应参数的本场
观测样本数，`k=prior_strength`。库缺失、损坏、位置组不存在或 `k=0` 时保持
原逻辑。每名球员通过新增的 `calibration.blend` 字段公开样本数、中位数和
是否使用标定库，原有 `calibration_source` 三档含义不变。

## 缺位与身份边界

- 默认只计算当前真实快照中的可见球员，并返回 `visible_player_count/22`。
- SkillCorner 返回 `observed_player_count/visible_player_count`；当前帧中
  `observed=false` 的供应商外推位置仍参与原公式，但在页面以虚线低透明度标注。
- 连续 tracking 提供稳定身份时，`impute_missing=true` 可从最近真实观测帧
  补位；补位球员标记 `imputed=true`，有效速度乘 0.7。
- StatsBomb 只有在阵容区间能确认双方各 11 名在场球员时才支持补位。可见匿名
  点仍保持匿名；系统推断尚未被代表的角色槽位，而不是给匿名点强行命名。
- StatsBomb L0 使用身份明确的历史事件执行者位置；L1 使用通过离线遮罩与下游
  门槛的角色结构模型。新增点公开方法、不确定度和身份推断边界；有效速度同样
  乘 0.7。角色库缺失或门槛失败时回退 L0。
- 不推断匿名球员姓名、号码、速度、朝向或连续轨迹。

## 关键帧接口

```text
GET /api/football/analyses/{analysis_id}/keyframes/{event_id}/pitch-control
    ?revision=1&model_version=v2&impute_missing=false
```

接口对一个射门或进球事件的 freeze frame 独立计算，不使用全场 200 帧抽样，
也不做跨帧平均。返回每名球员的 `layers.control`、主客队合成场、差值场、参数、
来源、可见人数、补位状态和限制。`model_version=v1` 使用同一关键帧生成 v1
高斯层，方便页面无刷新对比。

## 当前样例边界

`78:45` 进球帧有 11 个 StatsBomb 360 可见位置。事件记录能可靠命名射门者
Victor Okoh Boniface；其余 10 个点不带稳定球员身份。默认仍显示“可见球员
11/22”。显式请求补位后返回 22 人，其中 11 个新增点均标为战术推测；原有
10 个匿名可见点不会被重新命名。模型、门槛和误差见 [imputation.md](imputation.md)。

客观一致性检验见 [pitch_control_v2_validation.md](pitch_control_v2_validation.md)。
当前默认切换依据为去重后的多场下一触球点一致性检验，而不是早期单场射门
身份样本。调参集与固定独立评估集严格分开。
