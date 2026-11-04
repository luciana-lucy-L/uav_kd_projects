#!/usr/bin/env python3
"""T17：全程订阅计数 L3 相关话题 + 记录飞行轨迹（替代 rostopic hz 的 10 s 窗口采样）。

T16 §6.3：rostopic hz 只采 10 s，B 组全程只有 2 次全局规划，可能漏采。
本节点从起飞后一直订阅到 SIGINT，记录：
  - rrt_path / poly_traj / bspline_trajectory 的每条消息时刻与总数
  - rrt_path 内容变化时存一份（同一条路线会以 30 Hz 重复发布）
  - odom 轨迹（降采样到 10 Hz）

用法（系统 python，ROS 环境）：
  python3 scripts/t17_l3_recorder.py --out data/raw/<episode>/
输出：<out>/t17_l3.npz
"""
import argparse
import os
import signal
import sys

import numpy as np
import rospy
from nav_msgs.msg import Odometry, Path

TOPICS = {
    'rrt': '/dynamicNavigation/rrt_path',
    'poly': '/dynamicNavigation/poly_traj',
    'bspline': '/dynamicNavigation/bspline_trajectory',
}


class Recorder:
    def __init__(self, out):
        self.out = out
        self.stamps = {k: [] for k in TOPICS}
        self.rrt_paths = []          # (t, (N,3)) 仅在内容变化时追加
        self.odom = []               # (t, x, y, z)
        self._last_rrt = None
        self._last_odom_t = -1.0
        for k, topic in TOPICS.items():
            rospy.Subscriber(topic, Path, self._path_cb, callback_args=k, queue_size=50)
        rospy.Subscriber('/CERLAB/quadcopter/odom', Odometry, self._odom_cb, queue_size=50)

    def _path_cb(self, msg, key):
        t = rospy.get_time()
        self.stamps[key].append(t)
        if key != 'rrt' or not msg.poses:
            return
        pts = np.array([[p.pose.position.x, p.pose.position.y, p.pose.position.z]
                        for p in msg.poses], dtype=np.float32)
        if self._last_rrt is None or pts.shape != self._last_rrt.shape \
                or not np.allclose(pts, self._last_rrt, atol=1e-3):
            self.rrt_paths.append((t, pts))
            self._last_rrt = pts

    def _odom_cb(self, msg):
        t = rospy.get_time()
        if t - self._last_odom_t < 0.1:
            return
        self._last_odom_t = t
        p = msg.pose.pose.position
        self.odom.append((t, p.x, p.y, p.z))

    def save(self):
        os.makedirs(self.out, exist_ok=True)
        data = {f'stamps_{k}': np.array(v) for k, v in self.stamps.items()}
        data['odom'] = np.array(self.odom, dtype=np.float64).reshape(-1, 4)
        data['rrt_t'] = np.array([t for t, _ in self.rrt_paths])
        # 变长路线：拼成一维 + 偏移量
        pts = [p for _, p in self.rrt_paths]
        data['rrt_pts'] = np.concatenate(pts) if pts else np.zeros((0, 3), np.float32)
        data['rrt_len'] = np.array([len(p) for p in pts], dtype=np.int32)
        np.savez_compressed(os.path.join(self.out, 't17_l3.npz'), **data)
        counts = {k: len(v) for k, v in self.stamps.items()}
        print(f'[t17] saved: {counts}, distinct rrt paths={len(self.rrt_paths)}, '
              f'odom={len(self.odom)}', flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
    args = ap.parse_args(rospy.myargv(argv=sys.argv)[1:])
    rospy.init_node('t17_l3_recorder', disable_signals=True)
    rec = Recorder(args.out)

    def _stop(*_):
        rec.save()
        rospy.signal_shutdown('done')
        sys.exit(0)

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)
    rospy.spin()


if __name__ == '__main__':
    main()
