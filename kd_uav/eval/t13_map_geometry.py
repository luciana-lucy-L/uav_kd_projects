#!/usr/bin/env python3
"""
t13_map_geometry.py — 地图验收的几何校正

⚠️ 起因（2026-10-22，用户目视发现）：
`map_acceptance.sh` 用的是**绕原点的环形目标**（±4/±6），假设自由空间在原点周围。
但像 tunnel 这类结构是沿一条轴细长的（实测 x∈[-71,66], y∈[-8,0]），
环形目标大半落在**结构外面**，无人机就在空地上乱飞 —— 测出来的
"到达率/路径长度"与"能否在该地图里导航"毫无关系。

本脚本用世界文件的真实几何，对已采的 odom 轨迹做事后判定：
  1. 结构包围盒：这张图的障碍物到底分布在哪
  2. 轨迹有多少比例落在结构包围盒内
  3. 轨迹到最近障碍物的距离分布 —— **离障碍物一直很远 = 在空地飞**

判据：`0 次 collision replan + 高到达率 + 长路径` 很可能不是"好飞"，
而是"根本没遇到障碍物"。
"""
import math
import re
import sys
from pathlib import Path

WORLD_ROOT = Path('/home/l/catkin_ws/src/uav_simulator/worlds')


def parse_world(path: Path, skip_dynamic=False):
    """返回 [(cx, cy, cz, sx, sy, sz)]：每面墙/障碍的世界系轴对齐包围盒。

    SDF 结构（Gazebo 存出来的）：
        <model name='square'>
          <pose>模型世界位姿</pose>
          <link name='Wall_0'>
            <collision><geometry><box><size>sx sy sz</size></box></geometry>
                       <pose>碰撞体相对 link 的位姿</pose></collision>
            <visual>...</visual>
            <pose>link 相对模型的位姿</pose>   ← ⚠️ 在 visual 之后，不是开头
          </link>
    ⇒ 必须先把 collision / visual 子块剔掉，剩下的 <pose> 才是 link 自身的位姿。
    """
    s = path.read_text(errors='ignore')
    # ⚠️ Gazebo 存盘的 world 末尾有 <state>，加载时**以它的模型位姿为准**（T26 用深度图发现：
    #    floorplan2/3、building_2f、corridor 等的定义位姿与 state 不一致，corridor 差 11.3 m）。
    #    <state><insertions> 里是运行时插入的完整模型（square_box 的箱子、room 的障碍），照常解析几何。
    state = s[s.find('<state'):] if '<state' in s else ''
    state = re.sub(r'<insertions>.*?</insertions>', '', state, flags=re.S)
    boxes = []
    for mm in re.finditer(r"<model\s+name=['\"]([^'\"]+)['\"]\s*>(.*?)</model>", s, re.S):
        mname, body = mm.group(1), mm.group(2)
        if 'ground' in mname.lower():
            continue
        # 动态障碍 = 带运动插件的模型，SDF 里位姿是原点占位，不是静态结构（T24 发现）
        if skip_dynamic and '<plugin' in body:
            continue
        # 模型自身的世界位姿 = body 里第一个 <pose>（在任何 link 之前）
        head = body[:body.find('<link')] if '<link' in body else body
        hm = re.search(r'<pose[^>]*>([^<]+)</pose>', head)
        sm = re.search(r"<model\s+name=['\"]%s['\"]\s*>\s*<pose[^>]*>([^<]+)</pose>" % re.escape(mname), state)
        hm = sm or hm
        mx = my = mz = myaw = 0.0
        if hm:
            v = hm.group(1).split()
            try:
                mx, my, mz, myaw = float(v[0]), float(v[1]), float(v[2]), float(v[5])
            except (ValueError, IndexError):
                pass
        for lm in re.finditer(r"<link\s+name=['\"][^'\"]+['\"]\s*>(.*?)</link>", body, re.S):
            lbody = lm.group(1)
            szm = re.search(r'<box>\s*<size>([^<]+)</size>', lbody)
            if not szm:
                continue
            w = szm.group(1).split()
            try:
                sx, sy, sz = float(w[0]), float(w[1]), float(w[2])
            except (ValueError, IndexError):
                continue
            # 碰撞体相对 link 的位姿（corridor 的箱子 z=+1：不加则箱子被当成 z∈[-1,1]，T26 发现）
            cx_ = cy_ = cz_ = cyaw = 0.0
            cm = re.search(r'<collision[^>]*>(.*?)</collision>', lbody, re.S)
            if cm:
                cb = re.sub(r'<geometry>.*?</geometry>', '', cm.group(1), flags=re.S)
                cp = re.search(r'<pose[^>]*>([^<]+)</pose>', cb)
                if cp:
                    v = cp.group(1).split()
                    try:
                        cx_, cy_, cz_, cyaw = float(v[0]), float(v[1]), float(v[2]), float(v[5])
                    except (ValueError, IndexError):
                        pass
            # 剔掉 collision / visual 后剩下的 <pose> 才是 link 自身的
            stripped = re.sub(r'<collision.*?</collision>', '', lbody, flags=re.S)
            stripped = re.sub(r'<visual.*?</visual>', '', stripped, flags=re.S)
            lp = re.search(r'<pose[^>]*>([^<]+)</pose>', stripped)
            lx = ly = lz = lyaw = 0.0
            if lp:
                v = lp.group(1).split()
                try:
                    lx, ly, lz, lyaw = float(v[0]), float(v[1]), float(v[2]), float(v[5])
                except (ValueError, IndexError):
                    pass
            # 碰撞体 → link → 模型 → 世界，逐级绕 yaw 旋转后平移
            cl, sl = math.cos(lyaw), math.sin(lyaw)
            lx, ly = lx + cx_ * cl - cy_ * sl, ly + cx_ * sl + cy_ * cl
            lz += cz_
            ca, sa = math.cos(myaw), math.sin(myaw)
            wx = mx + lx * ca - ly * sa
            wy = my + lx * sa + ly * ca
            # 墙绕自身 yaw 旋转 → 轴对齐包围盒按总 yaw 换算
            tot = myaw + lyaw + cyaw
            c, sn = abs(math.cos(tot)), abs(math.sin(tot))
            ax = sx * c + sy * sn
            ay = sx * sn + sy * c
            # ⛔ 过滤地板：实测 square_static 有一块 20×20×0.01 的地板 box，
            #    当成墙会让"到最近障碍的距离"全图变成 0，目标采样也一个点都过不了。
            if sz < 0.3:
                continue
            boxes.append((wx, wy, mz + lz, ax, ay, sz))
    return boxes


