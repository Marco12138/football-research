# 勒沃库森球队画像：开发与验收

## 〇、本次摘要

新增34场事件数据球队画像，把打法频率与攻防结果分开，每个研究主题同时提供正例、反例和原事件回放，不改变既有微观模型。

## 一、数学模型变更

不新增拟合模型。所有率定义为 \(R=c\sum_m a_m/\sum_m b_m\)，分母为零时缺失；每场赛前参考 \(R_{<j}=c\sum_{m<j}a_m/\sum_{m<j}b_m\)。因此未来比赛不能改变此前参考。

风格包括向前传球、传递长度、边路三区进入、压力位置及频率。结果包括 \(100N_{shot}/N_{poss}\)、\(100\sum xG/N_{poss}\)、\(\sum xG/N_{shot,xG}\)、传球成功率，以及分母换为对手回合的被射门/被创造xG。没有综合权重、系数共线性或模型通过阈值；完整定义见`docs/team-style-v1.md`。

## 二、数据

- 来源：StatsBomb Open Data，固定提交`4b73468fc5b0f1950f9f66fada70ad3a4f9327cb`，2023/24德甲勒沃库森34场。
- 137,765条双队事件，2,797个本队持球回合，1,627条高位压力窗口；34/34比分与元数据一致，射门xG缺失0。
- 按时间前22场描述、后12场留出，后段始于2024-02-23。所有结果仍为探索性历史数据，没有新训练/预测准确率。
- 长回合阈值仅由前22场确定；事件前比分/人数在当前事件输出后才更新。完整原始JSON哈希、协议及代码哈希留档。
- v1先完成十指标；检查交付范围后追加v1a防守效率协议、保留v1，不用新值改门槛。原十指标与正反例清单逐项完全一致。

## 三、架构

下列路径相对`football-analytics/`；新增模块不重构旧分析、小游戏或评价功能。

|文件与行号|变更|
|---|---|
|`analytics/football_analytics/team_style.py:21`|集中配置、12项定义、事件前情境、回合及压力窗口、时间留出与正反例|
|`scripts/build_team_style.py:67`|先冻结协议/代码哈希，再构建追加批次；拒绝覆盖|
|`backend/app/api/team_style.py:31`|只读摘要、分页片段、原事件、CSV；双层哈希与缓存|
|`backend/app/main.py:259`|新增研究页面路由|
|`frontend/templates/team_style.html:5`|风格/效率、情境、34场趋势、反例、原事件回放、留出表|
|`frontend/static/js/team-style.js:1`|API读取、事件时间轴、筛选、分页与导出|
|`frontend/static/css/team-style.css:1`|桌面/移动排版|
|`frontend/templates/home.html:36`、`frontend/templates/marking_research.html:14`|旧入口增加链接|
|`scripts/prepare_team_style_release.py:26`|白名单隔离构建、公开文件哈希、无损CSV传输副本|
|`tests/test_team_style.py:1`、`tests/team_style_browser.cjs:1`、`tests/verify_team_style_public.py:1`|公式/因果/版本回归、真实浏览器、全34场公网上下文核对|
|`vercel.json:1`、`.vercelignore:34`、父目录`.vercelignore:29`|仅发布所需文件，冻结证据仍完整保留在GitHub|
|`README.md:3`、`docs/team-style-v1.md:1`|使用方式、数学定义与限制|
|`docs/preregistration/2026-10-18-leverkusen-style-v1.md:1`、`docs/preregistration/2026-10-18-leverkusen-style-v1a-addendum.md:1`|原协议与追加防守效率协议|

API返回34场摘要、分页片段、单片段事件及白名单下载。按内容ETag和文件哈希校验；不读取R2/D1私人记录。浏览器不接收整场原始JSON；云端某场首次加载从固定官方提交读取源文件，验证原始字节和重建语义两层哈希后缓存，失败返回503。CSV无损压缩发布、解压校验后下载。原始下载缓存不发布。

## 四、目的、协议与结果

原协议在完整计算前写入，防守补充为追加协议。预先固定22/12划分、指标定义、反例轮转和整场重采样2000次，seed=20261018。无显著性/效果门槛；后段不是测试模型是否通过。

|StatsBomb指标|前22场描述|后12场历史留出|
|---|---:|---:|
|高位Pressure占比|31.75%|38.41%|
|边路占三区进入比例|78.30%|83.06%|
|每100本队回合射门|21.35|24.04|
|平均每次有xG射门的xG|0.116|0.118|
|每100对手回合被射门|11.16|12.32|
|每100对手回合被创造xG|1.066|1.156|

