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
    """Render blockers, auto-fixes (blue), required notes, and advisories for the quote tab."""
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

    if status == "needs_input":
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
                                f"*Recommended Fix:* {c.get('fix') or 'Verify after resolving primary blocker.'}"
                            )
                        else:
                            st.write(f"- `{cid}`")
    elif status != "ok":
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

    if shop_name:
        st.subheader(f"📄 {_md_safe(shop_name)} — Verified Quote")
    else:
        st.subheader("📄 Verified Solar Quote")

    if capex_info["rows"]:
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
            as_of = fin.get("price_as_of")
            total_label = f"Total Budgetary CAPEX (as of {as_of})" if as_of else "Total Budgetary CAPEX"
            capex_rows.append({
                "Component": total_label,
                "Qty": "—",
                "Low (PKR)": f"{capex_info['total_low']:,.0f}",
                "High (PKR)": f"{capex_info['total_high']:,.0f}",
            })
        st.table(capex_rows)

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

    try:
        pdf_bytes = build_quote_pdf(result, bos_tier=bos_tier, seller_config=seller_config)
    except ValueError as exc:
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

    with st.expander("🔌 Cables & Protection (BOS Summary)", expanded=False):
        pv_c = bos["cables"]["pv"]
        ac_c = bos["cables"]["ac"]
        rows = [
            {
                "Circuit": "PV DC String",
                "Cable": f"{pv_c['mm2']} mm² H1Z2Z2-K",
                "Voltage Drop": f"{pv_c.get('vd_hot_pct', pv_c['vd_pct'])}% (hot day)",
                "Protection": f"{bos['protection']['pv_spd']['type']} ({bos['protection']['pv_spd']['ucpv_v']} V)",
            },
            {
                "Circuit": "AC Output",
                "Cable": f"{ac_c['mm2']} mm² Cu",
                "Voltage Drop": f"{ac_c['vd_pct']}%",
                "Protection": f"{bos['protection']['ac_breaker']['poles']}P {bos['protection']['ac_breaker']['rating_a']}A MCB + {bos['protection'].get('rcd_text', 'RCD')}",
            },
        ]
        if bos["cables"]["battery"]:
            bc = bos["cables"]["battery"]
            bb = bos["protection"]["bat_breaker"]
            rows.append({
                "Circuit": "Battery DC",
                "Cable": f"{bc['mm2']} mm² XLPE",
                "Voltage Drop": f"{bc['vd_pct']}%",
                "Protection": f"{bb['rating_a']}A {bb['type']} ({bb['breaking_ka']} kA)",
            })
        st.table(rows)
        if is_seller:
            st.caption("Safety Lock: Cable gauges, breaker ratings, and SPD ratings are engineering-locked.")
        else:
            st.caption(f"BOS Brand Tier: {BOS_TIER_LABELS.get(bos_tier, bos_tier)}")


def render_inverter_settings_card(result: dict[str, Any]) -> None:
    """Render the Inverter Settings Card (Voltronic Prog map or generic baseline card)."""
    if result.get("status") != "ok":
        st.info("Inverter settings are shown once all hard safety and regulatory checks pass.")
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
    """Render full engineering checks table (C1.1-C8.6)."""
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
# MAIN APP LAYOUT (Copilot Blueprint Studio — Fintech-Calm Edition)
# =============================================================================

import logging as _logging

AVATARS = {"assistant": "☀️", "user": "🏠"}
PRESET_STARTER_PREFIX = "preset:"
PRESET_STARTER_BUBBLES = {
    "Quetta Winter Overvoltage Auto-Fix (Demo Moment)": "Demo: Quetta winter, -15 °C",
}
PRESET_PLAIN_LABELS = {
    "Quetta Winter Overvoltage Auto-Fix (Demo Moment)": "Quetta winter, −15 °C",
    "Quetta Home — 5 kW Voltronic / Veyron (Prog Map Demo)": "Quetta home, 5 kW",
    "Lahore Home — 10 kW 3-Phase Hybrid with LFP": "Lahore home, 10 kW",
    "Quetta Shop — 5 kW 3-Phase On-Grid": "Quetta shop, on-grid",
    "Islamabad 1-Phase Export Blocker (NEPRA Cap)": "Islamabad 1-phase, export limit",
}


def _preset_ready_message(preset_name: str, status: str) -> str:
    """Plain, status-aware assistant message for any demo preset (no internal parenthetical tags)."""
    label = PRESET_PLAIN_LABELS.get(preset_name) or re.sub(r"\s*\([^)]*\)", "", preset_name).strip()
    if status == "ok":
        return f"Demo design ready: {label} — see the Engineering Dossier."
    return f"Demo design: {label} — needs a change before a quote, see the Engineering Dossier."


def _desktop_pointer_text(result: dict[str, Any]) -> str:
    """Honest, status-aware desktop chat pointer to the Engineering Dossier."""
    if result.get("status") == "ok":
        return "Your design is ready — see **Engineering Dossier** on the right."
    return "This design needs a change before a quote — see **Engineering Dossier** on the right."
STARTERS = [
    ("Quetta · −15 °C auto-fix",
     "preset:Quetta Winter Overvoltage Auto-Fix (Demo Moment)"),
    ("Lahore home · 600 units · 4 h backup",
     "Lahore home, 3 phase, 600 units, hybrid, zero export, 4 hours backup, LFP"),
    ("Quetta shop · on-grid · net billing",
     "Quetta shop, 3 phase, on-grid, 900 units, net billing, sanctioned load 10 kW"),
    ("Multan · 5 kW system · 4 ghante backup",
     "Multan, 3 phase, hybrid, zero export, 4 ghante backup, LFP, 5 kW system hi design kar dein"),
]
WHAT_IF_ACTIONS = [
    ("More backup (6 h)", "6 hours backup"),
    ("Tubular battery", "tubular battery"),
    ("Net billing", "net billing"),
]
TERM_TIPS = {
    "kwp": "kWp: the size of the solar panels at standard test sun.",
    "hybrid": "Hybrid: works with solar, battery, and grid — keeps power on during load-shedding.",
    "zero_export": "Zero export: uses solar at home only and blocks extra power from feeding the grid.",
    "net_billing": "Net billing: sends extra solar power to the grid for bill credits (needs a green meter).",
    "advisory": "Advisory: a helpful site note to verify before purchase — not a safety failure.",
    "auto_fix": "Auto-fix: the engine automatically adjusted the string or battery layout to pass a safety limit.",
    "payback": "Payback: estimated years for electricity bill savings to recover the system cost.",
}
BUSY_AI_MESSAGE = "Smart chat is busy — using quick mode, your design is still checked by the engine."


class _FallbackDetector(_logging.Handler):
    """Detects when the online chat extractor fell back to the built-in rule parser."""

    def __init__(self) -> None:
        super().__init__()
        self.fell_back = False

    def emit(self, record: _logging.LogRecord) -> None:
        if "LLM extraction failed" in record.getMessage():
            self.fell_back = True


def _tip_html(term_key: str) -> str:
    """Small '?' tooltip badge for technical words (hover on desktop, tap/focus on phone)."""
    tip = _html.escape(TERM_TIPS.get(term_key, ""), quote=True)
    if not tip:
        return ""
    return f"<span class='ss-tip' tabindex='0' title='{tip}' data-tip='{tip}' aria-label='{tip}'>?</span>"


HOW_IT_WORKS_HTML = """
<div class="ss-steps">
  <div class="ss-step"><b>1</b><div><strong>Describe</strong><br>City, monthly units, backup. Type or tap.</div></div>
  <div class="ss-step"><b>2</b><div><strong>Engine checks</strong><br>Every number computed and safety-checked.</div></div>
  <div class="ss-step"><b>3</b><div><strong>Quote + settings</strong><br>One-page PDF and inverter settings card.</div></div>
</div>
<div class="ss-hint">Demo presets and Customer / Seller mode are in the sidebar (» at the top-left).</div>
"""

DOSSIER_EMPTY_HTML = """
<div class="ss-empty">
  <div class="ss-empty-ic">☀</div>
  <div><strong>Engineering Dossier</strong><br>
  Your verified solar sizing, 8-stage safety checks, itemized CAPEX quote, and inverter settings will appear here once your answers are in.</div>
</div>
"""

