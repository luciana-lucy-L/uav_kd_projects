#!/usr/bin/env python3
"""
ds1_leakage.py — C3 泄露核查（新 split 上线前；33_ds1_plan §4 C3、ds1 标准 ② §4.4 规则 5）

口径沿用 T4/T8：ImageNet MobileNetV2（未在本数据集微调，避免循环论证）、224×224、[0,1]、全局平均池化特征，
余弦相似度；查询帧在参考集里的最近邻相似度 ≥0.98 视为近重复。门槛：近重复率 < 2%。

两项核查（只看数据，不涉及任何模型选择）：
  1. val → train：验证集是否被训练集「见过」（学习曲线的停止判定只用 val，必须先过这一项）
  2. test（走廊）→ train ∪ val：走廊与训练 / 验证数据有无视觉重叠
另报 train 各族 → 其余训练族的近邻相似度分布作参照（族间正常相似度水平）。

用法（conda dbc241）：
  python kd_uav/eval/ds1_leakage.py --exp ds1_batch1_c3
输出：results/tables/<exp>/summary.csv、nn_<query>.csv（每个查询帧的最近邻）
"""
import argparse
import csv
import sys
from pathlib import Path

import cv2
import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from kd_uav.models.student_backbone import StudentBackbone  # noqa: E402


def load_split(root, manifest, split, batches='1'):
    items = []
    for m in manifest:
        if m['split'] != split or (batches == '1' and m['in_batch1_slots'] != '1'):
            continue
        with open(Path(root) / m['episode'] / 'kept_frames.csv') as f:
            for r in csv.DictReader(f):
                items.append((m['episode'], r['frame_id'], str(Path(m['raw']) / r['rgb']),
                              int(r['is_turning'])))
    return items


@torch.no_grad()
def features(model, items, device, bs=64):
    out = []
    for s in range(0, len(items), bs):
        imgs = []
        for _, _, p, _ in items[s:s + bs]:
            im = cv2.resize(cv2.cvtColor(cv2.imread(p), cv2.COLOR_BGR2RGB), (224, 224),
                            interpolation=cv2.INTER_LINEAR)
            imgs.append(torch.from_numpy(im).permute(2, 0, 1).float() / 255.0)
        f = model(torch.stack(imgs).to(device)).cpu().numpy()
        out.append(f / np.linalg.norm(f, axis=1, keepdims=True))
    return np.concatenate(out).astype(np.float32)


def nearest(Fq, Fr):
    sim, idx = np.zeros(len(Fq), np.float32), np.zeros(len(Fq), np.int64)
    for s in range(0, len(Fq), 512):
        S = Fq[s:s + 512] @ Fr.T
        idx[s:s + 512] = S.argmax(1)
        sim[s:s + 512] = S.max(1)
    return sim, idx


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--exp', default='ds1_batch1_c3')
    ap.add_argument('--processed', default='data/processed/ds1')
    ap.add_argument('--results-root', default='results')
    ap.add_argument('--high-sim', type=float, default=0.98)
    ap.add_argument('--gate', type=float, default=0.02)
    ap.add_argument('--batches', choices=['1', 'all'], default='1', help="'all' = 第二批起全部过验收 episode")
    ap.add_argument('--device', default='cuda' if torch.cuda.is_available() else 'cpu')
    args = ap.parse_args()
    tdir = Path(args.results_root) / 'tables' / args.exp
    tdir.mkdir(parents=True, exist_ok=True)
    with open(Path(args.processed) / 'manifest.csv') as f:
        manifest = list(csv.DictReader(f))

    model = StudentBackbone(pretrained=True).to(args.device).eval()
    D = {s: load_split(args.processed, manifest, s, args.batches) for s in ('train', 'val', 'test')}
    F = {s: features(model, D[s], args.device) for s in D}
    for s in D:
        print(f'{s}: {len(D[s])} frames')

    checks = [('val', ['train']), ('test', ['train', 'val'])]
    fam = np.array([e.split('__')[1].split('-')[0] for e, *_ in D['train']])
    for f_ in sorted(set(fam)):                                    # 参照：训练族 → 其余训练族
        checks.append((f'train:{f_}', [f'train:not-{f_}']))

    def get(name):
        if ':' not in name:
            return D[name], F[name]
        _, f_ = name.split(':')
        m = (fam != f_[4:]) if f_.startswith('not-') else (fam == f_)
        return [it for it, k in zip(D['train'], m) if k], F['train'][m]

    summary = []
    for q, refs in checks:
        Iq, Fq = get(q)
        Ir = [it for r in refs for it in get(r)[0]]
        Fr = np.concatenate([get(r)[1] for r in refs])
        sim, idx = nearest(Fq, Fr)
        turn = np.array([it[3] for it in Iq], bool)
        hi = sim >= args.high_sim
        row = dict(query=q, reference='+'.join(refs), n_query=len(Iq), n_ref=len(Ir),
                   nn_sim_median=round(float(np.median(sim)), 4), nn_sim_p95=round(float(np.percentile(sim, 95)), 4),
                   nn_sim_max=round(float(sim.max()), 4),
                   near_dup_rate=round(float(hi.mean()), 4),
                   near_dup_rate_turning=round(float(hi[turn].mean()), 4) if turn.any() else float('nan'),
                   gate=args.gate if ':' not in q else '',
                   verdict=('PASS' if hi.mean() < args.gate else 'FAIL') if ':' not in q else 'reference')
        summary.append(row)
        print(' '.join(f'{k}={v}' for k, v in row.items()))
        if ':' not in q:
            with open(tdir / f'nn_{q}.csv', 'w', newline='') as f:
                w = csv.writer(f)
                w.writerow(['episode', 'frame_id', 'nn_episode', 'nn_frame_id', 'sim'])
                for (e, fid, _, _), j, s in zip(Iq, idx, sim):
                    w.writerow([e, fid, Ir[j][0], Ir[j][1], round(float(s), 4)])

    with open(tdir / 'summary.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(summary[0]))
        w.writeheader(); w.writerows(summary)
    print(f'→ {tdir / "summary.csv"}')


if __name__ == '__main__':
    main()
