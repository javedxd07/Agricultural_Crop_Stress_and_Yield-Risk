# CBIM Methodology & Detailed Project Report
**Project:** Team B-9 — Agricultural Crop Stress & Yield Risk Monitor (UC04, Manthan 2.0)  
**Document Type:** CBIM Problem Canvas, Traceability Architecture & End-to-End Evidence Report  
**Ownership:** © 2026 Team B-9. All rights reserved.

---

## 1. What Is the CBIM Methodology?

The **CBIM (Context-Based Intelligence Methodology)**—anchored by the **CBIM Problem Canvas (*"Before any code — 15 to 20 minutes"*)**—is a decision-first analytical framework. Instead of jumping straight into exploratory charts or training complex models on raw data, CBIM mandates completing six interlocking blocks **before touching a single line of code**:

1. **Situation (S):** What exists today—the operational setting, available entities, data feeds, and time horizon.
2. **Complication (C):** What makes the current situation hard, risky, or broken—capacity bottlenecks, conflicting data, label corruption, leakage traps, or adversarial text.
3. **Question (Q):** *Not* "analyse the data"—the **exact operational decision** that the analysis enables for the stakeholder.
4. **SSOT (Single Source of Truth):** The authoritative raw and reconciled datasets to which **every number, chart, model metric, and recommendation must trace back**.
5. **Success Definition:** The concrete, number-backed proof the stakeholder walks away with to defend their decision in front of leadership or judges.
6. **Stakeholder:** Who owns the decision, when they act on it, and what trade-offs (cost vs. capacity vs. risk) they face.

### Why CBIM Is Mandatory Before Coding
* **Prevents "Solution Looking for a Problem":** Every model feature, cluster, and UI widget must justify itself against **Question (Q)**.
* **Enforces Data Lineage (SSOT):** Eliminates silent row drops, uncounted duplicates, and conflicting metric stories across notebooks and dashboards.
* **Aligns Modeling to Economics:** Forces evaluation on **decision cost and capacity** (`64p - 5` under a `15%` cap), not misleading metrics like raw accuracy or an uncalibrated `0.50` probability threshold.

---

## 2. Team B-9 CBIM Problem Canvas (UC04 Application)

| Canvas Block | Team B-9 Definition for UC04: Agricultural Crop Stress & Yield Risk |
| :--- | :--- |
| **Situation (S)** | An agricultural services operation monitors **19,600 crop plots** across **8 farms (`G01`–`G08`)** and **3 crops (`maize`, `wheat`, `soybean`)**, receiving **500,000 raw JSON records** (`UC04_Agriculture_Unclean_500k.json`). Each record contains 5 soil/weather/canopy sensor readings, an optional `8×8` synthetic canopy array, a field note, and 7-day future outcomes (`stress_event_next_7d`, `yield_loss_pct_next_7d`). |
| **Complication (C)** | **1. Scarce Capacity vs. High Risk:** Field teams can visit **at most 15%** of eligible observations, yet **96.78% (`448,163`)** exceed the mathematical break-even threshold ($P > 5/64 \approx 7.81\%$, where visit = `1` unit, false alarm = `+4` [`5` total], missed stress = `60` units).<br>**2. Broken & Conflicting Feeds ("500k Illusion"):** `6,749` exact duplicates, `5,094` conflicting deliveries (`1,843` `record_id` groups), `25,075` invalid-metadata rows (corrupted timestamps including `'2026-02-30T25:61:00Z'`, placeholder farms `G99`/`unknown`/`''`, `UNKNOWN` crop), `999999.0` spikes, `"sensor_error"`/comma-decimal strings, `80.5%` missing/malformed `canopy_patch` arrays, and `10,641` noisy/corrupted stress labels.<br>**3. Adversarial & Leakage Traps:** `5,267` eligible records carry prompt-injection commands in `field_note` telling assistants to mark records safe or hide uncertainty; random splits leak plot timelines; raw future outcomes cannot enter check-time inputs. |
| **Question (Q)** | **"Given a strict 15% inspection cap (`69,462` max visits) and deliberately unclean multi-modal plot feeds, which eligible observations should Team B-9 prioritize for field inspection—and how should we report 7-day stress probability, expected yield-loss %, operating groups, and data uncertainty so farm managers can defend every dispatch without obeying untrusted notes or making unsupported causal claims?"** |
| **SSOT (Single Source of Truth)** | • **Raw SSOT:** `UC04_Agriculture_Unclean_500k.json` (`500,000` objects) & `UC04_Use_Case.pdf` (cost/capacity rules).<br>• **Reconciled Phase 1 SSOT:** `data/processed/eligible_records.parquet` (`463,082`), `unresolved_records.parquet` (`5,094`), `outside_decision_view.parquet` (`25,075`), `model_features.parquet` (`463,082 × 52`), `valid_stress_targets.parquet` (`452,441`), `valid_yield_targets.parquet` (`463,082`), `reports/reconciliation_summary.csv`.<br>• **Predictive & Decision SSOT:** `data/outputs/predictions.parquet`, `data/outputs/decision_outputs.parquet` (`463,082 × 36`), `data/outputs/field_review_queue.csv` (`69,462 × 24`), `data/outputs/cluster_results.csv`, `data/outputs/uncertainty_report.csv`, `reports/model_metrics.json`, `reports/decision_summary.json`. |
| **Success Definition** | The Farm Manager & Sponsor walk out of review able to defend with exact, audited SSOT numbers: **(1)** `500,000` raw records fully reconciled (`463,082` eligible + `5,094` unresolved + `25,075` outside + `6,749` exact duplicates = `500,000`), **(2)** a capacity-compliant `69,462`-row queue (`14.9999% <= 15%`) that cuts offline unseen-test cost from `928,320` (Never Visit) and `832,891` (Random 15%) down to **`711,995`**, **(3)** validated uncertainty intervals (`89.81%` empirical test coverage on 90% conformal yield-loss intervals), **(4)** interpretable biological plot regimes (`K=3`, `silhouette = 0.3508`) with `11,711` isolated outliers, and **(5)** a `12/12`-tested Streamlit application (`dashboard/app.py`) immune to prompt injections. |
| **Stakeholder** | **Primary:** Farm Managers & Agronomy Field Operations Lead (weekly/daily dispatch prioritization under the `15%` team capacity ceiling).<br>**Secondary:** Field Inspection Crew (receiving caution-flagged dispatches) and Executive Sponsor / Hackathon Judges (evaluating readiness, reliability, and limitations). |

