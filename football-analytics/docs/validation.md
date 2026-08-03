# SkillCorner 检测证据分层与 v2 标定验证

验证日期：2026-08-01

## 结论摘要

- 评测行已按下一个触球者的位置证据分为 `observed`、`extrapolated`、
  `unknown`，未知状态不会被丢弃。
- SkillCorner 的速度与反应时间标定只使用 `is_detected=true` 的位置；
  广播画面外推断位置只计数，不进入参数估计。
- 检测专用候选库在固定独立评测集的 v2 命中率为 **66.2%**，不低于
  任务前门槛 **66.0%**，因此通过闸门并替换旧库。
- 关键帧队级场公式不变；外推位置只在个人位置渲染上降透明度并使用虚线。

这些命中率是描述性一致性检查，不是模型科学有效性证明。

## 检测专用标定库

- 文件：`var/calibration_library.json`（本机运行产物，不提交原始 tracking）
- schema：`2`
- `detected_only`：`true`
- 重建时间：`2026-08-01T15:03:21.234605+00:00`
- 纳入 revision：7
- 纳入 analysis：7
- SkillCorner 旧 revision 因缺少检测证据被明确跳过；Metrica 没有供应商
  外推标记，仍按其原始观测 tracking 处理。

| 位置组 | 球员-revision 样本 | effective_speed 中位数 | reaction_time 中位数 |
|---|---:|---:|---:|
| goalkeeper | 8 | 2.696 m/s | 1.50 s |
| center_back | 17 | 4.374 m/s | 1.75 s |
| fullback | 16 | 4.610 m/s | 1.65 s |
| midfielder | 8 | 4.787 m/s | 1.50 s |
| winger | 26 | 4.880 m/s | 1.55 s |
| forward | 13 | 4.862 m/s | 1.50 s |

旧文档记录的各组样本数为 `30 / 61 / 60 / 63 / 70 / 46`；仅实测重建后为
`8 / 17 / 16 / 8 / 26 / 13`。差异来自旧 SkillCorner revision 缺少
`is_detected` 证据而被排除，不能解释为球员能力变化。

每名球员标定公开：

- `detected_sample_count`
- `extrapolated_sample_count`
- `speed_sample_count`
- `reaction_sample_count`
- `downgraded_reason`

实测位置少于 `min_detected_samples=5` 时，系统降级到位置先验或全局默认，
并在 `blend.downgraded_reason` 写入 `insufficient_detected_samples`。

## 标定库闸门

闸门产物：`outputs/evaluation/calibration-rebuild-gate-latest.json`

| 指标 | 结果 |
|---|---:|
| 任务前独立集 v2 | 66.0% |
| 检测专用候选库独立集 v2 | 66.2%（331/500） |
| 最低允许值 | 66.0% |
| 闸门 | 通过，替换旧库 |

重建脚本先在内存中评测候选库；只有候选命中率不低于任务前水平和 66.0%
硬门槛时才写入正式库，否则保留旧文件并记录 `retained_previous`。

## 最新去重评测

- analysis revision：23
- 原始事件观测：2,383
- 去重后事件：1,151
- 排除重复事件观测：1,232
- v1：647/1,151，56.21%
- v2：730/1,151，63.42%
- 描述性差值：+7.21 个百分点

| 分区 | 比赛 | 事件 | v1 | v2 |
|---|---:|---:|---:|---:|
| 调参集 | 5 | 574 | 54.53% | 62.02% |
| 固定独立集 | 2 | 500 | 59.20% | 66.20% |
| 历史诊断集 | 1 | 77 | 49.35% | 55.84% |

## 触球者证据分层

全部 8 场去重结果：

| 证据层 | 事件 | v1 命中率 | v2 命中率 | v2 Wilson 95% |
|---|---:|---:|---:|---:|
| 实测触球者 | 1,057 | 57.81% | 64.62% | 61.69%–67.44% |
| 外推触球者 | 94 | 38.30% | 50.00% | 40.09%–59.91% |
| 未知 | 0 | 数据不足 | 数据不足 | 数据不足 |

仅 SkillCorner 4 场：

| 证据层 | 事件 | v1 | v2 | v2 Wilson 95% |
|---|---:|---:|---:|---:|
| 实测触球者 | 170 | 51.18%（87/170） | 57.65%（98/170） | 50.13%–64.83% |
| 外推触球者 | 94 | 38.30%（36/94） | 50.00%（47/94） | 40.09%–59.91% |

