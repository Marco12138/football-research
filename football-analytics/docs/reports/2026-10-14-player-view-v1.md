# 球员第一人称决策回放 v1：验收与发布记录

日期：2026-10-14。数据批次：`20261014-player-view-v1b`。本报告追加保存，不修改该批次的冻结清单或以前的研究结果。

## 〇、本次任务一句话摘要

把已有32例追踪片段做成可切换球员的第一人称回放，连接当前与历史几何读数，并实现“先保存观察、再看规则、最后揭晓”的独立复核流程。

## 一、数学模型变更

本轮不训练模型，不更改原模型、旧线路公式或科研门槛。新增独立版本 `player-view-geometry-v1`：

\[
u=\operatorname{clip}_{[0,1]}\frac{(d-b)\cdot(r-b)}{\|r-b\|^2},\qquad c=\|d-b-u(r-b)\|.
\]

其中球位置为 \(b\)，当前接应点为 \(r\)，防守者位置为 \(d\)；零长度线段退化为点距离。接应点防守距离 \(q=\min_d\|d-r\|\)，几何净空排序量为 \(\min(c,q,10\text{m})\)，不称综合战术分数。保留1.5米线路邻近与2米接应邻近标记，均为探索规则。

名义镜头眼高1.70米、水平视角90度。场景根位置为 \((x-L/2,0,y-W/2)\)；程序步态不改变根位置。球始终按原始帧显示，不做补间、不吸附脚下。球员补间只改变画面，不进入几何计算或评价。完整公式、单位及证据边界见[方法说明](../player-view-v1.md)。

没有新增拟合参数，因此不产生新的系数可识别性或预测性能结论。旧/新口径在同一批212个接应选项中有55个线路读数变化（含2个旧内部投影无值），46个净空排序量变化；这是定义差异，不是准确率改善。

## 二、数据

| 来源 | 已有案例 | 原始帧 | 球员位置条目 | 有球坐标 | 已知球高 | 球场 |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Metrica Games 1–3 | 24 | 3,024 | 66,528 | 2,737 | 0 | 105×68米 |
| SkillCorner 1886347 | 8 | 328 | 7,216 | 328 | 328 | 104×68米 |
| 合计，仅工程核对 | 32 | 3,352 | 73,744 | 3,065 | 328 | 分来源保留 |

- Metrica最大相邻间隔0.04秒；287帧球位置缺失，保持缺失。没有逐坐标检测标记，不称无噪声真值。
- SkillCorner最大相邻间隔0.10秒；4,713条球员位置为供应商检测，2,503条为供应商重建。重建位置以低透明线框表现，不推断其真实跑动细节。
- 源时间、唯一身份、坐标、球高和检测标记重新从原始输入提取；不沿用原型的固定10Hz换算或提前取整。
- 这32例均已看过，SkillCorner原型有结果选择。没有训练/留出划分，没有新的泛化准确率。暂停点为既定复盘暂停点，不是推断出的决策开始时刻。
- 应用仅使用当前及历史输入生成起点包；供应商平滑或重建是否用了未来信息未知，不把应用因果约束扩大为供应商因果保证。
- 没有真实头部朝向、惯用脚、关节或同步视频；名义镜头、姿态及遮挡不能替代这些观测。

## 三、架构变更

### 分析、API与原始数据

| 文件与行号 | 类型 | 职责 |
| --- | --- | --- |
| `analytics/football_analytics/player_view.py:14` | 新增 | 分离分析/展示参数、连续线段距离、历史速度、持球证据和局部读数 |
| `scripts/build_player_view.py:46` | 新增 | 原始追踪重提取、固定32例、追加批次与哈希 |
| `scripts/verify_player_view_sources.py:12` | 新增 | 独立核对原生坐标、时间、高度和来源标记 |
| `backend/app/api/player_view.py:18` | 新增 | 案例目录、origin、lock、rules、reveal、25帧分块及内容ETag |
| `backend/app/main.py:241` | 修改 | 新入口与路由注册，旧接口保留 |

### 前端与发布

| 文件与行号 | 类型 | 职责 |
| --- | --- | --- |
| `frontend/templates/player_view.html:1` | 新增 | 第一人称工作台、三阶段复核、播放器及质量信息 |
| `frontend/static/js/player-view.js:24` | 新增 | 单Three.js场景、切换观察者、触屏转头、视野/名义遮挡和规则联动 |
| `frontend/static/js/player-view-core.mjs:2` | 新增 | 仅展示的连续性与补间规则，球保持原始观测 |
| `frontend/static/js/player-view-entry.js:1` | 新增 | 从旧入口保留当前case_id进入 |
| `frontend/static/css/player-view.css:1` | 新增 | 桌面/手机场景与复核布局 |
| `frontend/static/css/player-view-controls.css:1` | 新增 | 隔离旧全局控件样式、手机布局修复 |
| `frontend/templates/pressing_lab.html:6` | 修改 | 增加同案例入口，旧回放不变 |
| `frontend/templates/wide_pressure.html:6` | 修改 | 增加同案例入口，旧回放不变 |
| `frontend/static/vendor/three/0.180.0/LICENSE:1` | 新增 | 本地固定版本Three.js及MIT许可证，无运行时CDN |
| `scripts/prepare_player_view_release.py:26` | 新增 | 已验证旧发布加白名单增量，不带私人意见或原始大文件 |
| `.vercelignore:32`、`vercel.json:1` | 修改 | 只允许本次追加批次进入函数包 |
| `tests/test_player_view.py:21` | 新增 | 数据、因果、阶段绑定、公开只读和回归测试 |
| `tests/player_view_core.mjs:1` | 新增 | 显示补间不改变分析输入及跨缺口保护 |
| `tests/player_view_browser.cjs:1` | 新增 | 桌面/手机、32例、704次观察者切换与无WebGL回退 |
| `README.md:3`、`docs/player-view-v1.md:1` | 修改/新增 | 入口、公式、数据和限制 |

