"""Results page for SolarSizer AI (ready, auto-fix, blocked, hard-fail, and Installer Seller Mode)."""
from __future__ import annotations

import html
from typing import Any

import streamlit as st

from quote_pdf import (
    BOS_TIER_LABELS,
    build_quote_pdf,
    compute_adjusted_capex,
    design_basis_text,
    make_quote_filename,
)
from ui.inverter_choice import render_inverter_choice
from ui.components import (
    is_phase_fallback,
    checks_line,
    format_lakh_range,
    format_payback_text,
    format_price_date,
    parse_blocker_options,
    plain_failure_text,
    render_autofix_card,
    render_energy_card,
    render_equipment_tiles,
    render_kpi_strip,
    render_safety_track,
    render_utility_bar,
)
from ui.state import (
    DEMO_CARDS,
    demo_card_subtitle,
    apply_preset_to_state,
    get_seller_config,
    init_state,
    run_calculator_design,
)
from ui.styles import inject_styles, svg_icon


def results_banner_title(latest_source: str | None, active_preset: str | None) -> str:
    """Return a plain, user-facing Results banner title (no internal preset parentheticals or dashes)."""
    import app as app_module

    if latest_source == "preset" and active_preset:
        plain = app_module.PRESET_PLAIN_LABELS.get(active_preset, active_preset)
        return f"Demo Ready: {plain}"
    return "Your Solar Recommendation Is Ready"


def render_results(pages: dict[str, Any]) -> None:
    """Render the SolarSizer AI Results page."""
    import app as app_module

    init_state()
    inject_styles()

    result = st.session_state.get("latest_result")
    if result is None:
        render_utility_bar(
            "No active design yet \u00b7 start in the Calculator, chat, or open a ready demo",
            page_key="results_empty",
            page_label="Results",
        )
        _render_empty_results(pages)
        return

    basis_full = design_basis_text(result)
    basis_clean = basis_full.removeprefix("Designed for: ").strip()
    ctx_html = (
        f"<b>Designed for:</b> {html.escape(basis_clean)}"
        if basis_clean
        else "Active solar engineering design"
    )
    render_utility_bar(ctx_html, page_key="results", page_label="Results")

    if st.session_state.pop("eq_applied_note", False):
        summary, _tone = app_module._checks_summary_text(result.get("checks") or [])
        summary = summary.lstrip("\u2713\u2715 ").strip()
        note = f"Equipment changed. All 8 stages re-checked: {summary}."
        st.toast(note)
        st.success(note)

    if st.session_state.get("view_role") == "Installer":
        _render_shop_summary_row(result, key="shop_btn_top")

    bos_tier = st.session_state.get("bos_tier", "Standard")
    seller_config = get_seller_config(result)
    card = app_module.result_card_data(result, bos_tier=bos_tier, seller_config=seller_config)
    status = result.get("status", "hard_fail")

    if status == "ok":
        _render_ok_results(result, card, bos_tier, seller_config, pages)
    else:
        _render_blocked_results(result, card, bos_tier, seller_config, pages)


SHOP_NOTE = (
    "Your shop name, phone and prices go on the PDF quote. "
    "PDF prints English and Roman letters only. Cable gauges and breaker ratings stay engineering-locked."
)


def _render_shop_fields(result: dict[str, Any]) -> None:
    """Shop name, contact and custom unit prices (Installer view)."""
    import app as app_module

    s1, s2 = st.columns(2, gap="small")
    with s1:
        sname = st.text_input(
            "Shop / Company Name",
            value=st.session_state.seller_shop_name,
            max_chars=60,
            placeholder="e.g., Quetta Solar Solutions",
            key="w_seller_shop_name",
        )
        st.session_state.seller_shop_name = sname
    with s2:
        scont = st.text_input(
            "Phone / City (Optional)",
            value=st.session_state.seller_shop_contact,
            max_chars=80,
            placeholder="e.g., 0300-XXXXXXX | Quetta",
            key="w_seller_shop_contact",
        )
        st.session_state.seller_shop_contact = scont

    active_chem = "LFP"
    if result.get("design") and result["design"].get("battery"):
        active_chem = str(result["design"]["battery"].get("chemistry", "LFP")).upper()
    is_tubular = active_chem in ("LEAD_ACID", "TUBULAR", "AGM", "GEL")
    app_module.render_seller_price_inputs(st.session_state.seller_prices, is_tubular)


