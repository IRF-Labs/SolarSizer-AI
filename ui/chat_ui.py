"""AI Assistant page for SolarSizer AI (normal page flow, bilingual header, compact replies, result card)."""
from __future__ import annotations

import html
import logging
import re
from typing import Any

import streamlit as st

from ui.components import checks_line, render_chat_result_card, render_utility_bar
from ui.state import get_seller_config, init_state
from ui.styles import inject_styles, svg_icon

_LOG = logging.getLogger(__name__)

ASSISTANT_STARTERS: list[dict[str, str]] = [
    {
        "title": "Lahore home, 600 units, 4 hours backup",
        "subtitle": "Hybrid with LFP battery, 3-phase",
        "prompt": "Lahore home, 3-phase, 600 units, hybrid, zero export, 4 hours backup, LFP",
        "icon": "home",
    },
    {
        "title": "Quetta shop, on-grid, 900 units, net billing",
        "subtitle": "Daytime shop, no battery, sanctioned load 10 kW",
        "prompt": "Quetta shop, 3-phase, 900 units, on-grid, net billing, sanctioned load 10 kW",
        "icon": "bolt",
    },
    {
        "title": "Multan mein 5 kW system chahiye, 4 ghante backup",
        "subtitle": "Roman Urdu works too",
        "prompt": "Multan mein 5 kW system chahiye, 4 ghante backup",
        "icon": "chat",
    },
    {
        "title": "Help me find my monthly units",
        "subtitle": "We show where they are on your bill",
        "prompt": "How do I find my monthly units on my electricity bill?",
        "icon": "info",
    },
]

_URDU_HINTS = (
    "aap ",
    "design ki bunyad",
    "mahana",
    "chahiye",
    "islah",
    "bijli",
    "tayyar",
    "ghante",
    "saalana",
    "bachat",
)


def _is_urdu_reply(reply: str, lang_code: str) -> bool:
    if lang_code == "ru":
        return True
    if lang_code == "en":
        return False
    low = (reply or "").lower()
    if any(tok in low for tok in _URDU_HINTS):
        return True
    return bool(re.search(r"[\u0600-\u06FF]", reply or ""))


def short_chat_design_line(reply: str, result: dict[str, Any], card: dict[str, Any], lang_code: str) -> str:
    """Return one concise status line for a design turn; full engine text stays folded in an expander."""
    chk = checks_line(card)
    is_ok = result.get("status") == "ok"
    if _is_urdu_reply(reply, lang_code):
        lead = "Aap ka design tayyar hai." if is_ok else "Is design mein tabdeeli zaroori hai."
    else:
        lead = "Your design is ready." if is_ok else "This design needs a change."
    return f"**{lead}** {chk}"


