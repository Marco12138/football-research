# 2026-09-15 收尾、目标点可行性与发布记录

## 〇、本次任务一句话摘要

在不替换默认模型的前提下，完成强运动学联合截距收尾和跨1/2/3秒共享参数的目标点可行性实验，把负面结果、12个预定案例及小型导出接入既有研究页。

研究页：<https://football-research-neon.vercel.app/research/strong-kinematic-null?lang=zh-CN#target-dynamics-workspace>。
完整数学和逐折表见 [研究说明](../target-dynamics-feasibility.md)；原始产物位于 `outputs/target_dynamics/20260915-target-feasibility-v1/`。

开始前完整性检查：旧 SQLite 只读 `PRAGMA integrity_check` 返回 `ok`；父仓库 `git fsck --full` 无损坏对象，仅有悬空对象，未删除。后续同步合并既有远端更正历史，不强制推送。

## 一、数学模型变更

### 1.1 新增与既有关系

旧线新增 E，不覆盖 A/B/C/D。令 \(R\) 为朝本方球门的正交坐标变换：

\[
K_{gs,b}=x+hv+\beta_v^{gs}hv+\beta_a^{gs}\frac{h^2}{2}a_{past}+R^\top b_{gs},
\qquad E=K_{gs,b}+h\sum_k\theta_k^{gs}F_k(t).
\]

斜率及截距仅在训练比赛联合拟合；交互拟合使用这条基线的训练残差，不把新特征套入旧系数。

新线保留初始速度，以起点冻结的锚点构造目标：

\[
p^*=\sum_kw_kp_k(t_0),\quad w_k\ge0,\quad\sum_kw_k=1,
\qquad \dot x=v,\quad \dot v=-\gamma v+\kappa(p^*-x).
\]

\(\gamma\in[0,4]\,s^{-1}\)、\(\kappa\in[0,2]\,s^{-2}\)，跨三个时距共享；解析解覆盖所有阻尼情形，\(\gamma=\kappa=0\) 为 CV。不宣称它是 Brink 模型的精确复现。

### 1.2 目的与可识别性

区分联合回撤截距后的剩余增量，以及多锚点目标对同动力结构阵型目标的增量。单锚点为多锚点的顶点特例；不加入已知线性冗余保护点。保存锚点差分秩、条件数、四起点优化与回退日志。训练权重不是注意力比例，条件数不能保证整个非线性模型可识别。60个组×状态训练格有35格阵型权重至少0.999，只作拟合诊断。

## 二、数据

| 用途 | 来源 | 完整比赛留出 | 原生频率 | 有效球员-帧起点 |
|---|---|---:|---:|---:|
| 旧线 A–E | Metrica | 3 | 25 Hz | 95,428 |
| 旧线 A–E | SkillCorner | 10 | 10 Hz | 354,740 |
| 新目标模型 | Metrica | 3 | 25 Hz | 95,428 |

两来源分别训练；尺度档案要求训练比赛集合与外折训练集完全一致。模型选择不接触留出比赛。目标对照三个时距使用共同起点，行哈希一致。来源内的独立比赛数是3或10，不是轨迹行数。

速度/加速度沿用已有历史估计；球门方向来自开场因果校准或元数据，角色来自名单或历史校准。目标、状态及局面冻结于起点。原始目标不平滑、不裁剪。Metrica 无逐点探测标签，不能因此称无噪声真值；SkillCorner 此次为历史 all 口径，端点探测比例51.9%–71.5%，不是 observed-only 检验。两供应商平滑参数 unknown，本轮未重做抽稀检验。

## 三、架构变更

以下路径相对于 `football-analytics/`，行号对应此次提交：

