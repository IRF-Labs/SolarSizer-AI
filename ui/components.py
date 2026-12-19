"""Reusable UI components for SolarSizer AI."""
from __future__ import annotations

from datetime import datetime
import html
import math
import re
from typing import Any

import streamlit as st

from ui.styles import svg_icon


def format_lakh_range(low: float, high: float) -> str:
    """Format a PKR range compactly in lakh (e.g. 'PKR 10.5 \u2013 12.9 lakh')."""
    return f"PKR {low / 100_000.0:.1f} \u2013 {high / 100_000.0:.1f} lakh"


def format_price_date(raw: str | None) -> str:
    """Format ISO price date ('2026-12-17') into human-readable '17 Dec 2026'."""
    if not raw:
        return "17 Dec 2026"
    s = str(raw).strip()
    try:
        dt = datetime.strptime(s, "%Y-%m-%d")
        return f"{dt.day} {dt.strftime('%b %Y')}"
    except ValueError:
        return s


def format_payback_text(raw: str | None) -> str:
    """Normalize payback ranges to en dash and full 'years' (e.g. '3.6 \u2013 3.9 years')."""
    if not raw:
        return "N/A"
    s = str(raw).strip()
    s = re.sub(r"\s*-\s*", " \u2013 ", s)
    s = re.sub(r"\byrs\b", "years", s)
    s = re.sub(r"\byr\b", "year", s)
    return s


def plain_failure_text(check: dict[str, Any]) -> str:
    """Return concise plain-English failure wording instead of pass-like check names."""
    cid = str(check.get("id") or "")
    msg = str(check.get("message") or "")
    limit = check.get("limit")

    if cid == "C4.8":
        if "three_phase" in msg and "single_phase" in msg:
            return "3-phase inverter on a 1-phase supply"
        if "single_phase" in msg and "three_phase" in msg:
            return "1-phase inverter on a 3-phase supply"
        return "Inverter phase does not match your supply"
    if cid == "C4.7":
        if isinstance(limit, (int, float)):
            return f"Inverter above the {float(limit):g} kW single-phase limit"
        return "Inverter above the single-phase limit"
    if cid == "C2.2":
        if isinstance(limit, (int, float)):
            return f"Inverter above the {float(limit):g} kW sanctioned load"
        return "Inverter above the sanctioned load"
    if cid == "C4.4":
        return "Inverter rating above the sanctioned load"

    clean = re.sub(r"\s+", " ", msg).strip().rstrip(".")
    return clean or str(check.get("name") or "Safety check needs a change")


def plain_autofix_sentence(fix: dict[str, Any], result: dict[str, Any]) -> str:
    """Build a plain-English explanation of an engine auto-fix from engine records."""
    import app as app_module

    cid = str(fix.get("check_id") or "")
    d = result.get("design") or {}
    inv = d.get("inverter") or {}
    strings = d.get("strings") or {}
    city_name = (result.get("design_basis") or {}).get("city") or ""
    city_cfg = app_module.CITIES.get(city_name, {})

    if cid == "C3.1" and "old_panels" in fix:
        old_p = fix["old_panels"]
        v_dc_max = inv.get("v_dc_max")
        n_str = strings.get("N_strings")
        n_s = strings.get("N_s")
        t_min = city_cfg.get("T_min")
        if isinstance(t_min, (int, float)):
            t_int = int(round(t_min))
            t_str = f"\u2212{abs(t_int)} \u00b0C" if t_int < 0 else f"{t_int} \u00b0C"
            night_part = f"On {t_str} nights"
        else:
            night_part = "On cold winter nights"
        v_part = f"{float(v_dc_max):g} V" if isinstance(v_dc_max, (int, float)) else "its maximum DC"
        if n_str and n_s:
            return (
                f"{night_part}, {old_p} panels in one string would push the voltage above "
                f"the inverter's {v_part} limit, so the engine split them into "
                f"{n_str} strings of {n_s}."
            )
    return str(fix.get("action") or "The engine adjusted the layout to clear a safety limit.")


