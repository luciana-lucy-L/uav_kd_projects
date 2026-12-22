# 错误与踩坑记录

> 层级：记录层。**每次踩坑后追加。**
> 从 `_archive/2026-09_v1/05_error_log.md` 迁入仍然有效的条目。

---

## 2026-12-18 — `pkill -f "bash logs/r3_run.sh"` 杀掉了发出命令的 shell 自己

- **现象**：想停掉排队等待中的 `r3_run.sh`，同一条 Bash 命令里后续的 sed（生成 cp3_run.sh）全部没执行，退出码 144。
- **根因**：`pkill -f` 匹配完整命令行；发出命令的 shell 的命令行里也含这个字符串，于是把自己也杀了。
- **修复**：用 `pgrep` 先拿 PID 再 `kill <pid>`，或者让 pkill 单独成一条命令。r3_run.sh 当时只在 until 循环里等，没有损失。

---

## 2026-12-08 — R2 ctrl 标签含 NaN ⇒ 首批四臂训练权重全部变 NaN

- **现象**：`train_ds1_arms.py --arm ctrl` 第 4000 步起日志间歇出现 nan，最终权重 NaN，推理输出全 NaN。
- **根因**：`data/raw/ds1/train__square-dyn7__r11/L5_control/target_state.csv` 第 1662、1663 行**时间戳重复**（71.472），
  `np.gradient(yaw, t)` 除零 ⇒ 4 帧 yaw_rate 标签为 NaN，`np.clip` 不处理 NaN。和 12-02 的 Q0（CERLAB 在 dt=0 时算出 NaN）是同一类问题：原始记录里可能有 dt=0。
- **修复**：`build_ds1_ctrl_labels.py` 先按 timestamp 去重（保留首条），写盘前断言全部有限；`train_ds1_arms.py` 加载时再断言一次。
  失败的模型保留在 `runs/r2_arms_9k_nan_failed/`。
- **教训**：任何对原始时间序列做差分的标签构造，都要先去重 / 断言 dt > 0。

## 2026-12-02 — ⭐ 仿真器 Q0 故障（位姿突变 (0,0,0)）根因：CERLAB tracking_controller 在 dt=0 时算出 NaN

**症状**：闭环冒烟中学生 7/7 次飞行触发 Q0（教师同任务 0/1）；飞行平稳（倾角 ≤4°、离墙 ≥0.9 m）时位姿瞬间变成 (0,0,0)、odom 速度 NaN。
**录包证据**（`results/deployment/_dev/bagdiag/diag.bag`）：学生发的 `target_state` 全程有限、平滑；**`cmd_acc`（tracking_controller 输出）先于 odom 22 ms 变 NaN**；
首个 NaN 恰在**首个时间戳重复的控制周期**（18.241 → 漏 18.251 → 18.261 ×2）。
**原因**：`trackingController.cpp:452` `deltaPosError_ = (positionError − prevPosError_) / deltaTime_`；100 Hz 定时器在负载下追赶、同一仿真时刻触发两次 ⇒ dt=0 ⇒ NaN
⇒ `cmd_acc` NaN ⇒ 插件状态崩溃。[因果，n=1 次录包]；与 10-28 条「损坏前一帧 target_state 完全正常」一致——NaN 不在指令里，在跟踪器内部。
**推论（待验证）**：教师 ds1 的 23% Q0 率很可能同一机制（教师也走同一跟踪器）。Update condition：录一次教师 Q0 包，若首个 NaN 不在 dt=0 周期上 ⇒ 教师故障另有原因。
**缓解**（不改 CERLAB 源码）：学生节点 `torch.set_num_threads(1)`、`cv2.setNumThreads(1)`、launch 里 `OMP/MKL_NUM_THREADS=1`，减轻 CPU 负载、少追赶 ⇒ 之后 3/3 无故障。
`closed_loop_metrics.sim_glitch()` 识别 Q0；`run_eval_batch.sh` 遇 Q0 把目录改名 `.glitchN` 留档并重跑（≤3 次），Q0 episode 不进 SR。
⚠️ 评测时不要并行跑 GPU 训练 / 其他重负载：负载 ↑ ⇒ Q0 ↑，且 Q0 率与被测策略相关时会偏置 SR。

---

## 2026-12-02 — 学生路点 → 速度不能按 bspline timestep（0.1 s/点）换算

**症状**：按 0.1 s/点换算，学生飞 1.2–1.5 m/s；教师实际 `target_state` 速度中位 0.77 m/s。
**原因**：L4 路点点距 ≈0.133 m，但教师下发速度 ≈ 点距 / 0.178 s，不是 / 0.1 s（规划路径采样与执行时间参数化不一致，原因未查）。
**修复**：`student_goal_traj_node.py` `~sec_per_point=0.178`（79 条 train、76 025 帧「点距 / target_state 速度」中位，IQR 0.152–0.216）。
（当时怀疑速度诱发 Q0，按 0.178 重跑仍 3/3 故障 ⇒ 速度不是 Q0 的原因，见上条。）

---

## 2026-12-02 — catkin devel 转发脚本用系统 python 启动节点 ⇒ 学生节点 `No module named 'torch'`

