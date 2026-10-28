# T8 — Cross-map evaluation: the true generalisation of the v1 students

> Figure: `decay_curve.png` ｜ Data: `../../tables/T8_cross_map/summary.csv`
> Per-model scatter plots: `../T1_cross/` ｜ Leakage checks: `../T4_leak_*/`
> Chinese version: [`README.zh.md`](README.zh.md)

**This figure answers how bad v1 really is once data leakage is removed.**

---

## 1. Why a re-measurement was necessary

On 2026-10-06 the v002 validation split was found to contain **visual leakage**: val's
`ep_test_006` and train's `ep_test_007` flew the same stretch of corridor, so **13.6% of
val frames** — and **32.9% of val turning frames** — have a training neighbour at cosine
similarity ≥0.98.

Joining T1's per-sample predictions with those similarities shows performance is a step
function of similarity:

| Neighbour similarity of val turning frames | Amplitude ratio | Miss rate |
|---|---|---|
| ≥0.98 (≈ the same frame) | 0.767 | 0.0% |
| 0.90–0.95 | 0.362 | 42.9% |
| 0.85–0.90 | 0.361 | 60.0% |

**Every historical val number was inflated by those near-duplicates.**

## 2. Design: a three-tier distribution-shift gradient

Six new test episodes were collected. **No model was retrained**; the existing weights
were evaluated directly.

| Tier | Map | Difference from training | Frames |
|---|---|---|---|
| T-near | `corridor_dynamic_9` | Same corridor + moving pedestrians | 12978 |
| T-mid | `corridor_static` | Same corridor, different static obstacles | 13523 |
| T-far | `floorplan1_dynamic_16` | **A completely different building** (40×20 m, 23 walls) | 9241 |

⚠️ **All test episodes were collected with `use_yaw_control:=false`** — matching the
teacher behaviour used for v002 training. Had the test teacher turned while flying,
failure would have two confounded causes (map changed + teacher changed) and could not
be attributed.

## 3. Panel-by-panel

### (a) Turn amplitude ratio (`|pred| / |label|`; 1.0 = teacher reproduced exactly)

| Model | v002 val (leaky) | T-near | T-mid | **T-far (clean)** |
|---|---|---|---|---|
| BC | 0.452 | 0.219 | 0.282 | **0.198** |
| TrajKD | 0.246 | 0.133 | 0.187 | **0.140** |
| SelfRedWP | 0.267 | 0.111 | 0.133 | **0.273** |

The dotted red line is BC's 0.452 on the leaky val. **Leakage inflated the score 2.3×.**

### (b) Correlation — the genuinely fatal metric

| | T-near | T-mid | T-far |
|---|---|---|---|
| BC Pearson r | 0.053 | 0.064 | **0.073** |
| Regression slope | 0.010 | 0.011 | 0.044 |

**r ≈ 0.05–0.07 means prediction and teacher action are essentially uncorrelated.**
A slope of 0.01 means the output is close to constant.

This is not "turns too little" — it is **not deciding turns from the image at all**.

Note that T-near is the **same corridor**, merely different trajectories, and r is already
down to 0.053, whereas v002's own val gave r = 0.455. **The entire gap comes from those
13.6% near-duplicate frames.**

### (c) Leakage check

| Tier | ≥0.98, all frames | ≥0.98, turning frames | Verdict (threshold 2%) |
|---|---|---|---|
| v002 val (reference) | 13.6% | 32.9% | ❌ Severe leakage |
| T-near | 3.75% | 11.00% | ❌ Residual overlap |
| T-mid | 3.76% | 10.66% | ❌ Residual overlap |
| **T-far** | **0.00%** | **0.00%** | ✅ **No leakage at all** |

**T-far is 0.00% — not "low" but zero**: not one of 7895 query frames finds a training
neighbour at ≥0.98. A different building achieves complete separation.

T-near and T-mid failing the 2% threshold is **expected**: they fly the same corridor by
design, as the "near distribution" tier. Their 3.75% is still ~4× lower than the original
val's 13.6%, because different goal sequences were used rather than repeating v002's
trajectories.

## 4. Two supporting results (not plotted; in `summary.csv` and T1's metrics.json)

### R² is negative across the board — worse than predicting a constant

For BC, comparing the model against "always output the training-set mean":

| Test set | R² for yaw_rate | R² for vx_b |
|---|---|---|
| T-near | −0.119 | −0.050 |
| T-mid | −0.273 | −0.077 |
| T-far | **−0.402** | **−1.241** |

### Sign accuracy must be read against the chance baseline

| | Labels left/right | Majority-class baseline | BC measured | Verdict |
|---|---|---|---|---|
| T-near | 973 / 1673 | 63.2% | 55.4% | ❌ **Below chance** |
| T-mid | 1010 / 2123 | 67.8% | 50.6% | ❌ **Below chance** |
| T-far | 606 / 597 | 50.4% | 60.1% | ✅ Slightly above chance |

On T-near and T-mid the model is **worse than always guessing "right"**. It also predicts
left 64–70% of the time while the labels are 60–68% right — it learned `ep_test_007`'s
turning bias from the training set, independent of the current image.

## 5. Conclusions

1. **The true v1 baseline is "no transferable turning ability"**, not the previously
   assumed "insufficient turning amplitude".
2. **Every number derived from the v002 val needs restating**, including T1's 0.452 and
   decision gate G1's ≥0.20 threshold.
3. **Amplitude ratio must never be reported alone.** SelfRedWP has the highest amplitude
   ratio on T-far (0.273) but the lowest r (0.022) — amplitude alone would invert the
   conclusion. **Always report it together with correlation.**
4. For the cause, see [`../T9_ambiguity/`](../T9_ambiguity/): the image does not contain
   the information needed to decide a turn.

## 6. Caveats

- **No model was retrained.** These are weights trained in 2026-06/07 with the v1
  architecture (**image input only, no goal vector**). The evaluation therefore measures
  the "v1 architecture + v002 data" combination, not either one in isolation.
- `ep_tfar_002` was excluded from T-far after the UAV crashed (z < 0.5 from frame 6591),
  leaving T-far with a single episode. The data is kept on disk per CLAUDE.md §14.
- T-near and T-mid have nearly identical leakage (3.75% vs 3.76%), showing that changing
  the static obstacle layout barely shifts the visual distribution — the corridor's main
  structure dominates. **The gradient is effectively two tiers (near / far)**; the middle
  one did not separate.

## 7. Reproducing

```bash
conda activate dbc241 && cd /home/l/uav_kd_project

# Leakage checks
for lvl in tnear tmid tfar; do
  python kd_uav/eval/t4_neighbor_conflict.py \
      --dataset data/processed/uav_kd_v002 --ref-split train \
      --query-dataset data/processed/testset_$lvl --query-split test \
      --exp T4_leak_$lvl
done

# Cross-map evaluation (3 models × 3 tiers)
for lvl in tnear tmid tfar; do
  for run in runs/bc_v002/20260701_142506 runs/traj_kd/20260702_131051 \
             runs/self_red_wp/20260704_162940; do
    python kd_uav/eval/t1_train_reconstruction.py --run $run --ckpt best \
        --dataset data/processed/testset_$lvl --splits test --exp T1_cross
  done
done
```