def checks_line(card: dict[str, Any]) -> str:
    """Return the exact checks line including advisory count (never truncated)."""
    n_hard = card.get("n_hard", 0)
    hard_pass = card.get("hard_pass", 0)
    n_adv = card.get("n_adv", 0)
    adv_word = "advisory" if n_adv == 1 else "advisories"
    if hard_pass == n_hard and n_hard > 0:
        return f"All {n_hard} hard checks passed \u00b7 {n_adv} {adv_word}"
    n_fail = max(0, n_hard - hard_pass)
    return (
        f"{hard_pass} of {n_hard} hard checks passed \u00b7 "
        f"{n_fail} need a change \u00b7 {n_adv} {adv_word}"
    )


def render_utility_bar(
    context_html: str,
    page_key: str,
    *,
    page_label: str = "",
    show_lang: bool = False,
    show_start_over: bool = False,
) -> None:
    """Render the secondary utility bar: context line on left, language/reset/role controls on right."""
    if show_lang and show_start_over:
        cols = st.columns([0.46, 0.20, 0.12, 0.22], gap="small", vertical_alignment="center")
    elif show_lang:
        cols = st.columns([0.56, 0.22, 0.22], gap="small", vertical_alignment="center")
    else:
        cols = st.columns([0.74, 0.26], gap="small", vertical_alignment="center")

    mob_badge = f'<span class="ss-mob-page">{html.escape(page_label)}</span>' if page_label else ""
    with cols[0]:
        st.markdown(
            f'<div class="ss-ctx-wrap"><span class="ss-ctx-left">{mob_badge}{context_html}</span></div>',
            unsafe_allow_html=True,
        )

    idx = 1
    if show_lang:
        with cols[idx]:
            lang_opts = ["Auto", "English", "Roman Urdu"]
            cur_lang = st.session_state.get("chat_lang_label", "Auto")
            if cur_lang not in lang_opts:
                cur_lang = "Auto"
            picked_lang = st.segmented_control(
                "Reply language",
                options=lang_opts,
                default=cur_lang,
                key=f"lang_seg_{page_key}",
                label_visibility="collapsed",
            )
            if picked_lang and picked_lang != st.session_state.chat_lang_label:
                st.session_state.chat_lang_label = picked_lang
                st.rerun()
        idx += 1

    if show_start_over:
        with cols[idx]:
            if st.button("Start over", key=f"start_over_{page_key}", width="stretch"):
                import app as app_module

                st.session_state.messages = [
                    {"role": "assistant", "content": app_module.WELCOME_TEXT["ru"], "welcome": True}
                ]
                st.session_state.quick_options = []
                st.session_state.ai_busy_notice = False
                st.session_state.pending_chat_prompt = None
                st.rerun()
        idx += 1

    with cols[idx]:
        role_opts = ["Homeowner", "Installer"]
        cur_role = st.session_state.get("view_role", "Homeowner")
        if cur_role not in role_opts:
            cur_role = "Homeowner"
        seg_key = f"role_seg_{page_key}"
        if st.session_state.get(seg_key) != cur_role:
            st.session_state[seg_key] = cur_role

        def _sync_role(_k: str = seg_key) -> None:
            val = st.session_state.get(_k)
            if val in ("Homeowner", "Installer"):
                st.session_state.view_role = val

        st.segmented_control(
            "View mode",
            options=role_opts,
            key=seg_key,
            on_change=_sync_role,
            label_visibility="collapsed",
        )