**修复**：`student_eval.launch` 的节点加 `launch-prefix="/home/l/miniconda3/envs/dbc241/bin/python3"`（shebang 在 devel 转发脚本里不生效）。

---

## 2026-11-18 — L5 `target_state.csv` 的 `yaw_rate` 列不能当标签

**症状**：ds1 train 保留帧 yaw_rate 标准差 3.9 rad/s，p99 7.2、最大 183 rad/s；CERLAB `desired_angular_velocity` 只有 0.5 rad/s。
**原因**：`record_teacher_layers.py` `_on_target` 用相邻两条 target 消息的 yaw 差 / 时间差算；消息间隔极短且 target yaw 会跳变（换目标等），差分爆炸。
同一列也用在 `index.csv` 的 `is_turning`（虽有 `yaw_rate_max=3.0` 过滤）⇒ 之前报的「转向占比 25.2%」口径偏噪。
**处置**：`ds1_seq_dataset.load_action` 改用 `S_state/pose.csv` 实际 yaw 的 ±0.1 s 中心差分，限幅 ±3：p99 1.53 rad/s。采集节点不改（已采数据照旧，离线重算即可）。
**预防**：凡是在线差分出来的量，用前先看分布的 p99 / max 是否物理可能。

---

## 2026-11-18 — C3 泄露门槛（ImageNet ≥0.98）在白墙画面上误报

**症状**：ds1 val（floorplan3）→ train 近重复率 13.7%，远超 2% 门槛；但 floorplan3 与所有训练图都不是同一张图。
**原因**：近重复帧都是正对白墙 / 空地面的无纹理画面（灰度 std 中位 17 vs 其余 47），任何地图都长一样；
近重复对的标签并不比普通近邻对更接近（0.41 vs 0.36 m）⇒ 不是 T8 的「同地点背标签」泄露。训练族之间互查也有 2.6–3.2%。
**处置**：门槛不改；评价主口径去掉这些帧（val-clean），全集作副口径，两者判定不一致则作废。
**预防**：新 split 跑 C3 时同时看近重复帧的纹理和近邻来自哪张图；跨地图的近重复先怀疑无纹理，同地图的才按泄露处理。

**附**：`t25_l3_offline.py` 的 episode 名带 `ds1/` 前缀时输出路径会多一级目录而崩溃——ds1 一律用 `--raw-root data/raw/ds1` + 裸 episode 名。

---

## 2026-11-11 — 教师（gp=off）从出生点出发的第一条腿被墙挡时锁死

**症状**：ds1 batch1 里 floorplan2-dyn12 r06、building-4f r01 从出生点起连续 5 个目标 STUCK，到达率 <2/3。
真值路线存在，绕行比也不大（1.08–1.14）。
**原因**（相关，未验证机制）：直线被墙挡的腿 9/16 STUCK、不挡的 1/138；失败集中在第一条腿（7/20）。
推测教师起飞时地图为空，局部规划直冲墙后找不到可行轨迹（teacher.log 有 "Unable to generate a feasible trajectory"）。
**处置**：`make_ds1_goal_sequences.py --first-los 0.5`——第一个目标须与出生点直线通视，否则窗口顺延。其余腿不过滤（保留绕墙示范）。
**预防**：新地图 / 新序列先算第一条腿的直线离墙；绕行比单独用来筛选不够（6/9 vs 2/123，漏掉 floorplan2 那种短墙）。

---

## 2026-11-11 — ds1 验收：存帧率要按飞行段算；仿真器 NaN 实测 23%

**症状**：首轮验收 13/34 条「存帧率 <29」。
**原因**：教师 STUCK 时 B 样条过期 >1 s，采集节点按设计不存帧（标准里写明的空档）；按整条时长算就被拉低。
**修复**：`ds1_acceptance.py` 只在 ≤1 s 的帧间隔上算存帧率；起飞即 NaN 的 episode 离墙为 NaN，不当撞墙判。
**另**：NaN 发生率 10/43 = 23%，高于 T 测试估的 17%；3 条起飞即损坏。机时预算按 25% 重采算。

---

## 2026-11-04 — 真值地图整体平移：Gazebo world 的 `<state>` 位姿覆盖模型定义

**症状**：T26 深度 vs 真值射线，floorplan2 / building_2f / corridor 中位误差 0.36–0.78 m，形状吻合但整体平移；
连带 T23 误判 building_2f「撞墙 0.00 m」、corridor 目标在地图外仍被当作有效目标。

**根因**：Gazebo 存盘 world 末尾 `<state>` 段的 `<model><pose>` 是加载后的真实位姿，覆盖 `<model>` 定义里的 `<pose>`
（floorplan2 差 (−0.34, +0.33)，corridor 差 11.26 m）。`<state><insertions>` 里还有运行时插入的完整模型。
另外 `<collision><pose>` 未计入（corridor 箱子 z=+1）。

**修复**：`parse_world` 用 `<state>`（去掉 `<insertions>`）的模型位姿覆盖定义位姿；合成碰撞体位姿。
**预防**：任何新 world 先跑 T26（深度 vs 真值射线），中位误差应 <0.05 m 再用其真值地图。

---

