# T15a — `use_global_planner` 开/关的受控 A/B（2026-10-22）

> 数据：`runs.csv` ｜ 地图 `floorplan2_static` ｜ 目标序列 `4,0 6,2 4,-2 2,2 5,0 1,0`（6 个）
> 每组 3 轮，每轮全新 ROS master + 全新 Gazebo

## 结果（3/3 完全一致，无需统计检验）

| 配置 | 到达 | 路径长度 | collision replan | 轨迹生成失败 | 耗时 |
|---|---|---|---|---|---|
| **`use_global_planner=false`（CERLAB 默认）** | **5/6, 5/6, 5/6** | 20.8 / 20.8 / 20.4 m | 8 / 9 / 3 | 0 / 1 / 1 | ~40 s |
| **`use_global_planner=true`** | **0/6 ×3** | **0.0 m ×3** | 0 ×3 | 0 ×3 | 78 s ×3 |

**开启全局规划后，无人机一步都没动。** 不是"飞得差"，是**完全不飞**。

## 机制（日志 + 源码双重确认）

`gptrue_*_teacher.log` 在收到目标后只有三行，然后彻底安静：

```
[AutoFlight]: Start global planning.
[AutoFlight]: Replan for new goal position.
[minSnapTraj]: Not found. Return the best. Please consider piecewise linear trajectory!!
```

**全程没有出现过一次 `Trajectory generated successfully.`**（对照组反复出现）。

链条：

```
① RRT 在占据地图上搜全局路线
   ⚠️ 日志实测参数：[RRTPlanner]: Ignore unknown: 1 ，Pass goal check: 1
      → RRT **明确把未知区域当可通行**，也不检查目标是否在未知区
   ⚠️ [RRTPlanner]: Time out is set to: 0.1 → 只给 0.1 s 搜索
② 搜出的全局路线穿过大量未知空间（刚起飞时地图几乎是空的）
③ polyTraj 对这条路线的剩余段做最小 snap 拟合 → **Not found. Return the best**
④ bsplineTraj 的 inputPathCheck 永远不满足 → 没有可行轨迹
⑤ 不发 target_state → 无人机不动
⑥ needGlobalPlan_ 只在**收到新目标**时才重新置位（dynamicNavigation.cpp L425），
   所以它不会自行恢复；fly 脚本每次 STUCK 后换下一个目标，重新触发一次，**同样失败**
   （6 个目标 → 6 次 STUCK）
```

> ## ⚠️ 2026-10-23 更正 —— 本页结论下得太死
>
> 本页写的是「开启后教师**完全不飞**」。T16 复查发现**它是 `rrt/timeout` 参数依赖的**：
> 出厂默认 0.1 s → 0.0 m；0.5 s → 0.0 m；**2.0 s → 11.0 m**（对照组 17.1 m），
> 日志出现 2 次 `Trajectory generated successfully.`
>
> **正确表述**：出厂默认超时下全局规划无法产出可飞轨迹；放宽到 2.0 s 可部分恢复。
> **不是「功能不可用」，是「默认参数不够用」。**
>
> 本页据此推断的「`rrt_path` 是一条从未被成功执行过的路线」**作废待重测**
> （见 `T16_cerlab_doc_recheck` §6.3）。

## ⛔ 对"要不要开全局规划"的判定

**判定：不开。** 理由不是"教师飞行策略会变"，而是**教师在这个配置下根本无法飞行**。

连带推翻一个更早的说法：T12 测到 `rrt_path` 在 floorplan2 以 30.27 Hz 发布 ——
话题层面属实，但那是**一条从未被成功执行过的路线**在被反复重发。
把它当"飞行策略选择的标准答案"去蒸馏，等于让学生学一条教师自己都飞不出来的路线。

## 保留意见（不要过度外推）

- 只测了 **1 张地图**（`floorplan2_static`）、**1 条目标序列**、**CERLAB 默认 RRT 参数**
- RRT 超时 0.1 s 很紧，`ignore_unknown=1` 也很激进。**调参有可能救活它**
- 但：(a) 调参属于改变教师配置，与"不改变教师飞行策略"的约束冲突；
  (b) `use_global_planner=false` 是 CERLAB 自己的默认值；
  (c) 为一条**可以离线重算**的监督信号去调教师，代价收益不划算

⇒ **改用离线方案**：教师用默认配置采集（行为不变），事后用**完整地图**
（episode 结束时的 `voxel_map` 快照 + `check_pos_collision`）离线计算"选路真值"。
这样得到的路线基于完整信息，**质量高于 `rrt_path`**（后者基于未知当可通行的残缺地图）。

## 副产品：教师一致性基线（T15 本来要测的东西）

`use_global_planner=false` 下 3 轮完全可复现：到达 5/6 ×3、路径 20.8/20.8/20.4 m。
⇒ **教师在同一任务上的路径长度变异极小（<2%）**，
说明"轨迹相似度"作为评价指标**有判别力**——教师自己的噪声很小，学生的偏差不会被噪声淹没。
（注：静态地图、无动态障碍。动态地图下的基线需另测。）

## 复现

```bash
bash /tmp/.../ab/run_ab.sh     # 脚本见 scratchpad；核心命令：
# roslaunch uav_kd_data_collector sim_world.launch world:=floorplan2_static
# roslaunch uav_kd_data_collector teacher_yaw_control.launch use_yaw_control:=true use_global_planner:=<true|false>
# python3 scripts/fly_goal_sequence.py --goals "4,0 6,2 4,-2 2,2 5,0 1,0" --laps 1 --goal-timeout 30
```
