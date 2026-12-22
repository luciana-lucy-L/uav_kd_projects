#!/usr/bin/env python3
"""goal_resender.py — 影子教师重规划触发（2026-12-20，R5-D13）。
CERLAB 教师只在新目标 / 碰撞 / 自身虚拟执行 1.5 m 时重规划，影子模式下学生不按教师计划飞 ⇒ 计划起点漂离学生（S0 实测中位 0.8 m，
一条 episode 70 s 只 1 条计划）。新目标会让教师从当前 odom 重规划，所以把 /move_base_simple/goal 的最新目标按 rate Hz 重发到
/shadow/goal（shadow_teacher.launch 把教师的目标输入 remap 到这里）。不改 CERLAB 源码。"""
import rospy
from geometry_msgs.msg import PoseStamped

rospy.init_node('goal_resender')
rate = float(rospy.get_param('~rate', 2.0))
pub = rospy.Publisher('/shadow/goal', PoseStamped, queue_size=1)
last = {'g': None}
rospy.Subscriber('/move_base_simple/goal', PoseStamped, lambda m: last.update(g=m), queue_size=1)
r = rospy.Rate(rate)
while not rospy.is_shutdown():
    if last['g'] is not None:
        m = last['g']; m.header.stamp = rospy.Time.now(); pub.publish(m)
    r.sleep()