APP_CSS = """
<style>
:root {
  --ss-navy-1: #132645;
  --ss-navy-2: #1B365D;
  --ss-navy-3: #244778;
  --ss-amber: #D97706;
  --ss-amber-bright: #F59E0B;
  --ss-surface: #FFFFFF;
  --ss-surface-2: #F8FAFC;
  --ss-ink: #0F172A;
  --ss-muted: #475569;
  --ss-border: rgba(148, 163, 184, 0.32);
  --ss-tile-bg: #F8FAFC;
  --ss-user-bg: #FEF3C7;
  --ss-user-border: #F59E0B;
  --ss-fix-bg: #E0F2FE;
  --ss-fix-border: #7DD3FC;
  --ss-fix-ink: #0C4A6E;
  --ss-note-bg: #FEF3C7;
  --ss-note-border: #F59E0B;
  --ss-note-ink: #78350F;
  --ss-diff-bg: #ECFDF5;
  --ss-diff-border: #6EE7B7;
  --ss-diff-ink: #065F46;
  --ss-brief-bg: #F8FAFC;
  --ss-brief-chip-bg: #FFFFFF;
  --ss-brief-choice-bg: #FEF3C7;
  --ss-brief-choice-ink: #92400E;
}

@media (prefers-color-scheme: dark) {
  :root {
    --ss-surface: #0F1A2E;
    --ss-surface-2: #152238;
    --ss-ink: #F1F5F9;
    --ss-muted: #94A3B8;
    --ss-border: rgba(148, 163, 184, 0.28);
    --ss-tile-bg: #16243B;
    --ss-user-bg: #3B2F12;
    --ss-user-border: #B45309;
    --ss-fix-bg: #0C2A42;
    --ss-fix-border: #38BDF8;
    --ss-fix-ink: #E0F2FE;
    --ss-note-bg: #2B210B;
    --ss-note-border: #D97706;
    --ss-note-ink: #FDE68A;
    --ss-diff-bg: #0A2E23;
    --ss-diff-border: #34D399;
    --ss-diff-ink: #A7F3D0;
    --ss-brief-bg: #111C30;
    --ss-brief-chip-bg: #1A2A44;
    --ss-brief-choice-bg: #33250B;
    --ss-brief-choice-ink: #FCD34D;
  }
}

[data-theme="dark"] {
  --ss-surface: #0F1A2E;
  --ss-surface-2: #152238;
  --ss-ink: #F1F5F9;
  --ss-muted: #94A3B8;
  --ss-border: rgba(148, 163, 184, 0.28);
  --ss-tile-bg: #16243B;
  --ss-user-bg: #3B2F12;
  --ss-user-border: #B45309;
  --ss-fix-bg: #0C2A42;
  --ss-fix-border: #38BDF8;
  --ss-fix-ink: #E0F2FE;
  --ss-note-bg: #2B210B;
  --ss-note-border: #D97706;
  --ss-note-ink: #FDE68A;
  --ss-diff-bg: #0A2E23;
  --ss-diff-border: #34D399;
  --ss-diff-ink: #A7F3D0;
  --ss-brief-bg: #111C30;
  --ss-brief-chip-bg: #1A2A44;
  --ss-brief-choice-bg: #33250B;
  --ss-brief-choice-ink: #FCD34D;
}

.block-container { padding-top: 3.6rem; padding-bottom: 7.5rem; max-width: 1380px; }

/* ---- Technical Term Tooltip (?) ---- */
.ss-tip {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 16px;
  height: 16px;
  margin-left: 4px;
  border-radius: 999px;
  font-size: 11px;
  font-weight: 800;
  line-height: 1;
  vertical-align: middle;
  cursor: help;
  position: relative;
  border: 1px solid currentColor;
  opacity: 0.78;
}
.ss-tip:hover, .ss-tip:focus { opacity: 1; outline: none; }
.ss-tip:hover::after, .ss-tip:focus::after {
  content: attr(data-tip);
  position: absolute;
  left: 50%;
  bottom: calc(100% + 7px);
  transform: translateX(-50%);
  width: max-content;
  max-width: 240px;
  white-space: normal;
  background: #0F172A;
  color: #F8FAFC;
  border: 1px solid rgba(148, 163, 184, 0.45);
  border-radius: 8px;
  padding: 6px 9px;
  font-size: 12px;
  font-weight: 500;
  line-height: 1.35;
  text-transform: none;
  letter-spacing: 0;
  z-index: 9999;
  box-shadow: 0 6px 18px rgba(15, 23, 42, 0.28);
  pointer-events: none;
}

/* ---- Top Navy Bar ---- */
.ss-hero {
  background: linear-gradient(135deg, var(--ss-navy-1) 0%, var(--ss-navy-2) 60%, var(--ss-navy-3) 100%);
  color: #FFFFFF;
  border-radius: 14px;
  padding: 13px 18px;
  margin-bottom: 10px;
  box-shadow: 0 4px 16px rgba(15, 23, 42, 0.16);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}
.ss-hero-main {
  display: flex;
  align-items: baseline;
  gap: 12px;
  flex-wrap: wrap;
  min-width: 0;
  flex: 1 1 auto;
}
.ss-brand {
  font-size: 1.3rem;
  font-weight: 800;
  letter-spacing: 0.15px;
  white-space: nowrap;
  display: inline-flex;
  align-items: center;
  gap: 5px;
}
.ss-sun { color: #FBBF24; }
.ss-ai {
  background: #F59E0B;
  color: #0F172A;
  border-radius: 6px;
  padding: 1px 7px;
  font-size: 0.85rem;
  font-weight: 800;
  line-height: 1.3;
}
.ss-tag {
  font-size: 0.86rem;
  color: rgba(226, 232, 240, 0.92);
  line-height: 1.35;
}
.ss-hero-right {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: nowrap;
}
.ss-hero-checks {
  border-radius: 999px;
  padding: 4px 12px;
  font-size: 0.78rem;
  font-weight: 650;
  white-space: nowrap;
  border: 1px solid rgba(245, 158, 11, 0.65);
  background: rgba(245, 158, 11, 0.16);
  color: #FDE68A;
}
.ss-hero-checks.hc-ok {
  border-color: rgba(52, 211, 153, 0.65);
  background: rgba(16, 185, 129, 0.18);
  color: #A7F3D0;
}
.ss-hero-checks.hc-stop {
  border-color: rgba(248, 113, 113, 0.75);
  background: rgba(220, 38, 38, 0.25);
  color: #FECACA;
}
.ss-mode {
  background: rgba(255, 255, 255, 0.12);
  border: 1px solid rgba(255, 255, 255, 0.28);
  border-radius: 999px;
  padding: 4px 11px;
  font-size: 0.78rem;
  font-weight: 600;
  white-space: nowrap;
  color: #F8FAFC;
}

/* ---- Design Brief Ribbon ---- */
.ss-brief-wrap { position: relative; margin-bottom: 12px; }
.ss-brief-cue { display: none; }
.ss-brief {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 7px;
  background: var(--ss-brief-bg);
  border: 1px solid var(--ss-border);
  border-radius: 12px;
  padding: 8px 12px;
  margin-bottom: 12px;
}
.ss-brief-lbl {
  font-size: 12px;
  font-weight: 750;
  letter-spacing: 0.55px;
  color: var(--ss-muted);
  text-transform: uppercase;
  white-space: nowrap;
  margin-right: 4px;
  flex: 0 0 auto;
}
.ss-brief-chip {
  font-size: 12.5px;
  line-height: 1.3;
  background: var(--ss-brief-chip-bg);
  border: 1px solid var(--ss-border);
  color: var(--ss-ink);
  border-radius: 999px;
  padding: 4px 10px;
  white-space: nowrap;
  flex: 0 0 auto;
}
.ss-brief-chip b { font-weight: 700; }
.ss-brief-choice {
  background: var(--ss-brief-choice-bg);
  border: 1.5px dashed var(--ss-amber-bright);
  color: var(--ss-brief-choice-ink);
}
.ss-brief-tag {
  font-size: 12px;
  font-weight: 700;
  margin-left: 5px;
  color: var(--ss-amber);
}
@media (prefers-color-scheme: dark) {
  .ss-brief-tag { color: #FBBF24; }
}

/* ---- Section Headings ---- */
.ss-section {
  font-weight: 750;
  font-size: 1.04rem;
  line-height: 1.5;
  color: var(--ss-ink);
  padding: 2px 0;
  white-space: nowrap;
}
.st-key-chat_head [data-testid="stMarkdownContainer"] p { margin: 0; }
.st-key-chat_head {
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  row-gap: 8px;
  margin-bottom: 6px;
}
.st-key-chat_head [data-testid="stButtonGroup"] button {
  min-height: 36px;
  font-size: 12.5px !important;
  padding: 4px 10px !important;
  white-space: nowrap !important;
}

/* ---- Chat Bubbles ---- */
[data-testid="stChatMessage"] {
  background: var(--ss-surface);
  border: 1px solid var(--ss-border);
  border-radius: 14px;
  border-top-left-radius: 5px;
  padding: 10px 14px;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.05);
  max-width: 94%;
}
[data-testid="stChatMessage"][aria-label="Chat message from user"],
[data-testid="stChatMessage"]:has([aria-label="Chat message from user"]) {
  flex-direction: row-reverse;
  margin-left: auto;
  background: var(--ss-user-bg);
  border-color: var(--ss-user-border);
  border-top-left-radius: 14px;
  border-top-right-radius: 5px;
  max-width: 88%;
}
[data-testid="stChatMessage"][aria-label="Chat message from user"] [data-testid="stChatMessageContent"],
[data-testid="stChatMessage"]:has([aria-label="Chat message from user"]) [data-testid="stChatMessageContent"] {
  text-align: right;
}

/* ---- Engineering Dossier Card ---- */
.rc {
  border-radius: 16px;
  overflow: visible;
  border: 1px solid var(--ss-border);
  background: var(--ss-surface);
  margin: 4px 0 10px;
  box-shadow: 0 2px 10px rgba(15, 23, 42, 0.06);
}
.rc-hd {
  background: linear-gradient(135deg, var(--ss-navy-1) 0%, var(--ss-navy-2) 65%, var(--ss-navy-3) 100%);
  color: #FFFFFF;
  padding: 14px 16px;
  border-radius: 15px 15px 0 0;
}
.rc-stop .rc-hd {
  background: linear-gradient(135deg, #7F1D1D 0%, #B91C1C 100%);
}
.rc-hd-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
}
.rc-k {
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.65px;
  color: rgba(203, 213, 225, 0.92);
  text-transform: uppercase;
}
.rc-badge {
  font-size: 12px;
  font-weight: 650;
  border-radius: 999px;
  padding: 3px 10px;
  background: rgba(255, 255, 255, 0.12);
  border: 1px solid rgba(255, 255, 255, 0.28);
  color: #F8FAFC;
  white-space: nowrap;
}
.rc-v-row {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 2px 10px;
  margin-top: 4px;
}
.rc-v {
  font-size: 1.72rem;
  font-weight: 850;
  line-height: 1.2;
  letter-spacing: -0.3px;
}
.rc-monthly {
  font-size: 0.94rem;
  font-weight: 600;
  color: #FDE68A;
  white-space: nowrap;
}
.rc-sub {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 16px;
  margin-top: 5px;
  font-size: 0.88rem;
  color: rgba(226, 232, 240, 0.94);
}
.rc-sub b { color: #FFFFFF; font-weight: 700; }

/* ---- What-Changed Banner ---- */
.rc-diff {
  margin: 10px 14px 0;
  padding: 7px 11px;
  border-radius: 9px;
  background: var(--ss-diff-bg);
  border: 1px solid var(--ss-diff-border);
  color: var(--ss-diff-ink);
  font-size: 12.5px;
  line-height: 1.4;
}

/* ---- Fixed 8-Stage Engine Chips ---- */
.rc-stages {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  padding: 12px 14px 4px;
}
.rc-stages span {
  font-size: 12px;
  font-weight: 650;
  border-radius: 999px;
  padding: 4px 10px;
  white-space: nowrap;
  line-height: 1.25;
}
.rc-stages .st-ok { background: rgba(22, 163, 74, 0.14); color: #166534; }
.rc-stages .st-note { background: rgba(245, 158, 11, 0.18); color: #B45309; }
.rc-stages .st-stop { background: rgba(220, 38, 38, 0.15); color: #B91C1C; }
.rc-stages .st-na { background: rgba(148, 163, 184, 0.16); color: #64748B; }
@media (prefers-color-scheme: dark) {
  .rc-stages .st-ok { background: rgba(34, 197, 94, 0.16); color: #4ADE80; }
  .rc-stages .st-note { background: rgba(245, 158, 11, 0.20); color: #FBBF24; }
  .rc-stages .st-stop { background: rgba(248, 113, 113, 0.18); color: #F87171; }
  .rc-stages .st-na { background: rgba(148, 163, 184, 0.16); color: #94A3B8; }
}

/* ---- Auto-Fix Banner (Calm Engineering Sky Blue) ---- */
.rc-fix {
  margin: 8px 14px 0;
  padding: 9px 12px;
  border-radius: 10px;
  background: var(--ss-fix-bg);
  border: 1px solid var(--ss-fix-border);
  color: var(--ss-fix-ink);
  font-size: 13px;
  line-height: 1.45;
}
.rc-fix-upd { margin-top: 2px; }

/* ---- 4-Tile Engineering Spec Grid ---- */
.rc-tiles {
  display: grid;
  grid-template-columns: 1fr 0.92fr 0.92fr 1.16fr;
  gap: 10px;
  padding: 12px 14px 8px;
}
.rc-tile {
  background: var(--ss-tile-bg);
  border: 1px solid var(--ss-border);
  border-radius: 12px;
  padding: 10px 11px;
  min-width: 0;
}
.rc-tile-k {
  font-size: 12px;
  font-weight: 750;
  letter-spacing: 0.45px;
  color: var(--ss-muted);
  text-transform: uppercase;
  margin-bottom: 4px;
  white-space: nowrap;
}
.rc-tile-v {
  font-size: 1.06rem;
  font-weight: 800;
  color: var(--ss-ink);
  line-height: 1.25;
  margin-bottom: 4px;
}
.rc-tile-v-stack {
  font-size: 0.98rem;
  font-weight: 800;
  color: var(--ss-ink);
  line-height: 1.3;
  margin-bottom: 4px;
}
.rc-tile-v-stack span { display: block; white-space: nowrap; }
.rc-tile-s {
  font-size: 12.5px;
  font-weight: 600;
  color: var(--ss-ink);
  line-height: 1.35;
}
.rc-tile-m {
  font-size: 12px;
  color: var(--ss-muted);
  line-height: 1.35;
  margin-top: 3px;
  overflow-wrap: break-word;
}
.rc-nowrap { white-space: nowrap; display: inline-block; }

/* ---- Notes & Basis ---- */
.rc-notes {
  margin: 6px 14px 10px;
  padding: 10px 12px;
  border-radius: 10px;
  background: var(--ss-note-bg);
  border: 1px solid var(--ss-note-border);
  color: var(--ss-note-ink);
  font-size: 13px;
  line-height: 1.45;
}
.rc-note { margin-top: 5px; }
.rc-note::before { content: "⚠ "; }
.rc-bd { padding: 8px 14px; }
.rc-msg { font-size: 0.92rem; padding: 6px 0; color: var(--ss-ink); }
.rc-why {
  padding: 9px 14px 12px;
  font-size: 12.5px;
  color: var(--ss-muted);
  border-top: 1px solid var(--ss-border);
  line-height: 1.4;
}
.rc-why b { color: var(--ss-ink); }

/* ---- Action Bar (PDF quote + Share) ---- */
[class*="st-key-rc_actions"] {
  display: grid !important;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
  width: 100%;
  margin-bottom: 4px;
}
[class*="st-key-rc_actions"] > div { width: 100% !important; min-width: 0 !important; }
[class*="st-key-rc_actions"] button,
[class*="st-key-rc_actions"] a {
  min-height: 44px !important;
  border-radius: 10px !important;
  width: 100% !important;
  justify-content: center;
  white-space: nowrap;
  font-weight: 650 !important;
}
[class*="st-key-rc_actions"] button[kind="primary"] {
  background: var(--ss-navy-2) !important;
  border-color: var(--ss-navy-2) !important;
  color: #FFFFFF !important;
}
[class*="st-key-rc_actions"] button[kind="primary"]:hover {
  background: var(--ss-navy-1) !important;
  border-color: var(--ss-navy-1) !important;
}

/* ---- What-If Row ---- */
.ss-wi-lbl {
  font-size: 12px;
  font-weight: 700;
  color: var(--ss-muted);
  margin: 4px 0 4px;
  letter-spacing: 0.3px;
}
[class*="st-key-rc_whatif"] {
  display: grid !important;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 8px;
  width: 100%;
  margin-bottom: 6px;
}
[class*="st-key-rc_whatif"] > div { width: 100% !important; min-width: 0 !important; }
[class*="st-key-rc_whatif"] button {
  min-height: 44px !important;
  width: 100% !important;
  border-radius: 10px !important;
  font-size: 12.5px !important;
  font-weight: 600 !important;
  padding: 4px 8px !important;
  white-space: normal !important;
  line-height: 1.2 !important;
}

/* ---- Tabs (Top of Dossier Content) ---- */
[data-testid="stTabs"] [role="tab"] {
  min-height: 44px;
  font-size: 0.92rem;
  font-weight: 650;
  padding: 8px 14px;
}

/* ---- Starters & Empty State ---- */
.st-key-starters button {
  min-height: 46px !important;
  border-radius: 12px !important;
  font-weight: 600 !important;
  border: 1.5px solid var(--ss-amber) !important;
}
.st-key-starters { gap: 0.5rem; }
.ss-steps { display: grid; grid-template-columns: 1fr; gap: 10px; margin-top: 6px; }
.ss-step {
  display: flex;
  gap: 10px;
  align-items: flex-start;
  border: 1px solid var(--ss-border);
  background: var(--ss-surface);
  border-radius: 12px;
  padding: 12px;
  font-size: 0.88rem;
  line-height: 1.38;
  color: var(--ss-ink);
}
.ss-step b {
  background: #F59E0B;
  color: #0F172A;
  border-radius: 999px;
  min-width: 26px;
  height: 26px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: 0 0 26px;
}
.ss-hint { margin-top: 10px; font-size: 12.5px; color: var(--ss-muted); }
.ss-empty {
  display: flex;
  gap: 12px;
  align-items: center;
  border: 1.5px dashed var(--ss-border);
  background: var(--ss-surface);
  border-radius: 14px;
  padding: 16px;
  margin-bottom: 12px;
  font-size: 0.92rem;
  line-height: 1.42;
  color: var(--ss-ink);
}
.ss-empty-ic {
  font-size: 1.5rem;
  color: #F59E0B;
  width: 46px;
  height: 46px;
  border-radius: 12px;
  background: rgba(245, 158, 11, 0.14);
  display: flex;
  align-items: center;
  justify-content: center;
  flex: 0 0 46px;
}

/* ---- Responsive Desktop vs Phone ---- */
@media (min-width: 641px) {
  .st-key-rc_chat { display: none !important; }
}
/* Side-by-side scrolling panes only when the window is tall enough to read them;
   shorter laptop windows keep the normal page flow. */
@media (min-width: 641px) and (min-height: 820px) {
  [data-testid="stColumn"]:has(.st-key-chat_head),
  [data-testid="stColumn"]:has(.st-key-rc_panelcard),
  [data-testid="stColumn"]:has(.ss-empty) {
    position: sticky;
    top: 4.1rem;
    align-self: flex-start;
    max-height: calc(100vh - 20.5rem);
    overflow-y: auto;
    padding-right: 6px;
    padding-bottom: 16px;
    scrollbar-width: thin;
  }
}

@media (max-width: 640px) {
  .block-container { padding-top: 3.4rem; padding-left: 0.75rem; padding-right: 0.75rem; }
  .ss-hero { padding: 10px 12px; border-radius: 12px; margin-bottom: 8px; gap: 6px; align-items: flex-start; }
  .ss-hero-main { flex-direction: column; gap: 3px; }
  .ss-brand { font-size: 1.15rem; }
  .ss-tag { font-size: 12px; }
  .ss-tag-extra { display: none; }
  .ss-hero-checks { display: none; }
  .ss-mode { font-size: 12px; padding: 3px 9px; }

  /* One scrollable row for Design Brief on phone with clear right-edge scroll fade + cue */
  .ss-brief-wrap {
    margin-bottom: 10px;
    border-radius: 12px;
    overflow: hidden;
  }
  .ss-brief-wrap::after {
    content: "";
    position: absolute;
    top: 1px;
    right: 1px;
    bottom: 1px;
    width: 44px;
    pointer-events: none;
    border-radius: 0 11px 11px 0;
    background: linear-gradient(to right, rgba(0, 0, 0, 0) 0%, var(--ss-brief-bg) 72%);
  }
  .ss-brief-cue {
    display: flex;
    align-items: center;
    justify-content: center;
    position: absolute;
    top: 50%;
    right: 6px;
    transform: translateY(-50%);
    width: 20px;
    height: 20px;
    border-radius: 999px;
    background: var(--ss-brief-chip-bg);
    border: 1px solid var(--ss-border);
    color: var(--ss-muted);
    font-size: 14px;
    font-weight: 700;
    line-height: 1;
    pointer-events: none;
    z-index: 2;
  }
  .ss-brief {
    flex-wrap: nowrap;
    overflow-x: auto;
    -webkit-overflow-scrolling: touch;
    scrollbar-width: none;
    padding: 7px 34px 7px 10px;
    gap: 6px;
    margin-bottom: 0;
  }
  .ss-brief::-webkit-scrollbar { display: none; }

  /* Phone 360px: breathing room between SolarSizer Copilot heading and language switch */
  .st-key-chat_head,
  .st-key-chat_head > div {
    row-gap: 10px !important;
    column-gap: 10px !important;
  }
  .st-key-chat_head .ss-section {
    padding-bottom: 8px !important;
  }

  /* Language switch on phone: >= 44px touch targets & >= 12px text */
  .st-key-chat_head [data-testid="stButtonGroup"] button {
    min-height: 44px !important;
    font-size: 12.5px !important;
    padding: 6px 10px !important;
  }

  .st-key-rc_panelcard, .st-key-rc_note { display: none !important; }
  [data-testid="stChatMessage"] { max-width: 100%; padding: 8px 10px; gap: 8px; }
  [data-testid="stChatMessage"] [data-testid^="stChatMessageAvatar"] { width: 28px; height: 28px; }

  .rc-v { font-size: 1.5rem; }
  .rc-monthly { font-size: 13px; }
  .rc-tiles { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; padding: 10px 10px 6px; }
  .rc-tile { padding: 9px 9px; }
  .rc-tile-k { font-size: 12px; }
  .rc-tile-v { font-size: 1.02rem; }
  .rc-tile-v-stack { font-size: 0.94rem; }
  .rc-tile-s { font-size: 12px; }
  .rc-tile-m { font-size: 12px; }
  .rc-stages { padding: 10px 10px 4px; gap: 5px; }
  .rc-stages span { font-size: 12px; padding: 4px 8px; }
  .rc-fix { margin: 8px 10px 0; font-size: 12.5px; }
  .rc-notes { margin: 6px 10px 8px; font-size: 12.5px; }
  .rc-why { padding: 8px 10px 10px; font-size: 12px; }
  [class*="st-key-rc_whatif"] { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
</style>
"""


