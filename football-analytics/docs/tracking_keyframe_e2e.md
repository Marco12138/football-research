# Tracking 关键时刻与 v2 关键帧端到端验收

验收日期：2026-08-01

## 运行环境

```bash
FOOTBALL_ANALYTICS_PORT=8012 .venv/bin/python main.py
```

所有验收均使用项目根目录的 `.venv`，服务运行在 `127.0.0.1:8012`。

## SkillCorner 新建分析

- 数据集：`skillcorner-match-1886347`
- 分析 ID：`2b76b131-7f1a-4ad1-999b-5e18d7025cb1`
- revision：`1`
- 状态：`completed`
- tracking 片段：`0.0-149.9s`，共 1500 帧
- 片段内标准事件：173
- 传球：33，其中成功传球 25
- 射门：1
- `key-moments.csv`：2 行，包含射门事件 `8_32`

事件只在其 `frame_start` 能与当前 tracking 片段中的真实观测帧精确对应时进入分析。事件时间采用对应帧的时间戳；缺少事件坐标时仅使用同帧、稳定球员 ID 的 tracking 位置，并标记 `position_source=tracking_frame`。

## v2 射门关键帧

- 事件：`8_32`
- 时间：`02:22.300`
- 球员：B. Gibson
- 可见球员：`22/22`
- 参数来源：`tracking`
- 帧来源：`tracking`
- `impute_missing=true` 时该帧没有缺位，因此补位人数为 0
- 每格球员控制概率之和最大误差：0.0

缺位补全只适用于具有稳定 player ID 的 tracking。测试夹具已经验证：若当前帧缺少球员、邻近真实帧存在该球员，则返回 `imputed=true`，并将其 `effective_speed` 乘以 0.7；StatsBomb 360 匿名点不会被补位或跨帧连接。

## Recalculate

- 旧 SkillCorner 分析：`73204384-9a08-4b73-8873-76f400e5c097`
- `POST /recalculate` 返回 202
- 新 revision：`5`
- 状态：`completed`
- 新 revision 仍包含 173 个事件、33 次传球和 1 次射门
- 旧 revision 保持可访问

StatsBomb 上传分析的 recalculation 继续走原有 events 管线；tracking catalog 分析走共享的 tracking revision 构建函数，不读取不存在的 `inputs["events"]`。

## StatsBomb 回归

- 分析 ID：`ea554a10-fe05-413a-848a-703f6b28e66a`
- revision：`2`
- 射门：30
- 关键时刻：78
- 进球事件 `41215e06-a33a-448a-ae67-0526fd1c0848` 的 v1/v2 端点均可用
- 两种模型均返回 11 名 StatsBomb 360 可见球员，参数来源为 `position_prior`
- v1 数值哈希回归测试保持通过

## 浏览器验证

- SkillCorner 页面能够显示两张研究卡，其中射门卡可展开控制力渲染。
- v2 面板显示“可见球员 22/22”“参数来源：tracking 实测标定”和“帧来源：连续 tracking 观测”。
- v1/v2 切换不刷新页面，研究卡可跳转到 `02:22.3` 的射门帧。
- 桌面和 390×844 移动视口均无横向溢出，浏览器控制台没有新增错误。

## 数据边界

- 本结果仅覆盖 SkillCorner tracking 片段 `0.0-149.9s`，不是全场统计。
- SkillCorner 广播 tracking 对画面外位置包含推断值；公开说明的身份准确率约为 97%。
- 开放动态事件表没有 xG，系统不会生成无来源 xG。
- Tracking 缺位补全使用最近真实观测位置并明确标记，不属于事件时刻真实观测。
- StatsBomb 360 是离散事件定格位置，不是连续 tracking，也不会生成匿名球员轨迹。

## 扩展窗口复验

事件密集窗口选择器已经扩展到四场 SkillCorner 开放比赛。选择器从 12,000 帧
开始，在事件代理不足时以 3,000 帧递增，最多 18,000 帧；选中区间内保留全部
真实 tracking 帧，不做等距抽样。

| 比赛 | 分析 ID | 研究卡 | 可生成 v2 | 可见人数 |
|---|---|---:|---:|---:|
| 1886347 | `457b1dad-6397-48eb-bcf6-efe867f19759` | 85 | 85 | 20–22 |
| 2013725 | `1113800e-7eab-40bf-a16d-3a710b489303` | 73 | 73 | 21–22 |
| 2015213 | `a5e2a54b-e29e-4f80-a904-80ac25746b2d` | 72 | 72 | 21–22 |
| 2017461 | `1aeeb9ea-2c1a-41c2-a3c1-8492dbfa4662` | 61 | 61 | 21–22 |

总计 291/291 张 Shot/Pass 研究卡可生成 v2 关键帧，参数来源均为 tracking。
机器可读复验结果见 `outputs/evaluation/tracking-keyframe-audit.json`。
