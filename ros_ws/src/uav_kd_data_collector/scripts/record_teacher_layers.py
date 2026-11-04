#!/usr/bin/env python3
"""
UAV KD 分层采集节点（T19 · 33_ds1_plan.md §11.4 / §14）

与 record_teacher_data.py 并存（后者仍供 T18 等只需位姿/控制量的测试使用），本节点按
**知识层分目录**落盘，所有层共用同一个 frame_id：

  <episode>/
    meta.yaml
    index.csv                 一行一帧：各层有无、各层消息年龄、kept、筛选字段
    L0_sensor/rgb/NNNNNN.png          前视 RGB（bgr8 PNG）
    L0_sensor/depth/NNNNNN.png        深度 16UC1 PNG（毫米；T12：原始 float32 37 MB/s）
    L1_geometry/local/NNNNNN.npz      机体系裁片 occ(64×64 uint8) + esdf(64×64 float16, m)
    L1_geometry/global/<t>.npz        教师 2D 占据全图快照，1 Hz（L3 离线重算用）
    L2_dynamic/obstacles.csv          frame_id, obs_id, 机体系中心/尺寸（tracked_bboxes）
    L3_global_plan/route_body.csv     rrt_path 沿线前方 K 点（机体系），无全局规划时为空
    L3_global_plan/routes.npz         每条不同的 rrt_path（世界系）+ 首次出现时刻
    L4_local_plan/bspline_body.csv    B 样条前方 K 点（机体系）⭐ 主监督
    L4_local_plan/input_body.csv      input_trajectory 前方 K 点（机体系）
    L5_control/target_state.csv       target_state（世界系 + 机体系速度 + yaw_rate）
    S_state/odom.csv, pose.csv
    M_mission/goal.csv

存帧策略：**全部帧都存**，`index.csv` 的 `kept` 标出位移采样（≥0.25 m 或 ≥15°）是否保留。
T21 要在同一批数据上比较清洗前后，所以测试期不在采集端丢帧。

L1 的 ESDF 来自旁路节点 esdf_map_side.launch（/esdf_map/esdf，intensity = dist/5 m，截断 5 m）。
只读订阅，不修改 CERLAB 源码。
"""
import csv
import math
import os
import sys

import cv2
import numpy as np
import rospy
import yaml
from cv_bridge import CvBridge
from geometry_msgs.msg import PoseStamped
from nav_msgs.msg import OccupancyGrid, Odometry, Path
from sensor_msgs.msg import Image, PointCloud2
from sensor_msgs import point_cloud2
from visualization_msgs.msg import MarkerArray

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from record_teacher_data import wrap_angle, world_to_body_2d, yaw_from_quat  # noqa: E402

try:
    from tracking_controller.msg import Target
except ImportError:
    print("[Layers] FATAL: source cerlab_ws first (tracking_controller.msg)", file=sys.stderr)
    sys.exit(1)

CROP_N = 64          # L1 裁片边长（格）
CROP_RES = 0.1       # m/格，同教师 map_resolution
CROP_BACK = 1.6      # 机体后方覆盖（m）；前方 = 64*0.1 - 1.6 = 4.8 m
ESDF_MAX = 5.0       # ESDFMap::publishESDF 的截断距离


class GridLookup:
    """把世界系 2D 栅格（任意来源）缓存成数组，按世界坐标批量取值。"""

    def __init__(self, x0, y0, res, arr, fill):
        self.x0, self.y0, self.res, self.arr, self.fill = x0, y0, res, arr, fill

    def sample(self, xw, yw):
        j = np.floor((xw - self.x0) / self.res).astype(int)
        i = np.floor((yw - self.y0) / self.res).astype(int)
        H, W = self.arr.shape
        ok = (i >= 0) & (i < H) & (j >= 0) & (j < W)
        out = np.full(xw.shape, self.fill, dtype=self.arr.dtype)
        out[ok] = self.arr[i[ok], j[ok]]
        return out


