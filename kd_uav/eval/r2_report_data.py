#!/usr/bin/env python3
"""r2_report_data.py — R2 四臂报告页数据（2026-12-08）
闭环：E-a′ 6 段静态任务。traj 臂 = ea_v99s0..s4（ds1_lc_full_9k），bc/ctrl/joint = r2_ea_<arm>_s<seed>；教师、直飞共用。
离线：results/tables/r2_arms_offline/offline.csv（缺失时跳过）。
用法（conda dbc241）：python kd_uav/eval/r2_report_data.py --exp r2_arms
输出：results/figures/<exp>/report_data.json
"""
import argparse
import csv
import glob
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from t21_cleaning import goal_outcomes  # noqa: E402

ARM_GROUPS = dict(traj=[f'ea_v99s{s}' for s in range(5)],
                  ctrl=['r2_ea_ctrl_s0', 'r2_ea_ctrl_s1', 'r2_ea_ctrl_s2'], joint=['r2_ea_joint_s0', 'r2_ea_joint_s1', 'r2_ea_joint_s2'],
                  bc=['r2_ea_bc_s0', 'r2_ea_bc_s1', 'r2_ea_bc_s2'], jointT=['r2_ea_jointT_s0', 'r2_ea_jointT_s1', 'r2_ea_jointT_s2'], teacher=['ea_teacher'], straight=['ea_straight'])


def episodes(group):
    out = []
    for E in sorted(glob.glob(f'results/deployment/{group}/*__r??')):
        o = goal_outcomes(Path(E) / '_logs/fly.log')
        p = pd.read_csv(Path(E) / 'S_state/pose.csv')
        glitch = bool(((p.x == 0) & (p.y == 0) & (p.z == 0) & (p.index > p.z.gt(0.5).idxmax())).any())
        p = p[p.z > 0.5]
        out.append(dict(group=group, ep=Path(E).name, legs=[int(o[k] == 'reached') for k in sorted(o)], glitch=glitch,
                        track=np.round(p[['x', 'y']].values[::8], 2).tolist()))
    return out


def scored(group, rule='exclude'):
    f = Path(f'results/tables/{group}/{rule}/runs.csv')
    if not f.exists():
        return None
    return [r for r in csv.DictReader(open(f)) if r['scored'] == '1' and r['role'] == 'eval']


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--exp', default='r2_arms')
    args = ap.parse_args()
    out = Path('results/figures') / args.exp
    out.mkdir(parents=True, exist_ok=True)
    arms = {}
    for arm, groups in ARM_GROUPS.items():
        eps = [e for g in groups for e in episodes(g)]
        sc = {g: scored(g) for g in groups}
        arms[arm] = dict(groups=groups, episodes=eps,
                         scored_eps={g: (None if v is None else [r.get('episode', r.get('ep', '')) for r in v]) for g, v in sc.items()})
    verdict = {}
    # 12-16 起每臂 10 次的判定在 r2b_ea_verdict/（优先）；12-08 每臂 6 次的旧判定保留为 <arm>_<rule>_6run
    for f in sorted(glob.glob('results/tables/r2_ea_verdict/*.txt')):
        verdict[Path(f).stem + '_6run'] = open(f).read()
    for f in sorted(glob.glob('results/tables/r2b_ea_verdict/*.txt')):
        verdict[Path(f).stem + '_2seed'] = verdict[Path(f).stem] = open(f).read()
    for f in sorted(glob.glob('results/tables/r2c_ea_verdict/*.txt')):   # 12-16 下午：3 种子 × 5 次（优先）
        verdict[Path(f).stem] = open(f).read()
    if not glob.glob('results/tables/r2b_ea_verdict/*.txt'):
        verdict.update({k[:-5]: v for k, v in verdict.items() if k.endswith('_6run')})
    off = Path('results/tables/r2_arms_offline/offline.csv')
    base = json.load(open('results/figures/eb_ea_report/report_data.json'))   # 地图与任务与 E-a′ 相同
    log = ''.join(open(f).read() for f in ('logs/r2_run.log', 'logs/r2b_run.log', 'logs/r2c_run.log') if Path(f).exists())
    marks = [('R2 TRAIN s0 DONE', '种子 0 三臂训练完成'), ('R2 CLOSED LOOP s0 DONE', '种子 0 三臂闭环完成（各 3 次）'),
             ('R2 TRAIN s1 DONE', '种子 1 三臂训练完成'), ('R2 CLOSED LOOP s1 DONE', '种子 1 三臂闭环完成'),
             ('R2 ALL DONE', '判定 + 离线评测完成（12-08 20:07，每臂 6 次）'),
             ('R2b JOINT-TRAJHEAD DONE', '12-16：JointKD 改部署路径头，各种子 5 次'),
             ('R2b TOPUP DONE', '12-16：CtrlKD / JointKD / BC 各种子补到 5 次（每臂 10 次）'),
             ('R2b ALL DONE', '12-16：全部重算判定'),
             ('R2c TRAIN s2 DONE', '12-16 下午：第 3 个种子 s2 三臂训练'),
             ('R2c ALL DONE', '12-16 下午：s2 四组各 5 次闭环 + 3 种子判定')]
    steps = ['标签构造、统一模型、训练与离线评测脚本、部署节点改造（17:45 前）',
             '首批训练因 1 条 episode 的原始记录有重复时间戳导致 NaN，修复后全部重训（17:53 重启）']
    steps += [('✅ ' if k in log else '⏳ ') + t for k, t in marks]
    data = dict(generated='2026-12-08', arms=arms, verdict=verdict, occ=base['occ'], tasks=base['tasks'], steps=steps,
                offline=list(csv.DictReader(open(off))) if off.exists() else [])
    json.dump(data, open(out / 'report_data.json', 'w'))
    print('→', out / 'report_data.json', {k: len(v['episodes']) for k, v in arms.items()})


if __name__ == '__main__':
    main()
