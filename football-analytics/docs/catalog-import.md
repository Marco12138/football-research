# 比赛目录与 GitHub 导入

## 〇、任务摘要

让已有公开比赛更容易进入网站，不把重复导入当成新增科研样本。

## 一、数学模型

本次无变更。未改变预测公式、作用项、阈值、实验划分和模型结论。

## 二、数据

2026-09-08 核查官方当前公开发布：

- [Metrica Sports](https://github.com/metrica-sports/sample-data)：3 场，Game 1/2 为 CSV，Game 3 为 EPTS 格式。
- [SkillCorner](https://github.com/SkillCorner/opendata)：10 场 2024/25 A-League tracking 比赛，附阵容、动态事件、比赛阶段。

未发现这两个当前发布版本在项目已有 3+10 场之外的新增比赛。本次不新增训练/留出样本，不合并两种来源，不重跑科研估计。Metrica 匿名身份、SkillCorner 广播重建及外推位置的边界保持不变。

进一步检查 Git 历史发现：SkillCorner 的[旧版发布](https://github.com/SkillCorner/opendata/tree/1b99d401ddc8)保留另外 9 场 2019/20 比赛，目录与 README 可读取，并附 MIT 许可。比赛 ID 为 2068、2269、2417、2440、2841、3442、3518、3749、4039，涵盖国米/尤文、巴黎/马赛、拜仁/多特、利物浦/曼城、巴萨/皇马。

这些是新增候选数据，不是已接入或已验证样本：旧格式为 `match_data.json` + `structured_data.json`，没有新版动态事件文件，平均仅约 14 名球员可见，身份可能缺失或错误。必须单独开发适配及覆盖率审计，不能直接交给当前四文件导入器，不能把严格评价样本数写成 22 场。

## 三、网站与接口

打开 `/datasets?lang=zh-CN`，筛选来源、搜索球队或比赛编号，选中比赛后查看配套文件、固定来源版本与许可，再点击“导入并分析”。“打开已有分析”只链接已完成的记录。文件上传仍位于 `/upload`。

也可点击官方 GitHub 目录链接，在 GitHub 选择比赛，把文件或文件夹链接粘贴回“从 GitHub 选择比赛”。系统只识别白名单内的比赛，再按固定提交获取整套文件；不会读取任意网址，也不会因只选择主队文件而漏掉客队。

新增接口：

- `GET /api/football/datasets/{dataset_id}/files`：返回 `files`、`source_version`、`github_match_url`、`import_url`。
- `GET /api/football/datasets/resolve-github?url=...`：解析官方链接；返回比赛清单及 `version_policy=pinned_catalog`，不访问用户指定任意地址。
- 沿用 `POST /api/football/datasets/{dataset_id}/analyses` 创建分析；错误沿用现有 422/404 规范。

导入由服务器获取数据，不把大型文件作为浏览器上传请求发给 Vercel。目录文件可缓存复用。Metrica Game 1 改用与 Game 2/3 相同的固定提交，不再下载可变化的 master。

输入整场原始文件不等于已完成全场 tracking 计算：首次分析保留现有选定片段逻辑，结果中记录时间范围、帧数与选择方法。网站历史记录与科研独立比赛数分开计数。

## 四、验证

新增 22 项目录测试，覆盖 13 场配套文件及目录链接识别、固定版本、异常网址拒绝、API 和页面；另加 2 项云存储测试验证四路并发不丢文件且上传失败不会被吞掉。使用独立运行环境，项目旧 `.venv` 的依赖读取发生卡顿，未修改或删除该环境。

浏览器测试 `tests/catalog_browser_smoke.cjs` 覆盖筛选、搜索、空结果、GitHub 识别、配套文件、390 像素移动端溢出与上传入口。依赖 Playwright，运行 `node tests/catalog_browser_smoke.cjs`；用 `BASE_URL` 切换本地或公网。

本地真实导入 `skillcorner-match-1899585` 成功：Auckland FC 2–1 Wellington Phoenix FC，2024-12-07。首个分析 revision 含 12,632 帧，区间 1957.4–3451.3 秒。这是网页片段处理结果，不是训练/留出精度结论。

首次公网实测旧部署失败，返回 HTTP 500，记录停在 running；不得计为已完成。排查发现本地生成成果约 417 MB，旧保存路径逐文件串行上传。本次将 R2 文件保存限制在四路并发，保留所有原始片段文件并传播失败，增加下载/计算/保存阶段日志。并发改动本身不等于云导入已经验证成功。

进一步日志定位为 `OSError: [Errno 28] No space left on device`：生成回放块时耗尽 Vercel 临时磁盘，而非文件链接错误。补充修复为逐块写入 R2，收到成功响应后才释放临时块；失败时保留本地块并报错。该过程不抽帧、不压缩时间轴，现有按块读取接口从 R2 恢复数据。

串行逐块版本避免了原磁盘故障，但公网复测达到 300 秒执行上限。后续改为最多 4 个在途块，生成与传输重叠，全部上传确认后才发布 manifest。完整 Python 测试 205 项通过；公网耗时仍以实际复测为准。

新版页面已发布到 [公开比赛目录](https://football-research-neon.vercel.app/datasets?lang=zh-CN)，公网浏览器筛选、链接识别、手机布局及 Metrica Game 3 打开流程通过，无页面脚本错误。

![比赛目录](images/catalog-import.png)

## 五、本次没有做什么

- 没有下载并接入上述 9 场历史大文件；它们需要旧格式适配与单独的可用性审核。目录中的 13 场数目保持当前格式口径。
- 没有开放任意 GitHub 仓库、任意上传 URL 或绕过许可证。
- 没有把全部 tracking 改为一次性全场云计算，也没有建设持久任务队列；公网仍受现有执行时限限制。
- 没有重新解释科研改善幅度，也没有修改旧实验预注册文件。

## 六、下一步

先观察真实云导入的耗时与失败原因；如执行时限成为瓶颈，再单独设计持久任务和恢复机制。新增数据源必须先核对许可、身份、时间戳和覆盖率，再独立验证，不把网站目录扩容等同于科学证据扩充。
