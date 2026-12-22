#!/usr/bin/env python3
"""chase_cam.py — 演示录像用的第三人称跟随相机（不参与任何评测判定）。
在 Gazebo 里生成一个无重力、无碰撞的相机模型 chase_cam，按 odom 每帧放到无人机后上方、朝前下方看，
图像发布到 /chase_cam/image_raw（image_transport 自带 /compressed）。只从仿真内部取画面，不录桌面。
参数：~back（m，后方距离）、~up（m，高于机体）、~pitch（rad，俯角）、~width/~height/~fps
用法（系统 python3，ROS 已 source）：python3 chase_cam.py _back:=2.5 _up:=4.0 _pitch:=1.0
"""
import math

import rospy
from gazebo_msgs.msg import ModelState
from gazebo_msgs.srv import SpawnModel
from geometry_msgs.msg import Pose
from nav_msgs.msg import Odometry

SDF = """<?xml version="1.0"?>
<sdf version="1.6"><model name="chase_cam"><static>false</static>
 <link name="link"><gravity>false</gravity>
  <inertial><mass>0.01</mass><inertia><ixx>1e-5</ixx><iyy>1e-5</iyy><izz>1e-5</izz></inertia></inertial>
  <sensor name="cam" type="camera"><update_rate>{fps}</update_rate>
   <camera><horizontal_fov>1.3</horizontal_fov><image><width>{w}</width><height>{h}</height></image>
    <clip><near>0.1</near><far>60</far></clip></camera>
   <plugin name="chase_cam_plugin" filename="libgazebo_ros_camera.so">
    <cameraName>chase_cam</cameraName><imageTopicName>image_raw</imageTopicName>
    <cameraInfoTopicName>camera_info</cameraInfoTopicName><frameName>chase_cam</frameName><updateRate>{fps}</updateRate>
   </plugin></sensor></link></model></sdf>"""


def quat(yaw, pitch):
    cy, sy, cp, sp = math.cos(yaw / 2), math.sin(yaw / 2), math.cos(pitch / 2), math.sin(pitch / 2)
    return (-sy * sp, cy * sp, sy * cp, cy * cp)  # (x, y, z, w)，roll = 0


class Chase:
    def __init__(self):
        self.back, self.up = rospy.get_param('~back', 2.5), rospy.get_param('~up', 4.0)
        self.pitch = rospy.get_param('~pitch', 1.0)
        self.yaw = None
        rospy.wait_for_service('/gazebo/spawn_sdf_model')
        sdf = SDF.format(fps=rospy.get_param('~fps', 15), w=rospy.get_param('~width', 960),
                         h=rospy.get_param('~height', 540))
        rospy.ServiceProxy('/gazebo/spawn_sdf_model', SpawnModel)('chase_cam', sdf, '', Pose(), 'world')
        self.pub = rospy.Publisher('/gazebo/set_model_state', ModelState, queue_size=1)
        rospy.Subscriber('/CERLAB/quadcopter/odom', Odometry, self.on_odom, queue_size=1)

    def on_odom(self, m):
        p, q = m.pose.pose.position, m.pose.pose.orientation
        if not all(map(math.isfinite, (p.x, p.y, p.z, q.w))):
            return
        yaw = math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y ** 2 + q.z ** 2))
        if self.yaw is None:
            self.yaw = yaw
        d = math.atan2(math.sin(yaw - self.yaw), math.cos(yaw - self.yaw))
        self.yaw += 0.05 * d  # 平滑跟随偏航，避免画面抖
        s = ModelState(model_name='chase_cam', reference_frame='world')
        s.pose.position.x = p.x - self.back * math.cos(self.yaw)
        s.pose.position.y = p.y - self.back * math.sin(self.yaw)
        s.pose.position.z = p.z + self.up
        o = s.pose.orientation
        o.x, o.y, o.z, o.w = quat(self.yaw, self.pitch)
        self.pub.publish(s)


if __name__ == '__main__':
    rospy.init_node('chase_cam')
    Chase()
    rospy.spin()
