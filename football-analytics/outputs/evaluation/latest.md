# Pitch Control v1/v2 评测结果

- 生成时间：`2026-08-01T06:08:33.198149+00:00`
- 状态：`completed`
- 纳入 analysis revision：`12`
- 数据来源：`SkillCorner, StatsBomb`

## 汇总

| 模型 | 命中 | 样本数 | 命中率 | Wilson 95% 区间 |
|---|---:|---:|---:|---:|
| v1 | 578 | 1013 | 57.1% | 54.0%–60.1% |
| v2 | 639 | 1013 | 63.1% | 60.1%–66.0% |

v2 与 v1 的命中率差为 `+6.0 个百分点`。该结果是同一证据口径下的描述性模型比较，不是模型科学有效性证明。

## 分析明细

| Analysis | Revision | 来源 | 关键时刻 | 可评价 | v1 | v2 |
|---|---:|---|---:|---:|---:|---:|
| `2b76b131-7f1a-4ad1-999b-5e18d7025cb1` | 1 | SkillCorner | 2 | 1 | 0.0% | 0.0% |
| `32df88ba-1456-4a10-8975-7c98ecb31f82` | 1 | SkillCorner | 2 | 1 | 0.0% | 0.0% |
| `f09a6d08-9c45-41e2-b5e5-37b67258524a` | 1 | StatsBomb | 340 | 247 | 62.8% | 68.4% |
| `7bd08627-79eb-4ae9-aa3c-470ffccb5295` | 1 | StatsBomb | 309 | 253 | 55.7% | 61.3% |
| `ea554a10-fe05-413a-848a-703f6b28e66a` | 1 | StatsBomb | 309 | 253 | 55.7% | 61.3% |
| `ea554a10-fe05-413a-848a-703f6b28e66a` | 2 | StatsBomb | 309 | 253 | 55.7% | 63.2% |
| `73204384-9a08-4b73-8873-76f400e5c097` | 2 | SkillCorner | 2 | 0 | 数据不足 | 数据不足 |
| `73204384-9a08-4b73-8873-76f400e5c097` | 3 | SkillCorner | 2 | 1 | 0.0% | 0.0% |
| `73204384-9a08-4b73-8873-76f400e5c097` | 4 | SkillCorner | 2 | 1 | 0.0% | 0.0% |
| `73204384-9a08-4b73-8873-76f400e5c097` | 5 | SkillCorner | 2 | 1 | 0.0% | 0.0% |
| `73204384-9a08-4b73-8873-76f400e5c097` | 6 | SkillCorner | 2 | 1 | 0.0% | 0.0% |
| `73204384-9a08-4b73-8873-76f400e5c097` | 7 | SkillCorner | 2 | 1 | 0.0% | 0.0% |

## 局限

- Hit rate compares team control at an evidenced next-touch point; it does not prove scientific model validity.
- Completed-pass recipient and endpoint are used when they are the strongest direct next-touch evidence.
- Other anchors require a located on-ball event executor within two seconds.
- StatsBomb 360 is event-time freeze-frame evidence, not continuous tracking.
- Tracking broadcast extrapolation and provider identity uncertainty remain in the source evidence.
- Repeated local revisions are reported separately and may represent the same underlying match clip.
