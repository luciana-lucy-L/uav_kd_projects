# 实验日志（v2）

> 层级：记录层。**每次实验后追加。新条目放在最上面（倒序）。**
> 版本：v2 起始于 2026-09-07。v1 的实验记录见 `_archive/2026-09_v1/04_experiment_log.md`（方法论已废，仅作历史证据引用）
> 记录规范见 `40_experiments/40_experiments.md` §6

---

## 条目模板

```markdown
## YYYY-MM-DD — <臂>_<容量> / <任务名>

**轮次**：R? / W?
**目的**：一句话说明这次要回答什么问题

**配置**：`runs/<path>/config.yaml`
**命令**：
```bash
<可复现的完整命令>
```

**结果**：
| 指标 | 值 |
|---|---|
| ... | ... |

**观察**：异常、意外、值得注意的现象

**结论 / 下一步**：对研究问题的影响，是否触发决策门判定
```

---

## 记录纪律

1. **每次训练和每批部署都要记**，包括失败的
2. 失败的实验**不要删除记录** —— 负结果是本研究的合法产出
3. 触发决策门（G0/G1/G2/G3）时，判定结果必须写进日志并注明依据
4. 进度滑动时在日志中记录原因，同步更新 `30_plan/31_schedule.md` 的进度追踪表
5. 跨臂比较只用 `40_experiments/40_experiments.md` §4.1 规定的可比指标

---

# 日志正文

## 2026-12-17 — 压缩探针第一轮（从头训练）/ 碰撞原因支线 / 第二轮排队

**轮次**：R2 交付物（压缩探针）+ 支线。用户生病，授权代为决策；决定见 `results/figures/r2_arms/decisions.md` R2-D19…D24。

**命令**：`bash logs/cp_run.sh`（训练 19:13–20:07，闭环 20:08–22:55）；支线诊断 `python kd_uav/eval/r2_contact_diag.py`；支线干预 `logs/side_run.sh`（22:53 起）；第二轮 `logs/cp2_run.sh`（排在支线之后）。

**成本**（GoalArmPolicy，224×224，CPU 2 线程）：MNv2-1.0 2.58M 参数 / 300 MMAC / 15.8 ms；MNv2-0.35 0.75M / 58 / 7.7 ms；ShuffleNetV2-0.5 0.63M / 40 / 7.6 ms。

**闭环结果（E-a′，2 种子 × 5 次，exclude 规则；参照：预训练 α=1.0 TrajKD 0.369、CtrlKD 0.367）**：

| 组 | s0 | s1 | 合计 | G1 |
|---|---|---|---|---|
| TrajKD α=1.0 从头 | 0.00 | 0.00 | 0/54 | FAIL |
| TrajKD α=0.35 从头 | 0.07 | 0.00 | 2/54 | FAIL |
| CtrlKD α=1.0 从头 | 0.30 | 0.00 | 9/60 = 0.15 | FAIL |
| CtrlKD α=0.35 从头 | 0.00 | 0.07 | 2/48 | FAIL |

**观察**：
- 从头训练连 α=1.0 对照都失败 ⇒ 第一轮读不出宽度效应（R2-D23）。
- 离线留出 test_static：从头模型 E1 0.18–0.22，预训练 0.23–0.25（从头反而更好），闭环却崩 ⇒ 离线留出指标不预测闭环 [相关]。
- 部署日志：从头 TrajKD 的计划横向发散（w9 横向 sd 2.29 / 1.19 / 1.58 m，预训练 0.90 m）⇒ 候选解释：闭环偏离训练分布后，从头特征外推失控 [相关]；未排除：从头训练 9000 步欠收敛（训练集 latR 低于预训练）。
- 支线：所有学生都碰墙（教师不碰）；碰前 1 s 的计划 96–100% 穿墙，详见 `41_diagnostics.md` §7。

**R3 离线扰动矩阵**（`python kd_uav/eval/r3_offline_perturb.py --exp r3_offline_perturb --runs ...`，test_static，s0/s1 平均；`results/tables/r3_offline_perturb/test_static.csv`）：dP1（τ=1 s 计划位置随扰动的位移中位数，m）在 noise:2 下 BC 0.34 / TrajKD 0.28 / JointKD·路径头 0.25 / CtrlKD 0.20；blur:3 下 TrajKD 0.26 / JointT 0.18 / BC 0.17 / CtrlKD 0.14；亮度、对比度影响小（≤ 0.15）。离线 latR 在 noise:3 下升到 0.7（随机横向），不能当鲁棒性指标。⇒ 闭环条件定为 noise:2 + blur:3（R3-D2，`logs/r3_run.sh`）。

**支线结果（23:57）**：横向 ×2 让三臂贴墙帧比例全部上升（JointT 0.24→0.65、BC 0.34→0.46、Traj 0.004→0.48），SR 无改善 ⇒ 按预写 update condition 放弃「绕障幅度不足」，支线结束（`41_diagnostics.md` §7.1）。

**压缩探针第二轮（`logs/cp2_run.sh`，训练 00:00–00:12，闭环至 01:31）**：ShuffleNetV2-0.5（ImageNet 预训练，0.63M 参数 / 40 MMAC）。exclude 规则：CtrlKD 10/54 = 0.185（s0 0.33 / s1 0.07），TrajKD 3/54 = 0.056（s0 0 / s1 0.13），都 FAIL G1（c）。离线 test_static latR CtrlKD 0.40/0.44、TrajKD 0.27/0.25（都不低于 MNv2-1.0）——离线再次不预测闭环。分层 bootstrap（`python3 kd_uav/eval/g3_bootstrap.py`）：CtrlKD − TrajKD +0.13，95% CI [−0.08, +0.33]；交互 +0.13，CI [−0.13, +0.41]，不显著。⇒ 补 s2、s3（`logs/cp3_run.sh`，R2-D27），排到 G2 判别实验之后、R3 之前。

**G2 判别实验（`logs/g2t_run.sh`，01:31–02:13）**：CtrlKD s0/s1 原模型、部署只取第 1 步速度并保持（`deploy_head: ctrl1`）：19/54 = 0.352（0.38 / 0.33），PASS。`python3 kd_uav/eval/g2_bootstrap.py`：ctrl1 − BC +0.163 [+0.019, +0.310]；CtrlKD − ctrl1 +0.015 [−0.062, +0.089]。⇒ BC 输在训练信号而非部署接口，G2「部分有差异」维持（30_plan G2，R2-D28）。

**压缩第三轮（`logs/cp3_run.sh`，02:13–03:40）**：ShuffleNet 补 s2、s3。4 种子：CtrlKD 30/114 = 0.263（0.33/0.07/0.33/0.33，G1 FAIL：(c) 差 0.015），TrajKD 10/114 = 0.088（0/0.12/0.23/0）。`python3 kd_uav/eval/g3_bootstrap.py`：CtrlKD − TrajKD +0.175 [−0.004, +0.325]；交互 +0.178 [−0.050, +0.395]，P(≤0) = 0.059。⇒ 交互趋势边缘（R2-D29）；对照 `logs/cp4_run.sh`（新脚本训全尺寸 TrajKD）排在 R3 后。

**R3 闭环 noise:2（`logs/r3_run.sh`，03:40–06:43）**，与同种子（s0,s1）干净结果比，`python3 kd_uav/eval/r3_bootstrap.py noise2`：

| 臂 | 干净 | noise:2 | Δ [95% CI] | 贴墙帧 | 卡住帧 | 计划长度中位 (m) |
|---|---|---|---|---|---|---|
| BC | 0.117 | 0.296（0 / 0.53） | +0.18 [−0.20, +0.50] | 0.51 → 0.20 | 0.71 → 0.44 | 1.18 → 0.71 |
| CtrlKD | 0.383 | 0.146（0.17 / 0.11） | **−0.24 [−0.34, −0.17]** | 0.44 → 0.02 | 0.49 → 0.68 | 1.26 → 1.12 |
| TrajKD | 0.367 | 0.375 | +0.01 [−0.50, +0.38] | 0.32 → 0.33 | 0.56 → 0.56 | — |
| JointKD·路径头 | 0.389 | 0.483 | +0.09 [−0.06, +0.22] | 0.25 → 0.22 | 0.41 → 0.39 | 1.36 → 1.46 |

- 只有 CtrlKD 显著退化（离线矩阵里 CtrlKD 反而最稳，dP1 0.20）⇒ 离线扰动指标同样不预测闭环。
- 「噪声带来随机抖动、帮助脱困」被排除：计划逐帧变化不变（BC 0.148→0.144，CtrlKD 0.086→0.080）。
- 观察到的机制 [相关]：噪声改变各臂的「激进程度」——BC 计划变短（飞慢、少贴墙、少卡住 ⇒ SR 反升）；CtrlKD 几乎不再贴墙但卡住更多（停在墙前）。⇒ 闭环 SR 的变化混合了「看不清」和「飞得慢更安全」，不能直接读成鲁棒性。
- 地板效应：BC 干净时只有 0.12，退化空间小，H1（结构化知识退化更慢）在 BC 对照上不可检。

**R3 闭环 blur:3（06:43–09:27）**，`python3 kd_uav/eval/r3_bootstrap.py blur3`：

| 臂 | 干净 | blur:3 | Δ [95% CI] | 贴墙帧 | 卡住帧 | w9 前向 / 横向中位 (m) |
|---|---|---|---|---|---|---|
| BC | 0.117 | 0.417（0.33 / 0.50） | **+0.30 [+0.10, +0.47]** | 0.51 → 0.22 | 0.71 → 0.48 | +0.65/0.71 → +0.83/0.56 |
| CtrlKD | 0.383 | 0.033（0 / 0.07） | **−0.35 [−0.45, −0.23]** | 0.44 → 0.51 | 0.49 → 0.80 | +0.49/0.62 → +0.31/0.81 |
| TrajKD | 0.367 | 0.583（0.67 / 0.50） | +0.22 [−0.17, +0.58] | 0.32 → 0.09 | 0.56 → 0.35 | +1.21/0.98 → +1.31/0.44 |
| JointKD·路径头 | 0.389 | 0.567（0.63 / 0.50） | **+0.18 [+0.04, +0.32]** | 0.25 → 0.22 | 0.41 → 0.32 | +1.13/0.53 → +1.14/0.57 |

- 模糊让三臂变好、只有 CtrlKD 变差 —— 反常。训练图是无损 PNG ⇒ 排除压缩平滑。候选：模糊去掉了被过拟合的高频纹理 [未检验]；或仿真器随日期漂移（干净结果来自 12-08/12-16）。判别实验 `logs/r3b_run.sh`（R3-D4）。
- CtrlKD 在两种扰动下都是唯一显著退化的臂，与压缩轴上「CtrlKD 最抗压缩」方向相反 ⇒ 容量轴与扰动轴的臂排序不一致 [相关]。

**对照：新脚本全尺寸 TrajKD（`logs/cp4_run.sh`，09:27–10:21）**：0.537（s0 0.67 / s1 0.375）。交互（合并 7 种子参照）+0.244，95% CI [+0.005, +0.454] ⇒ G3 暂定读数「边缘显著，L5 更抗压缩」（30_plan G3，R2-D30）。

进展报告（12-17～18）：https://claude.ai/artifact/GWFJKnJ1auFvaJSxPZoRui

**R3B 判别实验（`logs/r3b_run.sh`，10:22–13:05，R3-D4 → R3-D5）**：
- **BC 干净同日重飞**：0.117（0.133 / 0.10），与 12-16 原值逐种子完全相同（Δ +0.00 [−0.15, +0.15]）⇒ **仿真器漂移排除** [因果：同模型同仿真重跑]。「模糊让 BC 变好」保留：blur:3 vs 重飞 +0.30 [+0.12, +0.45]。
- **blur:2 剂量反应**（vs 干净，s0,s1 × 5）：

| 臂 | 干净 | blur:2 | Δ [95% CI] | blur:3 Δ | 贴墙帧（干净→b2→b3） |
|---|---|---|---|---|---|
| BC | 0.117 | 0.450（0.50 / 0.40） | **+0.33 [+0.15, +0.48]** | +0.30 | 0.50 → 0.27 → 0.22 |
| CtrlKD | 0.383 | 0.222（0.42 / 0.07，s0 只 4 次） | −0.16 [−0.38, +0.13] | −0.35 | 0.44 → 0.25 → 0.51 |
| JointKD·路径头 | 0.389 | 0.617（0.60 / 0.63） | **+0.23 [+0.10, +0.33]** | +0.18 | 0.25 → 0.11 → 0.22 |

- 读法：BC / JointT 的改善在 σ=2 px 就已饱和（b2 ≈ b3），不是渐进剂量反应；CtrlKD 的退化是渐进的（b2 不显著，b3 显著）。BC 贴墙帧随模糊单调下降（0.50→0.27→0.22），计划撞墙比例 0.86→0.78→0.72 ⇒ 模糊让计划本身更少往墙里走 [相关]。
- 仍区分不了：(a) 模糊去掉被过拟合的高频纹理；(b) 模糊把输入推离训练分布，策略退回「更直、更少横向」的默认风格，恰好适合本任务。判别需「训练时模糊增强」或换任务，成本高，属支线，暂不做（R3-D5）。
- 诊断表：`results/tables/r3b_contact_diag/`。

**下一步（队列）**：`cp5_run.sh`（MobileNetV3-small × TrajKD/CtrlKD × 4 种子，13:05 开始训练）。

**第二个压缩点（`logs/cp5_run.sh`，13:05–15:58，R2-D31 → R2-D32）**：MobileNetV3-small ImageNet 预训练。TrajKD 0.450（0.33/0.33/0.57/0.57）、CtrlKD 0.333（4 种子全 0.33），两臂两规则 G1 均 PASS。相对全尺寸：TrajKD +0.02 [−0.16, +0.21]，CtrlKD −0.03 [−0.10, +0.00]。交互（合并参照）−0.05 [−0.25, +0.14] ⇒ **G3 暂定读数撤回**（30_plan G3）。TrajKD MNv3s − ShuffleNet +0.36 [+0.20, +0.52] ⇒ ShuffleNet 上的交互更像架构效应。

**压缩 × 扰动交叉点（`logs/xp_run.sh`，16:00–18:45，R3-D6 → R3-D7）**：MNv3s TrajKD / CtrlKD × s0,s1 × 5 × {noise:2, blur:3}，exclude 规则，相对同种子干净：

| 臂 | 骨干 | 干净 | noise:2 Δ [95% CI] | blur:3 Δ [95% CI] |
|---|---|---|---|---|
| CtrlKD | MNv2-1.0 | 0.383 | −0.24 [−0.34, −0.17] | −0.35 [−0.45, −0.23] |
| CtrlKD | MNv3-small | 0.333 | −0.23 [−0.33, −0.05] | −0.33（4 次全 0；CI 退化） |
| TrajKD | MNv2-1.0 | 0.367 | +0.01 [−0.50, +0.38] | +0.22 [−0.17, +0.58] |
| TrajKD | MNv3-small | 0.333 | −0.17（两种子都 0.17；CI 退化） | −0.07 [−0.33, +0.17] |

- 容量 × 扰动（Δ压缩 − Δ全尺寸）：CtrlKD noise +0.00 [−0.17, +0.21]、blur +0.02 [−0.10, +0.12]；TrajKD noise −0.18 [−0.54, +0.33]、blur −0.28 [−0.73, +0.25] ⇒ 都不显著。
- 臂 × 扰动（ΔTrajKD − ΔCtrlKD）：blur 全尺寸 +0.57 [+0.17, +0.92]、MNv3s +0.27 [0.00, +0.50]；noise 全尺寸 +0.25 [−0.28, +0.63]、MNv3s +0.07 [−0.12, +0.17]。
- 读法：**CtrlKD 在两种骨干上对扰动的退化几乎相同，复现了 R3 的结果** [因果：同一模型只换输入扰动；两个骨干独立复现]。但 MNv3s 在 blur 下已到 0（地板），「退化相同」部分被地板决定。模糊下 TrajKD 优于 CtrlKD 的方向在两个骨干上一致，压缩后幅度减半、CI 贴 0。
- ⚠️ 种子内方差为 0 的格子（TrajKD·MNv3s 干净 / noise，CtrlKD·MNv3s blur），bootstrap CI 会退化成一个点，不能当作精确。
- contact_fail 规则同方向（逐格见 `results/tables/r3_ea_*_mnv3s_*`）。

**第三种扰动 变暗 ×0.4（`logs/dk_run.sh`，18:47–21:45，R3-D8 → R3-D9）**：全尺寸四臂 × s0,s1 × 5。CtrlKD −0.32 [−0.43, −0.20] ⇒ R3-D7 的 update condition **未触发**，结论推广到三种扰动。三种扰动汇总（exclude，相对同种子干净，Δ [95% CI]）：

| 扰动 | BC | CtrlKD | TrajKD | JointKD·路径头 |
|---|---|---|---|---|
| 噪声 σ=0.08 | +0.18 [−0.20, +0.50] | **−0.24 [−0.34, −0.17]** | +0.01 [−0.50, +0.38] | +0.09 [−0.06, +0.22] |
| 模糊 σ=4 px | **+0.30 [+0.09, +0.47]** | **−0.35 [−0.45, −0.23]** | +0.22 [−0.17, +0.58] | **+0.18 [+0.04, +0.32]** |
| 变暗 ×0.4 | −0.05 [−0.22, +0.14] | **−0.32 [−0.43, −0.20]** | +0.12 [−0.26, +0.45] | +0.18 [−0.05, +0.33] |

ΔX − ΔCtrlKD（其他臂比 CtrlKD 少掉多少）：噪声 Traj +0.25 [−0.28, +0.63] / JointT **+0.33 [+0.16, +0.49]** / BC **+0.42 [+0.02, +0.76]**；模糊 **+0.57 / +0.53 / +0.65**（CI 全不含 0）；变暗 **+0.44 [+0.03, +0.79] / +0.50 [+0.24, +0.69] / +0.27 [+0.05, +0.48]**。9 个比较中 8 个 CI 不含 0。

- 失败形态（`results/tables/r3_dark_contact_diag/`）[相关]：CtrlKD 在三种扰动下共同的变化是**卡住帧上升**（干净 0.49 → 噪声 0.68 / 模糊 0.80 / 变暗 0.69）、**计划穿墙比例上升**（0.72 → 0.85 / 0.82 / 0.91）、计划变短（1.34 → 1.09–1.26 m）；贴墙不一致（噪声下几乎不贴墙 0.02）。⇒ CtrlKD 在扰动下不是撞得更多，而是计划更短、更常指向障碍、停在障碍前。JointKD·路径头变暗下卡住 0.41 → 0.37、穿墙 0.72 → 0.57，没有这种变化。
- 区分不了（R3-D9）：(a) L5 速度序列这种**知识**让特征更脆；(b) **输出形式**（速度积分成路点，小偏差被积分放大）造成脆弱。JointKD 同时受 L5 监督但部署路径头时不脆 ⇒ 稍偏向 (b)，但 JointKD 速度头干净只有 0.06，无法直接对照。

**R3-D10 判别实验启动（22:00，`logs/tv_run.sh`）**：trajv 臂（L4 路径 → 增量序列，积分部署）训练 s0,s1 后飞干净 + 三种扰动。代码改动：`kd_uav/models/goal_arm_policy.py`、`kd_uav/train/train_ds1_arms.py`、`student_goal_traj_node.py`（只影响 arm=trajv）。

**R3-D10 结果（`logs/tv_run.sh` 22:00–00:44；复查 `logs/tvc_run.sh` 00:50–01:23）**：trajv 干净 0（s0/s1，首轮与复查都是，0–3 m 内 Q0）；噪声 0.250（0.33/0.17）、模糊 0.500（0.5/0.5）、变暗 0.241（0/0.54）。干净过不了 G1 ⇒ **判别失效**（R3-D11），见 51_issues 12-19。离线训练集帧 trajv ≈ TrajKD。

**R3-D12 结果（`logs/s2p_run.sh`，12-19 01:40–05:50，60 次飞行）**：四臂 × s2 × 三扰动补齐，`python kd_uav/eval/r3_bootstrap.py --s3 noise2 blur3 dark2` 重算。
- CtrlKD Δ：噪声 −0.21 [−0.29, −0.17]、模糊 −0.34 [−0.42, −0.27]、变暗 −0.33 [−0.41, −0.24]，三个种子都掉。
- 其他臂 Δ 的 CI 全含 0。但噪声下 s2 的 JointT 0.50→0（3 次计分飞行都在 2.6 m 撞停，另 6 次 Q0），BC 0.33→0。
- 差中差（ΔX − ΔCtrlKD）6/9 不含 0：模糊、变暗全显著，噪声三个都含 0。差中差用临时脚本算（独立 bootstrap，10 000 次）。
- 读法与新写法见 `30_plan.md` 鲁棒性块的 12-19 06:10 补记；决策 R3-D13。

**06:20 启动 `logs/s3p_run.sh`（R3-D13）**：训 ctrl/joint/bc s3 → 干净 15 次 + 扰动 60 次；结束后用 `r3_bootstrap.py --s4` 重算（`--s4` 开关由等待脚本加入）。

**06:40 论文初稿第三章**：`docs/60_outputs/thesis_draft/ch_robustness_results.md`（鲁棒性结果，3 种子数字与 R3-D13 写法；4 种子结束后更新）。

**R3-D13 结果（`logs/s3p_run.sh`，06:20–12:10）**：训练 ctrl/joint/bc s3（无 NaN）+ 干净 15 次 + 扰动 60 次。新种子干净：CtrlKD 0.33、JointT 0.40、BC 0.30（TrajKD s3 0.33 已有）。4 种子重算见 `30_plan.md` 鲁棒性块 12-19 12:20 补记：CtrlKD 三项都退化（CI 不含 0），差中差 7/9 显著，噪声下只有 TrajKD 显著更稳。噪声下 JointT s2、s3 都在 2.6 m 处撞停。决策 R3-D14：主结论定稿，不再补种子。
运行：`python kd_uav/eval/r3_bootstrap.py --s4 noise2 blur3 dark2`（`--s4` 开关本次加入 `r3_bootstrap.py`）。

**12:50 第一个障碍分析（R3-D15）**：新脚本 `kd_uav/eval/first_obstacle_trap.py`（只读部署日志）。CtrlKD 模糊下 17/20、JointT 噪声下 8/18、trajv 干净 16/16 的计分飞行死在同一个障碍处（相对起点 (−1.7, 1.8)），撞停的飞行在那里左转。论文第 Z 章更新为 4 种子数字 + 这条观察（`docs/60_outputs/thesis_draft/ch_robustness_results.md` v1）。

