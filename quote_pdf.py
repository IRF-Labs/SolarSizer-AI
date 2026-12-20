"""
SolarSizer-AI — Verified Solar Quotation PDF Generator (quote_pdf.py)
=====================================================================
Generates a clean, mobile- and print-ready A4 PDF engineering quotation
from a verified `solarsizer_engine.run_design_pipeline()` result dictionary.

Supports:
- Customer Mode (budgetary Low-High PKR range + BOS brand tier)
- Seller / Installer Mode (custom shop branding + custom PKR unit prices)

Zero changes to solarsizer_engine.py — purely a presentation layer.
"""

from __future__ import annotations

import io
import math
import re
from typing import Any

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

# Color Palette (Clean Engineering Navy + Solar Amber)
NAVY = colors.HexColor("#1B365D")
AMBER = colors.HexColor("#D97706")
AMBER_BG = colors.HexColor("#FEF3C7")
AMBER_BORDER = colors.HexColor("#F59E0B")
SLATE_BG = colors.HexColor("#F1F5F9")
LIGHT_GRAY = colors.HexColor("#E2E8F0")
TEXT_DARK = colors.HexColor("#0F172A")
TEXT_MUTED = colors.HexColor("#475569")
WHITE = colors.white

GENERIC_PARAM_LABELS = {
    "work_mode": "Work / Output Priority",
    "charger_priority": "Charger Priority",
    "bulk_chg_v": "Bulk / Absorption Voltage (V)",
    "float_chg_v": "Float Voltage (V)",
    "low_dc_cutoff_v": "Low DC Cut-Off Voltage (V)",
    "back_to_grid_v": "Back-to-Grid Voltage (V)",
    "back_to_batt_v": "Back-to-Battery Voltage (V)",
    "max_chg_curr_a": "Max Total Charge Current (A)",
    "max_ac_chg_curr_a": "Max AC Charge Current (A)",
    "export_power_limit_w": "Grid Export Power Limit (W)",
    "equalization": "Battery Equalization",
}

BOS_TIER_LABELS = {
    "Economy": "Economy (TOMZN / CNC — verified electrical ratings locked)",
    "Standard": "Standard (Market Midpoint — verified electrical ratings locked)",
    "Premium": "Premium (CHINT / Schneider — verified electrical ratings locked)",
}


def _safe_text(text: Any) -> str:
    """Normalize text for ReportLab Paragraph XML and Helvetica encoding."""
    s = str(text if text is not None else "")
    replacements = {
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        "—": "-",
        "–": "-",
        "×": "x",
        "²": "2",
        "≤": "<=",
        "≥": ">=",
        "→": "->",
        "\u00a0": " ",
    }
    for k, v in replacements.items():
        s = s.replace(k, v)
    # Helvetica has no Urdu/Arabic glyphs (they print as boxes): keep Latin-1 text only.
    s = s.encode("latin-1", "ignore").decode("latin-1").strip()
    return s


def design_basis_text(result: dict[str, Any]) -> str:
    """One line stating what the design was sized for (so a wrong assumption is visible).
    City / system type come from result["design_basis"] when the caller set it; the rest is read from the design."""
    d = (result or {}).get("design") or {}
    basis = (result or {}).get("design_basis") or {}
    load, inv, bat = d.get("load") or {}, d.get("inverter") or {}, d.get("battery")
    parts: list[str] = []
    if basis.get("city"):
        parts.append(str(basis["city"]))
    mode = basis.get("mode") or inv.get("topology")
    if mode:
        parts.append(str(mode).replace("_", "-"))
    phase = basis.get("phase") or inv.get("phase")
    if phase:
        label = "1-phase" if phase == "single_phase" else "3-phase"
        inv_phase = inv.get("phase")
        if basis.get("phase") and inv_phase in ("single_phase", "three_phase") and inv_phase != phase:
            # The customer's supply and the selected inverter differ (e.g. a blocked design fell back to 3-phase).
            inv_label = "1-phase" if inv_phase == "single_phase" else "3-phase"
            label = f"{label} supply (the inverter that fits is {inv_label})"
        parts.append(label)
    e_day = load.get("E_day")
    if basis.get("units_month") and basis.get("size_kw"):  # only a system size was given
        parts.append(f"{float(basis['size_kw']):g} kW size asked (covers about {float(basis['units_month']):,.0f} "
                     "units/month)")
    elif basis.get("units_month"):  # the figure the customer gave (a yearly bill is shown per month)
        parts.append(f"about {float(basis['units_month']):,.0f} units/month")
    elif e_day:
        parts.append(f"about {e_day * 30:,.0f} units/month ({e_day:.1f} kWh/day)")
    e_bk = load.get("E_bk") or 0
    if bat and basis.get("h_bk"):
        parts.append(f"backup {float(basis['h_bk']):g} h" + (" (assumed)" if basis.get("h_bk_assumed") else ""))
    elif bat and e_bk > 0:
        parts.append(f"backup energy {e_bk:.1f} kWh")
    if bat:
        chem = str(bat.get("chemistry", "")).upper()
        parts.append("LFP battery" if chem == "LFP" else "tubular lead-acid battery")
    elif mode:
        parts.append("no battery")
    assumed = [str(a) for a in (basis.get("assumed") or []) if a]
    if parts and assumed:
        parts[-1] += f"; our choice (you asked us to choose): {', '.join(assumed)}"
    return "Designed for: " + ", ".join(parts) if parts else ""