APP_URL = "https://solarsizer-ai.streamlit.app"


STAGE_NAMES = {
    "C1": "Load",
    "C2": "Panels",
    "C3": "Strings",
    "C4": "Inverter",
    "C5": "Battery",
    "C6": "Cables",
    "C7": "Cost",
    "C8": "Settings",
}


def check_stages(checks: list[dict[str, Any]]) -> list[tuple[str, str]]:
    """The engine's 8 fixed stages with their state from the real checks: ok, note, stop, or na (not applicable)."""
    out = []
    for key, name in STAGE_NAMES.items():
        group = [c for c in checks if str(c.get("id", "")).split(".")[0] == key]
        if not group:
            out.append((name, "na"))
            continue
        if any(c.get("severity") == "hard" and not c.get("passed") for c in group):
            state = "stop"
        elif any(c.get("severity") == "soft" and not c.get("passed") for c in group):
            state = "note"
        else:
            state = "ok"
        out.append((name, state))
    return out


def _checks_summary_text(checks: list[dict[str, Any]]) -> tuple[str, str]:
    """Return (honest_check_badge_text, tone_class) computed strictly from engine checks."""
    n_hard = sum(1 for c in checks if c.get("severity") == "hard")
    hard_pass = sum(1 for c in checks if c.get("severity") == "hard" and c.get("passed"))
    n_adv = sum(1 for c in checks if c.get("severity") == "soft" and not c.get("passed"))
    if n_hard and hard_pass == n_hard:
        text = f"✓ All {n_hard} hard checks passed"
        tone = "hc-warn" if n_adv else "hc-ok"
    else:
        text = f"✕ {hard_pass} of {n_hard} hard checks passed"
        tone = "hc-stop"
    if n_adv:
        text += f" · {n_adv} advisor{'y' if n_adv == 1 else 'ies'}"
    return text, tone


