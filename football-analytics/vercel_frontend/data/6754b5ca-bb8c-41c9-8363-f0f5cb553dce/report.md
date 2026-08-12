# 足球比赛复盘报告

## 比赛信息

- 比赛：Portugal vs Czech Republic
- 日期：2024-06-18
- 时段：全场
- 数据源：StatsBomb Open Data
- 提供方：StatsBomb
- 来源网址：https://github.com/hudl/open-data
- 许可 / 条款：StatsBomb Open Data terms and required attribution
- 数据层级：events_and_freeze_frames
- 历史演示数据：否

## 核心指标

- 事件数：3610
- 传球数：1027
- 成功传球：820
- 射门数：24
- 触球代理事件：2915

| 球队 | 传球 | 成功率 | 射门 | 进球 | xG | 渐进传球 | 进入进攻三区 | 失误致射门 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Portugal | 753 | 85.4% | 19 | 2 | 1.838 | 125 | 52 | 1 |
| Czech Republic | 274 | 64.6% | 5 | 1 | 0.315 | 52 | 16 | 5 |

## 本场观察

- Portugal传球成功率更高（85.4%），比Czech Republic高20.8%；需要结合传球区域判断这种优势是否真正转化为向前推进。
- Portugal的累计 xG 为1.84，Czech Republic为0.32；这反映本场射门机会质量，不等同于长期进攻能力。
- Portugal完成125次渐进传球、52次传球进入进攻三区，可优先回看这些推进后的接应和二点保护。
- Czech Republic有5次失误在15秒内被对手转化为射门，训练可聚焦丢球后的第一反应和中路保护。
- 实验性场面控制力分布显示，主队明确优势区域占62.3%，客队占25.1%；该结果来自200个事件时刻定格画面，只能用于定位值得回看的空间片段。

## 关键片段研究卡

以下分数来自透明规则，不是机器学习预测概率。

| 时间 | 球队 / 球员 | 事件 | 规则评分 | 主要原因 |
|---|---|---|---:|---|
| 91:11 | Portugal / Francisco Fernandes Conceição | 进球 | 106.8 | 进球事件、形成射门、数据源 xG 0.59 |
| 61:31 | Czech Republic / Lukáš Provod | 进球 | 60.7 | 进球事件、形成射门、数据源 xG 0.04 |
| 31:14 | Portugal / Cristiano Ronaldo dos Santos Aveiro | 失误导致射门 | 54.8 | 形成射门、数据源 xG 0.49、对手失误后15秒内形成射门 |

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