**15:15 R3-D16 第二个任务复现启动**：决策门写在 `30_plan.md` 鲁棒性块。`make_seen_site_tasks.py` 加 `--seed` / `--task`（默认输出与冻结的 E-a′ 文件逐字节相同，已 diff 验证）。按事先规则取 seed=1：6 段全部直线穿障，第 1 段朝 (7.2, −2.3)，远离旧陷阱。任务文件 `configs/eval/ea2_seen_site_tasks.yaml`（sha256 1f0198e2…）/ `ea2_seen_site_spec.txt`。批次 `logs/ea2_run.sh`（86 次），判定脚本 `kd_uav/eval/ea2_verdict.py` 在看结果前写好。

**R4-C 走廊（12-19 晚，用户新指示「增加走廊地图，测试复杂地图能到什么程度」）**：计划写在 `30_plan.md` 末尾 R4-C 节（C0–C4）。
- C0（日志分析）[相关]：12-03 走廊冻结静态任务上，学生停在走廊内障碍处（x ≈ 8.6 / 16 / 21.8 m），没有一次越过 x ≈ 22 m，与直飞空模型停的位置相同；行为接近直飞。瓶颈更像是走廊内的障碍，而不单是腿长。
- C2 任务：`make_seen_site_tasks.py` 加 `--var`（默认输出仍与冻结 E-a′ 逐字节相同）；`--var corridor_static --task c2_corridor_short` 生成短腿任务（6 段 3–8 m，5 段直线穿障）→ `configs/eval/c2_corridor_short_{tasks.yaml,spec.txt}`。C1 spec = G1 走廊冻结任务的静态行（`configs/eval/c1_corridor_static_spec.txt`）。
- C3 采集目标：`make_ds1_goal_sequences.py` 加 `--batch 3`（走廊两变体各 12 条，目标离两套走廊测试任务的目标 ≥ 0.5 m；走廊太窄，第 1 个目标的通视阈值用 0.3 m、每条 ≥ 6 个目标）；batch 1 输出仍逐字节相同。→ `configs/data/ds1_c3_spec.txt`。
- 批次（串行）：`logs/c12_run.sh`（等 ea2 完成；C1 18 次 + C2 24 次）→ `logs/c3_run.sh`（采集 → 清洗验收 → `data/processed/ds1c` → 训 TrajKD / CtrlKD × 2 种子（exp `c3_ds1c`）→ C1 / C2 / E-a′ 共 44 次）。
- 零样本 TrajKD 用 `runs/cp_9k/traj_s*`（与 C3 同一训练脚本），不用旧 v99。E-a′ 基线：`cp_ea_traj_armscript_s*`、`r2_ea_ctrl_s*`。

**论文初稿（13:30，仿真被 cp5 占用期间）**：`docs/60_outputs/thesis_draft/ch_knowledge_level_results.md`（知识层级消融结果章 v0：协议、四臂、表 X.1/X.2、接口判别实验、离线≠闭环、局限）。`kd_uav/eval/g3_bootstrap.py` 已加 mnv3s 组（文件不存在时自动跳过）。

---

## 2026-12-16（下午）— R2c：新三臂第 3 个种子 s2 / R2 演示录像

**轮次**：R2
**目的**：用户第二次说「继续」，没有指定先做哪项。
- 压缩探针缺 α=0.35 的预训练权重：torchvision 没有，安装 timm 的操作被权限拦下。为避免容量和预训练两个变量混在一起，探针暂停，等用户定（R2-D17）。先跑不依赖新环境的第 3 个种子。
- 随后用户要求：在压缩探针之前，给 R2 多录一份演示录像。

**命令**：
- `nohup bash logs/r2c_run.sh > logs/r2c_run.log`（13:13 → 16:15）
- `nohup bash results/deployment/demo_r2/run_all.sh > logs/demo_r2.log`（排在 R2c 之后）

**结果**（3 种子判定，`results/tables/r2c_ea_verdict/`；教师参照仍是 3 次 = 0.556，直飞 0）：

| 臂 | 主规则腿 SR | s0 / s1 / s2 | 碰撞算失败 | 判定 |
|---|---|---|---|---|
| CtrlKD | 33/90 = 0.367 | 13/30 · 10/30 · 10/30 | 0.356 | PASS / PASS |
| JointKD·路径头 | 36/84 = 0.429 | 10/30 · 11/24 · 15/30 | 0.411 | PASS / PASS |
| TrajKD（5 种子） | 31/84 = 0.369 | — | — | PASS / PASS |
| BC | 17/90 = 0.189 | 4/30 · 3/30 · 10/30 | 0.156 | FAIL / FAIL |
| JointKD·速度头 | 5/84 = 0.060 | 1/24 · 2/30 · 2/30 | 0.011 | FAIL / FAIL |

逐腿 Fisher 检验（偏乐观）：

| 比较 | p |
|---|---|
| JointKD 路径头 vs 速度头 | < 0.001 |
| CtrlKD vs TrajKD | 1.0 |
| JointKD 路径头 vs CtrlKD | 0.44 |
| CtrlKD vs BC | 0.012 |

**判读**：
- 第 3 个种子没有改变排序，上午定的改判条件没有触发。
- BC 种子间差异大（s2 0.33），但 3 种子合并仍 FAIL。
- 结论强度不变：L4 / L5 无可分辨差异；JointKD 的失败跟着部署速度头走。

**演示录像**：`results/videos/r2_arms/`，7 条（教师、直飞、TrajKD、CtrlKD、JointKD 两个头、BC），种子 0，每条 1 次。⛔ 只作演示，不进判定。
- 首批有 3 条碰到 Q0（直飞、CtrlKD、JointKD 路径头），由 `results/deployment/demo_r2/rerun_glitch.sh` 重录，故障的那次留在 `*.glitch1/`。
- 单次结果（到达段数 / 6）：教师 5、TrajKD 4、CtrlKD 2、JointKD 路径头 2、JointKD 速度头 2、BC 0、直飞 0。
- JointKD 速度头这一次到了 2 段，与它 14 次的统计（0.06）不符。单次录像不能用于比较，报告页已注明。
- 已放进 R2 报告页的「录像」一节。
**附带核对**：上午的横向偏移诊断按硬编码列号取路点。已用 `student_log.npz` 的 `cols` 核对：w0x..w9z = 第 9–38 列，数值成立（1.22 / 0.67 / 0.56 / 0.69 m）。

---

## 2026-12-16 — R2b：每臂补到 10 次 + JointKD 改部署路径头

**轮次**：R2
**目的**：用户「继续」，执行 12-08 提议的下一步：
- 每臂从 6 次补到计划的 10 次（R2-D9 / D12）；
- 同一个 JointKD 模型改部署路径头（R2-D14），检查 12-08 的反常：速度头离线和 CtrlKD 相当，闭环却最差。

**命令**：`nohup bash logs/r2b_run.sh > logs/r2b_run.log`，10:54 → 12:35，只跑仿真、不训练。
**代码改动**：
- `scripts/run_eval_batch.sh`：Q0 留档改取下一个空闲编号（51_issues 12-16）。
- `student_goal_traj_node.py`：可选 `deploy_head` 配置键。
- 新建 `runs/r2_arms_9k/joint_s{0,1}_trajhead/`：model.pt 软链接到原模型，config 加 `deploy_head: traj`。

**结果**（E-a′ 6 段静态任务，教师参照仍是 `ea_teacher` 3 次 = 0.556，直飞 0；判定在 `results/tables/r2b_ea_verdict/`）：

| 臂 | 主规则腿 SR | 各种子 | 碰撞算失败 | 判定 |
|---|---|---|---|---|
| CtrlKD | 23/60 = 0.383 | 13/30 / 10/30 | 0.367 | PASS / PASS |
| JointKD·路径头 | 21/54 = 0.389 | 10/30 / 11/24 | 0.367 | PASS / PASS |
| TrajKD（5 种子，12-08） | 31/84 = 0.369 | 0.17–0.67 | — | PASS / PASS |
| BC | 7/60 = 0.117 | 4/30 / 3/30 | 0.067 | FAIL / FAIL |
| JointKD（速度头） | 3/54 = 0.056 | 1/24 / 2/30 | 0.000 | FAIL / FAIL |

逐腿 Fisher 检验（偏乐观，同一次飞行里的几段不独立）：

| 比较 | p |
|---|---|
| JointKD 路径头 vs 速度头 | < 0.001 |
| CtrlKD vs TrajKD | 0.86 |
| JointKD 路径头 vs CtrlKD | 1.0 |
| CtrlKD vs BC | 0.001 |

**部署日志诊断（`student_log.npz`，逐次取中位后再取中位）**：

| 臂 | 计划横向最大偏移 | 指令速度 |
|---|---|---|
| JointKD 速度头 | 1.22 m | 0.81 m/s |
| CtrlKD | 0.67 m | 0.64 m/s |
| JointKD 路径头 | 0.56 m | 0.61 m/s |
| BC | 0.69 m | 0.59 m/s |

JointKD 速度头的典型失败（joint_s0 r02）：1 次 TIMEOUT + 5 次 STUCK，0 段到达。**[相关]** 它的速度头在闭环里给出过大的横向计划，飞机横漂后卡住。离线绕障帧上看不到这个现象。机制未知，候选：
- 联合训练下速度头对分布偏移更敏感；
- 闭环状态落在训练分布外，横向通道外推；
- 种子偶然。不过两个种子都这样，这一条较弱。

**结论（附改判条件）**：
- 「L4 vs L5 监督」在这个任务上没有可分辨差异：CtrlKD ≈ TrajKD ≈ JointKD 路径头。
- JointKD 12-08 的失败归因于**部署速度头**，而不是联合监督本身。
- BC 单步监督不过 G1，它的成功多带碰撞。
- 不写「L5 优于 L4」，也不写「联合监督有害」。
- 改判条件：补第 3 个种子后，若 JointKD 速度头 ≥ 0.28，或任一通过臂 < 0.28，就重写排序。

**代为决定**：R2-D12 … D16（`results/figures/r2_arms/decisions.md`）。最需确认的是 D13：教师参照不补飞，保持 G1 冻结口径。
**报告**：https://claude.ai/artifact/3RTc7XrGieKHGQ4v37KKtM

---

## 2026-12-08 — E-b″ 扩大留出 / E-a′ 补种子 s3、s4 / G1 改判 / R2 四臂启动

**E-b″ + E-a′ 5 种子**（判据不变，详见 `41_diagnostics.md` §6.6；代为决定 #11–14 见 `results/figures/eb_ea_report/decisions.md`）
```bash
python kd_uav/eval/eb_select_holdout.py --exp eb2_holdout --manifest data/processed/ds1/manifest.csv --n 4   # 新增 --manifest/--n，默认值复现 12-07
bash logs/eb2_ea5_run.sh   # 16:47 起：eb2_holdout_9k s0/s1 → 开环；ds1_lc_full_9k v99_s3/s4 → E-a′ 静态各 3 次 → 5 种子判定，17:42 结束
python kd_uav/eval/eb_ea_report_data.py --exp eb_ea_report   # GROUPS 加 s3/s4，主判定读 verdict_*_5seed.txt，加 eb2
```
**结果**：E-b″ 高覆盖 latR 0.46 / 0.53（< 0.7，复现），方向一致 0.90 / 0.94；E-a′ 5 种子 PASS（0.369 vs 0 vs 0.556，两规则一致），s3/s4 各 0.33。
**更正**：12-07 写的「第 4、5 段所有策略 0 次」错误，教师第 4 段 2/3 到达。报告页已更正并重新发布。
**G1**：用户 17:43 判断「可以闭环，直接跑 R2」⇒ 已见场地口径通过（`30_plan.md` §G1 改判段）。

**R2 四臂**（代为决定 R2-D0…D10 见 `results/figures/r2_arms/decisions.md`）
新代码：
- `kd_uav/datasets/build_ds1_ctrl_labels.py` → `data/processed/ds1/<ep>/ctrl_H10_dt200ms.npz`（L5 序列 U、mask、实际未来位移 F）
- `kd_uav/models/goal_arm_policy.py`（统一底座 + traj/ctrl 头；`ctrl_to_waypoints`、`arm_waypoints` 训练/评测/部署共用）
- `kd_uav/train/train_ds1_arms.py`（--arm bc|ctrl|traj|joint）
- `kd_uav/eval/r2_arms_offline.py`（各臂按部署换算后与实际航迹比：latR / side / E1 / E2）
- `student_goal_traj_node.py`：run_dir/config.yaml 有 `arm` 键时加载 GoalArmPolicy；ctrl 类臂路点间隔 0.2 s。旧模型行为不变
```bash
python kd_uav/datasets/build_ds1_ctrl_labels.py
bash logs/r2_train.sh         # bc/ctrl/joint × s0,s1，9000 步，同 ds1_lc_full_9k 设置
bash logs/r2_after_train.sh   # 离线 → E-a′ 静态闭环（每臂每种子 3 次）→ closed_loop_metrics → g1_verdict（results/tables/r2_ea_verdict/）
```
**冒烟发现**：离线指标按机头系横向算时，直飞对照 latR 0.66 反而高于学生 ⇒ 改为相对「到目标直线」的横向（与 g1_split_detour 同口径），改后直飞 latR = 0、side = 0.5。
**种子 0 闭环（19:00，E-a′ 6 段静态 × 3 次，Q0 不计）**：CtrlKD 5/18 = 0.28、JointKD 1/18 = 0.06、BC 5/18 = 0.28；参照 TrajKD 5 种子 0.37（s0 0.67）、教师 0.56、直飞 0。
单种子，不下臂间结论（TrajKD 种子间差 0.17–0.67）。Q0 重跑：ctrl 3、joint 2、bc 2 次。种子 1 与判定、离线评测运行中（`logs/r2_run.log`）。

> ⚠️ 更正（20:10）：上一行 19:00 的数是我手算错的。按逐段列表，CtrlKD s0 = 3+3+2 = **8/18 = 0.44**，BC s0 = 3+0+1 = **4/18 = 0.22**（JointKD 1/18 正确）。以下面 `closed_loop_metrics` 的计数为准，原行保留。

**R2 全部完成（20:07，`logs/r2_run.log` "R2 ALL DONE"）**。闭环判定在 `results/tables/r2_ea_verdict/<arm>_<rule>.txt`，离线结果在 `results/tables/r2_arms_offline/offline.csv`。

| 臂 | 主规则（Q0 不计）腿 SR | 各种子 | 学生 − 直飞 [95% CI] | 判定 主 / 碰撞算失败 |
|---|---|---|---|---|
| TrajKD（ds1_lc_full_9k，5 种子） | 31/84 = 0.369 | 0.67/0.17/0.44/0.33/0.33 | +0.37 | PASS / PASS |
| CtrlKD | 14/36 = 0.389 | 0.44 / 0.33 | +0.39 [0.33, 0.44] | PASS / PASS（0.361） |
| BC | 7/30 = 0.233 | 0.22 / 0.25（s1 只计 2 次） | +0.23 [0.03, 0.43] | FAIL（c 不过）/ FAIL（0.028） |
| JointKD（部署速度头） | 3/36 = 0.083 | 0.06 / 0.11 | +0.08 [0.03, 0.14] | FAIL / FAIL（0.000） |
| 教师 / 直飞 | 0.556 / 0 | | | |

- BC s1 r02 连续 3 次 Q0（重跑上限），按主规则不计，所以 BC 只有 5 次。
- 逐腿 Fisher（conda dbc241，scipy）：CtrlKD vs TrajKD p = 0.84；CtrlKD vs JointKD p = 0.005；CtrlKD vs BC p = 0.20（碰撞算失败时 p = 0.0006）。⚠️ 同一次飞行里的各段不独立，p 偏乐观。
- **[相关] BC、JointKD 的「到达」大多带碰撞**：改成碰撞算失败后，BC 从 0.23 掉到 0.03，JointKD 掉到 0；CtrlKD 只从 0.39 到 0.36。
- **离线（2 种子均值，绕障帧 latR / 方向一致）**：

| 头 | 训练集 | floorplan3（val） | 走廊 |
|---|---|---|---|
| 速度头（CtrlKD / JointKD） | ≈ 0.69 / 0.98 | 0.23–0.28 | 0.19–0.26 |
| 路径头（TrajKD） | ≈ 0.34 / 0.68 | 0.13 | 0.20 |
| BC | 0.59 / 0.67 | 0.28 | 0.40 / 0.65 |

- **离线和闭环对不上**：JointKD 速度头离线与 CtrlKD 相当，闭环却最差。原因未知，候选解释：
  - 种子 / 样本噪声（每臂 6 次）；
  - 联合训练改变了闭环分布偏移下的行为，而离线集上看不到；
  - 部署链路与 JointKD 输出幅值的交互。
- **结论强度**：
  - 「CtrlKD ≈ TrajKD」：两者都通过 G1，差别在噪声内。
  - 「JointKD、BC 在该任务上闭环不过 G1」：只在 2 种子 × 3 次上成立。
  - **不写**「L5 优于 L4」，也**不写**「联合监督有害」。
- **改判条件**：每臂补到 10 次（R2-D9）后，若 JointKD ≥ 0.28 或 CtrlKD < 0.28，排序重写。

---

## 2026-12-07（晚）— E-b′ 同族留出 / E-a′ 已见场地闭环：静态 PASS，开环未达标，学生不躲人

**轮次**：R1 → G1 后诊断（路线 Y：已见场地 + 新任务）
**目的**：用户（12-07）确认冻结 §6.4 判据并授权「按最优解先做、留记录」，今晚跑完 E-b′、E-a′ 并出报告。
**新增代码**：`kd_uav/eval/eb_select_holdout.py`、`make_seen_site_tasks.py`、`make_ea_dyn_world.py`、`ea_dyn_metrics.py`、
`ea_route_coverage.py`、`eb_ea_report_data.py`；`train_ds1_traj.py --exclude-file`；`g1_split_detour.py --train-exclude/--holdout`；
`pose_recorder.py` 可选行人记录（`EVAL_RECORD_PERSONS=1` 才开）；新 world `configs/eval/worlds/floorplan2_ea_dyn6.world`（不改 catkin_ws）。
**命令**：
```bash
python kd_uav/eval/eb_select_holdout.py --exp eb_holdout
bash logs/eb_run.sh            # 训练 runs/eb_holdout_9k/v99_s{0,1}；评测段因 holdout 不在 manifest 失败 → logs/eb_eval_after.sh 重跑
python kd_uav/eval/make_seen_site_tasks.py --exp ea_seen_site && python kd_uav/eval/make_ea_dyn_world.py
bash logs/eb_ea_all.sh         # ea_run.sh（静态）+ ea_dyn_run.sh（动态），19:14–20:38
bash logs/ea_s2_run.sh         # 种子差 > 0.3 ⇒ 训练 ds1_lc_full_9k/v99_s2 + 静态/动态各 3 次，20:41–21:08
python kd_uav/eval/g1_verdict.py --rule {exclude,contact_fail} --teacher ea_teacher --null ea_straight --student ea_v99s0 ea_v99s1 ea_v99s2
python kd_uav/eval/ea_dyn_metrics.py --exp ea_dyn_metrics --groups ea_dyn_teacher ea_dyn_straight ea_dyn_v99s0 ea_dyn_v99s1 ea_dyn_v99s2
python kd_uav/eval/ea_route_coverage.py && python kd_uav/eval/eb_ea_report_data.py --exp eb_ea_report
```
**结果**：E-a′ 静态 **PASS**（学生 0.396 vs 直飞 0 vs 教师 0.556，两规则一致；s0/s1/s2 = 0.67/0.17/0.44）。
E-b′ 高覆盖留出 latR 0.50 / 0.42 **未达 0.7**（2 条 / 21 帧，证据弱）。动态：学生 9 条中 8 条与行人接触，逐腿成败与静态相同 ⇒ 不躲人；教师被行人吓停（3/18）。
完整表与判读见 `41_diagnostics.md` §6.5；代为决定的 10 条见 `results/figures/eb_ea_report/decisions.md`。
**结论 / 下一步**：部署链路解释撤下；「已见场地静态闭环成功」成立但种子方差大；动态避障当前不成立。
下一步：扩大 E-b′ 留出集（按 manifest，≥ 8 条）；补种子；若保留动态方向，评估 Omni-View IL（时序）闭环。
⚠️ 中途 Q0：静态 9 次、动态 4 次自动重跑；s0 静态 r03 三次均 Q0（主规则下不计分）。

---

## 2026-12-07 — G1 原因诊断：开环分 split 检查 + 演示录像 + 诊断报告页

**轮次**：R1 → G1 后诊断
**目的**：按 CLAUDE.md 规则 20 过 research-red-team，区分 G1 失败的三种解释（① 视觉避障没学到 ② 部署换算或反应滞后 ③ 走廊分布外）。
用户（12-07）要求：把 41 的证据整理成可阅读的报告（带图表，发布）；在训练图和测试图上重飞一次，录 Gazebo 视角和相机视角（只作演示，加直飞对照）。
**新增代码**：
- `kd_uav/eval/g1_split_detour.py`：train / val / test 的开环 detour 帧指标（latR、side_agree，episode 级 bootstrap）
- `kd_uav/eval/g1_report_data.py`：报告页数据（闭环 runs、开环 csv、走廊轨迹、墙体底图）
- `ros_ws/src/uav_kd_eval_tools/scripts/chase_cam.py`：Gazebo 内第三人称跟随相机（ROS 话题，不录桌面）
- `scripts/record_demo_episode.sh`、`kd_uav/eval/render_demo_video.py`：演示录像（demo.bag → 左右拼接 mp4，叠加学生路点）
**命令**：
```bash
python kd_uav/eval/g1_split_detour.py --exp g1_split_detour --runs runs/ds1_lc_full_9k/v99_s0 runs/ds1_lc_full_9k/v99_s1
python kd_uav/eval/g1_report_data.py --exp g1_diagnosis          # → results/figures/g1_diagnosis/
bash results/deployment/demo_g1diag/run_all.sh                  # 演示录像，日志 logs/demo_g1diag.log
```
**结果**（latR = 预测 / 标签最大横向偏离，detour 帧帧中位数；s0 / s1）：train 0.92 / 0.90，val 0.21 / 0.24，test static 0.15 / 0.19，test dyn9 0.14 / 0.18。
绕障侧别一致率 train 0.98–0.99，val 0.70–0.73，test 0.58–0.68。完整表与判读见 `41_diagnostics.md` §6。
**结论 / 下一步**：失败主因是**跨地图族不泛化**，与 v1 T1 同一形态 [相关]。② 不是必要解释，但没有闭环证据排除。
提案 E-a（训练图闭环链路对照）、E-b（同族留出），判据待用户确认后冻结。
⚠️ 演示录像（`results/deployment/demo_g1diag/`）每条只飞一次，不进任何判定。

