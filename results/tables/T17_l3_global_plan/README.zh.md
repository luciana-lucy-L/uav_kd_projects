# T17 — L3（全局路线）的可用性与代价（2026-10-28）

> 数据：`runs.csv`（每轮计数）、`metrics.csv`（轨迹指标）、`logs/`（教师 / 飞行 / 录制日志）
> 原始记录：`data/raw/ds0_probe__floorplan2-{static,dyn12}__t17-<cfg>-r0{1,2}/t17_l3.npz`
> 图：`results/figures/T17_l3_global_plan/traj_*.png`
> 脚本：`scripts/run_t17_l3.sh`、`scripts/t17_l3_recorder.py`、`kd_uav/eval/t17_l3_analysis.py`

## 设计

`use_global_planner` 关 vs 开 × `rrt/timeout` {0.1(出厂), 0.5, 1.0, 2.0, 5.0} × {floorplan2_static, floorplan2_dyn12} × 2 轮
= 24 轮，每轮全新 ROS master + Gazebo。目标序列 = T13 v2 验收序列（关闭时 6/6）。
**全程订阅计数** `rrt_path`，不再用 `rostopic hz` 的 10 s 窗口（T16 §6.3 怀疑漏采）。

## 结果

| | gp 关 | gp 开（5 档合计） |
|---|---|---|
| 轮数 | 4 | 20 |
| 到达 ≥5/6 | **4/4** | **3/20（15%）** — 静态图 3/10，动态图 0/10 |
| 失败轮中出现 min-snap `Not found` | — | **17/17** |
| `rrt_path` 全程消息数 | 0 | 270–1609 / 轮 |
| 与 gp 关 r1 的 Fréchet | 0.27 / 0.52 m（教师自身噪声） | 成功轮 0.93 / 4.84 / 4.88 m |
| 成功轮飞行轨迹离当时 `rrt_path` 中位 | — | **0.02–0.06 m** |

各档 timeout 之间**没有单调关系**（静态图 0.1 档两轮分别 2/6、5/6）⇒ 成败由随机性主导，不由超时决定。

## 机制（日志确认）

```
目标 3（唯一需要绕行的一段，T24 绕行比 1.24）
  → Start global planning → Replan for new goal position
  → [minSnapTraj]: Not found. Return the best.
  → 此后教师不再生成任何轨迹；目标 4–6 连全局规划都不触发
  → 无人机沿「Return the best」的坏多项式直线飞出（离目标 14–24 m）后停住
```

⇒ 失败固定停在 **2/6**。`poly_traj/use_pwl_failsafe: True` 本应兜底，但 `pwlTrajMsg_` 源码中从未赋值（T16 确认 3），兜底不存在。

## 判定（按 33_ds1_plan.md §14 预先写定的 update condition）

条件：「某档 timeout 下 gp=on 到达数 ≥ gp=off − 1，且飞行轨迹离 rrt_path 中位 <1 m」。
后半条满足（0.02–0.06 m），**前半条不满足**（无任何一档两轮都 ≥5/6；动态图 0/10）。

⇒ **L3 不在线采集；ds1 教师统一 `use_global_planner=false`。**
⇒ **L3 保留为知识层，改为离线重算**，分两种口径：
  - (a) **教师地图路线**：用采集时 1 Hz 落盘的教师 2D 占据全图快照（`L1_geometry/global/`），
    按 RRT 同样的「未知区可通行」规则规划 —— 代表教师当时掌握的信息
  - (b) **真值路线**（T24）：完整地图上的最短路线 —— 特权信息，报告中必须标明

## 推翻 / 更正的旧结论

| 旧结论 | 现在 |
|---|---|
| T15a「开启后教师完全不飞」 | 部分成立：多数轮在**第一次 min-snap 失败**后锁死；不失败时能完整飞完 |
| T16「放宽到 2.0 s 可部分恢复」 | 超时不是关键变量；0.1 s 也有 5/6 的轮次 |
| T16 §6.3「`rrt_path` 可发布性未决」 | **已决：开启即发布**（全程 270–1609 条）；T16 的 0 Hz 是 10 s 窗口漏采 |
| T15a「`rrt_path` 是从未被执行的路线」 | **错**：未锁死时飞行轨迹离 rrt_path 中位 0.02–0.06 m，是被精确执行的路线 |

## 保留意见

- 只测了 floorplan2 一个地图族、一条目标序列；锁死概率与「需要绕行的腿」相关，其他图可能更高或更低
- 未尝试调 `poly_traj` 参数救活 min-snap —— 属于改教师配置，且 gp=off 已满足采集需要
