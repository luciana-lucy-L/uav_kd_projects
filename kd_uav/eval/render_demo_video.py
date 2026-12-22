#!/usr/bin/env python3
"""render_demo_video.py — 把 record_demo_episode.sh 录的 demo.bag 渲染成演示视频（只作演示，不进判定）。
左：第三人称跟随相机；右：机载前视相机（学生实际看到的画面），叠加学生预测的 10 个路点（投影到图像，青色）
与右下角机体系俯视小图（路点 vs 目标方向）。教师没有路点日志，只叠文字。
时间轴 = 仿真时间（header.stamp），按跟随相机 15 fps 出帧。
用法（系统 python3：/usr/bin/python3，需要 rosbag + cv2）：
  /usr/bin/python3 kd_uav/eval/render_demo_video.py --ep results/deployment/demo_g1diag/<name> --title "..." \
      --out results/videos/g1_diagnosis/<name>.mp4
"""
import argparse
import math
import subprocess
from pathlib import Path

import cv2
import numpy as np
import rosbag

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from kd_uav.eval.perturb import apply as perturb_apply  # noqa: E402
SIZE = 224  # kd_uav/datasets/ds1_dataset.py SIZE（该模块依赖 torch，这里不导入）

FX, CX, CY = 554.254691191187, 320.5, 240.5   # /camera/color/camera_info
CAM_X, CAM_Z = 0.09, 0.095                      # quadcopter.urdf 相机安装位置（机体系）


def decode(msg):
    return cv2.imdecode(np.frombuffer(msg.data, np.uint8), cv2.IMREAD_COLOR)


def put(img, text, org, scale=0.7, color=(255, 255, 255)):
    cv2.putText(img, text, org, cv2.FONT_HERSHEY_SIMPLEX, scale, (0, 0, 0), 4, cv2.LINE_AA)
    cv2.putText(img, text, org, cv2.FONT_HERSHEY_SIMPLEX, scale, color, 2, cv2.LINE_AA)


def draw_waypoints(cam, wp, goal_b):
    """wp: (10, 3) 机体系路点；goal_b: 机体系目标方向（2,）。"""
    pts = []
    for x, y, z in wp:
        X = x - CAM_X
        if X < 0.3:
            continue
        pts.append((int(CX - FX * y / X), int(CY - FX * (z - CAM_Z) / X)))
    for a, b in zip(pts[:-1], pts[1:]):
        cv2.line(cam, a, b, (255, 255, 0), 2, cv2.LINE_AA)
    for p in pts:
        cv2.circle(cam, p, 4, (255, 255, 0), -1, cv2.LINE_AA)
    # 右下角俯视小图：机体在下方中央，前方朝上；1 m = 40 px
    S, s = 180, 40.0
    h, w = cam.shape[:2]
    box = cam[h - S - 8:h - 8, w - S - 8:w - 8]
    box[:] = (box * 0.35).astype(np.uint8)
    o = (S // 2, S - 15)
    to = lambda x, y: (int(o[0] - y * s), int(o[1] - x * s))
    g = goal_b / (np.linalg.norm(goal_b) + 1e-9)
    cv2.arrowedLine(box, o, to(g[0] * 3.5, g[1] * 3.5), (0, 200, 255), 2, cv2.LINE_AA, tipLength=0.08)
    for x, y, _ in wp:
        cv2.circle(box, to(x, y), 3, (255, 255, 0), -1, cv2.LINE_AA)
    cv2.circle(box, o, 5, (255, 255, 255), -1)
    put(box, 'goal dir', (6, 18), 0.45, (0, 200, 255))
    put(box, 'student wp', (6, 36), 0.45, (255, 255, 0))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--ep', required=True)
    ap.add_argument('--title', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--fps', type=int, default=15)
    ap.add_argument('--perturb', default=None,
                    help="给定时右侧显示学生实际输入：缩放到 SIZE×SIZE、施加 kd_uav/eval/perturb.py 同一扰动，再放大回原尺寸（12-20 加）")
    args = ap.parse_args()
    prng = np.random.default_rng(0)
    ep = Path(args.ep)
    chase, front = [], []
    with rosbag.Bag(str(ep / 'demo.bag')) as b:
        for topic, msg, _ in b.read_messages(['/chase_cam/image_raw/compressed', '/camera/color/image_raw/compressed']):
            (chase if topic.startswith('/chase') else front).append((msg.header.stamp.to_sec(), msg))
    chase.sort(key=lambda x: x[0])
    front.sort(key=lambda x: x[0])
    ft = np.array([t for t, _ in front])
    log = None
    if (ep / 'student_log.npz').exists():
        z = np.load(ep / 'student_log.npz')
        cols = list(z['cols'])
        L = z['log']
        log = dict(t=L[:, 0], wp=L[:, cols.index('w0x'):cols.index('w9z') + 1].reshape(-1, 10, 3),
                   gx=L[:, cols.index('goal_x')], gy=L[:, cols.index('goal_y')],
                   x=L[:, 1], y=L[:, 2], yaw=L[:, 3])
    fly = (ep / '_logs/fly.log').read_text(errors='ignore') if (ep / '_logs/fly.log').exists() else ''
    reached_total = fly.count('reached goal') if 'reached goal' in fly else None

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix('.raw.mp4')
    W, H = 960 + 720, 540
    vw = cv2.VideoWriter(str(tmp), cv2.VideoWriter_fourcc(*'mp4v'), args.fps, (W, H))
    t0 = chase[0][0]
    for t, msg in chase:
        left = cv2.resize(decode(msg), (960, 540))
        i = max(0, np.searchsorted(ft, t) - 1)
        cam = decode(front[i][1])
        if args.perturb is not None:  # 与 student_goal_traj_node.py 同一预处理：BGR→RGB、缩放、扰动
            h0, w0 = cam.shape[:2]
            x = cv2.resize(cam[:, :, ::-1], (SIZE, SIZE), interpolation=cv2.INTER_LINEAR)
            x = perturb_apply(np.ascontiguousarray(x), args.perturb, prng)
            cam = np.ascontiguousarray(cv2.resize(x, (w0, h0), interpolation=cv2.INTER_NEAREST)[:, :, ::-1])
        if log is not None:
            j = np.searchsorted(log['t'], t) - 1
            if j >= 0:
                c, s = math.cos(log['yaw'][j]), math.sin(log['yaw'][j])
                dx, dy = log['gx'][j] - log['x'][j], log['gy'][j] - log['y'][j]
                draw_waypoints(cam, log['wp'][j], np.array([c * dx + s * dy, -s * dx + c * dy]))
        right = cv2.resize(cam, (720, 540))
        frame = np.hstack([left, right])
        put(frame, args.title, (14, 32), 0.8)
        put(frame, f'sim t = {t - t0:5.1f} s', (14, 64), 0.6)
        put(frame, 'third-person (Gazebo chase cam)', (14, H - 16), 0.6)
        put(frame, 'onboard RGB (student input)' if args.perturb is None else
            f'student input {SIZE}x{SIZE}, perturb={args.perturb}', (974, H - 16), 0.6)
        vw.write(frame)
    vw.release()
    subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-i', str(tmp), '-c:v', 'libx264', '-pix_fmt', 'yuv420p',
                    '-crf', '26', '-movflags', '+faststart', str(out)], check=True)
    tmp.unlink()
    print(f'→ {out}  ({len(chase)} frames, {(chase[-1][0] - t0):.1f} s sim)', reached_total or '')


if __name__ == '__main__':
    main()
