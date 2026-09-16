# 目标动力学诊断发布核验

## 〇、本次摘要
追加只读诊断区已同步 GitHub 与公网；默认模型与历史门槛未改变。

## 一、数学模型
本次发布核验无数学变更。公式、训练口径及数值在
[完整报告](../target-diagnostics.md)；本记录不替代冻结协议或实际运行 manifest。

## 二、数据
本次无数据变更。仅发布 `20260916-target-diagnostics-v1b` 的 Metrica 三场探索性留出诊断。
未使用 SkillCorner 或九场保留数据；无新人工评价。

## 三、架构与部署
- 科研结果提交：`a75c3dd`，GitHub `Marco12138/football-research` 的 `main`。
- GitHub 推送触发 Vercel 自动部署，部署 `dpl_2VchKc2NdH3YYc6gv2gDqosKpKgX` 已 READY。
- 公网返回提交版本 `a75c3ddbcd8f`；模型代码摘要 `6f7359a307f0` 未改变。
- 本地验证服务使用 8015，没有重启既有 8012。
- 手机截图发现标题与报告链接争用宽度，本次将诊断区标题栏改为窄屏上下排列，不影响数据。

## 四、验证结果
- 完整自动测试：294 通过、0 跳过。
- 公网摘要 JSON 与本地产物相等；ETag 条件请求返回 304；非白名单文件返回 404。
- 桌面 1440×1000、手机 390×844：时距/模型选择、三张图片、CSV 下载、旧 12 案例跳转通过。
- 控制台无新增错误，页面无横向溢出；宽表可内部横向滚动。
- 首轮公网 CSV 请求曾触发 30 秒超时；原测试原样重试通过，未更改科研产物或测试断言。
- 视觉截图保留于本地 `var/target-diagnostics-public-browser/`，不上传浏览器运行缓存。

复现页面验收：
```bash
TEST_BASE_URL=https://football-research-neon.vercel.app node tests/target_diagnostics_browser.cjs
```

[公网诊断区](https://football-research-neon.vercel.app/research/strong-kinematic-null?lang=zh-CN#target-diagnostics-workspace)

## 五、本次没有做什么
未将优化收敛视为参数可识别；未将未来环境辅助称为线上预测或数学上界；
未因部署完成更改投入/科学门槛；未将未跟踪的历史目录或大文件纳入提交。

## 六、下一步
先复核已有固定案例和参数弱方向，保留负面结果。新动力形式、高容量参照及新增数据实验需独立协议。
