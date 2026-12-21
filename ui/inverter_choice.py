"""Brand-neutral inverter section of the Results page: the specification a design needs, every catalog model the
engine checked against it, factual badges from datasheet numbers, and a one-tap model choice."""
from __future__ import annotations

import datetime as _dt
import html
import re
from typing import Any

import streamlit as st

from ui.components import plain_model_failure
from ui.styles import svg_icon

TIERS: tuple[str, ...] = ("Economy", "Standard", "Premium")
FILTERS: tuple[str, ...] = ("All",) + TIERS
SORTS: tuple[str, ...] = ("Best Value", "Price", "Efficiency", "Rating")
GENERIC_BRAND = "Generic Class"


# ---------------------------------------------------------------------------
# Pure helpers (numbers come only from the engine's compatible-inverter view)
# ---------------------------------------------------------------------------

def _num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def brand_of(model: dict[str, Any]) -> str:
    """Brand shown on a card; catalog classes without a brand read 'Generic Class'."""
    return str(model.get("brand") or "").strip() or GENERIC_BRAND


def model_label(model: dict[str, Any]) -> str:
    """Model name without a repeated brand prefix (the card shows the brand above it)."""
    name = str(model.get("model") or "")
    brand = str(model.get("brand") or "").strip()
    if brand and name.lower().startswith(brand.lower() + " "):
        return name[len(brand) + 1:]
    return name


def full_name(model: dict[str, Any]) -> str:
    """Brand and model, written once each."""
    return f"{brand_of(model)} {model_label(model)}"


def first_url(url: Any) -> str | None:
    """Datasheet link of a model (the first one when the catalog lists several)."""
    if isinstance(url, (list, tuple)):
        url = next((u for u in url if isinstance(u, str) and u.strip()), None)
    return url.strip() if isinstance(url, str) and url.strip().startswith("http") else None


def price_pair(model: dict[str, Any]) -> tuple[float, float] | None:
    pr = model.get("price_pkr")
    if isinstance(pr, (list, tuple)) and len(pr) == 2 and all(_num(x) and float(x) > 0 for x in pr):
        lo, hi = float(pr[0]), float(pr[1])
        return (min(lo, hi), max(lo, hi))
    return None


def format_pkr(pair: tuple[float, float] | list[float] | None) -> str:
    if not pair:
        return "Price not available yet"
    lo, hi = float(pair[0]), float(pair[1])
    return f"PKR {lo:,.0f}" if round(lo) == round(hi) else f"PKR {lo:,.0f} – {hi:,.0f}"


def compatible_models(view: dict[str, Any]) -> list[dict[str, Any]]:
    return [m for m in (view.get("models") or []) if m.get("compatible")]


def incompatible_models(view: dict[str, Any]) -> list[dict[str, Any]]:
    return [m for m in (view.get("models") or []) if not m.get("compatible")]


