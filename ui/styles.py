"""Theme-aware CSS tokens, SVG icon helpers, and brand assets for SolarSizer AI."""
from __future__ import annotations

import base64
from functools import lru_cache
import os
from urllib.parse import quote
import streamlit as st

_ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERO_HOUSE_SVG_PATH = os.path.join(_ROOT_DIR, "assets", "hero_house.svg")
HERO_PHOTO_PATH = os.path.join(_ROOT_DIR, "assets", "hero_house_photo.jpg")


@lru_cache(maxsize=2)
def load_hero_photo_data_uri(path: str = HERO_PHOTO_PATH) -> str:
    """Load the hero solar home photo once as a base64 data URI (works for any 3:2 JPEG)."""
    try:
        with open(path, "rb") as fh:
            b64 = base64.b64encode(fh.read()).decode("ascii")
        return f"data:image/jpeg;base64,{b64}"
    except OSError:
        return ""


def load_hero_house_svg() -> str:
    """Return the legacy solar house SVG from assets/hero_house.svg."""
    try:
        with open(HERO_HOUSE_SVG_PATH, "r", encoding="utf-8") as fh:
            return fh.read().strip()
    except OSError:
        return ""


def is_dark_theme() -> bool:
    """Detect active Streamlit theme without hard-coding light backgrounds."""
    try:
        theme = getattr(st, "context", None)
        if theme is not None:
            t = getattr(theme, "theme", None)
            t_type = getattr(t, "type", None) if t is not None else None
            if isinstance(t_type, str) and t_type.lower() == "dark":
                return True
    except Exception:
        pass
    return False


_ICONS: dict[str, str] = {
    "sun": '<path d="M12 4v2M12 18v2M4 12h2M18 12h2M6.3 6.3l1.4 1.4M16.3 16.3l1.4 1.4M6.3 17.7l1.4-1.4M16.3 7.7l1.4-1.4"/><circle cx="12" cy="12" r="4"/>',
    "home": '<path d="M4 11l8-7 8 7v9H4z"/><path d="M10 20v-5h4v5"/>',
    "wrench": '<path d="M14 6a4 4 0 0 0 5 5l-8 8-3-3 8-8a4 4 0 0 1-2-2z"/>',
    "calc": '<rect x="5" y="3" width="14" height="18" rx="2"/><path d="M8 7h8M8 12h2M12 12h2M16 12v5M8 16h2M12 16h2"/>',
    "chat": '<path d="M4 5h16v11H9l-5 4z"/>',
    "shield_check": '<path d="M12 3l7 3v5c0 5-3 8-7 10-4-2-7-5-7-10V6z"/><path d="M9 12l2 2 4-4"/>',
    "arrow": '<path d="M5 12h14M13 6l6 6-6 6"/>',
    "send": '<path d="M4 12l16-8-6 16-2-7z"/>',
    "check": '<path d="M5 12l5 5 9-10"/>',
    "x": '<path d="M6 6l12 12M18 6L6 18"/>',
    "edit": '<path d="M4 20h4L19 9l-4-4L4 16z"/>',
    "share": '<circle cx="6" cy="12" r="2"/><circle cx="18" cy="6" r="2"/><circle cx="18" cy="18" r="2"/><path d="M8 11l8-4M8 13l8 4"/>',
    "download": '<path d="M12 4v11M7 10l5 5 5-5M5 20h14"/>',
    "panel": '<path d="M3 17l3-10h15l-3 10z"/><path d="M8 7l-2 10M13 7l-2 10M18 7l-2 10M4.5 12h15"/>',
    "bolt": '<path d="M13 3L5 14h6l-1 7 8-11h-6z"/>',
    "battery": '<rect x="3" y="7" width="16" height="10" rx="2"/><path d="M21 10v4M7 10v4M11 10v4"/>',
    "cable": '<path d="M4 18c4 0 4-12 8-12s4 12 8 12"/><circle cx="4" cy="18" r="1.5"/><circle cx="20" cy="18" r="1.5"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7v.5"/>',
    "reset": '<path d="M4 12a8 8 0 1 0 3-6"/><path d="M4 4v4h4"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "minus": '<path d="M5 12h14"/>',
    "trash": '<path d="M5 7h14M9 7V4h6v3M7 7l1 13h8l1-13"/>',
    "doc": '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/><path d="M14 3v6h6M8 13h8M8 17h5"/>',
    "grid": '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
    "rupee": '<path d="M7 5h10M7 9h10M11 5c3 0 4 1.5 4 4s-1.5 4-4 4H7l7 7"/>',
    "shop": '<path d="M3 9l2-5h14l2 5"/><path d="M4 9v11h16V9"/><path d="M9 20v-6h6v6"/>',
    "phase1": '<path d="M4 12h4l2-5 4 10 2-5h4"/>',
    "phase3": '<path d="M3 8h18M3 12h18M3 16h18"/><circle cx="7" cy="8" r="1.2"/><circle cx="12" cy="12" r="1.2"/><circle cx="17" cy="16" r="1.2"/>',
    "shield": '<path d="M12 3l7 3v5c0 5-3 8-7 10-4-2-7-5-7-10V6z"/><path d="M9 12l2 2 4-4"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
}


def svg_icon(name: str, size: int = 18, color: str = "currentColor") -> str:
    """Return a crisp inline stroke SVG icon."""
    body = _ICONS.get(name, _ICONS["info"])
    return (
        f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" '
        f'stroke="{color}" stroke-width="1.9" stroke-linecap="round" '
        f'stroke-linejoin="round" aria-hidden="true">{body}</svg>'
    )



def _svg_mask_uri(name: str) -> str:
    """Return a URL-encoded data URI for CSS mask-image icons."""
    body = _ICONS.get(name, _ICONS["info"])
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
        'stroke="#000" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round">'
        + body
        + "</svg>"
    )
    return "url('data:image/svg+xml;utf8," + quote(svg) + "')"


BRAND_LOGO_SVG = (
    '<svg width="32" height="32" viewBox="0 0 40 40" aria-hidden="true">'
    '<circle cx="14" cy="13" r="6.5" fill="#F59E0B"/>'
    '<g stroke="#F59E0B" stroke-width="2" stroke-linecap="round">'
    '<path d="M14 2v3M3 13h3M6 5l2 2M22 5l-2 2"/></g>'
    '<path d="M8 33l4-11h20l-4 11z" fill="#13315C"/>'
    '<path d="M14 22l-3 11M20 22l-3 11M26 22l-3 11M10 27.5h20" stroke="#60A5FA" stroke-width="1.2"/>'
    '<path d="M29 21c6-1 9-6 9-12-6 1-10 5-10 11z" fill="#16A34A"/></svg>'
)


