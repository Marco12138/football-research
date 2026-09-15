# 球员位置化描述画像：指标目录与说明字段规范 v0.1（草案，未冻结）

> 日期：2026-09-13
> 状态：**草案**。第 11 节列出的待决事项定案之前，不得据此实现界面。
> 本规范只定义**描述性画像**。它不产生综合分，不给出"好/差"判断，不做球员排名。

---

## 0. 范围与非目标

**本规范做什么**

- 按位置组，为每名球员展示一组有定义、有来源、有样本量的描述性指标。
- 每个指标都带"怎么算的"说明，并在同位置组、同数据来源的比较池内给出百分位。
- 数据不支持的指标**明示不支持及原因**，不隐藏、不填零。

**本规范明确不做**

| 不做 | 原因 |
| --- | --- |
| 综合评分、总分、星级 | 项目内无经验证的"球员质量"目标可对照；`PROJECT_HANDOFF.md:298`、`research-pipeline.md:217` 均将"职业球员评分"列为禁区 |
| 多个指标加总成一个"防守贡献"之类的复合指标 | 加总本身就是一次隐含的等权评分，会绕过上一条 |
| 用交互模型系数（\(\gamma\)）作球员指标 | **范畴错误**。\(\gamma\) 按位置组拟合，描述该组 1 秒位移对空间项的平均响应，效应约 1%，不描述个人，更不描述质量 |
| 门将 | 门将评价需要射后模型等本项目未接入的信息；v0.1 不纳入，界面显示"本版未覆盖门将" |
| 体能类指标（跑动距离、高强度距离） | SkillCorner 约四成位置为供应商重建，重建轨迹更平滑，距离会被系统性低估；速度由位置差分估计。推迟到 v0.2，届时须先完成探测口径下的偏差审计 |
| 第二层"教练可配置权重评分" | 另立规范；本规范第 9 节只写接口约束 |

---

## 1. 术语与枚举

### 1.1 值状态 `value_status`

每条"球员 × 指标"记录必须且只能取一个状态。

| 取值 | 含义 | 界面文字 |
| --- | --- | --- |
| `ok` | 数值可展示 | — |
| `unsupported_by_source` | 该数据来源不具备所需能力 | "此数据不支持：{原因}" |
| `not_applicable` | 指标不适用于该位置组 | 不显示该指标 |
| `insufficient_minutes` | 位置组内出场分钟低于门槛，比率不可靠 | "出场 {m} 分钟，不足 {门槛} 分钟" |
| `insufficient_sample` | 分母或事件数低于门槛 | "样本 n={n}，不足 {门槛}" |
| `insufficient_pool` | 比较池人数不足，只显示原始值与比率，不显示百分位 | "同池仅 {N} 人，不计算百分位" |
| `unknown` | 所需信息存在但无法判定（如位置组无法映射） | "未知：{原因}" |

**`unsupported_by_source`、`insufficient_*`、`unknown` 在任何情况下都不得渲染为 0。**

### 1.2 值来源等级 `provenance_level`

| 取值 | 含义 | 必须随值显示的标注 |
| --- | --- | --- |
| `provider_event` | 供应商标注的事件（StatsBomb 事件、Metrica 事件） | "供应商事件标注" |
| `provider_model` | 供应商模型输出（StatsBomb `statsbomb_xg`，SkillCorner `xthreat`、`xpass_completion`、`dangerous`） | "供应商模型值，非观测" |
| `provider_tracking_derived` | 供应商基于追踪自算的事件（SkillCorner 动态事件） | "供应商基于追踪推导" + 探测状态 |
| `project_derived` | 本项目按本规范公式从坐标或事件计算 | "本项目计算" + 公式版本 |

### 1.3 探测状态 `detection_status`

仅对 `provider_tracking_derived` 与基于追踪的 `project_derived` 适用。

| 情形 | 记录方式 |
| --- | --- |
| SkillCorner `player_possession`、`passing_option` 事件 | 字段 `fully_extrapolated` 有值（本地核实有值比例 100%），报告该指标所用事件中完全外推的比例 |
| SkillCorner `off_ball_run`、`on_ball_engagement` 事件 | **`fully_extrapolated` 整列为空（本地核实有值比例 0%）**，探测状态记为 `unknown`，不得视为已探测 |
| 基于连续追踪坐标的本项目计算 | 报告所用坐标中带探测标记的比例；来源无 `observed_mask` 时记为 `unknown` |
| 事件数据 | 不适用 |

---

## 2. 位置组判定

### 2.1 分组与映射表