该量级与任务前独立审计的“实测约 60.0%、外推约 48.9%”一致，但事件去重、
标定库和 revision 选择更新后数字不应被要求完全相同。分层结果显示外推触球
位置对应的两种模型命中率都更低，支持将其作为较弱评测证据，而不是据此修改
模型方向。

StatsBomb 4 场共 887 个事件全部为 `observed=true`，外推与未知均为 0；v1
为 59.08%，v2 为 65.95%，保持原有 StatsBomb 证据语义。

## 接口与前端验收

- `GET /api/football/evaluation/latest` 返回三档统计及
  `overall_excluding_extrapolated_touch`。
- SkillCorner 关键帧 `8_244`（18:03.100，E. Adams 射门）返回 22 名球员，
  其中实测 15 名、画面外推断 7 名。
- 每名球员都包含 `observed`、`detected_sample_count` 和
  `extrapolated_sample_count`。
- 页面显示“可见球员 22/22”“实测球员 15/22”，并将 7 名外推位置以低透明度
  虚线轮廓显示；队级合成场数值未改。
- 浏览器控制台新增错误：0。
- 375px 移动视口无页面、控制面板、画布或参数区横向溢出。
- 实际验收地址：
  `http://127.0.0.1:8012/analyses/457b1dad-6397-48eb-bcf6-efe867f19759`

## 自动化回归

- `.venv/bin/pytest -q`：86 项通过。
- 覆盖触球状态解析、三档边界、实测过滤计数、最低样本降级、关键帧
  `observed` 输出、StatsBomb v1 数值回归。
- `model_version="v1"` 的勒沃库森对多特蒙德真实样例哈希保持不变。

## 仍然存在的边界

- SkillCorner 的画面外位置来自供应商广播 tracking 外推，不是本项目生成的插值。
- 外推球员仍参与队级场计算，以保持模型定义稳定；前端降权只改变证据呈现。
- 触球者证据分层是描述性质量控制，不能证明预测或因果有效性。
- 当前公开数据仍不足以把控制力命中率直接解释为球员能力或战术价值。

# StatsBomb 镜头外补位阶段 A 验证

验证日期：2026-08-02

## 训练与遮罩证据

- 训练来源：SkillCorner 4 场（`1886347`、`2013725`、`2015213`、
  `2017461`）。
- 训练偏移样本：16,303；角色/位置组条件 profile：157。
- 只使用 `is_detected=true` 位置作为真值，供应商外推位置全部排除。
- 目标可见人数来自本机 StatsBomb 360 的 11–18 人真实分布；
  `image_corners_projection` 作为人工遮罩优先级。
- 模型文件：`var/role_imputer.json`，包含训练来源、样本数、门槛结果和生成时间；
  不包含或提交大型原始 tracking。

## 离线门槛

SkillCorner 配对样本 3,974 个：

| 方法 | RMSE | 中位误差 | P75 |
|---|---:|---:|---:|
| L0 死推法 | 10.7628 m | 1.5140 m | 3.0882 m |
| L1 证据优先管线 | 5.4504 m | 1.5034 m | 2.9895 m |
| 纯角色模型（诊断） | 13.0026 m | 8.0866 m | 13.2317 m |

L1 管线 RMSE 相对 L0 下降 **49.36%**，中位误差低于 7 米，达到“下降至少
20% 且中位误差不高于 7 米”的门槛。这里的 L1 管线不是隐藏的纯角色模型：
5 秒内有稳定身份实测历史时保留 L0；历史缺失或过旧时才调用角色结构模型。
纯角色模型未达门槛的结果单独保留，避免夸大结构先验精度。

Metrica sample-game-1 跨数据集描述性结果：L0 RMSE 2.1008 米，L1 管线
2.3375 米；由于位置组来自匿名平均站位推定，该结果不参与准入。

## 下游 StatsBomb 门槛

固定独立集保持同一 500 个事件：

| 场景 | v2 命中 | v2 命中率 |
|---|---:|---:|
| `impute_missing=false` | 331/500 | 66.20% |
| `impute_missing=true` | 332/500 | 66.40% |

命中率下降为 **-0.20 个百分点**，未超过 1 个百分点上限，角色模型获准接入。
产物：`outputs/imputation/downstream-latest.json` 和 `.md`。

## 真实样例端点

