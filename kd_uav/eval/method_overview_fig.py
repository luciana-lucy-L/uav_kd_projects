"""方法总览图（仿 Omni-View KD 论文图 2 的 a/b 两栏版式）。

只画方法，不放结果数字。一份布局生成中文（报告页）与英文（论文）两版 SVG，
再用 headless Chrome 导出 PDF / PNG。

python kd_uav/eval/method_overview_fig.py --exp method_overview
# → results/figures/method_overview/method_overview_{zh,en}.svg (+ .pdf/.png，若有 google-chrome)
"""
import argparse
import os
import shutil
import subprocess
import tempfile

FONT = "Arial, Helvetica, 'Noto Sans CJK SC', 'Noto Sans SC', sans-serif"
INK, MUTE, LINE = '#1a1a1a', '#7a7a7a', '#4a4a4a'
SUP = '#c44536'      # 训练监督（蒸馏）与损失
AX = '#1f3b57'       # 研究轴标记 A/B/C
BANDS = {'sim': ('#f2f2f0', '#c9c9c4'), 'tea': ('#fcf3d9', '#d9ae3f'),
         'stu': ('#e6f0fb', '#6f9fd6'), 'dep': ('#e5f3ea', '#6fae87')}

L = {  # key: (中文, English)
    'a_title': ('教师知识层 → 实验臂', 'Teacher layers → arms'),
    'l12': ('L1–L2 感知', 'L1–L2 Perception'), 'l12s': ('占据 · ESDF · 动态障碍', 'occupancy · ESDF · dyn. obs.'),
    'l3': ('L3 全局路线', 'L3 Global route'), 'l3s': ('不作监督', 'not distilled'),
    'l4': ('L4 局部轨迹 τ', 'L4 Local trajectory τ'), 'l4s': ('B 样条路点', 'B-spline waypoints'),
    'l5': ('L5 控制序列 U', 'L5 Control sequence U'), 'l5s': ('未来 H 步速度', 'next H velocities'),
    'u': ('动作 u', 'Action u'), 'us': ('当前一步速度', 'current velocity'),
    'same': ('四个臂共用同一个学生网络', 'All arms share one student'),
    'same2': ('只换训练监督', 'only the supervision differs'),
    'lg_flow': ('计算 / 数据流', 'computation / data flow'),
    'lg_sup': ('训练监督（蒸馏）', 'training supervision (KD)'),
    'lg_off': ('不作监督的层', 'layer not distilled'),
    'sim': ('仿真环境', 'Simulation'), 'sim2': ('Gazebo · uav_simulator', 'Gazebo · uav_simulator'),
    'priv': ('特权信息', 'Privileged state'), 'priv2': ('深度 · 里程计', 'depth · odometry'), 'priv3': ('目标点', 'goal'),
    'rgb': ('前视 RGB  I', 'Front RGB  I'), 'rgb2': ('224 × 224', '224 × 224'),
    'goal': ('相对目标  g', 'Relative goal  g'), 'goal2': ('机体系 [dx, dy, dz]', 'body frame [dx, dy, dz]'),
    'tea': ('教师：CERLAB 经典自主栈', 'Teacher: CERLAB classical autonomy stack'),
    'tea2': ('只在采集时运行', 'runs only during data collection'),
    'map': ('建图', 'Mapping'), 'map2': ('占据 · ESDF', 'occupancy · ESDF'),
    'plan': ('局部规划', 'Local planner'), 'plan2': ('B 样条轨迹', 'B-spline trajectory'),
    'ctl': ('跟踪控制器', 'Tracking controller'), 'ctl2': ('速度指令', 'velocity commands'),
    'stu': ('学生：单目视觉策略', 'Student: monocular visual policy'),
    'stu2': ('部署时只用 I 和 g', 'deployed with I and g only'),
    'pert': ('输入扰动', 'Perturbation'), 'pert2': ('噪声 · 模糊 · 变暗', 'noise · blur · darken'),
    'pertC': ('仅在评测时施加', 'evaluation only'),
    'cnn': ('主干', 'Backbone'),
    'bb1': ('MobileNetV2-1.0', 'MobileNetV2-1.0'), 'bb2': ('MobileNetV3-small', 'MobileNetV3-small'),
    'bb3': ('ShuffleNetV2-0.5', 'ShuffleNetV2-0.5'),
    'mlp': ('MLP', 'MLP'),
    'hp': ('路径头', 'Path head'), 'hp2': ('K = 10 路点', 'K = 10 waypoints'),
    'hc': ('速度序列头', 'Velocity head'), 'hc2': ('H 步 · BC 取 1', 'H steps · BC: 1'),
    'axA': ('知识层级：换监督信号', 'Knowledge layer: swap the supervision'),
    'axB': ('学生容量', 'Student capacity'), 'axC': ('扰动鲁棒性', 'Perturbation robustness'),
    'dep': ('部署（闭环）', 'Deployment'),
    'wp': ('路点', 'Waypoints'), 'wp2': ('CtrlKD：积分 Û', 'CtrlKD: integrate Û'),
    'dctl': ('跟踪控制器', 'Tracking controller'), 'dctl2': ('与教师相同', 'same as teacher'),
    'uav': ('无人机', 'UAV'), 'loop': ('无人机运动后的新观测', 'new observation after the UAV moves'),
}


