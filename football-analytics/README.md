# Football Interaction Analytics Platform

一个面向足球比赛分析、科研展示和教练复盘的独立 Web 应用。项目把
StatsBomb 事件数据读取、基础比赛指标、足球场图表、实验性
Interaction Field（交互场）和结构化报告放进同一个可复现流程，并通过
稳定的 `analysis_id` REST API 为其他数据分析网站预留互通接口。

> 当前版本为 Phase 1–8 的 MVP。它强调可运行、可解释和证据边界，不把
> Interaction Field 描述为真实流体流场，也不把实验结果声明为经过验证的
> 职业球员评价标准。

## 已完成能力

- 上传 StatsBomb `events.json`，可选加入比赛信息、阵容和 360 数据。
- 打开内置真实比赛样例，无需提交大型原始 JSON。
- 校验 JSON、统一事件字段、按全场/半场/自定义时间/控球回合筛选。
- 计算传球、传球成功率、射门、进球、事件触球代理和进攻区域分布。
- 生成事件图、触球热力图、成功传球网络、射门图和 Interaction Field。
- 通过 SQLite 保存任务元数据，通过不可变 revision 保留每次重算结果。
- 导出结构化 JSON、PNG 图表和 Markdown 报告。
- 提供首页、上传页、分析详情页和模型实验页。
- 提供标准 REST API、CORS 配置和无框架示例客户端。

## 真实样例

| 项目 | 内容 |
| --- | --- |
| 赛事 | 2023/24 德甲 |
| 比赛 | Bayer Leverkusen vs Borussia Dortmund |
| 日期 | 2023-12-03 |
| 比分 | 1-1 |
| StatsBomb match ID | `3895158` |
| 固定数据版本 | `533862946a73` |

完整流程的已验证结果：

- 事件：3,866 条
- 传球：1,066 次，其中 859 次成功
- 射门：30 次
- 勒沃库森：727 次传球，608 次成功，成功率 83.63%，24 次射门
- 多特蒙德：339 次传球，251 次成功，成功率 74.04%，6 次射门
- 可关联的 360 freeze-frame：3,312 个
- 默认 Interaction Field 抽样：200 个事件时刻

这些数字只描述本场及所选时间区间，不代表球队的长期能力。

## Interaction Field

第一版模型在 `120 × 80` 球场上建立默认 `60 × 40` 网格。每名可见球员
在自身位置周围产生二维高斯标量影响：

```text
influence(x, y) = exp(-0.5 × ((dx / sigma_x)^2 + (dy / sigma_y)^2))^decay
```

同队球员影响相加后得到主队场和客队场，归一化优势为：

```text
advantage = (home_field - away_field) / (home_field + away_field + epsilon)
```

结果约在 `[-1, 1]`：正值表示主队影响更强，负值表示客队影响更强。模型
参数集中在 `InteractionFieldConfig`：

- `grid_x`, `grid_y`：网格精度。
- `influence_radius`：无速度信息时的默认影响半径。
- `speed_weight`：速度对沿运动方向影响范围的调整。
- `direction_weight`：方向观测对各向异性的调整。
- `decay_exponent`：影响随距离衰减的速度。
- `max_frames`：区间内最多等距抽取的 freeze-frame 数。

StatsBomb 360 没有连续速度和朝向观测，因此样例会自动退化为各向同性
高斯；页面会明确显示速度和方向当前不可用。360 是事件发生时的可见区域
快照，不是连续 tracking data。

## 项目结构

```text
football-analytics/
├── analytics/football_analytics/   # 纯 Python 分析包
├── backend/app/                    # FastAPI、任务、SQLite、文件服务
├── frontend/templates/             # Jinja2 页面
├── frontend/static/                # 原生 JavaScript 与 CSS
├── data/sample/                    # 样例清单，不含大型原始数据
├── tests/                          # 数据、筛选、数学模型和 API 测试
├── docs/                           # 架构、API 和互通说明
├── var/                            # 本地运行文件，Git 忽略
├── main.py
└── pyproject.toml
```

新项目使用唯一包名 `football_analytics`，不会运行时导入父仓库中多套同名
`src` 包，也不会修改既有足球研究项目。

## 数据输入

必需文件：

- `events.json`：StatsBomb 单场或多场事件数组。

可选文件：

- `matches.json`：比赛双方、日期、赛事和比分。
- `lineups.json`：完整阵容。
- `three-sixty.json`：事件 UUID 对应的可见区域和球员 freeze-frame。

稳定事件模型保留：事件 ID、比赛 ID、index、period、minute、second、
elapsed seconds、球队、球员、事件类型、起终点、传球接收者、传球结果、
射门结果、xG、控球回合、比赛模式和受压迫标记。嵌套字段缺失时填为
`None` 并写入能力检查，不虚构日期、名单、位置、速度或方向。

关键指标定义：

- 成功传球：StatsBomb `pass.outcome` 为空。
- 触球代理：事件数据中的 on-ball action 计数，不等同于官方光学触球。
- 传球网络：成功传球的 passer-recipient 边，图中只显示至少 2 次的连接。
- 进攻区域：标准化坐标的防守三区、中三区和进攻三区。
- 时间区间：按比赛 elapsed seconds 计算，起止边界均包含。