def compute_energy_metrics(result: dict[str, Any]) -> dict[str, Any]:
    """Compute yearly use, solar generation, and real coverage % strictly from engine outputs."""
    d = result.get("design") or {}
    load = d.get("load") or {}
    pv = d.get("pv") or {}
    fin = d.get("financials") or {}
    mode_cfg = fin.get("model_inputs") or {}

    e_day = float(load.get("E_day_exact") or load.get("E_day") or 0.0)
    annual_use = round(e_day * 365.0)
    e_yr_1 = float(pv.get("E_yr_1") or 0.0)
    share = float(fin.get("self_consumption_share") or 0.0)
    export_mode = str(mode_cfg.get("export_mode") or "zero_export")

    if export_mode == "off_grid":
        e_self = share * annual_use
        solar_used_share = (e_self / e_yr_1) if e_yr_1 > 0 else 0.0
    else:
        e_self = share * e_yr_1
        solar_used_share = share

    coverage_pct = min(100, int(round((e_self / annual_use) * 100.0))) if annual_use > 0 else 0
    gen_pct_of_use = int(round((e_yr_1 / annual_use) * 100.0)) if annual_use > 0 else 0
    used_pct_of_gen = min(100, int(round(solar_used_share * 100.0)))

    max_val = max(annual_use, e_yr_1, 1.0)
    use_bar_pct = min(100, max(4, int(round((annual_use / max_val) * 100.0))))
    solar_used_bar_pct = min(100, int(round((e_self / max_val) * 100.0)))
    solar_surplus_bar_pct = max(0, min(100 - solar_used_bar_pct, int(round(((e_yr_1 - e_self) / max_val) * 100.0))))

    surplus_label = "exported to grid" if export_mode == "net_billing" else "not used (zero export)"
    legend_surplus = "Solar exported" if export_mode == "net_billing" else "Solar not used"

    return {
        "annual_use": annual_use,
        "e_yr_1": round(e_yr_1),
        "coverage_pct": coverage_pct,
        "gen_pct_of_use": gen_pct_of_use,
        "used_pct_of_gen": used_pct_of_gen,
        "use_bar_pct": use_bar_pct,
        "solar_used_bar_pct": solar_used_bar_pct,
        "solar_surplus_bar_pct": solar_surplus_bar_pct,
        "surplus_label": surplus_label,
        "legend_surplus": legend_surplus,
    }


def render_energy_card(result: dict[str, Any]) -> None:
    """Render the 'Your energy in a year' SVG ring and bar breakdown."""
    em = compute_energy_metrics(result)
    circ = 2.0 * math.pi * 50.0
    dash = (em["coverage_pct"] / 100.0) * circ
    html_block = f"""
    <div class="ss-card">
      <div class="ss-cov-top">
        <svg width="124" height="124" viewBox="0 0 120 120" style="flex:0 0 auto" role="img"
             aria-label="Solar covers {em['coverage_pct']}% of yearly use">
          <circle cx="60" cy="60" r="50" fill="none" stroke="var(--ss-track)" stroke-width="12"/>
          <circle cx="60" cy="60" r="50" fill="none" stroke="#16A34A" stroke-width="12"
                  stroke-dasharray="{dash:.1f} {circ:.2f}" stroke-linecap="round"
                  transform="rotate(-90 60 60)"/>
          <text x="60" y="62" text-anchor="middle" font-size="26" font-weight="800" fill="var(--ss-ink)">{em['coverage_pct']}%</text>
          <text x="60" y="80" text-anchor="middle" font-size="10.5" fill="var(--ss-mut)">of your use</text>
        </svg>
        <div>
          <p class="ss-lbl">Your energy in a year</p>
          <b class="ss-covh">Solar covers {em['coverage_pct']}% of your yearly use</b>
          <p class="ss-cap">Panels make {em['e_yr_1']:,} kWh a year ({em['gen_pct_of_use']}% of your use); {em['used_pct_of_gen']}% of it is used at home, the rest is {em['surplus_label']}.</p>
        </div>
      </div>
      <div class="ss-brow"><span>Your use</span><b>{em['annual_use']:,} kWh</b></div>
      <div class="ss-bar1"><i style="width:{em['use_bar_pct']}%;background:var(--ss-usebar)"></i></div>
      <div class="ss-brow"><span>Solar made</span><b>{em['e_yr_1']:,} kWh</b></div>
      <div class="ss-bar1"><i style="width:{em['solar_used_bar_pct']}%;background:#16A34A"></i><i style="width:{em['solar_surplus_bar_pct']}%;background:#BBF7D0"></i></div>
      <div class="ss-leg">
        <span><i style="background:var(--ss-usebar)"></i>Use</span>
        <span><i style="background:#16A34A"></i>Solar used at home</span>
        <span><i style="background:#BBF7D0"></i>{em['legend_surplus']}</span>
      </div>
    </div>
    """
    st.markdown(html_block, unsafe_allow_html=True)