ONGRID_OUTAGE_NOTE = ("On-grid system: it switches off during grid outages / load-shedding (anti-islanding safety) "
                      "and gives no backup power then.")


# Failed soft checks that ask something of the customer (confirm a load, a bill, the DISCO, the battery choice or
# the economics). String-window and ratio warnings are installer matters and stay in the check table; the cold LFP
# alert is already a required note.
CUSTOMER_ACTION_CHECKS = ("C1.3", "C1.4", "C1.5", "C4.7", "C5.3", "C5.4", "C5.5", "C7.3")


def customer_advisories(result: dict[str, Any], with_action: bool = True) -> list[str]:
    """Failed SOFT checks the customer should act on or confirm (C4.7 DISCO, C1.5 bill-only estimate, ...), one line
    each: the check result and (with_action) what to do."""
    out: list[str] = []
    for c in (result or {}).get("checks", []) or []:
        if c.get("severity") != "soft" or c.get("passed") or c.get("id") not in CUSTOMER_ACTION_CHECKS:
            continue
        line = f"[{c.get('id')}] {c.get('message', '')}".strip()
        if with_action and c.get("fix"):
            line += f" Action: {c['fix']}"
        out.append(line)
    return out


def make_quote_filename(shop_name: str = "", ext: str = "pdf") -> str:
    """Return a clean, filesystem-safe quotation filename."""
    clean = re.sub(r"[^a-zA-Z0-9]+", "_", shop_name.strip()).strip("_").lower()
    if clean:
        return f"{clean[:40]}_solar_quote.{ext}"
    return f"solarsizer_verified_quote.{ext}"


def _repriced_financials(design: dict[str, Any] | None, fin: dict[str, Any],
                         unit_prices: dict[str, tuple[float, float]]) -> tuple[dict[str, Any] | None, str]:
    """Re-run the engine's own Stage 7 with different prices (Seller Mode or a BOS tier), so the quote never shows a
    payback the engine did not compute. Returns (financials, "") or (None, reason) when it cannot be re-run or a
    price line is invalid (C7.1 fails: a missing, zero or negative price)."""
    inputs = fin.get("model_inputs")
    if not design or not isinstance(inputs, dict):
        return None, "re-run the design"
    from solarsizer_engine import calc_cost_and_payback
    prices = {"as_of_date": fin.get("price_as_of")}
    prices.update({k: (float(lo), float(hi)) for k, (lo, hi) in unit_prices.items()})
    inverter = design["inverter"]
    if "inverter" in unit_prices and isinstance(inverter, dict):
        # The prices given here (a shop's own prices or the shown tier) decide the inverter line, not the catalog's.
        inverter = {k: v for k, v in inverter.items() if k not in ("price_pkr", "quote_price_pkr")}
    try:
        new_fin, new_checks = calc_cost_and_payback(design["strings"], inverter, design.get("battery"),
                                                    design.get("bos") or {}, prices, **inputs)
    except (ValueError, KeyError, TypeError):
        return None, "re-run the design"
    if any(c["id"] == "C7.1" and not c["passed"] for c in new_checks):
        return None, "a price is missing, zero or negative"
    return new_fin, ""