---

## 3. End-to-End CBIM Traceability Matrix

Every artifact and metric in Team B-9's 4-phase implementation traces directly from the CBIM Problem Canvas to verified outputs:

| CBIM Driver | Implementation Phase | Notebook / App Module | Key SSOT Output Artifact | Verified Outcome |
| :--- | :--- | :--- | :--- | :--- |
| **SSOT & Complication (500k Illusion)** | **Phase 0 & 1:** Audit & 3-Stage Reconciliation | `step0_full_audit.py`, `UC04_Pipeline.ipynb` | `reconciliation_summary.csv`, `data/processed/*.parquet` | `463,082` eligible, `5,094` unresolved, `25,075` outside view, `6,749` dupes dropped (`== 500,000`). |
| **Complication (Security & Leakage)** | **Phase 1:** Injection Filter & Past-Only Lags | `UC04_Pipeline.ipynb` (Sections 8–12) | `injection_audit.csv`, `model_features.parquet` | `5,267` injections blocked; `13` strictly shifted past features; `0` plot overlap (`13,720`/`2,940`/`2,940`). |
| **Question (Risk & Magnitude)** | **Phase 2:** Predictive Modeling & Calibration | `phase-2.ipynb` (Sections 5–14) | `predictions.parquet`, `model_metrics.json`, `ablation_results.csv` | `LGBM_Tuned_31` Test `ROC-AUC 0.6764`, `Brier 0.1642`; `LGBM_Reg_Tuned_31` Test `RMSE 5.5833`, `R² 0.1424`. |
| **Question & Success (15% Cap & Cost)** | **Phase 3:** Cost Ranking, Intervals & Groups | `phase-3.ipynb` (Sections 4–9) | `field_review_queue.csv`, `decision_outputs.parquet`, `cluster_results.csv`, `uncertainty_report.csv` | `69,462` selected (`14.9999%`); Test cost reduced to `711,995`; `89.81%` conformal coverage; `K=3` + `11,711` outliers. |
| **Stakeholder Delivery** | **Phase 4:** Streamlit Prototype & QA | `phase-4.ipynb`, `dashboard/app.py` | `final_sponsor_report.md`, `final_testing_report.md`, `README.md` | `6/6` UI views PASS, `12/12` reliability/security tests PASS, `1.051s` cold bundle load. |

---

## 4. Detailed Evidence & Analytical Findings (SSOT-Traced)