## 安装

需要 Python 3.11 或更高版本。

```bash
cd /Users/hamiltonyoung/Documents/足球科研/football-analytics
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[test]"
```

也可以使用：

```bash
python -m pip install -r requirements.txt
```

## 本地运行

```bash
cd /Users/hamiltonyoung/Documents/足球科研/football-analytics
python main.py
```

浏览器打开：

- 应用：`http://127.0.0.1:8000`
- API 文档：`http://127.0.0.1:8000/docs`
- 健康检查：`http://127.0.0.1:8000/health`

`.env.example` 列出可配置环境变量。当前版本直接读取系统环境变量；如端口已
占用，可在启动前执行 `export FOOTBALL_ANALYTICS_PORT=8010`。

首页点击 **Open sample match** 会从 StatsBomb Open Data 的固定提交下载并
缓存四个 JSON，创建分析任务并跳转到详情页。之后可在模型实验页修改时间
区间和模型参数，系统会创建新的 revision，旧结果不会被覆盖。

## 示例界面

![Football Interaction Analytics 首页](docs/screenshots/home.png)

![单场比赛分析详情](docs/screenshots/analysis-detail.png)

![基础图表展示](docs/screenshots/analysis-visuals.png)

模型实验页截图见
[docs/screenshots/model-experiment.png](docs/screenshots/model-experiment.png)。

## API

基础路径：`/api/football/analyses`

```text
POST /api/football/analyses
GET  /api/football/analyses/{analysis_id}
GET  /api/football/analyses/{analysis_id}/results
GET  /api/football/analyses/{analysis_id}/report?format=markdown|json
POST /api/football/analyses/{analysis_id}/recalculate
```

创建样例任务：

```bash
curl -X POST http://127.0.0.1:8000/api/football/analyses \
  -F sample_id=leverkusen-dortmund-3895158
```

重新计算 40:00–50:00：

```bash
curl -X POST \
  http://127.0.0.1:8000/api/football/analyses/ANALYSIS_ID/recalculate \
  -H "Content-Type: application/json" \
  -d '{
    "segment": {
      "preset": "custom",
      "start_second": 2400,
      "end_second": 3000
    },
    "interaction_field": {
      "influence_radius": 8.0,
      "max_frames": 120
    }
  }'
```

详细合约见 [docs/api_contract.md](docs/api_contract.md)，外部网站示例见
[docs/integration_client.py](docs/integration_client.py)。通过
`FOOTBALL_ANALYTICS_CORS_ORIGINS` 配置允许调用 API 的既有网站域名。
当服务不是 `8000` 端口时，可用
`FOOTBALL_ANALYTICS_BASE_URL=http://127.0.0.1:8010 python docs/integration_client.py`
验证外部客户端。

## 结果与报告

每个分析的运行文件保存在：

```text
var/analyses/{analysis_id}/
├── inputs/
└── revisions/{revision}/
    ├── figures/
    │   ├── event_map.png
    │   ├── touch_heatmap.png
    │   ├── pass_network.png
    │   ├── shot_map.png
    │   └── interaction_field.png
    ├── result.json
    └── report.md
```

上传文件、SQLite、下载缓存和运行结果均被 `.gitignore` 排除，不会作为大型
原始数据提交到仓库。结构化结果中的图表 URL 由后端按白名单提供。

## 数据来源与引用

样例使用 [StatsBomb Open Data](https://github.com/statsbomb/open-data)。
使用或展示结果时应注明 `Data: StatsBomb Open Data`，并遵守仓库中的
数据使用和品牌指引。为保证比赛 `3895158` 的事件 UUID 与 360 数据可复现，
样例统一固定在官方提交 `533862946a73`；不要把当前 `master` 的 events 与
该历史版本的 360 文件混用。

## 已知限制

- Interaction Field 是启发式标量影响模型，尚未用比赛结果或专家评分校准。
- 360 只覆盖事件时刻和摄像机可见区域，不能代表连续空间控制。
- 样例缺少速度与朝向，相关权重不会产生实际效果。
- 全场场图是最多 200 个事件时刻的等距样本平均，不是逐帧平均。
- 触球数是事件代理，传球网络位置是事件平均位置。
- MVP 后台任务依赖 FastAPI 进程，不是生产级持久任务队列。
- 开发阶段没有账号、权限、PDF、深度学习、xT 或 VAEP。

## 下一阶段

1. 在 3–5 个明确事件片段上展示单帧 Interaction Field 并记录模型表现。
2. 加入可解释的最近防守人距离、相对方向、线路邻近度和接球点压力。
3. 用真实结果和专家评价校准影响半径与衰减参数。
4. 为外部网站增加 API key、持久任务队列和对象存储。
5. 在事件证据稳定后，再研究简化传球价值和空间威胁，不提前引入复杂模型。

## 测试

```bash
python -m pytest
```

测试覆盖合法/损坏数据、缺失可选文件、时间边界、控球回合、高斯对称性、
半径变化、方向退化、多球员叠加、优势范围、API 创建/查询/结果/报告/重算
和未知 `analysis_id`。当前版本通过 12 项测试。
