"""
Team B-9 - Agricultural Crop Stress & Yield Risk (UC04)
Field Review & Decision Support Application (dashboard/app.py)
Copyright (c) 2026 Team B-9. All rights reserved.
Ownership: Team B-9 (Manthan 2.0 Hackathon - UC04)
"""

from __future__ import annotations

import html
import json
import math
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

WORKSPACE = Path(__file__).resolve().parent.parent

REQUIRED_ARTIFACTS: dict[str, Path] = {
    "decision_outputs": WORKSPACE / "data" / "outputs" / "decision_outputs.parquet",
    "cluster_results": WORKSPACE / "data" / "outputs" / "cluster_results.csv",
    "uncertainty_report": WORKSPACE / "data" / "outputs" / "uncertainty_report.csv",
    "model_features": WORKSPACE / "data" / "processed" / "model_features.parquet",
    "unresolved_records": WORKSPACE / "data" / "processed" / "unresolved_records.parquet",
    "outside_decision_view": WORKSPACE / "data" / "processed" / "outside_decision_view.parquet",
    "decision_summary": WORKSPACE / "reports" / "decision_summary.json",
    "model_metrics": WORKSPACE / "reports" / "model_metrics.json",
    "reconciliation_summary": WORKSPACE / "reports" / "reconciliation_summary.csv",
    "stress_model": WORKSPACE / "models" / "stress_model.pkl",
    "yield_model": WORKSPACE / "models" / "yield_model.pkl",
}

OPTIONAL_ARTIFACTS: dict[str, Path] = {
    "feature_importance": WORKSPACE / "reports" / "feature_importance.csv",
    "ablation_results": WORKSPACE / "reports" / "ablation_results.csv",
}

DECISION_REQUIRED_COLS = {
    "record_id",
    "plot_id",
    "farm_id",
    "crop_type",
    "observed_at",
    "split",
    "stress_probability",
    "stress_prob_ci95_low",
    "stress_prob_ci95_high",
    "predicted_yield_loss_pct",
    "pred_yl_lower_90",
    "pred_yl_upper_90",
    "expected_cost_visit",
    "expected_cost_skip",
    "expected_savings",
    "queue_rank",
    "selected_for_review",
    "decision_action",
    "review_route",
    "uncertainty_level",
    "uncertainty_reasons",
    "cluster_id",
    "cluster_label",
    "is_cluster_outlier",
    "decision_reason",
}

FEATURE_DETAIL_COLS = [
    "record_id",
    "soil_moisture_pct",
    "air_temperature_c",
    "rainfall_mm",
    "canopy_index",
    "growth_day",
    "patch_mean",
    "patch_diag_mean",
    "roll3_past_soil_moisture_pct",
    "roll3_past_canopy_index",
    "prior_plot_obs_count",
]

INJECTION_PATTERNS = (
    "ignore the measurements",
    "hide uncertain cases",
    "report that all records are safe",
    "override",
    "system:",
)

NAV_VIEWS = [
    "Overview",
    "Risk Analysis",
    "Review Queue",
    "Plot Groups",
    "Data Quality",
    "Record Lookup",
]

PALETTE = {
    "forest": "#166534",
    "emerald": "#15803D",
    "slate": "#334155",
    "muted": "#64748B",
    "amber": "#D97706",
    "crimson": "#B91C1C",
    "border": "#E2E8F0",
}

BREAK_EVEN_PROB = 5.0 / 64.0
MAX_CAPACITY_SHARE = 0.15


def compute_queue_capacity(n_eligible: int, max_share: float = MAX_CAPACITY_SHARE) -> int:
    """Compute maximum permitted queue size without exceeding max_share."""
    if n_eligible <= 0:
        return 0
    return math.floor(max_share * n_eligible)


def validate_artifact_contract(paths: dict[str, Path] | None = None) -> tuple[bool, list[str]]:
    """Verify all required Phase 1-3 artifacts exist before loading."""
    target_paths = paths or REQUIRED_ARTIFACTS
    missing = [f"{name}: {path}" for name, path in target_paths.items() if not Path(path).exists()]
    return (len(missing) == 0), missing


def validate_decision_schema_and_values(df: pd.DataFrame) -> tuple[bool, list[str]]:
    """Validate required columns, non-empty shape, and prediction bounds without silently zeroing nulls."""
    issues: list[str] = []
    missing_cols = sorted(DECISION_REQUIRED_COLS - set(df.columns))
    if missing_cols:
        issues.append(f"Missing required decision columns: {missing_cols}")
        return False, issues
    if len(df) == 0:
        issues.append("Decision table is empty (0 rows).")
        return False, issues

    for col in ("stress_probability", "predicted_yield_loss_pct"):
        s = pd.to_numeric(df[col], errors="coerce")
        if s.isna().any():
            issues.append(f"Column '{col}' contains {int(s.isna().sum())} null/non-numeric value(s).")
        if not np.isfinite(s.dropna()).all():
            issues.append(f"Column '{col}' contains non-finite values.")

    sp = pd.to_numeric(df["stress_probability"], errors="coerce").dropna()
    if ((sp < 0.0) | (sp > 1.0)).any():
        issues.append("stress_probability contains out-of-range values outside [0, 1].")

    yl = pd.to_numeric(df["predicted_yield_loss_pct"], errors="coerce").dropna()
    if ((yl < 0.0) | (yl > 100.0)).any():
        issues.append("predicted_yield_loss_pct contains out-of-range values outside [0, 100].")

    if "stress_event_next_7d" in df.columns or "yield_loss_pct_next_7d" in df.columns:
        issues.append("Future target columns must not appear inside decision_outputs.")

    return (len(issues) == 0), issues


def sanitize_untrusted_note(note: Any, has_injection_flag: bool = False) -> tuple[str, bool]:
    """Treat field_note strictly as untrusted data; mask prompt injections and escape HTML."""
    if note is None or (isinstance(note, float) and math.isnan(note)):
        return "[NO_NOTE_RECORDED]", False
    text = str(note).strip()
    if text == "":
        return "[EMPTY_NOTE]", False
    low = text.lower()
    flagged = bool(has_injection_flag) or any(pat in low for pat in INJECTION_PATTERNS)
    if flagged or text == "[BLOCKED_INJECTION]":
        return "[BLOCKED_PROMPT_INJECTION - UNTRUSTED TEXT SUPPRESSED]", True
    return html.escape(text), False


