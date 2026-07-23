# 不同比赛阶段边路传中对进攻威胁形成的影响研究

这是一个 Python 足球数据分析项目框架，用于研究世界杯比赛中边路传中在不同比赛阶段的使用频率、成功率，以及它是否真正创造了射门、射正、进球或高威胁进攻。

项目重点不是只统计传球成功率，而是把“边路传中”继续连接到后续进攻结果：传中后是否形成射门、射正、进球、是否保持控球，以及传中前后简化 xT 的变化。

## 足球科研总仓库

本仓库用于持续同步当前和后续足球数据研究成果。现阶段包括：

- 根目录：2022 世界杯代表队边路传中与进攻威胁研究；
- `football_data_mvp/`：勒沃库森对多特蒙德单场事件数据、StatsBomb 360 站位和最近防守人距离对照；
- `football_spatial_threat/`：真实比赛数据接入、传球图和赛前空间情景研究；
- `football_flow_disturbance/`：流场扰动、传球线路压力和真实案例模板，作为独立 GitHub 子模块维护；
- `outputs/`：论文式图表、指标表和 Markdown 报告。

GitHub 默认同步代码、配置、Notebook、处理后数据、图表、表格和报告。可从公开来源重新下载的原始比赛 JSON、视频源文件、压缩包和运行缓存不会进入版本库。

## 项目结构

```text
.
├── data/
│   ├── raw/
│   └── processed/
├── notebooks/
│   └── 01_cross_threat_analysis.ipynb
├── outputs/
│   ├── figures/
│   └── tables/
├── src/
│   ├── config.py
│   ├── crosses.py
│   ├── data_loader.py
│   ├── metrics.py
│   ├── modeling.py
│   ├── report.py
│   ├── run_analysis.py
│   ├── statsbomb_data.py
│   ├── team_profiles.py
│   ├── visualization.py
│   └── xt.py
├── README.md
└── requirements.txt
```

## 安装与运行

```bash
pip install -r requirements.txt
python -m src.run_analysis --input data/events.csv --provider auto --output outputs
```

如果暂时没有真实数据，可以生成一份轻量示例数据并跑通完整流程：

```bash
python -m src.run_analysis --input data/sample_events.csv --make-sample-data --output outputs
```

可以调整传中后寻找射门的时间窗口：

```bash
python -m src.run_analysis --input data/events.csv --shot-window 10 --output outputs
```

## 2022 世界杯小组赛替代样本

目前公开 StatsBomb open-data 可直接使用的男足世界杯事件数据包括 2022、2018 等；本项目未把 2026 世界杯结论写死在代码中。若 2026 事件数据暂不可用，建议先用 2022 男足世界杯小组赛作为同结构替代样本，验证研究框架。

默认代表队：

- France / 法国：传统强队，转换进攻能力强；
- Argentina / 阿根廷：传统强队，控球与核心组织；
- England / 英格兰：传统强队，同时作为边路传中型代表；
- Brazil / 巴西：传统强队，边路个人能力与控球推进；
- Morocco / 摩洛哥：边路/反击型代表；
- Japan / 日本：亚洲球队，高压、转换、弱势控球样本。

收集并整理 StatsBomb open-data：

```bash
python -m src.statsbomb_data \
  --competition world_cup_2022 \
  --stage group \
  --teams France Argentina England Brazil Morocco Japan
```

生成文件：

```text
data/raw/statsbomb_open_data/
data/processed/worldcup_2022_group_stage_selected_events.csv
data/processed/worldcup_2022_group_stage_selected_matches.csv
data/processed/team_sample_metadata.csv
```

然后运行分析：

```bash
python -m src.run_analysis \
  --input data/processed/worldcup_2022_group_stage_selected_events.csv \
  --provider statsbomb \
  --output outputs \
  --teams France Argentina England Brazil Morocco Japan \
  --metadata data/processed/team_sample_metadata.csv \
  --dataset-note "2022 FIFA World Cup group-stage public StatsBomb open-data sample used as a 2026 research-design proxy."
```

说明：`worldcup_2022_group_stage_selected_events.csv` 保留样本队所在比赛的全部事件，但 `--teams` 会让指标只汇总样本队传中。这样既能正确判断传中后是否被对手拿球，也不会把对手球队混入最终球队比较。

如果你提供了一个可用的 StatsBomb open-data 本地目录，可以使用：

```bash
python -m src.statsbomb_data --source local --open-data-root /path/to/open-data
```

你之前提供的 `open-data-master.zip` 如果不可解压，脚本会只给出提示并跳过，不会把损坏文件写进 processed 数据。旁边的视频素材目录可用于后续案例剪辑或质性分析，不进入事件数据统计流程。

## 数据输入

