# T9 — Action ambiguity: the root cause of the v1 failure

> Figure: `action_ambiguity.png` ｜ Data: `../../tables/T9_ambiguity/`
> Chinese version: [`README.zh.md`](README.zh.md)
> Script: `kd_uav/eval/t9_action_ambiguity.py`

**⭐ This is the key figure of this round. It answers why BC never learned to turn.**

---

> ## ⚠️ Correction, 2026-10-22 — read this before the figures below
>
> The claim in §3 — *"same corridor location, nearly the same image, the teacher turns
> one time and goes straight the next"* — is **wrong as stated**.
> [`../T10_conflict_geometry/`](../T10_conflict_geometry/) re-checked every pair against
> ground-truth pose: at similarity ≥0.95, **97.8% of the pairs are more than 5 m apart**
> (median 16 m, median heading difference 96°); all 42 pairs at ≥0.98 are >5 m apart.
> Those are **perceptual aliasing**, not different decisions at the same place.
>
> **The conclusion stands** (a goal vector is required), but the **evidence changes** to
> T10's same-pose subset: of the 57 genuinely same-pose pairs, **100% still disagree**.
>
> Do not present this page with the phrase "same image, opposite action".

---

## 1. The question

Does the forward-facing image contain enough information to determine the teacher's
turning action?

If not, then `image → yaw_rate` is a **one-to-many mapping**, and the optimal solution
of MSE regression on such a mapping is the conditional mean. In v002, 82% of
`yaw_rate` values are exactly 0 and the non-zero ones are roughly symmetric, so that
conditional mean is ≈ 0. **Turning is then flattened out as a mathematical necessity —
independent of model capacity, dataset size, or training tricks.**

## 2. Method

For every turning frame in the training set (`|yaw_rate| > 0.15`, 1183 in total), find
its visually nearest neighbour **in a different episode** and compare the two
`yaw_rate` values.

**Excluding the same episode is essential**: adjacent frames of one trajectory agree
trivially and prove nothing.

Features come from an **ImageNet backbone (not fine-tuned on this dataset)**. Using the
trained backbone would be circular: that model has memorised the training set and
inflates distances between samples (T7 measured redundancy being underestimated
two-fold for exactly this reason).

## 3. Results

| Similarity threshold | Pairs | Same turn direction | **Neighbour goes STRAIGHT** | \|Δyaw\|/σ |
|---|---|---|---|---|
| ≥0.85 | 684 | 6.6% | 86.1% | 1.81 |
| ≥0.90 | 444 | 5.0% | 89.4% | 1.81 |
| ≥0.95 | 186 | **0.0%** | **100.0%** | 1.81 |
| ≥0.98 | 42 | **0.0%** | **100.0%** | 1.81 |

**Among the 186 pairs above 0.95 similarity, 100% of the neighbours go straight and
0% share the turn direction.**

At the same corridor location, looking at essentially the same picture, the teacher
**turns in one episode and flies straight in another**.

## 4. Panel-by-panel

### (a) Same view, opposite action

X axis: cosine similarity to the most similar frame in a *different* episode.
Y axis: `yaw_rate`.

- **Red**: the turning frames themselves, spread over ±3 rad/s
- **Blue**: their nearest neighbours, almost all pinned to **0**

Red and blue sit at the same x but in completely different places —
**same image, opposite action**.

### (b) The more alike the images, the more contradictory the labels

The red curve (fraction of neighbours that go straight) **rises** with similarity,
reaching 100% at 0.95; the green curve (fraction sharing the turn direction)
**falls** to 0.

The direction is counter-intuitive but correct: higher similarity means the two frames
are closer to the same physical location, and the same location under different goals
is exactly where actions diverge.

### (c) Control: forward speed agrees, yaw does not

| Subset | Quantity compared | Normalised disagreement |
|---|---|---|
| Turning frames | \|Δyaw_rate\| / σ | **1.81** |
| Straight frames | \|Δvx_b\| / σ | 0.54 – 0.98 |

⚠️ **The two groups are sampled separately.** The same pairs cannot be reused: v002's
turning frames are all **in-place rotations** (speed ≈ 0) while their neighbours are in
flight (speed ≈ 0.7), so comparing `|Δvx|` on them would measure the trivial
"stopped vs flying" difference. The control group therefore re-runs the neighbour search
on **straight-and-moving** frames (5539 of them).

Both columns are divided by that dimension's standard deviation on the training set, so
the units are comparable.

**Same model, same data: the quantity the image does determine (forward speed) was
learned; the quantity it does not determine (turning) was not.**

## 5. Conclusion

```
image → turning  is one-to-many  (the goal decides, and the goal is not in the image)
        ↓
the optimal MSE solution is the conditional mean
        ↓
82% of labels are 0 and the rest are symmetric → conditional mean ≈ 0
        ↓
the model outputs ≈ 0 for turning, unless it memorised that specific frame
```

This accounts for every earlier observation:

| Observation | Source | Explanation |
|---|---|---|
| Train amplitude ratio 1.105 | T1 | Specific frames memorised |
| T-near (same corridor) r = 0.053 | T8 | A different trajectory breaks it — **no learnable rule exists** |
| Negative R² | T8 | Memorised noise is worse than a constant |
| Correct at similarity ≥0.98 | T1×T4 | That is retrieval, not inference |

### This turns "goal input" from a design choice into an experimentally proven requirement

| Candidate cause | Verdict |
|---|---|
| Insufficient capacity | ❌ Training MSE reaches 0.0009 |
| Insufficient data | ❌ More equally ambiguous data changes nothing |
| Optimisation did not converge | ❌ It converged well |
| **Incomplete input (no goal vector)** | ✅ **Proven by this figure** |

v002 **never recorded goal points** (none of its 7 episodes has `goal.csv`), which is why
it cannot be salvaged. The collector gained `goal.csv` on 2026-10-06
(see `docs/20_architecture/21_data_spec.md` §3.1).

## 6. Caveats

- **Similarity is computed in ImageNet feature space**, not pixel space. It reflects how
  alike two frames are *to a network*, but MobileNetV2's ImageNet features do not
  perfectly capture geometric location, so the absolute similarity values should not be
  over-read. The conclusion rests on the **trend** (more alike → more contradictory) and
  the **extreme** (100% contradictory above 0.95); both are robust.
- `|Δyaw|/σ = 1.81` is identical across all four thresholds because the median lands
  exactly on the 0.5 quantisation step (the teacher's `desired_angular_velocity = 0.5
  rad/s`; see `51_issues.md`, 2026-09-11).
- This analysis covers **v002 (corridor) only**. Goal ambiguity should be worse on richer
  maps with more junctions, but that has not been measured yet.

## 7. Reproducing

```bash
conda activate dbc241 && cd /home/l/uav_kd_project
python kd_uav/eval/t9_action_ambiguity.py --exp T9_ambiguity
```

Outputs: `action_ambiguity.png`, `../../tables/T9_ambiguity/ambiguity.json`, and
`top_conflict_pairs.csv` (the 40 highest-similarity conflicting pairs, for manual
visual inspection).
