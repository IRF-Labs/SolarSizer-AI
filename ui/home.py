"""Home page and ready-demo dialog for SolarSizer AI."""
from __future__ import annotations

import html
from typing import Any

import streamlit as st

from ui.components import compute_energy_metrics, format_payback_text, format_price_date, render_utility_bar
from ui.state import (
    DEMO_CARDS,
    apply_preset_to_state,
    get_city_temp_range,
    get_home_example_cached,
    init_state,
    run_preset_cached,
)
from ui.styles import inject_styles, load_hero_photo_data_uri, svg_icon


def _mini_ring_svg(pct: int) -> str:
    """Compact 52px SVG coverage ring for the Results & Quote Home tile preview."""
    pct_clamped = max(0, min(100, int(pct)))
    circ = 2 * 3.14159265 * 20.0
    dash = circ * (pct_clamped / 100.0)
    return (
        '<svg width="52" height="52" viewBox="0 0 52 52" aria-hidden="true" style="flex:0 0 52px;">'
        '<circle cx="26" cy="26" r="20" fill="none" stroke="var(--ss-track)" stroke-width="5.5"/>'
        f'<circle cx="26" cy="26" r="20" fill="none" stroke="#16A34A" stroke-width="5.5" '
        f'stroke-dasharray="{dash:.1f} {circ:.1f}" stroke-linecap="round" transform="rotate(-90 26 26)"/>'
        f'<text x="26" y="30" text-anchor="middle" font-size="11.5" font-weight="800" '
        f'fill="var(--ss-ink)">{pct_clamped}%</text></svg>'
    )


