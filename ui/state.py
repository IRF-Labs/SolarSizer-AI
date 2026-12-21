"""Session state, deterministic engine parity, and preset runners for SolarSizer AI."""
from __future__ import annotations

import copy
from typing import Any

import streamlit as st

from solarsizer_engine import run_brand_neutral_design

def _quetta_tmin_label() -> str:
    import app as app_module

    return app_module.QUETTA_TMIN_LABEL


APPLIANCE_TEMPLATES: dict[str, list[dict[str, Any]]] = {
    "Home + AC": [
        {"name": "1.5-ton AC", "wattage": 1500, "qty": 1, "hours_day": 6.0, "is_backup": True, "surge_factor": 2.0},
        {"name": "Ceiling fan", "wattage": 75, "qty": 4, "hours_day": 12.0, "is_backup": True, "surge_factor": 1.2},
        {"name": "Fridge", "wattage": 150, "qty": 1, "hours_day": 24.0, "is_backup": True, "surge_factor": 3.0},
        {"name": "LED light", "wattage": 12, "qty": 10, "hours_day": 6.0, "is_backup": True, "surge_factor": 1.0},
        {"name": "Water pump", "wattage": 750, "qty": 1, "hours_day": 1.0, "is_backup": False, "surge_factor": 3.0},
        {"name": "TV", "wattage": 100, "qty": 1, "hours_day": 5.0, "is_backup": True, "surge_factor": 1.0},
    ],
    "Family home": [
        {"name": "Ceiling fan", "wattage": 75, "qty": 5, "hours_day": 12.0, "is_backup": True, "surge_factor": 1.2},
        {"name": "Fridge", "wattage": 150, "qty": 1, "hours_day": 24.0, "is_backup": True, "surge_factor": 3.0},
        {"name": "LED light", "wattage": 12, "qty": 12, "hours_day": 6.0, "is_backup": True, "surge_factor": 1.0},
        {"name": "Water pump", "wattage": 750, "qty": 1, "hours_day": 1.0, "is_backup": False, "surge_factor": 3.0},
        {"name": "Washing machine", "wattage": 500, "qty": 1, "hours_day": 1.0, "is_backup": False, "surge_factor": 2.0},
        {"name": "TV", "wattage": 100, "qty": 1, "hours_day": 5.0, "is_backup": True, "surge_factor": 1.0},
    ],
    "Small home": [
        {"name": "Ceiling fan", "wattage": 75, "qty": 3, "hours_day": 12.0, "is_backup": True, "surge_factor": 1.2},
        {"name": "Fridge", "wattage": 150, "qty": 1, "hours_day": 24.0, "is_backup": True, "surge_factor": 3.0},
        {"name": "LED light", "wattage": 12, "qty": 8, "hours_day": 6.0, "is_backup": True, "surge_factor": 1.0},
        {"name": "TV", "wattage": 80, "qty": 1, "hours_day": 4.0, "is_backup": True, "surge_factor": 1.0},
    ],
    "Daytime shop": [
        {"name": "Shop lights", "wattage": 18, "qty": 12, "hours_day": 10.0, "is_backup": True, "surge_factor": 1.0},
        {"name": "Ceiling fan", "wattage": 75, "qty": 4, "hours_day": 10.0, "is_backup": True, "surge_factor": 1.2},
        {"name": "1.5-ton AC", "wattage": 1500, "qty": 1, "hours_day": 8.0, "is_backup": False, "surge_factor": 2.0},
        {"name": "Computer & printer", "wattage": 250, "qty": 2, "hours_day": 9.0, "is_backup": True, "surge_factor": 1.0},
        {"name": "Display chiller", "wattage": 220, "qty": 1, "hours_day": 12.0, "is_backup": True, "surge_factor": 3.0},
    ],
}

