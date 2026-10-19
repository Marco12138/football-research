# 赛季画像同档对照：发布与验收回执

## 〇、本次发布

新批次 `20261019-season-peer-support-v1` 已发布到正式域名，修正历史区间的展示口径，加入固定共同支持下的赛前同档对照，以及24项指标旁的双语可展开数学公式。未修改旧研究结果或默认模型。

- 正式页面：https://football-research-neon.vercel.app/research/team-style?lang=zh-CN#sp-peers
- 英文页面：https://football-research-neon.vercel.app/research/team-style?lang=en#sp-peers
- 本地隔离验证：http://127.0.0.1:8041/research/team-style?lang=zh-CN#sp-peers
- 发布构建：`dpl_AWDqBprp16UaPQ1n1ayd5rmJawZM`。
- 待发布地址：https://football-research-87kfmdpjt-marco12138s-projects.vercel.app
- 实际运行提交：`d1a6abdf6671735474890640cc60a71177155200`，正式版本接口核实为 `d1a6abdf6671`。

## 一、数学与数据口径

完整公式、来源、结果及限制见 [本轮研究报告](2026-10-19-season-peer-support.md)。新资格为严格赛前较高积分率档，不是外生实力控制。共同支持是事后描述总体，不是预测输入。

IMPECT已见2023/24赛季：306场、18队、939,200事件；新资格保留勒沃库森29场、6支对照球队104个队场。8项对照全部展示，落后情境不足仍保留在审计表。较短传球的差值为−2.189米；高位夺回差值为+3.106百分点，但两种区间方法是否包含零不一致，已明确提示。全部属于探索性描述，不是训练或外部留出成绩。

## 二、冻结与保留

- 协议先提交 `ec8855f`，随后执行真实数据评估。
- 实现与产物：`7d544768b66abee5f21ec39dd474b107e47e6b6b`。
- 新批次manifest SHA-256：`31859f4211c54caf7951cf18da730b5b8184ad6ebf65f1862c609026ede566a6`。
- 发布manifest SHA-256：`0380e1c8454db08ed9da05b95c8e360910e3d5e68c06dc505d304b7b7ceed9f9`。
- 既有发布中的901个数据、结果和PDF文件逐字保留；原批次另有 `legacy_preservation.json` 校验。
- GitHub更新通过独立克隆和明确文件白名单完成，没有拉取、重置、暂存或覆盖工作区的未提交改动。

## 三、工程与打包

源码与行号清单见研究报告第三节。本次另补 `tests/season_peer_assets_browser.cjs:1`，检查部署前后旧3D资源、画面和双语PDF。

三个待发布构建因Python函数优化后225.15 MB超出该账户225 MB限制失败，均未切换正式域名。修复只涉及部署打包：

1. 将相同哈希的Three.js模块与许可证作为静态资源交付，保留原访问路径。
2. 从云端上传包中排除离线系数表 `outputs/strong_kinematic_null/fold_parameters.csv`（约6.32 MB）；文件在本地、GitHub和发布清单中均保留。网站读取的 `public_summary.json` 未删改。

配置变更仅在隔离发布树及GitHub克隆中应用，未覆盖本地已有的部署配置改动。最后一次构建成功，先验证该构建，再直接提升同一构建到正式域名，没有重新构建另一版本冒充已验收版本。

## 四、实际验收

- 工作区完整Python测试：**571通过**。
- 隔离GitHub克隆完整测试：**518通过**；两个测试集合有重叠，不相加。
- 本地、待发布、正式站：中文/英文 × 桌面1440宽/手机390宽，全部通过。
- 8项新对照选择、12项画像公式、8项IMPECT公式、4项汇总公式、下载语言、区间分歧提示均检查。
- 旧18队表格、CSV下载、正例与反例动画正常；桌面/手机画布分别333/270种采样颜色，非空。
- 旧第一人称三维画布244种采样颜色，Three.js资源字节与本地相同；中英文PDF下载的SHA-256与目录一致。
- 无页面错误、无新增控制台错误、无整页水平溢出；浏览器检查未发起任何评价写入请求。
- 正式域名检查未使用登录cookie。待发布检查使用现有Vercel保护访问；没有关闭部署保护。

实际执行了：`python scripts/build_season_peers.py`；`python -m pytest tests -o addopts='' -q`；`node tests/season_peers_browser.cjs`；`node tests/league_events_browser.cjs`；`node tests/season_peer_assets_browser.cjs`。浏览器脚本分别对本地、待发布和正式地址运行。机器验收汇总见 `docs/releases/20261019-season-peer-support-qa.json`。

## 五、本次没有做什么

- 没有声称同档比较消除了全部实力、对手、阵容和赛程差异。
- 没有将条件重加权范围标成已校准95%置信区间；合成覆盖92.5%/91.5%的不足结果原样保留。
- 没有新增赛季、动作分类训练、外生实力回归或确认性多重检验。
- 没有覆盖旧协议、旧CSV/PDF、失败结果、反例；没有公开原始IMPECT数据或私人练习与评价记录。
- 本轮新报告提供Markdown；旧报告PDF继续可用，本轮未新增PDF排版版本。

## 六、下一步

寻找同口径第二完整赛季及可信赛前实力资料；先固定估计总体和支持规则，再研究跨季稳定性。当前结果只支持受限赛季情境下的描述，不升级任何科研通过门槛。