---

## 2026-12-03 — ❌ G1 闭环判定：学生不优于「朝目标直飞」空模型

**轮次**：R1 → G1
**目的**：用户（12-03「确认」）冻结 G1 判据（`30_plan.md` §G1 2026-12-03），在冻结的走廊测试任务上做闭环判定。
**判据要点**：(a) 直飞 ≤ 教师 − 0.30（任务集有效）；(b) 学生 − 直飞 ≥ 0.20 且 p < 0.05；(c) 学生 ≥ 0.5 × 教师。两种 Q0 计分规则都要算。
  中途补了 Q0 敏感性规则：当时只看过直飞模型的数据，阈值没动。
**新增代码**：
- 部署节点 `mode:=straight`（直飞空模型）、`policy=straight`
- `kd_uav/eval/g1_taskset_check.py`（直线穿墙检查）
- `kd_uav/eval/g1_verdict.py`
- `closed_loop_metrics.py --glitch-rule {exclude,contact_fail}`，输出分目录到 `<exp>/<rule>/`
- `configs/eval/g1_corridor_spec.txt`
**命令**：
```bash
bash logs/g1_run.sh   # straight×3、teacher×5、v99_s0×3、v99_s1×3（每变体），日志 logs/g1_run.log，16:00–18:00
for r in exclude contact_fail; do
  for e in g1_teacher g1_straight; do python kd_uav/eval/closed_loop_metrics.py --exp $e --episodes results/deployment/$e/* --glitch-rule $r; done
  for s in v99s0 v99s1; do python kd_uav/eval/closed_loop_metrics.py --exp g1_$s --episodes results/deployment/g1_$s/* --reference results/deployment/g1_teacher/* --glitch-rule $r; done
  python kd_uav/eval/g1_verdict.py --rule $r --teacher g1_teacher --null g1_straight --student g1_v99s0 g1_v99s1
done
```
**结果**（腿 SR，两变体合并；主规则 / 敏感性规则）：

| 教师 | 直飞 | 学生 s0 | 学生 s1 | 学生合并 | 学生 − 直飞 | 判定 |
|---|---|---|---|---|---|---|
| 0.917 / 0.917 | 0.167 / 0.167 | 0.278 / 0.222 | 0.028 / 0.028 | 0.153 / 0.125 | −0.014（p 0.69）/ −0.042（p 0.92） | **FAIL / FAIL** |

**观察**：
- 静态走廊上，教师与教师之间的 Fréchet 中位数为 0.68 m，比 T22 的 floorplan2（0.12–0.35 m）大：走廊绕障时教师的路线并不固定。
- 学生的 Q0 尝试率（12/24）远高于教师（1/11）[相关，原因未查]。
- [轶事] v99_s1 在第一个障碍处离墙 0.2 m 才开始侧向修正，纵向路点仍有 1.5 m，顶墙卡住；直飞模型卡在同一处。
- 与离线结果一致：E1 9k 的 detour_ADE 为 0.630，差于直飞的 0.491。
- ⚠️ 冒烟（floorplan3）的 3/3 是假阳性：那些腿直飞即可到达（`g1_taskset_check.py`）。

**结论 / 下一步**：G1 **不通过** ⇒ 按 30_plan 不进 R2。失败原因有以下竞争解释，尚未区分：
1. 视觉避障没学到；
2. 部署换算或反应滞后；
3. 走廊是没见过的地图族（分布外）。
先过 research-red-team，再定判别实验。

---

## 2026-12-02 — 闭环评测工具 `uav_kd_eval_tools` 建成 + 冒烟通过；查明仿真器 Q0 故障根因

**轮次**：R1（G1 前置）
**目的**：用户（12-02「剩下的继续」）：按 `31_schedule.md`「2026-12-02 重排」W13，闭环工具是 G1 / G2 / SR 的唯一卡点。设计依据 `33_ds1_plan.md` §8、§11.7。
**代码**（新增）：
- `ros_ws/src/uav_kd_eval_tools/`：`student_goal_traj_node.py`（RGB + 相对目标向量 → GoalTrajPolicy 路点 → `tracking_controller/Target`，与教师同一跟踪链路）、
  `pose_recorder.py`（教师 / 学生共用位姿记录）、`launch/student_eval.launch`
- `scripts/run_closed_loop_episode.sh`（单条，policy = teacher | runs 目录）、`scripts/run_eval_batch.sh`（spec × N 次，续跑，Q0 自动重跑）
- `kd_uav/eval/closed_loop_metrics.py`（SR、碰撞、路径效率、学生 vs 教师 / 教师 vs 教师 Fréchet；Q0 episode 单列不计）
- `kd_uav/datasets/ds1_dataset.py`：抽出 `goal_feature()`，训练与部署共用（回归检查逐元素一致）
**部署换算**（实现注记，论文需写）：路点按 `sec_per_point=0.178 s`（train 标定）换算速度，沿折线推进发 Target；偏航 = 切向（同教师 use_yaw_control=true）；
换算用 odom 位姿属跟踪器侧，网络输入仍只有 RGB + 目标向量（规则 4）。
**命令**：
```bash
bash scripts/run_eval_batch.sh smoke_teacher configs/eval/smoke_spec.txt teacher 1
bash scripts/run_eval_batch.sh smoke_student_v99s0 configs/eval/smoke_spec.txt runs/ds1_lc_full/v99_s0 3
python kd_uav/eval/closed_loop_metrics.py --exp smoke_v99s0_vs_teacher \
  --episodes results/deployment/smoke_student_v99s0/* --reference results/deployment/smoke_teacher/*
```
**结果**（floorplan3_static，val 图前 3 个目标；⛔ 冒烟只验工具链，不进任何判定）：

| | 次数 | 到达 | 碰撞 | 路径效率 | 最小离墙 | 与教师 Fréchet |
|---|---|---|---|---|---|---|
| 教师 | 1 | 3/3 | 0 | 0.977 | 1.5 m | — |
| 学生 LC-full v99_s0 | 3 | 3/3 ×3 | 0 | 1.00 | 0.9 m | 0.68–0.71 m |

学生分段用时 8/26/11 s（教师 6/20/10 s）；GPU 推理中位 16–32 ms（10 Hz）。

**过程中的两个问题**（详见 `51_issues.md` 同日）：
1. 速度标定：按 bspline timestep 0.1 s/点换算，学生飞 1.3 m/s（教师 0.77）⇒ 改为 train 标定 0.178 s/点。
2. ⭐ Q0 故障根因：录包证实 CERLAB tracking_controller 定时器追赶时 dt=0 ⇒ `cmd_acc` NaN ⇒ 位姿归零。学生节点吃 CPU 加剧追赶（7/7 故障）；
   限 CPU 线程后 3/3 无故障。[因果，n=1 次录包] 教师 23% Q0 很可能同机制，待一次教师录包确认。
失败的 7 次与录包留在 `results/deployment/_dev/`。

**下一步**：G1 判据定稿（`41_diagnostics.md` §5 + 闭环 SR，先过 research-red-team）→ 选 G1 任务集（非走廊调试图 + 冻结走廊任务）→ 教师基线每任务 ≥3 次 → 学生部署。
⚠️ 评测期间不要并行跑训练（负载 ↑ ⇒ Q0 ↑）。

---

## 2026-12-02 — 两个判别实验：E1 证实 3000 步欠训练（LC-full 持平作废）；E2 排除图像量解释（时序收益成立）

**轮次**：R1
**目的**：用户（12-02「继续」）：排除 11-25 红队提出的两个混淆，再定容量扫描的训练预算与学生结构。
**⛔ 跑之前定的判据**（val-clean，`ds1_all_c3` 近重复口径）：
- **E1** `ds1_lc_full_9k`：每变体 15 条与全部 × 种子 0/1/2，9000 步（其余同 LC-full；cosine 按总步数退火）。
  (a) 全部 vs 15 条：ΔADE >2σ ⇒ 改判「LC-full 持平受训练预算限制」；|ΔADE| ≤ σ ⇒ 持平成立（9000 步下）。σ = 两档 9k 种子标准差的均方根。
  (b) 同档 9k vs 3k：全部档 9k 比 3k 好 >2σ ⇒ 3000 步对全量欠训练，容量扫描不得用固定 3000 步。
- **E2** `ds1_seq_il_full_eqimg`：action 头、T=1、种子 0/1，15 000 步（= T5 3000 步 × 5 帧的图像量）。
  ω r ≥ 0.72 ⇒ 时序收益作废（来自图像量）；ω r < 0.674（T1/T5 中点）⇒ 时序收益成立；介于两者 ⇒ 部分来自图像量，如实报告。

**命令**（conda dbc241）：
```bash
for pv in 15 99; do for s in 0 1 2; do python kd_uav/train/train_ds1_traj.py --exp ds1_lc_full_9k --per-variant $pv --seed $s --steps 9000 --batches all --near-dup results/tables/ds1_all_c3/nn_val.csv; done; done
for s in 0 1; do python kd_uav/train/train_ds1_seq.py --exp ds1_seq_il_full_eqimg --target action --T 1 --seed $s --steps 15000 --batches all --near-dup results/tables/ds1_all_c3/nn_val.csv; done
```

机时 11:21–12:21（GPU，RTX 2080 Ti）；日志 `logs/disc_1202.log`；判定脚本输出见下。
```bash
python kd_uav/eval/ds1_learning_curve.py --exp ds1_lc_full_9k --batches all --near-dup results/tables/ds1_all_c3/nn_val.csv --criterion ade   # → results/{tables,figures}/ds1_lc_full_9k/
```

**结果 E1**（val-clean，3 种子均值 ± 标准差，m）：

| 档 | 3k ADE | 9k ADE | 9k turn_ADE | 9k FDE | 9k detour_ADE (n=66) | 9k 末 10 次训练 loss |
|---|---|---|---|---|---|---|
| 每变体 15 条 | 0.392 ± 0.013 | 0.334 ± 0.007 | 0.742 ± 0.010 | 0.434 | 0.585 ± 0.029 | 0.008–0.012 |
| 全部 | 0.397 ± 0.014 | **0.317 ± 0.015** | 0.656 ± 0.069 | 0.425 | 0.630 ± 0.058 | 0.010–0.011 |
| 直飞基线 | 0.576 | 0.576 | 1.325 | 0.425 | 0.491 | — |

- (b) 全部档 3k → 9k：ΔADE +0.080 m，5.5σ（val-all 5.9σ；15 条档 5.4σ）⇒ **3000 步对全量欠训练**（判据成立）。
- (a) 9k 下 15 条 → 全部：ΔADE +0.017 m，σ 0.012 ⇒ 1.45σ（val-all 1.58σ），介于 ≤1σ 与 >2σ 之间 ⇒ **无判定**。
- 3k 时全量档训练 loss 是小档的 3 倍；9k 时两档相近 ⇒ 9k 下拟合程度已对齐。9k 是否已收敛未查（未跑 18k）。
- [相关] detour_ADE 在 9k 更差（全部档 0.630 vs 3k 0.579，直飞 0.491）：训练越充分，在教师避障帧上越偏离标签。n=66，只作描述。

**结果 E2**（val-clean，action 头）：T=1 15 000 步 ω r 0.589 / 0.600（均值 0.594），ω MAE 0.402，幅值比 0.889，转向帧 ω MAE 0.491，vx MAE 0.214；
对照 T=1 3k r 0.610 / T=5 3k r 0.738 ⇒ r < 0.674 ⇒ **时序收益成立**（判据成立）。vx MAE 变差（0.17 → 0.21），约 33 轮，像过拟合；两种 T1 预算都远低于 T5。

**结论**：
1. 11-25 的「LC-full 持平」**作废**：比较的是两个都欠训练的模型。9000 步下加数据的效果无判定（1.45σ，3 种子）。不能写「瓶颈不在数据量」，也不能写「加数据有用」。
2. [相关] 时序对 ω 的离线收益不是图像量造成的；仍未验证闭环。
3. 之后所有离线训练（含容量扫描）不再用固定 3000 步：路点头 ≥9000 步或按 loss 收敛定。LC1 / LC-full 的 3k 数字只作欠训练参照。
**Update condition**：若 18k 步下全量档仍比 9k 好 >2σ ⇒ 9k 也不够，预算再上调。若要判定「加数据是否有用」，需每档 ≥5 种子或补 9k 的 4/8 条档。
**下一步**：按 12-02 重排的排期做闭环评测工具 `uav_kd_eval_tools`。
汇报页已更新（第 00 节）：中文 https://claude.ai/artifact/Hn11j4E3umyxKAouUMpp2e ；英文 https://claude.ai/artifact/JVnwgRsyLHQYYxshB1vXv4

---

## 2026-11-25 — 全量 ds1（两批）：离线 L3、C3、学习曲线 LC-full（FLAT）、Omni-View IL 全量（时序对 ω 的收益复现）

**轮次**：R1
**目的**：用户（11-25「开始」）：第二批做离线 L3 + C3，之后在全量（train 14 495 帧）上重跑学习曲线与 Omni-View IL；跑完出结果说明页 + 本周周报。

**代码**：`--batches 1|all`（`train_ds1_traj` / `train_ds1_seq` / `ds1_learning_curve` / `ds1_leakage`，默认 `1` = 第一批，已核对 LC1 子集逐条复现）；
`run_ds1_lc1.sh [exp] [batches] ["档位"]`、`run_ds1_seq.sh [exp] [batches]`，`all` 时自动用 `ds1_all_c3/nn_val.csv`。
**⛔ 跑之前定的判据**：LC-full 用 `--criterion ade`：持平 = |ΔADE| ≤ σ（去掉 LC1 已证实退化的 heading r 条件）；上升 >2σ、val-clean ≠ val-all ⇒ 作废、无信息，均不变。
档位 = 每变体 1/2/4/8/15/全部（99）× 3 种子；判定比较最后两档（15 vs 全部）。

**命令**（conda dbc241）：
```bash
python kd_uav/eval/t25_l3_offline.py --exp ds1_batch2_l3 --raw-root data/raw/ds1 --episodes <manifest batch==2 的 69 条>
python kd_uav/eval/ds1_leakage.py --exp ds1_all_c3 --batches all
bash scripts/run_ds1_lc1.sh ds1_lc_full all "1 2 4 8 15 99"     # 13:2x 重启中断，17/18 完成后续跑 v99_s2（13:29–13:31）
bash scripts/run_ds1_seq.sh ds1_seq_il_full all                   # 13:31–13:55
python kd_uav/eval/ds1_seq_figures.py --exp ds1_seq_il_full --near-dup results/tables/ds1_all_c3/nn_val.csv
```

**结果 1：离线 L3**（`results/tables/ds1_batch2_l3/`）：教师地图规划成功 train 99.4% / val 99.7% / 走廊 99.8%；离线路线与教师之后实际飞行偏差中位 0.12 / 0.14 / 0.20 m（第一批 0.14 / 0.14 / 0.22）。

**结果 2：C3 全量**（`results/tables/ds1_all_c3/`）：

| 查询 → 参考 | 近重复率 | 第一批 | 判定 |
|---|---|---|---|
| val → train | 13.9%（346 帧，337 帧近邻在 floorplan2-static） | 13.7% | ❌ 字面不过 |
| 走廊 test → train ∪ val | **2.83%**（125 帧） | 1.97% | ❌ 字面不过 |
| 参照：训练族 → 其他训练族 | building 0.9% / floorplan2 6.3% / square 5.7% | 0% / 2.6% / 3.2% | — |

近重复帧上 2/3 画面灰度 std 中位：val **0.0**（纯色墙）vs 其余 36.8；走廊 9.2 vs 51.2。近重复对的 L4 标签距离中位 val 0.40 m = 普通近邻 0.40 m，走廊 0.86 m > 普通 0.55 m
⇒ [相关] 与第一批同一机制：0.98 门槛在无纹理画面上失效，不是同地点泄露。门槛不改；主口径 val-clean（去掉这 346 帧）。走廊这次不进任何判定，日后评测同样去掉近重复帧。
参考集变大（4 370 → 14 495 帧）本身会抬高近重复率，族间参照也同步上升。

**结果 3：LC-full**（`results/tables/ds1_lc_full/`、`results/figures/ds1_lc_full/curve.png`；val-clean 2 138 帧，3 种子均值 ± 标准差）：

| 每变体条数 | 训练帧 | ADE (m) | turn_ADE (m) | detour_ADE (m, n=66) | 训练轮数 |
|---|---|---|---|---|---|
| 1 | 748 | 0.513 ± 0.022 | 1.329 ± 0.060 | 0.466 ± 0.036 | 257 |
| 2 | 1 714 | 0.467 ± 0.030 | 1.130 ± 0.094 | 0.478 ± 0.044 | 112 |
| 4 | 3 244 | 0.427 ± 0.007 | 1.011 ± 0.023 | 0.485 ± 0.013 | 59 |
| 8 | 6 235 | 0.400 ± 0.007 | 0.930 ± 0.039 | 0.530 ± 0.057 | 31 |
| 15 | 11 118 | 0.392 ± 0.013 | 0.902 ± 0.026 | 0.529 ± 0.014 | 17 |
| 全部 | 14 495 | 0.397 ± 0.014 | 0.910 ± 0.046 | 0.579 ± 0.063 | 13 |
| 基线：直飞目标 | — | 0.576 | 1.325 | 0.491 | — |
| 基线：平均轨迹 | — | 0.892 | 2.107 | 0.614 | — |

判定（预先定的 ade 判据）：ΔADE(15→全部) = −0.0054 m，σ = 0.0136 ⇒ **FLAT**；val-all 同为 FLAT（−0.0056 / 0.0116），一致。
⚠️ 全量 val 的直飞基线 0.576（第一批 val 0.473）：val 集合变了，与 LC1 的数字不可直接比。

**结果 4：Omni-View IL 全量**（`results/tables/ds1_seq_il_full/`、`results/figures/ds1_seq_il_full/`；val-clean，2 种子）：

| | ω MAE | ω r | ω 幅值比 | 转向帧 ω MAE | vx MAE | 路点 ADE | 转向帧 ADE |
|---|---|---|---|---|---|---|---|
| T=5 | **0.314 ± 0.005** | **0.738 ± 0.011** | 0.688 ± 0.086 | **0.425 ± 0.021** | 0.158 ± 0.009 | 0.388 ± 0.033 | 0.854 ± 0.113 |
| T=1 | 0.395 ± 0.026 | 0.610 ± 0.009 | 0.826 ± 0.095 | 0.503 ± 0.012 | 0.170 ± 0.011 | 0.403 ± 0.017 | 0.867 ± 0.050 |
| 基线 | 均值 0.397 | — | 0 | — | 均值 0.254 | 直飞 0.576 | 直飞 1.325 |

**观察**：
1. ω r 差 +0.128（第一批 +0.133），合并种子标准差 0.010 ⇒ 约 12.5σ；T1 的 ω MAE 仍 ≈ 恒输出均值。路点 ADE 差 0.015，0.6σ，两批方向相反 ⇒ 无差别。
2. T5 散点拟合斜率 0.47（T1 0.54）：转向幅度压缩在全量上依然存在。
3. detour 帧（标签偏离目标射线 >0.3 m）66 帧，分布在 9 条 val 中的 8 条、25 段（dyn8 r05 占 25 帧）；detour_ADE 随数据增加 0.466 → 0.579，从 8 条档起差于直飞基线 0.491。[相关] 学生随数据增加更贴近「朝目标直飞」的多数模式；n 小、最后一档种子极差 0.12 m，只作描述。

**红队（research-red-team，Claim Audit）**：
- ⚠️ 固定 3000 步混淆：最小档 257 轮、全量档 13 轮；末 10 次记录的训练 loss 1 条档 0.007，全量档 0.022–0.030 ⇒ 全量档欠拟合。「加数据无益」与「加了没训够」区分不了。**只能说「在 3000 步预算下持平」，不能写「瓶颈不在数据量」。**
- val 只有 floorplan3 一个未见过的地图族：持平也可能是跨族迁移的上限。
- T5 每步编码 5× 图像（等步数不等图像量）：时序收益可能部分来自更多图像梯度。copycat 自查未在全量重做；离线 ω 能否代表闭环未验证。

**结论**：[相关] (A) 在 3000 步预算下，再加同分布数据不改善 L4 路点 ADE；(B) 时序对 ω 的离线收益在 3.3× 数据上复现，对路点无收益。
**Update condition**：(A) 15 条档与全量档各 9000 步 × 3 种子重跑，全量档好 >2σ ⇒ 改判「受训练预算限制」。(B) T1 以等图像量（15 000 步）训练后 ω r ≥ 0.72，或闭环 T5 不优于 T1 / 转弯起始滞后 ⇒ 时序收益作废。
**下一步（待用户确认）**：上述两个判别实验（合计 GPU 约 1 h）。
汇报页：https://claude.ai/artifact/Hn11j4E3umyxKAouUMpp2e（源文件 `results/figures/ds1_full/report.html`）；英文版 https://claude.ai/artifact/JVnwgRsyLHQYYxshB1vXv4（`report_en.html`）

---

## 2026-11-18 — ds1 第二批采集：三个 split 均达到 ② 原定保留帧数（共飞 85 条）

**轮次**：R1 / ds1
**目的**：用户（11-18）：汇报完后回到 ds1 继续采集，直到采够原定数量。原定 = 文档 ②「第一批规模」表的保留帧：train ≈14 400 / val ≈2 400 / test ≈3 600。
第一批只到 4 370 / 1 078 / 1 874（单条约 1 min 而非 3 min）。不加长 episode，按 12 目标的短 episode 补条数（21_data_spec §5.5：多条短 episode 优于少数长 episode）。

