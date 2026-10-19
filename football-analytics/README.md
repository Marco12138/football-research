# Football Interaction Analytics Platform

## 2026-10-19：中英文研究报告 PDF

历史报告目录增加中文和英文 PDF，与 Markdown 下载并列并随页面语言切换。共19份报告、38个打印版本，保留完整公式、表格数值、原图、失败结果与研究边界。宽表采用横向页面，PDF绑定原文及图表哈希；中文和英文 Markdown、冻结结果均不改写。

[中文下载目录](https://football-research-neon.vercel.app/research/strong-kinematic-null?lang=zh-CN#historical-report-downloads) / [English PDF and Markdown downloads](https://football-research-neon.vercel.app/research/strong-kinematic-null?lang=en#historical-report-downloads)。下载接口在既有地址追加`&format=pdf`；默认仍返回原Markdown。[构建、排版核验与边界](docs/reports/2026-10-19-report-pdfs.md)。个人练习和评价不公开。

## 2026-10-19：历史报告英文下载

19份历史报告与方法说明新增独立英文 Markdown 副本，保留中文原件、全部数字表格、失败结果与当时的研究边界。网页下载链接随当前语言切换，动态选择的实验批次也保持一致。

[历史报告下载目录](https://football-research-neon.vercel.app/research/strong-kinematic-null?lang=zh-CN#historical-report-downloads) / [English report downloads](https://football-research-neon.vercel.app/research/strong-kinematic-null?lang=en#historical-report-downloads)。每份副本绑定原文 SHA-256；中文原报告、冻结协议、数据与图表均未改写。旧报告里的“通过/待复核”仅代表原运行，不是新的验证结论。个人练习和评价不公开。

[实现与边界](docs/reports/2026-10-19-report-translations.md)。复建：`python scripts/build_report_translations.py`；专用测试：`python -m pytest tests/test_report_translations.py`。

## 2026-10-19：历史专项研究页面双语补全

历史研究入口新增完整英文正文：强运动学与专项诊断、盯防网络、边路对位、逼抢线路、球员视角和决策小游戏。涵盖图表说明、数据源/时距/状态切换后的动态读数、失败与缺失状态、研究边界和评价表单。切换语言保留当前案例、回放帧和个人填写内容；小游戏内嵌视角同步切换。

这是展示层补全，不修改模型、冻结数据或研究结论，也不翻译/发布私人意见。旧的下载版研究文件保持原始语言和哈希。[English research](https://football-research-neon.vercel.app/research/strong-kinematic-null?lang=en) / [实施与验证说明](docs/reports/2026-10-19-research-english.md)。

## 2026-10-19：少数动作诊断与直接导航

[中文诊断页](https://football-research-neon.vercel.app/research/rare-actions?lang=zh-CN) / [English diagnostics](https://football-research-neon.vercel.app/research/rare-actions?lang=en)。原31场射门/过人召回仍为17/654；新锁定10场欧洲杯的整体Log loss改善，但少数类仅2/190，不能称为可靠动作识别。

导航现按“数据 / 研究报告 / 模型与验证 / 互动复盘”直接展开，支持悬停、键盘和手机点击。该轮补全球队画像及新诊断的动态英文正文；后续历史页面补全见上节，冻结的下载报告仍保留原始语言。12个诊断片段保留失败、反例及独立揭晓，不公开私人意见。

[协议](docs/preregistration/2026-10-19-rare-action-audit.md) / [完整结果、公式与边界](docs/reports/2026-10-19-rare-action-and-navigation.md)。默认模型与旧产物不变。

## 事件＋局部几何 · 配对留出实验

[公开实验与16个起点/反例回放](https://football-research-neon.vercel.app/research/team-style?lang=zh-CN#eg-experiment) / [方法、全部边界与复现命令](docs/event-geometry-bridge.md)

固定版本34场清点后，3场UUID失配完整保留并隔离；31场17,717个接球起点进入同一配对评分集。整场留出log-loss：仅事件1.041574、事件＋可见性＋局部几何0.979619；31/31场为正，按原赛程前22/后12切分后有效21场训练、10场测试也同向。可见性对照、少数类失败和4个几何恶化案例同时展示。射门/过人召回只有2.60%，不能称为可靠的完整决策识别，更不用于球商评分。旧模型与私人练习记录不变。

结果：`outputs/event_geometry/20261018-event-geometry-v1a/`。训练依赖通过`pip install -e ".[bridge]"`安装；公网只读冻结结果，不训练。

## 全德甲事件对照 · IMPECT追加研究

[公开球队画像](https://football-research-neon.vercel.app/research/team-style?lang=zh-CN#le-league) / [方法、许可边界与跨尺度验证路线](docs/impect-league-and-evidence-bridge.md)

已核实并在本地读取IMPECT官方2023/24德甲306场、18队各34场、939,200条事件。八项特征在IMPECT内部统一重算，不与StatsBomb数值拼接。事件前比分、主客场、严格赛前对手积分率标准化后，短传倾向与较靠前的夺回位置仍有描述性差异；边路入三区和射门距离区间含零。所有八项仍未满足预设展示稳定性条件：有效重采样548–619/1000，后段共同支持约32%–35%，不可声称已确认独有打法。

原StatsBomb96个特征案例位置、失败与反例、旧模型均保留。IMPECT原始文件不上传GitHub或公网，只发布署名衍生统计；原数据请从[官方仓库](https://github.com/ImpectAPI/open-data)取得并遵守其许可。新跨尺度路线是设计，不报告新的训练或预测成绩。

```bash
python scripts/download_impect_open.py
python scripts/build_league_events.py  # 拒绝覆盖已经存在的批次
python -m pytest tests/test_league_events.py
FOOTBALL_ANALYTICS_PORT=8034 python main.py
```

## 对手强度、联赛参照与逐特征切片 · v2

[公开画像](https://football-research-neon.vercel.app/research/team-style?lang=zh-CN) / [方法与复现](docs/team-context-v2.md) / [本轮记录](docs/reports/2026-10-18-team-context.md)

新增Football-Data同一来源306场、18队的四项赛程标准化参照；StatsBomb十二项详细特征独立做事件前比分与赛前对手强度标准化。对手强度只读取开赛前日期的结果，不用最终排名。不是消除全部混杂或独有打法证明。

十二项各有前后阶段A/B案例，共96个展示位置、61段不同事件切片；点击指标可看原生坐标动画、相关动作高亮、完整失败与反例。全部来自已冻结34场，不补造无球位置。原画像与旧模型保持不变，私人练习记录不发布。

原v2联赛参照中标准化每场射门17.97、其余球队13.34；被射门8.58、参照13.93。事件层十二项前后变化区间均包含零；参考情境覆盖65.8%–72.8%，不可计算重采样205/1000。两个来源本队射门数仅14/34场相同，绝不混算。该批StatsBomb/Football-Data组合没有全联赛逐事件数据；本轮独立追加的IMPECT对照不改写这些冻结结果。

```bash
# 依赖已冻结的34场v1a包与方法文档中的两个公开CSV/说明缓存
python scripts/build_team_context.py --run-id <new-run-id>
python -m pytest tests/test_team_context.py -o addopts='' -q
FOOTBALL_ANALYTICS_PORT=8032 python main.py
```

## 勒沃库森34场打法画像 · 2026-10-18

[球队打法画像](https://football-research-neon.vercel.app/research/team-style?lang=zh-CN) / [定义、公式与复现说明](docs/team-style-v1.md)

StatsBomb 2023/24德甲34场、137,765条事件、2,797个本队控球回合。6项风格和6项结果指标分开展示，支持比分、主客场、人数及比赛起源情境筛选。完整保留4,424条回合/压力索引，48个正反例展示位置可跳到原始事件坐标回放；不补造连续球路或无球跑动。

前22场描述、后12场探索性时间留出。高位压力占比31.75%→38.41%，每100本队回合射门21.35→24.04；同时每100对手回合被射门11.16→12.32，不能只看有利方向或解释为因果改善。每场赛前参考线只使用此前比赛，比分和人数使用事件前状态；不训练或升级模型。

```bash
python scripts/build_team_style.py --run-id <new-run-id>
python -m pytest tests/test_team_style.py
FOOTBALL_ANALYTICS_PORT=8030 python main.py
```

固定官方数据版本、追加协议和源文件哈希保存在`outputs/team_style/20261018-leverkusen-style-v1a/`。首次运行需网络，后续复用校验过的本地缓存；拒绝覆盖已有批次。公网只读，不访问或发布个人练习记录。v1不含对手强弱校正，后续v2独立追加；没有官方控球时长、连续tracking或阵型流动性结论。

## 决策小游戏

新入口 `/research/decision-game?lang=zh-CN`，一局5题：第一人称观察、选择队友、锁定选择、揭晓实际传球与几何参照。题库使用现有8个SkillCorner原生时间案例，不使用旧原型的取整坐标；支持“暂不传球”“无法判断”和本局JSON导出。

这是练习，不是决策优劣或球商评分。[在线开始一局](https://football-research-neon.vercel.app/research/decision-game?lang=zh-CN)。公网的选择、理由、用时和成绩只保存在个人浏览器，不提交服务器或公开排行榜；支持导出及清除浏览器历史。原本机练习记录不会上传。独立本地地址：`http://127.0.0.1:8028/research/decision-game?lang=zh-CN`。见[玩法、公式与验收](docs/decision-game-v1.md)。

## 球员第一人称回放

新入口 `/research/player-view?lang=zh-CN`，包含24个Metrica案例和8个SkillCorner案例；旧双人对位和逼抢页面均有同案例入口。支持切换球员、转头、原始帧/显示补间、先保存观察再揭晓。公网个人意见只保存在本浏览器，本地记录采用独立命名空间。名义镜头和程序跑姿不是真实头部或关节观测。

数据批次：`outputs/player_view/20261014-player-view-v1b/`。数学、原始数据核对、接口与限制见[方法说明](docs/player-view-v1.md)。新页面不训练动作分类，不改变旧模型、旧线路公式或冻结门槛。

一个面向教练赛后复盘、对手侦察、球员表现分析和科研验证的独立 Web 应用。项目把
StatsBomb 事件数据读取、基础比赛指标、足球场图表、实验性
Interaction Field（交互场）和结构化报告放进同一个可复现流程，并通过
稳定的 `analysis_id` REST API 为其他数据分析网站预留互通接口。

> 当前版本为 Phase 1–8 的 MVP。它强调可运行、可解释和证据边界，不把
> Interaction Field 描述为真实流体流场，也不把实验结果声明为经过验证的
> 职业球员评价标准。

界面支持中英文切换：导航栏右侧的“中文 / EN”控件即时切换全站界面文案，
选择会保存在 localStorage 并同步到 URL；也可以用 `?lang=zh-CN` 或
`?lang=en` 直接打开指定语言的页面（默认中文）。球员名、球队名、数字与
API 字段保持原文不翻译。（The UI is bilingual: use the “中文 / EN” switcher
in the top navigation or open any page with `?lang=en` / `?lang=zh-CN`.）

## 已完成能力

### 2026-09-30：边路双人对位公开只读版

[打开公开案例](https://football-research-neon.vercel.app/research/wide-pressure?lang=zh-CN&case_id=bfa5b3a3011d532e4575&replay=reading)。
已同步24个固定案例、持球者/固定防守者轨迹、局部近景、距离曲线、球坐标异常提示与三项观测解读。
公网允许浏览和下载；独立初评仍只在本地持久化，评价记录不公开，也不显示为零条已评。
本轮没有训练模型、改变冻结结果或自动推送GitHub。
发布号 `20260930-wide-pressure-reading`；[发布与验收记录](docs/reports/2026-09-30-wide-pressure-public.md)。

### 2026-09-28：边路持球场景与标签审计（仅本地）

新增 `/research/wide-pressure?lang=zh-CN`，只使用本地 Metrica Games 1–3。
当前完成 955 个去重候选、逐场筛选/事件对齐审计和 24 个标签盲选复核案例，
尚未获得真实人工评价，**没有训练动作预测模型**。压力和持球为几何代理，不能解释为决策质量。
页面复用研究导航、原生观测回放与既有评价存储；不更改 Phase 2、旧协议或默认模型。

- [方法、数据缺口与验收记录](docs/wide-pressure.md)
- [本轮结果](outputs/wide_pressure/20260928-wide-pressure-v1a/report.md)
- [固定复核清单](outputs/wide_pressure/20260928-wide-pressure-v1a/sample_manifest.csv)
- 复现：先 `python scripts/run_wide_pressure.py --phase freeze --run-id <新标识>`，
  再用同一标识运行 `--phase extract`。已开始的目录不能覆盖。
- 本轮无 GitHub 推送、无公网部署；另行确认后才设计训练与留出评价。

### 2026-09-22：时间语义与统计分母审计

在现有[研究页](https://football-research-neon.vercel.app/research/strong-kinematic-null?lang=zh-CN&residual_run=20260921-cover-ratio-v1#clock-audit-workspace)新增只读审计区，保留旧结果与人工复核入口。
十场 SkillCorner 的 8,911 条有球对抗中，5,961 条接触起点匹配，另外2,950条仅身体动作起点匹配；未自动更换研究起点或重算旧一致率。
动态事件字段扰动后，十场加载输入与5,300个抽检球员锚点特征不变。但阶段终点缺失回退、半场转换残留、出界球距离控球回退仍需处理，供应商标签在线因果性未知，**S4未自动获准**。
Metrica旧无球表补充 `S/N=(V/N)*(S/V)` 三种分母，内层比例选择的有限网格包络不称为外层数学上界。

- [完整审计与可复现结果](outputs/skillcorner_clock_audit/20260922-clock-semantics-v1/report.md)
- [本轮实现、验证和未完成项](docs/reports/2026-09-22-clock-audit.md)
- 接口：`GET /api/football/evaluation/clock-audit?run_id=20260922-clock-semantics-v1`；逐行CSV与图表通过该运行的 `/exports/{filename}`、`/figures/{filename}` 获取。
- 摘要与下载使用内容哈希和ETag；变更字节需同步更新不可变运行记录，校验不符时拒绝展示。旧结果API不变。
- 复现：`python scripts/audit_skillcorner_clock_semantics.py --run-id <new-run-id>`。需本地十场官方配套文件，并在运行前提交协议及审计代码；目标目录必须不存在。原始数据未随发布上传。

### 比赛分析与研究功能

- 比赛导入采用“来源筛选 → 搜索比赛 → 核对配套文件 → 导入并分析”的流程。
  `/datasets` 列出可分析比赛；也可粘贴官方 Metrica / SkillCorner 的比赛
  文件或文件夹 GitHub 链接，自动匹配整场配套文件，不必下载后逐个上传。
  已有完成结果提供“打开已有分析”，本地文件上传入口保持独立。
  当前官方目录是 Metrica 3 场、SkillCorner 10 场；这是可选数据目录，
  不表示 13 场均已在公网生成结果。下载整场文件后，tracking 首次分析
  仍按现有流程生成选定片段，不冒充全场统计。见 [导入说明](docs/catalog-import.md)。
  另已定位 SkillCorner 历史发布的 9 场 2019/20 比赛；旧格式和缺失覆盖
  尚待适配审计，暂未加入网站可分析清单或科研样本数。

- 比赛详情采用双层信息架构：默认“教练视图”先展示 3 个复核重点、核心
  指标、片段回放和主要图表；“研究视图”保留动作价值、Interaction Field、
  防守交互、模型参数、人工评价与完整证据链。两种视图复用同一份分析结果
  和回放状态，不重复计算或建立第二套时间轴。
- 一页复盘简报按“本场观察 → 三个关键时刻 → 核心指标 → 两张图 → 单一
  证据边界”组织，并读取不含完整事件集合的轻量摘要响应。
- 首页提供“赛后复盘 / 对手侦察 / 球员表现”三个教练工作流入口。
- 上传 StatsBomb `events.json`，可选加入比赛信息、阵容和 360 数据。
- 打开内置真实比赛样例，无需提交大型原始 JSON。
- 校验 JSON、统一事件字段、按全场/半场/自定义时间/控球回合筛选。
- 计算传球、传球成功率、射门、进球、xG、渐进传球、进入进攻三区、
  失误致对方射门、事件触球代理和进攻区域分布。
- 生成事件图、触球热力图、成功传球网络、射门图和 Interaction Field。
- 将传球、带球和射门标准化为可审计动作链，并提供经过整场留出验证的
  StatsBomb 事件 xT 基线。
- 新分析默认使用经过调参集选择和固定独立集闸门验证的 v2 到达时间场面控制力；
  在射门研究卡中按单个真实快照渲染，支持与 v1
  高斯模型无刷新切换，并展示队级合成场和每名可见球员的独立层。
- 按比赛顺序播放 StatsBomb 360 事件快照，支持播放/暂停、时间轴、逐帧和速度控制。
- 自动索引射门、进球、角球/任意球和失误致射门；点击研究卡后读取所选
  时间窗内的全部真实事件快照，不受全场 200 帧抽样限制。外部 360 缺少
  射门帧时，只使用事件中真实提供的 `shot.freeze_frame` 补充，不插值
  球员轨迹。
- 球员个人视图提供姓名选择、触球热区、向前/横向/向后传球分布，以及
  射门、失误和被过等事件索引。
- 导入统一长表格式的连续 tracking CSV，输出数据质量报告并按短时间块加载。
- 在连续位置证据足够时估计速度、方向及独立的球员运动向量场。
- 支持位置、标量场、运动向量场和叠加模式，以及球队视图、图层、轨迹和片段循环。
- 保存逐帧或区间人工战术评价，作为模型审查记录而非科学有效性证明。
- 通过 SQLite 保存任务元数据，通过不可变 revision 保留每次重算结果。
- 导出结构化 JSON、PNG 图表、中文 Markdown 报告和可打印的一页复盘简报。
- 提供首页、上传页、分析详情页和模型实验页。
- 提供标准 REST API、CORS 配置和无框架示例客户端。
- 通过统一 provider registry 管理 StatsBomb、Metrica、SkillCorner、
  OpenFootball 和 FIFA 汇总参考，不在前端按数据源名称猜功能。
- 提供 Datasets 页面和 World Cup 2026 证据分层页面。
- 所有新分析结果写入 `provenance`，记录原始 URL、条款、下载时间、赛事、
  赛季、数据层级、历史代理状态和已知限制。

## 多数据源架构

统一接口位于 `analytics/football_analytics/providers/`：

```text
providers/
├── base.py              # capabilities、provenance、provider contract
├── registry.py          # 唯一 provider 注册表
├── catalog.py           # 网站数据集目录
├── statsbomb.py         # events、lineups、360
├── metrica.py           # 匿名连续 tracking CSV
├── skillcorner.py       # 广播 tracking JSONL、阵容姓名、动态事件、比赛阶段
├── openfootball.py      # CC0 赛程和赛果
└── fifa_aggregate.py    # 用户授权的官方汇总文件，不抓取 FIFA 页面
```

功能是否可用只由 capability 声明决定：

- `events=true`：传球、射门、事件图和传球网络。
- `freeze_frames=true`：事件时刻 Interaction Field 和快照播放。
- `continuous_tracking=true`：连续动画、速度估计、标量场和向量场。
- 只有 `results=true`：只显示比赛事实，不生成虚假的事件坐标或球员轨迹。

完整能力矩阵、在线核实结果、许可和数据边界见
[docs/data_source_matrix.md](docs/data_source_matrix.md)。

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
- 合并事件自带射门定格位置后可回放事件：3,314 个
- 默认 Interaction Field 抽样：200 个事件时刻
- 勒沃库森：xG 2.145，157 次渐进传球，59 次传球进入进攻三区，
  1 次失误后 15 秒内被对手射门
- 多特蒙德：xG 0.808，87 次渐进传球，17 次传球进入进攻三区，
  4 次失误后 15 秒内被对手射门

这些数字只描述本场及所选时间区间，不代表球队的长期能力。

## v0.2 关键片段研究工作台

比赛页的教练视图默认展示当前筛选下规则评分最高的 3 个复核瞬间，每张卡
按“发生了什么 / 为什么值得看 / 训练复核”组织；研究视图继续展示评分最高
的 5 个片段，完整事件索引按时间保留在折叠区域。点击决策卡、研究卡、个人
关键事件或人工评价记录，都会复用同一回放时间轴并按前后 3、5 或 10 秒循环。

默认评分权重集中在 `KeyMomentScoreConfig`：

| 分项 | 默认分值 |
| --- | ---: |
| 进球 | 50 |
| 射门 | 10 |
| 数据源 xG | `xG × 20` |
| 失误后 15 秒内形成射门 | 25 |
| 渐进传球 | 12 |
| 进入进攻三区 | 10 |
| 同一控球链最终形成射门 | 8 |
| 定位球 | 4 |
| 明显场面控制力变化 | `变化量 × 40`，最高 10 |

场面控制力变化仅在事件前后存在可比较的真实定格位置时计分；缺少 xG、
360 或可比较帧时，相应分项跳过并写入 `data_notes`。分数是确定性的复盘
排序工具，不是预测概率，也不是球员能力评分。

关键片段 CSV：

```text
GET /api/football/analyses/{analysis_id}/key-moments.csv
```

文件名为 `key_moment_research_cards.csv`，包含分项得分、入选原因、控球
回合及当前 revision 的人工复核状态。

## v0.2.2 进球片段高密度回放

全场回放继续保留最多 200 个等距抽样快照，适合快速浏览整场。点击关键片段
研究卡后，页面切换到独立的“高密度事件快照模式”，直接从原始
`events.json` 与 `three-sixty.json` 提取所选事件前后时间窗内的全部可用
观测，不再对片段做等距抽样。

高密度片段遵守以下证据规则：

- 同一小数秒且球员位置集合相同的快照只播放一次，但完整事件链和全部关联
  事件 ID 会保留。
- 每个快照独立计算当前 revision 的 Interaction Field；快照之间不插值。
- 匿名 360 球员不会跨快照匹配身份，也不会推断速度、方向或连续轨迹。
- 传球、带球和射门球路只来自离散事件起终点，不代表逐帧真实飞行轨迹。
- 相邻观测超过 `1.5` 秒时，页面标记“中间运动未知”。
- 用户可在高密度片段与原有全场抽样回放之间随时切换。

样例 `78:45` 进球（event ID
`41215e06-a33a-448a-ae67-0526fd1c0848`）在默认“前 10 秒 / 后 2 秒”窗口的
已验证结果为：

| 项目 | 结果 |
| --- | ---: |
| 完整事件链 | 17 条 |
| 位置快照候选 | 16 个 |
| 去重后真实快照 | 12 个 |
| 不同观测时间 | 12 个 |
| 最大观测间隔 | 5.099 秒 |
| 平均观测间隔 | 0.899 秒 |
| 每帧可见球员 | 11–14 人 |
| StatsBomb 360 帧 | 12 个 |
| `shot.freeze_frame` 回退 | 0 个 |
| 插值帧 | 0 个 |

这里的“匿名球员数量”只能统计各快照中的匿名观测点，不能在不同快照之间
去重为真实人数。

## 三个研究样例

### World Cup 2022 — Historical Proxy

StatsBomb 2022 世界杯决赛（Argentina vs France，match ID `3869685`）用于
历史方法演示，包含 4,407 条事件和 3,683 个 360 freeze-frame。页面和报告
会醒目标记：

> 历史代理演示：使用2022世界杯数据测试分析方法，不代表2026世界杯比赛事实。

### Metrica Sample Game 1

连续 tracking 适配器已经用官方 Sample Game 1 验证：

- 25 Hz，原始坐标为 0–1，左上角为原点；
- 官方说明球场为 105 x 68 米，系统统一转换为 120 x 80；
- 球员、球队、赛事和赛季均匿名；
- 可计算速度、方向、标量 Interaction Field 和运动向量场；
- 不猜测任何真实球队或球员姓名。

### 防守交互作用 Phase 2（历史 CV 对照）

Metrica Sample Games 1/2/3 已形成一条独立的防守交互研究链。模型在官方
`105 x 68` 米球场中计算，网页才转换到 `120 x 80` 展示坐标。控球优先使用
同步事件，只有最近球员距球不超过 2.5 米时才使用明确标记的距离回退。

Phase 2 以六类低容量向量项描述防守移动：速度衰减、持球人吸引、前三名威胁
对手、队友分离、球门侧保护和阵型恢复，并按位置组与四类防守状态拟合岭回归。
训练/验证按整场拆分，不随机混合相邻帧。

在 Games 1+2 训练、Game 3 独立测试的 1 秒预测中，Phase 2 RMSE 为 0.7436
米，匀速基线为 0.7713 米，改善 3.59%。三折留一平均为 0.7105 米，对应匀速
基线 0.7410 米，两项预设门槛均通过。该结论只适用于三场匿名 Metrica 样例，
不构成职业球员评价。

上述数字保留为历史开发证据，基线是匀速外推，不能代表空间交互的净贡献。
当前研究主口径已升级为下文“强运动学零假设验证”，先由可学习速度收缩和
历史加速度解释位移，再计算交互项增量。

三场 Metrica 分析页均提供关键进球序列，可切换控制力、六类作用箭头和
实测/预测终点，并随所选防守球员显示当前主导作用、位置/状态系数、三名主要
牵制对象和六组消融结果。射门下拉框允许把本场任意已记录射门设为回放锚点，
每个片段只使用该射门前的真实 tracking 帧。公网打包样例使用分析 ID
`261d970b-f5f5-4c1d-9f59-e0bcc9365c58`，只分发约 2.3 MB 派生结果与紧凑回放，
不重复分发大型原始 tracking 文件。完整定义、消融和边界见
[docs/defensive-forces-phase2.md](docs/defensive-forces-phase2.md)。

### 轨迹预测基线与经验范围

项目新增 Metrica 单来源轨迹评价协议，包含静止预测、严格因果 CV、CA、最近
1 秒线性拟合、Phase 1 和 Phase 2。预测时长为 0.2、0.4、1、2、3 秒，时间
使用原始 25 fps 时间戳，训练测试按三场完整比赛留一。

```bash
python scripts/evaluate_trajectory_baselines.py
```

预测原始坐标不会在评价前裁回球场；API 单独输出 `out_of_bounds`、
`display_x` 和 `display_y`。50%、80%、95%范围来自训练比赛真实残差，其中
80%范围只有在留出比赛覆盖率达到 75%–85%时才标记为通过。

该早期协议中，裸 CA 未稳定超过 CV，因此当时继续以 CV 为默认基线。Phase 2 相对同起点速度 CV 的
1 秒 RMSE 改善约 4.0%，但旧 Phase 2 使用对称平滑速度，不能与严格因果
CV/CA 直接解释为在线预测优势。公式、失败标定和场景结果见
[docs/trajectory-baseline.md](docs/trajectory-baseline.md)。

### 强运动学零假设验证（当前研究主口径）

当前协议把 CV、可学习阻尼、裸 CA、收缩 CA 和同时学习两项的通用运动学放在
同一批完整比赛留出样本上比较：

```text
e_kin = beta_v * h * v + beta_a * h^2 * a_past / 2
e_full = e_kin + sum(gamma_k * h * F_k)
```

Metrica 三折的 1 秒通用运动学 RMSE 均值为 `0.7350 m`，嵌套 Phase 2 为
`0.7269 m`；逐折相对改善平均 `1.12%`，3/3 为正。SkillCorner 十折分别为
`0.7511 m` 和 `0.7441 m`；逐折相对改善平均 `0.93%`，10/10 为正，比赛层
bootstrap 95% 区间为 `0.80%–1.05%`。由于 SkillCorner 平均改善未达到预注册
`1%` 实用门槛，且严格原始环境置换尚未完成，**跨来源严格总闸门未通过**。

这说明旧的约 4%–5% 相对 CV 改善主要由更强纯运动学基线吸收，空间交互的
净增量约为 1%，只能表述为当前开源样例中的小幅预测信息。完整协议、逐场
区间和失败项见 [docs/strong-kinematic-null-results.md](docs/strong-kinematic-null-results.md)，
网站研究页为 `/research/strong-kinematic-null`。

**2026-09-11 覆盖审计更正**：上述历史预测结果未重算、未覆盖。新审计区分
有限坐标与供应商真实探测，并修复并列秩相关性；现有 SkillCorner 十场的
探测人数与球到最近球门距离相关为 `0.075–0.384`，不能继续声称“已排除
覆盖偏差”。Metrica 缺少逐点探测标记，探测率记为未知。13 场逐场表、公式、
输出路径、复现命令及未完成项见
[覆盖审计 v2 更正报告](docs/reports/2026-09-11-coverage-audit-correction.md)。
该审计不计算预测增益、不自动判定准入，也不改变历史九场协议的待冻结状态。

**2026-09-12 对齐比较审查修正**：A/B/C 保持独立；B 未把旧交互修正加到
新基线上，不能解释为已证明“重复计数”。分层辅助脚本已修正缺失探测标记
误记为100%的问题；旧根目录结果不覆盖，其中无标记来源的探测字段不可继续
用于推断。后续运行写入新的时间戳目录，JSON 中未知为 null。详见
[本轮更正、测试与未完成项](docs/reports/2026-09-12-aligned-comparison-audit-correction.md)
及[修订开发计划（尚未冻结）](docs/development-plan-2026-09-12.md)。

### SkillCorner 十场跟踪样例

**P1 发布更正（2026-09-12）**：历史 1.120% / 0.931% 明确标为 A 原规格口径，
研究页追加 B/C 探索性对照、逐场绝对误差与比赛重采样区间。C 不代表 P3 已完成，
默认模型不变，严格置换仍未通过。详见
[P1 更正与发布记录](docs/reports/2026-09-12-p1-publication-correction.md)。

**显示更新（2026-09-12，P1 更正后已发布）**：分析页已加入当前数据/模型/比较口径栏，
修复标量色标、等值线和大向量长度饱和；三点预测对照只接受明确配置的后续产物。
未声明的历史配置不自动标为 C。测试、浏览器验收与 P5 冻结前审查见
[本地场编码与口径报告](docs/reports/2026-09-12-field-context-and-permutation-review.md)。
正式站点与 GitHub 已同步本轮发布文件；详情见[发布回执](docs/reports/2026-09-12-public-release-receipt.md)。

固定开源版本中的 10 场 A-League 广播 tracking 已纳入独立来源层验证，
比赛 ID 为 `1886347`、`1899585`、`1925299`、`1953632`、`1996435`、
`2006229`、`2011166`、`2013725`、`2015213`、`2017461`。其中首场为
Auckland FC vs Newcastle United Jets FC：

- 10 Hz JSONL，59,061 个记录行；
- 可读取球位置、5,079 条动态事件和 454 个比赛阶段区间；
- 通过 `match.json` 的 roster 将 tracking `player_id` 映射为球员姓名；
- 页面仍明确显示官方限制：广播画面外位置可能为推断，球员身份准确率约
  97%，速度与加速度需要平滑和异常控制。
- 事件密集窗口按 12,000 → 15,000 → 18,000 帧确定性扩展，不受全场
  `max_frames=200` 限制；研究卡均可生成 v2 关键帧，
  每帧可见 20–22 人。
- 防守交互 Phase 2 使用同样六力项，但按 SkillCorner 的 10 Hz 时标独立
  选择尺度、拟合系数和执行整场留一验证；Metrica 样本不进入训练。

历史 CV 对照中，SkillCorner 10 折整场留一的 1 秒平均 RMSE 从匀速基线 0.8194 米降至 Phase 2
的 0.7879 米，改善 3.84%；预指定比赛改善 4.49%，两项预设门槛均通过。
30 组可比较系数的符号一致率为 70.0%，六组消融排序的跨来源 Spearman 为
0.943。球门侧保护与阵型恢复在两个来源中都是移除后误差增幅最大的组合，但
系数符号并未全部复现，结果仍是跨来源初步证据而非因果结论。详见
[docs/defensive-forces-phase2.md](docs/defensive-forces-phase2.md)。

球员姓名遵循证据边界：SkillCorner 使用供应商 roster，StatsBomb 360
只标注事件记录能够确认的执行者；Metrica 保持匿名编号。

在 StatsBomb 360 回放中，传球事件会显示“传球者 → 接球者”并绘制目标
方向，但接球者姓名只属于事件记录，不会未经证据绑定到某个匿名站位点。
每帧同时显示“可确认姓名 / 可见球员”数量。连续 tracking 若包含稳定
`player_id` 与 roster 映射，则可在球场上显示全部已确认姓名。

## World Cup 2026 真实可用范围

当前 StatsBomb 开放仓库未提供 2026 世界杯逐事件或 360 数据。FIFA 官方页面
作为赛程、赛果和汇总统计参考，但本项目没有发现可合法批量使用的公开原始
events、360 或 tracking 下载，因此不会抓取受限制动态页面。

`/world-cup-2026` 页面分为四层：

> 该页面因当前不具备可分析的 2026 逐事件或位置数据，已从网站主导航移除，仅保留为数据边界与历史方法演示归档；不作为当前产品主功能。

1. FIFA 官方事实链接；
2. OpenFootball CC0 的赛程和赛果元数据；
3. 醒目标记的 2022 历史代理演示；
4. 用户自有或授权数据的私有上传入口。

当前公开数据不支持 2026 世界杯传球网络、射门坐标、Interaction Field 或
球员 tracking 动画。若用户上传合法文件，系统会记录供应商、数据类型、来源
声明和公开分发权限；未知格式只提示映射建议，不强行猜字段。

## 动作链与事件 xT 基线

事件分析层将标准化后的 `Pass`、`Carry`、`Shot` 转换成统一动作表，保留
比赛、半场、控球回合、球队、球员、起终点、动作结果以及该控球回合是否
最终形成射门或进球。StatsBomb 中空的传球 outcome 按官方格式解释为成功，
失败传球不会获得终点延续价值。

第一版 xT 将 120×80 球场划分成 12×8 网格：

```text
xT(z) = P(shot|z) × P(goal|shot,z)
      + P(successful move|z) × Σ T(z,z')xT(z')
```

成功传球/带球的价值为 `xT(end) - xT(start)`；失败移动为 `-xT(start)`；
射门优先使用数据源 xG 作为回报，缺失时回退到留出训练语料中的区域进球率。
该模型不使用 Tracking、StatsBomb 360 或防守交互 Phase 2，避免将事件层与
位置层证据混合。

模型使用 StatsBomb Open Data 的 2023/24 德甲 34 场完整比赛，并进行 34 折
整场留出验证。当前平均 ROC-AUC 为 0.932，前 25%预测价值控球回合的射门
形成率约为总体的 3.53 倍，超过预设的 0.55 AUC 和 1.10 提升倍数门槛。
这一验证只说明模型对“最终形成射门的控球回合”具有排序能力，不证明动作
因果最优，也不能替代防守压力、无球跑动或可用传球选项分析。完整逐折结果见
[docs/event-value-v1.md](docs/event-value-v1.md)。

重新生成模型与验证产物：

```bash
python scripts/evaluate_event_value.py
```

原始比赛 JSON 只进入 `var/cache/event_value/`，不会复制到版本化研究产物。
模型保存在 `data/processed/event_xt_model.json`；逐折结果和区域表保存在
`outputs/event_value/`。分析接口为：

```text
GET /api/football/analyses/{analysis_id}/event-value?revision=1
```

训练语料内的比赛使用不含该场的 held-out model；其他兼容比赛使用全语料模型，
页面会明确显示两种口径。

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

动画同样遵守这一证据边界：它按时间顺序播放观测到的事件快照，并逐帧重算
球员位置和标量优势场；不会在事件之间插值或虚构运动轨迹。当前样例没有速度
向量，因此不显示物理意义上的向量流场。

### v2 到达时间 Pitch Control

新建分析默认使用 v2；全场汇总、事件快照动画、报告和关键帧均按
`model_version` 分派。显式选择 `v1` 仍调用原高斯公式并受数值回归测试保护，
历史 revision 的参数不会被覆盖。每名球员
到网格的估计时间及控制概率为：

```text
t_i = reaction_time_i + distance_i / effective_speed_i
P_i = softmax(-lambda * t_i)
advantage = sum(P_home) - sum(P_away)
```

参数依次使用 continuous tracking 实测标定、阵容位置先验、全局默认三档
证据。SkillCorner 速度与反应时间只用 `is_detected=true` 的位置，画面外推断
位置单独计数；实测少于 5 帧时显式降级。StatsBomb 360 普通位置点没有稳定
身份时保持匿名，不用阵容名单静默补全；页面显示“可见球员 N/22”“实测球员
M/N”和参数来源。完整公式、位置映射、缺位政策与
参数边界见 [docs/pitch_control_v2.md](docs/pitch_control_v2.md)，样例一致性检验
见 [docs/pitch_control_v2_validation.md](docs/pitch_control_v2_validation.md)。

本机 tracking revision 可聚合为持久化标定库，并通过等效样本权重与单场标定
融合。标定库按数据供应商来源分层（`skillcorner` / `metrica` 各自一套位置组
分布），跨来源只输出对比诊断、不做合并；关键帧融合只从同来源分层借先验
（同来源相邻组兜底，再退全局默认），并在 `blend.prior_source` 如实标注来源。
跨 revision 的 v1/v2 下一触球点评测会输出 JSON、Markdown 和 Wilson
95% 区间。运行方式、判定口径和证据边界见
[docs/calibration_evaluation.md](docs/calibration_evaluation.md)，端到端结果见
[docs/validation.md](docs/validation.md)。

当前默认参数为 `lambda=1.8`。它在 574 个调参事件上由九组候选中选出，并在
未参与调参的 500 个独立事件上通过“不低于原 v2 且不低于 v1”的闸门。
评测结果是描述性模型比较，不是职业足球预测概率或有效性证明。

最新分来源分层标定库在固定独立集取得 68.0%（340/500），通过任务前 66.0%
硬门槛且不劣于分层前 66.2% 基线。评测另外按下一个触球者位置证据输出
`observed / extrapolated / unknown` 三档，避免把广播外推位置与实测位置
混为同一证据质量。

### StatsBomb 镜头外球员补位

关键帧端点继续默认 `impute_missing=false`。显式选择
`impute_missing=true` 且阵容能确认双方各 11 名在场球员时，系统使用两层
证据策略补到 22 人：

- L0：稳定身份球员的最近两次事件执行者位置，按观测方向死推并裁剪球场边界；
- L1：4 场 SkillCorner `is_detected=true` 人工遮罩样本训练的角色结构模型；
- 5 秒内有实测历史时优先保留 L0，历史缺失或过旧时使用 L1；
- 角色模型文件缺失或任一门槛失败时自动回退 L0。

补位球员始终带 `imputed=true`、`observed=false`、`imputation_method`、
`uncertainty_radius` 和 `identity_assignment`，并继续使用 0.7 速度折扣及虚线
低透明度渲染。StatsBomb 360 事件快照回放动画的 chunk 端点同样支持
`impute_missing=true`：每帧按同一策略补全到 22 人，动画控制区提供
“补全缺位球员”开关并显示“本帧实测 N/22”。SkillCorner 离线门槛中，L1 管线 RMSE 5.45 米，相对 L0
下降 49.36%；StatsBomb 独立集由 66.20% 变为 66.40%，没有触发 1 个百分点
回滚门槛。纯角色模型单独 RMSE 仍为 13.00 米，因此不能脱离近期实测证据
解释为真实位置还原。完整方法和局限见
[docs/imputation.md](docs/imputation.md)，实际验收见
[docs/validation.md](docs/validation.md)。

离线重建与下游门槛：

```bash
.venv/bin/python scripts/evaluate_imputation.py
PYTHONPATH=analytics:. .venv/bin/python scripts/evaluate_imputation_downstream.py
```

## 连续 Tracking 与运动向量场

网站同时支持一套独立的长表 CSV 适配器。最小必需字段为：

| 字段 | 含义 |
| --- | --- |
| `frame_id` | 数据提供方的帧标识 |
| `timestamp` | 当前半场内或统一比赛时钟的秒数 |
| `period` | 比赛阶段，通常为 1 或 2 |
| `entity_type` | `player` 或 `ball` |
| `player_id`, `player_name` | 球员标识和姓名；球行可为空 |
| `team_id`, `team_name` | 球队标识和名称；球行可为空 |
| `x`, `y` | 以米为单位的 `120 × 80` 球场坐标 |

可选字段为 `vx`、`vy`、`speed` 和 `orientation`。若没有速度，但同一球员
存在连续、有效且时间间隔不超过配置阈值的位置，系统按米/秒估计：

```text
interior: v_i = (position_(i+1) - position_(i-1)) / (time_(i+1) - time_(i-1))
endpoint: forward or backward difference
```

位置可使用 1、3 或 5 帧居中移动平均平滑；计算不会跨越半场边界或超过
`max_gap_seconds` 的时间缺口。超过 `max_speed_mps` 的速度只会被标记为异常，
不会静默删除。短缺口插值默认关闭；启用后只处理不超过
`max_interpolation_gap_seconds` 的相邻观测，并在每一帧标记
`is_interpolated=true` 和 `frame_source=linear_interpolation`。

数据质量报告包含估计帧率、帧间隔稳定性、缺帧比例、重复实体、越界坐标、
瞬时跳变、球缺失、每帧球员数、球队映射、身份冲突、插值比例和能力矩阵。
`team_name` 必须与该分析的主客队名称对应；否则球队标量场会被禁用，系统不会
擅自猜测映射。

运动向量场与标量 Interaction Field 是两个独立结果。对网格点 `g`，系统使用
球员附近的高斯距离权重聚合真实或估计速度：

```text
V(g) = sum(weight_i(g) * velocity_i) / (sum(weight_i(g)) + epsilon)
```

它描述“附近球员运动方向的加权汇总”，不是流体速度场，也不是比赛预测模型。
速度覆盖率不足 50%，或异常速度占可用速度超过 25% 时，向量层自动禁用并显示
原因。完整格式、校验规则和模型边界见
[docs/tracking_data_format.md](docs/tracking_data_format.md)。

项目对 FIFA 2026 Football AI Pro、Enhanced Football Intelligence 与专家
评审流程的公开资料做了边界清晰的对照，见
[docs/fifa_ai_pro_reference.md](docs/fifa_ai_pro_reference.md)。该文档只提取
公开确认的系统结构，不臆测 FIFA 未公开的公式和参数。

## 项目结构

```text
football-analytics/
├── analytics/football_analytics/   # 纯 Python 分析包
│   ├── tracking/                   # 统一时序模型、CSV 校验、运动估计和分块
│   └── interaction_field/          # 独立标量场与运动向量场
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
- `tracking CSV`：可在分析详情页导入的连续位置长表；示例见
  [`data/sample/tracking_sample.csv`](data/sample/tracking_sample.csv)。

稳定事件模型保留：事件 ID、比赛 ID、index、period、minute、second、
elapsed seconds、球队、球员、事件类型、起终点、传球接收者、传球结果、
射门结果、xG、控球回合、比赛模式和受压迫标记。嵌套字段缺失时填为
`None` 并写入能力检查，不虚构日期、名单、位置、速度或方向。

关键指标定义：

- 成功传球：StatsBomb `pass.outcome` 为空。
- xG：直接汇总提供方事件中的 `shot.statsbomb_xg`；有射门但字段全部缺失时
  显示“数据不足”，不把缺失值写成 0。
- 渐进传球：成功传球使起点到对方球门中心的直线距离至少缩短 10 米，
  或从进攻三区外进入 `x >= 80`。
- 进入进攻三区：成功传球从 `x < 80` 跨越至 `x >= 80`。
- 失误致射门：对手射门前 15 秒内最近一次可解释失误，每次射门最多归因一次；
  失误候选包括未成功传球、停球失误、被断球、明确 Error 和失败过人。
- 触球代理：事件数据中的 on-ball action 计数，不等同于官方光学触球。
- 传球网络：成功传球的 passer-recipient 边，图中只显示至少 2 次的连接。
- 进攻区域：标准化坐标的防守三区、中三区和进攻三区。
- 时间区间：按比赛 elapsed seconds 计算，起止边界均包含。

## 安装

需要 Python 3.11 或更高版本。

```bash
# 在项目根目录执行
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
# 在项目根目录执行
FOOTBALL_ANALYTICS_PORT=8012 .venv/bin/python main.py
```

浏览器打开：

- 应用：`http://127.0.0.1:8012`
- API 文档：`http://127.0.0.1:8012/docs`
- 数据集目录：`http://127.0.0.1:8012/datasets`
- World Cup 2026：`http://127.0.0.1:8012/world-cup-2026`
- 健康检查：`http://127.0.0.1:8012/health`

`.env.example` 列出可配置环境变量。当前版本直接读取系统环境变量；本项目
的启动验收统一使用 `FOOTBALL_ANALYTICS_PORT=8012 .venv/bin/python main.py`。

首页点击 **打开示例比赛** 会从 StatsBomb Open Data 的固定提交下载并
缓存四个 JSON，创建分析任务并跳转到详情页。之后可在模型实验页修改时间
区间和模型参数，系统会创建新的 revision，旧结果不会被覆盖。

## 公网部署与 Cloudflare 持久化

公网前端与 FastAPI 入口部署在 Vercel；持久化层通过带 Bearer 认证的私有
Cloudflare Worker 接入 R2 和 D1：

- R2 保存上传的事件、阵容、360、Tracking 文件，以及每个 revision 的
  JSON、PNG、Markdown 和回放分块。
- D1 保存 `analysis_id`、revision、任务状态、能力矩阵和人工复核记录。
- Vercel 的 `/tmp` 只作为一次请求内的计算缓存；冷启动时按需从 R2 恢复，
  不再把临时磁盘当作永久存储。
- Worker 的 `/health` 可公开检查，中间层的分析、反馈和文件接口全部要求
  服务端密钥；该密钥只保存在 Cloudflare 与 Vercel 的 Secret/Environment
  Variables 中，不发送到浏览器。

Cloudflare 部署文件位于 `cloudflare/`：

```bash
npx wrangler d1 execute football-analytics --remote --file cloudflare/schema.sql
npx wrangler secret put GATEWAY_TOKEN --config cloudflare/wrangler.jsonc
npx wrangler deploy --config cloudflare/wrangler.jsonc
```

Vercel 至少需要配置：

```text
FOOTBALL_ANALYTICS_CLOUD_STORAGE=cloudflare
FOOTBALL_ANALYTICS_CLOUD_GATEWAY_URL=https://WORKER.workers.dev
FOOTBALL_ANALYTICS_CLOUD_GATEWAY_TOKEN=<server-side secret>
```

部署后的 `/api/football/deployment-capabilities` 必须返回
`durable_writes=true` 才会开放上传、重算、Tracking 导入和人工复核。公开
数据目录中的固定小型比赛可由服务端下载并同步完成分析；大型连续 Tracking
仍只使用已打包样例，避免把长时间下载任务错误地交给短生命周期函数。

### 公网导入 StatsBomb 大文件

Vercel 会在请求进入 FastAPI 之前限制浏览器上传体积，因此大型
`three-sixty.json` 不能通过普通 multipart 表单可靠上传。对已核验的
StatsBomb Open Data 比赛，公网采用小请求导入：用户只选择固定比赛，服务端
从固定提交下载 `events`、`matches`、`lineups` 和 `three-sixty`，校验 JSON
及事件 UUID 一致性，完成分析后把输入和 revision 保存到 R2/D1。

```text
POST /api/football/datasets/{dataset_id}/analyses
```

当前直接支持五场 2023/24 德甲比赛：`3895052`、`3895074`、`3895167`、
`3895232`、`3895333`。该请求不携带比赛 JSON，因此不会触发
`FUNCTION_PAYLOAD_TOO_LARGE`。用户自有大文件后续仍应使用带身份认证的 R2
直传会话，不能通过放宽 FastAPI 参数绕过 Vercel 平台限制。

当前打包三项可复现实例：勒沃库森对多特蒙德 StatsBomb 样例、葡萄牙对捷克
StatsBomb 欧洲杯样例，以及 Metrica Sample Game 3 匿名 tracking 样例。进球
统计同时识别 `Shot + Goal` 与数据源明确记录的 `Own Goal For`，后者不会与
`Own Goal Against` 重复计数。

当前公网仍是研究演示环境，没有用户账号和配额系统。上传方必须确认数据
授权；Vercel 请求大小和执行时长仍会限制超大 Tracking 文件，生产化前应改为
浏览器直传 R2 的受控上传会话，并增加身份认证、限流和配额。

## 下载公开样例

下载必须由用户主动执行。大文件保存在 `data/downloads/`，该目录已被 Git
忽略；脚本支持合法缓存复用、断点文件和下载后格式校验，不访问登录、付费或
受限制 API。

```bash
python scripts/download_open_dataset.py \
  --provider statsbomb \
  --competition "FIFA World Cup" \
  --season 2022

python scripts/download_open_dataset.py \
  --provider metrica \
  --sample-game 1

python scripts/download_open_dataset.py \
  --provider skillcorner \
  --match-id 1886347

python scripts/download_open_dataset.py \
  --provider skillcorner \
  --match-id 2017461

python scripts/download_open_dataset.py \
  --dataset statsbomb-euro-2024-3930166

python scripts/download_open_dataset.py \
  --dataset openfootball-world-cup-2026
```

也可以在 `/datasets` 页面点击 Download 或 Analyze sample。首次下载 Metrica
和 SkillCorner 可能需要数分钟，分析任务状态会通过 `analysis_id` 保留。

## 示例界面

![教练工作流首页](docs/screenshots/coach-home.png)

![教练核心指标](docs/screenshots/coach-analysis-overview.png)

![关键片段研究卡与场面控制力回放](docs/screenshots/coach-key-moments.png)

![关键片段研究卡移动端单列布局](docs/screenshots/key-moment-research-mobile.png)

![回放中的已确认球员姓名、传球方向与姓名覆盖](docs/screenshots/coach-player-names.jpg)

![一页复盘简报](docs/screenshots/coach-brief.png)

![Football Interaction Analytics 首页](docs/screenshots/home.png)

![公开数据集能力目录](docs/screenshots/datasets.png)

![World Cup 2026 证据分层页面](docs/screenshots/world-cup-2026.png)

![单场比赛分析详情](docs/screenshots/analysis-detail.png)

![基础图表展示](docs/screenshots/analysis-visuals.png)

![连续 tracking 的标量场、运动向量和球员姓名](docs/screenshots/tracking-animation.png)

![SkillCorner roster 姓名映射](docs/screenshots/skillcorner-player-names.png)

![StatsBomb 360 仅标注可确认的事件执行者](docs/screenshots/event-snapshot-named-actor.png)

模型实验页截图见
[docs/screenshots/model-experiment.png](docs/screenshots/model-experiment.png)。
移动端交互场截图见
[docs/screenshots/tracking-animation-mobile.png](docs/screenshots/tracking-animation-mobile.png)。

## API

基础路径：`/api/football/analyses`

```text
POST /api/football/analyses
GET  /api/football/analyses/{analysis_id}
GET  /api/football/analyses/{analysis_id}/results
GET  /api/football/analyses/{analysis_id}/results/summary
GET  /api/football/analyses/{analysis_id}/results/events?offset=0&limit=250
GET  /api/football/analyses/{analysis_id}/animation
GET  /api/football/analyses/{analysis_id}/dense-segment
GET  /api/football/analyses/{analysis_id}/keyframes/{event_id}/pitch-control
GET  /api/football/analyses/{analysis_id}/defensive-interaction
GET  /api/football/analyses/{analysis_id}/defensive-interaction/manifest
GET  /api/football/analyses/{analysis_id}/defensive-interaction/chunks/{chunk_id}
GET  /api/football/analyses/{analysis_id}/defensive-interaction/evaluation
GET  /api/football/analyses/{analysis_id}/marking-network
POST /api/football/analyses/{analysis_id}/tracking
GET  /api/football/analyses/{analysis_id}/tracking/quality
GET  /api/football/analyses/{analysis_id}/animation/manifest
GET  /api/football/analyses/{analysis_id}/animation/chunks/{chunk_id}
POST /api/football/analyses/{analysis_id}/model-feedback
GET  /api/football/analyses/{analysis_id}/model-feedback
GET  /api/football/analyses/{analysis_id}/report?format=markdown|json
POST /api/football/analyses/{analysis_id}/recalculate
GET  /api/football/datasets
POST /api/football/datasets/{dataset_id}/download
POST /api/football/datasets/{dataset_id}/analyses
GET  /api/football/world-cup-2026
GET  /api/football/evaluation/latest
GET  /api/football/evaluation/marking-network-validity
```

分析详情页默认读取 `results/summary`，完整事件按页从
`results/events` 读取。Phase 2 回放先读取 `manifest`，再按时间轴
位置加载 4 帧一组的真实帧块；大体量独立评估明细放在
`defensive-interaction/evaluation`。旧的完整响应保留用于兼容；
新接口按 revision 产生稳定 `ETag`，公开样例允许 CDN 短时缓存，
用户上传分析只使用私有浏览器缓存。

读取一个高密度事件片段：

```bash
curl \
  "http://127.0.0.1:8012/api/football/analyses/ANALYSIS_ID/dense-segment?revision=1&event_id=EVENT_ID&before_seconds=10&after_seconds=2"
```

读取一个 v2 关键帧控制力结果：

```bash
curl \
  "http://127.0.0.1:8012/api/football/analyses/ANALYSIS_ID/keyframes/EVENT_ID/pitch-control?revision=1&model_version=v2&impute_missing=false"
```

读取 Metrica 防守交互关键序列；`anchor_frame` 可选择本场任意射门帧：

```bash
curl \
  "http://127.0.0.1:8012/api/football/analyses/ANALYSIS_ID/defensive-interaction?revision=1&anchor_frame=2289"
```

创建样例任务：

```bash
curl -X POST http://127.0.0.1:8012/api/football/analyses \
  -F sample_id=leverkusen-dortmund-3895158
```

向已完成的 revision 导入仓库内 tracking 接口样例：

```bash
curl -X POST \
  http://127.0.0.1:8012/api/football/analyses/ANALYSIS_ID/tracking \
  -F tracking_file=@data/sample/tracking_sample.csv \
  -F revision=1 \
  -F smoothing_window=3
```

重新计算 40:00–50:00：

```bash
curl -X POST \
  http://127.0.0.1:8012/api/football/analyses/ANALYSIS_ID/recalculate \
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
可用
`FOOTBALL_ANALYTICS_BASE_URL=http://127.0.0.1:8012 .venv/bin/python docs/integration_client.py`
验证外部客户端。

SkillCorner tracking 事件、关键时刻、recalculate 和 v2 关键帧的实测记录见
[docs/tracking_keyframe_e2e.md](docs/tracking_keyframe_e2e.md)。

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
    ├── animation/
    │   ├── event_snapshot/
    │   │   ├── manifest.json
    │   │   └── chunks/
    │   └── continuous_tracking/
    │       ├── manifest.json
    │       └── chunks/
    ├── tracking/
    │   ├── source.csv
    │   └── quality.json
    ├── result.json
    └── report.md
```

上传文件、SQLite、下载缓存和运行结果均被 `.gitignore` 排除，不会作为大型

动画先返回轻量 manifest，再按需读取 5–15 秒或至多 20 个事件快照的 JSON
分块。浏览器只缓存当前附近最多 3 个分块并预取下一块；服务端启用 gzip。
MVP 保留可读 JSON 以便科研复核，二进制格式和 Web Worker 只在真实大样本
性能分析证明有必要后再引入。

在固定真实比赛的 200 个事件快照上，旧整包约 3.61 MB；新 manifest 约
3.7 KB，首个 20 帧块约 434 KB，gzip 后约 109 KB。该结果只证明当前分块
设计降低首屏传输量，不代表完整 tracking 的性能结论。测量方法见
[docs/animation_performance_note.md](docs/animation_performance_note.md)。

## 数据来源与引用

样例使用 [StatsBomb Open Data](https://github.com/statsbomb/open-data)。
使用或展示结果时应注明 `Data: StatsBomb Open Data`，并遵守仓库中的
数据使用和品牌指引。为保证比赛 `3895158` 的事件 UUID 与 360 数据可复现，
样例统一固定在官方提交 `533862946a73`；不要把当前 `master` 的 events 与
该历史版本的 360 文件混用。

## 已知限制

- Interaction Field 是启发式标量影响模型，尚未用比赛结果或专家评分校准。
- v2 的到达时间参数只有在 tracking 证据充分时才是球员实测值；位置先验和
  全局默认不能解释为真实个体速度或反应能力。
- 360 只覆盖事件时刻和摄像机可见区域，不能代表连续空间控制。
- StatsBomb 样例缺少连续速度与朝向，相关权重不会产生实际效果。
- 连续 tracking 样例只用于验证接口与计算，不代表完整职业比赛采集质量。
- 防守交互 Phase 2 的 Metrica 与 SkillCorner 结果按来源独立拟合和报告；
  SkillCorner 含画面外供应商外推位置。作用箭头不是物理力、因果效应或球员
  能力分数。
- 速度估计依赖时间戳、坐标尺度和身份映射；平滑及阈值会影响向量结果。
- 插值默认关闭；即使启用，也只用于短缺口展示并始终标记为插值帧。
- 人工战术评价是审查记录，不等同于统计验证或模型有效性证明。
- 全场场图是最多 200 个事件时刻的等距样本平均，不是逐帧平均。
- 触球数是事件代理，传球网络位置是事件平均位置。
- MVP 后台任务依赖 FastAPI 进程，不是生产级持久任务队列。
- 开发阶段没有账号、权限、PDF、深度学习、VAEP 或跨联赛校准的动作价值模型。

## 下一阶段

事件数据主线已经完成动作链标准化、xT 基线、34 折整场留出验证和分析页接入。
下一步应先做跨赛事/跨赛季外部验证及网格、先验强度敏感性分析，再把 xT 与
传球选项、压力和 Interaction Field 做严格分层的联合实验；在外部验证前，
不将本模型用于球员排名或宣称普适战术价值。

严格因果速度与事件—追踪对齐审计已完成，方法和三场留一结果见
[docs/causal-phase2-and-event-alignment.md](docs/causal-phase2-and-event-alignment.md)。
三场事件匹配率为 94.30%–99.09%。旧的严格因果 Phase 2 相对 CV 结果继续
作为历史证据保留，但不再作为空间交互净增量的主结论。

进一步的时间块稳健性、因果版经验范围、SkillCorner 十场严格因果复核及足球
触球重置诊断见
[docs/causal-validation-and-cross-source-replication.md](docs/causal-validation-and-cross-source-replication.md)。
相对 CV 的 Metrica 4.14%–4.92% 与 SkillCorner 平均 4.37% 是历史基线结果。
当前强运动学零假设复核后，Metrica 折均净增量为 1.12%，SkillCorner 为
0.93%；后者未达到冻结的 1% 门槛。因果 Phase 2 的 80% 经验半径在 Metrica
仅 4/9 单元通过、SkillCorner 30/30 通过，跨来源总标定仍未通过。

1. 完成预注册的原始攻击环境跨时置换，并重新构造全部交互特征。
2. 在不调整冻结阈值的前提下，检查 SkillCorner 0.93% 与检测遮罩、比赛阶段及
   对齐质量的关系。
3. 扩大完整比赛层独立样本；Metrica 三场不用于总体置信区间。
4. 严格闸门通过后，再开展核函数横评、归因动画和传球决策实验。
5. 在此之前不把交互模型用于球员排名、意图推断或战术因果结论。

### 盯人网络验证门槛

盯人网络的可见性归一化、117 组阈值敏感性、12 个人工复核候选与
694 次目标切换事件对齐已记录在
[docs/marking-network-framework.md](docs/marking-network-framework.md)。当前边密度归一化
没有消除跨源差异，两个来源也都有一项阈值稳定性门槛未通过。
人工构念效度评价仍为 0 条，因此 Phase 2 与盯防网络的确认性跨层分析
保持锁定，不报告提前相关结论。

网站盯防网络研究页为 `/research/marking-network`，集中展示两个数据源的
可见性归一化、阈值稳定性、目标切换事件对齐、人工复核队列与
跨层分析门槛。

强运动学零假设研究页为 `/research/strong-kinematic-null`，展示基线阶梯、
13 个逐场留出结果、单因子隔离、时距形状、经验范围和未通过的严格闸门。

## 测试

### 2026-09-15 强基线收尾与目标点可行性

研究入口新增[目标点结果与12个预定案例](https://football-research-neon.vercel.app/research/strong-kinematic-null?lang=zh-CN#target-dynamics-workspace)。
先行提交的探索性协议为 `509510c`；旧 P2 没有被自动冻结，默认模型未改。

- 旧线 E（状态条件化强运动学＋训练折联合截距，再拟合匹配交互）：Metrica 三场留出等折改善 **0.411%**；SkillCorner 十场为 **0.442%**，两源分开。
- 新线仅用 Metrica：保留速度的冻结目标二阶系统，跨1/2/3秒共享参数，全部模型使用相同行。
- 3秒多锚点对同结构阵型目标仅改善 **0.028%**，对强运动学＋截距反而更差 **7.211%**。预设投入门槛未通过，暂停扩大模型，不隐藏失败结果。

完整公式、逐场结果与未完成项见[实验说明](docs/target-dynamics-feasibility.md)，
原始结果包见 `outputs/target_dynamics/20260915-target-feasibility-v1/`。
新增只读 API `/api/football/evaluation/target-dynamics`，单案例与CSV分开加载并以内容哈希校验缓存。
本轮完整测试 **280项通过**，另有桌面1440px、手机390px的真实页面交互验证。
上线回归另修复了并发云端文件恢复共用临时文件的问题，增加中断保留和并发下载测试。
独立本地验证使用8015，不占用已有8012/8013。

### 2026-09-14 追加研究诊断

现有强运动学研究页已追加方向 MSE、轨迹重建、预处理敏感性及 24 个单球员案例。
真实运行范围为 Metrica 3 场与 SkillCorner 10 场；A 仍是冻结主口径，C 仅作
探索性对照，没有更新默认模型或通过门槛。两导师真实复核仍待完成。

说明与复现见 [docs/research-diagnostics.md](docs/research-diagnostics.md)，
逐场结果见 [诊断报告](outputs/research_diagnostics/20260914-diagnostics-v1a/report.md)。
新本地诊断服务使用 8013，未替换现有 8012；本轮完整测试为 258 项通过。

```bash
python -m pip install -e '.[research,test]'
python scripts/run_research_diagnostics.py --run-id NEW_UNIQUE_RUN_ID
```

新运行标识不得与旧结果重名；原始数据、冻结协议及历史结果保留。以下是既有
测试说明，历史测试数量不代表本轮测试总数。

```bash
python -m pytest
```

测试覆盖合法/损坏数据、缺失可选文件、时间边界、控球回合、高斯对称性、
半径变化、方向退化、多球员叠加、优势范围、tracking 排序/缺帧/插值/速度、
标量和向量场、分块边界、球队映射、API 创建/查询/结果/报告/重算、人工反馈
教练指标、关键时刻、球员视图数据、嵌入式射门定格位置和未知
`analysis_id`，以及 v2 概率归一、速度单调性、参数调优集/独立集隔离、
重复 revision 去重、扩展 tracking 窗口、补位遮罩、L0 边界、L1 质心锚定与
StatsBomb 22 人补位字段及双门槛加载保护，以及防守交互 Phase 2 的米制坐标、
事件优先控球、基线完整性、控制力归一、状态回退、严格因果速度、事件—追踪
对齐审计和 API 数据源隔离，并覆盖配对时间块 bootstrap、控球标签错位敏感性、
严格因果经验范围和回顾性触球重置边界，并覆盖动作链隔离、xT 收敛、整场
留出排序、事件价值 API 与页面接入，并覆盖强运动学零假设、训练内尺度选择、
逐场区块 bootstrap、公开证据哈希与缓存契约。该历史阶段通过 179 项测试。

### 2026-09-20 残差交叉拟合与无球复核

现有[研究页新增残差与无球复核区](https://football-research-neon.vercel.app/research/strong-kinematic-null?lang=zh-CN#residual-diagnostics-workspace)，
不替换旧结果或默认模型。仅Metrica三场整场留出；半场交叉残差的共享二次修正相对强基线K_gs,b，
在1/2/3秒的RMSE改善为 **0.3917% / 0.7514% / 1.0580%**；原训练内方式为0.3939% / 0.7534% / 1.0602%。
这是残差分布敏感性检查，不是新的科学通过结论。

- 数值结果：`outputs/residual_diagnostics/20260919-residual-crossfit-v1/`；945个完整比较记录、45个旧E记录。
- 60个预先冻结无球片段、两人独立初评、保存后揭示算法选择，沿用既有反馈存储。
- **设计不足已明示**：24层保守区间即使全支持，下界最多19.6%，无法达到冻结的70%工程门。
  因此60例是代理定义诊断试点，不宣称可通过有效性门槛；没有伪造人工意见或事后下调门槛。
- [完整迭代说明](docs/reports/2026-09-20-residual-crossfit-review.md)与[追加精度审计](docs/preregistration/2026-09-20-review-precision-audit.md)。
- 新API前缀：`/api/football/evaluation/residual-diagnostics`，数值、单案例、动态复核及CSV分开加载。

### 2026-09-21 S1复核设计与S2保护点比例

[本轮研究入口](https://football-research-neon.vercel.app/research/strong-kinematic-null?lang=zh-CN&residual_run=20260921-cover-ratio-v1#residual-diagnostics-workspace)
保留历史批次切换，不改变比赛页默认模型。结果是探索性，不是确认性结论。

- **S2主比较未达到投入条件**：Metrica三场整场留出，3秒训练选择比例相对固定0.62的等折RMSE改善为 **−0.0211%**，仅1/3折为正。
  两臂均采用强基线`K_gs,b`、半场交叉残差和各时距独立修正；不是相对CV比较，也不证明0.62最优。
- 95,428个共同起点；训练内层所选比例依留出场为0.45、0.75、0.45。135条完整比较记录、训练分折和回退审计均可下载。
- **S1新设计**：1,886个固定片段无放回抽90例，预分配主评价者，其中30例再由另一人独立判断，总计120次。
  90次主评价全部完成后才计算有限总体单侧95%上下界；至少71个支持才能使下界达到70%的工程门。旧60例不混合。
- 本轮没有导师真实评价。公网存储未通过完整读取与不可覆盖验收时，只提供查看，不开放初评提交；本地测试评价使用独立合成案例。
- Metrica稳定性/互为最近与SkillCorner有球标签一致性是零标注检查，不代替人工真值；时间不匹配记录完整保留。
- [完整迭代报告](docs/reports/2026-09-21-cover-ratio-review.md)；产物：`outputs/residual_diagnostics/20260921-cover-ratio-v1/`。

复现需本地已有三场Metrica、十场SkillCorner输入及旧冻结产物。脚本只接受已提交的协议和抽样，拒绝覆盖已执行批次：

```bash
python scripts/run_cover_ratio.py --phase sample --run-id <new-run-id>
# 审核并提交该批次的sampling_manifest.csv、review_template.csv、sampling_freeze.json
python scripts/run_cover_ratio.py --phase evaluate --run-id <new-run-id>
python -m pytest tests
```

新增`GET /api/football/evaluation/residual-diagnostics/runs`列出完成批次。
继续使用既有`?run_id=...`摘要、案例、评价和文件接口；案例仍绑定`analysis_id`、revision与预分配复核者。
研究API增加`kind=cover_ratio`、`selected_parameters`、`investment_criterion_met`及`review_design`，旧响应字段保留。

### 2026-10-09 测量与离散选择稳定性诊断（本地）

本轮只审计，不训练或升级模型。参见[完整研究记录](docs/reports/2026-10-09-measurement-stability.md)和[RSA报告澄清](docs/reports/2026-10-09-rsa-transfer-corrections.md)。

- 13场按来源隔离；SkillCorner旧缓存1秒评价资格354,740行中，16,244行的检测标记实际沿用了2秒终点。旧observed-only结果需另行修正批次，不据此改写旧全样本收益。
- Metrica预先固定1,800行、28,800次单坐标探针，复用冻结留出系数。排序切换少见但尾部位移明显，未据此声称模型通过或失败。
- 原955个边路起点与24个复核案例保持不变。案例API增加`identity_audit`；页面并列固定对位人与当前最近防守者，不重新绑定轨迹身份，不自动填写人工判断。
- 产物：`outputs/measurement_audit/20261009-measurement-v1/`；本地入口：`http://127.0.0.1:8021/research/wide-pressure?lang=zh-CN`，预览采用独立库，不替换8012。
- 完整测试407项通过；桌面/移动回放及合成案例评价保存通过，正式评价写入0。本轮未部署公网。

```bash
python scripts/run_measurement_audit.py --phase freeze --run-id <new-run-id>
python scripts/run_measurement_audit.py --phase run --run-id <new-run-id>
```

需本地三场Metrica、既有十场SkillCorner及冻结残差/边路产物；先冻结哈希再运行，拒绝覆盖或中途改输入。
检测标记、特征数值与样本成员分别留痕；供应商无检测标记时输出未知，不以有限坐标或默认True充当观测证据。

### 2026-10-11 本地逼抢线路试验

新增本地页面`/research/pressing-lab?lang=zh-CN`。复用24个Metrica片段，比较主要防守者的实际站位、左移1米、右移1米，展示邻近/放开的接应线路。先保存起点判断，再加载真实后续双人轨迹和事件；不是成功率、反事实胜率或球商评分。惯用脚与强弱侧未知，不补猜。

```bash
# 使用空闲端口与独立运行目录，不替换已有8012/8021
FOOTBALL_ANALYTICS_PORT=8022 FOOTBALL_ANALYTICS_VAR_DIR="$PWD/var/pressing-lab-preview-20261011" python main.py
python scripts/audit_pressing_lab.py --run-id <new-run-id>
python -m pytest tests -o addopts='' -q -rs
```

当前本地地址：[逼抢线路试验](http://127.0.0.1:8022/research/pressing-lab?lang=zh-CN&case_id=bfa5b3a3011d532e4575)。
24个起点通过未来扰乱不变性检查；415项测试通过，桌面/移动新页及旧回放检查通过。9个案例有可对照的原事件接球者，非传球及歧义案例仍保留。人工意见使用独立探索命名空间，不自动填写；serverless部署关闭此入口。

本轮仅本地，未推送或部署。详见[完整记录与公式](docs/reports/2026-10-11-pressing-lanes-local.md)和[追加探索协议](docs/preregistration/2026-10-11-pressing-lanes-local-v1.md)。

### 2026-10-12 关键帧联动与动态逼抢线路（已发布）

[打开动态逼抢线路](https://football-research-neon.vercel.app/research/pressing-lab?lang=zh-CN&case_id=bfa5b3a3011d532e4575)。本节是后续发布记录，上节保留为当时的本地交付状态。

- 起点判断先固定，再揭示后续；动态读数按当前原生帧计算，不改写原判断。
- 支持起点、事后最接近点、动作前、暂定动作、片段末关键帧，以及接应人切换、逐帧、播放和线路垂距曲线联动。
- 24个固定Metrica案例、3,024帧全部保留，不抽帧、不补球、不推断匿名身份。846帧可以计算当前线路，其余帧保留明确不可用原因。
- 公网展示不可覆盖的已发布机器判断批次，不把点击确认当作私人持久存档；人工意见只保存在本地，不上传、不自动填写。
- 这是几何敏感性与动态可视化，不是球员响应模拟，不提供逼抢因果、惯用脚、强弱侧能力或球商分数。

[数学与建模说明](docs/pressing-lanes-method.md) / [公网下载](https://football-research-neon.vercel.app/api/football/research/pressing-lab/method) / [完整迭代与发布记录](docs/reports/2026-10-12-pressing-dynamics-public.md)。新增动态接口为`GET /api/football/research/pressing-lab/{run_id}/cases/{case_id}/dynamics`，按不超过25帧的连续块加载，内容ETag包括数据和算法版本。

```bash
python -m pytest tests -o addopts='' -q -rs
python tests/verify_pressing_public.py
TEST_BASE_URL=https://football-research-neon.vercel.app TEST_PUBLIC_READ_ONLY=1 node tests/pressing_lab_browser.cjs
```

完整测试420项通过；公开24案例/3,024帧与冻结输入一致，内容缓存返回304；桌面1440×1000和移动390×844的关键帧、线路切换与回放验证通过，无控制台错误或水平溢出。发布只包含明确白名单源码和机器产物，不含本地数据库或私人评价。
