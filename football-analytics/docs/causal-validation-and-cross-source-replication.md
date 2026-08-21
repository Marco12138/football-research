# 严格因果 Phase 2：稳健性、标定与跨来源复核

## 研究问题

本轮不增加新的防守作用项，而是检验既有 Phase 2 的约 4.56% 改善是否稳定、
是否依赖事件对齐质量、经验预测范围是否仍然有效，以及相同结构能否在独立的
SkillCorner 来源中复现。Metrica 与 SkillCorner 始终分源拟合、分源留出验证，
不合并训练样本或系数。

## 预先固定的评价规则

- 速度只能使用预测时刻之前 0.2 秒的 tracking 坐标，未来帧使用数为 0。
- 主指标为 1 秒球员位置 RMSE；对照为同一批样本上的严格因果 CV。
- Metrica 使用三折整场留一，SkillCorner 使用十折整场留一。
- 稳健性区间使用配对的 10 秒时间块 bootstrap，固定 2,000 次和随机种子。
- 实际意义门槛为平均相对改善至少 1%；SkillCorner 至少 70% 留出折改善。
- “80%经验预测范围”只有在留出覆盖率处于 75%–85% 时才标记通过。

以上阈值集中定义在 `CausalValidationConfig`，不是看到结果后临时调整。

## Metrica 三场稳健性

| 留出比赛 | 严格因果 CV RMSE | Phase 2 RMSE | 相对改善 | 95%时间块区间 |
|---|---:|---:|---:|---:|
| Sample Game 1 | 0.8756 m | 0.8325 m | 4.92% | 4.48%–5.33% |
| Sample Game 2 | 0.9124 m | 0.8701 m | 4.65% | 4.20%–5.11% |
| Sample Game 3 | 0.9584 m | 0.9188 m | 4.14% | 3.79%–4.48% |

三场的配对 bootstrap 区间均高于零，方向一致且效应量集中在
4.14%–4.92%。这比只报告三场均值更能说明当前样例内的稳定性，但时间块仍来自
同一场比赛，不能等同于大量独立比赛的总体置信区间。

## 对齐质量敏感性

Game 3 的事件—追踪匹配率最低（94.30%），同时效应量也最小（4.14%）。只有三
场比赛，不对这两个量计算或解释相关系数。受控敏感性实验将控球状态标签分别向
后错位 0.2、0.4 和 1.0 秒，并在相同可用样本交集上重算：

| 留出比赛 | 原始 | 错位 0.2s | 错位 0.4s | 错位 1.0s |
|---|---:|---:|---:|---:|
| Sample Game 1 | 4.92% | 4.89% | 4.90% | 4.66% |
| Sample Game 2 | 4.65% | 4.67% | 4.66% | 4.49% |
| Sample Game 3 | 4.14% | 4.12% | 4.10% | 3.88% |

优势随错位小幅下降，但没有在 1 秒内崩溃。该实验只扰动控球标签，不覆盖事件
类型误标、身份错误或 tracking 坐标噪声，因此不能证明模型对所有数据质量问题
都稳健。

## 严格因果经验范围重新标定

每个外层留出折只用另外两场比赛训练。用于估计残差半径的训练预测又采用内部
留一，避免用训练内拟合残差形成过窄范围。Phase 2 的 9 个“比赛×时长”80%
范围中有 7 个通过：

- Sample Game 1：0.2、0.4、1.0 秒覆盖率为 84.05%、83.34%、82.76%。
- Sample Game 2：0.2、0.4、1.0 秒覆盖率为 82.89%、82.49%、82.11%。
- Sample Game 3：0.2、0.4、1.0 秒覆盖率为 73.07%、74.08%、75.11%。

因此全局结论是“部分标定未通过”。Game 3 的 0.2 秒和 0.4 秒范围只能显示为
标定失败或启发式范围，不能沿用旧版 133/147 的总体通过率，也不能称为统计
置信区间。

## SkillCorner 严格因果独立复核

SkillCorner 使用十场 A-League 广播 tracking，按其真实 10 Hz 时间标尺重新
估计严格因果速度、独立选择尺度、独立拟合系数并逐场留出。1 秒均值结果为：

| 模型 | 十折平均 RMSE |
|---|---:|
| 严格因果 CV | 0.9054 m |
| Phase 1 | 0.8779 m |
| 严格因果 Phase 2 | 0.8658 m |

Phase 2 相对 CV 平均改善 4.37%，十个留出折全部改善，单折范围为
3.88%–5.10%。这与 Metrica 的 4.56% 处于同一数量级，并通过预先固定的 1%
效应量与 70% 正向折门槛。两个来源独立拟合后的 30 对系数符号一致率为
86.67%，消融排序 Spearman 为 1.0。

SkillCorner 包含广播画面外的供应商外推位置；仅目标后卫在起终点均被检测的
1 秒结果为 CV 1.0273 米、Phase 2 0.9750 米。周围场景球员仍可能包含外推，
所以这不是完整的“全员光学真值”验证。

## 足球触球重置诊断

足球在线严格因果 CV 的三场 RMSE 约为 1 秒 6.42–6.71 米、2 秒
15.20–15.44 米、3 秒 24.07–24.68 米。使用已核验的未来触球事件作回顾性
重置后，3 秒 RMSE 降至 15.93–17.91 米。

这个对照证明触球后的运动状态变化是长期外推误差的重要来源，但它使用了预测
窗口内的未来事件，只是解释性上界，不是可部署的在线预测器。下一版若要在线
使用，必须改为预测触球发生概率和触球后的条件分布，而不能读取未来事件。

## 可复现产物

```text
outputs/defensive_forces_causal/robustness_bootstrap.csv
outputs/defensive_forces_causal/alignment_strata.csv
outputs/defensive_forces_causal/alignment_degradation.csv
outputs/trajectory_baseline_causal/coverage.csv
outputs/trajectory_baseline_causal/uncertainty_calibration.json
outputs/defensive_forces_skillcorner_causal/cross_validation.csv
outputs/defensive_forces_skillcorner_causal/phase2_skillcorner_causal.json
outputs/ball_touch_reset/evaluation.csv
outputs/ball_touch_reset/report.json
```

运行命令：

```bash
PYTHONPATH=analytics python scripts/evaluate_causal_phase2.py
PYTHONPATH=analytics python scripts/evaluate_causal_uncertainty.py
PYTHONPATH=analytics python scripts/evaluate_skillcorner_defensive_forces.py
PYTHONPATH=analytics python scripts/evaluate_ball_touch_reset.py
```

## 结论边界与下一门槛

当前证据支持“严格因果 Phase 2 在两个开源 tracking 来源内，对 1 秒防守球员
位置预测相对 CV 有约 4%–5% 的小幅、稳定改善”。它不证明六个分量是真实力、
球员意图或战术因果，也不支持球员排名。

进入传球决策实验前仍需：扩大独立比赛数量；对 SkillCorner 的画面外推位置做
更严格遮罩；补全 Phase 2 的跨源经验范围标定；将足球触球重置改成不读取未来
信息的在线模型。即使后续门槛失败，也应保留本轮结果与失败原因。
