# 严格因果 Phase 2 与事件—追踪对齐审计

## 研究目的

本迭代不改写既有 Phase 2，而是回答两个更基础的问题：预测时使用的速度是否
偷看了未来坐标，以及 Metrica 事件帧与连续 tracking 是否具备可复核的一致性。
两项检查都按 Metrica Sample Games 1、2、3 分场保存，不与其他供应商数据混合。

## 严格因果速度

旧版速度用于已有结果回归复现，继续保留。新增 `causal_history` 模式只使用预测
时刻之前 0.2 秒内的坐标，通过中心化时间戳后的逐轴 OLS 估计速度。计算按上下
半场分段，向量模长上限为 12 m/s；未来坐标使用数为 0。

三折留一的 1 秒球员位置 RMSE 如下（单位：米）：

| 留出比赛 | 严格因果 CV | Phase 1 | 严格因果 Phase 2 |
|---|---:|---:|---:|
| Sample Game 1 | 0.876 | 0.846 | 0.833 |
| Sample Game 2 | 0.912 | 0.880 | 0.870 |
| Sample Game 3 | 0.958 | 0.923 | 0.919 |
| 三场均值 | 0.915 | 0.883 | 0.874 |

严格因果 Phase 2 相对严格因果 CV 的均值改善约 4.56%，且三个留出比赛均改善，
因此通过本项目预先规定的样例门槛。该门槛只支持继续研究和在页面中提供对照，
不构成职业比赛普遍规律、球员能力评分或战术因果证明。

## 事件—追踪对齐审计

审计保留供应方记录的 `Start Frame`，并在前后 5 帧内检查事件执行者与足球的
几何一致性。候选审计帧优先选择“执行者距球不超过 3 米时球加速度最大”的帧；
如果不存在，则选择执行者距球最小的帧。候选帧只用于审计，不覆盖原始事件帧。

| 比赛 | 可核验事件 | 匹配事件 | 匹配率 | 距离中位数 | 95%偏移绝对值 |
|---|---:|---:|---:|---:|---:|
| Sample Game 1 | 1,435 | 1,422 | 99.09% | 0.052 m | 0.16 s |
| Sample Game 2 | 1,549 | 1,522 | 98.26% | 0.050 m | 0.16 s |
| Sample Game 3 | 3,208 | 3,025 | 94.30% | 0.050 m | 0.20 s |

三场均通过 80% 的最低匹配率门槛。距离一致只能说明事件执行者、球和时间点在
几何上相容，不能证明事件标签、战术含义或因果关系正确。

## 产物与运行

```bash
PYTHONPATH=analytics python scripts/audit_event_tracking_alignment.py
PYTHONPATH=analytics python scripts/evaluate_causal_phase2.py
```

- `outputs/event_tracking_alignment/latest.json`
- `outputs/event_tracking_alignment/events.csv`
- `outputs/defensive_forces_causal/phase2_causal.json`
- `outputs/defensive_forces_causal/cross_validation.csv`
- `outputs/defensive_forces_causal/models/`

API `GET /api/football/analyses/{analysis_id}/event-alignment` 返回本场质量摘要和
当前锚点附近的审计记录；轨迹对照接口在不改变旧字段的前提下新增
`phase2_causal` 预测路径与 `causal_phase2_evaluation`。

## 局限与下一步

- 只有三场匿名 Metrica 样例，不能外推到职业足球总体。
- 0.2 秒历史窗是固定研究设定，仍需敏感性分析。
- 事件演员距球较近不是事件语义正确性的充分条件。
- 下一步应先在 SkillCorner 或另一独立连续 tracking 来源复核严格因果改进，
  再进入传球选项价值；事件数据和 tracking 数据必须继续分源报告。