## 2026-10-28 — box 系列 world 相机不出图；10-22 square_box 数据是翻机后的画面

**现象**：`square_box_dynamic_8`、`floorplan3_box_static` 仅启动仿真时 `/camera/color/image_raw` 就是 `no new messages`
（复测 2/2、1/1）；同一时间 room / floorplan2 / square_dynamic_7 正常 30 Hz。教师深度来自同一相机 ⇒ 地图空、A* 反复失败。
10-22 `ds0_probe__square-box-dynamic-8__v3r01` 有 7390 张图，但第 6000 帧姿态 qx≈-0.47、qy≈0.51（已翻倒），
图像是地面 / 机身 ⇒ 当时的验收结论作废。
**原因**：未查明（sim.log 无报错）。
**处置**：两张 box 图剔除；`t21_cleaning.py` 新增 Q1_tilt（倾角 >30° 删帧）。
**预防**：每条 episode 采集脚本已记录 `_logs/rgb_hz.log`，验收时先看相机频率。

---

## 2026-10-28 — fly.log 行序是乱的（stderr 与 stdout 缓冲不同）

**现象**：`t21_cleaning.py` 第一版按文件顺序解析 fly.log，C4 失败段全部漏判（23 个到达、0 个 STUCK）。
**原因**：`rospy.logwarn`（STUCK/TIMEOUT）走 stderr 不缓冲，`loginfo`（goal i/N）走 stdout 有缓冲。
**处置**：按行内 wall 时间戳重排后再解析（`goal_outcomes`）。任何解析 fly.log 的脚本都要这样做。

---

## 2026-10-28 — 飞行中位姿突然变 (0,0,0)，教师随即 NaN 锁死（与碰撞无关）

**现象**：`ds0_probe__floorplan2-static__t18-g4p4s20-r01` 第 1166 帧起 `/CERLAB/quadcopter/pose` 全为 0（含 z=0），
`target_state` 仍平滑；教师日志随后 `Ran out of pool` → `Path Search Error ... nan` → `Invalid goal position: nan` 循环，
余下 47 个目标全部 STUCK。
**已排除**：碰撞（真值地图离墙 0.9 m，指令无突变）。
**原因**：未查明（仿真/话题层偶发）。10-22 `floorplan3_box_static` 零帧可能同类。
**预防**：`t21_cleaning.py` 新增 Q0_state_glitch：位姿恰为 (0,0,0) 或 odom 速度 NaN 之后的帧全部截断；z<0.5 m 的低空帧另按 Q1 单帧删除。损坏前一帧 target_state 完全正常 ⇒ NaN 源自仿真器无人机插件；
episode 级 QC 应据此标记截断。采集时每条 episode 尽量短（多条短 episode，T11 结论），降低单次故障损失。

---

## 条目模板

```markdown
## YYYY-MM-DD — <一句话症状>

**症状**：报错信息或异常现象
**根因**：
**修复**：
**预防**：以后怎么避免（如果有对应的规则，写进 CLAUDE.md）
```

---

# 已知问题（仍然有效）

## ROS 与 conda 的 Python 冲突 ⭐ 最常踩

**症状**：`roslaunch uav_simulator start.launch` 时 Gazebo 启动但 UAV 模型未生成：

```
[spawn_gazebo_model-N] process has died
ModuleNotFoundError: No module named 'yaml'
```

`/CERLAB/quadcopter/odom` 永远不发布。

**根因**：`spawn_model` 用 `#!/usr/bin/env python3`。conda 激活时 PATH 指向 conda 的 Python 3.13，它没有 PyYAML，也无法 import ROS 的编译扩展（ABI 绑定 Python 3.8）。

**诊断命令**：
```bash
which python3        # 应为 /usr/bin/python3
python3 --version    # 应为 Python 3.8.10
python3 -c "import yaml"
```

**修复**：启动 ROS 前必须 `conda deactivate`。已封装进 `scripts/launch_*.sh`。

**预防规则**：**绝不在 conda 激活状态下启动任何 ROS 节点。**（已写入 `CLAUDE.md`）

---

## `world_name` 无法通过命令行覆盖

**症状**：
```
RLException: Invalid <arg> tag: cannot override arg 'world_name', which has already been set.
```

**根因**：`start.launch` 用 `value=`（编译期常量）而非 `default=` 声明 `world_name`，ROS 禁止命令行覆盖。该文件属于 `uav_simulator`，**不得修改**。

**修复**：`launch_sim.sh` 不再传 world 参数。要换 world 需手动编辑 `start.launch` 的注释行。

---

## `cmd_vel` 在自主飞行期间不发布

**症状**：订阅 `/CERLAB/quadcopter/cmd_vel` 采集教师动作，得到空数据。

**根因**：自主飞行时跟踪控制器发的是加速度指令到 `/CERLAB/quadcopter/cmd_acc`，`cmd_vel` 只有键盘控制才发布。

**修复**：教师控制标签取自 `/autonomous_flight/target_state`（`.velocity` + `.yaw`）。

**预防**：见 `50_records/52_environment.md` §3 的话题角色表。

---

## `yaw_rate` 不是独立话题

