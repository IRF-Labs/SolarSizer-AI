"""Theme-aware CSS tokens, SVG icon helpers, and brand assets for SolarSizer AI."""
from __future__ import annotations

import os
import streamlit as st

_ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERO_HOUSE_SVG_PATH = os.path.join(_ROOT_DIR, "assets", "hero_house.svg")


def load_hero_house_svg() -> str:
    """Return the exact rooftop solar house SVG from assets/hero_house.svg."""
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
}


def svg_icon(name: str, size: int = 18, color: str = "currentColor") -> str:
    """Return a crisp inline stroke SVG icon."""
    body = _ICONS.get(name, _ICONS["info"])
    return (
        f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" '
        f'stroke="{color}" stroke-width="1.9" stroke-linecap="round" '
        f'stroke-linejoin="round" aria-hidden="true">{body}</svg>'
    )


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
        """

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
    max-width: 1280px !important;
    padding-top: 4.1rem !important;
    padding-bottom: 3rem !important;
    padding-left: 1.75rem !important;
    padding-right: 1.75rem !important;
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
</style>
"""


def inject_styles() -> None:
    """Inject the theme-aware stylesheet into the current Streamlit page."""
    st.markdown(build_theme_css(dark=is_dark_theme()), unsafe_allow_html=True)