def wall_segments(boxes):
    """薄长墙 → 线段表示。用 AABB 算距离会把整个房间填满（实测给出假的 0.00）。"""
    segs = []
    for cx, cy, _, ax, ay, _ in boxes:
        if ax >= ay:                      # 沿 x 伸展
            half, th = ax / 2.0, ay / 2.0
            segs.append((cx - half, cy, cx + half, cy, th))
        else:                             # 沿 y 伸展
            half, th = ay / 2.0, ax / 2.0
            segs.append((cx, cy - half, cx, cy + half, th))
    return segs


def dist_to_segs(x, y, segs):
    """点到最近墙面的距离（已减去墙厚的一半，墙内记 0）。"""
    best = float('inf')
    for x1, y1, x2, y2, th in segs:
        dx, dy = x2 - x1, y2 - y1
        L2 = dx * dx + dy * dy
        t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / L2))
        d = math.hypot(x - (x1 + t * dx), y - (y1 + t * dy)) - th
        best = min(best, max(d, 0.0))
    return best


def sample_goals(boxes, n=8, clearance=1.2, seed=0):
    """用解析出的几何自动生成**合法**目标点。

    ⚠️ 起因：原验收用绕原点的环形目标（±4/±6），对细长地图（tunnel）大半落在结构外，
    对有内墙的地图（floorplan1/4）落在墙里 —— 测出来的到达率毫无意义。
    """
    import random
    rnd = random.Random(seed)
    segs = wall_segments(boxes)
    xs = [b[0] for b in boxes]; ys = [b[1] for b in boxes]
    xlo, xhi, ylo, yhi = min(xs), max(xs), min(ys), max(ys)
    goals, tries = [], 0
    while len(goals) < n and tries < 20000:
        tries += 1
        gx = rnd.uniform(xlo + 1.0, xhi - 1.0)
        gy = rnd.uniform(ylo + 1.0, yhi - 1.0)
        if dist_to_segs(gx, gy, segs) < clearance:
            continue
        if any(math.dist((gx, gy), g) < 3.0 for g in goals):   # 目标之间拉开
            continue
        goals.append((gx, gy))
    return goals