- 分析：`ea554a10-fe05-413a-848a-703f6b28e66a`
- 事件：`41215e06-a33a-448a-ae67-0526fd1c0848`（78:45 进球）
- `impute_missing=false`：11 名真实可见球员，默认行为不变。
- `impute_missing=true`：返回 22 名球员，其中 11 名补位；9 名使用
  `role_model`，2 名使用 5 秒内 `dead_reckoning` 历史锚点。
- 所有补位球员均含 `imputed=true`、`observed=false`、
  `imputation_method`、`uncertainty_radius`、`identity_assignment`；速度继续
  使用 0.7 折扣。
- 前端以低透明度虚线区分补位点，并在球员选择项、画布标签和状态区显示
  “战术推测位置”及不确定度。

## 自动化覆盖

- 86 项测试全部通过。
- 新增覆盖：L0 无历史和越界裁剪、11–18 人遮罩分布、L1 质心锚定、模型库
  缺失回退、双门槛加载保护、StatsBomb 22 人输出与新增字段。
- 既有 v1 哈希回归、`impute_missing=false`、全场回放和评测分层测试保持通过。

这些误差与命中率均是描述性模型检查，不构成真实位置恢复证明或职业评价标准。

## 回放动画 22 人补位（2026-08-03）

- 范围：StatsBomb 360 事件快照回放 chunk 端点新增 `impute_missing`
  （默认 `false`）；补位为显示层能力，不改动任何已存储 revision 数据与
  评测口径。
- 样例分析：`ea554a10-fe05-413a-848a-703f6b28e66a`（revision 2，Leverkusen）。
  注：本机 8012 端口被旧进程占用，验收在 8013 端口完成。
- `GET /animation/chunks/event-00000?impute_missing=true`：20 帧全部补全到
  22 人（19 帧角色模型补位、1 帧阵容证据不足保持不变），共 93 个补位点，
  `primary_method=role_model`；补位球员含 `imputed=true`、`observed=false`、
  `imputation_method`、`uncertainty_radius`（如 3.97 米）与 0.7 速度折扣
  （如 effective_speed 1.887 m/s）；帧标量差值层按补位后阵容重算。
- `impute_missing=false` 与默认（无参数）响应逐字节一致（Leverkusen 样例
  回归通过）；已存储 chunk 文件不含任何补位字段，补位副本写在独立的
  `imputed_chunks/` 指纹缓存目录。
- 性能：基线 chunk 请求约 0.032 s；补位冷请求（含 16 MB 角色模型与
  bundle 一次性加载）0.41 s，缓存热请求 0.039 s（约为基线 1.2 倍，低于
  2 倍上限）；分析层 20 帧 60×40 网格补位 smoke 实测 22.8 ms。
- 前端：动画控制区新增“补全缺位球员”开关（默认关，仅事件快照模式可用），
  补位球员沿用关键帧面板的虚线低透明度渲染与 ±不确定度标签，元信息区
  显示“本帧实测 N/22”；开关切换仅重新请求 chunk，不刷新页面。
- 自动化：91 项测试全部通过；新增 5 项覆盖动画帧补位、默认关闭不变、
  库缺失 L0 回退、端点回归与性能 smoke。

## 中英文界面切换（2026-08-04）

- 机制：单一字典 `frontend/static/i18n/messages.json`（622 个 key，每个 key
  含 `zh-CN` 与 `en` 两条完整句子模板，支持 `{name}` 参数插值）。服务端
  `backend/app/i18n.py` 读取同一字典，通过 `render_page` 向 Jinja 注入
  `t()` 与当前语言；模板同时输出译文和 `data-i18n` 属性，并把完整字典作为
  `window.I18N_BOOTSTRAP` 注入页面。前端 `i18n.js` 按
  `?lang=` > localStorage > 默认中文 的顺序解析语言，切换时更新
  localStorage、`history.replaceState` 同步 URL、刷新全部 `data-i18n`
  元素并广播 `i18n:changed`；各页 JS 监听该事件重渲染动态内容，不刷新
  页面、不丢失回放状态。数据中心卡片为服务端目录渲染，切换后按已更新的
  URL 重载一次。
