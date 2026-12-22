#!/home/l/miniconda3/envs/dbc241/bin/python3
"""
student_goal_traj_node.py — ds1 学生（GoalTrajPolicy）闭环部署节点（33_ds1_plan §8 / §11.7）

学生网络输入只有：前视 RGB + 相对目标向量（CLAUDE.md 规则 4）。
输出 K=10 个机体系路点 → 本节点换算成 tracking_controller/Target → CERLAB tracking_controller 跟踪，
与教师的部署链路相同（教师 = dynamicNavigation 发 /autonomous_flight/target_state）。

路点 → Target 的换算（实现注记，论文需写明）：
  L4 标签是教师 B 样条路径上机体前方的 K 个连续点（点距 ≈0.133 m）。路点不带时间，速度须标定：
  ⛔ 不是 bspline_traj/timestep 的 0.1 s/点——那样换出 ≈1.33 m/s，比教师实际下发的 target_state 速度快 ~1.5 倍
     （2026-12-02 冒烟：按 0.1 s 换算的学生 4/4 次在直飞中触发仿真器 Q0 故障）。
  ✅ sec_per_point = 0.178 s：79 条 train episode、76 025 帧上「路点点距 / 教师 target_state 速度」的中位数（IQR 0.152–0.216），
     即学生按教师实际下发的速度剖面飞（≈0.75 m/s，教师中位 0.77）。
  每次推理（infer_rate Hz）把路点转到世界系，接在当前位置后面构成折线；规划速度 v = 折线 w0→w9 弧长 / (9·sec_per_point)（≤ max_speed）。
  100 Hz 发布：距本次推理 τ 秒时，目标位置 = 折线上弧长 v·τ 处，速度 = v·切向，偏航 = 切向角（教师 use_yaw_control=true 同款）。
  换算用到 odom 位姿——这是跟踪器侧（教师同样用 odom），网络输入不含位姿。
  高度固定 takeoff_height（教师 plan_in_z_axis=false）。

状态机：TAKEOFF（发 setpoint_pose 到起飞高度，同 CERLAB flightBase::takeoff）→ HOVER（无目标）→ TRACK。
落盘（out_dir）：student_log.npz（每次推理：时间、位姿、目标向量、路点、规划速度、推理耗时）、student_meta.yaml。
位姿轨迹由 pose_recorder.py 记录（教师基线与学生共用同一个记录器）。
"""
import math
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, '/opt/ros/noetic/lib/python3/dist-packages')
sys.path.insert(0, '/home/l/cerlab_ws/devel/lib/python3/dist-packages')
PROJECT_ROOT = Path('/home/l/uav_kd_project')
sys.path.insert(0, str(PROJECT_ROOT))

import cv2  # noqa: E402
import numpy as np  # noqa: E402
import rospy  # noqa: E402
import torch  # noqa: E402
import yaml  # noqa: E402
from geometry_msgs.msg import PoseStamped  # noqa: E402
from nav_msgs.msg import Odometry  # noqa: E402
from sensor_msgs.msg import Image  # noqa: E402
from tracking_controller.msg import Target  # noqa: E402

from kd_uav.datasets.ds1_dataset import SIZE, goal_feature  # noqa: E402
from kd_uav.models.goal_traj_policy import GoalTrajPolicy  # noqa: E402
from kd_uav.models.goal_arm_policy import CTRL_DT, DEPLOY_HEAD, arm_waypoints, make_arm_model  # noqa: E402
from kd_uav.eval.perturb import apply as perturb_apply  # noqa: E402

# ⛔ CPU 线程限 1：CERLAB tracking_controller 在 100 Hz 定时器追赶（同一仿真时刻触发两次，dt=0）时
# 算 (err − prev)/dt = NaN → cmd_acc NaN → 仿真器位姿归零（Q0 故障）。2026-12-02 录包证实：首个 NaN 恰在首个 dt=0 周期。
# 学生节点吃 CPU 会拖慢仿真、诱发追赶；推理在 GPU 上，CPU 线程只需 1 个。
torch.set_num_threads(1)
cv2.setNumThreads(1)
STRAIGHT_STEP = 0.133   # m，L4 标签点距中位数（文件头标定）



