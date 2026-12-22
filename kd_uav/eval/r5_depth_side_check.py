"""R5-T5：深度头选侧是否有左偏（离线，val 帧）。
对每个深度辅助模型：预测 7×7 深度，按部署同式算 L = 第 1–4 行 × 左 3 列均值，R = 右 3 列；与真值深度（depth7.npy）比。
输出：符号一致率（真值 |L−R| > 0.1 的帧）、预测 L−R 的均值偏置（预测 − 真值）、选左比例 vs 真值左更空比例。
用法：python kd_uav/eval/r5_depth_side_check.py --exp r5_depth_side
"""
import argparse, csv, json, sys
from pathlib import Path
import cv2, numpy as np, torch
sys.path.insert(0, '/home/l/uav_kd_project')
from kd_uav.datasets.ds1_dataset import SIZE
from kd_uav.models.goal_arm_policy import make_arm_model

def sides(D):
    return D[:, 1:5, 0:3].mean((1, 2)), D[:, 1:5, 4:7].mean((1, 2))

ap = argparse.ArgumentParser(); ap.add_argument('--exp', default='r5_depth_side')
ap.add_argument('--processed', default='data/processed/ds1c'); a = ap.parse_args()
P = Path(a.processed)
eps = [m for m in csv.DictReader(open(P / 'manifest.csv')) if m['split'] == 'val']
imgs, T = [], []
for m in eps:
    rows = list(csv.DictReader(open(P / m['episode'] / 'kept_frames.csv')))
    T.append(np.load(P / m['episode'] / 'depth7.npy').astype(np.float32))
    for r in rows:
        im = cv2.cvtColor(cv2.imread(str(Path(m['raw']) / r['rgb'])), cv2.COLOR_BGR2RGB)
        imgs.append(cv2.resize(im, (SIZE, SIZE), interpolation=cv2.INTER_LINEAR))
T = np.concatenate(T); X = np.stack(imgs)
tL, tR = sides(T); td = tL - tR
out = {'n_frames': int(len(X)), 'true_left_freer_frac': float((td > 0).mean()), 'true_diff_mean': float(td.mean()), 'models': {}}
dev = torch.device('cuda')
for s in range(5):
    M = make_arm_model('traj', depth_aux=True).to(dev).eval()
    M.load_state_dict(torch.load(f'runs/r5_depth/traj_dep050_s{s}/model_full.pt', map_location=dev))
    preds = []
    with torch.no_grad():
        for i in range(0, len(X), 128):
            x = torch.from_numpy(X[i:i + 128]).permute(0, 3, 1, 2).float().div(255).to(dev)
            preds.append(M(x, torch.zeros(len(x), 3, device=dev))['depth'].float().cpu().numpy())
    D = np.concatenate(preds); pL, pR = sides(D); pd_ = pL - pR
    big = np.abs(td) > 0.1
    out['models'][f's{s}'] = dict(
        sign_agree_big=float((np.sign(pd_[big]) == np.sign(td[big])).mean()), n_big=int(big.sum()),
        agree_when_true_right_big=float((pd_[big & (td < 0)] < 0).mean()), n_true_right_big=int((big & (td < 0)).sum()),
        agree_when_true_left_big=float((pd_[big & (td > 0)] > 0).mean()), n_true_left_big=int((big & (td > 0)).sum()),
        pred_left_frac=float((pd_ > 0).mean()), bias=float((pd_ - td).mean()), r=float(np.corrcoef(pd_, td)[0, 1]),
        cell_mae=float(np.abs(D - T).mean()))
od = Path('results/tables') / a.exp; od.mkdir(parents=True, exist_ok=True)
json.dump(out, open(od / 'side_check.json', 'w'), indent=1); print(json.dumps(out, indent=1))
