# 赛程情境与逐特征案例 v2

追加批次 `20261018-leverkusen-context-v2`，协议提交 `ebc2ef7` 先于完整统计计算。
原v1/v1a数据、默认微观模型和人工评价都不改动。本轮是探索性描述，没有训练/测试准确率或新通过门槛。

## 数据与边界

StatsBomb固定提交 `4b73468fc5b0f1950f9f66fada70ad3a4f9327cb` 的德甲名单只有勒沃库森34场。对手各两场不能冒充其全季风格。
Football-Data.co.uk的2023/24德甲提供306场、18队的比赛射门、射正和比分。仅在它内部比较四项比赛统计，不用赔率。
按日期、显式队名映射、主客队连接，34场比分全部一致。勒沃库森射门数仅14场一致，因此不混合来源。不同供应商可能有不同记数口径，本轮没有推定谁正确。

官方下载：[德国数据索引](https://football-data.co.uk/germanym.php)、[赛季CSV](https://football-data.co.uk/mmz4281/2324/D1.csv)、[字段说明](https://football-data.co.uk/notes.txt)、[StatsBomb Open Data](https://github.com/statsbomb/open-data)。
遵守来源引用要求；公开发布派生统计、代码、源哈希和事件切片，原始下载缓存不重复提交。

## 数学定义

对手j在日期d之前的积分P、场次N给出收缩赛前积分率：

\[s_{j,d}=(P_{j,<d}+4\times1.5)/(N_{j,<d}+4).\]

只使用严格更早日期；同日比赛互不影响。N<5记为unknown，其余s<1.1为lower，1.1≤s<1.8为middle，s≥1.8为higher。它是预先指定的代理与先验，不是已校准的真实能力。

每项率是总数比而不是逐场百分比平均：

\[R=c\frac{\sum_m n_m}{\sum_m d_m}.\]

联赛四项：(n,d,c)分别为(射门,场次,1)、(被射门,场次,1)、(射正,射门,100)、(球队进球,射门,100)。最后一项包含来源中的全部球队进球，可能包括对手乌龙球，不能读成逐射门成功概率。

共同支持单元C要求双方至少两场有正分母，固定参考权重w后：

\[R_T^{std}=\sum_{k\in C}\frac{w_k}{\sum_{c\in C}w_c}\frac{c\sum_m n_{Tm,k}}{\sum_m d_{Tm,k}},\quad
\mathrm{coverage}=\frac{\sum_{k\in C}w_k}{\sum_k w_k}.\]

联赛按主客场×对手强度分层；参考暴露仅取2024-02-23之前非勒沃库森队侧数据。每队与其余17队比较，但支持单元可能不同，不排“校正后联赛名次”。整场重采样306个比赛ID时，两队记录共同进出。只有勒沃库森对照计算1000次区间，其他球队为点估计。

事件层按事件前比分×赛前对手强度分层，仍为本队前22场与后12场的描述性比较。回合率统一将分子和分母归属回合首个持球事件的比分，新增cohort-v2而不替换旧口径。参考权重只来自前22场，差值为后减前。两个时间段各按整场独立重采样1000次，seed=20261019。

部分重采样不含某个共同单元，不能把其率填零。保留全部1000次中的不可计算次数；百分位区间只针对有效抽样，必须与有效数量、共同支持覆盖一起解释，不等于无条件置信保证。12项没有多重检验确认性主张。

## 片段与未来信息

每项指标×前/后阶段×A/B类各两例，固定时间顺序跨比赛选取，同格每场最多一例。0.1xG只作展示分组，不是验证过的质量阈值。A/B不等于好/坏；防守被射门A类是防守不利结果。完整规则见冻结协议，全部候选数和不足保留。

单动作只显示同半场前后4秒的原事件；回合显示完整事件链。坐标是StatsBomb120×80单位，不冒充真实米。对手坐标旋转180度，使勒沃库森朝右；仅为展示。粗线/圈标识本指标相关事件，淡线是已发生的独立动作，之间不连线、不补球、不跟踪匿名队员。播放按原始小数秒间隔，暂停时不推断中间运动。

病例来源、比赛、具体event_id、焦点事件和分组依据都可下载。案例按事后结果分层是回顾展示，不可作为赛前预测输入，也不证明某次压力导致抢回球权。

## 文件、接口与复现

原始缓存准备（只下载一次，已有文件先核对哈希）：

```bash
mkdir -p data/downloads/team_context
curl -fL https://football-data.co.uk/mmz4281/2324/D1.csv -o data/downloads/team_context/D1-2324.csv
curl -fL https://football-data.co.uk/notes.txt -o data/downloads/team_context/notes.txt
python scripts/build_team_context.py --run-id <new-run-id>
python -m pytest tests/ -o addopts='' -q -rs
FOOTBALL_ANALYTICS_PORT=8032 FOOTBALL_ANALYTICS_VAR_DIR=<isolated-directory> python main.py
TEST_BASE_URL=http://127.0.0.1:8032 node tests/team_context_browser.cjs
```

构建依赖冻结v1a的34份matches包及其manifest。拒绝覆盖已有run_id；对新的外部源必须先比对源哈希，不保证已更新CSV与冻结结果一致。

新API均只读，既有API字段不变：
- `GET /api/football/research/team-style/context`：两层比较、强度、覆盖、案例。
- `GET /api/football/research/team-style/context/cases/{case_id}`：冻结案例的原始事件切片。
- `GET /api/football/research/team-style/context/files/{filename}`：七份派生CSV、协议、报告、哈希。

响应基于内容ETag；文件哈希不符返回409，不继续显示旧缓存。缺来源首次联网失败返回503。公开构建无损压缩CSV，下载解压并对原始字节哈希验证。没有个人练习数据读取或写入接口。

## 当前结论

Football-Data赛季描述：标准化射门17.97对13.34、被射门8.58对13.93，射正比例41.01%对36.29%，每百射门进球15.02对11.74。它们是同来源、赛程层面对照，尚不能排除比分或其他比赛状态差异。

StatsBomb前后分层：高位压力变化从+6.67到+4.71个百分点；每百回合射门变化从+2.65到+0.50。12项区间全部跨零，覆盖65.8%–72.8%，有效795/1000抽样。不能断言这些变化全由赛程造成，也不能断言它们是确定的球队独有打法。需要其他球队全季同口径事件数据才能回答“独特性”；当前只收窄解释范围。

没有连续跑动、官方控球时长、阵型流动性、球商分数、反事实因果或教练真实复核。所有负面与不足结果原样展示。
