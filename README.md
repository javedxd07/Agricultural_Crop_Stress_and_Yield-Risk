# AGROGUARD AI — UC04 Agricultural Crop Stress & Yield Risk

End-to-end 4-phase decision-support system for agricultural crop stress triage under a strict 15% inspection capacity cap.

## Pipeline Structure
1. **`UC04_Pipeline.ipynb` (Phase 1):** 3-stage reconciliation of `500,000` JSON records (`463,082` eligible, `5,094` unresolved conflicts, `25,075` outside view, `6,749` exact duplicates dropped), sensor/patch cleaning, past-only lag features, prompt-injection sanitization (`5,267` blocked), and plot-level splits.
2. **`phase-2.ipynb` (Phase 2):** Plot-grouped modeling (`LGBM_Tuned_31` Test `ROC-AUC 0.6764`, `Brier 0.1642`; `LGBM_Reg_Tuned_31` Test `RMSE 5.5833`), calibration, evidence ablation, and TreeSHAP explainability.
3. **`phase-3.ipynb` (Phase 3):** UC04 expected-cost ranking (`64p - 5`), `69,462`-record 15% field queue, 90% conformal prediction intervals (`89.81%` test coverage), `K=3` biological-axis clusters (`silhouette 0.3508`) + `11,711` outliers, and non-causal explanations.
4. **`phase-4.ipynb` & `dashboard/app.py` (Phase 4):** 6-view cached Streamlit dashboard, integration checks, and 12 reliability/security tests.

## Quickstart (Run the Dashboard)
```bash
pip install -r requirements.txt
streamlit run dashboard/app.py
```

## Mandatory Limitation
All dataset records, synthetic canopy patches, and 7-day outcomes are simulated and deliberately unclean. Passing tests on this dataset does **not** establish real-world agronomic accuracy, validated crop diagnosis, or causal treatment benefit; external field validation is required before operational use.