def render_kpi_strip(card: dict[str, Any], result: dict[str, Any], bos_tier: str, seller_config: dict[str, Any] | None) -> None:
    """Render the 3-KPI strip with navy Yearly Saving card (first on phones, centered on desktop)."""
    from quote_pdf import compute_adjusted_capex

    d = result["design"]
    capex = compute_adjusted_capex(d["financials"], bos_tier=bos_tier, seller_config=seller_config, design=d)
    if capex["is_seller"]:
        cost_big = f"PKR {capex['total_custom']:,.0f}"
        cost_sub = "Custom shop quote"
    else:
        cost_big = format_lakh_range(capex["total_low"], capex["total_high"])
        cost_sub = f"PKR {capex['total_low']:,.0f} \u2013 {capex['total_high']:,.0f}"

    s1 = card.get("saving")
    saving_big = f"PKR {s1:,.0f}" if isinstance(s1, (int, float)) else "Unavailable"
    s_mo = card.get("saving_monthly")
    saving_sub = f"about PKR {s_mo:,} a month" if isinstance(s_mo, (int, float)) else ""

    payback_big = format_payback_text(card.get("payback"))
    chk_txt = html.escape(checks_line(card))
    shield = svg_icon("shield_check", 14, "currentColor")

    st.markdown(
        f"""
        <div class="ss-kpis">
          <div class="ss-kpi kpi-cost">
            <span>Budget cost</span>
            <b>{html.escape(cost_big)}</b>
            <small>{html.escape(cost_sub)}</small>
          </div>
          <div class="ss-kpi main">
            <span>Saves every year</span>
            <b>{html.escape(saving_big)}</b>
            <small>{html.escape(saving_sub)}</small>
          </div>
          <div class="ss-kpi kpi-payback">
            <span>Payback</span>
            <b>{html.escape(payback_big)}</b>
            <small class="ss-okt">{shield} {chk_txt}</small>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_equipment_tiles(result: dict[str, Any], card: dict[str, Any]) -> None:
    """Render the 4-tile equipment summary grid."""
    import app as app_module

    d = result["design"]
    pv = d["pv"]
    strings = d["strings"]
    inv = d["inverter"]
    bat = d.get("battery")
    bos = d["bos"]
    panel_w = int(round(pv.get("panel_p_mp", 580.0)))
    n_mod = strings["N_mod_final"]
    kwp = strings["P_pv_real_final"]
    n_str = strings["N_strings"]
    n_s = strings["N_s"]
    str_word = "string" if n_str == 1 else f"strings of {n_s}"
    str_txt = "1 string" if n_str == 1 else f"{n_str} {str_word}"
    pv_sub = f"{panel_w} W each \u00b7 {str_txt} \u00b7 roof about {pv['A_need']:.0f} m\u00b2"

    phase_short = "3-phase" if inv.get("phase") == "three_phase" else "1-phase"
    topo_short = str(inv.get("topology") or "hybrid").replace("_", "-")
    inv_v = f"{inv['p_rated_kw']:g} kW {topo_short} inverter"
    matching_invs = [
        item for item in app_module.INVERTER_CATALOG
        if item.get("phase") == inv.get("phase") and item.get("topology") == inv.get("topology")
    ]
    if len(matching_invs) == 1:
        inv_s = f"{phase_short} \u00b7 the only {phase_short} {topo_short} in our list"
    else:
        inv_s = f"{phase_short} \u00b7 {inv.get('model', 'catalog matched')}"

    if bat:
        chem = "LFP" if str(bat.get("chemistry", "")).upper() == "LFP" else "Tubular"
        bat_v = f"{bat['E_batt_real']:.2f} kWh battery"
        h_bk = (result.get("design_basis") or {}).get("h_bk")
        bk_part = f" \u00b7 covers {h_bk:g} h backup" if isinstance(h_bk, (int, float)) and h_bk > 0 else ""
        bat_s = f"{bat['N_units']} \u00d7 {bat.get('V_unit', bat.get('V_bank_nom', 51.2)):g} V {chem}{bk_part}"
    else:
        bat_v = "No battery"
        bat_s = "On-grid system \u00b7 no backup storage"

    pv_mm = bos["cables"]["pv"]["mm2"]
    ac_mm = bos["cables"]["ac"]["mm2"]
    bos_s = f"PV {pv_mm:g} mm\u00b2, AC {ac_mm:g} mm\u00b2, breakers & surge protection"

    st.markdown(
        f"""
        <div class="ss-tiles">
          <div class="ss-tile">
            <span class="ss-ic">{svg_icon("panel", 20)}</span>
            <div>
              <div class="ss-v">{n_mod} panels \u00b7 {kwp:.2f} kWp</div>
              <div class="ss-s">{html.escape(pv_sub)}</div>
            </div>
          </div>
          <div class="ss-tile">
            <span class="ss-ic">{svg_icon("bolt", 20)}</span>
            <div>
              <div class="ss-v">{html.escape(inv_v)}</div>
              <div class="ss-s">{html.escape(inv_s)}</div>
            </div>
          </div>
          <div class="ss-tile">
            <span class="ss-ic">{svg_icon("battery", 20)}</span>
            <div>
              <div class="ss-v">{html.escape(bat_v)}</div>
              <div class="ss-s">{html.escape(bat_s)}</div>
            </div>
          </div>
          <div class="ss-tile">
            <span class="ss-ic">{svg_icon("cable", 20)}</span>
            <div>
              <div class="ss-v">Cables &amp; protection</div>
              <div class="ss-s">{html.escape(bos_s)}</div>
            </div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


_SHORT_STAGE_LABELS = {
    1: "Load",
    2: "Panels",
    3: "Strings",
    4: "Inverter",
    5: "Battery",
    6: "Cables",
    7: "Cost",
    8: "Settings",
}


def render_safety_track(stages: list[Any], *, show_header: bool = True) -> None:
    """Render the 8-stage safety track (dots joined by a connecting bar)."""
    parts: list[str] = []
    for idx, stg in enumerate(stages):
        if isinstance(stg, (list, tuple)) and len(stg) >= 2:
            label = str(stg[0])
            st_status = str(stg[1])
        elif isinstance(stg, dict):
            stage_num = stg.get("stage", idx + 1)
            label = _SHORT_STAGE_LABELS.get(stage_num, str(stg.get("label", f"Stage {stage_num}")))
            st_status = str(stg.get("status", "ok"))
        else:
            label = _SHORT_STAGE_LABELS.get(idx + 1, f"Stage {idx + 1}")
            st_status = "ok"

        if st_status in ("stop", "fail", "hard_fail", "bad", "block", "blocked", "error"):
            cls = "bad"
            dot_inner = svg_icon("x", 14, "#FFFFFF")
        elif st_status in ("note", "advisory", "soft", "adv"):
            cls = "adv"
            dot_inner = "<b>!</b>"
        else:
            cls = "ok"
            dot_inner = svg_icon("check", 14, "#FFFFFF")
        parts.append(
            f'<div class="ss-tk {cls}"><span class="ss-dot">{dot_inner}</span>'
            f'<span class="ss-tl">{html.escape(label)}</span></div>'
        )
        if idx < len(stages) - 1:
            parts.append('<span class="ss-tbar"></span>')

    hdr = (
        '<div style="display:flex;justify-content:space-between;align-items:baseline;">'
        '<p class="ss-lbl" style="margin:0">8-stage safety check</p>'
        '<span class="ss-cap" style="margin:0">See All checks tab for every item</span></div>'
        if show_header
        else ""
    )
    st.markdown(
        f'<div class="ss-card" style="padding:12px 16px;">{hdr}<div class="ss-track">{"".join(parts)}</div></div>',
        unsafe_allow_html=True,
    )


def render_autofix_card(result: dict[str, Any]) -> None:
    """Render the blue auto-fix card with plain wording and before -> after pill pair."""
    fixes = result.get("fixes_applied") or []
    if not fixes:
        return
    for fix in fixes:
        explanation = plain_autofix_sentence(fix, result)
        cid = str(fix.get("check_id") or "")
        bef_pill = ""
        aft_pill = ""
        if "old_panels" in fix and "new_panels" in fix:
            old_p = fix["old_panels"]
            new_p = fix["new_panels"]
            old_k = fix.get("old_kwp", "?")
            new_k = fix.get("new_kwp", "?")
            strings = (result.get("design") or {}).get("strings") or {}
            n_str = strings.get("N_strings")
            aft_s = f" \u00b7 {n_str} strings" if n_str else ""
            bef_pill = f"{old_p} panels \u00b7 {old_k} kWp \u00b7 1 string"
            aft_pill = f"{new_p} panels \u00b7 {new_k} kWp{aft_s}"
        elif "old_units" in fix and "new_units" in fix:
            bef_pill = f"{fix['old_units']} battery units"
            aft_pill = f"{fix['new_units']} battery units"

        ba_html = ""
        if bef_pill and aft_pill:
            ba_html = (
                f'<div class="ss-ba"><span class="ss-bef">{html.escape(bef_pill)}</span>'
                f'<span style="color:#1D4ED8">{svg_icon("arrow", 18, "#1D4ED8")}</span>'
                f'<span class="ss-aft">{html.escape(aft_pill)}</span></div>'
            )
        id_badge = f'<small class="ss-fix-id">({html.escape(cid)})</small>' if cid else ""

        st.markdown(
            f"""
            <div class="ss-fix">
              <span class="ss-fi">{svg_icon("wrench", 20, "#FFFFFF")}</span>
              <div>
                <b>The engine fixed a safety limit for you</b> {id_badge}
                <p>{html.escape(explanation)}</p>
              </div>
              {ba_html}
            </div>
            """,
            unsafe_allow_html=True,
        )


def parse_blocker_options(result: dict[str, Any]) -> list[dict[str, str]]:
    """Parse Option A/B/C in the engine's exact order from the primary blocker check."""
    checks = result.get("checks") or []
    pb_id = result.get("primary_blocker")
    pb = next((c for c in checks if c.get("id") == pb_id), None)
    if pb is None:
        pb = next((c for c in checks if c.get("severity") == "hard" and not c.get("passed")), None)
    if not pb:
        return []

    fix_text = str(pb.get("fix") or "")
    matches = re.findall(r"Option\s+([A-C])\s*:\s*([^;]+)", fix_text, flags=re.IGNORECASE)
    options: list[dict[str, str]] = []
    for letter, desc in matches:
        clean = desc.strip().rstrip(".")
        # Convert technical operators (e.g. "Zero-export <= 5 kW") to plain words
        clean = re.sub(r"Zero-export\s*<=\s*([0-9.]+\s*kW)", r"Zero export, \1 or less", clean, flags=re.IGNORECASE)
        clean = re.sub(r"<=\s*([0-9.]+\s*kW)", r"\1 or less", clean)
        low = clean.lower()
        if "3-phase" in low or "three-phase" in low or "upgrade" in low:
            action_key = "try_3phase"
            btn_label = "Try 3-phase"
            sub = "Apply to your DISCO; then net billing up to the new limit"
        elif "zero-export" in low or "zero export" in low:
            action_key = "try_zero_export"
            btn_label = "Try zero export"
            sub = "No net billing; daytime use and backup only"
        elif "5 kw" in low or "cap" in low:
            action_key = "try_cap_5kw"
            btn_label = "Try 5 kW"
            sub = "Smaller system that fits single-phase limits"
        else:
            action_key = f"try_opt_{letter.lower()}"
            btn_label = f"Try Option {letter.upper()}"
            sub = "Adjust inputs and re-run the engine"
        options.append({
            "letter": letter.upper(),
            "title": clean,
            "subtitle": sub,
            "btn_label": btn_label,
            "action_key": action_key,
        })
    return options


def render_chat_result_card(
    result: dict[str, Any],
    card: dict[str, Any],
    bos_tier: str,
    seller_config: dict[str, Any] | None,
    *,
    key_suffix: str,
    results_page: Any,
    show_actions: bool = True,
) -> str | None:
    """Render the compact result card inside chat; returns a follow-up prompt if clicked."""
    from quote_pdf import build_quote_pdf, compute_adjusted_capex, make_quote_filename

    if result.get("status") != "ok":
        st.markdown(
            f"""
            <div class="ss-banner bad" style="margin-top:8px;">
              <span class="ss-okc">{svg_icon("x", 18, "#FFFFFF")}</span>
              <div>
                <b>{html.escape(card.get('block_name') or 'Design needs a change')}</b>
                <div class="ss-bs">{html.escape(checks_line(card))}</div>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if show_actions:
            if st.button("Open my results", key=f"chat_open_blk_{key_suffix}", type="primary"):
                st.switch_page(results_page)
        return None

    d = result["design"]
    capex = compute_adjusted_capex(d["financials"], bos_tier=bos_tier, seller_config=seller_config, design=d)
    cost_str = (
        f"PKR {capex['total_custom']:,.0f}"
        if capex["is_seller"]
        else format_lakh_range(capex["total_low"], capex["total_high"])
    )
    s1 = card.get("saving")
    s_mo = card.get("saving_monthly")
    saving_str = f"PKR {s1:,.0f}" if isinstance(s1, (int, float)) else "N/A"
    mo_str = f"about PKR {s_mo:,} a month" if isinstance(s_mo, (int, float)) else ""
    payback_str = format_payback_text(card.get("payback"))

    strings = d["strings"]
    inv = d["inverter"]
    bat = d.get("battery")
    phase_short = "3-phase" if inv.get("phase") == "three_phase" else "1-phase"
    topo_short = str(inv.get("topology") or "hybrid").replace("_", "-")
    bat_str = (
        f"{bat['E_batt_real']:.2f} kWh {'LFP' if str(bat.get('chemistry')).upper() == 'LFP' else 'Tubular'}"
        if bat
        else "No battery"
    )

    st.markdown(
        f"""
        <div class="ss-dcard">
          <div class="ss-dtop">
            <div>
              <span class="ss-lbl" style="margin:0">Saves every year</span>
              <b class="ss-dbig">{html.escape(saving_str)}</b>
              <small>{html.escape(mo_str)}</small>
            </div>
            <div>
              <span class="ss-lbl" style="margin:0">Payback</span>
              <b>{html.escape(payback_str)}</b>
            </div>
            <div>
              <span class="ss-lbl" style="margin:0">Budget cost</span>
              <b>{html.escape(cost_str)}</b>
            </div>
          </div>
          <div class="ss-dline">
            <span>{svg_icon("panel", 15)} {strings['P_pv_real_final']:.2f} kWp</span>
            <span>\u00b7</span>
            <span>{svg_icon("bolt", 15)} {inv['p_rated_kw']:g} kW {phase_short} {topo_short}</span>
            <span>\u00b7</span>
            <span>{svg_icon("battery", 15)} {html.escape(bat_str)}</span>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if not show_actions:
        return None

    c1, c2, c3, c4 = st.columns([1.2, 1.0, 1.0, 1.0], gap="small")
    with c1:
        if st.button("Open my results", key=f"chat_open_{key_suffix}", type="primary", width="stretch"):
            st.switch_page(results_page)
    with c2:
        try:
            pdf_bytes = build_quote_pdf(result, bos_tier=bos_tier, seller_config=seller_config)
        except ValueError:
            pdf_bytes = None
        if pdf_bytes is not None:
            shop_name = (seller_config or {}).get("shop_name", "").strip() if capex["is_seller"] else ""
            st.download_button(
                label="PDF quote",
                data=pdf_bytes,
                file_name=make_quote_filename(shop_name, "pdf"),
                mime="application/pdf",
                key=f"chat_pdf_{key_suffix}",
                width="stretch",
            )
    clicked_prompt: str | None = None
    with c3:
        if st.button("Try 6 h backup", key=f"chat_6h_{key_suffix}", width="stretch"):
            clicked_prompt = "Make backup 6 hours"
    with c4:
        if st.button("Tubular battery", key=f"chat_tub_{key_suffix}", width="stretch"):
            clicked_prompt = "Switch to tubular battery"
    return clicked_prompt
