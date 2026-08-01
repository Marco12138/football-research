# Pitch Control v2 参数敏感性与独立评测门槛

- 生成时间：`2026-08-01T07:48:34.869001+00:00`
- 候选数：`9`
- 调参集最优：`lambda_1_8`
- 最终采用：`lambda_1_8`
- 独立评测门槛：`candidate_preserves_independent_performance`

## 调参集

| 候选 | 参数覆盖 | 独立事件 | v1 | v2 | 差值 |
|---|---|---:|---:|---:|---:|
| `default` | `{}` | 574 | 54.5% | 61.7% | +7.1 个百分点 |
| `lambda_1_2` | `{"lambda_": 1.2}` | 574 | 54.5% | 58.7% | +4.2 个百分点 |
| `lambda_1_8` | `{"lambda_": 1.8}` | 574 | 54.5% | 64.3% | +9.8 个百分点 |
| `prior_10` | `{"prior_strength": 10.0}` | 574 | 54.5% | 61.7% | +7.1 个百分点 |
| `prior_40` | `{"prior_strength": 40.0}` | 574 | 54.5% | 61.7% | +7.1 个百分点 |
| `reach_20` | `{"max_reach": 20.0}` | 574 | 54.5% | 62.9% | +8.4 个百分点 |
| `reach_30` | `{"max_reach": 30.0}` | 574 | 54.5% | 61.7% | +7.1 个百分点 |
| `speed_p80` | `{"speed_percentile": 80.0}` | 574 | 54.5% | 61.7% | +7.1 个百分点 |
| `speed_p90` | `{"speed_percentile": 90.0}` | 574 | 54.5% | 61.3% | +6.8 个百分点 |

## 独立评测门槛

- 原参数 v2：`64.8%`
- 候选参数 v2：`67.2%`
- 同口径 v1：`59.2%`

若候选参数使固定独立评测集 v2 命中率下降，系统保留原参数。这些命中率仅是描述性模型比较，不构成科学有效性证明。

## 局限

- Parameter search is a small deterministic sensitivity grid, not automated scientific optimization.
- Hit rates are descriptive model comparisons and do not prove scientific validity.
- The fixed independent set contains Argentina vs France and Bayer Leverkusen vs Borussia Dortmund.
