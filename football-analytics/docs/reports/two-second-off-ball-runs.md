# 两秒后的无球跑动 / Predicting off-ball runs two seconds ahead

## 中文正文

六场开发比赛按整场留出检验，没有一场达到两秒落点均方根误差低于一米的目标。球和附近球员的相对位置与运动，比单看无球队员自身的运动多提供了信息；但在相同的局部几何基础上，接应网络没有显示出稳定的额外收益。


### 预测的是落点，不是意图

把画面停在起点，不告诉模型接下来谁拿球。此时一名无球队员两秒后会在哪里？从起点到那个位置的箭头，就是这里所说的“跑动方向”。这不是球员两秒时的瞬时速度方向，也不是他的身体朝向：一个人先前插再折返，终点箭头可能很短，但他并没有停着。

要研究接应网络，先要越过一个合理的对照。球员本来就在跑，即使没有任何队友信息，过去的位置、速度和加速度也能预测相当一部分位移。因此，我们比较的是**加入一种信息以后，能否在另一整场比赛中预测得更准**，而不是图上的线路看起来是否符合直觉。

### 两个实验，两个不同的问题

| 对照 | 固定什么 | 只改变什么 |
|---|---|---|
| 运动学 → 局部几何 → 动态网络 | 同一批起点、同一预测时距、同类估计器和比赛划分 | 先只看本人运动，再看球和邻近队友、对手的相对位置与运动，最后才加入接应图及其历史 |
| 局部基线 → 本人前三秒 → 球与近球人前三秒 | 三组共享起点几何、基础预测、历史可用标记和相同容量的修正模型 | 依次加入本人、球和固定近球人此前三个一秒段的平均速度。近球人不等于经核实的持球人 |

两张对照表不能拼成一条“每一步都变好”的曲线。**网络的贡献只能与已有相同局部几何的模型比较**；同理，延长历史的效果也不能归功于网络。

### 三条公式，分别回答三个问题

**一、球员按原有运动能到哪里？** 以起点位置加上两秒的速度外推为起点，再用训练比赛估计运动修正：

$$
\widehat{\mathbf x}_{K}(t+h)
=\mathbf x(t)+h\widehat{\mathbf v}(t)+\widehat{\mathbf r}_{K}(t),\qquad h=2\ \mathrm{s}.
$$

修正项先用带惩罚的线性回归处理相互关联的历史运动量，再用容量固定的浅树校正剩余误差。训练残差来自训练比赛内部的整场留出预测。选这种形式，是为了让不同模型的主要区别是**可用的信息**，而不是谁用了更复杂的算法。

**二、一条接应通道被观察到了多久？** 设想甲通过乙接应丙。只有在相邻两个时刻都看到了“甲—乙”和“乙—丙”这两条连接，才计入这段时间。连接由队友距离和可见防守者到线路的距离决定。对起点与终点球员 $i,j$，计算式为：

$$
B_{ab,n}=A_{ab}(t_n)A_{ab}(t_{n+1}),\qquad
D_{ij}=\max_{k\ne i,j}\sum_n \Delta t_n B_{ik,n}B_{kj,n}.
$$

$A$ 表示某一帧是否有连接（有为 1，没有为 0）；$\Delta t_n$ 是相邻时间戳落入过去一秒窗口的时长。先为**每名固定中间人**分别累计，再取最大值，不把不同中间人的时间相加。例如，同一名中间人形成的通道出现两段、各 0.2 秒，读数是累计 0.4 秒，不是连续畅通 0.4 秒；若两段分别经过不同中间人，且没有其他通道，则只记 0.2 秒。这个例子只说明算法，不是比赛记录。

15 米和 20 米两种半径分别计算。当前可见球员的历史不全，或没有可见对手时，通道历史记为未知；不能写成“通道不存在”。即使一条边因超过半径而消失，也不能说防守者完成了封堵。**图上可达，不等于实际可传。**

**三、怎样判定预测真的更好？** 预测终点与观测终点的差是二维向量。对相同样本先平方、按权重求平均、最后开方：

$$
E=\sqrt{\sum_i w_i\left\|\widehat{\mathbf x}_i(t+2)-\mathbf x_i(t+2)\right\|^2},\qquad
\sum_i w_i=1,\qquad \Delta E=E_{\mathrm{几何}}-E_{\mathrm{几何+网络}} .
$$

正的差值才表示网络降低了误差。各场等权，场内各起点等权，同一起点的球员再平分权重。方向另算预测净位移与观测净位移的夹角；净位移太短时方向记为不可判，但位置仍评分。少数预测落入一米圈，不等于整场 RMSE 小于一米。

### 结果怎样改变了研究方向

在这些已用于开发的比赛上，局部几何相对强运动学的收益跨场可见。把接应网络加到局部几何上，两种半径的落点变化并不同向，因而不能声称图结构稳定提高了精度。在独立的历史长度对照中，局部基线、加入本人前三秒、再加入球与近球人前三秒，落点 RMSE 分别为 **2.269、2.268、2.265 米**；方向误差分别为 **28.11°、28.05°、28.01°**。首尾相差约 4 毫米，来自延长跑动历史，不是接应网络的贡献，也未达到预设的继续投入条件。

事后知道队友各自偏向哪边，有助于描述整组预测为什么偏了；在起点只能使用当时已经知道的队友误差时，这种修正没有改善结果。两者的区别不在图画得好不好，而在**做判断时是否已经知道未来**。

