# 球员第一人称表现层 v2（仅本地）

## 〇、本次摘要
将几何占位人物替换为15骨骼的平滑球员模型，改善草地、球门、球、阴影与观察操作；不改变决策规则、数据坐标或已冻结研究结果。

## 一、模型与展示假设
本次无预测模型变更。追踪位置到Three.js场景的映射仍为
\[
(X,Y,Z)=(x-L/2,0,y-W/2),\qquad Y_{camera}=1.70\ \mathrm m.
\]
人物根节点严格使用该映射。关节仅用于表现，不能反向修改根位置、几何测量或判断结果。

示意步态采用累计历史位移而非“当前速度乘绝对时间”：
\[
D_i(t_k)=D_i(t_{k-1})+\|x_i(t_k)-x_i(t_{k-1})\|,\qquad
\phi_i(t_k)=2\pi D_i(t_k)/(2.6\ \mathrm m).
\]
2.6米是视觉周期，不是估计的真实步幅。仅在同半场、同身份、同位置来源、正时间间隔且间隔不超过名义采样间隔两倍、位移速度不超过12m/s时累计；断点复位。速度不超过0.25m/s或不连续时停止摆腿。肘、膝、踝弯曲和躯干前倾均为程序姿态，不是测得的动作。

停步时的示意身体朝向只延续此前有效运动方向；无历史依据则使用球队进攻方向作为展示约定。拖回早期帧不沿用后来渲染过的方向。没有推断真实头部朝向、侧身、防守姿态或触球脚。

## 二、数据
沿用既有24个Metrica及8个SkillCorner片段。小游戏仍只使用既有8个SkillCorner案例，一局5题，不扩大训练/评价样本。球的中心与可用高度不变；未知高度继续只画位置标记，不造出地滚球。供应商重建人物仍用低透明度网格显示。

本次没有训练集或留出精度结果。测试中的练习答案和研究意见只写8027/8025隔离库，不写用户练习目录或正式复核库。

## 三、架构与文件
| 文件 | 变更 |
| --- | --- |
| `frontend/static/js/player-presentation.js:5` | 原创平滑蒙皮模型、15骨骼、球衣号码、鞋袜与头部示意；无需外部模型下载 |
| `frontend/static/js/player-presentation.js:105` | 示意姿态、来源状态显示、资源释放 |
| `frontend/static/js/player-presentation.js:136` | 球面贴合黑白面片；球中心不吸附球员 |
| `frontend/static/js/player-presentation.js:169` | 本地草地纹理、米制场线、球门网、阴影及场边深度参照 |
| `frontend/static/js/player-presentation-core.mjs:8` | 历史步态相位和确定性姿态函数，与分析层解耦 |
| `frontend/static/js/player-view.js:23` | 接入共享渲染器；原视角和小游戏共用 |
| `frontend/static/js/player-view.js:75` | 原生位置核对、来源显示、姓名避让HUD与小地图 |
| `frontend/static/js/player-view.js:164` | “看球”只旋转镜头，不改变观察者或球位置 |
| `frontend/templates/player_view.html:13` | 看球按钮与观看假设说明 |
| `tests/player_presentation_core.mjs:1` | 未来不变性、异常间隔、身份/来源断点、静止姿态、无根位移 |
| `tests/player_presentation_browser.cjs:1` | 桌面/手机画布、骨骼权重、原生坐标、回退与性能读数 |
| `tests/test_player_presentation.py:10` | 将姿态单元检查接入完整测试 |

后端、API返回合约、题库及锁定规则没有变化。依然使用本地固定版本Three.js 0.180.0；新增人物与纹理为程序生成的通用示意资产，不是球员肖像或实际场馆复原。场线合并绘制，换例时释放纹理、骨骼与几何资源。

## 四、实际验收
- 完整测试：**445通过，0失败，0跳过**。
- 小游戏桌面1440×1000、手机390×844均完成5题、锁定、揭晓、后续播放、导出与重新开始；控制台无错误。
- 原球员视角回归：32例、704次球员切换通过；原生帧、同一时刻换人、未来信息隔离、无WebGL二维回退与隔离存储通过。
- 新画面浏览器检查：15骨骼蒙皮、每顶点权重和、有限坐标、人物根位置与原数据一致、看球不修改坐标/输入哈希、逐帧姿态可复现均通过。
- 桌面及手机截图均人工查看；非空颜色检查通过，球面纹理和脚下位置标记可见，无横向溢出。名字不覆盖顶部信息和小地图。
- 本机Chrome视窗测试的12次逐帧渲染中位耗时约28ms/31ms，记录在测试JSON；这是本机模拟手机尺寸，不是实体手机或生产性能保证。

执行命令：
```sh
python -m pytest tests -o addopts='' -q -rs
node tests/player_presentation_browser.cjs
node tests/decision_game_browser.cjs
BROWSER_OUTPUT=var/decision-game-qa/presentation-v2/regression node tests/player_view_browser.cjs
```
浏览器命令需要Playwright与Chrome，写入测试固定指向隔离服务。截图/摘要：`var/decision-game-qa/presentation-v2/`。本地体验：`http://127.0.0.1:8028/research/decision-game?lang=zh-CN`。

## 五、本次没有做什么
- 没有改运动学或交互场模型，没有新增准确率结论。
- 没有动作捕捉、逆向运动学脚掌贴地、真实碰撞或真实触球动画；球员跨步可能处于腾空示意姿态。
- 没有根据片段倒推身体朝向，没有把名义姿态当作头部视野或真实注意力。
- 没有加入观众、真实场馆建模或移动设备性能承诺；只验证本机Chrome的桌面和手机尺寸。
- 没有自动部署公网、推送GitHub，也没有重启原8012/8021服务。

## 六、下一步
先由用户复核近处人物辨识、球的可见性和手机转头操作。若还需提高视觉质量，优先完善人物材质与相机操作，不调整观测轨迹或练习评分来制造更顺畅的结果。
