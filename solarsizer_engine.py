"""
SolarSizer: Deterministic 8-Stage Solar Sizing Engine (v1.0-rc2)
================================================================
Pure-function Python engineering engine implementing SolarSizer Spec v0.2
(2026-12-17). Zero network I/O, zero global mutable state.

All city data, equipment specs, ampacity tables, cable lengths, and market
prices are passed as explicit dictionary arguments.
"""

from __future__ import annotations

import math
from typing import Any

# Standard IEC conductor cross-sections (mm^2) and MCB/MCCB/NH00 ratings (A)
STANDARD_CABLE_SIZES_MM2 = [1.5, 2.5, 4.0, 6.0, 10.0, 16.0, 25.0, 35.0, 50.0, 70.0, 95.0, 120.0, 150.0]
STANDARD_BREAKER_RATINGS_A = [
    6, 10, 16, 20, 25, 32, 40, 50, 63, 80, 100, 125, 160, 200, 250, 315, 400, 500, 630,
]
COPPER_RESISTIVITY_70C = 0.0225  # Ohm * mm^2 / m

VALID_CHEMISTRIES = {"LFP", "LEAD_ACID", "TUBULAR", "AGM", "GEL"}
COLD_LFP_REQUIRED_NOTE = (
    "Required: the battery's BMS must have a low-temperature charge cutoff "
    "(no charging below 0 C), or the pack must be self-heating. "
    "Confirm this with the battery datasheet before purchase."
)
REGULATORY_BLOCKER_PRIORITY = ("C4.7", "C2.2", "C4.4")


