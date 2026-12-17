# AGROGUARD AI — Phase 3 Decision Methodology

## 1. Capacity & Expected-Cost Method
- **Cost Formula:** `expected_savings = 64 * stress_probability - 5` (visit=1, unnecessary visit=+4 [5 total], missed stress=60). `predicted_yield_loss_pct` is retained as separate severity context.
- **Break-Even vs. Capacity Cap:** Although `448,163` (`96.78%`) eligible rows exceed the `7.81%` break-even probability, field capacity is capped at `floor(0.15 * 463,082) = 69,462` (`14.9999%`).
- **Queue Policy:** Rank strictly by `expected_savings` descending (tie-break by `predicted_yield_loss_pct` descending, `record_id` ascending). Uncertain records are never hidden; `HIGH` uncertainty visits receive `CAUTION_FIELD_VISIT_DEGRADED_EVIDENCE`.

## 2. Validated Uncertainty Intervals & Quality Tiers
- **Evidence Tiers:** `LOW` / `MODERATE` / `HIGH` reflect input sensor, patch, history, injection, and OOD completeness.
- **Formal Intervals:** 90% stratified split-conformal yield-loss prediction intervals fitted strictly on `val` (`±1.37%` / `±9.05%` / `±12.11%`) achieve **`89.81%`** empirical coverage on untouched `test` plots. Validation-calibrated 95% Wilson probability bounds cover **`6/10`** test deciles.

## 3. Plot Groups & Outliers
- K-Means (`K=3`) on the 4 standardized biological moisture & canopy axes achieves **`silhouette = 0.3508`** (vs. `0.2025` when diluted by uninformative weather/day dimensions).
- Observations beyond the `97.5th` train centroid distance (`>1.827`) are separately flagged as `OUTLIER_NO_STABLE_GROUP` (`11,711` rows).

## 4. Mandatory Limitations
- All data, images, and 7-day outcomes are simulated. Predictive associations and explanations support monitoring triage only and do **not** establish agronomic causality or intervention benefit.
