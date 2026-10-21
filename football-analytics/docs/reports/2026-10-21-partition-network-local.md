# 分区接应网络：本地原型验收

## 〇、本轮摘要

在现有动态逼抢回放中增加固定空间分区与线路邻近敏感性对照；本轮只做结构诊断，不拟合模型、不预测最佳传球、不发布公网。

## 一、数学定义

设当前有效同队球员为 V、位置为 x_i，分组中心为 c，分组半径 R、最大连接长度 L，均以米计：

\[
A=\{i\in V:\|x_i-c\|\le R\},\quad B=V\setminus A,
\quad E=\{\{i,j\}:i\ne j,\|x_i-x_j\|\le L\}.
\]

持球者分组使用起点持球者的当前观测位置，R=15或20；球门分组使用已统一向右进攻坐标中的对方球门中心(105,34)，R=30、40或50。L=15或20独立设置。没有根据此例结果调参。

\[
C(A)=|\{\{i,j\}\in E:i\in A,j\in B\}|.
\]

C(A)是**固定分区的割大小**，没有对所有分区取最小值，因此不是最小割。不以实际接球者定义分组。

对于防守者d及队友连接[a,b]：

\[
u=\frac{(d-a)\cdot(b-a)}{\|b-a\|^2},\qquad
c_d=\|d-a-\operatorname{clip}(u,0,1)(b-a)\|.
\]

\[
E_\tau=\{e\in E:\nexists d\text{满足 }0<u<1,\ c_d\le\tau\},\quad\tau\in\{0.5,2\}.
\]

仅线段内部邻近触发假设排除。端点贴身压力独立报告；最近内部防守者与最近任意防守者分别查找。缺少对手或退化线段不能据此判为畅通。桥与可达性在完整观测队友图上计算，近景只是镜头裁切。

## 二、数据与实测

- 来源仅为既有Metrica冻结批次`20260928-wide-pressure-v1a`；球场105×68米。
- 第二例`5ad41431ee0760790fb6`检查全部126个原生帧；其余23例检查起点。
- 10组显示参数、3档邻近假设，共4470条对照记录。不是4470个独立样本，不构成预测准确率评价。
- 原文件哈希、协议哈希与分析代码哈希记录在本轮manifest；不改写源文件或旧产物。

第二例850.68秒，R=15米、L=20米，同队11人、对手11人，A组2人、B组9人：

| 规则 | 保留跨组连接 | 相对原图排除 |
|---|---:|---:|
| 原始距离图 | 7 | 0 |
| 0.5米内部邻近排除 | 6 | 1 |
| 2米内部邻近排除 | 5 | 2 |

- A19—A22：长17.85米，H9距线段内部0.27米，两档假设均排除。2米假设下，A22与原持球者断开；不等于已证实防守封堵成功。
- A18—A20：长6.31米，最近H10距终点端0.48米；最近内部垂足来自H7，距离16.82米，因此不触发排除。这区分了接应者贴身压力和线路内部邻近。
- 本例球门40米分组A组为空，显示不适用而非补造连接。另验Game 2案例`1b40e8895a7d08f3e750`，3841.40秒，球门40米、L=20米时A/B为3/8，原始跨组连接为6。

## 三、文件与接口

| 文件与定位 | 本轮职责 |
|---|---|
| `analytics/football_analytics/partition_network.py:13` | 独立显示配置、固定分区、3档邻近图、桥和可达性 |
| `backend/app/api/pressing_lab.py:257` | 新增本地、揭晓后可读的分块接口，参数与源代码纳入缓存版本 |
| `frontend/static/js/partition-network.js:19` | 双语读数、同帧规则切换、线段选择和画布图层 |
| `frontend/static/js/pressing-lab.js:171` | 复用原时间轴，原生帧25帧一块加载，换例清空 |
| `frontend/templates/partition_network_panel.html:1` | 分组、半径、连边长度、镜头、规则控件 |
| `frontend/templates/partition_network_reading.html:1` | 边距离、端点/内部区分、可展开公式 |
| `frontend/static/css/partition-network.css:1` | 桌面双栏、手机堆叠和固定尺寸控件 |
| `frontend/templates/pressing_lab.html:3` | 本地加载新增图层，旧入口不改名 |
| `scripts/audit_partition_network.py:17` | 新目录追加式真实帧审计与哈希 |
| `tests/test_partition_network.py:1` | 几何、因果、失败保留、缓存/API、真实案例回归 |
| `tests/partition_network.test.cjs:1` | 同帧切换、独立参数、换例清空、双语边界 |

接口：`GET /api/football/research/pressing-lab/{run_id}/cases/{case_id}/partition-network`。
参数含`judgment_id, grouping, group_radius_m, edge_length_m, start, limit`。沿用既有起点判断保存/揭晓门控，未揭晓409，serverless403，错误参数422。

## 四、验收与运行

先登记`docs/preregistration/2026-10-21-partition-network-display-v1.md`，再运行诊断；其性质是探索性显示规则，不是统计预注册或旧科学门槛的新判据。

实际执行（Python使用本机3.13，Node使用现有缓存运行时）：

```sh
env PYTHONPATH=/tmp/fia-graph-deps:analytics \
  /Library/Frameworks/Python.framework/Versions/3.13/bin/python3 \
  scripts/audit_partition_network.py \
  --output outputs/structure_diagnostics/20261021-partition-network-local-v1

env NODE_BINARY=/Users/hamiltonyoung/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node \
  PYTHONPATH=/tmp/fia-graph-deps:/tmp/fia-event-geometry-deps:analytics \
  MPLCONFIGDIR=/tmp/fia-partition-mpl \
  /Library/Frameworks/Python.framework/Versions/3.13/bin/python3 \
  -m pytest -o addopts='' -q --junitxml=/tmp/fia-partition-full-tests-final.xml

/Users/hamiltonyoung/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node \
  --test tests/partition_network.test.cjs tests/reception_network.test.cjs
```

- 最终完整Python测试：683 passed，无跳过；1项既有Starlette弃用警告。
- 单独运行新/旧接应网络前端测试：9 passed。
- 真实浏览器：1224像素桌面和390×844手机，无页面横向溢出；球场和标签可见；两种分组、空组提示、规则切换、动作关键帧、播放、逐帧、换例清空、英文动态正文及返回旧网络均检查。控制台未捕获error/warn。
- 截图：本轮输出目录`browser/desktop.png`和`browser/mobile.png`。
- 本地服务仅监听8051，使用隔离目录`/tmp/fia-partition-8051`与独立SQLite；未干扰8012/8021/8049。浏览器只保存隔离的机器判断/揭晓记录，没有填写或提交人工意见。
- URL：http://127.0.0.1:8051/research/pressing-lab?lang=zh-CN&case_id=5ad41431ee0760790fb6&partition=1

## 五、本次没有做什么

- 没有训练、预测最佳传球、计算全局或s-t最小割；没有使用随机收缩。
- 没有把15/20米当作90%接应覆盖范围，没有把0.5/2米当作经验证的封堵阈值。
- 没有建模球速、反应、朝向、球高度、越位或实际传球意图；未将供应商事件落点视作真实飞行轨迹。
- 没有在缺测时补齐球员，没有重配匿名身份；原持球者失去近球条件后明确降为球员中心几何。
- 没有修改旧模型参数、统计门槛或冻结结果；没有自动填写评价、Git提交/推送或公网部署。

## 六、下一步

先由用户在同一帧观察原始、0.5米和2米图的差异，判断分组和内部/端点分离是否直观。任何未来的预测研究均需另定问题、基线、独立样本与协议，不能将本轮可视化当作有效性证据。
