#!/usr/bin/env python3
"""
qc_episode.py — 单条 episode 质检（采集后立刻跑，不合格就重采）

判据来自：
  docs/20_architecture/21_data_spec.md §4.3（划分要求，5 条）与 §5.3（每 episode 质检清单）
  docs/50_records/51_issues.md 2026-09-11 / 09-22（教师偏航行为、atan2 低速抖动）

用 conda dbc241 跑（纯离线读 CSV，不碰 ROS）：
  conda activate dbc241
  python scripts/qc_episode.py data/raw/ep_v2_pilot_001
  python scripts/qc_episode.py data/raw/ep_v2_*          # 批量
"""

import argparse
import csv
import glob
import math
import os
import sys

# 判据阈值（与 21_data_spec.md 对齐）
TURN_RATIO_MIN   = 0.30   # §5.1 转向帧占比目标
TURN_SIDE_MIN    = 0.25   # §4.3-1 每侧至少 25%
TURN_SPEED_MIN   = 0.50   # §4.3-5 转向帧 speed 中位数（确认非原地旋转）
VALID_TRAJ_MIN   = 0.85   # §5.3 valid_traj 比例
OUTLIER_MAX      = 0.05   # yaw 离群帧占比上限
Z_MIN            = 0.50   # 低于此高度视为坠机/沉底（起飞高度 1.0 m）
GROUNDED_MAX     = 0.01   # 坠机帧占比上限
TURN_RATIO_THRESH = 0.15   # |yaw_rate| 超过此值算"有偏航信号"（不含速度条件）
SPEED_MIN        = 0.30   # 与采集节点的 speed_min 一致；is_turning 的前置条件
NOGOAL_MAX       = 0.02   # 首个目标之前的帧占比上限


def read_csv(path):
    if not os.path.exists(path):
        return None
    with open(path, newline='') as f:
        return list(csv.DictReader(f))


def fnum(row, key, default=float('nan')):
    v = row.get(key, '')
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def fbool(row, key):
    return str(row.get(key, '')).strip().lower() == 'true'


