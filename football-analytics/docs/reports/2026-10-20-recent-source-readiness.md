# 近四季数据准入：开发与研究记录

## 〇、本轮摘要

新增官方来源清点、机器可检查的准入条件与中英文网页入口；没有取得可准入的第二个同口径完整德甲事件赛季或覆盖两季的外部赛前评级，因此不执行跨季独有风格检验。

## 一、数学与研究口径

本次没有修改任何预测模型、打法指标、默认参数或旧协议。新增的是来源验证，不是精度改善。

完整联赛要求 \(|M|=306, |T|=18, n_t=34\)，并检查每个主客有向对阵唯一，不能仅凭306行认定完整。目录完整仍不等于逐场事件文件可用。

评级时间要求 \(t_{input}\le t_{available}<t_{kickoff}\)，必须有明确时区与归档/回修语义。严格此前比分可构建代理，但不是外生或独立测量的实力。仅有日级日期时不猜测当日可用。

准入规则是审计之后登记；统计验证方案仍为`draft_blocked`，没有追认成事前冻结检验，也没有用已见差异设置新门槛。

## 二、数据与发现

范围：2022/23、2023/24、2024/25、2025/26四个最近完整赛季。2022/23开季略早于滚动四年边界，未截断；严格缩小日期窗口也不改变阻断结果。2026/27未完赛，2015/16旧历史对照不在当前范围，原结果保留。

|来源|本次确认|缺口|
|---|---|---|
|IMPECT Open Data|固定提交仍仅743/V3，2023/24目录306场、18队各34场|不是第二季|
|IMPECT客户API|官方SDK明确2022/23 iteration 518；当前V5|未授权、未验证306事件文件、与V3版本不匹配|
|StatsBomb|德甲目录仍仅2015/16与2023/24；近期34场均为勒沃库森|没有第二个近期全联赛赛季|
|DFL/Sportec IDSSE|2022/23两场德甲、五场德乙；数据CC BY 4.0|不足306场且不同供应商|
|FiveThirtyEight SPI|明确赛前字段语义、仓库数据CC BY 4.0；官方2023-06-13停止更新|不覆盖2023/24；CSV地址跳到HTML|
|ClubElo|HTTP502、HTTPS超时、API页重定向|历史可用性、许可及as-of语义未核实；不等于数据不存在|
|IMPECT评级接口|SDK有ratings/coefficients/predictions入口|不是已获历史赛前数据；同源评级也不是外生实力|
|football-data|本次仅核查条款|限制自动化/产品用途，未新增下载赔率|
|OpenFootball|四季赛程各306场，18队各34场|比分不是事件/评级；2025/26仅294场明确ft字段，12场简写待核实|

公开清点含9类候选、5条失败/异常记录。没有合并来源、没有下载新整季事件、没有读取新赛季打法效应。新产物位于`outputs/team_style/20261020-recent-source-readiness-v1/`。148个旧team_style成果文件逐字哈希不变，全部旧片段与反例保持原状。

许可证是数据使用条件的记录，不是法律意见。公开范围限本轮审计的派生事实、来源地址、哈希和说明，不重新分发供应商原始数据。SDK的MIT许可不能替代比赛数据授权。

## 三、文件与接口

|文件定位|职责|
|---|---|
|`analytics/football_analytics/source_readiness.py:13`|赛程完整性、严格赛前时间、独立准入门|
|`scripts/audit_recent_sources.py:24`|限定官方端点与响应体积、固定Git提交、保留失败回执|
|`scripts/build_source_readiness.py:40`|离线校验哈希、生成中英文报告和缺口表、拒绝覆盖|
|`backend/app/api/team_style.py:36`|只读来源审计与允许清单下载，内容哈希/ETag|
|`frontend/templates/team_style.html:11`|现有画像页新增近四季入口，不重构旧分析|
|`frontend/static/js/source-readiness.js:1`|完整中英文覆盖/许可/时间展开项、语言对应报告|
|`frontend/static/css/source-readiness.css:1`|桌面/手机自适应、无装饰卡片|
|`tests/test_source_readiness.py:1`|来源门、时间/身份、哈希、只读接口与旧产物回归|
|`tests/source_readiness_browser.cjs:1`|浏览器四组合、展开/下载/实时语言切换、无意见写入|
|`scripts/prepare_source_readiness_release.py:1`|沿用经验证部署配置，白名单叠加，不复制脏工作区|

新增`GET /api/football/research/team-style/source-readiness`与`/source-readiness/files/{filename}`。保留既有响应与下载不变。新增状态字段明确区分`audit_completed_validation_blocked`和`validation_protocol_status=draft_blocked`。原始数据、私人评价不在下载允许清单。

## 四、验证及失败记录

本地首轮完整执行609项通过；发布检查另增加压缩CSV下载回归。首次602 passed/7 skipped是未显式指定Node，补上实际运行时后全部执行，不把跳过算通过。最终测试数量见发布回执。

实际命令（在项目目录）：

```sh
python scripts/audit_recent_sources.py
python scripts/audit_recent_sources.py --complete-catalog
python scripts/build_source_readiness.py
PYTHONPATH=analytics:/private/tmp/fia-event-geometry-deps NODE_BINARY=<available-node> python -m pytest tests -o addopts='' -q -rs
TEST_BASE_URL=http://127.0.0.1:8043 node tests/source_readiness_browser.cjs
```

审计HTTP回执完整保留。初次IMPECT地址文件名错误404，按既有加载器和官方目录修正后追加记录而非覆盖。旧虚拟环境最初指向历史源码快照，构建入口显式优先当前analytics路径后运行成功。OpenFootball简写比分导致初次解析失败，保留为12场语义待核实，未猜测其终场含义。首次浏览器脚本折叠项选择器随列表缩短而失效，改为固定项索引后四组合通过。

本地8043使用独立临时数据库，不干扰8012/8021。1440与390像素、中英文共四组合：9来源展开、6项下载、历史20指标存在、无整页溢出、无新增控制台错误、0写入请求。发布构建与正式域名的验收另记发布回执。

## 五、本次没有做什么

- 未取得第二个合格事件赛季，未取得已获授权且时间语义完整的两季外部评级。
- 没有把2022/23商业文档示例当作已验证覆盖；没有把免费SDK当免费比赛数据。
- 未联系供应商、购买订阅或绕过认证；未批量抓取未知授权评级或第三方镜像。
- 未将不同供应商同名字段直接拼接，未用单队历史差异替代俱乐部独有风格。
- 未新建Elo、训练模型、计算新效应或调整旧区间，未把本次清点当确认性复现。
- 没有宣称穷尽所有数据源；网络失败和未知版权均保持待核实。

## 六、下一步

1. 优先申请IMPECT两季同版事件导出、完整性清单、研究与公网衍生展示许可。2024/25同教练连续季值得询问，但其完整数据覆盖目前尚未证实；2022/23是官方明确出现的候选。
2. 同时要求历史赛前评级的可用时间、输入截止时间、模型修订规则与授权；未通过前维持外部评级缺口。
3. 三类门均通过后，再冻结新跨季统计协议、完整比赛清单和代码哈希。主问题必须是相对同档参照的特征能否保留，而不是仅仅两季本队是否相似。