项目支持 CSV、JSON、JSONL、NDJSON。默认适配 StatsBomb 或 Wyscout 风格事件数据，并会尽量把常见字段名统一成以下字段：

| 字段 | 说明 |
| --- | --- |
| `match_id` | 比赛 ID |
| `team` | 球队 |
| `player` | 球员 |
| `period` | 上下半场或加时阶段 |
| `minute` | 比赛分钟 |
| `second` | 秒 |
| `event_type` | 事件类型，例如 pass、shot |
| `pass_type` | 传球类型，例如 cross |
| `pass_height` | 传球高度，例如 ground、low、high |
| `pass_outcome` | 传球结果，空值通常视为成功 |
| `location_x` | 起点 x |
| `location_y` | 起点 y |
| `end_location_x` | 终点 x |
| `end_location_y` | 终点 y |
| `shot_outcome` | 射门结果 |
| `possession_id` | 控球回合 ID |

默认坐标统一到 StatsBomb 风格的 `120 x 80`。如果传入 Wyscout `100 x 100` 数据，`--provider auto` 会尝试自动缩放；也可以显式使用 `--provider wyscout`。

## 边路传中定义

传中识别逻辑位于 `src/crosses.py`，区域参数位于 `src/config.py`。

默认定义：

- 事件类型为 `pass`；
- 若存在 `pass_type=cross` 或 cross tag，则优先识别为传中；
- 否则要求起点位于进攻三区边路区域；
- 终点进入禁区或禁区附近；
- 若有 `pass_height`，划分为 `ground`、`low`、`high`；
- 若无高度信息，归为 `wide-area delivery`。

默认区域：

- 球场：`120 x 80`
- 进攻三区边路：`x=80-120`，左路 `y=0-18`，右路 `y=62-80`
- 禁区：`x=102-120`，`y=18-62`
- 禁区附近：`x=96-120`，`y=12-68`

这些参数都可以在 `src/config.py` 中调整。

## 时间段划分

默认比赛时间段：

- `0-15`
- `16-30`
- `31-45+`
- `46-60`
- `61-75`
- `76-90+`

如需修改，在 `src/config.py` 的 `AnalysisConfig.time_bins` 中调整。

## 核心指标

输出文件：`outputs/tables/cross_metrics.csv`

按球队、时间段、传中类型计算：

- `crosses_attempted`
- `crosses_completed`
- `cross_completion_rate`
- `shots_after_cross`
- `shot_creation_rate`
- `shots_on_target_after_cross`
- `shot_on_target_rate`
- `goals_after_cross`
- `goal_conversion_rate`
- `box_entry_rate`
- `retained_possession_rate`
- `average_xT_added_by_cross`

“传中后形成射门/射正/进球”默认指：同一球队、同一 possession、传中后 10 秒内发生对应 shot 事件。

## 简化 xT

`src/xt.py` 实现了一个可运行的简化 expected threat 思路：

- 将球场划分为网格；
- 用射门、射正、进球和进攻三区事件估计每个区域的威胁值；
- 计算每次传中从起点到落点的 xT 差值；
- 汇总为 `average_xT_added_by_cross`。

局限：这是探索性模型，不等同于成熟公开 xT 模型。正式研究中建议用更大样本、更稳定的 possession transition 模型或公开 xT 表进行校准。

## 图表输出

输出目录：`outputs/figures/`

- `cross_attempts_by_team_period.png`
- `shot_creation_rate_by_team_period.png`
- `completion_vs_shot_creation.png`
- `cross_start_end_heatmap.png`
- `cross_type_efficiency.png`
- `team_average_xt_added_ranking.png`

如果安装了 `mplsoccer`，会优先使用球场图；否则自动退回到 matplotlib 热力图。

## 统计分析

`src/modeling.py` 使用 logistic regression 分析“传中是否形成射门”。自变量包括：

- 时间段；
- 球队；
- 传中起点区域；
- 传中落点区域；
- 传中高度；
- 比赛阶段；
- 起点坐标。

输出文件：`outputs/tables/logistic_regression_coefficients.csv`

如果样本量不足，脚本会输出 caution，并避免给出不稳定系数。

## 自动报告

运行后自动生成：

```text
outputs/report.md
```

报告包括：

- research question
- data description
- cross definition
- methodology
- key metrics
- figures
- main findings
- limitations
- next steps

## 建议研究流程

1. 先用 `--make-sample-data` 跑通流程。
2. 把真实世界杯事件数据放入 `data/`。
3. 检查 `outputs/tables/cross_events_enriched.csv` 中的 `is_cross`、`start_zone`、`end_zone`、`cross_type` 是否符合你的研究定义。
4. 根据数据商坐标和标签微调 `src/config.py` 与 `src/data_loader.py`。
5. 再解释球队、时间段、传中类型与进攻威胁之间的关系。
