#!/usr/bin/env python3
"""
fly_goal_sequence.py — 按目标序列驱动教师飞行（采集时用）

为什么不用固定 sleep：
  ep_v2_pilot_001 用固定 sleep 采集，78% 的帧是到达目标后的悬停，
  转向帧占比被稀释到 21.7%（运动帧口径），不达 30% 的协议要求。

本脚本改为**到达即发下一个目标**，并处理两种异常：
  - 教师报 "Unable to generate a feasible trajectory"（goal #6 卡死约 70 s）
    → 距离在 stuck_timeout 秒内几乎不变就跳过该目标
  - 目标本身不可达 → per-goal 硬超时

⚠️ 系统 Python 3.8 运行（ROS Noetic），先 conda deactivate。

用法：
  python3 scripts/fly_goal_sequence.py                      # 默认走廊 S 形序列
  python3 scripts/fly_goal_sequence.py --pattern zigzag --laps 3
  python3 scripts/fly_goal_sequence.py --goals "16,1.5 2,-1.5 14,1.5"
"""

import argparse
import math
import sys

import rospy
from geometry_msgs.msg import PoseStamped
from nav_msgs.msg import Odometry


# 走廊 x∈[0,18], y∈[-2,2]。转向密度靠「短纵段 + 大横摆」堆出来，
# 长直段越少，转向帧占比越高。
PATTERNS = {
    # 密集之字：每段前进 ~3.5 m 就换边，强制连续打弯
    'zigzag': [(3.5, 1.5), (6.5, -1.5), (9.5, 1.5), (12.5, -1.5),
               (15.5, 1.5), (12.5, -1.5), (9.5, 1.5), (6.5, -1.5),
               (3.5, 1.5), (1.5, -1.0)],
    # 之字 + 掉头，兼顾大角度转向
    'zigzag_turnback': [(4.0, 1.5), (7.5, -1.5), (11.0, 1.5), (14.5, -1.5),
                        (16.5, 1.0), (11.0, -1.5), (7.5, 1.5), (4.0, -1.5),
                        (8.0, 1.5), (2.0, 0.0)],
    # 最密之字：前进步长压到 ~2 m，横摆拉满走廊宽度，转向占比理论上限测试
    'zigzag_tight': [(2.5, 1.8), (4.5, -1.8), (6.5, 1.8), (8.5, -1.8),
                     (10.5, 1.8), (12.5, -1.8), (14.5, 1.8), (16.0, -1.8),
                     (14.0, 1.8), (12.0, -1.8), (10.0, 1.8), (8.0, -1.8),
                     (6.0, 1.8), (4.0, -1.8), (2.0, 1.8), (1.0, -1.0)],
    # floorplan1（40x20 m，真实户型）。这 12 个点由可达性探测验证过
    # （35 个网格候选中仅这些可达；x>=10 的区域教师地图未探到）。
    # 路线沿墙蛇形穿行，拐角是几何强制的 90 度转向，不是靠目标点硬凑。
    'fp1_snake': [(-15.0, 7.0), (-15.0, 3.0), (-15.0, 0.0), (-10.0, -3.0),
                  (-5.0, -3.0), (-5.0, -7.0), (0.0, -7.0), (5.0, -7.0),
                  (5.0, -3.0), (5.0, 0.0), (5.0, 3.0), (5.0, 7.0),
                  (5.0, 3.0), (5.0, -3.0), (0.0, -7.0), (-5.0, -3.0),
                  (-10.0, -3.0), (-15.0, 3.0)],
    # 旧的稀疏序列，仅用于复现 ep_v2_pilot_001
    'legacy': [(16.0, 1.5), (16.0, -1.5), (2.0, -1.5), (2.0, 1.5), (12.0, 1.5),
               (6.0, -1.5), (17.0, 0.0), (4.0, 1.5), (14.0, -1.5), (1.0, 0.0)],
}


