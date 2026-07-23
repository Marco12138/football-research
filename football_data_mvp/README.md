# Football Data MVP

## 项目目标

本项目是足球数据分析方向的第一版最小可行成果。目标是先跑通一个完整小闭环：

```text
读取一场比赛 -> 基础预处理 -> 生成 1-2 张核心图 -> 输出基础统计 -> 写清楚文档
```

本版本为第一版 MVP，目标是先完成单场比赛数据读取和基础可视化，为后续的空间威胁建模、interaction field / potential field、传球价值、压迫影响和球商评价打基础。

## 当前版本完成了什么

- 读取一场真实比赛的 StatsBomb event data；
- 将事件数据整理为统一字段；
- 将坐标标准化到 `120 x 80` 球场；
- 筛选单场比赛、传球事件和射门事件；
- 输出比赛、球队和球员三个层级的基础统计表；
- 生成传球图 `pass_map.png`；
- 生成传球起点热力图 `heatmap.png`；
- 生成成功与不成功传球分布图 `pass_success_map.png`；
- 接入一条真实 StatsBomb 360 freeze-frame，生成单次传球球员站位图；
- 计算传球人与最近防守人的几何距离，并完成三脚传球的压力对照；
- 将距离指标扩展到本场全部可用的360成功传球，完成分布、异常值和标签一致性检查；
- 对 `1.5–5.0m` 距离阈值进行敏感性分析，并检查球队与半场分组稳定性；
- 保存标准化核心事件数据 `data/processed/clean_events.csv`；
- 提供一个展示型 notebook。

## 当前分析结果

本场共读取 `3866` 条事件，其中包括 `1066` 次传球、`859` 次成功传球和 `30` 次射门。筛选传球、射门、带球、接球和盘带等核心事件后，共保留 `3046` 条标准化记录。

球队传球统计如下：

| 球队 | 传球次数 | 成功传球 | 成功率 |
| --- | ---: | ---: | ---: |
| Bayer Leverkusen | 727 | 608 | 83.63% |
| Borussia Dortmund | 339 | 251 | 74.04% |

勒沃库森本场传球成功率比多特蒙德高约 `9.59` 个百分点。该结果只描述这一场比赛中的事件表现，不能直接代表球队长期传控能力。

主要展示图为传球起点热力图，颜色越深表示该区域发起传球的次数越多：

![Bayer Leverkusen pass origin heatmap](outputs/figures/heatmap.png)

成功与不成功传球分布图作为补充结果，用于观察传球线路和失败传球的空间位置：

![Bayer Leverkusen pass success map](outputs/figures/pass_success_map.png)

## StatsBomb 360 单事件站位图

第一版选择第 `43:31` 分钟 Florian Wirtz 传给 Jonas Hofmann 的成功地面传球。该事件从 `[89.2, 49.8]` 推进至 `[102.4, 50.7]`，进入禁区，且事件字段标记 Wirtz 当时处于压力下。

![Bayer Leverkusen StatsBomb 360 pass frame](outputs/figures/player_positions_360_3895158.png)

图中共包含 `21` 名可见球员：`10` 名勒沃库森球员和 `11` 名多特蒙德球员。蓝色星形为传球人，蓝色圆形为同队球员，红色方形为对手，橙色菱形为门将，黑色箭头为传球方向，浅蓝区域为 StatsBomb 360 的可见范围。

StatsBomb Open Data 的 360 freeze-frame 不提供普通位置点的球员姓名或 ID，因此图中只根据事件数据标注传球人 Wirtz。Hofmann 是事件记录中的接球者，但图中不将某个位置点未经证据标记为 Hofmann。

## 最近防守人距离对照

项目将 StatsBomb `120 x 80` 坐标分别缩放到 `105 x 68` 米球场，再计算传球人与可见对手之间的欧氏距离。当前启发式分层为：小于 `2m` 为近距离高压，`2–4m` 为中距离压力，大于等于 `4m` 为远距离低压。

![Pass pressure comparison](outputs/figures/pass_pressure_comparison_3895158.png)

| 距离分层 | 传球 | 时间 | 最近防守人距离 | StatsBomb 受压标记 |
| --- | --- | ---: | ---: | --- |
| 近距离高压 | Wirtz → Hofmann | 43:31 | 1.61m | 是 |
| 中距离压力 | Kossonou → Hofmann | 39:26 | 3.04m | 否 |
| 远距离低压 | Kossonou → Frimpong | 55:09 | 6.70m | 否 |

三脚事件均为勒沃库森成功地面禁区进入传球，以减少传球结果、高度和目标区域差异。距离分层是项目的可解释启发式指标，不等同于 StatsBomb 官方 `under_pressure` 标签，也尚未经过大样本验证。

