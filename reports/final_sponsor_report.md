# AGROGUARD AI — Final Sponsor Report (UC04: Agricultural Crop Stress & Yield Risk)

## 1. Executive Summary & Readiness Decision
- **Recommended Decision:** **CONTROLLED PILOT RELEASE (Human-in-the-Loop Decision Support Only) — DEFER Autonomous Field Dispatch.**
- **Why:** Across `500,000` raw delivered objects, AGROGUARD AI safely reconciles `463,082` eligible observations, quarantines `5,094` conflicting deliveries, excludes `25,075` out-of-view records, blocks `5,267` adversarial prompt injections, and prioritizes a capacity-compliant **`69,462`-visit field queue (`14.9999% <= 15%`)**. On untouched test plots (`2,940` unseen plots), the ranked queue cuts total UC04 operational cost from `928,320` (Never Visit) and `832,891` (Random 15%) down to **`711,995`** (`26.98%` stress recall). However, because all data and outcomes are simulated and deliberately unclean, external field validation is mandatory before real-world agronomic deployment.

## 2. Four-Phase Architecture
1. **Phase 1 — Data Reconciliation & Preparation (`UC04_Pipeline.ipynb`):** Single-pass ingestion of `500,000` JSON records; conflict quarantine (`5,094`), duplicate removal (`6,749`), metadata gating (`25,075`), sensor cleaning, `8x8` patch feature extraction, strictly past-only historical engineering, prompt-injection blocking (`5,267`), and zero-overlap plot splits (`13,720` train / `2,940` val / `2,940` test).
2. **Phase 2 — Predictive Intelligence (`phase-2.ipynb`):** Benchmarked Logistic Regression, Random Forest, and LightGBM on unseen validation plots. Selected **`LGBM_Tuned_31`** (uncalibrated via 3-fold plot-grouped OOF check) and **`LGBM_Reg_Tuned_31`**.
   - **Stress Classifier:** Val `ROC-AUC 0.6798 / PR-AUC 0.3598 / Brier 0.1617` -> Untouched Test **`ROC-AUC 0.6764 / PR-AUC 0.36 / Brier 0.1642`**.
   - **Yield Regressor:** Val `RMSE 5.5231 / MAE 4.1005 / R2 0.1418` -> Untouched Test **`RMSE 5.5833 / MAE 4.1562 / R2 0.1424`**.
   - **Ablation Proof:** Past-only historical features produced the largest gain (`ROC-AUC 0.6699 -> 0.6787`, `RMSE 5.5697 -> 5.5264`), with canopy patches adding further lift (`RMSE -> 5.5232`) despite `80.5%` missing/malformed patch rate.
3. **Phase 3 — Decision Intelligence (`phase-3.ipynb`):**
   - **Cost Assumptions:** Visit = `1` unit; unnecessary visit = `+4` (`5` total); missed stress = `60` units (`break-even = 5/64 ~ 7.81%`). Predicted yield loss is kept as separate severity context.
   - **15% Capacity Compliance:** Because `96.78%` (`448,163`) of eligible observations exceed `7.81%`, ranking by `expected_savings = 64p - 5` cuts strictly at `floor(0.15 * 463,082) = 69,462` (`P >= 0.3510`).
   - **Validated Uncertainty & Groups:** Stratified 90% conformal yield-loss intervals achieve **`89.81%`** untouched test coverage; `K=3` biological-axis K-Means (`silhouette = 0.3508`) separates 3 condition regimes while isolating `11,711` (`2.53%`) centroid-distance outliers (`cluster_id = -1`).
4. **Phase 4 — Application & Validation (`phase-4.ipynb`, `dashboard/app.py`):** 6-view Streamlit prototype loading cached Parquet/CSV artifacts (`cold load 1.05s`, `warm rerun 237.1ms`), passing all 12 reliability/security tests.

## 3. Mandatory Limitations & Release Recommendation
- **Simulated & Unclean Data Disclosure:** The supplied data is simulated and deliberately unclean; successful testing on this dataset does **not** establish real-world agronomic accuracy, crop disease diagnosis, or causal intervention benefit.
- **Model Limits:** Yield-loss regression (`R2 = 0.1424`) captures expected conditional averages rather than extreme tail spikes (`90%` conformal radii span `+/-1.37%` to `+/-12.11%`).
- **Recommendation:** Deploy only as an internal **human-in-the-loop pilot decision-support tool** with mandatory field-agronomist verification; **defer** autonomous operational dispatch until external multi-season field validation is completed.