class FlightDirector:
    def __init__(self, goals, reach_dist, goal_timeout, stuck_timeout, settle):
        self.goals         = goals
        self.reach_dist    = reach_dist
        self.goal_timeout  = goal_timeout
        self.stuck_timeout = stuck_timeout
        self.settle        = settle

        self.odom = None
        self.pub  = rospy.Publisher('/move_base_simple/goal', PoseStamped, queue_size=1)
        rospy.Subscriber('/CERLAB/quadcopter/odom', Odometry, self._on_odom, queue_size=10)

    def _on_odom(self, msg):
        self.odom = msg

    def _dist_to(self, gx, gy):
        if self.odom is None:
            return float('inf')
        p = self.odom.pose.pose.position
        return math.hypot(gx - p.x, gy - p.y)

    def _send(self, gx, gy):
        ps = PoseStamped()
        ps.header.frame_id = 'map'
        ps.header.stamp = rospy.Time.now()
        ps.pose.position.x = gx
        ps.pose.position.y = gy
        ps.pose.position.z = 1.0
        ps.pose.orientation.w = 1.0
        self.pub.publish(ps)

    def run(self):
        # 等 odom 和订阅者就绪，否则第一个目标会丢
        t0 = rospy.Time.now().to_sec()
        while not rospy.is_shutdown() and self.odom is None:
            if rospy.Time.now().to_sec() - t0 > 30:
                rospy.logerr('[fly] 30s 内没收到 odom，退出')
                return False
            rospy.sleep(0.2)
        rospy.sleep(1.0)   # 给 publisher 建立连接的时间

        rate = rospy.Rate(5)
        n_reached = n_timeout = n_stuck = 0

        for i, (gx, gy) in enumerate(self.goals):
            if rospy.is_shutdown():
                break
            self._send(gx, gy)
            rospy.loginfo(f'[fly] goal {i+1}/{len(self.goals)} -> ({gx}, {gy})  '
                          f'dist={self._dist_to(gx, gy):.2f}')

            t_start   = rospy.Time.now().to_sec()
            last_d    = self._dist_to(gx, gy)
            t_progress = t_start

            while not rospy.is_shutdown():
                now = rospy.Time.now().to_sec()
                d   = self._dist_to(gx, gy)

                if d <= self.reach_dist:
                    rospy.loginfo(f'[fly]   reached in {now - t_start:.0f}s (d={d:.2f})')
                    n_reached += 1
                    break

                # 距离仍在缩小 -> 视为有进展
                if last_d - d > 0.05:
                    t_progress = now
                    last_d = d

                # 卡死：教师报 "Unable to generate a feasible trajectory" 时
                # 距离会长时间纹丝不动，此时继续等只会产生悬停帧
                if now - t_progress > self.stuck_timeout:
                    rospy.logwarn(f'[fly]   STUCK {self.stuck_timeout}s (d={d:.2f}) — 跳过')
                    n_stuck += 1
                    break

                if now - t_start > self.goal_timeout:
                    rospy.logwarn(f'[fly]   TIMEOUT {self.goal_timeout}s (d={d:.2f}) — 跳过')
                    n_timeout += 1
                    break

                rate.sleep()

            # 只停很短一下，避免制造悬停帧（这正是 pilot_001 的问题）
            rospy.sleep(self.settle)

        rospy.loginfo(f'[fly] sequence done — reached={n_reached} '
                      f'timeout={n_timeout} stuck={n_stuck}')
        return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--pattern', default='zigzag', choices=sorted(PATTERNS),
                    help='内置目标序列（默认 zigzag：短纵段 + 大横摆，转向密集）')
    ap.add_argument('--goals', default=None,
                    help='自定义目标，格式 "x,y x,y ..."（覆盖 --pattern）')
    ap.add_argument('--laps', type=int, default=1, help='序列重复次数')
    ap.add_argument('--reach-dist', type=float, default=0.8,
                    help='判定到达的距离（m）。比教师自身的 reach_goal_distance 稍大，'
                         '避免在目标点附近磨蹭出悬停帧')
    ap.add_argument('--goal-timeout', type=float, default=45.0, help='单个目标硬超时（s）')
    ap.add_argument('--stuck-timeout', type=float, default=12.0,
                    help='距离无进展多久判定卡死（s）')
    ap.add_argument('--settle', type=float, default=0.5,
                    help='换目标之间的停顿（s）。保持很小以减少悬停帧')
    args = ap.parse_args(rospy.myargv(argv=sys.argv)[1:])

    if args.goals:
        goals = []
        for tok in args.goals.split():
            x, y = tok.split(',')
            goals.append((float(x), float(y)))
    else:
        goals = PATTERNS[args.pattern]
    goals = goals * args.laps

    rospy.init_node('fly_goal_sequence', anonymous=True)
    rospy.loginfo(f'[fly] {len(goals)} goals, pattern={args.goals or args.pattern}, '
                  f'laps={args.laps}, reach_dist={args.reach_dist}')
    FlightDirector(goals, args.reach_dist, args.goal_timeout,
                   args.stuck_timeout, args.settle).run()


if __name__ == '__main__':
    main()
