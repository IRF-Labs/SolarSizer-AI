"""Calculator page for SolarSizer AI (3-step progressive form + appliance builder)."""
from __future__ import annotations

import copy
import html
from typing import Any

import streamlit as st

from ui.components import render_utility_bar
from ui.state import APPLIANCE_TEMPLATES, init_state, run_calculator_design
from ui.styles import inject_styles, svg_icon


def render_calculator(pages: dict[str, Any]) -> None:
    """Render the 3-step SolarSizer AI Calculator page."""
    import app as app_module

    init_state()
    inject_styles()

    is_apps = st.session_state.calc_input_mode == "List my appliances"
    ctx_text = (
        "Listing appliances gives a more exact inverter size than the bill"
        if is_apps
        else "Three short steps \u00b7 defaults are marked <b>our choice</b>"
    )
    render_utility_bar(ctx_text, page_key="calc", page_label="Calculator")

    step1_done = bool(st.session_state.calc_step1_done)
    check_svg = svg_icon("check", 13, "#FFFFFF")
    sp1_cls = "done" if step1_done else "on"
    sp1_dot = check_svg if step1_done else "1"
    sp2_cls = "on" if step1_done else ""
    sp3_cls = ""

    st.markdown(
        f"""
        <div class="ss-stepper">
          <div class="ss-sp {sp1_cls}"><span class="ss-sn">{sp1_dot}</span>Where is it?</div>
          <div class="ss-sp {sp2_cls}"><span class="ss-sn">2</span>Your electricity</div>
          <div class="ss-sp {sp3_cls}"><span class="ss-sn">3</span>Backup</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    col_form, col_sum = st.columns([1.68, 1.0], gap="large", vertical_alignment="top")

    with col_form:
        # --- Step 1: Where is it? ---
        phase_lbl = "3-phase" if st.session_state.calc_phase == "three_phase" else "1-phase"
        if step1_done:
            with st.container(border=True):
                s1_a, s1_b = st.columns([3.2, 1.0], vertical_alignment="center")
                with s1_a:
                    st.markdown(
                        f'<div style="display:flex;align-items:center;gap:8px;font-weight:700;">'
                        f'{svg_icon("check", 17, "#15803D")} '
                        f'{html.escape(st.session_state.calc_city)} \u00b7 '
                        f'{html.escape(st.session_state.calc_building)} \u00b7 {phase_lbl}</div>',
                        unsafe_allow_html=True,
                    )
                with s1_b:
                    if st.button("Change", key="calc_change_s1", width="stretch"):
                        st.session_state.calc_step1_done = False
                        st.rerun()
        else:
            with st.container(border=True):
                st.markdown(
                    '<div class="ss-step-hdr"><span class="ss-step-num">1</span>Where is it?</div>',
                    unsafe_allow_html=True,
                )
                c_city, c_bld, c_ph = st.columns(3, gap="small")
                cities = list(app_module.CITIES.keys())
                with c_city:
                    picked_city = st.selectbox(
                        "City",
                        options=cities,
                        index=cities.index(st.session_state.calc_city) if st.session_state.calc_city in cities else 0,
                        key="w_calc_city",
                    )
                    st.session_state.calc_city = picked_city
                with c_bld:
                    bld_opts = ["Home", "Shop / Office"]
                    picked_bld = st.segmented_control(
                        "Building",
                        options=bld_opts,
                        default=st.session_state.calc_building,
                        key="w_calc_bld",
                    )
                    if picked_bld:
                        st.session_state.calc_building = picked_bld
                with c_ph:
                    ph_opts = ["1-phase", "3-phase"]
                    cur_ph = "3-phase" if st.session_state.calc_phase == "three_phase" else "1-phase"
                    picked_ph = st.segmented_control(
                        "Wiring",
                        options=ph_opts,
                        default=cur_ph,
                        key="w_calc_phase",
                    )
                    if picked_ph:
                        st.session_state.calc_phase = "three_phase" if picked_ph == "3-phase" else "single_phase"
                if st.button("Done", key="calc_done_s1", type="primary"):
                    st.session_state.calc_step1_done = True
                    st.rerun()

        # --- Step 2: Your electricity ---
        with st.container(border=True):
            st.markdown(
                '<div class="ss-step-hdr"><span class="ss-step-num">2</span>Your electricity</div>',
                unsafe_allow_html=True,
            )
            mode_tab = st.segmented_control(
                "How do you want to enter your usage?",
                options=["From my bill", "List my appliances"],
                default=st.session_state.calc_input_mode,
                key="w_calc_input_mode",
                label_visibility="collapsed",
            )
            if mode_tab and mode_tab != st.session_state.calc_input_mode:
                st.session_state.calc_input_mode = mode_tab
                st.rerun()

            if st.session_state.calc_input_mode == "From my bill":
                col_u, col_sys = st.columns(2, gap="medium")
                with col_u:
                    units_val = st.number_input(
                        "Units per month (on your bill)",
                        min_value=50,
                        max_value=20000,
                        value=int(st.session_state.calc_bill_month),
                        step=50,
                        key="w_calc_bill",
                    )
                    st.session_state.calc_bill_month = int(units_val)
                    chip_vals = [300, 500, 600, 800, 1200]
                    qcols = st.columns(len(chip_vals), gap="small")
                    for qi, qv in enumerate(chip_vals):
                        with qcols[qi]:
                            if st.button(
                                str(qv),
                                key=f"unit_chip_{qv}",
                                type="primary" if int(st.session_state.calc_bill_month) == qv else "secondary",
                                width="stretch",
                            ):
                                st.session_state.calc_bill_month = qv
                                st.rerun()
                    st.caption(f"About {st.session_state.calc_bill_month / 30.0:.0f} units a day")

                with col_sys:
                    _render_system_and_export_controls()
            else:
                _render_appliance_builder()
                st.markdown("")
                _render_system_and_export_controls()

        # --- Step 3: Backup during load-shedding (hidden for On-grid) ---
        if st.session_state.calc_mode != "on_grid":
            with st.container(border=True):
                st.markdown(
                    '<div class="ss-step-hdr"><span class="ss-step-num">3</span>Backup during load-shedding</div>',
                    unsafe_allow_html=True,
                )
                cb1, cb2 = st.columns(2, gap="medium")
                with cb1:
                    h_opts = ["2 h", "4 h", "6 h", "8 h"]
                    cur_h = f"{int(st.session_state.calc_backup_h)} h"
                    if cur_h not in h_opts:
                        cur_h = "4 h"
                    picked_h = st.segmented_control(
                        "Hours of backup",
                        options=h_opts,
                        default=cur_h,
                        key="w_calc_backup_h",
                    )
                    if picked_h:
                        new_h = float(picked_h.split()[0])
                        if new_h != st.session_state.calc_backup_h:
                            st.session_state.calc_backup_h = new_h
                            st.session_state.calc_backup_assumed = False
                    st.caption('A hybrid always has a battery; "No backup" comes with On-grid')
                with cb2:
                    bat_opts = ["Lithium (LFP)", "Tubular", "You choose"]
                    cur_bat = (
                        "You choose"
                        if st.session_state.get("calc_battery_assumed")
                        else ("Tubular" if st.session_state.calc_battery == "tubular" else "Lithium (LFP)")
                    )
                    picked_bat = st.segmented_control(
                        "Battery",
                        options=bat_opts,
                        default=cur_bat,
                        key="w_calc_bat",
                    )
                    if picked_bat:
                        if picked_bat == "Tubular":
                            st.session_state.calc_battery = "tubular"
                            st.session_state.calc_battery_assumed = False
                        elif picked_bat == "You choose":
                            st.session_state.calc_battery = "lfp"
                            st.session_state.calc_battery_assumed = True
                        else:
                            st.session_state.calc_battery = "lfp"
                            st.session_state.calc_battery_assumed = False

        with st.expander("More options: roof space, DISCO approved export", expanded=False):
            m1, m2 = st.columns(2, gap="medium")
            with m1:
                roof = st.number_input(
                    "Usable roof area (m\u00b2, 0 for no limit)",
                    min_value=0.0,
                    max_value=2000.0,
                    value=float(st.session_state.calc_roof_m2),
                    step=5.0,
                    key="w_calc_roof",
                )
                st.session_state.calc_roof_m2 = float(roof)
            with m2:
                if st.session_state.calc_mode != "off_grid":
                    has_app = st.checkbox(
                        "I already have DISCO export approval",
                        value=bool(st.session_state.calc_export_approved),
                        key="w_calc_exp_app",
                    )
                    st.session_state.calc_export_approved = bool(has_app)
                    if has_app:
                        akw = st.number_input(
                            "Approved export (kW)",
                            min_value=1.0,
                            max_value=500.0,
                            value=float(st.session_state.calc_approved_kw or 10.0),
                            step=1.0,
                            key="w_calc_app_kw",
                        )
                        st.session_state.calc_approved_kw = float(akw)

    # --- Right Column: Summary Card ---
    with col_sum:
        _render_summary_card(pages)


def _render_system_and_export_controls() -> None:
    sys_opts = ["Hybrid", "On-grid", "Off-grid", "You choose"]
    mode_to_lbl = {"hybrid": "Hybrid", "on_grid": "On-grid", "off_grid": "Off-grid"}
    cur_sys = "You choose" if st.session_state.get("calc_mode_assumed") else mode_to_lbl.get(st.session_state.calc_mode, "Hybrid")
    picked_sys = st.segmented_control(
        "System",
        options=sys_opts,
        default=cur_sys,
        key="w_calc_sys",
    )
    if picked_sys:
        if picked_sys == "On-grid":
            new_mode, new_assumed = "on_grid", False
        elif picked_sys == "Off-grid":
            new_mode, new_assumed = "off_grid", False
        elif picked_sys == "You choose":
            new_mode, new_assumed = "hybrid", True
        else:
            new_mode, new_assumed = "hybrid", False
        if new_mode != st.session_state.calc_mode or new_assumed != st.session_state.calc_mode_assumed:
            st.session_state.calc_mode = new_mode
            st.session_state.calc_mode_assumed = new_assumed
            st.rerun()
    st.caption("Hybrid: solar + grid + battery \u00b7 On-grid: no battery \u00b7 Off-grid: no grid")

    if st.session_state.calc_mode != "off_grid":
        exp_opts = ["Zero export", "Net billing"]
        cur_exp = "Net billing" if st.session_state.calc_export == "net_billing" else "Zero export"
        picked_exp = st.segmented_control(
            "Extra solar to the grid",
            options=exp_opts,
            default=cur_exp,
            key="w_calc_export",
        )
        if picked_exp:
            new_exp = "net_billing" if picked_exp == "Net billing" else "zero_export"
            if new_exp != st.session_state.calc_export:
                st.session_state.calc_export = new_exp
                st.rerun()
        st.caption("Net billing needs your sanctioned load (kW, printed on the bill)")

        if st.session_state.calc_export == "net_billing":
            sanc = st.number_input(
                "Sanctioned load on your bill (kW)",
                min_value=1.0,
                max_value=500.0,
                value=float(st.session_state.calc_sanctioned or 10.0),
                step=1.0,
                key="w_calc_sanctioned",
            )
            st.session_state.calc_sanctioned = float(sanc)


def _render_appliance_builder() -> None:
    st.markdown("**Start from:**")
    t_names = list(APPLIANCE_TEMPLATES.keys())
    tcols = st.columns(len(t_names), gap="small")
    for idx, tname in enumerate(t_names):
        with tcols[idx]:
            if st.button(
                tname,
                key=f"tmpl_{idx}",
                type="primary" if st.session_state.calc_template == tname else "secondary",
                width="stretch",
            ):
                st.session_state.calc_template = tname
                st.session_state.calc_appliances = copy.deepcopy(APPLIANCE_TEMPLATES[tname])
                st.rerun()

    apps: list[dict[str, Any]] = st.session_state.calc_appliances
    h1, h2, h3, h4, h5, h6, h7 = st.columns([2.2, 1.0, 1.8, 1.0, 1.1, 1.0, 0.7], gap="small")
    h1.caption("APPLIANCE")
    h2.caption("WATTS")
    h3.caption("QUANTITY")
    h4.caption("HOURS/DAY")
    h5.caption("ON BACKUP")
    h6.caption("KWH/DAY")
    h7.caption("")

    to_delete: int | None = None
    total_kwh = 0.0
    for i, a in enumerate(apps):
        kwh_row = float(a["wattage"]) * int(a["qty"]) * float(a["hours_day"]) / 1000.0
        total_kwh += kwh_row
        r1, r2, r3, r4, r5, r6, r7 = st.columns([2.2, 1.0, 1.8, 1.0, 1.1, 1.0, 0.7], gap="small", vertical_alignment="center")
        with r1:
            st.markdown(f"**{html.escape(str(a['name']))}**")
        with r2:
            st.caption(f"{int(a['wattage']):,} W")
        with r3:
            b_m, b_q, b_p = st.columns([1, 0.8, 1], gap="small", vertical_alignment="center")
            with b_m:
                if st.button("-", key=f"app_dec_{i}", width="stretch"):
                    if a["qty"] > 1:
                        a["qty"] = int(a["qty"]) - 1
                        st.rerun()
            with b_q:
                st.markdown(f"<div style='text-align:center;font-weight:800'>{int(a['qty'])}</div>", unsafe_allow_html=True)
            with b_p:
                if st.button("+", key=f"app_inc_{i}", width="stretch"):
                    a["qty"] = int(a["qty"]) + 1
                    st.rerun()
        with r4:
            st.caption(f"{a['hours_day']:g} h")
        with r5:
            bk_val = st.toggle(
                "Backup",
                value=bool(a.get("is_backup", True)),
                key=f"app_bk_{i}",
                label_visibility="collapsed",
            )
            a["is_backup"] = bool(bk_val)
        with r6:
            st.markdown(f"**{kwh_row:.2f}**")
        with r7:
            if st.button("Remove", key=f"app_del_{i}", help="Remove appliance"):
                to_delete = i

    if to_delete is not None and len(apps) > 1:
        apps.pop(to_delete)
        st.rerun()

    with st.expander("Add appliance", expanded=False):
        ac1, ac2, ac3, ac4 = st.columns([2.0, 1.0, 1.0, 1.0], gap="small")
        new_name = ac1.text_input("Name", value="Iron", key="new_app_name")
        new_w = ac2.number_input("Watts", min_value=5, max_value=10000, value=1000, step=25, key="new_app_w")
        new_q = ac3.number_input("Qty", min_value=1, max_value=50, value=1, step=1, key="new_app_q")
        new_h = ac4.number_input("Hours/day", min_value=0.5, max_value=24.0, value=1.0, step=0.5, key="new_app_h")
        new_bk = st.checkbox("Run on backup during load-shedding", value=False, key="new_app_bk")
        if st.button("Add to list", key="new_app_add", type="secondary"):
            if new_name.strip():
                apps.append({
                    "name": new_name.strip(),
                    "wattage": int(new_w),
                    "qty": int(new_q),
                    "hours_day": float(new_h),
                    "is_backup": bool(new_bk),
                    "surge_factor": 1.2,
                })
                st.rerun()

    est_monthly = round(total_kwh * 30.0)
    st.markdown(
        f"""
        <div class="ss-totbar">
          <span>Typical watts: change any value</span>
          <b>Total {total_kwh:.2f} kWh a day \u00b7 about {est_monthly:,} units a month</b>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_summary_card(pages: dict[str, Any]) -> None:
    phase_lbl = "3-phase" if st.session_state.calc_phase == "three_phase" else "1-phase"
    mode_lbl = {"hybrid": "Hybrid", "on_grid": "On-grid", "off_grid": "Off-grid"}.get(st.session_state.calc_mode, "Hybrid")
    exp_lbl = "net billing" if st.session_state.calc_export == "net_billing" else "zero export"
    sys_full = mode_lbl if st.session_state.calc_mode == "off_grid" else f"{mode_lbl} \u00b7 {exp_lbl}"
    if st.session_state.get("calc_mode_assumed"):
        sys_full += ' <span class="ss-tag">our choice</span>'

    if st.session_state.calc_input_mode == "List my appliances":
        apps = st.session_state.calc_appliances
        tot_kwh = sum(float(a["wattage"]) * int(a["qty"]) * float(a["hours_day"]) / 1000.0 for a in apps)
        n_bk = sum(1 for a in apps if a.get("is_backup", True))
        use_str = f"{tot_kwh:.2f} kWh a day"
        extra_li = f"<li><span>On backup</span><b>{n_bk} of {len(apps)} appliances</b></li>"
    else:
        use_str = f"{int(st.session_state.calc_bill_month):,} units a month"
        extra_li = ""

    if st.session_state.calc_mode == "on_grid":
        bk_li = "<li><span>Backup</span><b>None (on-grid)</b></li>"
        bat_li = ""
    else:
        bk_tag = ' <span class="ss-tag">our choice</span>' if st.session_state.get("calc_backup_assumed") else ""
        bat_name = "Tubular" if st.session_state.calc_battery == "tubular" else "Lithium (LFP)"
        bat_tag = ' <span class="ss-tag">our choice</span>' if st.session_state.get("calc_battery_assumed") else ""
        bk_li = f"<li><span>Backup</span><b>{st.session_state.calc_backup_h:g} h{bk_tag}</b></li>"
        bat_li = f"<li><span>Battery</span><b>{bat_name}{bat_tag}</b></li>"

    items_html = "".join([
        f"<li><span>City</span><b>{html.escape(st.session_state.calc_city)}</b></li>",
        f"<li><span>Building</span><b>{html.escape(st.session_state.calc_building)} \u00b7 {phase_lbl}</b></li>",
        f"<li><span>Use</span><b>{html.escape(use_str)}</b></li>",
        extra_li,
        f"<li><span>System</span><b>{sys_full}</b></li>",
        bk_li,
        bat_li,
    ])
    st.markdown(
        f'<div class="ss-sumc"><p class="ss-lbl">Your design summary</p><ul class="ss-sum-list">{items_html}</ul></div>',
        unsafe_allow_html=True,
    )

    if st.button("Design my system", key="calc_submit_btn", type="primary", width="stretch"):
        run_calculator_design()
        st.switch_page(pages["results"])

    st.markdown(
        f"""
        <p class="ss-cap" style="text-align:center;">Takes about 5 seconds. Same engine and same answer as the AI assistant.</p>
        <div class="ss-hintbox">{svg_icon("chat", 16)} <span>Prefer to type in Roman Urdu? Use the <b>AI Assistant</b>.</span></div>
        """,
        unsafe_allow_html=True,
    )
