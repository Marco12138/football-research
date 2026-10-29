# Actual-pass formula reading / 实际传球的割与路径解释

## 〇、本次任务一句话摘要

将固定分区、s–t 最小割和静态替代路径的公式，接入既有三个 Metrica 实际传球片段；只新增双语展示与核对，不改计算或旧结果。

## 一、数学模型变更

本次无模型变更。新增的是既有计算的展示转写，没有自由参数、训练、可识别性或性能改善声明。

### 固定分区不是自动得到的最小割

\[
A=\{i:\|x_i-c\|\le R\},\quad B=V\setminus A,\quad C(A)=|\delta(A)|.
\]

这里 \(c\) 是原持球者或对方球门，\(R\) 是分组半径；建边长度上限 \(L\in\{15,20\}\) 米是另一参数。\(V\) 为该帧有效队友，\(E\) 为当前线路规则保留的无向边。任一组为空时，分区读数不可用。

\[
\delta(S)=\{ij\in E:i\in S,j\notin S\},\qquad
\kappa(s,t)=\min_{S:s\in S,t\notin S}|\delta(S)|.
\]

删除一个分区的全部跨组边会断开两组；只有传球双方分处两组时，这个分区才是 s–t 候选割，因而 \(\kappa(s,t)\le C(A)\)。两人同组时不作此比较。既有后端用精确单位容量边连通度求最小割数，不运行随机收缩，也没有输出具体最小割边集。因此不能把棕色跨组边、橙色实际传球标记直接叫作“最小割选择”。

### 可选路径与桥

