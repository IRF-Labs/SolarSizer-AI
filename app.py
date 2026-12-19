"""
SolarSizer-AI — Streamlit Front End (app.py)
============================================
Bilingual-ready Streamlit UI for SolarSizer-AI (PakAngels Cohort 12 Mid-Term Hackathon).

Features:
1. Chat panel (English + Roman Urdu) — auto-wires to `agent.py` when present,
   with a built-in deterministic demo fallback so UI and engine can be tested standalone.
2. Customer Mode & Seller / Installer Mode:
   - Customer Mode: swap verified panels, inverters, battery chemistry (LFP / Tall Tubular),
     and BOS brand tier (Economy / Standard / Premium) with live safety re-verification.
   - Seller / Installer Mode: customize shop branding and PKR unit prices for live quotations
     while keeping all electrical & safety ratings engineering-locked.
3. Hard / Soft Safety Warning Strip, Primary Blocker Gate, Required Notes, and Auto-Fix Banner.
4. One-Page Verified Quote (strictly gated on `status == "ok"`) with itemized CAPEX table,
   indicative payback range, and one-click PDF (.pdf) quote download.
5. Inverter Settings Card (Voltronic Prog map for Voltronic models, generic baseline card otherwise).
6. Full Engineering Checks Audit Table (C1.1-C8.6).
"""

from __future__ import annotations

import html as _html
import re
from typing import Any
from urllib.parse import quote as _urlquote
import streamlit as st

from solarsizer_engine import run_design_pipeline
from quote_pdf import (
    BOS_TIER_LABELS,
    ONGRID_OUTAGE_NOTE,
    build_quote_pdf,
    compute_adjusted_capex,
    customer_advisories,
    design_basis_text,
    make_quote_filename,
)

# Optional verified Pakistan equipment catalog (panels & inverters)
try:
    from equipment_catalog import VERIFIED_INVERTERS, VERIFIED_PANELS
except Exception:
    VERIFIED_PANELS = {}
    VERIFIED_INVERTERS = {}

# Optional wiring to the tool-calling chat backend (plug-and-play when agent.py is present)
try:
    from agent import handle_chat_turn as chat_backend_turn  # type: ignore
    BACKEND_AVAILABLE = True
except Exception:
    chat_backend_turn = None
    BACKEND_AVAILABLE = False
try:
    from agent import chat_turn_with_options, own_answer_text  # type: ignore
except Exception:
    chat_turn_with_options = None
    own_answer_text = None

try:
    from agent import _get_api_key as _agent_api_key  # type: ignore
except Exception:
    def _agent_api_key():  # type: ignore
        return None


def _smart_chat_on() -> bool:
    """True only when the chat backend AND its AI key are present (otherwise the chat runs on plain rules)."""
    try:
        return bool(BACKEND_AVAILABLE and _agent_api_key())
    except Exception:
        return False


def _md_safe(text: Any) -> str:
    """Escape markdown/HTML metacharacters in user-typed text shown via st.markdown / st.subheader."""
    return re.sub(r"([\\`*_{}\[\]()<>#+!|~$&-])", r"\\\1", str(text or ""))


# =============================================================================
# BUILT-IN REFERENCE FIXTURES (Used by Demo Presets & Fallback Mode)
# =============================================================================

PANEL_580W = {
    "model": "580W N-Type TOPCon (Jinko/Longi Baseline)",
    "p_mp": 580.0,
    "v_oc": 51.9,
    "v_mp": 43.3,
    "i_sc": 14.2,
    "i_mp": 13.4,
    "alpha_isc": 0.045,
    "beta_voc": -0.25,
    "beta_vmp": -0.29,
    "gamma_pmp": -0.30,
    "max_fuse_a": 30.0,
    "max_system_v": 1500.0,
    "area_m2": 2.58,
}

# Yields (kWh/kWp/day before k_soil): checked against PVGIS v5_3 at each city's optimal tilt with 14 % system loss.
# Y_annual x 0.95 is within 5 % of the PVGIS annual mean; Y_winter x 0.95 does not exceed the PVGIS worst month
# (Karachi's and Hyderabad's worst month is the monsoon: 3.38 / 0.95 = 3.56 and 3.67 / 0.95 = 3.86). Quetta T_amb_max
# 42 C (hot design ambient; T_min -15 C is the cold design minimum).
# Hyderabad and Faisalabad: temperatures from the engineering workbook v3 (sheet 3); Hyderabad Y_annual = Global Solar
# Atlas 1748 kWh/kWp/yr / 365 (-4.0 % vs PVGIS after soiling); Faisalabad's atlas value (4.48) falls 5.4 % below PVGIS
# after soiling, so the SPEC city-table value 4.55 (-3.9 %) is used.
# k_area: roof footprint per m2 of panel for rows at the yield tilt (PVGIS optimal tilt) with winter-noon spacing,
# cos(tilt) + sin(tilt) / tan(90 - latitude - 23.44).
SALT_MIST_NOTE = ("Coastal site: use panels certified for salt-mist corrosion (IEC 61701) and corrosion-protected "
                  "(hot-dip galvanised or aluminium) structure and fixings.")
CITIES = {
    "Quetta": {"name": "Quetta", "Y_annual": 5.35, "Y_winter": 3.95, "T_min": -15.0, "T_amb_max": 42.0, "k_area": 1.56},
    "Lahore": {"name": "Lahore", "Y_annual": 4.45, "Y_winter": 2.80, "T_min": -1.0, "T_amb_max": 47.0, "k_area": 1.63},
    "Islamabad": {"name": "Islamabad", "Y_annual": 4.55, "Y_winter": 3.10, "T_min": -3.0, "T_amb_max": 46.0, "k_area": 1.71},
    "Karachi": {"name": "Karachi", "Y_annual": 4.90, "Y_winter": 3.56, "T_min": 5.0, "T_amb_max": 45.0, "k_area": 1.42,
                "design_notes": [SALT_MIST_NOTE]},
    "Multan": {"name": "Multan", "Y_annual": 4.70, "Y_winter": 3.05, "T_min": -1.0, "T_amb_max": 49.0, "k_area": 1.57},
    "Peshawar": {"name": "Peshawar", "Y_annual": 4.60, "Y_winter": 3.10, "T_min": -2.0, "T_amb_max": 47.0, "k_area": 1.72},
    "Hyderabad": {"name": "Hyderabad", "Y_annual": 4.79, "Y_winter": 3.86, "T_min": 4.0, "T_amb_max": 48.0, "k_area": 1.43},
    "Faisalabad": {"name": "Faisalabad", "Y_annual": 4.55, "Y_winter": 3.20, "T_min": 0.0, "T_amb_max": 48.0, "k_area": 1.61},
}

DEFAULT_LENGTHS_M = {
    "pv_to_inv": 20.0,
    "inv_to_batt": 2.0,
    "inv_to_main": 15.0,
}

INVERTER_CATALOG = [
    {
        "model": "3kW 24V Hybrid (Voltronic 1-Phase)",
        "topology": "hybrid",
        "settings_profile": "voltronic_prog",
        "export_capable": False,  # Axpert VM II / MKS II class: battery + grid charging, no grid feed-in
        "p_rated_kw": 3.0,
        "p_surge_w": 6000.0,
        "phase": "single_phase",
        "v_sys": 24.0,
        "mppt_count": 1,
        "p_pv_max": 4000.0,
        "v_dc_max": 500.0,
        "v_mppt_min": 120.0,
        "v_mppt_max": 450.0,
        "v_start": 150.0,
        "i_sc_max": 22.0,
        "i_mppt_max": 18.0,
        "max_chg_curr_a": 60.0,
        "max_ac_chg_curr_a": 60.0,
        "eta_inv": 0.95,
    },
    {
        "model": "5kW 48V Hybrid (Inverex Nitrox / Solis 1-Phase)",
        "topology": "hybrid",
        "p_rated_kw": 5.0,
        "p_surge_w": 10000.0,
        "phase": "single_phase",
        "v_sys": 48.0,
        "mppt_count": 2,
        "p_pv_max": 6500.0,
        "v_dc_max": 500.0,
        "v_mppt_min": 120.0,
        "v_mppt_max": 450.0,
        "v_start": 150.0,
        "i_sc_max": 22.0,
        "i_mppt_max": 18.0,
        "max_chg_curr_a": 120.0,
        "eta_inv": 0.95,
    },
    {
        "model": "5kW 3-Phase On-Grid (Solis S5-GR3P5K / Huawei SUN2000-5KTL-M1)",
        "topology": "on_grid",
        "p_rated_kw": 5.0,
        "p_surge_w": 5000.0,
        "phase": "three_phase",
        "v_sys": 0.0,
        "mppt_count": 2,
        "p_pv_max": 7500.0,
        "v_dc_max": 1100.0,
        "v_mppt_min": 160.0,
        "v_mppt_max": 950.0,
        "v_start": 180.0,
        "i_sc_max": 20.0,
        "i_mppt_max": 16.0,
        "anti_islanding": True,
        "eta_inv": 0.97,
    },
    {
        "model": "6kW 48V Hybrid (Inverex Nitrox 1-Phase)",
        "topology": "hybrid",
        "p_rated_kw": 6.0,
        "p_surge_w": 12000.0,
        "phase": "single_phase",
        "v_sys": 48.0,
        "mppt_count": 2,
        "p_pv_max": 7800.0,
        "v_dc_max": 500.0,
        "v_mppt_min": 120.0,
        "v_mppt_max": 450.0,
        "v_start": 150.0,
        "i_sc_max": 22.0,
        "i_mppt_max": 18.0,
        "max_chg_curr_a": 120.0,
        "eta_inv": 0.95,
    },
    {
        "model": "10kW 3-Phase 48V Hybrid (Inverex Nitrox / Deye SG04LP3 class)",
        "topology": "hybrid",
        "p_rated_kw": 10.0,
        "p_surge_w": 20000.0,
        "phase": "three_phase",
        "v_sys": 48.0,
        "mppt_count": 2,
        "p_pv_max": 13000.0,
        "v_dc_max": 800.0,
        "v_mppt_min": 200.0,
        "v_mppt_max": 650.0,
        "v_start": 180.0,
        "i_sc_max": 25.0,
        "i_mppt_max": 20.0,
        "max_chg_curr_a": 190.0,
        "eta_inv": 0.96,
    },
    {
        "model": "5kW 48V Hybrid (Voltronic / Inverex Veyron 1-Phase)",
        "topology": "hybrid",
        "settings_profile": "voltronic_prog",
        "export_capable": False,  # Axpert VM II / MKS II class: battery + grid charging, no grid feed-in
        "p_rated_kw": 5.0,
        "p_surge_w": 10000.0,
        "phase": "single_phase",
        "v_sys": 48.0,
        "mppt_count": 2,
        "p_pv_max": 6500.0,
        "v_dc_max": 500.0,
        "v_mppt_min": 120.0,
        "v_mppt_max": 450.0,
        "v_start": 150.0,
        "i_sc_max": 22.0,
        "i_mppt_max": 18.0,
        "max_chg_curr_a": 120.0,
        "max_ac_chg_curr_a": 60.0,
        "eta_inv": 0.95,
    },
    {
        # Huawei SUN2000-5KTL-L1 datasheet (solar.huawei.com product specs): 600 V max input, start-up 100 V, MPPT
        # 90-560 V, 2 MPPT x 1 input, 12.5 A per MPPT, 18 A max short-circuit, 7500 Wp recommended max PV,
        # 5000 W rated / 5500 VA max, 230 V, European efficiency 97.8 %, IEC 62116 anti-islanding, built-in residual
        # current monitoring. Priced with the catalog's inverter line (PKR 280,000-340,000, indicative budget range).
        "model": "5kW 1-Phase On-Grid (Huawei SUN2000-5KTL-L1 class)",
        "topology": "on_grid",
        "p_rated_kw": 5.0,
        "p_surge_w": 5500.0,
        "phase": "single_phase",
        "v_sys": 0.0,
        "mppt_count": 2,
        "p_pv_max": 7500.0,
        "v_dc_max": 600.0,
        "v_mppt_min": 90.0,
        "v_mppt_max": 560.0,
        "v_start": 100.0,
        "i_sc_max": 18.0,
        "i_mppt_max": 12.5,
        "anti_islanding": True,
        "eta_inv": 0.978,
    },
]

