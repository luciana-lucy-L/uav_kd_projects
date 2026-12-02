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