def turn_dense_sequence(boxes, n=12, clearance=1.2, min_leg=2.5, max_leg=6.0,
                        target_turn_deg=150.0, pool=400, seed=0):
    """生成**转向密集**的目标序列。

    ⚠️ 起因（2026-10-22）：`sample_goals` 只保证目标合法可达，不保证无人机会转弯。
    实测 ds0_probe（6 个随机合法目标）转向帧仅 **12.2%**，远低于 §5.8.1 的 ≥30% 要求。

    做法：先采一池合法点，再**贪心地选下一个目标使当前点处的转角最大**
    （转角 = 上一段航向与下一段航向的夹角），腿长限制在 [min_leg, max_leg]。
    """
    import random
    rnd = random.Random(seed)
    segs = wall_segments(boxes)
    xs = [b[0] for b in boxes]; ys = [b[1] for b in boxes]
    xlo, xhi, ylo, yhi = min(xs), max(xs), min(ys), max(ys)
    cand = []
    for _ in range(pool * 40):
        if len(cand) >= pool:
            break
        gx = rnd.uniform(xlo + 1.0, xhi - 1.0)
        gy = rnd.uniform(ylo + 1.0, yhi - 1.0)
        if dist_to_segs(gx, gy, segs) >= clearance:
            cand.append((gx, gy))
    if len(cand) < 3:
        return [], []
    seq = [min(cand, key=lambda p: math.hypot(p[0], p[1]))]      # 从离原点最近的点起步
    prev_head = None
    turns = []
    while len(seq) < n:
        cur = seq[-1]
        best, best_score, best_turn = None, -1e9, 0.0
        for c in cand:
            if c in seq:
                continue
            d = math.dist(cur, c)
            if not (min_leg <= d <= max_leg):
                continue
            head = math.atan2(c[1] - cur[1], c[0] - cur[0])
            if prev_head is None:
                turn = 0.0
            else:
                turn = abs((head - prev_head + math.pi) % (2 * math.pi) - math.pi) * 180 / math.pi
            # ⚠️ 2026-10-22 修正：第一版用 target=110° 且偏好长腿，实测转角中位
            #    反而低于随机采样（110° vs 123–138°），而且长直腿稀释了转向帧占比。
            #    改为**接近掉头的转角 + 偏好短腿**：转弯次数/米 才是决定转向帧占比的量。
            #    第三版再加**覆盖项**：只用"短腿+大转角"会让序列挤在起点附近一小块
            #    （实测 building_4f 的 14 个目标全落在半径 5 m 内），采集覆盖不到地图。
            novelty = min(math.dist(c, q) for q in seq)
            score = -abs(turn - target_turn_deg) - 0.25 * d + 0.9 * novelty
            if score > best_score:
                best, best_score, best_turn = c, score, turn
        if best is None:
            break
        prev_head = math.atan2(best[1] - cur[1], best[0] - cur[0])
        seq.append(best)
        turns.append(best_turn)
    return seq, turns