## 全场成功传球压力验证

项目进一步处理了本场所有具有可用 360 freeze-frame、传球人位置和至少一名可见对手的成功传球，共得到 `724` 个样本，其中勒沃库森 `522` 次、多特蒙德 `202` 次。

![Completed-pass pressure validation](outputs/figures/pass_pressure_validation_3895158.png)

主要结果如下：

| 指标 | 结果 |
| --- | ---: |
| StatsBomb `under_pressure=True` | 109 次 |
| 几何代理有压力（最近对手 < 4m） | 450 次 |
| 总体一致率 | 51.8% |
| 几何代理精确率 | 23.3% |
| 几何代理召回率 | 96.3% |
| F1 | 0.376 |
| Cohen's kappa | 0.176 |

StatsBomb 有压样本的最近防守人距离中位数为 `1.45m`，无压样本为 `3.66m`，说明距离与压力标记在总体方向上有关。小于 `2m` 的高压距离层中，StatsBomb 有压比例为 `48.8%`；`2–4m` 层为 `8.1%`；大于等于 `4m` 层仅为 `1.5%`。

但以 `4m` 直接二分会产生 `345` 个假阳性，一致率和 kappa 均较低。这表明最近防守人距离适合做高敏感度筛查，却不足以单独重建 StatsBomb 压力标注。真实压力还与防守者朝向、接近速度、是否主动施压、持球人身体姿态及可见区域有关。

按 `1.5 × IQR` 规则识别出 `49` 个高距离异常值，阈值约为 `9.84m`。其中部分来自门将或远离主要对抗区域的传球，说明 StatsBomb 360 只记录事件时刻可见球员，最近“可见”对手不一定等于全场真实最近对手。

## 距离阈值敏感性分析

项目以 `0.25m` 为步长扫描 `1.5–5.0m`，对每个阈值计算 precision、recall、specificity、F1、balanced accuracy 和 Cohen's kappa，并在两队及上下半场重复相同分析。

![Pressure threshold sensitivity](outputs/figures/pass_pressure_threshold_sensitivity_3895158.png)

总体结果显示：

| 评价目标 | 最佳阈值 | 关键结果 |
| --- | ---: | --- |
| F1 | 1.75m | F1 0.610，precision 56.7%，recall 66.1% |
| Cohen's kappa | 1.75m | Kappa 0.535 |
| Balanced accuracy | 2.25m | Balanced accuracy 83.2%，recall 85.3% |
| 原规则 | 4.00m | F1 0.376，precision 23.3%，recall 96.3% |

分组最佳 F1 阈值为：勒沃库森 `1.75m`、多特蒙德 `2.00m`、上半场 `1.75m`、下半场 `1.75m`。候选阈值集中在 `1.75–2.00m`，说明最佳 F1 阈值在本场内部具有一定稳定性；但不同评价目标仍会给出不同答案。

当前暂将 `1.75–2.25m` 视为本场候选区间，而不宣布单一通用阈值。`1.75m` 更适合平衡精确率与召回率，`2.25m` 更适合减少漏判。由于调参与验证使用同一场比赛，这些结果可能偏乐观，仍需在其他比赛上做外部验证。

## 默认数据来源

默认使用 StatsBomb 官方 Open Data 中的一场 2023/24 德甲比赛：

- Match: Bayer Leverkusen vs Borussia Dortmund
- Date: 2023-12-03
- Score: 1-1
- match_id: `3895158`
- Events snapshot: https://raw.githubusercontent.com/statsbomb/open-data/533862946a73/data/events/3895158.json
- StatsBomb 360 snapshot: https://raw.githubusercontent.com/statsbomb/open-data/533862946a73/data/three-sixty/3895158.json

事件与360数据均固定使用 StatsBomb 官方初始发布提交 `533862946a73`。当前 `master` 中该场比赛的 events 和 three-sixty 文件来自不同数据修订版本，事件 UUID 无法直接关联；固定快照中 `3312/3312` 个 360 UUID 均能与事件数据匹配，因此可以稳定复现。

图表和报告中应注明：

```text
Data: StatsBomb Open Data
```

## 数据字段说明

事件数据至少希望支持以下字段。若字段缺失，代码会补为 `None` 并给出 warning。

- `match_id`
- `team`
- `player`
- `player_id`
- `event_type`
- `minute`
- `second`
- `location_x`
- `location_y`
- `end_location_x`
- `end_location_y`
- `pass_outcome`
- `pass_type`
- `shot_outcome`
- `possession_id`

如果后续接入位置数据，也希望支持：

