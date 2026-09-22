# R0/R1/R2 迭代：时间语义与统计分母

## 〇、本次任务一句话摘要

在不改变预测模型和旧结果的前提下，实跑十场 SkillCorner 输入依赖审计、补充 Metrica S1/S2 分母说明，并将可下载结果接入原研究页。

## 一、数学模型变更

本次无预测模型变更。新增诊断量：

\[
\delta^{eng}_e=t_{track}(f^{eng}_e)-t^{event}_e,
\qquad \delta^{phys}_e=t_{track}(f^{phys}_e)-t^{event}_e.
\]

两种起点分别使用原 0.10000001 秒容差，不择优替换，不拟合校时函数。原生步长与目标时距检查采用 1e-6 秒数值容差。

\[
S/N=(V/N)(S/V),\qquad
U_{a\to b}^{grid}=100\left(1-\frac{\min_{\lambda\in\Lambda}RMSE_b(M_{a,\lambda})}{RMSE_b(M_{a,0.62})}\right).
\]

N为全帧、V为有资格帧、S为保持起点对象帧；后一式只描述一场训练、一场内层验证的有限网格，不是外层两场重拟合上界。没有新增可学习参数，也未做可识别性或独立作用项消融。

## 二、数据

- SkillCorner十场：1886347、1899585、1925299、1953632、1996435、2006229、2011166、2013725、2015213、2017461。精确清单见执行manifest。
- 原始642,687行，现有加载器保留591,357行；51,330行排除原因由原始period/timestamp检查记录，不自动称为“坏轨迹”。
- 原生同半场载入序列的0.2/0.4/1/2/3秒行偏移均与真实时长一致。本轮是数据描述，不是新增训练或留出预测。
- 供应商平滑参数、重建算法和阶段标签在线可得性仍为unknown；按原数据保留检测标记。
- Metrica只复算1886个旧无球片段与六格内层结果；没有混合来源、读取九场或新拟合。旧三场留出成绩明确作为历史参照。
- 审计协议、实现、19项合成测试先提交于`8dc1ad7`，之后才执行全量审计。数据和代码哈希位于`execution_freeze.json`；待冻结P2/S4不视为生效。

## 三、架构变更

|文件|职责|
|---|---|
|`analytics/football_analytics/clock_audit.py:64`|时间解析、失败保留、阶段/状态检查、精确哈希与分母计算|
|`scripts/audit_skillcorner_clock_semantics.py:98`|只读原文件，调用实际研究加载链并做字段扰动检查|
|`scripts/summarize_clock_audit.py:81`|生成完整CSV、两张图、中文报告和有界摘要|
|`backend/app/api/clock_audit.py:23`、`backend/app/main.py:21`|新增只读审计API，不改原分析响应|
|`frontend/templates/clock_audit.html:1`、`frontend/static/js/clock-audit.js:1`、`frontend/static/css/clock-audit.css:1`|研究者可查十场语义、分母、失败记录及下载|
|`frontend/templates/strong_null_research.html:20`、`frontend/templates/residual_diagnostics.html:24`|原研究页追加入口；旧全帧保持率增加分母说明链接|
|`vercel.json:6`、`README.md:20`|打包仅2.3MB派生审计产物，记录运行与发布入口|
|`tests/test_clock_audit.py:1`、`tests/test_clock_audit_publication.py:1`、`tests/clock_audit_browser.cjs:1`|合成规则、真实产物/API/缓存、桌面手机回归|
|`tests/cloud_feedback.test.cjs:30`、`tests/residual_diagnostics_browser.cjs:11`|完整1000条读取、原子不可覆盖；显式记录公网浏览器等待预算|

接口为`GET /api/football/evaluation/clock-audit`，可选`run_id`；下载位于`/{run_id}/exports/{filename}`与`/{run_id}/figures/{filename}`。
摘要不携带8911条事件明细；下载白名单不暴露原始tracking。内容哈希驱动ETag/304，摘要或文件哈希不一致返回409，未完成运行不发布。

## 四、目的、判据与结果

### 4.1 预先定义的问题和退出标准

字段扰动能否改变实际模型输入？起点字符串匹配的是哪个字段？现有阶段映射和3秒状态窗有哪些异常？
按追加协议分别报告，不将“客户端不依赖动态事件时间”升级为“供应商标签严格因果”。未解释的状态输入风险和未知标签可得性均阻止S4自动放行。
本轮无新的RMSE门；原S2工程门0.5%不改，无科学有效性升级。

### 4.2 真实数据结果

|SkillCorner十场只读审计|结果|
|---|---:|
|有球对抗事件|8911|
|对抗接触起点在0.1秒内匹配|5961|
|仅身体活动起点匹配|2950|
|两起点均不匹配 / 不可比较|0 / 0|
|动态事件字段扰动不变|10/10场，5300个抽检球员锚点|
|缺结束帧而退化单帧的阶段|6，均在上半场末段|
|阶段内部异队冲突 / 共享换控端点|0 / 1691帧次|
|1秒行偏移时长不符 / 同半场转换窗不符|0 / 0|
|跨半场仍处于转换状态|2帧|
|球出界但使用距离控球回退|19130帧|

**最直接的结论**：旧2950次失败可由起点字段语义解释，不能当作2950条损坏tracking，也不能直接重算成100%标签正确。
阶段风险的数字来自所有可判定帧，不等于进入某个预测评价的样本数；6个缺终点与2帧转换残留需要后续同样本影响清单，不能在本轮猜测RMSE变化。