def coverage_turn_sequence(boxes, grid=3, per_cell=3, clearance=1.2,
                           min_sep=2.0, seed=0):
    """覆盖 + 转向兼顾的目标序列（**ds1 采集用这个**）。

    ⚠️ 前两版都失败，记录在此避免重犯：
      v1 `sample_goals`：纯随机合法点 → 实测转向帧仅 **12.2%**（要求 ≥30%）
      v2 `turn_dense_sequence`：短腿 + 大转角 → 转角 150° 达标，
         但序列挤在起点附近，**地图覆盖率仅 3–18%**

    v3 做法：把结构包围盒切成 grid×grid 个格子，按**蛇形顺序**逐格访问，
    每格内放 `per_cell` 个点并按"接近掉头"排序。
      → 格间长腿负责**覆盖**，格内短腿负责**转向**。
    """
    import random
    rnd = random.Random(seed)
    segs = wall_segments(boxes)
    xs = [b[0] for b in boxes]; ys = [b[1] for b in boxes]
    xlo, xhi, ylo, yhi = min(xs), max(xs), min(ys), max(ys)
    dx = (xhi - xlo) / grid
    dy = (yhi - ylo) / grid
    seq = []
    for gy in range(grid):
        cols = range(grid) if gy % 2 == 0 else range(grid - 1, -1, -1)   # 蛇形
        for gx in cols:
            x0, x1 = xlo + gx * dx, xlo + (gx + 1) * dx
            y0, y1 = ylo + gy * dy, ylo + (gy + 1) * dy
            pts, tries = [], 0
            while len(pts) < per_cell and tries < 4000:
                tries += 1
                px = rnd.uniform(x0 + 0.5, x1 - 0.5)
                py = rnd.uniform(y0 + 0.5, y1 - 0.5)
                if dist_to_segs(px, py, segs) < clearance:
                    continue
                if any(math.dist((px, py), q) < min_sep for q in pts):
                    continue
                pts.append((px, py))
            # 格内按"与上一段航向夹角最大"排序，制造急转
            if seq and len(pts) > 1:
                ordered, rest = [], list(pts)
                prev = seq[-1]
                prev_head = (math.atan2(seq[-1][1] - seq[-2][1], seq[-1][0] - seq[-2][0])
                             if len(seq) >= 2 else 0.0)
                while rest:
                    best, bt = None, -1
                    for c in rest:
                        h = math.atan2(c[1] - prev[1], c[0] - prev[0])
                        t = abs((h - prev_head + math.pi) % (2 * math.pi) - math.pi)
                        if t > bt:
                            best, bt = c, t
                    prev_head = math.atan2(best[1] - prev[1], best[0] - prev[0])
                    prev = best
                    ordered.append(best); rest.remove(best)
                pts = ordered
            seq.extend(pts)
    return seq