def price_tiers(models: list[dict[str, Any]]) -> dict[str, str]:
    """Economy / Standard / Premium: the priced compatible models split into price thirds (by mid price).
    Unpriced models get no tier (they show only under 'All')."""
    priced = [m for m in models if m.get("compatible") and price_pair(m)]
    priced.sort(key=lambda m: (sum(price_pair(m)) / 2.0, str(m.get("model"))))
    n = len(priced)
    return {str(m.get("model")): TIERS[min(2, (i * 3) // n)] for i, m in enumerate(priced)} if n else {}


# Quality bar for the recommendation: datasheet efficiency of at least 96 %. Models below it stay listed and selectable.
RECOMMEND_MIN_EFFICIENCY = 0.96


def best_value_model(models: list[dict[str, Any]]) -> str | None:
    """Among compatible priced models that are independently certified (catalog 'certification' verified: an approved
    list or an accredited-lab IEC 62109 / IEC 62116 certificate) with datasheet efficiency of at least 96 %, the lowest
    PKR per kW divided by efficiency. Computed from numbers only, so no brand is favoured by name."""
    priced = [m for m in models if m.get("compatible") and price_pair(m) and _num(m.get("p_rated_kw"))
              and m.get("certified") is True and float(m.get("eta_inv") or 0.0) >= RECOMMEND_MIN_EFFICIENCY]
    if len(priced) < 2:
        return None

    # The same score as the Best Value order, so the badge always sits on the first card of that order.
    best = min(priced, key=lambda m: value_rank(m))
    return str(best.get("model"))


def value_rank(m: dict[str, Any]) -> tuple[int, float]:
    """Quality for the price, best first: independently certified models ahead of all others; inside each of those
    groups, models at the efficiency bar, then priced models below it, then unpriced ones. Within a group: PKR per kW divided by efficiency (the
    most rated output per rupee first); unpriced models by efficiency."""
    eta = float(m.get("eta_inv") or 0.0)
    pair = price_pair(m)
    base = 0 if m.get("certified") is True else 4  # certified models always ahead of the rest
    if pair and _num(m.get("p_rated_kw")) and eta > 0:
        score = (sum(pair) / 2.0) / float(m["p_rated_kw"]) / eta
        return (base + (0 if eta >= RECOMMEND_MIN_EFFICIENCY else 1), score)
    return (base + 2, -eta)


def badges(models: list[dict[str, Any]]) -> dict[str, list[str]]:
    """Factual badges from datasheet and price numbers only: 'Lowest Price' (lowest low price among priced compatible
    models) and 'Highest Efficiency (x%)' (highest datasheet efficiency among compatible models). A badge is given
    only when the compared figures differ, so it always singles something out."""
    out: dict[str, list[str]] = {}
    bv = best_value_model(models)
    if bv:
        out.setdefault(bv, []).append("Recommended: Best Value")
    compat = [m for m in models if m.get("compatible")]
    priced = [m for m in compat if price_pair(m)]
    lows = [price_pair(m)[0] for m in priced]
    if len(priced) >= 2 and len(set(lows)) > 1:
        best = min(lows)
        for m in priced:
            if price_pair(m)[0] == best:
                out.setdefault(str(m.get("model")), []).append("Lowest Price")
    effs = [m for m in compat if _num(m.get("eta_inv"))]
    vals = [float(m["eta_inv"]) for m in effs]
    if len(effs) >= 2 and len(set(vals)) > 1:
        best_e = max(vals)
        for m in effs:
            if float(m["eta_inv"]) == best_e:
                out.setdefault(str(m.get("model")), []).append(f"Highest Efficiency ({best_e * 100:.1f}%)")
    return out


def sort_models(models: list[dict[str, Any]], by: str) -> list[dict[str, Any]]:
    """Price: lowest mid price first, unpriced last. Efficiency: highest first. Rating: smallest kW first."""
    def name(m: dict[str, Any]) -> str:
        return full_name(m)

    if by == "Efficiency":
        return sorted(models, key=lambda m: (-float(m.get("eta_inv") or 0.0), name(m)))
    if by == "Rating":
        return sorted(models, key=lambda m: (float(m.get("p_rated_kw") or 0.0), name(m)))
    if by == "Best Value":
        return sorted(models, key=lambda m: value_rank(m) + (name(m),))
    return sorted(models, key=lambda m: ((0, sum(price_pair(m)) / 2.0) if price_pair(m) else (1, 0.0), name(m)))


CERT_CATEGORIES: tuple[str, ...] = ("Internationally Certified", "Local / Not Certified", "All")


def card_rows(n: int) -> list[int]:
    """Cards per row: rows of 3 or 2 that fill the width, never a lone card (4 -> 2+2, 5 -> 3+2, 7 -> 3+2+2)."""
    if n <= 3:
        return [n] if n else []
    threes, rest = divmod(n, 3)
    if rest == 0:
        return [3] * threes
    if rest == 2:
        return [3] * threes + [2]
    return [3] * (threes - 1) + [2, 2]


def by_certification(models: list[dict[str, Any]], category: str) -> list[dict[str, Any]]:
    """Keep independently certified models apart from models without certification on record."""
    if category == "Internationally Certified":
        return [m for m in models if m.get("certified") is True]
    if category == "Local / Not Certified":
        return [m for m in models if m.get("certified") is not True]
    return list(models)


def filter_models(models: list[dict[str, Any]], tier: str, tiers: dict[str, str]) -> list[dict[str, Any]]:
    if tier not in TIERS:
        return list(models)
    return [m for m in models if tiers.get(str(m.get("model"))) == tier]


def _phase_topo(spec: dict[str, Any], title: bool) -> str:
    phase = {"three_phase": "3-Phase", "single_phase": "1-Phase"}.get(str(spec.get("phase")), "")
    topo = {"hybrid": "Hybrid", "on_grid": "On-Grid", "off_grid": "Off-Grid"}.get(str(spec.get("topology")), "")
    txt = " ".join(x for x in (phase, topo) if x)
    return txt if title else txt.replace("Phase", "phase").replace("Hybrid", "hybrid").replace(
        "On-Grid", "on-grid").replace("Off-Grid", "off-grid")


def spec_chips(spec: dict[str, Any]) -> list[str]:
    """Chips of the 'What Your System Needs' band, straight from the engine's specification."""
    chips: list[str] = []
    pt = _phase_topo(spec, True)
    if pt:
        chips.append(pt)
    if _num(spec.get("min_ac_kw")):
        chips.append(f"At Least {float(spec['min_ac_kw']):g} kW")
    if _num(spec.get("min_surge_w")) and float(spec["min_surge_w"]) > 0:
        chips.append(f"Surge At Least {float(spec['min_surge_w']) / 1000.0:.1f} kW")
    if _num(spec.get("pv_array_kwp")):
        chips.append(f"Takes a {float(spec['pv_array_kwp']):g} kWp Array")
    if spec.get("battery_bus"):
        chips.append("48 V Battery Bus")
    if spec.get("topology") != "off_grid":
        chips.append("Net Billing" if spec.get("export") else "Zero Export")
    if spec.get("export") and _num(spec.get("max_ac_kw")):
        chips.append(f"Up To {float(spec['max_ac_kw']):g} kW Sanctioned")
    return chips


def quote_note(result: dict[str, Any]) -> str | None:
    """Plain sentence of what the quote's inverter line holds (engine figures only); None for a blocked design."""
    if result.get("status") != "ok":
        return None
    d = result.get("design") or {}
    inv = d.get("inverter") or {}
    line = ((d.get("financials") or {}).get("capex_breakdown") or {}).get("inverter") or {}
    view = result.get("inverter_choice") or {}
    if not _num(line.get("low")) or not _num(line.get("high")):
        return None
    price = format_pkr((line["low"], line["high"]))
    spec = view.get("spec") or {}
    if inv.get("quote_label"):
        n_priced = sum(1 for m in compatible_models(view) if price_pair(m))
        kw = f", at least {float(inv['quote_min_kw']):g} kW" if _num(inv.get("quote_min_kw")) else ""
        return (f"Inverter, {_phase_topo(spec, False)}{kw} — {price} across {n_priced} priced compatible "
                f"model{'s' if n_priced != 1 else ''}. Choose a model to price it exactly.")
    chosen = view.get("chosen_model")
    if chosen:
        return f"Inverter, {chosen} — {price}, this model's own price."
    return f"Inverter — {price}. No compatible model has a verified price yet, so the catalog's inverter price is used."


def price_date_text(iso: str | None) -> str:
    try:
        d = _dt.date.fromisoformat(str(iso))
    except (TypeError, ValueError):
        return "latest survey"
    return f"{d.day} {d.strftime('%b %Y')}"


def _slug(text: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(text).lower()).strip("_")[:60] or "model"


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------

def _on_choose(model_name: str | None) -> None:
    from ui.state import choose_inverter_model

    choose_inverter_model(model_name)


def _catalog_entry(model_name: Any) -> dict[str, Any]:
    import app as app_module

    return next((m for m in app_module.INVERTER_CATALOG if m.get("model") == model_name), {})


def _render_card(m: dict[str, Any], tags: list[str], chosen: str | None, can_choose: bool) -> None:
    name = str(m.get("model") or "")
    is_chosen = chosen == name
    key = f"bn_card_{'sel_' if is_chosen else ''}{_slug(name)}"
    eta = m.get("eta_inv")
    facts = [f"{float(m['p_rated_kw']):g} kW"] if _num(m.get("p_rated_kw")) else []
    if _num(eta):
        facts.append(f"Efficiency {float(eta) * 100:.1f}%")
    pair = price_pair(m)
    facts_html = "".join(f'<span class="bn-fact">{html.escape(f)}</span>' for f in facts)
    tags_html = "".join(f'<span class="bn-badge">{svg_icon("check", 12, "currentColor")}{html.escape(t)}</span>'
                        for t in tags)
    state_html = (f'<span class="bn-state bn-state-sel">{svg_icon("check", 14, "currentColor")}Your Choice</span>'
                  if is_chosen else f'<span class="bn-state">{svg_icon("check", 14, "currentColor")}Fits</span>')
    cert_html = (f'<span class="bn-cert" title="Independently certified (see Certificates)">'
                 f'{svg_icon("shield_check", 12, "currentColor")}Certified</span>' if m.get("certified") is True else "")
    with st.container(key=key):
        st.markdown(
            f"""
            <div class="bn-card-top">
              <div class="bn-card-id">
                <div class="bn-brand">{html.escape(brand_of(m))}{cert_html}</div>
                <div class="bn-model">{html.escape(model_label(m))}</div>
              </div>
              {state_html}
            </div>
            <div class="bn-facts">{facts_html}</div>
            <div class="bn-price{' bn-price-na' if not pair else ''}">{html.escape(format_pkr(pair))}</div>
            <div class="bn-badges">{tags_html}</div>
            """,
            unsafe_allow_html=True,
        )
        if is_chosen:
            st.button("Chosen for Your Quote", key=f"bn_choose_{_slug(name)}", disabled=True, width="stretch")
        else:
            st.button("Choose This Model", key=f"bn_choose_{_slug(name)}", type="primary", width="stretch",
                      on_click=_on_choose, args=(name,), disabled=not can_choose)
        url = first_url(m.get("datasheet_url"))
        sources = [s for s in (_catalog_entry(name).get("price_sources") or []) if isinstance(s, dict)
                   and str(s.get("source_url") or "").startswith("http")]
        with st.container(horizontal=True, key=f"bn_links_{_slug(name)}"):
            if url:
                st.link_button("Datasheet", url, type="tertiary", icon=":material/check_circle:",
                               key=f"bn_ds_{_slug(name)}", help="Official datasheet")
            else:
                st.markdown(
                    f'<span class="bn-ds-none" title="No datasheet link on record">'
                    f'{svg_icon("x", 16, "#DC2626")}Datasheet</span>',
                    unsafe_allow_html=True,
                )
            evidence = ((_catalog_entry(name).get("certification") or {}).get("evidence") or []) if m.get("certified") else []
            if evidence:
                with st.popover("Certificates", type="tertiary", key=f"bn_cert_{_slug(name)}"):
                    for ev in evidence:
                        parts = [str(ev.get(k)) for k in ("standard", "lab", "cert_number") if ev.get(k)]
                        line = " · ".join(parts)
                        url = str(ev.get("issuer_url") or "")
                        st.markdown(f"[{line}]({url})" if url.startswith("http") else line)
                        if ev.get("verification_source"):
                            st.caption(str(ev["verification_source"]))
            if sources:
                with st.popover(f"Price Sources ({len(sources)})", type="tertiary", key=f"bn_src_{_slug(name)}"):
                    for s in sources:
                        host = re.sub(r"^https?://(www\.)?", "", str(s["source_url"])).split("/")[0]
                        seen = price_date_text(s.get("date_seen"))
                        amount = f"PKR {float(s['price_pkr']):,.0f}" if _num(s.get("price_pkr")) else ""
                        st.markdown(f"[{host}]({s['source_url']}) · {amount} · seen {seen}")


def render_inverter_choice(result: dict[str, Any]) -> None:
    """The brand-neutral inverter section (Results > Equipment tab, above the hardware swap controls)."""
    view = result.get("inverter_choice") if isinstance(result, dict) else None
    if not isinstance(view, dict) or not isinstance(view.get("models"), list):
        return
    from equipment_catalog import PK_INVERTERS_AS_OF
    from ui.styles import INVERTER_CHOICE_CSS

    st.markdown(INVERTER_CHOICE_CSS, unsafe_allow_html=True)
    spec = view.get("spec") or {}
    chosen = view.get("chosen_model")
    compat = compatible_models(view)
    can_choose = isinstance(st.session_state.get("latest_run_kwargs"), dict)

    chips_html = "".join(f'<span class="bn-chip">{html.escape(c)}</span>' for c in spec_chips(spec))
    st.markdown(
        f"""
        <div class="bn-head">
          <div class="bn-title">Inverter for Your Design</div>
          <div class="bn-sub">We size by specification, not by brand. Every model below is checked by the engine
          with its own datasheet.</div>
        </div>
        <div class="bn-spec">
          <div class="bn-spec-lbl">{svg_icon("shield_check", 16, "currentColor")}What Your System Needs</div>
          <div class="bn-chips">{chips_html}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    note = quote_note(result)
    if note:
        with st.container(key="bn_quote_row"):
            st.markdown(
                f'<div class="bn-quote">{svg_icon("rupee", 16, "currentColor")}'
                f'<span><b>In your quote:</b> {html.escape(note)}</span></div>',
                unsafe_allow_html=True,
            )
            if chosen:
                st.button("Price Across All Compatible Models", key="bn_unchoose", on_click=_on_choose,
                          args=(None,), disabled=not can_choose)

    n_brands = len({brand_of(m) for m in compat})
    count_txt = (f"{len(compat)} Compatible Model{'s' if len(compat) != 1 else ''} · "
                 f"{n_brands} Brand{'s' if n_brands != 1 else ''}")
    if not compat:
        st.markdown(f'<div class="bn-count">{html.escape(count_txt)}</div>', unsafe_allow_html=True)
        st.caption("No catalog model passes every check for this design. Change the inputs above to widen the choice.")
    else:
        tiers = price_tiers(compat)
        with st.container(key="bn_bar", horizontal=True, vertical_alignment="bottom"):
            st.markdown(f'<div class="bn-count">{html.escape(count_txt)}</div>', unsafe_allow_html=True)
            n_cert = sum(1 for m in compat if m.get("certified") is True)
            cat_labels = {"Internationally Certified": f"Internationally Certified ({n_cert})",
                          "Local / Not Certified": f"Local / Not Certified ({len(compat) - n_cert})",
                          "All": f"All ({len(compat)})"}
            category = st.segmented_control(
                "Category", options=list(CERT_CATEGORIES), format_func=lambda c: cat_labels[c],
                default="All", key="bn_cert")
            tier = st.segmented_control("Price Band", options=list(FILTERS), default="All", key="bn_filter")
            sort_by = st.segmented_control("Sort By", options=list(SORTS), default="Best Value", key="bn_sort")
        shown = sort_models(filter_models(by_certification(compat, category or "All"), tier or "All", tiers),
                            sort_by or "Price")
        tags = badges(compat)
        if not shown:
            st.caption("No compatible model in this category and price band.")
        groups = ([("Internationally Certified", [m for m in shown if m.get("certified") is True]),
                   ("Local / Not Certified", [m for m in shown if m.get("certified") is not True])]
                  if (category or "All") == "All" else [("", shown)])
        for gi, (title, group) in enumerate(groups):
            if not group:
                continue
            if title:
                sub = ("Independently certified: approved lists or accredited-lab certificates, see Certificates on each card"
                       if gi == 0 else "No independent certification on record under this model name")
                st.markdown(f'<div class="bn-group"><b>{html.escape(title)} ({len(group)})</b>'
                            f'<span>{html.escape(sub)}</span></div>', unsafe_allow_html=True)
            with st.container(key=f"bn_grid_{gi}" if gi else "bn_grid"):
                start = 0
                for size in card_rows(len(group)):
                    cols = st.columns(size, gap="small")
                    for col, m in zip(cols, group[start:start + size]):
                        with col:
                            _render_card(m, tags.get(str(m.get("model")), []), chosen, can_choose)
                    start += size

    bad = incompatible_models(view)
    if bad:
        with st.expander(f"Not Compatible With This Design ({len(bad)})"):
            rows = "".join(
                f"<tr><td>{html.escape(full_name(m))}</td>"
                f"<td class='bn-num'>{(f'{float(m['p_rated_kw']):g} kW') if _num(m.get('p_rated_kw')) else ''}</td>"
                f"<td>{html.escape(plain_model_failure(m.get('failed_details'), m.get('status')))}</td></tr>"
                for m in sorted(bad, key=lambda x: (float(x.get("p_rated_kw") or 0.0), str(x.get("model"))))
            )
            st.markdown(
                f'<table class="bn-table"><thead><tr><th>Model</th><th>Rating</th><th>Why It Does Not Fit</th>'
                f"</tr></thead><tbody>{rows}</tbody></table>",
                unsafe_allow_html=True,
            )
    st.markdown(
        f'<div class="bn-foot">Badges use published datasheet figures only. No brand pays for placement. '
        f"Prices: Pakistan market, {html.escape(price_date_text(PK_INVERTERS_AS_OF))}, with sources.</div>",
        unsafe_allow_html=True,
    )