def _years(v: float, nd: int) -> str:
    return f"{v:.{nd}f}"


def payback_texts(pb_flat: float | None, pb_esc: float | None, tag: str,
                  escalation: float | None = None) -> tuple[str, str]:
    """(short, line) payback texts. Figures are always printed low - high, or once when equal at the shown
    precision. PB_escalated counts O&M, the tariff rise (the result's own escalation rate) and battery/inverter
    replacements; when it is None the system is not repaid within 25 years even if the simple payback is shorter."""
    esc_txt = f"{float(escalation) * 100:g}%/yr tariff rise" if _is_num(escalation) else "tariff rise"
    if pb_flat is not None and pb_esc is not None:
        lo, hi = sorted((float(pb_flat), float(pb_esc)))
        short = (f"{_years(lo, 1)} yrs" if _years(lo, 1) == _years(hi, 1)
                 else f"{_years(lo, 1)} - {_years(hi, 1)} yrs")
        span = (_years(lo, 2) if _years(lo, 2) == _years(hi, 2) else f"{_years(lo, 2)} - {_years(hi, 2)}")
        return (short,
                f"Indicative payback: {span} years (simple {float(pb_flat):.2f}; with {esc_txt} "
                f"and replacements {float(pb_esc):.2f}; {tag})")
    if pb_flat is not None:
        return ("Not within 25 yrs",
                f"Indicative payback: simple {float(pb_flat):.2f} years; not repaid within 25 years once battery/inverter "
                f"replacements are counted ({tag})")
    if pb_esc is not None:
        # The flat-rate (simple) payback is beyond 25 years, but the rising tariff repays the system within them.
        return (f"{_years(float(pb_esc), 1)} yrs",
                f"Indicative payback: {float(pb_esc):.2f} years with {esc_txt} and replacements "
                f"(simple payback over 25 years; {tag})")
    return "N/A (>25 yrs)", f"Indicative payback: >25 years / N/A ({tag})"