def build_theme_css(dark: bool = False) -> str:
    """Build full application stylesheet using SolarSizer design tokens."""
    if dark:
        tokens = """
        --ss-navy: #0B2545;
        --ss-navy2: #13315C;
        --ss-navy-grad: linear-gradient(135deg, #13315C, #1E3A6E);
        --ss-green: #4ADE80;
        --ss-green-btn: #16A34A;
        --ss-green2: #22C55E;
        --ss-gl: #12351F;
        --ss-gbg: #0F2A1A;
        --ss-gborder: #14532D;
        --ss-gtext: #4ADE80;
        --ss-line: #22304A;
        --ss-mut: #94A3B8;
        --ss-ink: #E5EDF7;
        --ss-ink2: #CBD5E1;
        --ss-bg: #0B1220;
        --ss-card: #121C2E;
        --ss-soft: #172338;
        --ss-track: #22304A;
        --ss-track-bar: #14532D;
        --ss-amb: #FBBF24;
        --ss-ambl: #3A2A0A;
        --ss-amb-border: #92400E;
        --ss-amb-text: #FDE68A;
        --ss-red: #F87171;
        --ss-red-bg: #2A1215;
        --ss-red-border: #7F1D1D;
        --ss-blue-bg: #102442;
        --ss-blue-border: #1D4ED8;
        --ss-blue-text: #BFDBFE;
        --ss-usebar: #60A5FA;
        --ss-hero-bg: linear-gradient(120deg, #121C2E 48%, #0F2A1A 100%);
        --ss-chat-banner: linear-gradient(120deg, #12351F 0%, #14532D 100%);
        --ss-shadow: 0 8px 24px rgba(0, 0, 0, 0.25);
        --ss-tile0-bg: linear-gradient(180deg, #0F2A1A 0%, #121C2E 58%);
        --ss-tile1-bg: linear-gradient(180deg, #0D2936 0%, #0F2A1A 36%, #121C2E 70%);
        --ss-tile2-bg: linear-gradient(180deg, #171F3A 0%, #121C2E 58%);
        --ss-tile3-bg: linear-gradient(180deg, #2A1F0B 0%, #121C2E 58%);
        --ss-tile1-border: #0EA5E9;
        --ss-pv-bg: #0D1626;
        --ss-pv-chip-bg: #172338;
        --ss-pv-bubble: #1B2840;
        --ss-pv-ok-bg: #0F2A1A;
        --ss-pv-ok-border: #14532D;
        --ss-pv-bad-bg: #2A1215;
        --ss-pv-bad-border: #7F1D1D;
        --ss-frost-bg: rgba(11, 18, 32, 0.84);
        --ss-frost-border: rgba(255, 255, 255, 0.16);
        --ss-role-band: #0D261A;
        --ss-role-band-border: #14532D;
        """
    else:
        tokens = """
        --ss-navy: #0B2545;
        --ss-navy2: #13315C;
        --ss-navy-grad: linear-gradient(135deg, #0B2545, #13315C);
        --ss-green: #15803D;
        --ss-green-btn: #15803D;
        --ss-green2: #16A34A;
        --ss-gl: #DCFCE7;
        --ss-gbg: #F0FDF4;
        --ss-gborder: #BBF7D0;
        --ss-gtext: #166534;
        --ss-line: #E2E8F0;
        --ss-mut: #64748B;
        --ss-ink: #0B2545;
        --ss-ink2: #334155;
        --ss-bg: #F7F9FB;
        --ss-card: #FFFFFF;
        --ss-soft: #F1F5F9;
        --ss-track: #E2E8F0;
        --ss-track-bar: #BBF7D0;
        --ss-amb: #B45309;
        --ss-ambl: #FEF3C7;
        --ss-amb-border: #FCD34D;
        --ss-amb-text: #78350F;
        --ss-red: #B91C1C;
        --ss-red-bg: #FEF2F2;
        --ss-red-border: #FECACA;
        --ss-blue-bg: #EFF6FF;
        --ss-blue-border: #BFDBFE;
        --ss-blue-text: #1E3A8A;
        --ss-usebar: #0B2545;
        --ss-hero-bg: linear-gradient(120deg, #FFFFFF 48%, #ECFDF5 100%);
        --ss-chat-banner: linear-gradient(120deg, #15803D 0%, #16A34A 100%);
        --ss-shadow: 0 8px 28px rgba(15, 23, 42, 0.045);
        --ss-tile0-bg: linear-gradient(180deg, #F0FDF4 0%, #FFFFFF 60%);
        --ss-tile1-bg: linear-gradient(180deg, #ECFEFF 0%, #F0FDF4 35%, #FFFFFF 70%);
        --ss-tile2-bg: linear-gradient(180deg, #EEF2FF 0%, #FFFFFF 60%);
        --ss-tile3-bg: linear-gradient(180deg, #FFFBEB 0%, #FFFFFF 60%);
        --ss-tile1-border: #7DD3FC;
        --ss-pv-bg: #FFFFFF;
        --ss-pv-chip-bg: #F8FAFC;
        --ss-pv-bubble: #F1F5F9;
        --ss-pv-ok-bg: #F0FDF4;
        --ss-pv-ok-border: #BBF7D0;
        --ss-pv-bad-bg: #FEF2F2;
        --ss-pv-bad-border: #FECACA;
        --ss-frost-bg: rgba(255, 255, 255, 0.88);
        --ss-frost-border: rgba(255, 255, 255, 0.65);
        --ss-role-band: #F0FDF4;
        --ss-role-band-border: #BBF7D0;
        """


    def _ic_css(selector: str, icon_name: str, color_expr: str = "currentColor", size: int = 18) -> str:
        uri = _svg_mask_uri(icon_name)
        return (
            f"{selector}::before {{\n"
            f"    content: '';\n"
            f"    display: inline-block;\n"
            f"    width: {size}px;\n"
            f"    height: {size}px;\n"
            f"    flex: 0 0 {size}px;\n"
            f"    background-color: {color_expr};\n"
            f"    -webkit-mask-image: {uri};\n"
            f"    mask-image: {uri};\n"
            f"    -webkit-mask-repeat: no-repeat;\n"
            f"    mask-repeat: no-repeat;\n"
            f"    -webkit-mask-position: center;\n"
            f"    mask-position: center;\n"
            f"    -webkit-mask-size: contain;\n"
            f"    mask-size: contain;\n"
            f"}}\n"
        )

    icon_css_parts = [
        # Role picker cards (Homeowner = home, Installer = wrench)
        _ic_css('[class*="st-key-role_opt_"][class*="_h_"] .stButton > button', "home", "var(--ss-mut)", 19),
        _ic_css('[class*="st-key-role_opt_on_"][class*="_h_"] .stButton > button', "home", "var(--ss-green)", 19),
        _ic_css('[class*="st-key-role_opt_"][class*="_i_"] .stButton > button', "wrench", "var(--ss-mut)", 19),
        _ic_css('[class*="st-key-role_opt_on_"][class*="_i_"] .stButton > button', "wrench", "var(--ss-green)", 19),
        # Hero buttons (Start = calc, Chat = chat, Demo = grid)
        _ic_css('.st-key-hero_btn_start .stButton > button', "calc", "#FFFFFF", 18),
        _ic_css('.st-key-hero_btn_chat .stButton > button', "chat", "#0B2545", 18),
        _ic_css('.st-key-hero_btn_demo .stButton > button', "grid", "#FFFFFF", 18),
    ]
    for tag in ("home", "shop", "phase1", "phase3", "battery", "bolt", "sun", "info", "shield", "rupee"):
        icon_css_parts.append(
            _ic_css(f'[class*="st-key-ctile_off_{tag}_"] .stButton > button', tag, "var(--ss-mut)", 18)
        )
        icon_css_parts.append(
            _ic_css(f'[class*="st-key-ctile_on_{tag}_"] .stButton > button', tag, "var(--ss-green)", 18)
        )
    for tag in ("battery", "rupee", "shield"):
        icon_css_parts.append(
            _ic_css(f'[class*="st-key-trytile_{tag}_"] .stButton > button', tag, "var(--ss-green)", 18)
        )
    icon_css = "\n".join(icon_css_parts)

    return f"""
<style>
:root {{
    {tokens}
}}

/* Global layout and typography */
.stApp {{
    font-family: system-ui, -apple-system, "Segoe UI", Roboto, "Noto Sans", Arial, sans-serif;
    color: var(--ss-ink);
}}
.block-container {{
    max-width: 1640px !important;
    padding-top: 3.45rem !important;
    padding-bottom: 1.5rem !important;
    padding-left: 1.75rem !important;
    padding-right: 1.75rem !important;
}}
/* Keep the last lines of a page clear of the fixed chat composer */
.stApp:has([data-testid="stBottom"] [data-testid="stChatInput"]) .block-container {{
    padding-bottom: 8rem !important;
}}
/* Number fields are plain typing boxes (no step buttons) */
[data-testid="stNumberInputStepDown"],
[data-testid="stNumberInputStepUp"] {{
    display: none !important;
}}
/* Appliance list: labels only on phones (desktop has a header row); quantity buttons stay on one line */
.ss-ph-only {{ display: none; }}
@media (min-width: 641px) {{
    .st-key-app_list [data-testid="stWidgetLabel"] {{ display: none !important; }}
}}
@media (max-width: 640px) {{
    .ss-ph-only {{ display: inline; }}
    .st-key-app_list [data-testid="stColumn"] [data-testid="stHorizontalBlock"] {{
        flex-wrap: nowrap !important;
    }}
    .st-key-app_list [data-testid="stColumn"] [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {{
        min-width: 0 !important;
        width: auto !important;
        flex: 1 1 0 !important;
    }}
    .st-key-app_list > [data-testid="stHorizontalBlock"] {{
        border-bottom: 1px solid var(--ss-line, #E2E8F0);
        padding-bottom: 10px;
        margin-bottom: 6px;
    }}
}}
/* Phone page tabs (the top navigation folds into the side panel on small screens) */
@media (min-width: 769px) {{
    .st-key-phone_nav,
    *:has(> .st-key-phone_nav) {{ display: none !important; }}
}}
@media (max-width: 768px) {{
    .st-key-phone_nav {{
        position: sticky;
        top: 3.75rem;
        z-index: 50;
        background: var(--ss-bg, #F7F8FA);
        padding: 6px 0 6px 0;
        margin-top: 10px;
        margin-bottom: 4px;
    }}
    .st-key-phone_nav [data-testid="stHorizontalBlock"] {{
        flex-wrap: nowrap !important;
        gap: 4px !important;
    }}
    .st-key-phone_nav [data-testid="stColumn"] {{
        min-width: 0 !important;
        width: auto !important;
        flex: 1 1 0 !important;
    }}
    .st-key-phone_nav [data-testid="stElementContainer"],
    .st-key-phone_nav [data-testid="stVerticalBlock"],
    .st-key-phone_nav [data-testid="stPageLink"],
    .st-key-phone_nav [data-testid="stPageLink"] > div {{
        width: 100% !important;
    }}
    .st-key-phone_nav [data-testid="stPageLink"] a {{
        width: 100% !important;
        justify-content: center !important;
        min-height: 44px !important;
        border-radius: 10px !important;
        border: 1px solid var(--ss-line, #E2E8F0) !important;
        background: var(--ss-card, #FFFFFF) !important;
        padding: 0 4px !important;
    }}
    .st-key-phone_nav [data-testid="stPageLink"] a p,
    .st-key-phone_nav [data-testid="stPageLink"] a span {{
        font-weight: 700 !important;
        font-size: 0.82rem !important;
        white-space: nowrap !important;
    }}
    .st-key-phone_nav [class*="st-key-pnav_"][class*="_on"] [data-testid="stPageLink"] a {{
        background: #DCFCE7 !important;
        border-color: #15803D !important;
    }}
}}
/* Appliance "On Backup" switch: large tap area (also when a phone shows the desktop layout) */
.st-key-app_list [data-testid="stCheckbox"] label {{
    min-height: 44px !important;
    min-width: 56px !important;
    padding: 10px 12px 10px 0 !important;
    cursor: pointer !important;
    display: flex !important;
    align-items: center !important;
}}
.st-key-app_list [data-testid="stCheckbox"] label > div:first-of-type {{
    transform: scale(1.25);
    transform-origin: left center;
}}
/* Slider value label stays on one line */
[data-testid="stSliderThumbValue"] {{
    white-space: nowrap !important;
    word-break: keep-all !important;
    overflow-wrap: normal !important;
    width: max-content !important;
}}
@media (max-width: 768px) {{
    .block-container {{
        padding-top: 3.45rem !important;
        padding-left: 0.75rem !important;
        padding-right: 0.75rem !important;
        padding-bottom: 5.5rem !important;
    }}
}}

/* Style Streamlit top navigation tabs with crisp pill active highlight */
[data-testid="stHeader"] {{
    background: var(--ss-card) !important;
    border-bottom: 1px solid var(--ss-line) !important;
}}
[data-testid="stTopNavLink"] {{
    font-weight: 650 !important;
    font-size: 0.94rem !important;
    border-radius: 999px !important;
    padding: 0.34rem 0.9rem !important;
    transition: background-color 0.15s ease, color 0.15s ease;
}}
[data-testid="stTopNavLink"][aria-current="page"],
[data-testid="stTopNavLink"]:has(span[style*="font-weight: 600"]) {{
    background: var(--ss-gl) !important;
    color: var(--ss-gtext) !important;
}}

/* Touch-friendly controls (>= 44px height) */
.stButton > button,
.stDownloadButton > button {{
    min-height: 44px !important;
    border-radius: 12px !important;
    font-weight: 700 !important;
    font-size: 0.93rem !important;
}}
.stButton > button[kind="primary"],
.stDownloadButton > button[kind="primary"] {{
    background-color: var(--ss-green-btn) !important;
    border-color: var(--ss-green-btn) !important;
    color: #FFFFFF !important;
}}
.stButton > button[kind="primary"]:hover,
.stDownloadButton > button[kind="primary"]:hover {{
    filter: brightness(0.95);
}}
.stButton > button[kind="secondary"],
.stDownloadButton > button[kind="secondary"] {{
    background-color: var(--ss-card) !important;
    border: 1.5px solid var(--ss-line) !important;
    color: var(--ss-ink) !important;
}}

/* Utility / context second bar */
.ss-ctx-wrap {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    padding: 8px 14px;
    background: var(--ss-card);
    border: 1px solid var(--ss-line);
    border-radius: 14px;
    margin-bottom: 10px;
    font-size: 0.87rem;
    color: var(--ss-ink2);
}}
.ss-ctx-left {{
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 7px;
    line-height: 1.35;
}}
.ss-ctx-left b {{
    color: var(--ss-ink);
}}
.ss-mob-page {{
    display: none;
    background: var(--ss-gl);
    color: var(--ss-gtext);
    border-radius: 999px;
    padding: 2px 9px;
    font-size: 0.74rem;
    font-weight: 800;
    letter-spacing: 0.02em;
}}
@media (max-width: 768px) {{
    .ss-mob-page {{
        display: inline-flex;
        align-items: center;
    }}
    .ss-ctx-wrap {{
        padding: 6px 10px;
        margin-bottom: 6px;
        font-size: 0.81rem;
    }}
}}

/* Cards and shared primitives */
.ss-card {{
    background: var(--ss-card);
    border: 1px solid var(--ss-line);
    border-radius: 16px;
    padding: 16px 18px;
    margin-bottom: 12px;
    box-shadow: var(--ss-shadow);
}}
.ss-lbl {{
    font-size: 0.76rem;
    font-weight: 800;
    color: var(--ss-mut);
    text-transform: uppercase;
    letter-spacing: 0.06em;
    margin: 0 0 8px 0;
}}
.ss-lbl-red {{
    color: var(--ss-red);
}}
.ss-cap {{
    font-size: 0.82rem;
    color: var(--ss-mut);
    margin: 6px 0 0 0;
    line-height: 1.45;
}}

/* Home hero surface */
.st-key-home_hero_box {{
    background: var(--ss-hero-bg);
    border: 1px solid var(--ss-gborder);
    border-radius: 22px;
    padding: 20px 24px 16px 24px;
    margin-bottom: 14px;
    box-shadow: var(--ss-shadow);
}}
@media (max-width: 768px) {{
    .st-key-home_hero_box {{
        padding: 14px 14px 12px 14px;
        border-radius: 18px;
    }}
}}
.ss-eyebrow {{
    display: inline-block;
    margin: 0 0 8px 0;
    padding: 4px 11px;
    border-radius: 999px;
    background: var(--ss-gl);
    color: var(--ss-gtext);
    font-weight: 800;
    letter-spacing: 0.06em;
    font-size: 0.76rem;
    text-transform: uppercase;
}}
.ss-h1 {{
    font-size: clamp(1.85rem, 3vw, 2.45rem);
    line-height: 1.1;
    margin: 0 0 10px 0;
    letter-spacing: -0.02em;
    color: var(--ss-ink);
    font-weight: 800;
}}
.ss-h1 em {{
    font-style: normal;
    color: var(--ss-green);
}}
.ss-sub {{
    font-size: 1.01rem;
    line-height: 1.5;
    color: var(--ss-ink2);
    margin: 0 0 16px 0;
}}
.ss-steps {{
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 12px;
    border-top: 1px solid var(--ss-gborder);
    padding-top: 14px;
    margin-top: 14px;
}}
@media (max-width: 700px) {{
    .ss-steps {{
        grid-template-columns: 1fr;
    }}
}}
.ss-step-item {{
    display: grid;
    grid-template-columns: 26px 1fr;
    column-gap: 8px;
    align-items: start;
}}
.ss-step-n {{
    width: 26px;
    height: 26px;
    border-radius: 50%;
    background: var(--ss-navy);
    color: #FFFFFF;
    display: grid;
    place-items: center;
    font-size: 0.8rem;
    font-weight: 800;
    grid-row: span 2;
}}
.ss-step-item b {{
    font-size: 0.9rem;
    color: var(--ss-ink);
}}
.ss-step-item small {{
    font-size: 0.8rem;
    color: var(--ss-mut);
}}
.ss-hpic {{
    position: relative;
    border-radius: 18px;
    overflow: hidden;
    box-shadow: 0 10px 24px rgba(15, 23, 42, 0.08);
}}
.ss-hpic svg {{
    display: block;
    width: 100%;
    height: auto;
}}
.ss-hbadge {{
    position: absolute;
    left: 12px;
    top: 12px;
    display: inline-flex;
    gap: 6px;
    align-items: center;
    background: var(--ss-card);
    border: 1px solid var(--ss-gborder);
    border-radius: 999px;
    padding: 5px 12px;
    font-size: 0.8rem;
    font-weight: 700;
    color: var(--ss-gtext);
    box-shadow: 0 2px 6px rgba(0, 0, 0, 0.08);
}}

/* Single-tap Demo cards (button IS the card) */
.ss-sech {{
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 10px;
    margin: 10px 0 8px 0;
    flex-wrap: wrap;
}}
.ss-sech b {{
    font-size: 1.15rem;
    color: var(--ss-ink);
}}
[class*="st-key-demo_card_"] .stButton > button {{
    background: var(--ss-card) !important;
    border: 1px solid var(--ss-line) !important;
    border-left: 4px solid var(--ss-green2) !important;
    border-radius: 14px !important;
    padding: 13px 15px !important;
    min-height: 112px !important;
    height: auto !important;
    text-align: left !important;
    align-items: flex-start !important;
    justify-content: flex-start !important;
    color: var(--ss-ink) !important;
    font-weight: 500 !important;
    line-height: 1.45 !important;
    box-shadow: var(--ss-shadow);
    transition: transform 0.14s ease, border-color 0.14s ease, box-shadow 0.14s ease;
}}
[class*="st-key-demo_card_"] .stButton > button:hover {{
    transform: translateY(-2px);
    border-color: var(--ss-green2) !important;
    box-shadow: 0 10px 22px rgba(21, 128, 61, 0.10);
}}
[class*="st-key-demo_card_bad_"] .stButton > button {{
    border-left-color: var(--ss-red) !important;
}}
[class*="st-key-demo_card_bad_"] .stButton > button:hover {{
    border-color: var(--ss-red) !important;
}}
[class*="st-key-demo_card_"] .stButton > button p {{
    text-align: left !important;
    margin: 0 !important;
    font-size: 0.86rem !important;
    color: var(--ss-mut) !important;
}}
[class*="st-key-demo_card_"] .stButton > button p strong {{
    font-size: 0.98rem !important;
    color: var(--ss-ink) !important;
    font-weight: 800 !important;
}}
[class*="st-key-demo_card_ok_"] .stButton > button p em {{
    font-style: normal !important;
    font-weight: 750 !important;
    color: var(--ss-green) !important;
    font-size: 0.9rem !important;
}}
[class*="st-key-demo_card_bad_"] .stButton > button p em {{
    font-style: normal !important;
    font-weight: 750 !important;
    color: var(--ss-red) !important;
    font-size: 0.9rem !important;
}}

/* Calculator stepper and summary */
.ss-stepper {{
    display: flex;
    gap: 10px;
    flex-wrap: wrap;
    margin-bottom: 14px;
}}
.ss-sp {{
    display: inline-flex;
    align-items: center;
    gap: 8px;
    padding: 7px 14px 7px 8px;
    border-radius: 999px;
    background: var(--ss-soft);
    font-weight: 700;
    font-size: 0.86rem;
    color: var(--ss-mut);
}}
.ss-sp .ss-sn {{
    width: 24px;
    height: 24px;
    border-radius: 50%;
    background: #94A3B8;
    color: #FFFFFF;
    display: grid;
    place-items: center;
    font-size: 0.78rem;
    font-weight: 800;
}}
.ss-sp.done {{
    background: var(--ss-gl);
    color: var(--ss-gtext);
}}
.ss-sp.done .ss-sn {{
    background: var(--ss-green2);
}}
.ss-sp.on {{
    background: var(--ss-navy);
    color: #FFFFFF;
}}
.ss-sp.on .ss-sn {{
    background: #FFFFFF;
    color: var(--ss-navy);
}}
.ss-step-hdr {{
    display: flex;
    align-items: center;
    gap: 10px;
    font-size: 1.08rem;
    font-weight: 800;
    color: var(--ss-ink);
    margin-bottom: 10px;
}}
.ss-step-num {{
    width: 28px;
    height: 28px;
    border-radius: 50%;
    background: var(--ss-green-btn);
    color: #FFFFFF;
    display: grid;
    place-items: center;
    font-size: 0.85rem;
    font-weight: 800;
}}
.ss-sumc {{
    background: var(--ss-card);
    border: 1px solid var(--ss-line);
    border-top: 4px solid var(--ss-navy);
    border-radius: 16px;
    padding: 16px 18px;
    margin-bottom: 10px;
    box-shadow: var(--ss-shadow);
}}
.ss-sum-list {{
    padding: 0;
    margin: 0 0 12px 0;
}}
.ss-sum-list li {{
    list-style: none;
    display: flex;
    justify-content: space-between;
    gap: 10px;
    padding: 9px 0;
    border-bottom: 1px dashed var(--ss-line);
    font-size: 0.92rem;
}}
.ss-sum-list li span {{
    color: var(--ss-mut);
}}
.ss-sum-list li b {{
    color: var(--ss-ink);
    text-align: right;
}}
.ss-tag {{
    font-size: 0.68rem;
    background: var(--ss-ambl);
    color: var(--ss-amb);
    border-radius: 6px;
    padding: 2px 6px;
    margin-left: 6px;
    font-weight: 800;
    vertical-align: middle;
}}
.ss-hintbox {{
    display: flex;
    gap: 8px;
    align-items: center;
    margin-top: 10px;
    background: var(--ss-soft);
    border-radius: 12px;
    padding: 10px 12px;
    font-size: 0.84rem;
    color: var(--ss-ink2);
}}
.ss-totbar {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 8px;
    margin-top: 10px;
    background: var(--ss-gbg);
    border: 1px solid var(--ss-gborder);
    border-radius: 12px;
    padding: 10px 14px;
    font-size: 0.86rem;
    color: var(--ss-ink2);
}}
.ss-totbar b {{
    color: var(--ss-gtext);
    font-size: 0.92rem;
}}

/* Results banner */
.ss-banner {{
    display: flex;
    align-items: center;
    gap: 14px;
    background: var(--ss-gbg);
    border: 1px solid var(--ss-gborder);
    border-radius: 16px;
    padding: 12px 16px;
    margin-bottom: 12px;
}}
.ss-banner.bad {{
    background: var(--ss-red-bg);
    border-color: var(--ss-red-border);
}}
.ss-banner b {{
    font-size: 1.12rem;
    color: var(--ss-ink);
}}
.ss-bs {{
    font-size: 0.86rem;
    color: var(--ss-ink2);
    margin-top: 2px;
}}
.ss-okc {{
    width: 38px;
    height: 38px;
    border-radius: 50%;
    background: var(--ss-green2);
    display: grid;
    place-items: center;
    flex: 0 0 38px;
}}
.ss-banner.bad .ss-okc {{
    background: var(--ss-red);
}}
@media (max-width: 768px) {{
    .ss-banner {{
        padding: 10px 12px;
        gap: 10px;
    }}
    .ss-banner b {{
        font-size: 1.0rem;
    }}
    .ss-bs {{
        font-size: 0.8rem;
    }}
    /* Hide desktop banner action buttons on phone; sticky bottom bar holds Edit / Share / PDF */
    .st-key-res_banner_row [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:nth-child(n+2) {{
        display: none !important;
    }}
}}

/* Blue auto-fix card */
.ss-fix {{
    display: grid;
    grid-template-columns: 40px 1fr auto;
    gap: 14px;
    align-items: center;
    background: var(--ss-blue-bg);
    border: 1px solid var(--ss-blue-border);
    border-radius: 16px;
    padding: 12px 16px;
    margin-bottom: 12px;
}}
@media (max-width: 860px) {{
    .ss-fix {{
        grid-template-columns: 40px 1fr;
    }}
}}
.ss-fix b {{
    font-size: 0.98rem;
    color: var(--ss-ink);
}}
.ss-fix-id {{
    font-size: 0.78rem;
    color: var(--ss-mut);
    font-weight: 700;
    margin-left: 4px;
}}
.ss-fix p {{
    margin: 3px 0 0 0;
    font-size: 0.88rem;
    color: var(--ss-blue-text);
    line-height: 1.45;
}}
.ss-fi {{
    width: 40px;
    height: 40px;
    border-radius: 11px;
    background: #1D4ED8;
    display: grid;
    place-items: center;
}}
.ss-ba {{
    display: flex;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
}}
.ss-bef {{
    background: var(--ss-card);
    border: 1px solid var(--ss-line);
    border-radius: 10px;
    padding: 7px 11px;
    color: var(--ss-mut);
    text-decoration: line-through;
    font-size: 0.86rem;
    white-space: nowrap;
}}
.ss-aft {{
    background: var(--ss-gl);
    border: 1px solid var(--ss-gborder);
    border-radius: 10px;
    padding: 7px 11px;
    color: var(--ss-gtext);
    font-weight: 800;
    font-size: 0.86rem;
    white-space: nowrap;
}}

/* 3 KPI strip: desktop = Cost | Saves (navy) | Payback; phone = Saves (navy) full-width first, then Payback + Cost side by side */
.ss-kpis {{
    display: grid;
    grid-template-columns: 1fr 1.15fr 1fr;
    gap: 12px;
    margin-bottom: 12px;
}}
.ss-kpi {{
    background: var(--ss-card);
    border: 1px solid var(--ss-line);
    border-radius: 16px;
    padding: 13px 18px;
    box-shadow: var(--ss-shadow);
}}
.ss-kpi span {{
    display: block;
    font-size: 0.76rem;
    font-weight: 800;
    color: var(--ss-mut);
    text-transform: uppercase;
    letter-spacing: 0.06em;
}}
.ss-kpi b {{
    display: block;
    font-size: 1.65rem;
    margin: 3px 0 2px 0;
    color: var(--ss-ink);
    letter-spacing: -0.02em;
}}
.ss-kpi small {{
    font-size: 0.82rem;
    color: var(--ss-mut);
}}
.ss-kpi.main {{
    background: var(--ss-navy-grad);
    border: 0;
    color: #FFFFFF;
}}
.ss-kpi.main span {{
    color: #93C5FD;
}}
.ss-kpi.main b {{
    font-size: 1.9rem;
    color: #FFFFFF;
}}
.ss-kpi.main small {{
    color: #86EFAC;
    font-weight: 700;
    font-size: 0.88rem;
}}
.ss-okt {{
    display: inline-flex;
    gap: 5px;
    align-items: center;
    color: var(--ss-gtext) !important;
    font-weight: 700;
}}
@media (max-width: 768px) {{
    .ss-kpis {{
        grid-template-columns: 1fr 1fr;
        gap: 8px;
    }}
    .ss-kpi.main {{
        grid-column: 1 / -1;
        order: -1;
        padding: 14px 16px;
    }}
    .ss-kpi.kpi-payback {{
        order: 1;
    }}
    .ss-kpi.kpi-cost {{
        order: 2;
    }}
    .ss-kpi {{
        padding: 11px 12px;
    }}
    .ss-kpi b {{
        font-size: 1.15rem;
    }}
    .ss-kpi.main b {{
        font-size: 1.78rem;
    }}
    .ss-kpi small {{
        font-size: 0.75rem;
    }}
}}

/* Energy card */
.ss-cov-top {{
    display: flex;
    gap: 14px;
    align-items: center;
    margin-bottom: 10px;
}}
.ss-covh {{
    display: block;
    font-size: 1.05rem;
    line-height: 1.25;
    color: var(--ss-ink);
}}
.ss-brow {{
    display: flex;
    justify-content: space-between;
    font-size: 0.85rem;
    margin-top: 8px;
    color: var(--ss-ink2);
}}
.ss-bar1 {{
    display: flex;
    height: 12px;
    border-radius: 6px;
    background: var(--ss-track);
    overflow: hidden;
    margin-top: 4px;
}}
.ss-bar1 i {{
    display: block;
    height: 100%;
}}
.ss-leg {{
    display: flex;
    gap: 14px;
    flex-wrap: wrap;
    margin-top: 10px;
    font-size: 0.78rem;
    color: var(--ss-mut);
}}
.ss-leg i {{
    display: inline-block;
    width: 10px;
    height: 10px;
    border-radius: 3px;
    margin-right: 5px;
    vertical-align: -1px;
}}

/* 4 Equipment tiles */
.ss-tiles {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 10px;
    margin-bottom: 10px;
}}
@media (max-width: 640px) {{
    .ss-tiles {{
        grid-template-columns: 1fr;
    }}
}}
.ss-tile {{
    background: var(--ss-card);
    border: 1px solid var(--ss-line);
    border-radius: 14px;
    padding: 12px 14px;
    display: flex;
    gap: 12px;
    align-items: center;
    box-shadow: var(--ss-shadow);
}}
.ss-tile .ss-v {{
    font-size: 1.04rem;
    font-weight: 800;
    color: var(--ss-ink);
}}
.ss-tile .ss-s {{
    font-size: 0.82rem;
    color: var(--ss-mut);
    margin-top: 2px;
}}
.ss-ic {{
    width: 40px;
    height: 40px;
    border-radius: 11px;
    background: var(--ss-gl);
    color: var(--ss-green);
    display: grid;
    place-items: center;
    flex: 0 0 40px;
}}

/* 8-stage safety track */
.ss-track {{
    display: flex;
    align-items: flex-start;
    margin-top: 10px;
    overflow-x: auto;
    padding-bottom: 2px;
}}
.ss-track .ss-tbar {{
    flex: 1;
    min-width: 10px;
    height: 3px;
    background: var(--ss-track-bar);
    margin-top: 13px;
}}
.ss-tk {{
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 4px;
    min-width: 56px;
}}
.ss-dot {{
    width: 28px;
    height: 28px;
    border-radius: 50%;
    display: grid;
    place-items: center;
    background: var(--ss-green2);
    color: #FFFFFF;
    font-size: 0.85rem;
    font-weight: 800;
}}
.ss-tk.adv .ss-dot {{
    background: #F59E0B;
}}
.ss-tk.bad .ss-dot {{
    background: var(--ss-red);
}}
.ss-tl {{
    font-size: 0.76rem;
    font-weight: 700;
    color: var(--ss-ink2);
    text-align: center;
}}
.ss-tk.adv .ss-tl {{
    color: var(--ss-amb);
}}
.ss-tk.bad .ss-tl {{
    color: var(--ss-red);
}}

/* Before you buy note */
.ss-note {{
    display: flex;
    gap: 10px;
    align-items: flex-start;
    background: var(--ss-ambl);
    border: 1px solid var(--ss-amb-border);
    border-radius: 14px;
    padding: 10px 14px;
    font-size: 0.87rem;
    color: var(--ss-amb-text);
    margin-top: 10px;
    line-height: 1.45;
}}

/* Blocked state */
.ss-blk {{
    border-left: 4px solid var(--ss-red) !important;
}}
.ss-blk h3 {{
    font-size: 1.25rem;
    line-height: 1.3;
    margin: 0 0 8px 0;
    color: var(--ss-ink);
}}
.ss-big2 {{
    font-size: 0.94rem;
    line-height: 1.5;
    color: var(--ss-ink2);
    margin: 0 0 12px 0;
}}
.ss-opt-card {{
    border: 1px solid var(--ss-line);
    border-radius: 14px;
    padding: 12px;
    background: var(--ss-card);
    margin-bottom: 8px;
}}
.ss-ol {{
    width: 26px;
    height: 26px;
    border-radius: 8px;
    background: var(--ss-navy);
    color: #FFFFFF;
    display: grid;
    place-items: center;
    font-weight: 800;
    font-size: 0.8rem;
    margin-bottom: 6px;
}}
.ss-est {{
    background: var(--ss-soft) !important;
    border-style: dashed !important;
}}
.ss-er {{
    display: flex;
    justify-content: space-between;
    font-size: 0.9rem;
    padding: 7px 0;
    border-bottom: 1px solid var(--ss-line);
    color: var(--ss-ink2);
}}
.ss-er b {{
    color: var(--ss-ink);
}}
.ss-fails {{
    list-style: none;
    padding: 0;
    margin: 0;
}}
.ss-fails li {{
    display: flex;
    gap: 8px;
    align-items: center;
    font-size: 0.86rem;
    padding: 5px 0;
    color: var(--ss-ink);
}}
.ss-fails small {{
    margin-left: auto;
    color: var(--ss-mut);
    font-size: 0.76rem;
    font-weight: 700;
    padding-left: 8px;
    flex-shrink: 0;
}}

/* Assistant chat banner & cards */
.ss-chat-hdr {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
    background: var(--ss-chat-banner);
    color: #FFFFFF;
    border-radius: 16px;
    padding: 12px 18px;
    margin-bottom: 12px;
    box-shadow: var(--ss-shadow);
}}
.ss-chat-hdr-l {{
    display: flex;
    align-items: center;
    gap: 12px;
}}
.ss-chat-hdr-ic {{
    width: 40px;
    height: 40px;
    border-radius: 12px;
    background: rgba(255, 255, 255, 0.18);
    display: grid;
    place-items: center;
    flex: 0 0 40px;
}}
.ss-chat-hdr b {{
    display: block;
    font-size: 1.08rem;
    color: #FFFFFF;
}}
.ss-chat-hdr small {{
    display: block;
    font-size: 0.82rem;
    color: rgba(255, 255, 255, 0.9);
}}
.ss-lang-pill {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    background: rgba(255, 255, 255, 0.16);
    border: 1px solid rgba(255, 255, 255, 0.28);
    border-radius: 999px;
    padding: 5px 12px;
    font-size: 0.8rem;
    font-weight: 700;
    color: #FFFFFF;
    white-space: nowrap;
}}
.ss-ahead {{
    text-align: center;
    margin: 8px 0 14px 0;
}}
.ss-ahead h2 {{
    font-size: 1.65rem;
    margin: 4px 0 4px 0;
    color: var(--ss-ink);
}}
.ss-know {{
    display: flex;
    gap: 6px;
    align-items: center;
    flex-wrap: wrap;
    margin-top: 8px;
    margin-bottom: 6px;
}}
.ss-kl {{
    font-size: 0.78rem;
    color: var(--ss-mut);
    font-weight: 700;
}}
.ss-kc {{
    font-size: 0.8rem;
    font-weight: 700;
    background: var(--ss-gl);
    color: var(--ss-gtext);
    border-radius: 999px;
    padding: 3px 10px;
}}
.ss-kc.dim {{
    background: var(--ss-soft);
    color: var(--ss-mut);
}}
.ss-dcard {{
    margin: 8px 0 10px 0;
    border: 1px solid var(--ss-gborder);
    background: var(--ss-gbg);
    border-radius: 14px;
    padding: 12px 14px;
}}
.ss-dtop {{
    display: grid;
    grid-template-columns: 1.4fr 1fr 1fr;
    gap: 10px;
}}
@media (max-width: 640px) {{
    .ss-dtop {{
        grid-template-columns: 1fr;
    }}
}}
.ss-dtop b {{
    font-size: 1.05rem;
    color: var(--ss-ink);
    display: block;
}}
.ss-dbig {{
    font-size: 1.45rem !important;
}}
.ss-dcard small {{
    font-size: 0.8rem;
    color: var(--ss-gtext);
    font-weight: 700;
}}
.ss-dline {{
    display: flex;
    gap: 10px;
    align-items: center;
    flex-wrap: wrap;
    margin-top: 8px;
    padding-top: 8px;
    border-top: 1px solid var(--ss-gborder);
    font-size: 0.86rem;
    color: var(--ss-ink2);
}}

/* Mobile sticky action bar on Results (mobile-only, single horizontal row) */
@media (min-width: 769px) {{
    .st-key-results_mobile_bar {{
        display: none !important;
    }}
}}
@media (max-width: 768px) {{
    .st-key-results_mobile_bar {{
        position: fixed;
        left: 0;
        right: 0;
        bottom: 0;
        z-index: 999;
        background: var(--ss-card);
        border-top: 1px solid var(--ss-line);
        padding: 8px 10px;
        box-shadow: 0 -4px 14px rgba(0, 0, 0, 0.10);
    }}
    .st-key-results_mobile_bar [data-testid="stHorizontalBlock"] {{
        flex-direction: row !important;
        flex-wrap: nowrap !important;
        gap: 6px !important;
    }}
    .st-key-results_mobile_bar [data-testid="stColumn"] {{
        min-width: 0 !important;
    }}
    .st-key-results_mobile_bar .stButton > button,
    .st-key-results_mobile_bar .stDownloadButton > button,
    .st-key-results_mobile_bar [data-testid="stPopover"] button {{
        padding-left: 8px !important;
        padding-right: 8px !important;
        font-size: 0.84rem !important;
        min-height: 44px !important;
        border-radius: 10px !important;
    }}
}}

/* ===== Home Dark Hero, 4 Colored Feature Tiles, Demo Dialog, Calculator & Assistant Polish ===== */

/* Compact top spacing so Home hero + 4 tiles + bottom strip fit at 1366x768 */
.st-key-home_hero_box {{
    background: linear-gradient(120deg, #0B2545 0%, #10325A 52%, #104933 100%) !important;
    border: 1px solid rgba(255, 255, 255, 0.12) !important;
    border-radius: 22px !important;
    padding: 18px 24px 16px 24px !important;
    margin-bottom: 12px !important;
    box-shadow: 0 12px 32px rgba(11, 37, 69, 0.22) !important;
}}
@media (max-width: 768px) {{
    .st-key-home_hero_box {{
        padding: 14px 14px 14px 14px !important;
        border-radius: 18px !important;
    }}
}}
.ss-eyebrow-dark {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    margin: 0 0 8px 0;
    padding: 4px 12px;
    border-radius: 999px;
    background: rgba(255, 255, 255, 0.10);
    border: 1px solid rgba(255, 255, 255, 0.16);
    color: #E2E8F0;
    font-weight: 700;
    font-size: 0.76rem;
    letter-spacing: 0.01em;
}}
.ss-h1-dark {{
    font-size: clamp(1.65rem, 2.55vw, 2.28rem);
    line-height: 1.09;
    margin: 0 0 8px 0;
    letter-spacing: -0.02em;
    color: #FFFFFF !important;
    font-weight: 850 !important;
}}
.ss-h1-dark em {{
    font-style: normal;
    background: linear-gradient(90deg, #86EFAC, #4ADE80 45%, #FDE68A);
    -webkit-background-clip: text;
    background-clip: text;
    -webkit-text-fill-color: transparent;
}}
.ss-sub-dark {{
    font-size: 0.93rem;
    line-height: 1.48;
    color: #CBD5E1;
    margin: 0 0 14px 0;
    max-width: 560px;
}}
.ss-hero-fine {{
    font-size: 0.78rem;
    color: #94A3B8;
    margin: 8px 0 0 0;
}}

/* Hero 3-button row */
.st-key-hero_btn_start .stButton > button {{
    background: #16A34A !important;
    border: 1px solid #16A34A !important;
    color: #FFFFFF !important;
    font-weight: 800 !important;
    border-radius: 12px !important;
    min-height: 44px !important;
}}
.st-key-hero_btn_chat .stButton > button {{
    background: #FFFFFF !important;
    border: 1.5px solid #FFFFFF !important;
    color: #0B2545 !important;
    font-weight: 800 !important;
    border-radius: 12px !important;
    min-height: 44px !important;
}}
.st-key-hero_btn_chat .stButton > button:hover {{
    background: #F1F5F9 !important;
}}
.st-key-hero_btn_demo .stButton > button {{
    background: rgba(255, 255, 255, 0.08) !important;
    border: 1.5px solid rgba(255, 255, 255, 0.24) !important;
    color: #F8FAFC !important;
    font-weight: 750 !important;
    border-radius: 12px !important;
    min-height: 44px !important;
}}
.st-key-hero_btn_demo .stButton > button:hover {{
    background: rgba(255, 255, 255, 0.16) !important;
}}

/* Hero house + overlapping live Example Result card */
.ss-housewrap {{
    position: relative;
    padding-bottom: 18px;
}}
.ss-housecard {{
    border-radius: 16px;
    overflow: hidden;
    box-shadow: 0 10px 24px rgba(0, 0, 0, 0.22);
    background: #E0F2FE;
}}
.ss-housecard svg {{
    display: block;
    width: 100%;
    height: auto;
    max-height: 220px;
    object-fit: cover;
}}
.ss-excard {{
    position: relative;
    margin: -72px 0 0 auto;
    width: 78%;
    max-width: 315px;
    background: var(--ss-card);
    border: 1px solid var(--ss-line);
    border-radius: 14px;
    padding: 10px 14px 11px 14px;
    box-shadow: 0 12px 28px rgba(0, 0, 0, 0.24);
    z-index: 2;
}}
@media (max-width: 768px) {{
    .ss-housewrap {{
        padding-bottom: 0;
        margin-top: 8px;
    }}
    .ss-housecard svg {{
        max-height: 170px;
    }}
    .ss-excard {{
        margin: -28px auto 0 auto;
        width: 96%;
        max-width: none;
    }}
}}
.ss-ex-eyebrow {{
    display: inline-flex;
    align-items: center;
    gap: 5px;
    font-size: 0.68rem;
    font-weight: 850;
    letter-spacing: 0.06em;
    color: var(--ss-green);
    text-transform: uppercase;
}}
.ss-ex-title {{
    font-size: 0.94rem;
    font-weight: 800;
    color: var(--ss-ink);
    margin: 2px 0 6px 0;
}}
.ss-ex-grid {{
    display: grid;
    grid-template-columns: 1.15fr 0.95fr;
    gap: 8px;
    margin-bottom: 6px;
}}
.ss-ex-grid small {{
    display: block;
    font-size: 0.72rem;
    color: var(--ss-mut);
}}
.ss-ex-grid b {{
    display: block;
    font-size: 1.02rem;
    color: var(--ss-ink);
    letter-spacing: -0.02em;
}}
.ss-ex-chk {{
    font-size: 0.76rem;
    font-weight: 750;
    color: var(--ss-gtext);
    padding-top: 5px;
    border-top: 1px solid var(--ss-line);
}}

/* 4 Colored Home Feature Tiles */
.st-key-home_tile_0, .st-key-home_tile_1, .st-key-home_tile_2, .st-key-home_tile_3 {{
    position: relative;
    border-radius: 18px !important;
    padding: 16px 14px 12px 14px !important;
    border: 1px solid var(--ss-line) !important;
    box-shadow: var(--ss-shadow);
    overflow: hidden;
    height: 100%;
}}
.st-key-home_tile_0::before, .st-key-home_tile_1::before, .st-key-home_tile_2::before, .st-key-home_tile_3::before {{
    content: "";
    position: absolute;
    left: 0;
    right: 0;
    top: 0;
    height: 4px;
}}
.st-key-home_tile_0 {{
    background: var(--ss-tile0-bg) !important;
}}
.st-key-home_tile_0::before {{
    background: linear-gradient(90deg, #16A34A, #4ADE80);
}}
.st-key-home_tile_1 {{
    background: var(--ss-tile1-bg) !important;
    border: 1.5px solid var(--ss-tile1-border) !important;
}}
.st-key-home_tile_1::before {{
    background: linear-gradient(90deg, #16A34A, #0EA5E9);
}}
.st-key-home_tile_2 {{
    background: var(--ss-tile2-bg) !important;
}}
.st-key-home_tile_2::before {{
    background: linear-gradient(90deg, #1E3A8A, #6366F1);
}}
.st-key-home_tile_3 {{
    background: var(--ss-tile3-bg) !important;
}}
.st-key-home_tile_3::before {{
    background: linear-gradient(90deg, #F59E0B, #FDE047);
}}

/* Tile header with gradient icon square */
.ss-ft-head {{
    display: flex;
    align-items: center;
    gap: 10px;
    margin-bottom: 10px;
}}
.ss-ft-ic {{
    width: 40px;
    height: 40px;
    border-radius: 12px;
    display: grid;
    place-items: center;
    flex: 0 0 40px;
    color: #FFFFFF;
    box-shadow: 0 4px 10px rgba(0, 0, 0, 0.12);
}}
.ss-ft-ic.c0 {{ background: linear-gradient(135deg, #16A34A, #15803D); }}
.ss-ft-ic.c1 {{ background: linear-gradient(135deg, #16A34A, #0EA5E9); }}
.ss-ft-ic.c2 {{ background: linear-gradient(135deg, #1E3A8A, #6366F1); }}
.ss-ft-ic.c3 {{ background: linear-gradient(135deg, #F59E0B, #D97706); }}
.ss-ft-title {{
    font-size: 0.98rem;
    font-weight: 800;
    color: var(--ss-ink);
    display: flex;
    align-items: center;
    gap: 6px;
    line-height: 1.2;
}}
.ss-ft-sub {{
    font-size: 0.77rem;
    color: var(--ss-mut);
    margin-top: 2px;
}}
.ss-ai-badge {{
    display: inline-flex;
    align-items: center;
    padding: 1px 6px;
    border-radius: 6px;
    font-size: 0.66rem;
    font-weight: 850;
    color: #FFFFFF;
    background: linear-gradient(90deg, #16A34A, #0EA5E9);
    letter-spacing: 0.03em;
}}

/* Tile preview panels (equal height on desktop, hidden on phone) */
.ss-pv {{
    background: var(--ss-pv-bg);
    border: 1px solid var(--ss-line);
    border-radius: 12px;
    padding: 9px 10px;
    min-height: 102px;
    margin-bottom: 10px;
    display: flex;
    flex-direction: column;
    justify-content: center;
    gap: 6px;
}}
.ss-pv-input {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    border: 1px solid var(--ss-line);
    border-radius: 8px;
    padding: 5px 8px;
    font-size: 0.75rem;
    color: var(--ss-mut);
    background: var(--ss-pv-chip-bg);
}}
.ss-pv-input b {{
    font-size: 0.92rem;
    color: var(--ss-ink);
}}
.ss-pv-chips {{
    display: flex;
    gap: 4px;
    flex-wrap: wrap;
}}
.ss-pv-chip {{
    font-size: 0.7rem;
    font-weight: 700;
    padding: 2px 6px;
    border-radius: 6px;
    border: 1px solid var(--ss-line);
    color: var(--ss-ink2);
    background: var(--ss-pv-chip-bg);
}}
.ss-pv-chip.on {{
    background: var(--ss-gl);
    border-color: var(--ss-green2);
    color: var(--ss-gtext);
}}
.ss-pv-user {{
    align-self: flex-end;
    background: var(--ss-gl);
    color: var(--ss-gtext);
    font-size: 0.72rem;
    font-weight: 700;
    padding: 4px 8px;
    border-radius: 10px 10px 3px 10px;
}}
.ss-pv-bot {{
    align-self: flex-start;
    background: var(--ss-pv-bubble);
    color: var(--ss-ink);
    font-size: 0.72rem;
    padding: 5px 8px;
    border-radius: 10px 10px 10px 3px;
    line-height: 1.3;
}}
.ss-pv-dots {{
    height: 12px;
    border-radius: 6px;
    background: var(--ss-pv-bubble);
    display: flex;
    align-items: center;
    gap: 4px;
    padding: 0 7px;
}}
.ss-pv-dots i {{
    width: 4px;
    height: 4px;
    border-radius: 50%;
    background: var(--ss-mut);
    display: inline-block;
}}
.ss-pv-res {{
    display: flex;
    align-items: center;
    gap: 10px;
}}
.ss-pv-res-txt small {{
    display: block;
    font-size: 0.7rem;
    color: var(--ss-mut);
}}
.ss-pv-res-txt b {{
    display: block;
    font-size: 1.02rem;
    color: var(--ss-ink);
    letter-spacing: -0.02em;
}}
.ss-pv-res-chk {{
    font-size: 0.69rem;
    font-weight: 750;
    color: var(--ss-gtext);
    margin-top: 2px;
    line-height: 1.25;
}}

/* Tile 4 clickable 2x2 mini demo chips */
.st-key-home_tile_3_pv {{
    background: var(--ss-pv-bg);
    border: 1px solid var(--ss-line);
    border-radius: 12px;
    padding: 6px;
    min-height: 102px;
    margin-bottom: 10px;
}}
.st-key-home_tile_3_pv [data-testid="stHorizontalBlock"] {{
    gap: 6px !important;
    margin-bottom: 4px !important;
}}
[class*="st-key-mini_demo_ok_"] .stButton > button {{
    background: var(--ss-pv-ok-bg) !important;
    border: 1px solid var(--ss-pv-ok-border) !important;
    color: var(--ss-ink) !important;
    min-height: 44px !important;
    padding: 4px 7px !important;
    border-radius: 9px !important;
    text-align: left !important;
    justify-content: flex-start !important;
    line-height: 1.2 !important;
}}
[class*="st-key-mini_demo_bad_"] .stButton > button {{
    background: var(--ss-pv-bad-bg) !important;
    border: 1px solid var(--ss-pv-bad-border) !important;
    color: var(--ss-ink) !important;
    min-height: 44px !important;
    padding: 4px 7px !important;
    border-radius: 9px !important;
    text-align: left !important;
    justify-content: flex-start !important;
    line-height: 1.2 !important;
}}
[class*="st-key-mini_demo_"] .stButton > button p {{
    font-size: 0.7rem !important;
    margin: 0 !important;
    text-align: left !important;
    color: var(--ss-mut) !important;
}}
[class*="st-key-mini_demo_"] .stButton > button p strong {{
    font-size: 0.74rem !important;
    color: var(--ss-ink) !important;
    font-weight: 800 !important;
}}
[class*="st-key-mini_demo_ok_"] .stButton > button p em {{
    font-style: normal !important;
    color: var(--ss-gtext) !important;
    font-weight: 700 !important;
}}
[class*="st-key-mini_demo_bad_"] .stButton > button p em {{
    font-style: normal !important;
    color: var(--ss-red) !important;
    font-weight: 700 !important;
}}

/* Tile bottom colored full-width buttons */
.st-key-tile_btn_0 .stButton > button {{
    background: #15803D !important;
    border-color: #15803D !important;
    color: #FFFFFF !important;
}}
.st-key-tile_btn_1 .stButton > button {{
    background: linear-gradient(90deg, #16A34A, #0EA5E9) !important;
    border: 0 !important;
    color: #FFFFFF !important;
}}
.st-key-tile_btn_2 .stButton > button {{
    background: #1E3A8A !important;
    border-color: #1E3A8A !important;
    color: #FFFFFF !important;
}}
.st-key-tile_btn_3 .stButton > button {{
    background: #B45309 !important;
    border-color: #B45309 !important;
    color: #FFFFFF !important;
}}

/* Phone compact 2x2 tiles (hide previews on <= 768px) */
@media (max-width: 768px) {{
    .ss-pv,
    .st-key-home_tile_3_pv {{
        display: none !important;
    }}
    .st-key-home_tiles_grid > [data-testid="stHorizontalBlock"] {{
        display: grid !important;
        grid-template-columns: 1fr 1fr !important;
        gap: 10px !important;
    }}
    .st-key-home_tiles_grid > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {{
        width: 100% !important;
        min-width: 0 !important;
    }}
    .st-key-home_tile_0, .st-key-home_tile_1, .st-key-home_tile_2, .st-key-home_tile_3 {{
        padding: 12px 10px 10px 10px !important;
        border-radius: 15px !important;
    }}
    .ss-ft-head {{
        flex-direction: column;
        align-items: flex-start;
        gap: 6px;
        margin-bottom: 8px;
    }}
    .ss-ft-title {{
        font-size: 0.9rem;
    }}
}}

/* Bottom 1-line strip on Home */
.ss-bstrip {{
    display: flex;
    align-items: center;
    justify-content: center;
    flex-wrap: wrap;
    gap: 10px 20px;
    padding: 10px 8px 2px 8px;
    margin-top: 8px;
    border-top: 1px solid var(--ss-line);
    font-size: 0.8rem;
    font-weight: 700;
    color: var(--ss-ink2);
}}
.ss-bstrip-item {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    white-space: nowrap;
}}

/* Demo dialog cards */
.ss-dlg-card {{
    background: var(--ss-card);
    border: 1px solid var(--ss-line);
    border-top: 3px solid var(--ss-green2);
    border-radius: 14px;
    padding: 12px 14px 10px 14px;
    margin-bottom: 6px;
}}
.ss-dlg-card.bad {{
    border-top-color: var(--ss-red);
}}
.ss-dlg-head {{
    display: flex;
    align-items: center;
    gap: 10px;
    margin-bottom: 8px;
}}
.ss-dlg-ic {{
    width: 32px;
    height: 32px;
    border-radius: 9px;
    background: var(--ss-gl);
    color: var(--ss-green);
    display: grid;
    place-items: center;
    flex: 0 0 32px;
}}
.ss-dlg-card.bad .ss-dlg-ic {{
    background: var(--ss-red-bg);
    color: var(--ss-red);
}}
.ss-dlg-title {{
    font-size: 0.96rem;
    font-weight: 800;
    color: var(--ss-ink);
    line-height: 1.2;
}}
.ss-dlg-sub {{
    font-size: 0.78rem;
    color: var(--ss-mut);
}}
.ss-dlg-save {{
    font-size: 1.05rem;
    font-weight: 850;
    color: var(--ss-green);
}}
.ss-dlg-card.bad .ss-dlg-save {{
    color: var(--ss-red);
}}
.ss-dlg-pb {{
    font-size: 0.8rem;
    color: var(--ss-mut);
    margin-top: 2px;
}}

/* Calculator layout polish: header+stepper row, 4-card system selector, You will get box */
.ss-calc-title {{
    font-size: 1.55rem;
    font-weight: 850;
    color: var(--ss-ink);
    margin: 0 0 2px 0;
    letter-spacing: -0.02em;
}}
.ss-calc-sub {{
    font-size: 0.9rem;
    color: var(--ss-mut);
    margin: 0;
}}
[class*="st-key-sys_card_"] .stButton > button {{
    background: var(--ss-card) !important;
    border: 1.5px solid var(--ss-line) !important;
    border-radius: 14px !important;
    padding: 11px 12px !important;
    min-height: 98px !important;
    height: auto !important;
    text-align: left !important;
    align-items: flex-start !important;
    justify-content: flex-start !important;
    color: var(--ss-ink) !important;
    font-weight: 500 !important;
    line-height: 1.38 !important;
}}
[class*="st-key-sys_card_on_"] .stButton > button {{
    background: var(--ss-gbg) !important;
    border: 2px solid var(--ss-green2) !important;
}}
[class*="st-key-sys_card_"] .stButton > button p {{
    text-align: left !important;
    margin: 0 !important;
    font-size: 0.79rem !important;
    color: var(--ss-mut) !important;
}}
[class*="st-key-sys_card_"] .stButton > button p strong {{
    font-size: 0.92rem !important;
    color: var(--ss-ink) !important;
    font-weight: 800 !important;
}}
[class*="st-key-sys_card_on_"] .stButton > button p em {{
    font-style: normal !important;
    color: var(--ss-green) !important;
    font-weight: 800 !important;
}}
.ss-ywg {{
    background: var(--ss-soft);
    border-radius: 12px;
    padding: 10px 12px;
    margin: 10px 0 12px 0;
}}
.ss-ywg-grid {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 6px 10px;
    margin-top: 6px;
}}
.ss-ywg-item {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-size: 0.8rem;
    font-weight: 700;
    color: var(--ss-ink);
}}

/* Assistant layout polish: centered navy-to-green welcome banner + starter cards */
.ss-chat-welcome {{
    display: flex;
    align-items: center;
    gap: 16px;
    background: linear-gradient(120deg, #0B2545 0%, #10325A 52%, #14532D 100%);
    color: #FFFFFF;
    border-radius: 18px;
    padding: 18px 22px;
    margin: 4px auto 14px auto;
    max-width: 820px;
    box-shadow: 0 10px 26px rgba(11, 37, 69, 0.18);
}}
.ss-chat-welcome-ic {{
    width: 48px;
    height: 48px;
    border-radius: 14px;
    background: rgba(255, 255, 255, 0.14);
    border: 1px solid rgba(255, 255, 255, 0.20);
    display: grid;
    place-items: center;
    flex: 0 0 48px;
}}
.ss-chat-welcome h2 {{
    margin: 0 0 4px 0;
    font-size: 1.38rem;
    font-weight: 850;
    color: #FFFFFF !important;
    line-height: 1.2;
}}
.ss-chat-welcome p {{
    margin: 0;
    font-size: 0.88rem;
    color: #CBD5E1;
    line-height: 1.45;
}}
[class*="st-key-starter_card_"] .stButton > button {{
    background: var(--ss-card) !important;
    border: 1px solid var(--ss-line) !important;
    border-left: 4px solid #16A34A !important;
    border-radius: 14px !important;
    padding: 12px 14px !important;
    min-height: 76px !important;
    height: auto !important;
    text-align: left !important;
    align-items: flex-start !important;
    justify-content: flex-start !important;
    color: var(--ss-ink) !important;
    font-weight: 500 !important;
    line-height: 1.38 !important;
    box-shadow: var(--ss-shadow);
}}
.st-key-starter_card_1 .stButton > button {{
    border-left-color: #6366F1 !important;
}}
.st-key-starter_card_2 .stButton > button {{
    border-left-color: #F59E0B !important;
}}
.st-key-starter_card_3 .stButton > button {{
    border-left-color: #0EA5E9 !important;
}}
[class*="st-key-starter_card_"] .stButton > button p {{
    text-align: left !important;
    margin: 0 !important;
    font-size: 0.82rem !important;
    color: var(--ss-mut) !important;
}}
[class*="st-key-starter_card_"] .stButton > button p strong {{
    font-size: 0.93rem !important;
    color: var(--ss-ink) !important;
    font-weight: 800 !important;
}}
.ss-composer-hint {{
    text-align: center;
    font-size: 0.8rem;
    color: var(--ss-mut);
    margin: 6px 0 0 0;
}}

/* Compact vertical rhythm on Home so Hero + 4 tiles + bottom strip fit at 1366x768 */
.st-key-home_hero_box {{
    padding: 16px 22px 18px 22px !important;
    margin-bottom: 10px !important;
}}
.st-key-home_hero_box [data-testid="stVerticalBlock"],
.st-key-home_tile_0 [data-testid="stVerticalBlock"], .st-key-home_tile_1 [data-testid="stVerticalBlock"], .st-key-home_tile_2 [data-testid="stVerticalBlock"], .st-key-home_tile_3 [data-testid="stVerticalBlock"] {{
    gap: 0.35rem !important;
}}
.ss-eyebrow-dark {{
    margin-bottom: 5px;
}}
.ss-h1-dark {{
    font-size: clamp(1.55rem, 2.25vw, 2.02rem) !important;
    margin-bottom: 5px !important;
}}
.ss-sub-dark {{
    font-size: 0.88rem !important;
    line-height: 1.42 !important;
    margin-bottom: 10px !important;
}}
.ss-hero-fine {{
    margin-top: 4px !important;
}}
.ss-housewrap {{
    padding-bottom: 4px !important;
}}
.ss-housecard svg {{
    max-height: 174px !important;
}}
.ss-excard {{
    margin-top: -62px !important;
    padding: 8px 12px 9px 12px !important;
}}
.st-key-home_tile_0, .st-key-home_tile_1, .st-key-home_tile_2, .st-key-home_tile_3 {{
    padding: 12px 12px 10px 12px !important;
}}
.ss-ft-head {{
    margin-bottom: 6px !important;
}}
.ss-pv {{
    min-height: 120px !important;
    padding: 9px 10px !important;
    margin-bottom: 8px !important;
    display: flex !important;
    flex-direction: column !important;
    justify-content: center !important;
}}
.st-key-home_tile_3_pv {{
    min-height: 120px !important;
    padding: 6px !important;
    margin-bottom: 8px !important;
    display: flex !important;
    flex-direction: column !important;
    justify-content: center !important;
}}
.ss-bstrip {{
    padding: 7px 8px 0 8px !important;
    margin-top: 4px !important;
}}

/* ===== Responsive Safety, Wide Screens, Role Picker Band, Photo Hero & Frosted Strip ===== */
html, body, .stApp {{
    overflow-x: hidden !important;
    max-width: 100vw !important;
}}

/* Prevent segmented control labels from clipping at any width */
[data-testid="stSegmentedControl"] [role="radiogroup"],
[data-testid="stButtonGroup"] {{
    flex-wrap: wrap !important;
    gap: 4px !important;
}}
[data-testid="stSegmentedControl"] button,
[data-testid="stButtonGroup"] button {{
    white-space: nowrap !important;
    min-height: 44px !important;
    min-width: 44px !important;
    padding-left: 12px !important;
    padding-right: 12px !important;
}}

/* Highlighted Role Picker Band on the LEFT on every page */
[class*="st-key-role_band_"] {{
    background: var(--ss-role-band) !important;
    border: 1px solid var(--ss-role-band-border) !important;
    border-radius: 16px !important;
    padding: 8px 14px !important;
    margin-bottom: 10px !important;
}}
[class*="st-key-role_band_"] [data-testid="stVerticalBlock"] {{
    gap: 0.3rem !important;
}}
.ss-role-title {{
    font-size: 0.94rem;
    font-weight: 800;
    color: var(--ss-ink);
    line-height: 1.25;
}}
.ss-role-sub {{
    font-size: 0.78rem;
    font-weight: 700;
    color: var(--ss-mut);
    margin-top: 1px;
    margin-bottom: 6px;
}}
[class*="st-key-role_opt_"] .stButton > button {{
    min-height: 52px !important;
    height: auto !important;
    padding: 7px 12px !important;
    border-radius: 12px !important;
    background: var(--ss-card) !important;
    border: 1.5px solid var(--ss-line) !important;
    text-align: left !important;
    justify-content: flex-start !important;
    line-height: 1.25 !important;
}}
[class*="st-key-role_opt_on_"] .stButton > button {{
    background: var(--ss-gbg) !important;
    border: 2px solid var(--ss-green2) !important;
    box-shadow: 0 2px 8px rgba(22, 163, 74, 0.14);
}}
[class*="st-key-role_opt_"] .stButton > button p {{
    margin: 0 !important;
    text-align: left !important;
    font-size: 0.74rem !important;
    color: var(--ss-mut) !important;
}}
[class*="st-key-role_opt_"] .stButton > button p strong {{
    font-size: 0.88rem !important;
    color: var(--ss-ink) !important;
    font-weight: 800 !important;
}}
[class*="st-key-role_opt_on_"] .stButton > button p strong {{
    color: var(--ss-gtext) !important;
}}
.ss-ctx-inline {{
    font-size: 0.82rem;
    color: var(--ss-ink2);
    line-height: 1.35;
    text-align: right;
}}
.ss-ctx-inline b {{
    color: var(--ss-ink);
}}
[class*="st-key-role_band_"] {{
    overflow: visible !important;
    height: auto !important;
}}
@media (max-width: 1099px) {{
    [class*="st-key-role_band_"] {{
        padding: 12px 14px !important;
    }}
    [class*="st-key-role_band_"] [data-testid="stColumn"] {{
        margin-bottom: 4px !important;
    }}
    [class*="st-key-role_band_"] > [data-testid="stHorizontalBlock"],
    [class*="st-key-role_band_"] > div > [data-testid="stHorizontalBlock"],
    [class*="st-key-role_band_"] > div > div > [data-testid="stHorizontalBlock"] {{
        flex-direction: column !important;
        gap: 8px !important;
    }}
    [class*="st-key-role_band_"] > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"],
    [class*="st-key-role_band_"] > div > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"],
    [class*="st-key-role_band_"] > div > div > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {{
        width: 100% !important;
        flex: 1 1 100% !important;
        min-width: 0 !important;
    }}
    [class*="st-key-role_cards_"] [data-testid="stHorizontalBlock"] {{
        display: grid !important;
        grid-template-columns: 1fr 1fr !important;
        gap: 8px !important;
        flex-direction: row !important;
    }}
    [class*="st-key-role_cards_"] [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {{
        min-width: 0 !important;
        width: 100% !important;
    }}
    .ss-ctx-inline {{
        text-align: left !important;
        margin-top: 2px;
    }}
}}

/* Hero Typography & 50px Buttons */
.ss-h1-dark {{
    font-size: clamp(1.75rem, 3.1vw, 2.85rem) !important;
    line-height: 1.06 !important;
    font-weight: 800 !important;
    letter-spacing: -0.03em !important;
    margin: 0 0 8px 0 !important;
    color: #FFFFFF !important;
}}
.ss-sub-dark {{
    font-size: 1.02rem !important;
    line-height: 1.5 !important;
    color: #CBD5E1 !important;
    margin: 0 0 14px 0 !important;
    max-width: 600px !important;
}}
.ss-sub-mob {{
    display: none;
}}
@media (max-width: 640px) {{
    .ss-h1-dark {{
        font-size: 1.75rem !important;
    }}
    .ss-sub-desk {{
        display: none !important;
    }}
    .ss-sub-mob {{
        display: block !important;
        font-size: 0.94rem !important;
    }}
}}
.st-key-hero_btn_start .stButton > button,
.st-key-hero_btn_chat .stButton > button,
.st-key-hero_btn_demo .stButton > button {{
    min-height: 50px !important;
    font-size: 0.94rem !important;
    font-weight: 800 !important;
    padding: 0 14px !important;
    white-space: nowrap !important;
}}

/* Hero Photo Card with Top-Left Frosted Pill & Bottom 3-Column Frosted Strip */
.ss-photo-card {{
    position: relative;
    width: 100%;
    aspect-ratio: 3 / 2;
    max-height: 246px;
    border-radius: 18px;
    overflow: hidden;
    box-shadow: 0 14px 32px rgba(0, 0, 0, 0.32);
    border: 1px solid rgba(255, 255, 255, 0.16);
    background: #0B2545;
}}
.ss-photo-card img {{
    width: 100%;
    height: 100%;
    object-fit: cover;
    display: block;
}}
.ss-ex-pill {{
    position: absolute;
    top: 12px;
    left: 12px;
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 5px 12px;
    border-radius: 999px;
    background: var(--ss-frost-bg);
    backdrop-filter: blur(12px);
    -webkit-backdrop-filter: blur(12px);
    border: 1px solid var(--ss-frost-border);
    color: var(--ss-ink);
    font-size: 0.76rem;
    font-weight: 800;
    box-shadow: 0 4px 12px rgba(0, 0, 0, 0.14);
}}
.ss-ex-strip {{
    position: absolute;
    left: 12px;
    right: 12px;
    bottom: 12px;
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    background: var(--ss-frost-bg);
    backdrop-filter: blur(12px);
    -webkit-backdrop-filter: blur(12px);
    border: 1px solid var(--ss-frost-border);
    border-radius: 14px;
    padding: 9px 10px;
    box-shadow: 0 8px 20px rgba(0, 0, 0, 0.20);
}}
.ss-ex-col {{
    padding: 0 8px;
    border-right: 1px solid var(--ss-line);
    min-width: 0;
}}
.ss-ex-col:first-child {{
    padding-left: 4px;
}}
.ss-ex-col:last-child {{
    border-right: 0;
    padding-right: 4px;
}}
.ss-ex-col small {{
    display: block;
    font-size: 0.7rem;
    color: var(--ss-mut);
    font-weight: 700;
}}
.ss-ex-col b {{
    display: block;
    font-size: 0.96rem;
    font-weight: 850;
    color: var(--ss-ink);
    letter-spacing: -0.02em;
    line-height: 1.25;
}}
.ss-ex-chk-ok {{
    color: var(--ss-green) !important;
    font-size: 0.86rem !important;
}}
.ss-ex-adv {{
    display: block;
    font-size: 0.7rem;
    font-weight: 800;
    color: var(--ss-amb);
    line-height: 1.2;
}}
@media (max-width: 640px) {{
    .ss-photo-card {{
        max-height: 240px;
    }}
    .ss-ex-strip {{
        grid-template-columns: 1fr 1fr;
    }}
    .ss-ex-col:nth-child(2) {{
        border-right: 0;
    }}
    .ss-ex-col.ss-ex-col-chk {{
        display: none !important;
    }}
}}

/* Feature tiles: remove inner white wrapper chrome around buttons & align heights */
[class*="st-key-tile_btn_"] {{
    background: transparent !important;
    border: 0 !important;
    padding: 0 !important;
    margin: 0 !important;
    box-shadow: none !important;
}}
.st-key-home_tiles_grid > [data-testid="stHorizontalBlock"] {{
    align-items: stretch !important;
}}
.st-key-home_tiles_grid > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] > div {{
    height: 100% !important;
}}

/* Responsive 700-1099px: stack 2-column Calculator & Results, 2x2 Home tiles, 2x2 System cards */
@media (max-width: 1099px) {{
    .st-key-calc_main_grid > [data-testid="stHorizontalBlock"],
    .st-key-calc_main_grid > div > [data-testid="stHorizontalBlock"],
    .st-key-calc_main_grid > div > div > [data-testid="stHorizontalBlock"],
    .st-key-res_mid_grid > [data-testid="stHorizontalBlock"],
    .st-key-res_mid_grid > div > [data-testid="stHorizontalBlock"],
    .st-key-res_mid_grid > div > div > [data-testid="stHorizontalBlock"] {{
        flex-direction: column !important;
        gap: 14px !important;
    }}
    .st-key-calc_main_grid > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"],
    .st-key-calc_main_grid > div > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"],
    .st-key-calc_main_grid > div > div > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"],
    .st-key-res_mid_grid > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"],
    .st-key-res_mid_grid > div > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"],
    .st-key-res_mid_grid > div > div > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {{
        width: 100% !important;
        flex: 1 1 100% !important;
        min-width: 0 !important;
    }}
    .st-key-sys_cards_grid [data-testid="stHorizontalBlock"] {{
        display: grid !important;
        grid-template-columns: 1fr 1fr !important;
        gap: 8px !important;
    }}
    .st-key-sys_cards_grid [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {{
        width: 100% !important;
        min-width: 0 !important;
    }}
    .st-key-home_tiles_grid [data-testid="stHorizontalBlock"] {{
        display: grid !important;
        grid-template-columns: 1fr 1fr !important;
        gap: 10px !important;
    }}
    .st-key-home_tiles_grid [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {{
        width: 100% !important;
        min-width: 0 !important;
    }}
    /* Hero stays 2-column down to 960px so 1093x614 fits cleanly */
}}
@media (max-width: 640px) {{
    .st-key-home_tiles_grid [data-testid="stHorizontalBlock"] {{
        grid-template-columns: 1fr !important;
    }}
}}

/* ===== Text Alignment, Wrap Rules & One Left Edge ===== */
h1, h2, h3, .ss-h1, .ss-h1-dark, .ss-calc-title, .ss-ft-title, .ss-role-title, .ss-chat-welcome h2 {{
    text-wrap: balance;
}}
p, .ss-sub, .ss-sub-dark, .ss-calc-sub, .ss-ft-sub, .ss-chat-welcome p {{
    text-wrap: pretty;
}}
[class*="st-key-role_opt_"] .stButton > button,
[class*="st-key-sys_card_"] .stButton > button,
[class*="st-key-starter_card_"] .stButton > button,
[class*="st-key-demo_card_"] .stButton > button {{
    justify-content: flex-start !important;
    align-items: flex-start !important;
    text-align: left !important;
}}
[class*="st-key-role_opt_"] .stButton > button > div,
[class*="st-key-sys_card_"] .stButton > button > div,
[class*="st-key-starter_card_"] .stButton > button > div,
[class*="st-key-demo_card_"] .stButton > button > div {{
    width: 100% !important;
    text-align: left !important;
    align-items: flex-start !important;
}}
.ss-sum-list li {{
    align-items: baseline !important;
}}

/* ===== >=44px Tap Targets & Home Above-the-Fold Fit at 1366x768 and 1093x614 ===== */
.stApp [data-testid="stMain"] button {{
    min-height: 44px !important;
    min-width: 44px !important;
}}
.stApp [data-testid="stNumberInput"] button {{
    min-height: 44px !important;
    min-width: 44px !important;
}}
.stApp [data-testid="stNumberInput"] input {{
    min-height: 44px !important;
}}
.stApp [data-testid="stTabs"] [role="tab"],
.stApp [data-testid="stChatInputSubmitButton"] {{
    min-height: 44px !important;
    min-width: 44px !important;
}}

/* Compact Home fit so Role bar + Hero + 4 Tiles + Bottom strip fit <= 768px at 1366x768 */
@media (min-width: 1100px) {{
    .block-container,
    [data-testid="stMainBlockContainer"] {{
        padding-top: 3.75rem !important;
        padding-bottom: 0.35rem !important;
    }}
    [data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"] {{
        gap: 0.35rem !important;
    }}
    [class*="st-key-role_band_"] {{
        padding: 5px 12px !important;
        margin-bottom: 4px !important;
    }}
    [class*="st-key-role_opt_"] .stButton > button {{
        min-height: 44px !important;
        padding: 4px 10px !important;
    }}
    .st-key-home_hero_box {{
        padding: 10px 18px 10px 18px !important;
        margin-bottom: 4px !important;
    }}
    .ss-eyebrow-dark {{
        margin-bottom: 3px !important;
        padding: 2px 9px !important;
        font-size: 0.72rem !important;
    }}
    .ss-h1-dark {{
        font-size: clamp(1.75rem, 2.45vw, 2.45rem) !important;
        line-height: 1.04 !important;
        margin-bottom: 5px !important;
    }}
    .ss-sub-dark {{
        font-size: 0.9rem !important;
        line-height: 1.38 !important;
        margin-bottom: 6px !important;
    }}
    .st-key-hero_btn_start .stButton > button,
    .st-key-hero_btn_chat .stButton > button,
    .st-key-hero_btn_demo .stButton > button {{
        min-height: 44px !important;
    }}
    .ss-hero-fine {{
        margin-top: 3px !important;
        font-size: 0.76rem !important;
    }}
    .ss-photo-card {{
        max-height: 196px !important;
    }}
    .st-key-home_tile_0, .st-key-home_tile_1, .st-key-home_tile_2, .st-key-home_tile_3 {{
        padding: 8px 11px 8px 11px !important;
    }}
    .ss-ft-head {{
        margin-bottom: 4px !important;
    }}
    .ss-pv,
    .st-key-home_tile_3_pv {{
        min-height: 86px !important;
        padding: 5px 8px !important;
        margin-bottom: 4px !important;
    }}
    .ss-pv-row {{
        padding: 4px 7px !important;
        margin-bottom: 4px !important;
    }}
    [class*="st-key-tile_btn_"] .stButton > button {{
        min-height: 44px !important;
    }}
    .ss-bstrip {{
        padding: 3px 8px 0 8px !important;
        margin-top: 2px !important;
        font-size: 0.76rem !important;
    }}
}}
@media (max-width: 959px) {{
    .st-key-home_hero_box > [data-testid="stHorizontalBlock"],
    .st-key-home_hero_box > div > [data-testid="stHorizontalBlock"],
    .st-key-home_hero_box > div > div > [data-testid="stHorizontalBlock"] {{
        flex-direction: column !important;
    }}
    .st-key-home_hero_box > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"],
    .st-key-home_hero_box > div > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"],
    .st-key-home_hero_box > div > div > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {{
        width: 100% !important;
        flex: 1 1 100% !important;
        min-width: 0 !important;
    }}
}}

/* ===== Icons, Calculator & Results Layout ===== */
{icon_css}

/* Role picker cards with left icon alignment */
[class*="st-key-role_opt_"] .stButton > button {{
    display: flex !important;
    flex-direction: row !important;
    align-items: center !important;
    gap: 10px !important;
    padding: 6px 12px !important;
}}
[class*="st-key-role_opt_"] .stButton > button > div {{
    flex: 1 1 auto !important;
    min-width: 0 !important;
}}

/* Hero buttons with left icons + AI pill badge on Chat button */
.st-key-hero_btn_start .stButton > button,
.st-key-hero_btn_chat .stButton > button,
.st-key-hero_btn_demo .stButton > button {{
    display: inline-flex !important;
    flex-direction: row !important;
    align-items: center !important;
    justify-content: center !important;
    gap: 8px !important;
}}
.st-key-hero_btn_chat .stButton > button::after {{
    content: "AI";
    display: inline-flex;
    align-items: center;
    justify-content: center;
    padding: 1px 6px;
    border-radius: 999px;
    background: #15803D;
    color: #FFFFFF;
    font-size: 0.68rem;
    font-weight: 800;
    letter-spacing: 0.04em;
    margin-left: 2px;
    flex: 0 0 auto;
}}

/* Calculator Navy-to-Green Header Card */
.ss-calc-hero {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    flex-wrap: wrap;
    background: linear-gradient(120deg, #0B2545 0%, #10325A 54%, #14532D 100%);
    color: #FFFFFF;
    border-radius: 18px;
    padding: 16px 22px;
    margin-bottom: 12px;
    box-shadow: 0 10px 26px rgba(11, 37, 69, 0.16);
}}
.ss-calc-pill {{
    display: inline-block;
    padding: 3px 10px;
    border-radius: 999px;
    background: rgba(74, 222, 128, 0.18);
    border: 1px solid rgba(74, 222, 128, 0.35);
    color: #86EFAC;
    font-size: 0.72rem;
    font-weight: 800;
    letter-spacing: 0.05em;
    text-transform: uppercase;
    margin-bottom: 5px;
}}
.ss-calc-hero h2 {{
    margin: 0 0 3px 0;
    font-size: clamp(1.3rem, 2.1vw, 1.65rem);
    font-weight: 850;
    color: #FFFFFF !important;
    line-height: 1.15;
}}
.ss-calc-hero p {{
    margin: 0;
    font-size: 0.88rem;
    color: #CBD5E1;
    line-height: 1.4;
}}
.ss-calc-hero-r {{
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
}}
.ss-calc-fchip {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 7px 12px;
    border-radius: 999px;
    background: rgba(255, 255, 255, 0.12);
    border: 1px solid rgba(255, 255, 255, 0.22);
    color: #FFFFFF;
    font-size: 0.8rem;
    font-weight: 700;
    white-space: nowrap;
}}

/* Calculator Highlighted 4-Step Interactive Tab Bar */
.st-key-calc_stepbar {{
    margin-bottom: 12px !important;
}}
[class*="st-key-cstep_"] .stButton > button {{
    min-height: 46px !important;
    border-radius: 14px !important;
    font-weight: 800 !important;
    font-size: 0.88rem !important;
    padding: 8px 12px !important;
    white-space: nowrap !important;
    transition: all 0.15s ease;
}}
[class*="st-key-cstep_on_"] .stButton > button {{
    background: var(--ss-navy) !important;
    border: 2px solid var(--ss-navy) !important;
    color: #FFFFFF !important;
    box-shadow: 0 4px 12px rgba(11, 37, 69, 0.22);
}}
[class*="st-key-cstep_done_"] .stButton > button {{
    background: var(--ss-gl) !important;
    border: 1.5px solid var(--ss-gborder) !important;
    color: var(--ss-gtext) !important;
}}
[class*="st-key-cstep_next_"] .stButton > button {{
    background: var(--ss-soft) !important;
    border: 1.5px solid var(--ss-line) !important;
    color: var(--ss-mut) !important;
}}
@media (max-width: 768px) {{
    .st-key-calc_stepbar [data-testid="stHorizontalBlock"] {{
        display: grid !important;
        grid-template-columns: 1fr 1fr !important;
        gap: 6px !important;
    }}
    .st-key-calc_stepbar [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {{
        width: 100% !important;
        min-width: 0 !important;
    }}
    [class*="st-key-cstep_"] .stButton > button {{
        font-size: 0.8rem !important;
        padding: 6px 8px !important;
    }}
}}

/* Calculator Step Subheading & Fact Boxes */
.ss-step-sub {{
    font-size: 0.85rem;
    color: var(--ss-mut);
    margin: -4px 0 12px 0;
    line-height: 1.4;
}}
.ss-fact-box {{
    display: flex;
    align-items: flex-start;
    gap: 10px;
    background: var(--ss-soft);
    border: 1px solid var(--ss-line);
    border-radius: 13px;
    padding: 10px 12px;
    margin: 8px 0;
}}
.ss-fact-ic {{
    width: 30px;
    height: 30px;
    border-radius: 9px;
    background: var(--ss-gl);
    color: var(--ss-green);
    display: grid;
    place-items: center;
    flex: 0 0 30px;
}}
.ss-fact-box b {{
    display: block;
    font-size: 0.88rem;
    color: var(--ss-ink);
    line-height: 1.25;
}}
.ss-fact-box small {{
    display: block;
    font-size: 0.78rem;
    color: var(--ss-mut);
    margin-top: 2px;
    line-height: 1.35;
}}

/* Calculator Choice Tiles (icon + bold title + desc, green border when active) */
[class*="st-key-ctile_"] .stButton > button {{
    display: flex !important;
    flex-direction: row !important;
    align-items: flex-start !important;
    justify-content: flex-start !important;
    gap: 10px !important;
    background: var(--ss-card) !important;
    border: 1.5px solid var(--ss-line) !important;
    border-radius: 14px !important;
    padding: 11px 12px !important;
    min-height: 72px !important;
    height: auto !important;
    text-align: left !important;
    color: var(--ss-ink) !important;
    line-height: 1.35 !important;
    transition: border-color 0.14s ease, background-color 0.14s ease;
}}
[class*="st-key-ctile_"] .stButton > button::before {{
    margin-top: 2px;
}}
[class*="st-key-ctile_"] .stButton > button:hover {{
    border-color: var(--ss-green2) !important;
}}
[class*="st-key-ctile_on_"] .stButton > button {{
    background: var(--ss-gbg) !important;
    border: 2px solid var(--ss-green2) !important;
    box-shadow: 0 3px 10px rgba(22, 163, 74, 0.12);
}}
[class*="st-key-ctile_"] .stButton > button > div {{
    flex: 1 1 auto !important;
    min-width: 0 !important;
    text-align: left !important;
}}
[class*="st-key-ctile_"] .stButton > button p {{
    margin: 0 !important;
    text-align: left !important;
    font-size: 0.78rem !important;
    color: var(--ss-mut) !important;
    white-space: normal !important;
}}
[class*="st-key-ctile_"] .stButton > button p strong {{
    font-size: 0.9rem !important;
    color: var(--ss-ink) !important;
    font-weight: 800 !important;
}}
[class*="st-key-ctile_on_"] .stButton > button p strong {{
    color: var(--ss-gtext) !important;
}}
@media (max-width: 768px) {{
    [class*="st-key-bw_grid_"] [data-testid="stHorizontalBlock"],
    .st-key-sys_cards_grid [data-testid="stHorizontalBlock"],
    .st-key-exp_cards_grid [data-testid="stHorizontalBlock"] {{
        display: grid !important;
        grid-template-columns: 1fr 1fr !important;
        gap: 8px !important;
    }}
    [class*="st-key-bw_grid_"] [data-testid="stHorizontalBlock"] > [data-testid="stColumn"],
    .st-key-sys_cards_grid [data-testid="stHorizontalBlock"] > [data-testid="stColumn"],
    .st-key-exp_cards_grid [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {{
        width: 100% !important;
        min-width: 0 !important;
    }}
    .st-key-bat_cards_grid [data-testid="stHorizontalBlock"] {{
        display: grid !important;
        grid-template-columns: 1fr !important;
        gap: 8px !important;
    }}
    .st-key-bat_cards_grid [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {{
        width: 100% !important;
        min-width: 0 !important;
    }}
}}

/* Calculator Right-Column Summary Card with 2-Col Mini Tiles */
.ss-sumc-v6 {{
    border-top: 4px solid var(--ss-green2) !important;
    padding: 15px 16px !important;
}}
.ss-sumc-hdr {{
    display: flex;
    align-items: center;
    gap: 10px;
    margin-bottom: 12px;
}}
.ss-sumc-ic {{
    width: 32px;
    height: 32px;
    border-radius: 10px;
    background: var(--ss-gl);
    color: var(--ss-green);
    display: grid;
    place-items: center;
    flex: 0 0 32px;
}}
.ss-sumc-title {{
    font-size: 1rem;
    font-weight: 850;
    color: var(--ss-ink);
}}
.ss-mini-grid {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 8px;
    margin-bottom: 6px;
}}
.ss-mini-tile {{
    background: var(--ss-soft);
    border: 1px solid var(--ss-line);
    border-radius: 11px;
    padding: 8px 10px;
    min-width: 0;
}}
.ss-mini-tile span {{
    display: block;
    font-size: 0.7rem;
    font-weight: 750;
    color: var(--ss-mut);
    text-transform: uppercase;
    letter-spacing: 0.04em;
}}
.ss-mini-tile b {{
    display: block;
    font-size: 0.88rem;
    font-weight: 800;
    color: var(--ss-ink);
    margin-top: 2px;
    line-height: 1.25;
}}

/* Results Green Header Banner Card */
.st-key-res_banner_row {{
    background: var(--ss-gbg) !important;
    border: 1.5px solid var(--ss-gborder) !important;
    border-radius: 18px !important;
    padding: 14px 18px !important;
    margin-bottom: 12px !important;
    box-shadow: var(--ss-shadow);
}}
.ss-res-hdr-l {{
    display: flex;
    flex-direction: column;
    gap: 6px;
}}
.ss-chk-pill {{
    display: inline-flex;
    align-items: center;
    gap: 6px;
    align-self: flex-start;
    padding: 4px 11px;
    border-radius: 999px;
    background: var(--ss-gl);
    border: 1px solid var(--ss-gborder);
    color: var(--ss-gtext);
    font-size: 0.78rem;
    font-weight: 800;
}}
.ss-chk-pill.bad {{
    background: var(--ss-red-bg);
    border-color: var(--ss-red-border);
    color: var(--ss-red);
}}
.ss-res-title {{
    font-size: clamp(1.22rem, 1.9vw, 1.52rem);
    font-weight: 850;
    color: var(--ss-ink);
    line-height: 1.2;
    letter-spacing: -0.015em;
}}
.ss-ichips {{
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
    margin-top: 2px;
}}
.ss-ichip {{
    display: inline-block;
    padding: 3px 9px;
    border-radius: 999px;
    background: var(--ss-card);
    border: 1px solid var(--ss-line);
    color: var(--ss-ink2);
    font-size: 0.76rem;
    font-weight: 700;
}}

/* Results 4 Coloured KPI Tiles */
.ss-kpis-v6 {{
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 12px;
    margin-bottom: 14px;
}}
.ss-kpis-v6 .ss-kpi {{
    display: flex;
    align-items: flex-start;
    gap: 12px;
    padding: 14px 15px;
    border-radius: 16px;
}}
.ss-kpi-ic {{
    width: 38px;
    height: 38px;
    border-radius: 11px;
    display: grid;
    place-items: center;
    flex: 0 0 38px;
}}
.ss-kpi-body {{
    min-width: 0;
    flex: 1 1 auto;
}}
.ss-kpi-lbl {{
    display: block;
    font-size: 0.72rem;
    font-weight: 800;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    color: var(--ss-mut);
}}
.ss-kpis-v6 .ss-kpi b {{
    display: block;
    font-size: clamp(1.18rem, 1.6vw, 1.48rem);
    font-weight: 850;
    line-height: 1.18;
    margin: 3px 0 2px 0;
    color: var(--ss-ink);
}}
.ss-kpis-v6 .ss-kpi small {{
    display: block;
    font-size: 0.76rem;
    color: var(--ss-mut);
    line-height: 1.3;
}}
.kpi-indigo {{
    background: {"#171F3A" if dark else "#EEF2FF"} !important;
    border: 1.5px solid {"#3730A3" if dark else "#C7D2FE"} !important;
}}
.kpi-indigo .ss-kpi-ic {{
    background: linear-gradient(135deg, #4F46E5, #6366F1);
    color: #FFFFFF;
}}
.kpi-navy {{
    background: linear-gradient(135deg, #0B2545 0%, #13315C 100%) !important;
    border: 1.5px solid #1E3A6E !important;
}}
.kpi-navy .ss-kpi-ic {{
    background: rgba(74, 222, 128, 0.16);
    color: #4ADE80;
}}
.kpi-navy .ss-kpi-lbl {{
    color: #CBD5E1 !important;
}}
.kpi-navy .ss-kpi-green {{
    color: #4ADE80 !important;
}}
.kpi-navy small {{
    color: #94A3B8 !important;
}}
.kpi-amber {{
    background: {"#2A1F0B" if dark else "#FFFBEB"} !important;
    border: 1.5px solid {"#92400E" if dark else "#FDE68A"} !important;
}}
.kpi-amber .ss-kpi-ic {{
    background: linear-gradient(135deg, #D97706, #F59E0B);
    color: #FFFFFF;
}}
.kpi-green-card {{
    background: {"#0F2A1A" if dark else "#F0FDF4"} !important;
    border: 1.5px solid {"#14532D" if dark else "#BBF7D0"} !important;
}}
.kpi-green-card .ss-kpi-ic {{
    background: linear-gradient(135deg, #15803D, #22C55E);
    color: #FFFFFF;
}}
@media (max-width: 1099px) {{
    .ss-kpis-v6 {{
        grid-template-columns: 1fr 1fr;
        gap: 10px;
    }}
}}
@media (max-width: 768px) {{
    .ss-kpis-v6 {{
        grid-template-columns: 1fr 1fr;
        gap: 8px;
    }}
    .kpi-navy {{
        grid-column: 1 / -1;
        order: -1;
    }}
    .kpi-amber {{
        order: 1;
    }}
    .kpi-indigo {{
        order: 2;
    }}
    .kpi-green-card {{
        grid-column: 1 / -1;
        order: 3;
    }}
    .ss-kpis-v6 .ss-kpi {{
        padding: 11px 12px;
        gap: 9px;
    }}
    .ss-kpi-ic {{
        width: 32px;
        height: 32px;
        flex: 0 0 32px;
    }}
}}

/* Results 6 Highlighted Green-Filled Section Tabs */
.st-key-res_v6_tabs [data-testid="stTabs"] [data-baseweb="tab-list"] {{
    gap: 8px !important;
    background: var(--ss-card) !important;
    border: 1px solid var(--ss-line) !important;
    border-radius: 14px !important;
    padding: 6px !important;
    margin-bottom: 12px !important;
    overflow-x: auto !important;
    flex-wrap: nowrap !important;
    scrollbar-width: none;
}}
.st-key-res_v6_tabs [data-testid="stTabs"] [data-baseweb="tab-list"]::-webkit-scrollbar {{
    display: none;
}}
.st-key-res_v6_tabs [data-testid="stTabs"] [data-baseweb="tab-highlight"],
.st-key-res_v6_tabs [data-testid="stTabs"] [data-baseweb="tab-border"] {{
    display: none !important;
}}
.st-key-res_v6_tabs [data-testid="stTabs"] [role="tab"] {{
    min-height: 44px !important;
    padding: 8px 16px !important;
    border-radius: 10px !important;
    background: transparent !important;
    border: 1px solid transparent !important;
    color: var(--ss-ink2) !important;
    font-weight: 750 !important;
    font-size: 0.88rem !important;
    white-space: nowrap !important;
    flex: 0 0 auto !important;
}}
.st-key-res_v6_tabs [data-testid="stTabs"] [role="tab"]:hover {{
    background: var(--ss-soft) !important;
    color: var(--ss-ink) !important;
}}
.st-key-res_v6_tabs [data-testid="stTabs"] [role="tab"][aria-selected="true"] {{
    background: var(--ss-green-btn) !important;
    border-color: var(--ss-green-btn) !important;
    color: #FFFFFF !important;
    box-shadow: 0 3px 10px rgba(21, 128, 61, 0.22);
}}
.st-key-res_v6_tabs [data-testid="stTabs"] [role="tab"][aria-selected="true"] p {{
    color: #FFFFFF !important;
    font-weight: 800 !important;
}}

/* Results 4 Coloured-Stripe Equipment Tiles */
.ss-tiles-v6 {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 12px;
    margin-bottom: 12px;
}}
@media (max-width: 560px) {{
    .ss-tiles-v6 {{
        grid-template-columns: 1fr;
    }}
}}
.ss-tile-v6 {{
    background: var(--ss-card);
    border: 1px solid var(--ss-line);
    border-top: 4px solid var(--ss-green2);
    border-radius: 15px;
    padding: 13px 15px;
    box-shadow: var(--ss-shadow);
}}
.ss-tile-v6.t-green {{ border-top-color: #16A34A; }}
.ss-tile-v6.t-blue {{ border-top-color: #0EA5E9; }}
.ss-tile-v6.t-amber {{ border-top-color: #F59E0B; }}
.ss-tile-v6.t-indigo {{ border-top-color: #6366F1; }}
.ss-tv6-hdr {{
    display: flex;
    align-items: center;
    gap: 10px;
    margin-bottom: 8px;
}}
.ss-tv6-ic {{
    width: 34px;
    height: 34px;
    border-radius: 10px;
    display: grid;
    place-items: center;
    color: #FFFFFF;
    flex: 0 0 34px;
}}
.ss-tv6-ic.ic-green {{ background: linear-gradient(135deg, #16A34A, #22C55E); }}
.ss-tv6-ic.ic-blue {{ background: linear-gradient(135deg, #0284C7, #38BDF8); }}
.ss-tv6-ic.ic-amber {{ background: linear-gradient(135deg, #D97706, #FBBF24); }}
.ss-tv6-ic.ic-indigo {{ background: linear-gradient(135deg, #4F46E5, #818CF8); }}
.ss-tv6-lbl {{
    font-size: 0.75rem;
    font-weight: 800;
    color: var(--ss-mut);
    text-transform: uppercase;
    letter-spacing: 0.05em;
}}
.ss-tv6-val {{
    font-size: 1.15rem;
    font-weight: 850;
    color: var(--ss-ink);
    line-height: 1.2;
}}
.ss-tv6-sub {{
    font-size: 0.82rem;
    color: var(--ss-ink2);
    margin: 4px 0 8px 0;
    line-height: 1.35;
}}
.ss-tv6-fact {{
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: 8px;
    padding-top: 7px;
    border-top: 1px dashed var(--ss-line);
    font-size: 0.77rem;
    color: var(--ss-mut);
}}
.ss-tv6-fact b {{
    color: var(--ss-ink);
    font-weight: 750;
    text-align: right;
}}

/* Results "Try a Change" Vertical Tiles with Icons */
[class*="st-key-trytile_"] .stButton > button {{
    display: flex !important;
    flex-direction: row !important;
    align-items: center !important;
    justify-content: flex-start !important;
    gap: 11px !important;
    background: var(--ss-card) !important;
    border: 1.5px solid var(--ss-line) !important;
    border-radius: 13px !important;
    padding: 10px 13px !important;
    min-height: 58px !important;
    height: auto !important;
    text-align: left !important;
    color: var(--ss-ink) !important;
    line-height: 1.3 !important;
    margin-bottom: 4px !important;
}}
[class*="st-key-trytile_"] .stButton > button:hover {{
    border-color: var(--ss-green2) !important;
    background: var(--ss-gbg) !important;
}}
[class*="st-key-trytile_"] .stButton > button > div {{
    flex: 1 1 auto !important;
    min-width: 0 !important;
    text-align: left !important;
}}
[class*="st-key-trytile_"] .stButton > button p {{
    margin: 0 !important;
    text-align: left !important;
    font-size: 0.78rem !important;
    color: var(--ss-mut) !important;
}}
[class*="st-key-trytile_"] .stButton > button p strong {{
    font-size: 0.9rem !important;
    color: var(--ss-ink) !important;
    font-weight: 800 !important;
}}

/* Results Quote Header */
.ss-qhdr {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
    padding: 14px 18px;
    background: var(--ss-soft);
    border: 1px solid var(--ss-line);
    border-radius: 14px;
    margin-bottom: 12px;
}}
.ss-qtot {{
    font-size: 1.4rem;
    font-weight: 850;
    color: var(--ss-green);
    letter-spacing: -0.02em;
}}

/* Safety Check Card Header with Summary Pill */
.ss-chk-hdr {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    flex-wrap: wrap;
    margin-bottom: 8px;
}}

/* ===== Visual Details (Tabs, Header Row, KPI Icon Centering, Mini-Tile Tag, Role Left-Align) ===== */
.ss-res-hdr-l {{
    flex-direction: row !important;
    align-items: center !important;
    gap: 14px !important;
}}
.ss-kpis-v6 .ss-kpi-ic {{
    display: grid !important;
    place-items: center !important;
    padding: 0 !important;
}}
.ss-mini-tile .ss-tag {{
    display: inline-block !important;
    width: auto !important;
    margin-left: 6px !important;
    padding: 1px 6px !important;
    font-size: 0.64rem !important;
    vertical-align: middle !important;
}}
[class*="st-key-role_opt_"] .stButton > button [data-testid="stMarkdownContainer"],
[class*="st-key-role_opt_"] .stButton > button p {{
    text-align: left !important;
    width: 100% !important;
}}
.st-key-res_v6_tabs [role="tablist"] {{
    gap: 8px !important;
    background: var(--ss-card) !important;
    border: 1px solid var(--ss-line) !important;
    border-radius: 14px !important;
    padding: 6px !important;
    margin-bottom: 12px !important;
    overflow-x: auto !important;
    flex-wrap: nowrap !important;
    scrollbar-width: none;
}}
.st-key-res_v6_tabs [role="tablist"]::-webkit-scrollbar {{
    display: none;
}}
.st-key-res_v6_tabs [data-baseweb="tab-highlight"],
.st-key-res_v6_tabs [data-baseweb="tab-border"] {{
    display: none !important;
}}
.st-key-res_v6_tabs [role="tab"] {{
    min-height: 44px !important;
    padding: 8px 16px !important;
    border-radius: 10px !important;
    background: transparent !important;
    border: 1px solid transparent !important;
    color: var(--ss-ink2) !important;
    font-weight: 750 !important;
    font-size: 0.88rem !important;
    white-space: nowrap !important;
    flex: 0 0 auto !important;
}}
.st-key-res_v6_tabs [role="tab"]:hover {{
    background: var(--ss-soft) !important;
    color: var(--ss-ink) !important;
}}
.st-key-res_v6_tabs [role="tab"][aria-selected="true"] {{
    background: var(--ss-green-btn) !important;
    border-color: var(--ss-green-btn) !important;
    color: #FFFFFF !important;
    box-shadow: 0 3px 10px rgba(21, 128, 61, 0.22);
}}
.st-key-res_v6_tabs [role="tab"][aria-selected="true"] *,
.st-key-res_v6_tabs [role="tab"][aria-selected="true"] p {{
    color: #FFFFFF !important;
    font-weight: 800 !important;
}}

/* Force solid green pill fill on active Results section tab (high specificity for BaseWeb tabs) */
.stApp .st-key-res_v6_tabs [data-testid="stTabs"] [data-baseweb="tab"],
.stApp .st-key-res_v6_tabs [role="tablist"] [role="tab"] {{
    min-height: 44px !important;
    padding: 8px 16px !important;
    border-radius: 10px !important;
    background: transparent !important;
    background-color: transparent !important;
    border: 1px solid transparent !important;
    color: var(--ss-ink2) !important;
}}
.stApp .st-key-res_v6_tabs [data-testid="stTabs"] [data-baseweb="tab"][aria-selected="true"],
.stApp .st-key-res_v6_tabs [role="tablist"] [role="tab"][aria-selected="true"] {{
    background: #15803D !important;
    background-color: #15803D !important;
    border-color: #15803D !important;
    color: #FFFFFF !important;
    box-shadow: 0 3px 10px rgba(21, 128, 61, 0.24) !important;
}}
.stApp .st-key-res_v6_tabs [data-testid="stTabs"] [data-baseweb="tab"][aria-selected="true"] *,
.stApp .st-key-res_v6_tabs [role="tablist"] [role="tab"][aria-selected="true"] * {{
    color: #FFFFFF !important;
    font-weight: 800 !important;
}}
.stApp .st-key-res_v6_tabs [data-testid="stTabs"] [data-baseweb="tab-highlight"] {{
    display: none !important;
    height: 0 !important;
    background: transparent !important;
}}

/* ===== Layout Details: Alignment, 780px Banner Wrap, Role Band, Fact Boxes, Hero Spacing ===== */

/* Prevent Edit Inputs button clipping at 641..960px by wrapping banner into 2 clean rows */
@media (max-width: 960px) and (min-width: 641px) {{
    .st-key-res_banner_row > [data-testid="stHorizontalBlock"],
    .st-key-res_banner_row > div > [data-testid="stHorizontalBlock"],
    .st-key-res_banner_row > div > div > [data-testid="stHorizontalBlock"] {{
        flex-wrap: wrap !important;
        gap: 10px !important;
    }}
    .st-key-res_banner_row [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:first-child {{
        flex: 1 1 100% !important;
        width: 100% !important;
        min-width: 100% !important;
    }}
    .st-key-res_banner_row [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:nth-child(n+2) {{
        flex: 1 1 0 !important;
        min-width: 128px !important;
        margin-top: 6px !important;
    }}
}}

/* Flush-left multi-line text inside Role Picker and Assistant Starter Cards */
[class*="st-key-role_opt_"] .stButton > button,
[class*="st-key-starter_card_"] .stButton > button {{
    display: flex !important;
    flex-direction: row !important;
    justify-content: flex-start !important;
    text-align: left !important;
}}
[class*="st-key-role_opt_"] .stButton > button {{
    align-items: center !important;
}}
[class*="st-key-starter_card_"] .stButton > button {{
    align-items: flex-start !important;
}}
[class*="st-key-role_opt_"] .stButton > button > div,
[class*="st-key-role_opt_"] .stButton > button > span,
[class*="st-key-role_opt_"] .stButton > button [data-testid="stMarkdownContainer"],
[class*="st-key-starter_card_"] .stButton > button > div,
[class*="st-key-starter_card_"] .stButton > button > span,
[class*="st-key-starter_card_"] .stButton > button [data-testid="stMarkdownContainer"] {{
    flex: 1 1 auto !important;
    width: 100% !important;
    display: block !important;
    text-align: left !important;
    margin-left: 0 !important;
    margin-right: 0 !important;
}}
[class*="st-key-role_opt_"] .stButton > button p,
[class*="st-key-starter_card_"] .stButton > button p {{
    width: 100% !important;
    text-align: left !important;
    margin: 0 !important;
}}

/* Keep Active Design context cleanly inside the green Role Picker band */
[class*="st-key-role_band_"] {{
    display: flex !important;
    flex-direction: column !important;
    height: auto !important;
    min-height: 0 !important;
    padding: 6px 14px 7px 14px !important;
}}
[class*="st-key-role_band_"] [data-testid="stElementContainer"],
[class*="st-key-role_band_"] [data-testid="stMarkdown"],
[class*="st-key-role_band_"] [data-testid="stMarkdownContainer"] {{
    margin-bottom: 0 !important;
}}
[class*="st-key-role_band_"] [data-testid="stHorizontalBlock"] {{
    align-items: center !important;
}}
[class*="st-key-role_band_"] [data-testid="stColumn"] {{
    height: auto !important;
    min-height: 0 !important;
}}
.ss-ctx-inline {{
    margin: 0 !important;
    padding: 0 !important;
}}
.ss-ctx-subrow {{
    border-top: 1px solid var(--ss-role-band-border);
    padding-top: 5px !important;
    margin: 0 !important;
    text-align: right;
}}

/* Hero fine-print bottom breathing room while preserving 1366x768 fit */
@media (min-width: 1100px) {{
    .st-key-home_hero_box {{
        padding: 10px 18px 14px 18px !important;
    }}
    .ss-hero-fine {{
        margin-top: 5px !important;
        padding-bottom: 2px !important;
    }}
}}

/* Equal-height helper fact boxes in Calculator Step 2 */
.ss-fact-box {{
    min-height: 78px;
    height: 100%;
    box-sizing: border-box;
    align-items: center;
}}

/* ===== Tile/Hero Alignment, Top-Right Tick, Label Weight, Equal Home Tiles, 1093px Hero Buttons, Phone Budget Cost ===== */

/* Flush-left Calculator choice tiles (icon + 10px + text block) */
[class*="st-key-ctile_"] .stButton > button {{
    position: relative !important;
    display: flex !important;
    flex-direction: row !important;
    justify-content: flex-start !important;
    align-items: flex-start !important;
    gap: 10px !important;
    text-align: left !important;
    padding-right: 26px !important;
}}
[class*="st-key-ctile_"] .stButton > button > div,
[class*="st-key-ctile_"] .stButton > button > span,
[class*="st-key-ctile_"] .stButton > button [data-testid="stMarkdownContainer"] {{
    flex: 1 1 auto !important;
    width: 100% !important;
    display: block !important;
    text-align: left !important;
    margin-left: 0 !important;
    margin-right: 0 !important;
}}
[class*="st-key-ctile_"] .stButton > button p {{
    width: 100% !important;
    text-align: left !important;
    margin: 0 !important;
}}

/* Tick in top-right corner of active Role cards and active Calculator choice tiles */
[class*="st-key-role_opt_"] .stButton > button {{
    position: relative !important;
    padding-right: 26px !important;
}}
[class*="st-key-role_opt_on_"] .stButton > button::after,
[class*="st-key-ctile_on_"] .stButton > button::after {{
    content: "✓";
    position: absolute;
    top: 7px;
    right: 10px;
    font-size: 0.86rem;
    font-weight: 800;
    color: var(--ss-green);
    line-height: 1;
    pointer-events: none;
}}

/* Hero buttons — icon + 8px + text tightly grouped with zero odd gap, no wrapping */
.st-key-hero_btn_start .stButton > button,
.st-key-hero_btn_chat .stButton > button,
.st-key-hero_btn_demo .stButton > button {{
    display: flex !important;
    flex-direction: row !important;
    align-items: center !important;
    justify-content: center !important;
    gap: 8px !important;
    white-space: nowrap !important;
    padding-left: 14px !important;
    padding-right: 14px !important;
}}
.st-key-hero_btn_start .stButton > button > div,
.st-key-hero_btn_start .stButton > button > span,
.st-key-hero_btn_start .stButton > button [data-testid="stMarkdownContainer"],
.st-key-hero_btn_chat .stButton > button > div,
.st-key-hero_btn_chat .stButton > button > span,
.st-key-hero_btn_chat .stButton > button [data-testid="stMarkdownContainer"],
.st-key-hero_btn_demo .stButton > button > div,
.st-key-hero_btn_demo .stButton > button > span,
.st-key-hero_btn_demo .stButton > button [data-testid="stMarkdownContainer"] {{
    width: auto !important;
    flex: 0 1 auto !important;
    display: inline-block !important;
    text-align: left !important;
    margin: 0 !important;
}}
.st-key-hero_btn_start .stButton > button p,
.st-key-hero_btn_chat .stButton > button p,
.st-key-hero_btn_demo .stButton > button p {{
    white-space: nowrap !important;
    margin: 0 !important;
    text-align: left !important;
}}

/* Font-weight 700 on all primary/secondary buttons and tile titles */
.stApp [data-testid="stMain"] .stButton > button,
.stApp [data-testid="stMain"] .stButton > button p,
.stApp [data-testid="stMain"] .stDownloadButton > button,
.stApp [data-testid="stMain"] .stDownloadButton > button p,
.stApp [data-testid="stMain"] [data-testid="stPopover"] > button,
.stApp [data-testid="stMain"] [data-testid="stPopover"] > button p {{
    font-weight: 700 !important;
}}
[class*="st-key-role_opt_"] .stButton > button p,
[class*="st-key-ctile_"] .stButton > button p,
[class*="st-key-starter_card_"] .stButton > button p,
[class*="st-key-mini_demo_"] .stButton > button p,
[class*="st-key-step_tab_"] .stButton > button p {{
    font-weight: 500 !important;
}}
[class*="st-key-role_opt_"] .stButton > button p strong,
[class*="st-key-ctile_"] .stButton > button p strong,
[class*="st-key-starter_card_"] .stButton > button p strong,
[class*="st-key-mini_demo_"] .stButton > button p strong,
[class*="st-key-step_tab_"] .stButton > button p strong {{
    font-weight: 700 !important;
}}

/* Equal-height Home tiles with coloured buttons pinned cleanly on one horizontal line */
.st-key-home_tiles_grid > [data-testid="stHorizontalBlock"],
.st-key-home_tiles_grid > div > [data-testid="stHorizontalBlock"],
.st-key-home_tiles_grid > div > div > [data-testid="stHorizontalBlock"] {{
    align-items: stretch !important;
}}
.st-key-home_tiles_grid [data-testid="stColumn"] {{
    display: flex !important;
    flex-direction: column !important;
}}
.st-key-home_tiles_grid [data-testid="stColumn"] > [data-testid="stVerticalBlock"],
.st-key-home_tiles_grid [data-testid="stColumn"] > div,
.st-key-home_tiles_grid [data-testid="stColumn"] > div > [data-testid="stVerticalBlock"] {{
    display: flex !important;
    flex-direction: column !important;
    flex: 1 1 auto !important;
    height: 100% !important;
}}
.st-key-home_tile_0,
.st-key-home_tile_1,
.st-key-home_tile_2,
.st-key-home_tile_3 {{
    display: flex !important;
    flex-direction: column !important;
    flex: 1 1 auto !important;
    height: 100% !important;
}}
.st-key-home_tile_0 > [data-testid="stVerticalBlock"],
.st-key-home_tile_1 > [data-testid="stVerticalBlock"],
.st-key-home_tile_2 > [data-testid="stVerticalBlock"],
.st-key-home_tile_3 > [data-testid="stVerticalBlock"] {{
    display: flex !important;
    flex-direction: column !important;
    flex: 1 1 auto !important;
    height: 100% !important;
}}
@media (min-width: 1100px) {{
    .st-key-home_tile_0,
    .st-key-home_tile_1,
    .st-key-home_tile_2,
    .st-key-home_tile_3 {{
        min-height: 254px !important;
        height: 254px !important;
        box-sizing: border-box !important;
    }}
    .st-key-home_tile_0 > [data-testid="stVerticalBlock"],
    .st-key-home_tile_1 > [data-testid="stVerticalBlock"],
    .st-key-home_tile_2 > [data-testid="stVerticalBlock"],
    .st-key-home_tile_3 > [data-testid="stVerticalBlock"] {{
        flex: 1 1 auto !important;
        height: 100% !important;
        display: flex !important;
        flex-direction: column !important;
    }}
    .st-key-home_tile_0 > *:last-child,
    .st-key-home_tile_1 > *:last-child,
    .st-key-home_tile_2 > *:last-child,
    .st-key-home_tile_3 > *:last-child,
    .st-key-home_tile_0 > [data-testid="stVerticalBlock"] > *:last-child,
    .st-key-home_tile_1 > [data-testid="stVerticalBlock"] > *:last-child,
    .st-key-home_tile_2 > [data-testid="stVerticalBlock"] > *:last-child,
    .st-key-home_tile_3 > [data-testid="stVerticalBlock"] > *:last-child {{
        margin-top: auto !important;
    }}
}}
[class*="st-key-tile_btn_"] {{
    margin-top: auto !important;
    padding-top: 6px !important;
    background: transparent !important;
    border: none !important;
    box-shadow: none !important;
}}
.st-key-home_tile_3_pv {{
    background: var(--ss-card) !important;
    border: 1px solid var(--ss-line) !important;
    border-radius: 12px !important;
    padding: 8px !important;
    box-shadow: none !important;
    min-height: 0 !important;
}}
.st-key-home_tile_3_pv::before {{
    display: none !important;
}}
[class*="st-key-mini_demo_"] .stButton > button {{
    min-height: 44px !important;
    padding: 5px 8px !important;
}}

/* Home at <= 1200px (1093x614 125% laptop) — 2-row hero buttons so zero labels wrap, + 8px space around fine print */
.ss-hero-fine {{
    margin-top: 8px !important;
    margin-bottom: 0 !important;
    padding-bottom: 0 !important;
}}
@media (max-width: 1200px) and (min-width: 641px) {{
    .st-key-hero_cta_row [data-testid="stHorizontalBlock"] {{
        flex-wrap: wrap !important;
        gap: 8px !important;
    }}
    .st-key-hero_cta_row [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:first-child {{
        flex: 1 1 100% !important;
        width: 100% !important;
        min-width: 100% !important;
    }}
    .st-key-hero_cta_row [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:nth-child(n+2) {{
        flex: 1 1 0 !important;
        min-width: 0 !important;
    }}
    .st-key-home_hero_box {{
        padding: 12px 18px 14px 18px !important;
    }}
    .ss-h1-dark {{
        font-size: clamp(1.65rem, 2.5vw, 2.15rem) !important;
        margin-bottom: 4px !important;
    }}
    .ss-sub-dark {{
        font-size: 0.86rem !important;
        line-height: 1.38 !important;
        margin-bottom: 8px !important;
    }}
    .st-key-hero_btn_start .stButton > button,
    .st-key-hero_btn_chat .stButton > button,
    .st-key-hero_btn_demo .stButton > button {{
        min-height: 44px !important;
    }}
}}

/* Phone Results Budget Cost — put (PKR) in label, show "10.5 - 12.9 lakh" without wrap, hide long PKR range */
.ss-pkr-mob {{
    display: none !important;
}}
.ss-cost-val .ss-pkr-desk {{
    display: inline !important;
    font: inherit !important;
    color: inherit !important;
    letter-spacing: inherit !important;
    text-transform: none !important;
    margin: 0 !important;
}}
@media (max-width: 640px) {{
    .ss-pkr-mob {{
        display: inline !important;
    }}
    .ss-pkr-desk,
    .ss-cost-val .ss-pkr-desk {{
        display: none !important;
    }}
    .ss-mob-hide {{
        display: none !important;
    }}
    .ss-cost-val {{
        white-space: nowrap !important;
    }}
}}

/* Home hero vertical spacing — eliminate Streamlit stMarkdownContainer -1rem bleed & h1 padding */
.st-key-home_hero_box [data-testid="stMarkdownContainer"] {{
    margin-bottom: 0 !important;
}}
.st-key-home_hero_box h1.ss-h1-dark {{
    padding: 0 !important;
    margin: 4px 0 8px 0 !important;
}}
.st-key-home_hero_box .ss-eyebrow-dark {{
    margin: 0 0 4px 0 !important;
}}
.st-key-home_hero_box .ss-sub-dark {{
    margin: 0 !important;
}}
.st-key-home_hero_box .st-key-hero_cta_row {{
    margin-top: 12px !important;
    margin-bottom: 8px !important;
}}
.st-key-home_hero_box .ss-hero-fine {{
    margin: 0 !important;
    padding: 0 !important;
}}
.st-key-home_hero_box {{
    padding: 14px 20px 14px 20px !important;
}}
@media (max-width: 768px) {{
    .st-key-home_hero_box {{
        padding: 14px 14px 14px 14px !important;
    }}
}}

</style>
"""