**根因**：必须从连续的 `target_state.yaw` 差分得到：`yaw_rate = wrap(yaw[t] − yaw[t−1]) / dt`。

**修复**：采集节点内计算，建议加滑窗滤波降噪。

---

## `bspline_trajectory` 在给目标前不发布

**根因**：`visCB` 只在轨迹消息非空时发布。起飞与悬停阶段（首个目标点之前）该话题静默。

**影响**：这些帧的 traj 标签无效，需过滤。

---

## 原地旋转时 traj 退化 ⭐ 已修复但需继承

**症状**：UAV 原地旋转（不平移）时段的 K 个路点全部冻结在 UAV 自身位置附近，幅值 ≈ 0，但旧的 `valid_traj`（仅查 `dx0 ≥ 0`）判其有效。

**根因**：不平移时 `bspline_trajectory` 不重新发布。

**修复**：`dataset_builder.py` 增加 `traj_magnitude_threshold`（默认 0.02，检查 `Σ(|dx_i|+|dy_i|)` over K），`valid_traj = (dx0 ≥ 0) AND 未退化`，`filter_reason` 增加 `traj_degenerate`。

**注意**：v2 的 builder 必须继承此修复。

---

## workspace source 顺序

**规则**：必须先 source `catkin_ws` 再 source `cerlab_ws`，否则 `tracking_controller::Target` 消息类型解析冲突。

---

## 环境记录曾经有误（2026-09-07 修正）

| 项 | 旧记录 | 实测 |
|---|---|---|
| GPU | GTX 1080 Ti，驱动 535.230.02 | **RTX 2080 Ti，驱动 570.133.07** |
| torch | 2.4.1+cpu | **2.4.1+cu121，CUDA 可用** |

**预防**：环境信息以实测为准，写入 `50_records/52_environment.md` 时附核实日期。

<!-- 新条目追加到下方 -->

---

## 2026-10-22 — `VAR=x cmd | bash script` 的 env 前缀不会传给管道后面的命令

**症状**：采集出的 `metadata.yaml` 里 `world` 字段记成默认值 `corridor_dynamic_9_nohuman`，
而实际跑的是 `floorplan2_static` —— **与 `ep_v2_fp1_001` 当年的标注错误完全同类**。

**根因**：写成了
```bash
WORLD=$WORLD_NAME yes y | bash scripts/launch_collector.sh "$EP"
```
`VAR=x` 前缀只作用于**紧跟它的那条命令**（这里是 `yes`），管道后面的 `bash` 拿不到。

**修复**：
```bash
yes y | WORLD="$WORLD_NAME" bash scripts/launch_collector.sh "$EP"
```

**预防**：
- 采集脚本应当**自己回读实际 world**（例如从 `/gazebo` 参数或 world 文件路径推断），
  而不是依赖调用方传参 —— 同一个错误已经犯了两次
- 每条 episode 采完跑 `scripts/verify_episode.sh`，把 `world` 字段纳入核对

---

## 2026-10-22 — ⭐ 通用目标模式会让地图验收得出完全错误的结论

**症状**：用绕原点的环形目标（`4,0 0,4 -4,0 0,-4 6,2 -6,-2`）验收 11 张地图，
得出的排名与真实可飞性**几乎无关**。换成按几何采样的目标后：
floorplan2 2/6 → **6/6**、floorplan3 4/6 → **6/6**、square_dyn7 0/6 → **6/6**。

**根因**：环形目标隐含假设"自由空间在原点周围"。三类地图直接失效 ——
细长结构（tunnel：x∈[-71,66] 而 y 仅 [-8,0]）目标落在结构外；
有内墙的（floorplan1/4）目标落在墙里；空房间（square_static）目标全可达。

**⚠️ 最危险的一种失败是"看起来最好"**：
`square_static` 只有 4 面外墙、内部空无一物，于是 6/6 到达、41.9 m、
**0 次 collision replan** —— 被排成最佳训练图。
**0 次 collision replan 不是优点，是"没有障碍物可撞"的警报。**

**修复**：`kd_uav/eval/t13_map_geometry.py` 解析 world 的 SDF 几何，
按真实布局采样合法目标（离墙 ≥1.2 m、目标间距 ≥3 m），并算轨迹到墙的距离。

**预防**：
1. **任何跨地图/跨场景的比较，目标或任务必须按各场景的真实几何生成**，不能用一套通用模式
2. **"零异常"要当成警报而不是好消息** —— 先问"是不是根本没触发那个机制"
3. 地图验收必须同时报**离障距离**：>5 m 是空地飞行（没有可学的避障），<1 m 是过紧（教师瘫痪）
4. 解析 SDF 时注意：link 的 `<pose>` 在 `<visual>` **之后**，要先剔掉 collision/visual 子块；
   地板是 `sz` 极小的大 box，必须过滤（否则全图距离为 0）

---

## 2026-10-22 — ⛔ 无人机沉到原点后无法热恢复，只能重启整个仿真

**症状**：飞行中无人机位置变成**正好 (0, 0, 0)**（spawn 原点，不是随机位置），
`/autonomous_flight/target_state` 随即停发，采集静默归零。