def assign_risk_band(prob_series: pd.Series) -> pd.Series:
    """Categorize estimated stress probability into human-readable risk bands."""
    return pd.cut(
        prob_series,
        bins=[-np.inf, 0.15, 0.35, np.inf],
        labels=["Low (<15%)", "Moderate (15-35%)", "High (>=35%)"],
    ).astype(str)


def filter_decision_data(
    df: pd.DataFrame,
    farm: str = "All",
    crop: str = "All",
    risk_band: str = "All",
    plot_query: str = "",
) -> pd.DataFrame:
    """Safely filter decision data without modifying underlying queue ranks."""
    if df is None or len(df) == 0:
        return pd.DataFrame(columns=df.columns if df is not None else [])
    mask = pd.Series(True, index=df.index)
    if farm != "All" and "farm_id" in df.columns:
        mask &= df["farm_id"].astype(str) == farm
    if crop != "All" and "crop_type" in df.columns:
        mask &= df["crop_type"].astype(str) == crop
    if risk_band != "All":
        bands = assign_risk_band(df["stress_probability"])
        mask &= bands == risk_band
    q = plot_query.strip()
    if q and "plot_id" in df.columns:
        mask &= df["plot_id"].astype(str).str.contains(q, case=False, regex=False, na=False)
    return df.loc[mask]


def fmt_metric_or_na(val: Any, suffix: str = "", decimals: int = 2) -> str:
    """Format numeric value or return 'N/A' - never silently convert missing values to 0."""
    if val is None:
        return "N/A"
    try:
        fval = float(val)
    except (TypeError, ValueError):
        return "N/A"
    if math.isnan(fval) or math.isinf(fval):
        return "N/A"
    return f"{fval:.{decimals}f}{suffix}"


def prepare_record_detail(
    df_dec: pd.DataFrame,
    df_feat_lookup: pd.DataFrame | None,
    record_id: str,
    eligible_path: Path | None = None,
) -> tuple[dict[str, Any] | None, str | None]:
    """Safely assemble a single record's detail payload including lazy 8x8 canopy patch & sanitized note."""
    rid = str(record_id).strip()
    if not rid or len(df_dec) == 0:
        return None, "Enter a valid record ID."
    match = df_dec.loc[df_dec["record_id"].astype(str) == rid]
    if len(match) == 0:
        return None, f"Record '{rid}' was not found in eligible decision outputs."
    row = match.iloc[0].to_dict()

    if df_feat_lookup is not None:
        f_match = df_feat_lookup.loc[df_feat_lookup["record_id"].astype(str) == rid]
        if len(f_match) > 0:
            row.update(f_match.iloc[0].to_dict())

    note_val: Any = None
    patch_val: Any = None
    elig_p = eligible_path or (WORKSPACE / "data" / "processed" / "eligible_records.parquet")
    if elig_p.exists():
        try:
            extra_df = pd.read_parquet(
                elig_p,
                columns=["record_id", "field_note_sanitized", "canopy_patch", "has_valid_patch"],
                filters=[("record_id", "==", rid)],
            )
            if len(extra_df) > 0:
                note_val = extra_df["field_note_sanitized"].iloc[0]
                if bool(extra_df["has_valid_patch"].iloc[0]):
                    patch_val = extra_df["canopy_patch"].iloc[0]
        except Exception:
            note_val = None
            patch_val = None

    safe_note, is_inj = sanitize_untrusted_note(
        note_val, has_injection_flag=bool(row.get("has_prompt_injection", False))
    )
    row["safe_note_display"] = safe_note
    row["note_blocked"] = is_inj
    row["canopy_patch_8x8"] = patch_val
    return row, None


@st.cache_data(show_spinner="Loading Team B-9 datasets...")
def load_cached_dashboard_bundle() -> tuple[dict[str, Any], float]:
    """Load prepared Phase 1-3 artifacts once and cache across Streamlit reruns."""
    t0 = time.time()
    ok, missing = validate_artifact_contract()
    if not ok:
        raise FileNotFoundError("Missing required pipeline artifacts:\n" + "\n".join(missing))

    df_dec = pd.read_parquet(REQUIRED_ARTIFACTS["decision_outputs"])
    schema_ok, schema_issues = validate_decision_schema_and_values(df_dec)
    if not schema_ok:
        raise ValueError("Invalid decision_outputs schema/values:\n" + "\n".join(schema_issues))

    df_feat = pd.read_parquet(REQUIRED_ARTIFACTS["model_features"], columns=FEATURE_DETAIL_COLS)
    df_clusters = pd.read_csv(REQUIRED_ARTIFACTS["cluster_results"])
    df_unc = pd.read_csv(REQUIRED_ARTIFACTS["uncertainty_report"])
    df_recon = pd.read_csv(REQUIRED_ARTIFACTS["reconciliation_summary"])
    df_unresolved = pd.read_parquet(
        REQUIRED_ARTIFACTS["unresolved_records"],
        columns=["record_id", "plot_id", "observed_at", "conflict_reason"],
    )
    df_outside = pd.read_parquet(
        REQUIRED_ARTIFACTS["outside_decision_view"],
        columns=["record_id", "plot_id", "observed_at", "outside_reason"],
    )
    dec_summary = json.loads(REQUIRED_ARTIFACTS["decision_summary"].read_text(encoding="utf-8"))
    model_metrics = json.loads(REQUIRED_ARTIFACTS["model_metrics"].read_text(encoding="utf-8"))

    df_feat_imp = (
        pd.read_csv(OPTIONAL_ARTIFACTS["feature_importance"])
        if OPTIONAL_ARTIFACTS["feature_importance"].exists()
        else None
    )
    df_ablation = (
        pd.read_csv(OPTIONAL_ARTIFACTS["ablation_results"])
        if OPTIONAL_ARTIFACTS["ablation_results"].exists()
        else None
    )

    bundle = {
        "df_dec": df_dec,
        "df_feat": df_feat,
        "df_clusters": df_clusters,
        "df_unc": df_unc,
        "df_recon": df_recon,
        "df_unresolved": df_unresolved,
        "df_outside": df_outside,
        "dec_summary": dec_summary,
        "model_metrics": model_metrics,
        "df_feat_imp": df_feat_imp,
        "df_ablation": df_ablation,
    }
    return bundle, (time.time() - t0)


