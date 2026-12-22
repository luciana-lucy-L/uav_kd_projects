#!/usr/bin/env python3
"""
pose_recorder.py — 闭环评测的位姿轨迹记录（教师基线与学生共用，保证两边采样口径一致）

订阅 /CERLAB/quadcopter/odom（30 Hz），写 <out_dir>/S_state/pose.csv，列与分层采集 episode 相同
（frame_id, timestamp, x, y, z, qx, qy, qz, qw, yaw），t22_teacher_consistency / closed_loop_metrics 可直接读。
系统 Python 3.8（ROS），先 conda deactivate。
  python3 pose_recorder.py _out_dir:=<dir> [_persons:=person1_...,person2_...]
可选 ~persons（逗号分隔的 Gazebo 模型名）：10 Hz 调 /gazebo/get_model_state，写 S_state/persons.csv
（E-a′ 动态部分，41_diagnostics §6.4；用服务轮询而不订阅 1 kHz 的 model_states，避免加重 CPU ⇒ Q0）。
"""
import csv
import math
from pathlib import Path

import rospy
from nav_msgs.msg import Odometry


def main():
    rospy.init_node('pose_recorder', anonymous=True)
    out = Path(rospy.get_param('~out_dir')) / 'S_state'
    out.mkdir(parents=True, exist_ok=True)
    f = open(out / 'pose.csv', 'w', newline='')
    w = csv.writer(f)
    w.writerow(['frame_id', 'timestamp', 'x', 'y', 'z', 'qx', 'qy', 'qz', 'qw', 'yaw'])
    n = [0]

    def cb(msg):
        p, q = msg.pose.pose.position, msg.pose.pose.orientation
        yaw = math.atan2(2.0 * (q.w * q.z + q.x * q.y), 1.0 - 2.0 * (q.y * q.y + q.z * q.z))
        w.writerow([n[0], f'{msg.header.stamp.to_sec():.4f}', f'{p.x:.4f}', f'{p.y:.4f}', f'{p.z:.4f}',
                    f'{q.x:.5f}', f'{q.y:.5f}', f'{q.z:.5f}', f'{q.w:.5f}', f'{yaw:.5f}'])
        n[0] += 1

    rospy.Subscriber('/CERLAB/quadcopter/odom', Odometry, cb, queue_size=100)
    rospy.on_shutdown(f.close)

    persons = [p for p in rospy.get_param('~persons', '').split(',') if p]
    if persons:
        from gazebo_msgs.srv import GetModelState
        rospy.wait_for_service('/gazebo/get_model_state', timeout=60)
        get = rospy.ServiceProxy('/gazebo/get_model_state', GetModelState)
        fp = open(out / 'persons.csv', 'w', newline='')
        wp = csv.writer(fp)
        wp.writerow(['timestamp', 'name', 'x', 'y'])
        rospy.on_shutdown(fp.close)

        def poll(_):
            for name in persons:
                try:
                    r = get(name, 'world')
                except rospy.ServiceException:
                    continue
                if r.success:
                    wp.writerow([f'{r.header.stamp.to_sec():.4f}', name, f'{r.pose.position.x:.3f}', f'{r.pose.position.y:.3f}'])

        rospy.Timer(rospy.Duration(0.1), poll)
    rospy.spin()


if __name__ == '__main__':
    main()
