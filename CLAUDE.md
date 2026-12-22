# CLAUDE.md — 工作规则与文档索引

> 本文件只放**工作规则**和**文档入口**。研究内容、架构细节、实验协议一律在 `docs/` 下。
> v1 版本（678 行，含旧方案实现细节）已归档至 `docs/_archive/2026-09_v1/CLAUDE_v1.md`

---

## 当前状态

| 项 | 值 |
|---|---|
| 阶段 | **R1 末尾 —— ds1 两批采集完成**（train 14 495 / val 2 484 / 走廊 test 4 386 帧）；离线 L3、C3、Omni-View IL 全量（时序对 ω 有收益，T5 r 0.738 vs T1 0.610；E2 排除图像量解释）完成；LC-full 的 FLAT 被 E1 作废（3000 步欠训练）；**闭环评测工具建成、冒烟通过**（最后进展 2026-12-02）。⚠️ 比原计划晚约 6 周，按 `docs/30_plan/31_schedule.md`「2026-12-02 重排」执行 |
| 诊断结论 | **根因 = 输入信息不完备**：前视图像不含决定转向的信息（目标点不可见），`图像 → yaw_rate` 是一对多映射，MSE 必然抹平转向。T1/T4/T7/T8/T9 见 `docs/40_experiments/41_diagnostics.md` §3 |
| ⚠️ 基线被重写 | v002 的 val 有 13.6% 视觉泄露，**历史指标被抬高 ~2.3 倍**。唯一可信口径是 T-far（泄露 0.00%）：BC 幅值比 0.198、r 0.073、R² −0.402 ⇒ v1 "不具备可迁移的转向能力" |
| 采集范围 | ⛔ **旧 v002 走廊数据全部弃用**（不删除，见 §3）。2026-12-19 起按用户指示新采走廊训练数据（13 条，`data/processed/ds1c`，R4-C1，12-20 用户认可）；v2 改为 **6 个非走廊地图族 + 五个知识层全录**。计划见 `docs/20_architecture/21_data_spec.md` §5 |
| 下一个动作 | **2026-12-20：代为决策 R2-D0…D32、R3-D1…D17、R4-C1…C3 已由用户「全部认可」**。全项目实验报告网页 https://claude.ai/artifact/Mc5BUWxiWtXrKQui7cf5j6 （源 `results/figures/report_site/`）。12-19 夜两项任务完成：(1) 第二个任务复现「无法判读」，CtrlKD 模糊不退化 ⇒ 鲁棒性臂级结论撤回；走廊 C4 上 TrajKD 模糊 −0.55，三任务臂间排序翻转（R4-C3），鲁棒性章 v3 改为方法学发现。(2) 走廊：零样本三臂全失败；加 13 条走廊 episode 后 TrajKD 短腿走廊达教师水平 0.722，长腿仍 0.333，CtrlKD 不变。记录见 `30_plan.md` R4-C 节与 R3-D16 块。走廊训练模型 `runs/c3_ds1c`，数据 `data/processed/ds1c`。进展报告 https://claude.ai/artifact/GWFJKnJ1auFvaJSxPZoRui 。⚠️ 评测时不要并行训练 |
| 决策门 | G0 ✅（2026-10-06）。**G1 ✅ 已见场地口径通过（2026-12-08 用户改判，E-a′ 5 种子）**；原走廊口径 ❌ 不通过（2026-12-03）：走廊冻结任务上，学生腿 SR 0.153，直飞空模型 0.167，教师 0.917（`30_plan.md` §G1，`50_log.md` 12-03） |
| 研究定位 | 系统性实证研究：知识层级 × 学生容量 × 扰动鲁棒性 |

---

## 文档索引

**新会话先读 `docs/00_ONBOARDING.md`**（5 分钟建立正确心智模型）。文档地图见 `docs/00_INDEX.md`。

| 想知道什么 | 看哪里 |
|---|---|
| 研究问题、定位、贡献、核心假设 | `docs/10_research/10_research.md` |
| 文献威胁分析、能声称什么 | `docs/10_research/11_related_work.md` |
| 教师系统、学生架构、四个实验臂 | `docs/20_architecture/20_architecture.md` |
| 数据 schema、采集协议、坐标系 | `docs/20_architecture/21_data_spec.md` |
| ⭐ **教师全部数据节点（大白话手册）** | `docs/20_architecture/22_teacher_data_nodes.md` |
| ⭐ **ds1 采集与评价方案（提案，待确认）** | `docs/30_plan/33_ds1_plan.md` |
| 四轮螺旋计划、决策门、风险 | `docs/30_plan/30_plan.md` |
| 逐周排期、周会汇报点 | `docs/30_plan/31_schedule.md` |
| ⭐ **每周汇报材料** | `docs/30_plan/32_weekly_report.md` |
| 实验矩阵、命名、评估协议 | `docs/40_experiments/40_experiments.md` |
| R1 诊断实验 T1–T5 | `docs/40_experiments/41_diagnostics.md` |
| 实验流水账 | `docs/50_records/50_log.md` |
| ⭐ **当日小结（给第二天接手）** | `docs/50_records/53_daily_2026-10-22.md`；10-28 的测试结论见 `50_log.md` 顶部两条 |
| 踩坑记录 | `docs/50_records/51_issues.md` |
| 环境、ROS 话题、启动命令 | `docs/50_records/52_environment.md` |
| 框架图规格（出图用，5 张） | `docs/60_outputs/W0组会/`（总览图 / 实验臂对照 / 学生架构 / 实验设计 / 诊断逻辑） |

