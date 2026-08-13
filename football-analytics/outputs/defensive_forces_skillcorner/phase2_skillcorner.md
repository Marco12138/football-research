# SkillCorner 防守交互力 Phase 2 独立复现

## 研究设计

本次使用 10 场 SkillCorner A-League 开源比赛。六力项结构与 Metrica 相同，但所有尺度选择、系数拟合与留一验证均在 SkillCorner 来源层独立完成，不合并任何 Metrica 样本。

## 一秒位置预测

- 常速度基线平均 RMSE：0.8194 米
- Phase 2 平均 RMSE：0.7879 米
- 仅目标后卫两端均被镜头检测时，Phase 2 RMSE：0.8868 米
- 证据闸门：**passed**

## 跨来源一致性

- 可比较系数对：30
- 系数符号一致率：70.0%
- 消融排序 Spearman：0.943

这些结果只说明结构是否在另一来源中复现，不证明六个分量是真实物理力或因果机制。

## 数据边界

- SkillCorner is broadcast tracking and includes provider-extrapolated positions outside the detected camera view.
- Detected-target results verify endpoint visibility only; surrounding scene players may still include provider extrapolation.
- Position labels come from the SkillCorner roster taxonomy mapped to six broad project groups.
- Coefficient signs and ablation order are descriptive replication evidence, not causal proof of physical forces.
- Metrica and SkillCorner are never pooled for fitting or validation.