**已验证无效的恢复手段**：
1. `rosservice call /gazebo/set_model_state ... z: 0.5` —— 返回 `success: True`，
   但插件每个仿真步都覆盖，odom 仍是 (0,0,0)
2. `rostopic pub /CERLAB/quadcopter/takeoff std_msgs/Empty` —— 无反应
3. 只重启教师（kill + 重新 roslaunch）—— 仍不起飞

**唯一有效**：**重启整个仿真栈**（Gazebo + 教师），且必须在**全新 ROS master** 上起 ——
否则会撞上本文件已记录的"master 残留僵尸注册导致新节点静默退出"。
完整清理：`kill` 所有 `roslaunch`，再 `pkill -9 gzserver gzclient rosmaster`，
确认 `pgrep -x gzserver` 为空后再起。

**预防**：
- 每个 episode 开始前用 `scripts/launch_collector.sh` 的预检（odom z<0.5 中止）
- **长 session 中途也可能沉**（本次是在一次约 11 分钟的话题审计过程中沉的），
  所以采集脚本应当**周期性检查 z**，而不是只在开始时检查一次
- 统一用 `scripts/ros_env.sh` 这段 env，不要临时拼

---

## 2026-10-22 — `pkill -f <模式>` 会杀掉自己的 shell

**症状**：`pkill -f fly_goal_sequence` 执行后整条命令返回 exit 144，自身被终止。

**根因**：当前 shell 的命令行里**包含这个模式串本身**（因为 pkill 的参数就在 cmdline 里），
`-f` 做全命令行匹配，于是把自己也匹配上了。

**修复**：按 PID 精确杀：
```bash
for p in $(pgrep -x python3); do
  tr '\0' ' ' < /proc/$p/cmdline | grep -q fly_goal && kill $p
done
```

**预防**：任何 `pkill -f` 都先用 `pgrep -af` 看一眼匹配到了谁。

---

## 2026-10-06 — ⭐⭐ 近邻分析比对了两个有重叠的集合，"一致性"其实是泄露本身

**症状**：T4 第一版比较 v002 **val → train** 的视觉近邻，得出"高相似度对里 78.1% 符号相同、
仅 21.9% 的近邻是直飞 → 标签基本一致，M2 不成立"。据此一度判为"学习/表征问题"。

**根因**：val 的 `ep_test_006` 与 train 的 `ep_test_007` **走了同一段走廊**。
两个集合有重叠时，匹配上的帧动作当然一致 —— **这恰恰就是数据泄露本身，不是"标签一致"的证据**。
换成"训练集内部跨 episode"（排除同 episode）后，同一阈值下结论完全反转：

| | val→train（被污染） | train 内跨 episode（正确，T9） |
|---|---|---|
| 近邻符号相同（sim≥0.95） | 78.1% | **0.0%** |
| 近邻是"直飞" | 21.9% | **100.0%** |

**修复**：`kd_uav/eval/t9_action_ambiguity.py` 强制排除同 episode；
`t4_neighbor_conflict.py` 改用 `--query-dataset` 指向**独立采集的新测试集**，转为泄露核查工具。

**预防**：**任何近邻 / 相似度 / 一致性分析，先问"这两个集合是否有重叠"。**
有重叠时，测出的"一致"是重叠的函数，不是规律的函数。
排除同 episode、同轨迹、同地图是最低要求。已废结论保留在 `results/figures/T4/` 作为记录。

---

## 2026-10-06 — v002 的 val 存在 13.6% 视觉泄露，历史指标被抬高 ~2.3 倍

**症状**：三个 v1 学生在 v002 val 上的转向幅值比 0.25–0.45，看起来"转向幅度不足"；
换到独立采集的 T-far 测试集后掉到 0.14–0.27，**Pearson r 从 0.455 崩到 0.073，R² 全面为负**。

**根因**：val 的 `ep_test_006` 与 train 的 `ep_test_007` 同走廊，
**13.6% 的 val 帧（转向帧 32.9%）**在 train 里有余弦相似度 ≥0.98 的近邻。
模型表现是相似度的阶梯函数（≥0.98 档漏检率 0%，0.85–0.90 档 60%）
—— 高分来自**检索**，不是推理。

**修复**：新采三级测试集（T-near / T-mid / T-far），**以 T-far（泄露 0.00%）为唯一可信口径**。
`41_diagnostics.md` §T8 已重写 v1 基线；G1 判据标记失效待重标定。

**预防**：
1. **按 episode 划分不足以防泄露** —— 必须按**地图 / 走廊段**划分，或显式核查近重复率
2. 任何新 split 上线前跑一次泄露核查（门槛：≥0.98 近重复率 < 2%），
   脚本见 `kd_uav/eval/t4_neighbor_conflict.py`
3. **幅值比不能单独报**：SelfRedWP 在 T-far 幅值比最高（0.273）而 r 最低（0.022）。
   已写入 `40_experiments.md` §4.1：跨臂比较必须幅值比 + 相关系数同时报

---

## 2026-09-22 — 用训练好的 backbone 量数据冗余，会把冗余低估一倍

**症状**：同一份 v002 train、同一个阈值 0.98，去重后的压缩倍数差一倍：
训练后 backbone **1.34×**，未微调的 ImageNet backbone **2.28×**。