Metrica三场描述：S/N为50.45%、49.40%、52.60%；V/N为52.85%、51.42%、54.67%；S/V为95.45%、96.07%、96.21%。高条件保持率也不是人工盯防有效率。

S2历史整场留出不变：学习比例相对固定0.62完整修正模型，1/2/3秒等折增益为-0.009725%/-0.016392%/-0.021116%。六格内层验证最大已见收益0.041319%，中位0.009103%；没有断言外层数学上界或统计等效。

### 4.3 验证记录

- 完整Python测试：367项通过；新增23项。3项独立网关SQL测试通过，其中完整读取1000条合成记录。
- 浏览器真实数据：1440×1000与390×844两尺寸，十场表、三分母表、六格剖面、PNG非空、CSV实际下载与旧案例跳转通过；控制台无错误，页面无横向溢出。
- 既有残差页面：时距、状态、基线切换、双评价者、回放和旧60例访问通过；仅独立QA案例完成保存/重载/不可覆盖检查，正式案例无写入。
- 正式云端评价API仍返回`review_storage.enabled=false`、0/120；本地无网关URL/token配置，因此未绕过能力门实施云端1000条写入验收。没有声明公网网关已通过。
- 本地验收服务为8019，独立SQLite；原8012服务未重启或修改。

执行入口（使用项目已配置Python/Node环境）：

```sh
python scripts/audit_skillcorner_clock_semantics.py --run-id 20260922-clock-semantics-v1
python -m pytest -q
node --test tests/cloud_feedback.test.cjs
TEST_BASE_URL=http://127.0.0.1:8019 node tests/clock_audit_browser.cjs
TEST_BASE_URL=http://127.0.0.1:8019 TEST_COVER_RATIO=1 TEST_REVIEW_WRITES=1 node tests/residual_diagnostics_browser.cjs
```

已完成的审计运行不能覆盖；重跑必须新run-id并事先提交代码。浏览器日志/截图位于`var/clock-audit-qa/`，不混入研究样本。
公开发布的实际部署与校验记录另见本文件后续追加的“发布核验”，不将本地测试等同已上线。

## 五、本次没有做什么

- 没有拟合S3/S4/P3/P5、增加lambda网格、改变作用项或默认模型；九场保留数据未读取。
- 没有修复阶段缺终点、跨半场状态和球出界回退；本次只登记，不重写旧数据或结果。
- 没有把供应商标签视作独立真值、在线可得性证据或连续位置无噪声证明。
- 没有替导师评价、合并旧60例、将5例多候选推论为子群有效性。
- 云端1000条读取和原子写入尚未实机验收，本地合成SQL测试不能替代它。
- 旧复核页整套公网回归未完成：两次30秒等待超时，90秒预算重测又出现连接超时。新增页与旧案例跳转已实测通过，但不能据此宣称公网所有旧交互均已复验。
- 未覆盖用户正在修订的09-21计划或其他未提交文件。

## 六、下一步

1. 针对6个阶段终点、半场重置与出界回退，固定影响清单和新输入契约；只在另立版本下测试两臂影响，不回写旧结果。
2. 明确接触开始与身体活动开始的供应商字段约定，另版标签一致性检验；禁止逐行择优校时。
3. 网关认证与能力恢复后做隔离实机1000条及并发不可覆盖验收，随后安排90主例+30重复独立导师复核。
4. 完成上述输入口径后再冻结S4，S3低优先级，九场继续保留。审计结果没有自动解除这些门槛。

## 发布核验

- GitHub：先提交协议/审计实现`8dc1ad7`，实跑后提交产物/界面`e875494`，两者均已推送`main`；用户其他未提交文件未纳入。
- Vercel：GitHub部署状态为success，部署`5ZRH1Y7ZVaAzvtLaUoRpSQq8UkZm`；公网版本接口返回`git_commit=e8754944f970`、`model_code_digest=6f7359a307f0`。
- [公开审计页](https://football-research-neon.vercel.app/research/strong-kinematic-null?lang=zh-CN&residual_run=20260921-cover-ratio-v1#clock-audit-workspace)已实测桌面1440×1000与手机390×844，十场表、S1三分母、S2六格、图片、CSV下载、旧案例逐帧跳转均通过，控制台无错误且页面无横向溢出。
- 公网摘要HTTP200、21,210字节，完整JSON与本地一致；ETag重验HTTP304。12个导出文件全部HTTP200、SHA-256与本地一致。
- 数据版本：`d3672c7eeb74418c2390852c6ebc280ab1cc65c844da220e9b13ea4e71249d71`。
- [下载核验](../verification/20260922-clock-audit/publication-check.json)、[新增页浏览器记录](../verification/20260922-clock-audit/audit-browser.json)、[旧页公网回归未完成记录](../verification/20260922-clock-audit/legacy-browser-limitations.json)。截图：[桌面](../verification/20260922-clock-audit/audit-1440.png)、[手机](../verification/20260922-clock-audit/audit-390.png)。
- 旧复核页公网全套脚本三次未完成：首次等待networkidle超30秒；第二次等历史图片超30秒；90秒预算第三次连接ERR_TIMED_OUT。单独检查图片返回HTTP200，并在真实浏览器中确认1700像素图片已渲染。根因未定位，不将它归结为已解决的冷启动问题，也不以提高等待时间宣称性能通过。
- 正式复核0/120，云端存储门仍关闭，未向正式案例写入任何合成评价。本轮发布的是审计结果，不是新模型、网关升级或人工有效性结论。
