# 足球比赛复盘报告

## 比赛信息

- 比赛：Bayer Leverkusen vs Borussia Dortmund
- 日期：2023-12-03
- 时段：全场
- 数据源：StatsBomb Open Data
- 提供方：StatsBomb
- 来源网址：https://github.com/statsbomb/open-data/tree/533862946a73
- 许可 / 条款：StatsBomb Open Data terms; cite StatsBomb when publishing.
- 数据层级：events_and_freeze_frames
- 历史演示数据：否

## 核心指标

- 事件数：3866
- 传球数：1066
- 成功传球：859
- 射门数：30
- 触球代理事件：3046

| 球队 | 传球 | 成功率 | 射门 | 进球 | xG | 渐进传球 | 进入进攻三区 | 失误致射门 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Bayer Leverkusen | 727 | 83.6% | 24 | 1 | 2.145 | 157 | 59 | 1 |
| Borussia Dortmund | 339 | 74.0% | 6 | 1 | 0.808 | 87 | 17 | 3 |

## 本场观察

- Bayer Leverkusen传球成功率更高（83.6%），比Borussia Dortmund高9.6%；需要结合传球区域判断这种优势是否真正转化为向前推进。
- Bayer Leverkusen的累计 xG 为2.15，Borussia Dortmund为0.81；这反映本场射门机会质量，不等同于长期进攻能力。
- Bayer Leverkusen完成157次渐进传球、59次传球进入进攻三区，可优先回看这些推进后的接应和二点保护。
- Borussia Dortmund有3次失误在15秒内被对手转化为射门，训练可聚焦丢球后的第一反应和中路保护。
- 实验性场面控制力分布显示，主队明确优势区域占69.7%，客队占17.7%；该结果来自200个事件时刻定格画面，只能用于定位值得回看的空间片段。

## 关键片段研究卡

以下分数来自透明规则，不是机器学习预测概率。

| 时间 | 球队 / 球员 | 事件 | 规则评分 | 主要原因 |
|---|---|---|---:|---|
| 78:45 | Bayer Leverkusen / Victor Okoh Boniface | 进球 | 113.8 | 进球事件、形成射门、数据源 xG 0.94 |
| 04:07 | Borussia Dortmund / Julian Ryerson | 进球 | 77.6 | 进球事件、形成射门、数据源 xG 0.38 |
| 72:56 | Bayer Leverkusen / Granit Xhaka | 失误导致射门 | 46.6 | 形成射门、数据源 xG 0.08、对手失误后15秒内形成射门 |

## 比赛图表

### 足球场事件图

展示主队在所选时段的传球、带球、过人和射门位置。

![足球场事件图](figures/event_map.png)

### 触球热力图

基于事件持球动作的触球代理，不是官方连续位置触球统计。

![触球热力图](figures/touch_heatmap.png)

### 成功传球网络

连线表示至少完成两次成功传球的传球人与接球人组合。

![成功传球网络](figures/pass_network.png)

### 射门图

圆点大小按 StatsBomb xG 绘制，星形表示进球。

![射门图](figures/shot_map.png)

### 场面控制力分布

归一化的双方空间影响差值；属于实验模型，不是真实流体场。

![场面控制力分布](figures/interaction_field.png)

## 场面控制力分布假设

- 该分布是高斯标量影响模型，不是真实流体模拟。
- 主客队影响分别叠加，再通过归一化差值表示空间优势。
- 全场结果最多抽取 200 个事件时刻定格画面求平均。
- 速度与方向参数只有在数据真实提供相应观测时才生效。

## 这份分析不能说明什么

- This is a scalar influence model, not a physical fluid-flow field.
- StatsBomb 360 is an event-time visible-area snapshot, not continuous tracking.
- Anonymous 360 players use global arrival-time defaults; observed goalkeepers use the goalkeeper position prior.
- The model has not been calibrated as a professional player-evaluation standard.
- Touch counts are event-based proxies rather than optical tracking touches.
- This revision describes one selected interval and does not establish long-term player ability.
- The rule-based summary does not use a generative AI model.

## 下一步复盘问题

- 哪些渐进传球能够稳定转化为禁区触球或射门？
- 失误后的第一名防守者和中路保护是否及时？
- 场面控制力分布能否帮助教练发现传统事件图遗漏的接应与封堵？

Data: StatsBomb Open Data