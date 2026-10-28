#!/usr/bin/env python3
"""
probe_teacher_yaw.py — 教师偏航行为探针（pilot episode 验收用）

只订阅 /autonomous_flight/target_state 与 /CERLAB/quadcopter/odom，
按 record_teacher_data.py **完全相同**的公式计算 yaw_rate，
用来验证 use_yaw_control 参数是否真的改变了教师的转向行为。

不保存图像、不写 episode —— 这是一次性诊断，不是数据采集。

⚠️ 系统 Python 3.8 运行（ROS Noetic），先 conda deactivate。

用法：
  python3 scripts/probe_teacher_yaw.py --duration 90 --out /tmp/probe.csv
"""

import argparse
import csv
import math
import sys

import rospy
from nav_msgs.msg import Odometry
from tracking_controller.msg import Target


def yaw_from_quat(qx, qy, qz, qw):
    return math.atan2(2.0 * (qw * qz + qx * qy),
                      1.0 - 2.0 * (qy * qy + qz * qz))


def wrap_pi(a):
    return (a + math.pi) % (2.0 * math.pi) - math.pi


class Probe:
    def __init__(self, out_path, duration):
        self.out_path = out_path
        self.duration = duration
        self.rows = []
        self.odom = None
        # yaw_rate 计算状态（与 record_teacher_data.py 一致）
        self._prev_yaw = None
        self._prev_yaw_t = None

        rospy.Subscriber('/CERLAB/quadcopter/odom', Odometry, self.odom_cb, queue_size=10)
        rospy.Subscriber('/autonomous_flight/target_state', Target, self.target_cb, queue_size=10)
        rospy.loginfo('[probe] subscribed; waiting for target_state ...')

    def odom_cb(self, msg):
        self.odom = msg

    def target_cb(self, msg):
        now = rospy.Time.now().to_sec()
        yaw = msg.yaw

        # yaw_rate = wrap(yaw[t] - yaw[t-1]) / dt   —— 与采集节点同公式
        yaw_rate = 0.0
        if self._prev_yaw is not None and self._prev_yaw_t is not None:
            dt = now - self._prev_yaw_t
            if dt > 1e-6:
                yaw_rate = wrap_pi(yaw - self._prev_yaw) / dt
        self._prev_yaw, self._prev_yaw_t = yaw, now

        if self.odom is None:
            return

        # 教师期望速度（world）→ body，用 odom 的当前偏航旋转
        vx_w, vy_w, vz_w = msg.velocity.x, msg.velocity.y, msg.velocity.z
        o = self.odom.pose.pose.orientation
        body_yaw = yaw_from_quat(o.x, o.y, o.z, o.w)
        c, s = math.cos(body_yaw), math.sin(body_yaw)
        vx_b = vx_w * c + vy_w * s
        vy_b = -vx_w * s + vy_w * c

        self.rows.append(dict(
            t=round(now, 4),
            target_yaw=round(yaw, 6),
            yaw_rate=round(yaw_rate, 6),
            vx_b=round(vx_b, 6), vy_b=round(vy_b, 6), vz_b=round(vz_w, 6),
            speed=round(math.hypot(vx_b, vy_b), 6),
            body_yaw=round(body_yaw, 6),
            px=round(self.odom.pose.pose.position.x, 4),
            py=round(self.odom.pose.pose.position.y, 4),
        ))

    def save(self):
        if not self.rows:
            rospy.logerr('[probe] 没有采到任何样本 —— target_state 没发布？')
            return False
        with open(self.out_path, 'w', newline='') as f:
            w = csv.DictWriter(f, fieldnames=list(self.rows[0].keys()))
            w.writeheader()
            w.writerows(self.rows)
        rospy.loginfo('[probe] wrote %d rows -> %s', len(self.rows), self.out_path)
        return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--duration', type=float, default=90.0, help='采样时长（秒）')
    ap.add_argument('--out', default='/tmp/probe_teacher_yaw.csv')
    args = ap.parse_args(rospy.myargv(argv=sys.argv)[1:])

    rospy.init_node('probe_teacher_yaw', anonymous=True)
    p = Probe(args.out, args.duration)

    t0 = rospy.Time.now().to_sec()
    rate = rospy.Rate(10)
    while not rospy.is_shutdown() and (rospy.Time.now().to_sec() - t0) < args.duration:
        rate.sleep()

    p.save()


if __name__ == '__main__':
    main()