def obstacle_density(boxes):
    """离线筛选用：障碍物密度与结构尺度。不需要飞行。"""
    if not boxes:
        return None
    xs = [b[0] for b in boxes]; ys = [b[1] for b in boxes]
    w = max(xs) - min(xs); h = max(ys) - min(ys)
    area = max(w * h, 1e-6)
    segs = wall_segments(boxes)
    # 在结构内均匀撒点，统计自由空间的离墙距离分布
    import random
    rnd = random.Random(0)
    ds = []
    for _ in range(3000):
        gx = rnd.uniform(min(xs), max(xs)); gy = rnd.uniform(min(ys), max(ys))
        ds.append(dist_to_segs(gx, gy, segs))
    ds.sort()
    free = [d for d in ds if d > 0.5]
    med_free = free[len(free) // 2] if free else 0.0
    return dict(n_obstacles=len(boxes), width=round(w, 1), height=round(h, 1),
                area=round(area, 1), obs_per_100m2=round(len(boxes) / area * 100, 2),
                free_ratio=round(len(free) / len(ds), 3), median_clearance=round(med_free, 2))


def traj_from_bag(bag_path):
    import rosbag
    pts = []
    with rosbag.Bag(str(bag_path)) as b:
        for _, msg, _ in b.read_messages(topics=['/CERLAB/quadcopter/odom']):
            p = msg.pose.pose.position
            pts.append((p.x, p.y, p.z))
    return pts


def main():
    import csv
    import statistics as st
    bag_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path('.')
    worlds = {
        'floorplan2_static':  'floorplan2/floorplan2_static.world',
        'floorplan2_dyn12':   'floorplan2/floorplan2_dynamic_12.world',
        'floorplan3_static':  'floorplan3/floorplan3_static.world',
        'floorplan3_dyn8':    'floorplan3/floorplan3_dynamic_8.world',
        'floorplan4_static':  'floorplan4/floorplan4_static.world',
        'floorplan1_static':  'floorplan1/floorplan1_static.world',
        'square_static':      'square/square_static.world',
        'square_dyn7':        'square/square_dynamic_7.world',
        'building_2f_static': 'building/building_2f_static.world',
        'tunnel_s_shape':     'tunnel/tunnel_s_shape_basic_static.world',
        'room_static':        'room/room_static.world',
    }
    out = Path('results/tables/T13_map_acceptance/geometry_check.csv')
    out.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    hdr = f"{'world':>19} {'障碍数':>5} {'结构x范围':>16} {'结构y范围':>16} {'轨迹点':>6} {'盒内%':>6} {'离障中位':>8} {'离障p10':>7} {'判定':>12}"
    print(hdr); print('-' * len(hdr))
    for name, rel in worlds.items():
        wp = WORLD_ROOT / rel
        if not wp.exists():
            continue
        boxes = parse_world(wp)
        if not boxes:
            continue
        xs = [b[0] for b in boxes]; ys = [b[1] for b in boxes]
        bag = bag_dir / f'{name}.bag'
        if not bag.exists():
            print(f"{name:>19} {len(boxes):5d} [{min(xs):6.1f},{max(xs):6.1f}] [{min(ys):6.1f},{max(ys):6.1f}]    无 bag")
            continue
        pts = traj_from_bag(bag)
        if len(pts) < 10:
            print(f"{name:>19} {len(boxes):5d} 轨迹过短（{len(pts)} 点）")
            continue
        inside = sum(1 for x, y, _ in pts if min(xs) <= x <= max(xs) and min(ys) <= y <= max(ys))
        segs = wall_segments(boxes)
        ds = [dist_to_segs(x, y, segs) for x, y, _ in pts]
        med = st.median(ds)
        p10 = sorted(ds)[len(ds) // 10]
        frac_in = inside / len(pts)
        if med > 5.0:
            verdict = '⛔空地飞行'
        elif frac_in < 0.5:
            verdict = '⚠️多在结构外'
        else:
            verdict = '✅结构内导航'
        print(f"{name:>19} {len(boxes):5d} [{min(xs):6.1f},{max(xs):6.1f}] [{min(ys):6.1f},{max(ys):6.1f}] "
              f"{len(pts):6d} {frac_in*100:5.1f}% {med:8.2f} {p10:7.2f} {verdict:>12}")
        rows.append(dict(world=name, n_obstacles=len(boxes),
                         x_min=round(min(xs), 1), x_max=round(max(xs), 1),
                         y_min=round(min(ys), 1), y_max=round(max(ys), 1),
                         n_traj=len(pts), frac_inside_bbox=round(frac_in, 3),
                         dist_median=round(med, 2), dist_p10=round(p10, 2), verdict=verdict))
    print("\n建议目标序列（按各图真实几何采样，clearance=1.2 m）：")
    for name, rel in worlds.items():
        wp = WORLD_ROOT / rel
        if not wp.exists():
            continue
        bx = parse_world(wp)
        if len(bx) < 2:
            print(f"  {name:>19}  ⛔ 几何解析不足（{len(bx)} 个 box，可能是 mesh 地图），无法采样")
            continue
        gs = sample_goals(bx, n=6)
        print(f"  {name:>19}  " + " ".join(f"{gx:.1f},{gy:.1f}" for gx, gy in gs))

    if rows:
        with open(out, 'w', newline='') as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
        print(f"\n  表: {out}")


if __name__ == '__main__':
    main()