DEMO_CARDS: list[dict[str, Any]] = [
    {
        "preset": "Quetta Winter Overvoltage Auto-Fix (Demo Moment)",
        "title": "Quetta Winter, " + _quetta_tmin_label(),
        "subtitle": "Hybrid \u00b7 cold-night auto-fix",
        "kwp_prefix": True,
        "installer_only": False,
    },
    {
        "preset": "Lahore Home \u2014 10 kW 3-Phase Hybrid with LFP",
        "title": "Lahore Home, 10 kW",
        "subtitle": "3-phase hybrid \u00b7 net billing",
        "kwp_prefix": True,
        "installer_only": False,
    },
    {
        "preset": "Quetta Shop \u2014 5 kW 3-Phase On-Grid",
        "title": "Quetta Shop, On-Grid",
        "subtitle": "Daytime shop, no battery",
        "kwp_prefix": True,
        "installer_only": False,
    },
    {
        "preset": "Islamabad 1-Phase Export Blocker (NEPRA Cap)",
        "title": "Islamabad 1-Phase",
        "subtitle": "Above the 5 kW single-phase limit",
        "kwp_prefix": False,
        "installer_only": False,
    },
    {
        "preset": "Quetta Home \u2014 5 kW Voltronic / Veyron (Prog Map Demo)",
        "title": "Quetta 5 kW Voltronic / Veyron",
        "subtitle": "Installer program-map baseline (Prog 01\u201329)",
        "kwp_prefix": False,
        "installer_only": True,
    },
]


def uses_appliance_list(mode: Any) -> bool:
    """True when the calculator is in appliance-list mode (any label case)."""
    return str(mode or "").strip().lower().startswith("list")


