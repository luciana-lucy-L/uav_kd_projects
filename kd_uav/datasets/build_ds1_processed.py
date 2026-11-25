#!/usr/bin/env python3
"""
build_ds1_processed.py — ds1 processed 侧：每条 episode 的保留帧列表（ds1 标准 ② 清单第 3 项）

不复制图像：raw 全帧落盘 + kept 标记是 ds1 的设计，processed 只存「哪些帧进训练」和对齐好的输入 / 标签。
保留帧 = t21_cleaning 的 frames_<ep>.csv 里 drop_reason 为空的帧（C1 位移采样 + Q0/Q1/C4/C8/原地转圈之后）。
只收验收通过的 episode（acceptance.csv pass=1）。

每帧一行：frame_id, timestamp, rgb（相对 raw episode 的路径）,
  学生输入  goal_dx_b, goal_dy_b, goal_dist（M_mission/goal.csv，机体系）
  标签      L4 bspline_body 的 K=10 个点 dx0..dz9（§11.7 Trajectory Head；与实际飞过路径中位偏差 1.6–2.4 cm）
  分析用    yaw_rate, is_turning（index.csv）

用法（conda dbc241）：
  python kd_uav/datasets/build_ds1_processed.py --exp ds1_batch1
  python kd_uav/datasets/build_ds1_processed.py --exp ds1_batch1 ds1_batch2 ds1_batch2b   # 第二批起（manifest 重写，含全部批次）
输出：data/processed/ds1/<ep>/kept_frames.csv、data/processed/ds1/manifest.csv
"""
import argparse
import csv
from pathlib import Path

K = 10
# 通过验收但不占第一批 34 个名额（走廊 dyn9 教师基线不完整，已顺延补飞 r04/r05）
EXTRA = {'test__corridor-dyn9__r02', 'test__corridor-dyn9__r03'}


def rows(p):
    with open(p) as f:
        return {r['frame_id']: r for r in csv.DictReader(f)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--exp', nargs='+', default=['ds1_batch1'],
                    help='t21 / 验收结果所在 results/tables/<exp>；第一个是第一批，其余算第二批')
    ap.add_argument('--raw-root', default='data/raw/ds1')
    ap.add_argument('--out-root', default='data/processed/ds1')
    ap.add_argument('--results-root', default='results')
    args = ap.parse_args()
    eps = []  # (episode, 结果目录, 批次)
    for i, exp in enumerate(args.exp):
        tdir = Path(args.results_root) / 'tables' / exp
        with open(tdir / 'acceptance.csv') as f:
            eps += [(r['episode'], tdir, 1 if i == 0 else 2) for r in csv.DictReader(f) if r['pass'] == '1']

    fields = (['frame_id', 'timestamp', 'rgb', 'goal_dx_b', 'goal_dy_b', 'goal_dist']
              + [f'd{a}{j}' for j in range(K) for a in 'xyz'] + ['yaw_rate', 'is_turning'])
    manifest = []
    for ep, tdir, batch in eps:
        E = Path(args.raw_root) / ep
        frames = rows(tdir / f'frames_{ep}.csv')
        idx, goal = rows(E / 'index.csv'), rows(E / 'M_mission/goal.csv')
        bs = rows(E / 'L4_local_plan/bspline_body.csv')
        out = []
        for fid, fr in frames.items():
            if fr['drop_reason']:
                continue
            g, b, ix = goal[fid], bs[fid], idx[fid]
            rgb = f'L0_sensor/rgb/{int(fid):06d}.png'
            assert (E / rgb).exists(), E / rgb
            r = dict(frame_id=fid, timestamp=ix['timestamp'], rgb=rgb,
                     goal_dx_b=g['goal_dx_b'], goal_dy_b=g['goal_dy_b'], goal_dist=g['goal_dist'],
                     yaw_rate=ix['yaw_rate'], is_turning=ix['is_turning'])
            r.update({f'd{a}{j}': b[f'd{a}{j}'] for j in range(K) for a in 'xyz'})
            out.append(r)
        D = Path(args.out_root) / ep
        D.mkdir(parents=True, exist_ok=True)
        with open(D / 'kept_frames.csv', 'w', newline='') as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader(); w.writerows(out)
        split, famvar, rr = ep.split('__')
        manifest.append(dict(episode=ep, split=split, family=famvar.split('-')[0], variant=famvar, run=rr,
                             kept=len(out), turning=sum(r['is_turning'] == '1' for r in out), batch=batch,
                             in_batch1_slots=int(batch == 1 and ep not in EXTRA), raw=str(E)))
        print(f'{ep:40s} kept={len(out)}')

    with open(Path(args.out_root) / 'manifest.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(manifest[0]))
        w.writeheader(); w.writerows(manifest)
    for s in ('train', 'val', 'test'):
        m = [r for r in manifest if r['split'] == s and r['in_batch1_slots']]
        a = [r for r in manifest if r['split'] == s]
        print(f'{s}: 第一批名额 {len(m)} eps / {sum(r["kept"] for r in m)} 帧；全部 {len(a)} eps / {sum(r["kept"] for r in a)} 帧')


if __name__ == '__main__':
    main()
