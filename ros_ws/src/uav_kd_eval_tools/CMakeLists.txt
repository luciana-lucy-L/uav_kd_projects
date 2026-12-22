cmake_minimum_required(VERSION 3.0.2)
project(uav_kd_eval_tools)
find_package(catkin REQUIRED COMPONENTS rospy sensor_msgs geometry_msgs nav_msgs)
catkin_package()
catkin_install_python(PROGRAMS scripts/student_goal_traj_node.py
  DESTINATION ${CATKIN_PACKAGE_BIN_DESTINATION})