def appliances_for_engine(apps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Copy of the appliance rows without UI-only keys."""
    return [{k: v for k, v in a.items() if not str(k).startswith("_")} for a in apps]


def demo_card_subtitle(item: dict[str, Any]) -> str:
    """Return a demo card subtitle with live engine-computed kWp when applicable."""
    base = str(item.get("subtitle") or "")
    if not item.get("kwp_prefix"):
        return base
    try:
        res = run_preset_cached(item["preset"])
        kwp = ((res.get("design") or {}).get("strings") or {}).get("P_pv_real_final")
        if isinstance(kwp, (int, float)) and kwp > 0:
            return f"{kwp:.2f} kWp \u00b7 {base}"
    except Exception:
        pass
    return base


# Base parameters for each preset so "Try a change" and blocked "Try ..." buttons
# can mutate and re-run the engine cleanly from a preset.
PRESET_BASE_INPUTS: dict[str, dict[str, Any]] = {
    "Quetta Winter Overvoltage Auto-Fix (Demo Moment)": {
        "city_name": "Quetta",
        "mode": "hybrid",
        "phase": "single_phase",
        "bill_month": 750.0,
        "export_wanted": False,
        "sanctioned": None,
        "h_bk": 4.0,
        "battery_pref": "lfp",
        "profile": "residential",
    },
    "Quetta Home \u2014 5 kW Voltronic / Veyron (Prog Map Demo)": {
        "city_name": "Quetta",
        "mode": "hybrid",
        "phase": "single_phase",
        "bill_month": 600.0,
        "export_wanted": False,
        "sanctioned": None,
        "h_bk": 4.0,
        "battery_pref": "lfp",
        "profile": "residential",
    },
    "Lahore Home \u2014 10 kW 3-Phase Hybrid with LFP": {
        "city_name": "Lahore",
        "mode": "hybrid",
        "phase": "three_phase",
        "bill_month": 1200.0,
        "export_wanted": True,
        "sanctioned": 12.0,
        "h_bk": 4.0,
        "battery_pref": "lfp",
        "profile": "residential",
    },
    "Quetta Shop \u2014 5 kW 3-Phase On-Grid": {
        "city_name": "Quetta",
        "mode": "on_grid",
        "phase": "three_phase",
        "bill_month": 900.0,
        "export_wanted": True,
        "sanctioned": 10.0,
        "h_bk": 0.0,
        "battery_pref": "lfp",
        "profile": "commercial",
    },
    "Islamabad 1-Phase Export Blocker (NEPRA Cap)": {
        "city_name": "Islamabad",
        "mode": "hybrid",
        "phase": "single_phase",
        "bill_month": 1350.0,
        "export_wanted": True,
        "sanctioned": 5.0,
        "h_bk": 4.0,
        "battery_pref": "lfp",
        "profile": "residential",
    },
}


def init_state() -> None:
    """Initialize all persistent non-widget session_state keys."""
    import app as app_module

    defaults: dict[str, Any] = {
        "view_role": "Homeowner",
        "chat_lang_label": "Auto",
        "latest_result": None,
        "prev_result": None,
        "latest_source": None,
        "last_what_if": None,
        "active_preset": app_module.PRESET_NAMES[0],
        "last_inputs": None,
        "messages": [{"role": "assistant", "content": app_module.WELCOME_TEXT["ru"], "welcome": True}],
        "quick_options": [],
        "ai_busy_notice": False,
        "pending_chat_prompt": None,
        # Calculator persistent fields (decoupled from transient widget keys)
        "calc_city": "Lahore",
        "calc_building": "Home",
        "calc_phase": "three_phase",
        "calc_step1_done": True,
        "calc_input_mode": "From My Bill",
        "calc_bill_month": 600,
        "calc_mode": "hybrid",
        "calc_mode_assumed": False,
        "calc_export": "zero_export",
        "calc_sanctioned": 10.0,
        "calc_backup_h": 4.0,
        "calc_backup_assumed": True,
        "calc_battery": "lfp",
        "calc_battery_assumed": False,
        "calc_roof_m2": 0.0,
        "calc_export_approved": False,
        "calc_approved_kw": 0.0,
        "calc_template": "Home + AC",
        "calc_appliances": copy.deepcopy(APPLIANCE_TEMPLATES["Home + AC"]),
        # Equipment & pricing overrides
        "eq_panel": "Default (Longi Hi-MO 6 580W)",
        "eq_inverter": "Auto-Select (Catalog Optimal)",
        "eq_battery": "Preset Default",
        "bos_tier": "Standard",
        # Seller / Installer pricing
        "seller_shop_name": "",
        "seller_shop_contact": "",
        "seller_prices": {
            "panel_unit": 19750,
            "inverter": 310000,
            "battery_unit_lfp": 265000,
            "battery_unit_tubular": 57000,
            "structure_per_kwp": 14000,
            "bos_lump": 80000,
            "labour": 55000,
            "net_meter": 160000,
        },
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


def build_run_kwargs(
    *,
    city_name: str,
    mode: str,
    phase: str,
    bill_month: float | None = None,
    bill_year: float | None = None,
    appliances: list[dict[str, Any]] | None = None,
    export_wanted: bool = False,
    sanctioned_load_kw: float | None = None,
    h_bk: float | None = 4.0,
    battery_pref: str = "lfp",
    profile: str = "residential",
    a_roof_m2: float | None = None,
    export_approved: bool = False,
    approved_kw: float | None = None,
    module_override: dict[str, Any] | None = None,
    inverter_override: dict[str, Any] | None = None,
    battery_override: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build run_design_pipeline kwargs mirroring agent.py:1550-1593 verbatim."""
    import app as app_module

    resolved_mode = mode if mode in ("hybrid", "on_grid", "off_grid") else "hybrid"
    backup_needed = resolved_mode in ("hybrid", "off_grid")
    resolved_export = False if resolved_mode == "off_grid" else bool(export_wanted)

    battery_spec = None
    prices = app_module.PRICES_PKR
    if backup_needed:
        if battery_override is not None:
            battery_spec = battery_override
            if str(battery_override.get("chemistry", "")).upper() != "LFP":
                prices = getattr(app_module, "PRICES_PKR_TUBULAR", app_module.PRICES_PKR)
        elif battery_pref == "tubular":
            battery_spec = app_module.BATTERY_TUBULAR_12V
            prices = getattr(app_module, "PRICES_PKR_TUBULAR", app_module.PRICES_PKR)
        else:
            battery_spec = app_module.BATTERY_LFP_51V

    grid_status = "off_grid" if resolved_mode == "off_grid" else "frequent_outages"
    h_bk_used = float(h_bk) if h_bk is not None else 4.0
    if resolved_mode == "on_grid":
        h_bk_used = float(h_bk) if h_bk is not None else 4.0

    catalog = [inverter_override] if inverter_override is not None else app_module.INVERTER_CATALOG

    return dict(
        city=app_module.CITIES[city_name],
        module=module_override or app_module.PANEL_580W,
        inverter_catalog=catalog,
        battery_spec=battery_spec,
        ampacity_table=app_module.AMPACITY_TABLE,
        prices=prices,
        lengths_m=app_module.DEFAULT_LENGTHS_M,
        t_imp=60.0 if profile == "commercial" else 55.0,
        t_exp=8.13,
        appliances=appliances or None,
        bill_kwh_month=float(bill_month) if bill_month is not None else None,
        bill_kwh_year=float(bill_year) if bill_year is not None else None,
        h_bk=h_bk_used,
        sanctioned_load_kw=float(sanctioned_load_kw) if sanctioned_load_kw is not None else None,
        system_mode=resolved_mode,
        grid_status=grid_status,
        backup_needed=backup_needed,
        export_wanted=resolved_export,
        connection_phase=phase,
        a_roof_m2=float(a_roof_m2) if a_roof_m2 and a_roof_m2 > 0 else None,
        export_approved=bool(export_approved and approved_kw is not None and resolved_mode != "off_grid"),
        approved_kw=float(approved_kw or 0.0),
        profile=profile,
        auto_fix=True,
    )


def attach_design_basis(
    result: dict[str, Any],
    *,
    city_name: str,
    mode: str,
    phase: str,
    bill_month: float | None = None,
    bill_year: float | None = None,
    h_bk: float | None = 4.0,
    assumed: list[str] | None = None,
) -> dict[str, Any]:
    """Attach design_basis identically to agent.py:1609-1633."""
    if not isinstance(result, dict):
        return result
    load = (result.get("design") or {}).get("load") or {}
    e_day = load.get("E_day_exact", load.get("E_day"))
    if isinstance(e_day, (int, float)) and e_day > 0:
        if bill_year and abs(e_day - float(bill_year) / 365.0) < 1e-6:
            units_month = round(float(bill_year) / 12.0, 1)
        elif bill_month and abs(e_day - float(bill_month) / 30.0) < 1e-6:
            units_month = float(bill_month)
        else:
            units_month = round(float(e_day) * 30.0, 1)
    else:
        units_month = float(bill_month) if bill_month else (float(bill_year) / 12.0 if bill_year else None)

    basis: dict[str, Any] = {
        "city": city_name,
        "mode": mode,
        "phase": phase,
        "units_month": units_month,
        "h_bk": float(h_bk) if (mode != "on_grid" and h_bk is not None) else None,
    }
    if assumed:
        basis["assumed"] = list(assumed)
    result["design_basis"] = basis
    return result


@st.cache_data(show_spinner=False)
def run_preset_cached(preset_name: str) -> dict[str, Any]:
    """Cached default preset run for instant Home cards and demo clicks."""
    import app as app_module

    return app_module.run_preset_brand_neutral(preset_name)[0]


def get_active_equipment_overrides() -> tuple[dict[str, Any] | None, dict[str, Any] | None, dict[str, Any] | None]:
    """Resolve currently selected panel, inverter, and battery overrides from session state."""
    import app as app_module

    panel_opts = app_module._get_panel_options()
    inv_opts = app_module._get_inverter_options()
    sel_panel = panel_opts.get(st.session_state.get("eq_panel", ""), None)
    sel_inv = inv_opts.get(st.session_state.get("eq_inverter", ""), None)
    bat_label = st.session_state.get("eq_battery", "Preset Default")
    sel_bat = None
    if bat_label.startswith("LFP"):
        sel_bat = app_module.BATTERY_LFP_51V
    elif bat_label.startswith("Tall Tubular"):
        sel_bat = app_module.BATTERY_TUBULAR_12V
    return sel_panel, sel_inv, sel_bat


def get_seller_config(result: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """Return active seller_config when in Installer mode."""
    if st.session_state.get("view_role") != "Installer":
        return None
    active_chem = "LFP"
    if result and result.get("design") and result["design"].get("battery"):
        active_chem = str(result["design"]["battery"].get("chemistry", "LFP")).upper()
    is_tubular = active_chem in ("LEAD_ACID", "TUBULAR", "AGM", "GEL")
    sp = st.session_state.get("seller_prices") or {}
    return {
        "enabled": True,
        "shop_name": str(st.session_state.get("w_seller_shop_name", st.session_state.get("seller_shop_name")) or ""),
        "shop_contact": str(st.session_state.get("w_seller_shop_contact", st.session_state.get("seller_shop_contact")) or ""),
        "prices": {
            "panel_unit": sp.get("panel_unit", 19750),
            "inverter": sp.get("inverter", 310000),
            "battery_unit": sp.get("battery_unit_tubular", 57000) if is_tubular else sp.get("battery_unit_lfp", 265000),
            "structure_per_kwp": sp.get("structure_per_kwp", 14000),
            "bos_lump": sp.get("bos_lump", 80000),
            "labour": sp.get("labour", 55000),
            "net_meter": sp.get("net_meter", 160000),
        },
    }


def apply_preset_to_state(
    preset_name: str,
    *,
    use_equipment_overrides: bool = False,
) -> dict[str, Any]:
    """Run a preset, save it to session_state, and sync last_inputs for follow-up actions."""
    import app as app_module

    if use_equipment_overrides:
        sel_panel, sel_inv, sel_bat = get_active_equipment_overrides()
        res, run_kwargs = app_module.run_preset_brand_neutral(
            preset_name,
            module_override=sel_panel,
            inverter_override=sel_inv,
            battery_override=sel_bat,
        )
    else:
        st.session_state.eq_panel = "Default (Longi Hi-MO 6 580W)"
        st.session_state.eq_inverter = "Auto-Select (Catalog Optimal)"
        st.session_state.eq_battery = "Preset Default"
        res = copy.deepcopy(run_preset_cached(preset_name))
        run_kwargs = app_module.preset_run_kwargs(preset_name)
    st.session_state.latest_run_kwargs = run_kwargs

    st.session_state.prev_result = st.session_state.get("latest_result")
    st.session_state.latest_result = res
    st.session_state.active_preset = preset_name
    st.session_state.latest_source = "preset"
    st.session_state.last_what_if = None
    st.session_state.messages.append({
        "role": "assistant",
        "content": app_module._preset_ready_message(preset_name, res.get("status", "ok")),
        "has_result": True,
        "result": res,
    })

    base = PRESET_BASE_INPUTS.get(preset_name)
    if base:
        st.session_state.last_inputs = copy.deepcopy(base)
        st.session_state.calc_city = base["city_name"]
        st.session_state.calc_building = "Shop / Office" if base["profile"] == "commercial" else "Home"
        st.session_state.calc_phase = base["phase"]
        st.session_state.calc_input_mode = "From My Bill"
        st.session_state.calc_bill_month = int(base["bill_month"])
        st.session_state.calc_mode = base["mode"]
        st.session_state.calc_export = "net_billing" if base["export_wanted"] else "zero_export"
        if base["sanctioned"] is not None:
            st.session_state.calc_sanctioned = float(base["sanctioned"])
        if base["h_bk"]:
            st.session_state.calc_backup_h = float(base["h_bk"])
        st.session_state.calc_battery = base["battery_pref"]
    return res


def run_calculator_design(*, what_if_label: str | None = None, use_equipment_overrides: bool = True) -> dict[str, Any]:
    """Run the 8-stage engine from calculator state and update session_state."""
    import app as app_module

    city_name = st.session_state.calc_city
    profile = "commercial" if st.session_state.calc_building == "Shop / Office" else "residential"
    phase = st.session_state.calc_phase
    mode = st.session_state.calc_mode
    export_wanted = False if mode == "off_grid" else (st.session_state.calc_export == "net_billing")
    sanctioned = float(st.session_state.calc_sanctioned) if export_wanted else None
    h_bk = float(st.session_state.calc_backup_h) if mode != "on_grid" else 4.0
    battery_pref = st.session_state.calc_battery
    roof_m2 = float(st.session_state.calc_roof_m2 or 0.0) or None
    export_approved = bool(st.session_state.calc_export_approved and st.session_state.calc_approved_kw)
    approved_kw = float(st.session_state.calc_approved_kw or 0.0) if export_approved else None

    use_apps = uses_appliance_list(st.session_state.calc_input_mode)
    appliances = appliances_for_engine(copy.deepcopy(st.session_state.calc_appliances)) if use_apps else None
    bill_month = None if use_apps else float(st.session_state.calc_bill_month)

    sel_panel, sel_inv, sel_bat = get_active_equipment_overrides() if use_equipment_overrides else (None, None, None)

    kwargs = build_run_kwargs(
        city_name=city_name,
        mode=mode,
        phase=phase,
        bill_month=bill_month,
        appliances=appliances,
        export_wanted=export_wanted,
        sanctioned_load_kw=sanctioned,
        h_bk=h_bk,
        battery_pref=battery_pref,
        profile=profile,
        a_roof_m2=roof_m2,
        export_approved=export_approved,
        approved_kw=approved_kw,
        module_override=sel_panel,
        battery_override=sel_bat,
    )
    res = run_brand_neutral_design(kwargs, app_module.INVERTER_CATALOG, chosen=sel_inv)
    st.session_state.latest_run_kwargs = kwargs
    assumed: list[str] = []
    if st.session_state.get("calc_mode_assumed"):
        assumed.append("hybrid system")
    if st.session_state.get("calc_battery_assumed") and mode != "on_grid":
        assumed.append("LFP battery")
    attach_design_basis(
        res,
        city_name=city_name,
        mode=mode,
        phase=phase,
        bill_month=bill_month,
        h_bk=h_bk,
        assumed=assumed,
    )

    st.session_state.prev_result = st.session_state.get("latest_result")
    st.session_state.latest_result = res
    st.session_state.latest_source = "calculator"
    st.session_state.last_what_if = what_if_label
    st.session_state.last_inputs = {
        "city_name": city_name,
        "mode": mode,
        "phase": phase,
        "bill_month": bill_month,
        "appliances": appliances,
        "export_wanted": export_wanted,
        "sanctioned": sanctioned,
        "h_bk": h_bk,
        "battery_pref": battery_pref,
        "profile": profile,
    }
    return res


@st.cache_data(show_spinner=False)
def get_home_example_cached() -> dict[str, Any]:
    """Compute the Lahore 600-unit home example live via the 8-stage engine (cached)."""
    import app as app_module

    kwargs = build_run_kwargs(
        city_name="Lahore",
        mode="hybrid",
        phase="three_phase",
        bill_month=600.0,
        export_wanted=False,
        sanctioned_load_kw=None,
        h_bk=4.0,
        battery_pref="lfp",
        profile="residential",
    )
    res = run_brand_neutral_design(kwargs, app_module.INVERTER_CATALOG)
    attach_design_basis(
        res,
        city_name="Lahore",
        mode="hybrid",
        phase="three_phase",
        bill_month=600.0,
        h_bk=4.0,
    )
    card = app_module.result_card_data(res, bos_tier="Standard", seller_config=None)
    return {"result": res, "card": card}


def get_city_temp_range() -> tuple[int, int, int]:
    """Return (city_count, min_temp_c, max_temp_c) dynamically from app.CITIES."""
    import app as app_module

    cities = list(app_module.CITIES.values())
    t_mins = [c.get("T_min") for c in cities if isinstance(c.get("T_min"), (int, float))]
    t_maxs = [c.get("T_max") for c in cities if isinstance(c.get("T_max"), (int, float))]
    lo = int(round(min(t_mins))) if t_mins else -15
    hi = int(round(max(t_maxs))) if t_maxs else 49
    return len(cities), lo, hi


def choose_inverter_model(model_name: str | None) -> dict[str, Any] | None:
    """Re-run the latest design with one catalog inverter (model_name) or with none chosen (None: the quote prices
    the specification across every compatible model). Uses the exact engine inputs of the latest design."""
    import app as app_module

    kwargs = st.session_state.get("latest_run_kwargs")
    if not isinstance(kwargs, dict):
        return None
    chosen = None
    if model_name:
        chosen = next((m for m in app_module.INVERTER_CATALOG if m.get("model") == model_name), None)
        if chosen is None:
            return None
    res = run_brand_neutral_design(kwargs, app_module.INVERTER_CATALOG, chosen=chosen)
    prev = st.session_state.get("latest_result")
    if isinstance(prev, dict) and isinstance(prev.get("design_basis"), dict) and isinstance(res, dict):
        res["design_basis"] = copy.deepcopy(prev["design_basis"])
    st.session_state.prev_result = None
    st.session_state.last_what_if = None
    st.session_state.latest_result = res
    label = model_name if chosen is not None else next(iter(app_module._get_inverter_options()))
    st.session_state.eq_inverter = label
    st.session_state["w_eq_inverter"] = label
    return res
