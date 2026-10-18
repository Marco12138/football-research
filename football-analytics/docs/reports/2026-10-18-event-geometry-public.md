# 事件与局部几何：评估及公开发布验收

## 〇、本次摘要
完成固定版本数据清点、接球后下一明确动作的配对整场留出、真实快照与反例展示；不改变任何旧轨迹模型、冻结结果或个人意见。

## 一、数学与判据
新增四类多项逻辑回归，E为事件输入、Q为可见性、G为局部几何：
\[
p_k(X)=\frac{e^{b_k+\beta_k^TX}}{\sum_je^{b_j+\beta_j^TX}},\quad
\Delta L=\frac1M\sum_m(L_{E,m}-L_{E+Q+G,m}).
\]
主评价为同一批留出行的等比赛log-loss，不是RMSE、因果效应或球商。L2的C只在训练比赛内选择，三臂同样缩放与匹配。几何相关性不作为因果系数解释。完整定义及可识别性边界见[方法说明](../event-geometry-bridge.md)。

事前冻结支持条件为比赛配对95%描述区间下限>0、至少2/3留出比赛正向、时间外推同向。冻结顺序：2bc0acd原协议，9c92239数据审计追加，0936b2e配对样本与实现，118127c结果及网页。

## 二、数据
StatsBomb固定版本34场137765事件：31场有效，共17717个共同接球起点。3895158/3895266/3895309同版本UUID完全失配，隔离且保留失败清单，没有换版本猜配。训练频率与三拟合臂的评分行hash完全一致。

整场留一以比赛为单位；时间检查沿原34场前22/后12切分，实际21场训练、10场测试。时间特征只取起点及已结束历史；未来只作标签。Metrica3场/SkillCorner10场有输入，但只复用版本化历史审计并核对源哈希，不混供应商或声称已完成同任务验证。IMPECT无完整位置，本轮不能填入几何。

## 三、修改文件与接口
|文件:行|变更|
|---|---|
|analytics/football_analytics/event_geometry.py:12|新run、集中规则、当前快照特征、完整审计与抽样|
|analytics/football_analytics/event_geometry_fit.py:11|训练折缩放/选参、31折留一及时间检查|
|scripts/download_event_geometry.py:1|固定官方版本、缓存及Git blob验证|
|scripts/build_event_geometry.py:85|审计→样本冻结→训练→派生报告、16例证据|
|backend/app/api/event_geometry.py:20|哈希校验的只读摘要、起点、揭晓、白名单下载|
|backend/app/api/team_style.py:23|挂载新增子路由，旧接口保持|
|frontend/templates/team_style.html:39|既有研究页加入结果与案例区|
|frontend/static/js/event-geometry.js:1|概率对照、真实快照切换、显式揭晓、当前事件与缺口|
|frontend/static/css/event-geometry.css:1|桌面/手机约束尺寸与可滚动结果表|
|pyproject.toml:25|可选bridge研究依赖，不增加公网训练|
|scripts/prepare_event_geometry_release.py:32|基于上一验证构建的白名单发布|
|tests/test_event_geometry.py:1|因果、标签、去重、缺失与训练缩放测试|
|tests/test_event_geometry_api.py:27|16例、配对hash、整场隔离、时间分界与只读检查|
|tests/event_geometry_browser.cjs:7|桌面/手机全部案例、回放、揭晓、下载、无溢出|

路由前缀/api/football/research/team-style/bridge；子路径为空、/cases/{event_id}、/cases/{event_id}/reveal、/files/{filename}。新增class_order显式规定概率顺序。旧API和意见存储未改；新接口不接受写入。

## 四、实际结果与验收
|StatsBomb留出划分|仅事件log-loss|E+Q+G log-loss|配对差|正向比赛|
|---|---:|---:|---:|---:|
|31场整场留一|1.041574|0.979619|0.061955|31/31|
|后10场时间留出|1.046993|0.988321|0.058671|10/10|

整场留出主差95%比赛重采样描述区间[0.056852,0.067373]；相对E+Q仍有0.057849差。满足本轮探索支持条件，不升级旧发布门槛。

失败没有隐藏：射门/过人召回只有2.60%，无目标记录召回15.73%（合并留出行描述），宏F1仅0.358。保留8个训练前抽样、4个改善极端例、4个恶化极端例；不能以这16例估计普遍有效率。

实际执行：
- scripts/download_event_geometry.py；scripts/build_event_geometry.py audit；样本冻结提交后scripts/build_event_geometry.py train。
- 本地完整pytest：设置NODE_BINARY、PATH及隔离bridge依赖后，**510 passed，0 skipped**。此前Node未入PATH的6个跳过均已补跑。
- 隔离发布库完整pytest：**457 passed，0 skipped**；它保留已发布范围，不混入父工作区其他未发布研究。
- event_geometry_browser.cjs：本地、受保护待发布构建、正式域名均验证1440×1000/390×844，每个视口全部16例，2种划分、CSV、起点隐藏、逐事件及循环播放；无页面错误、写请求或横向页面溢出，canvas非空。
- league_events_browser.cjs：本地及待发布构建验证8项特征、18队、4种情境、旧正反例和下载，控制台无错误。
- decision_game_browser.cjs：待发布构建桌面/手机各5轮，未来揭晓边界、导出、重置、二维fallback均通过；发送私人记录0条。

发布：
- GitHub私有仓库Marco12138/football-research，功能提交118127c已推送main；本文件为后续验收记录，不改功能。
- Vercel项目football-research，team marco12138s-projects；测试通过再promote同一生产构建dpl_9U8UkbHTaE9R6q6SBKzsxeTgeTZ3，Ready，FastAPI函数55.2MB。
- [正式入口](https://football-research-neon.vercel.app/research/team-style?lang=zh-CN#eg-experiment)；[本地隔离入口](http://127.0.0.1:8035/research/team-style?lang=zh-CN#eg-experiment)，不影响8012/8021。
- 无登录公网API为200，内容与待发布测试一致；8个本轮运行代码路径哈希与Git功能提交一致。
- 最近15分钟CLI error级日志查询未返回记录；不等于长期监控或零故障保证。首次浏览器预发布验收被Vercel访问保护阻挡，使用现有授权取得短期cookie后完整重测；未关闭保护。
- 白名单不含原始下载、训练行、公网私人记录或数据库。派生训练行及完整实验结果只同步私有GitHub，网页发布有限案例与汇总。

## 五、本次没有做什么
没有新增训练数据源，没有使用九场保留数据，没有修改强运动学或Phase 2，没有推断匿名球员连续轨迹。没有把事件模型与几何模型的一致当作独立证据，也没有据此声称原动力学已成立。没有对少数类补权重/调整标签以追求好看结果。网页揭晓是回顾界面，不是防作弊安全系统。

## 六、下一步
优先复核射门/过人少数类与无目标动作的错误，确认标签覆盖；新任务另行冻结。随后用未参与任务设计的同口径比赛验证，团队画像只能由开赛前历史生成；Metrica/SkillCorner需独立口径，不能机械拼接。
