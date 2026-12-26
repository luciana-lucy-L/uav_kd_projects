# UAV Knowledge Distillation Project

**从可分解的经典自主飞行系统向轻量单目视觉导航策略的知识蒸馏**

> 状态更新：2026-12-26（R1–R5 完成，R6 实验完成：恢复次数比较 + 不撞墙尝试未成，待定是否继续） · 详细文档见 [`docs/00_INDEX.md`](docs/00_INDEX.md)

---

## 一句话

用 CERLAB 经典自主飞行栈（感知 + B样条规划 + 跟踪控制）作为**可分解的教师**，系统研究：**它内部的哪一层知识最值得蒸馏给资源受限的单目视觉学生，以及这个答案如何随学生容量和输入扰动而变化。**

---

## 研究设计

### 三个轴

| 轴 | 管什么 | 取值 |
|---|---|---|
| **A. 知识层级** | 训练时教师给什么监督信号 | 四个"臂"，见下 |
| **B. 学生容量** | 学生网络多大（压缩） | MobileNetV2-1.0（全尺寸）/ ShuffleNetV2-0.5 / MobileNetV3-small |
| **C. 扰动鲁棒性** | 评估时给输入加什么扰动 | 干净 / 高斯噪声 σ=0.08 / 模糊 4 px / 变暗 ×0.4（闭环） |

**A × B = 训练网格**（每格一次训练）；**C 是评估维度**（不增加训练次数）。

### A 轴的四个"臂"

**"臂" = 对照实验的一组。同一个学生网络，用不同的教师知识去训练，然后比。**
所有臂共用完全相同的网络结构、数据、划分、优化器、部署接口 —— **唯一差别是教师给什么监督信号**。

臂的划分对应**教师的模块**：

```
CERLAB 教师                        对应的臂
────────────────────────────────────────────────
感知 → 深度/占据栅格/动态障碍  →  ✖ 不纳入（future work）
 ↓
规划 → B样条轨迹 τ             →  TrajKD
 ↓
控制 → 控制序列 U              →  CtrlKD
 ↓
最终动作 u                     →  BC（无蒸馏基线）

        规划 + 控制             →  JointKD
```

| 臂 | 教师给什么 | 直觉 |
|---|---|---|
| **BC** | 最终动作 `u_t` | "教师**做了**什么" |
| **TrajKD** | 轨迹 `τ` + 动作 | "教师**打算走**哪条路" |
| **CtrlKD** | 未来 H 步控制序列 `U` | "教师接下来**一连串**怎么操作" |
| **JointKD** | `τ` + `U` | 规划 + 执行组合 |

✖ **不设感知层臂**：教师虽有感知层输出，但本研究有意限定在规划层与执行层，感知层留作 future work（[`docs/20_architecture/20_architecture.md`](docs/20_architecture/20_architecture.md) §3.2）。

**核心假设**：结构化的教师知识（轨迹 / 控制序列），相比纯动作模仿，让小容量学生在压缩后与受扰动时退化得更慢。

**为什么只有本研究能问这个问题**：经典教师是模块化的，中间产物（轨迹、控制序列）语义清晰、可分别摘取。神经教师（RL 策略、特权网络）内部没有"规划层"可摘。

### 教师 / 学生

| | 教师（CERLAB） | 学生（部署时） |
|---|---|---|
| 深度 / 点云 / 地图 / 全局位姿 | ✅ | ❌ |
| 前视 RGB | ✅ | ✅ |
| 目标 | 绝对坐标 | 仅**机体系相对目标向量** |
| 输出 | 轨迹 τ + 控制指令 u | `[vx_b, vy_b, vz_b, yaw_rate]` |

---

## 当前进度（2026-12-22）

