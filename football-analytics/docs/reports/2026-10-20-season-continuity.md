# 连续三季基础记录：开发与验收

## 〇、本轮摘要

将勒沃库森2023/24、2024/25、2025/26各34场赛程与明确全场比分接入同来源时间轴，保留旧精细研究；射门、控球等逐场字段仍未获得许可与覆盖确认，不能称完整战术数据已补齐。

## 一、数学与研究口径

本次无预测模型变更，无参数拟合、训练或留出性能结论。新增六项描述性结果指标，不是独有打法或进攻效率指标。

令本队单场进球、失球为 \(GF_i,GA_i\)，则

\[
GD_i=GF_i-GA_i,\quad P_i=3\mathbf1(GF_i>GA_i)+\mathbf1(GF_i=GA_i).
\]

\[
\bar z=\frac{1}{n_{valid}}\sum_{i\in valid}z_i,\quad
Win\%=\frac{100}{n_{valid}}\sum_i\mathbf1(GF_i>GA_i),\quad
CS\%=\frac{100}{n_{valid}}\sum_i\mathbf1(GA_i=0).
\]

固定窗口 \(R_i=\frac15\sum_{j=i-4}^iz_j\)。只有同一赛季连续5个赛程记录全部有效时计算，缺失不得跳过以凑5场。另设 \(H_i=last_5\{j:season_j=season_i,date_j<date_i\}\)，此前线为 \(\frac15\sum_{j\in H_i}z_j\)，同日结果排除。图中横轴按比赛次序等距，不是连续日历时长。

此前日期约束防止使用未来赛果，但原始发布时间和修订时间未知，因此不证明历史实时可得。没有因新增图表而通过旧研究门槛。协议为追加式描述性规范，因目录及部分汇总已被查看，不追认成确认性预注册。

## 二、数据

固定OpenFootball提交 `e6744429ee395bc86f247348c6184bb08d4eb361`，README和许可证HTTP200及SHA256已保存，CC0-1.0。复用已有原始缓存，不复制多份。处理顺序2024/25、2025/26、2023/24，展示顺序按年代。

|赛季|本队明确全场比分|胜/平/负|进球/失球|比赛积分|全联赛明确比分|
|---|---|---|---|---|---|
|2023/24|34/34|28/6/0|89/24|90|306/306|
|2024/25|34/34|19/12/3|72/43|69|306/306|
|2025/26|34/34|17/8/9|68/47|59|294/306|

均为原始结果的全季描述，没有训练集/测试集划分或显著性声明。联赛各有306个不同主客对阵、18队、各34场。2025/26另外12场的 `score:[0,0]` 语义未经证实，不能直接补成终场0:0；不涉及本队。本季联赛参照留空，不计算不完整排名。前两季其余17队等权均值仅为未经实力/情境校正的结果参照，不取代旧IMPECT同档对照。

全部102场保留，包括所有失败和零进球场次。射门、被射门、射正、控球、传球成功率、传中、xG、压迫和夺回等字段均为null，覆盖0/34。官方年度汇总没有分摊到每场。

德甲法律声明直接请求HTTP403已保留，网页检索读到2.2节限制自动化使用，不绕过该限制收集统计。football-data.org文档提供统计附加包，但历史逐场覆盖和账户授权未取得，不等于可立即使用。没有购买、注册或联系供应商。公开只包含派生结果与许可回执，不含缓存原件或个人评价。

## 三、架构变更

|文件|职责|
|---|---|
|`analytics/football_analytics/season_continuity.py:22`|全场比分严格解析与歧义保留|
|`analytics/football_analytics/season_continuity.py:88`|同季滚动窗口与严格此前历史|
|`scripts/build_season_continuity.py:80`|拒绝覆盖的新批次、许可/输入哈希、旧结果校验|
|`backend/app/api/team_style.py:37`|只读、内容校验与压缩CSV回退|
|`frontend/templates/team_style.html:12`|复用球队画像页加入独立结果区|
|`frontend/static/js/season-continuity.js:1`|双语时间轴、六指标、公式、字段覆盖及旧片段跳转|
|`frontend/static/css/season-continuity.css:1`|桌面与手机布局|
|`tests/test_season_continuity.py:1`|因果历史、失败保留、比分和下载测试|
|`tests/season_continuity_browser.cjs:1`|四种屏幕/语言组合验收，无写入请求|
|`scripts/prepare_season_continuity_release.py:1`|经验证基础构建上白名单叠加，不复制脏工作区|

新增 `GET /api/football/research/team-style/continuity` 与 `.../continuity/files/{filename}`。不修改旧接口字段。数据置于 `outputs/team_style/20261020-season-continuity-v1/`，包括102场底表、918场联赛覆盖表、字段缺口、12条失败记录、34条核实旧链接、双语报告、协议和哈希。

2023/24通过日期、主客队显式别名、比分逐场核对，34/34链接至旧StatsBomb事件列表。链接不是供应商指标合并；之后两季无事件坐标，明确不提供虚假动画。没有建立新数据库或复制旧评价。

## 四、验收与实际命令

验收规则是许可和逐场覆盖、空值不填造、严格日期、旧结果哈希保持以及前端可用性，不设定新风格效应门槛。

```sh
python scripts/build_season_continuity.py --evidence-only
python scripts/build_season_continuity.py
PYTHONPATH=analytics:/private/tmp/fia-event-geometry-deps NODE_BINARY=<available-node> python -m pytest tests -o addopts='' -q -rs
FOOTBALL_ANALYTICS_PORT=8044 FOOTBALL_ANALYTICS_VAR_DIR=<isolated-test-dir> python main.py
TEST_BASE_URL=http://127.0.0.1:8044 node tests/season_continuity_browser.cjs
TEST_BASE_URL=http://127.0.0.1:8044 node tests/cross_season_browser.cjs
```

本地完整628项测试通过，包括新增18项，无跳过。中英文×1440/390像素四组合：102场、3季、6指标、6下载、前后/滑块选择、图像像素非空、旧列表跳转、语言切换均通过；无整页横向溢出、无控制台错误、0写入请求。检查实际截图后修正了继承样式导致的过大复选框和旧列表尚未展开的问题。8044使用独立临时数据库，不干扰8012/8021。隔离发布构建和正式网站验收另记追加发布回执，不预写部署成功。

## 五、本次没有做什么

- 未补齐逐场射门/控球/传球，因此不能声称三季完整基础统计或打法追踪已完成。
- 未取得第二个完整同口径事件赛季；旧跨季独有风格验证仍阻断。
- 未用不同供应商的年度总数混合构造逐场指标，未计算射门转化率或xG效率。
- 未拟合预测、未更新默认模型、未用未来比分构造此前线；不声称可在历史开赛前实时复现。
- 未把12条未知比分当0:0，未生成2025/26完整联赛排名。
- 未改写旧精细结果、反例、区间、协议或私人意见。结果覆盖不是测量准确性的独立保证。

## 六、下一步

优先向有许可的供应商核实三季逐场射门、控球和传球的字段矩阵与衍生公开权限，先拿样本再承诺覆盖。新数据通过逐场对齐与定义核对后，再建单独批次；保留本次结果层及原始空值，不能静默升级为“战术风格已验证”。