def inject_styles() -> None:
    """Inject the theme-aware stylesheet into the current Streamlit page."""
    st.markdown(build_theme_css(dark=is_dark_theme()), unsafe_allow_html=True)


# Brand-neutral inverter section (Results > Equipment). Plain string: theme colours come from the --ss-* variables.
INVERTER_CHOICE_CSS = """
<style>
.bn-head { margin: 4px 0 12px 0; }
.bn-title { font-size: 1.35rem; font-weight: 800; color: var(--ss-ink); letter-spacing: -0.01em; line-height: 1.25; }
.bn-sub { font-size: 0.92rem; color: var(--ss-mut); margin-top: 4px; line-height: 1.45; }
.bn-spec {
    background: var(--ss-navy-grad); color: #FFFFFF; border-radius: 16px; padding: 16px 18px 10px 18px;
    margin-bottom: 14px; box-shadow: 0 6px 18px rgba(11, 37, 69, 0.18); border: 1px solid rgba(255, 255, 255, 0.08);
}
.bn-spec-lbl {
    display: flex; align-items: center; gap: 8px; font-size: 0.78rem; font-weight: 800; letter-spacing: 0.08em;
    text-transform: uppercase; color: #86EFAC; margin-bottom: 10px;
}
.bn-chips { display: flex; flex-wrap: wrap; gap: 8px; }
.bn-chip {
    display: inline-flex; align-items: center; min-height: 34px; padding: 6px 14px; border-radius: 999px;
    background: rgba(255, 255, 255, 0.10); border: 1px solid rgba(255, 255, 255, 0.22); font-size: 0.86rem;
    font-weight: 700; white-space: nowrap; margin-bottom: 6px;
}
.bn-quote {
    display: flex; gap: 10px; align-items: flex-start; background: var(--ss-gbg); border: 1px solid var(--ss-gborder);
    color: var(--ss-ink2); border-radius: 12px; padding: 12px 16px; font-size: 0.92rem; line-height: 1.5;
}
.bn-quote svg { flex: 0 0 auto; margin-top: 3px; color: var(--ss-green); }
.bn-quote b { color: var(--ss-ink); }
.st-key-bn_quote_row { margin-bottom: 6px; }
.bn-count { font-size: 1.05rem; font-weight: 800; color: var(--ss-ink); white-space: nowrap; padding-bottom: 10px; }
.st-key-bn_bar { gap: 8px 22px !important; margin-top: 4px; }
.st-key-bn_bar [data-testid="stButtonGroup"] button { min-height: 44px !important; }
[class*="st-key-bn_card_"] {
    background: var(--ss-card); border: 1px solid var(--ss-line); border-radius: 16px; padding: 16px 16px 10px 16px;
    box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04); height: 100%; gap: 0.55rem !important;
    transition: border-color 0.15s ease, box-shadow 0.15s ease;
}
[class*="st-key-bn_card_"]:hover { border-color: var(--ss-green2); box-shadow: var(--ss-shadow); }
[class*="st-key-bn_card_sel_"] { border: 2px solid var(--ss-green); background: var(--ss-gbg); }
[data-testid="stColumn"]:has([class*="st-key-bn_card_"]) > div { height: 100%; }
/* Cards in a row line up: the details block grows, the button and links sit at the bottom of every card. */
[class*="st-key-bn_card_"] { display: flex !important; flex-direction: column !important; }
[class*="st-key-bn_card_"] > [data-testid="stElementContainer"]:first-child { flex: 1 1 auto; }
[class*="st-key-bn_grid"] [data-testid="stHorizontalBlock"] { align-items: stretch !important; }
[class*="st-key-bn_grid"] [data-testid="stColumn"]:has([class*="st-key-bn_card_"]) { display: flex !important; flex-direction: column !important; }
[class*="st-key-bn_grid"] [data-testid="stColumn"]:has([class*="st-key-bn_card_"]) > div { flex: 1 1 auto; display: flex !important; flex-direction: column !important; }
[class*="st-key-bn_grid"] [class*="st-key-bn_card_"] { flex: 1 1 auto; }
[class*="st-key-bn_links_"] { height: 44px; align-items: center !important; flex-wrap: nowrap !important; }
[class*="st-key-bn_links_"] [data-testid="stMarkdownContainer"],
[class*="st-key-bn_links_"] [data-testid="stMarkdownContainer"] p { margin: 0 !important; padding: 0 !important; line-height: 1 !important; }
@media (min-width: 641px) {
    .bn-price, .bn-price-na { height: 1.9rem; display: flex; align-items: center; }
}
.bn-group { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 12px; margin: 14px 0 8px 0; color: var(--ss-ink); }
.bn-group b { font-size: 1rem; font-weight: 800; }
.bn-group span { font-size: 0.82rem; color: var(--ss-mut); }
.st-key-bn_grid_1 [data-testid="stHorizontalBlock"] { align-items: stretch !important; }
.bn-cert { display: inline-flex; align-items: center; gap: 3px; margin-left: 8px; color: var(--ss-green); letter-spacing: 0.04em; }
.bn-ds-none { display: inline-flex; align-items: center; gap: 5px; min-height: 44px; font-weight: 700; color: var(--ss-mut); }
[class*="st-key-bn_links_"] .stLinkButton [data-testid="stIconMaterial"] { color: var(--ss-green) !important; }
@media (min-width: 641px) {
    .bn-model { min-height: 2.6em; }
    .bn-facts { flex-wrap: nowrap; }
}
.bn-card-top { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; }
.bn-brand { font-size: 0.74rem; font-weight: 800; color: var(--ss-mut); text-transform: uppercase; letter-spacing: 0.07em; }
.bn-model { font-size: 1.02rem; font-weight: 800; color: var(--ss-ink); margin-top: 2px; line-height: 1.3; overflow-wrap: anywhere; }
.bn-state {
    display: inline-flex; align-items: center; gap: 4px; flex: 0 0 auto; white-space: nowrap; font-size: 0.8rem;
    font-weight: 800; color: var(--ss-green); background: var(--ss-gl); border-radius: 999px; padding: 3px 10px;
}
.bn-state-sel { background: var(--ss-green-btn); color: #FFFFFF; }
.bn-facts { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; }
.bn-fact {
    font-size: 0.8rem; color: var(--ss-ink2); background: var(--ss-soft); border-radius: 8px; padding: 4px 9px;
    white-space: nowrap;
}
.bn-price { font-size: 1.22rem; font-weight: 800; color: var(--ss-ink); margin-top: 12px; white-space: nowrap; }
.bn-price-na { font-size: 1rem; color: var(--ss-mut); font-weight: 700; }
.bn-badges { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
@media (min-width: 641px) { .bn-badges { min-height: 28px; } }
.bn-badge {
    display: inline-flex; align-items: center; gap: 4px; background: var(--ss-ambl); color: var(--ss-amb-text);
    border: 1px solid var(--ss-amb-border); border-radius: 999px; padding: 3px 10px; font-size: 0.76rem;
    font-weight: 800; white-space: nowrap;
}
[class*="st-key-bn_card_"] [data-testid="stMarkdownContainer"] { margin-bottom: 0 !important; }
[class*="st-key-bn_card_"] .stButton button,
[class*="st-key-bn_card_"] .stLinkButton a,
[class*="st-key-bn_card_"] [data-testid="stPopover"] button,
.st-key-bn_quote_row .stButton button { min-height: 44px !important; }
[class*="st-key-bn_links_"] { justify-content: center; gap: 4px 14px !important; }
[class*="st-key-bn_links_"] a, [class*="st-key-bn_links_"] button { font-weight: 700 !important; }
[class*="st-key-bn_links_"] a p, [class*="st-key-bn_links_"] button p { color: var(--ss-green) !important; }
.bn-table { width: 100%; border-collapse: collapse; font-size: 0.88rem; color: var(--ss-ink2); }
.bn-table th {
    text-align: left; font-size: 0.74rem; text-transform: uppercase; letter-spacing: 0.06em; color: var(--ss-mut);
    padding: 6px 8px; border-bottom: 1px solid var(--ss-line);
}
.bn-table td { padding: 9px 8px; border-top: 1px solid var(--ss-line); vertical-align: top; }
.bn-table td.bn-num { white-space: nowrap; }
.bn-foot { font-size: 0.8rem; color: var(--ss-mut); margin: 10px 0 18px 0; line-height: 1.45; }
.bn-swap-head { font-weight: 800; color: var(--ss-ink); margin-top: 6px; }
@media (max-width: 640px) {
    .bn-title { font-size: 1.2rem; }
    .bn-spec { padding: 14px 14px 8px 14px; }
    .bn-chip { font-size: 0.82rem; padding: 5px 12px; }
    .bn-count { white-space: normal; }
    .st-key-bn_bar { gap: 6px 12px !important; }
    .bn-table thead { display: none; }
    .bn-table tr { display: block; padding: 10px 0; border-top: 1px solid var(--ss-line); }
    .bn-table td { display: block; border: 0; padding: 2px 0; }
    .bn-table td:first-child { font-weight: 700; color: var(--ss-ink); }
}
</style>
"""
