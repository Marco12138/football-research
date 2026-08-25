# Football Interaction Analytics Platform 开发者交接说明

> 更新时间：2026-08-13  
> 生产网站：[https://football-research-neon.vercel.app](https://football-research-neon.vercel.app)  
> GitHub：[Marco12138/football-research](https://github.com/Marco12138/football-research)  
> 当前生产基线提交：`27d8ccb`（`main`）

## 1. 交接范围与代码基线

本项目是一个面向足球比赛分析、教练复盘和科研验证的 Web 应用，主要能力包括：

- StatsBomb 事件、阵容及 360 freeze-frame 数据读取；
- 连续 tracking 数据读取、校验、速度估计与分块回放；
- 传球、射门、触球代理、进攻区域和传球网络等基础分析；
- Interaction Field / Pitch Control v1、v2；
- 关键片段评分、高密度事件快照回放和人工复核；
- Metrica 防守交互六力项分解；
- SkillCorner 独立来源复现；
- JSON、PNG、CSV、Markdown 和一页复盘简报输出；
- 通过 `analysis_id` 和 revision 提供稳定 REST API。

### 代码源说明

协作开发以 GitHub `main` 分支为唯一代码基线。当前目录
`/Users/hamiltonyoung/Documents/足球科研/football-analytics` 是一个较早的本地副本，
尚不包含最新的 SkillCorner 独立复现、Cloudflare 持久化和 Metrica Game 1/2 产品化文件。
开发者应先从 GitHub 拉取最新代码，不应直接把这个旧副本整体推回远端。

已验证的最新完整本地 checkout 曾位于：

```text
/Users/hamiltonyoung/Library/Application Support/FootballAnalytics/
source-20260812-1132/football-analytics
```

该路径只用于说明已部署版本的本地来源；其他开发者应使用 GitHub clone，不应硬编码此路径。

## 2. 总体架构

```mermaid
flowchart LR
    Browser["Jinja2 + 原生 JS/CSS"] --> API["FastAPI REST API"]
    API --> Service["AnalysisService"]
    Service --> Engine["football_analytics 纯 Python 包"]
    Service --> Repo["AnalysisRepository"]
    Repo --> SQLite["本地 SQLite"]
    Repo --> Worker["Cloudflare Worker"]
    Worker --> D1["D1: 分析与人工复核元数据"]
    Worker --> R2["R2: 输入、结果、图表与回放分块"]
    Vercel["Vercel Serverless"] --> API
```

架构原则：

- 数学分析包不依赖 FastAPI；
- API 路由不直接实现复杂分析逻辑；
- 前端只消费 REST JSON，不在浏览器重算研究模型；
- 本地与公网使用同一 FastAPI 应用；
- 公网文件与元数据分别进入 R2 和 D1；
- 每次重算生成新 revision，不覆盖旧结果；
- 不同数据供应商独立建模和验证，不混合训练后冒充跨来源结论。

## 3. 项目结构

```text
football-analytics/
├── analytics/football_analytics/       # 与 Web 解耦的 Python 分析包
│   ├── ingestion/                      # StatsBomb 与 tracking 事件读取
│   ├── metrics/                        # 基础指标、关键片段规则评分
│   ├── interaction_field/              # v1/v2、标定、补位、评测、向量场
│   ├── providers/                      # 数据源注册表与适配器
│   ├── tracking/                       # 连续位置模型、运动学和回放分块
│   ├── visualization/                  # PNG 足球图表
│   ├── reporting/                      # Markdown 和规则化摘要
│   ├── defensive_forces.py             # 防守移动基础数据与基线
│   ├── defensive_forces_phase2.py      # 六力项、状态系数与留一验证
│   ├── defensive_forces_skillcorner.py # SkillCorner 独立来源适配
│   ├── defensive_sequence.py           # 防守交互片段打包
│   ├── config.py                       # 集中参数配置
│   ├── domain.py                       # 标准领域对象
│   ├── filters.py                      # 时间、半场和控球筛选
│   └── pipeline.py                     # 单 revision 完整分析流程
├── backend/app/
│   ├── api/                            # analyses、datasets、evaluation API
│   ├── repositories/                   # SQLite / D1 元数据访问
│   ├── services/                       # 分析编排、文件和缓存管理
│   ├── cloud_persistence.py            # Cloudflare 网关客户端
│   ├── cloud_seed.py                   # 公网内置分析注册
│   ├── database.py                     # SQLAlchemy 模型和会话
│   ├── schemas.py                      # API 请求模型
│   ├── settings.py                     # 环境变量和运行路径
│   └── main.py                         # FastAPI 应用、页面及中间件
├── frontend/
│   ├── templates/                      # Jinja2 页面
│   └── static/
│       ├── js/                         # 原生 JavaScript 页面逻辑
│       ├── css/                        # 应用与打印样式
│       └── i18n/messages.json          # 中英文界面字典
├── api/index.py                        # Vercel ASGI 入口
├── cloudflare/
│   ├── worker.js                       # 私有持久化网关
│   ├── schema.sql                      # D1 analyses / feedback 表
│   └── wrangler.jsonc                  # R2、D1 bindings
├── cloud_seed/                         # 可复现内置样例输入
├── vercel_frontend/data/               # 公网只读分析快照
├── data/sample/                        # 小型格式样例
├── outputs/                            # 研究评测和派生结果
├── scripts/                            # 数据下载、评测与打包脚本
├── tests/                              # 单元、API 和回归测试
├── docs/                               # 方法、架构和验证文档
├── var/                                # 本地数据库与分析产物，Git 忽略
├── main.py                             # 本地一键启动入口
├── pyproject.toml
├── .env.example
└── vercel.json
```

## 4. 技术栈

### 分析与后端

- Python 3.11+
- FastAPI + Uvicorn
- Pydantic
- SQLAlchemy 2
- pandas / NumPy
- Matplotlib
- requests
- pytest / httpx

### 前端

- Jinja2 服务端模板；
- 原生 JavaScript；
- 原生 CSS；
- Canvas 绘制回放、Interaction Field 和防守作用箭头；
- 无 Node 构建步骤；
- 中英文文案来自 `frontend/static/i18n/messages.json`。

### 部署与存储

- Vercel：页面和 FastAPI Serverless Function；
- Cloudflare Worker：Vercel 与存储之间的私有 Bearer 网关；
- Cloudflare D1：`analysis_id`、revision、状态和人工评价；
- Cloudflare R2：上传文件、结果 JSON、PNG、Markdown 和动画分块；
- SQLite：本地开发元数据，以及 Serverless 单次请求中的临时缓存。

浏览器不得直接持有 Cloudflare Token，也不应直接读写 R2/D1。

## 5. 端到端数据流程

1. 用户选择内置数据集，或上传 StatsBomb `events.json` 和可选文件。
2. API 创建稳定 `analysis_id`，元数据状态依次为 `queued/running/completed/failed`。
3. ingestion 层安全展开嵌套字段并形成标准事件表。
4. filters 层按全场、半场、自定义时间或 possession 过滤。
5. metrics 层计算基础指标和确定性关键片段评分。
6. interaction_field 层根据数据能力选择 v1/v2 和相应标定来源。
7. visualization/reporting 生成 PNG、JSON、CSV 和 Markdown。
8. 结果写入不可变 revision 目录。
9. 本地模式保存到 `var/` 和 SQLite；公网模式同步至 R2/D1。
10. 前端通过 `analysis_id + revision` 查询并渲染同一结果。

标准主流程入口是：

```text
analytics/football_analytics/pipeline.py::run_analysis()
```

## 6. 前端页面与职责

| 页面 | 路径 | 主要文件 |
| --- | --- | --- |
| 工作首页 | `/` | `home.html`, `home.js` |
| 数据上传 | `/upload` | `upload.html`, `upload.js` |
| 数据集目录 | `/datasets` | `datasets.html`, `datasets.js` |
| 2026 证据页 | `/world-cup-2026` | `world_cup_2026.*` |
| 分析详情 | `/analyses/{analysis_id}` | `analysis.html`, `analysis.js` |
| 模型实验 | `/analyses/{analysis_id}/model` | `model.html`, `model.js` |
| 一页简报 | `/analyses/{analysis_id}/brief` | `brief.html`, `brief.js`, `brief.css` |

`analysis.js` 维护统一回放状态，负责：

- 全场 200 帧抽样回放；
- 高密度事件快照回放；
- 连续 tracking 分块回放；
- 关键片段和个人事件跳转；
- v1/v2 Pitch Control 切换；
- Metrica 六力项分解和射门锚点选择；
- 人工复核提交。

不要为新片段另建第二套时间轴状态。

## 7. 后端设置

### 入口与职责

- `main.py`：本地启动 Uvicorn；
- `api/index.py`：Vercel ASGI 入口；
- `backend/app/main.py`：FastAPI app、中间件、模板和异常格式；
- `backend/app/services/analysis.py`：分析任务、revision、回放和研究结果编排；
- `backend/app/services/storage.py`：运行目录、打包快照和分块路径；
- `backend/app/repositories/analyses.py`：本地 SQLite / Cloudflare D1 双模式仓库。

### 主要环境变量

```text
FOOTBALL_ANALYTICS_HOST=127.0.0.1
FOOTBALL_ANALYTICS_PORT=8012
FOOTBALL_ANALYTICS_RELOAD=false
FOOTBALL_ANALYTICS_VAR_DIR=./var
FOOTBALL_ANALYTICS_DATABASE_URL=sqlite:///./var/football_analytics.db
FOOTBALL_ANALYTICS_CORS_ORIGINS=http://localhost:8012,http://127.0.0.1:8012

FOOTBALL_ANALYTICS_CLOUD_STORAGE=cloudflare
FOOTBALL_ANALYTICS_CLOUD_GATEWAY_URL=<Cloudflare Worker URL>
FOOTBALL_ANALYTICS_CLOUD_GATEWAY_TOKEN=
```

Cloudflare 和 Vercel 的密钥只能设置在各自 Secret / Environment Variables 中，
不得提交到仓库、浏览器 JavaScript 或 Markdown。

## 8. 主要 API

API 前缀：`/api/football`。

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| `GET` | `/analyses` | 最近分析列表 |
| `POST` | `/analyses` | 上传文件或创建样例分析 |
| `GET` | `/analyses/{id}` | 状态、比赛和 revision |
| `GET` | `/analyses/{id}/results` | 完整结构化结果 |
| `GET` | `/analyses/{id}/report` | Markdown 或 JSON 报告 |
| `POST` | `/analyses/{id}/recalculate` | 新建参数 revision |
| `GET` | `/analyses/{id}/key-moments.csv` | 关键片段 CSV |
| `GET` | `/analyses/{id}/dense-segment` | 高密度真实事件快照 |
| `GET` | `/analyses/{id}/keyframes/{event_id}/pitch-control` | 单事件 v1/v2 控制力 |
| `GET` | `/analyses/{id}/animation/manifest` | tracking/快照动画清单 |
| `GET` | `/analyses/{id}/animation/chunks/{chunk_id}` | 动画分块 |
| `POST` | `/analyses/{id}/tracking` | 上传连续 tracking CSV |
| `GET` | `/analyses/{id}/tracking/quality` | tracking 质量报告 |
| `GET` | `/analyses/{id}/defensive-interaction` | Metrica Phase 2 片段 |
| `POST` | `/analyses/{id}/model-feedback` | 保存人工复核 |
| `GET` | `/analyses/{id}/model-feedback` | 查询人工复核 |
| `GET` | `/analyses/{id}/figures/{filename}` | 下载图表 |
| `GET` | `/datasets` | 数据源能力目录 |
| `POST` | `/datasets/{dataset_id}/analyses` | 从目录创建分析 |
| `GET` | `/evaluation/latest` | 最新模型评测摘要 |

Metrica 任意射门锚点示例：

```text
GET /api/football/analyses/{analysis_id}/defensive-interaction
    ?revision=1&anchor_frame=5923
```

API 错误统一返回 `code`、`message`、`field` 和 `hint`，调用方不应解析 HTML 错误页。

## 9. 当前研究与产品进度

### 已产品化

- StatsBomb 单场事件分析和五类基础图；
- 2023-12-03 勒沃库森 1–1 多特蒙德真实样例；
- StatsBomb 360 全场抽样与关键片段高密度回放；
- 规则化关键片段研究卡和 CSV；
- Interaction Field v1 高斯模型；
- Pitch Control v2 到达时间模型；
- tracking 三档标定、参数 provenance 与缺位显式标记；
- 连续 tracking 上传、质量报告、速度和运动向量层；
- Metrica Games 1/2/3 防守交互工作台；
- 68 个 Metrica 射门片段和任意射门锚点；
- 人工战术复核；
- 中英文界面；
- Vercel + Cloudflare R2/D1 公网持久化。

### 已验证研究结果

#### Metrica Phase 2

- 三场匿名样例独立建模；
- 六类作用项：速度衰减、持球人吸引、威胁对手牵制、队友分离、球门侧保护、阵型恢复；
- Games 1+2 训练、Game 3 测试的 1 秒 RMSE：`0.7436 m`；
- 匀速基线：`0.7713 m`；
- 改善：`3.59%`；
- 三折整场留一平均：Phase 2 `0.7105 m`，匀速基线 `0.7410 m`。

#### SkillCorner 独立复现

- 10 场 A-League 广播 tracking，10 Hz；
- Metrica 样本不进入 SkillCorner 训练；
- 10 折整场留一 1 秒 RMSE：Phase 2 `0.7879 m`，匀速基线 `0.8194 m`；
- 改善：`3.84%`；
- 预指定比赛改善：`4.49%`；
- 30 组可比较系数符号一致率：`70.0%`；
- 消融排序跨来源 Spearman：`0.943`；
- “球门侧保护 + 阵型恢复”在两来源中均是移除后损失最大的组合。

这些结果是有限开放样本上的描述性证据，不是因果结论，也不能用于职业球员评分。

### 当前公网内置分析

| 数据 | analysis_id |
| --- | --- |
| 勒沃库森 vs 多特蒙德 | `dd103238-f891-4d91-9978-8bb5dd9b12eb` |
| StatsBomb Euro 2024 样例 | `6754b5ca-bb8c-41c9-8363-f0f5cb553dce` |
| Metrica Game 1 | `4d91e44e-9e3e-411d-a9cb-238c1498fc1e` |
| Metrica Game 2 | `e352ad30-2657-4b45-bce0-1a29d8ff49fb` |
| Metrica Game 3 | `261d970b-f5f5-4c1d-9f59-e0bcc9365c58` |

## 10. 本地安装与运行

```bash
git clone https://github.com/Marco12138/football-research.git
cd football-research/football-analytics

python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[test]"

FOOTBALL_ANALYTICS_PORT=8012 .venv/bin/python main.py
```

打开：

- 应用：`http://127.0.0.1:8012`
- OpenAPI：`http://127.0.0.1:8012/docs`
- 数据集：`http://127.0.0.1:8012/datasets?lang=zh-CN`
- 健康检查：`http://127.0.0.1:8012/health`

运行测试：

```bash
.venv/bin/python -m pytest -q
```

截至生产提交 `27d8ccb`，完整测试共 116 项，通过；生产浏览器验证无控制台错误，
Metrica Game 1 可读取 24 个射门锚点，选定片段包含 41 帧真实 tracking。

## 11. 部署说明

### Vercel

- Vercel 项目：`football-research`；
- Root Directory：`football-analytics`；
- `api/index.py` 暴露完整 FastAPI ASGI app；
- `vercel.json` 把所有路由重写到该入口；
- `includeFiles` 包含模板、静态资源、内置快照和研究结果；
- GitHub `main` 推送会触发生产构建；
- 固定生产别名：`football-research-neon.vercel.app`。

从本地手工部署时必须从与 Vercel Root Directory 配置匹配的位置执行，避免把
`football-analytics/football-analytics` 作为重复路径。优先使用 GitHub 自动部署。

### Cloudflare

- Worker 名称：`football-analytics-storage`；
- R2 binding：`ARTIFACTS`；
- D1 binding：`DB`；
- D1 表：`analyses`、`feedback`；
- Worker 路由只提供分析元数据、人工评价和对象存储 CRUD；
- Worker 必须使用 Bearer Token，Token 仅保存在 Vercel 服务端环境变量。

生产健康检查预期：

```json
{
  "status": "ok",
  "runtime": "serverless",
  "storage": "cloudflare",
  "durable_writes": true
}
```

## 12. 数据与模型边界

- StatsBomb 360 是离散事件时刻 freeze-frame，不是连续 tracking；
- 360 中多数非事件球员没有稳定身份，禁止跨帧最近邻认人；
- 不插值匿名球员轨迹，不推断未观测速度和方向；
- SkillCorner 广播视野外位置包含供应商外推，必须区分 `is_detected`；
- Metrica 球队和球员匿名，禁止猜测真实身份；
- 触球是事件代理，不等同光学触球；
- Interaction Field 是实验性标量场，不是真实流体力学流场；
- 六力项是对移动的可解释拟合，不是测得的物理力；
- 关键片段分数是确定性排序规则，不是机器学习概率；
- 当前结果只适用于所用开放样本，不代表长期球员能力；
- 2022 世界杯页面是方法代理，不代表 2026 世界杯事实；
- 数据不足时必须返回 unavailable / limitation，不得生成无来源数字。

## 13. 已知工程风险

1. FastAPI BackgroundTasks 不是生产级持久任务队列，长任务可能受 Vercel 时限影响。
2. Serverless 本地 `/tmp` 是临时空间，持久结果必须完成 R2/D1 同步。
3. `analysis.js` 承担较多页面状态，新增联动前应先复用现有回放状态。
4. 内置派生片段会增加函数包体积；大型 tracking 原始文件不得打包进 Vercel。
5. 数据源字段与许可不同，provider adapter 不应被绕过。
6. 旧本地副本与 GitHub 最新版本可能产生漂移，开始开发前必须确认 commit。
7. 修改模型后必须同时更新参数 provenance、限制说明、测试和文档。

## 14. 新开发者建议阅读顺序

1. `README.md`
2. `docs/architecture_review.md`
3. `docs/api_contract.md`
4. `analytics/football_analytics/pipeline.py`
5. `backend/app/services/analysis.py`
6. `frontend/static/js/analysis.js`
7. `docs/pitch_control_v2.md`
8. `docs/defensive-forces-phase2.md`
9. `docs/tracking_data_format.md`
10. `docs/validation.md`

## 15. 协作开发检查清单

- 从 GitHub `main` 的最新提交建立功能分支；
- 不提交 `.env`、Token、数据库、`var/`、大型原始 tracking；
- 核心函数保留 type hints 和 docstring；
- 数据缺失使用能力矩阵和 limitation 明示；
- 新 API 保持统一错误结构；
- 新重算必须新建 revision；
- 新模型结果必须记录参数与数据来源；
- 运行完整 pytest；
- 检查 JavaScript 和 i18n JSON；
- 用桌面和手机尺寸验证主页面；
- 检查浏览器控制台和失败请求；
- 提交前运行 `git diff --check`；
- 推送后检查 Vercel 构建、`/health` 和代表性分析页。

## 16. 推荐下一阶段

下一阶段建议继续保持小范围、可验证迭代：

1. 把 SkillCorner 独立复现结果做成专门的来源对照页面，而不是只放摘要；
2. 为 Metrica 三场增加统一的射门片段比较导出；
3. 增加任务队列或异步作业层，解决公网长计算可靠性；
4. 增加 API schema 版本和迁移说明；
5. 扩展新的独立 tracking 来源，继续执行分来源留一验证；
6. 在证据规模扩大前，不进入职业球员综合评分或因果叙事。

## 17. 快速联调入口

- 生产首页：[https://football-research-neon.vercel.app](https://football-research-neon.vercel.app)
- 生产数据集：[https://football-research-neon.vercel.app/datasets?lang=zh-CN](https://football-research-neon.vercel.app/datasets?lang=zh-CN)
- Metrica Game 1：[打开分析页](https://football-research-neon.vercel.app/analyses/4d91e44e-9e3e-411d-a9cb-238c1498fc1e?lang=zh-CN)
- 健康检查：[https://football-research-neon.vercel.app/health](https://football-research-neon.vercel.app/health)
- GitHub：[https://github.com/Marco12138/football-research](https://github.com/Marco12138/football-research)
