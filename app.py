"""
SolarSizer-AI — Streamlit Front End (app.py)
============================================
Bilingual-ready Streamlit UI for SolarSizer-AI (PakAngels Cohort 12 Mid-Term Hackathon).

Features:
1. Chat panel (English + Roman Urdu) — auto-wires to `agent.py` when present,
   with a built-in deterministic demo fallback so UI and engine can be tested standalone.
2. Hard / Soft Safety Warning Strip, Primary Blocker Gate, Required Notes, and Auto-Fix Banner.
3. One-Page Customer Quote (strictly gated on `status == "ok"`) with itemized CAPEX table,
   indicative payback range, and one-click Markdown quote download.
4. Inverter Settings Card (Voltronic Prog map for Voltronic models, generic baseline card otherwise).
5. Full Engineering Checks Audit Table (C1.1-C8.6).
"""

from __future__ import annotations

from typing import Any
import streamlit as st

from solarsizer_engine import run_design_pipeline

# Optional wiring to the tool-calling chat backend (plug-and-play when agent.py is present)
try:
    from agent import handle_chat_turn as chat_backend_turn  # type: ignore
    BACKEND_AVAILABLE = True
except Exception:
    chat_backend_turn = None
    BACKEND_AVAILABLE = False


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

CITIES = {
    "Quetta": {"name": "Quetta", "Y_annual": 5.35, "Y_winter": 3.95, "T_min": -15.0, "T_amb_max": 40.0},
    "Lahore": {"name": "Lahore", "Y_annual": 4.45, "Y_winter": 2.80, "T_min": -1.0, "T_amb_max": 47.0},
    "Islamabad": {"name": "Islamabad", "Y_annual": 4.55, "Y_winter": 3.10, "T_min": -3.0, "T_amb_max": 46.0},
    "Karachi": {"name": "Karachi", "Y_annual": 4.90, "Y_winter": 4.15, "T_min": 5.0, "T_amb_max": 45.0},
    "Multan": {"name": "Multan", "Y_annual": 4.70, "Y_winter": 3.05, "T_min": -1.0, "T_amb_max": 49.0},
    "Peshawar": {"name": "Peshawar", "Y_annual": 4.60, "Y_winter": 3.10, "T_min": -2.0, "T_amb_max": 47.0},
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
        "model": "10kW 3-Phase Hybrid (Inverex Nitrox / GoodWe ET)",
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
    "max_c_ch": 0.12,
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


def _format_payback_short(fin: dict[str, Any]) -> str:
    pb_flat = fin.get("PB_flat", fin.get("PB_simple"))
    pb_esc = fin.get("PB_escalated")
    if pb_flat is not None and pb_esc is not None:
        return f"{pb_flat:.1f} – {pb_esc:.1f} yrs"
    if pb_flat is not None:
        return f"{pb_flat:.1f} yrs"
    return "N/A (>25 yrs)"


def _format_payback_line(fin: dict[str, Any]) -> str:
    pb_flat = fin.get("PB_flat", fin.get("PB_simple"))
    pb_esc = fin.get("PB_escalated")
    if pb_flat is not None and pb_esc is not None:
        return (
            f"Indicative payback: {pb_flat:.2f} – {pb_esc:.2f} years "
            "(flat tariff – 5%/yr tariff rise; indicative, prices not final)"
        )
    if pb_flat is not None:
        return f"Indicative payback: {pb_flat:.2f} years (indicative, prices not final)"
    return "Indicative payback: >25 years / N/A (indicative, prices not final)"


def run_preset(preset_name: str) -> dict[str, Any]:
    """Run one of the 5 verified demo scenarios directly through solarsizer_engine."""
    if preset_name == "Quetta Home — 5 kW Voltronic / Veyron (Prog Map Demo)":
        return run_design_pipeline(
            city=CITIES["Quetta"],
            module=PANEL_580W,
            inverter_catalog=[INVERTER_CATALOG[5]],
            battery_spec=BATTERY_LFP_51V,
            ampacity_table=AMPACITY_TABLE,
            prices=PRICES_PKR,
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
            module=PANEL_580W,
            inverter_catalog=[INVERTER_CATALOG[1]],
            battery_spec=BATTERY_LFP_51V,
            ampacity_table=AMPACITY_TABLE,
            prices=PRICES_PKR,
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
            module=PANEL_580W,
            inverter_catalog=INVERTER_CATALOG,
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
            module=PANEL_580W,
            inverter_catalog=INVERTER_CATALOG,
            battery_spec=BATTERY_LFP_51V,
            ampacity_table=AMPACITY_TABLE,
            prices=PRICES_PKR,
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
        module=PANEL_580W,
        inverter_catalog=INVERTER_CATALOG,
        battery_spec=BATTERY_LFP_51V,
        ampacity_table=AMPACITY_TABLE,
        prices=PRICES_PKR,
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


def build_quote_markdown(result: dict[str, Any]) -> str:
    """Build a downloadable Markdown summary of a verified solar quote."""
    d = result["design"]
    pv = d["pv"]
    inv = d["inverter"]
    strings = d["strings"]
    bat = d["battery"]
    bos = d["bos"]
    fin = d["financials"]
    settings = d["settings"]
    req_notes = result.get("required_notes", [])

    panel_w = int(round(pv.get("panel_p_mp", 580.0)))
    pb_line = _format_payback_line(fin)
    lines = [
        "# SolarSizer-AI — Verified Rooftop Solar Quote",
        "",
    ]
    if req_notes:
        lines.append("## Required Before Purchase")
        for note in req_notes:
            lines.append(f"- {note}")
        lines.append("")

    lines.extend([
        "## System Summary",
        f"- **PV Array:** {strings['P_pv_real_final']:.2f} kWp ({strings['N_mod_final']} x {panel_w}W — {pv.get('panel_model', f'{panel_w}W Module')})",
        f"- **String Layout:** {strings['N_strings']} string(s) x {strings['N_s']} panels (Cold Voc: {strings['V_oc_max_str']} V | Hot Vmp: {strings['V_mp_hot_str']} V | DC/AC: {strings['R_dc_ac']})",
        f"- **Inverter:** {inv['selected_model']} ({inv['p_rated_kw']} kW, {inv.get('phase', 'N/A')})",
        f"- **Battery Bank:** {bat['E_batt_real']:.2f} kWh ({bat['N_units']} units, {bat['chemistry']})" if bat else "- **Battery Bank:** None (On-Grid System)",
        f"- **Expected Year-1 Generation:** {pv['E_yr_1']:,.0f} kWh/yr | **Roof Area:** {pv['A_need']:.1f} m2",
        f"- **Estimated CAPEX (as of {fin['price_as_of']}):** PKR {fin['C_cap_low']:,.0f} - PKR {fin['C_cap_high']:,.0f}",
        f"- **Estimated Year-1 Savings:** PKR {fin['S_1']:,.0f}",
        f"- **{pb_line}**",
        "",
        "## Itemized Budgetary CAPEX (PKR)",
        "| Item | Qty | Low (PKR) | High (PKR) |",
        "| --- | --- | ---: | ---: |",
    ])
    for item in fin.get("capex_breakdown", {}).values():
        if item["qty"] == 0 and item["low"] == 0 and item["high"] == 0:
            continue
        lines.append(
            f"| {item['label']} | {item['qty']} {item['unit']} | {item['low']:,.0f} | {item['high']:,.0f} |"
        )
    lines.append(f"| **Total Budgetary CAPEX** | — | **{fin['C_cap_low']:,.0f}** | **{fin['C_cap_high']:,.0f}** |")

    lines.extend([
        "",
        "## Cables & Protection (BOS)",
        f"- **PV DC String:** {bos['cables']['pv']['mm2']} mm2 H1Z2Z2-K (VD: {bos['cables']['pv']['vd_pct']}%) | SPD: {bos['protection']['pv_spd']['type']} ({bos['protection']['pv_spd']['ucpv_v']} V)",
        f"- **AC Output:** {bos['cables']['ac']['mm2']} mm2 Cu (VD: {bos['cables']['ac']['vd_pct']}%) | Breaker: {bos['protection']['ac_breaker']['poles']}P {bos['protection']['ac_breaker']['rating_a']}A MCB + 30mA Type A RCD",
    ])
    if bos["cables"]["battery"]:
        bc = bos["cables"]["battery"]
        bb = bos["protection"]["bat_breaker"]
        lines.append(
            f"- **Battery DC:** {bc['mm2']} mm2 XLPE (VD: {bc['vd_pct']}%) | Protection: {bb['rating_a']}A {bb['type']} ({bb['breaking_ka']} kA)"
        )

    card = settings.get("settings_card") or {}
    lines.extend(["", "## Inverter Commissioning Settings (Baseline)"])
    if card.get("brand_map"):
        prog_map = card.get("program_map") or settings.get("voltronic_program_map", {})
        lines.extend(["| Program / Parameter | Recommended Setting |", "| --- | --- |"])
        for k, v in prog_map.items():
            lines.append(f"| {k} | {v} |")
    else:
        if card.get("note"):
            lines.append(f"*{card['note']}*")
            lines.append("")
        rec_vals = card.get("recommended_values", {})
        if rec_vals:
            lines.extend(["| Parameter | Recommended Value |", "| --- | --- |"])
            for k, v in rec_vals.items():
                label = GENERIC_PARAM_LABELS.get(k, k.replace("_", " ").title())
                lines.append(f"| {label} | {v} |")

    lines.extend([
        "",
        "*Note: Budgetary engineering estimate (indicative, prices not final). Final site installation and inverter parameters must be verified by a qualified electrical engineer / PEC-licensed installer.*",
    ])
    return "\n".join(lines)


# =============================================================================
# UI RENDERING COMPONENTS
# =============================================================================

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

    # Show detailed hard fails if not already structured under primary_blocker / other_issues
    if not (status == "needs_input" and primary_blocker_id):
        for hf in hard_fails:
            st.error(f"**[{hf['id']}] {hf['name']}:** {hf['message']}  \n*Recommended Fix:* {hf.get('fix') or 'Adjust inputs.'}")

    for note in req_notes:
        st.warning(f"📌 **{note}**")

    for sw in soft_warns:
        st.warning(f"⚠️ **[{sw['id']}] {sw['name']}:** {sw['message']}  \n*Advisory:* {sw.get('fix') or 'Verify on site.'}")


def render_one_page_quote(result: dict[str, Any]) -> None:
    """Render the One-Page Customer Quote (strictly gated on status == 'ok')."""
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

    panel_w = int(round(pv.get("panel_p_mp", 580.0)))
    pb_val = _format_payback_short(fin)
    pb_line = _format_payback_line(fin)

    hdr_col, dl_col = st.columns([3.0, 1.2])
    with hdr_col:
        st.subheader("📄 One-Page Verified Solar Quote")
    with dl_col:
        st.download_button(
            label="⬇️ Download Quote (.md)",
            data=build_quote_markdown(result),
            file_name="solarsizer_verified_quote.md",
            mime="text/markdown",
            width="stretch",
        )

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("PV", f"{strings['P_pv_real_final']:.2f} kWp", f"{strings['N_mod_final']} × {panel_w}W")
    c2.metric("Inverter", f"{inv['p_rated_kw']} kW", inv["selected_model"])
    if bat:
        c3.metric("Battery", f"{bat['E_batt_real']:.2f} kWh", f"{bat['N_units']} units ({bat['chemistry']})")
    else:
        c3.metric("Battery", "None", "On-Grid")
    c4.metric("Payback", pb_val, f"Yr-1: PKR {fin['S_1']:,.0f}")

    st.markdown(
        f"**Estimated Budgetary CAPEX (as of {fin['price_as_of']}):** "
        f"`PKR {fin['C_cap_low']:,.0f} – PKR {fin['C_cap_high']:,.0f}`  \n"
        f"**{pb_line}**  \n"
        f"**String Configuration:** `{strings['N_strings']} string(s) × {strings['N_s']} panels` "
        f"(Cold $V_{{oc}}$: `{strings['V_oc_max_str']} V` | Hot $V_{{mp}}$: `{strings['V_mp_hot_str']} V` | DC/AC: `{strings['R_dc_ac']}`)  \n"
        f"**Expected Year-1 Generation:** `{pv['E_yr_1']:,.0f} kWh/yr` | **Estimated Roof Area:** `{pv['A_need']:.1f} m²`"
    )

    breakdown = fin.get("capex_breakdown")
    if breakdown:
        with st.expander("💰 Itemized Budgetary CAPEX Breakdown (PKR)", expanded=True):
            capex_rows = []
            for item in breakdown.values():
                if item["qty"] == 0 and item["low"] == 0 and item["high"] == 0:
                    continue
                capex_rows.append({
                    "Component": item["label"],
                    "Qty": f"{item['qty']} {item['unit']}",
                    "Low (PKR)": f"{item['low']:,.0f}",
                    "High (PKR)": f"{item['high']:,.0f}",
                })
            capex_rows.append({
                "Component": "Total Budgetary CAPEX",
                "Qty": "—",
                "Low (PKR)": f"{fin['C_cap_low']:,.0f}",
                "High (PKR)": f"{fin['C_cap_high']:,.0f}",
            })
            st.table(capex_rows)

    with st.expander("🔌 Cables & Protection (BOS Summary)", expanded=False):
        pv_c = bos["cables"]["pv"]
        ac_c = bos["cables"]["ac"]
        rows = [
            {"Circuit": "PV DC String", "Cable": f"{pv_c['mm2']} mm² H1Z2Z2-K", "Voltage Drop": f"{pv_c['vd_pct']}%", "Protection": f"{bos['protection']['pv_spd']['type']} ({bos['protection']['pv_spd']['ucpv_v']} V)"},
            {"Circuit": "AC Output", "Cable": f"{ac_c['mm2']} mm² Cu", "Voltage Drop": f"{ac_c['vd_pct']}%", "Protection": f"{bos['protection']['ac_breaker']['poles']}P {bos['protection']['ac_breaker']['rating_a']}A MCB + 30mA Type A RCD"},
        ]
        if bos["cables"]["battery"]:
            bc = bos["cables"]["battery"]
            bb = bos["protection"]["bat_breaker"]
            rows.append({"Circuit": "Battery DC", "Cable": f"{bc['mm2']} mm² XLPE", "Voltage Drop": f"{bc['vd_pct']}%", "Protection": f"{bb['rating_a']}A {bb['type']} ({bb['breaking_ka']} kA)"})
        st.table(rows)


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

def main() -> None:
    st.set_page_config(
        page_title="SolarSizer-AI",
        page_icon="☀️",
        layout="wide",
        initial_sidebar_state="collapsed",
    )

    if "messages" not in st.session_state:
        st.session_state.messages = [
            {
                "role": "assistant",
                "content": (
                    "Assalam-o-Alaikum! Main **SolarSizer-AI** hoon. "
                    "Apna shehar (city), mahana bijli ka bill (units) ya appliances, aur backup ki zaroorat batayein — "
                    "ya sidebar se **Quick Demo Scenario** chalayein."
                ),
            }
        ]
    if "latest_result" not in st.session_state:
        st.session_state.latest_result = None

    # --- Sidebar: Demo Presets & Backend Status ---
    with st.sidebar:
        st.title("☀️ SolarSizer-AI")
        st.caption("Deterministic Solar Engineering + Bilingual Assistant")
        if BACKEND_AVAILABLE:
            st.success("⚡ Chat Backend: Connected (`agent.py`)")
        else:
            st.info("🧪 Engine Direct Mode (waiting for `agent.py` wiring)")

        st.divider()
        st.subheader("Quick Demo Presets")
        preset = st.selectbox(
            "Choose a verified scenario:",
            [
                "Quetta Winter Overvoltage Auto-Fix (Demo Moment)",
                "Quetta Home — 5 kW Voltronic / Veyron (Prog Map Demo)",
                "Lahore Home — 10 kW 3-Phase Hybrid with LFP",
                "Quetta Shop — 5 kW 3-Phase On-Grid",
                "Islamabad 1-Phase Export Blocker (NEPRA Cap)",
            ],
        )
        if st.button("▶ Run Selected Scenario", width="stretch", type="primary"):
            res = run_preset(preset)
            st.session_state.latest_result = res
            st.session_state.messages.append({"role": "user", "content": f"Run preset: {preset}"})
            status_msg = (
                f"Design complete for **{preset}** (`status: {res['status']}`). "
                "See the Safety Strip, One-Page Quote, and Inverter Settings Card below."
            )
            st.session_state.messages.append({"role": "assistant", "content": status_msg})

        if st.button("🗑️ Clear Chat", width="stretch"):
            st.session_state.messages = st.session_state.messages[:1]
            st.session_state.latest_result = None
            st.rerun()

    # --- Header with Demo Mode Badge ---
    if BACKEND_AVAILABLE:
        st.markdown("## ☀️ SolarSizer-AI")
    else:
        st.markdown(
            "## ☀️ SolarSizer-AI &nbsp; "
            "<span style='font-size:0.85rem; color:#6c757d; font-weight:normal;'>Demo mode</span>",
            unsafe_allow_html=True,
        )

    # --- Stacked Layout (Phone-Friendly: Chat above, Report below) ---
    st.subheader("💬 Bilingual Solar Assistant (English / Roman Urdu)")
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    user_prompt = st.chat_input("e.g., Quetta mein ghar hai, 750 units bill, 4 ghante backup chahiye...")
    if user_prompt:
        st.session_state.messages.append({"role": "user", "content": user_prompt})
        with st.chat_message("user"):
            st.markdown(user_prompt)

        if BACKEND_AVAILABLE and chat_backend_turn is not None:
            reply_text, pipeline_result = chat_backend_turn(
                user_prompt, st.session_state.messages
            )
            if pipeline_result is not None:
                st.session_state.latest_result = pipeline_result
        else:
            # Standalone fallback until agent.py is connected
            lower = user_prompt.lower()
            if "quetta" in lower and ("shop" in lower or "dukan" in lower or "on-grid" in lower):
                res = run_preset("Quetta Shop — 5 kW 3-Phase On-Grid")
            elif "quetta" in lower:
                res = run_preset("Quetta Winter Overvoltage Auto-Fix (Demo Moment)")
            elif "islamabad" in lower or "5 kw" in lower or "single" in lower:
                res = run_preset("Islamabad 1-Phase Export Blocker (NEPRA Cap)")
            else:
                res = run_preset("Lahore Home — 10 kW 3-Phase Hybrid with LFP")
            st.session_state.latest_result = res
            reply_text = (
                f"Engine run complete (`status: {res['status']}`). "
                "Neeche safety checks, quote aur inverter settings check karein. "
                "*(Note: Running in direct engine mode until `agent.py` is connected.)*"
            )

        st.session_state.messages.append({"role": "assistant", "content": reply_text})
        st.rerun()

    st.divider()
    if st.session_state.latest_result is not None:
        render_safety_strip(st.session_state.latest_result)
        render_one_page_quote(st.session_state.latest_result)
        render_inverter_settings_card(st.session_state.latest_result)
        render_checks_audit(st.session_state.latest_result)
    else:
        st.info("👈 Open the sidebar to select a **Quick Demo Preset** or type a prompt below in English / Roman Urdu to generate a verified solar design.")


if __name__ == "__main__":
    main()
