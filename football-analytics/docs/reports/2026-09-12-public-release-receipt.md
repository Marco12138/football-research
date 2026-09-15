# P1 更正与场编码：公开发布回执

## 〇、本次摘要

已发布 P1 历史口径更正和前端渲染更新，并同步 GitHub main；**没有完成或声称完成 P2/P3/P5**。
性质：探索性旧结果更正 + 工程验收，不是新模型确认性结论。

## 一、模型与口径

本轮未修改预测模型。继续区分
\(A=\Delta(K_g,K_g+I_g)\)、\(B=\Delta(K_{gs},K_g+I_g)\)、
\(C=\Delta(K_{gs},K_{gs}+I_{gs})\)，其中
\(\Delta(M_0,M_1)=100(\mathrm{RMSE}_0-\mathrm{RMSE}_1)/\mathrm{RMSE}_0\%\)。
D 未执行，C 仅为已看过数据上的探索性诊断，线上默认模型没有切换。
渲染与 P5 审查见 [实现报告](2026-09-12-field-context-and-permutation-review.md)，
绝对误差、区间方法与历史字段边界见 [P1 报告](2026-09-12-p1-publication-correction.md)。

## 二、数据

更正产物包含原有 Metrica 三场与 SkillCorner 十场整场留出结果的 195 条明细、
30 个分来源/状态/口径汇总。没有新拟合、原始 tracking 下载或九场准入。
不合并来源；历史错误探测列不在公网页面发布，输入字节哈希见更正 JSON 的 `inputs`。

## 三、发布与架构

- 正式站点：https://football-research-neon.vercel.app
- 更正结果页：https://football-research-neon.vercel.app/research/strong-kinematic-null
- GitHub：https://github.com/Marco12138/football-research （原有私有可见性不变）
- 功能提交：`cd51b9cc19fe0f15bfe2eebde4529f08e1f81700`。
- 打包修正与已验证运行代码提交：`a35175ef681a3df4b565d365ed6f737463a38dd6`。
- Vercel 候选构建：`dpl_BBSxPVf8VGHqr1ca4nJ9PeySNuEj`，READY，先 skip-domain 验证后 promote。
- GitHub main 推送后亦触发同代码生产构建：`football-research-51kk7e1zf-marco12138s-projects.vercel.app`，READY。
- `/api/football/version` 验证 commit `a35175ef681a`，模型代码摘要 `6f7359a307f0`。
- `/health` 返回 serverless / cloudflare / durable_writes=true。未迁移 R2/D1、数据库或用户分析。

更正接口为原 `/api/football/evaluation/strong-kinematic-null` 的可选字段追加，
保留全部原数据。新 `data_revision` 为内容哈希；ETag 对相同大小/mtime 的内容改动也失效。
本回执和后续浏览器诊断脚本更新不改变上述运行模型/页面模块。

## 四、验证

- 原工作区完整测试 **241 通过**；从 GitHub 洁净副本构建的实际发布文件集完整测试 **210 通过**。
  差异来自没有混入本次发布的其他未跟踪研究测试，不能把 241 说成发布包测试数。
- 洁净副本 `git fsck --full` 完成且无错误。原父仓库检查长时间等待后终止，未声称通过。
- 当前运行库只读完整性检查为 `ok`。旧库检查同样等待后终止，未修复、未迁移、未用于发布。
- 候选版和正式域名都完成真实 Chrome/Playwright 检查：更正表、帧序前进、标量/向量、
  v1/v2 切换、模型/revision 口径保护、桌面及 390×844 移动无水平溢出。
- 最后一轮公开页面检查控制台错误为 0；实际测试的分析 ID：
  `167c6df8-f321-42fb-9958-2dbc35bb2086`（SkillCorner）、
  `e352ad30-2657-4b45-bce0-1a29d8ff49fb`（Metrica）、
  `e4db7621-2103-4e8a-8053-4c944710cc4b`（StatsBomb）。
- 截图保存在本地 `var/ui-public-release-check-20260912/`；没有将认证 cookie 或原始数据提交。
- 先前正式域名检查出现过一次关键帧等待超时及一次资源 404；直接 API 与最终重测通过。
  原因未确认，不以重测通过证明所有冷启动/缓存竞态已消除。日志查询未返回错误条目，不等于长期监控。
- 初次部署因 includeFiles 超过 256 字符被拒绝，已缩短为 240 字符并验证更正 JSON 实际打包。
- 初版浏览器断言使用粗粒度时钟文字判断前进，可能把相邻真实帧显示相同误判为停住；
  改为验证帧索引加一且真实时间戳增加，没有调整预测或输入帧。

## 五、没有做什么

未冻结协议、未运行 P3/P5、未启用九场、未改变默认模型或发布模型有效性新结论。
三点/分项接口仍等待明确配置的实际产物；合成 UI 验收没有保存为研究证据。
未恢复旧库或原 Git 对象库；原工作区未重置，其他未跟踪目录保留，不宣称全部研究草稿已同步。
公开网站仍有冷启动/资源失败的残余风险，本轮不是性能重构。

## 六、下一步

先明确并冻结 P2 的未定参数、回退上限与执行清单，再运行 P3；P5 修订后单独冻结。
网站已具备承载新配置的接口，但只有新产物经过验证后才能替换数据。
原工作区的 I/O 完整性问题另行排查；后续发版继续采用明确文件清单与洁净副本验证。
