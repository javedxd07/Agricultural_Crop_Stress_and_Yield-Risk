# AGROGUARD AI — Phase 2 Model Evaluation Report

- **Selected Stress Classifier:** `LGBM_Tuned_31` (Calibration: `Uncalibrated`)
- **Selected Yield-Loss Regressor:** `LGBM_Reg_Tuned_31`
- **Validation vs Test (Classification):** Val ROC-AUC `0.6798` / PR-AUC `0.3598` / Brier `0.1617` -> Test ROC-AUC `0.6764` / PR-AUC `0.36` / Brier `0.1642`
- **Validation vs Test (Regression):** Val RMSE `5.5231` / MAE `4.1005` / R2 `0.1418` -> Test RMSE `5.5833` / MAE `4.1562` / R2 `0.1424`
- **Limitations:** Trained on simulated, deliberately unclean observations. Historical associations do not establish agronomic causality or intervention benefit.
