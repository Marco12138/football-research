# 目标动力学诊断：探索性结果

## 〇、任务
识别训练取舍、弱参数信息与环境冻结对当前负面结果的影响，不替换旧结论。

## 一、数学与可识别性
L_norm = mean_h(MSE_h / s_h²)，s_h²仅来自外折训练比赛的内部整场留出。
权重位移敏感性为 [1-c(h)](p_j-p_ref)，不能仅由κ²判断可识别性；剖面固定合法单纯形权重后重新拟合γ、κ。
未来环境每0.04秒零阶保持，解析推进位置与速度；同一参数，起点身份固定，绝不使用未来被预测者位置重置状态。

## 二、数据
仅Metrica三场原生25Hz，旧运行共同起点哈希核对通过；原始目标不平滑、不裁剪。
合成恢复属于训练几何上的人工噪声压力测试，不是留出真实比赛精度。

## 三、架构
新增独立诊断模块、运行器、只读API与研究页折叠区，不改变目标动力学原实现或数据库。

## 四、协议与实际结果
协议提交：82f04428f1c5d32de1056f13dd174dba78c9f132；运行：20260916-target-diagnostics-v1b。以下全部真实结果为Metrica整场留出、等折平均。
|模型|训练分支|时距(s)|强基线RMSE(m)|候选RMSE(m)|相对强基线改善(%)|
|---|---|---:|---:|---:|---:|
|multi_anchor|independent_raw|1.0|0.7276|0.8717|-19.878|
|multi_anchor|independent_raw|2.0|2.3444|2.6216|-11.827|
|multi_anchor|independent_raw|3.0|4.3873|4.7027|-7.189|
|multi_anchor|shared_normalized|1.0|0.7276|0.8744|-20.261|
|multi_anchor|shared_normalized|2.0|2.3444|2.6217|-11.830|
|multi_anchor|shared_normalized|3.0|4.3873|4.7182|-7.532|
|multi_anchor|shared_raw|1.0|0.7276|0.8785|-20.838|
|multi_anchor|shared_raw|2.0|2.3444|2.6246|-11.962|
|multi_anchor|shared_raw|3.0|4.3873|4.7038|-7.211|
|region|independent_raw|1.0|0.7276|0.8720|-19.919|
|region|independent_raw|2.0|2.3444|2.6225|-11.865|
|region|independent_raw|3.0|4.3873|4.7041|-7.220|
|region|shared_normalized|1.0|0.7276|0.8747|-20.304|
|region|shared_normalized|2.0|2.3444|2.6226|-11.870|
|region|shared_normalized|3.0|4.3873|4.7195|-7.561|
|region|shared_raw|1.0|0.7276|0.8788|-20.879|
|region|shared_raw|2.0|2.3444|2.6255|-12.002|
|region|shared_raw|3.0|4.3873|4.7051|-7.241|

### 离线未来环境辅助（不是预测上界）
|参照|时距(s)|参照RMSE(m)|未来辅助RMSE(m)|相对参照改善(%)|
|---|---:|---:|---:|---:|
|K_gs,b|1.0|0.7222|0.8773|-21.572|
|K_gs,b|2.0|2.3475|2.6358|-12.300|
|K_gs,b|3.0|4.4267|4.7440|-7.171|
|matched_frozen_excluding_self|1.0|0.8782|0.8773|0.105|
|matched_frozen_excluding_self|2.0|2.6438|2.6358|0.301|
|matched_frozen_excluding_self|3.0|4.7708|4.7440|0.559|

### 恢复、场景与不足
合成恢复192次，其中成功192次。
场景表405行，不足/不可用42行，全部保留。
留出剖面范围不是参数置信区间，顶点解比例也不是行为权重验证。逐场结果、配对块区间、内层归一化来源均在CSV。

## 五、本次没有做什么
- Metrica三场已反复使用；本轮为探索性整场留出，不是确认性证据。
- 强基线含历史加速度和状态条件化截距；目标模型仅用位置、速度、锚点。
- 剖面留出误差仅展示，不用于选权重；低敏感或顶点解不是心理注意力证据。
- 未来环境辅助读取未来外部位置，仅为离线参照，不是预测能力或数学上界。
- 合成噪声为预先指定压力测试，非供应商误差标定；Metrica预处理未知。
- 时间块区间为比赛内部描述，三场外折训练集重叠；场景不进行显著性筛选。
- 原投入门槛和P5未解除，不自动启用新模型；未使用SkillCorner或九场保留数据。
- 没有高容量新基线、衰减核横评或重新定义锚点行为意义。
- 没有人工代评、球员评分或新的科学通过结论。

## 六、下一步
先检查逐场训练分支变化、合成恢复与实际剖面是否一致；复核未来辅助定义控制，再决定是否值得新实验。旧失败结果不撤销。

![training_comparison.png](figures/training_comparison.png)

![environment_comparison.png](figures/environment_comparison.png)

![profile_ranges.png](figures/profile_ranges.png)