| 路径与行号 | 变更 | 职责 |
|---|---|---|
| `analytics/football_analytics/kinematic_closeout.py:22` | 新增 | 联合截距、A–E匹配预测 |
| `analytics/football_analytics/target_dynamics.py:33` | 新增 | 解析动力学与独立训练模块 |
| `scripts/run_target_dynamics.py:272` | 新增 | 协议/输入/代码哈希、不可覆盖运行 |
| `scripts/plot_target_dynamics.py:11` | 新增 | 两张分源真实结果图 |
| `backend/app/api/target_dynamics.py:14` | 新增 | 只读摘要、单案例、允许清单导出 |
| `backend/app/main.py:67` | 修改 | 注册新接口，不改旧分析响应 |
| `frontend/templates/target_dynamics.html:1` | 新增 | 研究结果、对照、案例区域 |
| `frontend/templates/strong_null_research.html:26` | 修改 | 复用研究入口，不重建比赛页 |
| `frontend/static/js/target-dynamics.js:1` | 新增 | 来源/时距/案例切换与播放 |
| `frontend/static/css/target-dynamics.css:1` | 新增 | 桌面/手机约束布局 |
| `frontend/static/icons/play.svg:1`、`pause.svg:1` | 新增 | Lucide工具图标，保留许可 |
| `backend/app/cloud_persistence.py:66` | 修复 | 并发恢复使用独立临时文件、失败清理 |
| `tests/test_target_dynamics.py:20` | 新增 | 数学、合成恢复、回退、旧A回归 |
| `tests/test_target_dynamics_api.py:21` | 新增 | 产物哈希、API缓存、导出、部署规则 |
| `tests/test_cloud_persistence.py:165` | 修改 | 并发、中断和缺失对象回归 |
| `tests/target_dynamics_browser.cjs:1` | 新增 | 真实桌面/手机交互与控制台检查 |
| `vercel.json:1`、`.vercelignore:1`、父目录`.vercelignore:1` | 修改/新增 | 小型成果打包，排除原始下载/数据库/大中间文件 |

新增只读接口：`GET /api/football/evaluation/target-dynamics`、`/{run_id}/cases/{case_id}`、`/{run_id}/files/{filename}`。摘要不含逐行数据，案例按需获取，内容哈希 ETag 与304重新校验已实测。无数据库迁移，无 Cloudflare R2/D1 模式变更。

## 四、目的、预设判据与结果

### 4.1 可证伪问题

多锚点冻结目标能否在3秒时显著优于同结构阵型目标，同时超过强运动学参照？旧线加联合截距后还剩多少预测增量？

### 4.2 计算前冻结

追加探索性协议提交 `509510c` 早于真实评估；旧 P2 仍待冻结。本次投入条件为3秒多锚点相对阵型目标等折改善至少10%、3/3正向，且相对强运动学＋截距等折改善为正。它不替换科学闸门。P5与保留九场的既有要求不变。

### 4.3 留出结果

\[
RMSE=\sqrt{N^{-1}\sum_i\|\hat x_i-x_i\|^2},\qquad
gain=100(1-RMSE_{candidate}/RMSE_{baseline}).
\]

以下均为来源内逐折平均，不是训练结果，百分比为逐折百分比平均：

| 来源/实验 | 基线 | 候选 | 基线RMSE(m) | 候选RMSE(m) | 相对该基线改善 |
|---|---|---|---:|---:|---:|
| Metrica3，E，1s | 状态强运动学＋联合截距 | 匹配交互 | 0.727628 | 0.724678 | +0.411% |
| SkillCorner10，E，1s | 状态强运动学＋联合截距 | 匹配交互 | 0.744668 | 0.741384 | +0.442% |
| Metrica3，目标，3s | 同结构阵型目标 | 多锚点目标 | 4.7051 | 4.7038 | +0.0284% |
| Metrica3，目标，3s | 状态强运动学＋联合截距 | 多锚点目标 | 4.3873 | 4.7038 | -7.2110% |

3秒多锚点对阵型目标仅2/3正向（+0.0579%、+0.0417%、-0.0143%），对强基线三场均负。投入门槛与科学闸门均未通过。全部单因子、时距、逐场结果和区间在CSV与完整研究说明，不删除失败结果。

### 4.4 执行与验证

在项目目录执行，Python为已安装研究依赖的运行环境；完整测试也在从 Git 导出的独立干净副本执行：

```bash
python scripts/run_target_dynamics.py --run-id 20260915-target-feasibility-v1
NODE_BINARY=/path/to/node python -m pytest tests -o addopts='' -q
FOOTBALL_ANALYTICS_PORT=8015 python main.py
node tests/target_dynamics_browser.cjs
node tests/field_context_browser_smoke.cjs
```