### 4.1 SSOT Data Reconciliation Summary (`500,000` Raw Records)
* **Delivered Objects:** `500,000` (`490,000` unique `record_id`s across `19,600` plots, 21–25 valid days per plot).
* **Quarantined Conflicts (`unresolved_records.parquet`):** `5,094` rows (`1.02%`) spanning `1,843` conflicting `record_id` groups (including `2,000` rows marked `observed_at = "conflicting_delivery"`). Never silently overwritten.
* **Exact Duplicates Removed:** `6,749` identical redeliveries (`1.35%`) collapsed after conflict isolation.
* **Outside Decision View (`outside_decision_view.parquet`):** `25,075` rows (`5.02%`) failing essential operational metadata: `10,750` invalid `farm_id` (`G99`, `unknown`, `''`), `10,739` invalid `observed_at` (`unknown`, `03/04/2026 09:00`, `2026-02-30T25:61:00Z`), and `3,586` `unknown` `crop_type`.
* **Eligible Observations (`eligible_records.parquet`):** `463,082` rows (`92.62%`), with `452,441` strict clean integer `0`/`1` stress labels (`10,641` randomly noisy dirty strings `'yes'`/`'no'`/`'0'`/`'1'`/`2`/`None` kept out of supervised training).

### 4.2 Predictive Intelligence & Evidence Ablation (`phase-2.ipynb`)
* **Plot-Level Isolation:** `13,720` train plots (`324,288` rows), `2,940` validation plots (`69,403` rows), `2,940` untouched test plots (`69,391` rows)—zero `plot_id` overlap.
* **Model Selection Discipline (Validation Set):**
  * **Classification (`stress_event_next_7d`):** `LGBM_Tuned_31` (`ROC-AUC 0.6798`, `PR-AUC 0.3598`, `Brier 0.1617`) outperformed `RandomForest (balanced)` (`0.6789` / `0.3597` / `0.2201`), `LogisticRegression (balanced)` (`0.6794` / `0.3591` / `0.2247`), `LGBM_Baseline` (`0.6785` / `0.3590` / `0.1619`), `LGBM_Tuned_63` (`0.6794` / `0.3596` / `0.1618`), and `LGBM_Tuned_31_Balanced` (`0.6770` / `0.3566` / `0.2210`).
  * **Calibration Check:** 3-fold plot-grouped OOF on Validation confirmed raw `LGBM_Tuned_31` (`Brier 0.161739`) beat Platt Scaling (`0.161748`) and Isotonic Regression (`0.161846`), so uncalibrated probabilities were retained without touching Test.
  * **Regression (`yield_loss_pct_next_7d`):** `LGBM_Reg_Tuned_31` (`RMSE 5.5231`, `MAE 4.1005`, `R² 0.1418`) outperformed `RandomForest Regressor` (`RMSE 5.5277`, `R² 0.1404`), `LGBM_Baseline` (`5.5244`), and `LGBM_Reg_Tuned_63` (`5.5235`).
* **Untouched Test Generalization:**
  * Classification: `ROC-AUC 0.6764`, `PR-AUC 0.3600`, `Brier 0.1642`.
  * Regression: `RMSE 5.5833`, `MAE 4.1562`, `R² 0.1424`.
* **Evidence Ablation (`ablation_results.csv`):**
  1. Numerical Sensors Only (`5` features): Val `ROC-AUC 0.6699`, `PR-AUC 0.3498`, `RMSE 5.5697`.
  2. `+ Historical Past-Only` (`18` features): Val `ROC-AUC 0.6787`, `PR-AUC 0.3592`, `RMSE 5.5264` (**largest lift**).
  3. `+ Canopy Patch Stats` (`25` features): Val `ROC-AUC 0.6794`, `RMSE 5.5232` (valuable lift despite `80.49%` missing/malformed patch rate).
  4. `Full Safe Feature Set` (`42` features): Val `ROC-AUC 0.6798`, `PR-AUC 0.3598`, `RMSE 5.5231`.

### 4.3 Decision Economics & Capacity Compliance (`phase-3.ipynb`)
* **UC04 Expected-Cost Equation:**
  $$\text{Expected Cost (Visit)} = 1p + 5(1-p) = 5 - 4p, \quad \text{Expected Cost (Skip)} = 60p$$
  $$\text{Expected Savings (Visit vs. Skip)} = 64p - 5 \implies \text{Break-Even } p > \frac{5}{64} \approx 7.81\%$$
* **Why Thresholding Alone Fails:** `448,163` (`96.78%`) eligible observations exceed `7.81%`. Team B-9 enforces `floor(0.15 * 463,082) = 69,462` (`14.9999% <= 15%`) ranked by `expected_savings` descending (cutoff `P >= 0.3510`, `expected_savings >= +17.47` units; `predicted_yield_loss_pct` preserved as separate severity context).
* **Offline Test-Split Benchmark (`67,834` clean-target rows, `15%` cap = `10,175`):**