\[
G'=G-\{st\},\quad
\mathcal P_{\le3}=\{P:s\leadsto t\text{ 为 }G'\text{ 中简单路径},\ |P|\le3\},
\qquad \ell(P)=\sum_{ij\in P}\|x_i-x_j\|.
\]

先移除已有直连，在完整有效队友图中计算可达性和最短步数；另枚举三步以内路径，按步数、长度、编号排序，最多列出五条。这不是战术排序。

\[
st\in E:\qquad st\text{ 是桥}\iff s\text{ 与 }t\text{ 在 }G'\text{ 中不连通}.
\]

若还有绕行，绕行与直连构成环，所以移除直连不会断开其两端。没有短路径不能推出没有更长绕行；规则已排除的直连不能再判为桥。

## 二、数据

- 仅复用三例已公开、已查看的 Metrica 展示片段，Game 2 两例、Game 3 一例；不是新的训练或留出验证。
- 使用各事件前最后有效原生帧，105×68米坐标、稳定匿名身份、事件双方及原事件时间。三例各有11名有效队友和11名对手。
- 球坐标服务原近球资格，不参与队友中心到中心的边长计算。没有供应商逐人检测标记；供应商平滑未知，没有同步视频。
- 接球人来自揭晓后的事件查询，不能伪装成起点已知的接球选择。原模型判断、结果与失败记录不改。
- 每例10种分组/长度配置、3档线路规则，共90行；原始、0.5米及2米内部投影排除规则均保留。端点压力不是内部线路排除，邻近不等于成功封堵。

## 三、架构变更

| 文件与行号 | 修改 |
| --- | --- |
| `frontend/static/js/pass-formula-reading.js:1` | 只读解释组件、四式、同帧警示、路径选择与哈希 |
| `frontend/templates/pass_formula_reading.html:1` | 双语解释区、展开式数学与推导 |
| `frontend/static/js/pass-network.js:13` | 将原揭晓包、原时间轴和原选项交给解释区 |
| `frontend/static/css/network-reading.css:12` | 解释区及移动端最小宽度修复 |
| `frontend/templates/pressing_lab.html:50` | 在原回放旁接入解释区，不新增时间轴 |
| `frontend/templates/network_example_links.html:9` | 模型章节到三例的分区/路径深链接 |
| `tests/pass_formula_reading.test.cjs:1` | 9个前端契约/排版检查 |
| `tests/test_pass_formula_reading.py:1` | 5个展示与冻结值一致性测试 |
| `tests/verify_pass_formula_public.py:1` | HTTP核对、旧哈希差异显式记录及隐私门禁 |
| `release/public-manifest.json:1` | 明确白名单和新批次；根及应用 `.vercelignore:1` 机械生成 |

无新 API、数据库或结果 schema。沿用已有 `/pass-network` 与不可变机器判断读取；不写入人工评价。

## 四、变更目的与实际核对

### 验收规则

这是展示迭代，不预注册新的科学判据：只读原值、同帧可定位、缺失不记成零、语言切换不改计算、窗口外不画紫色路径、私有数据不得发布。原研究门槛不变。

### 三例读法

下表固定本地分组半径 \(R=15\) 米；连接长度 \(L\) 和线路规则另列。数值是已有展示数据，不是训练/留出成绩。

| 案例 | 事件双方 | 规则与读法 |
| --- | --- | --- |
| `81f26dd0c73b35ecfbf8` | H6→H4，571.12秒 | L=15原图，跨组边1、s–t割4；两人同组，不能把两个数字按同一意义比较 |
| `5ad41431ee0760790fb6` | A19→A18，851.00秒 | L=15原图，割1、直连是桥、移除后无绕行；L=20原图，割3、直连不再是桥，三步内6条，列5条 |
| `1b40e8895a7d08f3e750` | H7→H8，3841.68秒 | L=20、2米规则，实际直连被排除，但全图还有5步绕行；三步内0条不代表全图断开 |

第二例选择 A19→A20→A18 时，紫色虚线是850.96秒同帧的两段几何连接，总长22.74米，不是已经发生的两次传球。完整源与几何输入 SHA256 可在页面展开核查。

### 测试与浏览器

- 完整 `pytest tests -ra`：807通过、13跳过（隔离库没有私人PFF样本），1项既有AnyIO弃用警告。初次完整运行因尚未更新发布白名单哈希失败；更新明确白名单后重新全跑通过。
- 专项：36通过；Node契约包含9项。90行接口与当前公网基线完全一致；原回放时间戳未改。ETag返回304、未知判断409、私人评价读取403、PFF和私人路径404。
- 旧20261021冻结包与当前计算只有 `implementation_sha256` 不同：早先桥作用域修订造成，源坐标、所有数值与路径一致。旧全字典相等检查因此未通过；新核验只显式区分这一个已知字段，其他任何差异均失败，旧文件不改。
- 本地8068中文/英文、1440×1000及390×844验证：三例切换、两种分组、15/20米、三档规则、展开公式、路径选择、逐帧及返回原模式正常；修复手机英文数学式撑宽回放列后无页面横溢出。控制台无新增错误。没有填写人工意见。

实际命令（运行环境变量仅用于本机依赖定位）：

```sh
python3 -m pytest tests -ra
python3 tests/verify_pass_formula_public.py http://127.0.0.1:8068 /tmp/fia-pass-formula-local-api.json --baseline https://football-research-neon.vercel.app
python3 scripts/public_release.py rules
python3 scripts/public_release.py verify
```

部署精确构建、提交及上线检查另附发布回执，不把本地通过写成已上线。

## 五、本次没有做什么

- 没有增加传球成功模型、最佳传球排序、随机收缩实验、反事实收益或新研究样本。
- 没有绘制具体最小割边集，也没有证明实际传球属于某个最小割。
- 没有把静态边接成真实球路；图中未建模球速、起脚延迟、高度、身体朝向以及后续各次传球时的环境变化。
- 没有将同一帧多条路径解释为相互独立的战术机会；共用中间球员仍可能成为瓶颈。
- 没有自动人工复核、上传PFF、私人练习、评价、原始数据库或修改用户其他工作树。

## 六、下一步

先让审阅者沿三例检查“端点压力/内部邻近”“固定分区/s–t割”“短路径/全图可达”的区别，再收集真实人工复核。现在不因解释更清楚而增加预测能力声明。

## English Summary

This presentation-only iteration connects fixed-partition counts, exact unit-capacity s–t minimum cuts and static bypasses to three previously inspected Metrica clips. It does not change any model, graph calculation, frozen artifact or research gate. Each view states its inputs, pre-pass time, visual encoding and limitations, with expandable equations and reasoning.

The fixed displayed circle is an s–t candidate cut only when it separates the recorded pair. Purple paths are simultaneous geometric routes after removing the direct edge, not observed passing sequences. No route within three hops does not imply full-graph disconnection. Existing direct edges alone can be classified as bridges. Neither proximity, graph reachability nor path order establishes pass feasibility or tactical quality.

All90 existing configuration/rule rows match the previously published runtime; archived numerical values and source hashes remain unchanged. The earlier implementation fingerprint difference is explicitly retained.807 tests passed,13 private-fixture tests skipped; bilingual desktop/mobile checks passed after correcting a narrow-screen container width. Public release uses an explicit allowlist. PFF observations and personal practice/review records remain excluded.