BATTERY_LFP_51V = {
    "chemistry": "LFP",
    "v_nom": 51.2,
    "c_ah": 100.0,
    "dod": 0.80,
    "eta_dis": 0.97,
    "eta_rt": 0.92,
    "max_c_dis": 0.50,
    "max_c_ch": 0.50,
    "bms_max_dis_a": 50.0,
    "k_temp": 1.00,
}

BATTERY_TUBULAR_12V = {
    "chemistry": "lead_acid",
    "v_nom": 12.0,
    "c_ah": 200.0,
    "dod": 0.50,
    "eta_dis": 0.85,
    "eta_rt": 0.80,
    "max_c_dis": 0.20,
    "max_c_ch": 0.10,
    "bms_max_dis_a": 400.0,
    "k_temp": 0.85,
}

AMPACITY_TABLE = {
    1.5: {"pvc_45c": 15.4, "xlpe_45c": 20.9},
    2.5: {"pvc_45c": 21.3, "xlpe_45c": 28.7},
    4.0: {"pvc_45c": 28.4, "xlpe_45c": 39.2, "pv_60c": 44.0},
    6.0: {"pvc_45c": 36.3, "xlpe_45c": 50.5, "pv_60c": 57.0},
    10.0: {"pvc_45c": 49.8, "xlpe_45c": 69.6, "pv_60c": 78.0},
    16.0: {"pvc_45c": 67.2, "xlpe_45c": 93.1},
    25.0: {"pvc_45c": 88.5, "xlpe_45c": 120.1},
    35.0: {"pvc_45c": 109.0, "xlpe_45c": 148.8},
    50.0: {"pvc_45c": 132.7, "xlpe_45c": 181.8},
    70.0: {"pvc_45c": 168.3, "xlpe_45c": 234.0},
    95.0: {"pvc_45c": 203.8, "xlpe_45c": 285.4},
    120.0: {"pvc_45c": 236.0, "xlpe_45c": 327.0},
    150.0: {"pvc_45c": 270.0, "xlpe_45c": 376.0},
}

PRICES_PKR = {
    "as_of_date": "2026-12-17",
    "panel_unit": (18500, 21000),
    "inverter": (280000, 340000),
    "battery_unit": (240000, 290000),
    "structure_per_kwp": (12000, 16000),
    "bos_lump": (65000, 95000),
    "labour": (45000, 65000),
    "net_meter": (140000, 180000),
}

PRICES_PKR_TUBULAR = {
    **PRICES_PKR,
    "battery_unit": (52000, 62000),
}

GENERIC_PARAM_LABELS = {
    "work_mode": "Work / Output Priority",
    "charger_priority": "Charger Priority",
    "bulk_chg_v": "Bulk / Absorption Voltage (V)",
    "float_chg_v": "Float Voltage (V)",
    "low_dc_cutoff_v": "Low DC Cut-Off Voltage (V)",
    "back_to_grid_v": "Back-to-Grid Voltage (V)",
    "back_to_batt_v": "Back-to-Battery Voltage (V)",
    "max_chg_curr_a": "Max Total Charge Current (A)",
    "max_ac_chg_curr_a": "Max AC Charge Current (A)",
    "export_power_limit_w": "Grid Export Power Limit (W)",
    "equalization": "Battery Equalization",
}

PRESET_NAMES = [
    "Quetta Winter Overvoltage Auto-Fix (Demo Moment)",
    "Quetta Home — 5 kW Voltronic / Veyron (Prog Map Demo)",
    "Lahore Home — 10 kW 3-Phase Hybrid with LFP",
    "Quetta Shop — 5 kW 3-Phase On-Grid",
    "Islamabad 1-Phase Export Blocker (NEPRA Cap)",
]


# The customer's supply phase in each preset (shown in the design basis even when the selected inverter differs).
PRESET_CONNECTION_PHASE = {
    "Quetta Winter Overvoltage Auto-Fix (Demo Moment)": "single_phase",
    "Quetta Home — 5 kW Voltronic / Veyron (Prog Map Demo)": "single_phase",
    "Lahore Home — 10 kW 3-Phase Hybrid with LFP": "three_phase",
    "Quetta Shop — 5 kW 3-Phase On-Grid": "three_phase",
    "Islamabad 1-Phase Export Blocker (NEPRA Cap)": "single_phase",
}


def _get_panel_options() -> dict[str, dict[str, Any] | None]:
    opts: dict[str, dict[str, Any] | None] = {"Preset Default (580W Baseline)": None}
    for spec in VERIFIED_PANELS.values():
        opts[spec["model"]] = spec
    return opts


def _get_inverter_options() -> dict[str, dict[str, Any] | None]:
    opts: dict[str, dict[str, Any] | None] = {"Preset / Auto-Select": None}
    for spec in VERIFIED_INVERTERS.values():
        opts[spec["model"]] = spec
    for spec in INVERTER_CATALOG:
        if spec["model"] not in opts:
            opts[spec["model"]] = spec
    return opts