@st.dialog("Shop Name & Prices", width="large")
def _open_shop_dialog(result: dict[str, Any]) -> None:
    st.caption(SHOP_NOTE)
    _render_shop_fields(result)
    if st.button("Save & Update Quote", key="shop_dlg_save", type="primary", width="stretch"):
        st.rerun()


def _render_shop_summary_row(result: dict[str, Any], key: str) -> None:
    """One line showing the current shop name plus the button that opens the shop window."""
    shop = str(st.session_state.get("seller_shop_name") or "").strip()
    line = f"Quote prepared by: {shop}" if shop else "Add your shop name and prices for the PDF quote"
    with st.container(key=f"shop_row_{key}"):
        c1, c2 = st.columns([3, 1.2], gap="small", vertical_alignment="center")
        with c1:
            st.markdown(f"**Installer View** \u00b7 {html.escape(line)}")
        with c2:
            if st.button("Shop Name & Prices", key=key, type="primary", icon=":material/storefront:", width="stretch"):
                _open_shop_dialog(result)


def _render_empty_results(pages: dict[str, Any]) -> None:
    st.markdown(
        """
        <div class="ss-card" style="text-align:center;padding:32px 24px;">
          <p class="ss-eyebrow">Results</p>
          <h2 style="margin:6px 0 8px 0;">No Solar Design Yet</h2>
          <p class="ss-sub" style="max-width:560px;margin:0 auto 18px auto;">
            Enter your city and monthly units in the Calculator, describe your home in the AI Assistant,
            or open one of the ready demos below.
          </p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    b1, b2, _ = st.columns([1.0, 1.0, 1.5], gap="small")
    with b1:
        if st.button("Start Solar Assessment", key="empty_res_calc", type="primary", width="stretch"):
            st.switch_page(pages["calculator"])
    with b2:
        if st.button("Ask the AI Assistant", key="empty_res_chat", width="stretch"):
            st.switch_page(pages["assistant"])

    st.markdown("**Or Open a Ready Demo:**")
    dcols = st.columns(4, gap="small")
    for idx, item in enumerate([d for d in DEMO_CARDS if not d["installer_only"]][:4]):
        with dcols[idx]:
            if st.button(item["title"], key=f"empty_demo_{idx}", width="stretch"):
                apply_preset_to_state(item["preset"])
                st.rerun()


def _input_chips_html(result: dict[str, Any]) -> str:
    """Build compact input summary chips dynamically from result['design_basis'] and design."""
    basis = result.get("design_basis") or {}
    d = result.get("design") or {}
    inv = d.get("inverter") or {}
    bat = d.get("battery")
    chips: list[str] = []
    if basis.get("city"):
        chips.append(str(basis["city"]))
    bld = basis.get("building_type") or basis.get("building") or ""
    if bld:
        chips.append("Home" if "home" in str(bld).lower() or "res" in str(bld).lower() else "Shop")
    ph = inv.get("phase") or basis.get("phase") or ""
    if ph:
        chips.append("3-Phase" if "three" in str(ph) else "1-Phase")
    e_day = (d.get("load") or {}).get("E_day_exact") or (d.get("load") or {}).get("E_day")
    if isinstance(e_day, (int, float)) and e_day > 0:
        chips.append(f"{round(e_day * 30.0):,} units")
    topo = str(inv.get("topology") or "hybrid")
    chips.append({"hybrid": "Hybrid", "on_grid": "On-Grid", "off_grid": "Off-Grid"}.get(topo, topo.title()))
    exp = str(((d.get("financials") or {}).get("model_inputs") or {}).get("export_mode") or "zero_export")
    if topo != "off_grid":
        chips.append("Net Billing" if exp == "net_billing" else "Zero Export")
    h_bk = basis.get("h_bk")
    if isinstance(h_bk, (int, float)) and h_bk > 0 and topo != "on_grid":
        chips.append(f"{h_bk:g} h Backup")
    if bat:
        chem = "LFP" if str(bat.get("chemistry", "")).upper() == "LFP" else "Tubular"
        chips.append(chem)
    return "".join(f'<span class="ss-ichip">{html.escape(c)}</span>' for c in chips)


def _render_ok_results(
    result: dict[str, Any],
    card: dict[str, Any],
    bos_tier: str,
    seller_config: dict[str, Any] | None,
    pages: dict[str, Any],
) -> None:
    import app as app_module

    # Diff banner when user clicked a "Try a Change" button
    if st.session_state.get("prev_result") and st.session_state.get("last_what_if"):
        diff = app_module._what_changed_line(
            st.session_state.prev_result,
            result,
            st.session_state.last_what_if,
        )
        if diff:
            st.info(diff)

    # Prepare PDF once for banner + Quote tab + mobile sticky bar
    shop_name = (seller_config or {}).get("shop_name", "").strip() if seller_config else ""
    try:
        pdf_bytes = build_quote_pdf(result, bos_tier=bos_tier, seller_config=seller_config)
        pdf_err = None
    except ValueError as exc:
        pdf_bytes = None
        pdf_err = str(exc)

    title = results_banner_title(
        st.session_state.get("latest_source"),
        st.session_state.get("active_preset"),
    )
    chk_txt = checks_line(card)
    wa_url = app_module.share_summary_url(card)
    chips_html = _input_chips_html(result)

    # Green Header Card with checks pill, title, input chips, and 1-row actions
    with st.container(key="res_banner_row"):
        b_left, b_edit, b_share, b_pdf = st.columns([2.7, 1.05, 0.85, 1.05], gap="small", vertical_alignment="center")
        with b_left:
            st.markdown(
                f"""
                <div class="ss-res-hdr-l">
                  <span class="ss-okc">{svg_icon("check", 20, "#FFFFFF")}</span>
                  <div>
                    <span class="ss-chk-pill">{svg_icon("check", 13, "#15803D")} {html.escape(chk_txt)}</span>
                    <div class="ss-res-title">{html.escape(title)}</div>
                    <div class="ss-ichips">{chips_html}</div>
                  </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with b_edit:
            if st.button("Edit Inputs", key="res_edit_btn", width="stretch"):
                st.switch_page(pages["calculator"])
        with b_share:
            with st.popover("Share", width="stretch"):
                st.markdown(f"[Share summary on WhatsApp]({wa_url})")
                st.caption("Includes key design numbers and safety check count.")
        with b_pdf:
            if pdf_bytes is not None:
                st.download_button(
                    label="PDF Quote",
                    data=pdf_bytes,
                    file_name=make_quote_filename(shop_name, "pdf"),
                    mime="application/pdf",
                    key="res_banner_pdf",
                    type="primary",
                    width="stretch",
                )

    st.markdown('<div style="height:8px"></div>', unsafe_allow_html=True)

    # Blue auto-fix card (e.g. Quetta winter 9 -> 10 panels)
    if result.get("fixes_applied"):
        render_autofix_card(result)

    # 4 Coloured KPI Tiles
    render_kpi_strip(card, result, bos_tier, seller_config)

    # Highlighted 6 Section Tabs (Overview active by default, green filled pill)
    with st.container(key="res_v6_tabs"):
        tab_ov, tab_eq, tab_checks, tab_quote, tab_inv, tab_how = st.tabs(
            ["Overview", "Equipment", "Safety Checks", "Quote", "Inverter Settings", "How We Calculated"]
        )
        with tab_ov:
            with st.container(key="res_mid_grid"):
                c_left, c_right = st.columns([1.42, 0.92], gap="medium", vertical_alignment="top")
                with c_left:
                    render_equipment_tiles(result, card)
                    notes = card.get("notes") or []
                    primary_note = notes[0].removeprefix("Required: ").strip() if notes else ""
                    n_hard = card.get("n_hard", 0)
                    hard_pass = card.get("hard_pass", 0)
                    n_adv = card.get("n_adv", 0)
                    adv_word = "advisory" if n_adv == 1 else "advisories"
                    pill_txt = f"{hard_pass} passed \u00b7 {n_adv} {adv_word}" if hard_pass == n_hard else chk_txt
                    render_safety_track(
                        card.get("stages") or [],
                        summary_pill=pill_txt,
                        note_text=primary_note,
                    )
                with c_right:
                    render_energy_card(result)
                    _render_try_a_change_row(result)

        with tab_eq:
            _render_equipment_and_prices_tab(result)
        with tab_checks:
            _render_checks_tab(result)
        with tab_quote:
            _render_quote_tab(result, bos_tier, seller_config, pdf_bytes, pdf_err)
        with tab_inv:
            _render_inverter_tab(result)
        with tab_how:
            _render_how_we_calculated_tab(result)

    # Mobile sticky bottom action bar (hidden on desktop)
    if pdf_bytes is not None:
        with st.container(key="results_mobile_bar"):
            mc1, mc2, mc3 = st.columns([0.9, 0.9, 1.4], gap="small")
            with mc1:
                if st.button("Edit", key="mob_edit_btn", width="stretch"):
                    st.switch_page(pages["calculator"])
            with mc2:
                with st.popover("Share", width="stretch"):
                    st.markdown(f"[Share summary on WhatsApp]({wa_url})")
                    st.caption("Includes key design numbers and safety check count.")
            with mc3:
                st.download_button(
                    label="PDF Quote",
                    data=pdf_bytes,
                    file_name=make_quote_filename(shop_name, "pdf"),
                    mime="application/pdf",
                    key="mob_pdf_btn",
                    type="primary",
                    width="stretch",
                )


def _render_try_a_change_row(result: dict[str, Any]) -> None:
    if st.session_state.get("latest_source") == "preset":
        st.caption("Want to try changes? Type them in the chat or open the Calculator to edit inputs.")
        return
    d = result.get("design") or {}
    inv = d.get("inverter") or {}
    bat = d.get("battery")
    topo = str(inv.get("topology") or "hybrid")
    cur_chem = str((bat or {}).get("chemistry") or "").upper()
    cur_h = float((result.get("design_basis") or {}).get("h_bk") or st.session_state.get("calc_backup_h", 4.0))
    cur_export = st.session_state.get("calc_export", "zero_export")

    st.markdown('<p class="ss-lbl" style="margin:12px 0 6px 0;">Try a Change</p>', unsafe_allow_html=True)
    if topo != "on_grid":
        next_h = 6.0 if cur_h < 6.0 else 4.0
        lbl = f"More Backup ({next_h:g} h)" if next_h > cur_h else f"Shorter Backup ({next_h:g} h)"
        with st.container(key="trytile_battery_0"):
            if st.button(f"**{lbl}**  \nRe-run with {next_h:g} hours", key="try_chg_backup", width="stretch"):
                st.session_state.calc_backup_h = next_h
                st.session_state.calc_backup_assumed = False
                run_calculator_design(what_if_label=lbl)
                st.rerun()
    else:
        with st.container(key="trytile_battery_0"):
            if st.button("**Add Hybrid Backup**  \nRe-run with 4 hours backup", key="try_chg_hybrid", width="stretch"):
                st.session_state.calc_mode = "hybrid"
                st.session_state.calc_backup_h = 4.0
                run_calculator_design(what_if_label="Add Hybrid Backup")
                st.rerun()

    if topo != "on_grid":
        if cur_chem == "LFP":
            with st.container(key="trytile_battery_1"):
                if st.button("**Tubular Battery**  \nLower cost \u00b7 backup only", key="try_chg_tubular", width="stretch"):
                    st.session_state.calc_battery = "tubular"
                    st.session_state.eq_battery = "Preset Default"
                    run_calculator_design(what_if_label="Tubular Battery")
                    st.rerun()
        else:
            with st.container(key="trytile_battery_1"):
                if st.button("**Lithium (LFP)**  \nLong life \u00b7 deep cycles", key="try_chg_lfp", width="stretch"):
                    st.session_state.calc_battery = "lfp"
                    st.session_state.eq_battery = "Preset Default"
                    run_calculator_design(what_if_label="Lithium (LFP)")
                    st.rerun()

    if topo != "off_grid":
        if cur_export == "zero_export":
            with st.container(key="trytile_rupee_2"):
                if st.button("**Net Billing**  \nSell extra units", key="try_chg_nb", width="stretch"):
                    st.session_state.calc_export = "net_billing"
                    if not st.session_state.get("calc_sanctioned"):
                        st.session_state.calc_sanctioned = 10.0
                    run_calculator_design(what_if_label="Net Billing")
                    st.rerun()
        else:
            with st.container(key="trytile_shield_2"):
                if st.button("**Zero Export**  \nUse solar at home", key="try_chg_ze", width="stretch"):
                    st.session_state.calc_export = "zero_export"
                    run_calculator_design(what_if_label="Zero Export")
                    st.rerun()


def _render_blocked_results(
    result: dict[str, Any],
    card: dict[str, Any],
    bos_tier: str,
    seller_config: dict[str, Any] | None,
    pages: dict[str, Any],
) -> None:
    d = result.get("design") or {}
    pv = d.get("pv") or {}
    fin = d.get("financials") or {}
    checks = result.get("checks") or []
    hard_fails = [c for c in checks if c.get("severity") == "hard" and not c.get("passed")]
    pb_id = result.get("primary_blocker")
    pb = next((c for c in checks if c.get("id") == pb_id), hard_fails[0] if hard_fails else None)

    b_left, b_edit = st.columns([4.2, 1.0], gap="small", vertical_alignment="center")
    with b_left:
        st.markdown(
            f"""
            <div class="ss-banner bad" style="margin-bottom:0;">
              <span class="ss-okc">{svg_icon("x", 20, "#FFFFFF")}</span>
              <div>
                <b>This Design Needs a Change Before a Quote</b>
                <div class="ss-bs">{html.escape(checks_line(card))} \u00b7 no PDF until all pass</div>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with b_edit:
        if st.button("Edit Inputs", key="blk_edit_btn", type="primary", width="stretch"):
            st.switch_page(pages["calculator"])

    st.markdown('<div style="height:10px"></div>', unsafe_allow_html=True)

    c_main, c_est = st.columns([1.55, 1.0], gap="medium", vertical_alignment="top")
    with c_main:
        pb_title = (pb.get("message") if pb else None) or card.get("block_name") or "A safety or meter limit was exceeded."
        n_mod = pv.get("N_mod")
        kwp = pv.get("P_pv_real")
        detail_line = ""
        if isinstance(kwp, (int, float)) and n_mod:
            detail_line = f"Your load needs {kwp:.2f} kWp of panels ({n_mod} panels)."
        if is_phase_fallback(pb):
            pb_title = "No single-phase inverter in our list fits this load"
            detail_line = (
                f"{detail_line} That is more than any single-phase inverter in our list can take, "
                "so the engine picked a 3-phase inverter, but your meter is single-phase."
            ).strip()
        elif pb and pb.get("fix") and not parse_blocker_options(result):
            detail_line = f"{detail_line} {pb['fix']}".strip()
        opts = parse_blocker_options(result)
        fix_hdr = '<p class="ss-lbl" style="margin-top:12px;">Ways to fix it (from the engine)</p>' if opts else ""

        st.markdown(
            f"""
            <div class="ss-card ss-blk">
              <p class="ss-lbl ss-lbl-red">Main Problem</p>
              <h3>{html.escape(str(pb_title))}</h3>
              <p class="ss-big2">{html.escape(detail_line)}</p>
              {fix_hdr}
            </div>
            """,
            unsafe_allow_html=True,
        )

        if opts:
            ocols = st.columns(len(opts), gap="small")
            for idx, opt in enumerate(opts):
                with ocols[idx]:
                    st.markdown(
                        f"""
                        <div class="ss-opt-card">
                          <span class="ss-ol">{html.escape(opt['letter'])}</span>
                          <b style="display:block;font-size:0.92rem;line-height:1.3;">{html.escape(opt['title'])}</b>
                          <small style="display:block;color:var(--ss-mut);margin-top:4px;">{html.escape(opt['subtitle'])}</small>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                    if st.button(opt["btn_label"], key=f"blk_opt_{idx}_{opt['action_key']}", width="stretch"):
                        if opt["action_key"] == "edit_inputs":
                            st.session_state.calc_step = 2
                            st.switch_page(pages["calculator"])
                        _apply_blocker_option(opt["action_key"])
                        st.rerun()
        else:
            st.info("Adjust inputs in the Calculator or swap equipment in the Equipment & prices tab below.")

    with c_est:
        s1 = fin.get("S_1")
        c_low = fin.get("C_cap_low")
        c_high = fin.get("C_cap_high")
        sav_txt = f"PKR {s1:,.0f} a year" if isinstance(s1, (int, float)) else "Unavailable"
        cost_txt = format_lakh_range(c_low, c_high) if isinstance(c_low, (int, float)) and isinstance(c_high, (int, float)) else "Unavailable"
        x_ic = svg_icon("x", 14, "#B91C1C")
        fail_lis = "".join(
            f'<li>{x_ic} <span>{html.escape(plain_failure_text(c))}</span><small>{html.escape(str(c["id"]))}</small></li>'
            for c in hard_fails
        )
        st.markdown(
            f"""
            <div class="ss-card ss-est">
              <p class="ss-lbl">Estimate Only, Not a Quote</p>
              <div class="ss-er"><span>Saving Before the Change</span><b>{html.escape(sav_txt)}</b></div>
              <div class="ss-er"><span>Cost Range</span><b>{html.escape(cost_txt)}</b></div>
              <p class="ss-lbl" style="margin-top:12px;">Checks That Need a Change</p>
              <ul class="ss-fails">{fail_lis}</ul>
            </div>
            """,
            unsafe_allow_html=True,
        )

    render_safety_track(card.get("stages") or [], show_header=False)

    # Blocked detail tabs: strictly NO quote table and NO PDF download button
    tab_checks, tab_eq = st.tabs(["All Checks", "Equipment & Prices"])
    with tab_checks:
        _render_checks_tab(result)
    with tab_eq:
        _render_equipment_and_prices_tab(result)


def _apply_blocker_option(action_key: str) -> None:
    """Mutate inputs for Option A/B/C and re-run the real engine."""
    if action_key == "try_3phase":
        st.session_state.calc_phase = "three_phase"
        if st.session_state.calc_export == "net_billing":
            st.session_state.calc_sanctioned = max(float(st.session_state.get("calc_sanctioned") or 0.0), 12.0)
        run_calculator_design(what_if_label="3-phase supply")
    elif action_key == "try_zero_export":
        st.session_state.calc_export = "zero_export"
        if st.session_state.calc_phase == "single_phase" and st.session_state.calc_bill_month > 750:
            st.session_state.calc_bill_month = 700
        run_calculator_design(what_if_label="Zero export")
    elif action_key == "try_cap_5kw":
        st.session_state.calc_phase = "single_phase"
        st.session_state.calc_sanctioned = 5.0
        st.session_state.calc_bill_month = min(int(st.session_state.calc_bill_month), 650)
        run_calculator_design(what_if_label="5 kW single-phase cap")
    else:
        run_calculator_design(what_if_label="Updated Inputs")


def _render_quote_tab(
    result: dict[str, Any],
    bos_tier: str,
    seller_config: dict[str, Any] | None,
    pdf_bytes: bytes | None,
    pdf_err: str | None,
) -> None:
    import app as app_module

    d = result["design"]
    pv, strings, bos, fin = d["pv"], d["strings"], d["bos"], d["financials"]
    try:
        capex_info = compute_adjusted_capex(fin, bos_tier=bos_tier, seller_config=seller_config, design=d)
    except ValueError as exc:
        st.error(str(exc))
        return

    is_seller = capex_info["is_seller"]
    shop_name = (seller_config or {}).get("shop_name", "").strip() if is_seller else ""
    as_of_hdr = format_price_date(fin.get("price_as_of"))
    tot_str = (
        f"PKR {capex_info['total_custom']:,.0f}"
        if is_seller
        else f"PKR {capex_info['total_low']:,.0f} \u2013 {capex_info['total_high']:,.0f}"
    )
    if shop_name:
        st.subheader(f"{shop_name} — Verified Quote")
    hdr_lbl = f"{html.escape(shop_name)} \u2014 Verified Quote" if shop_name else "Budget Quote"
    qh1, qh2 = st.columns([2.4, 1.0], gap="small", vertical_alignment="center")
    with qh1:
        st.markdown(
            f'<div class="ss-qhdr"><span class="ss-lbl" style="margin:0">{hdr_lbl}</span>'
            f'<div class="ss-qtot">{html.escape(tot_str)}</div>'
            f'<div class="ss-cap" style="margin:2px 0 0 0;">Prices as of {html.escape(as_of_hdr)} \u00b7 indicative, not final</div></div>',
            unsafe_allow_html=True,
        )
    with qh2:
        if pdf_bytes is not None:
            st.download_button(
                label="Download Quote (PDF)",
                data=pdf_bytes,
                file_name=make_quote_filename(shop_name, "pdf"),
                mime="application/pdf",
                key="res_quote_pdf_top",
                type="primary",
                width="stretch",
            )

    as_of_fmt = format_price_date(fin.get("price_as_of"))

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
                "Qty": "\u2014",
                "Unit Rate (PKR)": "\u2014",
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
            total_label = f"Total Budgetary CAPEX (as of {as_of_fmt})"
            capex_rows.append({
                "Component": total_label,
                "Qty": "\u2014",
                "Low (PKR)": f"{capex_info['total_low']:,.0f}",
                "High (PKR)": f"{capex_info['total_high']:,.0f}",
            })
        st.table(capex_rows)

    if is_seller:
        capex_line = f"**Custom Shop Quote Total:** PKR {capex_info['total_custom']:,.0f}"
    else:
        capex_line = (
            f"**Estimated Budgetary CAPEX (as of {as_of_fmt} | BOS Tier: {bos_tier}):** "
            f"PKR {capex_info['total_low']:,.0f} \u2013 PKR {capex_info['total_high']:,.0f}"
        )

    payback_line = format_payback_text(capex_info["payback_line"])
    st.markdown(
        f"{capex_line}  \n"
        f"**{payback_line}**  \n"
        f"**String Configuration:** `{strings['N_strings']} string(s) \u00d7 {strings['N_s']} panels` "
        f"(Cold $V_{{oc}}$: `{strings['V_oc_max_str']} V` | Hot $V_{{mp}}$: `{strings['V_mp_hot_str']} V` | DC/AC: `{strings['R_dc_ac']}`)  \n"
        f"**Expected Year-1 Generation:** `{pv['E_yr_1']:,.0f} kWh/yr` | **Estimated Roof Area:** `{pv['A_need']:.1f} m\u00b2`"
    )
    if fin.get("tariff_note"):
        st.caption(fin["tariff_note"])

    if pdf_err:
        st.info(pdf_err)
    elif pdf_bytes is not None:
        st.download_button(
            label="Download Quote (PDF)",
            data=pdf_bytes,
            file_name=make_quote_filename(shop_name, "pdf"),
            mime="application/pdf",
            key="res_quote_pdf",
            type="primary",
            width="stretch",
        )

    with st.expander("Cables & Protection (BOS Summary)", expanded=False):
        pv_c = bos["cables"]["pv"]
        ac_c = bos["cables"]["ac"]
        rows = [
            {
                "Circuit": "PV DC String",
                "Cable": f"{pv_c['mm2']} mm\u00b2 H1Z2Z2-K",
                "Voltage Drop": f"{pv_c.get('vd_hot_pct', pv_c['vd_pct'])}% (hot day)",
                "Protection": f"{bos['protection']['pv_spd']['type']} ({bos['protection']['pv_spd']['ucpv_v']} V)",
            },
            {
                "Circuit": "AC Output",
                "Cable": f"{ac_c['mm2']} mm\u00b2 Cu",
                "Voltage Drop": f"{ac_c['vd_pct']}%",
                "Protection": f"{bos['protection']['ac_breaker']['poles']}P {bos['protection']['ac_breaker']['rating_a']}A MCB + {bos['protection'].get('rcd_text', 'RCD')}",
            },
        ]
        if bos["cables"]["battery"]:
            bc = bos["cables"]["battery"]
            bb = bos["protection"]["bat_breaker"]
            rows.append({
                "Circuit": "Battery DC",
                "Cable": f"{bc.get('label', bc['mm2'])} mm\u00b2 XLPE",
                "Voltage Drop": f"{bc['vd_pct']}%",
                "Protection": f"{bb['rating_a']}A {bb['type']} ({bb['breaking_ka']} kA)",
            })
        st.table(rows)
        if is_seller:
            st.caption("Safety Lock: Cable gauges, breaker ratings, and SPD ratings are engineering-locked.")
        else:
            st.caption(f"BOS Brand Tier: {BOS_TIER_LABELS.get(bos_tier, bos_tier)}")


def _render_inverter_tab(result: dict[str, Any]) -> None:
    import app as app_module

    settings = (result.get("design") or {}).get("settings") or {}
    card = settings.get("settings_card") or {}
    st.subheader("Inverter Settings Card")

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
                    "Parameter": app_module.GENERIC_PARAM_LABELS.get(k, k.replace("_", " ").title()),
                    "Recommended Value": str(v),
                }
                for k, v in rec_vals.items()
            ]
            st.table(rows)