def render_assistant(pages: dict[str, Any]) -> None:
    """Render the SolarSizer AI bilingual Assistant page in normal page flow."""
    import app as app_module

    init_state()
    inject_styles()

    latest = st.session_state.get("latest_result")
    bos_tier = st.session_state.get("bos_tier", "Standard")
    seller_config = get_seller_config(latest)

    if latest is not None:
        card = app_module.result_card_data(latest, bos_tier=bos_tier, seller_config=seller_config)
        city = (latest.get("design_basis") or {}).get("city") or ""
        kwp = ((latest.get("design") or {}).get("strings") or {}).get("P_pv_real_final")
        kwp_part = f" \u00b7 {kwp:.2f} kWp" if isinstance(kwp, (int, float)) else ""
        city_part = f"{city}{kwp_part} \u00b7 " if city else ""
        ctx_html = f"<b>Active design:</b> {html.escape(city_part + checks_line(card))}"
    else:
        ctx_html = "Ask in English or Roman Urdu \u00b7 I ask one short question at a time"

    has_history = len(st.session_state.messages) > 1
    render_utility_bar(
        ctx_html,
        page_key="assistant",
        page_label="AI Assistant",
        show_lang=True,
        show_start_over=has_history,
    )

    st.markdown(
        f"""
        <div class="ss-chat-hdr">
          <div class="ss-chat-hdr-l">
            <span class="ss-chat-hdr-ic">{svg_icon("sun", 22, "#FFFFFF")}</span>
            <div>
              <b>AI Solar Assistant</b>
              <small>Describe your home or shop \u00b7 every number comes from our 8-stage engine</small>
            </div>
          </div>
          <span class="ss-lang-pill">English \u00b7 \u0627\u0631\u062f\u0648 / Roman Urdu</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if st.session_state.get("ai_busy_notice"):
        st.info(app_module.BUSY_AI_MESSAGE)

    lang_label = st.session_state.get("chat_lang_label", "Auto")
    lang_code = app_module.CHAT_LANGUAGES.get(lang_label, "auto")

    # Handle any queued prompt from starter cards or quick reply buttons
    queued = st.session_state.pop("pending_chat_prompt", None)
    if queued:
        _handle_user_prompt(queued, lang_code)

    msgs = st.session_state.messages
    if len(msgs) <= 1:
        st.markdown(
            """
            <div class="ss-ahead">
              <h2>How can I help you go solar?</h2>
              <p class="ss-sub" style="text-align:center;">Describe your home or shop in your own words, or start with one of these.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        r1 = st.columns(2, gap="small")
        r2 = st.columns(2, gap="small")
        grid = [r1[0], r1[1], r2[0], r2[1]]
        for idx, starter in enumerate(ASSISTANT_STARTERS):
            with grid[idx]:
                if st.button(
                    f"{starter['title']}  \n{starter['subtitle']}",
                    key=f"starter_btn_{idx}",
                    width="stretch",
                ):
                    st.session_state.pending_chat_prompt = starter["prompt"]
                    st.rerun()

    # Render conversation messages in normal page flow (no scroll-trapped container)
    res_idx = max((i for i, m in enumerate(msgs) if m.get("has_result")), default=None)
    quick_opts = st.session_state.get("quick_options") or []
    follow_up_clicked: str | None = None

    for i, msg in enumerate(msgs):
        role = msg.get("role", "assistant")
        with st.chat_message(role):
            if msg.get("welcome"):
                st.markdown(app_module.WELCOME_TEXT["en" if lang_code == "en" else "ru"])
            elif msg.get("has_result"):
                msg_res = msg.get("result") or (latest if i == res_idx else None)
                if isinstance(msg_res, dict):
                    msg_seller = get_seller_config(msg_res)
                    msg_card = app_module.result_card_data(msg_res, bos_tier=bos_tier, seller_config=msg_seller)
                    st.markdown(short_chat_design_line(msg["content"], msg_res, msg_card, lang_code))
                    clicked = render_chat_result_card(
                        msg_res,
                        msg_card,
                        bos_tier,
                        msg_seller,
                        key_suffix=f"msg_{i}",
                        results_page=pages["results"],
                        show_actions=(i == res_idx),
                    )
                    if clicked:
                        follow_up_clicked = clicked
                else:
                    st.markdown("**Your design is ready.**")
                with st.expander("Full reply", expanded=False):
                    st.markdown(msg["content"])
            else:
                st.markdown(msg["content"])

            # Render "I know so far" chips and quick-reply buttons on the latest assistant question
            if role == "assistant" and i == len(msgs) - 1 and quick_opts:
                first_opt = quick_opts[0]
                known = first_opt.get("known") or []
                if known:
                    chips_html = "".join(
                        f'<span class="ss-kc">{html.escape(str(val))}</span>'
                        for _, val in known
                    )
                    st.markdown(
                        f'<div class="ss-know"><span class="ss-kl">I know so far:</span>{chips_html}</div>',
                        unsafe_allow_html=True,
                    )
                for q_idx, grp in enumerate(quick_opts):
                    lbl = grp.get("label") or "Quick options"
                    choices = grp.get("choices") or []
                    if not choices:
                        continue
                    st.caption(lbl)
                    qcols = st.columns(min(4, len(choices)), gap="small")
                    for c_idx, ch in enumerate(choices):
                        ch_label = ch[0] if isinstance(ch, (list, tuple)) else str(ch)
                        ch_send = ch[1] if isinstance(ch, (list, tuple)) and len(ch) > 1 else ch_label
                        with qcols[c_idx % len(qcols)]:
                            if st.button(ch_label, key=f"qr_{i}_{q_idx}_{c_idx}", width="stretch"):
                                follow_up_clicked = ch_send

    if follow_up_clicked:
        st.session_state.pending_chat_prompt = follow_up_clicked
        st.rerun()

    user_input = st.chat_input("Type your city, monthly units and backup hours")
    if user_input and user_input.strip():
        _handle_user_prompt(user_input.strip(), lang_code)
        st.rerun()


def _handle_user_prompt(prompt: str, lang_code: str) -> None:
    """Process one user turn via agent.handle_chat_turn without mutating backend logic."""
    import app as app_module

    st.session_state.messages.append({"role": "user", "content": prompt})
    st.session_state.quick_options = []
    st.session_state.ai_busy_notice = False

    chat_fn = getattr(app_module, "chat_turn_with_options", None)
    if not app_module.BACKEND_AVAILABLE or chat_fn is None:
        st.session_state.messages.append({
            "role": "assistant",
            "content": "Chat backend is unavailable in this environment. Use the Calculator or a ready demo on Home.",
        })
        return

    try:
        reply, result, options = chat_fn(
            prompt,
            st.session_state.messages,
            language=lang_code,
        )
    except Exception as exc:
        _LOG.error("chat turn error: %s: %s", type(exc).__name__, re.sub(r"gsk_[A-Za-z0-9_]+", "gsk_***", str(exc))[:200])
        st.session_state.ai_busy_notice = True
        st.session_state.messages.append({
            "role": "assistant",
            "content": app_module.BUSY_AI_MESSAGE,
        })
        return

    msg_obj: dict[str, Any] = {"role": "assistant", "content": reply}
    if isinstance(result, dict):
        st.session_state.prev_result = st.session_state.get("latest_result")
        st.session_state.latest_result = result
        st.session_state.latest_source = "chat"
        st.session_state.last_what_if = None
        msg_obj["has_result"] = True
        msg_obj["result"] = result
        basis = result.get("design_basis") or {}
        if basis.get("city") in app_module.CITIES:
            st.session_state.calc_city = basis["city"]
        if basis.get("phase") in ("single_phase", "three_phase"):
            st.session_state.calc_phase = basis["phase"]
        if basis.get("mode") in ("hybrid", "on_grid", "off_grid"):
            st.session_state.calc_mode = basis["mode"]
        if isinstance(basis.get("units_month"), (int, float)) and basis["units_month"] > 0:
            st.session_state.calc_bill_month = int(round(basis["units_month"]))
        if isinstance(basis.get("h_bk"), (int, float)) and basis["h_bk"] > 0:
            st.session_state.calc_backup_h = float(basis["h_bk"])
    else:
        st.session_state.quick_options = options or []

    st.session_state.messages.append(msg_obj)
