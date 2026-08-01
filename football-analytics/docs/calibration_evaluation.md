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
forward`。每组分别输出 `effective_speed` 和 `reaction_time` 的 median、p25、
p75 和有效样本数。没有稳定球员 ID 或明确位置组的样本不会被强行分类。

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

关键帧每名球员的 `calibration.blend` 会公开本场样本数、先验样本数、位置组、
库中位数和是否实际融合。`calibration_source` 原有三档语义保持不变。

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

这项命中率是模型间的描述性比较证据，不是职业足球评价标准，也不能证明模型
具有因果解释力或科学有效性。重复 revision 可能来自同一比赛，不能视为相互独立
的新比赛样本。