| 轮次 | 主题 | 状态 | 结论（一句话） |
|---|---|---|---|
| **R1** | 诊断 + 地基 | ✅ 完成（G0 10-06，G1 12-08） | v1 不会转向的根因 = 输入信息不完备（目标不可见）；加相对目标向量后，ds1 采集完成（train 14 495 / val 2 484 / test 4 386 帧）。G1 按已见场地口径通过：E-a′ 学生腿 SR 0.369，直飞空模型 0，教师 0.556 |
| **R2** | 知识层级（四臂） | ✅ 完成（G2 12-17） | **部分有差异**：多步监督（CtrlKD / TrajKD / JointKD）优于单步 BC（+0.16–0.24）；L4（轨迹）与 L5（控制序列）无可测差异；JointKD 好坏取决于部署哪个头。接口解释已被排除 |
| **R3a** | 压缩（容量轴） | ✅ 完成（12-18） | **无稳定的知识 × 容量交互**：ShuffleNetV2-0.5 上的差异在 MobileNetV3-small 上不复现；MNv3-small（参数 43%、CPU 快 2.6 倍）两臂都保住全尺寸成绩 |
| **R3b** | 鲁棒性（扰动轴） | ✅ 完成（12-19，4 种子） | E-a′ 上 CtrlKD 在噪声 / 模糊 / 变暗下稳定退化，路径输出的臂更稳；但第二个任务与走廊上排序翻转 ⇒ 章节写成方法学发现：扰动效应由少数关键障碍处的左右选择决定 |
| **R4-C** | 走廊地图 | ✅ 完成（12-20） | 零样本全部失败；加 13 条走廊示范后 TrajKD 短腿走廊 0.722（= 教师），长腿 0.333，CtrlKD 不变 |
| **R5** | 提高 TrajKD 闭环成功率 | ✅ 实验完成（12-23） | 深度辅助损失、迷你 DAgger 未过多种子筛查（暂停）。**卡住恢复规则**（后退 → 转向 60° → 前推）：E-a′ 0.45 → 0.57、ea2 0.12 → 0.78、未见走廊 C2 0.58 → 0.95，均 5/5 种子、无害。四臂全加恢复后 E-a′ 0.47–0.58，**BC 不再落后**（G2「KD > BC」须限定为无恢复层时）；L4 ≈ L5 不变。消融：只后退就够，只转向不够。是系统层改进，不是蒸馏方法 |
| **R6** | 恢复次数比较 + 不撞墙尝试 | ✅ 实验完成（12-26） | 新指标：自主到达率、恢复次数 / 到达段。只后退 = 完整恢复（E-a′ 0.63 / 0.59，C2 0.98 / 0.94）。C2 上四臂加恢复 0.24–0.35 → 0.81–0.93，开恢复 KD 仍不优于 BC（两任务一致）；L4 ≈ L5 开恢复时任务依赖（C2 TrajKD − CtrlKD +0.12）。卡住 89% 在墙端、训练集墙端帧 0.35%；墙端示范（M2 −20%）与几何安全损失（M1 +24%）都没把接触降一半，RL 未开始，待用户定 |

决策记录 `results/figures/r5/decisions.md` R5-D24–D29；报告 https://claude.ai/artifact/9uB6rfpfmG55iVQzzfUpxW 。
决策记录 `results/figures/r6/decisions.md` R6-D1–D13；报告 https://claude.ai/artifact/CuAxrTai3bkdMMDr67SEWF 。

**下一个动作（待用户定）**：(1) 只后退版跑 E-a′ 整趟 + C2，与完整恢复比（约 4 h）；(2) 四臂在 C2 上开恢复，检验「开恢复后 KD 不优于 BC」是否跨任务（约 6 h）；(3) 改写论文 G2 章；随后写作（W19 补跑 + 论文主体，W20–21 定稿）。

全部实验的图文报告：`results/figures/report_site/`（E01–E27，中英双语）。论文草稿：`docs/60_outputs/thesis_draft/`。代为决策的记录：`results/figures/r2_arms/decisions.md`（R2-D0…D32、R3-D1…D17，用户 12-20 全部认可）、`results/figures/r5/decisions.md`（R5）。

---

## 目录结构

```
uav_kd_project/
├── README.md              本文件（一页现状）
├── CLAUDE.md              工作规则 + 文档索引
├── docs/                  全部文档（见 docs/00_INDEX.md）
│   ├── 10_research/           研究问题、文献威胁分析
│   ├── 20_architecture/       教师/学生/四个臂、数据规格
│   ├── 30_plan/               四轮计划、逐周排期、周会汇报
│   ├── 40_experiments/        实验矩阵、评估协议、R1 诊断
│   ├── 50_records/            实验日志、踩坑、环境话题
│   ├── 60_outputs/            框架图规格、论文素材
│   └── _archive/              v1 历史版本（只读）
├── kd_uav/                Python 训练包
├── configs/               YAML 配置（arms / capacity）
├── ros_ws/src/            ROS 包（采集 / 部署 / 评估）
├── data/raw|processed/    原始 / 处理后数据
├── runs/                  训练输出
├── results/               表格 / 图表 / 部署记录
├── scripts/               启动脚本
└── legacy/                v0 的状态式 BC 存档（非正式基线）
```

---

## 外部依赖（不可修改）

| 依赖 | 路径 | 作用 |
|---|---|---|
| CERLAB Autonomy Stack | `/home/l/cerlab_ws/src/CERLAB-UAV-Autonomy/` | **教师系统** |
| UAV Simulator | `/home/l/catkin_ws/src/uav_simulator/` | Gazebo world 与 UAV 模型 |

---

## 快速开始

```bash
# 环境（训练）
source ~/miniconda3/etc/profile.d/conda.sh && conda activate dbc241

# 环境（ROS）—— 必须先 conda deactivate
source ~/miniconda3/etc/profile.d/conda.sh && conda deactivate
source /home/l/catkin_ws/devel/setup.bash
source /home/l/cerlab_ws/devel/setup.bash
```

完整启动序列、话题映射、常用命令见 [`docs/50_records/52_environment.md`](docs/50_records/52_environment.md)。

---

## 时间线

2026-09-07 → 2027-01-31（21 周）。12-02 因 R1 滑动约 6 周重排；此后 R2、R3（压缩 + 鲁棒）、走廊 R4-C 在 12-08 – 12-20 完成，R5 为计划外的成功率改进。剩余：W19 补跑 + 论文主体，W20–21 定稿。
详见 [`docs/30_plan/30_plan.md`](docs/30_plan/30_plan.md) 与 [`docs/30_plan/31_schedule.md`](docs/30_plan/31_schedule.md)。