@st.dialog("Try a Ready Demo", width="large")
def _open_demo_dialog(pages: dict[str, Any]) -> None:
    """Modal window listing the ready solar demos with live engine figures."""
    import app as app_module

    st.caption("One tap runs the real engine and opens Results")
    is_installer = st.session_state.get("view_role") == "Installer"
    cards = [c for c in DEMO_CARDS if (not c["installer_only"]) or is_installer]

    for row_start in range(0, len(cards), 2):
        row_items = cards[row_start : row_start + 2]
        cols = st.columns(2, gap="medium")
        for col_i, item in enumerate(row_items):
            idx = row_start + col_i
            res = run_preset_cached(item["preset"])
            is_bad = res.get("status") != "ok"
            fin = (res.get("design") or {}).get("financials") or {}
            s1 = fin.get("S_1")
            demo_card = app_module.result_card_data(res)
            pb = format_payback_text(demo_card.get("payback")).replace(" years", " yrs")

            if not is_bad:
                ic_html = svg_icon("sun", 16, "#15803D")
                save_line = f"Saves PKR {s1:,.0f} a year" if isinstance(s1, (int, float)) else "Verified design"
                pb_line = f"Payback {pb}" if pb else "Verified by 8-stage engine"
            else:
                ic_html = svg_icon("x", 16, "#B91C1C")
                save_line = "Needs a change before a quote"
                pb_line = "Shows how unsafe designs are stopped"

            card_cls = "ss-dlg-card bad" if is_bad else "ss-dlg-card"
            with cols[col_i]:
                st.markdown(
                    f"""
                    <div class="{card_cls}">
                      <div class="ss-dlg-head">
                        <span class="ss-dlg-ic">{ic_html}</span>
                        <div>
                          <div class="ss-dlg-title">{html.escape(item['title'])}</div>
                          <div class="ss-dlg-sub">{html.escape(item['subtitle'])}</div>
                        </div>
                      </div>
                      <div class="ss-dlg-save">{html.escape(save_line)}</div>
                      <div class="ss-dlg-pb">{html.escape(pb_line)}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                if st.button(
                    "Run This Demo",
                    key=f"dlg_run_demo_{idx}",
                    type="secondary" if is_bad else "primary",
                    width="stretch",
                ):
                    apply_preset_to_state(item["preset"], use_equipment_overrides=False)
                    st.switch_page(pages["results"])

    st.markdown(
        '<p class="ss-cap" style="text-align:center;margin-top:8px;">'
        "Demo inputs are fixed; every result is computed live by the engine.</p>",
        unsafe_allow_html=True,
    )


def render_home(pages: dict[str, Any]) -> None:
    """Render the SolarSizer AI Home page."""
    import app as app_module

    init_state()
    inject_styles()

    render_utility_bar(
        "",
        page_key="home",
        page_label="Home",
    )

    # Compute live Lahore 600-unit example from the 8-stage engine (cached)
    ex = get_home_example_cached()
    ex_res = ex["result"]
    ex_card = ex["card"]
    ex_fin = (ex_res.get("design") or {}).get("financials") or {}
    ex_s1 = float(ex_fin.get("S_1", 0.0) or 0.0)
    ex_pb = format_payback_text(ex_card.get("payback")).replace(" years", " yrs")
    ex_cov = int(compute_energy_metrics(ex_res).get("coverage_pct", 0))
    n_hard = int(ex_card.get("n_hard", 0))
    n_adv = int(ex_card.get("n_adv", 0))
    adv_word = "advisory" if n_adv == 1 else "advisories"
    ex_chk_tile = f"{n_hard} checks \u00b7 {n_adv} {adv_word}" if n_adv else f"{n_hard} checks passed"

    # Compute dynamic city count, temperature range, and price date
    n_cities, t_lo, t_hi = get_city_temp_range()
    t_lo_txt = f"\u2212{abs(t_lo)}" if t_lo < 0 else str(t_lo)
    price_as_of = format_price_date(ex_card.get("price_as_of"))

    # --- Dark Navy-to-Green Hero ---
    photo_uri = load_hero_photo_data_uri()
    open_demo_modal = False

    with st.container(key="home_hero_box"):
        c_left, c_right = st.columns([1.22, 0.88], gap="large", vertical_alignment="center")
        with c_left:
            st.markdown(
                f"""
                <span class="ss-eyebrow-dark">{svg_icon("sun", 13, "#86EFAC")} Calculate. Optimize. Go Solar.</span>
                <h1 class="ss-h1-dark">Smart Solar Design,<br><em>Engineered for You.</em></h1>
                <p class="ss-sub-dark ss-sub-desk">Cut your electricity bill and keep the lights on during load-shedding. Tell us your city and monthly units; SolarSizer AI designs your panels, inverter and battery, checks them against 8 stages of safety rules, and gives you a PKR quote with payback.</p>
                <p class="ss-sub-dark ss-sub-mob">Cut your bill and beat load-shedding. Share your city and monthly units to get a checked design and a PKR quote.</p>
                """,
                unsafe_allow_html=True,
            )
            with st.container(key="hero_cta_row"):
                cta1, cta2, cta3 = st.columns([1.25, 1.32, 0.82], gap="small")
                with cta1:
                    with st.container(key="hero_btn_start"):
                        if st.button("Start Solar Assessment", key="home_cta_calc", type="primary", width="stretch"):
                            st.switch_page(pages["calculator"])
                with cta2:
                    with st.container(key="hero_btn_chat"):
                        if st.button("Ask the AI Assistant", key="home_cta_chat", type="secondary", width="stretch"):
                            st.switch_page(pages["assistant"])
                with cta3:
                    with st.container(key="hero_btn_demo"):
                        if st.button("See a Demo", key="home_cta_demo", type="secondary", width="stretch"):
                            open_demo_modal = True

            st.markdown(
                '<p class="ss-hero-fine">Free \u00b7 About 2 minutes \u00b7 English or Roman Urdu</p>',
                unsafe_allow_html=True,
            )

        with c_right:
            img_tag = (
                f'<img src="{photo_uri}" alt="Modern solar home at golden hour"/>'
                if photo_uri
                else ""
            )
            adv_html = f'<span class="ss-ex-adv">+ {n_adv} {adv_word}</span>' if n_adv else ""
            st.markdown(
                f"""
                <div class="ss-photo-card">
                  {img_tag}
                  <div class="ss-ex-pill">{svg_icon("sun", 13, "#15803D")} Example \u00b7 Lahore home \u00b7 600 units</div>
                  <div class="ss-ex-strip">
                    <div class="ss-ex-col">
                      <small>Saves a Year</small>
                      <b>PKR {ex_s1:,.0f}</b>
                    </div>
                    <div class="ss-ex-col">
                      <small>Payback</small>
                      <b>{html.escape(ex_pb)}</b>
                    </div>
                    <div class="ss-ex-col ss-ex-col-chk">
                      <small>Hard Checks</small>
                      <b class="ss-ex-chk-ok">\u2713 {n_hard} passed</b>
                      {adv_html}
                    </div>
                  </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    # --- 4 Colored Feature Tiles ---
    lahore_demo_res = run_preset_cached("Lahore Home \u2014 10 kW 3-Phase Hybrid with LFP")
    lahore_demo_card = app_module.result_card_data(lahore_demo_res)
    lahore_demo_pb = format_payback_text(lahore_demo_card.get("payback")).replace(" years", " yrs") or "verified"

    with st.container(key="home_tiles_grid"):
        tcols = st.columns(4, gap="small")

        # Tile 0: Calculator (units box 600 + backup box 4 h + Hybrid / On-Grid / Off-Grid chips)
        with tcols[0]:
            with st.container(key="home_tile_0"):
                st.markdown(
                    f"""
                    <div class="ss-ft-head">
                      <span class="ss-ft-ic c0">{svg_icon("calc", 20, "#FFFFFF")}</span>
                      <div>
                        <div class="ss-ft-title">Calculator</div>
                        <div class="ss-ft-sub">Units or appliances \u00b7 4 steps</div>
                      </div>
                    </div>
                    <div class="ss-pv">
                      <div class="ss-pv-input"><span>Units per Month</span><b>600</b></div>
                      <div class="ss-pv-input"><span>Backup Hours</span><b>4 h</b></div>
                      <div class="ss-pv-chips">
                        <span class="ss-pv-chip on">Hybrid</span>
                        <span class="ss-pv-chip">On-Grid</span>
                        <span class="ss-pv-chip">Off-Grid</span>
                      </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                with st.container(key="tile_btn_0"):
                    if st.button("Open Calculator", key="home_tile_btn_calc", width="stretch"):
                        st.switch_page(pages["calculator"])

        # Tile 1: AI Assistant
        with tcols[1]:
            with st.container(key="home_tile_1"):
                st.markdown(
                    f"""
                    <div class="ss-ft-head">
                      <span class="ss-ft-ic c1">{svg_icon("chat", 20, "#FFFFFF")}</span>
                      <div>
                        <div class="ss-ft-title">AI Assistant <span class="ss-ai-badge">AI</span></div>
                        <div class="ss-ft-sub">English or Roman Urdu</div>
                      </div>
                    </div>
                    <div class="ss-pv">
                      <div class="ss-pv-user">Lahore mein ghar hai, 600 units</div>
                      <div class="ss-pv-bot">Wiring single-phase hai ya three-phase?</div>
                      <div class="ss-pv-dots"><i></i><i></i><i></i></div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                with st.container(key="tile_btn_1"):
                    if st.button("Start Chatting", key="home_tile_btn_chat", width="stretch"):
                        st.switch_page(pages["assistant"])

        # Tile 2: Results & Quote
        with tcols[2]:
            with st.container(key="home_tile_2"):
                st.markdown(
                    f"""
                    <div class="ss-ft-head">
                      <span class="ss-ft-ic c2">{svg_icon("doc", 20, "#FFFFFF")}</span>
                      <div>
                        <div class="ss-ft-title">Results &amp; Quote</div>
                        <div class="ss-ft-sub">Cost, saving, checks, PDF</div>
                      </div>
                    </div>
                    <div class="ss-pv">
                      <div class="ss-pv-res">
                        {_mini_ring_svg(ex_cov)}
                        <div class="ss-pv-res-txt">
                          <small>Saves a Year</small>
                          <b>PKR {ex_s1:,.0f}</b>
                          <div class="ss-pv-res-chk">{html.escape(ex_chk_tile)}</div>
                        </div>
                      </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                with st.container(key="tile_btn_2"):
                    if st.button("See Results", key="home_tile_btn_res", width="stretch"):
                        st.switch_page(pages["results"])

        # Tile 3: Ready Demos (clickable 2x2 mini demo chips + Open Demos modal button)
        with tcols[3]:
            with st.container(key="home_tile_3"):
                st.markdown(
                    f"""
                    <div class="ss-ft-head">
                      <span class="ss-ft-ic c3">{svg_icon("grid", 20, "#FFFFFF")}</span>
                      <div>
                        <div class="ss-ft-title">Ready Demos</div>
                        <div class="ss-ft-sub">One tap, live engine</div>
                      </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                mini_demos = [
                    ("Quetta Winter Overvoltage Auto-Fix (Demo Moment)", f"**Quetta {app_module.QUETTA_TMIN_LABEL}**  \n*auto-fix*", "ok"),
                    ("Lahore Home \u2014 10 kW 3-Phase Hybrid with LFP", f"**Lahore 10 kW**  \n*{lahore_demo_pb}*", "ok"),
                    ("Quetta Shop \u2014 5 kW 3-Phase On-Grid", "**Quetta Shop**  \n*On-Grid*", "ok"),
                    ("Islamabad 1-Phase Export Blocker (NEPRA Cap)", "**Islamabad**  \n*Blocked*", "bad"),
                ]
                with st.container(key="home_tile_3_pv"):
                    r1 = st.columns(2, gap="small")
                    r2 = st.columns(2, gap="small")
                    slots = [r1[0], r1[1], r2[0], r2[1]]
                    for mi, (preset_name, m_label, m_kind) in enumerate(mini_demos):
                        with slots[mi]:
                            with st.container(key=f"mini_demo_{m_kind}_{mi}"):
                                if st.button(m_label, key=f"home_mini_demo_{mi}", width="stretch"):
                                    apply_preset_to_state(preset_name, use_equipment_overrides=False)
                                    st.switch_page(pages["results"])

                with st.container(key="tile_btn_3"):
                    if st.button("Open Demos", key="home_tile_btn_demos", width="stretch"):
                        open_demo_modal = True

    # --- Bottom 1-line strip ---
    st.markdown(
        f"""
        <div class="ss-bstrip">
          <span class="ss-bstrip-item">{svg_icon("shield_check", 14, "#15803D")} 8-stage safety checks</span>
          <span class="ss-bstrip-item">{svg_icon("rupee", 14, "#15803D")} PKR budget prices, {html.escape(price_as_of)}</span>
          <span class="ss-bstrip-item">{svg_icon("sun", 14, "#15803D")} {n_cities} cities, {t_lo_txt} \u00b0C to {t_hi} \u00b0C</span>
          <span class="ss-bstrip-item">{svg_icon("chat", 14, "#15803D")} English &amp; Roman Urdu</span>
          <span class="ss-bstrip-item">{svg_icon("doc", 14, "#15803D")} 1-page PDF</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if open_demo_modal:
        _open_demo_dialog(pages)
