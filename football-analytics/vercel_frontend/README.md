# Vercel 研究展示前端

该目录是 Football Interaction Analytics Platform 的只读公开展示层，用于同步本地已经完成并验证的比赛分析与研究模块。

## 已同步比赛

- Bayer Leverkusen 1-1 Borussia Dortmund，德甲 2023/24，2023-12-03。
- Portugal 2-1 Czech Republic，UEFA Euro 2024，2024-06-18。

每场比赛均包含核心指标、前五个关键片段研究卡、200 帧 StatsBomb 360 事件快照回放、五张分析图、球员触球与传球方向视图、关键片段 CSV 和 Markdown 报告。

## 已同步研究模块

- 2022 世界杯六队边路传中威胁比较。
- StatsBomb 360 单场传球压力阈值敏感性分析。
- 流场扰动模拟回合与无压迫/有压迫对照。
- Metrica 匿名样本防守交互模型 Phase 2。

## 运行边界

这是可公开访问的静态成果展，不提供上传、服务器端重新计算、SQLite 历史记录、人工评价写入或连续 tracking 功能。Vercel 的无状态运行环境不能直接复用本机文件和 SQLite；这些能力仍保留在本机 `8012` 研究环境，后续需要云数据库和对象存储才能安全公开。

本目录可独立部署到 Vercel，不依赖本机服务。
