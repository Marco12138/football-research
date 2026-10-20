# 勒沃库森历史赛季复核

Data: StatsBomb Open Data; OpenFootball CC0 results.

2015/16与2023/24各34场，非连续赛季，非同教练、非第二个全联赛对照。

|指标|2015/16原始|2023/24原始|调整差值（后减前）|两季覆盖|状态|
|---|---:|---:|---:|---|---|
|向前传球占比|54.6512|42.9921|-12.8807|0.5697, 0.5455|restricted_support|
|每回合传球数|4.4164|8.4219|4.9113|0.5827, 0.5052|restricted_support|
|三区进入中边路占比|79.6700|80.1338|1.3231|0.5622, 0.5349|restricted_support|
|高位压力占比|22.7808|33.9950|13.1138|0.5845, 0.5334|restricted_support|
|防守动作平均纵向位置|55.1811|62.2746|9.1373|0.5854, 0.5246|restricted_support|
|每100次对手传球的压力事件|41.2667|31.9706|-3.8802|0.6041, 0.4816|restricted_support|
|每100回合射门|14.1465|21.9878|8.3319|0.5827, 0.5052|restricted_support|
|每100回合已知xG|1.4672|2.5796|1.0617|0.5827, 0.5052|restricted_support|
|有xG射门的平均xG|0.1037|0.1167|0.0110|0.5521, 0.4623|restricted_support|
|传球成功率|73.4705|88.0672|17.0052|0.5697, 0.5455|restricted_support|
|每100对手回合被射门|10.7475|11.2732|-0.9604|0.5956, 0.4986|restricted_support|
|每100对手回合被创造xG|1.2069|1.0856|-0.2243|0.5956, 0.4986|restricted_support|

## 边界与保留结果
全部12项与48个正反两侧片段均按冻结规则报告；片段不足会保留原因。区间包含零不是稳定性证明。xG版本不明，仅作描述。公式与支持规则见protocol.md，区间、原始计数和失败详见CSV。旧结果未覆盖。

尚不能回答哪些差异稳定且为勒沃库森独有：缺少第二个同供应商全联赛事件赛季。没有新训练、没有更改默认模型、没有使用私人评价。

https://github.com/statsbomb/open-data
https://github.com/openfootball/football.json
https://github.com/ImpectAPI/open-data
https://www.football-data.co.uk/data