def path_ahead_body(poses, ux, uy, uz, uyaw, K, look=0.15):
    """取路径上机体前方的 K 个点（同 record_teacher_data 的取法），返回 K×3 机体系。"""
    n = len(poses)
    if n == 0:
        return None
    start = n - 1
    for idx, ps in enumerate(poses):
        p = ps.pose.position
        dxb, _ = world_to_body_2d(p.x - ux, p.y - uy, uyaw)
        if dxb >= look:
            start = idx
            break
    out, last = [], None
    for k in range(K):
        src = start + k
        if src < n:
            p = poses[src].pose.position
            last = (p.x, p.y, p.z)
        x, y, z = last
        dxb, dyb = world_to_body_2d(x - ux, y - uy, uyaw)
        out.append((dxb, dyb, z - uz))
    return out


def route_ahead_body(route_xy, ux, uy, uyaw, K, step=0.5):
    """全局路线：从离机体最近点开始，沿线每 step 米取一点，共 K 点（机体系 2D）。"""
    if route_xy is None or len(route_xy) < 2:
        return None
    seg = np.linalg.norm(np.diff(route_xy, axis=0), axis=1)
    s = np.concatenate([[0.0], np.cumsum(seg)])
    k0 = int(np.argmin(np.linalg.norm(route_xy - [ux, uy], axis=1)))
    t = s[k0] + step * np.arange(1, K + 1)
    t = np.minimum(t, s[-1])
    xs, ys = np.interp(t, s, route_xy[:, 0]), np.interp(t, s, route_xy[:, 1])
    return [world_to_body_2d(x - ux, y - uy, uyaw) for x, y in zip(xs, ys)]