- 验收环境：本机 8012 端口被旧进程占用（未 kill），验收在 8014 端口完成。
- 验收结果：
  a. `/?lang=en` 首页导航、三个工作流入口、状态条与复盘记录表头全部英文；
     `/?lang=zh-CN` 与无参数默认均为中文；curl 抓取确认英文页除字典
     bootstrap 与语言切换控件本身外无残留汉字。✔
  b. `/analyses/ea554a10-fe05-413a-848a-703f6b28e66a?lang=en` 指标表头、
     关键时刻筛选与卡片按钮、场面控制力面板（模型/图层/补位开关/图例）、
     回放控制区（播放/逐帧/时间轴/速度/补位开关/高级图层）均为英文；
     zh-CN 对应中文。动态渲染文案经 node 冒烟验证（分类标签、理由标签、
     事件标签、时段标签、场面控制力状态句、"N/22 observed this frame"、
     "11/22 players visible" 等 27 条用例全过）。✔
  c. i18n.js 运行时 node 测试：URL 参数优先于 localStorage、选择持久化、
     `history.replaceState` 同步 `lang` 参数、双向即时切换并触发
     `i18n:changed` 事件。✔
  d. `/analyses/ea554a10-fe05-413a-848a-703f6b28e66a/brief?lang=en` 简报页
     标题、按钮、指标表头、三个板块均为英文。✔
  e. `pytest tests/` 91 项全部通过；`node --check` 全部前端 JS 语法通过；
     字典 key 与代码引用交叉核对无缺失。✔
- 已知边界：后端规则生成的自由文本（"本场观察"在英文模式下由前端按同一
  规则用英文字段重建；Markdown 报告与 PNG 图表内嵌文字）保持中文，属于
  报告产物而非界面文案；数据集 limitation 的原始英文说明在英文模式按原文
  显示。

# 标定库分来源分层 + Metrica Sample Game 2/3 接入验证

验证日期：2026-08-03

## 结论摘要

- 标定库 schema 3 按数据供应商来源分层（`skillcorner` / `metrica`），
  跨来源只输出 `cross_source_diagnostic` 对比诊断，不做任何合并。
- 关键帧融合只从同来源分层借先验，并在 `blend.prior_source` 如实标注；
  同来源缺组时按战术顺序在同来源相邻组（至多两步）兜底，再退全局默认。
- 固定独立集 v2 命中率 **68.0%（340/500）**，相对任务前 66.2% 基线
  上升 1.8 个百分点，通过 66.0% 硬门槛与“降幅不超过 1 个百分点”闸门，
  新库已替换旧库（`library_action=replaced`）。
- Metrica Sample Game 2（CSV）与 Sample Game 3（EPTS FIFA 格式）各有一条
  completed 分析，关键时刻含射门，关键帧 v2 可见 22/22、
  `calibration_source=tracking`、`prior_source=metrica`。

这些命中率是描述性一致性检查，不是模型科学有效性证明。

## 验收 a：分层标定库结构

- 文件：`var/calibration_library.json`（本机运行产物，不提交原始 tracking）
- schema：`3`；`detected_only`：`true`；重建时间：`2026-08-03T06:53:21Z`
- 纳入 revision：9（skillcorner 4 场 ×1、metrica sample-game-1 ×3、
  sample-game-2 ×1、sample-game-3 ×1）
- 每个位置组的 `sources` 下按来源各存一套 median/p25/p75/sample_count
  分布，`cross_source_diagnostic` 记录两来源 median 差（仅展示）。

| 位置组 | 来源 | 样本 | effective_speed 中位数 | reaction_time 中位数 |
|---|---|---:|---:|---:|
| goalkeeper | skillcorner | 8 | 2.696 m/s | 1.50 s |
| goalkeeper | metrica | 10 | 1.291 m/s | 0.42 s |
| center_back | skillcorner | 17 | 4.374 m/s | 1.75 s |
| center_back | metrica | 21 | 4.269 m/s | 1.46 s |
| fullback | skillcorner | 16 | 4.610 m/s | 1.65 s |
| fullback | metrica | 19 | 4.307 m/s | 0.98 s |
| midfielder | skillcorner | 8 | 4.787 m/s | 1.50 s |
| midfielder | metrica | 37 | 5.152 m/s | 1.10 s |
| winger | skillcorner | 26 | 4.880 m/s | 1.55 s |
| winger | metrica | 9 | 4.262 m/s | 1.52 s |
| forward | skillcorner | 13 | 4.862 m/s | 1.50 s |
| forward | metrica | 14 | 4.520 m/s | 1.46 s |

两来源 winger 速度中位数差 -0.618 m/s，证实跨供应商直接合并会混合两种
测量过程，分层是必要的方法论修正。位置组来源：SkillCorner 与 Metrica
Sample Game 3 为 `provider_roster`（Game 3 位置来自 EPTS 元数据
position_type），Metrica Sample Game 1/2 无阵容元数据，为
`tracking_inferred`（由实测 tracking 几何推断，推断失败的队伍不强行分类）。