- `frame_id`
- `timestamp`
- `player_id`
- `team`
- `x`
- `y`
- `vx`
- `vy`
- `speed`

## 安装方法

```bash
pip install -r requirements.txt
```

## 运行方法

```bash
python main.py
```

运行后会自动下载或读取缓存数据，并生成图表和表格。

## 输出结果

图表：

- `outputs/figures/pass_map.png`
- `outputs/figures/heatmap.png`
- `outputs/figures/pass_success_map.png`
- `outputs/figures/player_positions_360_3895158.png`
- `outputs/figures/pass_pressure_comparison_3895158.png`
- `outputs/figures/pass_pressure_validation_3895158.png`
- `outputs/figures/pass_pressure_threshold_sensitivity_3895158.png`

表格：

- `outputs/tables/match_summary.csv`
- `outputs/tables/event_summary_by_player.csv`
- `outputs/tables/team_pass_success.csv`
- `outputs/tables/player_pass_success.csv`
- `outputs/tables/player_touch_summary.csv`
- `outputs/tables/selected_pass_360.csv`
- `outputs/tables/pass_pressure_comparison.csv`
- `outputs/tables/all_completed_pass_pressure_360.csv`
- `outputs/tables/pressure_validation_summary.csv`
- `outputs/tables/pressure_threshold_sensitivity.csv`
- `outputs/tables/pressure_threshold_recommendations.csv`

处理后数据：

- `data/processed/clean_events.csv`

项目记录：

- `docs/progress_2026-07-23.md`

原始数据：

- `data/raw/statsbomb_events_3895158.json`
- `data/raw/statsbomb_three_sixty_3895158.json`

## 项目结构

```text
football_data_mvp/
├── data/
│   ├── raw/
│   └── processed/
├── docs/
│   └── progress_2026-07-23.md
├── notebooks/
│   └── 01_single_match_demo.ipynb
├── src/
│   ├── data_loader.py
│   ├── metrics.py
│   ├── pressure_metrics.py
│   ├── preprocess.py
│   ├── threshold_sensitivity.py
│   ├── visualizations.py
│   └── config.py
├── tests/
│   └── test_pressure_metrics.py
├── outputs/
│   ├── figures/
│   └── tables/
├── README.md
├── requirements.txt
└── main.py
```

## 当前局限性

- 当前只分析一场比赛；
- 当前使用 event data 和一个事件时刻的 StatsBomb 360 freeze-frame，不使用连续 tracking data；
- 当前热力图只是基础空间分布，不是 xT、VAEP 或深度学习模型；
- StatsBomb 360 是事件时刻 freeze-frame 数据，不是连续 tracking data；
- StatsBomb Open Data 的 360 位置点缺少普通球员姓名和 ID，不能完整标注所有可见球员；
- 米制距离通过球场尺度换算得到，是近似值而非光学追踪测量；
- 单场724次成功传球的验证显示，单一距离阈值对 StatsBomb 压力标签具有高召回、低精确特征；
- StatsBomb 360 仅包含相机可见区域，异常的大距离可能反映对手不可见，而非真正无人施压；
- 最近防守人距离未考虑防守者朝向、速度、动作意图和持球人身体姿态；
- 阈值在同一场比赛上选择和评价，尚未进行跨比赛外部验证；
- 两队和半场分组样本量不同，分组最优阈值只用于稳定性检查；
- 当前尚未评价传球线路压力、接球点压力、传球价值或跑动扰动。

## 2026-07-23 完成记录

- 从仓库根目录运行 `python main.py`，完整流程无报错；
- 核对事件总数、传球数、成功传球数和球队统计表，汇总结果一致；
- 确认传球起点热力图和传球成功分布图能够正常生成；
- 接入固定版本 StatsBomb 360，验证 `3312/3312` 个事件 UUID 直接匹配；
- 生成 Wirtz 在第 `43:31` 分钟禁区进入传球的真实球员站位图；
- 计算最近防守人距离，并生成高、中、低三脚传球压力对照表与对照图；
- 将指标扩展至 `724` 次可用成功传球，完成距离分布、IQR异常值与标签一致性验证；
- 扫描 `1.5–5.0m` 的15个阈值，完成总体、球队和半场敏感性分析；
- 将结果、解释边界和下一步计划整理到[今日进展文档](docs/progress_2026-07-23.md)。

## 下一步计划

1. 在候选区间基础上加入防守者相对方向，检验是否减少近距离假阳性；
2. 再加入传球线路邻近度和接球点压力，并做逐项消融对照；
3. 在另一场具有360数据的比赛上做外部验证；
4. 只有复合压力指标稳定后，再进入简化空间威胁研究。
