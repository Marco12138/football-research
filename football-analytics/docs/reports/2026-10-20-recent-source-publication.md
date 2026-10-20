# 近四季来源准入审计：发布与验收回执

## 〇、本次摘要

2026-10-20完成来源审计、中英文页面、测试、隔离构建、正式域名验收及代码推送；未取得第二个合格完整事件赛季或可准入外部评级，跨季验证保持阻断。

- 正式入口：[第二个完整联赛赛季：还缺什么？](https://football-research-neon.vercel.app/research/team-style?lang=zh-CN#sr-sources)
- 代码提交：[c233fc4](https://github.com/Marco12138/football-research/commit/c233fc4bf382ad09eec055ab1e1735267f7ae556)
- 批次：`20261020-recent-source-readiness-v1`。
- 部署：`dpl_8x1xmUkBxZ5AfKp5697ee3BvXhRr`；正式版本接口返回`git_commit=c233fc4bf382`。
- 本回执是后续文档提交，不替代已测试的运行时代码版本。

## 一、数学与研究口径

本次无预测模型变更。赛程检查为\(|M|=306, |T|=18, n_t=34\)，另检查306个不同的主客有向对阵；赛程通过不等于事件文件、授权与定义通过。

赛前评级要求\(t_{input}\le t_{available}<t_{kickoff}\)，时区缺失、未知发布时间或事后修订口径不明均不准入。未使用新赛季表现选择指标、筛场或阈值。

来源准入规则是审计后登记；统计验证仍为`draft_blocked`，不把草案冒充冻结生效协议。148个旧team_style文件的哈希保持不变；发布包另核对949个既有数据、图表和静态成果不变，两组数量不可相加。

## 二、数据与结果

范围为2022/23、2023/24、2024/25、2025/26四个最近完整赛季；2022/23开季略早于滚动四年边界，未截断赛季。保留2015/16历史对照，但不纳入当前准入范围；2026/27未完赛，不计作完整赛季。

|结果|数量与状态|
|---|---|
|已有完整联赛事件基线|IMPECT 2023/24，306场、18队、V3|
|新增准入完整事件赛季|0|
|准入外部赛前评级|0|
|已核查来源类别|9|
|保留的来源失败或异常记录|5|
|新拟合或跨季效果检验|0|

最具体的新线索是IMPECT官方SDK中的2022/23、iteration 518，但客户数据权限、306场事件覆盖与V3/V5定义匹配尚未确认。StatsBomb近期公开德甲仍是勒沃库森34场；DFL/Sportec开放集只含两场德甲。两者均不能补成第二个同口径完整联赛赛季。

SPI官方停止更新日期为2023-06-13，不能覆盖2023/24基线，原CSV地址实际跳转HTML；ClubElo访问与权利、时间语义未核实。网络错误不等于证明数据不存在。完整来源地址、许可证依据、提交哈希与失败回执见本批次报告及`source_receipts.json`。

## 三、文件与接口

|文件定位|新增或修改|
|---|---|
|`analytics/football_analytics/source_readiness.py:13`|完整性门、严格赛前时间门与准入判断|
|`scripts/audit_recent_sources.py:24`|官方来源与有界网络回执|
|`scripts/build_source_readiness.py:40`|离线哈希核查、独立批次与中英文审计报告|
|`backend/app/api/team_style.py:36`|只读审计接口、允许清单下载与压缩CSV回退|
|`frontend/templates/team_style.html:11`|现有画像页内新增审计区|
|`frontend/static/js/source-readiness.js:1`|中英文完整内容、展开依据、对应语言下载|
|`frontend/static/css/source-readiness.css:1`|桌面与手机排版|
|`tests/test_source_readiness.py:1`|数据门、时间门、哈希、缓存、下载和旧成果回归|
|`tests/source_readiness_browser.cjs:1`|只读浏览器与下载验收|
|`scripts/prepare_source_readiness_release.py:1`|白名单隔离发布包|

新增GET `/api/football/research/team-style/source-readiness`及其`/files/{filename}`下载接口；不改变已有API结构。原始供应商响应、本地意见、数据库和凭据不发布。

## 四、测试与正式验收

|检查|实际结果|
|---|---|
|当前工作区完整tests|610 passed，0 skipped|
|隔离Git发布仓库完整tests|557 passed，0 skipped|
|待发布构建|1440/390像素、中英文四组合通过|
|正式域名匿名检查|四组合通过；9来源、6下载、实时语言切换及20个旧指标正常|
|正式域名旧历史入口回归|四组合通过；12指标、48案例按钮、7下载；每组合回放两个年代案例并检查画布非空|
|实际图片检查|中文桌面概览、英文手机概览/展开页，无文字重叠或页面溢出|
|公网内容一致性|中英文报告及5项表格/协议/回执共7文件均HTTP200，SHA256与冻结清单一致|
|缓存|同内容ETag请求返回304|
|浏览器错误与写入|各组合无控制台错误；0写入请求|
|服务日志|本部署最近1小时error过滤查询未返回日志；不代表长期无错误|

610与557是不同工作树内的重叠测试集，不相加。原工作区含用户未提交修改，未做pull/reset/stash；仅白名单增量复制至隔离发布仓库，再非强制推送。旧本地修改保留。

主要执行命令：

```sh
python scripts/audit_recent_sources.py
python scripts/audit_recent_sources.py --complete-catalog
python scripts/build_source_readiness.py
PYTHONPATH=analytics:/private/tmp/fia-event-geometry-deps NODE_BINARY=<available-node> python -m pytest tests -o addopts='' -q -rs
TEST_BASE_URL=https://football-research-neon.vercel.app node tests/source_readiness_browser.cjs
TEST_BASE_URL=https://football-research-neon.vercel.app node tests/cross_season_browser.cjs
vercel promote https://football-research-7v9enh267-marco12138s-projects.vercel.app --scope marco12138s-projects --yes
git push origin HEAD:main
```

发布使用production目标的`--skip-domain`待验构建，四组合验收后提升同一个部署，没有重新构建不同预览代码。发布清单SHA256为`f1a18e59a584c1519e496449c8e23fa4a11ae66aa45653d150bbdeedb76d4370`。只复制安全来源清单中的派生成果，沿用原部署配置。

验收记录位于`docs/verification/20261020-source-readiness/`。本地入口仍为`http://127.0.0.1:8043/research/team-style?lang=zh-CN#sr-sources`，使用独立临时数据库，不占用8012/8021。

保留的工程失败：初次源码导入指向旧环境、OpenFootball简写比分解析、浏览器折叠项动态索引，以及构建未READY时返回HTML，均修正后重新验证。Vercel连接器查询返回404后，使用已登录CLI核对同一项目和团队，没有另建项目或关闭保护。CSV被既有发布忽略规则排除的问题通过确定性gzip副本及API回退处理，已新增测试并逐文件核对公网哈希。

## 五、本次没有做什么

- 没有新增整季事件数据或合法可用的外部评级；数据取得与跨季验证任务未被宣称完成。
- 未联系供应商、购买数据、绕过认证或批量抓取授权未知的数据。
- 未从单队历史差异推导独有风格，未混合供应商或把赔率/赛后积分当外生实力。
- 未修改原模型、冻结结果、反例、通过门槛或私人练习记录。
- 未将未知比分简写、日期或未核实权利自动补成可用数据。
- 没有做长期线上监控；本回执只证明本次发布窗口内的检查结果。

## 六、下一步

1. 向IMPECT确认两季同版本的306场完整事件导出、字段字典、修订记录及研究/公网派生展示许可；2022/23是有官方线索的候选，其他近期赛季覆盖仍待确认。
2. 获取评级的历史归档、输入截止与发布时间、时区、回修政策和再利用许可。只有比分时最多另行设计赛前代理，不冒充外部实力评级。
3. 数据覆盖、使用权限、时间和定义各门均通过后，再冻结跨季统计方案与比赛清单；保留共同支持不足、失败结果、具体片段和反例。此前继续使用“赛季画像”，不宣称稳定独有打法已被验证。