**命令**（生成 / 验收用 conda dbc241；采集前 `conda deactivate`）：
```bash
python kd_uav/eval/make_ds1_goal_sequences.py --batch 2 --first-los 0.5 \
  --spec configs/data/ds1_batch2_spec.txt --detail configs/data/ds1_batch2.yaml       # 81 条
bash scripts/run_ds1_batch.sh configs/data/ds1_batch2_spec.txt                        # 15:05–18:10
bash scripts/run_ds1_batch.sh configs/data/ds1_batch2b_spec.txt                       # 走廊静态补 r07/r08
bash scripts/run_ds1_batch.sh configs/data/ds1_batch2c_spec.txt                       # 走廊静态补 r09/r10（到 18:22）
python kd_uav/eval/t21_cleaning.py --exp ds1_batch2 --raw-root data/raw/ds1 --episodes <batch2 81 条>
python kd_uav/eval/ds1_acceptance.py --exp ds1_batch2 --episodes <同上>               # batch2b/c 的 4 条另记 --exp ds1_batch2b
python kd_uav/datasets/build_ds1_processed.py --exp ds1_batch1 ds1_batch2 ds1_batch2b
```

**条数怎么定**：缺口 ÷ 第一批每条过验收 episode 的保留帧 ÷ 0.85 过验收率 ⇒ train 67（floorplan2-static 18 / dyn12 20 / square-dyn7 15 / building-4f 14），
val 6（floorplan3 两变体各 3，同序列），test 8（走廊冻结任务，静态 3 / 动态 5）。编号接第一批之后。
floorplan2 两变体 seed 起点改 200 / 100：沿用旧起点时，static r12 与第一批 dyn12 r07 序列完全相同。第二批 train 序列与第一批、彼此均无重复。

**结果**（`results/tables/ds1_batch2{,b}/acceptance.csv`，`data/processed/ds1/manifest.csv` 新增 `batch` 列）：

| split | 第二批飞 | 过验收 | 第二批保留帧 | 两批合计 | 原定 | 转向占比 |
|---|---|---|---|---|---|---|
| train | 67 | 55 | 10 125 | **14 495** | 14 400 | 23.7% |
| val | 6 | 5 | 1 406 | **2 484** | 2 400 | 19.6% |
| test（走廊冻结任务） | 12 | 9 | 2 512 | **4 386** | 3 600 | 30.1% |

train 各变体合计：floorplan2-static 3 381 / floorplan2-dyn12 3 942 / square-dyn7 3 750 / building-4f 3 422（只按总量定，不按变体补平）。
第二批原始 173 100 帧 ≈ 96 飞行分钟；`data/raw/ds1` 共 42 GB。机时 15:05–18:22，单条约 2.2 min，无重试、无脚本报错。

**观察**：
1. 过验收率 train 82%（55/67），按变体 square-dyn7 15/15、floorplan2-dyn12 17/20、floorplan2-static 14/18、building-4f **9/14**。
   不过验收的 12 条几乎都是前几个目标就停（到达 1–6/12，`q0_kept<100` 或 `reach<2/3`）。building-4f 路线最长（71–105 m），失败集中——原因未查（是否仍是第一条腿 / 出生点问题，需看失败腿位置）。
2. 走廊静态冻结任务的教师到达数在两批里为 5,6,5 | 6,6,0,3,3,6,6：同一任务上教师自身方差大。验收规则对 6 目标任务 3/6 即过，r07/r08 因此过验收，测试帧因而超出原定（4 386）。
3. 第一批的行在 manifest 中逐字段不变（`in_batch1_slots` 语义不变）。`train_ds1_traj.val_episodes` 加了第一批过滤 ⇒ LC1 与 Omni-View IL（11-18）重跑仍只用第一批，可复现。

**结论 / 下一步**：采集量达到 ② 原定，**停止采集**。⛔ 不过验收的 16 条（train 12 + val 1 + 走廊 3）按标准留盘、不进训练。
待做：第二批的离线 L3 与 C3 泄露核查（含 batch2 val 对 train 的近重复）；之后在全量上重跑学习曲线 / Omni-View IL。

---

## 2026-11-18 — Omni-View 学生结构（IL + LSTM 时序，B 路线）在 ds1 第一批上：时序对 ω 有用，对 L4 路点没用

**轮次**：R1
**目的**：用户要求按 Omni-View（arXiv:2603.20679）学生的「IL + 时间序列」结构，用现有 ds1 第一批先训一个小模型；并与单帧对比。

**配置**：`runs/ds1_seq_il/<target>_T<T>_s<seed>/config.yaml`。共享 ResNet18（ImageNet）⊕ 目标 MLP(128) 逐步拼接 → LSTM(512) → MLP；
L2；编码器 lr 1e-5、其余 1e-4、batch 32、3000 步；T=5、步长 0.2 s（论文未写步长）。13.8 M 参数。无 InfoNCE（无教师 z1）、无 DAgger（无闭环工具）。
动作标签 = L5 `vx_b, vy_b` + **无人机实际偏航的 ±0.1 s 差分**（L5 `yaw_rate` 列不可用，见 51_issues 同日）。评价只用 val-clean（floorplan3），走廊不碰。
**命令**（conda dbc241）：
```bash
bash scripts/run_ds1_seq.sh ds1_seq_il                    # {action, traj} × T{5,1} × 种子{0,1}，T5 ≈4 min / run，T1 ≈1 min
python kd_uav/eval/ds1_seq_figures.py --exp ds1_seq_il    # results/figures/ds1_seq_il/fig1–4 + report.html
```

**结果**（val-clean，2 种子均值 ± 标准差）：

| | ω MAE | ω r | ω 幅值比 | vx MAE | 路点 ADE | 转向帧 ADE |
|---|---|---|---|---|---|---|
| T=5 | **0.334 ± 0.007** | **0.707 ± 0.025** | 0.714 ± 0.072 | **0.181 ± 0.017** | 0.407 ± 0.001 | 0.830 ± 0.004 |
| T=1 | 0.412 ± 0.000 | 0.574 ± 0.011 | 0.807 ± 0.005 | 0.217 ± 0.018 | 0.390 ± 0.017 | 0.798 ± 0.012 |
| 基线 | 均值 0.404 | — | 0 | 均值 0.239 | 直飞 0.473 | 直飞 0.993 |

**观察**：
1. 动作头上时序收益稳定（r 差 0.13 ≈ 种子差 5 倍）；单帧版 ω MAE 不比恒输出均值好。两者散点拟合斜率都只有 0.46：转向幅度仍被压缩。
2. 路点头上时序无收益（T1 略好，约 1σ）。与 LC1 的观察一致：L4 ≈ 朝目标直飞，历史帧可补的信息少。
3. ⚠️ copycat 自查：标签 ω 自相关强，用位姿「照抄过去 0.2 s」r = 0.988。在 |ω(t+0.5) − ω(过去 0.2 s)| >0.3 的 179 帧上，
   T5 对 0.5 s 后 ω 的 MAE 0.37 / 0.37（两种子），照抄基线 0.48，T1 0.48 / 0.47 ⇒ [相关] 不像单纯照抄；但与「运动视差提供几何信息」区分不了。
4. 与 LC1 路点模型（MobileNetV2、lr 3e-4，ADE 0.365）超参不同，不可比。

**结论 / 下一步**：[相关] 离线证据支持「时序对 ω 有用」，依赖假设「离线 ω 误差能反映闭环表现」——未验证。
**Update condition**：闭环飞行中 T5 的成功率 / 碰撞不优于 T1，或 T5 在转弯起始处滞后于教师 ⇒ 视为 copycat，收益作废。
汇报页：https://claude.ai/artifact/UGVdTu7gEFzC5TTG917L58

---

## 2026-11-18 — ds1 第一批 processed / 离线 L3 / C3 泄露核查 / 学习曲线 LC1：判定作废，L4 标签几乎不含避障

**轮次**：R1
**目的**：用户选「先用这批画学习曲线」（不加长 episode）。按 ② 清单做 processed 保留帧列表 → 离线 L3 → C3 → 第一条学习曲线，判定是否采第二批。

**LC1 设计（红队决策门，跑之前定）**：学生 = MobileNetV2(ImageNet) + 目标向量 MLP → Trajectory Head（K=10，M=1）；
标签 = L4 `bspline_body`（与实际飞过路径中位偏差 1.6–2.4 cm，标签选 L4 还是实际位姿无差别）；
训练子集按变体分层取 1/2/4/6 条 episode（4/8/16/24 条，嵌套），3 个种子，固定 3000 步，取最后一步；
**只用 val（floorplan3）评价，走廊不进任何判定**；主口径 val-clean（去掉 C3 近重复帧），主指标 ADE；
判据：67→100% ADE 改善 >2σ = 上升（采第二批），ADE 与 r 都 ≤1σ = 持平（不采），所有档 r<0.2 = 贴地，val-clean 与 val-all 不一致 = 作废。

**命令**（conda dbc241）：
```bash
python kd_uav/datasets/build_ds1_processed.py --exp ds1_batch1                  # data/processed/ds1/<ep>/kept_frames.csv + manifest.csv
python kd_uav/eval/t25_l3_offline.py --exp ds1_batch1_l3 --raw-root data/raw/ds1 --episodes <36 条通过验收的 episode>
python kd_uav/eval/ds1_leakage.py --exp ds1_batch1_c3
bash scripts/run_ds1_lc1.sh ds1_lc1                                              # 12 个 run → runs/ds1_lc1/v<n>_s<seed>/，最后调 ds1_learning_curve.py
```

**结果 1：processed**：train 24 条 / 4370 帧，val 4 / 1078，test 6 / 1623（另 2 条走廊 dyn9 补飞前的 r02/r03 标 `in_batch1_slots=0`）。图像缓存 224×224 `rgb224.npy`。

**结果 2：离线 L3**（`results/tables/ds1_batch1_l3/`）：教师地图规划成功 99.2–99.8%；离线路线与教师之后实际飞行偏差中位 0.14 m（train）/ 0.14（val）/ 0.22（走廊），与 T25（≈0.1 m）同量级。

**结果 3：C3**（`results/tables/ds1_batch1_c3/`，ImageNet 特征，≥0.98 门槛 2%）：

| 查询 → 参考 | 近重复率 | 判定 |
|---|---|---|
| val → train | **13.7%**（148 帧，138 帧的近邻在 floorplan2-static） | ❌ 字面不过 |
| 走廊 test → train ∪ val | 1.97% | ✅（贴线） |
| 参照：训练族 → 其他训练族 | building 0% / floorplan2 2.6% / square 3.2% | — |

近重复帧是**白墙 + 地面**（画面下方红色为机体自身），灰度 std 中位 17 vs 其余 47；近重复对的标签距离（L4 ADE 中位 0.41 m）不比普通近邻对（0.36 m）更近 ⇒
[相关] 不是 T8 那种「同一地点、背标签」的泄露，是 ImageNet 0.98 门槛在无纹理画面上失效。门槛不改，LC1 主口径用去掉这 148 帧的 val-clean（近重复 0%）。

**结果 4：LC1**（`results/tables/ds1_lc1/`、`results/figures/ds1_lc1/curve.png`；val-clean，3 种子均值 ± 标准差）：

| 每变体条数 | 训练帧 | ADE (m) | turn_ADE (m) | heading r | detour_ADE (m, n=22) |
|---|---|---|---|---|---|
| 1 | 683 | 0.433 ± 0.023 | 1.044 ± 0.038 | 0.947 | 0.349 ± 0.047 |
| 2 | 1465 | 0.392 ± 0.011 | 0.899 ± 0.030 | 0.954 | 0.351 ± 0.011 |
| 4 | 2899 | 0.370 ± 0.008 | 0.800 ± 0.022 | 0.986 | 0.425 ± 0.027 |
| 6 | 4370 | 0.365 ± 0.014 | 0.741 ± 0.007 | 0.982 | 0.466 ± 0.044 |
| 基线：直飞目标 | — | 0.473 | 0.993 | 0.998 | 0.422 |
| 基线：平均轨迹 | — | 0.793 | 1.713 | — | 0.593 |

67→100%：ADE 改善 0.006 m = **0.5σ**（持平）；turn_ADE 改善 0.059 m = **3.6σ**（仍在上升）；detour_ADE 变差 1.1σ。
**预先定的判定：VOID**（val-clean NO_VERDICT ≠ val-all FLAT；val-clean 的 NO_VERDICT 来自 r 那一项）。

**观察**：
1. ⚠️ **heading r 判据退化**：「直飞目标」基线 r = 0.998、FDE 0.338 m（学生 0.52 m，更差）。L4 只看 ≈1.5 m（中位），末点方位几乎就是目标方向——
   r 只反映学生读没读目标向量，「贴地 r<0.2」这条永远触发不了。这是看到基线和前 4 个 run 之后发现的，判据没改，作废照记。
2. ⚠️ **L4 标签几乎不含避障**：偏离目标射线 >0.3 m 的帧 train 10.3%、**val 仅 2.0%（22 帧）**；同一批帧的离线 L3（5 m）为 42% / 37%。
   ⇒ LC1 测到的是「速度剖面 + 朝目标飞」，测不到绕障。detour 那 22 帧随数据增多变差，n 太小，不解读。
3. 学生 ADE 只比直飞基线好 0.11 m，FDE 比它差——末点距离（速度）学得不如直接用训练集平均弧长。
4. turn_ADE 在 100% 处仍以 3.6σ 下降：转弯帧（val-clean 28%）上数据还有用。
5. 子集固定（种子只改初始化），σ 不含「抽到哪几条 episode」的方差，偏乐观。
6. 训练 3000 步 ≈170 s / run（2080 Ti，图像全在内存）；12 个 run 共 36 min。

**结论 / 下一步**：LC1 **不能**回答「是否采第二批」。依据：预先判定作废；整体 ADE 持平但转弯帧 ADE 仍上升；val 的 L4 避障帧太少。
[相关] 证据更支持「在 L4 尺度上数据量已不是瓶颈，转弯段除外」，但这依赖假设「val 的 floorplan3 代表避障需求」，而数据显示它不代表（2% vs train 10%）。
待用户定：LC2 改用离线 L3（5 m）路线作标签重画（val 37% 绕行帧，约 36 min GPU，不需采集），还是直接按 turn_ADE 仍上升采第二批。
**Update condition**：若 LC2 上 67→100% 的绕行帧 ADE 改善 >2σ ⇒ 采第二批；若 ≤1σ 且整体持平 ⇒ 不采，瓶颈转向架构 / 标签层级。

---

## 2026-11-11 — ds1 第一批采集：34 条全部过验收（共飞 43 条）

**轮次**：R1 / ds1
**目的**：按 ds1 标准（文档 ②，用户 11-11 确认 5 条决定）采第一批 train 24 / val 4 / test 6。

**命令**（采集用系统 Python，验收用 conda dbc241）：
```bash
python kd_uav/eval/make_ds1_goal_sequences.py                       # batch1（34 条）
python kd_uav/eval/make_ds1_goal_sequences.py --first-los 0.5 \
  --spec configs/data/ds1_batch1b_full_spec.txt --detail configs/data/ds1_batch1b.yaml   # 重采用（再挑行改编号 → ds1_batch1b_spec.txt）
bash scripts/run_ds1_batch.sh configs/data/ds1_batch1_spec.txt      # 同法跑 batch1b（8 条）、batch1c（1 条）
EPS=$(cat configs/data/ds1_batch1{,b,c}_spec.txt | cut -d'|' -f1)
python kd_uav/eval/t21_cleaning.py --exp ds1_batch1 --raw-root data/raw/ds1 --episodes $EPS
python kd_uav/eval/ds1_acceptance.py --exp ds1_batch1 --episodes $EPS
```

**结果**（`results/tables/ds1_batch1/{acceptance,funnel}.csv`）：
| split | 飞了 | 过验收 | 过验收 episode 的保留帧 | 转向占比 |
|---|---|---|---|---|
| train | 30 | 24 | 4 370 | 24.3% |
| val | 5 | 4 | 1 078 | 20.3% |
| test（走廊冻结 6 段，教师基线） | 8 | 8 | 1 874 | 30.0% |
| 合计 | 43 | 36 | 7 322 | 25.2% |

原始 88 193 帧 ≈ 49 飞行分钟，16 GB；机时 12:40–14:29。

**观察**：
1. **单条只飞约 1 分钟**，不是标准预估的 3 分钟：12 个目标路线 40–110 m，教师约 0.8–1 m/s。train 保留帧 4 370，标准预估 14 400 ⇒ 第一批约为预估的 30%。
2. **仿真器 NaN 10/43 = 23%**（标准按 17%）。3 条起飞即损坏（0 保留帧），其余截断前的帧照常用。
3. **出生点第一条腿是教师失败的主因** [相关]：154 条已知起点的腿里，直线被墙挡（直线最小离墙 <0.35 m）的 9/16 STUCK，不挡的 1/138；
   失败 7/10 是第一条腿（第一条腿失败率 7/20）。机制推测：起飞时教师地图为空，局部规划（gp=off）直冲墙后锁死——未验证。
   ⇒ 重采起 `--first-los 0.5`：第一个目标必须与出生点直线通视。后续被挡腿 3/6 成功，是仅有的绕墙示范，不过滤。
   floorplan2-dyn12 r06（7/12）→ r07 12/12；building-4f r01（6/12）→ r07 9/12。
4. **square-dyn7 r06 被动态障碍撞到**：0.5 s 内速度 1→4 m/s、横移 1.5 m、离墙 0.20 m、倾角 29°，随后降到 0.3 m ⇒ 按「撞墙整条作废」。[轶事，1 例]
5. 验收脚本两处修正：存帧率只算飞行段（教师 STUCK 时 B 样条过期、采集端按设计不存帧，>1 s 空档不计）；起飞即 NaN 的 episode 离墙为 NaN，不再误判撞墙。
6. corridor-dyn9 r02/r03 在 NaN 前只飞了 3/6，虽过验收但教师基线不完整，补飞 r04/r05（冻结任务不变）。教师在走廊冻结任务上：静态 5/6、6/6、5/6；动态 5/6、5/6、4/6（不含 NaN 截断的两条）。

**结论 / 下一步**：第一批采集完成。待用户定：每条是否加长到约 36 个目标（≈3 分钟）以达到预估量；之后按清单做 processed 侧保留帧列表、离线 L3、C3 泄露核查、学习曲线。
⛔ 不过验收的 7 条（r02、r06 等）按标准保留在盘上，不进训练。

---

## 2026-11-04 — T26 深度图内容检查：深度可信；查出真值地图偏移并更正 T18/T21–T25

**轮次**：R1 / 采集前测试
**目的**：分层采集的深度图（L0_sensor/depth）内容是否可信：几何、0 值含义、与位姿的时间对齐

**命令**：
```bash
EPS=$(ls results/tables/T21_cleaning/frames_*.csv | sed 's#.*/frames_##; s#\.csv##')
python kd_uav/eval/t26_depth_check.py --exp T26_depth_check --episodes $EPS
```

**结果**（18 条 episode，3329 帧；详见 `results/tables/T26_depth_check/README.zh.md`）：
| 指标 | 值 |
|---|---|
| 静态图中心行深度误差中位 | 0.015–0.036 m（<0.2 m 占 94–100%） |
| 0 值含义 | 超出 ≈5 m 量程（真值 <4.8 m 处 98–100% 有读数） |
| 深度–位姿时延 | ≈1.5 ms（无） |
| 动态图「比真值近」 | 5–7%（= 移动障碍） |

**观察**：首轮 floorplan2 / corridor / building_2f 误差 0.36–0.78 m，形状吻合但整体平移 ⇒
`parse_world` 没读 Gazebo `<state>` 段的模型位姿（corridor 偏 11.26 m），也漏了碰撞体位姿。已修 `kd_uav/eval/t13_map_geometry.py`，重跑 T21/T22/T24/T25。

**结论 / 下一步**：
- 深度可直接作训练期监督 / 辅助信号（部署仍不可用，规则 4）
- 更正：C8 456 → 56 帧；保留 3209 → 3255；**building_2f 未撞墙**（教师原地 STUCK，原因未明）；**corridor 目标 4/5 本身不可达**，ds1 测试只用前 3 段的结论不变，但需重新采样 corridor 目标
- 已发布的三份交付文件中相关数字待同步

---

## 2026-10-28 — T18–T25 采集前测试收尾：体积、清洗、教师基线、地图、L3 离线

**轮次**：R1 / ds1 采集前测试（`33_ds1_plan.md` §14）。全部用分层采集节点、gp=off，18 条 episode / 34 161 原始帧
**命令**：
```bash
bash scripts/collect_layers_episode.sh <world> <world_path> <episode> "<goals>" false 0.1 1   # 单条
bash scripts/run_pre_ds1_batch.sh results/tables/T22_teacher_consistency/batch_spec.txt      # 批量 ~1.5 h
conda activate dbc241
python kd_uav/eval/t18_turn_sweep.py --exp T18_turn_ratio
python kd_uav/eval/t21_cleaning.py --exp T21_cleaning --episodes <ep...>
python kd_uav/eval/t22_teacher_consistency.py --exp T22_teacher_consistency --episodes <ep...>
python kd_uav/eval/t24_truth_route.py --exp T24_truth_route
python kd_uav/eval/t25_l3_offline.py --exp T25_l3_offline --episodes <ep...>
```

| 测试 | 结论 | README |
|---|---|---|
| T18 | 转向帧占比在 21–23% 饱和；加密目标增加锁死 ⇒ 30% 不再作门槛 | `T18_turn_ratio/` |
| T19 | 零丢帧；各层年龄 p95 <0.1 s；≈120 KB/帧（深度实测 57 KB） | `T21_cleaning/` |
| T21 | 保留 9.4%（健康 episode 11%，≈200 帧/飞行分钟）；C8 必须用真值地图 | `T21_cleaning/` |
| T22 | 教师自身 Fréchet：静态 0.12–0.23 m、稀疏动态 0.16–0.35 m、密集动态 2.9–13.7 m | `T22_teacher_consistency/` |
| T23 | building_4f ✅；building_2f 撞墙、两张 box 图相机不出图、room 起飞失败 ⇒ 剔除；10-22 square_box 验收作废（翻机） | `T23_map_recheck/` |
| T24 | 10 张图目标全部可达；教师路径 = 最优 0.95–1.01× | `T24_truth_route/` |
| T25 | 离线 L3 与实际飞行偏差中位 0.08–0.11 m（floorplan2） | `T25_l3_offline/` |

**下一步**：写交付文件（测试报告 / ds1 标准 / 影响文件中英版），等用户确认后才建 `data/raw/ds1/`

---

## 2026-10-28 — T17 L3 可用性：gp=on 15% 成功，失败全因 min-snap 锁死 ⇒ L3 改离线重算

