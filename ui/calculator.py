"""Calculator page for SolarSizer AI (4-step highlighted tabs, choice tiles, 2-col mini summary)."""
from __future__ import annotations

import copy
import html
import uuid
from typing import Any

import streamlit as st

from ui.components import render_utility_bar
from ui.state import APPLIANCE_TEMPLATES, init_state, run_calculator_design
from ui.styles import inject_styles, svg_icon


def backup_hour_limits(mode: str) -> tuple[float, float]:
    """Return engine-enforced (min_hours, max_hours) for backup duration (C1.6)."""
    if mode == "off_grid":
        return (1.0, 72.0)
    return (1.0, 24.0)


def _normalize_input_mode() -> str:
    """Keep calc_input_mode aligned with Title Case labels while preserving backward compatibility."""
    raw = str(st.session_state.get("calc_input_mode", "From My Bill"))
    if raw.lower().startswith("list"):
        st.session_state.calc_input_mode = "List My Appliances"
    else:
        st.session_state.calc_input_mode = "From My Bill"
    return st.session_state.calc_input_mode


def render_calculator(pages: dict[str, Any]) -> None:
    """Render the 4-step SolarSizer AI Calculator page."""
    import app as app_module

    init_state()
    inject_styles()

    if "calc_step" not in st.session_state:
        st.session_state.calc_step = 2 if st.session_state.get("calc_step1_done", True) else 1

    input_mode = _normalize_input_mode()
    is_apps = input_mode == "List My Appliances"
    ctx_text = (
        "Listing appliances gives a more exact inverter size than the bill"
        if is_apps
        else "Four short steps \u00b7 defaults are marked <b>our choice</b>"
    )
    render_utility_bar(ctx_text, page_key="calc", page_label="Calculator")

    # Navy-to-green Calculator header banner
    st.markdown(
        f"""
        <div class="ss-calc-hero">
          <div class="ss-calc-hero-l">
            <span class="ss-calc-pill">{svg_icon("calc", 14, "#86EFAC")} Solar System Calculator</span>
            <h1>Design Your Solar System</h1>
            <p>Four short steps. Anything you skip uses a safe default, marked <b>our choice</b>.</p>
          </div>
          <div class="ss-calc-hero-r">
            <span class="ss-calc-fchip">{svg_icon("shield_check", 14, "#86EFAC")} 8-stage safety checks</span>
            <span class="ss-calc-fchip">{svg_icon("rupee", 14, "#86EFAC")} PKR budget prices</span>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Highlighted 4-step interactive tab bar
    cur_step = int(st.session_state.get("calc_step", 2))
    cur_step = max(1, min(4, cur_step))
    steps_meta = [
        (1, "Location", "City \u00b7 building \u00b7 wiring"),
        (2, "Electricity", "Bill or appliances"),
        (3, "System & Backup", "Type \u00b7 export \u00b7 battery"),
        (4, "Review", "Summary \u00b7 calculate"),
    ]
    with st.container(key="calc_stepbar"):
        st_cols = st.columns(4, gap="small")
        for idx, (snum, stitle, ssub) in enumerate(steps_meta):
            is_cur = cur_step == snum
            is_done = snum < cur_step
            if is_cur:
                cls = f"cstep_on_{snum}"
                prefix = f"{snum}"
            elif is_done:
                cls = f"cstep_done_{snum}"
                prefix = "\u2713"
            else:
                cls = f"cstep_next_{snum}"
                prefix = f"{snum}"
            lbl = f"**{prefix}  {stitle}**  \n{ssub}"
            with st_cols[idx]:
                with st.container(key=cls):
                    if st.button(lbl, key=f"calc_step_tab_{snum}", width="stretch"):
                        if cur_step != snum:
                            st.session_state.calc_step = snum
                            st.rerun()

    st.markdown('<div style="height:8px"></div>', unsafe_allow_html=True)

    with st.container(key="calc_main_grid"):
        col_form, col_sum = st.columns([1.68, 1.0], gap="large", vertical_alignment="top")

        with col_form:
            if cur_step == 1:
                _render_step_location(app_module)
            elif cur_step == 2:
                _render_step_electricity()
            elif cur_step == 3:
                _render_step_system_backup()
            else:
                _render_step_review(pages)

        with col_sum:
            _render_summary_card(pages)


def _render_building_wiring_tiles(key_prefix: str) -> None:
    st.markdown('<p class="ss-lbl" style="margin:12px 0 6px 0;">Building and Wiring</p>', unsafe_allow_html=True)
    is_home = st.session_state.calc_building == "Home"
    is_3p = st.session_state.calc_phase == "three_phase"
    with st.container(key=f"bw_grid_{key_prefix}"):
        c1, c2, c3, c4 = st.columns(4, gap="small")
        tiles = [
            (c1, "home", is_home, "Home", "Family house", "bld", "Home"),
            (c2, "shop", not is_home, "Shop", "Daytime business", "bld", "Shop / Office"),
            (c3, "phase1", not is_3p, "1-Phase", "2 wires at the meter", "ph", "single_phase"),
            (c4, "phase3", is_3p, "3-Phase", "4 wires at the meter", "ph", "three_phase"),
        ]
        for col, ic_tag, active, title, desc, kind, val in tiles:
            cls = f"ctile_on_{ic_tag}_{key_prefix}" if active else f"ctile_off_{ic_tag}_{key_prefix}"
            mark = ""
            with col:
                with st.container(key=cls):
                    if st.button(f"**{title}{mark}**  \n{desc}", key=f"bw_btn_{ic_tag}_{key_prefix}", width="stretch"):
                        if kind == "bld" and st.session_state.calc_building != val:
                            st.session_state.calc_building = val
                            st.rerun()
                        elif kind == "ph" and st.session_state.calc_phase != val:
                            st.session_state.calc_phase = val
                            st.rerun()


def _render_step_location(app_module: Any) -> None:
    with st.container(border=True):
        st.markdown(
            '<div class="ss-step-hdr"><span class="ss-step-num">1</span>'
            '<div><div>Location</div><small class="ss-step-sub">City, building type, and meter wiring</small></div></div>',
            unsafe_allow_html=True,
        )
        cities = list(app_module.CITIES.keys())
        picked_city = st.selectbox(
            "City",
            options=cities,
            index=cities.index(st.session_state.calc_city) if st.session_state.calc_city in cities else 0,
            key="w_calc_city",
        )
        st.session_state.calc_city = picked_city

        _render_building_wiring_tiles("s1")

        with st.expander("More Options: Usable Area & DISCO Approved Export", expanded=False):
            m1, m2 = st.columns(2, gap="medium")
            with m1:
                roof = st.number_input(
                    "Usable Area (m\u00b2, 0 for No Limit)",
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
                        "I Already Have DISCO Export Approval",
                        value=bool(st.session_state.calc_export_approved),
                        key="w_calc_exp_app",
                    )
                    st.session_state.calc_export_approved = bool(has_app)
                    if has_app:
                        akw = st.number_input(
                            "Approved Export (kW)",
                            min_value=1.0,
                            max_value=500.0,
                            value=float(st.session_state.calc_approved_kw or 10.0),
                            step=1.0,
                            key="w_calc_app_kw",
                        )
                        st.session_state.calc_approved_kw = float(akw)

        st.markdown('<div style="height:10px"></div>', unsafe_allow_html=True)
        _, n_col = st.columns([1.8, 1.0], gap="small")
        with n_col:
            if st.button("Next: Electricity", key="calc_next_s1", type="primary", width="stretch"):
                st.session_state.calc_step1_done = True
                st.session_state.calc_step = 2
                st.rerun()


def _render_step_electricity() -> None:
    with st.container(border=True):
        st.markdown(
            '<div class="ss-step-hdr"><span class="ss-step-num">2</span>'
            '<div><div>Your Electricity</div><small class="ss-step-sub">Units from your bill, or list your appliances</small></div></div>',
            unsafe_allow_html=True,
        )
        mode_tab = st.segmented_control(
            "How Do You Want to Enter Your Usage?",
            options=["From My Bill", "List My Appliances"],
            format_func=lambda o: "From My Bill (Quickest)" if o == "From My Bill" else o,
            default=st.session_state.calc_input_mode,
            key="w_calc_input_mode",
            label_visibility="collapsed",
        )
        if mode_tab and mode_tab != st.session_state.calc_input_mode:
            st.session_state.calc_input_mode = mode_tab
            st.rerun()

        if st.session_state.calc_input_mode == "From My Bill":
            st.caption("No bill yet? Choose List My Appliances and enter what you use.")
            u_col, f1_col, f2_col = st.columns([1.25, 0.95, 1.0], gap="small", vertical_alignment="bottom")
            with u_col:
                units_val = st.number_input(
                    "Units per Month (on Your Bill)",
                    min_value=50,
                    max_value=20000,
                    value=int(st.session_state.calc_bill_month),
                    step=50,
                    key="w_calc_bill",
                )
                st.session_state.calc_bill_month = int(units_val)
            with f1_col:
                st.markdown(
                    f"""
                    <div class="ss-fact-box">
                      <span class="ss-fact-ic">{svg_icon("sun", 16, "#0B2545")}</span>
                      <div><b>About {st.session_state.calc_bill_month / 30.0:.0f} units a day</b><small>Average daily use</small></div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            with f2_col:
                st.markdown(
                    f"""
                    <div class="ss-fact-box">
                      <span class="ss-fact-ic">{svg_icon("info", 16, "#0B2545")}</span>
                      <div><b>Where to find it</b><small>"Units consumed" on your bill</small></div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
        else:
            _render_appliance_builder()

        _render_building_wiring_tiles("s2")

        st.markdown('<div style="height:10px"></div>', unsafe_allow_html=True)
        b_col, _, n_col = st.columns([1.0, 0.7, 1.2], gap="small")
        with b_col:
            if st.button("Back: Location", key="calc_back_s2", width="stretch"):
                st.session_state.calc_step = 1
                st.rerun()
        with n_col:
            if st.button("Next: System & Backup", key="calc_next_s2", type="primary", width="stretch"):
                st.session_state.calc_step = 3
                st.rerun()


def _render_step_system_backup() -> None:
    with st.container(border=True):
        st.markdown(
            '<div class="ss-step-hdr"><span class="ss-step-num">3</span>'
            '<div><div>System &amp; Backup</div><small class="ss-step-sub">Choose what fits your home; tap a tile</small></div></div>',
            unsafe_allow_html=True,
        )

        # System Type — 4 choice tiles
        st.markdown('<p class="ss-lbl" style="margin:4px 0 6px 0;">System Type</p>', unsafe_allow_html=True)
        sys_cards = [
            ("Hybrid", "hybrid", False, "Solar + grid + battery for load-shedding", "battery"),
            ("On-Grid", "on_grid", False, "No battery \u00b7 lowest cost", "bolt"),
            ("Off-Grid", "off_grid", False, "No grid at all \u00b7 battery for nights", "sun"),
            ("You Choose", "hybrid", True, "We pick hybrid and tell you why", "info"),
        ]
        cur_mode = st.session_state.calc_mode
        cur_assumed = bool(st.session_state.get("calc_mode_assumed"))

        with st.container(key="sys_cards_grid"):
            scols = st.columns(4, gap="small")
            for idx, (title, mode_val, assumed_val, desc, ic_tag) in enumerate(sys_cards):
                is_selected = (cur_mode == mode_val) and (cur_assumed == assumed_val)
                state_cls = f"ctile_on_{ic_tag}_sys{idx}" if is_selected else f"ctile_off_{ic_tag}_sys{idx}"
                mark = ""
                with scols[idx]:
                    with st.container(key=state_cls):
                        if st.button(f"**{title}{mark}**  \n{desc}", key=f"calc_sys_card_{idx}", width="stretch"):
                            if cur_mode != mode_val or cur_assumed != assumed_val:
                                st.session_state.calc_mode = mode_val
                                st.session_state.calc_mode_assumed = assumed_val
                                st.rerun()

        # Extra Solar to the Grid — 2 choice tiles
        if st.session_state.calc_mode != "off_grid":
            st.markdown('<p class="ss-lbl" style="margin:12px 0 6px 0;">Extra Solar to the Grid</p>', unsafe_allow_html=True)
            is_zero = st.session_state.calc_export != "net_billing"
            with st.container(key="exp_cards_grid"):
                e1, e2 = st.columns(2, gap="small")
                with e1:
                    cls_z = "ctile_on_shield_exp0" if is_zero else "ctile_off_shield_exp0"
                    mark_z = ""
                    with st.container(key=cls_z):
                        if st.button(
                            f"**Zero Export{mark_z}**  \nUse your solar at home; nothing sent to the grid",
                            key="calc_exp_zero",
                            width="stretch",
                        ):
                            if not is_zero:
                                st.session_state.calc_export = "zero_export"
                                st.rerun()
                with e2:
                    cls_n = "ctile_on_rupee_exp1" if not is_zero else "ctile_off_rupee_exp1"
                    mark_n = ""
                    with st.container(key=cls_n):
                        if st.button(
                            f"**Net Billing{mark_n}**  \nSell extra units to your DISCO \u00b7 needs sanctioned load",
                            key="calc_exp_net",
                            width="stretch",
                        ):
                            if is_zero:
                                st.session_state.calc_export = "net_billing"
                                st.rerun()

            if st.session_state.calc_export == "net_billing":
                sanc = st.number_input(
                    "Sanctioned Load on Your Bill (kW)",
                    min_value=1.0,
                    max_value=500.0,
                    value=float(st.session_state.calc_sanctioned or 10.0),
                    step=1.0,
                    key="w_calc_sanctioned",
                )
                st.session_state.calc_sanctioned = float(sanc)

        # Backup Hours + Battery 3 tiles (hidden for On-Grid)
        if st.session_state.calc_mode != "on_grid":
            st.markdown('<div style="height:8px"></div>', unsafe_allow_html=True)
            cb1, cb2 = st.columns([0.85, 1.55], gap="medium", vertical_alignment="top")
            with cb1:
                lo_h, hi_h = backup_hour_limits(st.session_state.calc_mode)
                cur_h_val = float(st.session_state.calc_backup_h)
                clamped_h = max(lo_h, min(hi_h, cur_h_val))
                if clamped_h != cur_h_val:
                    st.session_state.calc_backup_h = clamped_h
                picked_h = st.number_input(
                    "Backup Hours",
                    min_value=lo_h,
                    max_value=hi_h,
                    value=clamped_h,
                    step=1.0,
                    format="%g",
                    key=f"w_calc_backup_h_{st.session_state.calc_mode}",
                )
                if float(picked_h) != float(st.session_state.calc_backup_h):
                    st.session_state.calc_backup_h = float(picked_h)
                    st.session_state.calc_backup_assumed = False
                if st.session_state.calc_mode == "off_grid":
                    st.caption("Off-grid: 1\u201372 h \u00b7 nights of autonomy grow every 24 h")
                else:
                    st.caption("Hybrid: 1\u201324 h \u00b7 default 4 h, our choice")
            with cb2:
                st.markdown('<p class="ss-lbl" style="margin:0 0 6px 0;">Battery</p>', unsafe_allow_html=True)
                cur_bat = st.session_state.calc_battery
                cur_bat_ass = bool(st.session_state.get("calc_battery_assumed"))
                bat_tiles = [
                    ("Lithium (LFP)", "lfp", False, "Long life \u00b7 deep cycles", "battery"),
                    ("Tubular", "tubular", False, "Lower cost \u00b7 backup only", "battery"),
                    ("You Choose", "lfp", True, "We pick LFP", "info"),
                ]
                with st.container(key="bat_cards_grid"):
                    bcols = st.columns(3, gap="small")
                    for bidx, (btitle, bval, bass, bdesc, bic) in enumerate(bat_tiles):
                        b_on = (cur_bat == bval) and (cur_bat_ass == bass)
                        b_cls = f"ctile_on_{bic}_bat{bidx}" if b_on else f"ctile_off_{bic}_bat{bidx}"
                        b_mark = ""
                        with bcols[bidx]:
                            with st.container(key=b_cls):
                                if st.button(f"**{btitle}{b_mark}**  \n{bdesc}", key=f"calc_bat_tile_{bidx}", width="stretch"):
                                    if cur_bat != bval or cur_bat_ass != bass:
                                        st.session_state.calc_battery = bval
                                        st.session_state.calc_battery_assumed = bass
                                        st.rerun()

        st.markdown('<div style="height:10px"></div>', unsafe_allow_html=True)
        b_col, _, n_col = st.columns([1.0, 0.7, 1.1], gap="small")
        with b_col:
            if st.button("Back: Electricity", key="calc_back_s3", width="stretch"):
                st.session_state.calc_step = 2
                st.rerun()
        with n_col:
            if st.button("Next: Review", key="calc_next_s3", type="primary", width="stretch"):
                st.session_state.calc_step = 4
                st.rerun()


def _render_step_review(pages: dict[str, Any]) -> None:
    with st.container(border=True):
        st.markdown(
            '<div class="ss-step-hdr"><span class="ss-step-num">4</span>'
            '<div><div>Review &amp; Calculate</div><small class="ss-step-sub">Check your choices and run the 8-stage engine</small></div></div>',
            unsafe_allow_html=True,
        )
        st.markdown(_summary_tiles_html(), unsafe_allow_html=True)
        st.markdown('<div style="height:10px"></div>', unsafe_allow_html=True)
        b_col, n_col = st.columns([1.0, 1.5], gap="small")
        with b_col:
            if st.button("Back: System & Backup", key="calc_back_s4", width="stretch"):
                st.session_state.calc_step = 3
                st.rerun()
        with n_col:
            if st.button("Calculate My Solar System", key="calc_review_submit", type="primary", width="stretch"):
                run_calculator_design()
                st.switch_page(pages["results"])


def _render_appliance_builder() -> None:
    st.markdown("**Start From:**")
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
    h1.caption("Appliance")
    h2.caption("Watts")
    h3.caption("Quantity")
    h4.caption("Hours/Day")
    h5.caption("On Backup")
    h6.caption("kWh/Day")
    h7.caption("")

    to_delete: int | None = None
    total_kwh = 0.0
    list_box = st.container(key="app_list")
    for i, a in enumerate(apps):
        if not a.get("_uid"):
            a["_uid"] = uuid.uuid4().hex[:8]
        uid = a["_uid"]
        r1, r2, r3, r4, r5, r6, r7 = list_box.columns([2.2, 1.0, 1.8, 1.0, 1.1, 1.0, 0.7], gap="small", vertical_alignment="center")
        with r1:
            st.markdown(f"**{html.escape(str(a['name']))}**")
        with r2:
            w_val = st.number_input(
                "Watts",
                min_value=1,
                max_value=10000,
                value=int(a["wattage"]),
                step=10,
                key=f"app_w_{uid}",
                help="Power on the appliance label, in watts",
            )
            a["wattage"] = int(w_val)
        with r3:
            b_m, b_q, b_p = st.columns([1, 0.8, 1], gap="small", vertical_alignment="center")
            with b_m:
                if st.button("-", key=f"app_dec_{uid}", width="stretch"):
                    if a["qty"] > 1:
                        a["qty"] = int(a["qty"]) - 1
                        st.rerun()
            with b_q:
                st.markdown(f"<div style='text-align:center;font-weight:800'>{int(a['qty'])}</div>", unsafe_allow_html=True)
            with b_p:
                if st.button("+", key=f"app_inc_{uid}", width="stretch"):
                    a["qty"] = int(a["qty"]) + 1
                    st.rerun()
        with r4:
            h_val = st.number_input(
                "Hours per Day",
                min_value=0.25,
                max_value=24.0,
                value=float(a["hours_day"]),
                step=0.5,
                format="%g",
                key=f"app_h_{uid}",
                help="Hours it actually runs in a day (0.25 to 24)",
            )
            a["hours_day"] = float(h_val)
        kwh_row = float(a["wattage"]) * int(a["qty"]) * float(a["hours_day"]) / 1000.0
        total_kwh += kwh_row
        with r5:
            bk_val = st.toggle(
                "On Backup",
                value=bool(a.get("is_backup", True)),
                key=f"app_bk_{uid}",
            )
            a["is_backup"] = bool(bk_val)
        with r6:
            st.markdown(f"**{kwh_row:.2f}**<span class='ss-ph-only'> kWh/day</span>", unsafe_allow_html=True)
        with r7:
            if st.button("", key=f"app_del_{uid}", icon=":material/delete:", help="Remove appliance"):
                to_delete = i

    if to_delete is not None and len(apps) > 1:
        apps.pop(to_delete)
        st.rerun()

    with st.expander("Add Appliance", expanded=False):
        new_name = st.text_input("Name", value="Iron", key="new_app_name")
        ac2, ac3, ac4 = st.columns(3, gap="small")
        new_w = ac2.number_input("Watts", min_value=5, max_value=10000, value=1000, step=25, key="new_app_w")
        new_q = ac3.number_input("Qty", min_value=1, max_value=50, value=1, step=1, key="new_app_q")
        new_h = ac4.number_input("Hours per Day", min_value=0.25, max_value=24.0, value=1.0, step=0.5, key="new_app_h")
        new_bk = st.checkbox("Run on Backup During Load-Shedding", value=False, key="new_app_bk")
        if st.button("Add to List", key="new_app_add", type="secondary"):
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
          <span>Typical values: type your own watts and hours</span>
          <b>Total {total_kwh:.2f} kWh a day \u00b7 about {est_monthly:,} units a month</b>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _summary_tiles_html() -> str:
    """Build the 2-column mini-tile grid for Your Design Summary."""
    phase_lbl = "3-Phase" if st.session_state.calc_phase == "three_phase" else "1-Phase"
    bld_short = "Home" if st.session_state.calc_building == "Home" else "Shop"
    mode_lbl = {"hybrid": "Hybrid", "on_grid": "On-Grid", "off_grid": "Off-Grid"}.get(st.session_state.calc_mode, "Hybrid")
    exp_lbl = "Off-Grid" if st.session_state.calc_mode == "off_grid" else (
        "Net Billing" if st.session_state.calc_export == "net_billing" else "Zero Export"
    )
    if st.session_state.calc_input_mode == "List My Appliances":
        apps = st.session_state.calc_appliances
        tot_kwh = sum(float(a["wattage"]) * int(a["qty"]) * float(a["hours_day"]) / 1000.0 for a in apps)
        use_str = f"{tot_kwh:.1f} kWh / day"
    else:
        use_str = f"{int(st.session_state.calc_bill_month):,} units / month"

    if st.session_state.calc_mode == "on_grid":
        bk_val = "None (On-Grid)"
        bat_val = "None (On-Grid)"
    else:
        lo_h, hi_h = backup_hour_limits(st.session_state.calc_mode)
        bk_h = max(lo_h, min(hi_h, float(st.session_state.calc_backup_h)))
        bk_tag = ' <span class="ss-tag">our choice</span>' if st.session_state.get("calc_backup_assumed") else ""
        bk_val = f"{bk_h:g} h{bk_tag}"
        bat_name = "Tubular" if st.session_state.calc_battery == "tubular" else "Lithium (LFP)"
        bat_tag = ' <span class="ss-tag">our choice</span>' if st.session_state.get("calc_battery_assumed") else ""
        bat_val = f"{bat_name}{bat_tag}"

    cells = [
        ("City", html.escape(st.session_state.calc_city)),
        ("Building", html.escape(bld_short)),
        ("Wiring", html.escape(phase_lbl)),
        ("Use", html.escape(use_str)),
        ("System", html.escape(mode_lbl)),
        ("Export", html.escape(exp_lbl)),
        ("Backup", bk_val),
        ("Battery", bat_val),
    ]
    grid = "".join(f'<div class="ss-mini-tile"><small>{k}</small><b>{v}</b></div>' for k, v in cells)
    return f'<div class="ss-mini-grid">{grid}</div>'


def _render_summary_card(pages: dict[str, Any]) -> None:
    st.markdown(
        f"""
        <div class="ss-sumc ss-sumc-v6">
          <div class="ss-sumc-hdr">
            <span class="ss-sumc-ic">{svg_icon("doc", 18, "#4F46E5")}</span>
            <div>
              <div class="ss-sumc-title">Your Design Summary</div>
              <small>Updates as you choose</small>
            </div>
          </div>
          {_summary_tiles_html()}
        </div>
        """,
        unsafe_allow_html=True,
    )
    with st.container(key="calc_submit_wrap"):
        if st.button("Calculate My Solar System", key="calc_submit_btn", type="primary", width="stretch"):
            run_calculator_design()
            st.switch_page(pages["results"])

    st.markdown(
        '<p class="ss-cap" style="text-align:center;margin-top:6px;">'
        'About 5 seconds \u00b7 same engine and answer as the AI Assistant</p>',
        unsafe_allow_html=True,
    )
