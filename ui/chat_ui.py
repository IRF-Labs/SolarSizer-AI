"""AI Assistant page for SolarSizer AI (normal page flow, bilingual welcome banner, compact replies, result card)."""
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
        "title": "Lahore Home, 600 Units, 4 Hours Backup",
        "subtitle": "Hybrid with LFP battery, 3-phase",
        "prompt": "Lahore home, 3-phase, 600 units, hybrid, zero export, 4 hours backup, LFP",
        "icon": "home",
    },
    {
        "title": "Quetta Shop, On-Grid, 900 Units, Net Billing",
        "subtitle": "Daytime shop, no battery, sanctioned load 10 kW",
        "prompt": "Quetta shop, 3-phase, 900 units, on-grid, net billing, sanctioned load 10 kW",
        "icon": "bolt",
    },
    {
        "title": "Multan Mein 5 kW System Chahiye, 4 Ghante Backup",
        "subtitle": "Roman Urdu works too",
        "prompt": "Multan mein 5 kW system chahiye, 4 ghante backup",
        "icon": "chat",
    },
    {
        "title": "Help Me Find My Monthly Units",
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



_TITLE_SMALL = {"a", "an", "the", "and", "or", "for", "in", "of", "to", "on", "per", "vs", "with"}
_EXACT_UNITS = {"kw": "kW", "kwh": "kWh", "kwp": "kWp", "h": "h", "pkr": "PKR", "lfp": "LFP", "ac": "AC", "dc": "DC", "pdf": "PDF", "ai": "AI", "disco": "DISCO"}


def format_chat_option_label(raw: str) -> str:
    """Display-only Title Case formatter for chat tap options from agent.py (never alters the sent value)."""
    text = str(raw or "").strip()
    if not text:
        return text
    words = text.split()
    out: list[str] = []
    for i, w in enumerate(words):
        # Preserve hyphenated parts with both sides capitalized (On-Grid, 3-Phase, Re-Run)
        if "/" in w:
            parts = w.split("/")
            titled_parts = []
            for p in parts:
                low = p.lower()
                if low in _EXACT_UNITS:
                    titled_parts.append(_EXACT_UNITS[low])
                elif p and p[0].isalpha():
                    titled_parts.append(p[0].upper() + p[1:])
                else:
                    titled_parts.append(p)
            out.append("/".join(titled_parts))
            continue
        if "-" in w:
            parts = w.split("-")
            titled_parts = []
            for p in parts:
                low = p.lower()
                if low in _EXACT_UNITS:
                    titled_parts.append(_EXACT_UNITS[low])
                elif p and p[0].isalpha():
                    titled_parts.append(p[0].upper() + p[1:])
                else:
                    titled_parts.append(p)
            out.append("-".join(titled_parts))
            continue
        bare = w.strip("()[].,:;")
        low = bare.lower()
        if low in _EXACT_UNITS:
            out.append(w.replace(bare, _EXACT_UNITS[low]))
        elif i > 0 and low in _TITLE_SMALL:
            out.append(w.lower())
        elif w and w[0].isalpha():
            out.append(w[0].upper() + w[1:])
        else:
            out.append(w)
    return " ".join(out)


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
        ctx_html = f"<b>Active Design:</b> {html.escape(city_part + checks_line(card))}"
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
        # Centered navy-to-green welcome banner + 4 colored starter cards
        st.markdown(
            f"""
            <div class="ss-chat-welcome">
              <span class="ss-chat-welcome-ic">{svg_icon("sun", 24, "#FFFFFF")}</span>
              <div>
                <h2>AI Solar Assistant</h2>
                <p>Your guide to designing solar for your home or business. Tell me your city, monthly units and backup need in English or Roman Urdu.</p>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        _, mid_col, _ = st.columns([0.14, 1.0, 0.14])
        with mid_col:
            st.markdown('<p class="ss-lbl" style="margin:6px 0 8px 0;">Start With One of These</p>', unsafe_allow_html=True)
            r1 = st.columns(2, gap="small")
            r2 = st.columns(2, gap="small")
            grid = [r1[0], r1[1], r2[0], r2[1]]
            for idx, starter in enumerate(ASSISTANT_STARTERS):
                with grid[idx]:
                    with st.container(key=f"starter_card_{idx}"):
                        if st.button(
                            f"**{starter['title']}**  \n{starter['subtitle']}",
                            key=f"starter_btn_{idx}",
                            width="stretch",
                        ):
                            st.session_state.pending_chat_prompt = starter["prompt"]
                            st.rerun()
    else:
        # Compact header bar once conversation is active
        st.markdown(
            f"""
            <div class="ss-chat-hdr" style="background:linear-gradient(120deg,#0B2545 0%,#10325A 52%,#14532D 100%);">
              <div class="ss-chat-hdr-l">
                <span class="ss-chat-hdr-ic">{svg_icon("sun", 20, "#FFFFFF")}</span>
                <div>
                  <b>AI Solar Assistant</b>
                  <small>Every number comes from the same 8-stage engine as the Calculator</small>
                </div>
              </div>
              <span class="ss-lang-pill">English \u00b7 Roman Urdu</span>
            </div>
            """,
            unsafe_allow_html=True,
        )

        # Render conversation messages in normal page flow (skip initial welcome placeholder)
        res_idx = max((i for i, m in enumerate(msgs) if m.get("has_result")), default=None)
        quick_opts = st.session_state.get("quick_options") or []
        follow_up_clicked: str | None = None

        for i, msg in enumerate(msgs):
            if msg.get("welcome"):
                continue
            role = msg.get("role", "assistant")
            with st.chat_message(role):
                if msg.get("has_result"):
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
                    with st.expander("Full Reply", expanded=False):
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
                            f'<div class="ss-know"><span class="ss-kl">I Know So Far:</span>{chips_html}</div>',
                            unsafe_allow_html=True,
                        )
                    for q_idx, grp in enumerate(quick_opts):
                        lbl = format_chat_option_label(grp.get("label") or "Quick Options")
                        choices = grp.get("choices") or []
                        if not choices:
                            continue
                        st.caption(lbl)
                        qcols = st.columns(min(4, len(choices)), gap="small")
                        for c_idx, ch in enumerate(choices):
                            ch_label = ch[0] if isinstance(ch, (list, tuple)) else str(ch)
                            ch_send = ch[1] if isinstance(ch, (list, tuple)) and len(ch) > 1 else ch_label
                            with qcols[c_idx % len(qcols)]:
                                if st.button(format_chat_option_label(ch_label), key=f"qr_{i}_{q_idx}_{c_idx}", width="stretch"):
                                    follow_up_clicked = ch_send

        if follow_up_clicked:
            st.session_state.pending_chat_prompt = follow_up_clicked
            st.rerun()

    user_input = st.chat_input("Type your city, monthly units and backup hours")
    if len(msgs) <= 1:
        st.markdown(
            '<p class="ss-composer-hint">Try: "Karachi, 500 units, 4 ghante backup"</p>',
            unsafe_allow_html=True,
        )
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
        run_kwargs = result.pop("_run_kwargs", None)
        st.session_state.latest_run_kwargs = run_kwargs if isinstance(run_kwargs, dict) else None
        st.session_state.eq_inverter = "Auto-Select (Catalog Optimal)"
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