def _run_preset_core(
    preset_name: str,
    module_override: dict[str, Any] | None = None,
    inverter_override: dict[str, Any] | None = None,
    battery_override: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run one of the 5 verified demo scenarios directly through solarsizer_engine."""
    mod = module_override or PANEL_580W
    # Any lead-acid chemistry (lead_acid, tubular, AGM, GEL) is priced per 12 V block; LFP per 51.2 V module.
    prices_for_bat = (
        PRICES_PKR_TUBULAR
        if (battery_override and str(battery_override.get("chemistry", "")).strip().upper() != "LFP")
        else PRICES_PKR
    )

    if preset_name == "Quetta Home — 5 kW Voltronic / Veyron (Prog Map Demo)":
        return run_design_pipeline(
            city=CITIES["Quetta"],
            module=mod,
            inverter_catalog=[inverter_override] if inverter_override else [INVERTER_CATALOG[5]],
            battery_spec=battery_override or BATTERY_LFP_51V,
            ampacity_table=AMPACITY_TABLE,
            prices=prices_for_bat,
            t_imp=55.0,
            t_exp=8.13,
            lengths_m=DEFAULT_LENGTHS_M,
            bill_kwh_month=750.0,
            sanctioned_load_kw=5.0,
            system_mode="hybrid",
            connection_phase="single_phase",
            export_wanted=False,
            forced_n_s=9,
            forced_n_strings=1,
            auto_fix=True,
        )
    if preset_name == "Quetta Winter Overvoltage Auto-Fix (Demo Moment)":
        return run_design_pipeline(
            city=CITIES["Quetta"],
            module=mod,
            inverter_catalog=[inverter_override] if inverter_override else [INVERTER_CATALOG[1]],
            battery_spec=battery_override or BATTERY_LFP_51V,
            ampacity_table=AMPACITY_TABLE,
            prices=prices_for_bat,
            t_imp=55.0,
            t_exp=8.13,
            lengths_m=DEFAULT_LENGTHS_M,
            bill_kwh_month=750.0,
            sanctioned_load_kw=5.0,
            system_mode="hybrid",
            connection_phase="single_phase",
            export_wanted=False,
            forced_n_s=9,
            forced_n_strings=1,
            auto_fix=True,
        )
    if preset_name == "Quetta Shop — 5 kW 3-Phase On-Grid":
        return run_design_pipeline(
            city=CITIES["Quetta"],
            module=mod,
            inverter_catalog=[inverter_override] if inverter_override else INVERTER_CATALOG,
            battery_spec=None,
            ampacity_table=AMPACITY_TABLE,
            prices=PRICES_PKR,
            t_imp=60.0,
            t_exp=8.13,
            lengths_m=DEFAULT_LENGTHS_M,
            bill_kwh_year=34.32 * 365.0,
            sanctioned_load_kw=7.0,
            system_mode="on_grid",
            grid_status="reliable",
            backup_needed=False,
            export_wanted=True,
            connection_phase="three_phase",
            profile="commercial",
            export_approved=True,
            approved_kw=5.0,
        )
    if preset_name == "Islamabad 1-Phase Export Blocker (NEPRA Cap)":
        return run_design_pipeline(
            city=CITIES["Islamabad"],
            module=mod,
            inverter_catalog=[inverter_override] if inverter_override else INVERTER_CATALOG,
            battery_spec=battery_override or BATTERY_LFP_51V,
            ampacity_table=AMPACITY_TABLE,
            prices=prices_for_bat,
            t_imp=55.0,
            t_exp=8.13,
            lengths_m=DEFAULT_LENGTHS_M,
            bill_kwh_year=45.0 * 365.0,
            sanctioned_load_kw=5.0,
            system_mode="hybrid",
            grid_status="frequent_outages",
            backup_needed=True,
            export_wanted=True,
            connection_phase="single_phase",
        )
    # Default: Lahore Home 10 kW 3-Phase Hybrid LFP
    return run_design_pipeline(
        city=CITIES["Lahore"],
        module=mod,
        inverter_catalog=[inverter_override] if inverter_override else INVERTER_CATALOG,
        battery_spec=battery_override or BATTERY_LFP_51V,
        ampacity_table=AMPACITY_TABLE,
        prices=prices_for_bat,
        t_imp=55.0,
        t_exp=8.13,
        lengths_m=DEFAULT_LENGTHS_M,
        bill_kwh_month=1050.0,
        h_bk=4.0,
        sanctioned_load_kw=12.0,
        system_mode="hybrid",
        grid_status="frequent_outages",
        backup_needed=True,
        export_wanted=True,
        connection_phase="three_phase",
        export_approved=True,
        approved_kw=10.0,
    )


def run_preset(
    preset_name: str,
    module_override: dict[str, Any] | None = None,
    inverter_override: dict[str, Any] | None = None,
    battery_override: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run a demo preset and record which city it was sized for (shown in the quote's design basis)."""
    res = _run_preset_core(
        preset_name,
        module_override=module_override,
        inverter_override=inverter_override,
        battery_override=battery_override,
    )
    city = (preset_name or "").split(" ")[0]
    if isinstance(res, dict) and city in CITIES:
        res["design_basis"] = {"city": city}
        if preset_name in PRESET_CONNECTION_PHASE:
            res["design_basis"]["phase"] = PRESET_CONNECTION_PHASE[preset_name]
    return res


def render_safety_strip(result: dict[str, Any]) -> None:
    """Render hard failures (red), missing inputs, primary blocker, auto-fixes (blue), required notes, and soft warnings."""
    status = result.get("status", "hard_fail")
    checks = result.get("checks", [])
    fixes = result.get("fixes_applied", [])
    missing = result.get("missing_inputs", [])
    primary_blocker_id = result.get("primary_blocker")
    other_issue_ids = result.get("other_issues", [])
    req_notes = result.get("required_notes", [])

    checks_by_id = {c["id"]: c for c in checks}
    hard_fails = [c for c in checks if c["severity"] == "hard" and not c["passed"]]
    soft_warns = [c for c in checks if c["severity"] == "soft" and not c["passed"]]

    if status == "ok":
        st.success("✅ **All Hard Engineering & Safety Checks Passed** — Verified quote unlocked.")
    elif status == "needs_input":
        if missing:
            st.warning("📋 **Design Paused — Required Engineering Inputs Missing**")
            missing_bullets = "\n".join(f"- `{item}`" for item in missing)
            st.markdown(f"Please provide the following required inputs before sizing can proceed:\n{missing_bullets}")
        else:
            st.error("🛑 **Design Paused — Customer Decision Required (Regulatory / Meter Limit)**")
            if primary_blocker_id and primary_blocker_id in checks_by_id:
                pb = checks_by_id[primary_blocker_id]
                st.error(
                    f"### 🛑 Primary Blocker — [{pb['id']}] {pb['name']}\n"
                    f"{pb['message']}  \n"
                    f"**Recommended Action:** {pb.get('fix') or 'Adjust inputs.'}"
                )
            if other_issue_ids:
                with st.expander(f"Other issues to resolve ({len(other_issue_ids)})", expanded=False):
                    for cid in other_issue_ids:
                        c = checks_by_id.get(cid)
                        if c:
                            st.warning(
                                f"**[{c['id']}] {c['name']}:** {c['message']}  \n"
                                f"*Recommended Fix:* {c.get('fix') or 'Review after resolving primary blocker.'}"
                            )
                        else:
                            st.write(f"- `{cid}`")
    else:
        st.error("🛑 **Hard Safety Failure — Quote Blocked Until Resolved**")

    for fix in fixes:
        details_parts = []
        if "old_panels" in fix and "new_panels" in fix:
            details_parts.append(
                f"Array updated: **{fix['old_panels']} → {fix['new_panels']} panels** "
                f"({fix.get('old_kwp', '?')} → {fix.get('new_kwp', '?')} kWp)"
            )
        if "old_units" in fix and "new_units" in fix:
            details_parts.append(f"Battery updated: **{fix['old_units']} → {fix['new_units']} units**")
        suffix = f"  \n*Before → After:* {' | '.join(details_parts)}" if details_parts else ""
        st.info(f"🔧 **Auto-Fix Applied ({fix['check_id']}):** {fix['action']}{suffix}")

    if not (status == "needs_input" and primary_blocker_id):
        for hf in hard_fails:
            st.error(f"**[{hf['id']}] {hf['name']}:** {hf['message']}  \n*Recommended Fix:* {hf.get('fix') or 'Adjust inputs.'}")

    for note in req_notes:
        st.warning(f"📌 **{note}**")

    for sw in soft_warns:
        st.warning(f"⚠️ **[{sw['id']}] {sw['name']}:** {sw['message']}  \n*Advisory:* {sw.get('fix') or 'Verify on site.'}")


def render_one_page_quote(
    result: dict[str, Any],
    bos_tier: str = "Standard",
    seller_config: dict[str, Any] | None = None,
) -> None:
    """Render the One-Page Verified Quote (strictly gated on status == 'ok')."""
    if result.get("status") != "ok":
        st.info("Quote is hidden until all hard safety and regulatory checks pass (`status == 'ok'`).")
        return

    d = result["design"]
    pv = d["pv"]
    inv = d["inverter"]
    strings = d["strings"]
    bat = d["battery"]
    bos = d["bos"]
    fin = d["financials"]

    try:
        capex_info = compute_adjusted_capex(fin, bos_tier=bos_tier, seller_config=seller_config, design=d)
    except ValueError as exc:  # an invalid custom shop price: say which line, never print a wrong total
        st.error(str(exc))
        return
    is_seller = capex_info["is_seller"]
    shop_name = (seller_config or {}).get("shop_name", "").strip() if is_seller else ""

    panel_w = int(round(pv.get("panel_p_mp", 580.0)))

    hdr_col, pdf_col = st.container(), st.container()  # heading, then a full-width PDF button (narrow panel)
    with hdr_col:
        heading = f"📄 {_md_safe(shop_name)} — Verified Quote" if shop_name else "📄 Verified Solar Quote"
        st.subheader(heading)
    with pdf_col:
        try:
            pdf_bytes = build_quote_pdf(result, bos_tier=bos_tier, seller_config=seller_config)
        except ValueError as exc:  # only an 'ok' design gets a PDF; say why instead of crashing
            st.info(str(exc))
            pdf_bytes = None
        if pdf_bytes is not None:
            st.download_button(
                label="📄 Download Quote (.pdf)",
                data=pdf_bytes,
                file_name=make_quote_filename(shop_name, "pdf"),
                mime="application/pdf",
                type="primary",
                width="stretch",
            )

    _basis = design_basis_text(result)
    if _basis:
        st.caption(_basis)

    c1, c2, c3, c4 = st.columns(4)
    _m = {"delta_color": "off", "delta_arrow": "off"}  # subtitles, not up/down changes
    c1.metric("PV", f"{strings['P_pv_real_final']:.2f} kWp", f"{strings['N_mod_final']} × {panel_w}W", **_m)
    # short type on the card (no cut-off text); the full model name is in the quote table and the PDF
    _inv_type = (("3-phase " if inv.get("phase") == "three_phase" else "1-phase ")
                 + str(inv.get("topology") or "hybrid").replace("_", "-"))
    c2.metric("Inverter", f"{inv['p_rated_kw']} kW", _inv_type, **_m)
    if bat:
        c3.metric("Battery", f"{bat['E_batt_real']:.2f} kWh", f"{bat['N_units']} units ({bat['chemistry']})", **_m)
    else:
        c3.metric("Battery", "None", "On-Grid", **_m)
    c4.metric("Payback", capex_info["payback_short"], (f"Yr-1: PKR {capex_info['S_1']:,.0f}" if capex_info.get("S_1") is not None else "Yr-1: N/A"), **_m)

    if is_seller:
        capex_line = f"**Custom Shop Quote Total:** PKR {capex_info['total_custom']:,.0f}"
    else:
        capex_line = (
            f"**Estimated Budgetary CAPEX (as of {fin['price_as_of']} | BOS Tier: {bos_tier}):** "
            f"PKR {capex_info['total_low']:,.0f} – PKR {capex_info['total_high']:,.0f}"
        )

    st.markdown(
        f"{capex_line}  \n"
        f"**{capex_info['payback_line']}**  \n"
        f"**String Configuration:** `{strings['N_strings']} string(s) × {strings['N_s']} panels` "
        f"(Cold $V_{{oc}}$: `{strings['V_oc_max_str']} V` | Hot $V_{{mp}}$: `{strings['V_mp_hot_str']} V` | DC/AC: `{strings['R_dc_ac']}`)  \n"
        f"**Expected Year-1 Generation:** `{pv['E_yr_1']:,.0f} kWh/yr` | **Estimated Roof Area:** `{pv['A_need']:.1f} m²`"
    )
    if fin.get("tariff_note"):
        st.caption(fin["tariff_note"])

    if capex_info["rows"]:
        exp_title = "💰 Itemized Shop Quotation (PKR)" if is_seller else "💰 Itemized Budgetary CAPEX Breakdown (PKR)"
        with st.expander(exp_title, expanded=True):
            capex_rows = []
            if is_seller:
                for r in capex_info["rows"]:
                    capex_rows.append({
                        "Component": r["label"],
                        "Qty": r["qty_str"],
                        "Unit Rate (PKR)": f"{r['custom_unit']:,.0f}",
                        "Line Total (PKR)": f"{r['custom_total']:,.0f}",
                    })
                capex_rows.append({
                    "Component": "Total Quoted Price",
                    "Qty": "—",
                    "Unit Rate (PKR)": "—",
                    "Line Total (PKR)": f"{capex_info['total_custom']:,.0f}",
                })
            else:
                for r in capex_info["rows"]:
                    capex_rows.append({
                        "Component": r["label"],
                        "Qty": r["qty_str"],
                        "Low (PKR)": f"{r['low']:,.0f}",
                        "High (PKR)": f"{r['high']:,.0f}",
                    })
                capex_rows.append({
                    "Component": "Total Budgetary CAPEX",
                    "Qty": "—",
                    "Low (PKR)": f"{capex_info['total_low']:,.0f}",
                    "High (PKR)": f"{capex_info['total_high']:,.0f}",
                })
            st.table(capex_rows)

    with st.expander("🔌 Cables & Protection (BOS Summary)", expanded=False):
        pv_c = bos["cables"]["pv"]
        ac_c = bos["cables"]["ac"]
        rows = [
            {"Circuit": "PV DC String", "Cable": f"{pv_c['mm2']} mm² H1Z2Z2-K", "Voltage Drop": f"{pv_c.get('vd_hot_pct', pv_c['vd_pct'])}% (hot day)", "Protection": f"{bos['protection']['pv_spd']['type']} ({bos['protection']['pv_spd']['ucpv_v']} V)"},
            {"Circuit": "AC Output", "Cable": f"{ac_c['mm2']} mm² Cu", "Voltage Drop": f"{ac_c['vd_pct']}%", "Protection": f"{bos['protection']['ac_breaker']['poles']}P {bos['protection']['ac_breaker']['rating_a']}A MCB + {bos['protection'].get('rcd_text', 'RCD')}"},
        ]
        if bos["cables"]["battery"]:
            bc = bos["cables"]["battery"]
            bb = bos["protection"]["bat_breaker"]
            rows.append({"Circuit": "Battery DC", "Cable": f"{bc['mm2']} mm² XLPE", "Voltage Drop": f"{bc['vd_pct']}%", "Protection": f"{bb['rating_a']}A {bb['type']} ({bb['breaking_ka']} kA)"})
        st.table(rows)
        if is_seller:
            st.caption("Safety Lock: Cable gauges, breaker ratings, and SPD ratings are engineering-locked.")
        else:
            st.caption(f"BOS Brand Tier: {BOS_TIER_LABELS.get(bos_tier, bos_tier)}")


def render_inverter_settings_card(result: dict[str, Any]) -> None:
    """Render the Inverter Settings Card (Voltronic Prog map or generic baseline card)."""
    if result.get("status") != "ok":
        return

    settings = result["design"]["settings"]
    card = settings.get("settings_card") or {}
    st.subheader("⚙️ Inverter Settings Card")

    if card.get("brand_map"):
        st.caption(
            "Engineering baseline for Voltronic/Axpert-based inverters. "
            "Installer must cross-check with physical equipment manuals prior to commissioning."
        )
        prog_map = card.get("program_map") or settings.get("voltronic_program_map", {})
        rows = [{"Program / Parameter": k, "Recommended Setting": str(v)} for k, v in prog_map.items()]
        st.table(rows)
        for card_note in card.get("notes") or []:
            st.caption(card_note)
    else:
        note = card.get("note") or (
            "Generic engineering baseline. Follow the inverter manufacturer's commissioning manual "
            "to enter the recommended values below."
        )
        st.info(note)
        rec_vals = card.get("recommended_values", {})
        if rec_vals:
            rows = [
                {
                    "Parameter": GENERIC_PARAM_LABELS.get(k, k.replace("_", " ").title()),
                    "Recommended Value": str(v),
                }
                for k, v in rec_vals.items()
            ]
            st.table(rows)


def render_checks_audit(result: dict[str, Any]) -> None:
    """Render expandable table of all engineering checks (C1.1-C8.6)."""
    with st.expander("🛡️ Engineering Verification Audit (All Checks)", expanded=False):
        rows = []
        for c in result.get("checks", []):
            icon = "✅" if c["passed"] else ("🛑" if c["severity"] == "hard" else "⚠️")
            rows.append({
                "Status": icon,
                "ID": c["id"],
                "Severity": c["severity"].upper(),
                "Check": c["name"],
                "Value": f"{c['value']} {c['unit']}".strip(),
                "Limit": f"{c['limit']} {c['unit']}".strip() if c["limit"] is not None else "—",
                "Details": c["message"],
            })
        st.dataframe(rows, width="stretch", hide_index=True)


# =============================================================================
# MAIN APP LAYOUT
# =============================================================================

AVATARS = {"assistant": "☀️", "user": "🏠"}
STARTERS = [
    ("Lahore home · 600 units · 4 h backup",
     "Lahore home, 3 phase, 600 units, hybrid, zero export, 4 hours backup, LFP"),
    ("Quetta shop · on-grid · net billing",
     "Quetta shop, 3 phase, on-grid, 900 units, net billing, sanctioned load 10 kW"),
    ("Multan · 5 kW system · 4 ghante backup",
     "Multan, 3 phase, hybrid, zero export, 4 ghante backup, LFP, 5 kW system hi design kar dein"),
]
HERO_HTML = """
<div class="ss-hero">
  <div class="ss-hero-top">
    <div class="ss-brand"><span class="ss-sun">☀</span> SolarSizer <span class="ss-ai">AI</span></div>
    <span class="ss-mode">__MODE__</span>
  </div>
  <div class="ss-tag">Verified rooftop solar for Pakistan — sized, safety‑checked and quoted in minutes.</div>
  <div class="ss-chips">
    <span>✓ 53 engineering checks</span><span>8 cities</span><span>1-page PDF quote</span>
    <span>English · Roman Urdu</span>
  </div>
</div>
"""
HOW_IT_WORKS_HTML = """
<div class="ss-steps">
  <div class="ss-step"><b>1</b><div><strong>Describe</strong><br>City, monthly units, backup. Type or tap.</div></div>
  <div class="ss-step"><b>2</b><div><strong>Engine checks</strong><br>Every number computed and safety-checked.</div></div>
  <div class="ss-step"><b>3</b><div><strong>Quote + settings</strong><br>One-page PDF and inverter settings card.</div></div>
</div>
<div class="ss-hint">Demo presets and Customer / Seller mode are in the sidebar (» at the top-left).</div>
"""
PANEL_EMPTY_HTML = """
<div class="ss-empty"><div class="ss-empty-ic">☀</div><div><strong>Your design will appear here</strong><br>
Saving, payback, the system and a one-page PDF quote, after a few answers in the chat.</div></div>
"""
APP_CSS = """
<style>
.block-container { padding-top: 2.2rem; max-width: 1100px; }
.ss-hero { background: linear-gradient(135deg, #1B365D 0%, #234B7E 60%, #2E5E99 100%); color: #fff;
  border-radius: 18px; padding: 20px 22px 16px; margin-bottom: 14px; box-shadow: 0 6px 20px rgba(27,54,93,.18); }
.ss-hero-top { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
.ss-brand { font-size: 1.65rem; font-weight: 750; letter-spacing: .2px; white-space: nowrap; }
.ss-sun { color: #FBBF24; margin-right: 2px; }
.ss-ai { background: #F59E0B; color: #1B365D; border-radius: 8px; padding: 0 8px; font-size: 1.1rem;
  vertical-align: middle; }
.ss-mode { background: rgba(255,255,255,.14); border: 1px solid rgba(255,255,255,.28); border-radius: 999px;
  padding: 3px 11px; font-size: .78rem; white-space: nowrap; }
.ss-tag { margin-top: 6px; font-size: .98rem; opacity: .92; }
.ss-chips { margin-top: 12px; display: flex; flex-wrap: wrap; gap: 8px; }
.ss-chips span { background: rgba(255,255,255,.12); border-radius: 999px; padding: 4px 11px; font-size: .8rem;
  white-space: nowrap; }
.ss-section { font-weight: 700; font-size: 1.05rem; line-height: 1.7; padding: 2px 0; }
.st-key-chat_head [data-testid="stMarkdownContainer"] p { margin: 0; }
.st-key-chat_head { flex-wrap: wrap; justify-content: space-between; row-gap: 12px; margin-bottom: 4px; }
[data-testid="stMetricDelta"] div, [data-testid="stMetricDelta"] { white-space: normal !important;
  overflow: visible !important; text-overflow: clip !important; }
[data-testid="stChatMessage"] { background: #FFFFFF; border: 1px solid rgba(148,163,184,.25);
  border-radius: 16px; border-top-left-radius: 6px; padding: 10px 14px; box-shadow: 0 1px 2px rgba(15,23,42,.06);
  max-width: 92%; }
[data-testid="stChatMessage"][aria-label="Chat message from user"],
[data-testid="stChatMessage"]:has([aria-label="Chat message from user"]) {
  flex-direction: row-reverse; margin-left: auto; background: #FEF3C7; border-color: #FCD34D;
  border-top-left-radius: 16px; border-top-right-radius: 6px; max-width: 85%; }
[data-testid="stChatMessage"][aria-label="Chat message from user"] [data-testid="stChatMessageContent"],
[data-testid="stChatMessage"]:has([aria-label="Chat message from user"]) [data-testid="stChatMessageContent"] {
  text-align: right; }
@media (prefers-color-scheme: dark) {
  [data-testid="stChatMessage"] { background: #152238; }
  [data-testid="stChatMessage"][aria-label="Chat message from user"],
  [data-testid="stChatMessage"]:has([aria-label="Chat message from user"]) { background: #3B2F12; border-color: #92400E; }
}
.rc { border-radius: 16px; overflow: hidden; border: 1px solid rgba(148,163,184,.30); margin: 4px 0 10px; }
.rc-hd { background: linear-gradient(135deg, #1B365D, #2E5E99); color: #fff; padding: 12px 14px; }
.rc-stop .rc-hd { background: linear-gradient(135deg, #7F1D1D, #B91C1C); }
.rc-k { font-size: .74rem; letter-spacing: .5px; opacity: .85; }
.rc-v { font-size: 1.35rem; font-weight: 800; line-height: 1.25; margin-top: 2px; }
.rc-s { font-size: .86rem; opacity: .9; margin-top: 3px; }
.rc-bd { padding: 6px 14px; }
.rc-row { display: flex; justify-content: space-between; gap: 12px; padding: 7px 0;
  border-bottom: 1px solid rgba(148,163,184,.22); font-size: .92rem; }
.rc-row:last-child { border-bottom: 0; }
.rc-row b { text-align: right; }
.rc-row span { white-space: nowrap; }
@media (max-width: 640px) {
  .rc-row { flex-direction: column; gap: 1px; padding: 6px 0; }
  .rc-row span { font-size: .8rem; opacity: .75; }
  .rc-row b { text-align: left; }
  .rc-v { font-size: 1.6rem; }
}
.rc-msg { font-size: .92rem; padding: 6px 0; }
.rc-stages { display: flex; flex-wrap: wrap; gap: 6px; padding: 10px 14px 2px; }
.rc-stages span { font-size: .74rem; font-weight: 600; border-radius: 999px; padding: 3px 9px; white-space: nowrap; }
.rc-stages .st-ok { background: rgba(22,163,74,.14); color: #15803D; }
.rc-stages .st-note { background: rgba(245,158,11,.18); color: #B45309; }
.rc-stages .st-stop { background: rgba(220,38,38,.15); color: #B91C1C; }
@media (prefers-color-scheme: dark) { .rc-stages .st-ok { color: #4ADE80; } .rc-stages .st-note { color: #FBBF24; }
  .rc-stages .st-stop { color: #F87171; } }
.rc-fix { margin: 8px 14px 0; padding: 8px 10px; border-radius: 10px; background: rgba(22,163,74,.12);
  border: 1px solid rgba(22,163,74,.35); font-size: .84rem; line-height: 1.4; }
.rc-notes { margin: 0 14px 8px; padding: 8px 10px; border-radius: 10px; background: rgba(245,158,11,.12);
  border: 1px solid rgba(245,158,11,.35); font-size: .84rem; line-height: 1.4; }
.rc-note { margin-top: 4px; }
.rc-note::before { content: "⚠ "; }
.rc-why { padding: 8px 14px 12px; font-size: .86rem; opacity: .9; border-top: 1px solid rgba(148,163,184,.22); }
[class*="st-key-rc_actions"] { display: grid !important; grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px; width: 100%; }
[class*="st-key-rc_actions"] > div { width: 100% !important; min-width: 0 !important; }
[class*="st-key-rc_actions"] button, [class*="st-key-rc_actions"] a { min-height: 44px; border-radius: 12px;
  width: 100% !important; justify-content: center; white-space: nowrap; }
.st-key-starters button { min-height: 46px; border-radius: 999px; font-weight: 600; border: 1.5px solid #F59E0B; }
.st-key-starters { gap: 0.55rem; }
.ss-steps { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; margin-top: 6px; }
.ss-step { display: flex; gap: 10px; align-items: flex-start; border: 1px solid rgba(148,163,184,.30);
  border-radius: 14px; padding: 12px; font-size: .88rem; line-height: 1.35; }
.ss-step b { background: #F59E0B; color: #1B365D; border-radius: 999px; min-width: 26px; height: 26px;
  display: inline-flex; align-items: center; justify-content: center; }
.ss-hint { margin-top: 10px; font-size: .82rem; opacity: .75; }
.ss-empty { display: flex; gap: 12px; align-items: center; border: 1.5px dashed rgba(148,163,184,.45);
  border-radius: 16px; padding: 16px; margin-bottom: 12px; font-size: .92rem; line-height: 1.4; }
.ss-empty-ic { font-size: 1.6rem; color: #F59E0B; width: 46px; height: 46px; border-radius: 12px;
  background: rgba(245,158,11,.14); display: flex; align-items: center; justify-content: center; flex: 0 0 46px; }
@media (min-width: 641px) {
  .block-container { max-width: 1320px; }
  .st-key-rc_chat { display: none !important; }
  .ss-steps { grid-template-columns: 1fr; }
  [data-testid="stColumn"]:has(.st-key-rc_panelcard), [data-testid="stColumn"]:has(.ss-empty) {
    position: sticky; top: 3.2rem; align-self: flex-start; }
}
@media (max-width: 640px) {
  .st-key-rc_panelcard, .st-key-rc_note { display: none !important; }
  [data-testid="stChatMessage"] { max-width: 100%; padding: 8px 10px; gap: 8px; }
  [data-testid="stChatMessage"] [data-testid^="stChatMessageAvatar"] { width: 28px; height: 28px; }
}
[data-testid="stMetric"] { border: 1px solid rgba(148,163,184,.30); border-radius: 14px; padding: 10px 12px; }
/* the quote's four figures: always 2 x 2 (the design panel is narrow on a desktop, a phone is narrow) */
[data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] [data-testid="stMetric"]):not(:has(.st-key-chat_head)) {
  display: grid !important; grid-template-columns: 1fr 1fr; gap: 10px; }
[data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] [data-testid="stMetric"]):not(:has(.st-key-chat_head)) > [data-testid="stColumn"] {
  width: auto !important; min-width: 0 !important; }
[data-testid="stMetricValue"] { font-size: 1.45rem !important; }
[data-testid="stMetricValue"] div, [data-testid="stMetricValue"] { overflow: visible !important;
  text-overflow: clip !important; white-space: nowrap; }
@media (max-width: 640px) {
  .ss-hero { padding: 12px 14px 10px; border-radius: 14px; margin-bottom: 8px; }
  .ss-brand { font-size: 1.25rem; } .ss-tag { font-size: .84rem; margin-top: 3px; }
  .ss-chips { flex-wrap: wrap; gap: 6px; margin-top: 8px; }
  .ss-chips span:nth-child(4) { display: none; }
  .ss-chips span { font-size: .72rem; padding: 3px 9px; }
  .ss-mode { font-size: .7rem; padding: 2px 8px; }
  .st-key-starters button { min-height: 44px; }
  .ss-steps { grid-template-columns: 1fr; }

  .block-container { padding-top: 1.4rem; }
}
</style>
"""


APP_URL = "https://solarsizer-ai.streamlit.app"


STAGE_NAMES = {"C1": "Load", "C2": "Panels", "C3": "Strings", "C4": "Inverter", "C5": "Battery",
               "C6": "Cables", "C7": "Cost", "C8": "Settings"}


def check_stages(checks: list[dict[str, Any]]) -> list[tuple[str, str]]:
    """The engine's 8 stages with their state from the real checks: ok, note (a soft advisory) or stop (hard fail)."""
    out = []
    for key, name in STAGE_NAMES.items():
        group = [c for c in checks if str(c.get("id", "")).split(".")[0] == key]
        if not group:
            continue
        if any(c.get("severity") == "hard" and not c.get("passed") for c in group):
            state = "stop"
        elif any(c.get("severity") == "soft" and not c.get("passed") for c in group):
            state = "note"
        else:
            state = "ok"
        out.append((name, state))
    return out


def result_card_data(result: dict[str, Any], bos_tier: str = "Standard",
                     seller_config: dict[str, Any] | None = None) -> dict[str, Any]:
    """Figures for the in-chat result card, from the same functions as the quote and the PDF (never recomputed)."""
    checks = result.get("checks") or []
    out: dict[str, Any] = {
        "status": result.get("status"),
        "n_checks": len(checks),
        "n_pass": sum(1 for c in checks if c.get("passed")),
        "n_adv": sum(1 for c in checks if c.get("severity") == "soft" and not c.get("passed")),
        "basis": design_basis_text(result).removeprefix("Designed for: "),
        "n_hard": sum(1 for c in checks if c.get("severity") == "hard"),
        "hard_pass": sum(1 for c in checks if c.get("severity") == "hard" and c.get("passed")),
        "stages": check_stages(checks),
        "fixes": [str(f.get("action")) for f in (result.get("fixes_applied") or []) if f.get("action")],
    }
    if result.get("status") != "ok":
        blocker = result.get("primary_blocker")
        rec = next((c for c in checks if c.get("id") == blocker), None)
        if rec is None:
            rec = next((c for c in checks if c.get("severity") == "hard" and not c.get("passed")), None) or {}
        out.update(block_name=rec.get("name") or "A required check did not pass",
                   block_msg=rec.get("message") or "", block_fix=rec.get("fix") or "")
        return out
    d = result["design"]
    try:
        capex = compute_adjusted_capex(d["financials"], bos_tier=bos_tier, seller_config=seller_config, design=d)
    except ValueError as exc:
        out.update(status="price_error", block_name="Check the shop prices", block_msg=str(exc), block_fix="")
        return out
    strings, inv, bat = d["strings"], d["inverter"], d.get("battery")
    panel_w = int(round(d["pv"].get("panel_p_mp", 580.0)))
    out.update(
        saving=capex.get("S_1"), payback=capex["payback_short"], is_seller=capex["is_seller"],
        cost=(f"PKR {capex['total_custom']:,.0f}" if capex["is_seller"]
              else f"PKR {capex['total_low']:,.0f} – {capex['total_high']:,.0f}"),
        panels=f"{strings['N_mod_final']} × {panel_w} W = {strings['P_pv_real_final']:.2f} kWp",
        inverter=(f"{inv['p_rated_kw']:g} kW " + ("3-phase " if inv.get("phase") == "three_phase" else "1-phase ")
                  + str(inv.get("topology") or "hybrid").replace("_", "-")),
        battery=(f"{bat['N_units']} × {'Lithium (LFP)' if str(bat.get('chemistry')).upper() == 'LFP' else 'Tubular'}"
                 f" = {bat['E_batt_real']:.2f} kWh" if bat else "None (on-grid)"),
    )
    # What the customer must know or act on, never hidden behind a click (same lines as the PDF).
    notes = [str(n) for n in (result.get("required_notes") or []) if n]
    notes += [re.sub(r"^\[C\d+\.\d+\]\s*", "", a) for a in customer_advisories(result)]
    if bat is None and inv.get("topology") == "on_grid":
        notes.append(ONGRID_OUTAGE_NOTE)
    out["notes"] = notes
    return out


def result_card_html(c: dict[str, Any]) -> str:
    """The result as one card: saving first, then the system, the honest check count and what it was sized for."""
    e = _html.escape
    if c.get("n_hard") and c.get("hard_pass") == c.get("n_hard"):
        checks = f"All {c['n_hard']} hard checks passed"
    else:
        checks = f"{c.get('hard_pass', 0)} of {c.get('n_hard', 0)} hard checks passed"
    if c.get("n_adv"):
        checks += f" · {c['n_adv']} advisor{'y' if c['n_adv'] == 1 else 'ies'}"
    sym = {"ok": "✓", "note": "!", "stop": "✕"}
    stages = "".join(f"<span class='st-{st}'>{i}&nbsp;{e(n)}&nbsp;{sym[st]}</span>"
                     for i, (n, st) in enumerate(c.get("stages") or [], 1))
    stages = f"<div class='rc-stages'>{stages}</div>" if stages else ""
    fixes = "".join(f"<div class='rc-fix'><b>Engine auto-fix:</b> {e(f)}</div>" for f in c.get("fixes") or [])
    if c["status"] != "ok":
        fix = f"<div class='rc-why'><b>What to change:</b> {e(c['block_fix'])}</div>" if c.get("block_fix") else ""
        return (f"<div class='rc rc-stop'><div class='rc-hd'><div class='rc-k'>DESIGN STOPPED BEFORE A QUOTE</div>"
                f"<div class='rc-v'>Needs a change</div><div class='rc-s'>{e(c['block_name'])}</div></div>"
                f"{stages}<div class='rc-bd'><div class='rc-msg'>{e(c['block_msg'])}</div></div>{fix}</div>")
    has_saving = isinstance(c.get("saving"), (int, float))
    label = "SAVES EVERY YEAR" if has_saving else "YOUR VERIFIED DESIGN"
    head = f"PKR {c['saving']:,.0f}" if has_saving else "Ready to quote"
    cost_label = "Quote total" if c.get("is_seller") else "Cost"
    rows = [("Solar panels", c["panels"]), ("Inverter", c["inverter"]), ("Battery", c["battery"]),
            ("Safety checks", checks)]
    body = "".join(f"<div class='rc-row'><span>{e(k)}</span><b>{e(v)}</b></div>" for k, v in rows)
    notes = "".join(f"<div class='rc-note'>{e(n)}</div>" for n in c.get("notes") or [])
    notes = f"<div class='rc-notes'><b>Please note</b>{notes}</div>" if notes else ""
    return (f"<div class='rc'><div class='rc-hd'><div class='rc-k'>{label}</div>"
            f"<div class='rc-v'>{e(head)}</div>"
            f"<div class='rc-s'>Payback {e(c['payback'])}</div>"
            f"<div class='rc-s'>{cost_label} {e(c['cost'])}</div></div>"
            f"{stages}{fixes}<div class='rc-bd'>{body}</div>{notes}"
            f"<div class='rc-why'><b>Sized for:</b> {e(c['basis'])}</div></div>")


def share_summary_url(c: dict[str, Any]) -> str:
    """A WhatsApp link with a short text summary (WhatsApp cannot attach the PDF this way)."""
    parts = [f"SolarSizer AI design: {c['basis']}."]
    if c["status"] == "ok":
        parts.append(f"Panels {c['panels']}; inverter {c['inverter']}; battery {c['battery']}.")
        if isinstance(c.get("saving"), (int, float)):
            parts.append(f"Saves about PKR {c['saving']:,.0f} a year; payback {c['payback']}; cost {c['cost']}.")
    parts.append(f"Try it: {APP_URL}")
    return "https://wa.me/?text=" + _urlquote(" ".join(parts))


def render_result_card_block(result: dict[str, Any], bos_tier: str, seller_config: dict[str, Any] | None,
                             where: str) -> None:
    """The result card plus its two actions (PDF quote, Share)."""
    card = result_card_data(result, bos_tier=bos_tier, seller_config=seller_config)
    st.markdown(result_card_html(card), unsafe_allow_html=True)
    with st.container(horizontal=True, key=f"rc_actions_{where}"):
        if card["status"] == "ok":
            try:
                pdf = build_quote_pdf(result, bos_tier=bos_tier, seller_config=seller_config)
            except ValueError:
                pdf = None
            if pdf is not None:
                shop = (seller_config or {}).get("shop_name", "").strip() if card.get("is_seller") else ""
                st.download_button("PDF quote", data=pdf, file_name=make_quote_filename(shop, "pdf"),
                                   mime="application/pdf", type="primary", key=f"rc_pdf_{where}",
                                   icon=":material/download:")
        st.link_button("Share", share_summary_url(card), icon=":material/share:")


_NOTE_PREFIXES = ("Note:", "Aap ne humein", "You left these")


def render_result_message(msg: dict[str, Any], result: dict[str, Any], bos_tier: str,
                          seller_config: dict[str, Any] | None) -> None:
    """The assistant turn that produced the current design: its notes, the result card, PDF + share, full reply."""
    text = str(msg.get("content", ""))
    notes = [p for p in text.split("\n\n") if p.strip().startswith(_NOTE_PREFIXES)]
    for p in notes:
        st.markdown(p)
    with st.container(key="rc_chat"):  # phone: the card in the chat
        render_result_card_block(result, bos_tier, seller_config, "chat")
    with st.container(key="rc_note"):  # desktop: the card is in the design panel
        st.markdown("Your design is ready — see **Your design** on the right.")
    if text.strip() and not msg.get("source") == "preset":
        with st.expander("Assistant's full reply"):
            st.markdown(text)
    elif text.strip():
        st.caption(text)


def render_design_panel(result: dict[str, Any] | None, bos_tier: str, seller_config: dict[str, Any] | None,
                        is_seller_mode: bool, now_sig: tuple) -> None:
    """The design panel (right column on a desktop, below the chat on a phone): the result card, then the full
    quote, the inverter settings and every check in tabs; before a design, how it works."""
    if result is None:
        st.markdown(PANEL_EMPTY_HTML + HOW_IT_WORKS_HTML, unsafe_allow_html=True)
        return
    _sig = st.session_state.get("run_signature")
    if _sig is not None and _sig[0] == "chat":
        if _sig[1:] != now_sig[1:]:
            st.info("This design came from the chat. Sidebar equipment changes apply to demo presets only - "
                    "describe the change in the chat box at the bottom to update this design.")
    elif _sig is not None and _sig != now_sig:
        st.warning("Sidebar selections changed since the last run. Press Run to update this quote.")
    with st.container(key="rc_panelcard"):  # desktop only (on a phone the card sits in the chat)
        st.markdown("<div class='ss-section'>Your design</div>", unsafe_allow_html=True)
        render_result_card_block(result, bos_tier, seller_config, "panel")
    tab_q, tab_s, tab_c = st.tabs(["Quote", "Inverter settings", "All checks"])
    with tab_q:
        render_safety_strip(result)
        render_one_page_quote(result, bos_tier=bos_tier, seller_config=seller_config)
    with tab_s:
        render_inverter_settings_card(result)
    with tab_c:
        render_checks_audit(result)


def _render_starters(turn: int) -> str | None:
    """Example requests on an empty chat: one tap starts a full design (read like the customer's own words)."""
    with st.container(key="starters"):
        st.caption("Try an example, or type your own below:")
        for i, (label, text) in enumerate(STARTERS):
            if st.button(label, key=f"starter_{turn}_{i}", width="stretch"):
                return text
    return None


CHAT_LANGUAGES = {"Auto": "auto", "English": "en", "Roman Urdu": "ru"}
WELCOME_TEXT = {
    "ru": ("Assalam-o-Alaikum! Main **SolarSizer\u00a0AI** hoon. "
           "Apna shehar (city), mahana bijli ka bill (units) ya appliances, aur backup ki zaroorat batayein."),
    "en": ("Assalam-o-Alaikum! I am **SolarSizer\u00a0AI**. "
           "Tell me your city, monthly electricity units (from the bill) or appliances, and whether you need backup."),
}
CHAT_PLACEHOLDER = {
    "auto": "e.g. Quetta, 600 units, 4 h backup",
    "en": "e.g. Lahore, 600 units, 4 h backup",
    "ru": "Maslan: Quetta, 600 units, 4 ghante",
}


QUICK_REPLY_CSS_TEMPLATE = """
<style>
.st-key-qr_card { border: 1px solid rgba(128,128,128,0.35); border-radius: 14px; padding: 14px 14px 6px 14px; }
.st-key-qr_card [data-testid="stElementContainer"], .st-key-qr_card [data-testid="stButtonGroup"] {
    width: 100% !important; max-width: 100% !important; }
.st-key-qr_card [data-testid="stButtonGroup"] > div {
    display: grid !important; grid-template-columns: repeat(__COLS__, minmax(0, 1fr)) !important;
    gap: 10px !important; width: 100% !important; max-width: 100% !important; }
.st-key-qr_card [data-testid="stButtonGroup"] button {
    min-height: 44px; width: 100%; justify-content: center; text-align: center; font-size: 0.95rem;
    padding: 4px 8px; white-space: normal; line-height: 1.15; margin: 0; }
.st-key-qr_card [data-testid="stButtonGroup"] button { border-radius: 999px; border: 1.5px solid #F59E0B;
  font-weight: 600; }
.st-key-qr_card [data-testid="stButtonGroup"] button:last-child { border-style: dashed; border-color: #94A3B8; }
.st-key-qr_card [data-testid="stFormSubmitButton"] button { min-height: 48px; }
.qr-known { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 8px; }
.qr-known span { font-size: .78rem; font-weight: 600; border-radius: 999px; padding: 3px 10px; white-space: nowrap;
  background: rgba(27,54,93,.10); color: #1B365D; }
@media (prefers-color-scheme: dark) { .qr-known span { background: rgba(148,163,184,.18); color: #E2E8F0; } }
.st-key-qr_card [data-testid="stTextInput"] input { min-height: 48px; font-size: 1rem; }
</style>
"""


def _render_quick_reply_card(options: list[dict[str, Any]], turn: int) -> tuple[str | None, str]:
    """The next open question as one card with large, evenly spaced tap options (one question at a time keeps the
    targets big on a phone); its last option opens a box for the customer's own value. Returns (text, source)."""
    group = options[0]
    own = group.get("own_label") or ""
    ru = bool(group.get("roman_urdu"))
    labels = [label for label, _ in group["choices"]] + ([own] if own else [])
    # 3 per row for short answers, 2 per row when an answer is longer, so no label wraps needlessly on a phone.
    cols = 3 if max(len(x) for x in labels) <= 11 else 2
    st.markdown(QUICK_REPLY_CSS_TEMPLATE.replace("__COLS__", str(cols)), unsafe_allow_html=True)
    with st.container(key="qr_card"):
        known = group.get("known") or []
        if known:
            suffix = {"Monthly units": " units/month", "Yearly units": " units/year", "Appliances": " appliances",
                      "Backup": " backup", "Battery": " battery"}
            def _fmt(k: str, v: str) -> str:  # "LFP (our choice)" -> "LFP battery (our choice)"
                base, _, note = v.partition(" (")
                return base + suffix.get(k, "") + (f" ({note}" if note else "")
            st.markdown("<div class='qr-known'>" + "".join(
                f"<span>✓ {_html.escape(_fmt(k, v))}</span>" for k, v in known) + "</div>", unsafe_allow_html=True)
        n = len(options)
        step = (f"{n} sawal baqi" if ru else f"{n} questions left") if n > 1 else ("Aakhri sawal" if ru else "Last question")
        st.markdown(f"**{group['title']}** &nbsp;<span style='color:#6c757d;font-size:0.85rem'>{step}</span>",
                    unsafe_allow_html=True)
        pick = st.pills(group["title"], labels, selection_mode="single", label_visibility="collapsed",
                        key=f"qr_{turn}_{group['field']}")
        if pick and pick == own:
            with st.form(key=f"qr_form_{turn}_{group['field']}", border=False, clear_on_submit=True):
                hint = group.get("own_hint") or ""
                val = st.text_input(group["title"], label_visibility="collapsed",
                                    placeholder=(f"Maslan: {hint}" if ru else f"e.g. {hint}") if hint else "")
                sent = st.form_submit_button("Bhejein ➤" if ru else "Send ➤", width="stretch", type="primary")
            if sent and val and val.strip():
                text = own_answer_text(group["field"], val, ru) if own_answer_text else val.strip()
                return text, "typed"
            return None, "tap"
        st.caption("Galat tap? Chat mein sahi jawab likh dein." if ru else "Wrong tap? Type the right answer in the chat.")
    if pick:
        return dict(group["choices"]).get(pick), "tap"
    return None, "tap"


def main() -> None:
    st.set_page_config(
        page_title="SolarSizer-AI",
        page_icon="☀️",
        layout="wide",
        initial_sidebar_state="collapsed",
    )

    if "messages" not in st.session_state:
        st.session_state.messages = [{"role": "assistant", "content": WELCOME_TEXT["ru"], "welcome": True}]
    if "latest_result" not in st.session_state:
        st.session_state.latest_result = None
    if "active_preset" not in st.session_state:
        st.session_state.active_preset = PRESET_NAMES[0]

    panel_options = _get_panel_options()
    inverter_options = _get_inverter_options()

    # Detect active battery chemistry so Seller Mode defaults match LFP vs Tall Tubular
    active_bat_chem = "LFP"
    if (
        st.session_state.latest_result
        and st.session_state.latest_result.get("design")
        and st.session_state.latest_result["design"].get("battery")
    ):
        active_bat_chem = str(st.session_state.latest_result["design"]["battery"].get("chemistry", "LFP")).upper()

    # --- Sidebar: Mode Toggle, Demo Presets, Equipment Customizer & Seller Prices ---
    with st.sidebar:
        st.title("☀️ SolarSizer-AI")
        st.caption("Deterministic Solar Engineering + Bilingual Assistant")
        if _smart_chat_on():
            st.success("⚡ Smart chat: on")
        elif BACKEND_AVAILABLE:
            st.info("💬 Chat: basic mode (no AI key set - it follows fixed rules)")
        else:
            st.info("🧪 Demo mode: the chat picks a preset by keywords")

        st.divider()
        app_mode = st.radio(
            "Workspace Mode",
            ["👤 Customer Mode", "🏪 Seller / Installer Mode"],
            index=0,
        )
        is_seller_mode = app_mode.startswith("🏪")

        st.divider()
        st.subheader("Quick Demo Presets")
        preset = st.selectbox(
            "Choose a verified scenario:",
            PRESET_NAMES,
            index=PRESET_NAMES.index(st.session_state.active_preset)
            if st.session_state.active_preset in PRESET_NAMES else 0,
        )

        # Equipment & BOS Customizer (available in both modes; expanded by default only when user opens it)
        bos_tier = "Standard"
        with st.expander("🔧 Customize Equipment & BOS Tier", expanded=False):
            st.caption("Swap verified hardware and re-run all 8 engineering & safety stages live.")
            panel_label = st.selectbox("Solar Panel", list(panel_options.keys()))
            inv_label = st.selectbox("Inverter", list(inverter_options.keys()))
            bat_choice = st.selectbox(
                "Battery Type",
                [
                    "Preset Default",
                    "LFP 51.2V 100Ah (Phoenix RLR-5.1-X1)",
                    "Tall Tubular 12V 200Ah (Osaka TA-2000 @ 50% DoD)",
                ],
            )
            if not is_seller_mode:
                bos_tier = st.select_slider(
                    "BOS Quality Tier (Breakers, SPDs, Cables)",
                    options=["Economy", "Standard", "Premium"],
                    value="Standard",
                )
                st.caption(BOS_TIER_LABELS[bos_tier])

            sel_panel = panel_options[panel_label]
            sel_inverter = inverter_options[inv_label]
            sel_battery = None
            if bat_choice.startswith("LFP"):
                sel_battery = BATTERY_LFP_51V
            elif bat_choice.startswith("Tall Tubular"):
                sel_battery = BATTERY_TUBULAR_12V

        # Seller / Installer Mode Custom Pricing & Shop Branding
        seller_config: dict[str, Any] | None = None
        if is_seller_mode:
            is_tubular = active_bat_chem in ("LEAD_ACID", "TUBULAR", "AGM", "GEL")
            bat_default = 57000 if is_tubular else 265000
            bat_label = "Battery (PKR / 12V Tubular unit)" if is_tubular else "Battery (PKR / 51.2V LFP unit)"
            with st.expander("🏪 Shop Branding & Custom Prices (PKR)", expanded=True):
                shop_name = st.text_input("Shop / Company Name", value="", max_chars=60, placeholder="e.g., Quetta Solar Solutions")
                shop_contact = st.text_input("Phone / City (optional)", value="", max_chars=80, placeholder="e.g., 0300-XXXXXXX | Quetta")
                st.caption("Customize unit rates (PKR) — CAPEX & PDF quote update instantly:")
                st.caption("PDF prints English / Roman letters only (Urdu script is left out).")
                p_panel = st.number_input("Panel (PKR / panel)", min_value=5000, max_value=100000, value=19750, step=250)
                p_inv = st.number_input("Inverter (PKR / unit)", min_value=50000, max_value=2000000, value=310000, step=5000)
                p_bat = st.number_input(bat_label, min_value=15000, max_value=1000000, value=bat_default, step=2500, key=f"seller_bat_{active_bat_chem}")
                p_struct = st.number_input("Structure (PKR / kWp)", min_value=3000, max_value=50000, value=14000, step=500)
                p_bos = st.number_input("BOS, Cables & Protection (PKR)", min_value=10000, max_value=500000, value=80000, step=2500)
                p_labour = st.number_input("Installation & Commissioning (PKR)", min_value=10000, max_value=300000, value=55000, step=2500)
                # Every shown price must be above 0 (the quote refuses a zero line).
                p_netm = st.number_input("Net Meter / DISCO Fee (PKR)", min_value=1, max_value=500000, value=160000, step=5000)
                seller_config = {
                    "enabled": True,
                    "shop_name": shop_name,
                    "shop_contact": shop_contact,
                    "prices": {
                        "panel_unit": p_panel,
                        "inverter": p_inv,
                        "battery_unit": p_bat,
                        "structure_per_kwp": p_struct,
                        "bos_lump": p_bos,
                        "labour": p_labour,
                        "net_meter": p_netm,
                    },
                }

        run_label = "▶ Run Selected Scenario" if not is_seller_mode else "▶ Run Selected Scenario (Seller)"
        if st.button(run_label, width="stretch", type="primary"):
            st.session_state.active_preset = preset
            st.session_state.run_signature = (preset, panel_label, inv_label, bat_choice)
            res = run_preset(
                preset,
                module_override=sel_panel,
                inverter_override=sel_inverter,
                battery_override=sel_battery,
            )
            st.session_state.latest_result = res
            # Marked as a preset run: the chat intake never reads a preset's name as the customer's own words.
            st.session_state.messages.append({"role": "user", "content": f"Run preset: {preset}", "source": "preset"})
            status_msg = (
                f"Design complete for **{preset}** (`status: {res['status']}`). "
                "See the Safety Strip, One-Page Quote (with PDF download), and Inverter Settings Card below."
            )
            st.session_state.messages.append({"role": "assistant", "content": status_msg, "source": "preset",
                                              "has_result": True})
            st.session_state.quick_options = []
            st.rerun()  # re-render so Seller battery rate and report match the new result

        if st.button("🗑️ Clear Chat", width="stretch"):
            st.session_state.messages = st.session_state.messages[:1]
            st.session_state.latest_result = None
            st.session_state.quick_options = []
            st.rerun()

    # --- Header ---
    mode_tag = "Seller Mode" if is_seller_mode else ("Live AI" if _smart_chat_on() else ("Basic chat" if BACKEND_AVAILABLE else "Demo mode"))
    st.markdown(APP_CSS, unsafe_allow_html=True)
    st.markdown(HERO_HTML.replace("__MODE__", mode_tag), unsafe_allow_html=True)

    # --- Stacked Layout (Phone-Friendly: Chat above, Report below) ---
    # Desktop: chat on the left, the design panel on the right (stacked on phones).
    _col_chat, _col_panel = st.columns([1.12, 1], gap="large")
    with _col_chat:
        with st.container(key="chat_head", horizontal=True, vertical_alignment="center"):
            st.markdown("<div class='ss-section'>Chat with the assistant</div>", unsafe_allow_html=True)
            _lang_label = st.segmented_control("Reply language", list(CHAT_LANGUAGES), default="Auto", key="chat_lang",
                                               label_visibility="collapsed",
                                               help="Auto replies in the language you type. Tap options stay in English.")
        _lang = CHAT_LANGUAGES.get(_lang_label or "Auto", "auto")
        _all_msgs = st.session_state.messages
        _recent_n = 6
        if len(_all_msgs) > _recent_n:
            with st.expander(f"Earlier messages ({len(_all_msgs) - _recent_n})", expanded=False):
                for msg in _all_msgs[:-_recent_n]:
                    with st.chat_message(msg["role"], avatar=AVATARS.get(msg["role"])):
                        st.markdown(msg["content"])
        _res_idx = max((i for i, m in enumerate(_all_msgs) if m.get("has_result")), default=None)
        _latest = st.session_state.get("latest_result")
        for i, msg in enumerate(_all_msgs):
            if i < len(_all_msgs) - _recent_n:
                continue
            with st.chat_message(msg["role"], avatar=AVATARS.get(msg["role"])):
                if msg.get("welcome"):  # the greeting follows the language switch
                    st.markdown(WELCOME_TEXT["en" if _lang == "en" else "ru"])
                elif i == _res_idx and _latest is not None:  # the current design as a card inside the chat
                    render_result_message(msg, _latest, bos_tier, seller_config)
                else:
                    st.markdown(msg["content"])

        # st.chat_input at top level is pinned to the bottom of the screen on desktop and mobile,
        # so all on-screen wording refers to "the chat box at the bottom of the screen".
        # Tap options for the bot's open questions: a tap is sent exactly like a typed reply.
        tapped, tapped_source = None, "tap"
        if not any(m.get("role") == "user" for m in _all_msgs):
            _starter = _render_starters(len(_all_msgs))
            if _starter:
                tapped, tapped_source = _starter, "typed"  # an example request, read like the customer's own words
        _opts = st.session_state.get("quick_options") or []
        if _opts and _all_msgs and _all_msgs[-1].get("role") == "assistant":
            tapped, tapped_source = _render_quick_reply_card(_opts, len(_all_msgs))

    user_prompt = st.chat_input(CHAT_PLACEHOLDER[_lang])
    _source = None
    if not user_prompt and tapped:
        user_prompt, _source = tapped, tapped_source
    if user_prompt:
        _msg = {"role": "user", "content": user_prompt}
        if _source == "tap":
            _msg["source"] = "tap"  # a tapped option: not the customer's own wording (language check)
        st.session_state.messages.append(_msg)
        with st.chat_message("user", avatar=AVATARS["user"]):
            st.markdown(user_prompt)

        st.session_state.quick_options = []
        _made_result = False
        if BACKEND_AVAILABLE and chat_turn_with_options is not None:
            reply_text, pipeline_result, st.session_state.quick_options = chat_turn_with_options(
                user_prompt, st.session_state.messages, language=_lang
            )
            if pipeline_result is not None:
                st.session_state.latest_result = pipeline_result
                st.session_state.run_signature = ("chat", panel_label, inv_label, bat_choice)
                _made_result = True
        elif BACKEND_AVAILABLE and chat_backend_turn is not None:
            reply_text, pipeline_result = chat_backend_turn(
                user_prompt, st.session_state.messages
            )
            if pipeline_result is not None:
                st.session_state.latest_result = pipeline_result
                st.session_state.run_signature = ("chat", panel_label, inv_label, bat_choice)
                _made_result = True
        else:
            lower = user_prompt.lower()
            if "quetta" in lower and ("shop" in lower or "dukan" in lower or "on-grid" in lower):
                chosen = "Quetta Shop — 5 kW 3-Phase On-Grid"
            elif "quetta" in lower:
                chosen = "Quetta Winter Overvoltage Auto-Fix (Demo Moment)"
            elif "islamabad" in lower or "5 kw" in lower or "single" in lower:
                chosen = "Islamabad 1-Phase Export Blocker (NEPRA Cap)"
            else:
                chosen = "Lahore Home — 10 kW 3-Phase Hybrid with LFP"
            st.session_state.active_preset = chosen
            st.session_state.run_signature = (chosen, panel_label, inv_label, bat_choice)
            res = run_preset(
                chosen,
                module_override=sel_panel,
                inverter_override=sel_inverter,
                battery_override=sel_battery,
            )
            st.session_state.latest_result = res
            _made_result = True
            reply_text = (
                f"Engine run complete (`status: {res['status']}`). "
                "Chat ke neeche report mein safety checks, PDF quote aur inverter settings dekhein. "
                "*(Note: Running in direct engine mode until `agent.py` is connected.)*"
            )

        _reply = {"role": "assistant", "content": reply_text}
        if st.session_state.get("latest_result") is not None and _made_result:
            _reply["has_result"] = True
        st.session_state.messages.append(_reply)
        st.rerun()

    with _col_panel:
        render_design_panel(st.session_state.get("latest_result"), bos_tier, seller_config, is_seller_mode,
                            (preset, panel_label, inv_label, bat_choice))


if __name__ == "__main__":
    main()