实际研究运行成功；工作区完整测试280项通过（4.94秒），干净发布副本280项通过（4.84秒）。不是只跑新增测试。此前277项后增加3项云下载回归，旧实现三项均失败，修复后通过。首次候选验收世界杯触球图出现一次404；重新读取旧/新站均返回同一大小PNG，随后测试复现共用临时文件竞争，改为每请求独立文件，不修改云端原图。

初次发布配置被 Vercel 拒绝：`includeFiles` 长度超过256。已缩短匹配式并增加平台规则测试，未将失败构建指向正式域名。构建仅上传小型研究结果与必要既有资源，不上传Metrica/SkillCorner原始下载、数据库、凭据或旧诊断大型逐行中间文件。

验证中另有一次受保护候选的测试认证变量误配和一次30秒导出超时；前者修正测试环境，后者提高有界验收等待至120秒后复测。独立下载实测200、123322字节、1.28秒，不把一次成功解释为长期延迟保证。浏览器测试只输出清理后的错误，不记录认证请求头。

### 4.5 最终发布验收

- 最终部署：`dpl_JCxuTMNSUtmh6u6qnXGTY49vpXz2`，状态 READY。构建代码 `f8dc468798be361e019c8b9d38b0fcdea4b9d47f`，Vercel构建14秒。
- 先在候选 `football-research-yq47q8fw8-marco12138s-projects.vercel.app` 验收，再 promote 同一制品到 `football-research-neon.vercel.app`，不是重新构建后未经验证切换。
- 正式域名匿名访问：健康检查200、Cloudflare存储正常、版本 `f8dc468798be`、仍有18条历史分析。研究摘要200、12案例、revision内容哈希 `18c7151d220214bd0355e3190926ed031626408ff6601377b1bf813391811b7a` 与本地一致，重新校验304。
- 正式域名桌面1440×1000和手机390×844均完成来源、时距、模型、案例切换、播放/暂停、时间轴、CSV下载、画布非空与无水平溢出检查；两种视口页面/控制台错误均为0。
- 修复版候选的旧功能回归已通过：SkillCorner `167c6df8-f321-42fb-9958-2dbc35bb2086`、Metrica `e352ad30-2657-4b45-bce0-1a29d8ff49fb`、StatsBomb `e4db7621-2103-4e8a-8053-4c944710cc4b`，包括逐帧、标量/向量、手机布局、v1/v2及更正栏；控制台错误0。
- 自动截图和完整浏览器结果保留于本地 `var/target-dynamics-public-browser/` 与 `var/target-release-final-regression/`，不夹带认证信息上传。
- GitHub同步使用普通main推送，保留先前远端发布的三个提交；没有强制覆盖历史。后续仅发布记录/验收脚本提交不改变上述研究数据或运行时代码。

## 五、本次没有做什么

- 未自动冻结P2、执行P5、使用九场保留比赛或青训数据；未用失败结果重新挑选锚点/时距。
- 未更换默认预测模型，未宣称目标点代表心理意图、正确站位或权重代表注意力。
- 未重新验证供应商平滑和探测缺失机制；SkillCorner all 口径的限制保留。
- 未模拟未来22人局面；蓝色曲线来自模型解析解，黑色曲线为原生观测，强基线只显示实际计算的1/2/3秒终点。
- 12个预选案例均待真实导师复核，没有生成或保存假评价。
- 未删除用户重复目录、未跟踪的大型旧诊断中间文件和无关文档；未改动已有8012/8013服务。
- 未完成投稿稿、能力评分、能量/体能模型，也未把小幅留出增量变成战术因果结论。

## 六、下一步

1. 暂停目标模型扩参和跨来源权重推广，先复核12例及阵型锚点的定义。
2. 将旧线A–E、配对区间和残余增量整理为方法学结果，不替代未完成的确认性协议。
3. 若提出新目标量或更有证据的锚点，另行冻结探索方案；不以本轮失败为理由调低已冻结门槛。
