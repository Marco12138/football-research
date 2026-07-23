# France vs Spain prematch probability report

## 1. 数据截止时间

- 比赛：France vs Spain
- 赛事：2026 FIFA World Cup Semi-final
- 开球时间：2026-07-14T19:00:00+00:00
- 模型运行时间：2026-07-14T08:33:55.433194+00:00
- 预测数据截止：2026-07-14T08:33:55.433194+00:00
- 守门规则：国家队比分源只有日期粒度，因此所有 2026-07-14 当日比赛均排除。

## 2. 数据来源

- martj42/international_results results.csv: https://raw.githubusercontent.com/martj42/international_results/master/results.csv
  - 抓取时间 UTC：2026-07-14T08:33:55.433413+00:00
  - 是否进入模型：True
  - 说明：National-team match dates, teams, scores, tournament labels, venues and neutral flags.
- FIFA match centre: https://www.fifa.com/en/match-centre/match/17/285023/289290/400021541?date=2026-07-14&gender=2
  - 抓取时间 UTC：2026-07-14T08:33:55.433413+00:00
  - 是否进入模型：False
  - 说明：Fixture metadata cross-check: France vs Spain, FIFA World Cup semi-final, Dallas Stadium, 2026-07-14 19:00 UTC.
- World Football Elo Ratings: https://eloratings.net/
  - 抓取时间 UTC：2026-07-14T08:33:55.433413+00:00
  - 是否进入模型：False
  - 说明：External rating snapshot for audit only: {'Spain': 2190, 'France': 2163}. Internal Elo is computed from the results CSV.
- AP prematch preview: https://apnews.com/article/world-cup-semifinals-france-spain-1fcbd397cb402688024b706f222b1b93
  - 抓取时间 UTC：2026-07-14T08:33:55.433413+00:00
  - 是否进入模型：False
  - 说明：Prematch context and tournament form cross-check; not used to set lambdas.
- FourFourTwo World Cup scores page: https://www.fourfourtwo.com/competition/all-of-the-world-cup-scores-so-far-at-the-2026-tournament
  - 抓取时间 UTC：2026-07-14T08:33:55.433413+00:00
  - 是否进入模型：False
  - 说明：Public score cross-check for recent World Cup knockout results; not used if absent from CSV input.
- Team-news preview: https://www.barcablaugranes.com/world-cup-2026/126534/france-spain-world-cup-2026-team-news-preview-lineups-prediction
  - 抓取时间 UTC：2026-07-14T08:33:55.433413+00:00
  - 是否进入模型：False
  - 说明：Prematch availability note; final official lineups are marked unavailable.
- Public betting-odds article: https://www.thesun.ie/sport/17288125/irish-tv-channel-spain-france-stream-time-odds/
  - 抓取时间 UTC：2026-07-14T08:33:55.433413+00:00
  - 是否进入模型：False
  - 说明：External market comparison only; default model does not calibrate with market odds.

## 3. 数据缺失情况

- No public structured pre-kickoff feed with complete xG, shot locations, pressures, progressive passes and box entries for all 2026 matches was ingested.
- No legal full tracking feed or SkillCorner-style dataset was available; spatial outputs are labelled scenario simulation.
- StatsBomb 360 for the target match cannot exist before kickoff; historical StatsBomb 360 is not used as if it were France-Spain 2026 tracking.
- Official final starting lineups were not available as structured input at model runtime; lineup adjustment is set to 0.
- Reliable penalty-taker and goalkeeper penalty datasets were not available; penalty simulation uses a near-50/50 Elo-capped prior.
- Public market odds are included only as an external comparison and are not model inputs while calibration_with_market=false.

## 4. 模型方法

- 第一层：独立 Poisson 基础比分模型，输入为 2023-07-14 至预测截止前的国家队已完成比赛、时间衰减进攻/防守表现、内部 Elo、赛事权重、中立场和半决赛低风险系数。
- 第二层：使用 effective_threat 场景模拟做空间战术修正。该层只允许在基础 lambda 的 ±15% 内小幅修正。
- Monte Carlo：使用调整后的 lambda 运行 50,000 次，90 分钟平局后模拟加时赛；加时仍平时用接近 50/50 的点球先验。
- 预测不是确定结论；它是可复盘、可校准的赛前概率记录。

