#!/usr/bin/env python3
"""report_site_video.py — 报告网页视频 B：教师采集的前视图像，按学生输入口径（224×224）施加四种条件并排。
用法（conda dbc241）：python kd_uav/eval/report_site_video.py --episode train__floorplan2-static__r01 --out results/figures/report_site/media/fp2_perturb.mp4
"""
import argparse, subprocess, sys, tempfile
from pathlib import Path
import cv2, numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parent))
from perturb import apply  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument('--episode', required=True); ap.add_argument('--out', required=True)
ap.add_argument('--step', type=int, default=3); ap.add_argument('--fps', type=int, default=20)
a = ap.parse_args()
frames = sorted((Path('data/raw/ds1') / a.episode / 'L0_sensor/rgb').glob('*.png'))[::a.step]
SPECS = [('clean', 'clean'), ('noise:2', 'noise sigma 0.08'), ('blur:3', 'blur 4 px'), ('dark:2', 'dark x0.4')]
rng = np.random.default_rng(0)
with tempfile.TemporaryDirectory() as tmp:
    for k, f in enumerate(frames):
        img = cv2.cvtColor(cv2.imread(str(f)), cv2.COLOR_BGR2RGB)
        img = cv2.resize(img, (224, 224), interpolation=cv2.INTER_AREA)
        tiles = []
        for spec, label in SPECS:
            t = cv2.resize(apply(img, spec, rng), (336, 336), interpolation=cv2.INTER_NEAREST)
            t = cv2.cvtColor(t, cv2.COLOR_RGB2BGR)
            cv2.rectangle(t, (0, 0), (336, 30), (255, 255, 255), -1)
            cv2.putText(t, label, (8, 21), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (20, 20, 20), 1, cv2.LINE_AA)
            tiles.append(t)
        grid = np.vstack([np.hstack(tiles[:2]), np.hstack(tiles[2:])])
        cv2.imwrite(f'{tmp}/{k:05d}.png', grid)
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', str(a.fps), '-i', f'{tmp}/%05d.png',
                    '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '28', '-movflags', '+faststart', a.out], check=True)
print(a.out, len(frames), 'frames', f'{len(frames) / a.fps:.1f} s')