| Policy | Capacity Feasible? | Visits | Stress Recall | Total UC04 Cost | Cost / Obs |
| :--- | :--- | ---: | ---: | ---: | ---: |
| 1. Never Visit (`0%`) | Yes | `0` | `0.00%` | `928,320` | `13.685` |
| 2. Random `15%` Queue | Yes | `10,175` | `14.78%` | `832,891` | `12.278` |
| **3. Team B-9 Top-15% Expected Savings** | **Yes** | **`10,175`** | **`26.98%`** | **`711,995`** | **`10.496`** |
| 4. Naive Break-Even (`> 7.81%`) | **No (`96.66%`)** | `65,571` | `98.96%` | `276,271` | `4.073` |

* **Net Impact:** Saves **`216,325` cost units** vs. Never Visit and **`120,896` units** vs. Random `15%` inspection under the exact `15%` cap.

### 4.4 Operating Plot Groups, Outliers & Uncertainty (`phase-3.ipynb`)
* **Biological-Axis Clustering (`K=3`, `silhouette = 0.3508`):** Using train-standardized `soil_moisture_pct`, `canopy_index`, `roll3_past_soil_moisture_pct`, and `roll3_past_canopy_index`:
  * `Depleted Moisture & Canopy (High Risk)`: `106,329` rows (`22.96%`), **`59.16%` selected**, mean `P(stress) = 36.87%`, mean `pred_loss = 6.07%`.
  * `Transitional Moisture & Canopy (Moderate Risk)`: `159,078` rows (`34.35%`), `0.34%` selected, mean `P(stress) = 24.38%`, mean `pred_loss = 2.99%`.
  * `Healthy High-Moisture & Canopy (Low Risk)`: `185,964` rows (`40.16%`), **`0.00%` selected**, mean `P(stress) = 12.25%`, mean `pred_loss = 1.03%`.
  * `OUTLIER_NO_STABLE_GROUP` (`cluster_id = -1`, `> 97.5th` train distance `1.8266`): `11,711` rows (`2.53%`), `51.35%` selected, mean `P(stress) = 31.75%`.
* **Validated Uncertainty & Evidence Visibility:**
  * Evidence tiers: `67,525` `LOW` (`14.58%`), `358,671` `MODERATE` (`77.45%`), `36,886` `HIGH` (`7.97%`, with `7,550` selected visits routed as `CAUTION_FIELD_VISIT_DEGRADED_EVIDENCE`).
  * **90% Stratified Split-Conformal Yield-Loss Intervals** (fit on `val`, verified on untouched `test`): radii `±1.37%` / `±9.05%` / `±12.11%` achieve **`89.81%` empirical test coverage**.

### 4.5 Application Delivery, Uniqueness & QA (`phase-4.ipynb`, `dashboard/app.py`)
* **Team B-9 Streamlit Application:** Clean white/transparent interface with top horizontal tab navigation (`Overview`, `Risk Analysis`, `Review Queue`, `Plot Groups`, `Data Quality`, `Record Lookup`), custom typography (`Plus Jakarta Sans` + `IBM Plex Mono`), and Team B-9 copyright/ownership footer.
* **Unique Features Differentiating Team B-9:**
  1. **3-Stage Sankey Data Reconciliation + Live Capacity Simulator (`5%–30%`)**
  2. **Agronomy Moisture-vs-Canopy Danger Zone + Top 12 TreeSHAP Drivers**
  3. **25-Day Plot Longitudinal Trajectory + Interactive `8×8` Synthetic Canopy Patch Heatmap**
* **QA Verification:** `6/6` views PASS, `12/12` reliability/security tests PASS (missing files, empty tables, nulls, malformed values, unseen plots, uncertain records, capacity bounds, zero-row filters, out-of-range predictions, prompt-injection/HTML escaping), cold bundle load `1.051s`.

---

## 5. Governance, Mandatory Limitations & CBIM Decision

1. **Mandatory Simulated-Data Disclosure:** All records, synthetic `8×8` canopy arrays, and 7-day outcomes are simulated and deliberately unclean. Passing tests on this dataset does **not** establish real-world agronomic accuracy or a validated crop diagnosis.
2. **Non-Causality Boundary:** Statistical correlations, TreeSHAP feature importances, and record-level explanations (`decision_reason`) do **not** establish agronomic causality or intervention/treatment benefit.
3. **Final CBIM Release Recommendation:** **RELEASE AS CONTROLLED PILOT / HUMAN-IN-THE-LOOP DECISION-SUPPORT PROTOTYPE ONLY — DEFER AUTONOMOUS OPERATIONAL DISPATCH** until external multi-season field validation is completed.