def median(xs):
    xs = sorted(x for x in xs if not math.isnan(x))
    if not xs:
        return float('nan')
    n = len(xs)
    return xs[n // 2] if n % 2 else 0.5 * (xs[n // 2 - 1] + xs[n // 2])


def check(ep_dir, mode='train'):
    name = os.path.basename(ep_dir.rstrip('/'))
    print(f"\n{'='*70}\nQC — {name}   [mode={mode}]\n{'='*70}")

    goal = read_csv(os.path.join(ep_dir, 'goal.csv'))
    ctrl = read_csv(os.path.join(ep_dir, 'ctrl_body.csv'))
    if goal is None:
        print("  ✗ 缺少 goal.csv —— 该 episode 由旧版采集节点录制，不可用于 v2")
        return False
    if ctrl is None:
        print("  ✗ 缺少 ctrl_body.csv")
        return False

    n_img = len(glob.glob(os.path.join(ep_dir, 'images', '*.png')))
    n = len(goal)
    results = []   # (通过?, 标签, 实测, 判据)

    # ── 帧数一致性 ───────────────────────────────────────────────────────
    consistent = (n == len(ctrl) == n_img)
    results.append((consistent, '帧数一致 (goal/ctrl/images)',
                    f'{n} / {len(ctrl)} / {n_img}', '三者相等'))
    if n == 0:
        print("  ✗ 零帧"); return False

    # ── 转向帧（is_turning 由采集节点算好，已含低速与离群保护）─────────
    # ⚠️ 分母必须用「运动帧」。dataset_builder 会用 filter_static 丢掉静止帧，
    #    v002 的 17.6% 基线也是这个口径。用全帧当分母会被悬停段严重稀释，
    #    且与项目既有数字不可比。
    # 分母必须与 is_turning 的判据自洽：is_turning 要求 speed >= SPEED_MIN，
    # 所以速度在 (0.05, SPEED_MIN) 的帧永远不可能为真，不能计入分母，
    # 否则人为压低比例（pilot_002 上差 1.8 个百分点）。
    turning  = [r for r in goal if fbool(r, 'is_turning')]
    eligible = [r for r in goal
                if fnum(r, 'speed_body', 0.0) >= SPEED_MIN and not fbool(r, 'yaw_outlier')]
    moving   = [r for r in goal if fnum(r, 'speed_body', 0.0) > 0.05]
    ratio     = len(turning) / max(len(eligible), 1)   # 主判据
    ratio_all = len(turning) / n                       # 仅供参考
    if mode == 'train':
        results.append((ratio >= TURN_RATIO_MIN, '转向帧占比 (可判定帧口径)',
                        f'{ratio*100:.1f}%  (n={len(turning)}/{len(eligible)})',
                        f'≥ {TURN_RATIO_MIN*100:.0f}%'))
    else:
        # test-v1：教师是 use_yaw_control=false（与 v002 一致），只会停下原地转。
        # 这里改为**验证**它确实如此 —— 偏航帧必须几乎全部发生在静止时，
        # 否则说明教师配置错了，测试集与训练教师行为不匹配，归因会被污染。
        spin = [r for r in goal
                if abs(fnum(r, 'speed_body', 0.0)) < 0.05 and not fbool(r, 'yaw_outlier')]
        yr_of_ = {r['frame_id']: fnum(r, 'yaw_rate') for r in ctrl}
        rot = [r for r in goal if abs(yr_of_.get(r['frame_id'], 0.0)) > TURN_RATIO_THRESH]
        rot_static = [r for r in rot if fnum(r, 'speed_body', 0.0) < 0.05]
        frac = len(rot_static) / max(len(rot), 1)
        results.append((frac >= 0.95, '偏航帧为原地旋转 (对齐 v002 教师)',
                        f'{frac*100:.1f}%  (n={len(rot_static)}/{len(rot)})', '≥ 95%'))
        print(f"  [test-v1] 教师应为 use_yaw_control=false：偏航只发生在静止时。"
              f"turn-while-flying = {len(turning)} 帧（预期 0）\n")
    print(f"  [参考] 全帧口径 {ratio_all*100:.1f}%   "
          f"运动帧(>0.05) {len(moving)}   可判定帧(>={SPEED_MIN}, 非离群) {len(eligible)}   "
          f"静止帧 {n - len(moving)} ({(n-len(moving))/n*100:.0f}%)\n")

    # ── 左右均衡 ─────────────────────────────────────────────────────────
    yr_of = {r['frame_id']: fnum(r, 'yaw_rate') for r in ctrl}
    left  = sum(1 for r in turning if yr_of.get(r['frame_id'], 0) > 0)
    right = len(turning) - left
    lr    = left / len(turning) if turning else 0.0
    if mode == 'train':
        results.append((TURN_SIDE_MIN <= lr <= 1 - TURN_SIDE_MIN, '左右转均衡',
                        f'左 {left} ({lr*100:.0f}%) / 右 {right}',
                        f'每侧 ≥ {TURN_SIDE_MIN*100:.0f}%'))

    # ── 转向必须伴随平移（§4.3-5，v002 的致命缺陷）────────────────────
    sp_turn = median([fnum(r, 'speed_body') for r in turning])
    if mode == 'train':
        results.append((sp_turn >= TURN_SPEED_MIN, '转向帧 speed 中位数',
                        f'{sp_turn:.3f} m/s',
                        f'≥ {TURN_SPEED_MIN} (非原地旋转)'))

    # ── yaw 离群（atan2 低速抖动）────────────────────────────────────────
    n_out = sum(1 for r in goal if fbool(r, 'yaw_outlier'))
    results.append((n_out / n <= OUTLIER_MAX, 'yaw 离群帧',
                    f'{n_out} ({n_out/n*100:.1f}%)',
                    f'≤ {OUTLIER_MAX*100:.0f}%'))

    # ── 目标记录 ─────────────────────────────────────────────────────────
    ids      = {int(fnum(r, 'goal_id', -1)) for r in goal}
    n_goals  = len([i for i in ids if i >= 0])
    n_nogoal = sum(1 for r in goal if int(fnum(r, 'goal_id', -1)) < 0)
    results.append((n_goals >= 2, '目标点个数',
                    f'{n_goals}', '≥ 2 (goal_id 有切换)'))
    results.append((n_nogoal / n <= NOGOAL_MAX, '首个目标前的帧',
                    f'{n_nogoal} ({n_nogoal/n*100:.1f}%)',
                    f'≤ {NOGOAL_MAX*100:.0f}%'))

    # goal_dx_b 不应全零（否则相对目标向量没算对）
    gdx = [fnum(r, 'goal_dx_b') for r in goal if int(fnum(r, 'goal_id', -1)) >= 0]
    nz  = sum(1 for v in gdx if not math.isnan(v) and abs(v) > 1e-6)
    results.append((nz > 0.5 * max(len(gdx), 1), 'goal_dx_b 非全零',
                    f'{nz}/{len(gdx)} 帧非零', '> 50%'))

    # ── 坠机检测（ep_tfar_002 有 38.6% 的帧是掉地之后录的）──────────────
    # 教师起飞到 1.0 m。z 掉到 0.5 以下说明物理发散或撞击后沉底，
    # 之后的 target_state 不代表有效教师行为，不能当训练/测试标签。
    pose = read_csv(os.path.join(ep_dir, 'pose.csv'))
    if pose:
        zs = [fnum(r, 'z') for r in pose]
        grounded = [i for i, z in enumerate(zs) if not math.isnan(z) and z < Z_MIN]
        n_g = len(grounded)
        first = grounded[0] if grounded else None
        desc = f'{n_g} ({n_g/max(len(zs),1)*100:.1f}%)'
        if first is not None:
            desc += f'  首次 #{first}'
        results.append((n_g / max(len(zs), 1) <= GROUNDED_MAX, '坠机帧 (z<%.1f)' % Z_MIN,
                        desc, f'≤ {GROUNDED_MAX*100:.0f}%'))
        if first is not None and n_g / max(len(zs), 1) > GROUNDED_MAX:
            print(f"  ⚠️ 无人机在第 {first} 帧掉到地面且未恢复 —— "
                  f"前 {first} 帧 ({first/max(len(zs),1)*100:.0f}%) 可用，之后作废\n")

    # ── 时间戳连续性 ─────────────────────────────────────────────────────
    ts = [fnum(r, 'timestamp') for r in goal]
    gaps = [b - a for a, b in zip(ts, ts[1:]) if not math.isnan(a) and not math.isnan(b)]
    dt_med = median(gaps)
    n_jump = sum(1 for g in gaps if g > 5 * dt_med) if not math.isnan(dt_med) else 0
    results.append((n_jump <= max(2, 0.01 * n), '时间戳连续',
                    f'间隔中位 {dt_med:.3f}s, 跳变 {n_jump} 处',
                    '跳变 ≤ 1%'))

    # ── 输出 ─────────────────────────────────────────────────────────────
    print(f"  帧数 {n}   时长 ~{(max(ts)-min(ts)) if ts else 0:.0f}s\n")
    for ok, label, got, crit in results:
        print(f"  {'✓' if ok else '✗'}  {label:<26} {got:<28} 判据: {crit}")

    passed = all(ok for ok, *_ in results)
    print(f"\n  {'✅ 通过' if passed else '❌ 不通过'} — "
          f"{sum(1 for ok,*_ in results if ok)}/{len(results)} 项")
    if not passed:
        print("  ⚠️ 不要把不通过的 episode 纳入数据集；先查原因再重采。")
    return passed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('episodes', nargs='+', help='episode 目录，支持多个')
    ap.add_argument('--mode', default='train', choices=['train', 'test-v1'],
                    help='train: v2 训练集判据（要求边飞边转）。'
                         'test-v1: 用于评估 v1 模型的测试集，教师刻意设为 '
                         'use_yaw_control=false，转向类判据改为验证"偏航只发生在静止时"')
    args = ap.parse_args()

    results = [(os.path.basename(e.rstrip('/')), check(e, args.mode)) for e in args.episodes]
    if len(results) > 1:
        print(f"\n{'='*70}\n汇总\n{'='*70}")
        for name, ok in results:
            print(f"  {'✅' if ok else '❌'}  {name}")
    sys.exit(0 if all(ok for _, ok in results) else 1)


if __name__ == '__main__':
    main()