**轮次**：R1 / ds1 采集前测试（`33_ds1_plan.md` §14）
**目的**：用户判断 L3 需要；按红队审查先做判别实验
**脚本**：`scripts/run_t17_l3.sh`、`scripts/t17_l3_recorder.py`、`kd_uav/eval/t17_l3_analysis.py`
**命令**：
```bash
bash scripts/run_t17_l3.sh --exp T17_l3_global_plan --rounds 2      # ~2.5 h，24 轮
conda activate dbc241 && python kd_uav/eval/t17_l3_analysis.py --exp T17_l3_global_plan
```

| | gp 关 | gp 开（timeout 0.1–5.0 合计） |
|---|---|---|
| 到达 ≥5/6 | 4/4 | 3/20（动态图 0/10） |
| 失败轮含 min-snap Not found | — | 17/17 |
| rrt_path 全程消息 | 0 | 270–1609 / 轮 |
| 成功轮离 rrt_path 中位 | — | 0.02–0.06 m |

**判定**（§14 预写的 update condition）：前半条不满足 ⇒ ds1 教师 `use_global_planner=false`；
L3 保留，改为离线重算（教师地图路线 + T24 真值路线）。采集节点已加 1 Hz 占据全图快照。

**更正**：T16 的 `rrt_path` 0 Hz 是窗口漏采；T15a「rrt_path 从未被执行」错误。详见
`results/tables/T17_l3_global_plan/README.zh.md`。

**下一步**：T18/T22/T23 批量（分层采集节点，gp=off）

---

## 2026-10-23 — T16 对照 CERLAB 官方文档复核：5 条「不可用」结论中 2 条需更正

**轮次**：R1 / ds1 采集前测试
**目的**：昨天判为「不可用」的内容，回到 CERLAB 原始项目说明做二次确认
**对照对象**：`github.com/Zhefan-Xu/CERLAB-UAV-Autonomy`（本地 HEAD `e045ce55` 与上游一致，
各子模块 `README.md` 即上游文档；顶层 README 不列话题）

| # | 昨天的结论 | 复核 |
|---|---|---|
| 1 | ESDF 话题不存在，要拿必须改源码 | ❌ **错，已更正** |
| 2 | `use_global_planner` 开启后教师完全不飞 | ⚠️ **下得太死，已更正** |
| 3 | `pwl_trajectory` 源码级不发布 | ✅ 确认，**范围扩大** |
| 4 | 机上无激光雷达 | ✅ 官方文档确认 |
| 5 | 只有 1 个前视 RGB-D，无全景 | ✅ 官方文档确认 |

### ⛔ 更正 1 —— ESDF 可以拿到

`map_manager/README.md` 明确提供 `roslaunch map_manager ESDF_map.launch`
（"The ESDF map is built upon on the occupancy map"）。核实：`launch/esdf_map.launch` 存在、
`cfg/esdf_map_param.yaml` 存在、`esdf_map_node` 已编译。

**前半句对**（dynamic_navigation 的地图不含 ESDF），**后半句错**（不必改源码）——
ESDF 可作**旁路节点**单独起，只订阅 depth + odom 自建地图。

**实测**：`/esdf_map/esdf` 在三种配置下稳定 **19.96 Hz / 5.3–7.3 MB/s**，与教师是否开全局规划无关。
⇒ ds1 的 L1 层**直接订阅教师口径的 ESDF**，不必自己做距离变换。
已落地 `ros_ws/src/uav_kd_data_collector/launch/esdf_map_side.launch`（参数复用教师的 `mapping_param.yaml`）。

### ⚠️ 更正 2 —— 全局规划是超时参数依赖的

`flight_base.yaml` 里 `use_global_planner: false` 与 `use_yaw_control: false` **都是出厂默认值**
⇒ 两者都是官方支持的可配置项。`trajectory_planner/README.md` 还把 RRT+min-snap 作为官方 demo。

实测（`floorplan2_static`，同一条 4 目标序列）：

| `rrt/timeout` | 路径 | 教师 |
|---|---|---|
| **0.1 s（出厂默认，T15a 用的值）** | 0.0 m | 无一次 `Trajectory generated successfully.` |
| 0.5 s | 0.0 m | 同上 |
| **2.0 s** | **11.0 m** | **2 次 `Trajectory generated successfully.`**（对照组 17.1 m） |

⇒ 正确表述：**出厂默认超时下全局规划无法产出可飞轨迹；放宽到 2.0 s 可部分恢复。
不是「功能不可用」，是「默认参数不够用」。**

连带作废 T15a 的推断「`rrt_path` 是一条从未被成功执行过的路线」。
**`rrt_path` 的可发布性重新变为未决**：三组都测到 0 Hz，但 case B 确实成功生成了轨迹并飞了 11 m，
按源码此时 `rrtPathMsg_` 应非空，10 s 的 `rostopic hz` 窗口可能漏采（B 组全程只有 2 次全局规划）。
**需长时间订阅计数重测后才能定论。**

### ✅ 确认 3 —— pwl 的结论可加强

`pwlTrajMsg_` 在**全部飞行模式**（navigation / dynamic_navigation / dynamic_exploration /
dynamic_inspection / navigation_node）赋值次数**均为 0**，只在发布前被读作非空判断。
类 `pwlTraj` 本身在用（`dynamicNavigation.cpp:339`），但结果写进局部变量喂给 B 样条优化器。

### ✅ 确认 4/5 —— 传感器

`uav_simulator/README.md` §V 列出机载话题仅 `/camera/{color,depth}/image_raw`、
`/camera/depth/points`，用词是 "the onboard camera"（单数），无任何 LiDAR 话题。

**措辞补充**：框架**本身支持 LiDAR 输入**（`sensor_input_mode: 0 # 0 camera 1: lidar`，
`occupancyMap.cpp:33` 读该参数），只是仿真的无人机模型没装。
准确说法是「框架支持 LiDAR，但仿真无人机没装，所以占据/ESDF 地图是深度相机建的」。

### 教训

**判定一个能力「不可用」之前，先读该模块自己的 README。**
昨天只查了 dynamic_navigation 用哪个地图类，没翻 map_manager 的文档就下了「必须改源码」的结论。
同理，判定一个参数「没用」之前，先看它的配套参数（`rrt/timeout`）是不是瓶颈。

**产物**：`results/tables/T16_cerlab_doc_recheck/{recheck.csv, README.zh.md}`、
`ros_ws/src/uav_kd_data_collector/launch/esdf_map_side.launch`、
`teacher_yaw_control.launch` 新增 `rrt_timeout` 参数

---

## 2026-10-22 — v3 目标序列：转向帧占比 12.2% → 21.5%，新增第 3 个训练地图族

**轮次**：R1 / ds1 采集前测试
**目的**：ds0_probe 实测转向帧仅 12.2%（要求 ≥30%），改目标生成器并验证

**三代采样器**（全部实现在 `kd_uav/eval/t13_map_geometry.py`，失败版本保留注释）：

| 版本 | 做法 | 转角中位 | 地图覆盖 | 转向帧占比 |
|---|---|---|---|---|
| v1 `sample_goals` | 随机合法点（6 个） | 83° | — | **12.2%** ❌ |
| v2 `turn_dense_sequence` | 短腿 + 大转角（14 个） | 150° ✅ | **3–18%** ❌ | 放弃 |
| **v3 `coverage_turn_sequence`** | **网格蛇形 + 格内急转（27 个）** | 116–132° | **71–84%** ✅ | **21.5%** ⚠️ |

⚠️ **v2 的教训**：转角做到 150° 达标，但序列全挤在起点附近半径 5 m 内 ——
**单项指标达标、整体没用**。v3 改两尺度（格间长腿管覆盖、格内短腿管转向）才同时拿到。

**v3 实测（4 张图各采一条完整 episode）**：

| 地图 | 帧数 | 转向帧占比 | 左/右 | 低速帧 |
|---|---|---|---|---|
| `floorplan2_static` | 2755 | **21.5%** | 54/46 | 5.3% |
| `building_4f_static` | 5099 | **23.9%** | 52/48 | 9.5% |
| `square_box_dynamic_8` | 7390 | **22.0%** | 43/57 | 33.4% |
| `floorplan3_box_static` | **0** | — | — | ⛔ ROS master 中途消失 |

**同图同链路、只换目标序列的直接对比**（`floorplan2_static`）：

| 指标 | v1 | v3 |
|---|---|---|
| 帧数 | 1504 | 2755 |
| 转向帧占比 | 12.2% | **21.5%**（↑76%） |
| 左/右平衡 | 69/31 ❌ | **54/46** ✅ |
| 低速帧 | 26.6% | **5.3%** ✅ |

**结论 / 下一步**：
- ✅ **阻塞 (a) 解除**：`building_4f_static` 验收通过 ⇒ 训练地图族达到 **3 个**（floorplan2 / square / building）
- ⚠️ **阻塞 (b) 未解除**：21.5–23.9% 仍差 ≥30% 目标 6–8 个百分点。
  下一个旋钮：`coverage_turn_sequence(grid=4, per_cell=4)`，格子更小 → 转弯更频繁
- ⛔ 新增未结项：`floorplan3_box_static` 采集中途 `ROSInterruptException: ROS shutdown request`，
  零帧。world 标注这次是对的（证明 env 传参 bug 已修），**需重试确认偶发/必现**

**产物**：`data/raw/ds0_probe__{floorplan2-static,building-4f-static,square-box-dynamic-8}__v3r01/`（probe，不进训练）、
`kd_uav/eval/t13_map_geometry.py` 的三代采样器、`docs/50_records/53_daily_2026-10-22.md`（当日小结）

---

## 2026-10-22 — ✅ 跨 world 端到端采集首次跑通（T13 硬阻塞解除）

**轮次**：R1 / ds1 采集前测试
**目的**：解除 ds1 的头号硬阻塞 —— 跨 world 的**完整采集**（起飞→飞行→落盘非零帧）至今从未成功过

**命令**（新建 `scripts/collect_one_episode.sh`，一条命令跑完整条链）：
```bash
bash scripts/collect_one_episode.sh floorplan2_static \
  /home/l/catkin_ws/src/uav_simulator/worlds/floorplan2/floorplan2_static.world \
  "ds0_probe__floorplan2-static__r01" \
  "-1.1,-4.7 0.5,-2.0 5.4,-3.9 7.7,-0.2 7.7,8.4 7.5,3.0" 2
bash scripts/verify_episode.sh ds0_probe__floorplan2-static__r01
```

**结果 ✅ 通过**：

| 项 | 值 |
|---|---|
| 图像帧数 | **1504** |
| 7 个 CSV 行数 | **全部 1504，与图像一致** |
| `goal_dx_b` 非零帧 | **1504 / 1504** |
| 目标数 | 12（6 个采样目标 × 2 圈） |
| 体积 | 76 MB |

**⚠️ 两个关键实现细节（都踩过）**：
1. **结束必须发 `SIGINT`** 给采集节点的 roslaunch —— 它靠 SIGINT 写 `metadata.yaml`，SIGKILL 会丢
2. `scripts/launch_collector.sh` 有两处交互式 `read -p` 确认，非交互环境要 `yes y |` 喂进去

**⛔ 我犯了与 `ep_v2_fp1_001` 完全相同的标注错误**：
`metadata.yaml` 记成 `world: corridor_dynamic_9_nohuman`，实际跑的是 `floorplan2_static`。
根因是我写成了 `WORLD=$X yes y | bash 脚本` —— **env 前缀只作用于 `yes`，不会传给管道后面的 `bash`**。
正确写法 `yes y | WORLD="$X" bash 脚本`。脚本已修，本条 episode 的标注已人工更正。

**QC 观察（对采集协议有直接影响）**：

| 指标 | 实测 | 对照目标 |
|---|---|---|
| 转向帧占比 | **12.2%** | §5.8.1 要求 ≥30% ❌ |
| 左/右转比 | 69% / 31% | 应接近均衡 ❌ |
| 低速帧 | 400 / 1504（26.6%） | 越低越好 |
| yaw 离群帧 | 21 | — |

⇒ **6 个随机采样的目标不足以产生足够的转向**。v2 pilot 在走廊里用 32 个密集目标才做到 23.1%。
**ds1 正式采集必须加大目标密度**，并让目标序列刻意制造掉头/岔路选择。

**结论 / 下一步**：跨 world 采集的硬阻塞**已解除**。
剩余开采阻塞：(a) 训练集只有 2 个地图族，需再验收 1–2 个；(b) 目标密度要调到转向帧 ≥30%。

**产物**：`data/raw/ds0_probe__floorplan2-static__r01/`（1504 帧，probe 用，不进训练）、
`scripts/collect_one_episode.sh`、`scripts/verify_episode.sh`

---

## 2026-10-22 — T13 地图可飞性验收：环形目标方法论作废，地图选择大改

**轮次**：R1 / ds1 采集前测试
**目的**：ds1 方案选的地图是否真的能让教师飞起来

**⛔ v1 方法论错误（用户在 Gazebo 目视发现）**：
用绕原点的环形目标（`4,0 0,4 -4,0 0,-4 6,2 -6,-2`），隐含假设自由空间在原点周围。
用户看到**隧道那一轮无人机在隧道外乱飞**，由此暴露问题。三类地图因此失效：
细长结构（tunnel，y 仅 [-8,0]）目标落在结构外；有内墙的（floorplan1/4）目标落在墙里；
空房间（square_static）目标全可达、看似完美。

**⚠️ 连带发现**：`square_static` **只有 4 面外墙、内部空无一物**，轨迹离墙中位 6.95 m。
v1 测出的"6/6、41.9 m、**0 次 collision replan**"被我排成最佳训练图 ——
**0 次 collision replan 不是优点，是"没有障碍物可撞"的警报。**

**新工具**：`kd_uav/eval/t13_map_geometry.py` —— 解析 world 的 SDF 几何，
算轨迹到墙面的距离，并**按真实几何采样合法目标**。
修了自身两个 bug：(a) 取到模型根位姿而非每面墙的 link 位姿（27 面墙算出 0.3 m 跨度）；
(b) `square_static` 的 20×20×0.01 **地板 box** 被当成墙 → 全图距离变 0。
**交叉验证**：修复后 floorplan1 解析出 **23 面墙、40×20 m**，与 `T8_cross_map` 文档独立记录吻合。

**v2 结果（按几何采样目标）**：

| 地图 | v1 | v2 | 离墙中位 | 判定 |
|---|---|---|---|---|
| `floorplan2_static` | 2/6, 20.8 m | **6/6, 32.1 m** | 2.26 m | ✅ |
| `floorplan2_dyn12` | 2/6, 19.8 m | **6/6, 33.9 m** | 2.25 m | ✅ |
| `square_dyn7` | 0/6, 1.2 m | **6/6, 46.0 m** | 2.83 m | ✅ |
| `floorplan3_static` / `_dyn8` | 4/6 | 6/6, 74–76 m | 4.87 / 5.05 m | ⚠️ 障碍稀疏 |
| `floorplan1_static` | 0/6, 0.0 m | 2/6, 21.1 m | 1.91 m | ⚠️ |
| `building_2f_static` | 5/6, 40.0 m | 2/6, 16.7 m | 0.55 m | ⚠️ 过紧 |
| `floorplan4_static` | 0/6 | 0/6, 1.1 m | **0.19 m** | ⛔ 飞不动 |
| `room_static` | 起飞失败 | 起飞但不动 | — | ⛔ |
| `tunnel_s_shape` | 5/6（无效） | 6/6（**无法验证**，mesh） | — | ❓ 搁置 |

**⭐ 新增选图维度：轨迹离墙中位 = 避障难度。**
>5 m 空地飞行（无可学）、**1.5–3 m 甜区**、<1 m 过紧（教师瘫痪）。
v1 完全没有这个维度，而它直接决定地图能不能教会避障。

**结论 / 下一步**：地图选择大改（`21_data_spec.md` §5.1）——
剔除 `square_static`（空房间）、`floorplan4`（太密）、`room_static`；`tunnel` 搁置；`floorplan3` 降级。
⛔ **训练集目前只剩 floorplan2、square 两个族，不足 3 个，开采前必须再验收 1–2 个。**

**产物**：`results/tables/T13_map_acceptance/`（`maps.csv` v1 作废对照、`maps_v2_sampled_goals.csv`、
`geometry_check.csv`、`README.zh.md`）、`scripts/map_acceptance.sh`、`kd_uav/eval/t13_map_geometry.py`

---

## 2026-10-22 — T15a 受控 A/B：`use_global_planner` 开启会让教师完全瘫痪

**轮次**：R1 / ds1 采集前测试
**目的**：T12 测出 `rrt_path` 需开 `use_global_planner` 才发布，但开启后观察到飞行劣化。
到底该不该开？n=1 的观察不足以定论，做受控 A/B。

**设计**：同地图（`floorplan2_static`）、同目标序列（`4,0 6,2 4,-2 2,2 5,0 1,0`，6 个目标）、
开/关各 3 轮，每轮全新 ROS master + 全新 Gazebo。
**脚本**：`scripts/run_global_planner_ab.sh`

**结果（3/3 完全一致）**：

| 配置 | 到达 | 路径长度 | collision replan | 耗时 |
|---|---|---|---|---|
| `use_global_planner=false`（默认） | **5/6 ×3** | 20.8 / 20.8 / 20.4 m | 8 / 9 / 3 | ~40 s |
| `use_global_planner=true` | **0/6 ×3** | **0.0 m ×3** | 0 ×3 | 78 s ×3 |

**开启后无人机一步都没动。** 不是"飞得差"，是**完全不飞**。

**机制（日志 + 源码双重确认）**：gp=true 的日志收到目标后只有三行然后彻底安静，
**全程没有一次 `Trajectory generated successfully.`**：
```
[AutoFlight]: Start global planning.
[AutoFlight]: Replan for new goal position.
[minSnapTraj]: Not found. Return the best. Please consider piecewise linear trajectory!!
```
日志实测的 RRT 参数解释了原因：`Ignore unknown: 1`、`Pass goal check: 1`、`Time out: 0.1`
⇒ RRT **把未知区域当可通行**，刚起飞时地图几乎全未知 → 规划出穿越未知空间的全局路线
→ polyTraj 最小 snap 拟合失败 → bspline 的 inputPathCheck 永不满足 → 不发 target_state → 不动。
且 `needGlobalPlan_` 只在收到**新目标**时重新置位（L425），不会自行恢复。

**⛔ 判定：不开全局规划。**
理由不是"教师飞行策略会变"，而是**教师在该配置下根本无法飞行**。

⚠️ **连带推翻 T12 的一个说法**：T12 测到 `rrt_path` 以 30.27 Hz 发布——话题层面属实，
但那是**一条从未被成功执行过的路线**在反复重发。当"选路标准答案"去蒸馏，
等于让学生学一条教师自己都飞不出来的路线。

**⇒ 改用离线方案**：教师保持默认配置采集（行为不变），事后用 episode 结束时的
完整地图快照 + `check_pos_collision` 离线算"选路真值"。基于完整信息，**质量高于 `rrt_path`**。

**保留意见**：只测 1 张地图、1 条目标序列、CERLAB 默认 RRT 参数（超时 0.1 s 很紧）。
调参有可能救活，但 (a) 调参本身即改变教师配置 (b) false 是 CERLAB 自己的默认值
(c) 为一条可离线重算的信号去调教师不划算。

**⭐ 副产品 —— 教师一致性基线（T15 本来的目标）**：
`gp=false` 下 3 轮完全可复现（到达 5/6 ×3、路径长度变异 <2%）。
⇒ **"轨迹相似度"作为评价指标有判别力**：教师自身噪声极小，学生的偏差不会被噪声淹没。
（注：静态地图、无动态障碍；动态地图的基线需另测。）

**产物**：`results/tables/T15_global_planner_ab/{runs.csv, README.zh.md}`、`scripts/run_global_planner_ab.sh`

---

## 2026-10-22 — T12 话题与带宽实测 ⚠️ 推翻两条采集方案假设

**轮次**：R1 / ds1 采集前测试
**目的**：ds1 方案里的话题清单全部来自源码静态扫描，必须实测核对真实命名空间、频率、带宽

**环境**：`floorplan2_static`（顺带验证跨 world 切换 ✅），教师 `use_yaw_control:=true`
**产物**：`results/tables/T12_topic_audit/`（`topics_passA_idle.csv`、`topics_passB_flying.csv`、`README.zh.md`）

**⛔ 方法论教训（本次踩到）**：**规划层与控制层话题只在主动导航期间发布。**
教师到达目标后停止规划，悬停时测会得到**假阴性** —— Pass A 把 L3/L4/L5 全测成"0 消息"，
实为教师已到达目标。同理 L2 动态障碍只在**动态世界**里有数据，静态世界恒为空。
⇒ 任何话题审计必须声明"在什么飞行状态下测的"。

**关键实测值**：

| 话题 | Hz | 带宽 |
|---|---|---|
| `/camera/color/image_raw` | 30.2 | **28.6 MB/s** |
| `/camera/depth/image_raw` | 30.1 | **37.1 MB/s** |
| `/camera/depth/points` | 30.0 | **304.8 MB/s** ⛔ |
| `/dynamic_map/2D_occupancy_map` | 10.0 | 3.49 MB/s |
| `/dynamic_map/voxel_map` | 10.0 | 1.77 MB/s |
| `/onboard_detector/tracked_bboxes` | 30.3 | 23.2 KB/s |
| `/dynamicNavigation/bspline_trajectory` | 30.1 | 67.5 KB/s（飞行中） |
| `/dynamicNavigation/input_trajectory` | 30.3 | 29.6 KB/s（飞行中） |
| `/autonomous_flight/target_state` | **200.0** | 18.5 KB/s（飞行中） |
| `/tracking_controller/trajectory_history` | 30.3 | 235.1 KB/s |

**⛔ 两条被推翻的假设**：

1. **ESDF 根本不存在。** 先前 `22_teacher_data_nodes.md` 把它评为 ⭐⭐「最贴近避障目标的监督信号」。
   源码核实：`dynamicMap` 与 `ESDFMap` 是 `occMap` 的**兄弟类**，dynamic_navigation 用前者，不含 ESDF。
   **替代**：ESDF 本质是占据栅格的距离变换，用 `2D_occupancy_map` 离线算一次即可，信号等价。

