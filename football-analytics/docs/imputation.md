# StatsBomb 镜头外球员补位：L0 与 L1

## 研究边界

StatsBomb 360 只记录事件时刻摄像机可见区域。普通定格点通常没有稳定
`player_id`，因此本项目不把匿名点跨快照连成轨迹，也不声称能够还原镜头外
真实位置。新增位置统一标记 `imputed=true`，并公开方法、不确定度和来源。

## L0 死推法

L0 只使用同一球员在目标事件之前、同一比赛阶段内具有稳定身份的最近两次
事件执行者位置。两点给出运动方向和观测速度，位置组 `effective_speed` 只作为
速度上限：

```text
v = clip((p[t-1] - p[t-2]) / dt, effective_speed)
p_hat[t] = clip_to_pitch(p[t-1] + v * gap)
```

只有一次历史位置时不虚构方向，位置保持在最后观测点；没有历史、跨阶段或
间隔超过 30 秒时返回不可用。输出方法为 `dead_reckoning`，同时给出
`reference_frame_gap_seconds`。

## L1 战术结构模型

训练真值仅使用 4 场 SkillCorner 中 `is_detected=true` 的球员位置。供应商
`is_detected=false` 的广播画面外推位置不进入训练或验证。镜头投影
`image_corners_projection` 用作人工可见性先验，可见人数按本机 StatsBomb 360
真实 `11–18` 人分布抽样。

每个训练样本将球队统一旋转到从左向右进攻，并记录：

- 可见本队球员阵型质心和空间离散程度；
- 实测球位置；
- 进攻方向；
- 球员位置组、明确角色和左/中/右通道；
- 被遮球员相对可见阵型质心的二维偏移。

模型按角色、位置组、球所在三区和通道保存偏移中位数、残差协方差、P75
不确定度半径，并以局部核中位数计算条件偏移：

```text
predicted_position = visible_team_centroid + conditional_role_offset
uncertainty_radius = P75(|observed_offset - predicted_offset|)
```

部署采用证据优先策略：若某球员 5 秒内存在稳定身份的实测历史位置，保留 L0
结果；历史缺失或过旧时使用 L1 战术结构估计。响应会分别标记
`dead_reckoning` 或 `role_model`，不会把两者伪装成实测位置。

## 离线遮罩结果

产物：

- `outputs/imputation/latest.json`
- `outputs/imputation/latest.md`
- `var/role_imputer.json`（本机模型产物，不提交原始 tracking）

SkillCorner 配对验证样本为 3,974 个：

| 方法 | RMSE | 中位误差 | P75 |
|---|---:|---:|---:|
| L0 死推法 | 10.76 m | 1.51 m | 3.09 m |
| L1 证据优先管线 | 5.45 m | 1.50 m | 2.99 m |
| 纯角色模型诊断 | 13.00 m | 8.09 m | 13.23 m |

L1 管线相对 L0 的 RMSE 降幅为 **49.36%**，且中位误差低于 7 米，因此通过
离线门槛。纯角色模型单独表现明显较弱，说明角色先验不能替代近期真实观测；
该负面结果被保留，不用于宣传模型精度。

Metrica sample-game-1 的匿名位置组由比赛内长期平均站位推定，只作跨数据集
敏感性检查，不进入准入门槛：L0 RMSE 2.10 米，L1 管线 2.34 米。

## StatsBomb 下游门槛

固定独立集 500 个事件的 v2 下一触球区域命中结果：

| 场景 | 命中 | 命中率 |
|---|---:|---:|
| `impute_missing=false` | 331/500 | 66.20% |
| `impute_missing=true` | 332/500 | 66.40% |

下降为 **-0.20 个百分点**，没有超过允许的 1 个百分点，因而通过接入门槛。
这只是模型内部一致性检查，不证明推测位置是真实位置，也不证明职业足球评价
效度。

## 端点行为

```text
GET /api/football/analyses/{analysis_id}/keyframes/{event_id}/pitch-control
    ?model_version=v2&impute_missing=true
```

只有阵容文件能确定双方各 11 名在场球员时才允许补到 22 人。可见匿名点保持
匿名，模型只推断“未被代表的角色槽位”；被推断的球员身份和位置均通过
`identity_assignment`、`imputation_method`、`uncertainty_radius` 和
`imputation_provenance` 显式说明。角色模型文件缺失、离线门槛失败或下游门槛
失败时，系统自动回退 L0。

## 已知风险

- 纯角色模型的误差仍较高，尤其是前锋、边锋和攻守快速转换阶段。
- 可见匿名点与角色槽位的对应关系是战术推断，不是身份识别结果。
- SkillCorner 训练样本只有 4 场，无法覆盖所有阵型、比赛状态和联赛风格。
- Metrica 只有 1 场匿名样例，不足以证明跨数据集泛化。
- 补位球员的 v2 `effective_speed` 继续乘以 0.7，并以虚线、低透明度显示。
