# Vercel 研究展示前端

该目录是 Football Interaction Analytics Platform 的只读公开展示层。

- 数据：StatsBomb Open Data，Bayer Leverkusen vs Borussia Dortmund，2023-12-03。
- 内容：核心指标、关键片段规则评分、五张分析图及证据边界。
- 限制：不提供上传、重新计算、SQLite 历史记录或连续 tracking 功能。
- 原因：Vercel 云函数为无状态运行环境；完整研究网站的写入功能需要云数据库和对象存储。

本目录可独立部署为 Vercel 静态站点，不依赖本机 `8012` 服务。