# 与 uav_kd_data_collector/scripts/record_teacher_data.py 同式（那边 import 会拖进 cv_bridge，这里不引）
def yaw_from_quat(q):
    return math.atan2(2.0 * (q.w * q.z + q.x * q.y), 1.0 - 2.0 * (q.y * q.y + q.z * q.z))


def world_to_body_2d(x, y, yaw):
    c, s = math.cos(yaw), math.sin(yaw)
    return x * c + y * s, -x * s + y * c


class StudentNode:
    def __init__(self):
        rospy.init_node('student_goal_traj_node')
        gp = rospy.get_param
        self.run_dir = Path(gp('~run_dir'))
        self.out = Path(gp('~out_dir'))
        self.h = float(gp('~takeoff_height', 1.0))
        self.vmax = float(gp('~max_speed', 1.5))        # 教师 desired_velocity
        self.spp = float(gp('~sec_per_point', 0.178))   # 见文件头标定
        infer_rate = float(gp('~infer_rate', 10.0))
        self.mode = gp('~mode', 'model')                # model | straight（直飞空模型，30_plan §G1）
        dev = gp('~device', 'cuda')
        self.device = torch.device(dev if (dev == 'cpu' or torch.cuda.is_available()) else 'cpu')

        # R2（2026-12-08）：run_dir/config.yaml 带 arm 键（train_ds1_arms.py）⇒ GoalArmPolicy；否则旧的 GoalTrajPolicy
        self.arm, self.head, self.lat_gain = None, 'traj', 1.0
        if self.mode == 'model':
            cfg_path = self.run_dir / 'config.yaml'
            cfg = (yaml.safe_load(open(cfg_path)) or {}) if cfg_path.exists() else {}
            self.arm = cfg.get('arm')
            # 可选 deploy_head（2026-12-16，R2-D3 对照：JointKD 改部署路径头）；缺省按 DEPLOY_HEAD
            self.head = cfg.get('deploy_head') or (DEPLOY_HEAD[self.arm] if self.arm else 'traj')
            # 可选 lat_gain（2026-12-17 支线：检验「绕障幅度不足 ⇒ 计划擦墙」）：把路点相对「当前位置→目标」直线的横向分量乘 k
            self.lat_gain = float(cfg.get('lat_gain', 1.0))
            # 可选 perturb（2026-12-17，R3 鲁棒性轴）：'<kind>:<level>'，缩放后施加，与离线评测同一函数 kd_uav/eval/perturb.py
            self.perturb = cfg.get('perturb', 'clean')
            self.prng = np.random.default_rng(0)
            rospy.loginfo(f'student perturb={self.perturb}')
            rospy.loginfo(f'student arm={self.arm} deploy_head={self.head} lat_gain={self.lat_gain}')
            # 可选 recovery（2026-12-21，R5-T4）：off | random | depth。卡住时后退→转向一侧→前推，再交回学生。
            #   depth = 用 R5 深度辅助头（只从 RGB 预测 7×7 近障深度）选空间更大的一侧；需加载 model_full.pt
            self.recovery = cfg.get('recovery', 'off')
            rospy.loginfo(f'student recovery={self.recovery}')
            if self.arm:
                self.model = make_arm_model(self.arm, width=float(cfg.get('width', 1.0)), arch=cfg.get('backbone', 'mnv2'),
                                            depth_aux=(self.recovery == 'depth'))   # 压缩探针（12-17）
            else:
                self.model = GoalTrajPolicy(pretrained=False)
            self.model = self.model.to(self.device).eval()
            wfile = 'model_full.pt' if self.recovery == 'depth' else 'model.pt'
            self.model.load_state_dict(torch.load(self.run_dir / wfile, map_location=self.device))
        elif self.mode != 'straight':
            raise ValueError(f'unknown mode {self.mode}')
        if self.mode != 'model':
            self.recovery = 'off'
        # R5-D24（12-22）：恢复参数可由 run_dir/config.yaml 的 rec_* 键覆盖（消融用）；缺省值不变
        rc = cfg if self.mode == 'model' else {}
        self.rec_stuck = float(rc.get('rec_stuck_s', gp('~rec_stuck_s', 3.0)))     # 目标距离 3 s 内没缩短 0.1 m ⇒ 卡住
        self.rec_back = float(rc.get('rec_back', gp('~rec_back', 0.6)))            # 后退 m
        self.rec_turn = math.radians(float(rc.get('rec_turn_deg', gp('~rec_turn_deg', 60.0))))
        self.rec_commit = float(rc.get('rec_commit', gp('~rec_commit', 0.8)))      # 转向后前推 m
        self.rec_v = float(rc.get('rec_v', gp('~rec_v', 0.4)))
        rospy.loginfo(f'student rec params back={self.rec_back} turn={math.degrees(self.rec_turn):.0f} commit={self.rec_commit}')
        self.rec = None
        self.rec_log = []                                   # (t, x, y, sign, depth_L, depth_R)
        self.best_d, self.t_prog, self.grace_until, self.goal_seen = 1e9, None, 0.0, None
        self.next_sign = None
        self.side_rng = np.random.default_rng(int(time.time() * 1e3) % (2 ** 32))
        self.out.mkdir(parents=True, exist_ok=True)
        self.log = []

        self.odom = self.img = self.goal = None
        self.state = 'TAKEOFF'
        self.hold = None          # (x, y, yaw)
        self.plan = None          # dict(t, pts (N,2), cum (N,), v)
        self.last_yaw = 0.0

        self.pub_sp = rospy.Publisher('/CERLAB/quadcopter/setpoint_pose', PoseStamped, queue_size=10)
        self.pub_tg = rospy.Publisher('/autonomous_flight/target_state', Target, queue_size=10)
        rospy.Subscriber('/CERLAB/quadcopter/odom', Odometry, self._on_odom, queue_size=50)
        rospy.Subscriber('/camera/color/image_raw', Image, self._on_img, queue_size=1, buff_size=2 ** 24)
        rospy.Subscriber('/move_base_simple/goal', PoseStamped, self._on_goal, queue_size=10)
        rospy.on_shutdown(self._save)
        while not rospy.is_shutdown() and self.odom is None:
            rospy.sleep(0.1)
        p = self.odom.pose.pose
        self.takeoff_xy = (p.position.x, p.position.y)
        rospy.Timer(rospy.Duration(1.0 / infer_rate), self._infer)
        rospy.Timer(rospy.Duration(0.01), self._publish)
        rospy.loginfo(f'[student] run={self.run_dir} device={self.device} infer={infer_rate} Hz out={self.out}')

    # ── callbacks ────────────────────────────────────────────────────────────
    def _on_odom(self, msg):
        self.odom = msg
        p, q = msg.pose.pose.position, msg.pose.pose.orientation
        if self.state == 'TAKEOFF' and abs(p.z - self.h) < 0.1:
            self.hold = (p.x, p.y, yaw_from_quat(q))
            self.state = 'HOVER'
            rospy.loginfo('[student] takeoff done → HOVER')

    def _on_img(self, msg):
        self.img = msg

    def _on_goal(self, msg):
        self.goal = (msg.pose.position.x, msg.pose.position.y)

    # ── inference ────────────────────────────────────────────────────────────
    def _image_tensor(self, msg):
        img = np.frombuffer(msg.data, dtype=np.uint8).reshape(msg.height, msg.width, -1)[:, :, :3]
        if msg.encoding.lower() == 'bgr8':
            img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)   # 采集存的是 bgr8 → 训练时 imread + BGR2RGB
        img = cv2.resize(img, (SIZE, SIZE), interpolation=cv2.INTER_LINEAR)
        if getattr(self, 'perturb', 'clean') != 'clean':
            img = perturb_apply(np.ascontiguousarray(img), self.perturb, self.prng)
        return torch.from_numpy(img).permute(2, 0, 1).float().div(255.0).unsqueeze(0).to(self.device)

    def _infer(self, _):
        if self.state == 'TAKEOFF' or self.goal is None or self.img is None:
            return
        p, q = self.odom.pose.pose.position, self.odom.pose.pose.orientation
        yaw = yaw_from_quat(q)
        gx, gy = world_to_body_2d(self.goal[0] - p.x, self.goal[1] - p.y, yaw)
        g, d = goal_feature(gx, gy, math.hypot(gx, gy))
        if self.recovery != 'off' and self._recovery_tick(p, yaw, math.hypot(gx, gy)):
            return
        t0 = time.perf_counter()
        if self.mode == 'straight':
            # 直飞空模型：朝目标方向等距 K 个点（点距 = train 标签中位点距 0.133 m），不越过目标；只用目标向量，不看图像
            s_ = np.minimum(STRAIGHT_STEP * np.arange(1, 11), float(d))
            wp = np.stack([gx / d * s_, gy / d * s_, np.zeros_like(s_)], 1).astype(np.float32)
        else:
            with torch.no_grad():
                o = self.model(self._image_tensor(self.img), torch.from_numpy(g[None]).to(self.device))
            if self.arm is None:
                wp = o[0].cpu().numpy()
            else:
                wp = arm_waypoints(self.arm, {k: v[0].float().cpu().numpy() for k, v in o.items()}, self.head)
        if self.mode == 'model' and self.lat_gain != 1.0:
            gb = np.array([gx, gy], dtype=np.float64)
            gb = gb / max(np.linalg.norm(gb), 1e-6)
            nb = np.array([-gb[1], gb[0]])
            lat = wp[:, :2] @ nb
            wp = wp.copy()
            wp[:, :2] += ((self.lat_gain - 1.0) * lat)[:, None] * nb[None]
        dt_ms = (time.perf_counter() - t0) * 1e3
        c, s = math.cos(yaw), math.sin(yaw)
        W = np.stack([p.x + c * wp[:, 0] - s * wp[:, 1], p.y + s * wp[:, 0] + c * wp[:, 1]], 1)
        spp = CTRL_DT if (self.arm and self.arm != 'trajv' and self.head in ('ctrl', 'ctrl1')) else self.spp   # trajv 还原的是 L4 路点，按 TrajKD 的点间时间跟踪（R3-D10）
        v = min(float(np.sum(np.linalg.norm(np.diff(W, axis=0), axis=1))) / (spp * (len(W) - 1)), self.vmax)
        pts = np.vstack([[p.x, p.y], W])
        seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
        keep = np.concatenate([[True], seg > 1e-3])
        pts = pts[keep]
        cum = np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
        self.plan = dict(t=rospy.get_time(), pts=pts, cum=cum, v=v)
        self.state = 'TRACK'
        self.log.append(np.concatenate([[rospy.get_time(), p.x, p.y, yaw, self.goal[0], self.goal[1]],
                                        g, wp.reshape(-1), [v, dt_ms]]))

    # ── 卡住恢复（R5-T4）──────────────────────────────────────────────────────
    def _seg_plan(self, x, y, h_move, dist, yaw_fix):
        pts = np.array([[x, y], [x + dist * math.cos(h_move), y + dist * math.sin(h_move)]])
        self.plan = dict(t=rospy.get_time(), pts=pts, cum=np.array([0.0, dist]), v=self.rec_v, yaw=yaw_fix)
        self.state = 'TRACK'

    def _depth_sides(self):
        with torch.no_grad():
            o = self.model(self._image_tensor(self.img), torch.zeros(1, 3, device=self.device))
        D = o['depth'][0].float().cpu().numpy()          # (7,7)，列 0 = 图像左 = 机体 +y
        return float(D[1:5, 0:3].mean()), float(D[1:5, 4:7].mean())

    def _recovery_tick(self, p, yaw, d):
        """返回 True = 本周期由恢复动作接管，不跑学生。"""
        now = rospy.get_time()
        if self.goal != self.goal_seen:                 # 新目标：重置进度
            self.goal_seen, self.best_d, self.t_prog, self.next_sign = self.goal, d, now, None
        if self.rec is None:
            if d < self.best_d - 0.1:
                self.best_d, self.t_prog = d, now
            if now - self.t_prog > self.rec_stuck and now > self.grace_until and d > 1.0:
                self.rec = dict(phase='back', t_end=now + self.rec_back / self.rec_v + 0.5, yaw0=yaw)
                self._seg_plan(p.x, p.y, yaw + math.pi, self.rec_back, yaw)
                rospy.loginfo(f'[student] STUCK → recover (d={d:.2f})')
                return True
            return False
        if now < self.rec['t_end']:
            return True
        if self.rec['phase'] == 'back':
            L = R = float('nan')
            if self.recovery == 'depth':
                L, R = self._depth_sides()
                sign = 1.0 if L >= R else -1.0
            else:
                sign = self.next_sign if self.next_sign is not None else float(self.side_rng.choice([-1.0, 1.0]))
                self.next_sign = -sign                  # 同一目标下一次换另一侧
            h = self.rec['yaw0'] + sign * self.rec_turn
            self.rec_log.append([now, p.x, p.y, sign, L, R])
            rospy.loginfo(f'[student] recover side={"L" if sign > 0 else "R"} depthL={L:.3f} depthR={R:.3f}')
            self.rec = dict(phase='commit', t_end=now + self.rec_commit / self.rec_v + 0.5)
            self._seg_plan(p.x, p.y, h, self.rec_commit, h)
            return True
        self.rec = None
        self.t_prog, self.grace_until = now, now + 3.0
        return False

    # ── 100 Hz target ────────────────────────────────────────────────────────
    def _publish(self, _):
        now = rospy.Time.now()
        if self.state == 'TAKEOFF':
            ps = PoseStamped()
            ps.header.stamp, ps.header.frame_id = now, 'map'
            ps.pose.position.x, ps.pose.position.y = self.takeoff_xy
            ps.pose.position.z = self.h
            ps.pose.orientation.w = 1.0
            self.pub_sp.publish(ps)
            return
        tg = Target()
        tg.header.stamp, tg.header.frame_id = now, 'map'
        tg.type_mask = Target.IGNORE_ACC
        tg.position.z = self.h
        if self.state == 'HOVER' or self.plan is None:
            tg.position.x, tg.position.y, tg.yaw = self.hold
        else:
            P = self.plan
            L = P['cum'][-1]
            sarc = min(P['v'] * (rospy.get_time() - P['t']), L)
            if L < 1e-3:
                x, y = P['pts'][-1]
                vx = vy = 0.0
            else:
                i = min(int(np.searchsorted(P['cum'], sarc, side='right')) - 1, len(P['cum']) - 2)
                seglen = P['cum'][i + 1] - P['cum'][i]
                u = (sarc - P['cum'][i]) / seglen
                a, b = P['pts'][i], P['pts'][i + 1]
                x, y = a + u * (b - a)
                tx, ty = (b - a) / seglen
                spd = P['v'] if sarc < L else 0.0
                vx, vy = spd * tx, spd * ty
                if P.get('yaw') is not None:
                    self.last_yaw = P['yaw']
                elif P['v'] > 0.05:
                    self.last_yaw = math.atan2(ty, tx)
            tg.position.x, tg.position.y = float(x), float(y)
            tg.velocity.x, tg.velocity.y = float(vx), float(vy)
            tg.yaw = self.last_yaw
        self.pub_tg.publish(tg)

    def _save(self):
        cols = ['t', 'x', 'y', 'yaw', 'goal_x', 'goal_y', 'g0', 'g1', 'g2'] + \
               [f'w{j}{a}' for j in range(10) for a in 'xyz'] + ['v_plan', 'infer_ms']
        np.savez(self.out / 'student_log.npz', log=np.array(self.log, np.float32).reshape(-1, len(cols)), cols=cols,
                 rec=np.array(getattr(self, 'rec_log', []), np.float64).reshape(-1, 6))
        with open(self.out / 'student_meta.yaml', 'w') as f:
            yaml.safe_dump(dict(mode=self.mode, run_dir=str(self.run_dir), device=str(self.device), n_infer=len(self.log),
                                recovery=getattr(self, 'recovery', 'off'), n_recover=len(getattr(self, 'rec_log', [])),
                                rec_params=[self.rec_back, float(math.degrees(self.rec_turn)), self.rec_commit],
                                takeoff_height=self.h, max_speed=self.vmax, sec_per_point=self.spp,
                                infer_ms_median=float(np.median([r[-1] for r in self.log])) if self.log else None),
                           f, sort_keys=False)


if __name__ == '__main__':
    StudentNode()
    rospy.spin()