def _render_hero_html(mode_tag: str, latest_result: dict[str, Any] | None) -> str:
    """Compact top navigation bar with customer-friendly tagline and engine-computed check badge."""
    e = _html.escape
    checks_pill = ""
    if latest_result is not None and latest_result.get("checks"):
        badge_text, tone = _checks_summary_text(latest_result["checks"])
        checks_pill = f"<span class='ss-hero-checks {tone}'>{e(badge_text)}</span>"
    return (
        "<div class='ss-hero'>"
        "  <div class='ss-hero-main'>"
        "    <div class='ss-brand'><span class='ss-sun'>☀</span> SolarSizer <span class='ss-ai'>AI</span></div>"
        "    <div class='ss-tag'>Verified rooftop solar design for Pakistan"
        "      <span class='ss-tag-extra'> · 8 cities</span></div>"
        "  </div>"
        "  <div class='ss-hero-right'>"
        f"    {checks_pill}"
        f"    <span class='ss-mode'>{e(mode_tag)}</span>"
        "  </div>"
        "</div>"
    )


def _design_brief_items(
    result: dict[str, Any] | None,
    options: list[dict[str, Any]] | None,
) -> list[tuple[str, str, bool]]:
    """Build (label, value, is_our_choice) chips for the Design Brief ribbon.
    Before a design runs: only customer-stated facts from options[0]['known'] (zero engine numbers).
    After a design runs: customer-stated/chosen basis from result['design_basis'] and result['design'].
    """
    items: list[tuple[str, str, bool]] = []
    if result is None:
        known = (options[0].get("known") or []) if options else []
        for k, v in known:
            val_str = str(v)
            is_choice = "(our choice)" in val_str
            val_clean = val_str.replace(" (our choice)", "").strip()
            if k == "Monthly units":
                items.append(("Bill", f"{val_clean} units/mo", is_choice))
            elif k == "Yearly units":
                items.append(("Bill", f"{val_clean} units/yr", is_choice))
            elif k == "System":
                items.append(("System", val_clean.replace("_", "-").title(), is_choice))
            elif k == "Phase":
                items.append(("Phase", val_clean.replace("phase", "Phase"), is_choice))
            else:
                items.append((k, val_clean, is_choice))
        return items

    basis = result.get("design_basis") or {}
    d = result.get("design") or {}
    inv = d.get("inverter") or {}
    load = d.get("load") or {}
    bat = d.get("battery")
    assumed_raw = [str(a).lower() for a in (basis.get("assumed") or [])]

    def _is_assumed(*keywords: str) -> bool:
        return any(any(kw in a for kw in keywords) for a in assumed_raw)

    if basis.get("city"):
        items.append(("City", str(basis["city"]), False))
    mode = basis.get("mode") or inv.get("topology")
    if mode:
        mode_lbl = str(mode).replace("_", "-").title()
        items.append(("System", mode_lbl, _is_assumed("hybrid", "on-grid", "off-grid")))
    phase = basis.get("phase") or inv.get("phase")
    if phase:
        phase_lbl = "1-Phase" if phase == "single_phase" else "3-Phase"
        items.append(("Phase", phase_lbl, _is_assumed("phase")))
    if basis.get("size_kw"):
        items.append(("Size", f"{float(basis['size_kw']):g} kW asked", False))
    elif basis.get("units_month"):
        items.append(("Bill", f"{float(basis['units_month']):,.0f} units/mo", False))
    elif load.get("E_day"):
        items.append(("Bill", f"{load['E_day'] * 30:,.0f} units/mo", False))
    if bat and basis.get("h_bk"):
        items.append(("Backup", f"{float(basis['h_bk']):g} h", bool(basis.get("h_bk_assumed")) or _is_assumed("backup")))
    if bat:
        chem = "LFP" if str(bat.get("chemistry", "")).upper() == "LFP" else "Tubular"
        items.append(("Battery", chem, _is_assumed("lfp", "tubular", "battery")))
    elif mode == "on_grid":
        items.append(("Battery", "None", False))

    if mode != "off_grid":
        fin = d.get("financials") or {}
        exp_mode = (fin.get("model_inputs") or {}).get("export_mode")
        exp_lbl = None
        if exp_mode == "net_billing":
            exp_lbl = "Net billing"
        elif exp_mode == "zero_export":
            exp_lbl = "Zero export"
        else:
            settings = d.get("settings") or {}
            exp_lim = settings.get("export_power_limit_w")
            if exp_lim is not None:
                exp_lbl = "Net billing" if float(exp_lim) > 0 else "Zero export"
        if exp_lbl is not None:
            items.append(("Export", exp_lbl, _is_assumed("export", "net billing")))
    return items


def _render_brief_html(items: list[tuple[str, str, bool]]) -> str:
    """Render the Design Brief ribbon (single horizontal scrollable row on phone) with '?' tips on key terms."""
    if not items:
        return ""
    e = _html.escape
    chips = []
    for k, v, is_choice in items:
        cls = "ss-brief-chip ss-brief-choice" if is_choice else "ss-brief-chip"
        tag = "<span class='ss-brief-tag'>our choice</span>" if is_choice else ""
        tip = ""
        vl = v.lower()
        if k == "System" and "hybrid" in vl:
            tip = _tip_html("hybrid")
        elif k == "Export" and "zero" in vl:
            tip = _tip_html("zero_export")
        elif k == "Export" and "net" in vl:
            tip = _tip_html("net_billing")
        chips.append(f"<span class='{cls}'><b>{e(k)}:</b> {e(v)}{tip}{tag}</span>")
    return (
        "<div class='ss-brief-wrap'>"
        f"<div class='ss-brief'><span class='ss-brief-lbl'>Design Brief</span>{''.join(chips)}</div>"
        "<span class='ss-brief-cue' aria-hidden='true'>›</span>"
        "</div>"
    )