2. **L3 全局路线：参数是总闸**（⚠️ 本条当日经历两次判定，以第二次为准）

   **第一次判定（错误）**：测到 `rrt_path`/`pwl`/`poly` 三条全 0，判"L3 不可用"。
   **那是假阴性** —— 测量时无人机正卡在 (7.57, 9.68) 反复 collision replan，教师已劣化。

   **多地图复测后的正确结论**（`global_planner_by_world.csv`）：

   | world | `use_global_planner` | rrt_path | poly_traj | pwl | bspline | target_state |
   |---|---|---|---|---|---|---|
   | `floorplan2_static` | **true** | **30.27 Hz** | **30.30 Hz** | 0 | 30.27 | 200.0 |
   | `floorplan2_static` | false | 0 | 0 | 0 | 30.37 | 200.0 |
   | `corridor_dynamic_9` | **true** | **30.34 Hz** | **30.24 Hz** | 0 | 30.53 | 199.4 |
   | `floorplan1_static` | true | 0 | 0 | 0 | **0** | **0** |
   | `room_static` | true | — | — | — | — | 起飞失败 |

   **三层结论**：
   - **参数闸门（主因、全局）**：`use_global_planner` 默认 false。设 true 即可拿到 rrt/poly，
     不改 CERLAB 源码（`teacher_yaw_control.launch` 已加该参数）
   - **`pwl_trajectory` 源码级死亡（全局）**：`pwlTrajMsg_` 在 `dynamicNavigation.cpp` 里
     **全文件没有任何赋值**，只在 L519 被读取作非空判断 ⇒ 任何地图任何参数都不发
   - **每张地图还需各自"可飞"**：`floorplan1_static` 连 bspline/target_state 都是 0
     （教师压根没导航，疑目标点不可达）；`room_static` 起飞就失败。**与 rrt 无关**

   ⚠️ **代价仍然成立**：开启全局规划后教师不再是纯局部导航，实测飞行劣化。
   **这是"要不要改变教师飞行策略"的权衡，需用户拍板**，不是技术障碍。

   ⚠️ **对 ds1 地图选择的冲击**：方案里选的 `floorplan1`（测试集）与 `room` 在快测中
   **都没产出可用飞行**。⇒ 新增前置步骤：**每张候选地图先过"可飞性验收"**。

**对 ds1 方案的影响**：L1 只存 `occ`（ESDF 自算）；**L3 保留但需拍板是否开全局规划**；
L4 去掉 `pwl`，保留 `bspline` + `input_trajectory`（+ `poly`，若开全局规划）；
深度图必须转 16UC1 PNG 再存（原始 float32 是 37 MB/s）；`target_state` 实际 200 Hz（原文档记 ~100 Hz）；
**新增每张地图的可飞性验收**。

**📌 方法论教训**：话题审计**必须声明测量时教师处于什么飞行状态**。
本次同一话题在"教师劣化/已到达"与"教师正常导航"两种状态下测出相反结论。

---

## 2026-10-22 — T13 跨 world 采集 0 帧：根因确认 + 故障现场复现

**轮次**：R1 / ds1 采集前测试
**目的**：`ep_v2_fp1_001` 产出 0 帧，原因未定位，是 ds1 的硬阻塞

**证据 1 —— rosbag 核验**（`data/raw/ep_v2_fp1_001/rosbag/flight.bag`，5.5 GB，211 s）：

| 话题 | 消息数 |
|---|---|
| `/camera/color/image_raw` | **6349** ← 相机正常 |
| `/dynamicNavigation/bspline_trajectory` | 6413 ← 规划器在发 |
| `/CERLAB/quadcopter/odom` / `pose` | 5658 / 6205 |
| `/move_base_simple/goal` | 19 |
| **`/autonomous_flight/target_state`** | **0（整个话题不在包里）** |

⇒ **与 world 切换无关**。相机和规划器都正常，唯独教师的控制话题停发，
采集节点的同步器凑不齐一帧 → 零输出。
`metadata.yaml` 记成 corridor 只是 `WORLD` 变量硬编码导致的**标注错误**（实际跑的是 floorplan1）。

**证据 2 —— 本次意外复现了故障现场**：
T12 做到一半时无人机沉到**正好 (0,0,0)**（spawn 原点），`target_state` 随即停发。
与 `ep_v2_fp1_001` 完全同一机制。

**新发现（此前无记录）**：**一旦沉到原点，无法热恢复。**
- `rosservice call /gazebo/set_model_state` 报 `success: True`，但插件每步覆盖，无人机仍在 (0,0,0)
- 发 `/CERLAB/quadcopter/takeoff` 无效
- 重启教师也无效
- **只能重启整个仿真**（含 Gazebo），且必须在**全新 ROS master** 上起

**同时又踩了一次已记录的坑**：kill 掉 roslaunch 后 master 残留僵尸注册，
新节点静默退出（`rostopic list` 查不到任何教师话题）。必须把 `rosmaster`/`gzserver` 一并清干净。

**修复状态**：`scripts/launch_collector.sh` 已有两道预检（odom z<0.5 中止、`use_yaw_control` 校验）。
本次新增 `scripts/ros_env.sh`（统一 env 片段，`51_issues.md` 要求的预防措施）。

**⚠️ 仍未完成**：跨 world 的**完整采集**（起飞→飞行→落盘非零帧）**至今没有端到端成功过**。
T12 只验证了 world 切换本身可用（`sim_world.launch world:=floorplan2_static` 正常起、相机正常）。
ds1 开采前必须补这一步。

**产物**：`results/tables/T12_topic_audit/`、`scripts/ros_env.sh`、
`teacher_yaw_control.launch` 新增 `use_global_planner` 参数

---

## 2026-10-22 — 范围决定：弃用全部走廊数据，v2 改为多地图 + 全知识层采集

**轮次**：R1 / W1 → W3 过渡
**决策**（用户定，2026-10-22）：
1. **全部走廊（corridor）数据弃用**，v2 改用非走廊地图采集
2. **按数据类别分类存放**，尽可能多地采集教师能给的全部信息，**包括雷达/地图层**

**弃用清单**：`uav_kd_v002`（7 ep）、`testset_tnear`、`testset_tmid`、`ep_v2_pilot_00{1,2,3}`。
⛔ **"弃用"= 不再用于训练/评估，不是删除。** 按 CLAUDE.md §3 与 §14 全部保留在磁盘 ——
T1/T4/T7/T8/T9/T10 的结论都依赖它们。

⚠️ **`testset_tfar`（floorplan1）也不能当 v2 测试集**：它用 `use_yaw_control:=false` 采的，
而 v2 训练教师是 `true`。教师行为在训练/测试间变了会造成归因混杂。全部地图按 v2 协议重采。

**支持弃用走廊的实测证据**：T10 显示走廊里 66.9% 的转向帧，其视觉最近邻实际在 5 m 之外
（纯视觉混淆）；真正的目标歧义样本只占 4.8%。走廊结构单一、岔路少，是最差的训练场景。

**计划全文**：`20_architecture/21_data_spec.md` §5（地图选择 / 五个知识层的落盘形式 /
目录布局 / 位移采样 / 预算 / 执行顺序 / 风险）。

---

## 2026-10-22 — T11 采集预算：在状态空间里重算冗余，不用视觉口径

**轮次**：R1 / W1
**目的**：回答"v2 该采多少数据"。前提是先问清楚**什么才算冗余**。

**为什么不能直接用 T7 的 2.28×**：T7 在视觉特征空间量冗余，而 T10 证明
视觉相似 ≠ 同一状态（sim≥0.95 的配对 97.8% 相距 >5 m）。
**按视觉近邻去重会删掉真正不同的状态。** 改在决定动作的状态空间里量：

```
状态 = 位置格(0.5 m) × 航向格(30°) × 机体系目标方位格(30°)
```

**脚本**：`kd_uav/eval/t11_coverage_budget.py`（新建，纯 CSV 分析，不需要 GPU）
**命令**：
```bash
python3 kd_uav/eval/t11_coverage_budget.py --exp T11_coverage_budget
```

**结果**（按采集协议分组，⚠️ 不能混在一起取中位数）：

| | v2 协议（yaw_control=true，3 条 pilot） | 测试集协议（false，6 条） |
|---|---|---|
| 真实冗余（帧/状态） | **7.94×** | 17.31× |
| 飞行段产出率 | 978 帧/分钟 | 870 帧/分钟 |
| 新状态产出率 | 115.8 状态/分钟 | 52.5 状态/分钟 |
| 转向帧占比 | **24.1%** | 0.0%（教师不边飞边转，符合预期） |
| 0.25 m 位移采样保留率 | **12.2%** → 119 帧/分钟 | 10.5% → 92 帧/分钟 |

⭐ **7.94 × 12.2% ≈ 0.97 帧/状态** —— **按 0.25 m 位移采样恰好等价于状态级去重。**

**覆盖饱和（每 30 s 新增多少新状态）**：
`ep_tfar_001`: 34→43→45→19→52→45→12→20→**1**→11；`ep_v2_pilot_003`: 72→135→54→77→24→44→12。
⇒ 单条 episode 的新状态产出在第 4–5 分钟掉到个位数。
**多条短 episode（换目标序列）优于少数长 episode。**

**观察**：
1. 走廊 7.94× vs 测试集协议 17.31× 的差异，主要来自**目标密度**：目标越密，
   同一位置配的目标方位越多，状态数越多、冗余越低
2. `data/raw` 总共 49 GB，其中 **37 GB（75%）是 rosbag** —— 训练永远读不到。
   `record_bag` 保持 `false` 是最大的一个精简杠杆
3. 单帧图像 132.5 KB；L1 地图裁片（64×64 occ+esdf）约 12 KB，**增量不到 10%**

**结论 / 下一步**：第一批预算 **104 分钟飞行 / 6 个地图族 / ≈12,400 帧 / ≈1.8 GB**
（不去重会是 101,712 帧 / 13 GB，8.2× 浪费）。
⛔ **"多少够"没有先验答案** —— 第一批采完按 episode 抽 25/50/100% 画学习曲线，
看 T-far 口径的幅值比 + r 是否还在上升。判据见 `21_data_spec.md` §5.5。

**产物**：`results/tables/T11_coverage_budget/{coverage.json, per_episode.csv}`（18 条 episode 全量）

---

## 2026-10-22 — T10 矛盾配对的几何性质 ⚠️ 更正 T9 的叙事（结论不变，证据换了）

**轮次**：R1 / W1（T9 的自查）
**目的**：T9 说"同一个走廊位置、几乎同一幅画面，教师这次转弯下次直行"。
**那些配对真的在同一个位置吗？** 这个前提 T9 没验证。

**为什么必须查**：两种矛盾长得一样，修复手段却相反 ——
目标歧义（同位姿、动作相反）只能靠**目标向量**修；
视觉混淆（配对相距很远）靠**几何/位置信息**（地图、ESDF、位姿、时序）就能修。
修错了会白做一轮。

**脚本**：`kd_uav/eval/t10_conflict_geometry.py`（新建）
**命令**：
```bash
conda activate dbc241 && cd /home/l/uav_kd_project
python kd_uav/eval/t10_conflict_geometry.py --exp T10_conflict_geometry
```
做法：用 `data/raw/<ep>/pose.csv`（仿真真值）给 T9 的每一个配对算 Δxy / Δyaw。
1183 个转向帧配对**全部**能算出位姿。

**结果**：

| 相似度阈值 | 配对数 | Δxy 中位数 | Δyaw 中位数 | 同位姿占比 | **相距 >5 m** | 符号相同 |
|---|---|---|---|---|---|---|
| ≥0.85 | 684 | 10.42 m | 53.7° | 5.4% | 70.8% | 6.6% |
| ≥0.90 | 444 | 14.24 m | 69.5° | 4.3% | 76.4% | 5.0% |
| ≥0.95 | 186 | 16.05 m | 95.7° | 2.2% | **97.8%** | 0.0% |
| ≥0.98 | 42 | 16.04 m | 118.0° | 0.0% | **100.0%** | 0.0% |

（"同位姿" = Δxy < 1.0 m 且 Δyaw < 30°）

⭐ **同位姿配对共 57 个，其中 100% 的动作仍然矛盾（|Δyaw_rate| > 0.15）。**

**观察**：
1. ⚠️ **T9 的那句话说错了。** 相似度 ≥0.95 的配对 **97.8% 相距 5 m 以上**（中位 16 m，
   航向差中位 96°）；≥0.98 的 42 对**全部**相距 >5 m。它们是**视觉混淆**
   —— 走廊不同段在 ImageNet 特征空间里看起来一样（典型是朝着空白墙面），
   **不是**教师在同一地点做了不同决定
2. ⚠️ T9 图上"越像越矛盾"那条曲线，**主要测的是特征空间分不清地点**。
   图 (a) 也直接看得到：相似度越高，真实距离反而越大（0.95+ 的点全在 15–17 m 带上）
3. ✅ **但 M2 的结论本身站得住，只是证据换了**：57 个真正同位姿的配对里，
   **100% 动作矛盾**。只有在同位姿时"环境信息相同、动作不同"才真的成立 ——
   这才是"必须加目标向量"的正确证据。样本小（57 vs 186），但口径正确
4. 两类缺陷是**独立**的，不是二选一：目标向量只修 (b)，几何/全景类手段只修 (a)

**结论 / 下一步**：
- **M2（目标不可观测）判定维持**，但 `41_diagnostics.md` §T9 与所有对外材料的**措辞必须改**：
  不能再说"同一幅画面对应相反动作"，正确说法是
  "**在真正同位姿的 57 对中，动作 100% 矛盾**"
- 新增一个此前没有记录的缺陷：**v1 的表征连"这是不是同一个地方"都分不清**。
  这对 R2 的架构选择有直接影响（时序融合 / 几何监督的价值被低估了）
- ⚠️ 下次组会若已讲过 T9 的旧说法，**需要主动更正**。`results/figures/T9_ambiguity/README.zh.md`
  已加显著警告块指向本实验

**产物**：`results/figures/T10_conflict_geometry/{conflict_geometry.png, README.zh.md}`、
`results/tables/T10_conflict_geometry/{conflict_geometry.json, pairs.csv}`（1183 对全量，含 Δxy/Δyaw，可自行重切阈值）

---

## 2026-10-06 — T9 动作歧义性 ⭐⭐ v1 失败的根本原因

**轮次**：R1 / W1（T4 改问法后的正确版本，取代 T4 的旧结论）
**目的**：前视图像**是否足以决定**教师的转向动作？若不足，`图像 → yaw_rate` 就是一对多映射，
MSE 回归的最优解是条件均值，转向会被**数学上必然地**抹平 —— 与容量、数据量、训练技巧全无关。

**脚本**：`kd_uav/eval/t9_action_ambiguity.py`（新建）
**命令**：
```bash
conda activate dbc241 && cd /home/l/uav_kd_project
python kd_uav/eval/t9_action_ambiguity.py --exp T9_ambiguity
```

**做法**：对 v002 train 的每个转向帧（`|yaw_rate|>0.15`，1183 个），在**其他 episode**
中检索视觉最近邻，比较两者 yaw_rate。排除同 episode 是关键 —— 同一轨迹内相邻帧当然一致。
特征用**未微调的 ImageNet backbone**（用训练好的 backbone 会循环论证，它已背下训练集）。

**结果**（n_frames=6722，n_turn=1183）：

| 相似度阈值 | 配对数 | 近邻转向方向相同 | ⭐近邻是"直飞" | \|Δyaw\|/σ |
|---|---|---|---|---|
| ≥0.85 | 684 | 6.6% | 86.1% | 1.81 |
| ≥0.90 | 444 | 5.0% | 89.4% | 1.81 |
| ≥0.95 | 186 | **0.0%** | **100.0%** | 1.81 |
| ≥0.98 | 42 | **0.0%** | **100.0%** | 1.81 |

**对照组**（另取直飞且在运动的 5539 帧重做检索，两列各除以自身维度在训练集上的 σ）：
转向帧 `|Δyaw_rate|/σ = 1.81`，直飞帧 `|Δvx_b|/σ = 0.54–0.98`。

**观察**：
1. **图像越像，标签越矛盾**（相同率 6.6% → 0.0%，近邻是直飞 86.1% → 100%）。
   反直觉但合理：越像说明两帧越接近同一物理位置，而同一位置在不同 episode 因目标不同，动作越可能相反
2. **同一模型、同一批数据，图像能决定的量（前进速度）学会了，图像决定不了的量（转向）没学会** ——
   这是最干净的对照，排除了"模型/数据/优化"的一切解释
3. `|Δyaw|/σ=1.81` 在四个阈值上完全相同，因为中位数恰好落在教师的量化档位
   `desired_angular_velocity=0.5 rad/s` 上（见 `51_issues.md` 2026-09-11 条）
4. ⚠️ 相似度是在 ImageNet 特征空间算的，绝对值不宜过度解读；结论依赖的是**趋势**与**极端值**，两者都稳健
5. ⚠️ 只在 v002（corridor）上做。新地图岔路更多，歧义应更严重，但**尚未测量**

**结论 / 下一步**：**v1 失败的根因是输入信息不完备（缺目标向量），不是容量、数据量或优化。**
- 容量 ❌（训练集 yaw MSE 0.0009）、数据量 ❌（加再多同样模糊的数据条件均值不变）、优化 ❌（收敛良好）
- **M2 成立**；T1 的"泛化失败"判定被进一步解释为"不存在可泛化的规则可学"
- v002 **7 条 episode 全部无 `goal.csv`**，这是它无法挽救的根本原因 → 必须重采
- 采集节点已于 2026-10-06 补上 `goal.csv`（`21_data_spec.md` §3.1）
- 架构侧必须补 **Goal Encoder**（`20_architecture.md` §2 已设计，**代码未实现**）

**产物**：`results/figures/T9_ambiguity/action_ambiguity.png` + `README.zh.md` / `README.en.md`、
`results/tables/T9_ambiguity/{ambiguity.json, top_conflict_pairs.csv}`（相似度最高的 40 组冲突样例，可人工目视复核）

---

## 2026-10-06 — T8 跨地图评估 + T4 泄露核查（⚠️ 推翻历史 val 数字）

**轮次**：R1 / W1
**目的**：(1) v002 的 val 是否存在视觉泄露 (2) 去掉泄露后 v1 学生的真实泛化水平是多少

**命令**：
```bash
conda activate dbc241 && cd /home/l/uav_kd_project
# 泄露核查（三级测试集 vs v002 train）
for lvl in tnear tmid tfar; do
  python kd_uav/eval/t4_neighbor_conflict.py \
      --dataset data/processed/uav_kd_v002 --ref-split train \
      --query-dataset data/processed/testset_$lvl --query-split test --exp T4_leak_$lvl
done
# 跨地图评估（3 模型 × 3 级，不重训）
for lvl in tnear tmid tfar; do
  for run in runs/bc_v002/20260701_142506 runs/traj_kd/20260702_131051 runs/self_red_wp/20260704_162940; do
    python kd_uav/eval/t1_train_reconstruction.py --run $run --ckpt best \
        --dataset data/processed/testset_$lvl --splits test --exp T1_cross
  done
done
```

**结果 1 — 泄露核查**（余弦相似度 ≥0.98 视为近重复，门槛 2%，ImageNet backbone）：

| 级别 | 地图 | ≥0.98 全部帧 | ≥0.98 转向帧 | 判定 |
|---|---|---|---|---|
| **v002 原 val（对照）** | corridor | **13.6%** | **32.9%** | ❌ 严重泄露 |
| T-near | `corridor_dynamic_9` | 3.75% | 11.00% | ❌ 仍有重叠（设计如此） |
| T-mid | `corridor_static` | 3.76% | 10.66% | ❌ 仍有重叠（设计如此） |
| **T-far** | `floorplan1_dynamic_16` | **0.00%** | **0.00%** | ✅ 完全无泄露 |

模型表现是相似度的**阶梯函数**（val 转向帧）：≥0.98 幅值比 0.767 / 漏检 0.0%；
0.90–0.95 幅值比 0.362 / 漏检 42.9%；0.85–0.90 幅值比 0.361 / 漏检 60.0%。
⇒ **"模型能转向"的证据其实是检索，不是推理。**

**结果 2 — 跨地图真实水平**（不重训任何模型，v1 权重 + v1 架构）：

| 模型 | v002 val（泄露） | T-near | T-mid | ⭐T-far（干净） |
|---|---|---|---|---|
| BC 转向幅值比 | 0.452 | 0.219 | 0.282 | **0.198** |
| TrajKD | 0.246 | 0.133 | 0.187 | **0.140** |
| SelfRedWP | 0.267 | 0.111 | 0.133 | **0.273** |
| **BC 的 Pearson r** | **0.455** | 0.053 | 0.064 | **0.073** |
| BC 回归斜率 | — | 0.010 | 0.011 | 0.044 |

R²（BC）：T-near −0.119 / T-mid −0.273 / **T-far −0.402**（vx_b 为 −1.241）—— **比输出常数还差**。

符号正确率对照多数类基线：T-near 55.4% vs 63.2% ❌、T-mid 50.6% vs 67.8% ❌、T-far 60.1% vs 50.4% ✅。
**在同走廊的两级上模型还不如"永远猜右转"**，且 64–70% 的时候预测左转，与标签分布（60–68% 右转）相反。

**观察**：
1. **泄露把历史分数抬高了约 2.3 倍**（BC 幅值比 0.452 → 0.198）。所有基于 v002 val 的数字都需重新表述
2. T-near 是**同一条走廊**、只换轨迹，r 就从 0.455 掉到 0.053 —— 差距全部来自那 13.6% 近重复帧
3. ⚠️ **幅值比不能单独报**：SelfRedWP 在 T-far 幅值比最高（0.273）但 r 最低（0.022），单看幅值会得出相反结论。
   **跨臂比较必须幅值比 + 相关系数同时报**（已补进 `40_experiments.md` §4.1）
4. ⚠️ **T4 的旧结论（2026-10-06 早些时候）是错的，已更正**：旧版比的是 v002 val→train，
   而 val 的 `ep_test_006` 与 train 的 `ep_test_007` 走同一段走廊 —— 匹配上的帧动作一致**恰恰就是泄露本身**，
   不是"标签一致"的证据。旧版得出"78.1% 符号相同、21.9% 近邻直飞 → 学习问题"，
   T9 的正确做法（训练集内跨 episode）给出 0.0% / 100.0%。
   **方法论教训：比对两个有重叠的集合，得到的"一致性"是重叠本身，不是规律。**
   `results/figures/T4/` 保留作为该教训的记录
5. T-near 与 T-mid 泄露率几乎相同（3.75% vs 3.76%）——"换静态障碍布局"对视觉分布影响很小，
   走廊主体结构主导。**三级梯度实际只拉开两级（近 / 远）**，中间级失效