沿用代码中已有的六组分类，不另立一套。本规范 v0.1 使用其中五组（排除门将）。

| 来源 | 映射表（`analytics/football_analytics/config.py`） | 映射依据字段 |
| --- | --- | --- |
| StatsBomb | `POSITION_GROUP_BY_NAME` | 阵容 `positions[].position` |
| SkillCorner | `SKILLCORNER_POSITION_GROUP_MAP` | `match.json` 中 `player_role.position_group` |
| Metrica | `METRICA_EPTS_POSITION_GROUP_MAP` | 仅 Sample Game 3 的 EPTS 元数据 `position_type` |

### 2.2 已核实的覆盖情况（2026-09-13，本地数据）

- **StatsBomb**：本地阵容中出现的 23 种位置名全部可映射。
- **SkillCorner**：`position_group = "Other"` 共 71 条，经核实为 **51 名未出场替补**（角色名 `Substitute`）与 **20 名门将**（角色名 `Goalkeeper`）。现有映射表按 `position_group` 查询，**门将永远匹配不到**。v0.1 排除门将，故暂不影响；但实现须按角色名识别门将并显式排除，而不是让其静默落入"未映射"。
- **Metrica**：Sample Game 1、2 无位置信息，球员位置组为 `unknown`，**不进入任何比较池**；只有 Sample Game 3 可分组。Metrica 球员名为匿名编号。

### 2.3 分段归属规则

- StatsBomb 阵容给出每段位置的起止时间与节次，一名球员一场可有多段。指标**按位置组分段计算**，只统计该球员在某组内的事件。
- 界面显示"本场在该位置组 {m} 分钟"。一名球员若在两个组各满足分钟门槛，则分别出现在两个比较池中，标注"分段"。
- SkillCorner 每场每人只有一个 `player_role`，**无法分段**，须在说明中注明"按供应商整场角色归组，未反映场内位置调整"。

---

## 3. 出场时间与比率

| 来源 | 分钟来源 | 可用的比率基准 |
| --- | --- | --- |
| StatsBomb | 阵容分段 `from` / `to`（节次内换算） | 每 90 分钟（整场时间基准） |
| SkillCorner | `playing_time.total.minutes_played`、`minutes_tip`（本队控球）、`minutes_otip`（对方控球） | 进攻类：每 30 分钟本队控球；防守类：每 30 分钟对方控球；或每 90 分钟 |
| Metrica | 追踪中该球员有坐标的时长 | 每 90 分钟（仅 Game 3 可分组） |

**规则**

1. 每个指标声明 `rate_basis`，取值 `per90_total`、`per30_tip`、`per30_otip` 之一。
2. **比较池内所有成员必须使用同一 `rate_basis`。**StatsBomb 的每 90 分钟与 SkillCorner 的每 30 分钟对方控球不得混排。
3. 位置组内出场不足门槛（默认 30 分钟，见第 11 节）时，只显示原始计数，比率与百分位记为 `insufficient_minutes`。

---

## 4. 比较池与百分位

### 4.1 比较池键

\[
\text{pool\_key}=(\text{数据来源},\ \text{来源版本},\ \text{赛事-赛季},\ \text{位置组},\ \text{rate\_basis},\ \text{目录版本})
\]

- **绝不跨数据来源。**StatsBomb 的"压迫"与 SkillCorner 的"施压接触"是不同构念，同名也不可比。
- v0.1 默认不跨赛事合池（是否允许同来源跨赛事的回退池，见第 11 节）。
- 入池条件：位置组内出场 ≥ 分钟门槛，且该指标 `value_status = ok`。

### 4.2 百分位定义

采用中位秩（并列取平均）：