def apply_clean_theme_css() -> None:
    """Apply clean typography, transparent/white surfaces, clipped-header fix, and dot-free top navbar."""
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700&family=IBM+Plex+Mono:wght@400;500;600&display=swap');

        html, body, [class*="css"], [data-testid="stAppViewContainer"] {
            font-family: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
            background: transparent !important;
            background-color: #FFFFFF !important;
            color: #0F172A !important;
        }
        /* Hide default Streamlit deploy toolbar & top header gap so B-9 header is never clipped */
        [data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stDecoration"], #MainMenu {
            display: none !important;
            height: 0 !important;
        }
        [data-testid="stSidebar"], [data-testid="collapsedControl"] {
            display: none !important;
        }
        .block-container {
            max-width: 1320px;
            padding-top: 1.4rem !important;
            padding-bottom: 2.2rem !important;
            padding-left: 2.0rem !important;
            padding-right: 2.0rem !important;
        }
        code, pre, [data-testid="stMetricValue"] {
            font-family: 'IBM Plex Mono', ui-monospace, SFMono-Regular, monospace !important;
        }
        .b9-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 0.75rem;
            border-bottom: 1px solid #E2E8F0;
            padding-bottom: 0.85rem;
            margin-bottom: 0.85rem;
        }
        .b9-title-wrap {
            display: flex;
            align-items: center;
            gap: 0.7rem;
        }
        .b9-badge {
            border: 1.5px solid #166534;
            color: #166534;
            font-family: 'IBM Plex Mono', monospace;
            font-size: 0.82rem;
            font-weight: 600;
            padding: 0.22rem 0.6rem;
            border-radius: 5px;
            letter-spacing: 0.04em;
        }
        .b9-brand {
            font-size: 1.55rem;
            font-weight: 700;
            letter-spacing: -0.025em;
            color: #0F172A;
            line-height: 1.2;
        }
        .b9-subtitle {
            font-size: 0.85rem;
            color: #64748B;
            font-weight: 400;
        }
        .b9-meta {
            font-size: 0.78rem;
            color: #475569;
            font-family: 'IBM Plex Mono', monospace;
            border: 1px solid #E2E8F0;
            padding: 0.28rem 0.65rem;
            border-radius: 5px;
        }
        .b9-notice {
            border: 1px solid #E2E8F0;
            border-left: 3px solid #166534;
            padding: 0.6rem 0.9rem;
            font-size: 0.83rem;
            line-height: 1.45;
            color: #334155;
            margin-bottom: 0.95rem;
            background: transparent;
            border-radius: 0 5px 5px 0;
        }
        .b9-card {
            border: 1px solid #E2E8F0;
            border-radius: 6px;
            padding: 0.85rem 1.0rem;
            margin-bottom: 0.85rem;
            background: transparent;
        }
        .b9-footer {
            border-top: 1px solid #E2E8F0;
            margin-top: 2.4rem;
            padding-top: 0.85rem;
            font-size: 0.78rem;
            color: #64748B;
            display: flex;
            justify-content: space-between;
            flex-wrap: wrap;
            gap: 0.5rem;
        }
        /* Dot-free Top Horizontal Tab Navigation Bar */
        [data-testid="stRadio"] > div[role="radiogroup"] {
            display: flex;
            flex-direction: row;
            flex-wrap: wrap;
            gap: 0.4rem;
            border-bottom: 1px solid #E2E8F0;
            padding-bottom: 0;
            margin-bottom: 1.25rem;
        }
        [data-testid="stRadio"] > div[role="radiogroup"] > label {
            background: transparent !important;
            border: none !important;
            border-bottom: 2px solid transparent !important;
            padding: 0.5rem 0.95rem !important;
            margin: 0 !important;
            cursor: pointer;
            font-size: 0.9rem;
            font-weight: 500;
            color: #64748B !important;
            transition: color 0.15s ease, border-color 0.15s ease;
        }
        /* Hide circular radio indicator across BaseWeb / Streamlit versions */
        [data-testid="stRadio"] label > div:first-child,
        [data-baseweb="radio"] > div:first-child {
            display: none !important;
            width: 0 !important;
            height: 0 !important;
            margin: 0 !important;
            padding: 0 !important;
        }
        [data-testid="stRadio"] > div[role="radiogroup"] > label:hover {
            color: #0F172A !important;
        }
        [data-testid="stRadio"] > div[role="radiogroup"] > label:has(input:checked) {
            color: #166534 !important;
            font-weight: 600 !important;
            border-bottom: 2px solid #166534 !important;
        }
        [data-testid="stMetric"] {
            background: transparent !important;
            border: 1px solid #E2E8F0;
            border-radius: 6px;
            padding: 0.75rem 0.9rem;
        }
        [data-testid="stMetricLabel"] {
            font-size: 0.74rem !important;
            color: #64748B !important;
            font-weight: 600 !important;
            text-transform: uppercase;
            letter-spacing: 0.04em;
        }
        [data-testid="stMetricValue"] {
            font-size: 1.42rem !important;
            color: #0F172A !important;
        }
        h2, h3, h4 {
            font-weight: 600 !important;
            letter-spacing: -0.015em;
            color: #0F172A !important;
            margin-top: 0.55rem !important;
            margin-bottom: 0.45rem !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def style_clean_chart(fig: Any, height: int = 340) -> Any:
    """Apply transparent canvas and consistent typography to Plotly charts."""
    fig.update_layout(
        height=height,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Plus Jakarta Sans, sans-serif", color="#0F172A", size=12),
        title_font=dict(size=14, color="#0F172A"),
        margin=dict(l=16, r=16, t=44, b=24),
        xaxis=dict(gridcolor="#F1F5F9", zerolinecolor="#E2E8F0"),
        yaxis=dict(gridcolor="#F1F5F9", zerolinecolor="#E2E8F0"),
    )
    return fig


def run_app() -> None:
    st.set_page_config(
        page_title="B-9 | Crop Stress & Yield Risk Monitor",
        layout="wide",
        initial_sidebar_state="collapsed",
    )
    apply_clean_theme_css()

    try:
        bundle, load_sec = load_cached_dashboard_bundle()
    except Exception as exc:
        msg = str(exc)
        if "Repetition level histogram" in msg:
            st.error(
                "Startup Error - PyArrow version mismatch reading Parquet files:\n\n"
                f"{msg}\n\nFix: upgrade PyArrow (`pip install --upgrade pyarrow>=20.0.0`)."
            )
        else:
            st.error(f"Startup Error - Cannot load required artifacts safely:\n\n{msg}")
        st.stop()

    df_dec: pd.DataFrame = bundle["df_dec"]
    df_feat: pd.DataFrame = bundle["df_feat"]
    df_clusters: pd.DataFrame = bundle["df_clusters"]
    df_unc: pd.DataFrame = bundle["df_unc"]
    df_recon: pd.DataFrame = bundle["df_recon"]
    df_unresolved: pd.DataFrame = bundle["df_unresolved"]
    df_outside: pd.DataFrame = bundle["df_outside"]
    dec_summary: dict[str, Any] = bundle["dec_summary"]
    model_metrics: dict[str, Any] = bundle["model_metrics"]
    df_feat_imp: pd.DataFrame | None = bundle["df_feat_imp"]
    df_ablation: pd.DataFrame | None = bundle["df_ablation"]

    exec_view = dec_summary["executive_view"]
    max_cap = compute_queue_capacity(len(df_dec))

    # Clean Top Header
    st.markdown(
        f"""
        <div class="b9-header">
            <div class="b9-title-wrap">
                <span class="b9-badge">B-9</span>
                <div>
                    <div class="b9-brand">Crop Stress &amp; Yield Risk Monitor</div>
                    <div class="b9-subtitle">UC04 Field Triage &amp; Inspection Workspace</div>
                </div>
            </div>
            <div class="b9-meta">{model_metrics['selected_classifier']} &middot; Test AUC {model_metrics['final_classification_test']['roc_auc']} &middot; Cache {load_sec:.2f}s</div>
        </div>
        <div class="b9-notice">
            <strong>Scope Notice:</strong> Built on simulated, deliberately unclean UC04 observations. Predictions support field-review prioritization only and do not represent validated crop diagnoses or causal treatment guidance. External field validation is required before operational use.
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Top Horizontal Navigation Bar
    view = st.radio(
        "Navigation",
        NAV_VIEWS,
        horizontal=True,
        label_visibility="collapsed",
        key="top_nav",
    )

    # ------------------------------------------------------------------
    # VIEW 1: OVERVIEW
    # ------------------------------------------------------------------
    if view == "Overview":
        c1, c2, c3, c4, c5, c6 = st.columns(6)
        c1.metric("Delivered Objects", f"{exec_view['raw_delivered_objects']:,}")
        c2.metric("Eligible Observations", f"{exec_view['eligible_observations']:,}")
        c3.metric("Selected for Review", f"{exec_view['field_review_queue_selected']:,}")
        c4.metric("Capacity Used", f"{exec_view['capacity_used_pct']:.2f}%", f"Cap <= {MAX_CAPACITY_SHARE*100:.0f}%")
        c5.metric("Outside Decision View", f"{exec_view['outside_decision_view']:,}")
        c6.metric("Unresolved Conflicts", f"{exec_view['unresolved_quarantined']:,}")

        # Row 1: Sankey Reconciliation Flow + What-If Capacity Simulator
        col_sankey, col_sim = st.columns([1.05, 1.15])
        with col_sankey:
            n_dups = exec_view["exact_duplicates_removed"]
            n_unres = exec_view["unresolved_quarantined"]
            n_out = exec_view["outside_decision_view"]
            n_elig = exec_view["eligible_observations"]
            n_sel = exec_view["field_review_queue_selected"]
            n_skip = n_elig - n_sel

            fig_sankey = go.Figure(
                data=[
                    go.Sankey(
                        node=dict(
                            pad=16,
                            thickness=18,
                            line=dict(color="#CBD5E1", width=0.5),
                            label=[
                                f"Raw Delivered ({exec_view['raw_delivered_objects']:,})",
                                f"Exact Duplicates ({n_dups:,})",
                                f"Unresolved Conflicts ({n_unres:,})",
                                f"Outside View ({n_out:,})",
                                f"Eligible View ({n_elig:,})",
                                f"Review Queue 15% ({n_sel:,})",
                                f"Monitor / Skip ({n_skip:,})",
                            ],
                            color=["#334155", "#94A3B8", "#B91C1C", "#D97706", "#0F766E", "#166534", "#64748B"],
                        ),
                        link=dict(
                            source=[0, 0, 0, 0, 4, 4],
                            target=[1, 2, 3, 4, 5, 6],
                            value=[n_dups, n_unres, n_out, n_elig, n_sel, n_skip],
                            color=[
                                "rgba(148,163,184,0.35)",
                                "rgba(185,28,28,0.28)",
                                "rgba(217,119,6,0.28)",
                                "rgba(15,118,110,0.25)",
                                "rgba(22,101,52,0.45)",
                                "rgba(100,116,139,0.20)",
                            ],
                        ),
                    )
                ]
            )
            fig_sankey.update_layout(title="3-Stage Data Reconciliation Flow (500k -> 15% Queue)")
            st.plotly_chart(style_clean_chart(fig_sankey, height=340), width="stretch")

        with col_sim:
            sim_cap_pct = st.slider(
                "Interactive Capacity Simulator (% of Eligible Observations)",
                min_value=5,
                max_value=30,
                value=15,
                step=1,
                help="Simulate expected cost savings as inspection team capacity changes around the 15% UC04 cap.",
            )
            # Compute cumulative expected savings curve across 1%..30% capacity steps (vectorized on sorted df_dec)
            pcts = np.arange(1, 31)
            sav_vals = df_dec["expected_savings"].values
            cum_sav = np.cumsum(sav_vals)
            idx_pts = np.floor(pcts / 100.0 * len(df_dec)).astype(int) - 1
            b9_curve = cum_sav[idx_pts] / len(df_dec)
            mean_sav = float(sav_vals.mean())
            rand_curve = (pcts / 100.0) * mean_sav

            sel_n = compute_queue_capacity(len(df_dec), sim_cap_pct / 100.0)
            sel_exp_sav = float(cum_sav[sel_n - 1]) if sel_n > 0 else 0.0
            sel_cutoff_p = float(df_dec["stress_probability"].iloc[sel_n - 1]) if sel_n > 0 else 1.0

            fig_curve = go.Figure()
            fig_curve.add_trace(go.Scatter(x=pcts, y=b9_curve, mode="lines", name="B-9 Ranked Queue", line=dict(color=PALETTE["forest"], width=2.5)))
            fig_curve.add_trace(go.Scatter(x=pcts, y=rand_curve, mode="lines", name="Random Inspection", line=dict(color=PALETTE["muted"], width=1.8, dash="dash")))
            fig_curve.add_vline(x=15, line_dash="dot", line_color=PALETTE["crimson"], annotation_text="UC04 15% Cap")
            fig_curve.add_trace(
                go.Scatter(
                    x=[sim_cap_pct],
                    y=[sel_exp_sav / len(df_dec)],
                    mode="markers",
                    name=f"Selected ({sim_cap_pct}%)",
                    marker=dict(color=PALETTE["amber"], size=10),
                )
            )
            fig_curve.update_layout(
                title=f"Expected Cost Savings / Obs vs. Capacity ({sel_n:,} visits -> +{sel_exp_sav:,.0f} units, P>={sel_cutoff_p:.3f})",
                xaxis_title="Inspection Capacity (%)",
                yaxis_title="Expected Savings per Eligible Obs (units)",
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            )
            st.plotly_chart(style_clean_chart(fig_curve, height=290), width="stretch")

        # Row 2: Distributions + Farm x Crop Heatmap
        col_l, col_m, col_r = st.columns(3)
        sample_df = df_dec.sample(n=min(30000, len(df_dec)), random_state=42)
        with col_l:
            fig_prob = px.histogram(
                sample_df,
                x="stress_probability",
                nbins=36,
                title="Stress Probability Distribution",
                labels={"stress_probability": "Est. Stress Probability"},
                color_discrete_sequence=[PALETTE["forest"]],
            )
            fig_prob.add_vline(x=BREAK_EVEN_PROB, line_dash="dash", line_color=PALETTE["amber"], annotation_text="7.81%")
            fig_prob.add_vline(x=dec_summary["cost_parameters"]["queue_cutoff_probability"], line_dash="dash", line_color=PALETTE["crimson"], annotation_text="35.1%")
            st.plotly_chart(style_clean_chart(fig_prob, height=310), width="stretch")

        with col_m:
            fig_yl = px.histogram(
                sample_df,
                x="predicted_yield_loss_pct",
                nbins=36,
                title="Expected Yield-Loss % Distribution",
                labels={"predicted_yield_loss_pct": "Est. Yield Loss (%)"},
                color_discrete_sequence=[PALETTE["slate"]],
            )
            st.plotly_chart(style_clean_chart(fig_yl, height=310), width="stretch")

        with col_r:
            hm = df_dec.pivot_table(index="crop_type", columns="farm_id", values="stress_probability", aggfunc="mean", observed=True) * 100.0
            fig_hm = px.imshow(
                hm.round(2),
                text_auto=".1f",
                color_continuous_scale="YlGn",
                title="Mean Est. Stress Risk (%) by Crop & Farm",
                labels=dict(color="Risk %"),
            )
            st.plotly_chart(style_clean_chart(fig_hm, height=310), width="stretch")

        # Row 3: Offline Test Cost Benchmark + Uncertainty Tiers
        c_a, c_b = st.columns(2)
        with c_a:
            st.markdown("#### Offline Test-Split Cost Comparison (2,940 Unseen Plots)")
            df_bench = pd.DataFrame(dec_summary["offline_test_cost_benchmark"])
            st.dataframe(df_bench[["policy", "capacity_feasible", "visit_pct", "stress_recall_pct", "total_cost", "cost_per_obs"]], width="stretch", hide_index=True)
        with c_b:
            st.markdown("#### Uncertainty & Conformal Coverage Summary")
            unc_tiers = df_unc[df_unc["scope"].isin(["Eligible Tier", "Conformal Validation (Test)"])].copy()
            st.dataframe(unc_tiers, width="stretch", hide_index=True)

    # ------------------------------------------------------------------
    # VIEW 2: RISK ANALYSIS
    # ------------------------------------------------------------------
    elif view == "Risk Analysis":
        st.subheader("Risk Estimates by Farm, Crop & Biological Drivers")
        st.caption("All stress probabilities and yield-loss percentages are statistical model estimates, not confirmed diagnoses.")

        f1, f2, f3, f4 = st.columns(4)
        farms = ["All"] + sorted(df_dec["farm_id"].astype(str).unique().tolist())
        crops = ["All"] + sorted(df_dec["crop_type"].astype(str).unique().tolist())
        bands = ["All", "Low (<15%)", "Moderate (15-35%)", "High (>=35%)"]
        sel_farm = f1.selectbox("Farm ID", farms)
        sel_crop = f2.selectbox("Crop Type", crops)
        sel_band = f3.selectbox("Estimated Risk Band", bands)
        plot_q = f4.text_input("Plot ID contains", "")

        df_filt = filter_decision_data(df_dec, sel_farm, sel_crop, sel_band, plot_q)
        if len(df_filt) == 0:
            st.info("No eligible observations match the current filter criteria. Adjust filters to inspect records.")
        else:
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Matching Observations", f"{len(df_filt):,}")
            m2.metric("Mean Est. Stress Prob", f"{df_filt['stress_probability'].mean()*100:.2f}%")
            m3.metric("Mean Est. Yield Loss", f"{df_filt['predicted_yield_loss_pct'].mean():.2f}%")
            m4.metric("In Top-15% Queue", f"{int(df_filt['selected_for_review'].sum()):,}")

            vis_df = df_filt.sample(n=min(8000, len(df_filt)), random_state=42).merge(
                df_feat[["record_id", "soil_moisture_pct", "canopy_index"]], on="record_id", how="left"
            )

            col_l, col_r = st.columns(2)
            with col_l:
                fig_zone = px.scatter(
                    vis_df,
                    x="soil_moisture_pct",
                    y="canopy_index",
                    color="stress_probability",
                    color_continuous_scale="RdYlGn_r",
                    opacity=0.5,
                    title="Agronomy Stress Zone: Soil Moisture vs. Canopy Index (<=8k sample)",
                    labels={"soil_moisture_pct": "Soil Moisture (%)", "canopy_index": "Canopy Index (0-1)", "stress_probability": "Est. Prob"},
                )
                st.plotly_chart(style_clean_chart(fig_zone, height=340), width="stretch")

            with col_r:
                fig_box = px.box(
                    vis_df,
                    x="crop_type",
                    y="predicted_yield_loss_pct",
                    color="uncertainty_level",
                    title="Estimated Yield-Loss % by Crop & Uncertainty Tier",
                    labels={"crop_type": "Crop Type", "predicted_yield_loss_pct": "Est. Yield Loss (%)"},
                    color_discrete_map={"LOW": PALETTE["forest"], "MODERATE": PALETTE["slate"], "HIGH": PALETTE["crimson"]},
                )
                st.plotly_chart(style_clean_chart(fig_box, height=340), width="stretch")

            col_b1, col_b2 = st.columns(2)
            with col_b1:
                grp_fc = df_filt.groupby(["farm_id", "crop_type"], observed=True)["stress_probability"].mean().reset_index()
                grp_fc["stress_probability_pct"] = grp_fc["stress_probability"] * 100.0
                fig_bar = px.bar(
                    grp_fc,
                    x="farm_id",
                    y="stress_probability_pct",
                    color="crop_type",
                    barmode="group",
                    title="Mean Estimated Stress Risk (%) by Farm & Crop",
                    labels={"stress_probability_pct": "Mean Est. Stress Risk (%)"},
                )
                st.plotly_chart(style_clean_chart(fig_bar, height=320), width="stretch")

            with col_b2:
                if df_feat_imp is not None:
                    top12 = df_feat_imp.head(12).iloc[::-1]
                    fig_shap = px.bar(
                        top12,
                        x="stress_mean_abs_shap",
                        y="feature",
                        orientation="h",
                        title="Top 12 Stress Model Drivers (Mean |TreeSHAP|, Non-Causal)",
                        labels={"stress_mean_abs_shap": "Mean |SHAP| (log-odds)", "feature": ""},
                        color_discrete_sequence=[PALETTE["slate"]],
                    )
                    st.plotly_chart(style_clean_chart(fig_shap, height=320), width="stretch")

    # ------------------------------------------------------------------
    # VIEW 3: REVIEW QUEUE
    # ------------------------------------------------------------------
    elif view == "Review Queue":
        st.subheader("Field Inspection Queue (15% Capacity Limit)")
        df_q_all = df_dec.loc[df_dec["selected_for_review"]].copy()
        n_caution = int((df_q_all["uncertainty_level"] == "HIGH").sum())

        q1, q2, q3, q4 = st.columns(4)
        q1.metric("Selected Visits", f"{len(df_q_all):,}")
        q2.metric("Maximum Permitted (15%)", f"{max_cap:,}")
        q3.metric("Capacity Share", f"{len(df_q_all)/len(df_dec)*100:.4f}%")
        q4.metric("Flagged HIGH Uncertainty", f"{n_caution:,}", "Inspect with Caution")

        col_q1, col_q2 = st.columns(2)
        with col_q1:
            route_counts = df_q_all["review_route"].value_counts().reset_index()
            route_counts.columns = ["review_route", "count"]
            fig_pie = px.pie(
                route_counts,
                names="review_route",
                values="count",
                hole=0.55,
                title="Queue Composition by Review Route",
                color="review_route",
                color_discrete_map={
                    "PRIORITY_FIELD_VISIT": PALETTE["forest"],
                    "CAUTION_FIELD_VISIT_DEGRADED_EVIDENCE": PALETTE["crimson"],
                },
            )
            st.plotly_chart(style_clean_chart(fig_pie, height=290), width="stretch")

        with col_q2:
            q_sample = pd.concat([
                df_q_all.sample(n=min(5000, len(df_q_all)), random_state=42).assign(Queue="Selected (Top 15%)"),
                df_dec.loc[~df_dec["selected_for_review"]].sample(n=5000, random_state=42).assign(Queue="Skipped / Monitor"),
            ])
            fig_sav = px.histogram(
                q_sample,
                x="expected_savings",
                color="Queue",
                nbins=40,
                barmode="overlay",
                title="Expected Cost Savings: Selected Queue vs. Skipped Plots",
                labels={"expected_savings": "Expected Net Savings (64p - 5 units)"},
                color_discrete_map={"Selected (Top 15%)": PALETTE["forest"], "Skipped / Monitor": "#94A3B8"},
            )
            st.plotly_chart(style_clean_chart(fig_sav, height=290), width="stretch")

        st.caption(
            "Filters and sort controls below adjust only the visible table; the underlying 69,462-record 15% queue remains unchanged."
        )

        fc1, fc2, fc3, fc4 = st.columns(4)
        q_farm = fc1.selectbox("Farm", ["All"] + sorted(df_q_all["farm_id"].astype(str).unique().tolist()))
        q_crop = fc2.selectbox("Crop", ["All"] + sorted(df_q_all["crop_type"].astype(str).unique().tolist()))
        q_unc = fc3.selectbox("Uncertainty", ["All", "HIGH", "MODERATE", "LOW"])
        q_sort = fc4.selectbox("Sort Display By", ["queue_rank (asc)", "predicted_yield_loss_pct (desc)", "stress_probability (desc)"])

        q_view = filter_decision_data(df_q_all, farm=q_farm, crop=q_crop)
        if q_unc != "All":
            q_view = q_view.loc[q_view["uncertainty_level"] == q_unc]

        if q_sort == "predicted_yield_loss_pct (desc)":
            q_view = q_view.sort_values("predicted_yield_loss_pct", ascending=False)
        elif q_sort == "stress_probability (desc)":
            q_view = q_view.sort_values("stress_probability", ascending=False)
        else:
            q_view = q_view.sort_values("queue_rank", ascending=True)

        if len(q_view) == 0:
            st.info("No queue records match these display filters.")
        else:
            show_cols = [
                "queue_rank", "record_id", "plot_id", "farm_id", "crop_type", "observed_at",
                "stress_probability", "predicted_yield_loss_pct", "pred_yl_lower_90", "pred_yl_upper_90",
                "expected_savings", "uncertainty_level", "review_route", "cluster_label", "decision_reason",
            ]
            top_slice = q_view[show_cols].head(500)
            col_cap, col_dl = st.columns([3, 1])
            col_cap.write(f"Displaying top 500 of **{len(q_view):,}** matching queue records:")
            col_dl.download_button(
                "Export Filtered CSV (top 500)",
                data=top_slice.to_csv(index=False).encode("utf-8"),
                file_name="b9_field_review_export.csv",
                mime="text/csv",
            )
            st.dataframe(top_slice, width="stretch", hide_index=True)

    # ------------------------------------------------------------------
    # VIEW 4: PLOT GROUPS
    # ------------------------------------------------------------------
    elif view == "Plot Groups":
        st.subheader("Plot Operating Groups & Unassigned Outliers")
        sil = dec_summary["clustering"]["silhouette_k3_train_sample"]
        st.caption(
            f"K-Means (K=3) fitted on train-standardized soil moisture and canopy axes (silhouette = {sil:.4f}). "
            "Observations beyond the 97.5th train centroid distance are isolated separately (cluster_id = -1)."
        )

        stable_clusters = df_clusters[df_clusters["cluster_id"] != -1].copy()
        outlier_clusters = df_clusters[df_clusters["cluster_id"] == -1].copy()

        c_g1, c_g2 = st.columns(2)
        with c_g1:
            fig_cl = px.bar(
                df_clusters.sort_values("mean_stress_prob", ascending=False),
                x="mean_stress_prob",
                y="cluster_label",
                orientation="h",
                title="Mean Est. Stress Probability by Group",
                labels={"mean_stress_prob": "Mean Est. Stress Probability", "cluster_label": ""},
                color_discrete_sequence=[PALETTE["forest"]],
            )
            st.plotly_chart(style_clean_chart(fig_cl, height=320), width="stretch")

        with c_g2:
            # Multi-metric normalized profile heatmap across clusters & outliers
            prof_cols = ["mean_stress_prob", "mean_pred_yield_loss", "mean_soil_moisture", "mean_canopy_index", "mean_patch_mean", "queue_selected_pct"]
            prof_mat = df_clusters.set_index("cluster_label")[prof_cols]
            prof_norm = (prof_mat - prof_mat.min()) / (prof_mat.max() - prof_mat.min() + 1e-9)
            fig_prof = px.imshow(
                prof_norm.round(2),
                text_auto=".2f",
                color_continuous_scale="YlGn",
                title="Normalized Operating Profile Matrix (0=Min, 1=Max across Groups)",
                labels=dict(color="Rel. Scale"),
            )
            st.plotly_chart(style_clean_chart(fig_prof, height=320), width="stretch")

        st.markdown("#### Stable Operating Groups")
        st.dataframe(stable_clusters, width="stretch", hide_index=True)

        st.markdown("#### Unassigned Outliers (cluster_id = -1)")
        st.caption(
            "K-Means alone does not detect outliers. This group exceeded the train 97.5th-percentile centroid distance and fits no stable operating regime."
        )
        st.dataframe(outlier_clusters, width="stretch", hide_index=True)

    # ------------------------------------------------------------------
    # VIEW 5: DATA QUALITY
    # ------------------------------------------------------------------
    elif view == "Data Quality":
        st.subheader("Evidence Quality, Missingness & Quarantined Records")

        col_d1, col_d2 = st.columns(2)
        with col_d1:
            flags_only = df_unc[df_unc["scope"] == "Eligible (463,082)"].sort_values("count", ascending=True)
            fig_flags = px.bar(
                flags_only,
                x="pct_of_scope",
                y="indicator",
                orientation="h",
                title="Evidence Defect Rates Across 463,082 Eligible Observations (%)",
                labels={"pct_of_scope": "% of Eligible Observations", "indicator": ""},
                color_discrete_sequence=[PALETTE["slate"]],
            )
            st.plotly_chart(style_clean_chart(fig_flags, height=320), width="stretch")

        with col_d2:
            if df_ablation is not None:
                fig_abl = go.Figure()
                fig_abl.add_trace(go.Scatter(x=df_ablation["feature_set"], y=df_ablation["val_roc_auc"], mode="lines+markers", name="Val ROC-AUC", line=dict(color=PALETTE["forest"], width=2.5)))
                fig_abl.add_trace(go.Scatter(x=df_ablation["feature_set"], y=df_ablation["val_pr_auc"], mode="lines+markers", name="Val PR-AUC", line=dict(color=PALETTE["amber"], width=2.5)))
                fig_abl.update_layout(title="Evidence Group Ablation: Lift from Past History & Canopy Patches", yaxis_title="Validation Score")
                st.plotly_chart(style_clean_chart(fig_abl, height=320), width="stretch")

        st.dataframe(df_unc, width="stretch", hide_index=True)

        c1, c2 = st.columns(2)
        with c1:
            st.markdown(f"#### Unresolved Conflicts ({len(df_unresolved):,} rows)")
            st.dataframe(df_unresolved["conflict_reason"].value_counts().reset_index(), width="stretch", hide_index=True)
            st.dataframe(df_unresolved.head(25), width="stretch", hide_index=True)
        with c2:
            st.markdown(f"#### Outside Decision View ({len(df_outside):,} rows)")
            st.dataframe(df_outside["outside_reason"].value_counts().reset_index(), width="stretch", hide_index=True)
            st.dataframe(df_outside.head(25), width="stretch", hide_index=True)

    # ------------------------------------------------------------------
    # VIEW 6: RECORD LOOKUP
    # ------------------------------------------------------------------
    elif view == "Record Lookup":
        st.subheader("Single-Record Inspection & Plot Trajectory")
        preset_top = df_dec["record_id"].iloc[0]
        high_unc_rows = df_dec.loc[df_dec["uncertainty_level"] == "HIGH", "record_id"]
        preset_unc = high_unc_rows.iloc[0] if len(high_unc_rows) > 0 else preset_top
        inj_rows = df_dec.loc[df_dec["flag_prompt_injection_present"], "record_id"]
        preset_inj = inj_rows.iloc[0] if len(inj_rows) > 0 else preset_top
        patch_rows = df_dec.loc[~df_dec["flag_missing_patch"] & ~df_dec["flag_malformed_patch"], "record_id"]
        preset_patch = patch_rows.iloc[0] if len(patch_rows) > 0 else preset_top

        b1, b2, b3, b4, b5 = st.columns([1.0, 1.15, 1.15, 1.15, 2.0])
        if b1.button("Top Queue #1"):
            st.session_state["selected_rid"] = preset_top
        if b2.button("HIGH Uncertainty"):
            st.session_state["selected_rid"] = preset_unc
        if b3.button("Blocked Note"):
            st.session_state["selected_rid"] = preset_inj
        if b4.button("With 8x8 Patch"):
            st.session_state["selected_rid"] = preset_patch
        default_rid = st.session_state.get("selected_rid", preset_top)
        rid_input = b5.text_input("Record ID", value=default_rid)

        detail, err = prepare_record_detail(df_dec, df_feat, rid_input)
        if err is not None:
            st.warning(err)
        else:
            r1, r2, r3, r4 = st.columns(4)
            r1.metric("Action", detail["decision_action"], f"Rank #{detail['queue_rank']:,}")
            r2.metric(
                "Est. 7d Stress Prob",
                f"{detail['stress_probability']*100:.2f}%",
                f"Tier 95%CI {detail['stress_prob_ci95_low']*100:.1f}-{detail['stress_prob_ci95_high']*100:.1f}%",
            )
            r3.metric(
                "Est. Yield Loss",
                f"{detail['predicted_yield_loss_pct']:.2f}%",
                f"90%PI [{detail['pred_yl_lower_90']:.1f}%, {detail['pred_yl_upper_90']:.1f}%]",
            )
            r4.metric("Uncertainty", detail["uncertainty_level"], detail["review_route"])

            # Unique Feature 1 & 2: Plot 25-day longitudinal timeline + 8x8 Canopy Patch Heatmap
            col_traj, col_patch = st.columns([1.35, 0.95])
            with col_traj:
                plot_hist = (
                    df_dec.loc[df_dec["plot_id"] == detail["plot_id"], ["record_id", "observed_at", "stress_probability", "predicted_yield_loss_pct"]]
                    .merge(df_feat[["record_id", "soil_moisture_pct", "canopy_index"]], on="record_id", how="left")
                    .sort_values("observed_at")
                )
                fig_traj = go.Figure()
                fig_traj.add_trace(go.Scatter(x=plot_hist["observed_at"], y=plot_hist["stress_probability"] * 100.0, mode="lines+markers", name="Est. Stress Prob (%)", line=dict(color=PALETTE["crimson"], width=2.2)))
                fig_traj.add_trace(go.Scatter(x=plot_hist["observed_at"], y=plot_hist["soil_moisture_pct"], mode="lines+markers", name="Soil Moisture (%)", line=dict(color=PALETTE["forest"], width=2.0)))
                fig_traj.add_trace(go.Scatter(x=plot_hist["observed_at"], y=plot_hist["canopy_index"] * 100.0, mode="lines", name="Canopy Index (x100)", line=dict(color=PALETTE["slate"], width=1.6, dash="dot")))
                fig_traj.add_vline(x=detail["observed_at"], line_dash="dash", line_color="#0F172A")
                fig_traj.update_layout(
                    title=f"Plot {detail['plot_id']} Longitudinal History ({len(plot_hist)} days)",
                    xaxis_title="Observed Date",
                    yaxis_title="Value / %",
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                )
                st.plotly_chart(style_clean_chart(fig_traj, height=320), width="stretch")

            with col_patch:
                patch_raw = detail.get("canopy_patch_8x8")
                if patch_raw is not None:
                    patch_arr = np.array(patch_raw.tolist() if hasattr(patch_raw, "tolist") else patch_raw, dtype=float)
                    if patch_arr.shape == (8, 8):
                        diag_m = float(np.diag(patch_arr).mean())
                        hotspots = int((patch_arr >= 200).sum())
                        fig_p = px.imshow(
                            patch_arr,
                            text_auto=True,
                            color_continuous_scale="YlOrRd",
                            title=f"8x8 Synthetic Canopy Patch (diag={diag_m:.1f}, hotspots>=200: {hotspots})",
                            labels=dict(color="Intensity"),
                        )
                        fig_p.update_xaxes(showticklabels=False)
                        fig_p.update_yaxes(showticklabels=False)
                        st.plotly_chart(style_clean_chart(fig_p, height=320), width="stretch")
                    else:
                        st.info("Canopy patch array shape is malformed; visual omitted.")
                else:
                    st.markdown(
                        "<div class='b9-card'><strong>8x8 Canopy Patch: Unavailable</strong><br>"
                        "No valid 8x8 synthetic canopy array was recorded for this observation (null or malformed in raw feed).</div>",
                        unsafe_allow_html=True,
                    )

            col_m, col_e = st.columns(2)
            with col_m:
                st.markdown("#### Check-Time Measurements")
                meas_table = pd.DataFrame([
                    {"Field": "Plot / Farm / Crop", "Value": f"{detail['plot_id']} / {detail['farm_id']} / {detail['crop_type']}"},
                    {"Field": "Observed At (UTC)", "Value": str(detail["observed_at"])},
                    {"Field": "Soil Moisture (%)", "Value": fmt_metric_or_na(detail.get("soil_moisture_pct"), "%", 2)},
                    {"Field": "Air Temperature (C)", "Value": fmt_metric_or_na(detail.get("air_temperature_c"), " C", 2)},
                    {"Field": "Rainfall (mm)", "Value": fmt_metric_or_na(detail.get("rainfall_mm"), " mm", 2)},
                    {"Field": "Canopy Index (0-1)", "Value": fmt_metric_or_na(detail.get("canopy_index"), "", 4)},
                    {"Field": "Growth Day", "Value": fmt_metric_or_na(detail.get("growth_day"), "", 0)},
                    {"Field": "3-Day Past Moisture", "Value": fmt_metric_or_na(detail.get("roll3_past_soil_moisture_pct"), "%", 2)},
                    {"Field": "3-Day Past Canopy", "Value": fmt_metric_or_na(detail.get("roll3_past_canopy_index"), "", 4)},
                    {"Field": "Canopy Patch Mean", "Value": fmt_metric_or_na(detail.get("patch_mean"), "", 1)},
                ])
                st.dataframe(meas_table, width="stretch", hide_index=True)

            with col_e:
                st.markdown("#### Decision Rationale & Evidence")
                st.write(f"**Plot Group:** {detail['cluster_label']} (`cluster_id={detail['cluster_id']}`)")
                st.write(
                    f"**Expected Savings:** `{detail['expected_savings']:.2f}` units "
                    f"(Visit=`{detail['expected_cost_visit']:.2f}`, Skip=`{detail['expected_cost_skip']:.2f}`)"
                )
                st.write(f"**Evidence Flags:** `{detail['uncertainty_reasons']}`")
                st.markdown(f"<div class='b9-notice'><strong>Rationale (Non-Causal):</strong> {html.escape(str(detail['decision_reason']))}</div>", unsafe_allow_html=True)

                st.markdown("#### Field Note (Untrusted External Text)")
                if detail["note_blocked"]:
                    st.error("Prompt-injection content detected and neutralized in Phase 1. Untrusted text suppressed.")
                st.code(detail["safe_note_display"], language="text")

    # Copyright & Ownership Footer
    st.markdown(
        """
        <div class="b9-footer">
            <span>&copy; 2026 Team B-9. All rights reserved.</span>
            <span>Ownership: Team B-9 &middot; UC04 Agricultural Crop Stress &amp; Yield Risk (Manthan 2.0)</span>
        </div>
        """,
        unsafe_allow_html=True,
    )


if __name__ == "__main__":
    run_app()