6. `ep_tfar_002` 第 6591 帧起 z<0.5 坠机，未纳入 T-far，故 T-far 只有 1 条 episode。
   数据按 CLAUDE.md §14 保留在磁盘

**结论 / 下一步**：**v1 基线的真实水平是"不具备可迁移的转向能力"**，而非此前以为的"转向幅度不足"。
⚠️ **决策门 G1 的判据（部署期 yr_std ≥ 0.20）必须重新表述** —— 它是在被泄露抬高的尺度上定的，
且 yr_std 单独不足以判定（SelfRedWP 的反例）。建议改为"T-far 口径下幅值比 ≥ 0.5 **且** r ≥ 0.4"，
具体数值待 Goal Encoder 跑出首个点后标定。原因分析见同日 T9 条目。

**产物**：`results/figures/T8_cross_map/decay_curve.png` + `README.zh.md` / `README.en.md`、
`results/figures/T1_cross/`（9 张逐模型散点）、`results/figures/T4_leak_{tnear,tmid,tfar}/`、
`results/tables/T8_cross_map/summary.csv`（9 组评估汇总）、`results/tables/T1_cross/`、`results/tables/T4_leak_*/`

---

## 2026-10-06 — 干净测试集采集：三级分布偏移梯度（6 条 episode）

**轮次**：R1 / W1（T8 的前置）
**目的**：v002 的 val 被泄露污染，需要一组**与训练集无视觉重叠**的测试集来测真实泛化水平

**设计**：三级分布偏移，**不重训任何模型**，只换评估集

| 级别 | 地图 | 与训练集的差异 | 帧数 |
|---|---|---|---|
| T-near | `corridor_dynamic_9` | 同一条走廊 + 动态行人 | 12978 |
| T-mid | `corridor_static` | 同一条走廊，静态障碍布局不同 | 13523 |
| T-far | `floorplan1_dynamic_16` | **完全不同的建筑**（40×20 m，23 段墙） | 9241 |

⚠️ **测试采集全部用 `use_yaw_control:=false`**，与 v002 训练时的教师行为一致。
若测试教师改成边飞边转，模型失败就有两个混杂原因（地图变了 + 教师变了），无法归因。

**同日上线的采集侧变更**：
- 采集节点补 `goal.csv`（订阅 `/move_base_simple/goal`，记录 `goal_dx_b` / `goal_id`）→ `21_data_spec.md` §3.1
- `metadata.yaml` 增加 `filters`（speed_min 0.3 / yaw_rate_max 3.0 / turn_threshold 0.15）与 `qc` 段
- 新增 `scripts/qc_episode.py`（逐 episode 验收）、`scripts/fly_goal_sequence.py`（可复现目标序列）
- 新增 `ros_ws/.../launch/sim_world.launch`（切换 world，不改 uav_simulator）

**产物**：`data/raw/ep_t{near,mid,far}_00{1,2}`、`data/processed/testset_t{near,mid,far}`

---

## 2026-09-22 — T7 数据集冗余度：v002 有 2.28× 近重复

**轮次**：R1 / W1
**目的**：v002 的 6722 帧里有多少是互相近重复的？"有效数据量"到底是多少

**脚本**：`kd_uav/eval/t7_redundancy.py`（新建）
**命令**：
```bash
conda activate dbc241 && cd /home/l/uav_kd_project
python kd_uav/eval/t7_redundancy.py --run runs/bc_v002/20260701_142506 --exp T7            # 训练后的 backbone
python kd_uav/eval/t7_redundancy.py --run runs/bc_v002/20260701_142506 --backbone imagenet --exp T7_imagenet
```

**结果**（相似度阈值 0.98，贪心去重）：

| backbone | split | 帧数 | 相邻帧 cos 中位数 | 去重后保留 | 压缩倍数 |
|---|---|---|---|---|---|
| **ImageNet（未微调）** | train | 6722 | 0.9869 | 2942（43.8%） | **2.28×** |
| ImageNet | train 转向帧 | 1183 | — | 654 | — |
| 训练后 backbone | train | 6722 | 0.9753 | 5006（74.5%） | 1.34× |
| 训练后 backbone | val | 935 | 0.9695 | 760（81.3%） | 1.23× |

**观察**：
1. ⚠️ **必须用未微调的 ImageNet backbone 量冗余**。训练后的 backbone 已背下训练集，
   会人为拉开近重复帧的表征距离，**把冗余低估了一倍**（1.34× vs 2.28×）。
   这条教训同样适用于 T4 / T9 的近邻检索，两者都已改用 ImageNet 特征
2. 35.4% 的相邻帧相似度 >0.99 —— 采集帧率相对飞行速度过高
3. v002 的"有效帧数"约 2900，不是 6722

**结论 / 下一步**：v2 采集应降采样或按位移采帧，而非按时间固定帧率。
**去重子集对比训练（同一架构在 6722 帧 vs 2942 帧上训练）尚未跑** —— 它才能回答"冗余是否真的浪费了算力"。
该实验优先级低于 Goal Encoder（T9 已证明冗余不是失败主因）。

**产物**：`results/tables/T7/{redundancy.json, train_keep_idx.npy, val_keep_idx.npy}`、
`results/tables/T7_imagenet/{redundancy.json, train_keep_idx.npy}`

---

## 2026-09-22 — v2 采集管线 pilot：3 条通过 + 1 条失败（0 帧）

**轮次**：R1 / W1
**目的**：带 `use_yaw_control:=true` + `goal.csv` 的新采集管线能否产出合格 episode

**命令**：
```bash
bash scripts/launch_sim.sh                                   # 终端 1
bash scripts/launch_collector.sh ep_v2_pilot_00X             # 终端 2
python3 scripts/fly_goal_sequence.py --goals <序列>           # 终端 3
python3 scripts/qc_episode.py data/raw/ep_v2_pilot_00X       # 验收
```

**结果**（`metadata.yaml` 的 `qc` 段，world 均为 `corridor_dynamic_9_nohuman`）：

| episode | 帧数 | n_goals | 转向帧占比 | 左/右 | 低速帧 | yaw 离群帧 |
|---|---|---|---|---|---|---|
| ep_v2_pilot_001 | 8247 | 10 | 4.89% | 41.7 / 58.3 | 6566 | 42 |
| ep_v2_pilot_002 | 3307 | 20 | 17.90% | 62.5 / 37.5 | 720 | 156 |
| **ep_v2_pilot_003** | 3959 | 32 | **23.06%** | **54.2 / 45.8** | 250 | 143 |
| ⛔ ep_v2_fp1_001 | **0** | 19 | — | — | — | — |

**观察**：
1. **目标序列密度直接决定转向帧占比**：10 目标 → 4.9%，20 → 17.9%，32 → **23.1%**。
   pilot_001 的 6566 低速帧说明大量时间在等待/悬停。⇒ 正式采集按 pilot_003 的目标密度
2. 左右转随目标密度上升而趋于均衡（58/42 → 54/46），满足 `21_data_spec.md` §4.3
3. 23.1% 仍低于 §5.1 的 ≥30% 目标 —— 需要更密的掉头/岔路目标，或按位移采帧（见同日 T7 条）
4. ⛔ **ep_v2_fp1_001 产出 0 帧**：rosbag 5.5G 正常落盘、`n_goals=19` 说明目标确实发出去了，
   但 7 个 CSV 全部只有表头、images 为空。`metadata.yaml` 里 `world: corridor_dynamic_9_nohuman`
   与 episode 名 `fp1`（floorplan1）**不一致**，疑似 world 切换与采集节点的参数没对上
   （参考 `51_issues.md` 的"`world_name` 无法通过命令行覆盖"条）。**原因未定位，见 `51_issues.md` 同日条目**
5. 三条 pilot 的 `result.success` / `collision` 仍是 `null` —— 目视复核未做

**结论 / 下一步**：管线本身通过（`goal.csv` 字段齐全、QC 自动产出）。
两个未结项：(a) ep_v2_fp1_001 的 0 帧原因 (b) 跨 world 采集未验证成功过一次。
⚠️ 正式全量采集**不应在 (a) 定位之前启动** —— 换地图是 v2 数据集的硬需求（T8 已证明同走廊测不出泛化）。

---

## 2026-09-22 — Pilot 复测：5 分钟 A/B（use_yaw_control），含稳定性与阈值标定

**轮次**：R1 / W1（2026-09-11 的 100s pilot 加长复测）
**目的**：(1) 稳定性是否被 yaw 控制拖坏 (2) `is_turning` 阈值如何重标定 (3) 左右转是否均衡

**命令**：同 world（`corridor_dynamic_9`）、同起点（set_model_state 复位原点）、
**同一条 10 目标序列**（含 4 次掉头，左右摆各半），各跑 300 s：
```bash
bash scripts/launch_sim.sh
roslaunch uav_kd_data_collector teacher_yaw_control.launch use_yaw_control:=false  # A
roslaunch uav_kd_data_collector teacher_yaw_control.launch use_yaw_control:=true   # B
python3 scripts/probe_teacher_yaw.py --duration 300 --out <out>.csv
```
⚠️ 每组必须在**全新 ROS master** 上起：pkill 掉教师后 master 会残留僵尸注册，
新节点报 `XmlRpcClient::writeRequest: Connection refused` 后静默退出（本次踩过一次）。

**结果 —— 飞行段口径（speed>0.3 且 |yr|≤3）**：

| 指标 | A：false | B：true |
|---|---|---|
| 飞行段帧数 | 10534 | 13238 |
| yaw_rate 唯一值 | **1** | **2545** |
| 恰为 0 | **100.0%** | 59.3% |
| `[0.01,0.30)` 间隙帧 | **0** | 1993 |
| ⭐ 飞行中的转向帧 | **0** | **4134（31.2%）** |
| 转向帧 speed 中位数 | —— | 0.6929 |
| 左 / 右转 | —— | 42.2% / 57.8% |

**稳定性（同序列可比）**：

| | Traj gen fails | collision replan | optimizer fail |
|---|---|---|---|
| A | 3 | 24 | 6 |
| B | 3 | 23 | 8 |

**观察**：
1. **A 组飞行段转向帧 = 0（精确零，非近似）**。比 09-11 的 100s 版（99.9%）更强：
   教师在默认配置下**从不边飞边转**是确定性事实
2. **稳定性与 yaw 控制无关**：A/B 失败次数几乎相同，失败源于这条刻意苛刻的目标序列
   （10 个目标约 3 个未到达）。开启参数不降低教师稳定性
3. ⚠️ **修正 09-11 的结论**："0.15 阈值作废"下早了。那次 B 组转向帧只有 8.6%，
   是被 atan2 低速抖动段稀释所致。飞行段口径下 **0.15 给出 31.2%**，正好满足
   `21_data_spec.md` §5.1 的 ≥30% 目标，**阈值 0.15 可继续沿用**
4. ⚠️ **新缺陷**：`atan2(vel_y,vel_x)` 在低速时剧烈抖动，speed∈[0.05,0.20) 区间有 9.97%
   的帧 |yr|>3 rad/s（max 489）。采集必须按 speed 分层或对目标偏航限幅（见 `51_issues.md`）
5. 左右转 42/58，远好于 v002 val 的 100% 右转，满足 §4.3 的划分要求

**结论 / 下一步**：`use_yaw_control:=true` 通过全部验收，可用于 v2 正式采集。
采集协议需补两条：飞行段过滤（speed>0.3）、逐 episode 剔除轨迹生成失败段。
下一步：更新采集协议 → 正式采集 v2 数据。

**产物**：`results/figures/pilot_yaw_control/A_vs_B_5min.png`
＋ 中英对照图表说明 `A_vs_B_5min.zh.md` / `A_vs_B_5min.en.md`（逐图解读、关键数字、读图注意事项、复现命令）、
`results/tables/pilot_yaw_control/probe_5min_{A_noyawctrl,yawctrl}.csv`

---

## 2026-09-11 — Pilot：教师偏航模式 A/B 测试（use_yaw_control）

**轮次**：R1 / W1（T1 的后续，采集协议前置验证）
**目的**：教师是否"边飞边转"？`use_yaw_control:=true` 能否让 yaw_rate 变成连续量？

**新增文件**：
- `ros_ws/src/uav_kd_data_collector/launch/teacher_yaw_control.launch`（覆盖 ROS 参数，不改 CERLAB 源码）
- `scripts/probe_teacher_yaw.py`（轻量探针：只订阅 target_state + odom，不存图像）

**命令**：
```bash
# 终端 1
bash scripts/launch_sim.sh
# 终端 2（A 组 / B 组分别跑）
roslaunch uav_kd_data_collector teacher_yaw_control.launch use_yaw_control:=false   # A
roslaunch uav_kd_data_collector teacher_yaw_control.launch use_yaw_control:=true    # B
# 终端 3：探针 + 相同目标序列 (16,0) -> (2,0) 掉头 -> (16,-1.5)
python3 scripts/probe_teacher_yaw.py --duration 100 --out /tmp/probe.csv
```
两组同一 world（`corridor_dynamic_9`，含动态行人）、同一起点（set_model_state 复位到原点）、同一目标序列。

**结果**：

| 指标 | A：use_yaw_control=false | B：use_yaw_control=true | v002 基线 |
|---|---|---|---|
| valid_motion 帧数 | 10130 | 6354 | 7657 |
| yaw_rate 唯一值个数 | 32 | **663** | 40 |
| 恰为 0 的比例 | 83.8% | **57.3%** | 82.3% |
| `[0.01,0.30)` 区间帧数 | 0 | **576** | 0 |
| 转向帧占比 (\|yr\|>0.15) | 16.2% | 8.6% | 17.7% |
| ⭐ 转向帧 speed 中位数 | **0.0000** | **0.7125** | 0.0000 |
| ⭐ 转向帧中 speed<0.05 比例 | **99.9%** | **1.6%** | 100.0% |

**观察**：
1. **A 组精确复现 v002**（83.8% vs 82.3% 零值、间隙均为 0 帧、转向帧 100% 原地），
   证明探针实现与统计口径正确，A/B 差异不是测量伪影
2. B 组的转向帧散布在 0.5–0.9 m/s 的速度上 —— **教师开始边飞边连续转向**
3. B 组 `|yr|>0.15` 的帧占比反而下降（16.2% → 8.6%），但**有任何偏航信号的帧从 16.2% 升到 42.7%**：
   连续转向把同样的航向变化摊薄到更多帧上，多数是小角速度。
   ⇒ **转向帧阈值 0.15 是为离散教师设计的，v2 数据必须重新定阈值**
4. 稳定性：B 组 1 次 "Trajectory generation fails"、4 次 collision replan；
   A 组 0 次 / 11 次。**B 没有比 A 更不稳定**，但样本太小，正式采集前需更长 pilot

**结论 / 下一步**：`use_yaw_control:=true` 有效且不改 CERLAB 源码。
v2 采集协议必须启用它，否则采再多数据学生也学不会转弯飞行（机理见 `51_issues.md` 同日条目）。
下一步：延长 pilot（≥5 min、多目标）确认稳定性 → 重新标定转向帧阈值 → 正式采集。

**产物**：`results/figures/pilot_yaw_control/A_vs_B.png`、
`results/tables/pilot_yaw_control/probe_{A_noyawctrl,B_yawctrl}.csv`

---

## 2026-09-11 — T1 训练集自身复现测试（BC / TrajKD / SelfRedWP）

**轮次**：R1 / W1
**目的**：模型在它见过的训练数据上能不能复现教师的转向？回答"加数据是否有用"

**配置**：`runs/bc_v002/20260701_142506`、`runs/traj_kd/20260702_131051`、`runs/self_red_wp/20260704_162940`
**脚本**：`kd_uav/eval/t1_train_reconstruction.py`（新建）
**命令**：
```bash
conda activate dbc241 && cd /home/l/uav_kd_project
python kd_uav/eval/t1_train_reconstruction.py --run runs/bc_v002/20260701_142506      --common-subset
python kd_uav/eval/t1_train_reconstruction.py --run runs/traj_kd/20260702_131051      --common-subset
python kd_uav/eval/t1_train_reconstruction.py --run runs/self_red_wp/20260704_162940  --common-subset
python kd_uav/eval/t1_train_reconstruction.py --run runs/bc_v002/20260701_142506        # BC 自身 native 子集
python kd_uav/eval/t1_train_reconstruction.py --compare
```

**结果**（公共子集 train 6004 / val 861 帧，转向阈值 |yaw_rate|>0.15，best / last 两个 ckpt）：

| 臂 | train 转向幅值比 | val 转向幅值比 |
|---|---|---|
| BC(v002) | 1.106 / 1.034 | 0.380 / 0.368 |
| TrajKD | 0.929 / 1.036 | 0.246 / 0.311 |
| SelfRedWP | 0.990 / 1.037 | 0.267 / 0.273 |

训练集方向正确率 99.8–100%、漏检率 0.2%；val 漏检率 54.5%（BC best），且误报率 15.5%。

**观察**：
1. 教师 yaw_rate 是**离散信号** —— valid_motion 帧中只有 40 个取值，82.3% 恰为 0，(0.01, 0.30) 区间为空
2. 训练集转向帧占比实测 **17.6%**（旧文档记 ~12%），其中 87.7% 来自 ep_test_007 一条 episode
3. val 的转向帧 100% 来自 ep_test_006，且**全部是右转**，方向类指标在 val 上无判别力
（三条均已记入 `51_issues.md` 同日条目）

**结论 / 下一步**：**不是数据量不足，也不是 M1/M2 在训练集上失效 —— 是泛化失败。**
M1、M2 作为"训练集拟合瓶颈"被排除；M3 迹象微弱（TrajKD best 0.929 vs BC 1.106）。
完整判读、三个缺陷（记忆成分 / 转向监督集中 / val split 无判别力）与修订后的优先级见
`40_experiments/41_diagnostics.md` §T1。
下一步：T4（改问法：跨 episode 近邻标签冲突）→ T3；T2 / T5 优先级下调。

**产物**：`results/tables/T1/`（每个 run 的 metrics.json + 逐样本 CSV + 逐 episode CSV，外加 `T1_summary.csv`）、
`results/figures/T1/`（8 张 PNG）

---

<!-- 新条目插入到这一行下方 -->

## 2026-09-11 — A 轴定为 4 臂：取消感知层臂

**轮次**：R1 / W1
**决策**：**取消第 5 臂（感知层）**。A 轴最终定为 **BC / TrajKD / CtrlKD / JointKD**，训练网格 4 臂 × 3 容量 = **12 个配置**。

**理由**
1. 感知层臂需 dense prediction 解码器，头结构与其余四臂差异过大，**削弱"唯一变量是监督信号"的对照纯度**
2. A 轴的核心问题（规划层 vs 执行层 vs 组合）四臂已闭环：无蒸馏基线 → 单层 ×2 → 组合
3. R2-W8 原本 JointKD + 第 5 臂同周，砍掉后工作量减半，富余时间回补前期滑动

**保留的结论**：教师暴露 5 个知识层这一扫描结果（2026-09-07）仍然有效，是"可分解教师"立论的证据。本研究**有意将范围限定在规划层与执行层**，感知层与全局规划层留作 future work —— 这比硬塞一个结构异质的臂更诚实。

**影响范围**：`00_ONBOARDING` / `10_research` / `11_related_work` / `20_architecture` / `30_plan` / `31_schedule` / `32_weekly_report` / `40_experiments` / `52_environment` / `README` / 五份图规格文件。
网格数 13 → **12**；R2-W10 部署评估 50 → **40** 次飞行。

**历史**：原 FeatKD 方案（InfoNCE latent 对齐）更早已于 2026-09-07 否决，见下方当日条目。

## 2026-09-07 — 教师系统（CERLAB）源码扫描与替代方案评估

**轮次**：R1 前置
**目的**：确认教师是否有可用更新；评估是否应更换 expert；核查教师暴露的全部知识层

### 1. 版本状态

| 项 | 值 |
|---|---|
| 本地 HEAD | `e045ce55`（2025-04-02） |
| 上游 HEAD（`git ls-remote`） | `e045ce55` —— **完全一致，无更新可用** |
| 各模块最后提交 | onboard_detector 2025-04 / map_manager 2024-10 / autonomous_flight 2024-04 / time_optimizer 2024-03 / global_planner 2024-01 / trajectory_planner、tracking_controller 2023-12 |

**结论**：上游基本停更，教师可视为稳定冻结的依赖，无跟进成本。

### 2. ⭐ 重大发现：教师的可分解性远超 v1 假设

源码 `advertise` 扫描显示 CERLAB 暴露 **5 个知识层**，v1 只用了其中 2 个：

| 层 | 代表话题 | v1 是否使用 |
|---|---|---|
| 感知-静态几何 | `2D_occupancy_map`、`esdf`、`voxel_map` | ❌ |
| 感知-动态障碍 | `tracked_bboxes`、`history_trajectories`、`velocity_visualizaton` | ❌ |
| 全局规划 | `rrt_path` | ❌ |
| 局部规划 | `bspline_trajectory`（+ `poly_traj`/`pwl_trajectory` 等优化前中间阶段） | ✅ |
| 控制 | `target_state` | ✅ |

另发现两个 ROS service：`check_pos_collision`、`raycast` —— 可**主动查询**教师，对 DAgger 有价值。

**对研究的影响**：
1. "可分解教师"从一个勉强的说法变成有 5 个真实层次的系统，直接强化 `10_research/10_research.md` 的核心立论
2. **解决了第 5 臂的困境** —— 感知层有真实产物可蒸馏，不需要人造"教师表征"
3. 局部规划内部还可再分（优化前 / 优化后），支持更细的消融

### 3. 替代教师评估：不更换

| 候选 | 结论 |
|---|---|
| **EGO-Planner / ego-planner-swarm** (ZJU FAST Lab) | ❌ **planner-only**，无独立跟踪控制器、无动态障碍检测、无 ESDF 地图模块 → 层数更少，**直接削弱可分解性立论** |
| **Fast-Planner** (HKUST) | ❌ 同上，是 EGO-Planner / FUEL / RACER 的基础框架，仍是规划器而非完整栈 |
| **DYNUS** (MIT ACL, 2025, arXiv:2504.16734) | ❌ ROS 2 Humble / Ubuntu 22.04（本机为 ROS Noetic / Ubuntu 20.04）；**后端优化器依赖 Gurobi 商业许可** → 迁移成本极高 |

**结论：保留 CERLAB。** 它恰恰因为是"完整模块化栈"而非"规划器"，才适合本研究的可分解性立论。换成任何 planner-only 方案都会让 A 轴的层数减少。

