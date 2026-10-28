# A_vs_B_5min.png — Figure Notes (English)

> Chinese counterpart: [`A_vs_B_5min.zh.md`](A_vs_B_5min.zh.md)
> Experiment log: `docs/50_records/50_log.md`, entry 2026-09-22 ｜ Mechanism: `docs/50_records/51_issues.md`, same date

---

## 1. The question this figure answers

**Does the teacher ever turn *while flying*?**

None of the three v1 students learned to turn. After T1 traced the failure to poor
generalization, a follow-up inspection of the CERLAB teacher found that its configuration
`use_yaw_control: false` makes it **stop, rotate in place, then fly straight — it never changes
heading while translating**. This figure is the A/B test that confirms that, and that verifies
whether the parameter override `use_yaw_control:=true` actually fixes it.

---

## 2. Setup

| Item | Value |
|---|---|
| World | `corridor_dynamic_9` (with moving pedestrians) |
| Start | Both runs reset to the origin (0, 0) via `set_model_state`; takeoff height 1.0 m |
| Goal sequence | **Identical** 10 goals, including 4 turnarounds, left/right sweeps balanced |
| Duration | 300 s each |
| Run A | `use_yaw_control:=false` (CERLAB default — the teacher that produced the v002 dataset) |
| Run B | `use_yaw_control:=true` (our parameter override; **CERLAB source untouched**) |
| Logging | `scripts/probe_teacher_yaw.py`, using exactly the same yaw_rate formula as the production collector |

The two runs differ in exactly one ROS parameter; everything else is held fixed.

---

## 3. Panel-by-panel reading

### Top row: yaw_rate vs body speed (scatter)

X axis is body speed, Y axis is yaw rate. **One dot = one instant.**

- **Left (Run A):** every non-zero yaw sample sits **on the speed = 0 vertical line**.
  To the right of the red dashed line (speed = 0.3, the "actually flying" threshold)
  there is a perfectly flat zero line.
  → Whenever the vehicle is moving, its yaw rate is zero.
- **Right (Run B):** turning samples are **spread across the whole 0.3–1.0 m/s range**.
  → The teacher now banks continuously while flying.

The numbers in the panel titles are the point: turning frames among flying frames are
**0** for A and **4134** for B.

### Bottom row: yaw_rate distribution over the flying segment (log histogram)

Restricted to the flying segment (speed > 0.3 and |yaw_rate| ≤ 3).

- **Left (Run A):** a single bar at zero — **1 unique value**. In flight the yaw rate takes
  exactly one value: zero.
- **Right (Run B):** a continuous bell-shaped distribution with **2545 distinct values**.
- The orange band marks the `[0.01, 0.30)` interval. It is empty for A (the signature of a
  discrete, bang-bang teacher); B places 1993 frames inside it — the most direct evidence
  that yaw rate has become a continuous quantity.

---

## 4. Key numbers

Flying-segment criterion (speed > 0.3 m/s and |yaw_rate| ≤ 3 rad/s):

| Metric | A: false | B: true | v002 baseline |
|---|---|---|---|
| Flying frames | 10534 | 13238 | — |
| Unique yaw_rate values | **1** | **2545** | 40 |
| Fraction exactly zero | **100.0%** | 59.3% | 82.3% |
| Frames in `[0.01, 0.30)` | **0** | **1993** | 0 |
| ⭐ **Turning frames while flying** | **0** | **4134 (31.2%)** | 0 |
| Median speed of turning frames | —— | 0.693 | 0.000 |
| Left / right turn balance | —— | 42.2% / 57.8% | val was 0% / 100% |

Counting all frames (hovering and in-place rotation included), Run A does show 3776 turning
frames — but **100.0% of them have speed < 0.05**, i.e. every one is an in-place rotation.

**Stability** (identical goal sequence, therefore comparable):

| | Trajectory generation fails | Collision replans | Optimizer failures |
|---|---|---|---|
| A | 3 | 24 | 6 |
| B | **3** | 23 | 8 |

---

## 5. Conclusions

1. **The teacher never turns while moving under its default configuration.** Turning frames in
   Run A's 10534 flying frames number **exactly zero** — not "close to zero". The students could
   not learn to turn while flying because the teacher never demonstrated that behaviour.
2. **`use_yaw_control:=true` works**, and it requires **no change to the CERLAB source** — only a
   ROS parameter override. Confirmation: the teacher log prints
   `[AutoFlight]: Yaw control use is set to: 1`.
3. **Enabling it does not hurt stability**: A and B fail an almost identical number of times.
   The failures come from this deliberately demanding goal sequence (4 turnarounds), not from
   yaw control.
4. **The turning threshold of 0.15 stays**: under the flying-segment criterion it yields 31.2%
   turning frames, meeting the ≥30% target in `21_data_spec.md` §5.1.
5. **Left/right turns are near-balanced** (42 / 58), a clear improvement over the v002 validation
   split, which was 100% right turns.

⇒ **v2 data collection must run with `use_yaw_control:=true`.** Without it, no amount of
additional data will teach the student to turn while flying.

---

## 6. Caveats when reading the figure

- **The two horizontal lines at the top and bottom edges of B's scatter are a clipping artifact**,
  not real data. yaw_rate is clipped to ±3.2 for plotting, so out-of-range points pile up at the
  edges. Frames with |yaw_rate| > 3 make up 1.63% (220 frames) of B's flying segment and are
  excluded from all statistics.
- **The flying-segment criterion is mandatory.** With continuous yaw enabled, the target heading
  is `atan2(vel_y, vel_x)`. As the UAV slows, noise dominates the velocity direction and produces
  spurious, very large yaw rates:

  | Speed band | Fraction with \|yaw_rate\| > 3 | Max |
  |---|---|---|
  | [0.05, 0.20) | 9.97% | 489 rad/s |
  | [0.20, 0.40) | 2.98% | 28 rad/s |
  | [0.80, 2.00) | 0.43% | 5 rad/s |

  This is not measurement error (the callback interval has a normal 0.006 s median); it is a
  genuine side effect of the parameter. **Production collection must stratify by speed, or clamp
  / low-pass the target heading.**
- **Roughly 3 of the 10 goals were never reached** (trajectory generation failed). Collection
  therefore needs per-episode QC: teacher output during a failed segment does not represent valid
  behaviour and must not be used as a training label.
- This pilot ran in `corridor_dynamic_9` (with pedestrians), whereas v002 used the `_nohuman`
  variant. A and B share a world, so the comparison holds, but the v002 baseline column is not
  strictly same-condition.

---

## 7. Reproducing

```bash
# Terminal 1 — simulator
bash scripts/launch_sim.sh

# Terminal 2 — teacher (run A and B separately; each needs a FRESH ROS master)
roslaunch uav_kd_data_collector teacher_yaw_control.launch use_yaw_control:=false   # A
roslaunch uav_kd_data_collector teacher_yaw_control.launch use_yaw_control:=true    # B

# Terminal 3 — probe + the 10-goal sequence
python3 scripts/probe_teacher_yaw.py --duration 300 --out <output>.csv
```

⚠️ **Each run must start on a fresh ROS master.** After the teacher is killed with pkill, stale
registrations linger in the master and the next node dies silently with
`XmlRpcClient::writeRequest: Connection refused` (this bit us once during the pilot).

Raw data: `results/tables/pilot_yaw_control/probe_5min_A_noyawctrl.csv` (47046 rows) and
`probe_5min_yawctrl.csv` (43130 rows).
