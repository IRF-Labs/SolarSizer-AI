"""Home page for SolarSizer AI."""
from __future__ import annotations

from typing import Any

import streamlit as st

from ui.components import render_utility_bar
from ui.state import DEMO_CARDS, apply_preset_to_state, init_state, run_preset_cached
from ui.styles import inject_styles, load_hero_house_svg, svg_icon


def render_home(pages: dict[str, Any]) -> None:
    """Render the SolarSizer AI Home page."""
    init_state()
    inject_styles()

    sun = svg_icon("sun", 15, "#15803D")
    render_utility_bar(
        f"{sun} 8 cities in Pakistan \u00b7 budget prices as of 17 Dec 2026 \u00b7 NEPRA net-billing rules",
        page_key="home",
        page_label="Home",
    )

    hero_svg = load_hero_house_svg()
    shield = svg_icon("shield_check", 15, "#15803D")

    with st.container(key="home_hero_box"):
        c_left, c_right = st.columns([1.12, 0.88], gap="large", vertical_alignment="center")
        with c_left:
            st.markdown(
                """
                <span class="ss-eyebrow">Calculate. Optimize. Go Solar.</span>
                <h1 class="ss-h1">Your rooftop solar,<br><em>designed and safety-checked.</em></h1>
                <p class="ss-sub">Tell us your city and monthly units. In 2 minutes you get panels, inverter, battery, a PKR budget quote and payback. Every number comes from our engineering engine.</p>
                """,
                unsafe_allow_html=True,
            )
            cta1, cta2, _ = st.columns([1.05, 1.05, 0.3], gap="small")
            with cta1:
                if st.button("Start my design", key="home_cta_calc", type="primary", width="stretch"):
                    st.switch_page(pages["calculator"])
            with cta2:
                if st.button("Describe it in chat", key="home_cta_chat", type="secondary", width="stretch"):
                    st.switch_page(pages["assistant"])

            st.markdown(
                """
                <div class="ss-steps">
                  <div class="ss-step-item">
                    <span class="ss-step-n">1</span>
                    <b>Tell us about your home</b>
                    <small>City, wiring, bill or appliances</small>
                  </div>
                  <div class="ss-step-item">
                    <span class="ss-step-n">2</span>
                    <b>8-stage safety check</b>
                    <small>Voltage, cables, battery, NEPRA rules</small>
                  </div>
                  <div class="ss-step-item">
                    <span class="ss-step-n">3</span>
                    <b>Get your quote</b>
                    <small>1-page PDF + inverter settings</small>
                  </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with c_right:
            compact_svg = " ".join(hero_svg.splitlines())
            badge_svg = shield.replace("<svg ", '<svg style="width:16px;height:16px;min-width:16px;max-width:16px;flex:0 0 16px;" ')
            st.markdown(
                f'<div class="ss-hpic">{compact_svg}<span class="ss-hbadge" style="white-space:nowrap;">{badge_svg}<span>Every number from the engine</span></span></div>',
                unsafe_allow_html=True,
            )

    st.markdown(
        """
        <div class="ss-sech">
          <b>Try a ready demo</b>
          <span class="ss-cap" style="margin:0">One tap runs the real engine and opens Results</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    is_installer = st.session_state.get("view_role") == "Installer"
    cards = [c for c in DEMO_CARDS if (not c["installer_only"]) or is_installer]
    cols = st.columns(min(4, len(cards)), gap="small")
    for idx, item in enumerate(cards[:4]):
        _render_demo_card(cols[idx], item, idx, pages)

    if len(cards) > 4:
        extra_cols = st.columns(4, gap="small")
        for j, item in enumerate(cards[4:]):
            _render_demo_card(extra_cols[j % 4], item, 4 + j, pages)


def _render_demo_card(col: Any, item: dict[str, Any], idx: int, pages: dict[str, Any]) -> None:
    res = run_preset_cached(item["preset"])
    status = res.get("status")
    is_bad = status != "ok"
    if not is_bad:
        s1 = ((res.get("design") or {}).get("financials") or {}).get("S_1")
        k_text = f"Saves PKR {s1:,.0f} a year" if isinstance(s1, (int, float)) else "View verified design"
    else:
        k_text = "Needs a change"

    kind = "bad" if is_bad else "ok"
    # Single-tap card button: the card itself is the button (no duplicate button underneath)
    label = f"**{item['title']}**  \n{item['subtitle']}  \n*{k_text} \u2192*"
    with col:
        with st.container(key=f"demo_card_{kind}_{idx}"):
            if st.button(label, key=f"demo_btn_{idx}", width="stretch"):
                apply_preset_to_state(item["preset"], use_equipment_overrides=False)
                st.switch_page(pages["results"])