def _is_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def compute_adjusted_capex(
    fin: dict[str, Any],
    bos_tier: str = "Standard",
    seller_config: dict[str, Any] | None = None,
    design: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Compute display CAPEX rows and totals without mutating the frozen engine dict. Payback always comes from the
    engine: its own figures at catalog prices, or Stage 7 re-run with the shown prices (needs `design`).
    """
    breakdown = fin.get("capex_breakdown", {})
    s1 = float(fin.get("S_1") or 0.0)
    is_seller = bool(seller_config and seller_config.get("enabled"))
    custom_prices = (seller_config or {}).get("prices", {})

    seller_key_map = {
        "panels": "panel_unit",
        "inverter": "inverter",
        "battery": "battery_unit",
        "structure": "structure_per_kwp",
        "bos": "bos_lump",
        "labour": "labour",
        "net_meter": "net_meter",
    }

    rows: list[dict[str, Any]] = []
    total_low = 0.0
    total_high = 0.0
    total_custom = 0.0
    unit_prices: dict[str, tuple[float, float]] = {}  # per-unit (low, high) of every shown line, for re-pricing

    if is_seller:
        # Every custom price that will be shown must be a real positive amount: a negative, zero, NaN or infinite
        # rate would print a wrong total (or break the arithmetic), so it is refused with the line's name.
        for key, item in breakdown.items():
            sk = seller_key_map.get(key)
            used = float(item.get("qty", 0)) != 0 or float(item.get("low", 0)) != 0 or float(item.get("high", 0)) != 0
            if not used or not sk or custom_prices.get(sk) is None:
                continue
            v = custom_prices[sk]
            if not (_is_num(v) and math.isfinite(float(v)) and float(v) > 0.0):
                raise ValueError(f"Custom price for '{item.get('label', sk)}' must be a number above 0 PKR "
                                 f"(got {v!r}).")

    for key, item in breakdown.items():
        qty = float(item.get("qty", 0))
        low = float(item.get("low", 0))
        high = float(item.get("high", 0))
        if qty == 0 and low == 0 and high == 0:
            continue

        # Apply BOS brand tier adjustment in Customer Mode (keeps electrical ratings locked)
        if key == "bos" and not is_seller:
            mid = (low + high) / 2.0
            if bos_tier == "Economy":
                high = round(mid)
            elif bos_tier == "Premium":
                low = round(mid)

        unit = item.get("unit", "")
        qty_str = f"{int(qty) if qty.is_integer() else round(qty, 3):g} {unit}".strip()

        if is_seller:
            sk = seller_key_map.get(key)
            if sk and sk in custom_prices and custom_prices[sk] is not None:
                unit_rate = float(custom_prices[sk])
                line_total = round(qty * unit_rate)
            else:
                line_total = round((low + high) / 2.0)
                unit_rate = round(line_total / qty) if qty > 0 else line_total
            total_custom += line_total
            if sk and qty > 0:
                unit_prices[sk] = (line_total / qty, line_total / qty)
            rows.append({
                "label": item["label"],
                "qty_str": qty_str,
                "custom_unit": unit_rate,
                "custom_total": line_total,
                "low": low,
                "high": high,
            })
        else:
            total_low += low
            total_high += high
            sk = seller_key_map.get(key)
            if sk and qty > 0:
                unit_prices[sk] = (low / qty, high / qty)
            rows.append({
                "label": item["label"],
                "qty_str": qty_str,
                "custom_unit": None,
                "custom_total": None,
                "low": low,
                "high": high,
            })

    if is_seller:
        new_fin, why = _repriced_financials(design, fin, unit_prices)
        if new_fin is None:
            # No valid engine re-run for these prices: show no savings or payback rather than other figures.
            pb_short, pb_line = "N/A", f"Indicative payback: not available for these custom prices ({why})"
            s1_shown = None
        else:
            pb_short, pb_line = payback_texts(new_fin.get("PB_flat"), new_fin.get("PB_escalated"), "custom shop quote",
                                              new_fin.get("escalation", fin.get("escalation")))
            s1_shown = float(new_fin["S_1"])
        return {
            "is_seller": True,
            "rows": rows,
            "total_low": total_custom,
            "total_high": total_custom,
            "total_custom": total_custom,
            "payback_short": pb_short,
            "payback_line": pb_line,
            "S_1": s1_shown,
        }

    # Customer Mode payback: the engine's own figures at catalog prices; a BOS tier re-runs Stage 7 at the shown range
    eng_low = float(fin.get("C_cap_low") or 0.0)
    eng_high = float(fin.get("C_cap_high") or 0.0)
    s1_shown: float | None = s1
    if bos_tier == "Standard" or (abs(total_low - eng_low) < 1 and abs(total_high - eng_high) < 1):
        pb_short, pb_line = payback_texts(fin.get("PB_flat", fin.get("PB_simple")), fin.get("PB_escalated"),
                                          "indicative, prices not final", fin.get("escalation"))
    else:
        new_fin, why = _repriced_financials(design, fin, unit_prices)
        if new_fin is None:
            pb_short, pb_line = "N/A", f"Indicative payback: not available for this price tier ({why})"
            s1_shown = None
        else:
            pb_short, pb_line = payback_texts(new_fin.get("PB_flat"), new_fin.get("PB_escalated"),
                                              "indicative, prices not final", new_fin.get("escalation"))
            s1_shown = float(new_fin["S_1"])

    return {
        "is_seller": False,
        "rows": rows,
        "total_low": total_low,
        "total_high": total_high,
        "total_custom": None,
        "payback_short": pb_short,
        "payback_line": pb_line,
        "S_1": s1_shown,
    }


def build_quote_pdf(
    result: dict[str, Any],
    bos_tier: str = "Standard",
    seller_config: dict[str, Any] | None = None,
) -> bytes:
    """Build a crisp A4 engineering quotation PDF and return raw PDF bytes.
    Only for a design that passed every hard check: a blocked or paused design never gets a quote."""
    if not isinstance(result, dict) or result.get("status") != "ok" or not isinstance(result.get("design"), dict):
        raise ValueError("A quote PDF is only issued for a design that passed all hard checks (status 'ok').")
    d = result["design"]
    pv = d["pv"]
    inv = d["inverter"]
    strings = d["strings"]
    bat = d["battery"]
    bos = d["bos"]
    fin = d["financials"]
    settings = d["settings"]
    req_notes = result.get("required_notes", [])

    capex_info = compute_adjusted_capex(fin, bos_tier=bos_tier, seller_config=seller_config, design=d)
    is_seller = capex_info["is_seller"]
    shop_name = (seller_config or {}).get("shop_name", "").strip() if is_seller else ""
    shop_contact = (seller_config or {}).get("shop_contact", "").strip() if is_seller else ""

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=10 * mm,
        bottomMargin=10 * mm,
        title="SolarSizer-AI Verified Solar Quote",
    )

    styles = getSampleStyleSheet()
    s_title = ParagraphStyle(
        "QuoteTitle", parent=styles["Normal"], fontName="Helvetica-Bold",
        fontSize=14.5, leading=17.5, textColor=WHITE,
    )
    s_subtitle = ParagraphStyle(
        "QuoteSubtitle", parent=styles["Normal"], fontName="Helvetica",
        fontSize=8.3, leading=11, textColor=colors.HexColor("#E2E8F0"),
    )
    s_sec = ParagraphStyle(
        "SecHeading", parent=styles["Normal"], fontName="Helvetica-Bold",
        fontSize=9.8, leading=12.5, textColor=NAVY, spaceBefore=4, spaceAfter=2,
    )
    s_body = ParagraphStyle(
        "Body", parent=styles["Normal"], fontName="Helvetica",
        fontSize=8.4, leading=11.5, textColor=TEXT_DARK,
    )
    s_small = ParagraphStyle(
        "Small", parent=styles["Normal"], fontName="Helvetica",
        fontSize=7.5, leading=10, textColor=TEXT_MUTED,
    )
    s_warn = ParagraphStyle(
        "Warn", parent=styles["Normal"], fontName="Helvetica-Bold",
        fontSize=8.1, leading=11, textColor=colors.HexColor("#92400E"),
    )
    s_warn_small = ParagraphStyle("WarnSmall", parent=s_warn, fontSize=7.0, leading=8.6)
    s_kpi_lbl = ParagraphStyle(
        "KpiLbl", parent=styles["Normal"], fontName="Helvetica-Bold",
        fontSize=7.2, leading=9, textColor=TEXT_MUTED,
    )
    s_body_r = ParagraphStyle("BodyR", parent=s_body, alignment=TA_RIGHT)
    s_cell = ParagraphStyle("Cell", parent=s_body, fontSize=7.4, leading=9.0)
    s_kpi_val = ParagraphStyle(
        "KpiVal", parent=styles["Normal"], fontName="Helvetica-Bold",
        fontSize=10.8, leading=13.5, textColor=NAVY,
    )
    s_kpi_sub = ParagraphStyle(
        "KpiSub", parent=styles["Normal"], fontName="Helvetica",
        fontSize=7.2, leading=9.5, textColor=TEXT_DARK,
    )

    story: list[Any] = []
    usable_w = A4[0] - 28 * mm  # ~182 mm

    # 1. Header Banner
    shop_clean = _safe_text(shop_name)  # Urdu-only names strip to "": fall back to the default title
    main_title = (
        f"{shop_clean} - Verified Solar Quote"
        if shop_clean else "SolarSizer-AI - Verified Solar Quote"
    )
    sub_parts = [f"Price Basis: {_safe_text(fin.get('price_as_of', '2026-12-17'))}"]
    if is_seller:
        sub_parts.append("Installer / Seller Custom Quote (Powered by SolarSizer-AI)")
        if _safe_text(shop_contact):  # an Urdu-only contact prints nothing (no empty "| |" segment)
            sub_parts.append(_safe_text(shop_contact))
    else:
        sub_parts.append(f"BOS Tier: {_safe_text(bos_tier)}")
    sub_parts.append("All Hard Safety Checks Passed")

    hdr_rows = [
        [Paragraph(main_title, s_title)],
        [Paragraph(" | ".join(sub_parts), s_subtitle)],
    ]
    basis_line = design_basis_text(result)
    if basis_line:
        hdr_rows.append([Paragraph(_safe_text(basis_line), s_subtitle)])
    hdr_table = Table(hdr_rows, colWidths=[usable_w])
    hdr_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), NAVY),
        ("LINEBELOW", (0, -1), (-1, -1), 2.5, AMBER),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (0, 0), 8),
        ("BOTTOMPADDING", (0, 0), (0, 0), 2),
        ("TOPPADDING", (0, 1), (0, -1), 0),
        ("BOTTOMPADDING", (0, 1), (0, -2), 2),
        ("BOTTOMPADDING", (0, -1), (0, -1), 7),
    ]))
    story.append(hdr_table)
    story.append(Spacer(1, 5))

    # 2. Required Before Purchase Callout (required notes, soft advisories, on-grid outage behaviour)
    advisories = customer_advisories(result, with_action=False)
    is_on_grid = bat is None and inv.get("topology") == "on_grid"
    if req_notes or advisories or is_on_grid:
        blocks = []
        if req_notes:
            blocks.append("REQUIRED BEFORE PURCHASE:<br/>" + "<br/>".join(f"- {_safe_text(n)}" for n in req_notes))
        if advisories:
            blocks.append("PLEASE CHECK:<br/>" + "<br/>".join(f"- {_safe_text(a)}" for a in advisories))
        if is_on_grid:
            blocks.append(_safe_text(ONGRID_OUTAGE_NOTE))
        warn_tbl = Table(
            [[Paragraph("<br/>".join(blocks), s_warn_small if advisories else s_warn)]],
            colWidths=[usable_w],
        )
        warn_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), AMBER_BG),
            ("BOX", (0, 0), (-1, -1), 0.8, AMBER_BORDER),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(warn_tbl)
        story.append(Spacer(1, 5))

    # 3. 4-Column KPI Summary Strip
    panel_w = int(round(pv.get("panel_p_mp", 580.0)))
    bat_val = f"{bat['E_batt_real']:.2f} kWh" if bat else "None"
    bat_sub = f"{bat['N_units']} units ({bat['chemistry']})" if bat else "On-Grid System"
    if bat and int(bat.get("N_aut", 1) or 1) > 1:
        bat_sub += f", {int(bat['N_aut'])} nights"

    # No model chosen: the quote names the specification (every compatible model is priced in the range).
    if inv.get("quote_label"):
        q_min = inv.get("quote_min_kw")
        inv_kpi_val = f"At least {float(q_min):g} kW" if _is_num(q_min) else "By Specification"
        inv_kpi_sub = str(inv["quote_label"])
    else:
        inv_kpi_val = f"{inv['p_rated_kw']} kW"
        inv_kpi_sub = str(inv["selected_model"])

    kpi_cells = [
        [
            Paragraph("PV ARRAY", s_kpi_lbl),
            Paragraph("INVERTER", s_kpi_lbl),
            Paragraph("BATTERY BANK", s_kpi_lbl),
            Paragraph("INDICATIVE PAYBACK", s_kpi_lbl),
        ],
        [
            Paragraph(f"{strings['P_pv_real_final']:.2f} kWp", s_kpi_val),
            Paragraph(_safe_text(inv_kpi_val), s_kpi_val),
            Paragraph(_safe_text(bat_val), s_kpi_val),
            Paragraph(_safe_text(capex_info["payback_short"]), s_kpi_val),
        ],
        [
            Paragraph(_safe_text(f"{strings['N_mod_final']} x {panel_w}W"), s_kpi_sub),
            Paragraph(_safe_text(inv_kpi_sub), s_kpi_sub),
            Paragraph(_safe_text(bat_sub), s_kpi_sub),
            Paragraph(_safe_text(f"Yr-1 Savings: PKR {capex_info['S_1']:,.0f}" if capex_info.get("S_1") is not None
                                 else "Yr-1 Savings: N/A"), s_kpi_sub),
        ],
    ]
    kpi_tbl = Table(kpi_cells, colWidths=[usable_w * 0.21, usable_w * 0.32, usable_w * 0.21, usable_w * 0.26])
    kpi_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), SLATE_BG),
        ("BOX", (0, 0), (-1, -1), 0.6, LIGHT_GRAY),
        ("LINEBEFORE", (1, 0), (-1, -1), 0.5, LIGHT_GRAY),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, 0), 5),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 1),
        ("TOPPADDING", (0, 1), (-1, 1), 1),
        ("BOTTOMPADDING", (0, 1), (-1, 1), 1),
        ("TOPPADDING", (0, 2), (-1, 2), 1),
        ("BOTTOMPADDING", (0, 2), (-1, 2), 5),
    ]))
    story.append(kpi_tbl)
    story.append(Spacer(1, 4))

    # Clean 3-line Technical Highlights (no orphan wraps)
    tech_html = (
        f"<b>Module:</b> {_safe_text(pv.get('panel_model', f'{panel_w}W Module'))} &nbsp;|&nbsp; "
        f"<b>Year-1 Generation:</b> {pv['E_yr_1']:,.0f} kWh/yr &nbsp;|&nbsp; "
        f"<b>Roof Area:</b> {pv['A_need']:.1f} m2<br/>"
        f"<b>Strings:</b> {strings['N_strings']} x {strings['N_s']} panels "
        f"(Cold Voc: {strings['V_oc_max_str']} V | Hot Vmp: {strings['V_mp_hot_str']} V | DC/AC Ratio: {strings['R_dc_ac']})<br/>"
        f"<b>{_safe_text(capex_info['payback_line'])}</b>"
        + (f"<br/>{_safe_text(fin['tariff_note'])}" if fin.get("tariff_note") else "")
    )
    story.append(Paragraph(tech_html, s_body))

    # 4. Itemized CAPEX Table
    story.append(Paragraph("Itemized Budgetary CAPEX (PKR)" if not is_seller else "Itemized Shop Quotation (PKR)", s_sec))
    if is_seller:
        cap_data = [["Component", "Qty", "Unit Rate (PKR)", "Line Total (PKR)"]]
        for r in capex_info["rows"]:
            cap_data.append([
                Paragraph(_safe_text(r["label"]), s_body),
                _safe_text(r["qty_str"]),
                f"{r['custom_unit']:,.0f}",
                f"{r['custom_total']:,.0f}",
            ])
        cap_data.append([
            Paragraph("<b>Total Quoted Price</b>", s_body),
            "",
            "",
            Paragraph(f"<b>PKR {capex_info['total_custom']:,.0f}</b>", s_body_r),
        ])
        cap_widths = [usable_w * 0.46, usable_w * 0.16, usable_w * 0.18, usable_w * 0.20]
    else:
        cap_data = [["Component", "Qty", "Low (PKR)", "High (PKR)"]]
        for r in capex_info["rows"]:
            cap_data.append([
                Paragraph(_safe_text(r["label"]), s_body),
                _safe_text(r["qty_str"]),
                f"{r['low']:,.0f}",
                f"{r['high']:,.0f}",
            ])
        cap_data.append([
            Paragraph("<b>Total Budgetary CAPEX</b>", s_body),
            "",
            Paragraph(f"<b>{capex_info['total_low']:,.0f}</b>", s_body_r),
            Paragraph(f"<b>{capex_info['total_high']:,.0f}</b>", s_body_r),
        ])
        cap_widths = [usable_w * 0.48, usable_w * 0.16, usable_w * 0.18, usable_w * 0.18]

    cap_tbl = Table(cap_data, colWidths=cap_widths)
    cap_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), WHITE),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.2),
        ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
        ("ALIGN", (1, 0), (1, -1), "CENTER"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -2), [WHITE, SLATE_BG]),
        ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#DBEAFE")),
        ("GRID", (0, 0), (-1, -1), 0.4, LIGHT_GRAY),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 2.8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.8),
    ]))
    story.append(cap_tbl)

    # 5. Cables & Protection (BOS)
    story.append(Paragraph("Cables & Protection (BOS - Verified Electrical Ratings)", s_sec))
    pv_c = bos["cables"]["pv"]
    ac_c = bos["cables"]["ac"]
    bos_data = [
        ["Circuit", "Cable Spec", "VD %", "Protection Device"],
        [
            "PV DC String",
            f"{pv_c['mm2']} mm2 H1Z2Z2-K",
            f"{pv_c.get('vd_hot_pct', pv_c['vd_pct'])}% hot",  # C6.2 judges the hot-day string voltage
            _safe_text(f"{bos['protection']['pv_spd']['type']} ({bos['protection']['pv_spd']['ucpv_v']} V)"),
        ],
        [
            "AC Output",
            f"{ac_c['mm2']} mm2 Cu",
            f"{ac_c['vd_pct']}%",
            Paragraph(_safe_text(f"{bos['protection']['ac_breaker']['poles']}P {bos['protection']['ac_breaker']['rating_a']}A "
                                 f"MCB + {bos['protection'].get('rcd_text', 'RCD')}"), s_cell),
        ],
    ]
    if bos["cables"]["battery"]:
        bc = bos["cables"]["battery"]
        bb = bos["protection"]["bat_breaker"]
        bos_data.append([
            "Battery DC",
            f"{bc.get('label', bc['mm2'])} mm2 XLPE",
            f"{bc['vd_pct']}%",
            _safe_text(f"{bb['rating_a']}A {bb['type']} ({bb['breaking_ka']} kA)"),
        ])
    bos_tbl = Table(bos_data, colWidths=[usable_w * 0.18, usable_w * 0.24, usable_w * 0.10, usable_w * 0.48])
    bos_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), WHITE),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.0),
        ("ALIGN", (2, 0), (2, -1), "CENTER"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, SLATE_BG]),
        ("GRID", (0, 0), (-1, -1), 0.4, LIGHT_GRAY),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    story.append(bos_tbl)
    story.append(Spacer(1, 2))
    if is_seller:
        story.append(Paragraph(
            "<i>Safety Lock: All cable gauges, breaker ratings, and SPD ratings above are engineering-locked "
            "and verified against IEC/PEC limits (seller mode customizes pricing only).</i>",
            s_small,
        ))
    else:
        tier_desc = BOS_TIER_LABELS.get(bos_tier, BOS_TIER_LABELS["Standard"])
        story.append(Paragraph(f"<i>BOS Brand Tier: {_safe_text(tier_desc)}</i>", s_small))

    # 6. Inverter Commissioning Settings
    story.append(Paragraph("Inverter Commissioning Settings (Engineering Baseline)", s_sec))
    card = settings.get("settings_card") or {}
    if card.get("brand_map"):
        prog_map = card.get("program_map") or settings.get("voltronic_program_map", {})
        set_data = [["Program / Parameter", "Setting"]]
        for k, v in prog_map.items():
            set_data.append([_safe_text(k), _safe_text(v)])
    else:
        if card.get("note"):
            story.append(Paragraph(f"<i>{_safe_text(card['note'])}</i>", s_small))
            story.append(Spacer(1, 2))
        rec_vals = card.get("recommended_values", {})
        set_data = [["Parameter", "Recommended Value"]]
        for k, v in rec_vals.items():
            label = GENERIC_PARAM_LABELS.get(k, k.replace("_", " ").title())
            set_data.append([_safe_text(label), _safe_text(v)])

    if len(set_data) > 1:
        pairs = set_data[1:]
        compact_rows = [[set_data[0][0], set_data[0][1], set_data[0][0], set_data[0][1]]]
        half = (len(pairs) + 1) // 2
        for i in range(half):
            left = pairs[i]
            right = pairs[i + half] if (i + half) < len(pairs) else ["", ""]
            compact_rows.append([left[0], left[1], right[0], right[1]])

        set_tbl = Table(
            compact_rows,
            colWidths=[usable_w * 0.33, usable_w * 0.17, usable_w * 0.33, usable_w * 0.17],
        )
        set_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), NAVY),
            ("TEXTCOLOR", (0, 0), (-1, 0), WHITE),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 7.3),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, SLATE_BG]),
            ("GRID", (0, 0), (-1, -1), 0.4, LIGHT_GRAY),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 1.8),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 1.8),
        ]))
        story.append(set_tbl)
    s_tiny = ParagraphStyle("Tiny", parent=s_small, fontSize=6.8, leading=8.4)
    notes_and_fixes = [f"<i>{_safe_text(n)}</i>" for n in (card.get("notes") or [])]
    fixes = result.get("fixes_applied") or []
    if fixes:
        notes_and_fixes.append("<b>Automatic engineering corrections:</b> "
                               + " ".join(f"[{_safe_text(f.get('check_id'))}] {_safe_text(f.get('action'))}"
                                          for f in fixes))
    if notes_and_fixes:
        story.append(Spacer(1, 2))
        story.append(Paragraph("<br/>".join(notes_and_fixes), s_tiny))

    # 7. Footer Disclaimer
    story.append(Spacer(1, 4))
    story.append(Paragraph(
        "<i>Note: Budgetary engineering estimate (indicative; market prices subject to confirmation). "
        "Final site installation, earthing resistance, and inverter commissioning parameters must be "
        "verified on site by a qualified electrical engineer / PEC-licensed installer.</i>",
        s_small,
    ))

    doc.build(story)
    return buf.getvalue()