\[
P=100\times\frac{\#\{v_j<v_i\}+\tfrac12\,\#\{v_j=v_i\}}{N}
\]

- 池内人数 \(N\) 不足门槛（默认 10）时记为 `insufficient_pool`，不计算百分位。
- 界面必须同时显示 \(N\)：“第 {P} 百分位（同池 {N} 人）”。

### 4.3 现有数据下的池规模（位置组内 ≥30 分钟的球员-场次，2026-09-13 核实）

| 来源 · 赛事 | 中后卫 | 边后卫 | 中场 | 边锋 | 前锋 |
| --- | ---: | ---: | ---: | ---: | ---: |
| SkillCorner 澳超 10 场 | 48 | 42 | 59 | 51 | 35 |
| StatsBomb 德甲 2023-24 | 26 | 22 | 33 | 14 | 13 |
| StatsBomb 欧洲杯 2024 | 14 | **8** | 16 | **0** | **8** |
| StatsBomb 世界杯 2022（1 场） | **4** | **4** | **6** | **7** | **3** |

**推论**：世界杯决赛单场的所有位置组都达不到默认门槛，**该场只能显示原始值与比率，不显示百分位**。这是正确行为，不是缺陷。

---

## 5. 样本量与区间

- 计数类指标：显示计数 n 与比率，n 低于指标声明的门槛记为 `insufficient_sample`。
- 比例类指标（成功率、被选中率等）：分母低于门槛（默认 10）记为 `insufficient_sample`；达到门槛时显示 Wilson 95% 区间，复用 `interaction_field/evaluation.py` 中的 `wilson_interval`。
- 所有区间只反映本场计数的抽样不确定性，**不覆盖**事件标注误差、供应商模型误差或球员在其他比赛中的表现。

---

## 6. 指标目录条目的必填字段

每个指标在目录中必须包含以下全部字段，缺一不得上线。

| 字段 | 说明 |
| --- | --- |
| `metric_id` | 稳定的蛇形命名，一经发布不改名 |
| `catalogue_version` | 目录版本；定义变化必须升版本 |
| `name_zh` / `name_en` | 显示名 |
| `position_groups` | 适用位置组列表 |
| `family` | `in_possession` / `out_of_possession` / `ball_progression` / `off_ball_movement` / `shooting` |
| `definition_zh` | 一句话白话定义 |
| `formula` | 显式公式或计数规则 |
| `include_rules` / `exclude_rules` | 计入与排除条件 |
| `required_capabilities` | 所需能力键 |
| `source_mappings` | 每个来源的**确切字段路径**；不支持时写原因 |
| `mapping_verified` | 每个来源的字段是否已在真实文件中核实（`yes` / `pending`）。`pending` 的来源不得上线 |
| `provenance_level` | 见 1.2 |
| `rate_basis` | 见第 3 节 |
| `min_minutes` / `min_sample` | 门槛 |
| `direction_semantics_zh` | **描述性方向**，例如"数值越高表示……次数越多"。**禁止**写"越好""越强" |
| `relevance_note_zh` | 该指标为何与此位置相关的描述，不含价值判断 |
| `known_limitations_zh` | 已知局限列表 |
| `display` | 格式、小数位 |

---

## 7. 指标目录 v0.1

**字段核实**：下表中 StatsBomb 与 SkillCorner 的字段均已于 2026-09-13 在本地真实文件中核实存在（StatsBomb：欧洲杯 2024 一场；SkillCorner：比赛 1953632）。Metrica 列暂全部标 `pending`。

**坐标约定**：StatsBomb 为 120 × 80，进攻方向朝 x 增大；对方禁区为 \(x\ge102,\ 18\le y\le62\)。

### 7.1 各组共用

| metric_id | 名称 | StatsBomb | SkillCorner | 来源等级 | 门槛 |
| --- | --- | --- | --- | --- | --- |
| `passes_attempted` | 传球次数 | `type = Pass` | 不支持：动态事件不含全部传球 | provider_event | 分钟 |
| `pass_completion_share` | 传球成功比例 | `Pass` 中无 `pass.outcome` 者 ÷ 全部 `Pass`（`outcome` 仅在失败时出现，核实 207 条） | 不支持 | provider_event | 分母 ≥ 10 |
| `passes_under_pressure_completion_share` | 受压传球成功比例 | 同上，限 `under_pressure = true`（核实 666 条事件带此标记） | 不支持 | provider_event | 分母 ≥ 10 |
| `progressive_passes` | 推进传球次数 | 成功 `Pass`，满足第 11 节待定的推进定义 | 不支持 | project_derived | 分钟 |

### 7.2 中后卫 `center_back`

| metric_id | 名称 | StatsBomb | SkillCorner | 来源等级 |
| --- | --- | --- | --- | --- |
| `clearances` | 解围次数 | `type = Clearance` | 不支持：动态事件不含解围 | provider_event |
| `aerial_clearances_won` | 头球解围成功次数 | `Clearance` 且 `clearance.aerial_won = true`（核实 14 条） | 不支持 | provider_event |
| `interceptions` | 拦截次数 | `type = Interception` | 不支持 | provider_event |
| `blocks` | 封堵次数 | `type = Block` | 不支持 | provider_event |
| `engagements_otip` | 施压接触次数 | 不适用（构念不同，见 4.1） | `on_ball_engagement` 计数，按子类型分列 | provider_tracking_derived，探测状态 `unknown` |
| `engagement_danger_reduced_share` | 施压后降低威胁比例 | 不支持 | `on_ball_engagement` 中 `stop_possession_danger` 或 `reduce_possession_danger` 为真的比例（核实两列有值比例 100%） | provider_tracking_derived，探测状态 `unknown` |

**不设复合"防守动作总数"**：解围、拦截、封堵分开显示，理由见第 0 节。

### 7.3 边后卫 `fullback`

| metric_id | 名称 | StatsBomb | SkillCorner | 来源等级 |
| --- | --- | --- | --- | --- |
| `crosses` | 传中次数 | `Pass` 且 `pass.cross = true`（核实 26 条） | 不支持 | provider_event |
| `progressive_carries` | 推进带球次数 | `type = Carry`，按 `carry.end_location`（核实 830 条）与第 11 节推进定义 | 不支持 | project_derived |
| `overlap_underlap_runs_tip` | 套边与内切跑动次数 | 不支持：360 快照中非执行者均为匿名 | `off_ball_run` 子类型 `overlap` + `underlap` | provider_tracking_derived，探测状态 `unknown` |
| `engagements_otip` | 施压接触次数 | 不适用 | 同 7.2 | provider_tracking_derived |

### 7.4 中场 `midfielder`

| metric_id | 名称 | StatsBomb | SkillCorner | 来源等级 |
| --- | --- | --- | --- | --- |
| `ball_recoveries` | 球权回收次数 | `Ball Recovery` 且非 `ball_recovery.recovery_failure`（核实失败 13 条） | 不支持 | provider_event |
| `pressures` | 压迫次数 | `type = Pressure`（核实 264 条） | 不适用（构念不同） | provider_event |
| `counterpress_actions` | 反抢动作次数 | 带 `counterpress = true` 的事件（核实 85 条） | 不适用 | provider_event |
| `passing_option_dangerous_share` | 作为传球选项时被判为危险的比例 | 不支持 | `passing_option` 中 `dangerous = true` 的比例 | provider_model，并报告 `fully_extrapolated` 比例 |
| `passing_option_received_share` | 作为传球选项时被选中并接到的比例 | 不支持 | `passing_option` 中 `received = true` 的比例 | provider_tracking_derived，并报告 `fully_extrapolated` 比例 |

### 7.5 边锋 `winger`

| metric_id | 名称 | StatsBomb | SkillCorner | 来源等级 |
| --- | --- | --- | --- | --- |
| `dribbles_completed_share` | 过人成功比例 | `Dribble` 中 `dribble.outcome = Complete` 的比例（核实 25 条） | 不支持 | provider_event |
| `progressive_carries` | 推进带球次数 | 同 7.3 | 不支持 | project_derived |
| `runs_behind_or_wide_tip` | 身后与拉边跑动次数 | 不支持 | `off_ball_run` 子类型 `behind` + `pulling_wide` + `run_ahead_of_the_ball` | provider_tracking_derived，探测状态 `unknown` |
| `runs_targeted_share` | 跑动被传球选中比例 | 不支持 | `off_ball_run` 中 `targeted = true` 的比例 | provider_tracking_derived，探测状态 `unknown` |
| `shots` / `xg_per_shot` | 射门次数 / 每脚射门 xG | `Shot`；`shot.statsbomb_xg` | 不支持 | provider_event / provider_model |

### 7.6 前锋 `forward`

| metric_id | 名称 | StatsBomb | SkillCorner | 来源等级 |
| --- | --- | --- | --- | --- |
| `shots` | 射门次数 | `type = Shot` | 不支持 | provider_event |
| `xg_total` / `xg_per_shot` | xG 合计 / 每脚射门 xG | `shot.statsbomb_xg`（核实 24 条） | 不支持 | provider_model |
| `box_touches` | 对方禁区内持球事件数 | 执行者事件 `location` 落在对方禁区 | 不支持 | project_derived |
| `runs_in_behind_tip` | 身后跑动次数 | 不支持 | `off_ball_run` 子类型 `behind` | provider_tracking_derived，探测状态 `unknown` |
| `runs_dangerous_share` | 跑动被判为危险的比例 | 不支持 | `off_ball_run` 中 `dangerous = true` 的比例 | provider_model，探测状态 `unknown` |

---

## 8. 显示规范

### 8.1 每个指标卡片的结构

```
{名称}                                    [来源等级标签] [状态标签]
原始值 {n}   比率 {rate} / {rate_basis 文字}
第 {P} 百分位（同池 {N} 人：{赛事-赛季} · {位置组}）
Wilson 95% 区间 [{lo}, {hi}]            （仅比例类）
▸ 怎么算的
    定义、公式、计入与排除、数据字段、为什么与该位置相关、已知局限、
    探测状态 / 外推比例、目录版本
```

### 8.2 用词与配色

| 允许 | 禁止（本层） |
| --- | --- |
| 次数、比例、百分位、同池、数值越高表示……越多 | 评分、得分、星级、优秀、好、差、强、弱、能力、重要性、排名第 X |

- 百分位条使用单一色相，**不用红绿表示好坏**。
- 不支持的指标以灰色显示并写明原因。

### 8.3 数据质量栏

画像顶部固定显示：数据来源与版本、数据模式（连续追踪 / 事件快照）、位置组判定依据、本场出场分钟、探测或外推比例、速度估计来源（如适用）。

---

## 9. 与第二层"可配置权重"的接口约束（不在 v0.1 实现）

1. 只能读取 `value_status = ok` 且 `pool_key` 相同的记录。
2. 权重由使用者设定；默认预设标注"示例预设，非数据推导"。
3. 展示每个因子的权重、标准化值与**对该分数的贡献**（权重 × 标准化值），标签写"对该分数的贡献"，不写"重要性"。
4. 必须附敏感性：替换为另一组合理权重时排名是否翻转。
5. 任一输入指标样本不足时整个分数不输出。

---

## 10. 验收断言（实现时必须以测试覆盖）

| # | 断言 |
| --- | --- |
| M1 | 界面上出现的每个指标，都能在目录中找到第 6 节全部必填字段 |
| M2 | 任何 `mapping_verified = pending` 的来源映射不产生数值 |
| M3 | 同一 `pool_key` 内所有成员的数据来源、赛事-赛季、位置组、`rate_basis`、目录版本完全相同 |
| M4 | 池内人数 < 门槛时不输出百分位 |
| M5 | `unsupported_by_source`、`insufficient_*`、`unknown` 永不渲染为 0 |
| M6 | `provider_model` 值必须带"供应商模型值，非观测"标注 |
| M7 | SkillCorner `off_ball_run`、`on_ball_engagement` 衍生指标的探测状态恒为 `unknown`，不得输出为已探测 |
| M8 | 事件快照数据中，只有事件执行者或经阵容链接的球员可被归属指标；360 匿名点永不归属到具名球员 |
| M9 | 真实数据中出现的每个位置名都能被映射或被显式排除（门将、未出场替补）；静默未映射计数必须为 0 |
| M10 | 比率只在位置组内出场 ≥ 分钟门槛时输出 |
| M11 | 交互模型系数不出现在任何球员指标记录中 |
| M12 | 第 8.2 节禁止词不出现在本层渲染文本中（文案检查） |
| M13 | 目录版本变化时，旧版本产出的记录不与新版本记录同池 |

---

## 11. 待决事项（冻结前必须定案）

| # | 事项 | 选项 | 建议默认 |
| --- | --- | --- | --- |
| D1 | 推进传球 / 推进带球的定义（**定案前 `progressive_passes`、`progressive_carries` 不产生数值**） | ① 终点到对方球门中心距离比起点减少 ≥ 25%；② 向前推进 ≥ 10 米且终点不在本方防守三区；③ 采用某一公开定义并注明出处 | 选一个并在 `formula` 中写死；业内定义不统一，界面须注明"本项目定义" |
| D2 | 比率的分钟门槛 | 30 / 45 分钟 | 30 分钟 |
| D3 | 百分位的最小池人数 | 10 / 15 / 20 | 10 |
| D4 | 是否允许同来源跨赛事的回退池 | 允许并显式标注 / 不允许 | v0.1 不允许；世界杯单场因此不显示百分位 |
| D5 | SkillCorner 是否以控球时间为主基准 | `per30_tip` / `per30_otip` 为主 / 统一 `per90_total` | 以控球时间为主，更贴合位置职责；但与 StatsBomb 永不同池 |
| D6 | 边翼卫的归组 | 现表归边后卫 / 按阵型动态归组 | 沿用现表，说明中注明三中卫体系下的翼卫行为接近边锋 |
| D7 | 门将 | v0.1 排除 / 补充基础事件计数 | 排除 |

---

## 12. 版本记录

| 版本 | 日期 | 内容 |
| --- | --- | --- |
| v0.1 草案 | 2026-09-13 | 初稿；字段已对本地真实文件核实；第 11 节待决 |