**根因**：训练后的 backbone 已经背下训练集（T1 实测 last ckpt 训练集 yaw MSE 0.0009），
会**人为拉开近重复帧的表征距离**，让真正重复的帧看起来不像。用它量冗余是循环论证。

**修复**：T7 / T4 / T9 的所有近邻与相似度分析一律改用**未在本数据集微调的 ImageNet backbone**。

**预防**：**凡是"用模型的特征去评判它自己的训练数据"的分析，都必须用未微调的特征。**
包括：冗余度、近邻一致性、泄露核查、难样本挖掘。

---

## 2026-09-22 — 跨 world 采集产出 0 帧（`ep_v2_fp1_001`）✅ 根因已确认

**症状**：rosbag 正常落盘 **5.5 G**、`metadata.yaml` 记 `n_goals: 19`，
但 **7 个 CSV 全部只有表头、`images/` 为空、`total_frames: 0`**。

**根因（2026-10-22 用 rosbag 核实）**：
无人机在更早一次坠机后沉到地面 (0,0,0)，教师无法规划，所有目标判 STUCK，
`/autonomous_flight/target_state` 停发 → 采集节点的同步器永远凑不齐一帧 → 零输出。

bag 内容是决定性证据：

| 话题 | 消息数 |
|---|---|
| `/camera/color/image_raw` | **6349** ← 相机正常 |
| `/dynamicNavigation/bspline_trajectory` | 6413 ← 规划器在发 |
| `/CERLAB/quadcopter/odom` / `pose` | 5658 / 6205 |
| `/move_base_simple/goal` | 19 ← 目标确实发出去了 |
| **`/autonomous_flight/target_state`** | **0（整个话题不在包里）** |

⛔ **与 world 切换无关。** 本条目先前推测的"world 参数没传到采集节点"**是错的**：
相机与规划器都在正常工作，`sim_world.launch` 的 world 切换没有问题。
`metadata.yaml` 里记成 `corridor_dynamic_9_nohuman` 只是采集脚本的 `WORLD` 变量当时被硬编码，
**标注错了，不是实际跑错**（实际跑的是 floorplan1）。

**修复**（已在 `scripts/launch_collector.sh` 实装，待端到端验证）：
1. 采集前检查 `/CERLAB/quadcopter/odom`：`z < 0.5` 或位置恰为 (0,0,0) 即判为未起飞，中止并提示复位
2. 采集前检查 `rosparam get /autonomous_flight/use_yaw_control`
3. `WORLD` 改为环境变量传入，不再硬编码

**预防**：
- **"bag 有数据"不等于"采集成功"**。判断采集是否正常，看的是 `target_state` 这类
  **教师决策话题**有没有在发，不是看相机
- 每个 episode 开始前确认无人机**在空中**。坠机后教师不会自动恢复
- ⚠️ **仍未端到端验证**：跨 world 采集至今没有成功过一次。T13 要补这一步

---

## 2026-09-11 — `is_turning` 字段在 v002 数据集里不存在

**症状**：`41_diagnostics.md` 的 T1/T2/T4 与 `40_experiments.md` 的"转向帧分层指标"都按 `is_turning=True` 描述，
但 `data/processed/uav_kd_v002/manifest.csv` 只有 `valid / valid_motion / valid_traj`，npz 里也没有该键。

**根因**：`is_turning` 是 `21_data_spec.md` 为 **v2 数据集**规划的新字段（⭐ v2 新增：|yaw_rate| > 0.15），
v002 是 v1 时期构建的，没有它。文档写作时把"将来会有"当成了"现在就有"。

**修复**：诊断脚本一律离线计算 `|ctrl_body[3]| > 阈值`。
**顺带结论**：v002 的 `|yaw_rate|` 在 **(0.01, 0.30) 区间内没有任何样本**，
所以阈值取 0.15（21_data_spec 定义）与取 0.3（dataset_builder 的 yaw_threshold）得到**完全相同**的子集，
这个超参在 v002 上不需要做敏感性分析。

**预防**：引用数据字段前先 `head -1 manifest.csv`；文档里对"计划字段"标注生效的数据集版本。

---

## 2026-09-11 — 教师的 yaw_rate 是离散信号，不是连续量

**症状**：统计 v002 全部 valid_motion 帧的 `ctrl_body[3]`：

```
唯一取值只有 40 个；  0.000 出现 6301 次（82.3%）
分布空洞：|yaw_rate| 落在 [0.01, 0.30) 区间的样本数 = 0
非零值集中在 ±0.333 / ±0.5 / ±0.75 / ±0.833 / ±1.0 … ±3.0
```

对照：同一批帧的 `vx_b` 有 **1104 个**不同取值（连续）。

**根因**：CERLAB `target_state` 的偏航分量是离散/bang-bang 输出，不是平滑控制量。

**影响**：
1. yaw_rate 维度本质是"**要么不转、要么按量化档位硬转**"的决策信号，与其余三维性质不同
2. 未加权 MSE 在这种 82% 为零的双峰标签上，条件均值即最优解 —— 这是 v1 幅值塌缩现象的直接数学解释之一
3. "整体 yr_std"是被 82% 零标签稀释的指标，**跨臂比较必须用转向帧分层指标**
4. R2 若考虑把 yaw 头改成分类 / 离散化输出，本条是依据

