# 全德甲事件对照与跨尺度研究路线

## 〇、本轮摘要

找到了IMPECT完整2023/24德甲，完成306场统一事件口径的八项探索比较并接入原画像页；局部模型与大样本的桥接仅设计，没有自动训练。

## 一、数学模型

本次不改预测模型。新增描述估计：共同主客场×事件前比分×赛前对手强度格上，\(\Delta=\sum_c w_c(n_{B,c}/d_{B,c}-n_{O,c}/d_{O,c})\)。百分比乘100，距离米；不增加自由拟合系数，不涉及可识别性或VIF。赛前强度\(s=(Pts_{<date}+6)/(N_{<date}+4)\)，沿用原阈值。

## 二、数据与划分

IMPECT官方固定`d412b35943340d50867a48deddf64fb7b65c6191`，306场18队各34场，939,200事件，306/306最终比分核对一致。逐文件校验Git blob与SHA-256。StatsBomb原34场不变；两来源分开，不能称独立比赛复现。未来结果不进入当前比分或赛前积分率。

全部为历史探索描述，无训练/预测测试集。参考权重只取2024-02-23前非本队；另报前后日期段。整场306单位配对bootstrap1000次，不将事件数当独立比赛数。

## 三、架构

|文件与入口行|职责|
|---|---|
|`analytics/football_analytics/league_events.py:30`|配置、来源坐标、八项定义|
|`analytics/football_analytics/league_events.py:83`|事件前比分、缺失/时钟审计|
|`analytics/football_analytics/league_events.py:128`|同来源比分与赛前强度标准化|
|`scripts/download_impect_open.py:35`|官方固定版本本地压缩缓存|
|`scripts/build_league_events.py:21`|计算前哈希冻结、完整赛季审计与输出|
|`backend/app/api/team_style.py:31`|派生统计哈希检查、新GET接口|
|`frontend/templates/team_style.html:21`|原页面新增18队事件对照及跨尺度路线|
|`frontend/static/js/league-events.js:1`|八项切换、覆盖与反例入口|
|`frontend/static/img/impect-logo.svg:1`|官方要求的来源标识|
|`tests/test_league_events.py:1`|11项来源/因果/完整性/API测试|
|`tests/league_events_browser.cjs:1`|桌面/手机、下载与原回放验证|
|`tests/verify_league_events_public.py:1`|部署后统计/导出逐字节验证、缓存与敏感路径检查|
|`scripts/prepare_league_events_release.py:1`|白名单隔离发布，不带原始文件/私人记录|

新只读接口 `/api/football/research/team-style/league-events` 和 `/league-events/files/{filename}`。summary包含coverage、comparisons、teams、quality、available_sources、bridge。文件只开放衍生CSV及报告。旧API和冻结数据不改变。

## 四、问题、预设与结果

问题是“同供应商、同赛季其他队的参照下，哪些差异仍可描述”，不是“模型能预测球队战术”。计算前协议已提交`8745700`，八项全部保留；方向稳定展示须参考支持>=70%、有效bootstrap>=800且两个时期同向。没有通过后再改门。

IMPECT全季标准化差（本队减其他队）：向前传球-4.06pp、平均长度-3.08m、边路进入+3.33pp、高位夺回+6.47pp、夺回位置+5.93m、传中-0.33pp、供应商成功率+10.07pp、射门距离+0.60m。完整区间见`docs/impect-league-and-evidence-bridge.md`及冻结表。

边路入三区和射门距离区间包含零；射门距离前后段异号。其余七项方向相同，但后段参考支持仅31.8%–34.8%。全季有效bootstrap548–619/1000，八项均未过展示稳定条件。保留短传/靠前夺回等候选描述，不能称已确认独有打法。

执行：`python scripts/download_impect_open.py`、`python scripts/build_league_events.py`、`python -m pytest tests/ -o addopts='' -q -rs`、`FOOTBALL_ANALYTICS_PORT=8034 python main.py`、`node tests/league_events_browser.cjs`（均使用现有运行环境）。工作区完整487测试通过；1440×1000与390×844八项/18队/CSV/反例回放通过，非空canvas颜色333/270，控制台错误0、写请求0。测试未写正式评价库。

本地 `http://127.0.0.1:8034/research/team-style?lang=zh-CN#le-league`。发布状态与部署后验证另行追加，不以本地通过冒充已上线。

### 隔离发布验收

隔离Git工作副本完整测试434通过；与工作区487项的差别是未纳入本次发布的既有本地测试，不是跳过失败。待发布生产构建`dpl_BoWya1gqqMBYMNrYfzrivBy9UdJm`状态READY，尚未据此声称正式域名上线。该构建桌面及手机测试通过：八项特征、18队、四行比较、CSV下载与旧反例动画；控制台错误0、写请求0。

`python tests/verify_league_events_public.py <deployment> --cookie <local-cookie-jar>`核对306场/939,200事件、144队伍指标行；五个导出文件逐字节一致、两个旧summary逐字节一致、ETag返回304、三个非许可下载路径返回404。认证cookie仅供本地验收，不随代码或产物发布。

### 正式发布复查（2026-10-18）

实现提交`27c1188`已推送到`Marco12138/football-research`的`main`。正式域名`https://football-research-neon.vercel.app/research/team-style?lang=zh-CN#le-league`绑定生产构建`dpl_HiLDZZJ6fscyqcxQGstJk5UCZb3J`，状态READY；FastAPI函数55.28MB。公网重复执行上述API核对全部通过，桌面1440×1000与手机390×844的八项切换、18队表格、导出和旧反例回放全部通过，控制台错误0、写请求0。

构建仍提示未获取部分旧Git子模块，但本次功能不依赖这些目录；没有删除或更改子模块。构建自动优化依赖后成功。仅查询本部署最近10分钟错误日志，返回“No logs found”，不将其表述为持续监控或全站无故障保证。原始IMPECT文件、认证状态、私人练习和评价记录均未进入发布白名单。

另以`TEST_PUBLIC_READ_ONLY=1 node tests/decision_game_browser.cjs`回归正式域名的旧小游戏：桌面及手机各5回合、4次可评分选择、未来隔离、辅助观看、导出、重置与无WebGL回退通过；个人意见/练习载荷发送0，控制台错误0。测试练习仅存在隔离浏览器，并在流程末清除，未写正式评价库。

## 五、本次没有做什么

- 未训练新的动作/线路预测器，没有把模型间一致当真实标签；桥接仍待匹配集和时点审计。
- 未公开IMPECT原事件或其坐标回放；许可要求下只公开署名研究统计，旧StatsBomb片段原样保留。
- 未把8项并列区间解释为多重比较确认；未降低因稀疏支持失败的门槛。
- 未处理红牌、阵容、天气、赛程密度等全部混杂，也未称供应商pressure/phase为真实心理意图。
- 未使用九场保留tracking，未更新旧模型、个人练习、冻结结果或成绩。

## 六、下一步

1. 先做可匹配事件-位置样本清点，解决是否真正能比较事件模型与事件+几何增量的问题。
2. 逐字段时间语义审计；终点、接收者、duration、结果和供应商phase不能不加审查进入起点预测。
3. 另行设计有充足共同支持的简化分层，不在本轮事后合格化；同时保存违背短传/高位夺回假设的比赛。
4. 再冻结小型事件任务与整场留出协议，用真实动作、校准与覆盖率检验；不扩展动态模型复杂度。