def build(lang):
    k = 0 if lang == 'zh' else 1
    t = lambda key: L[key][k]
    o = []
    add = o.append

    def esc(s):
        return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')

    def text(x, y, s, size=13, weight=400, fill=INK, anchor='start', italic=False):
        st = ' font-style="italic"' if italic else ''
        add(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{fill}" text-anchor="{anchor}"{st}>{esc(s)}</text>')

    def box(x, y, w, h, title, sub=None, sub2=None, fill='#ffffff', stroke=LINE, dash=None, tcol=INK, size=14):
        d = f' stroke-dasharray="{dash}"' if dash else ''
        add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="{fill}" stroke="{stroke}" stroke-width="1.3"{d}/>')
        lines = [s for s in (sub, sub2) if s]
        cy = y + h / 2 - 8 * len(lines) + 5
        text(x + w / 2, cy, title, size, 600, tcol, 'middle')
        for i, s in enumerate(lines):
            text(x + w / 2, cy + 17 * (i + 1), s, 11.5, 400, MUTE if tcol == INK else tcol, 'middle')

    def band(x, y, w, h, kind, title, sub=None):
        f, s = BANDS[kind]
        add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{f}" stroke="{s}" stroke-width="1.5"/>')
        text(x + 14, y + 24, title, 15, 700)
        if sub:
            text(x + 14, y + 42, sub, 12, 400, MUTE)

    def path(d, color=LINE, dash=None, width=1.5, arrow=True, halo=False):
        if halo:
            add(f'<path d="{d}" fill="none" stroke="#ffffff" stroke-width="{width + 4}"/>')
        da = f' stroke-dasharray="{dash}"' if dash else ''
        mk = (' marker-end="url(#ar-sup)"' if color == SUP else ' marker-end="url(#ar)"') if arrow else ''
        add(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{width}"{da}{mk}/>')

    def badge(x, y, letter):
        add(f'<circle cx="{x}" cy="{y}" r="10" fill="{AX}"/>')
        text(x, y + 4.5, letter, 12.5, 700, '#ffffff', 'middle')

    def tag(cx, cy, s, color=INK, w=56):
        add(f'<rect x="{cx - w / 2}" y="{cy - 13}" width="{w}" height="26" rx="13" fill="#ffffff" stroke="{color}" stroke-width="1.4"/>')
        text(cx, cy + 5, s, 14, 600, color, 'middle', italic=False)

    def quad(cx, cy, s=1.0):
        for dx, dy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
            add(f'<line x1="{cx}" y1="{cy}" x2="{cx + dx * 18 * s}" y2="{cy + dy * 12 * s}" stroke="{LINE}" stroke-width="2"/>')
            add(f'<ellipse cx="{cx + dx * 18 * s}" cy="{cy + dy * 12 * s - 3}" rx="{11 * s}" ry="{3 * s}" fill="#ffffff" stroke="{LINE}" stroke-width="1.4"/>')
        add(f'<rect x="{cx - 9 * s}" y="{cy - 6 * s}" width="{18 * s}" height="{12 * s}" rx="3" fill="{LINE}"/>')

    W, H = 1400, 600
    add(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="{FONT}" role="img" '
        f'aria-label="{esc(t("a_title"))}">')
    add('<defs>'
        f'<marker id="ar" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="{LINE}"/></marker>'
        f'<marker id="ar-sup" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="{SUP}"/></marker>'
        '</defs>')
    add(f'<rect width="{W}" height="{H}" fill="#ffffff"/>')

    # ---------------- (a) ----------------
    add(f'<rect x="10" y="10" width="318" height="580" rx="10" fill="none" stroke="#8a8a8a" stroke-width="1.3"/>')
    add('<rect x="22" y="22" width="24" height="24" fill="#ffffff" stroke="#1a1a1a" stroke-width="1.2"/>')
    text(34, 39, 'a', 15, 600, INK, 'middle')
    text(58, 40, t('a_title'), 15, 700)
    LX, LW, LH = 26, 156, 46
    rows = [('l12', 'l12s', True), ('l3', 'l3s', True), ('l4', 'l4s', False), ('l5', 'l5s', False), ('u', 'us', False)]
    ys = [70, 140, 210, 280, 350]
    for (a, b, off), y in zip(rows, ys):
        if off:
            box(LX, y, LW, LH, t(a), t(b), fill='#fafafa', stroke='#9a9a9a', dash='5 4', tcol=MUTE, size=13.5)
        else:
            box(LX, y, LW, LH, t(a), t(b), fill=BANDS['tea'][0], stroke=BANDS['tea'][1], size=13.5)
    for y in ys[:-1]:
        path(f'M{LX + LW / 2} {y + LH}V{y + 70 - 3}')
    AXX, AW, AH = 216, 98, 30
    arms = [('TrajKD', 222), ('JointKD', 268), ('CtrlKD', 314), ('BC', 373)]
    for name, cy in arms:
        add(f'<rect x="{AXX}" y="{cy - AH / 2}" width="{AW}" height="{AH}" rx="6" fill="{BANDS["stu"][0]}" stroke="{BANDS["stu"][1]}" stroke-width="1.3"/>')
        text(AXX + AW / 2, cy + 5, name, 13.5, 600, INK, 'middle')
    R = LX + LW
    path(f'M{R} 222H{AXX - 2}', SUP, '5 4')
    path(f'M{R} 244H198V262H{AXX - 2}', SUP, '5 4')
    path(f'M{R} 292H198V274H{AXX - 2}', SUP, '5 4')
    path(f'M{R} 314H{AXX - 2}', SUP, '5 4')
    path(f'M{R} 373H{AXX - 2}', SUP, '5 4')
    add(f'<path d="M{AXX + AW + 6} 210H{AXX + AW + 10}V386H{AXX + AW + 6}" fill="none" stroke="{LINE}" stroke-width="1.3"/>')
    path(f'M{AXX + AW + 10} 298H{AXX + AW + 10}', arrow=False)
    box(26, 428, 288, 56, t('same'), t('same2'), fill=BANDS['stu'][0], stroke=BANDS['stu'][1], size=13.5)
    path(f'M{AXX + AW + 10} 386V404H270V424')
    # legend
    ly = 516
    add(f'<line x1="30" y1="{ly}" x2="70" y2="{ly}" stroke="{LINE}" stroke-width="1.5" marker-end="url(#ar)"/>')
    text(80, ly + 4.5, t('lg_flow'), 12)
    add(f'<line x1="30" y1="{ly + 24}" x2="70" y2="{ly + 24}" stroke="{SUP}" stroke-width="1.5" stroke-dasharray="5 4" marker-end="url(#ar-sup)"/>')
    text(80, ly + 28.5, t('lg_sup'), 12)
    add(f'<rect x="30" y="{ly + 40}" width="40" height="16" rx="3" fill="#fafafa" stroke="#9a9a9a" stroke-dasharray="4 3"/>')
    text(80, ly + 52.5, t('lg_off'), 12)

    # ---------------- (b) ----------------
    add(f'<rect x="338" y="10" width="1052" height="580" rx="10" fill="none" stroke="#8a8a8a" stroke-width="1.3"/>')
    add('<rect x="350" y="22" width="24" height="24" fill="#ffffff" stroke="#1a1a1a" stroke-width="1.2"/>')
    text(362, 39, 'b', 15, 600, INK, 'middle')

    # simulation
    band(352, 56, 178, 520, 'sim', t('sim'), t('sim2'))
    box(366, 112, 150, 72, t('priv'), t('priv2'), t('priv3'))
    quad(441, 258, 1.2)
    box(366, 330, 150, 56, t('rgb'), t('rgb2'))
    box(366, 470, 150, 56, t('goal'), t('goal2'))

    # teacher
    band(546, 56, 652, 170, 'tea', t('tea'), t('tea2'))
    box(566, 112, 130, 56, t('map'), t('map2'))
    box(736, 112, 150, 56, t('plan'), t('plan2'))
    box(926, 112, 150, 56, t('ctl'), t('ctl2'))
    path('M516 148H562')
    path('M696 140H732')
    path('M886 140H922')
    TX, UX = 1030, 1128          # τ / τ̂ 列与 U / Û 列
    tag(TX, 200, 'τ', SUP)
    tag(UX, 200, 'U', SUP)
    path(f'M811 168V200H{TX - 30}')
    path(f'M1076 140H{UX}V{200 - 15}')

    # student
    band(546, 246, 652, 330, 'stu', t('stu'), t('stu2'))
    box(566, 330, 116, 56, t('pert'), t('pert2'), fill='#ffffff', stroke=AX, dash='5 4')
    badge(682, 330, 'C')
    text(624, 404, t('pertC'), 11.5, 400, AX, 'middle')
    path('M516 358H562')
    add(f'<path d="M712 318L792 334V382L712 398Z" fill="#ffffff" stroke="{LINE}" stroke-width="1.3"/>')
    text(750, 363, t('cnn'), 14, 600, INK, 'middle')
    badge(792, 318, 'B')
    path('M682 358H708')
    for i, s in enumerate(('bb1', 'bb2', 'bb3')):
        text(750, 420 + 14 * i, t(s), 11, 400, AX, 'middle')
    box(712, 474, 80, 48, t('mlp'))
    path('M516 498H708')
    add(f'<rect x="806" y="336" width="14" height="44" rx="2" fill="#cfe0f5" stroke="{LINE}" stroke-width="1"/>')
    add(f'<rect x="806" y="480" width="14" height="36" rx="2" fill="#cfe0f5" stroke="{LINE}" stroke-width="1"/>')
    path('M792 358H802')
    path('M792 498H802')
    add(f'<circle cx="846" cy="428" r="11" fill="#ffffff" stroke="{LINE}" stroke-width="1.4"/>')
    add(f'<path d="M839 428H853M846 421V435" stroke="{LINE}" stroke-width="1.4"/>')
    path('M820 358H846V414')
    path('M820 498H846V442')
    box(880, 330, 96, 56, t('hp'), t('hp2'), size=13.5)
    box(880, 470, 96, 56, t('hc'), t('hc2'), size=13.5)
    path('M857 428H866V358H876')
    path('M866 428V498H876')
    tag(TX, 358, 'τ')
    add(f'<path d="M{TX - 4} 352L{TX} 348L{TX + 4} 352" fill="none" stroke="{INK}" stroke-width="1.4"/>')
    tag(UX, 498, 'Û')
    path(f'M976 358H{TX - 30}')
    path(f'M976 498H{UX - 30}')
    # 监督（蒸馏）：教师标签 → 学生输出
    path(f'M{TX} 214V{358 - 16}', SUP, '6 4', 1.8)
    path(f'M{UX} 214V{498 - 16}', SUP, '6 4', 1.8)
    text(TX + 8, 282, 'L', 15, 600, SUP, 'start', italic=True)
    text(TX + 17, 286, 'traj', 11, 600, SUP)
    text(UX + 8, 300, 'L', 15, 600, SUP, 'start', italic=True)
    text(UX + 17, 304, 'ctrl', 11, 600, SUP)
    # A 轴：换监督
    add(f'<rect x="992" y="176" width="178" height="356" rx="8" fill="none" stroke="{AX}" stroke-width="1.5" stroke-dasharray="7 5"/>')
    badge(992, 176, 'A')
    text(1081, 552, t('axA'), 11.5, 600, AX, 'middle')

    # deployment
    band(1214, 56, 166, 520, 'dep', t('dep'))
    box(1226, 330, 142, 56, t('wp'), t('wp2'))
    box(1226, 200, 142, 56, t('dctl'), t('dctl2'))
    quad(1297, 122, 1.2)
    text(1297, 158, t('uav'), 12, 400, MUTE, 'middle')
    path(f'M{TX + 28} 358H1222', halo=True)
    path(f'M{UX + 28} 498H1297V390')
    path('M1297 330V260')
    path('M1297 200V166')
    # 闭环：新图像回到输入
    path('M1374 122H1386V586H441V580', '#9a9a9a', '3 4', 1.2)
    lw = len(t('loop')) * (11 if lang == 'zh' else 5.6) + 12
    add(f'<rect x="{900 - lw / 2}" y="578" width="{lw}" height="16" fill="#ffffff"/>')
    text(900, 590, t('loop'), 11, 400, MUTE, 'middle')
    # 轴图例（b 右下不放：A/B/C 在图题解释）
    add('</svg>')
    return '\n'.join(o)


def export(svg_path, out_base):
    chrome = shutil.which('google-chrome') or shutil.which('chromium')
    if not chrome:
        print('no chrome; skip PDF/PNG')
        return
    html = tempfile.NamedTemporaryFile('w', suffix='.html', delete=False)
    html.write('<!DOCTYPE html><html><head><meta charset="utf-8"><style>@page{size:1400px 600px;margin:0}'
               'html,body{margin:0}img{display:block;width:1400px;height:600px}</style></head><body>'
               f'<img src="file://{os.path.abspath(svg_path)}"></body></html>')
    html.close()
    common = [chrome, '--headless=new', '--disable-gpu', '--no-sandbox', '--hide-scrollbars', '--allow-file-access-from-files']
    subprocess.run(common + [f'--print-to-pdf={out_base}.pdf', '--no-pdf-header-footer', f'file://{html.name}'],
                   check=False, capture_output=True, timeout=60)
    subprocess.run(common + ['--window-size=1400,600', '--force-device-scale-factor=2', f'--screenshot={out_base}.png',
                             f'file://{html.name}'], check=False, capture_output=True, timeout=60)
    os.unlink(html.name)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--exp', default='method_overview')
    ap.add_argument('--out-root', default='results/figures')
    ap.add_argument('--no-export', action='store_true')
    a = ap.parse_args()
    out = os.path.join(a.out_root, a.exp)
    os.makedirs(out, exist_ok=True)
    for lang in ('zh', 'en'):
        p = os.path.join(out, f'method_overview_{lang}.svg')
        with open(p, 'w', encoding='utf-8') as f:
            f.write(build(lang))
        print('wrote', p)
        if not a.no_export:
            export(p, p[:-4])
    print('done')


if __name__ == '__main__':
    main()