**预防**：新增标签维度时先看唯一值个数，再决定回归还是分类。

---

## 2026-09-11 — v002 的 val split 无法测量转向泛化 ⛔

**症状**：T1 中 val 的"方向正确率"在 55%–88% 之间剧烈波动，且与幅值指标不相关。

**根因**：v002 的 val 只有两条 episode：
- `ep_test_005`（569 帧）：yaw_rate **恒为 0**，一帧转向都没有
- `ep_test_006`（366 帧）：121 个转向帧，**全部是右转（yaw_rate < 0），左转 0 帧**

因此 val 上的 sign_acc 实际只是在统计"模型输出负数的比例"，没有判别力。
训练集也偏：880 个转向帧中 772 个（87.7%）来自 `ep_test_007` 一条 episode，
`ep_test_003 / 004` 完全没有转向帧。

**修复**：val 上只解读幅值比与漏检/误报率，**不解读方向正确率**；T1 结论已注明该 caveat。

**预防（R2 采集必须满足）**：
1. val / test 的转向帧必须**左右转都有**，且分布在 **≥ 2 条 episode** 上
2. 单条 episode 不得贡献超过 50% 的转向帧监督
3. 采集完成后先跑一次分层统计再开训，不要等到诊断阶段才发现

---

## 2026-09-11 — ⭐ 教师从来不会"边飞边转"（`use_yaw_control: false`）

**症状**：v002 的 yaw_rate 只有 40 个取值、82.3% 恰为 0、`[0.01, 0.30)` 区间为空。
统计转向帧的机体速度：

```
转向帧 (|yaw_rate|>0.15, n=1356)：speed 中位数 = 0.0000，speed<0.05 的比例 = 100.0%
直飞帧 (n=6301)                ：speed 中位数 = 0.7061
```

**100.0%，一帧例外都没有。** 转向与平移在数据里是完全不相交的两个集合。

**根因**：`cerlab_ws/.../autonomous_flight/cfg/dynamic_navigation/flight_base.yaml`

```yaml
no_yaw_turning: false
use_yaw_control: false      # ← 这一行
```

`dynamicNavigation.cpp:489` 的三分支：

```cpp
if (not this->useYawControl_){ target.yaw = this->facingYaw_; }      // ← 实际走的
else if (this->noYawTurning_){ target.yaw = <当前朝向>; }
else { target.yaw = atan2(vel(1), vel(0)); }                          // ← 从未执行
```

`use_yaw_control: false` 让"偏航跟随速度方向"的分支**一次都没有执行过**。飞行期偏航角冻结在
`facingYaw_`，转向只来自重规划时 `moveToOrientation()` 的阻塞式原地旋转，角速度恒为
`desired_angular_velocity: 0.5 rad/s` —— 这解释了 yaw_rate 的全部离散性。

**影响**：
1. **学生学不会转弯飞行，因为教师从没演示过**（T1 的泛化失败有一半根源在这里）
2. yaw_rate 本质是三分类（不转 / 左转 / 右转），MSE 回归是错配的
3. 原地旋转时 `bspline_trajectory` 不重发 → `valid_traj` 退化。实测转向帧被丢弃 **26.2%**，
   直飞帧只丢 6.9%，差 3.8 倍 —— TrajKD / JointKD 损失了 1/4 的转向监督
4. 对 A 轴（T6）：原地旋转时 τ 退化而 U 不退化，两层知识的差异建立在教师的这个实现怪癖上，
   **不是"规划层 vs 执行层"的本质区别**，T6 判读时必须扣掉这一项

**修复（已验证，2026-09-11 pilot A/B 实测）**：
不改 CERLAB 源码（CLAUDE.md §1），用 `ros_ws/.../launch/teacher_yaw_control.launch`
在 include 之后覆盖 ROS 参数：

```bash
roslaunch uav_kd_data_collector teacher_yaw_control.launch use_yaw_control:=true
# 日志出现 "[AutoFlight]: Yaw control use is set to: 1" 即生效
```

**5 分钟 A/B（2026-09-22 复测，同 world / 同起点 / 同一 10 目标序列）**，
取**飞行段口径**（speed > 0.3 m/s 且 |yr| ≤ 3，排除悬停与下方的 atan2 低速抖动）：

| 指标 | A：false（= v002 教师） | B：true |
|---|---|---|
| 飞行段帧数 | 10534 | 13238 |
| yaw_rate 唯一值个数 | **1** | **2545** |
| 恰为 0 的比例 | **100.0%** | 59.3% |
| `[0.01,0.30)` 区间帧数 | **0** | **1993** |
| ⭐ **飞行中的转向帧** | **0 帧** | **4134 帧（31.2%）** |
| 转向帧 speed 中位数 | —— | 0.6929 |
| 左 / 右转平衡 | —— | 42.2% / 57.8% |