## 验收 b：同来源先验，无跨来源借用

- SkillCorner 分析 `457b1dad-6397-48eb-bcf6-efe867f19759` 关键帧
  `8_244`（射门）：全部 22 名球员 `blend.prior_source=skillcorner`，
  `position_group_source=provider_roster`。
- Metrica Sample Game 2 分析 `7d5a7ace-55ea-4db7-a094-48627d0c7095`
  关键帧 `metrica-83`（射门）：22 名球员 `prior_source=metrica`，
  `position_group_source=tracking_inferred`。
- Metrica Sample Game 3 分析 `2fb2885c-c0ec-46cd-9f00-a3583bdbff24`
  关键帧 `metrica-130`（射门）：22 名球员 `prior_source=metrica`，
  `position_group_source=provider_roster`。
- StatsBomb 分析无同来源分层，先验回退全局默认（`library_used=false`），
  不再借用 SkillCorner/Metrica 的合并先验。

## 验收 c：独立集命中率闸门

| 指标 | 结果 |
|---|---:|
| 任务前独立集 v2 基线 | 66.2%（331/500） |
| 分层候选库独立集 v2 | 68.0%（340/500） |
| 相对变化 | +1.8 个百分点（降幅 ≤1pp 要求满足） |
| 最低允许值 | 66.0% |
| 闸门 | 通过，替换旧库 |

产物：`outputs/evaluation/calibration-rebuild-gate-latest.json`。

## 验收 d：Metrica Game 2/3 分析

- 下载：Game 2 三个 CSV（约 62 MB）与 Game 3 EPTS 三文件
  （metadata.xml / tracking.txt 约 53 MB / events.json）均从官方仓库
  `metrica-sports/sample-data` 锁定 commit
  `e706dd506b360d69d9d123d5b8026e7294b13996` 下载，许可沿用仓库声明
  （署名 + responsible use），已写入 provenance 与
  `docs/data_source_matrix.md`。
- Game 3 仓库只发布 EPTS FIFA 格式（无 RawTrackingData CSV），新增专用
  EPTS 适配器：按元数据中逐帧区间的通道映射（替换导致通道布局变化）解析
  tracking.txt，球衣号身份与 Game 1/2 的 `Home-PlayerN` 模式一致；
  position_type 映射进六个位置组。
- `metrica-sample-game-2` → 分析 `7d5a7ace-55ea-4db7-a094-48627d0c7095`
  （completed）：196 条片段事件、射门 1 次、22 张研究卡（1 张射门卡）；
  关键帧 v2 可见 22/22、`calibration_source=tracking`、
  `prior_source=metrica`。
- `metrica-sample-game-3` → 分析 `2fb2885c-c0ec-46cd-9f00-a3583bdbff24`
  （completed）：279 条片段事件、射门 1 次、21 张研究卡（1 张射门卡）；
  关键帧 v2 可见 22/22、`calibration_source=tracking`、
  `prior_source=metrica`。
- 标定库 metrica 分层覆盖三个场次、skillcorner 分层覆盖四个场次；
  评测去重比赛数由 8 增至 10（Game 2/3 进入调参分区）。

## 验收 e：自动化回归

- `.venv/bin/python -m pytest tests/`：96 项全部通过（任务前 91 项，
  新增 5 项：分层聚合与诊断、同来源融合与相邻组兜底、几何位置推断、
  EPTS 适配器、Game 3 catalog 状态）。
- 前端 i18n 双语机制未受影响：本次改动均为数据字段（`prior_source` 等
  新增字段），未新增界面文案，`messages.json` 无需改动。
- 既有 API 字段语义未变：分层与 `prior_source` 全部走新增字段，
  `calibration_source` 三档语义保持不变。

## 仍然存在的边界

- Metrica Game 1/2 的位置组是几何启发式推断（门将按距球门线中位距离并
  要求明显领先队友，其余按朝向化中位 x 分线、横向偏移分边中），不是
  供应商发布的位置，结论按 `tracking_inferred` 证据等级使用。
- 跨来源诊断仅描述两来源分布差异，不能解释球员能力差异（来源还混合了
  不同比赛与推断/实测位置口径）。
- 独立集命中率提升是移除跨来源合并先验后的描述性结果，不构成模型
  有效性证明。