class LayeredCollector:

    def __init__(self):
        rospy.init_node('uav_kd_layered_collector', anonymous=False)
        gp = rospy.get_param
        self.episode_id = gp('~episode_id', 'ds0_probe__unknown__layers')
        self.out_root = gp('~output_dir', '/home/l/uav_kd_project/data/raw')
        self.world = gp('~world', 'unknown')
        self.K = int(gp('~K', 10))
        self.sync_tol = float(gp('~sync_tolerance', 1.0))
        self.keep_dist = float(gp('~keep_dist', 0.25))
        self.keep_yaw = math.radians(float(gp('~keep_yaw_deg', 15.0)))
        self.snap_period = float(gp('~occ_snapshot_period', 1.0))
        self.last_snap = -1e9
        self.speed_min = float(gp('~speed_min', 0.30))
        self.yaw_rate_max = float(gp('~yaw_rate_max', 3.0))
        self.turn_thresh = float(gp('~turn_threshold', 0.15))
        self.teacher_cfg = {k: gp(f'/autonomous_flight/{k}', None)
                            for k in ('use_global_planner', 'use_yaw_control')}
        self.teacher_cfg['rrt_timeout'] = gp('/rrt/timeout', None)

        self.ep = os.path.join(self.out_root, self.episode_id)
        self.d = {k: os.path.join(self.ep, v) for k, v in dict(
            rgb='L0_sensor/rgb', depth='L0_sensor/depth', l1='L1_geometry/local',
            l1g='L1_geometry/global',
            l2='L2_dynamic', l3='L3_global_plan', l4='L4_local_plan', l5='L5_control',
            s='S_state', m='M_mission').items()}
        for v in self.d.values():
            os.makedirs(v, exist_ok=True)

        self.bridge = CvBridge()
        self.last = {}           # topic key → (msg, recv time)
        self.esdf = None         # GridLookup
        self.occ = None          # GridLookup
        self.routes = []         # (t, (N,2)) 不同的 rrt_path
        self.prev_yaw = None
        self.yaw_rate = 0.0
        self.last_kept = None    # (x, y, yaw)
        self.n = 0
        self.committed = -1
        self.shutdown = False
        self.cnt = dict(kept=0, depth=0, l1=0, l2=0, l3=0, l4=0, l5=0)

        self.goal = None
        self.goal_id = -1
        self._open_csvs()
        sub = rospy.Subscriber
        sub('/autonomous_flight/target_state', Target, self._on_target, queue_size=200)
        sub('/CERLAB/quadcopter/odom', Odometry, self._store('odom'), queue_size=50)
        sub('/CERLAB/quadcopter/pose', PoseStamped, self._store('pose'), queue_size=50)
        sub('/move_base_simple/goal', PoseStamped, self._on_goal, queue_size=10)
        sub('/dynamicNavigation/bspline_trajectory', Path, self._store('bspline'), queue_size=20)
        sub('/dynamicNavigation/input_trajectory', Path, self._store('input'), queue_size=20)
        sub('/dynamicNavigation/rrt_path', Path, self._on_rrt, queue_size=20)
        sub('/onboard_detector/tracked_bboxes', MarkerArray, self._store('bboxes'), queue_size=20)
        # tracked_bboxes 含静态结构（T19 smoke：静态图里每帧 ~1 个框）；dynamic_bboxes 是其中被判为运动的
        sub('/onboard_detector/dynamic_bboxes', MarkerArray, self._store('dynboxes'), queue_size=20)
        sub('/esdf_map/esdf', PointCloud2, self._on_esdf, queue_size=2, buff_size=2 ** 24)
        sub('/dynamic_map/2D_occupancy_map', OccupancyGrid, self._on_occ, queue_size=2, buff_size=2 ** 24)
        sub('/camera/depth/image_raw', Image, self._store('depth'), queue_size=5, buff_size=2 ** 24)
        sub('/camera/color/image_raw', Image, self._on_rgb, queue_size=5, buff_size=2 ** 24)
        rospy.on_shutdown(self._on_shutdown)
        rospy.loginfo(f'[Layers] episode={self.episode_id} teacher={self.teacher_cfg}')

    # ── callbacks ────────────────────────────────────────────────────────────
    def _store(self, key):
        def cb(msg):
            self.last[key] = (msg, rospy.get_time())
        return cb

    def _on_target(self, msg):
        now = rospy.get_time()
        if self.prev_yaw is not None and now - self.prev_yaw[1] > 1e-6:
            self.yaw_rate = wrap_angle(msg.yaw - self.prev_yaw[0]) / (now - self.prev_yaw[1])
        self.prev_yaw = (msg.yaw, now)
        self.last['target'] = (msg, now)

    def _on_goal(self, msg):
        self.goal = msg
        self.goal_id += 1

    def _on_rrt(self, msg):
        if not msg.poses:
            return
        xy = np.array([[p.pose.position.x, p.pose.position.y] for p in msg.poses])
        if not self.routes or self.routes[-1][1].shape != xy.shape \
                or not np.allclose(self.routes[-1][1], xy, atol=1e-3):
            self.routes.append((rospy.get_time(), xy))
        self.last['rrt'] = (msg, rospy.get_time())

    def _on_esdf(self, msg):
        pts = np.array(list(point_cloud2.read_points(msg, field_names=('x', 'y', 'intensity'),
                                                      skip_nans=True)), dtype=np.float32)
        if len(pts) == 0:
            return
        res = CROP_RES
        x0, y0 = pts[:, 0].min() - res / 2, pts[:, 1].min() - res / 2
        j = np.floor((pts[:, 0] - x0) / res).astype(int)
        i = np.floor((pts[:, 1] - y0) / res).astype(int)
        arr = np.full((i.max() + 1, j.max() + 1), np.nan, dtype=np.float32)
        arr[i, j] = pts[:, 2] * ESDF_MAX
        self.esdf = GridLookup(x0, y0, res, arr, np.nan)
        self.last['esdf'] = (None, rospy.get_time())

    def _on_occ(self, msg):
        info = msg.info
        arr = np.array(msg.data, dtype=np.int8).reshape(info.height, info.width)
        # 0 free, 100 occupied, -1 unknown → uint8: 0 free, 1 occ, 2 unknown
        u = np.where(arr < 0, 2, np.where(arr >= 50, 1, 0)).astype(np.uint8)
        self.occ = GridLookup(info.origin.position.x, info.origin.position.y,
                              info.resolution, u, np.uint8(2))
        now = rospy.get_time()
        self.last['occ'] = (None, now)
        # 全图快照（1 Hz）：L3 离线重算「教师当时地图上的路线」用（T17：在线 L3 不可采）
        if self.goal is not None and now - self.last_snap >= self.snap_period:
            self.last_snap = now
            np.savez_compressed(os.path.join(self.d['l1g'], f'{now:.3f}.npz'), occ=u,
                                origin=np.array([info.origin.position.x, info.origin.position.y]),
                                res=np.float32(info.resolution), frame_id=np.int64(self.n))

    # ── master trigger ───────────────────────────────────────────────────────
    def _on_rgb(self, msg):
        if self.shutdown or self.goal is None:
            return
        now = rospy.get_time()
        for need in ('target', 'pose', 'odom', 'bspline'):
            if need not in self.last or now - self.last[need][1] > self.sync_tol:
                return
        age = {k: (now - v[1]) for k, v in self.last.items()}
        fresh = {k: age.get(k, 1e9) <= self.sync_tol for k in
                 ('depth', 'esdf', 'occ', 'bboxes', 'rrt', 'bspline', 'input', 'target')}

        fid, ts = self.n, f'{now:.6f}'
        self.n += 1
        pose = self.last['pose'][0].pose
        ux, uy, uz = pose.position.x, pose.position.y, pose.position.z
        o = pose.orientation
        uyaw = yaw_from_quat(o.x, o.y, o.z, o.w)

        # L0
        cv2.imwrite(os.path.join(self.d['rgb'], f'{fid:06d}.png'),
                    self.bridge.imgmsg_to_cv2(msg, desired_encoding='bgr8'))
        has_depth = fresh['depth']
        if has_depth:
            dm = self.bridge.imgmsg_to_cv2(self.last['depth'][0], desired_encoding='passthrough')
            dm = np.nan_to_num(np.asarray(dm, dtype=np.float32), nan=0.0, posinf=0.0)
            if dm.max() < 100:      # 32FC1 米 → 毫米；16UC1 已是毫米
                dm = dm * 1000.0
            cv2.imwrite(os.path.join(self.d['depth'], f'{fid:06d}.png'),
                        np.clip(dm, 0, 65535).astype(np.uint16))

        # L1：机体系 64×64 裁片
        has_l1 = (fresh['esdf'] and self.esdf is not None) or (fresh['occ'] and self.occ is not None)
        if has_l1:
            g = (np.arange(CROP_N) + 0.5) * CROP_RES
            bx, by = np.meshgrid(g - CROP_BACK, g - CROP_N * CROP_RES / 2)   # 行=左右, 列=前后
            c, s = math.cos(uyaw), math.sin(uyaw)
            xw, yw = ux + bx * c - by * s, uy + bx * s + by * c
            esdf = self.esdf.sample(xw, yw) if self.esdf is not None and fresh['esdf'] \
                else np.full(bx.shape, np.nan, np.float32)
            occ = self.occ.sample(xw, yw) if self.occ is not None and fresh['occ'] \
                else np.full(bx.shape, 2, np.uint8)
            np.savez_compressed(os.path.join(self.d['l1'], f'{fid:06d}.npz'),
                                esdf=esdf.astype(np.float16), occ=occ.astype(np.uint8))

        # L2
        n_obs = 0
        dyn_c = []
        if 'dynboxes' in self.last and now - self.last['dynboxes'][1] <= self.sync_tol:
            for mk in self.last['dynboxes'][0].markers:
                if mk.points:
                    P = np.array([[p.x, p.y] for p in mk.points])
                    dyn_c.append((P.min(0) + P.max(0)) / 2)
        if fresh['bboxes']:
            for mk in self.last['bboxes'][0].markers:
                if not mk.points:
                    continue
                P = np.array([[p.x, p.y, p.z] for p in mk.points])
                lo, hi = P.min(0), P.max(0)
                cx, cy, cz = (lo + hi) / 2
                dxb, dyb = world_to_body_2d(cx - ux, cy - uy, uyaw)
                is_dyn = any(math.hypot(cx - d[0], cy - d[1]) < 0.3 for d in dyn_c)
                self.w['l2'].writerow([fid, ts, mk.id, f'{dxb:.3f}', f'{dyb:.3f}', f'{cz - uz:.3f}',
                                       *[f'{v:.3f}' for v in hi - lo], f'{cx:.3f}', f'{cy:.3f}', int(is_dyn)])
                n_obs += 1

        # L3
        has_l3 = fresh['rrt'] and bool(self.routes)
        if has_l3:
            pts = route_ahead_body(self.routes[-1][1], ux, uy, uyaw, self.K)
            self.w['l3'].writerow([fid, ts, len(self.routes) - 1] +
                                  [f'{v:.4f}' for p in pts for v in p])

        # L4
        has_l4 = False
        for key, wkey in (('bspline', 'l4b'), ('input', 'l4i')):
            if fresh[key]:
                pts = path_ahead_body(self.last[key][0].poses, ux, uy, uz, uyaw, self.K)
                if pts:
                    self.w[wkey].writerow([fid, ts] + [f'{v:.4f}' for p in pts for v in p])
                    has_l4 = has_l4 or key == 'bspline'

        # L5
        tg = self.last['target'][0]
        vxb, vyb = world_to_body_2d(tg.velocity.x, tg.velocity.y, uyaw)
        self.w['l5'].writerow([fid, ts, *[f'{v:.5f}' for v in (
            tg.position.x, tg.position.y, tg.position.z, tg.velocity.x, tg.velocity.y, tg.velocity.z,
            tg.acceleration.x, tg.acceleration.y, tg.acceleration.z, tg.yaw, self.yaw_rate, vxb, vyb)]])

        # S / M
        od = self.last['odom'][0].twist.twist.linear
        self.w['odom'].writerow([fid, ts, f'{ux:.5f}', f'{uy:.5f}', f'{uz:.5f}',
                                 f'{od.x:.5f}', f'{od.y:.5f}', f'{od.z:.5f}'])
        self.w['pose'].writerow([fid, ts, f'{ux:.5f}', f'{uy:.5f}', f'{uz:.5f}',
                                 f'{o.x:.5f}', f'{o.y:.5f}', f'{o.z:.5f}', f'{o.w:.5f}', f'{uyaw:.5f}'])
        gpz = self.goal.pose.position
        gxb, gyb = world_to_body_2d(gpz.x - ux, gpz.y - uy, uyaw)
        gdist = math.hypot(gxb, gyb)
        self.w['goal'].writerow([fid, ts, self.goal_id, f'{gpz.x:.4f}', f'{gpz.y:.4f}',
                                 f'{gxb:.4f}', f'{gyb:.4f}', f'{gdist:.4f}'])

        # 位移采样标记（不丢帧）
        if self.last_kept is None or math.hypot(ux - self.last_kept[0], uy - self.last_kept[1]) >= self.keep_dist \
                or abs(wrap_angle(uyaw - self.last_kept[2])) >= self.keep_yaw:
            kept = True
            self.last_kept = (ux, uy, uyaw)
        else:
            kept = False

        speed = math.hypot(vxb, vyb)
        low = speed < self.speed_min
        turning = abs(self.yaw_rate) > self.turn_thresh and not low and abs(self.yaw_rate) <= self.yaw_rate_max
        self.w['index'].writerow([
            fid, ts, int(kept), 1, int(has_depth), int(has_l1), int(n_obs > 0), int(has_l3), int(has_l4), 1,
            f'{speed:.3f}', int(low), int(turning), f'{self.yaw_rate:.4f}', f'{gdist:.3f}', self.goal_id, n_obs,
            *[f"{age.get(k, float('nan')):.3f}" for k in ('depth', 'esdf', 'occ', 'bboxes', 'rrt', 'bspline', 'target')],
            ''])
        for k, v in (('kept', kept), ('depth', has_depth), ('l1', has_l1), ('l2', n_obs > 0),
                     ('l3', has_l3), ('l4', has_l4), ('l5', True)):
            self.cnt[k] += int(v)
        self.committed = fid
        if fid % 150 == 0:
            rospy.loginfo(f'[Layers] frame {fid} kept={self.cnt["kept"]} '
                          f'L1={self.cnt["l1"]} L2={self.cnt["l2"]} L3={self.cnt["l3"]} L4={self.cnt["l4"]}')

    # ── files ────────────────────────────────────────────────────────────────
    def _open_csvs(self):
        K = self.K
        pts3 = [f'{a}{i}' for i in range(K) for a in ('dx', 'dy', 'dz')]
        specs = {
            'index': ('index.csv', ['frame_id', 'timestamp', 'kept', 'has_rgb', 'has_depth', 'has_L1',
                                    'has_L2', 'has_L3', 'has_L4', 'has_L5', 'speed_body', 'low_speed',
                                    'is_turning', 'yaw_rate', 'goal_dist', 'goal_id', 'n_obstacles',
                                    'age_depth', 'age_esdf', 'age_occ', 'age_bboxes', 'age_rrt',
                                    'age_bspline', 'age_target', 'drop_reason']),
            'l2': ('L2_dynamic/obstacles.csv', ['frame_id', 'timestamp', 'obs_id', 'dx_b', 'dy_b', 'dz',
                                                'size_x', 'size_y', 'size_z', 'x_w', 'y_w', 'is_dynamic']),
            'l3': ('L3_global_plan/route_body.csv', ['frame_id', 'timestamp', 'route_id'] +
                   [f'{a}{i}' for i in range(K) for a in ('dx', 'dy')]),
            'l4b': ('L4_local_plan/bspline_body.csv', ['frame_id', 'timestamp'] + pts3),
            'l4i': ('L4_local_plan/input_body.csv', ['frame_id', 'timestamp'] + pts3),
            'l5': ('L5_control/target_state.csv', ['frame_id', 'timestamp', 'px', 'py', 'pz', 'vx_w', 'vy_w',
                                                   'vz_w', 'ax', 'ay', 'az', 'yaw', 'yaw_rate', 'vx_b', 'vy_b']),
            'odom': ('S_state/odom.csv', ['frame_id', 'timestamp', 'x', 'y', 'z', 'vx', 'vy', 'vz']),
            'pose': ('S_state/pose.csv', ['frame_id', 'timestamp', 'x', 'y', 'z', 'qx', 'qy', 'qz', 'qw', 'yaw']),
            'goal': ('M_mission/goal.csv', ['frame_id', 'timestamp', 'goal_id', 'goal_x_w', 'goal_y_w',
                                            'goal_dx_b', 'goal_dy_b', 'goal_dist']),
        }
        self.fds, self.w = {}, {}
        for k, (rel, hdr) in specs.items():
            fd = open(os.path.join(self.ep, rel), 'w', newline='')
            self.fds[k] = fd
            self.w[k] = csv.writer(fd)
            self.w[k].writerow(hdr)

    def _on_shutdown(self):
        self.shutdown = True
        for fd in self.fds.values():
            fd.flush(); fd.close()
        if self.routes:
            np.savez_compressed(os.path.join(self.d['l3'], 'routes.npz'),
                                t=np.array([t for t, _ in self.routes]),
                                pts=np.concatenate([r for _, r in self.routes]),
                                lens=np.array([len(r) for _, r in self.routes]))
        n = max(self.committed + 1, 1)
        meta = dict(episode_id=self.episode_id, world=self.world, collector='record_teacher_layers.py',
                    teacher=self.teacher_cfg, K=self.K, sync_tolerance_s=self.sync_tol,
                    keep_rule=dict(dist_m=self.keep_dist, yaw_deg=round(math.degrees(self.keep_yaw), 1)),
                    l1_crop=dict(n=CROP_N, res_m=CROP_RES, back_m=CROP_BACK, esdf_max_m=ESDF_MAX),
                    total_frames=self.committed + 1, n_goals=self.goal_id + 1,
                    n_distinct_routes=len(self.routes),
                    coverage={k: round(v / n, 4) for k, v in self.cnt.items()})
        with open(os.path.join(self.ep, 'meta.yaml'), 'w') as f:
            yaml.safe_dump(meta, f, sort_keys=False, allow_unicode=True)
        rospy.loginfo(f'[Layers] shutdown: {self.committed + 1} frames, coverage={meta["coverage"]}')


if __name__ == '__main__':
    LayeredCollector()
    rospy.spin()