**A 组飞行段 10534 帧里，转向帧是 0 —— 不是"接近 0"，是精确的零。**
教师在 `use_yaw_control: false` 下**从不边飞边转**，这是确定性事实而非统计倾向。
（全帧口径下 A 组有 3776 个转向帧，但其 speed<0.05 的比例为 **100.0%**，全部是原地旋转。）

**稳定性（5 分钟同序列实测，结论：与 yaw 控制无关）**

| | Trajectory generation fails | Replan for collision | optimizer fail |
|---|---|---|---|
| A: use_yaw_control=false | 3 | 24 | 6 |
| B: use_yaw_control=true | 3 | 23 | 8 |

**两组几乎相同** ⇒ 失败来自这条刻意苛刻的 10 目标序列（含 4 次掉头），
不是 `use_yaw_control` 引入的。开启该参数**不降低教师稳定性**。
（10 个目标中约 3 个未到达，采集时需逐 episode 质检，别把失败段当有效数据。）

**⚠️ 连带缺陷：`atan2(vel_y, vel_x)` 在低速时剧烈抖动**

B 组开启后，目标偏航由 `atan2(vel(1), vel(0))` 决定。UAV 减速时速度矢量方向被噪声主导：

| 速度区间 | \|yr\|>3 rad/s 的占比 | max \|yr\| |
|---|---|---|
| [0.05, 0.20) | **9.97%** | 489 rad/s |
| [0.20, 0.40) | 2.98% | 28 |
| [0.80, 2.00) | 0.43% | 5 |

这不是测量伪影（dt 中位数正常 0.006 s），是该参数的真实副作用。
**采集时必须处理**：按 `speed > 0.3` 分层，或对目标偏航做限幅 / 低通。
本条也是"飞行段口径"这个过滤标准的由来。

**预防**：新数据集采集前，先跑 `scripts/probe_teacher_yaw.py` 确认教师行为，
不要假定教师的默认配置就是想要的行为。

---

## 2026-09-11 — source 顺序：ros_ws 放最后会让 CERLAB 节点起不来

**症状**：`roslaunch` 打印完参数后直接 `No processes to monitor`，节点静默退出，无报错。

**根因**：`source ros_ws/devel/setup.bash` 放在 `cerlab_ws` 之后，会把 cerlab_ws 从
`LD_LIBRARY_PATH` / `PYTHONPATH` / `ROS_PACKAGE_PATH` 里挤掉，节点找不到共享库。
`scripts/launch_collector.sh` 的注释里记过这件事，但没进 issues。

**修复**：三个 workspace source 完之后手动补回（照抄 `launch_collector.sh` 的五行 export）。
**预防**：任何同时用到 cerlab_ws 和 ros_ws 的终端，都用同一段 env 片段，不要临时拼。

## 2026-12-16 — run_eval_batch.sh 续跑时 Q0 留档会撞名

- **现象**：（预防性发现，未实际发生）Q0 重跑时把 episode 移到 `<out>.glitch<try>`，try 每次从 1 开始。续跑同一个 slot 时（bc_s1 r02 在 12-08 已有 .glitch1–3），`mv` 会把新目录塞进已有的 `.glitch1/` 里面。
- **修复**：改为取下一个不存在的编号。

## 2026-12-19 — trajv 干净闭环几乎每次 2.7 m 内仿真器 Q0，扰动组正常（R3-D10/D11）

- 现象：`logs/tv_run.sh` 中训练结束后紧接的干净飞行（r2_ea_trajv_s0/s1，22:04 起），s0 15 次尝试只有 2 次计分、s1 5 次，腿 SR 都是 0，路径长 0–3 m 就 Q0；同一模型随后的 noise / blur / dark 组（23:00 后）正常飞，SR 0.25–0.50。
- 两组 config 只差 `perturb` 键，模型文件同一个（软链接）。
- 待查：同日重飞干净（`logs/tvc_run.sh`，00:50 起）。若重飞正常 ⇒ 首轮是训练刚结束后的仿真/GPU 状态问题，首轮作废、不删；若重飞仍 0 ⇒ 干净输入下 trajv 本身有问题（扰动反而救了它），R3-D10 判别失效。
- **复查结果（01:23）**：同日重飞干净仍为 0（s0 4 次计分 / s1 5 次，共 12 次 Q0）⇒ 不是仿真状态问题，可复现。
- 排除：部署节点干净/扰动两条图像路径相同（只多一次 `perturb.apply`，同为 uint8 → /255）；离线训练集帧上 trajv 干净误差与 TrajKD 相同（w9 0.171 vs 0.165 m）。
- 未解释：为什么只有干净闭环在 0–3 m 内撞（多为起飞后第一个障碍）。没有继续追（支线，R3-D11）。


## 2026-12-19 `pgrep -f` 又把自己的 shell 杀了

- 现象：`P=$(pgrep -f "bash logs/c12_run.sh"); kill $P` 返回 exit 144，命令后半段没执行。
- 原因：Bash 工具把整条命令放进 `bash -c '…'`，命令文本里含有同样的字符串，`pgrep -f` 同时匹配到了调用者自己的 shell。
- 做法：用 `ps -eo pid,args | grep "logs/c12_run.sh" | grep -v grep` 先看，再按 PID 单独 kill；kill 与其他操作分两次调用。