不能只报道进攻产出上升：防守结果两项也上升，差值区间包含零，不能声称防守效率改善。未校正对手，12项全保留，区间不是因果证明。

执行命令：
```bash
python scripts/build_team_style.py --run-id 20261018-leverkusen-style-v1
python scripts/build_team_style.py --run-id 20261018-leverkusen-style-v1a
NODE_BINARY=<local-node> MPLCONFIGDIR=/private/tmp/fia-team-style-mpl python -m pytest tests/ -o addopts='' -q -rs
FOOTBALL_ANALYTICS_PORT=8030 FOOTBALL_ANALYTICS_VAR_DIR=<isolated-qa-dir> python main.py
node tests/team_style_browser.cjs
python tests/verify_team_style_public.py https://football-research-neon.vercel.app
TEST_BASE_URL=https://football-research-neon.vercel.app node tests/team_style_browser.cjs
TEST_BASE_URL=https://football-research-neon.vercel.app TEST_PUBLIC_READ_ONLY=1 node tests/decision_game_browser.cjs
```

测试与部署的最终数量见下方验收追加记录。桌面1440×1000、手机390×844通过34场/12指标/48个展示位置检查；三个主题的反例跳转、播放/暂停、逐事件、分页、下载与非空画布均通过，控制台错误0、页面横向溢出0、写入请求0。首次发布配置261字符超限被测试发现并修复。Vercel自动构建曾超出225MB上限，先保持已验证的手工隔离发布在线，再修复Git路径排除并压缩云端CSV副本；失败构建未替换正式页面。

## 五、本次没有做什么

没有预测训练、比赛胜负/球商评分、因果打法效应、同联赛球队强度参照或连续跑动/阵型流动性。没有官方控球时长，不把事件回合数冒充控球率。未做导师真实评价。选例为结果分层的回顾展示，不估计预测准确率；48个展示位置实际为37个不同片段，片段也不等于独立比赛。私人练习记录、数据库、测试意见和浏览器凭据不发布。云端片段首次加载依赖固定官方源可用性，服务端失败有明确提示，不能保证任何网络下都可首次打开。

## 六、下一步与发布

先复核事件口径和正反例，再决定是否加入对手校正及同队多赛季对照，不自动把本轮描述升级为确认性结论。

本地预览：`http://127.0.0.1:8030/research/team-style?lang=zh-CN`，使用隔离QA数据库，不影响8012/8021。

公开入口：[勒沃库森球队打法画像](https://football-research-neon.vercel.app/research/team-style?lang=zh-CN)。GitHub仓库`Marco12138/football-research`保持private；用户有权访问的源码与冻结结果已同步，不公开私人记录。

### 验收追加记录

- 最新本地完整测试：464通过、0失败、0跳过；隔离GitHub发布树411通过。两者范围不同，后者不包含工作区尚未发布的其他研究测试，不能将其差值解释为跳过。
- 首个功能提交：`f2eca93`；Git路径排除修复：`65d066e`。
- 首个已验证并提升到正式域名的部署：`dpl_2y7qXtsA2tABnTGw2sxxAnUv15bF`。
- 正式域名逐一检查34场，分页累计4424条索引与本地冻结产物完全一致；48个展示位置的37个不同事件片段逐字段一致；内容ETag重请求返回304。
- 旧小游戏在同一发布构建桌面/移动各完成5轮（4轮可评分）；导出、重置、未来信息屏障和WebGL降级通过，私人练习载荷发送为0。
- 云端无损CSV发布修复提交：`9dd7d58`。GitHub自动构建`dpl_HGAL1zQKAjdpxaUHjvna8BvyJQXt`为Ready，正式域名已指向该构建；不再依赖手工发布才能构建成功。
- 在该自动构建上重新完成34场全部索引、37个不同片段和6份CSV下载逐字节核对。桌面/手机各显示12指标、34场、48展示位置，画布非空，页面无横向溢出，控制台错误0、写入请求0。再次完成原小游戏桌面/手机、导出、重置、未来信息屏障及WebGL降级检查，私人载荷发送0。
- 公开验收JSON保存在`docs/verification/20261018-team-style/`，只含公共地址、计数、通过状态及读取时长，不含凭据或个人练习内容。调用首次冷缓存仍可能因官方源网络失败返回明确503；本次正常访问不等于永久可用性保证。
