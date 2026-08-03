# 标定库与 v2 模型评测

## 标定库

标定库只读取本机已完成的 `catalog:skillcorner-*` 和
`catalog:metrica-*` revision，不联网抓取数据。运行：

```bash
PYTHONPATH=analytics:. .venv/bin/python scripts/build_calibration_library.py
```

输出为 `var/calibration_library.json`。每个来源用
`analysis_id:revision` 唯一标识；自动分析和 recalculate 完成 tracking
revision 后只增量加入新 revision，重复调用不会重复计数。库保留来源 URL、
许可声明和聚合所需的逐球员 revision 样本，不复制原始 tracking 帧。

位置组包括 `goalkeeper / center_back / fullback / midfielder / winger /
forward`。每组按数据供应商来源分层（`sources.skillcorner` /
`sources.metrica` 各存一套分布），分别输出 `effective_speed` 和
`reaction_time` 的 median、p25、p75 和有效样本数；同一位置组的跨来源
median 差异写入 `cross_source_diagnostic`，只作展示、不参与任何融合。
跨来源永不合并：SkillCorner 广播 tracking 含供应商外推位置，Metrica 为
全场 25 Hz 观测，两者是不同测量过程。没有稳定球员 ID 或明确位置组的样本
不会被强行分类。Metrica Sample Game 1/2 无阵容位置元数据，其位置组由
实测 tracking 几何推断并标记 `position_group_source=tracking_inferred`；
Sample Game 3（EPTS）使用元数据中的供应商位置，标记 `provider_roster`。

SkillCorner 标定只使用 `is_detected=true`（标准字段
`is_provider_extrapolated=false`）的位置。广播画面外推断位置不参与速度分位数
或反应时间估计，但会分别计入 `detected_sample_count` 和
`extrapolated_sample_count`。实测样本少于 `min_detected_samples=5` 时降级到
位置先验/全局默认，并公开 `downgraded_reason=insufficient_detected_samples`。
库和每档分布都标记 `detected_only=true` 及 `rebuilt_at`。

## 标定融合

对于参数 `theta`：

```text
theta_blended = (n * theta_match + k * theta_library_median) / (n + k)
```

- `n`：本 revision 中该球员对应参数的观测样本数；
- `k`：`prior_strength`，默认 20 个等效样本；
- 库中没有该位置组或 `k=0` 时保持原参数；
- `n` 很大时自然接近本场实测值；
- `n=0` 且库先验存在时使用库中位数。

先验只从**同来源**分层取：该来源没有此位置组时，按战术顺序在同来源
相邻组（至多两步）内兜底，仍无则回退全局默认，绝不跨来源借先验。
schema 3 之前的旧库若被保留，其合并先验会标记为 `legacy_merged`。

关键帧每名球员的 `calibration.blend` 会公开本场样本数、先验样本数、位置组、
库中位数、是否实际融合、`prior_source`（`skillcorner` / `metrica` /
`global_default` / `legacy_merged`）以及 `prior_group_fallback`。
`calibration_source` 原有三档语义保持不变。

库文件缺失、损坏或 schema 不兼容时，端点继续使用原本的本场参数/位置先验/
全局默认，并在 `limitations` 中说明降级原因。

## v1/v2 评测

运行：

```bash
PYTHONPATH=analytics:. .venv/bin/python scripts/evaluate_pitch_control.py
```

输出写入 `outputs/evaluation/`：

- 带时间戳的 JSON 与 Markdown；
- `latest.json` 与 `latest.md`；
- `GET /api/football/evaluation/latest` 返回最近一次紧凑摘要。

评测只选择规则关键时刻中的 Shot 和 Pass。成功传球优先使用数据源明确记录的
接球人和传球落点；其他事件必须在 2 秒内找到具名、带坐标的 on-ball 事件。
对实际触球位置比较主客队场面控制值：实际触球队控制值更高则记为命中。v1
与 v2 使用同一判定口径，并输出 Wilson 95% 区间。

每条评测行增加可空的 `touch_player_observed`。SkillCorner 按同一动态事件帧
判断下一个触球者是否实测；StatsBomb 恒为实测；无法确定者进入 `unknown`。
汇总分别报告实测、外推、未知三档，并提供仅实测触球者的
`overall_excluding_extrapolated_touch`。

这项命中率是模型间的描述性比较证据，不是职业足球评价标准，也不能证明模型
具有因果解释力或科学有效性。

相同比赛、事件和模型的重复 revision 在汇总前确定性去重，优先保留更新时间
最新的分析记录；完整 revision 明细仍保留在 JSON 中。`summary` 同时公开
`raw_event_evaluation_count`、`unique_event_count`、`unique_match_count` 和
`duplicate_rows_excluded`，避免把重复运行当成新增比赛证据。

## 调参集与独立评估集

运行小范围、确定性的参数敏感性分析：

```bash
PYTHONPATH=analytics:. .venv/bin/python scripts/tune_pitch_control.py
```

划分规则固定如下：

- `tuning`：本轮新增的公开数据集，只用于九组候选参数选择；
- `independent_evaluation`：固定的 `3869685` 与 `3895158`，不参与调参；
- `diagnostic`：原有 SkillCorner/Metrica 样例，只作运行诊断。

候选只按调参集 v2 命中率排序，同分使用稳定规则。最优候选必须在固定独立集
上同时满足“不低于原 v2”和“不低于同口径 v1”，否则保留原参数。输出为
`outputs/evaluation/tuning-latest.json` 与 `.md`。这是受控敏感性分析，不是
自动科学标定，也不把命中率解释为预测概率。