def _what_changed_line(
    prev: dict[str, Any] | None,
    curr: dict[str, Any] | None,
    what_if_phrase: str | None = None,
) -> str:
    """Summarize concrete differences between two passing chat designs sharing the same core basis."""
    if not prev or not curr or prev.get("status") != "ok" or curr.get("status") != "ok":
        return ""
    bp, bc = prev.get("design_basis") or {}, curr.get("design_basis") or {}
    dp, dc = prev.get("design") or {}, curr.get("design") or {}

    # Only compare designs that share the same core site/load basis
    p_city = bp.get("city") or (dp.get("site") or {}).get("city")
    c_city = bc.get("city") or (dc.get("site") or {}).get("city")
    if p_city and c_city and str(p_city).lower() != str(c_city).lower():
        return ""
    p_phase = bp.get("phase") or (dp.get("inverter") or {}).get("phase")
    c_phase = bc.get("phase") or (dc.get("inverter") or {}).get("phase")
    if p_phase and c_phase and str(p_phase).lower() != str(c_phase).lower():
        return ""
    p_units, c_units = bp.get("units_month"), bc.get("units_month")
    if p_units is not None and c_units is not None and abs(float(p_units) - float(c_units)) > 1.0:
        return ""
    p_size, c_size = bp.get("size_kw"), bc.get("size_kw")
    if (p_size is None) != (c_size is None):
        return ""
    if p_size is not None and c_size is not None and abs(float(p_size) - float(c_size)) > 1e-3:
        return ""
    # Require both designs to have comparable daily load (prevents preset vs chat mismatch)
    p_eday = (dp.get("load") or {}).get("E_day")
    c_eday = (dc.get("load") or {}).get("E_day")
    if p_eday is not None and c_eday is not None and abs(float(p_eday) - float(c_eday)) > 0.5:
        return ""

    parts: list[str] = []

    p_kwp = (dp.get("strings") or {}).get("P_pv_real_final")
    c_kwp = (dc.get("strings") or {}).get("P_pv_real_final")
    if p_kwp is not None and c_kwp is not None and abs(float(p_kwp) - float(c_kwp)) > 1e-3:
        parts.append(f"solar {float(p_kwp):.2f} → {float(c_kwp):.2f} kWp")

    p_inv = (dp.get("inverter") or {}).get("p_rated_kw")
    c_inv = (dc.get("inverter") or {}).get("p_rated_kw")
    if p_inv is not None and c_inv is not None and abs(float(p_inv) - float(c_inv)) > 1e-3:
        parts.append(f"inverter {float(p_inv):g} → {float(c_inv):g} kW")

    pb, cb = dp.get("battery"), dc.get("battery")
    if pb and cb:
        pe, ce = float(pb["E_batt_real"]), float(cb["E_batt_real"])
        pc = "LFP" if str(pb.get("chemistry", "")).upper() == "LFP" else "Tubular"
        cc = "LFP" if str(cb.get("chemistry", "")).upper() == "LFP" else "Tubular"
        if abs(pe - ce) > 1e-2 or pc != cc:
            chem_diff = f" ({pc} → {cc})" if pc != cc else ""
            parts.append(f"battery {pe:.2f} → {ce:.2f} kWh{chem_diff}")
    elif bool(pb) != bool(cb):
        parts.append("battery added" if cb else "battery removed")

    pf, cf = dp.get("financials") or {}, dc.get("financials") or {}
    pc_low, cc_low = pf.get("C_cap_low"), cf.get("C_cap_low")
    if isinstance(pc_low, (int, float)) and isinstance(cc_low, (int, float)) and abs(pc_low - cc_low) >= 500:
        parts.append(f"cost PKR {pc_low:,.0f} → {cc_low:,.0f}")
    ps, cs = pf.get("S_1"), cf.get("S_1")
    if isinstance(ps, (int, float)) and isinstance(cs, (int, float)) and abs(ps - cs) >= 500:
        parts.append(f"yearly saving PKR {ps:,.0f} → {cs:,.0f}")

    if parts:
        return "Changed: " + " · ".join(parts)

    if what_if_phrase:
        wl = what_if_phrase.lower()
        if "backup" in wl and cb and cb.get("E_batt_real") is not None:
            h_val = bc.get("h_bk")
            h_lbl = f"{float(h_val):g} h" if h_val is not None else "that"
            return f"No change needed: the {float(cb['E_batt_real']):.2f} kWh battery already covers {h_lbl} backup."
        return "No change needed: the current design already meets that request."

    return ""