所以，网络现阶段更适合帮助教练定位一个值得回看的问题，例如“两条接应线是否曾同时维持”，而不是替教练断言“他应该这样跑”。后续若研究启动或变向的准备动作，须有可独立核实、截止于起点前的证据。没有同步画面时，身体朝向留作未知。

### 证据边界

这是整场留出的探索性开发研究，不是对新比赛总体的确认。模型输入只取起点或过去；留出场的两秒后观测仅用于评价，不进入模型输入或训练。可见位置不是无误差真值，供应商处理的实时因果性未经确认。缺失终点不算成功，也不算失败。当前结果不评价球员能力、心理意图或战术因果，不公布逐场私有读数、轨迹、模型文件、视频链接或个人复核。

## English text

In six development matches evaluated by holding out one whole match at a time, no match met the target of a two-second endpoint RMSE below one metre. The ball and nearby players added information beyond the off-ball player's own motion. Once local geometry was available, the support network did not deliver a consistent additional gain.

### Predicting an endpoint, not an intention

Freeze play without revealing who receives the next pass. Where will an off-ball player be two seconds later? In this study, direction is the arrow from the origin to that endpoint. It is neither instantaneous velocity at two seconds nor body orientation. A player can sprint and then double back, leaving a short displacement arrow despite considerable movement.

A useful comparison must account for inertia: even without teammates, a player's recent positions, velocities and accelerations carry information about displacement. The test is **whether one extra source of information improves prediction in a held-out match**, not whether the diagram looks tactically plausible.

### Two comparisons with different purposes

| Comparison | Held fixed | Information added |
|---|---|---|
| Kinematics → local geometry → dynamic network | Origins, horizon, estimator family and match splits | Start with the player's motion, add the ball and nearby players' relative positions and movements, then add the support graph and its history |
| Local baseline → three seconds of player motion → ball and near-ball player history | Starting geometry, base forecasts, history-availability flags and correction-model capacity | Add the focal player's mean velocities over three consecutive one-second intervals, then the corresponding histories of the ball and the player nearest it at the origin. Proximity does not establish possession |

These are separate experiments, not a single chain of improvements. **Only the comparison against the model with the same local geometry isolates the network increment.** A gain from extra history is not evidence for the network.

### Three equations and why they are used

1. **Kinematics.** The endpoint forecast is $\widehat{\mathbf x}_{K}(t+h)=\mathbf x(t)+h\widehat{\mathbf v}(t)+\widehat{\mathbf r}_{K}(t)$, with $h=2\,\mathrm{s}$. Start with velocity extrapolation; use penalised linear regression for correlated motion inputs, then fixed-capacity shallow trees to correct residual errors. Residuals for training are formed by holding out whole matches *within the training set*. This keeps available information, rather than model capacity, central to the comparison.
2. **Observed channel duration.** For an edge indicator $A$, write $B_{ab,n}=A_{ab}(t_n)A_{ab}(t_{n+1})$: the link must meet the distance and visible-defender clearance rules at both ends of the interval. For teammates $i,j$, $D_{ij}=\max_{k\ne i,j}\sum_n\Delta t_n B_{ik,n}B_{kj,n}$, where $\Delta t_n$ is the portion of that native interval within the preceding second. Sum intervals for each **fixed intermediary** first, then take the maximum. Two separate 0.2 s intervals through the same player count as 0.4 s in total, not a continuous 0.4 s spell. If each goes through a different intermediary and there are no other links, the reading is 0.2 s. This is an illustration, not match data. Compute the 15 m and 20 m networks separately. Incomplete history for the current visible panel, or no visible opponents, means unknown, not closed. Crossing a distance threshold is not a defensive interception. **Graph reachability is not pass feasibility.**
3. **Evaluation.** $E=\sqrt{\sum_i w_i\|\widehat{\mathbf x}_i(t+2)-\mathbf x_i(t+2)\|^2}$ with $\sum_i w_i=1$. The network gain is $E_{\mathrm{geometry}}-E_{\mathrm{geometry+network}}$; positive is better. Matches have equal weight, origins share each match's weight equally, and players share an origin's weight. Direction is evaluated separately as the angle between displacement vectors. Very short displacements remain in endpoint scoring but have no reliable angle. Some individual misses below one metre do not imply a match RMSE below one metre.

### Findings and what follows

Local geometry added useful information beyond strong kinematics across the development matches. Adding the network to geometry produced endpoint changes of opposite signs for the two radii rather than a consistent improvement. In the separate history comparison, the local baseline, added player history, and added ball and near-ball player histories returned endpoint RMSEs of **2.269, 2.268 and 2.265 m**, and angular errors of **28.11°, 28.05° and 28.01°**. The roughly 4 mm difference between the first and last models is a history increment, not a network gain. It did not meet the preset investment criterion.

Knowing teammates' future errors helps describe shared errors retrospectively. Transferring teammates' errors that were already available at the origin did not improve forecasts. The distinction is about **when the information exists**, not the quality of the visualisation.

The network is therefore useful for asking a review question, such as whether two support links persisted together. It is not evidence that a particular run was the correct decision. Studying preparation for a turn or start would require independently observable evidence available before the cutoff. Without synchronised footage, body orientation remains unknown.

### Evidence limits

This is exploratory whole-match held-out evaluation, not confirmation on a new population. Model inputs are restricted to the origin and its history; held-out endpoints are for scoring only and are excluded from training. Visible coordinates are not noise-free ground truth, and the real-time causality of supplier preprocessing is unverified. Missing endpoints are neither hits nor misses. No claim is made about ability, intent or tactical causation. No private match-level readings, trajectories, model files, video links or personal reviews are included.