def _render_checks_tab(result: dict[str, Any]) -> None:
    rows = []
    for c in result.get("checks", []):
        status_txt = "PASS" if c["passed"] else ("FAIL" if c["severity"] == "hard" else "ADVISORY")
        rows.append({
            "Status": status_txt,
            "ID": c["id"],
            "Severity": c["severity"].upper(),
            "Check": c["name"],
            "Value": f"{c['value']} {c['unit']}".strip(),
            "Limit": f"{c['limit']} {c['unit']}".strip() if c["limit"] is not None else "\u2014",
            "Details": c["message"],
        })
    st.dataframe(rows, width="stretch", hide_index=True)


def _render_how_we_calculated_tab(result: dict[str, Any]) -> None:
    d = result.get("design") or {}
    load = d.get("load") or {}
    pv = d.get("pv") or {}
    strings = d.get("strings") or {}
    fin = d.get("financials") or {}
    st.markdown(
        f"""
        - **Daily demand:** `{load.get('E_day', 0):.2f} kWh/day` (`{round(float(load.get('E_day_exact') or load.get('E_day') or 0) * 365):,} kWh/year`)
        - **Solar array yield:** `{pv.get('E_yr_1', 0):,.0f} kWh/year` from `{strings.get('N_mod_final', 0)}` panels (`{strings.get('P_pv_real_final', 0):.2f} kWp`)
        - **Cold-night string check:** `{strings.get('V_oc_max_str', 0)} V` peak open-circuit voltage at the city's design winter low
        - **Tariff and payback:** Year-1 saving `PKR {fin.get('S_1', 0):,.0f}` using flat import rate and NEPRA net-billing export rules where enabled
        """
    )
    if fin.get("tariff_note"):
        st.caption(fin["tariff_note"])