def result_card_data(
    result: dict[str, Any],
    bos_tier: str = "Standard",
    seller_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Figures for the Engineering Dossier card, strictly from engine outputs (never recomputed)."""
    checks = result.get("checks") or []
    fix_items = []
    for f in result.get("fixes_applied") or []:
        if not f.get("action"):
            continue
        upd = ""
        if "old_panels" in f and "new_panels" in f:
            upd = f"{f['old_panels']} → {f['new_panels']} panels ({f.get('old_kwp', '?')} → {f.get('new_kwp', '?')} kWp)"
        elif "old_units" in f and "new_units" in f:
            upd = f"{f['old_units']} → {f['new_units']} battery units"
        fix_items.append({
            "check_id": str(f.get("check_id") or ""),
            "action": str(f["action"]),
            "updated": upd,
        })

    out: dict[str, Any] = {
        "status": result.get("status"),
        "n_checks": len(checks),
        "n_pass": sum(1 for c in checks if c.get("passed")),
        "n_adv": sum(1 for c in checks if c.get("severity") == "soft" and not c.get("passed")),
        "basis": design_basis_text(result).removeprefix("Designed for: "),
        "n_hard": sum(1 for c in checks if c.get("severity") == "hard"),
        "hard_pass": sum(1 for c in checks if c.get("severity") == "hard" and c.get("passed")),
        "stages": check_stages(checks),
        "fixes": [f["action"] for f in fix_items],
        "fix_items": fix_items,
    }
    if result.get("status") != "ok":
        blocker = result.get("primary_blocker")
        rec = next((c for c in checks if c.get("id") == blocker), None)
        if rec is None:
            rec = next((c for c in checks if c.get("severity") == "hard" and not c.get("passed")), None) or {}
        out.update(
            block_name=rec.get("name") or "A required check did not pass",
            block_msg=rec.get("message") or "",
            block_fix=rec.get("fix") or "",
        )
        return out

    d = result["design"]
    try:
        capex = compute_adjusted_capex(d["financials"], bos_tier=bos_tier, seller_config=seller_config, design=d)
    except ValueError as exc:
        out.update(status="price_error", block_name="Check the shop prices", block_msg=str(exc), block_fix="")
        return out

    pv, strings, inv, bat, bos = d["pv"], d["strings"], d["inverter"], d.get("battery"), d["bos"]
    panel_w = int(round(pv.get("panel_p_mp", 580.0)))
    phase_short = "3-phase" if inv.get("phase") == "three_phase" else "1-phase"
    topo_short = str(inv.get("topology") or "hybrid").replace("_", "-")
    pv_c = bos["cables"]["pv"]
    ac_c = bos["cables"]["ac"]
    bat_c = bos["cables"].get("battery")
    pv_spd = bos["protection"]["pv_spd"]
    s1 = capex.get("S_1")
    saving_monthly = int(round((float(s1) / 12.0) / 100.0) * 100) if isinstance(s1, (int, float)) else None

    out.update(
        saving=s1,
        saving_monthly=saving_monthly,
        payback=capex["payback_short"],
        is_seller=capex["is_seller"],
        cost=(
            f"PKR {capex['total_custom']:,.0f}"
            if capex["is_seller"]
            else f"PKR {capex['total_low']:,.0f} – {capex['total_high']:,.0f}"
        ),
        panels=f"{strings['N_mod_final']} × {panel_w} W = {strings['P_pv_real_final']:.2f} kWp",
        inverter=f"{inv['p_rated_kw']:g} kW {phase_short} {topo_short}",
        battery=(
            f"{bat['N_units']} × {'Lithium (LFP)' if str(bat.get('chemistry')).upper() == 'LFP' else 'Tubular'}"
            f" = {bat['E_batt_real']:.2f} kWh"
            if bat
            else "None (on-grid)"
        ),
        pv_tile={
            "main": f"{strings['P_pv_real_final']:.2f} kWp",
            "sub": f"{strings['N_mod_final']} × {panel_w} W · {strings['N_strings']}×{strings['N_s']}S",
            "meta_a": f"Cold Voc {strings['V_oc_max_str']} V",
            "meta_b": f"Roof {pv['A_need']:.1f} m²",
            "cust_sub": f"{strings['N_mod_final']} solar panels",
            "cust_meta": f"Roof space ~{pv['A_need']:.1f} m²",
        },
        inv_tile={
            "main": f"{inv['p_rated_kw']:g} kW",
            "sub": f"{phase_short} {topo_short}",
            "meta_a": f"DC/AC {strings['R_dc_ac']}",
            "meta_b": f"{inv.get('mppt_count', 1)} MPPT",
            "cust_meta": "Grid-tied (no battery)" if topo_short == "on-grid" else "Powers home & backup",
            "is_hybrid": topo_short == "hybrid",
        },
        bat_tile=(
            {
                "main": f"{bat['E_batt_real']:.2f} kWh",
                "sub": f"{bat['N_units']} × {'LFP' if str(bat.get('chemistry')).upper() == 'LFP' else 'Tubular'}",
                "meta_a": f"{bat['V_bank_nom']:g} V",
                "meta_b": f"{bat['C_rate_dis']:.2f}C",
                "cust_meta": "Backup storage ready",
            }
            if bat
            else {
                "main": "None",
                "sub": "On-grid",
                "meta_a": "No backup storage",
                "meta_b": "",
                "cust_meta": "No backup storage",
            }
        ),
        bos_tile={
            "pv_line": f"PV {pv_c['mm2']:g}\u00a0mm²",
            "ac_line": f"AC {ac_c['mm2']:g}\u00a0mm²",
            "sub_a": f"Batt {bat_c['mm2']:g}\u00a0mm²" if bat_c else "No battery DC",
            "sub_b": f"DC SPD {pv_spd['ucpv_v']:g}\u00a0V",
            "meta_a": f"PV VD {pv_c.get('vd_hot_pct', pv_c['vd_pct'])}% hot",
            "meta_b": f"AC VD {ac_c['vd_pct']}%",
        },
        price_as_of=d["financials"].get("price_as_of") or "",
    )
    # What the customer must know or act on, never hidden behind a click (same lines as the PDF).
    notes = [str(n) for n in (result.get("required_notes") or []) if n]
    notes += [re.sub(r"^\[C\d+\.\d+\]\s*", "", a) for a in customer_advisories(result)]
    if bat is None and inv.get("topology") == "on_grid":
        notes.append(ONGRID_OUTAGE_NOTE)
    out["notes"] = notes
    return out


def result_card_html(
    c: dict[str, Any],
    technical: bool | None = None,
    diff_line: str = "",
) -> str:
    """Render the Fintech-Calm Engineering Dossier card from engine-only data.
    Customer mode (technical=False) shows plain customer tiles; Seller / Installer mode shows full technical specs.
    """
    e = _html.escape
    show_tech = bool(c.get("is_seller")) if technical is None else bool(technical)

    if c.get("n_hard") and c.get("hard_pass") == c.get("n_hard"):
        checks_str = f"✓ All {c['n_hard']} hard checks passed"
    else:
        checks_str = f"✕ {c.get('hard_pass', 0)} of {c.get('n_hard', 0)} hard checks passed"
    adv_tip = ""
    if c.get("n_adv"):
        checks_str += f" · {c['n_adv']} advisor{'y' if c['n_adv'] == 1 else 'ies'}"
        adv_tip = _tip_html("advisory")

    sym = {"ok": "✓", "note": "!", "stop": "✕", "na": "—"}
    stages_html = "".join(
        f"<span class='st-{st}'>{i}&nbsp;{e(n)}&nbsp;{sym.get(st, '—')}</span>"
        for i, (n, st) in enumerate(c.get("stages") or [], 1)
    )
    stages_block = f"<div class='rc-stages'>{stages_html}</div>" if stages_html else ""

    fix_blocks = []
    for f in c.get("fix_items") or []:
        cid_txt = f" ({e(f['check_id'])})" if f.get("check_id") else ""
        upd_html = f"<div class='rc-fix-upd'><b>Updated:</b> {e(f['updated'])}</div>" if f.get("updated") else ""
        fix_blocks.append(
            f"<div class='rc-fix'><b>Engine auto-fix{cid_txt}</b>{_tip_html('auto_fix')}: "
            f"{e(f['action'])}{upd_html}</div>"
        )
    fixes_html = "".join(fix_blocks)

    if c["status"] != "ok":
        fix = f"<div class='rc-why'><b>What to change:</b> {e(c['block_fix'])}</div>" if c.get("block_fix") else ""
        return (
            "<div class='rc rc-stop'>"
            "  <div class='rc-hd'>"
            "    <div class='rc-hd-top'>"
            "      <div class='rc-k'>DESIGN STOPPED BEFORE A QUOTE</div>"
            f"     <span class='rc-badge'>{e(checks_str)}{adv_tip}</span>"
            "    </div>"
            "    <div class='rc-v'>Needs a change</div>"
            f"   <div class='rc-sub'><span>{e(c['block_name'])}</span></div>"
            "  </div>"
            f" {stages_block}"
            f" <div class='rc-bd'><div class='rc-msg'>{e(c['block_msg'])}</div></div>"
            f" {fix}"
            "</div>"
        )

    has_saving = isinstance(c.get("saving"), (int, float))
    label = "SAVES EVERY YEAR" if has_saving else "YOUR VERIFIED DESIGN"
    head = f"PKR {c['saving']:,.0f}" if has_saving else "Ready to quote"
    monthly_html = (
        f"<span class='rc-monthly'>· about PKR {c['saving_monthly']:,} a month</span>"
        if has_saving and c.get("saving_monthly") is not None
        else ""
    )
    cost_label = "Quote total" if c.get("is_seller") else "Cost"

    pv_t = c["pv_tile"]
    inv_t = c["inv_tile"]
    bat_t = c["bat_tile"]
    bos_t = c["bos_tile"]

    def _meta_pair(a: str, b: str) -> str:
        if a and b:
            return f"<span class='rc-nowrap'>{e(a)}</span> · <span class='rc-nowrap'>{e(b)}</span>"
        return f"<span class='rc-nowrap'>{e(a or b)}</span>"

    inv_tip = _tip_html("hybrid") if inv_t.get("is_hybrid") else ""

    if show_tech:
        tiles_html = (
            "<div class='rc-tiles'>"
            "  <div class='rc-tile'>"
            "    <div class='rc-tile-k'>PV Array</div>"
            f"   <div class='rc-tile-v'>{e(pv_t['main'])}{_tip_html('kwp')}</div>"
            f"   <div class='rc-tile-s'>{e(pv_t['sub'])}</div>"
            f"   <div class='rc-tile-m'>{_meta_pair(pv_t['meta_a'], pv_t['meta_b'])}</div>"
            "  </div>"
            "  <div class='rc-tile'>"
            "    <div class='rc-tile-k'>Inverter</div>"
            f"   <div class='rc-tile-v'>{e(inv_t['main'])}</div>"
            f"   <div class='rc-tile-s'>{e(inv_t['sub'])}{inv_tip}</div>"
            f"   <div class='rc-tile-m'>{_meta_pair(inv_t['meta_a'], inv_t['meta_b'])}</div>"
            "  </div>"
            "  <div class='rc-tile'>"
            "    <div class='rc-tile-k'>Battery</div>"
            f"   <div class='rc-tile-v'>{e(bat_t['main'])}</div>"
            f"   <div class='rc-tile-s'>{e(bat_t['sub'])}</div>"
            f"   <div class='rc-tile-m'>{_meta_pair(bat_t['meta_a'], bat_t['meta_b'])}</div>"
            "  </div>"
            "  <div class='rc-tile'>"
            "    <div class='rc-tile-k'>Cables &amp; BOS</div>"
            f"   <div class='rc-tile-v-stack'><span>{e(bos_t['pv_line'])}</span><span>{e(bos_t['ac_line'])}</span></div>"
            f"   <div class='rc-tile-s'>{_meta_pair(bos_t['sub_a'], bos_t['sub_b'])}</div>"
            f"   <div class='rc-tile-m'>{_meta_pair(bos_t['meta_a'], bos_t['meta_b'])}</div>"
            "  </div>"
            "</div>"
        )
    else:
        tiles_html = (
            "<div class='rc-tiles'>"
            "  <div class='rc-tile'>"
            "    <div class='rc-tile-k'>Solar Panels</div>"
            f"   <div class='rc-tile-v'>{e(pv_t['main'])}{_tip_html('kwp')}</div>"
            f"   <div class='rc-tile-s'>{e(pv_t['cust_sub'])}</div>"
            f"   <div class='rc-tile-m'>{e(pv_t['cust_meta'])}</div>"
            "  </div>"
            "  <div class='rc-tile'>"
            "    <div class='rc-tile-k'>Inverter</div>"
            f"   <div class='rc-tile-v'>{e(inv_t['main'])}</div>"
            f"   <div class='rc-tile-s'>{e(inv_t['sub'])}{inv_tip}</div>"
            f"   <div class='rc-tile-m'>{e(inv_t['cust_meta'])}</div>"
            "  </div>"
            "  <div class='rc-tile'>"
            "    <div class='rc-tile-k'>Battery</div>"
            f"   <div class='rc-tile-v'>{e(bat_t['main'])}</div>"
            f"   <div class='rc-tile-s'>{e(bat_t['sub'])}</div>"
            f"   <div class='rc-tile-m'>{e(bat_t['cust_meta'])}</div>"
            "  </div>"
            "  <div class='rc-tile'>"
            "    <div class='rc-tile-k'>Cables &amp; Safety</div>"
            "    <div class='rc-tile-v'>Sized &amp; protected</div>"
            "    <div class='rc-tile-s'>PV, AC &amp; surge gear</div>"
            "    <div class='rc-tile-m'>Voltage &amp; heat OK</div>"
            "  </div>"
            "</div>"
        )

    if diff_line and ":" in diff_line:
        _dl_head, _dl_body = diff_line.split(":", 1)
        diff_html = f"<div class='rc-diff'><b>{e(_dl_head)}:</b>{e(_dl_body)}</div>"
    elif diff_line:
        diff_html = f"<div class='rc-diff'><b>Changed:</b> {e(diff_line)}</div>"
    else:
        diff_html = ""
    notes_items = "".join(f"<div class='rc-note'>{e(n)}</div>" for n in c.get("notes") or [])
    notes_html = f"<div class='rc-notes'><b>Please note</b>{notes_items}</div>" if notes_items else ""

    return (
        "<div class='rc'>"
        "  <div class='rc-hd'>"
        "    <div class='rc-hd-top'>"
        f"     <div class='rc-k'>{label}</div>"
        f"     <span class='rc-badge'>{e(checks_str)}{adv_tip}</span>"
        "    </div>"
        f"   <div class='rc-v-row'><div class='rc-v'>{e(head)}</div>{monthly_html}</div>"
        f"   <div class='rc-sub'><span>Payback{_tip_html('payback')} <b>{e(c['payback'])}</b></span>"
        f"     <span>{e(cost_label)} <b>{e(c['cost'])}</b></span></div>"
        "  </div>"
        f" {diff_html}"
        f" {stages_block}"
        f" {fixes_html}"
        f" {tiles_html}"
        f" {notes_html}"
        f" <div class='rc-why'><b>Sized for:</b> {e(c['basis'])}</div>"
        "</div>"
    )


def share_summary_url(c: dict[str, Any]) -> str:
    """A WhatsApp link with a short text summary (WhatsApp cannot attach the PDF this way)."""
    parts = [f"SolarSizer AI design: {c['basis']}."]
    if c["status"] == "ok":
        parts.append(f"Panels {c['panels']}; inverter {c['inverter']}; battery {c['battery']}.")
        if isinstance(c.get("saving"), (int, float)):
            parts.append(f"Saves about PKR {c['saving']:,.0f} a year; payback {c['payback']}; cost {c['cost']}.")
    parts.append(f"Try it: {APP_URL}")
    return "https://wa.me/?text=" + _urlquote(" ".join(parts))


def render_result_card_block(
    result: dict[str, Any],
    bos_tier: str,
    seller_config: dict[str, Any] | None,
    where: str,
    technical: bool = False,
) -> None:
    """The Engineering Dossier card plus its PDF / Share actions and What-if buttons."""
    card = result_card_data(result, bos_tier=bos_tier, seller_config=seller_config)
    diff_line = (
        _what_changed_line(
            st.session_state.get("prev_result"),
            result,
            what_if_phrase=st.session_state.get("last_what_if"),
        )
        if st.session_state.get("latest_source") == "chat"
        else ""
    )
    st.markdown(result_card_html(card, technical=technical, diff_line=diff_line), unsafe_allow_html=True)
    with st.container(horizontal=True, key=f"rc_actions_{where}"):
        if card["status"] == "ok":
            try:
                pdf = build_quote_pdf(result, bos_tier=bos_tier, seller_config=seller_config)
            except ValueError:
                pdf = None
            if pdf is not None:
                shop = (seller_config or {}).get("shop_name", "").strip() if card.get("is_seller") else ""
                st.download_button(
                    "PDF quote",
                    data=pdf,
                    file_name=make_quote_filename(shop, "pdf"),
                    mime="application/pdf",
                    type="primary",
                    key=f"rc_pdf_{where}",
                    icon=":material/download:",
                )
        st.link_button("Share", share_summary_url(card), icon=":material/share:")

    if card["status"] == "ok":
        if st.session_state.get("latest_source") == "chat":
            st.markdown("<div class='ss-wi-lbl'>TRY A WHAT-IF</div>", unsafe_allow_html=True)
            with st.container(horizontal=True, key=f"rc_whatif_{where}"):
                for idx, (wi_label, wi_phrase) in enumerate(WHAT_IF_ACTIONS):
                    if st.button(wi_label, key=f"wi_{where}_{idx}"):
                        st.session_state.prev_result = result
                        st.session_state._pending_what_if = wi_phrase
                        st.session_state._pending_chat = wi_phrase
                        st.rerun()
        else:
            st.caption("Want to try changes? Type them in the chat, e.g. '6 hours backup'.")


_NOTE_PREFIXES = ("Note:", "Aap ne humein", "You left these")


def render_result_message(
    msg: dict[str, Any],
    result: dict[str, Any],
    bos_tier: str,
    seller_config: dict[str, Any] | None,
    technical: bool = False,
) -> None:
    """The assistant turn that produced the current design: notes, phone dossier card, desktop pointer, full reply."""
    text = str(msg.get("content", ""))
    notes = [p for p in text.split("\n\n") if p.strip().startswith(_NOTE_PREFIXES)]
    for p in notes:
        st.markdown(p)
    with st.container(key="rc_chat"):  # phone: the dossier card sits in the chat
        render_result_card_block(result, bos_tier, seller_config, "chat", technical=technical)
    is_preset = msg.get("source") == "preset"
    with st.container(key="rc_note"):  # desktop: the dossier sits in the right column
        if is_preset and text.strip():
            st.markdown(text)
        else:
            st.markdown(_desktop_pointer_text(result))
    if text.strip() and not is_preset:
        with st.expander("Assistant's full reply"):
            st.markdown(text)


def render_design_panel(
    result: dict[str, Any] | None,
    bos_tier: str,
    seller_config: dict[str, Any] | None,
    is_seller_mode: bool,
    now_sig: tuple,
) -> None:
    """Right 63% Engineering Dossier on desktop; top-tabbed Quote / Settings / All checks below chat on phone."""
    if result is None:
        st.markdown(DOSSIER_EMPTY_HTML + HOW_IT_WORKS_HTML, unsafe_allow_html=True)
        return
    _sig = st.session_state.get("run_signature")
    if _sig is not None and _sig[0] == "chat":
        if _sig[1:] != now_sig[1:]:
            st.info(
                "This design came from the chat. Sidebar equipment changes apply to demo presets only - "
                "describe the change in the chat box at the bottom to update this design."
            )
    elif _sig is not None and _sig != now_sig:
        st.warning("Sidebar selections changed since the last run. Press Run to update this quote.")
    with st.container(key="rc_panelcard"):  # desktop only (on a phone the card sits in the chat)
        st.markdown("<div class='ss-section'>Engineering Dossier</div>", unsafe_allow_html=True)
        render_result_card_block(result, bos_tier, seller_config, "panel", technical=is_seller_mode)

    # "How we calculated this" expander on the dossier
    _basis_txt = design_basis_text(result).removeprefix("Designed for: ") or "your stated inputs"
    _n_checks = len(result.get("checks") or [])
    _price_date = ((result.get("design") or {}).get("financials") or {}).get("price_as_of") or "current catalog"
    with st.expander("How we calculated this", expanded=False):
        st.markdown(
            f"1. **Inputs:** {_basis_txt}.\n"
            f"2. **Engine sizing:** Deterministic 8-stage solar engine ran **{_n_checks} safety & engineering checks** "
            "(load, panels, cold/hot string voltage, inverter, battery, cables, protection, and settings).\n"
            f"3. **Pricing:** Market prices as of **{_price_date}** "
            "(or custom installer rates in Seller Mode).\n\n"
            "*The AI asks and explains; it never changes a number.*"
        )

    tab_q, tab_s, tab_c = st.tabs(["Quote", "Settings", "All checks"])
    with tab_q:
        render_safety_strip(result)
        render_one_page_quote(result, bos_tier=bos_tier, seller_config=seller_config)
    with tab_s:
        render_inverter_settings_card(result)
    with tab_c:
        render_checks_audit(result)


def _render_starters(turn: int) -> str | None:
    """Example requests on an empty chat: one tap starts a full design."""
    with st.container(key="starters"):
        st.caption("Try an example, or type your own below:")
        for i, (label, text) in enumerate(STARTERS):
            if st.button(label, key=f"starter_{turn}_{i}", width="stretch"):
                return text
    return None


CHAT_LANGUAGES = {"Auto": "auto", "English": "en", "Roman Urdu": "ru"}
WELCOME_TEXT = {
    "ru": (
        "Assalam-o-Alaikum! Main **SolarSizer\u00a0AI** hoon. "
        "Apna shehar (city), mahana bijli ka bill (units) ya appliances, aur backup ki zaroorat batayein."
    ),
    "en": (
        "Assalam-o-Alaikum! I am **SolarSizer\u00a0AI**. "
        "Tell me your city, monthly electricity units (from the bill) or appliances, and whether you need backup."
    ),
}
CHAT_PLACEHOLDER = {
    "auto": "e.g. Quetta, 600 units, 4 h backup",
    "en": "e.g. Lahore, 600 units, 4 h backup",
    "ru": "Maslan: Quetta, 600 units, 4 ghante",
}


QUICK_REPLY_CSS_TEMPLATE = """
<style>
.st-key-qr_card {
  border: 1px solid var(--ss-border);
  background: var(--ss-surface);
  border-radius: 14px;
  padding: 12px 14px 8px 14px;
  margin-top: 6px;
}
.st-key-qr_card [data-testid="stElementContainer"],
.st-key-qr_card [data-testid="stButtonGroup"] {
  width: 100% !important;
  max-width: 100% !important;
}
.st-key-qr_card [data-testid="stButtonGroup"] > div {
  display: grid !important;
  grid-template-columns: repeat(__COLS__, minmax(0, 1fr)) !important;
  gap: 8px !important;
  width: 100% !important;
  max-width: 100% !important;
}
.st-key-qr_card [data-testid="stButtonGroup"] button {
  min-height: 44px !important;
  width: 100%;
  justify-content: center;
  text-align: center;
  font-size: 0.9rem;
  padding: 6px 10px;
  white-space: normal;
  line-height: 1.2;
  margin: 0;
  border-radius: 10px !important;
  border: 1.5px solid #D97706 !important;
  font-weight: 650;
}
.st-key-qr_card [data-testid="stButtonGroup"] button:last-child {
  border-style: dashed !important;
  border-color: #94A3B8 !important;
}
.st-key-qr_card [data-testid="stFormSubmitButton"] button { min-height: 46px !important; }
.st-key-qr_card [data-testid="stTextInput"] input { min-height: 46px !important; font-size: 1rem; }
</style>
"""


def _render_quick_reply_card(options: list[dict[str, Any]], turn: int) -> tuple[str | None, str]:
    """Next open question as a clean 2x2 (or 3-col for short tokens) tap card with Other & You choose."""
    group = options[0]
    own = group.get("own_label") or ""
    ru = bool(group.get("roman_urdu"))
    labels = [label for label, _ in group["choices"]] + ([own] if own else [])
    cols = 2 if (len(labels) == 4 or len(labels) == 2 or max(len(x) for x in labels) > 9) else 3
    st.markdown(QUICK_REPLY_CSS_TEMPLATE.replace("__COLS__", str(cols)), unsafe_allow_html=True)
    with st.container(key="qr_card"):
        n = len(options)
        step = (
            (f"{n} sawal baqi" if ru else f"{n} questions left")
            if n > 1
            else ("Aakhri sawal" if ru else "Last question")
        )
        st.markdown(
            f"**{group['title']}** &nbsp;<span style='color:var(--ss-muted);font-size:12.5px'>{step}</span>",
            unsafe_allow_html=True,
        )
        pick = st.pills(
            group["title"],
            labels,
            selection_mode="single",
            label_visibility="collapsed",
            key=f"qr_{turn}_{group['field']}",
        )
        if pick and pick == own:
            with st.form(key=f"qr_form_{turn}_{group['field']}", border=False, clear_on_submit=True):
                hint = group.get("own_hint") or ""
                val = st.text_input(
                    group["title"],
                    label_visibility="collapsed",
                    placeholder=(f"Maslan: {hint}" if ru else f"e.g. {hint}") if hint else "",
                )
                sent = st.form_submit_button("Bhejein ➤" if ru else "Send ➤", width="stretch", type="primary")
            if sent and val and val.strip():
                text = own_answer_text(group["field"], val, ru) if own_answer_text else val.strip()
                return text, "typed"
            return None, "tap"
        st.caption(
            "Galat tap? Chat mein sahi jawab likh dein."
            if ru
            else "Wrong tap? Type the right answer in the chat."
        )
    if pick:
        return dict(group["choices"]).get(pick), "tap"
    return None, "tap"


def _execute_preset_into_state(
    preset_name: str,
    panel_label: str,
    inv_label: str,
    bat_choice: str,
    sel_panel: dict[str, Any] | None,
    sel_inverter: dict[str, Any] | None,
    sel_battery: dict[str, Any] | None,
    user_bubble: str | None = None,
) -> None:
    """Run a preset through run_preset() and record its result in session_state (shared by sidebar and starter)."""
    st.session_state.prev_result = None
    st.session_state.last_what_if = None
    st.session_state.latest_source = "preset"
    st.session_state.active_preset = preset_name
    st.session_state.run_signature = (preset_name, panel_label, inv_label, bat_choice)
    res = run_preset(
        preset_name,
        module_override=sel_panel,
        inverter_override=sel_inverter,
        battery_override=sel_battery,
    )
    st.session_state.latest_result = res
    plain_lbl = PRESET_PLAIN_LABELS.get(preset_name) or re.sub(r"\s*\([^)]*\)", "", preset_name).strip()
    bubble = user_bubble or f"Demo: {plain_lbl}"
    st.session_state.messages.append({"role": "user", "content": bubble, "source": "preset"})
    status_msg = _preset_ready_message(preset_name, str(res.get("status") or ""))
    st.session_state._scroll_dossier_seq = int(st.session_state.get("_scroll_dossier_seq", 0)) + 1
    st.session_state.messages.append(
        {"role": "assistant", "content": status_msg, "source": "preset", "has_result": True}
    )
    st.session_state.quick_options = []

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
    if "prev_result" not in st.session_state:
        st.session_state.prev_result = None
    if "latest_source" not in st.session_state:
        st.session_state.latest_source = None
    if "last_what_if" not in st.session_state:
        st.session_state.last_what_if = None
    if "active_preset" not in st.session_state:
        st.session_state.active_preset = PRESET_NAMES[0]
    if "ai_busy_notice" not in st.session_state:
        st.session_state.ai_busy_notice = False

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
        st.caption("Verified Rooftop Solar Design + Bilingual Assistant")
        if _smart_chat_on():
            st.success("⚡ Smart chat: on")
        elif BACKEND_AVAILABLE:
            st.info("💬 Quick mode: your design is still checked by the engine")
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
            if st.session_state.active_preset in PRESET_NAMES
            else 0,
        )

        # Equipment & BOS Customizer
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
            _execute_preset_into_state(
                preset, panel_label, inv_label, bat_choice, sel_panel, sel_inverter, sel_battery
            )
            st.rerun()

        if st.button("🗑️ Clear Chat", width="stretch"):
            st.session_state.messages = st.session_state.messages[:1]
            st.session_state.latest_result = None
            st.session_state.prev_result = None
            st.session_state.latest_source = None
            st.session_state.last_what_if = None
            st.session_state.quick_options = []
            st.session_state.ai_busy_notice = False
            st.rerun()

    # --- Header & Design Brief Ribbon ---
    mode_tag = (
        "Seller Mode"
        if is_seller_mode
        else ("Live AI" if _smart_chat_on() else ("Quick mode" if BACKEND_AVAILABLE else "Demo mode"))
    )
    _latest = st.session_state.get("latest_result")
    _opts = st.session_state.get("quick_options") or []

    st.markdown(APP_CSS, unsafe_allow_html=True)
    st.markdown(_render_hero_html(mode_tag, _latest), unsafe_allow_html=True)
    _brief_items = _design_brief_items(_latest, _opts)
    if _brief_items:
        st.markdown(_render_brief_html(_brief_items), unsafe_allow_html=True)
    if st.session_state.get("ai_busy_notice"):
        st.info(BUSY_AI_MESSAGE)

    # --- Desktop 37 / 63 Engineering Split + Single-Column Phone (Chat First) ---
    _col_chat, _col_panel = st.columns([0.37, 0.63], gap="large")
    with _col_chat:
        with st.container(key="chat_head", horizontal=True, vertical_alignment="center"):
            st.markdown("<div class='ss-section'>SolarSizer Copilot</div>", unsafe_allow_html=True)
            _lang_label = st.segmented_control(
                "Reply language",
                list(CHAT_LANGUAGES),
                default="Auto",
                key="chat_lang",
                label_visibility="collapsed",
                help="Auto replies in the language you type. Tap options stay in English.",
            )
        _lang = CHAT_LANGUAGES.get(_lang_label or "Auto", "auto")
        _all_msgs = st.session_state.messages
        _recent_n = 6
        if len(_all_msgs) > _recent_n:
            with st.expander(f"Earlier messages ({len(_all_msgs) - _recent_n})", expanded=False):
                for msg in _all_msgs[:-_recent_n]:
                    with st.chat_message(msg["role"], avatar=AVATARS.get(msg["role"])):
                        st.markdown(msg["content"])
        _res_idx = max((i for i, m in enumerate(_all_msgs) if m.get("has_result")), default=None)
        for i, msg in enumerate(_all_msgs):
            if i < len(_all_msgs) - _recent_n:
                continue
            with st.chat_message(msg["role"], avatar=AVATARS.get(msg["role"])):
                if msg.get("welcome"):
                    st.markdown(WELCOME_TEXT["en" if _lang == "en" else "ru"])
                elif i == _res_idx and _latest is not None:
                    render_result_message(msg, _latest, bos_tier, seller_config, technical=is_seller_mode)
                else:
                    st.markdown(msg["content"])

        tapped, tapped_source = None, "tap"
        if not any(m.get("role") == "user" for m in _all_msgs):
            _starter = _render_starters(len(_all_msgs))
            if _starter:
                if _starter.startswith(PRESET_STARTER_PREFIX):
                    _p_name = _starter.removeprefix(PRESET_STARTER_PREFIX)
                    _execute_preset_into_state(
                        _p_name,
                        panel_label,
                        inv_label,
                        bat_choice,
                        sel_panel,
                        sel_inverter,
                        sel_battery,
                        user_bubble=PRESET_STARTER_BUBBLES.get(_p_name, f"Demo: {_p_name}"),
                    )
                    st.rerun()
                tapped, tapped_source = _starter, "typed"
        if _opts and _all_msgs and _all_msgs[-1].get("role") == "assistant":
            tapped, tapped_source = _render_quick_reply_card(_opts, len(_all_msgs))

    user_prompt = st.chat_input(CHAT_PLACEHOLDER[_lang])
    _source = None
    _pending = st.session_state.pop("_pending_chat", None)
    _pending_wi = st.session_state.pop("_pending_what_if", None)
    if not user_prompt and _pending:
        user_prompt, _source = _pending, "typed"
    elif not user_prompt and tapped:
        user_prompt, _source = tapped, tapped_source
        _pending_wi = None
    else:
        _pending_wi = None

    if user_prompt:
        _msg = {"role": "user", "content": user_prompt}
        if _source == "tap":
            _msg["source"] = "tap"
        st.session_state.messages.append(_msg)
        with st.chat_message("user", avatar=AVATARS["user"]):
            st.markdown(user_prompt)

        st.session_state.quick_options = []
        st.session_state.ai_busy_notice = False
        _made_result = False
        _had_smart_key = _smart_chat_on()

        if BACKEND_AVAILABLE and chat_turn_with_options is not None:
            _det = _FallbackDetector()
            _agent_log = _logging.getLogger("solarsizer.agent")
            _agent_log.addHandler(_det)
            try:
                with st.status("Designing your system…", expanded=False) as _st_prog:
                    st.write("Reading your message")
                    st.write("Sizing panels, inverter and battery")
                    st.write("Checking the safety rules")
                    st.write("Pricing")
                    reply_text, pipeline_result, st.session_state.quick_options = chat_turn_with_options(
                        user_prompt, st.session_state.messages, language=_lang
                    )
                    if pipeline_result is not None and pipeline_result.get("checks"):
                        _b_txt, _ = _checks_summary_text(pipeline_result["checks"])
                        _clean = _b_txt.lstrip("✓✕ ").strip()
                        if _clean.startswith("All "):
                            _clean = "all " + _clean[4:]
                        _st_prog.update(
                            label=f"Done: {_clean}",
                            state="complete" if pipeline_result.get("status") == "ok" else "error",
                        )
                    elif st.session_state.quick_options:
                        _q_title = str(st.session_state.quick_options[0].get("title") or "details").lower()
                        _st_prog.update(label=f"Next question: {_q_title}", state="complete")
                    else:
                        _st_prog.update(label="Done", state="complete")
            except Exception:
                st.session_state.ai_busy_notice = True
                pipeline_result = None
                reply_text = BUSY_AI_MESSAGE
            finally:
                _agent_log.removeHandler(_det)

            if _had_smart_key and _det.fell_back:
                st.session_state.ai_busy_notice = True

            if pipeline_result is not None:
                if _pending_wi:
                    st.session_state.last_what_if = _pending_wi
                else:
                    st.session_state.last_what_if = None
                    if st.session_state.get("latest_source") == "chat" and st.session_state.get("latest_result") is not None:
                        st.session_state.prev_result = st.session_state.latest_result
                    else:
                        st.session_state.prev_result = None
                st.session_state.latest_result = pipeline_result
                st.session_state.latest_source = "chat"
                st.session_state.run_signature = ("chat", panel_label, inv_label, bat_choice)
                st.session_state._scroll_dossier_seq = int(st.session_state.get("_scroll_dossier_seq", 0)) + 1
                _made_result = True
        elif BACKEND_AVAILABLE and chat_backend_turn is not None:
            try:
                with st.status("Designing your system…", expanded=False) as _st_prog:
                    st.write("Reading your message")
                    st.write("Sizing panels, inverter and battery")
                    st.write("Checking the safety rules")
                    st.write("Pricing")
                    reply_text, pipeline_result = chat_backend_turn(
                        user_prompt, st.session_state.messages
                    )
                    _st_prog.update(label="Done", state="complete")
            except Exception:
                st.session_state.ai_busy_notice = True
                pipeline_result = None
                reply_text = BUSY_AI_MESSAGE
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
                "Chat ke neeche report mein safety checks, PDF quote aur inverter settings dekhein."
            )

        _reply = {"role": "assistant", "content": reply_text}
        if st.session_state.get("latest_result") is not None and _made_result:
            _reply["has_result"] = True
        st.session_state.messages.append(_reply)
        st.rerun()

    with _col_panel:
        render_design_panel(
            st.session_state.get("latest_result"),
            bos_tier,
            seller_config,
            is_seller_mode,
            (preset, panel_label, inv_label, bat_choice),
        )
        _seq = int(st.session_state.get("_scroll_dossier_seq", 0))
        _msg_n = len(st.session_state.get("messages") or [])
        _scroll_tok = (_seq, _msg_n)
        if _msg_n > 1 and _scroll_tok != st.session_state.get("_scrolled_tok"):
            st.session_state._scrolled_tok = _scroll_tok
            _reset_panel = "true" if _seq != st.session_state.get("_scrolled_dossier_seq") else "false"
            st.session_state._scrolled_dossier_seq = _seq
            import streamlit.components.v1 as _components
            _components.html(
                f"""<script>
                (function() {{
                  var doc = window.parent && window.parent.document;
                  if (!doc || window.parent.innerWidth < 641 || window.parent.innerHeight < 820) return;
                  var syncPanes = function() {{
                    var el = doc.querySelector('.ss-hero');
                    while (el) {{
                      if (el.scrollTop) el.scrollTop = 0;
                      el = el.parentElement;
                    }}
                    doc.querySelectorAll('[data-testid="stMain"], [data-testid="stAppViewContainer"], .stMain').forEach(function(n) {{
                      if (n.scrollTop) n.scrollTop = 0;
                    }});
                    var chatCol = doc.querySelector('[data-testid="stColumn"]:has(.st-key-chat_head)');
                    if (chatCol) chatCol.scrollTop = chatCol.scrollHeight;
                    if ({_reset_panel}) {{
                      var panel = doc.querySelector('[data-testid="stColumn"]:has(.st-key-rc_panelcard)');
                      if (panel) panel.scrollTop = 0;
                    }}
                    window.parent.scrollTo(0, 0);
                  }};
                  syncPanes();
                  setTimeout(syncPanes, 120);
                  setTimeout(syncPanes, 350);
                  setTimeout(syncPanes, 700);
                }})();
                </script><!-- tok:{_seq}:{_msg_n} -->""",
                height=0,
            )


if __name__ == "__main__":
    main()