## 5. 基础预测

- France base lambda: 0.992
- Spain base lambda: 1.016
- 90分钟法国胜：33.995%
- 90分钟平局：30.771%
- 90分钟西班牙胜：35.234%
- Over 2.5：32.557%
- Both teams to score：40.145%

## 6. 空间模型修正

- France tactical adjustment: -1.208%
- Spain tactical adjustment: 1.208%
- France adjusted lambda: 0.980
- Spain adjusted lambda: 1.028

| Team | positional | transition | pressure | lineup | set piece | total |
|---|---:|---:|---:|---:|---:|---:|
| France | -1.363% | 0.155% | 0.000% | 0.000% | 0.000% | -1.208% |
| Spain | 1.363% | -0.155% | -0.000% | 0.000% | 0.000% | 1.208% |

## 7. 最终概率

- France 90分钟获胜概率：33.367%
- 平局概率：30.759%
- Spain 90分钟获胜概率：35.874%
- France 晋级概率：48.282%
- Spain 晋级概率：51.718%
- 进入加时赛概率：30.952%

## 8. 最可能比分

| Score | Probability |
|---|---:|
| 0-1 | 13.797% |
| 1-1 | 13.526% |
| 0-0 | 13.418% |
| 1-0 | 13.154% |
| 0-2 | 7.094% |

最终预测比分：90分钟最可能比分为 0-1。若需要一个叙述性赛果，模型倾向于低比分胶着局，但晋级结果仍由加时和点球尾部概率决定。

## 9. 战术解释

- 西班牙阵地战：场景模拟给西班牙边路和肋部稳定占位加分，但禁区收益受法国中低位防守密度限制。
- 法国转换：法国第一脚纵向传递和边锋冲刺场景提高单次转换威胁，是法国 lambda 被上修的主要来源。
- 法国阵地战：面对西班牙前压和中场压缩，法国传球价值折损明显，因此阵地进攻修正没有压过基础统计模型。

## 10. 不确定性

- 2026 世界杯官方事件级 xG、射门、压迫和 tracking 数据赛前未作为可下载结构化输入获得。
- 最终首发、临场伤病、停赛确认和点球手顺序未获得官方结构化数据。
- 空间层是 scenario simulation，不是真实 StatsBomb 360、SkillCorner 或 tracking。
- Poisson 独立进球假设不能完整描述红牌、加时策略、比分状态和点球心理因素。

## 11. 外部市场比较

| Metric | Model | Market implied | Difference |
|---|---:|---:|---:|
| France 90 win | 33.367% | 40.235% | -6.868% |
| Draw 90 | 30.759% | 30.847% | -0.088% |
| Spain 90 win | 35.874% | 28.919% | 6.955% |
| France advance | 48.282% | 55.752% | -7.470% |
| Spain advance | 51.718% | 44.248% | 7.470% |

## 12. 与人工先验比较

| Metric | Model | Manual prior | Difference |
|---|---:|---:|---:|
| france_win_90 | 33.367% | 39.000% | -5.633% |
| draw_90 | 30.759% | 31.000% | -0.241% |
| spain_win_90 | 35.874% | 30.000% | 5.874% |
| france_advance_probability | 48.282% | 55.000% | -6.718% |
| spain_advance_probability | 51.718% | 45.000% | 6.718% |

差异解释：模型更依赖 2023-2026 已完成赛果、时间衰减、内部 Elo 和半决赛低风险参数；人工先验可能更重视主观淘汰赛经验、球星决定性和加时倾向。

## 13. 赛后验证方案

- 记录实际 90 分钟比分、加时/点球结果、首发、换人、红黄牌、xG、射门、压迫和定位球事件。
- 比较实际比分在赛前比分矩阵中的概率分位。
- 校准 France/Draw/Spain 90分钟概率与晋级概率，更新 decay_rate、knockout_low_risk_factor 和空间修正权重。
- 若赛后获得 tracking/360 数据，将本报告的 scenario simulation 替换为真实空间事件并复算战术修正。