def _render_equipment_and_prices_tab(result: dict[str, Any]) -> None:
    import app as app_module

    panel_options = app_module._get_panel_options()
    inverter_options = app_module._get_inverter_options()
    bat_options = [
        "Preset Default",
        "LFP 51.2V 100Ah (Phoenix RLR-5.1-X1)",
        "Tall Tubular 12V 200Ah (Osaka TA-2000 @ 50% DoD)",
    ]

    is_installer = st.session_state.get("view_role") == "Installer"

    render_inverter_choice(result)

    st.markdown("**Swap verified hardware and re-run all 8 safety stages**")
    e1, e2, e3 = st.columns(3, gap="small")
    panel_keys = list(panel_options.keys())
    inv_keys = list(inverter_options.keys())
    with e1:
        p_val = st.selectbox(
            "Solar Panel",
            options=panel_keys,
            index=panel_keys.index(st.session_state.eq_panel) if st.session_state.eq_panel in panel_keys else 0,
            key="w_eq_panel",
        )
        st.session_state.eq_panel = p_val
    with e2:
        i_val = st.selectbox(
            "Inverter",
            options=inv_keys,
            index=inv_keys.index(st.session_state.eq_inverter) if st.session_state.eq_inverter in inv_keys else 0,
            key="w_eq_inverter",
        )
        st.session_state.eq_inverter = i_val
    with e3:
        b_val = st.selectbox(
            "Battery Type",
            options=bat_options,
            index=bat_options.index(st.session_state.eq_battery) if st.session_state.eq_battery in bat_options else 0,
            key="w_eq_battery",
        )
        st.session_state.eq_battery = b_val

    if not is_installer:
        tier_val = st.segmented_control(
            "BOS Quality Tier (Breakers, SPDs, Cables)",
            options=["Economy", "Standard", "Premium"],
            default=st.session_state.get("bos_tier", "Standard"),
            key="w_bos_tier",
        ) or st.session_state.get("bos_tier", "Standard")
        if tier_val != st.session_state.bos_tier:
            st.session_state.bos_tier = tier_val
            st.rerun()
        st.caption(BOS_TIER_LABELS[st.session_state.bos_tier])

    if st.button("Apply Equipment & Re-Run", key="apply_eq_btn", type="primary"):
        if st.session_state.get("latest_source") == "preset":
            apply_preset_to_state(st.session_state.active_preset, use_equipment_overrides=True)
        else:
            run_calculator_design(use_equipment_overrides=True)
        st.session_state.eq_applied_note = True
        st.rerun()


    if is_installer:
        st.markdown("---")
        st.markdown("**Shop Branding & Custom Prices (PKR)**")
        _render_shop_summary_row(result, key="shop_btn_tab")