### 4. 决策：第 5 臂（感知层）标为待定

原 FeatKD（InfoNCE latent 对齐）方案**否决** —— 经典教师无神经 embedding，人造"教师表征"会破坏 A 轴一致性。
改为待定，候选 DepthAux / OccAux / DynObsAux / 不设，**R1 诊断后决策**（`20_architecture/20_architecture.md` §3.2）。

**下一步**：R1-W1 启动诊断实验 T1/T2/T4

---

## 2026-09-07 — 文档体系 v2 建立

**轮次**：R1 前置
**目的**：研究方向变更后，重建文档结构

**变更**：
- v1 全部文档归档至 `docs/_archive/2026-09_v1/`
- 建立 v2 十位数分层文档体系（见 `00_INDEX.md`）
- 研究定位从"方法创新（JointKD）"改为"系统性实证研究（知识层级 × 容量 × 扰动鲁棒性）"，依据见 `10_research/10_research.md` §1

**环境核实修正**：
| 项 | 旧记录 | 实测（2026-09-07） |
|---|---|---|
| GPU | GTX 1080 Ti，驱动 535.230.02 | **RTX 2080 Ti，11264 MiB，驱动 570.133.07** |
| torch | 2.4.1+cpu | **2.4.1+cu121，CUDA available: True** |
| torchvision | 0.19.1+cpu | **0.19.1+cu121** |

**下一步**：R1-W1 启动诊断实验 T1/T2/T4（见 `40_experiments/41_diagnostics.md`）

## 2026-12-19 20:18 — R3-D16 第二个任务复现结果（R3-D17）

- 批次 `logs/ea2_run.sh` 15:17–20:13 完成（教师 3、直飞 3、CtrlKD/TrajKD × s0–s3 × {干净, blur3} × 5）。
- `python kd_uav/eval/ea2_verdict.py`：教师 0.944；CtrlKD 干净 0.361 / 模糊 0.386，Δ +0.03 [−0.14, +0.20]；TrajKD 干净 0.067 / 模糊 0.458，Δ +0.39 [+0.14, +0.64]；差中差 +0.37 [+0.05, +0.66]。**判定 INCONCLUSIVE（TrajKD 干净效度不过）→ C**。
- `python kd_uav/eval/ea2_endpoints.py`（新）：TrajKD 干净 14/20 死在第 1 段同一处（4 种子都有），模糊下 4/20；CtrlKD 两条件都主要停在第 2 段同一处（10/20、13/20）。
- 读法见 30_plan R3-D16「结果」：CtrlKD 模糊退化不推广到第二个任务，鲁棒性主结论限定为 E-a′；两个任务都被单一决策点主导 [相关]。

## 2026-12-19 23:04 — R4-C C1/C2 走廊零样本结果

- `logs/c12_run.sh` 20:15–22:59 完成（C1 开头连续 2 次 Q0 仿真故障，自动重跑后正常）。
- `python kd_uav/eval/corridor_summary.py`：C1 教师 0.967 / 直飞 0.333 / TrajKD 0.194 / CtrlKD 0.167 / JointT 0.300；C2 教师 0.722 / 直飞 0.500 / TrajKD 0.200 / CtrlKD 0.200 / JointT 0.111。三臂都判「零样本失败」。
- 读法见 30_plan R4-C「C1 / C2 结果」：短腿也不过，腿长不是瓶颈；学生低于直飞。C3 23:00 起自动开始。

## 2026-12-20 00:35 — R4-C C3 采集与训练完成

- 采集 24 条（23:00–00:01）。验收 13/24 通过：corridor-static 11/12（r01 Q0 故障，有效帧 <100）；**corridor-dyn9 只有 2/12**（6 条教师自己碰撞，3 条 Q0 故障，1 条到达不足，1 条倾斜）。动态走廊上教师本身就不稳，记为数据局限。
- 新增走廊有效帧 3374（13 条 episode），并入 ds1c（`data/processed/ds1c`）。
- 训练 `runs/c3_ds1c/{traj,ctrl}_s{0,1}`，9000 步，无 NaN（00:01–00:33）。
- 评测 00:33 起：c3_c1（每格 3 次）、c3_c2（3 次）、c3_ea（E-a′ 遗忘检查，5 次），约 3 h。

## 2026-12-20 03:20 — R4-C C3 评测结果 + C4 启动

- `python kd_uav/eval/corridor_summary.py`：加走廊数据后 TrajKD C1 0.333 / C2 **0.722（= 教师）** / E-a′ 0.500；CtrlKD C1 0.167 / C2 0.200 / E-a′ 0.333。TrajKD 在 C2 上「场内数据有效」（Δ +0.52 [+0.06, +0.86]），其余不显著；无显著遗忘。
- 长腿走廊上 TrajKD 5/6 撞在同一处，CtrlKD 撞点随数据后移但到达数不变。详见 30_plan R4-C「C3 结果」。
- C4 按登记在 C2 上跑（C1 上 CtrlKD 不到 0.20）：`bash logs/c4_run.sh c2`，03:20 起，28 次；判定 `kd_uav/eval/c4_verdict.py c2`。

## 2026-12-20 04:46 — R4-C4 走廊鲁棒性结果，今晚两项任务全部完成

- `python kd_uav/eval/c4_verdict.py c2`：CtrlKD 干净 0.148 / 模糊 0.200（Δ +0.05 [−0.08, +0.20]）；TrajKD 干净 0.717 / 模糊 0.167（Δ −0.55 [−0.73, −0.28]）；差中差 −0.60 [−0.85, −0.30]。判定 INCONCLUSIVE（CtrlKD 干净效度不过）。
- TrajKD 模糊 10/10 撞在 x ≈ 4.5 m，即 CtrlKD 一直撞的同一处。
- 三任务总读法（R4-C3）：臂间鲁棒性排序随任务翻转，鲁棒性章去掉臂级结论。详见 30_plan R4-C「C4 结果」。

## 2026-12-20 — 实验报告网页（总览 + E01–E21）与两处更正

- 报告网页源文件 `results/figures/report_site/`（index.html、pages.js、data/*.json、media/）；数据 `python kd_uav/eval/report_site_data.py --exp report_site`，视频 `python kd_uav/eval/report_site_video.py --episode train__floorplan2-static__r01 --out results/figures/report_site/media/fp2_perturb.mp4`。
- 复核逐次终点时更正 C4 失败位置：CtrlKD 干净 8/9（原写 7/9）撞在 x ≈ 4.5 m；干净 TrajKD 10/10 越过该处（原写 9/10，其中 2 次在 5.8 m 停下）。C3 长腿 CtrlKD 撞点 3/5 在 8.5 m（原写「后移到 8.5 m」未给次数）。结论不变。30_plan 已改。
- 数据说明：`configs/eval/c2_corridor_short_tasks.yaml` 的 rule / frozen 字段沿用了生成器默认文字（floorplan2 训练目标、12-07），实际为走廊任务；目标坐标正确，未改文件。
- E18 整理时发现：第二个任务上直飞 0.333 ≈ CtrlKD 干净 0.361，登记的效度条件没有比较学生与直飞。
- 12-20 补全：每页加附录（逐次飞行 / 逐 run / 逐 episode 验收，可复制 CSV），数据 `python kd_uav/eval/report_site_appx.py --exp report_site` ⇒ `data/flights.json`（184 个目录、1 921 次飞行，含不计分的 Q0 行）与 `data/appx.json`（离线逐 run 表）。E12、E13、E15、E16 正文加逐种子表（由逐次飞行现算，与各判定脚本数字一致）；E16 加四种扰动视频。复核：r3_bootstrap 输出的 n_ep 是扰动组的次数，TrajKD 干净（ea_v99s0–3）计分 11 次，无矛盾。E17 卡点数由飞行数据复算一致（CtrlKD 模糊 17/20、噪声 5/17、变暗 6/17、干净 0/19，JointT 噪声 8/18，trajv 干净 16/16）。
- 12-20 16:40–16:52 视频 C（学生视角演示，⛔ 不进判定）：`bash logs/democ_run.sh`，飞行目录 `results/deployment/demo_c/`，视频 `results/figures/report_site/media/{ea_ctrl_clean,ea_ctrl_blur3,c2_traj_clean,c2_traj_blur3}.mp4`。`render_demo_video.py` 新增 `--perturb`：右侧显示学生实际输入（224 缩放 + 同一扰动函数）。单次到达：CtrlKD E-a′ 干净 2/6、模糊 0/6；走廊训练 TrajKD C2 干净 5/6、模糊 1/6，与主实验方向一致。
- 12-20 用户确认：代为决策 R2-D0…D32、R3-D1…D17、R4-C1、C1b、C2、C3 全部认可（回复「全部认可」）。已在 `results/figures/r2_arms/decisions.md` 顶部与 CLAUDE.md「下一个动作」记录。被取代的中间读法以取代后的为准（G3 以 R2-D32 为准；鲁棒性以 R3-D17、R4-C3 为准）。

## 2026-12-20 — R5 提高 TrajKD 成功率：小测试（关键段探针）

- 用户：深度辅助与影子教师先各做简单小测试；「和之前一样你先代我做决策，结果另外写一份报告」。决策记录 `results/figures/r5/decisions.md`（R5-D*），计划 `30_plan.md` R5-T0/T2/T3。
- 代码：`run_closed_loop_episode.sh` 支持 `SPAWN="x,y,yaw"`，`run_eval_batch.sh` spec 可选第 5 列；深度辅助 `build_ds1_depth_targets.py`、`GoalArmPolicy(depth_aux)`、`train_ds1_arms.py --depth-aux`；探针计分 `kd_uav/eval/r5_probe_score.py`。
- P0（`logs/r5p0_run.sh`，18:00–18:50，Q0 3 次自动重飞）：教师 ea2-1 2/2、E-a′-4 0/2、C1-2 2/2；基线 c3 TrajKD s0 ea2-1 0/5、E-a′-4 0/5、C1-2 4/5。处置见 R5-D8；改版探针 P0b `logs/r5p0b_run.sh`。
- P0b（18:31–18:50）：C1 第 2 段 教师 2/2、基线 2/5 ⇒ 有效；E-a′ 3→4 教师 0/2 ⇒ 放弃（R5-D9）。最终探针 ea2-1 + C1-2，`configs/eval/r5_probe3_spec.txt`。
- PA 深度辅助 s0（λ_d 0.5，`runs/r5_depth/traj_dep050_s0`，431 s；`logs/r5pa_run.sh`，19:34 完，Q0 4 次自动重飞）：深度辅助 **10/16**（ea2-1 5/8，C1-2 5/8） vs 基线 c3 traj_s0 **3/16**（0/8，3/8），单侧 Fisher p 0.015。L_traj 末值 0.01216 vs 基线 0.01084。单种子 ⇒ 补 s1（R5-D11，`logs/r5pa2_run.sh`）。
- PA s1（`logs/r5pa2_run.sh`，20:26 完，Q0 4 次）：深度辅助 `runs/r5_depth/traj_dep050_s1` **8/16**（C1-2 8/8，ea2-1 0/8）vs 基线 c3 traj_s1 **5/16**（5/8，0/8），p 0.24。ea2 段 s0 的改善不复现。轶事：s0 ea2-1 基线 8/8 次都停在 (2.3, 0.5)，深度辅助走同侧、5/8 越过。判定见 R5-D12。
- 影子教师 S0（`logs/r5s0_run.sh`，`data/raw/dagger_s0/`）：学生 c3 traj_s0 三条训练目标序列 reached 0/4、3/3、4/4；对照（无影子）fp2_a 卡同一点 ⇒ 无控制干扰。计划不跟学生（fp2_a 只 1 条不同计划；fp2_b 起点偏 0.80 m）⇒ 加目标重发 2 Hz（R5-D13），S0b 重飞 `logs/r5s0b_run.sh`。注：`shadow_check.py` 第一版把 30 Hz 重复发布当新计划，已改为只计不同计划。
- 影子教师 S0b（目标重发 2 Hz，`logs/r5s0b_run.sh` + 重飞 `logs/r5s0b_rerun.log`）：运动中计划起点偏差中位 0.02–0.04 m，新鲜度 0.83–0.87 ⇒ 运动态可行；学生贴墙卡住时教师重规划 136/148 次无解 ⇒ 关键失败态无标签（R5-D14）。fp2_a 第一次仿真钟冻结在 13 s（`.glitch1`）。
- 迷你 DAgger PB 启动（`logs/r5pb_run.sh`，代码 `kd_uav/datasets/build_dagger_processed.py`、`goal_resender.py`、`shadow_teacher.launch`、`run_shadow_episode.sh`）。
- 迷你 DAgger PB（21:02–21:59）：影子 episode 16/16 完成，标签 1018 帧（×4）；`runs/r5_dag1/traj_s0` 探针 **7/16**（ea2-1 4/8，C1-2 3/8）vs 基线 s0 3/16。灰区。加重训对照 `logs/r5ctl_run.sh`（R5-D15）。
- 重训对照（`logs/r5ctl_run.sh`，22:30）：同配方同种子重训参数与原模型完全相同（训练确定）⇒ 等于同一权重再飞：C1-2 7/8（上次 3/8）、ea2-1 0/8。C1 探针噪声过大，弃用于筛查；ea2 陷阱对固定权重稳定。多种子筛查 `logs/r5seeds_run.sh`（R5-D16，新增 `runs/c3_ds1c/traj_s{2,3,4}`、`runs/r5_depth/traj_dep050_s{2,3,4}`、`runs/r5_dag1/traj_s{2,3,4}`）。

### 2026-12-21 01:22 R5 多种子筛查（R5-D16/D17）
- 内容：基线 / 深度辅助 λ0.5 / DAgger 各 s2–s4 训练（`runs/c3_ds1c/traj_s{2,3,4}`、`runs/r5_depth/traj_dep050_s{2,3,4}`、`runs/r5_dag1/traj_s{2,3,4}`），另补 DAgger s1（`runs/r5_dag1/traj_s1`）；每模型 ea2 第 1 段 8 次，结果 `results/deployment/r5sd_*`。
- 命令：`bash logs/r5seeds_run.sh`；`bash logs/r5dag1s1_run.sh`；计分 `python kd_uav/eval/r5_probe_score.py r5sd_<arm>_s<k>`。
- 结果（越过陷阱 = ≥ 3/8）：基线 0/5 个模型（合计 1/48 次）；深度 1/5（6/40）；DAgger 2/5（9/39）。模型级 Fisher 单侧 DAgger vs 基线 p 0.22。
- 判读（事先写定）：两候选均未达 ≥ 3/5 ⇒ 都不进完整评测；R5 改进线暂停。Q0 故障 12 次，均已按 .glitch 留档并重飞。

### 2026-12-21 19:07 R5-T4 卡住恢复小测试（R5-D18/D19）
- 改动：`ros_ws/src/uav_kd_eval_tools/scripts/student_goal_traj_node.py` 加 `recovery`（off|random|depth，config 键，缺省 off）；运行目录 `runs/r5_rec/{base_rand,dep_rand,dep_depth}_s{0..4}`（config 复制 + 权重符号链接）。
- 命令：`bash logs/r5rec_run.sh`；计分 `python kd_uav/eval/r5_probe_score.py r5rec_<组>_s<k>`；冒烟 `results/deployment/r5rec_smoke*`（不计）。
- 结果（ea2-1，越过陷阱 = ≥ 3/8）：base_rand 5/5 个模型（23/40），dep_rand 5/5（30/40），dep_depth 5/5（38/39）；无恢复对照基线 0/5（1/48）。
- 机制：随机侧首选左 39/40 成功、首选右 11/37；深度头 41/42 次选左。B − A 均值差 0.225，未达事先门槛 0.25。未排除「总往左转」也能达到 B 的效果。Q0 故障 16 次已留档重飞。

### 2026-12-22 10:15 R5 卡住恢复：右侧段检查 + 整趟评测（R5-D20…D23）
- 命令：`bash logs/r5next_run.sh`；汇总 `python kd_uav/eval/closed_loop_metrics.py --exp r5full/<task>_<grp>_s<k> --episodes results/deployment/r5full_<task>_<grp>_s<k>/*`，`python kd_uav/eval/r5_full_summary.py`；离线左偏检查 `python kd_uav/eval/r5_depth_side_check.py`（输出 `results/tables/r5_depth_side/side_check.json`）；卡点扫描 `python kd_uav/eval/r5_side_scan.py`。
- 离线：深度头在真值右更空的 val 帧上 83–94% 选右，无左偏。
- C1-2（右侧段）：dep_rand 37/39、dep_depth 39/40；首选右 9/11 vs 首选左 7/7 ⇒ 该段两侧都能过，不能判正确侧；深度头 28 次中 21 次选右。
- 整趟腿 SR：E-a′ base 0.447→0.569、dep 0.433→0.597（教师 0.556）；ea2 base 0.120→0.778、dep 0.257→0.820（教师 0.944）；四对全部 5/5 种子更高；逐腿贴墙比例下降。ea2 部分样本内（设计时看过）。Q0 129 次留档重飞。

### 2026-12-23 09:00 R5 恢复：全臂 / C2 / 消融（R5-D24…D29）
- 改动：学生节点恢复参数可由 run 的 `config.yaml` 覆盖（`rec_back` / `rec_turn_deg` / `rec_commit` 等，缺省不变），`student_meta.yaml` 记 `rec_params`。运行目录 `runs/r5_arms/*_A_s*`、`runs/r5_abl/{backonly,turnonly}_s*`。
- 命令：`bash logs/r5x_run.sh`（12-22 18:12 – 12-23 09:00）；汇总 `python kd_uav/eval/r5x_summary.py arms|c2|abl` → `results/tables/r5x/`。
- 全臂（E-a′，s0–s3 × 关/开 × 5）：关 BC 0.246 / Ctrl 0.367 / Joint 0.137 / Traj 0.392（复现 R2）；开 0.579 / 0.500 / 0.474 / 0.550。恢复有效 BC、Ctrl、Joint（4/4）；Traj +0.16 仅 2/4 不过。开恢复后 KD > BC 不成立（Ctrl−BC −0.08 [−0.15,−0.01]）；L4≈L5 两条件均成立。Q0 故障 关 37 / 开 40。
- C2（c3_ds1c Traj s0–s4 × 5）：0.583 → 0.953，5/5，无害（碰撞腿 0.45 → 0.19）。
- 消融（ea2-1 × 8）：只后退 4/5 模型越过（25/39），只转向 1/5（5/40，36/41 次贴墙 < 0.25 m）。
- 报告：https://claude.ai/artifact/9uB6rfpfmG55iVQzzfUpxW

## 2026-12-26 — R6 计划一：恢复次数指标 + 只后退 vs 完整 + 四臂 × 恢复 @ C2；计划二 M2 采集

- 计划页：https://claude.ai/artifact/UE1imFEoDVgX7B1srGYVXH（用户 12-25「按默认执行」）；决策 `results/figures/r6/decisions.md`（R6-D1–D11）。
- 指标脚本：`python kd_uav/eval/r6_metrics.py e23 e24arms e24c2 r6a r6b r6s r6s_teacher` → `results/tables/r6/<set>{.json,_legs.csv,_rec.csv,_runs.csv}`。新指标：恢复次数 / 到达腿、自主到达率（到达且 0 次恢复）、恢复见效率、接触次数 / 趟。
- 回算 E24 开恢复（E-a′）：自主到达率 BC 0.456 / Ctrl 0.380 / Joint 0.254 / Traj 0.467；恢复次数 / 到达腿 2.42 / 3.00 / 3.44 / 2.33。E24 C2：自主 0.660（SR 0.953）。
- **P1-A**（`bash logs/r6p1_run.sh`，12-25 22:10 – 12-26 04:33；c3_ds1c Traj s0–s4 × 5）：E-a′ 只后退 0.632 / 完整 0.587；C2 0.978 / 0.942 ⇒ 等价（R6-D9）。接触次数 / 趟只后退更少（1.88 vs 2.39；1.26 vs 1.91）。
- **P1-B**（04:33 – 15:02；R2 四臂 s0–s3 × 关/开 × 5 @ C2）：关 → 开 BC 0.237 → 0.870、Ctrl 0.351 → 0.810、Joint 0.241 → 0.878、Traj 0.259 → 0.933，四臂 4/4 种子有效。开恢复 KD − BC 都 < 0.10 ⇒「开恢复后 KD 不优于 BC」两任务成立；L4 ≈ L5 开恢复时 C2 不成立（Traj − Ctrl +0.124 [0.069, 0.176]）⇒ 任务依赖（R6-D10）。Q0 故障重飞 111 次，每组计分 14–20 / 20 趟。
- **M2 采集**（`bash logs/r6m2_run.sh`，15:03 – 15:45）：16 条墙端示范，验收 12 条通过（r63、r68 到达过少；4f r65、r67 Q0 故障）。ds1e 20 133 帧；近边缘帧 62 → 74（0.35% → 0.37%）⇒ 操纵检查不通过（R6-D11），M2 只按「多 13% 数据」解读。训练 TrajKD s0–s4 → `runs/r6_m2`（16:23）。
- 筛查：教师 probe_ea2_leg1 2/2、probe_ea_leg3 2/2、probe_c2_leg2 0/2（起点附近卡住）⇒ c2 段剔除（spec 原版留档 `configs/eval/r6_probe_spec_with_c2.txt`）。
- M1 已实现：`kd_uav/datasets/build_ds1_clear_patch.py`（ds1c 已建 clear64.npy）+ `train_ds1_arms.py --safe-aux`；排队 `logs/r6m1_run.sh`（等 M2 筛查结束后训练 + 筛查）。
- **M2 筛查**（16:23 – 19:45，恢复关闭，ea2-1 + E-a′ 第 3 段 × 5 种子 × 8）：接触次数 / 趟 0.875 → 0.700（−20%，4/5 种子降），段 SR 0.375 → 0.412 ⇒ 不过（R6-D12）。
- **M1**（`bash logs/r6m1_run.sh`，19:45 – 21:56；λ_s = 1、d = 0.45 m）：接触 1.088（+24%，0/5 种子降），段 SR 0.450 ⇒ 不过（R6-D13）。安全损失均值 0.0023 ≈ 路点损失的 6%。
- 计划二暂停，RL 未开始（R6-D6）；选项与代价见报告。报告网页更新到 E27（E25 只后退、E26 四臂 @ C2、E27 计划二；E23/E24 加恢复次数表）；R6 文档报告 https://claude.ai/artifact/CuAxrTai3bkdMMDr67SEWF 。