---

## 严格规则

### 不可触碰

1. **绝不修改 CERLAB 源码**（`/home/l/cerlab_ws/`）
2. **绝不修改 uav_simulator**（`/home/l/catkin_ws/`）
3. **R1 结束前，绝不删除或移动** `runs/*`、`data/raw/*`、`data/processed/uav_kd_v002`
   —— 诊断实验直接依赖它们（`docs/40_experiments/41_diagnostics.md` §1）
3b. **绝不删除 `valid_motion=False` 的静止/悬停帧。** 它们是**避障训练的数据来源**
   （无人机遇障停下 / 到达目标悬停，两种情况可用 `goal.csv` 的 `goal_dist` 区分）。
   `filter_static` 只能是 `UavKdDataset` **加载时**的开关，绝不在构建期或磁盘上过滤。
   详见 `docs/20_architecture/21_data_spec.md` §4.5

### 研究约束

4. **学生部署时只用前视 RGB 图像 + 相对目标向量**。不得使用教师轨迹、LiDAR、深度、地图、全局位姿
5. 教师信号仅作训练期监督标签
6. **train/val/test 按 episode 划分**，绝不随机分帧
7. `data/raw/` 与 `data/processed/` 严格分离

### 环境

8. **绝不在 conda 激活状态下启动 ROS 节点**（先 `conda deactivate`）
9. ROS 用系统 Python 3.8；训练与数据处理用 conda `dbc241`
10. source 顺序：先 `catkin_ws` 再 `cerlab_ws`

### 实验纪律

11. **跨臂比较只用可比指标**（Ctrl MSE、分层指标、SR/CR、相对退化率），**绝不比 val loss** —— 不同臂的 loss 定义不同
12. 每个配置 **≥ 2 个随机种子**，报告均值±标准差
13. 公平对照的七条红线见 `docs/40_experiments/40_experiments.md` §7，违反任意一条整组作废
14. 失败实验**不删记录**，负结果是本研究的合法产出

### 工作方式

15. 改文件前先说明**改哪些、为什么**
16. 改完列出**所有变更文件** + **可复现的运行命令** + **预期输出**
17. 每次实验后追加 `docs/50_records/50_log.md`；踩坑后追加 `docs/50_records/51_issues.md`
18. **改一件事只改一个文件**：研究方向变 → `10`；进度滑 → `31`；加实验臂 → `40`
19. **产物按实验名分目录**：一律写到 `results/<类型>/<实验名>/`（如 `results/figures/T1/`），禁止散落在 `results/figures/`、`results/tables/` 顶层；脚本必须支持 `--exp`，不硬编码路径。布局见 `docs/40_experiments/40_experiments.md` §6

### 科研判断

20. 涉及**研究假设、实验结果解释、方向/方法选择、novelty 与贡献声称、下一步实验排序**时，**先调用 `research-red-team` skill，不得直接给建议**。
    - 该 skill 的硬规则同时适用于本项目的所有研究讨论：默认不接受用户假设、证据标注 `[因果]/[相关]/[轶事]`、结论必须附 update condition、数值必须实算。
    - 用户的主张站得住时**直接确认**，不得为制造对抗而降级——伪装的批判和迎合一样是失效。
    - 审查结论写回对应文档：决策门 → `docs/30_plan/30_plan.md`；诊断 → `docs/40_experiments/41_diagnostics.md`；方向变更才动 `docs/10_research/10_research.md`。

---

## 已废弃的方向（不要再提议）

| 方向 | 废弃原因 |
|---|---|
| JointKD 作为"提出的方法" | 架构等价于 TCP 减去融合，novelty 归零；降级为消融臂 |
| SelfRedWP | 部署失败，方向已废 |
| TrajKD + Pure Pursuit | v1 已降级为实现注记 |
| Teach-and-Repeat 神经化作为主线 | 撞 VT&R，超时间预算；仅保留在动机段落 |
| 卖通用预训练模型 | 需 zero-shot 跨场景泛化，数据量不支持 |
| 追求极限压缩率 | Tiny-PULP-Dronet 已压至 2.9 kB，不在此竞争 |

详见 `docs/10_research/10_research.md` §7。