def _is_finite_num(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(val)


def _normalize_chemistry(raw: Any) -> str:
    if not isinstance(raw, str):
        return ""
    return raw.strip().upper()


def _is_valid_chemistry(raw: Any) -> bool:
    return _normalize_chemistry(raw) in VALID_CHEMISTRIES


def _normalize_ampacity_table(ampacity_table: dict[Any, dict[str, float]]) -> dict[float, dict[str, float]]:
    norm: dict[float, dict[str, float]] = {}
    if not isinstance(ampacity_table, dict):
        return norm
    for k, v in ampacity_table.items():
        try:
            kf = float(k)
        except (TypeError, ValueError):
            continue
        if isinstance(v, dict):
            norm[kf] = {str(ck): float(cv) for ck, cv in v.items() if _is_finite_num(cv)}
    return norm


def make_check(
    check_id: str,
    name: str,
    severity: str,
    passed: bool,
    value: Any,
    limit: Any,
    unit: str,
    message: str,
    fix: str | None = None,
) -> dict[str, Any]:
    """Build a canonical JSON check record per Section 1 of Function Specs."""
    return {
        "id": check_id,
        "name": name,
        "severity": severity,  # "hard" | "soft" | "info"
        "passed": bool(passed),
        "value": round(value, 3) if isinstance(value, float) else value,
        "limit": round(limit, 3) if isinstance(limit, float) else limit,
        "unit": unit,
        "message": message,
        "fix": None if passed else fix,
    }


def _next_standard(value: float, table: list[float | int]) -> float | int:
    for item in table:
        if item >= value:
            return item
    return table[-1]


# =============================================================================
# UPFRONT INPUT COMPLETENESS GATE
# =============================================================================

def _collect_missing_inputs(
    *,
    city: dict[str, Any] | None,
    module: dict[str, Any] | None,
    inverter_catalog: list[dict[str, Any]] | None,
    battery_spec: dict[str, Any] | None,
    ampacity_table: dict[Any, dict[str, float]] | None,
    prices: dict[str, Any] | None,
    lengths_m: dict[str, float] | None,
    system_mode: str,
    backup_needed: bool,
    export_wanted: bool,
    sanctioned_load_kw: float | None,
) -> list[str]:
    """Return a list of missing or invalid required inputs before running Stage 1."""
    missing: list[str] = []

    if not isinstance(city, dict):
        missing.append("city")
    else:
        for k in ("name", "Y_annual", "T_min", "T_amb_max"):
            if city.get(k) is None:
                missing.append(f"city.{k}")
        if system_mode == "off_grid" and city.get("Y_winter") is None:
            missing.append("city.Y_winter")

    if not isinstance(module, dict):
        missing.append("module")
    else:
        for k in ("p_mp", "v_oc", "v_mp", "i_sc", "i_mp", "area_m2", "beta_voc", "max_system_v"):
            if module.get(k) is None:
                missing.append(f"module.{k}")
        if module.get("beta_vmp") is None and module.get("gamma_pmp") is None:
            missing.append("module.beta_vmp")

    if not isinstance(inverter_catalog, list) or len(inverter_catalog) == 0:
        missing.append("inverter_catalog")
    else:
        for idx, inv in enumerate(inverter_catalog):
            if not isinstance(inv, dict):
                missing.append(f"inverter_catalog[{idx}]")
                continue
            for k in (
                "p_rated_kw", "p_pv_max", "v_dc_max", "v_mppt_min",
                "v_mppt_max", "v_start", "i_sc_max", "i_mppt_max", "phase",
            ):
                if inv.get(k) is None:
                    missing.append(f"inverter_catalog[{idx}].{k}")
            topo = inv.get("topology", "hybrid")
            if topo != "on_grid":
                if inv.get("v_sys") is None:
                    missing.append(f"inverter_catalog[{idx}].v_sys")
                if inv.get("max_chg_curr_a") is None:
                    missing.append(f"inverter_catalog[{idx}].max_chg_curr_a")

    needs_battery = (system_mode in ("hybrid", "off_grid")) or backup_needed
    if needs_battery:
        if not isinstance(battery_spec, dict):
            missing.append("battery_spec")
        else:
            chem = battery_spec.get("chemistry")
            if chem is None:
                missing.append("battery_spec.chemistry")
            elif not _is_valid_chemistry(chem):
                missing.append(
                    f"battery_spec.chemistry (unsupported '{chem}'; allowed: LFP, lead_acid, tubular, AGM, GEL)"
                )
            for k in ("v_nom", "c_ah", "dod"):
                if battery_spec.get(k) is None:
                    missing.append(f"battery_spec.{k}")
    elif isinstance(battery_spec, dict) and battery_spec.get("chemistry") is not None:
        if not _is_valid_chemistry(battery_spec.get("chemistry")):
            missing.append(
                f"battery_spec.chemistry (unsupported '{battery_spec.get('chemistry')}'; allowed: LFP, lead_acid, tubular, AGM, GEL)"
            )

    if not isinstance(ampacity_table, dict) or len(_normalize_ampacity_table(ampacity_table)) == 0:
        missing.append("ampacity_table")

    if not isinstance(lengths_m, dict):
        missing.append("lengths_m")
    else:
        for k in ("pv_to_inv", "inv_to_main"):
            if lengths_m.get(k) is None:
                missing.append(f"lengths_m.{k}")
        if needs_battery and lengths_m.get("inv_to_batt") is None:
            missing.append("lengths_m.inv_to_batt")

    if not isinstance(prices, dict):
        missing.append("prices")
    else:
        if not prices.get("as_of_date"):
            missing.append("prices.as_of_date")
        req_price_keys = ["panel_unit", "inverter", "structure_per_kwp", "bos_lump", "labour"]
        if needs_battery:
            req_price_keys.append("battery_unit")
        if export_wanted:
            req_price_keys.append("net_meter")
        for k in req_price_keys:
            if prices.get(k) is None:
                missing.append(f"prices.{k}")

    if export_wanted and sanctioned_load_kw is None:
        missing.append("sanctioned_load_kw")

    return missing


# =============================================================================
# STAGE 1: LOAD ANALYSIS
# =============================================================================

def calc_load(
    appliances: list[dict[str, Any]] | None,
    bill_kwh_month: float | None,
    bill_kwh_year: float | None,
    h_bk: float = 4.0,
    k_c: float = 0.7,
    sanctioned_load_kw: float | None = None,
    system_mode: str = "hybrid",
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Stage 1: Compute daily energy, peak running power, surge power, and backup load."""
    has_apps = appliances is not None and len(appliances) > 0
    if not has_apps and bill_kwh_month is None and bill_kwh_year is None:
        raise ValueError("Provide at least one of appliances, bill_kwh_month, or bill_kwh_year.")
    if not _is_finite_num(k_c) or k_c <= 0.0 or k_c > 1.0:
        raise ValueError("k_c must be a finite number in (0.0, 1.0].")
    if not _is_finite_num(h_bk):
        raise ValueError("h_bk must be a finite number.")

    checks: list[dict[str, Any]] = []

    # C1.1: Appliance & bill entry validity (finite numeric validation before summing)
    c1_1_ok = True
    bad_entries: list[str] = []
    valid_apps: list[dict[str, Any]] = []

    if has_apps:
        for idx, a in enumerate(appliances):
            if not isinstance(a, dict):
                c1_1_ok = False
                bad_entries.append(f"item_{idx}")
                continue
            label = str(a.get("name", f"item_{idx}"))
            w = a.get("wattage")
            q = a.get("qty")
            h = a.get("hours_day")
            sf = a.get("surge_factor", 1.0)
            if (
                not _is_finite_num(w) or w <= 0
                or not _is_finite_num(q) or q < 1
                or not _is_finite_num(h) or h < 0 or h > 24
                or not _is_finite_num(sf) or sf < 1.0
            ):
                c1_1_ok = False
                bad_entries.append(label)
            else:
                valid_apps.append(a)

    # Validate bill inputs if provided
    bill_err_msgs: list[str] = []
    if bill_kwh_month is not None:
        if not _is_finite_num(bill_kwh_month) or bill_kwh_month <= 0:
            c1_1_ok = False
            bill_err_msgs.append("bill_kwh_month<=0")
    if bill_kwh_year is not None:
        if not _is_finite_num(bill_kwh_year) or bill_kwh_year <= 0:
            c1_1_ok = False
            bill_err_msgs.append("bill_kwh_year<=0")

    # F1.1a / F1.1b: Daily energy
    e_day_list: float | None = None
    if has_apps:
        e_day_list = sum(a["wattage"] * a["qty"] * a["hours_day"] for a in valid_apps) / 1000.0

    e_day_bill: float | None = None
    if bill_kwh_year is not None and system_mode != "off_grid":
        if _is_finite_num(bill_kwh_year) and bill_kwh_year > 0:
            e_day_bill = bill_kwh_year / 365.0
    elif bill_kwh_month is not None:
        if _is_finite_num(bill_kwh_month) and bill_kwh_month > 0:
            e_day_bill = bill_kwh_month / 30.0
    elif bill_kwh_year is not None:
        if _is_finite_num(bill_kwh_year) and bill_kwh_year > 0:
            e_day_bill = bill_kwh_year / 365.0

    if e_day_list is not None:
        e_day = e_day_list
    elif e_day_bill is not None:
        e_day = float(e_day_bill)
    else:
        e_day = 0.0

    if e_day <= 0.0:
        c1_1_ok = False
        bill_err_msgs.append("E_day<=0")

    err_detail = bad_entries + bill_err_msgs
    checks.append(make_check(
        "C1.1", "Appliance and load entry validity", "hard", c1_1_ok,
        len(valid_apps) if has_apps else round(e_day, 3), "P>0, qty>=1, 0<=h<=24, E_day>0", "",
        "All load entries are valid." if c1_1_ok else f"Invalid load parameters for: {', '.join(err_detail)}.",
        "Provide finite positive wattage (>0), quantity (>=1), daily hours (0-24), and positive energy demand."
    ))

    # C1.2: Backup subset check (inherently satisfied by is_backup flag on primary list)
    checks.append(make_check(
        "C1.2", "Backup load subset compliance", "hard", True,
        "subset", "subset", "",
        "Backup loads are defined as a subset of the primary load list.",
    ))

    # C1.3: Consistency between appliance list and utility bill (<= 25% diff)
    if e_day_list is not None and e_day_bill is not None and e_day_bill > 0:
        diff_pct = abs(e_day_list - e_day_bill) / e_day_bill
        c1_3_ok = diff_pct <= 0.25
        checks.append(make_check(
            "C1.3", "Appliance list vs bill consistency", "soft", c1_3_ok,
            round(diff_pct * 100.0, 1), 25.0, "%",
            f"Appliance list ({e_day_list:.2f} kWh/d) and bill ({e_day_bill:.2f} kWh/d) differ by {diff_pct*100:.1f}%.",
            "Verify appliance daily runtime hours against recent electricity bills."
        ))
    else:
        checks.append(make_check(
            "C1.3", "Appliance list vs bill consistency", "soft", True,
            0.0, 25.0, "%",
            "Single load source provided; cross-check not applicable.",
        ))

    # F1.2 / F1.2b & F1.3: Peak running power & surge power
    bill_only = not has_apps
    if has_apps:
        connected_w = sum(a["wattage"] * a["qty"] for a in valid_apps)
        p_peak = k_c * connected_w
        # Spec F1.3: single largest inductive motor start-up increment (exclude purely resistive sf == 1.0)
        max_surge_inc = max(
            ((a.get("surge_factor", 1.0) - k_c) * a["wattage"] for a in valid_apps if a.get("surge_factor", 1.0) > 1.0),
            default=0.0,
        )
        p_surge = p_peak + max(0.0, max_surge_inc)

        backup_apps = [a for a in valid_apps if a.get("is_backup", False)]
        p_bk = sum(a["wattage"] * a["qty"] for a in backup_apps)
        h_bk_eff = max(0.0, h_bk)
        e_bk = sum(
            a["wattage"] * a["qty"] * min(a["hours_day"], h_bk_eff)
            for a in backup_apps
        ) / 1000.0
        max_bk_surge_inc = max(
            ((a.get("surge_factor", 1.0) - 1.0) * a["wattage"] for a in backup_apps if a.get("surge_factor", 1.0) > 1.0),
            default=0.0,
        )
        p_surge_bk = p_bk + max(0.0, max_bk_surge_inc)

        # C1.4: Heavy fixed-speed inductive load on backup
        heavy_bk = [
            str(a.get("name", f"backup_item_{idx}"))
            for idx, a in enumerate(backup_apps)
            if a.get("surge_factor", 1.0) >= 5.0
        ]
        c1_4_ok = len(heavy_bk) == 0
        checks.append(make_check(
            "C1.4", "Heavy motor/fixed-AC on backup", "soft", c1_4_ok,
            len(heavy_bk), 0, "",
            "No high-LRA fixed-speed motor mapped to battery backup."
            if c1_4_ok else f"High-surge load(s) on backup: {', '.join(heavy_bk)}.",
            "Move fixed-speed compressor AC or bore pump off battery backup or switch to inverter-driven units."
        ))
    else:
        raw_peak = max(1500.0, (e_day * 1000.0 / 24.0) * 3.0) if e_day > 0 else 0.0
        if sanctioned_load_kw is not None and _is_finite_num(sanctioned_load_kw) and sanctioned_load_kw > 0:
            p_peak = min(sanctioned_load_kw * 1000.0, raw_peak)
        else:
            p_peak = raw_peak
        p_surge = p_peak * 1.5
        if system_mode == "on_grid":
            p_bk, e_bk, p_surge_bk = 0.0, 0.0, 0.0
        else:
            p_bk = p_peak * (1.0 if system_mode == "off_grid" else 0.4)  # off-grid: no grid, whole load on battery
            e_bk = p_bk * max(0.0, h_bk) * 0.7 / 1000.0
            p_surge_bk = p_bk * 1.5
        checks.append(make_check(
            "C1.4", "Heavy motor/fixed-AC on backup", "soft", True,
            0, 0, "",
            "Bill-only mode: no individual inductive backup loads specified.",
        ))

    # C1.5: Bill-only mode advisory
    checks.append(make_check(
        "C1.5", "Bill-only peak estimation alert", "soft", not bill_only,
        "bill_only" if bill_only else "appliance_list", "appliance_list", "",
        "Peak and surge demand calculated from explicit appliance schedule."
        if not bill_only else "Bill-only mode: peak and surge power are estimated; confirm heavy continuous loads before purchase.",
        "Provide an appliance list to refine peak and surge inverter sizing."
    ))

    # C1.6: Backup duration feasibility
    max_h_bk = 72.0 if system_mode == "off_grid" else 24.0
    min_h_bk = 0.0 if system_mode == "on_grid" else 0.0
    c1_6_ok = (min_h_bk <= h_bk <= max_h_bk) and (system_mode == "on_grid" or h_bk > 0.0)
    checks.append(make_check(
        "C1.6", "Backup autonomy duration bounds", "hard", c1_6_ok,
        h_bk, max_h_bk, "h",
        f"Requested backup duration {h_bk} h is within {max_h_bk} h limit for {system_mode} mode."
        if c1_6_ok else f"Requested backup duration {h_bk} h is outside valid bounds for {system_mode} mode.",
        f"Set backup duration within (0, {max_h_bk}] h for {system_mode} mode."
    ))

    result = {
        "E_day": round(e_day, 3),
        "P_peak": round(p_peak, 2),
        "P_surge": round(p_surge, 2),
        "P_bk": round(p_bk, 2),
        "E_bk": round(e_bk, 3),
        "P_surge_bk": round(p_surge_bk, 2),
    }
    return result, checks


# =============================================================================
# STAGE 2: PV ARRAY SIZING
# =============================================================================

def size_pv_array(
    load: dict[str, Any],
    city: dict[str, Any],
    module: dict[str, Any],
    system_type: str,
    battery_chem: str | None = None,
    f_off: float = 1.0,
    k_soil: float = 0.95,
    a_roof_m2: float | None = None,
    sanctioned_load_kw: float | None = None,
    export_enabled: bool = True,
    k_tilt: float = 1.20,
    inverter_ac_kw: float | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Stage 2: Size PV array capacity, module count, annual yield, and roof area."""
    if not _is_finite_num(city.get("Y_annual")) or city["Y_annual"] <= 0:
        raise ValueError("city['Y_annual'] must be > 0.")
    if not _is_finite_num(module.get("p_mp")) or module["p_mp"] <= 0:
        raise ValueError("module['p_mp'] must be > 0.")
    if system_type == "off_grid":
        if battery_chem is None:
            raise ValueError("battery_chem is required when system_type == 'off_grid'.")
        if not _is_finite_num(city.get("Y_winter")) or city["Y_winter"] <= 0:
            raise ValueError("city['Y_winter'] is required and must be > 0 for off_grid mode.")

    checks: list[dict[str, Any]] = []
    e_day = load["E_day"]
    e_bk = load["E_bk"]
    eta_rt = 0.92 if _normalize_chemistry(battery_chem) == "LFP" else 0.80

    # F2.1: Target daily generation
    if system_type == "off_grid":
        y_city = city["Y_winter"]
        e_daytime = max(0.0, e_day - e_bk)
        e_target = (e_daytime + (e_bk / eta_rt)) * 1.20
    elif system_type == "hybrid" and not export_enabled:
        y_city = city["Y_annual"]
        e_daytime = max(0.0, e_day - e_bk)
        e_target = (e_daytime + (e_bk / eta_rt)) * f_off
    else:
        y_city = city["Y_annual"]
        e_target = f_off * e_day

    # F2.2 & F2.3
    p_pv = e_target / (y_city * k_soil)
    n_mod = math.ceil((1000.0 * p_pv) / module["p_mp"]) if p_pv > 0 else 0
    p_pv_real = (n_mod * module["p_mp"]) / 1000.0

    # F2.4 & F2.5 (annual yield always uses Y_annual; P_pv in off_grid is sized on Y_winter)
    y_annual_val = float(city["Y_annual"])
    e_yr_1 = 365.0 * p_pv_real * y_annual_val * k_soil
    a_need = k_tilt * n_mod * module["area_m2"]

    # C2.1: Roof area check
    if a_roof_m2 is not None:
        c2_1_ok = a_need <= a_roof_m2
        checks.append(make_check(
            "C2.1", "Roof area physical constraint", "hard", c2_1_ok,
            a_need, a_roof_m2, "m2",
            f"Array requires {a_need:.1f} m2 vs available {a_roof_m2:.1f} m2.",
            "Reduce panel count, use higher-efficiency modules, or lower offset target."
        ))
    else:
        checks.append(make_check(
            "C2.1", "Roof area physical constraint", "info", True,
            a_need, None, "m2",
            f"Estimated gross roof footprint is {a_need:.1f} m2 (no roof limit supplied).",
        ))

    # C2.2: Sanctioned load compliance for export (Spec v0.2: P_inv,ac <= P_sanctioned)
    if export_enabled and sanctioned_load_kw is not None:
        if inverter_ac_kw is not None:
            c2_2_ok = inverter_ac_kw <= sanctioned_load_kw
            checks.append(make_check(
                "C2.2", "Sanctioned load compliance for export", "hard", c2_2_ok,
                round(inverter_ac_kw, 2), sanctioned_load_kw, "kW",
                f"Selected inverter ({inverter_ac_kw:.2f} kW AC) fits within {sanctioned_load_kw:.1f} kW sanctioned load."
                if c2_2_ok else f"Selected inverter ({inverter_ac_kw:.2f} kW AC) exceeds {sanctioned_load_kw:.1f} kW sanctioned load under NEPRA 2026 1.0x export cap.",
                "Option A: Cap export inverter at sanctioned load; Option B: Switch to zero-export hybrid; Option C: Apply for DISCO sanctioned load / 3-phase upgrade."
            ))
        else:
            checks.append(make_check(
                "C2.2", "Sanctioned load compliance for export", "info", True,
                round(p_pv_real, 2), sanctioned_load_kw, "kW",
                "Deferred until inverter AC rating is selected in Stage 3.",
            ))
    else:
        checks.append(make_check(
            "C2.2", "Sanctioned load compliance for export", "info", True,
            round(p_pv_real, 2), sanctioned_load_kw, "kW",
            "Export cap check skipped (zero-export or sanctioned load not provided).",
        ))

    # C2.3: Generation-to-load ratio sanity
    gen_ratio = e_yr_1 / (365.0 * e_day) if e_day > 0 else 0.0
    c2_3_ok = 0.8 <= gen_ratio <= 1.3
    checks.append(make_check(
        "C2.3", "Annual generation-to-load ratio", "soft", c2_3_ok,
        round(gen_ratio, 2), "0.8-1.3", "",
        f"Year-1 generation covers {gen_ratio*100:.0f}% of annual load ({e_yr_1:.0f} kWh/yr).",
        "Adjust offset factor f_off or panel count if oversizing/undersizing is unintended."
    ))

    result = {
        "E_target": round(e_target, 3),
        "P_pv": round(p_pv, 3),
        "N_mod": int(n_mod),
        "P_pv_real": round(p_pv_real, 3),
        "E_yr_1": round(e_yr_1, 1),
        "A_need": round(a_need, 2),
        "Y_city_used": y_city,
        "Y_annual_used": y_annual_val,
        "k_soil": k_soil,
        "k_tilt": k_tilt,
        "panel_p_mp": float(module["p_mp"]),
        "panel_model": module.get("model", f"{int(round(module['p_mp']))}W PV Module"),
    }
    return result, checks


# =============================================================================
# STAGE 3: INVERTER SELECTION
# =============================================================================

def select_inverter(
    load: dict[str, Any],
    pv: dict[str, Any],
    inverter_catalog: list[dict[str, Any]],
    grid_status: str,
    backup_needed: bool,
    export_wanted: bool,
    connection_phase: str,
    sanctioned_load_kw: float | None = None,
    disco_1ph_limit_kw: float = 5.0,
    whole_house_backup: bool = True,
    k_inv: float = 1.25,
    pf: float = 0.8,
    system_mode: str | None = None,
    battery_v_nom: float | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Stage 3: Select the best matching inverter from catalog and run C4.1-C4.8."""
    if not inverter_catalog:
        raise ValueError("inverter_catalog must not be empty.")
    if connection_phase not in ("single_phase", "three_phase"):
        raise ValueError("connection_phase must be 'single_phase' or 'three_phase'.")

    checks: list[dict[str, Any]] = []
    is_off_grid = (system_mode == "off_grid") or (grid_status == "off_grid")
    if is_off_grid:
        req_topo = "off_grid"
    elif system_mode == "on_grid":
        req_topo = "on_grid"
    elif backup_needed:
        req_topo = "hybrid"
    else:
        req_topo = "on_grid"

    p_peak_served = 0.0 if req_topo == "on_grid" else (load["P_peak"] if whole_house_backup else load["P_bk"])
    p_surge_served = 0.0 if req_topo == "on_grid" else (load["P_surge"] if whole_house_backup else load["P_surge_bk"])
    p_pv_w = pv["P_pv_real"] * 1000.0

    def _topo_ok(inv: dict[str, Any]) -> bool:
        t = inv.get("topology", "hybrid")
        if req_topo == "off_grid":
            return t in ("off_grid", "hybrid")
        return t == req_topo

    candidates = [inv for inv in inverter_catalog if _topo_ok(inv)]
    if not candidates:
        candidates = list(inverter_catalog)

    candidates.sort(key=lambda x: x["p_rated_kw"])

    def _v_sys_compatible(inv: dict[str, Any]) -> bool:
        if req_topo == "on_grid" or battery_v_nom is None or not _is_finite_num(battery_v_nom) or battery_v_nom <= 0:
            return True
        v_sys = inv.get("v_sys")
        if not _is_finite_num(v_sys) or v_sys <= 0:
            return False
        v_s, v_b = float(v_sys), float(battery_v_nom)
        if (abs(v_s - 48.0) < 0.5 and abs(v_b - 51.2) < 0.5) or (abs(v_s - 24.0) < 0.5 and abs(v_b - 25.6) < 0.5) or (abs(v_s - 12.0) < 0.5 and abs(v_b - 12.8) < 0.5):
            return True
        ratio = v_s / v_b
        return ratio >= 0.9 and abs(ratio - round(ratio)) <= 0.1

    phase_candidates = [c for c in candidates if c.get("phase") == connection_phase]
    volt_phase_candidates = [c for c in phase_candidates if _v_sys_compatible(c)]
    volt_all_candidates = [c for c in candidates if _v_sys_compatible(c)]
    search_pool = volt_phase_candidates or phase_candidates or volt_all_candidates or candidates

    selected = None
    # Pass 1: meets all electrical sizing targets including DC/AC <= 1.3
    for inv in search_pool:
        p_ac_w = inv["p_rated_kw"] * 1000.0
        p_surge_inv = inv.get("p_surge_w", p_ac_w * 2.0)
        if (
            p_ac_w >= k_inv * p_peak_served
            and p_surge_inv >= p_surge_served
            and inv["p_pv_max"] >= p_pv_w
            and p_ac_w >= p_pv_w / 1.3
        ):
            selected = inv
            break

    # Pass 2: meets continuous, surge, and absolute p_pv_max (allows DC/AC > 1.3 soft warning)
    if selected is None:
        for inv in search_pool:
            p_ac_w = inv["p_rated_kw"] * 1000.0
            p_surge_inv = inv.get("p_surge_w", p_ac_w * 2.0)
            if (
                p_ac_w >= k_inv * p_peak_served
                and p_surge_inv >= p_surge_served
                and inv["p_pv_max"] >= p_pv_w
            ):
                selected = inv
                break

    # Pass 3: search full topology pool (C4.8 will catch phase mismatch)
    if selected is None:
        for inv in candidates:
            p_ac_w = inv["p_rated_kw"] * 1000.0
            if p_ac_w >= k_inv * p_peak_served and inv["p_pv_max"] >= p_pv_w:
                selected = inv
                break

    if selected is None:
        selected = candidates[-1]

    p_ac_w = selected["p_rated_kw"] * 1000.0
    p_surge_inv = selected.get("p_surge_w", p_ac_w * 2.0)

    # C4.1: Continuous load capacity
    if req_topo == "on_grid":
        checks.append(make_check(
            "C4.1", "Continuous AC load capacity", "info", True,
            p_ac_w, 0.0, "W",
            "On-grid topology: continuous backup load check bypassed.",
        ))
    else:
        req_cont = k_inv * p_peak_served
        c4_1_ok = p_ac_w >= req_cont
        checks.append(make_check(
            "C4.1", "Continuous AC load capacity", "hard", c4_1_ok,
            p_ac_w, req_cont, "W",
            f"Inverter {p_ac_w:.0f} W vs required {req_cont:.0f} W (1.25x peak served).",
            "Select a higher-kW inverter or move non-essential loads off the backup sub-panel."
        ))

    # C4.2: Surge headroom
    if req_topo == "on_grid":
        checks.append(make_check(
            "C4.2", "Inverter surge overload capacity", "info", True,
            p_surge_inv, 0.0, "W",
            "On-grid topology: surge backup check bypassed.",
        ))
    else:
        c4_2_ok = p_surge_inv >= p_surge_served
        checks.append(make_check(
            "C4.2", "Inverter surge overload capacity", "hard", c4_2_ok,
            p_surge_inv, p_surge_served, "W",
            f"Inverter surge {p_surge_inv:.0f} W vs required {p_surge_served:.0f} W.",
            "Upgrade inverter surge capacity or remove high-LRA motor from backup."
        ))

    # C4.3: Realized array capacity vs inverter PV max
    c4_3_ok = p_pv_w <= selected["p_pv_max"]
    checks.append(make_check(
        "C4.3", "PV array power vs inverter P_pv_max", "hard", c4_3_ok,
        p_pv_w, selected["p_pv_max"], "W",
        f"PV array {p_pv_w:.0f} W vs inverter max PV input {selected['p_pv_max']:.0f} W.",
        "Reduce panel count or select an inverter with higher PV input capacity."
    ))

    # C4.4: Export capacity vs sanctioned load
    if export_wanted and not is_off_grid and sanctioned_load_kw is not None:
        c4_4_ok = selected["p_rated_kw"] <= sanctioned_load_kw
        checks.append(make_check(
            "C4.4", "Inverter export rating vs sanctioned load", "hard", c4_4_ok,
            selected["p_rated_kw"], sanctioned_load_kw, "kW",
            f"Inverter rating {selected['p_rated_kw']} kW vs sanctioned load {sanctioned_load_kw} kW.",
            "Option A: Cap inverter at sanctioned load; Option B: Switch to zero-export hybrid; Option C: Upgrade sanctioned load."
        ))
    else:
        checks.append(make_check(
            "C4.4", "Inverter export rating vs sanctioned load", "info", True,
            selected["p_rated_kw"], sanctioned_load_kw, "kW",
            "Export limit check not applicable (no export or no sanctioned load).",
        ))

    # C4.5: Topology operational fit
    c4_5_ok = _topo_ok(selected)
    checks.append(make_check(
        "C4.5", "Inverter topology compatibility", "hard", c4_5_ok,
        selected.get("topology", "hybrid"), req_topo, "",
        f"Selected {selected.get('topology', 'hybrid')} inverter matches {req_topo} requirement."
        if c4_5_ok else f"Selected {selected.get('topology')} inverter does not support {req_topo} operation.",
        f"Choose a {req_topo} inverter."
    ))

    # C4.6: Anti-islanding / DC bus readiness
    if req_topo == "on_grid":
        anti_islanding = selected.get("anti_islanding", True)
        checks.append(make_check(
            "C4.6", "On-grid anti-islanding certification", "hard", bool(anti_islanding),
            "certified" if anti_islanding else "missing", "certified", "",
            "Anti-islanding confirmed: system automatically shuts down during grid outages (zero backup).",
            "Select an IEC 62116 / VDE 0126 certified grid-tied inverter."
        ))
    else:
        v_sys = selected.get("v_sys", 0.0)
        checks.append(make_check(
            "C4.6", "Battery DC bus voltage alignment", "hard", v_sys in (12.0, 24.0, 48.0, 51.2),
            v_sys, "12/24/48V", "V",
            f"Inverter DC battery bus is {v_sys} V.",
            "Ensure battery bank nominal voltage matches inverter DC bus."
        ))

    # C4.7: Single-phase DISCO statutory limit (<= 5 kW, strict hard rule for grid-connected systems; N/A for off-grid)
    if is_off_grid:
        checks.append(make_check(
            "C4.7", "Single-phase DISCO statutory capacity limit", "info", True,
            selected["p_rated_kw"], "N/A (off-grid)", "kW",
            f"Off-grid standalone system ({selected['p_rated_kw']} kW): DISCO single-phase statutory limit not applicable.",
        ))
    else:
        c4_7_ok = not (connection_phase == "single_phase" and selected["p_rated_kw"] > disco_1ph_limit_kw)
        checks.append(make_check(
            "C4.7", "Single-phase DISCO statutory capacity limit", "hard", c4_7_ok,
            selected["p_rated_kw"], disco_1ph_limit_kw, "kW",
            f"Inverter {selected['p_rated_kw']} kW complies with {connection_phase} DISCO limit."
            if c4_7_ok else f"Inverter {selected['p_rated_kw']} kW exceeds {disco_1ph_limit_kw} kW single-phase DISCO limit.",
            "Option A: Cap system at 5 kW single-phase; Option B: Zero-export <= 5 kW; Option C: Upgrade meter to 3-phase 400 V."
        ))

    # C4.8: Inverter phase must match site connection_phase (HARD)
    inv_phase = selected.get("phase")
    c4_8_ok = inv_phase == connection_phase
    phase_label = "site distribution" if is_off_grid else "utility connection"
    checks.append(make_check(
        "C4.8", f"Inverter phase matches {phase_label}", "hard", c4_8_ok,
        inv_phase, connection_phase, "",
        f"Inverter phase ({inv_phase}) matches {phase_label} ({connection_phase})."
        if c4_8_ok else f"Selected inverter phase ({inv_phase}) does not match {phase_label} ({connection_phase}).",
        f"Select a {connection_phase} inverter or upgrade site electrical distribution."
    ))

    result = dict(selected)
    result["selected_model"] = selected.get("model", selected.get("selected_model", "Unknown"))
    result["P_peak_served"] = p_peak_served
    result["P_surge_served"] = p_surge_served
    return result, checks


# =============================================================================
# STAGE 4: STRING CONFIGURATION & MPPT CHECKS
# =============================================================================

def size_strings(
    pv: dict[str, Any],
    module: dict[str, Any],
    inverter: dict[str, Any],
    city: dict[str, Any],
    k_bif: float = 1.0,
    forced_n_s: int | None = None,
    forced_n_strings: int | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Stage 4: Calculate temperature-corrected string voltages, layout, and C3.1-C3.10."""
    if city["T_min"] >= city["T_amb_max"]:
        raise ValueError("city['T_min'] must be strictly less than city['T_amb_max'].")
    if inverter["v_mppt_min"] >= inverter["v_mppt_max"]:
        raise ValueError("inverter['v_mppt_min'] must be strictly less than inverter['v_mppt_max'].")
    if forced_n_s is not None and (not isinstance(forced_n_s, int) or isinstance(forced_n_s, bool) or forced_n_s <= 0):
        raise ValueError("forced_n_s must be a positive integer.")
    if forced_n_strings is not None and (not isinstance(forced_n_strings, int) or isinstance(forced_n_strings, bool) or forced_n_strings <= 0):
        raise ValueError("forced_n_strings must be a positive integer.")

    checks: list[dict[str, Any]] = []

    beta_voc_raw = module.get("beta_voc")
    beta_vmp = module.get("beta_vmp", module.get("gamma_pmp"))
    if beta_vmp is None:
        raise ValueError("module['beta_vmp'] or module['gamma_pmp'] is required.")
    max_sys_v = module.get("max_system_v")
    if max_sys_v is None:
        raise ValueError("module['max_system_v'] is required.")

    v_dc_limit = min(inverter["v_dc_max"], max_sys_v)
    v_start = inverter.get("v_start")
    if v_start is None:
        raise ValueError("inverter['v_start'] is required.")
    mppt_count = inverter.get("mppt_count", 1)
    i_sc_max = inverter.get("i_sc_max")
    i_mppt_max = inverter.get("i_mppt_max")
    if i_sc_max is None or i_mppt_max is None:
        raise ValueError("inverter['i_sc_max'] and inverter['i_mppt_max'] are required.")

    # F3.1 - F3.5: Temperature-corrected module voltages
    # Spec F3.1 fallback: when beta_voc is None on direct call, use conservative 1.20 * Voc
    t_cell_max = city["T_amb_max"] + 30.0
    if beta_voc_raw is None:
        v_oc_max_mod = 1.20 * module["v_oc"]
        v_oc_hot_mod = module["v_oc"] * (1.0 + (beta_vmp / 100.0) * (t_cell_max - 25.0))
    else:
        v_oc_max_mod = module["v_oc"] * (1.0 + (beta_voc_raw / 100.0) * (city["T_min"] - 25.0))
        v_oc_hot_mod = module["v_oc"] * (1.0 + (beta_voc_raw / 100.0) * (t_cell_max - 25.0))

    v_mp_hot_mod = module["v_mp"] * (1.0 + (beta_vmp / 100.0) * (t_cell_max - 25.0))
    v_mp_cold_mod = module["v_mp"] * (1.0 + (beta_vmp / 100.0) * (city["T_min"] + 10.0 - 25.0))

    n_s_max = math.floor(v_dc_limit / v_oc_max_mod)
    n_s_safe = math.floor((0.97 * v_dc_limit) / v_oc_max_mod)
    n_s_min = max(
        math.ceil(inverter["v_mppt_min"] / v_mp_hot_mod),
        math.ceil(v_start / v_oc_hot_mod),
    )
    n_p_mppt_max = max(1, math.floor(i_sc_max / (1.25 * module["i_sc"] * k_bif)))
    max_total_strings = mppt_count * n_p_mppt_max

    n_mod_target = max(1, int(pv["N_mod"]))

    if forced_n_s is not None:
        n_s = int(forced_n_s)
        n_strings = int(forced_n_strings) if forced_n_strings is not None else max(1, math.ceil(n_mod_target / n_s))
    elif n_s_min > n_s_max:
        # Spec F3.6: Electro-mechanically incompatible module/inverter window
        n_s = max(1, n_s_max)
        n_strings = max(1, math.ceil(n_mod_target / n_s))
    else:
        # Optimal symmetric stringing across available MPPTs
        # Pass 1: satisfies 97% cold Voc margin AND cold Vmp <= V_mppt_max (F3.5/F3.6)
        # Pass 2: satisfies 97% cold Voc margin (allows C3.3 soft warning)
        best_choice = None
        for enforce_c3_3 in (True, False):
            for strings_try in range(1, max_total_strings + 1):
                ns_try = math.ceil(n_mod_target / strings_try)
                if n_s_min <= ns_try <= n_s_safe:
                    if enforce_c3_3 and (ns_try * v_mp_cold_mod > inverter["v_mppt_max"]):
                        continue
                    n_mod_try = ns_try * strings_try
                    p_try_w = n_mod_try * module["p_mp"]
                    if p_try_w <= inverter["p_pv_max"]:
                        score = (n_mod_try - n_mod_target, strings_try)
                        if best_choice is None or score < best_choice[0]:
                            best_choice = (score, ns_try, strings_try)
            if best_choice is not None:
                break
        if best_choice is not None:
            _, n_s, n_strings = best_choice
        else:
            # Fallback to n_s_max if 97% margin couldn't fit cleanly
            n_s = max(n_s_min, min(n_s_max, n_mod_target))
            n_strings = max(1, math.ceil(n_mod_target / n_s))

    n_mod_final = n_s * n_strings
    p_pv_real_final = (n_mod_final * module["p_mp"]) / 1000.0
    v_oc_max_str = n_s * v_oc_max_mod
    v_mp_hot_str = n_s * v_mp_hot_mod
    v_oc_hot_str = n_s * v_oc_hot_mod
    v_mp_cold_str = n_s * v_mp_cold_mod
    r_dc_ac = p_pv_real_final / inverter["p_rated_kw"]

    n_p_per_mppt = math.ceil(n_strings / mppt_count)
    i_sc_mppt = n_p_per_mppt * 1.25 * module["i_sc"] * k_bif
    i_mp_mppt = n_p_per_mppt * module["i_mp"] * k_bif

    # C3.1: Cold Voc ceiling (HARD)
    c3_1_ok = v_oc_max_str <= v_dc_limit
    checks.append(make_check(
        "C3.1", "String Voc at T_min", "hard", c3_1_ok,
        round(v_oc_max_str, 2), v_dc_limit, "V",
        f"{n_s} panels in series reach {v_oc_max_str:.2f} V at {city['T_min']} C in {city['name']} (limit {v_dc_limit:.0f} V).",
        f"Reduce string length to <= {n_s_max} panels ({n_s_max * v_oc_max_mod:.2f} V) or split into 2 strings across MPPTs."
    ))

    # C3.2: Hot Vmp floor (HARD)
    c3_2_ok = v_mp_hot_str >= inverter["v_mppt_min"]
    checks.append(make_check(
        "C3.2", "String Vmp at T_max vs MPPT min", "hard", c3_2_ok,
        round(v_mp_hot_str, 2), inverter["v_mppt_min"], "V",
        f"Hot string Vmp is {v_mp_hot_str:.2f} V at T_cell={t_cell_max:.0f} C (MPPT min {inverter['v_mppt_min']:.0f} V).",
        f"Increase series string length to at least {n_s_min} panels."
    ))

    # C3.3: Cold Vmp ceiling (SOFT)
    c3_3_ok = v_mp_cold_str <= inverter["v_mppt_max"]
    checks.append(make_check(
        "C3.3", "String Vmp at cold ambient vs MPPT max", "soft", c3_3_ok,
        round(v_mp_cold_str, 2), inverter["v_mppt_max"], "V",
        f"Cold string Vmp is {v_mp_cold_str:.2f} V (MPPT max {inverter['v_mppt_max']:.0f} V).",
        "Reduce panels per string by 1 to stay inside optimal MPPT tracking window."
    ))

    # C3.4 (Spec v0.2): MPPT max short-circuit current (HARD)
    c3_4_ok = i_sc_mppt <= i_sc_max
    checks.append(make_check(
        "C3.4", "MPPT short-circuit current limit", "hard", c3_4_ok,
        round(i_sc_mppt, 2), i_sc_max, "A",
        f"Per-MPPT design Isc is {i_sc_mppt:.2f} A vs inverter limit {i_sc_max:.1f} A.",
        "Limit parallel strings per MPPT to 1 or use an inverter with higher MPPT Isc rating."
    ))

    # C3.5 (Spec v0.2): Full-power MPPT tracking current limit (SOFT)
    c3_5_ok = i_mp_mppt <= i_mppt_max
    checks.append(make_check(
        "C3.5", "MPPT operating current & bifacial tolerance", "soft", c3_5_ok,
        round(i_mp_mppt, 2), i_mppt_max, "A",
        f"Per-MPPT operating Imp is {i_mp_mppt:.2f} A vs MPPT tracking limit {i_mppt_max:.1f} A.",
        "Current above MPPT tracking limit will be clipped during peak irradiance."
    ))

    # C3.6: Realized DC power vs inverter P_pv_max (HARD)
    c3_6_ok = (p_pv_real_final * 1000.0) <= inverter["p_pv_max"]
    checks.append(make_check(
        "C3.6", "Final array DC power vs inverter P_pv_max", "hard", c3_6_ok,
        round(p_pv_real_final * 1000.0, 1), inverter["p_pv_max"], "W",
        f"Final array {p_pv_real_final:.2f} kWp vs inverter max PV input {inverter['p_pv_max']/1000:.2f} kWp.",
        "Reduce panel count or upgrade inverter."
    ))

    # C3.7: DC/AC oversizing ratio (SOFT)
    c3_7_ok = 0.9 <= r_dc_ac <= 1.3
    checks.append(make_check(
        "C3.7", "DC/AC oversizing ratio", "soft", c3_7_ok,
        round(r_dc_ac, 2), "0.9-1.3", "",
        f"DC/AC ratio is {r_dc_ac:.2f} ({p_pv_real_final:.2f} kWp on {inverter['p_rated_kw']} kW AC).",
        ("Array is small for this inverter: add panels if the roof allows, or choose a smaller inverter, "
         "to bring DC/AC up to 0.90 or more." if r_dc_ac < 0.9 else
         "Reduce array by 1 panel (or accept minor peak-noon clipping) to keep DC/AC <= 1.30.")
    ))

    # C3.8 (Spec v0.2): String homogeneity & MPPT capacity (HARD)
    homogeneous = (n_mod_final == n_s * n_strings) and (n_s >= 1) and (n_strings >= 1)
    c3_8_ok = homogeneous and (n_strings <= max_total_strings)
    checks.append(make_check(
        "C3.8", "String homogeneity and MPPT tracker capacity", "hard", c3_8_ok,
        f"{n_strings}x{n_s}S", f"<={max_total_strings} uniform strings", "",
        f"{n_strings} uniform string(s) of {n_s} identical panels across {mppt_count} MPPT(s) (max {max_total_strings}).",
        "Keep parallel strings identical in length/model/orientation and within inverter MPPT capacity."
    ))

    # C3.9: Cold Voc 97% safety headroom (SOFT)
    limit_97 = 0.97 * v_dc_limit
    c3_9_ok = v_oc_max_str <= limit_97
    checks.append(make_check(
        "C3.9", "Cold Voc 97% safety headroom", "soft", c3_9_ok,
        round(v_oc_max_str, 2), round(limit_97, 2), "V",
        f"Cold Voc {v_oc_max_str:.2f} V vs 97% headroom threshold {limit_97:.2f} V.",
        "Remove 1 panel from series string to maintain a 3% cold-weather safety margin."
    ))

    # C3.10 (Spec v0.2): Summer inverter wake-up verification (HARD)
    c3_10_ok = v_oc_hot_str >= v_start
    checks.append(make_check(
        "C3.10", "String hot Voc vs inverter startup voltage", "hard", c3_10_ok,
        round(v_oc_hot_str, 2), v_start, "V",
        f"Hot string Voc is {v_oc_hot_str:.2f} V vs inverter startup threshold {v_start:.0f} V.",
        f"Increase series string length to at least {math.ceil(v_start / v_oc_hot_mod)} panels."
    ))

    result = {
        "N_s": int(n_s),
        "N_strings": int(n_strings),
        "N_p_per_mppt": int(n_p_per_mppt),
        "N_mod_final": int(n_mod_final),
        "P_pv_real_final": round(p_pv_real_final, 3),
        "V_oc_max_str": round(v_oc_max_str, 2),
        "V_mp_hot_str": round(v_mp_hot_str, 2),
        "V_oc_hot_str": round(v_oc_hot_str, 2),
        "V_mp_cold_str": round(v_mp_cold_str, 2),
        "V_mp_stc_str": round(n_s * module["v_mp"], 2),
        "R_dc_ac": round(r_dc_ac, 3),
        "N_s_min": int(n_s_min),
        "N_s_max": int(n_s_max),
        "max_total_strings": int(max_total_strings),
        "k_bif": k_bif,
    }
    return result, checks


# =============================================================================
# STAGE 5: BATTERY STORAGE SIZING
# =============================================================================

def size_battery(
    load: dict[str, Any],
    inverter: dict[str, Any],
    battery_spec: dict[str, Any],
    city: dict[str, Any],
    work_mode: str = "SBU",
    n_aut: int = 1,
    k_age: float = 0.8,
    h_charge: float = 5.0,
    forced_n_par: int | None = None,
    e_gen_day: float | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Stage 5: Size battery bank capacity, series/parallel layout, and C5.1-C5.7."""
    chem = _normalize_chemistry(battery_spec.get("chemistry"))
    if chem not in VALID_CHEMISTRIES:
        raise ValueError(
            f"Unsupported battery chemistry '{battery_spec.get('chemistry')}'. "
            "Allowed values: LFP, lead_acid, tubular, AGM, GEL."
        )

    dod = battery_spec.get("dod", 0.0)
    if not _is_finite_num(dod) or dod <= 0.0 or dod > 1.0:
        raise ValueError("battery_spec['dod'] must be in (0.0, 1.0].")

    v_sys = inverter.get("v_sys")
    v_unit = battery_spec.get("v_nom")
    if not _is_finite_num(v_sys) or v_sys <= 0:
        raise ValueError("inverter['v_sys'] must be > 0 for battery sizing.")
    if not _is_finite_num(v_unit) or v_unit <= 0:
        raise ValueError("battery_spec['v_nom'] must be > 0.")

    # Validate nominal voltage alignment (48V bus matches 51.2V LFP or 4x12V / 24x2V lead-acid)
    if chem == "LFP" and abs(v_sys - 48.0) < 0.5 and abs(v_unit - 51.2) < 0.5:
        n_series = 1
        v_bank_nom = float(v_unit)
    elif chem == "LFP" and abs(v_sys - 24.0) < 0.5 and abs(v_unit - 25.6) < 0.5:
        n_series = 1
        v_bank_nom = float(v_unit)
    elif chem == "LFP" and abs(v_sys - 12.0) < 0.5 and abs(v_unit - 12.8) < 0.5:
        n_series = 1
        v_bank_nom = float(v_unit)
    else:
        ratio = v_sys / v_unit
        if abs(ratio - round(ratio)) > 0.1 or round(ratio) < 1:
            raise ValueError(f"Inverter v_sys ({v_sys} V) does not align with battery v_nom ({v_unit} V).")
        n_series = int(round(ratio))
        v_bank_nom = float(n_series * v_unit)

    checks: list[dict[str, Any]] = []
    eta_inv = inverter.get("eta_inv", 0.95)
    eta_dis = battery_spec.get("eta_dis", 0.97 if chem == "LFP" else 0.85)
    eta_rt = battery_spec.get("eta_rt", 0.92 if chem == "LFP" else 0.80)
    k_temp = battery_spec.get("k_temp", 1.0 if chem == "LFP" else (0.85 if city["T_min"] < 10 else 1.0))

    # F5.1 & F5.2
    e_batt = (load["E_bk"] * n_aut) / (dod * eta_inv * eta_dis * k_age * k_temp)
    c_ah_req = (1000.0 * e_batt) / v_bank_nom
    c_unit = battery_spec["c_ah"]

    n_par = int(forced_n_par) if forced_n_par is not None else max(1, math.ceil(c_ah_req / c_unit))
    if n_par < 1:
        raise ValueError("Parallel battery string count must be >= 1.")
    n_units = n_series * n_par
    c_ah_real = n_par * c_unit
    e_batt_real = (c_ah_real * v_bank_nom) / 1000.0

    # F5.4: Peak discharge current at chemistry cutoff ratio
    cutoff_ratio = (48.0 / 51.2) if chem == "LFP" else (11.0 / 12.0)
    v_batt_min = round(v_bank_nom * cutoff_ratio, 2)

    p_served = load["P_bk"] if work_mode.upper() == "SUB" else inverter.get("P_peak_served", load["P_peak"])
    i_dis = p_served / (v_batt_min * eta_inv)
    c_rate_dis = i_dis / c_ah_real

    # F5.5: Charge current requirement & setpoint (no 10 A floor, no arbitrary step-down)
    i_ch_need = (1000.0 * load["E_bk"]) / (v_bank_nom * eta_inv * eta_rt * h_charge)
    default_c_ch = 0.5 if chem == "LFP" else (0.15 if chem in ("AGM", "GEL") else 0.12)
    max_c_ch = battery_spec.get("max_c_ch", default_c_ch)
    i_ch_batt_max = max_c_ch * c_ah_real
    i_ch_inv_max = inverter.get("max_chg_curr_a")
    if not _is_finite_num(i_ch_inv_max) or i_ch_inv_max <= 0:
        raise ValueError("inverter['max_chg_curr_a'] must be > 0 for battery sizing.")
    i_ch_set = round(min(i_ch_batt_max, float(i_ch_inv_max)), 2)

    # C5.1: Max discharge C-rate (HARD)
    max_c_dis = battery_spec.get("max_c_dis", 0.5 if chem == "LFP" else 0.20)
    c5_1_ok = c_rate_dis <= max_c_dis
    checks.append(make_check(
        "C5.1", "Battery continuous discharge C-rate", "hard", c5_1_ok,
        round(c_rate_dis, 3), max_c_dis, "C",
        f"Peak discharge {i_dis:.2f} A on {c_ah_real:.0f} Ah bank is {c_rate_dis:.3f} C (limit {max_c_dis:.2f} C).",
        f"Add parallel battery string (increase N_par to {n_par + 1}) or switch inverter to SUB mode."
    ))

    # C5.2 (Spec v0.2): BMS continuous discharge limit (HARD for LFP, info for non-LFP)
    bms_max_a = battery_spec.get("bms_max_dis_a", max_c_dis * c_unit) * n_par
    if chem == "LFP":
        c5_2_ok = i_dis <= bms_max_a
        checks.append(make_check(
            "C5.2", "LFP BMS continuous discharge current limit", "hard", c5_2_ok,
            round(i_dis, 2), round(bms_max_a, 1), "A",
            f"Continuous draw {i_dis:.2f} A vs BMS continuous rating {bms_max_a:.1f} A.",
            f"Increase parallel LFP modules to {n_par + 1} to share discharge current."
        ))
    else:
        checks.append(make_check(
            "C5.2", "LFP BMS continuous discharge current limit", "info", True,
            round(i_dis, 2), round(bms_max_a, 1), "A",
            f"Non-LFP bank ({chem}); BMS limit not applicable (discharge governed by C5.1).",
        ))

    # C5.3: Lead-acid parallel string balance (SOFT)
    if chem != "LFP":
        c5_3_ok = n_par <= 3
        checks.append(make_check(
            "C5.3", "Lead-acid parallel string balance", "soft", c5_3_ok,
            n_par, 3, "",
            f"{n_par} parallel lead-acid strings (max 3 recommended to prevent imbalance).",
            "Use higher-Ah tubular cells to keep parallel strings <= 3."
        ))
    else:
        checks.append(make_check(
            "C5.3", "Battery parallel string count", "info", True,
            n_par, None, "",
            f"{n_par} parallel LFP rack module(s) with BMS balancing.",
        ))

    # C5.4 (Spec v0.2): Recovery speed / recharge current (SOFT)
    c5_4_ok = i_ch_need <= i_ch_set
    checks.append(make_check(
        "C5.4", "Daily battery recharge current adequacy", "soft", c5_4_ok,
        round(i_ch_need, 2), round(i_ch_set, 2), "A",
        f"Required recharge current {i_ch_need:.2f} A vs configured charger limit {i_ch_set:.1f} A.",
        "Increase charging window, enable AC supplementary charging, or add parallel battery capacity."
    ))

    # C5.5 (Spec v0.2): Daily solar replenishment energy surplus (SOFT)
    req_replenish = load["E_bk"] / (eta_inv * eta_rt) if load["E_bk"] > 0 else 0.0
    if e_gen_day is not None:
        e_load_day = max(0.0, load["E_day"] - load["E_bk"])
        surplus_kwh = e_gen_day - e_load_day
        c5_5_ok = surplus_kwh >= req_replenish
        checks.append(make_check(
            "C5.5", "Daily solar replenishment energy surplus", "soft", c5_5_ok,
            round(surplus_kwh, 2), round(req_replenish, 2), "kWh",
            f"Daytime solar surplus {surplus_kwh:.2f} kWh vs required recharge {req_replenish:.2f} kWh.",
            "Increase PV array capacity or allow grid-assisted charging (SNU) to replenish battery daily."
        ))
    else:
        checks.append(make_check(
            "C5.5", "Daily solar replenishment energy surplus", "info", True,
            round(req_replenish, 2), round(req_replenish, 2), "kWh",
            "Daily generation not supplied to standalone battery sizing; surplus check deferred to pipeline.",
        ))

    # C5.6 (Spec v0.2): Cell symmetry & autonomy energy reserve (HARD)
    c5_6_ok = e_batt_real >= e_batt * 0.99
    checks.append(make_check(
        "C5.6", "Cell symmetry and autonomy energy reserve", "hard", c5_6_ok,
        round(e_batt_real, 2), round(e_batt, 2), "kWh",
        f"Installed bank {e_batt_real:.2f} kWh ({n_series}S{n_par}P identical units) vs required {e_batt:.2f} kWh.",
        f"Use identical brand/model/Ah/batch units and increase parallel strings to {math.ceil(c_ah_req / c_unit)}."
    ))

    # C5.7: Cold-weather LFP charging cutoff alert (SOFT — Critical Safety)
    if chem == "LFP" and city["T_min"] <= 5.0:
        c5_7_ok = False
        checks.append(make_check(
            "C5.7", "Cold-weather LFP charging safety alert", "soft", c5_7_ok,
            city["T_min"], 5.0, "C",
            f"{city['name']} design T_min is {city['T_min']} C (<= 5 C). LFP cells must NEVER be charged below 0 C.",
            "Install LFP bank in a conditioned indoor space (>5 C) or use packs with low-temp charge cutoff / internal heaters."
        ))
    else:
        checks.append(make_check(
            "C5.7", "Cold-weather LFP charging safety alert", "soft", True,
            city["T_min"], 5.0, "C",
            "No LFP sub-zero charging hazard triggered.",
        ))

    result = {
        "chemistry": chem,
        "E_batt": round(e_batt, 3),
        "E_batt_real": round(e_batt_real, 3),
        "C_Ah": round(c_ah_req, 2),
        "C_Ah_real": round(c_ah_real, 1),
        "V_bank_nom": v_bank_nom,
        "V_batt_min": v_batt_min,
        "N_series": int(n_series),
        "N_par": int(n_par),
        "N_units": int(n_units),
        "I_dis": round(i_dis, 2),
        "C_rate_dis": round(c_rate_dis, 3),
        "I_ch_need": round(i_ch_need, 2),
        "I_ch_batt_max": round(i_ch_batt_max, 2),
        "I_ch_set": round(i_ch_set, 2),
        "dod": dod,
        "eta_dis": eta_dis,
    }
    return result, checks


# =============================================================================
# STAGE 6: CABLES & PROTECTION (BOS)
# =============================================================================

def size_cables_and_protection(
    strings: dict[str, Any],
    module: dict[str, Any],
    inverter: dict[str, Any],
    battery: dict[str, Any] | None,
    lengths_m: dict[str, float],
    ampacity_table: dict[Any, dict[str, float]],
    ambient_c: float = 45.0,
    k_group: float = 0.8,
    forced_pv_cable_mm2: float | None = None,
    k_group_batt: float = 1.0,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Stage 6: Size PV DC, Battery DC, and AC cables + fuses, breakers, SPDs, RCDs."""
    for key, length in lengths_m.items():
        if not _is_finite_num(length) or length < 0:
            raise ValueError(f"Cable run length '{key}' must be a non-negative finite number.")
    if not _is_finite_num(ambient_c) or ambient_c >= 70.0:
        raise ValueError("ambient_c must be strictly less than 70 C.")

    norm_amp = _normalize_ampacity_table(ampacity_table)
    avail_cable_sizes = [sz for sz in STANDARD_CABLE_SIZES_MM2 if sz in norm_amp] or STANDARD_CABLE_SIZES_MM2
    if not norm_amp:
        raise ValueError("ampacity_table must not be empty.")

    # Thermal adjustment when ambient_c exceeds the 45 C pre-derated table baseline
    pvc_temp_adj = math.sqrt((70.0 - ambient_c) / (70.0 - 45.0)) if ambient_c > 45.0 else 1.0
    xlpe_temp_adj = math.sqrt((90.0 - ambient_c) / (90.0 - 45.0)) if ambient_c > 45.0 else 1.0

    checks: list[dict[str, Any]] = []

    # --- PV DC Cable ---
    n_p = strings.get("N_p_per_mppt", 1)
    k_bif = strings.get("k_bif", 1.0)
    i_b_pv = 1.25 * module["i_sc"] * k_bif * n_p
    l_pv = lengths_m["pv_to_inv"]
    v_mp_stc = strings["V_mp_stc_str"]
    v_mp_hot = strings["V_mp_hot_str"]
    i_mp_pv = module["i_mp"] * k_bif * n_p

    # String overcurrent fusing (IEC 62548 / F6.4)
    i_fuse_mod = module.get("max_fuse_a", 30.0)
    fuse_required = (n_p - 1) * 1.25 * module["i_sc"] > i_fuse_mod
    fuse_rating_a = _next_standard(1.5 * module["i_sc"], [15, 20, 25, 30])
    fuse_ok = (1.5 * module["i_sc"] <= fuse_rating_a <= min(2.4 * module["i_sc"], i_fuse_mod)) if fuse_required else True

    a_min_pv_vd = (2.0 * l_pv * i_mp_pv * COPPER_RESISTIVITY_70C) / (0.02 * v_mp_stc) if v_mp_stc > 0 else 4.0

    def _pv_ampacity(mm2: float) -> float:
        row = norm_amp.get(float(mm2))
        if not row:
            return 0.0
        if "pv_60c" in row:
            return row["pv_60c"] * k_group
        if "xlpe_45c" in row:
            return row["xlpe_45c"] * xlpe_temp_adj * k_group
        return 0.0

    pv_req_amp = max(i_b_pv, float(fuse_rating_a) if fuse_required else 0.0)
    if forced_pv_cable_mm2 is not None:
        pv_mm2 = float(forced_pv_cable_mm2)
    else:
        for sz in avail_cable_sizes:
            if sz < 4.0:
                continue
            if sz >= a_min_pv_vd and _pv_ampacity(sz) >= pv_req_amp:
                pv_mm2 = sz
                break
        else:
            pv_mm2 = avail_cable_sizes[-1]

    pv_iz = _pv_ampacity(pv_mm2)
    pv_dv_v = (2.0 * l_pv * i_mp_pv * COPPER_RESISTIVITY_70C) / pv_mm2
    pv_vd_stc_pct = (pv_dv_v / v_mp_stc) * 100.0
    pv_vd_hot_pct = (pv_dv_v / v_mp_hot) * 100.0
    pv_coord_ok = (i_b_pv <= pv_iz) and (not fuse_required or fuse_rating_a <= pv_iz)

    # --- Battery DC Cable ---
    bat_cable_info = None
    bat_breaker_info = None
    bat_coord_ok = True
    bat_vd_ok = True
    bat_min_mm2 = float(inverter.get("min_batt_cable_mm2", 16.0))
    bat_mm2_ok = True
    if battery is not None:
        eta_inv = inverter.get("eta_inv", 0.95)
        i_dis_inv = (inverter["p_rated_kw"] * 1000.0) / (battery["V_batt_min"] * eta_inv)
        i_b_bat = 1.25 * max(i_dis_inv, battery["I_ch_set"])
        l_bat = lengths_m["inv_to_batt"]
        a_min_bat_vd = (2.0 * l_bat * i_dis_inv * COPPER_RESISTIVITY_70C) / (0.01 * battery["V_bank_nom"])
        bat_breaker_a = _next_standard(i_b_bat, STANDARD_BREAKER_RATINGS_A)

        def _bat_ampacity(mm2: float) -> float:
            row = norm_amp.get(float(mm2))
            if not row:
                return 0.0
            if "xlpe_45c" in row:
                return row["xlpe_45c"] * xlpe_temp_adj * k_group_batt
            if "pvc_45c" in row:
                return row["pvc_45c"] * pvc_temp_adj * k_group_batt
            return 0.0

        for sz in avail_cable_sizes:
            if sz < bat_min_mm2:
                continue
            if sz >= a_min_bat_vd and _bat_ampacity(sz) >= max(i_b_bat, float(bat_breaker_a)):
                bat_mm2 = sz
                break
        else:
            bat_mm2 = avail_cable_sizes[-1]

        bat_iz = _bat_ampacity(bat_mm2)
        bat_vd_pct = ((2.0 * l_bat * i_dis_inv * COPPER_RESISTIVITY_70C) / bat_mm2) / battery["V_bank_nom"] * 100.0
        ka_rating = 25 if battery["chemistry"] == "LFP" else 10

        bat_coord_ok = (i_b_bat <= bat_breaker_a <= bat_iz)
        bat_vd_ok = bat_vd_pct <= 1.0
        bat_mm2_ok = bat_mm2 >= bat_min_mm2

        bat_cable_info = {
            "mm2": bat_mm2, "length_m": l_bat, "i_b": round(i_b_bat, 1),
            "i_z": round(bat_iz, 1), "vd_pct": round(bat_vd_pct, 2),
        }
        bat_breaker_info = {"rating_a": bat_breaker_a, "type": "DC MCCB / NH00 gS", "breaking_ka": ka_rating}

    # --- AC Cable ---
    phase = inverter.get("phase", "single_phase")
    pf_ac = 1.0 if inverter.get("topology") == "on_grid" else 0.8
    if phase == "three_phase":
        i_ac_nom = (inverter["p_rated_kw"] * 1000.0) / (math.sqrt(3) * 400.0 * pf_ac)
    else:
        i_ac_nom = (inverter["p_rated_kw"] * 1000.0) / (230.0 * pf_ac)
    i_b_ac = 1.25 * i_ac_nom
    l_ac = lengths_m["inv_to_main"]
    ac_breaker_a = _next_standard(i_b_ac, STANDARD_BREAKER_RATINGS_A)

    def _ac_ampacity(mm2: float) -> float:
        row = norm_amp.get(float(mm2))
        if not row or "pvc_45c" not in row:
            return 0.0
        return row["pvc_45c"] * pvc_temp_adj * k_group

    def _ac_vd_pct(mm2: float) -> float:
        if phase == "three_phase":
            return (math.sqrt(3) * l_ac * i_ac_nom * COPPER_RESISTIVITY_70C / mm2) / 400.0 * 100.0
        return (2.0 * l_ac * i_ac_nom * COPPER_RESISTIVITY_70C / mm2) / 230.0 * 100.0

    for sz in avail_cable_sizes:
        if sz < 2.5:
            continue
        vd_pct = _ac_vd_pct(sz)
        if vd_pct <= 3.0 and _ac_ampacity(sz) >= max(i_b_ac, float(ac_breaker_a)):
            ac_mm2 = sz
            ac_vd_pct = vd_pct
            break
    else:
        ac_mm2 = avail_cable_sizes[-1]
        ac_vd_pct = _ac_vd_pct(ac_mm2)

    ac_iz = _ac_ampacity(ac_mm2)
    ac_coord_ok = (i_b_ac <= ac_breaker_a <= ac_iz)
    ac_vd_ok = ac_vd_pct <= 3.0

    # --- Spec v0.2 Section 6 Engineering Checks (C6.1 - C6.7) ---

    # C6.1 (HARD): Conductor thermal coordination I_B <= I_n <= I_z across all circuits
    c6_1_ok = pv_coord_ok and bat_coord_ok and ac_coord_ok
    coord_parts = [f"PV {pv_mm2}mm2 (I_B={i_b_pv:.1f}A, I_z={pv_iz:.1f}A)"]
    if bat_cable_info is not None and bat_breaker_info is not None:
        coord_parts.append(
            f"Batt {bat_cable_info['mm2']}mm2 (I_B={bat_cable_info['i_b']}A <= I_n={bat_breaker_info['rating_a']}A <= I_z={bat_cable_info['i_z']}A)"
        )
    coord_parts.append(f"AC {ac_mm2}mm2 (I_B={i_b_ac:.1f}A <= I_n={ac_breaker_a}A <= I_z={ac_iz:.1f}A)")
    checks.append(make_check(
        "C6.1", "Conductor thermal coordination (I_B <= I_n <= I_z)", "hard", c6_1_ok,
        "coordinated" if c6_1_ok else "violation", "I_B <= I_n <= I_z", "A",
        "; ".join(coord_parts),
        "Increase conductor cross-section (or use parallel runs) so I_B <= breaker I_n <= derated I_z."
    ))

    # C6.2 (HARD): Voltage drop limits across all circuits (PV <= 2%, Batt <= 1%, AC <= 3%)
    pv_vd_ok = pv_vd_stc_pct <= 2.0
    c6_2_ok = pv_vd_ok and bat_vd_ok and ac_vd_ok
    vd_parts = [f"PV {pv_vd_stc_pct:.2f}% (hot {pv_vd_hot_pct:.2f}%, limit 2.0%)"]
    if bat_cable_info is not None:
        vd_parts.append(f"Batt {bat_cable_info['vd_pct']:.2f}% (limit 1.0%)")
    vd_parts.append(f"AC {ac_vd_pct:.2f}% (limit 3.0%)")
    checks.append(make_check(
        "C6.2", "Circuit voltage drop limits", "hard", c6_2_ok,
        round(pv_vd_stc_pct, 2), "PV<=2%, Batt<=1%, AC<=3%", "%",
        "; ".join(vd_parts),
        "Increase cable cross-section or shorten cable run length."
    ))

    # C6.3 (HARD): Component DC voltage rating >= N_s * V_oc_max
    v_oc_max_str = strings["V_oc_max_str"]
    if v_oc_max_str <= 550.0:
        dc_rating_v = 600
    elif v_oc_max_str <= 950.0:
        dc_rating_v = 1000
    elif v_oc_max_str <= 1200.0:
        dc_rating_v = 1200
    else:
        dc_rating_v = 1500
    c6_3_ok = dc_rating_v >= v_oc_max_str
    checks.append(make_check(
        "C6.3", "DC disconnect, fuse, and SPD voltage rating", "hard", c6_3_ok,
        dc_rating_v, round(v_oc_max_str, 2), "V",
        f"DC isolator, gPV fuse, and Type 2 DC SPD rated {dc_rating_v} V DC (>= {v_oc_max_str:.2f} V cold Voc).",
        "Select DC-certified switchgear and SPD rated >= N_s * V_oc_max."
    ))

    # C6.4 (HARD if fuse triggered): PV string overcurrent fuse coordination
    checks.append(make_check(
        "C6.4", "PV string overcurrent fuse coordination", "hard" if fuse_required else "info", fuse_ok,
        fuse_rating_a if fuse_required else 0, i_fuse_mod, "A",
        f"String gPV fuse {fuse_rating_a} A required (N_p={n_p})."
        if fuse_required else f"String fuses optional (N_p={n_p}); 2-pole DC isolator rated {dc_rating_v} V DC specified.",
        "Select gPV DC fuse between 1.5x Isc and min(2.4x Isc, module max series fuse rating)."
    ))

    # C6.5 (HARD if battery present): Battery DC terminal minimum cross-section
    if bat_cable_info is not None:
        checks.append(make_check(
            "C6.5", "Battery cable minimum terminal cross-section", "hard", bat_mm2_ok,
            bat_cable_info["mm2"], bat_min_mm2, "mm2",
            f"Battery cable {bat_cable_info['mm2']} mm2 vs inverter terminal minimum {bat_min_mm2} mm2.",
            f"Use at least {bat_min_mm2} mm2 copper cable for inverter battery terminals."
        ))
    else:
        checks.append(make_check(
            "C6.5", "Battery cable minimum terminal cross-section", "info", True,
            0.0, bat_min_mm2, "mm2",
            "On-grid topology: no battery DC circuit.",
        ))

    # C6.6 (INFO): Equipment grounding
    spd_ac_v = 440 if phase == "three_phase" else 275
    checks.append(make_check(
        "C6.6", "Earthing and DC breaking capacity check", "info", True,
        "<5 Ohm", "<5 Ohm", "Ohm",
        "Bond panel frames, structure, and Type 2 SPDs to an independent earth pit (< 5 Ohm verified on site).",
    ))

    # C6.7 (HARD): Dedicated PV DC cable minimum gauge
    c6_7_ok = pv_mm2 >= 4.0
    checks.append(make_check(
        "C6.7", "Dedicated PV DC cable minimum gauge", "hard", c6_7_ok,
        pv_mm2, 4.0, "mm2",
        f"PV DC conductor is {pv_mm2} mm2 H1Z2Z2-K / PV1-F (>= 4.0 mm2 minimum).",
        "Use dedicated dual-insulated >= 4 mm2 solar DC cable."
    ))

    result = {
        "cables": {
            "pv": {
                "mm2": pv_mm2, "length_m": l_pv, "i_b": round(i_b_pv, 1),
                "i_z": round(pv_iz, 1), "vd_pct": round(pv_vd_stc_pct, 2), "vd_hot_pct": round(pv_vd_hot_pct, 2),
            },
            "battery": bat_cable_info,
            "ac": {
                "mm2": ac_mm2, "length_m": l_ac, "i_b": round(i_b_ac, 1),
                "i_z": round(ac_iz, 1), "vd_pct": round(ac_vd_pct, 2),
            },
        },
        "protection": {
            "pv_isolator": {"rating_a": _next_standard(i_b_pv, STANDARD_BREAKER_RATINGS_A), "voltage_v": dc_rating_v, "poles": 2},
            "pv_fuse": {"required": fuse_required, "rating_a": fuse_rating_a, "voltage_v": dc_rating_v},
            "pv_spd": {"type": "Type 2 DC SPD", "ucpv_v": dc_rating_v, "secondary_roof_spd": l_pv > 10.0},
            "bat_breaker": bat_breaker_info,
            "ac_breaker": {"rating_a": ac_breaker_a, "poles": 4 if phase == "three_phase" else 2, "curve": "Type C"},
            "ac_rcd": {"sensitivity_ma": 30, "type": "Type A"},
            "ac_spd": {"type": "Type 2 AC SPD", "uc_v": spd_ac_v},
        },
    }
    return result, checks


# =============================================================================
# STAGE 7: FINANCIALS & PAYBACK (NEPRA 2026 NET BILLING)
# =============================================================================

def calc_cost_and_payback(
    strings: dict[str, Any],
    inverter: dict[str, Any],
    battery: dict[str, Any] | None,
    bos: dict[str, Any],
    prices: dict[str, Any],
    t_imp: float,
    t_exp: float,
    profile: str = "home",
    export_mode: str = "net_billing",
    escalation: float = 0.05,
    s_gen_yr: float = 0.0,
    om_rate: float = 0.01,
    e_yr_1: float = 0.0,
    e_day: float = 0.0,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Stage 7: Calculate low/high CAPEX in PKR, Year-1 savings, payback, NPV, and C7.1-C7.5."""
    if not _is_finite_num(t_imp) or not _is_finite_num(t_exp) or t_imp < 0 or t_exp < 0:
        raise ValueError("t_imp and t_exp must be finite numbers >= 0.")

    checks: list[dict[str, Any]] = []
    n_mod = strings["N_mod_final"]
    p_kwp = strings["P_pv_real_final"]
    n_batt = battery["N_units"] if battery is not None else 0

    def _pair(key: str) -> tuple[float, float, bool]:
        if key not in prices or prices[key] is None:
            return (0.0, 0.0, False)
        v = prices[key]
        if _is_finite_num(v):
            vf = float(v)
            return (vf, vf, True)
        if isinstance(v, (list, tuple)) and len(v) == 2 and _is_finite_num(v[0]) and _is_finite_num(v[1]):
            return (float(v[0]), float(v[1]), float(v[0]) <= float(v[1]))
        return (0.0, 0.0, False)

    p_mod_lo, p_mod_hi, ok_mod = _pair("panel_unit")
    p_inv_lo, p_inv_hi, ok_inv = _pair("inverter")
    p_bat_lo, p_bat_hi, ok_bat = _pair("battery_unit") if n_batt > 0 else (0.0, 0.0, True)
    p_str_lo, p_str_hi, ok_str = _pair("structure_per_kwp")
    p_bos_lo, p_bos_hi, ok_bos = _pair("bos_lump")
    p_lab_lo, p_lab_hi, ok_lab = _pair("labour")
    p_met_lo, p_met_hi, ok_met = _pair("net_meter") if export_mode not in ("zero_export", "off_grid") else (0.0, 0.0, True)

    c_cap_low = (n_mod * p_mod_lo) + p_inv_lo + (n_batt * p_bat_lo) + (p_kwp * p_str_lo) + p_bos_lo + p_lab_lo + p_met_lo
    c_cap_high = (n_mod * p_mod_hi) + p_inv_hi + (n_batt * p_bat_hi) + (p_kwp * p_str_hi) + p_bos_hi + p_lab_hi + p_met_hi
    c_cap_mid = 0.5 * (c_cap_low + c_cap_high)

    # C7.1: Component line-item validation (all active unit costs > 0 and low <= high)
    c7_1_ok = (
        ok_mod and p_mod_lo > 0
        and ok_inv and p_inv_lo > 0
        and (n_batt == 0 or (ok_bat and p_bat_lo > 0))
        and ok_str and p_str_lo > 0
        and ok_bos and p_bos_lo > 0
        and ok_lab and p_lab_lo > 0
        and (export_mode in ("zero_export", "off_grid") or (ok_met and p_met_lo > 0))
    )
    checks.append(make_check(
        "C7.1", "Equipment unit price completeness", "hard", c7_1_ok,
        round(c_cap_mid, 0), ">0 (low<=high)", "PKR",
        f"Budgetary CAPEX range: PKR {c_cap_low:,.0f} - {c_cap_high:,.0f}."
        if c7_1_ok else "One or more required price line items are missing, <= 0, or have low > high.",
        "Populate positive low/high PKR prices (low <= high) for all active BOM items."
    ))

    # C7.2: Tariff bounds
    c7_2_ok = t_imp > 0 and 0.0 <= t_exp <= t_imp
    checks.append(make_check(
        "C7.2", "Import and export tariff bounds", "hard", c7_2_ok,
        f"imp={t_imp}, exp={t_exp}", "0<=exp<=imp", "PKR/kWh",
        (f"Off-grid avoided energy rate: PKR {t_imp}/kWh (no utility export)." if export_mode == "off_grid" else f"Tariffs validated: import PKR {t_imp}/kWh, export PKR {t_exp}/kWh ({export_mode})."),
        "Ensure import tariff > 0 and export buyback rate does not exceed import tariff."
    ))

    # F7.2: Self-consumption share. Net billing and zero export use the SAME share table (the house, the panels and
    # the load are identical; zero export only removes the export credit), so zero export can never save more than
    # net billing. Off-grid has no export and no grid: its savings are capped by the energy it can really serve.
    if profile == "commercial":
        base_share = 0.85 if battery is not None else 0.70
    elif battery is None:
        base_share = 0.40
    elif battery["chemistry"] == "LFP":
        base_share = 0.70
    else:
        base_share = 0.45
    s_share = base_share
    annual_load_kwh = 365.0 * e_day if e_day > 0 else float("inf")
    annual_served_kwh = float("inf")
    if export_mode == "off_grid":
        s_share = 1.0  # no grid and no export: every kWh used replaces a kWh bought (capped below when the load is known)
    if export_mode == "off_grid" and e_day > 0:
        # Daytime load served directly by the array + what the battery can deliver in one cycle per day.
        f_day = 0.70 if profile == "commercial" else 0.40
        is_lfp = battery is not None and battery["chemistry"] == "LFP"
        usable_batt_day = 0.0
        if battery is not None:
            dod = float(battery.get("dod", 0.80 if is_lfp else 0.50))
            eta_dis = float(battery.get("eta_dis", 0.97 if is_lfp else 0.85))
            usable_batt_day = float(battery.get("E_batt_real", 0.0)) * dod * eta_dis * float(inverter.get("eta_inv", 0.95))
        served_day = min(e_day, f_day * e_day + usable_batt_day)
        annual_served_kwh = 365.0 * served_day
        s_share = served_day / e_day

    if export_mode != "off_grid" and e_day > 0:
        e_yr_1_est = e_yr_1 if e_yr_1 > 0 else (365.0 * p_kwp * 4.5 * 0.95)
        s_share = min(base_share, annual_load_kwh / e_yr_1_est)  # report the share actually used when the load cap binds

    # F7.3 - F7.5: Annual savings & 25-year cashflow
    c_om = max(12000.0, om_rate * c_cap_mid)
    e_yr_base = e_yr_1 if e_yr_1 > 0 else (365.0 * p_kwp * 4.5 * 0.95)

    s_1 = 0.0
    cum_savings = 0.0
    cum_outlay = c_cap_mid
    pb_lifetime: float | None = None
    pb_escalated: float | None = None
    npv_25 = -c_cap_mid
    discount = 0.12

    for yr in range(1, 26):
        e_yr_n = e_yr_base * ((1.0 - 0.005) ** (yr - 1))
        if export_mode == "off_grid":
            e_self, e_exp = min(e_yr_n, annual_served_kwh), 0.0
        else:
            e_self = min(base_share * e_yr_n, annual_load_kwh)
            e_exp = (e_yr_n - e_self) if export_mode == "net_billing" else 0.0
        s_n = e_self * t_imp * ((1.0 + escalation) ** (yr - 1)) + e_exp * t_exp + s_gen_yr - c_om
        if yr == 1:
            s_1 = s_n
        repl = 0.0
        if battery is not None:
            if battery["chemistry"] != "LFP" and yr in (4, 8, 12, 16, 20, 24):
                repl += n_batt * 0.5 * (p_bat_lo + p_bat_hi)
            elif battery["chemistry"] == "LFP" and yr in (10, 20):
                repl += n_batt * 0.5 * (p_bat_lo + p_bat_hi)
        if yr in (11, 22):
            repl += 0.5 * (p_inv_lo + p_inv_hi)
        prev_cum = cum_savings
        cum_savings += s_n
        if pb_escalated is None and s_n > 0 and cum_savings >= c_cap_mid:
            frac = (c_cap_mid - prev_cum) / s_n
            pb_escalated = round((yr - 1) + max(0.0, min(1.0, frac)), 2)
        cum_outlay += repl
        if pb_lifetime is None and cum_savings >= cum_outlay:
            pb_lifetime = float(yr)
        npv_25 += (s_n - repl) / ((1.0 + discount) ** yr)

    raw_pb_flat = (c_cap_mid / s_1) if s_1 > 0 else None
    pb_flat: float | None = round(raw_pb_flat, 2) if (raw_pb_flat is not None and raw_pb_flat <= 25.0) else None
    pb_simple: float | None = pb_flat

    # C7.3: Simple payback viability (<= 25.0 years consistent with PB_flat)
    c7_3_ok = pb_simple is not None and pb_simple <= 25.0
    if pb_simple is not None:
        c7_3_msg = f"Simple payback is {pb_simple:.1f} years (lifetime payback: {pb_lifetime or '>25'} years)."
    elif s_1 > 0:
        c7_3_msg = "Simple payback is longer than 25 years (exceeds 25-year system lifetime)."
    else:
        c7_3_msg = "Simple payback cannot be computed because Year-1 net savings <= 0."
    checks.append(make_check(
        "C7.3", "Economic payback viability", "soft", c7_3_ok,
        pb_simple, 25.0, "years",
        c7_3_msg,
        "Review tariff inputs, system oversizing, or battery cost."
    ))

    # C7.4: Price baseline date metadata (no invented default date)
    price_date = prices.get("as_of_date")
    checks.append(make_check(
        "C7.4", "Price baseline date metadata", "info", bool(price_date),
        price_date or "missing", "YYYY-MM-DD", "",
        f"Market prices referenced as of {price_date} (PKR budgetary estimate)."
        if price_date else "Price baseline date missing from prices dictionary.",
        "Include 'as_of_date' in prices dictionary."
    ))

    # C7.5: Positive first-year savings (HARD)
    c7_5_ok = s_1 > 0
    checks.append(make_check(
        "C7.5", "Positive Year-1 net annual savings", "hard", c7_5_ok,
        round(s_1, 0), ">0", "PKR",
        f"Estimated Year-1 net savings: PKR {s_1:,.0f}/year.",
        "System O&M exceeds energy savings; reduce oversizing or verify tariffs."
    ))

    capex_breakdown = {
        "panels": {"label": "Solar PV Modules", "qty": int(n_mod), "unit": "panels", "low": round(n_mod * p_mod_lo, 0), "high": round(n_mod * p_mod_hi, 0)},
        "inverter": {"label": "Inverter", "qty": 1, "unit": "unit", "low": round(p_inv_lo, 0), "high": round(p_inv_hi, 0)},
        "battery": {"label": "Battery Bank", "qty": int(n_batt), "unit": "units", "low": round(n_batt * p_bat_lo, 0), "high": round(n_batt * p_bat_hi, 0)},
        "structure": {"label": "Mounting Structure", "qty": round(p_kwp, 2), "unit": "kWp", "low": round(p_kwp * p_str_lo, 0), "high": round(p_kwp * p_str_hi, 0)},
        "bos": {"label": "BOS, Cables, Breakers & Earthing", "qty": 1, "unit": "lump", "low": round(p_bos_lo, 0), "high": round(p_bos_hi, 0)},
        "labour": {"label": "Installation & Commissioning", "qty": 1, "unit": "lump", "low": round(p_lab_lo, 0), "high": round(p_lab_hi, 0)},
        "net_meter": {"label": "Green Meter / Net-Billing Dossier", "qty": 1 if export_mode not in ("zero_export", "off_grid") else 0, "unit": "lump", "low": round(p_met_lo, 0), "high": round(p_met_hi, 0)},
    }

    irr_approx = round((s_1 / c_cap_mid) * 100.0, 1) if c_cap_mid > 0 and s_1 > 0 else 0.0
    result = {
        "C_cap_low": round(c_cap_low, 0),
        "C_cap_high": round(c_cap_high, 0),
        "capex_breakdown": capex_breakdown,
        "S_1": round(s_1, 0),
        "S_1_flat": round(s_1, 0),
        "S_1_escalated": round(s_1, 0),
        "PB_flat": pb_flat,
        "PB_escalated": pb_escalated,
        "PB_simple": pb_simple,
        "PB_label": "indicative",
        "PB_lifetime": pb_lifetime,
        "NPV_25": round(npv_25, 0),
        "IRR": irr_approx,
        "self_consumption_share": s_share,
        "price_as_of": price_date,
    }
    return result, checks


# =============================================================================
# STAGE 8: HYBRID INVERTER SETTINGS CARD
# =============================================================================

def build_inverter_settings(
    inverter: dict[str, Any],
    battery: dict[str, Any] | None,
    use_case: str,
    export_approved: bool,
    approved_kw: float = 0.0,
    bms_comms: bool = False,
    h_grid: float = 6.0,
    e_bk_kwh: float = 0.0,
    system_mode: str = "hybrid",
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Stage 8: Generate Voltronic/Axpert settings matrix and run C8.1-C8.6."""
    if export_approved and approved_kw <= 0:
        raise ValueError("approved_kw must be > 0 when export_approved is True.")

    checks: list[dict[str, Any]] = []
    export_limit_w = int(min(inverter["p_rated_kw"], approved_kw) * 1000) if export_approved else 0

    if battery is None:
        checks.append(make_check(
            "C8.1", "On-grid export mode", "info", True,
            "Grid-Tie", "Grid-Tie", "",
            "Grid-tied inverter; battery voltage settings not applicable.",
        ))
        c8_5_ok = (export_limit_w == 0) if not export_approved else (export_limit_w <= int(approved_kw * 1000))
        checks.append(make_check(
            "C8.5", "Grid export power clamping", "hard", c8_5_ok,
            export_limit_w, int(approved_kw * 1000), "W",
            f"Export power limit set to {export_limit_w} W (export_approved={export_approved}).",
        ))
        model_name = inverter.get("selected_model") or inverter.get("model", "this inverter")
        return {
            "output_source_priority": "GRID_TIE",
            "charger_source_priority": "N/A",
            "bulk_chg_v": 0.0,
            "float_chg_v": 0.0,
            "low_dc_cutoff_v": 0.0,
            "back_to_grid_v": 0.0,
            "back_to_batt_v": 0.0,
            "max_chg_curr_a": 0.0,
            "max_ac_chg_curr_a": 0.0,
            "export_power_limit_w": export_limit_w,
            "settings_profile": "generic",
            "settings_card": {
                "brand_map": False,
                "note": (
                    f"Follow the manufacturer manual for {model_name}; "
                    f"recommended values: work mode GRID_TIE, export power limit {export_limit_w} W."
                ),
                "recommended_values": {
                    "work_mode": "GRID_TIE",
                    "export_power_limit_w": export_limit_w,
                },
            },
            "voltronic_program_map": {},
        }, checks

    chem = _normalize_chemistry(battery.get("chemistry"))
    if chem not in VALID_CHEMISTRIES:
        raise ValueError(f"Unsupported battery chemistry '{battery.get('chemistry')}' in Stage 8.")

    v_bank_nom = float(battery.get("V_bank_nom", inverter.get("v_sys", 48.0)))
    scale = (v_bank_nom / 12.8) if chem == "LFP" else (v_bank_nom / 12.0)

    is_off_grid = (system_mode == "off_grid")
    if is_off_grid:
        out_prio = "SBU"
        chg_prio = "OSO"
    elif use_case == "minimize_bill" and chem == "LFP":
        out_prio = "SBU"
        chg_prio = "CSO"
    elif use_case == "maximize_backup":
        out_prio = "SUB"
        chg_prio = "SNU" if h_grid < 12.0 else "CSO"
    else:
        out_prio = "SUB"
        chg_prio = "CSO"

    if chem == "LFP":
        bulk_v = round(14.0 * scale, 2)
        float_v = round(13.5 * scale, 2)
        cutoff_v = round(12.0 * scale, 2)
        abs_min_v = round(10.0 * scale, 2)  # 2.50 V/cell absolute minimum
        bulk_bounds = (round(13.8 * scale, 2), round(14.6 * scale, 2))
        back_grid_v = round(12.5 * scale, 2)
        back_batt_v = round(13.25 * scale, 2)
        eq_enabled = False
        eq_v = 0.0
        prog_05 = "LIB" if bms_comms else "USE"
    elif chem in ("AGM", "GEL"):
        bulk_v = round((14.4 if chem == "AGM" else 14.1) * scale, 2)
        float_v = round((13.6 if chem == "AGM" else 13.7) * scale, 2)
        cutoff_v = round(11.0 * scale, 2)
        abs_min_v = round(10.5 * scale, 2)
        bulk_bounds = (round(14.0 * scale, 2), round(14.7 * scale, 2))
        back_grid_v = round(11.8 * scale, 2)
        back_batt_v = round(13.2 * scale, 2)
        eq_enabled = False
        eq_v = 0.0
        prog_05 = "AGM"
    else:
        # Tall tubular flooded lead-acid
        bulk_v = round(14.4 * scale, 2)
        float_v = round(13.6 * scale, 2)
        cutoff_v = round(11.0 * scale, 2)
        abs_min_v = round(10.5 * scale, 2)
        bulk_bounds = (round(14.2 * scale, 2), round(14.8 * scale, 2))
        back_grid_v = round(11.8 * scale, 2)
        back_batt_v = round(13.2 * scale, 2)
        eq_enabled = True
        eq_v = round(15.0 * scale, 2)
        prog_05 = "FLD"

    max_chg_a = round(float(battery["I_ch_set"]), 2)
    i_ch_inv_max = float(inverter.get("max_chg_curr_a", max_chg_a))
    i_ch_batt_max = float(battery.get("I_ch_batt_max", max_chg_a))
    chg_ceiling = min(i_ch_batt_max, i_ch_inv_max)
    max_ac_chg_a = 0.0 if is_off_grid else round(min(max_chg_a, float(inverter.get("max_ac_chg_curr_a", max_chg_a))), 2)
    if is_off_grid:
        back_grid_v = 0.0
        back_batt_v = 0.0

    is_voltronic = (
        inverter.get("settings_profile") == "voltronic_prog"
        and inverter.get("phase") == "single_phase"
        and inverter.get("topology", "hybrid") != "on_grid"
    )
    settings_profile = "voltronic_prog" if is_voltronic else "generic"

    # Spec v0.2 Section 8.4 Engineering Checks (C8.1 - C8.6)
    # C8.1: Low-voltage disconnect strictly exceeds manufacturer absolute minimum
    c8_1_ok = (cutoff_v > abs_min_v) if is_off_grid else ((cutoff_v > abs_min_v) and (cutoff_v < back_grid_v < back_batt_v))
    if is_off_grid:
        c8_1_msg = (
            f"Prog 29 cutoff={cutoff_v} V (> {abs_min_v} V abs min); off-grid mode (Prog 12/13 N/A)."
            if is_voltronic else
            f"Low-DC cutoff={cutoff_v} V (> {abs_min_v} V abs min); off-grid standalone mode (no grid transfer)."
        )
    else:
        c8_1_msg = (
            f"Prog 29 cutoff={cutoff_v} V (> {abs_min_v} V abs min), Prog 12={back_grid_v} V, Prog 13={back_batt_v} V."
            if is_voltronic else
            f"Low-DC cutoff={cutoff_v} V (> {abs_min_v} V abs min), back-to-grid={back_grid_v} V, back-to-battery={back_batt_v} V."
        )
    checks.append(make_check(
        "C8.1",
        "Low-DC cutoff margin (Prog 29)" if is_voltronic else "Low-DC cutoff margin",
        "hard", c8_1_ok, cutoff_v, f">{abs_min_v}", "V",
        c8_1_msg,
        "Raise Prog 29 above battery absolute minimum discharge voltage."
        if is_voltronic else "Raise low-DC cutoff above battery absolute minimum discharge voltage."
    ))

    # C8.2: Bulk absorption voltage within chemistry tolerance bounds
    c8_2_ok = (float_v < bulk_v) and (bulk_bounds[0] <= bulk_v <= bulk_bounds[1])
    checks.append(make_check(
        "C8.2",
        "Bulk absorption voltage bounds (Prog 26)" if is_voltronic else "Bulk absorption voltage bounds",
        "hard", c8_2_ok, bulk_v, f"{bulk_bounds[0]}-{bulk_bounds[1]}", "V",
        (
            f"Prog 26 bulk={bulk_v} V, Prog 27 float={float_v} V ({chem}, bounds {bulk_bounds[0]}-{bulk_bounds[1]} V)."
            if is_voltronic else
            f"Bulk voltage={bulk_v} V, float voltage={float_v} V ({chem}, bounds {bulk_bounds[0]}-{bulk_bounds[1]} V)."
        ),
        "Adjust Prog 26 bulk voltage within chemistry datasheet bounds."
        if is_voltronic else "Adjust bulk absorption voltage within chemistry datasheet bounds."
    ))

    # C8.3: Equalization disabled for sealed LFP / AGM / Gel
    c8_3_ok = (not eq_enabled) if chem in ("LFP", "AGM", "GEL") else True
    checks.append(make_check(
        "C8.3",
        "Equalization safety for sealed chemistry (Prog 30)" if is_voltronic else "Equalization safety for sealed chemistry",
        "hard", c8_3_ok, "Enabled" if eq_enabled else "Disabled", "Disabled for LFP/AGM/Gel", "",
        (
            f"Prog 30 equalization is {'Enabled (' + str(eq_v) + ' V, 30d/60m)' if eq_enabled else 'Disabled'}."
            if is_voltronic else
            f"Battery equalization is {'Enabled (' + str(eq_v) + ' V, 30d/60m)' if eq_enabled else 'Disabled'}."
        ),
        "Disable Prog 30 equalization for LFP, AGM, and Gel batteries."
        if is_voltronic else "Disable battery equalization for LFP, AGM, and Gel batteries."
    ))

    # C8.4: Charging ceiling vs BOTH battery and inverter limits
    c8_4_ok = 0.0 < max_chg_a <= chg_ceiling + 1e-6
    checks.append(make_check(
        "C8.4",
        "Max charge current envelope (Prog 02)" if is_voltronic else "Max charge current envelope",
        "hard", c8_4_ok, max_chg_a, round(chg_ceiling, 2), "A",
        (
            f"Prog 02 max charge current {max_chg_a} A vs min(battery {i_ch_batt_max:.1f} A, inverter {i_ch_inv_max:.1f} A) = {chg_ceiling:.1f} A."
            if is_voltronic else
            f"Max charge current {max_chg_a} A vs min(battery {i_ch_batt_max:.1f} A, inverter {i_ch_inv_max:.1f} A) = {chg_ceiling:.1f} A."
        ),
        f"Lower Prog 02 to <= {chg_ceiling:.1f} A."
        if is_voltronic else f"Lower max charge current setting to <= {chg_ceiling:.1f} A."
    ))

    # C8.5: Grid export regulatory clamping
    if is_off_grid:
        checks.append(make_check(
            "C8.5", "Grid export regulatory clamping", "info", True,
            0, 0, "W",
            "Off-grid standalone system: no utility grid export path (export = 0 W).",
        ))
    else:
        c8_5_ok = (export_limit_w == 0) if not export_approved else (export_limit_w <= int(approved_kw * 1000))
        checks.append(make_check(
            "C8.5", "Grid export regulatory clamping", "hard", c8_5_ok,
            export_limit_w, int(approved_kw * 1000), "W",
            f"Grid export clamped to {export_limit_w} W (export_approved={export_approved}).",
            "Disable export (0 W) until bidirectional DISCO meter is installed and approved."
        ))

    # C8.6: Lithium closed-loop BMS COM protocol alignment
    if chem == "LFP" and bms_comms:
        c8_6_ok = prog_05 in ("LIB", "PYL", "BMS")
        checks.append(make_check(
            "C8.6", "BMS communication protocol alignment", "hard", c8_6_ok,
            prog_05, "LIB/PYL/BMS", "",
            (
                f"Closed-loop BMS enabled: Prog 05 set to {prog_05} (verify CAN/RS485 pinout)."
                if is_voltronic else
                f"Closed-loop BMS enabled: battery mode set to {prog_05} (verify CAN/RS485 pinout)."
            ),
            "Set Prog 05 to LIB/PYL/BMS and verify inverter-to-BMS COM cable pinout."
            if is_voltronic else "Select lithium BMS mode and verify inverter-to-BMS COM cable pinout."
        ))
    else:
        checks.append(make_check(
            "C8.6", "BMS communication protocol alignment", "info", True,
            prog_05, "USE/FLD/AGM", "",
            (
                f"Open-loop voltage control active (Prog 05 = {prog_05})."
                if is_voltronic else
                f"Open-loop voltage control active (battery mode = {prog_05})."
            ),
        ))

    prog_map = {
        "Prog 01 (Output Priority)": out_prio,
        "Prog 02 (Max Total Charge Current)": f"{max_chg_a} A",
        "Prog 03 (AC Input Range)": "UPS" if use_case == "ups_mode" else "APL",
        "Prog 05 (Battery Type)": prog_05,
        "Prog 06 (Auto Restart on Over-Temperature)": "ETE (Enabled)",
        "Prog 07 (Auto Restart on Overload)": "EOL (Enabled)",
        "Prog 11 (Max Utility Charge Current)": "0 A (Off-Grid)" if is_off_grid else f"{max_ac_chg_a} A",
        "Prog 12 (Back to Grid Voltage)": "N/A (Off-Grid)" if is_off_grid else f"{back_grid_v} V",
        "Prog 13 (Back to Battery Voltage)": "N/A (Off-Grid)" if is_off_grid else f"{back_batt_v} V",
        "Prog 16 (Charger Source Priority)": "OSO (Only Solar)" if is_off_grid else chg_prio,
        "Prog 26 (Bulk / Absorption Voltage)": f"{bulk_v} V",
        "Prog 27 (Floating Charge Voltage)": f"{float_v} V",
        "Prog 29 (Low DC Cut-off Voltage)": f"{cutoff_v} V",
        "Prog 30 (Battery Equalization)": "Enabled" if eq_enabled else "Disabled",
    }
    if eq_enabled:
        prog_map["Prog 31 (Equalization Voltage)"] = f"{eq_v} V"
        prog_map["Prog 33 (Equalization Interval)"] = "30 Days"
        prog_map["Prog 35 (Equalization Duration)"] = "60 min"

    model_name = inverter.get("selected_model") or inverter.get("model", "this inverter")
    if settings_profile == "voltronic_prog":
        settings_card: dict[str, Any] = {
            "brand_map": True,
            "profile": "voltronic_prog",
            "program_map": prog_map,
        }
        out_prog_map = prog_map
    else:
        rec_vals = {
            "work_mode": out_prio,
            "charger_source_priority": chg_prio,
            "bulk_chg_v": bulk_v,
            "float_chg_v": float_v,
            "low_dc_cutoff_v": cutoff_v,
            "max_chg_curr_a": max_chg_a,
            "export_power_limit_w": export_limit_w,
            "equalization": f"Enabled ({eq_v} V)" if eq_enabled else "Disabled",
        }
        settings_card = {
            "brand_map": False,
            "note": (
                f"Follow the manufacturer manual for {model_name}; recommended values: "
                f"work mode {out_prio}, bulk {bulk_v} V, float {float_v} V, "
                f"low cutoff {cutoff_v} V, max charge {max_chg_a} A, "
                f"export limit {export_limit_w} W."
            ),
            "recommended_values": rec_vals,
        }
        out_prog_map = {}

    return {
        "output_source_priority": out_prio,
        "charger_source_priority": chg_prio,
        "bulk_chg_v": bulk_v,
        "float_chg_v": float_v,
        "low_dc_cutoff_v": cutoff_v,
        "back_to_grid_v": back_grid_v,
        "back_to_batt_v": back_batt_v,
        "max_chg_curr_a": max_chg_a,
        "max_ac_chg_curr_a": max_ac_chg_a,
        "export_power_limit_w": export_limit_w,
        "settings_profile": settings_profile,
        "settings_card": settings_card,
        "voltronic_program_map": out_prog_map,
    }, checks


# =============================================================================
# ORCHESTRATOR: 8-STAGE DETERMINISTIC PIPELINE WITH AUTO-REMEDIATION
# =============================================================================

def _replace_check(checks: list[dict[str, Any]], new_check: dict[str, Any]) -> None:
    for idx, c in enumerate(checks):
        if c["id"] == new_check["id"]:
            checks[idx] = new_check
            return
    checks.append(new_check)


def run_design_pipeline(
    *,
    city: dict[str, Any],
    module: dict[str, Any],
    inverter_catalog: list[dict[str, Any]],
    battery_spec: dict[str, Any] | None,
    ampacity_table: dict[Any, dict[str, float]],
    prices: dict[str, Any],
    t_imp: float,
    t_exp: float,
    appliances: list[dict[str, Any]] | None = None,
    bill_kwh_month: float | None = None,
    bill_kwh_year: float | None = None,
    h_bk: float = 4.0,
    k_c: float = 0.7,
    sanctioned_load_kw: float | None = None,
    system_mode: str = "hybrid",
    grid_status: str = "frequent_outages",
    backup_needed: bool = True,
    export_wanted: bool = True,
    connection_phase: str = "single_phase",
    whole_house_backup: bool = True,
    a_roof_m2: float | None = None,
    f_off: float = 1.0,
    k_soil: float = 0.95,
    k_bif: float = 1.0,
    work_mode: str = "SBU",
    use_case: str = "minimize_bill",
    export_approved: bool = False,
    approved_kw: float = 0.0,
    bms_comms: bool = False,
    h_grid: float = 6.0,
    profile: str = "home",
    lengths_m: dict[str, float] | None = None,
    ambient_c: float = 45.0,
    forced_n_s: int | None = None,
    forced_n_strings: int | None = None,
    forced_n_par: int | None = None,
    forced_pv_cable_mm2: float | None = None,
    auto_fix: bool = True,
) -> dict[str, Any]:
    """
    Execute Stages 1-8 with upfront completeness gating and up to 3 deterministic
    auto-remediation cycles.

    Returns:
        {"status": "ok" | "needs_input" | "hard_fail",
         "design": dict | None, "checks": list[dict], "fixes_applied": list[dict],
         "missing_inputs": list[str] (when status == "needs_input")}
    """
    # Normalize physically contradictory mode flags
    effective_grid_status = "off_grid" if system_mode == "off_grid" else grid_status
    effective_export_wanted = False if system_mode == "off_grid" else bool(export_wanted)
    effective_backup_needed = True if system_mode == "off_grid" else (False if system_mode == "on_grid" else bool(backup_needed))

    missing_inputs = _collect_missing_inputs(
        city=city,
        module=module,
        inverter_catalog=inverter_catalog,
        battery_spec=battery_spec,
        ampacity_table=ampacity_table,
        prices=prices,
        lengths_m=lengths_m,
        system_mode=system_mode,
        backup_needed=effective_backup_needed,
        export_wanted=effective_export_wanted,
        sanctioned_load_kw=sanctioned_load_kw,
    )
    required_notes: list[str] = []
    if (
        isinstance(battery_spec, dict)
        and (system_mode in ("hybrid", "off_grid") or effective_backup_needed)
        and _normalize_chemistry(battery_spec.get("chemistry")) == "LFP"
        and isinstance(city, dict)
        and _is_finite_num(city.get("T_min"))
        and float(city["T_min"]) <= 5.0
    ):
        required_notes.append(COLD_LFP_REQUIRED_NOTE)

    if missing_inputs:
        return {
            "status": "needs_input",
            "missing_inputs": missing_inputs,
            "primary_blocker": None,
            "other_issues": [],
            "required_notes": list(required_notes),
            "design": None,
            "checks": [],
            "fixes_applied": [],
        }

    effective_export_approved = bool(export_approved) if effective_export_wanted else False
    effective_approved_kw = float(approved_kw) if effective_export_approved else 0.0

    lengths = dict(lengths_m)  # type: ignore[arg-type]
    fixes_applied: list[dict[str, Any]] = []

    cur_forced_n_s = forced_n_s
    cur_forced_n_strings = forced_n_strings
    cur_forced_n_par = forced_n_par
    cur_forced_pv_mm2 = forced_pv_cable_mm2

    load_res: dict[str, Any] | None = None
    pv_res: dict[str, Any] | None = None
    inv_res: dict[str, Any] | None = None
    str_res: dict[str, Any] | None = None
    bat_res: dict[str, Any] | None = None
    bos_res: dict[str, Any] | None = None
    fin_res: dict[str, Any] | None = None
    set_res: dict[str, Any] | None = None
    all_checks: list[dict[str, Any]] = []

    try:
        for cycle in range(4):
            all_checks = []

            # Stage 1
            load_res, c1 = calc_load(
                appliances=appliances,
                bill_kwh_month=bill_kwh_month,
                bill_kwh_year=bill_kwh_year,
                h_bk=h_bk,
                k_c=k_c,
                sanctioned_load_kw=sanctioned_load_kw,
                system_mode=system_mode,
            )
            all_checks.extend(c1)

            # Stop early if Stage 1 load inputs are invalid (C1.1 hard fail)
            if any(c["id"] == "C1.1" and not c["passed"] for c in c1):
                return {
                    "status": "hard_fail",
                    "required_notes": list(required_notes),
                    "design": {"load": load_res},
                    "checks": all_checks,
                    "fixes_applied": fixes_applied,
                }

            # Stage 2
            bat_chem = battery_spec["chemistry"] if (battery_spec is not None and effective_backup_needed) else None
            pv_res, c2 = size_pv_array(
                load=load_res,
                city=city,
                module=module,
                system_type=system_mode,
                battery_chem=bat_chem,
                f_off=f_off,
                k_soil=k_soil,
                a_roof_m2=a_roof_m2,
                sanctioned_load_kw=sanctioned_load_kw,
                export_enabled=effective_export_wanted,
            )
            all_checks.extend(c2)

            # Stage 3
            bat_v_nom = float(battery_spec["v_nom"]) if (isinstance(battery_spec, dict) and effective_backup_needed and _is_finite_num(battery_spec.get("v_nom"))) else None
            inv_res, c4 = select_inverter(
                load=load_res,
                pv=pv_res,
                inverter_catalog=inverter_catalog,
                grid_status=effective_grid_status,
                backup_needed=effective_backup_needed,
                export_wanted=effective_export_wanted,
                connection_phase=connection_phase,
                sanctioned_load_kw=sanctioned_load_kw,
                whole_house_backup=whole_house_backup,
                system_mode=system_mode,
                battery_v_nom=bat_v_nom,
            )
            all_checks.extend(c4)

            # Stage 4
            n_mod_before_str = pv_res["N_mod"]
            str_res, c3 = size_strings(
                pv=pv_res,
                module=module,
                inverter=inv_res,
                city=city,
                k_bif=k_bif,
                forced_n_s=cur_forced_n_s,
                forced_n_strings=cur_forced_n_strings,
            )
            all_checks.extend(c3)

            # Coupling constraint: update PV outputs and re-evaluate C2.1, C2.2, C2.3, C4.3 on N_mod_final
            pv_res["N_mod"] = str_res["N_mod_final"]
            pv_res["P_pv_real"] = str_res["P_pv_real_final"]
            pv_res["E_yr_1"] = round(365.0 * pv_res["P_pv_real"] * pv_res.get("Y_annual_used", pv_res["Y_city_used"]) * pv_res["k_soil"], 1)
            pv_res["A_need"] = round(pv_res["k_tilt"] * pv_res["N_mod"] * module["area_m2"], 2)

            # Re-evaluate C2.1 (roof area) on N_mod_final
            if a_roof_m2 is not None:
                c2_1_ok = pv_res["A_need"] <= a_roof_m2
                _replace_check(all_checks, make_check(
                    "C2.1", "Roof area physical constraint", "hard", c2_1_ok,
                    pv_res["A_need"], a_roof_m2, "m2",
                    f"Final array ({pv_res['N_mod']} panels) requires {pv_res['A_need']:.1f} m2 vs available {a_roof_m2:.1f} m2.",
                    "Reduce panel count, use higher-efficiency modules, or lower offset target."
                ))

            # Re-evaluate C2.2 using selected inverter AC rating (Spec v0.2)
            if effective_export_wanted and sanctioned_load_kw is not None:
                c2_2_ok = inv_res["p_rated_kw"] <= sanctioned_load_kw
                _replace_check(all_checks, make_check(
                    "C2.2", "Sanctioned load compliance for export", "hard", c2_2_ok,
                    round(inv_res["p_rated_kw"], 2), sanctioned_load_kw, "kW",
                    f"Selected inverter ({inv_res['p_rated_kw']:.2f} kW AC) fits within {sanctioned_load_kw:.1f} kW sanctioned load."
                    if c2_2_ok else f"Selected inverter ({inv_res['p_rated_kw']:.2f} kW AC) exceeds {sanctioned_load_kw:.1f} kW sanctioned load under NEPRA 2026 1.0x export cap.",
                    "Option A: Cap export inverter at sanctioned load; Option B: Switch to zero-export hybrid; Option C: Apply for DISCO sanctioned load / 3-phase upgrade."
                ))

            # Re-evaluate C2.3 (generation-to-load ratio) on N_mod_final
            gen_ratio = pv_res["E_yr_1"] / (365.0 * load_res["E_day"]) if load_res["E_day"] > 0 else 0.0
            _replace_check(all_checks, make_check(
                "C2.3", "Annual generation-to-load ratio", "soft", 0.8 <= gen_ratio <= 1.3,
                round(gen_ratio, 2), "0.8-1.3", "",
                f"Year-1 generation covers {gen_ratio*100:.0f}% of annual load ({pv_res['E_yr_1']:.0f} kWh/yr).",
                "Adjust offset factor f_off or panel count if oversizing/undersizing is unintended."
            ))

            # Re-evaluate C4.3 (array DC power vs inverter P_pv_max) on N_mod_final
            p_pv_final_w = pv_res["P_pv_real"] * 1000.0
            _replace_check(all_checks, make_check(
                "C4.3", "PV array power vs inverter P_pv_max", "hard", p_pv_final_w <= inv_res["p_pv_max"],
                p_pv_final_w, inv_res["p_pv_max"], "W",
                f"Final PV array {p_pv_final_w:.0f} W vs inverter max PV input {inv_res['p_pv_max']:.0f} W.",
                "Reduce panel count or select an inverter with higher PV input capacity."
            ))

            # Stage 5
            if system_mode == "on_grid" and not effective_backup_needed:
                bat_res = None
            else:
                bat_res, c5 = size_battery(
                    load=load_res,
                    inverter=inv_res,
                    battery_spec=battery_spec,  # type: ignore[arg-type]
                    city=city,
                    work_mode=work_mode,
                    n_aut=2 if system_mode == "off_grid" else 1,
                    forced_n_par=cur_forced_n_par,
                    e_gen_day=pv_res["E_yr_1"] / 365.0,
                )
                all_checks.extend(c5)

            # Stage 6
            bos_res, c6 = size_cables_and_protection(
                strings=str_res,
                module=module,
                inverter=inv_res,
                battery=bat_res,
                lengths_m=lengths,
                ampacity_table=ampacity_table,
                ambient_c=ambient_c,
                forced_pv_cable_mm2=cur_forced_pv_mm2,
            )
            all_checks.extend(c6)

            # Stage 7
            export_mode = "off_grid" if system_mode == "off_grid" else ("zero_export" if not effective_export_wanted else "net_billing")
            fin_res, c7 = calc_cost_and_payback(
                strings=str_res,
                inverter=inv_res,
                battery=bat_res,
                bos=bos_res,
                prices=prices,
                t_imp=t_imp,
                t_exp=t_exp,
                profile=profile,
                export_mode=export_mode,
                e_yr_1=pv_res["E_yr_1"],
                e_day=load_res["E_day"],
            )
            all_checks.extend(c7)

            # Stage 8
            set_res, c8 = build_inverter_settings(
                inverter=inv_res,
                battery=bat_res,
                use_case=use_case,
                export_approved=effective_export_approved,
                approved_kw=effective_approved_kw,
                bms_comms=bms_comms,
                h_grid=h_grid,
                e_bk_kwh=load_res["E_bk"],
                system_mode=system_mode,
            )
            all_checks.extend(c8)

            hard_fails = [c for c in all_checks if c["severity"] == "hard" and not c["passed"]]
            if not hard_fails:
                return {
                    "status": "ok",
                    "required_notes": required_notes,
                    "design": {
                        "load": load_res,
                        "pv": pv_res,
                        "inverter": inv_res,
                        "strings": str_res,
                        "battery": bat_res,
                        "bos": bos_res,
                        "financials": fin_res,
                        "settings": set_res,
                    },
                    "checks": all_checks,
                    "fixes_applied": fixes_applied,
                }

            fail_ids = {c["id"] for c in hard_fails}

            # Regulatory / contractual blockers require explicit user choice -> needs_input
            if fail_ids.intersection({"C2.2", "C4.4", "C4.7"}):
                primary_blocker = next(
                    (cid for cid in REGULATORY_BLOCKER_PRIORITY if cid in fail_ids),
                    None,
                )
                other_issues: list[str] = []
                for c in hard_fails:
                    cid = c["id"]
                    if cid != primary_blocker and cid not in other_issues:
                        other_issues.append(cid)
                return {
                    "status": "needs_input",
                    "primary_blocker": primary_blocker,
                    "other_issues": other_issues,
                    "required_notes": required_notes,
                    "design": {
                        "load": load_res,
                        "pv": pv_res,
                        "inverter": inv_res,
                        "strings": str_res,
                        "battery": bat_res,
                        "bos": bos_res,
                        "financials": fin_res,
                        "settings": set_res,
                    },
                    "checks": all_checks,
                    "fixes_applied": fixes_applied,
                }

            if not auto_fix or cycle >= 3:
                break

            # Deterministic auto-remediation (honest logging, upward-only panel sizing, no bogus loops)
            remediated = False

            if "C3.1" in fail_ids:
                old_ns = str_res["N_s"]
                old_n_str = str_res["N_strings"]
                old_panels = str_res["N_mod_final"]
                old_kwp = str_res["P_pv_real_final"]
                target_panels = max(n_mod_before_str, old_panels)
                max_strs = str_res["max_total_strings"]

                chosen = None
                for n_str_try in range(2, max_strs + 1):
                    ns_try = math.ceil(target_panels / n_str_try)
                    if str_res["N_s_min"] <= ns_try <= str_res["N_s_max"]:
                        if (ns_try * n_str_try) >= target_panels:
                            chosen = (ns_try, n_str_try)
                            break

                if chosen is not None and chosen != (old_ns, old_n_str):
                    new_ns, new_n_str = chosen
                    new_panels = new_ns * new_n_str
                    new_kwp = round((new_panels * module["p_mp"]) / 1000.0, 3)
                    cur_forced_n_s = new_ns
                    cur_forced_n_strings = new_n_str
                    fixes_applied.append({
                        "check_id": "C3.1",
                        "action": f"Reconfigured string from {old_n_str}x{old_ns}S to {new_n_str}x{new_ns}S to clear cold Voc limit.",
                        "old_panels": old_panels,
                        "new_panels": new_panels,
                        "old_kwp": old_kwp,
                        "new_kwp": new_kwp,
                    })
                    remediated = True

            if ("C5.1" in fail_ids or "C5.2" in fail_ids or "C5.6" in fail_ids) and bat_res is not None:
                old_par = bat_res["N_par"]
                old_units = bat_res["N_units"]
                old_kwh = bat_res["E_batt_real"]
                new_par = old_par + 1
                new_units = bat_res["N_series"] * new_par
                new_kwh = round((new_par * battery_spec["c_ah"] * bat_res["V_bank_nom"]) / 1000.0, 3)  # type: ignore[index]
                cur_forced_n_par = new_par
                fixes_applied.append({
                    "check_id": "C5.1/C5.2",
                    "action": f"Incremented parallel battery strings from {old_par}P to {new_par}P.",
                    "old_units": old_units,
                    "new_units": new_units,
                    "old_kwh": old_kwh,
                    "new_kwh": new_kwh,
                })
                remediated = True

            if ("C6.2" in fail_ids or "C6.1" in fail_ids) and cur_forced_pv_mm2 is not None:
                old_mm2 = bos_res["cables"]["pv"]["mm2"]
                cur_forced_pv_mm2 = None
                fixes_applied.append({
                    "check_id": "C6.2",
                    "action": f"Released forced {old_mm2} mm2 PV cable to auto-select compliant standard gauge.",
                })
                remediated = True

            if not remediated:
                break

    except (ValueError, TypeError, ZeroDivisionError, KeyError) as exc:
        all_checks.append(make_check(
            "PIPELINE", "Input and execution validation", "hard", False,
            type(exc).__name__, "valid inputs", "",
            str(exc),
            "Correct the invalid input parameter and re-run the pipeline."
        ))
        return {
            "status": "hard_fail",
            "error": str(exc),
            "required_notes": list(required_notes),
            "design": None,
            "checks": all_checks,
            "fixes_applied": fixes_applied,
        }

    return {
        "status": "hard_fail",
        "required_notes": list(required_notes),
        "design": {
            "load": load_res,
            "pv": pv_res,
            "inverter": inv_res,
            "strings": str_res,
            "battery": bat_res,
            "bos": bos_res,
            "financials": fin_res,
            "settings": set_res,
        },
        "checks": all_checks,
        "fixes_applied": fixes_applied,
    }