API新增前缀 `/api/football/research/player-view`，不改变旧响应。当地记录使用 `settings.var_dir/player_view/{run_id}` 独立命名空间，绑定案例、比赛、revision、观察者、复核者、阶段和输入哈希。公网拒收私人意见，个人选择仅保存在浏览器。公共解锁凭据是流程约束，不是防恶意绕过的保密或科学盲评机制。

## 四、验收与发布

### 预先定义的工程判据

协议：`docs/preregistration/2026-10-14-player-view-v1.md`；补充：`docs/preregistration/2026-10-14-player-view-v1b-addendum.md`。本轮只验证保真、流程与回归，不制定或更改预测性能门槛。

### 实际结果

| 检查 | 结果 |
| --- | --- |
| 完整Python/Node测试 | **436 passed，0 skipped，0 failed** |
| 原始来源核对 | 32例、3,352帧、73,744条球员位置、3,065条球位置、328条球高通过 |
| 暂停点之后变动不影响起点包 | 自动测试通过 |
| 相同时间切换观察者 | 待发布和正式网站各704次通过 |
| 三维画面 | 桌面1440×1000、手机390×844非空；实际mesh根位置与原始坐标一致 |
| 手机转头与布局 | 触屏操作通过，无整页横向溢出；截图人工检查通过 |
| 阶段限制 | 保存前无未来请求；规则解锁后才可揭晓；换例清空通过 |
| 无WebGL | 二维回退通过，标记为辅助复核 |
| 旧逼抢回放 | 正式网站桌面/手机通过，关键帧、切换情境和接应人未破坏 |
| 浏览器错误 | 新旧页面检查均无新增控制台错误 |
| 测试评价 | 仅8025隔离存储或浏览器本地；正式评价库写入0条 |
| 私人数据发布 | 0条，白名单排除 |

真实数据核对命令：`python scripts/verify_player_view_sources.py`。

完整回归实际命令：

```sh
env NODE_BINARY='/Users/hamiltonyoung/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node' \
PATH='/Users/hamiltonyoung/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin:/usr/bin:/bin:/usr/sbin:/sbin' \
MPLCONFIGDIR=/private/tmp/fia-mpl-check \
'/Users/hamiltonyoung/Library/Application Support/FootballAnalytics/runtime-venv-20260812/bin/python' \
-m pytest tests -o addopts='' -q -rs
```

浏览器执行 `tests/player_view_browser.cjs`，依次指定受保护待发布地址与正式地址；公开验证使用 `TEST_PUBLIC_READ_ONLY=1`，不把意见提交到服务器。旧页面执行 `tests/pressing_lab_browser.cjs`。截图与机器结果分别在 `var/player-view-qa/staged-final/`、`var/player-view-qa/public/`、`var/player-view-qa/old-public-regression/`。测试cookie不打包、不发表。

### 部署

- 已验证隔离构建：`football-research-agr0o49ob-marco12138s-projects.vercel.app`。
- 部署ID：`dpl_GpSLsGBFmoySwJrUqWJobbcpDeiL`；项目：`football-research`；团队：`marco12138s-projects`。
- 先 `vercel deploy --prod --skip-domain`，通过待发布构建浏览器测试后 `vercel promote`，再在正式域名重跑完整新入口及旧回放检查。
- 正式域名独立查询确认指向同一部署ID；正式站三个核心JS/CSS文件内容哈希与本次白名单源码一致。
- 公网：[球员视角](https://football-research-neon.vercel.app/research/player-view?lang=zh-CN&case_id=bfa5b3a3011d532e4575)。
- 本地：[8026球员视角](http://127.0.0.1:8026/research/player-view?lang=zh-CN&case_id=bfa5b3a3011d532e4575)。原8012、8021服务未重启或替换。
- 本轮未对混有其他工作内容的父仓库执行整库提交或GitHub推送。公网发布不是GitHub同步证明。

## 五、本次没有做什么

- 没有训练动作分类、验证真实视线、评定球商或反事实收益；所有意见仍是复核记录。
- 没有补造缺失球高度、匿名身份、球员轨迹或触球脚；球始终原始位置。
- 没有使镜头外球员在模型里消失；几何读数仍基于原始追踪，不等于真实可感知信息。
- 没有新的专家评价。浏览器测试文本不作为研究证据，旧发布门槛不因此通过。
- 没有整场数据加载、22个并行三维视窗或新的共享平台。
- 没有把供应商重建坐标或未知平滑处理称为独立真实观测。
- 没有更改原逼抢模型、历史冻结产物或旧线路几何公式。

## 六、下一步

1. 在固定案例中邀请教练保存“看见了什么、选择什么、依据是什么”，保持首次意见不可覆盖。
2. 检查实际使用中的球位置缺失、视角可读性和匿名命名问题；不根据案例结果调规则后声称准确率提升。
3. 如需研究有限信息如何影响动作预测，另行冻结可观察条件、抽样及评价协议，使用未参与本轮展示设计的数据。
