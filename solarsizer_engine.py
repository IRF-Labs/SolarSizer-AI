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
STANDARD_CABLE_SIZES_MM2 = [1.5, 2.5, 4.0, 6.0, 10.0, 16.0, 25.0, 35.0, 50.0, 70.0, 95.0, 120.0, 150.0, 185.0, 240.0,
                            300.0]
# IEC 60364-5-52 Table B.52.17 (single layer on a wall or floor, touching): factor for n conductors of one circuit run
# in parallel side by side (clause 523.7: equal length, size and material, no branches).
PARALLEL_RUN_FACTOR = {1: 1.0, 2: 0.85, 3: 0.79}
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
# Hard checks whose result depends on which inverter was chosen (string window, MPPT current, start voltage, phase,
# the string layout's panel count and volt drop): the pipeline tries the next suitable model when one fails.
INVERTER_DEPENDENT_CHECKS = frozenset({"C2.1", "C2.4", "C3.2", "C3.4", "C3.10", "C4.8", "C6.2"})
# Residual-current protection per IEC 60364-7-712 (one line for the quote and the app).
RCD_TEXT = ("Type B RCD 100-300 mA on the inverter feeder (Type A only with a certified IEC 62109-2 RCMU); "
            "30 mA Type A on socket circuits")


def _is_finite_num(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(val)


def _day_share(profile: str) -> float:
    """Share of the daily load that runs while the sun is up (average day): shops 70 %, homes 40 %."""
    return 0.70 if profile == "commercial" else 0.40


def _output_priority(system_mode: str, use_case: str, chem: str, h_grid: float = 6.0) -> tuple[str, str]:
    """(output priority Prog 01, charger priority Prog 16) for the settings card. The battery is cycled every day only
    under SBU (solar - battery - utility); under SUB the grid serves the load and the battery waits for an outage."""
    if system_mode == "off_grid":
        return "SBU", "OSO"
    if use_case == "minimize_bill" and chem == "LFP":
        # Solar charges the battery; the grid never does (CSO would let the grid recharge the battery every night,
        # buying units only to cycle them). SBU still keeps the reserve above Prog 12 for load-shedding.
        return "SBU", "OSO"
    if use_case == "maximize_backup":
        return "SUB", ("SNU" if h_grid < 12.0 else "CSO")
    return "SUB", "CSO"


def _topology_fits(inv: dict[str, Any], req_topo: str) -> bool:
    """A hybrid inverter can also run off-grid; otherwise the topology must match."""
    t = inv.get("topology", "hybrid")
    return t in ("off_grid", "hybrid") if req_topo == "off_grid" else t == req_topo


def _export_capable(inv: dict[str, Any]) -> bool:
    """False only for units marked as unable to feed the grid (e.g. off-grid class Axpert VM II / MKS II)."""
    return inv.get("export_capable", True) is not False


def _battery_series_count(v_sys: Any, v_unit: Any, chemistry: Any = None) -> int | None:
    """Battery units in series on this inverter bus, or None when the battery cannot be wired to it.
    LFP packs are rated per cell (3.2 V): a 48 V-class bus is 16 cells = 51.2 V nominal (v_sys x 16 / 15), so 12.8,
    25.6, 48.0 (15S) or 51.2 V packs fit a 48 V bus as 4, 2, 1 or 1 in series. Lead-acid counts 12 V blocks (or 2 V
    cells) against the bus itself. With no chemistry given, either rule is accepted."""
    if not (_is_finite_num(v_sys) and v_sys > 0 and _is_finite_num(v_unit) and v_unit > 0):
        return None
    chem = _normalize_chemistry(chemistry)
    buses = ([float(v_sys) * 16.0 / 15.0] if chem == "LFP" else
             [float(v_sys)] if chem in VALID_CHEMISTRIES else [float(v_sys) * 16.0 / 15.0, float(v_sys)])
    for bus in buses:
        ratio = bus / float(v_unit)
        n = int(round(ratio))
        if n >= 1 and abs(ratio - n) <= 0.1:
            return n
    return None


def battery_cycles_daily(system_mode: str, use_case: str, chemistry: Any) -> bool:
    """True when the battery is discharged every evening (SBU or off-grid), so it shifts solar energy each day.
    Lead-acid on a grid-tied system and LFP set for maximum backup stay charged for outages (SUB)."""
    return _output_priority(system_mode, use_case, _normalize_chemistry(chemistry))[0] == "SBU"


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

def _invalid_catalog_numbers(
    city: Any, module: Any, inverter_catalog: Any, battery_spec: Any, k_bif: Any,
) -> list[str]:
    """Present-but-unusable numbers in the city / module / inverter / battery data (NaN, infinity, out of physical
    range). Missing required keys are reported by _collect_missing_inputs; optional keys are checked when given."""
    bad: list[str] = []

    def chk(obj: Any, key: str, label: str, lo: float, hi: float = math.inf, lo_incl: bool = False,
            required: bool = False) -> None:
        if not isinstance(obj, dict) or obj.get(key) is None:
            return  # missing: reported elsewhere (required) or default used (optional)
        v = obj[key]
        ok = _is_finite_num(v) and (v >= lo if lo_incl else v > lo) and v <= hi
        if not ok:
            rng = (f"[{lo:g}, {hi:g}]" if lo_incl else f"({lo:g}, {hi:g}]") if math.isfinite(hi) else (f">= {lo:g}" if lo_incl else f"> {lo:g}")
            bad.append(f"{label}.{key} (must be a finite number {rng})")

    if isinstance(city, dict):
        for k in ("T_min", "T_amb_max"):
            chk(city, k, "city", -math.inf)
        chk(city, "Y_annual", "city", 0.0)
        chk(city, "Y_winter", "city", 0.0)
        chk(city, "k_area", "city", 0.0)
    if isinstance(module, dict):
        chk(module, "max_fuse_a", "module", 0.0)
        for k in ("beta_voc", "beta_vmp", "gamma_pmp"):
            if module.get(k) is not None and not (_is_finite_num(module[k]) and module[k] < 0.0):
                bad.append(f"module.{k} (must be a finite negative number, %/C)")
        chk(module, "i_sc", "module", 0.5, lo_incl=True)  # below 0.5 A is not a PV module (and explodes string counts)
        if _is_finite_num(module.get("v_mp")) and _is_finite_num(module.get("v_oc")) and module["v_mp"] >= module["v_oc"]:
            bad.append("module.v_mp (must be below v_oc)")
        if _is_finite_num(module.get("i_mp")) and _is_finite_num(module.get("i_sc")) and module["i_mp"] >= module["i_sc"]:
            bad.append("module.i_mp (must be below i_sc)")
    if isinstance(inverter_catalog, list):
        for idx, inv in enumerate(inverter_catalog):
            if not isinstance(inv, dict):
                continue
            lab = f"inverter_catalog[{idx}]"
            chk(inv, "p_surge_w", lab, 0.0)
            chk(inv, "eta_inv", lab, 0.0, 1.0)
            chk(inv, "max_chg_curr_a", lab, 0.0)
            chk(inv, "max_ac_chg_curr_a", lab, 0.0, lo_incl=True)
            chk(inv, "min_batt_cable_mm2", lab, 0.0)
            chk(inv, "v_sys", lab, 0.0, lo_incl=True)
            if inv.get("export_capable") is not None and not isinstance(inv.get("export_capable"), bool):
                bad.append(f"{lab}.export_capable (must be true or false)")
    if isinstance(battery_spec, dict):
        chk(battery_spec, "v_nom", "battery_spec", 0.0)
        chk(battery_spec, "c_ah", "battery_spec", 0.0)
        chk(battery_spec, "dod", "battery_spec", 0.0, 1.0)
        for k in ("eta_dis", "eta_rt"):
            chk(battery_spec, k, "battery_spec", 0.0, 1.0)
        chk(battery_spec, "k_temp", "battery_spec", 0.0, 1.2)
        for k in ("max_c_dis", "max_c_ch", "bms_max_dis_a", "v_bulk_cell", "v_float_cell"):
            chk(battery_spec, k, "battery_spec", 0.0)
    if not (_is_finite_num(k_bif) and 1.0 <= k_bif <= 1.5):
        bad.append("k_bif (bifacial gain must be a number from 1.0 to 1.5)")
    return bad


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
            elif k != "beta_voc" and not (_is_finite_num(module[k]) and float(module[k]) > 0.0):
                missing.append(f"module.{k} (must be a number > 0)")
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
                elif k != "phase" and not (_is_finite_num(inv[k]) and float(inv[k]) > 0.0):
                    missing.append(f"inverter_catalog[{idx}].{k} (must be a number > 0)")
            mc = inv.get("mppt_count", 1)
            if not isinstance(mc, int) or isinstance(mc, bool) or mc < 1:
                missing.append(f"inverter_catalog[{idx}].mppt_count (must be an integer >= 1)")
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
            if (_normalize_chemistry(chem) == "LFP" and battery_spec.get("v_nom") is not None
                    and not _lfp_v_nom_ok(battery_spec.get("v_nom"))):
                missing.append("battery_spec.v_nom (LFP must be a whole number of 3.2 V cells)")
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
    if sanctioned_load_kw is not None and not (_is_finite_num(sanctioned_load_kw) and sanctioned_load_kw > 0.0):
        missing.append("sanctioned_load_kw (must be a number > 0)")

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
                or not _is_finite_num(q) or q < 1 or float(q) != int(q)  # whole appliances only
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
        # Off-grid has no grid: every appliance runs from the battery when there is no sun. A hybrid list with no
        # item marked for backup means whole-house backup, so backup energy and backup power use the same load set.
        flagged_apps = [a for a in valid_apps if a.get("is_backup", False)]
        if system_mode == "off_grid" or (system_mode == "hybrid" and not flagged_apps):
            backup_apps = list(valid_apps)
        else:
            backup_apps = flagged_apps
        # Whole-list backup (house diversity) only when nothing was flagged: off-grid, or a hybrid list with no item
        # marked. Any set the customer flagged - even every item - is what runs during an outage (F1.4).
        whole_list_backup = system_mode == "off_grid" or (system_mode == "hybrid" and not flagged_apps)
        # F1.4: an explicit backup subset is a concurrent set (k_c = 1): every flagged load can run during an outage.
        p_bk_subset = sum(a["wattage"] * a["qty"] for a in backup_apps)

        # F1.2: k_c is a coincidence factor ACROSS loads, so the peak is never below one appliance running, the loads
        # that run all day (24 h, always on together), the average power E_day / 24, or a flagged backup set.
        p_peak = max(
            k_c * connected_w,
            max((a["wattage"] for a in valid_apps), default=0.0),
            sum(a["wattage"] * a["qty"] for a in valid_apps if a["hours_day"] >= 24.0),
            e_day * 1000.0 / 24.0,
            0.0 if whole_list_backup else p_bk_subset,
        )
        # F1.3: the largest single start-up increment on top of the diversified peak; when a floor raised the peak,
        # the starting appliance is already counted at full power there, so it adds (k_start - 1) x P.
        starts = [a for a in valid_apps if a.get("surge_factor", 1.0) > 1.0]
        p_surge = max(
            k_c * connected_w + max(((a["surge_factor"] - k_c) * a["wattage"] for a in starts), default=0.0),
            p_peak + max(((a["surge_factor"] - 1.0) * a["wattage"] for a in starts), default=0.0),
        )

        h_bk_eff = max(0.0, h_bk)
        e_bk = sum(
            a["wattage"] * a["qty"] * min(a["hours_day"], h_bk_eff)
            for a in backup_apps
        ) / 1000.0
        if whole_list_backup:
            # The whole list is on backup: the same diversity applies as for the whole house (not everything runs at
            # once). Only an explicit partial backup subset is summed without diversity.
            p_bk, p_surge_bk = p_peak, p_surge
        else:
            max_bk_surge_inc = max(
                ((a.get("surge_factor", 1.0) - 1.0) * a["wattage"] for a in backup_apps
                 if a.get("surge_factor", 1.0) > 1.0),
                default=0.0,
            )
            p_bk = p_bk_subset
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
        # F1.2b: a grid-tied peak is capped at the sanctioned load (an off-grid site has no DISCO connection), but
        # never below the average power E_day / 24 (an old, small sanction cannot make the peak below the average).
        if (system_mode != "off_grid" and sanctioned_load_kw is not None and _is_finite_num(sanctioned_load_kw)
                and sanctioned_load_kw > 0):
            p_peak = max(min(sanctioned_load_kw * 1000.0, raw_peak), e_day * 1000.0 / 24.0)
        else:
            p_peak = raw_peak
        p_surge = p_peak * 1.5
        if system_mode == "on_grid":
            p_bk, e_bk, p_surge_bk = 0.0, 0.0, 0.0
        else:
            bk_fraction = 1.0 if system_mode == "off_grid" else 0.4  # off-grid: no grid, whole load on battery
            p_bk = p_peak * bk_fraction
            # Backup hours beyond a day add nothing (the same day repeats; extra nights are n_aut in Stage 5), and the
            # backed-up share of the load can never use more energy than that share of the daily energy.
            h_bk_eff = min(max(0.0, h_bk), 24.0)
            e_bk = min(p_bk * h_bk_eff * 0.7 / 1000.0, e_day * bk_fraction)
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
    if c1_6_ok and system_mode == "off_grid":
        # Stage 5 stores the backup energy of one day/night for n_aut nights: at least 2, one more per 24 h asked.
        nights = max(2, math.ceil(h_bk / 24.0 - 1e-9))
        c1_6_msg = (f"Requested backup duration {h_bk:g} h is within the {max_h_bk:g} h off-grid limit; the battery "
                    f"is sized for {_autonomy_label(nights)} (one day's backup energy, at most 24 h, per night).")
    elif c1_6_ok:
        c1_6_msg = f"Requested backup duration {h_bk:g} h is within {max_h_bk:g} h limit for {system_mode} mode."
    else:
        c1_6_msg = f"Requested backup duration {h_bk:g} h is outside valid bounds for {system_mode} mode."
    checks.append(make_check(
        "C1.6", "Backup autonomy duration bounds", "hard", c1_6_ok,
        h_bk, max_h_bk, "h",
        c1_6_msg,
        f"Set backup duration within (0, {max_h_bk:g}] h for {system_mode} mode."
    ))

    result = {
        "E_day": round(e_day, 3),
        "E_day_exact": e_day,  # unrounded: a very small load must not read as "unknown" (0) in later stages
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

def _c2_3_check(gen_ratio: float, e_yr_1: float, system_mode: str, zero_export: bool = False,
                e_target: float | None = None) -> dict[str, Any]:
    """C2.3 annual generation / load. Off-grid is sized on the worst (winter) month by design, so a large annual
    ratio is expected there: info only. Zero export on a grid-tied system is sized for the energy used on site, not
    the whole load: info, stated against its own daily target."""
    msg = f"Year-1 generation covers {gen_ratio*100:.0f}% of annual load ({e_yr_1:.0f} kWh/yr)."
    if zero_export and system_mode != "off_grid":
        target_txt = (f" against a usable-energy target of {e_target:.1f} kWh/day" if _is_finite_num(e_target) else "")
        return make_check(
            "C2.3", "Annual generation-to-load ratio", "info", True,
            round(gen_ratio, 2), "info (zero export)", "",
            msg + f" Zero export: the array is sized for the energy used on site{target_txt}, not the whole load.",
        )
    if system_mode == "off_grid":
        return make_check(
            "C2.3", "Annual generation-to-load ratio", "info", True,
            round(gen_ratio, 2), "info (off-grid)", "",
            msg + " Off-grid arrays are sized on winter yield, so a surplus over the year is expected.",
        )
    return make_check(
        "C2.3", "Annual generation-to-load ratio", "soft", 0.8 <= round(gen_ratio, 2) <= 1.3,  # judge the shown value
        round(gen_ratio, 2), "0.8-1.3", "",
        msg,
        "Adjust offset factor f_off or panel count if oversizing/undersizing is unintended."
    )


def _c2_4_check(system_mode: str, p_pv_real_kw: float, city: dict[str, Any], k_soil: float, e_target: float,
                p_pv_required_kw: float, fix: str | None = None) -> dict[str, Any]:
    """C2.4 off-grid winter energy: the array as built must deliver the day's need (E_target without the 1.2 headroom)
    on the winter yield. Grid modes: the grid covers a short winter day (info)."""
    if system_mode != "off_grid":
        return make_check(
            "C2.4", "Off-grid winter energy balance", "info", True,
            "N/A", "off-grid only", "kWh/day",
            "Grid-connected design: the grid covers days when solar falls short.",
        )
    e_need = e_target / 1.20
    e_winter = p_pv_real_kw * float(city["Y_winter"]) * k_soil
    ok = e_winter >= e_need - 1e-9
    return make_check(
        "C2.4", "Off-grid winter energy balance", "hard", ok,
        round(e_winter, 2), round(e_need, 2), "kWh/day",
        f"Array {p_pv_real_kw:.2f} kWp gives {e_winter:.2f} kWh/day on the winter yield vs the {e_need:.2f} kWh/day "
        "the off-grid load needs.",
        fix or (f"The load needs about {p_pv_required_kw:.2f} kWp of panels; the selected inverter's PV inputs take "
                f"only {p_pv_real_kw:.2f} kWp. Choose an inverter with more PV input (MPPT) capacity, or reduce the load."),
    )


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
    k_tilt: float | None = None,
    inverter_ac_kw: float | None = None,
    profile: str = "home",
    eta_rt: float | None = None,
    battery_shift_kwh: float | None = None,
    battery_cycles_daily: bool = True,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Stage 2: Size PV array capacity, module count, annual yield, and roof area.

    Zero export on a grid-tied system (on-grid or hybrid without export): surplus solar is curtailed, so the array is
    sized for the energy the site can use - the daytime direct use f_day x E_day plus what the battery shifts per day
    (battery_shift_kwh, one usable cycle, capped by the rest of the day's load; nothing when the battery is not cycled
    every day) divided by the round-trip efficiency. A battery design never targets less than the daytime use plus
    one recharge of the backup energy E_bk, so a battery emptied by an outage is refilled by the next day's sun (this
    floor never exceeds the whole-day energy (E_day - E_bk) + E_bk / eta_rt). Without battery_shift_kwh the shift is
    estimated as E_bk (the energy the battery is designed to deliver)."""
    if not _is_finite_num(city.get("Y_annual")) or city["Y_annual"] <= 0:
        raise ValueError("city['Y_annual'] must be > 0.")
    if not _is_finite_num(module.get("p_mp")) or module["p_mp"] <= 0:
        raise ValueError("module['p_mp'] must be > 0.")
    if system_type == "off_grid":
        if battery_chem is None:
            raise ValueError("battery_chem is required when system_type == 'off_grid'.")
        if not _is_finite_num(city.get("Y_winter")) or city["Y_winter"] <= 0:
            raise ValueError("city['Y_winter'] is required and must be > 0 for off_grid mode.")
    if not _is_finite_num(k_soil) or not (0.0 < k_soil <= 1.0):
        raise ValueError("k_soil must be finite and in (0, 1].")
    if not _is_finite_num(f_off) or f_off <= 0.0:
        raise ValueError("f_off (offset factor) must be finite and > 0.")
    if k_tilt is not None and (not _is_finite_num(k_tilt) or k_tilt <= 0.0):
        raise ValueError("k_tilt must be finite and > 0.")
    if not _is_finite_num(module.get("area_m2")) or module["area_m2"] <= 0.0:
        raise ValueError("module['area_m2'] must be finite and > 0.")
    if a_roof_m2 is not None and (not _is_finite_num(a_roof_m2) or a_roof_m2 <= 0.0):
        raise ValueError("a_roof_m2 must be finite and > 0 when provided.")

    if eta_rt is not None and (not _is_finite_num(eta_rt) or not (0.0 < eta_rt <= 1.0)):
        raise ValueError("eta_rt must be a finite number in (0, 1].")
    if battery_shift_kwh is not None and (not _is_finite_num(battery_shift_kwh) or battery_shift_kwh < 0.0):
        raise ValueError("battery_shift_kwh must be a finite number >= 0.")

    checks: list[dict[str, Any]] = []
    e_day = load.get("E_day_exact", load["E_day"])
    e_bk = load["E_bk"]
    if eta_rt is None:
        eta_rt = 0.92 if _normalize_chemistry(battery_chem) == "LFP" else 0.80

    # F2.1: Target daily generation
    if system_type == "off_grid":
        y_city = city["Y_winter"]
        e_daytime = max(0.0, e_day - e_bk)
        e_target = (e_daytime + (e_bk / eta_rt)) * 1.20
    elif system_type in ("hybrid", "on_grid") and not export_enabled:
        # Zero export: only energy used on site counts (same average-day balance as the Stage 7 savings).
        y_city = city["Y_annual"]
        f_day = _day_share(profile)
        direct = f_day * e_day
        if battery_chem is not None:
            if battery_cycles_daily:
                shift = e_bk if battery_shift_kwh is None else float(battery_shift_kwh)
                shift = min(shift, (1.0 - f_day) * e_day)
            else:
                shift = 0.0
            recharge_floor = min(direct + e_bk / eta_rt, max(0.0, e_day - e_bk) + e_bk / eta_rt)
            e_target = max(direct + shift / eta_rt, recharge_floor) * f_off
        else:
            e_target = direct * f_off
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
    # Roof footprint per module area. Yields are for the optimal (PVGIS) tilt, so rows need winter-noon spacing:
    # k_area = cos(tilt) + sin(tilt) / tan(winter-noon sun elevation), per city. An explicit k_tilt (e.g. 1.05 for
    # panels flush on a pitched shed, SPEC F2.5) is the installer's own layout and wins; 1.20 when neither is given.
    k_area_city = city.get("k_area")
    if k_tilt is not None:
        k_area = float(k_tilt)
    elif _is_finite_num(k_area_city) and k_area_city > 0:
        k_area = float(k_area_city)
    else:
        k_area = 1.20
    a_need = k_area * n_mod * module["area_m2"]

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
    checks.append(_c2_3_check(gen_ratio, e_yr_1, system_type, zero_export=not export_enabled, e_target=e_target))
    checks.append(_c2_4_check(system_type, p_pv_real, city, k_soil, e_target, p_pv))

    result = {
        "E_target": round(e_target, 3),
        "P_pv": round(p_pv, 3),
        "N_mod": int(n_mod),
        "N_mod_target": int(n_mod),  # panels the energy target needs (N_mod becomes the strung count later)
        "P_pv_real": round(p_pv_real, 3),
        "E_yr_1": round(e_yr_1, 1),
        "A_need": round(a_need, 2),
        "Y_city_used": y_city,
        "Y_annual_used": y_annual_val,
        "k_soil": k_soil,
        "k_tilt": k_area,
        "k_area": k_area,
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
    battery_chem: str | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Stage 3: Select the best matching inverter from catalog and run C4.1-C4.8."""
    if not inverter_catalog:
        raise ValueError("inverter_catalog must not be empty.")
    if connection_phase not in ("single_phase", "three_phase"):
        raise ValueError("connection_phase must be 'single_phase' or 'three_phase'.")

    if not _is_finite_num(k_inv) or k_inv <= 0.0:
        raise ValueError("k_inv must be finite and > 0.")

    checks: list[dict[str, Any]] = []
    # An explicit system_mode decides; grid_status only matters when no mode is given.
    is_off_grid = (system_mode == "off_grid") if system_mode is not None else (grid_status == "off_grid")
    if is_off_grid:
        req_topo = "off_grid"
    elif system_mode == "on_grid":
        req_topo = "on_grid"
    elif backup_needed:
        req_topo = "hybrid"
    else:
        req_topo = "on_grid"

    # Whole-house backup serves the larger of the whole load and the backup set, so the inverter is never smaller
    # than the backup load it must carry.
    if req_topo == "on_grid":
        p_peak_served, p_surge_served = 0.0, 0.0
    elif whole_house_backup:
        p_peak_served = max(load["P_peak"], load["P_bk"])
        p_surge_served = max(load["P_surge"], load["P_surge_bk"])
    else:
        p_peak_served, p_surge_served = load["P_bk"], load["P_surge_bk"]
    p_pv_w = pv["P_pv_real"] * 1000.0

    exporting = bool(export_wanted) and not is_off_grid

    def _topo_ok(inv: dict[str, Any]) -> bool:
        return _topology_fits(inv, req_topo) and (not exporting or _export_capable(inv))

    # Models without a verified price (auto_select False) are never picked automatically; they are still used when
    # they are the only choice (an explicit equipment swap passes a one-model catalog).
    auto_pool = [inv for inv in inverter_catalog if inv.get("auto_select", True) is not False] or list(inverter_catalog)
    candidates = [inv for inv in auto_pool if _topo_ok(inv)]
    if not candidates:
        candidates = list(auto_pool)

    def _price_mid(inv: dict[str, Any]) -> float:
        pr = inv.get("price_pkr")
        if isinstance(pr, (list, tuple)) and len(pr) == 2 and all(_is_finite_num(x) for x in pr):
            return 0.5 * (float(pr[0]) + float(pr[1]))
        return float("inf")

    # Smallest rating that fits first; among equal ratings the lower verified price first.
    candidates.sort(key=lambda x: (x["p_rated_kw"], _price_mid(x)))

    def _v_sys_compatible(inv: dict[str, Any]) -> bool:
        if req_topo == "on_grid" or battery_v_nom is None or not _is_finite_num(battery_v_nom) or battery_v_nom <= 0:
            return True
        return _battery_series_count(inv.get("v_sys"), battery_v_nom, battery_chem) is not None

    phase_candidates = [c for c in candidates if c.get("phase") == connection_phase]
    volt_phase_candidates = [c for c in phase_candidates if _v_sys_compatible(c)]
    volt_all_candidates = [c for c in candidates if _v_sys_compatible(c)]
    search_pool = volt_phase_candidates or phase_candidates or volt_all_candidates or candidates
    def _within(c):
        return not (exporting and _is_finite_num(sanctioned_load_kw)) or (
            c["p_rated_kw"] <= float(sanctioned_load_kw)
            and not (connection_phase == "single_phase" and c["p_rated_kw"] > disco_1ph_limit_kw))

    def _fits(inv, max_dc_ac):
        p_ac_w = inv["p_rated_kw"] * 1000.0
        return (p_ac_w >= k_inv * p_peak_served and inv.get("p_surge_w", p_ac_w * 2.0) >= p_surge_served
                and inv["p_pv_max"] >= p_pv_w and (max_dc_ac is None or p_ac_w >= p_pv_w / max_dc_ac))

    selected = None
    # Net billing: models within the sanctioned load (and 1-phase cap) first, larger ones after. In each group: DC/AC
    # <= 1.3 first, then <= 1.5, then any ratio the datasheet allows (a soft C3.7 warning), so a much smaller unit is
    # never preferred over one that takes the array at a normal ratio.
    for tier in ([c for c in search_pool if _within(c)], [c for c in search_pool if not _within(c)]):
        for max_ratio in (1.3, 1.5, None):
            selected = next((c for c in tier if _fits(c, max_ratio)), None)
            if selected is not None:
                break
        if selected is not None:
            break

    # Pass 3: no same-phase unit fits: search the other phase too (C4.8 then flags the phase), still requiring the
    # continuous and surge ratings and a battery bus the battery fits.
    last_pool = volt_all_candidates or candidates

    def _carries(inv: dict[str, Any]) -> bool:
        p_ac_w = inv["p_rated_kw"] * 1000.0
        return p_ac_w >= k_inv * p_peak_served and inv.get("p_surge_w", p_ac_w * 2.0) >= p_surge_served

    if selected is None:
        selected = next((inv for inv in last_pool if _carries(inv) and inv["p_pv_max"] >= p_pv_w), None)
    # Pass 4: no unit takes the whole array: the unit that carries the load with the most PV input, same phase first
    # (C4.3 then states the array the load needs).
    if selected is None:
        carriers = [inv for inv in last_pool if _carries(inv)]
        if carriers:
            selected = max(carriers, key=lambda i: (i.get("phase") == connection_phase, i["p_pv_max"], -i["p_rated_kw"]))

    if selected is None:
        # Nothing carries the load: the largest unit of the best pool (same phase and a fitting battery bus first).
        selected = (volt_phase_candidates or volt_all_candidates or phase_candidates or candidates)[-1]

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
    no_export = exporting and _topology_fits(selected, req_topo) and not _export_capable(selected)
    checks.append(make_check(
        "C4.5", "Inverter topology compatibility", "hard", c4_5_ok,
        selected.get("topology", "hybrid"), req_topo, "",
        f"Selected {selected.get('topology', 'hybrid')} inverter matches {req_topo} requirement."
        if c4_5_ok else (
            f"Selected inverter ({selected.get('model', 'this model')}) cannot export to the grid, but net billing "
            "was requested." if no_export else
            f"Selected {selected.get('topology')} inverter does not support {req_topo} operation."),
        ("Choose zero export, or an export-capable (grid feed-in) inverter." if no_export
         else f"Choose a {req_topo} inverter.")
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
        bus_std = _is_finite_num(v_sys) and any(abs(float(v_sys) - b) < 0.05 for b in (12.0, 12.8, 24.0, 25.6, 48.0, 51.2))
        has_batt = _is_finite_num(battery_v_nom) and battery_v_nom > 0
        n_ser = _battery_series_count(v_sys, battery_v_nom, battery_chem) if has_batt else None
        c4_6_ok = bool(bus_std) and (not has_batt or n_ser is not None)
        # Datasheets that print only a battery voltage range (e.g. 40-60 V): the bank's nominal voltage must lie in it.
        v_rng = selected.get("v_batt_range")
        bank_v = (n_ser * float(battery_v_nom)) if (has_batt and n_ser is not None) else None
        range_ok = True
        if (isinstance(v_rng, (list, tuple)) and len(v_rng) == 2 and all(_is_finite_num(x) for x in v_rng)
                and bank_v is not None):
            range_ok = float(v_rng[0]) <= bank_v <= float(v_rng[1])
            c4_6_ok = c4_6_ok and range_ok
        if not bus_std:
            c4_6_msg = f"Inverter DC battery bus is {v_sys} V: not a 12 / 24 / 48 V battery bus."
        elif not has_batt:
            c4_6_msg = f"Inverter DC battery bus is {v_sys} V."
        elif n_ser is None:
            c4_6_msg = (f"Inverter DC battery bus is {v_sys} V; a {float(battery_v_nom):g} V battery cannot be wired to it "
                        "(no whole number of units in series).")
        elif not range_ok:
            c4_6_msg = (f"Battery bank {bank_v:g} V is outside the inverter's battery range "
                        f"{float(v_rng[0]):g}-{float(v_rng[1]):g} V.")
        else:
            c4_6_msg = (f"Inverter DC battery bus is {v_sys} V; {n_ser} x {float(battery_v_nom):g} V battery unit(s) in "
                        "series match it.")
        checks.append(make_check(
            "C4.6", "Battery DC bus voltage alignment", "hard", c4_6_ok,
            v_sys, "12/24/48V", "V",
            c4_6_msg,
            "Choose a battery whose nominal voltage fits the inverter bus (e.g. 2 x 12.8 V or 1 x 25.6 V LFP on 24 V, "
            "4 x 12 V lead-acid on 48 V), or an inverter with the battery's bus voltage."
        ))

    # C4.7: Single-phase DISCO statutory limit (<= 5 kW, strict hard rule for grid-connected systems; N/A for off-grid)
    if is_off_grid:
        checks.append(make_check(
            "C4.7", "Single-phase DISCO statutory capacity limit", "info", True,
            selected["p_rated_kw"], "N/A (off-grid)", "kW",
            f"Off-grid standalone system ({selected['p_rated_kw']} kW): DISCO single-phase statutory limit not applicable.",
        ))
    else:
        # The 5 kW single-phase cap is an export (net billing) rule: hard when exporting; a zero-export system above
        # 5 kW on one phase is only a warning to confirm the sanctioned load / connection with the DISCO.
        c4_7_ok = not (connection_phase == "single_phase" and selected["p_rated_kw"] > disco_1ph_limit_kw)
        exporting = bool(export_wanted)
        checks.append(make_check(
            "C4.7", "Single-phase DISCO statutory capacity limit", "hard" if exporting else "soft", c4_7_ok,
            selected["p_rated_kw"], disco_1ph_limit_kw, "kW",
            f"Inverter {selected['p_rated_kw']} kW complies with {connection_phase} DISCO limit."
            if c4_7_ok else (
                f"Inverter {selected['p_rated_kw']} kW exceeds {disco_1ph_limit_kw} kW single-phase DISCO limit."
                if exporting else
                f"Inverter {selected['p_rated_kw']} kW is above {disco_1ph_limit_kw} kW on a single-phase connection "
                "(zero export): confirm the sanctioned load and connection with the DISCO."),
            "Option A: Cap system at 5 kW single-phase; Option B: Zero-export <= 5 kW; Option C: Upgrade meter to 3-phase 400 V."
            if exporting else "Confirm the sanctioned load and connection with the DISCO before installing."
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

    for _k in ("v_oc", "v_mp", "i_sc", "i_mp", "p_mp", "max_system_v"):
        if not _is_finite_num(module.get(_k)) or module[_k] <= 0.0:
            raise ValueError(f"module[{_k!r}] must be finite and > 0.")
    for _k in ("v_dc_max", "v_mppt_min", "v_mppt_max", "v_start", "i_sc_max", "i_mppt_max", "p_rated_kw", "p_pv_max"):
        if not _is_finite_num(inverter.get(_k)) or inverter[_k] <= 0.0:
            raise ValueError(f"inverter[{_k!r}] must be finite and > 0.")
    _mppt = inverter.get("mppt_count", 1)
    if not isinstance(_mppt, int) or isinstance(_mppt, bool) or _mppt < 1:
        raise ValueError("inverter['mppt_count'] must be an integer >= 1.")
    if not _is_finite_num(k_bif) or not (1.0 <= k_bif <= 1.5):
        raise ValueError("k_bif (bifacial gain) must be a number from 1.0 to 1.5.")
    if module["v_mp"] >= module["v_oc"] or module["i_mp"] >= module["i_sc"]:
        raise ValueError("module v_mp must be below v_oc and i_mp below i_sc.")

    beta_voc_raw = module.get("beta_voc")
    beta_vmp = module.get("beta_vmp") if module.get("beta_vmp") is not None else module.get("gamma_pmp")
    if beta_vmp is None:
        raise ValueError("module['beta_vmp'] or module['gamma_pmp'] is required.")
    # Crystalline modules lose voltage with heat: a zero or positive coefficient would invert the string limits.
    if not _is_finite_num(beta_vmp) or beta_vmp >= 0.0:
        raise ValueError("beta_vmp (or gamma_pmp) must be a finite negative value (%/C).")
    if beta_voc_raw is not None and (not _is_finite_num(beta_voc_raw) or beta_voc_raw >= 0.0):
        raise ValueError("module['beta_voc'] must be a finite negative value (%/C).")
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
    if not all(_is_finite_num(v) and v > 0.0 for v in (v_oc_max_mod, v_oc_hot_mod, v_mp_hot_mod, v_mp_cold_mod)):
        raise ValueError("Temperature-corrected module voltage is <= 0: check T_amb_max, T_min and the module "
                         "temperature coefficients.")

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
            for strings_try in range(1, min(max_total_strings, n_mod_target) + 1):  # never more strings than panels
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
            # No layout meets every target (MPPT window pinched, or the array is bigger than P_pv_max): take the
            # uniform layout closest to the target panel count (ties: the larger, then fewer strings) within the
            # string lengths that keep both hard limits - up to the 97% cold-Voc margin when that length is reachable,
            # else up to the absolute cold-Voc limit (C3.9 then warns). Never a whole extra string just to reach a
            # minimum length (9 panels must not become 2 x 8S). A larger array than P_pv_max is flagged by C3.6/C4.3
            # and the pipeline re-selects the inverter; a smaller one shows in C2.3 and the savings.
            ns_hi = n_s_safe if n_s_safe >= n_s_min else n_s_max
            near = None
            for ns_try in range(n_s_min, max(n_s_min, ns_hi) + 1):
                for strings_try in range(1, max(1, min(max_total_strings, n_mod_target)) + 1):
                    n_try = ns_try * strings_try
                    key = (abs(n_try - n_mod_target), n_try < n_mod_target, strings_try)
                    if near is None or key < near[0]:
                        near = (key, ns_try, strings_try)
            _, n_s, n_strings = near  # type: ignore[misc]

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
    c3_7_ok = 0.9 <= round(r_dc_ac, 2) <= 1.3  # judge the same (rounded) number that is shown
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
        "N_s_safe": int(n_s_safe),
        "max_total_strings": int(max_total_strings),
        "k_bif": k_bif,
    }
    return result, checks


# =============================================================================
# STAGE 5: BATTERY STORAGE SIZING
# =============================================================================

# Programmed low-DC cutoff (Prog 29) per 12 V block (LFP: per 4 cells = 3.0 V/cell); Stage 5 and Stage 8 share it.
_CUTOFF_PER_BLOCK = {"LFP": 12.0, "AGM": 11.0, "GEL": 11.0, "TUBULAR": 11.5, "LEAD_ACID": 11.5}


def _c5_4_check(i_ch_need: float, i_ch_set: float, programmed: str = "") -> dict[str, Any]:
    ok = i_ch_need <= i_ch_set + 1e-9
    return make_check(
        "C5.4", "Daily battery recharge current adequacy", "soft", ok,
        round(i_ch_need, 2), round(i_ch_set, 2), "A",
        f"Required recharge current {i_ch_need:.2f} A vs {programmed or 'configured charger limit'} {i_ch_set:.1f} A.",
        "Increase charging window, enable AC supplementary charging, or add parallel battery capacity."
    )


def _autonomy_label(n_aut: int) -> str:
    """n_aut multiplies the backup energy E_bk (the backed-up load over the backup hours), i.e. nights of backup load."""
    n = int(n_aut)
    return f"{n} night{'s' if n != 1 else ''} of backup load"


def _spec_positive(spec: dict[str, Any], key: str, default: float) -> float:
    """A battery datasheet limit: missing or None -> default; otherwise it must be a finite number > 0."""
    val = spec.get(key)
    if val is None:
        return float(default)
    if not _is_finite_num(val) or val <= 0.0:
        raise ValueError(f"battery_spec['{key}'] must be a finite number > 0 (or left out for the default).")
    return float(val)


def _lfp_v_nom_ok(v_nom: Any) -> bool:
    """LFP packs are whole numbers of 3.2 V cells (12.8, 25.6, 48.0, 51.2 V ...)."""
    if not _is_finite_num(v_nom) or v_nom <= 0:
        return False
    cells = float(v_nom) / 3.2
    return abs(cells - round(cells)) < 0.01 and round(cells) >= 1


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
    day_share: float | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Stage 5: Size battery bank capacity, series/parallel layout, and C5.1-C5.7.
    day_share: grid-tied designs pass f_day, so C5.5 uses the same average-day balance as Stage 2 and Stage 7 (the
    sun serves f_day x E_day directly, the rest of the surplus recharges E_bk through eta_rt). Off-grid (None): the
    whole non-backup load runs in daylight and the recharge also passes the inverter."""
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
    if chem == "LFP" and not _lfp_v_nom_ok(v_unit):
        raise ValueError("battery_spec['v_nom'] for LFP must be a whole number of 3.2 V cells (e.g. 12.8, 25.6, 51.2 V).")
    if forced_n_par is not None and (not isinstance(forced_n_par, int) or isinstance(forced_n_par, bool) or forced_n_par <= 0):
        raise ValueError("forced_n_par must be a positive integer.")

    # Units in series on the bus (48 V bus: 1 x 51.2 V or 4 x 12.8 V LFP, 4 x 12 V or 24 x 2 V lead-acid).
    n_series_opt = _battery_series_count(v_sys, v_unit, chem)
    if n_series_opt is None:
        raise ValueError(f"Inverter v_sys ({v_sys} V) does not align with battery v_nom ({v_unit} V).")
    n_series = n_series_opt
    v_bank_nom = float(n_series * v_unit)

    checks: list[dict[str, Any]] = []
    eta_inv = inverter.get("eta_inv", 0.95)
    eta_dis = battery_spec.get("eta_dis", 0.97 if chem == "LFP" else 0.85)
    eta_rt = battery_spec.get("eta_rt", 0.92 if chem == "LFP" else 0.80)
    k_temp = battery_spec.get("k_temp")
    if k_temp is None:  # missing or explicitly None -> chemistry default
        k_temp = 1.0 if chem == "LFP" else (0.85 if city["T_min"] < 10 else 1.0)
    if not _is_finite_num(battery_spec.get("c_ah")) or battery_spec["c_ah"] <= 0.0:
        raise ValueError("battery_spec['c_ah'] must be finite and > 0.")
    if not _is_finite_num(h_charge) or h_charge <= 0.0:
        raise ValueError("h_charge must be finite and > 0.")
    for _name, _val in (("eta_inv", eta_inv), ("eta_dis", eta_dis), ("eta_rt", eta_rt), ("k_age", k_age)):
        if not _is_finite_num(_val) or not (0.0 < _val <= 1.0):
            raise ValueError(f"{_name} must be finite and in (0.0, 1.0].")
    if not _is_finite_num(k_temp) or not (0.0 < k_temp <= 1.2):
        raise ValueError("k_temp must be finite and in (0.0, 1.2].")
    if not isinstance(n_aut, int) or isinstance(n_aut, bool) or n_aut < 1:
        raise ValueError("n_aut must be an integer >= 1.")

    # F5.1 & F5.2
    e_batt = (load["E_bk"] * n_aut) / (dod * eta_inv * eta_dis * k_age * k_temp)
    c_ah_req = (1000.0 * e_batt) / v_bank_nom
    c_unit = battery_spec["c_ah"]

    # F5.4: Peak discharge current at the programmed low-DC cutoff (Prog 29): the inverter keeps drawing the served
    # load down to that voltage. LFP 3.0 V/cell, flooded tubular 11.5 V and AGM/GEL 11.0 V per 12 V block (the same
    # values the Stage 8 card programs). During an outage SUB and SBU both put the whole served load on the battery,
    # so the current always comes from the load the inverter was selected to serve.
    cutoff_ratio = _CUTOFF_PER_BLOCK[chem] / (12.8 if chem == "LFP" else 12.0)
    v_batt_min = round(v_bank_nom * cutoff_ratio, 2)
    p_served = inverter.get("P_peak_served", load["P_peak"])
    i_dis = p_served / (v_batt_min * eta_inv)
    # LFP continuous discharge: 0.5 C by default; a datasheet BMS rating lifts it up to 1 C (SPEC Section 5 table)
    # when the datasheet gives no C-rate of its own.
    default_c_dis = 0.5 if chem == "LFP" else 0.20
    if chem == "LFP" and battery_spec.get("max_c_dis") is None and battery_spec.get("bms_max_dis_a") is not None:
        bms_a = _spec_positive(battery_spec, "bms_max_dis_a", 0.0)
        default_c_dis = max(default_c_dis, min(1.0, bms_a / float(battery_spec["c_ah"])))
    max_c_dis = _spec_positive(battery_spec, "max_c_dis", default_c_dis)
    bms_unit_a = _spec_positive(battery_spec, "bms_max_dis_a", max_c_dis * c_unit)

    # F5.2 closed form: enough parallel strings for the energy, the discharge C-rate and (LFP) the BMS current.
    n_par_energy = math.ceil(c_ah_req / c_unit - 1e-9)
    n_par_crate = math.ceil(i_dis / (max_c_dis * c_unit) - 1e-9) if max_c_dis > 0 else 1
    n_par_bms = math.ceil(i_dis / bms_unit_a - 1e-9) if (chem == "LFP" and _is_finite_num(bms_unit_a) and bms_unit_a > 0) else 1
    n_par = int(forced_n_par) if forced_n_par is not None else max(1, n_par_energy, n_par_crate, n_par_bms)
    if n_par < 1:
        raise ValueError("Parallel battery string count must be >= 1.")
    n_units = n_series * n_par
    c_ah_real = n_par * c_unit
    e_batt_real = (c_ah_real * v_bank_nom) / 1000.0
    c_rate_dis = i_dis / c_ah_real

    # F5.5: Charge current requirement & setpoint (no 10 A floor, no arbitrary step-down)
    i_ch_need = (1000.0 * load["E_bk"]) / (v_bank_nom * eta_inv * eta_rt * h_charge)
    default_c_ch = 0.5 if chem == "LFP" else (0.15 if chem in ("AGM", "GEL") else 0.10)  # flooded tubular: 0.10 C10
    max_c_ch = _spec_positive(battery_spec, "max_c_ch", default_c_ch)
    i_ch_batt_max = max_c_ch * c_ah_real
    i_ch_inv_max = inverter.get("max_chg_curr_a")
    if not _is_finite_num(i_ch_inv_max) or i_ch_inv_max <= 0:
        raise ValueError("inverter['max_chg_curr_a'] must be > 0 for battery sizing.")
    i_ch_set = round(min(i_ch_batt_max, float(i_ch_inv_max)), 2)

    # C5.1: Max discharge C-rate (HARD)
    c5_1_ok = c_rate_dis <= max_c_dis
    checks.append(make_check(
        "C5.1", "Battery continuous discharge C-rate", "hard", c5_1_ok,
        round(c_rate_dis, 3), max_c_dis, "C",
        f"Peak discharge {i_dis:.2f} A on {c_ah_real:.0f} Ah bank is {c_rate_dis:.3f} C (limit {max_c_dis:.2f} C).",
        f"Add parallel battery strings (increase N_par to {max(n_par + 1, n_par_crate)})."
    ))

    # C5.2 (Spec v0.2): BMS continuous discharge limit (HARD for LFP, info for non-LFP)
    bms_max_a = bms_unit_a * n_par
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

    # C5.4 (Spec v0.2): Recovery speed / recharge current (SOFT), against the charge current the settings card will
    # program: Axpert-class units set Prog 02 in 10 A steps (rounded down, at least 10 A).
    voltronic_card = (inverter.get("settings_profile") == "voltronic_prog" and inverter.get("phase") == "single_phase"
                      and inverter.get("topology", "hybrid") != "on_grid")
    if voltronic_card:
        checks.append(_c5_4_check(i_ch_need, float(max(10, math.floor(i_ch_set / 10.0 + 1e-9) * 10)),
                                  "programmed charge current (Prog 02)"))
    else:
        checks.append(_c5_4_check(i_ch_need, i_ch_set))

    # C5.5 (Spec v0.2): Daily solar replenishment energy surplus (SOFT)
    if day_share is not None and not (_is_finite_num(day_share) and 0.0 <= day_share <= 1.0):
        raise ValueError("day_share must be a number from 0 to 1.")
    if day_share is not None:
        req_replenish = load["E_bk"] / eta_rt if load["E_bk"] > 0 else 0.0
    else:
        req_replenish = load["E_bk"] / (eta_inv * eta_rt) if load["E_bk"] > 0 else 0.0
    if e_gen_day is not None:
        e_load_day = (day_share * load["E_day"]) if day_share is not None else max(0.0, load["E_day"] - load["E_bk"])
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

    # C5.6 (Spec v0.2): Cell symmetry & autonomy energy reserve (HARD): judged on the unrounded requirement
    c5_6_ok = e_batt_real >= e_batt - 1e-9
    checks.append(make_check(
        "C5.6", "Cell symmetry and autonomy energy reserve", "hard", c5_6_ok,
        round(e_batt_real, 2), round(e_batt, 2), "kWh",
        f"Installed bank {e_batt_real:.2f} kWh ({n_series}S{n_par}P identical units) vs required {e_batt:.2f} kWh "
        f"({_autonomy_label(n_aut)}).",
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
        "eta_rt": eta_rt,
        "N_aut": int(n_aut),
        "v_bulk_cell": battery_spec.get("v_bulk_cell"),
        "v_float_cell": battery_spec.get("v_float_cell"),
        "autonomy_label": _autonomy_label(n_aut),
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
    if not _is_finite_num(ambient_c) or not (-40.0 <= ambient_c < 70.0):
        raise ValueError("ambient_c must be a design air temperature from -40 C up to (not including) 70 C.")
    for _name, _k in (("k_group", k_group), ("k_group_batt", k_group_batt)):
        if not _is_finite_num(_k) or not (0.0 < _k <= 1.0):
            raise ValueError(f"{_name} must be a finite number in (0, 1].")
    if forced_pv_cable_mm2 is not None and (not _is_finite_num(forced_pv_cable_mm2) or forced_pv_cable_mm2 <= 0.0):
        raise ValueError("forced_pv_cable_mm2 must be a finite cable size > 0 mm2.")

    norm_amp = _normalize_ampacity_table(ampacity_table)
    avail_cable_sizes = [sz for sz in STANDARD_CABLE_SIZES_MM2 if sz in norm_amp] or STANDARD_CABLE_SIZES_MM2
    if not norm_amp:
        raise ValueError("ampacity_table must not be empty.")

    # Thermal adjustment when ambient_c exceeds the 45 C pre-derated table baseline
    pvc_temp_adj = math.sqrt((70.0 - ambient_c) / (70.0 - 45.0)) if ambient_c > 45.0 else 1.0
    # pv_60c rows (90 C solar cable) are already rated at 60 C ambient; derate only above that.
    pv_temp_adj = math.sqrt((90.0 - ambient_c) / (90.0 - 60.0)) if ambient_c > 60.0 else 1.0
    xlpe_temp_adj = math.sqrt((90.0 - ambient_c) / (90.0 - 45.0)) if ambient_c > 45.0 else 1.0

    checks: list[dict[str, Any]] = []

    # --- PV DC Cable ---
    n_p = strings.get("N_p_per_mppt", 1)
    active_mppts = max(1, min(int(inverter.get("mppt_count", 1)), int(strings.get("N_strings", 1))))
    k_bif = strings.get("k_bif", 1.0)
    i_b_pv = 1.25 * module["i_sc"] * k_bif * n_p
    l_pv = lengths_m["pv_to_inv"]
    v_mp_stc = strings["V_mp_stc_str"]
    v_mp_hot = strings["V_mp_hot_str"]
    if not (_is_finite_num(v_mp_stc) and v_mp_stc > 0 and _is_finite_num(v_mp_hot) and v_mp_hot > 0):
        raise ValueError("String Vmp (STC and hot) must be > 0 for PV cable sizing.")
    i_mp_pv = module["i_mp"] * k_bif * n_p

    # String overcurrent fusing (IEC 62548 / F6.4)
    i_fuse_mod = module.get("max_fuse_a", 30.0)
    i_sc_eff = module["i_sc"] * k_bif  # bifacial gain raises the reverse current the same way it raises i_b_pv
    fuse_required = (n_p - 1) * 1.25 * i_sc_eff > i_fuse_mod
    fuse_rating_a = _next_standard(1.5 * i_sc_eff, [15, 20, 25, 30, 32, 35, 40])  # gPV ratings up to 700 W bifacial
    fuse_ok = (1.5 * i_sc_eff <= fuse_rating_a <= min(2.4 * i_sc_eff, i_fuse_mod)) if fuse_required else True

    # Size PV cable for the worst case: on a hot day the string Vmp is lowest, so the same volt drop is a larger share.
    v_mp_worst = min(v for v in (v_mp_stc, v_mp_hot) if v > 0) if (v_mp_stc > 0 or v_mp_hot > 0) else 0.0
    a_min_pv_vd = (2.0 * l_pv * i_mp_pv * COPPER_RESISTIVITY_70C) / (0.02 * v_mp_worst) if v_mp_worst > 0 else 4.0

    def _pv_ampacity(mm2: float) -> float:
        row = norm_amp.get(float(mm2))
        if not row:
            return 0.0
        if "pv_60c" in row:
            return row["pv_60c"] * pv_temp_adj * k_group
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

        # One conductor per pole first; when no single size carries the breaker rating, 2 then 3 equal conductors in
        # parallel per pole, derated with the parallel-run factor (IEC 60364-5-52 B.52.17 / clause 523.7).
        bat_mm2, bat_runs = None, 1
        for runs in (1, 2, 3):
            k_par = PARALLEL_RUN_FACTOR[runs]
            for sz in avail_cable_sizes:
                if sz < bat_min_mm2:
                    continue
                if (runs * sz >= a_min_bat_vd
                        and runs * k_par * _bat_ampacity(sz) >= max(i_b_bat, float(bat_breaker_a))):
                    bat_mm2, bat_runs = sz, runs
                    break
            if bat_mm2 is not None:
                break
        if bat_mm2 is None:
            bat_mm2, bat_runs = avail_cable_sizes[-1], 1

        bat_iz = bat_runs * PARALLEL_RUN_FACTOR[bat_runs] * _bat_ampacity(bat_mm2)
        bat_vd_pct = ((2.0 * l_bat * i_dis_inv * COPPER_RESISTIVITY_70C) / (bat_runs * bat_mm2)) / battery["V_bank_nom"] * 100.0
        ka_rating = 25 if _normalize_chemistry(battery["chemistry"]) == "LFP" else 10

        bat_coord_ok = (i_b_bat <= bat_breaker_a <= bat_iz)
        bat_vd_ok = bat_vd_pct <= 1.0
        bat_mm2_ok = bat_mm2 >= bat_min_mm2

        bat_cable_info = {
            "mm2": bat_mm2, "runs": bat_runs, "label": (f"{bat_runs} x {bat_mm2:g}" if bat_runs > 1 else f"{bat_mm2:g}"),
            "length_m": l_bat, "i_b": round(i_b_bat, 1),
            "i_z": round(bat_iz, 1), "vd_pct": round(bat_vd_pct, 2),
        }
        bat_breaker_info = {"rating_a": bat_breaker_a, "type": "DC MCCB / NH00 gS", "breaking_ka": ka_rating}

    # --- AC Cable ---
    phase = inverter.get("phase")
    if phase not in ("single_phase", "three_phase"):
        raise ValueError(f"Unsupported inverter phase: {phase!r} (use 'single_phase' or 'three_phase').")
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
    def _le(a: float, b: float) -> str:  # print the comparison that is actually true
        return "<=" if a <= b else ">"

    coord_parts = [f"PV {pv_mm2}mm2 (I_B={i_b_pv:.1f}A {_le(i_b_pv, pv_iz)} I_z={pv_iz:.1f}A)"]
    if bat_cable_info is not None and bat_breaker_info is not None:
        coord_parts.append(
            f"Batt {bat_cable_info['label']}mm2 (I_B={bat_cable_info['i_b']}A {_le(bat_cable_info['i_b'], bat_breaker_info['rating_a'])} "
            f"I_n={bat_breaker_info['rating_a']}A {_le(bat_breaker_info['rating_a'], bat_cable_info['i_z'])} I_z={bat_cable_info['i_z']}A)"
        )
    coord_parts.append(f"AC {ac_mm2}mm2 (I_B={i_b_ac:.1f}A {_le(i_b_ac, ac_breaker_a)} I_n={ac_breaker_a}A "
                       f"{_le(ac_breaker_a, ac_iz)} I_z={ac_iz:.1f}A)")
    checks.append(make_check(
        "C6.1", "Conductor thermal coordination (I_B <= I_n <= I_z)", "hard", c6_1_ok,
        "coordinated" if c6_1_ok else "violation", "I_B <= I_n <= I_z", "A",
        "; ".join(coord_parts),
        "Increase conductor cross-section (or use parallel runs) so I_B <= breaker I_n <= derated I_z."
    ))

    # C6.2 (HARD): Voltage drop limits across all circuits (PV <= 2%, Batt <= 1%, AC <= 3%)
    pv_vd_worst_pct = max(pv_vd_stc_pct, pv_vd_hot_pct)
    pv_vd_ok = pv_vd_worst_pct <= 2.0  # IEC 62548 practice: limit applies at the worst operating point (hot Vmp)
    c6_2_ok = pv_vd_ok and bat_vd_ok and ac_vd_ok
    vd_parts = [f"PV {pv_vd_stc_pct:.2f}% (hot {pv_vd_hot_pct:.2f}%, limit 2.0%)"]
    if bat_cable_info is not None:
        vd_parts.append(f"Batt {bat_cable_info['vd_pct']:.2f}% (limit 1.0%)")
    vd_parts.append(f"AC {ac_vd_pct:.2f}% (limit 3.0%)")
    # Value = the circuit closest to (or furthest over) its own limit, so a failing circuit is never hidden.
    vd_circuits = [(pv_vd_worst_pct, 2.0), (ac_vd_pct, 3.0)]
    if bat_cable_info is not None:
        vd_circuits.append((float(bat_cable_info["vd_pct"]), 1.0))
    worst_vd_pct = max(vd_circuits, key=lambda c: c[0] / c[1])[0]
    checks.append(make_check(
        "C6.2", "Circuit voltage drop limits", "hard", c6_2_ok,
        round(worst_vd_pct, 2), "PV<=2%, Batt<=1%, AC<=3%", "%",
        "; ".join(vd_parts),
        "Increase cable cross-section or shorten cable run length."
    ))

    # C6.3 (HARD): DC switchgear, gPV fuse and SPD in a standard PV class (600 / 1000 / 1500 V DC, IEC 60269-6 /
    # IEC 61643-31) with the SPD's U_cpv >= 1.1 x the cold string Voc.
    v_oc_max_str = strings["V_oc_max_str"]
    v_dc_need = 1.1 * v_oc_max_str
    dc_rating_v = next((t for t in (600, 1000, 1500) if t >= v_dc_need - 1e-9), 1500)
    c6_3_ok = dc_rating_v >= v_dc_need - 1e-9
    checks.append(make_check(
        "C6.3", "DC disconnect, fuse, and SPD voltage rating", "hard", c6_3_ok,
        dc_rating_v, round(v_dc_need, 2), "V",
        f"DC isolator, gPV fuse, and Type 2 DC SPD rated {dc_rating_v} V DC ({'>=' if c6_3_ok else '<'} 1.1 x "
        f"{v_oc_max_str:.2f} V cold Voc = {v_dc_need:.2f} V).",
        "Shorten the strings: no standard PV DC class (max 1500 V) covers 1.1 x this cold Voc."
    ))

    # C6.4 (HARD if fuse triggered): PV string overcurrent fuse coordination
    checks.append(make_check(
        "C6.4", "PV string overcurrent fuse coordination", "hard" if fuse_required else "info", fuse_ok,
        fuse_rating_a if fuse_required else 0, i_fuse_mod, "A",
        f"String gPV fuse {fuse_rating_a} A required (N_p={n_p})."
        if fuse_required else (f"String fuses optional (N_p={n_p}); {active_mppts} x 2-pole DC isolator rated "
                               f"{dc_rating_v} V DC specified (one per MPPT input)."),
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
        "C6.6", "Earthing (site check required)", "info", True,
        "not measured", "<5 Ohm", "Ohm",
        "Site check required: bond panel frames, structure and Type 2 SPDs to an independent earth pit and MEASURE "
        "earth resistance on site (target < 5 Ohm). Not measured by this design tool."
        + (" Battery breaker breaking capacity must also be confirmed against the battery maker's short-circuit "
           "current." if battery is not None else ""),
    ))

    # C6.7 (HARD): Dedicated PV DC cable minimum gauge
    c6_7_ok = pv_mm2 >= 4.0
    checks.append(make_check(
        "C6.7", "Dedicated PV DC cable minimum gauge", "hard", c6_7_ok,
        pv_mm2, 4.0, "mm2",
        f"PV DC conductor is {pv_mm2} mm2 H1Z2Z2-K / PV1-F ({'>=' if c6_7_ok else '<'} 4.0 mm2 minimum).",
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
            # Each MPPT input is its own PV circuit: one 2-pole isolator and one DC SPD per active MPPT (IEC 62548 /
            # IEC 60364-7-712 isolate all live conductors of every input; a single 2-pole switch would join them).
            "pv_isolator": {"rating_a": _next_standard(i_b_pv, STANDARD_BREAKER_RATINGS_A), "voltage_v": dc_rating_v,
                            "poles": 2, "units": active_mppts, "poles_total": 2 * active_mppts},
            "pv_fuse": {"required": fuse_required, "rating_a": fuse_rating_a if fuse_required else 0, "voltage_v": dc_rating_v},
            "pv_spd": {"type": "Type 2 DC SPD", "ucpv_v": dc_rating_v, "units": active_mppts,
                       "secondary_roof_spd": l_pv > 10.0},
            "bat_breaker": bat_breaker_info,
            "ac_breaker": {"rating_a": ac_breaker_a, "poles": 4 if phase == "three_phase" else 2, "curve": "Type C"},
            # IEC 60364-7-712: a transformerless inverter can leak smooth DC fault current, which blinds a Type A RCD;
            # the inverter AC feeder takes a Type B RCD of 100-300 mA (PV array leakage capacitance trips 30 mA).
            "ac_rcd": {"type": "Type B", "sensitivity_ma": 300, "sensitivity_range_ma": [100, 300],
                       "circuit": "inverter AC feeder",
                       "type_a_allowed_if": "the inverter has a certified IEC 62109-2 RCMU"},
            "load_rcd": {"type": "Type A", "sensitivity_ma": 30, "circuit": "socket and load circuits"},
            "rcd_text": RCD_TEXT,
            "ac_spd": {"type": "Type 2 AC SPD", "uc_v": spd_ac_v},
        },
    }
    return result, checks


# =============================================================================
# STAGE 7: FINANCIALS & PAYBACK (NEPRA 2026 NET BILLING)
# =============================================================================

def _usable_battery_day(battery: dict[str, Any] | None, inverter: dict[str, Any]) -> float:
    """Energy one daily battery cycle delivers to the load (kWh)."""
    if battery is None:
        return 0.0
    is_lfp = battery.get("chemistry") == "LFP"
    dod = float(battery.get("dod", 0.80 if is_lfp else 0.50))
    eta_dis = float(battery.get("eta_dis", 0.97 if is_lfp else 0.85))
    return float(battery.get("E_batt_real", 0.0)) * dod * eta_dis * float(inverter.get("eta_inv", 0.95))


def _fallback_share(profile: str, battery: dict[str, Any] | None) -> float:
    """Fixed self-consumption shares, used only when the daily load is unknown."""
    if profile == "commercial":
        return 0.85 if battery is not None else 0.70
    if battery is None:
        return 0.40
    return 0.70 if battery.get("chemistry") == "LFP" else 0.45


def _self_use_split(e_gen_yr: float, e_day: float, profile: str, battery: dict[str, Any] | None,
                    inverter: dict[str, Any], export_mode: str,
                    cycles_daily: bool = True) -> tuple[float, float]:
    """Average-day energy balance for grid modes -> (self-used kWh/yr, exported kWh/yr).
    direct = min(G, f_day x E_day); shift = min(one usable battery cycle, rest of the day's load, surplus x eta_rt);
    exported = G - direct - shift / eta_rt for net billing, 0 for zero export (curtailed).
    A battery that is not cycled every day (SUB: kept full for outages) shifts nothing."""
    if not cycles_daily:
        battery = None
    if e_day <= 0:
        share = _fallback_share(profile, battery)
        e_self = e_gen_yr * share
        return e_self, (e_gen_yr - e_self) if export_mode == "net_billing" else 0.0
    g = e_gen_yr / 365.0
    f_day = _day_share(profile)
    direct = min(g, f_day * e_day)
    surplus = g - direct
    shift = 0.0
    charge = 0.0
    if battery is not None:
        is_lfp = battery.get("chemistry") == "LFP"
        eta_rt = float(battery.get("eta_rt", 0.92 if is_lfp else 0.80))
        shift = max(0.0, min(_usable_battery_day(battery, inverter), (1.0 - f_day) * e_day, surplus * eta_rt))
        charge = shift / eta_rt
    e_self = 365.0 * (direct + shift)
    e_exp = 365.0 * max(0.0, surplus - charge) if export_mode == "net_billing" else 0.0
    return e_self, e_exp


def _irr_bisection(cashflows: list[float]) -> float | None:
    """True IRR (% per year) of yearly cashflows (index 0 = today): the unique rate r >= 0 where NPV(r) = 0.
    NPV is scanned from 0 to 1000 %/yr; exactly one sign change is refined by bisection. NPV(0) == 0 exactly means
    the money just comes back: 0.0. No root (the money never comes back) or several roots (replacement years can
    make NPV cross zero more than once): None, as no single rate describes the project."""
    def npv(r: float) -> float:
        d = 1.0 / (1.0 + r)
        total, f = 0.0, 1.0
        for cf in cashflows:
            total += cf * f
            f *= d
        return total

    def _sign_changes(seq: list[float]) -> int:
        signs = [1 if v > 0 else -1 for v in seq if v != 0.0]
        return sum(1 for a, b in zip(signs, signs[1:]) if a != b)

    if not cashflows:
        return None
    if sum(cashflows) == 0.0:
        return 0.0
    cumulative, run = [], 0.0
    for cf in cashflows:
        run += cf
        cumulative.append(run)
    r_top = 10.0
    npv_0, npv_top = npv(0.0), npv(r_top)
    if _sign_changes(cashflows) == 1:
        # One sign change of the cashflow (Descartes): NPV has exactly one root above -100 %; it counts only on [0, top].
        brackets = [(0.0, r_top)] if npv_0 > 0.0 > npv_top else []
    elif _sign_changes(cumulative) == 1 and npv_0 > 0.0 > npv_top:
        # The cumulative cashflow changes sign once (Norstrom): exactly one positive root.
        brackets = [(0.0, r_top)]
    else:
        grid = [k / 200.0 for k in range(0, 201)] + [1.0 + k / 10.0 for k in range(1, 91)]  # 0.5 % steps to 100 %
        values = [npv(r) for r in grid]
        if not all(math.isfinite(v) for v in values):
            return None
        brackets = []
        for (r0, v0), (r1, v1) in zip(zip(grid, values), zip(grid[1:], values[1:])):
            if v1 == 0.0:
                brackets.append((r1, r1))
            elif v0 * v1 < 0.0:
                brackets.append((r0, r1))
    if len(brackets) != 1:
        return None
    lo, hi = brackets[0]
    f_lo = npv(lo)
    for _ in range(80):  # far below the 0.1 % shown
        if lo == hi:
            break
        mid = 0.5 * (lo + hi)
        f_mid = npv(mid)
        if f_mid == 0.0:
            lo = hi = mid
            break
        if (f_mid > 0) == (f_lo > 0):
            lo, f_lo = mid, f_mid
        else:
            hi = mid
    return round(50.0 * (lo + hi), 1)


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
    discount: float = 0.12,
    battery_cycles_daily: bool = True,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Stage 7: Calculate low/high CAPEX in PKR, Year-1 savings, payback, NPV, and C7.1-C7.5.
    bos: the Stage 6 result. It is not priced here: the cables and protection are the prices["bos_lump"] line; the
    argument stays so every caller (pipeline, quote re-pricing) passes the same full design.
    battery_cycles_daily: False when the settings card keeps the battery full for outages (SUB); then the battery
    shifts no solar energy into the evening and the savings count only the daytime direct use."""
    if not _is_finite_num(t_imp) or not _is_finite_num(t_exp) or t_imp < 0 or t_exp < 0:
        raise ValueError("t_imp and t_exp must be finite numbers >= 0.")
    if not _is_finite_num(escalation) or not (-1.0 < escalation <= 1.0):
        raise ValueError("escalation must be a yearly rate above -1.0 and at most 1.0 (100 %/yr).")
    if not _is_finite_num(om_rate) or om_rate < 0.0:
        raise ValueError("om_rate must be finite and >= 0.0.")
    if not _is_finite_num(discount) or discount <= -1.0:
        raise ValueError("discount must be finite and > -1.0.")
    if not _is_finite_num(s_gen_yr):
        raise ValueError("s_gen_yr must be finite.")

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
            lo, hi = float(v[0]), float(v[1])
            # A reversed pair still fails C7.1, but the returned range is never upside down.
            return (min(lo, hi), max(lo, hi), lo <= hi)
        return (0.0, 0.0, False)

    p_mod_lo, p_mod_hi, ok_mod = _pair("panel_unit")
    p_inv_lo, p_inv_hi, ok_inv = _pair("inverter")
    own_price = inverter.get("price_pkr") if isinstance(inverter, dict) else None
    if isinstance(inverter, dict) and inverter.get("quote_price_pkr") is not None:
        # No model chosen: the inverter line is the price range across every priced compatible model.
        own_price = inverter.get("quote_price_pkr")
    if (isinstance(own_price, (list, tuple)) and len(own_price) == 2
            and all(_is_finite_num(x) and float(x) > 0 for x in own_price)):
        # A model with its own verified Pakistan price is priced by model, not by the generic inverter line.
        p_inv_lo, p_inv_hi, ok_inv = float(min(own_price)), float(max(own_price)), True
    # The quote line names what is priced: the specification (compatible range) or the model (its own price).
    inv_label = "Inverter"
    if isinstance(inverter, dict) and inverter.get("quote_label"):
        inv_label = str(inverter["quote_label"])
    elif (isinstance(inverter, dict) and isinstance(inverter.get("price_pkr"), (list, tuple))
          and (inverter.get("selected_model") or inverter.get("model"))):
        inv_label = f"Inverter: {inverter.get('selected_model') or inverter.get('model')}"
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

    # C7.2: Tariff bounds (the export rate only matters, and is only checked, for net billing)
    if export_mode == "net_billing":
        c7_2_ok = t_imp > 0 and 0.0 <= t_exp <= t_imp
    else:
        c7_2_ok = t_imp > 0
    checks.append(make_check(
        "C7.2", "Import and export tariff bounds", "hard", c7_2_ok,
        f"imp={t_imp}, exp={t_exp}", "0<=exp<=imp" if export_mode == "net_billing" else "imp>0", "PKR/kWh",
        (f"Off-grid avoided energy rate: PKR {t_imp}/kWh (no utility export)." if export_mode == "off_grid"
         else f"Import PKR {t_imp}/kWh; zero export, so no export rate applies." if export_mode == "zero_export"
         else f"Tariffs validated: import PKR {t_imp}/kWh, export PKR {t_exp}/kWh ({export_mode})."),
        "Ensure import tariff > 0 and export buyback rate does not exceed import tariff."
        if export_mode == "net_billing" else "Ensure import tariff > 0."
    ))

    # F7.2: Self-consumption by an average-day energy balance (grid modes): the array first serves the daytime load
    # directly, then one battery cycle shifts surplus to the evening; the rest is exported (net billing) or curtailed
    # (zero export). Both grid modes use the same self-use, so zero export can never save more than net billing.
    # Off-grid has no grid and no export: savings are capped by the energy it can really serve.
    annual_load_kwh = 365.0 * e_day if e_day > 0 else float("inf")
    e_yr_base = e_yr_1 if e_yr_1 > 0 else (365.0 * p_kwp * 4.5 * 0.95)
    annual_served_kwh = float("inf")
    if export_mode == "off_grid" and e_day > 0:
        served_day = min(e_day, _day_share(profile) * e_day + _usable_battery_day(battery, inverter))
        annual_served_kwh = 365.0 * served_day
    if not isinstance(battery_cycles_daily, bool):
        raise ValueError("battery_cycles_daily must be True or False.")

    def _energy_split(e_gen: float) -> tuple[float, float]:
        if export_mode == "off_grid":
            return min(e_gen, annual_served_kwh), 0.0
        return _self_use_split(e_gen, e_day, profile, battery, inverter, export_mode, battery_cycles_daily)

    e_self_1, _ = _energy_split(e_yr_base)
    if export_mode == "off_grid":
        s_share = (e_self_1 / annual_load_kwh) if e_day > 0 else 1.0  # share of the load served by the system
    else:
        s_share = (e_self_1 / e_yr_base) if e_yr_base > 0 else 0.0     # share of the generation used on site

    # F7.3 - F7.5: Annual savings & 25-year cashflow in nominal PKR. The import tariff, O&M and the replacement
    # prices all rise at the same escalation rate; the export rate is regulated and stays flat.
    # O&M is a share of the plant cost; the net meter is the utility's one-off fee, not plant to maintain.
    c_om = max(12000.0, om_rate * (c_cap_mid - 0.5 * (p_met_lo + p_met_hi)))

    s_1 = 0.0
    cashflows: list[float] = []
    for yr in range(1, 26):
        esc = (1.0 + escalation) ** (yr - 1)
        e_yr_n = e_yr_base * ((1.0 - 0.005) ** (yr - 1))
        e_self, e_exp = _energy_split(e_yr_n)
        s_n = e_self * t_imp * esc + e_exp * t_exp + s_gen_yr - c_om * esc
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
        cashflows.append(s_n - repl * esc)

    # Payback on cumulative net cashflow (savings minus replacements) vs CAPEX. The payback is the LAST time the
    # cumulative line crosses CAPEX, so a replacement that pulls it back under CAPEX cannot leave an early payback.
    pb_escalated: float | None = None
    pb_lifetime: float | None = None
    cum = 0.0
    for yr, cf in enumerate(cashflows, start=1):
        prev = cum
        cum += cf
        if cum >= c_cap_mid and prev < c_cap_mid and cf > 0:
            frac = (c_cap_mid - prev) / cf
            pb_escalated = round((yr - 1) + max(0.0, min(1.0, frac)), 2)
            pb_lifetime = float(yr)
        elif cum < c_cap_mid:
            pb_escalated, pb_lifetime = None, None
    if c_cap_mid <= 0:
        pb_escalated, pb_lifetime = None, None  # no valid CAPEX (C7.1 fails): no payback, never a "0-year" one
    npv_25 = -c_cap_mid + sum(cf / ((1.0 + discount) ** yr) for yr, cf in enumerate(cashflows, start=1))
    irr = _irr_bisection([-c_cap_mid] + cashflows)

    raw_pb_flat = (c_cap_mid / s_1) if (s_1 > 0 and c_cap_mid > 0) else None
    pb_flat: float | None = round(raw_pb_flat, 2) if (raw_pb_flat is not None and raw_pb_flat <= 25.0) else None
    pb_simple: float | None = pb_flat

    # C7.3: Simple payback viability (spec: flag when PB_simple >= 25 years)
    # Also flagged when the simple payback looks fine but the system is not repaid within 25 years once O&M,
    # the tariff rise and battery/inverter replacements are counted.
    c7_3_ok = pb_simple is not None and pb_simple < 25.0 and pb_escalated is not None
    if pb_simple is not None and pb_escalated is None:
        c7_3_msg = (f"Simple payback is {pb_simple:.1f} years, but the system is not repaid within 25 years once "
                    "battery/inverter replacements are counted.")
    elif pb_simple is not None:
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
        "inverter": {"label": inv_label,
                     "qty": 1, "unit": "unit", "low": round(p_inv_lo, 0), "high": round(p_inv_hi, 0)},
        "battery": {"label": "Battery Bank", "qty": int(n_batt), "unit": "units", "low": round(n_batt * p_bat_lo, 0), "high": round(n_batt * p_bat_hi, 0)},
        "structure": {"label": "Mounting Structure", "qty": round(p_kwp, 3), "unit": "kWp", "low": round(p_kwp * p_str_lo, 0), "high": round(p_kwp * p_str_hi, 0)},
        "bos": {"label": "BOS, Cables, Breakers & Earthing", "qty": 1, "unit": "lump", "low": round(p_bos_lo, 0), "high": round(p_bos_hi, 0)},
        "labour": {"label": "Installation & Commissioning", "qty": 1, "unit": "lump", "low": round(p_lab_lo, 0), "high": round(p_lab_hi, 0)},
        "net_meter": {"label": "Green Meter / Net-Billing Dossier", "qty": 1 if export_mode not in ("zero_export", "off_grid") else 0, "unit": "lump", "low": round(p_met_lo, 0), "high": round(p_met_hi, 0)},
    }

    yr1_return = round((s_1 / c_cap_mid) * 100.0, 1) if c_cap_mid > 0 and s_1 > 0 else 0.0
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
        "IRR": irr,
        "YR1_RETURN_PCT": yr1_return,
        "self_consumption_share": round(s_share, 4),
        "price_as_of": price_date,
        "escalation": escalation,
        "discount": discount,
        "om_rate": om_rate,
        # Scalar inputs of this Stage 7 run, so a quote can re-run it with other prices (Seller Mode, BOS tier).
        "model_inputs": {
            "t_imp": t_imp, "t_exp": t_exp, "profile": profile, "export_mode": export_mode, "escalation": escalation,
            "s_gen_yr": s_gen_yr, "om_rate": om_rate, "e_yr_1": e_yr_1, "e_day": e_day, "discount": discount,
            "battery_cycles_daily": battery_cycles_daily,
        },
        "battery_cycles_daily": battery_cycles_daily,
        "tariff_note": f"Savings assume a flat import rate of {t_imp:g} PKR/kWh (real bills are slab-based).",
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
    if export_approved and (not _is_finite_num(approved_kw) or approved_kw <= 0):
        raise ValueError("approved_kw must be a finite number > 0 when export_approved is True.")
    if not _is_finite_num(h_grid) or not (0.0 <= h_grid <= 24.0):
        raise ValueError("h_grid (hours of grid supply per day) must be a number from 0 to 24.")

    checks: list[dict[str, Any]] = []
    can_export = _export_capable(inverter) and system_mode != "off_grid"  # off-grid: no grid to export to
    export_limit_w = (max(0, int(min(inverter["p_rated_kw"], approved_kw) * 1000))
                      if (export_approved and can_export) else 0)
    approved_limit_w = max(0, int(approved_kw * 1000)) if export_approved else 0

    if battery is None:
        checks.append(make_check(
            "C8.1", "On-grid export mode", "info", True,
            "Grid-Tie", "Grid-Tie", "",
            "Grid-tied inverter; battery voltage settings not applicable.",
        ))
        c8_5_ok = (export_limit_w == 0) if not export_approved else (export_limit_w <= approved_limit_w)
        checks.append(make_check(
            "C8.5", "Grid export power clamping", "hard", c8_5_ok,
            export_limit_w, approved_limit_w, "W",
            f"Export power limit set to {export_limit_w} W (export_approved={export_approved}).",
        ))
        model_name = ("the chosen inverter" if inverter.get("quote_label")
                      else inverter.get("selected_model") or inverter.get("model", "this inverter"))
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
    # The inverter's own bus sets its program ranges and steps: a 15S 48.0 V LFP pack still sits on a 48 V model.
    v_sys_inv = inverter.get("v_sys")
    bus = (float(v_sys_inv) / 48.0) if (_is_finite_num(v_sys_inv) and v_sys_inv > 0) else (scale / 4.0)

    def _v01(v: float) -> float:  # charge and cutoff menus are set in 0.1 V clicks
        return round(math.floor(v * 10.0 + 0.5) / 10.0, 1)

    is_off_grid = (system_mode == "off_grid")
    out_prio, chg_prio = _output_priority(system_mode, use_case, chem, h_grid)

    if chem == "LFP":
        # Generic LFP default 3.50 / 3.375 V per cell (56.0 / 54.0 V on 16S); a datasheet value overrides it.
        v_bulk_cell = battery.get("v_bulk_cell")
        v_float_cell = battery.get("v_float_cell")
        bulk_raw = (4.0 * float(v_bulk_cell) if _is_finite_num(v_bulk_cell) and v_bulk_cell > 0 else 14.0) * scale
        float_raw = (4.0 * float(v_float_cell) if _is_finite_num(v_float_cell) and v_float_cell > 0 else 13.5) * scale
        abs_min_v = round(10.0 * scale, 2)  # 2.50 V/cell absolute minimum
        bounds_raw = (13.8 * scale, 14.6 * scale)
        back_grid_raw = 12.5 * scale
        back_batt_raw = 13.25 * scale
        eq_enabled = False
        eq_raw = 0.0
        prog_05 = "LIB" if bms_comms else "USE"
    elif chem in ("AGM", "GEL"):
        bulk_raw = (14.4 if chem == "AGM" else 14.1) * scale
        float_raw = (13.6 if chem == "AGM" else 13.7) * scale
        abs_min_v = round(10.5 * scale, 2)
        bounds_raw = (14.0 * scale, 14.7 * scale)
        back_grid_raw = 11.8 * scale
        back_batt_raw = 13.2 * scale
        eq_enabled = False
        eq_raw = 0.0
        prog_05 = "USE"  # user-defined: Axpert applies the custom Prog 26/27/29 (and equalization) only in USE mode
    else:
        # Tall tubular flooded lead-acid: 11.5 V per 12 V block low cutoff (46.0 V on 48 V) protects cycle life
        bulk_raw = 14.4 * scale
        float_raw = 13.6 * scale
        abs_min_v = round(10.5 * scale, 2)
        bounds_raw = (14.2 * scale, 14.8 * scale)
        back_grid_raw = 11.8 * scale
        back_batt_raw = 13.2 * scale
        eq_enabled = True
        eq_raw = 15.0 * scale
        prog_05 = "USE"  # user-defined: Axpert applies the custom Prog 26/27/29 (and equalization) only in USE mode

    # Settable values: 0.1 V clicks, bulk kept inside its bounds, float strictly below bulk.
    bulk_bounds = (round(math.ceil(bounds_raw[0] * 10.0 - 1e-6) / 10.0, 1),
                   round(math.floor(bounds_raw[1] * 10.0 + 1e-6) / 10.0, 1))
    bulk_v = _v01(bulk_raw)
    if bounds_raw[0] <= bulk_raw <= bounds_raw[1]:  # rounding must not push a valid value out of its bounds
        bulk_v = min(max(bulk_v, bulk_bounds[0]), bulk_bounds[1])
    float_v = _v01(float_raw)
    if float_raw < bulk_raw and float_v >= bulk_v:  # rounding must not make a valid float reach the bulk value
        float_v = round(bulk_v - 0.1, 1)
    cutoff_v = _v01(_CUTOFF_PER_BLOCK[chem] * scale)
    eq_v = _v01(eq_raw) if eq_enabled else 0.0
    # Back to grid at least 2 V above the cutoff on a 48 V bus (1 V on 24 V): the low-battery warning sits there,
    # so a lower transfer point alarms (or trips) under load before the grid takes over.
    transfer_margin = 2.0 * bus
    back_grid_v = round(max(back_grid_raw, cutoff_v + transfer_margin), 2)
    back_batt_v = round(max(back_batt_raw, back_grid_v + 0.5 * bus), 2)
    by_bms = prog_05 == "LIB"  # LIB/BMS mode: the BMS sets charge and cutoff voltages over CAN/RS485
    soc_grid_pct, soc_batt_pct = 25, 80  # LIB mode: Prog 12 / 13 become state-of-charge points

    max_chg_a = round(float(battery["I_ch_set"]), 2)
    i_ch_inv_max = float(inverter.get("max_chg_curr_a", max_chg_a))
    i_ch_batt_max = float(battery.get("I_ch_batt_max", max_chg_a))
    chg_ceiling = min(i_ch_batt_max, i_ch_inv_max)
    no_grid_charge = is_off_grid or h_grid <= 0.0  # no grid hours: the grid can never charge the battery
    max_ac_chg_a = 0.0 if no_grid_charge else round(min(max_chg_a, float(inverter.get("max_ac_chg_curr_a", max_chg_a))), 2)
    if is_off_grid:
        back_grid_v = 0.0
        back_batt_v = 0.0

    is_voltronic = (
        inverter.get("settings_profile") == "voltronic_prog"
        and inverter.get("phase") == "single_phase"
        and inverter.get("topology", "hybrid") != "on_grid"
    )
    settings_profile = "voltronic_prog" if is_voltronic else "generic"

    if is_voltronic:
        # Only values the inverter can actually be set to (Axpert-class 48 V ranges, scaled for 24 V / 12 V buses of
        # the INVERTER): Prog 02 in 10 A steps, Prog 11 in {2, 10, 20, ..., 60} A, Prog 12 (rounded down) 44-51 V and
        # Prog 13 (rounded up) 48-58 V in 1 V steps on 48 V (0.5 V on 24 V / 12 V). The settings fields below are
        # these rounded values, so the dict and the printed card always agree.
        step = 1.0 if bus >= 0.99 else 0.5
        lo12, hi12 = 44.0 * bus, math.floor(51.0 * bus / step + 1e-9) * step
        lo13, hi13 = 48.0 * bus, 58.0 * bus
        max_chg_a = float(max(10, math.floor(chg_ceiling / 10.0 + 1e-9) * 10))
        if not is_off_grid:
            ac_cap = 0.0 if no_grid_charge else min(max_chg_a, float(inverter.get("max_ac_chg_curr_a", max_chg_a)))
            # No AC charging allowed (cap 0) or below the smallest step -> 0 A, never rounded up to 2 A.
            max_ac_chg_a = float(max([a for a in (2, 10, 20, 30, 40, 50, 60) if a <= ac_cap + 1e-9], default=0))
            if chem == "LFP":
                # Largest reserve for load-shedding without BMS comms: 51 V on a 16S pack (3.1875 V/cell), scaled
                # by the pack's own cell count (a 15S pack gets 47.8 V -> 47 V), then onto the inverter's steps.
                target12 = 51.0 / 16.0 * (v_bank_nom / 3.2)
            else:
                target12 = back_grid_raw
            target12 = max(target12, cutoff_v + transfer_margin)
            back_grid_v = math.floor(target12 / step + 1e-9) * step
            if back_grid_v < cutoff_v + transfer_margin - 1e-9:  # rounding down must not eat the margin
                back_grid_v = math.ceil((cutoff_v + transfer_margin) / step - 1e-9) * step
            back_grid_v = min(hi12, max(lo12, back_grid_v))
            back_batt_v = min(hi13, max(lo13, math.ceil(back_batt_raw / step - 1e-9) * step))
            if back_batt_v <= back_grid_v:
                back_batt_v = min(hi13, back_grid_v + step)
            back_grid_v, back_batt_v = round(back_grid_v, 2), round(back_batt_v, 2)

    # Spec v0.2 Section 8.4 Engineering Checks (C8.1 - C8.6)
    # C8.1: Low-voltage disconnect strictly exceeds manufacturer absolute minimum
    c8_1_ok = (cutoff_v > abs_min_v) if is_off_grid else ((cutoff_v > abs_min_v) and (cutoff_v < back_grid_v < back_batt_v))
    if is_off_grid:
        c8_1_msg = (
            f"Prog 29 cutoff={cutoff_v} V (> {abs_min_v} V abs min); off-grid mode (Prog 12/13 N/A)."
            if is_voltronic else
            f"Low-DC cutoff={cutoff_v} V (> {abs_min_v} V abs min); off-grid standalone mode (no grid transfer)."
        )
    elif by_bms:
        c8_1_msg = (
            f"BMS mode: the BMS sets the cutoff (default {cutoff_v} V > {abs_min_v} V abs min); transfer points are "
            f"state of charge: Prog 12 = {soc_grid_pct} % SOC, Prog 13 = {soc_batt_pct} % SOC."
            if is_voltronic else
            f"BMS mode: the BMS sets the cutoff (default {cutoff_v} V > {abs_min_v} V abs min); back to grid at "
            f"{soc_grid_pct} % SOC, back to battery at {soc_batt_pct} % SOC."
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
        (("The Axpert's Prog 02 cannot be set below 10 A, but this battery allows only "
          f"{chg_ceiling:.1f} A: use a bigger battery bank (more Ah) or an inverter with a finer charge setting.")
         if chg_ceiling < 10.0 else f"Lower Prog 02 to <= {chg_ceiling:.1f} A.")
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
        c8_5_ok = (export_limit_w == 0) if not export_approved else (export_limit_w <= approved_limit_w)
        checks.append(make_check(
            "C8.5", "Grid export regulatory clamping", "hard", c8_5_ok,
            export_limit_w, approved_limit_w, "W",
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

    # Prog 12 / 13 act under SBU and under solar first (SUB); in LIB mode they are state-of-charge points.
    sub_note = " (applies in SBU / solar-first)" if out_prio == "SUB" else ""
    if is_off_grid:
        p12_txt, p13_txt = "N/A (Off-Grid)", "N/A (Off-Grid)"
    elif by_bms:
        p12_txt, p13_txt = f"{soc_grid_pct} % SOC{sub_note}", f"{soc_batt_pct} % SOC{sub_note}"
    else:
        p12_txt, p13_txt = f"{back_grid_v} V{sub_note}", f"{back_batt_v} V{sub_note}"
    prog_map = {
        "Prog 01 (Output Priority)": out_prio,
        "Prog 02 (Max Total Charge Current)": f"{max_chg_a} A",
        "Prog 03 (AC Input Range)": "UPS" if use_case == "ups_mode" else "APL",
        "Prog 05 (Battery Type)": prog_05,
        "Prog 06 (Auto Restart on Overload)": "LTE (Enabled)",
        "Prog 07 (Auto Restart on Over-Temperature)": "TTE (Enabled)",
        "Prog 11 (Max Utility Charge Current)": "0 A (Off-Grid)" if is_off_grid else f"{max_ac_chg_a} A",
        "Prog 12 (Back to Grid Voltage)": p12_txt,
        "Prog 13 (Back to Battery Voltage)": p13_txt,
        "Prog 16 (Charger Source Priority)": "OSO (Only Solar)" if is_off_grid else chg_prio,
        "Prog 26 (Bulk / Absorption Voltage)": "Set by BMS" if by_bms else f"{bulk_v} V",
        "Prog 27 (Floating Charge Voltage)": "Set by BMS" if by_bms else f"{float_v} V",
        "Prog 29 (Low DC Cut-off Voltage)": "Set by BMS" if by_bms else f"{cutoff_v} V",
        "Prog 30 (Battery Equalization)": "Enabled" if eq_enabled else "Disabled",
    }
    if eq_enabled:
        prog_map["Prog 31 (Equalization Voltage)"] = f"{eq_v} V"
        prog_map["Prog 33 (Equalization Time)"] = "60 min"
        prog_map["Prog 34 (Equalization Timeout)"] = "120 min"
        prog_map["Prog 35 (Equalization Interval)"] = "30 days"
    if export_approved and can_export and not is_voltronic:
        prog_map["Grid Export Power Limit"] = f"{export_limit_w} W"
    card_notes = ["Program numbers and values are for Axpert VM II / MKS II class inverters; check the model's manual."]
    if eq_enabled:
        card_notes.append("Axpert MKS 1-5 kVA models have no Prog 30-35: equalize manually as the battery maker advises.")
    if chem == "LFP" and not bms_comms and not is_off_grid:
        card_notes.append("Battery reserve for load-shedding is approximate without BMS comms (Prog 12 works on voltage, "
                          "and LFP voltage is flat over most of its charge).")

    # No model chosen yet (brand-neutral quote): the settings text names no brand.
    model_name = ("the chosen inverter" if inverter.get("quote_label")
                  else inverter.get("selected_model") or inverter.get("model", "this inverter"))
    if settings_profile == "voltronic_prog":
        settings_card: dict[str, Any] = {
            "brand_map": True,
            "profile": "voltronic_prog",
            "program_map": prog_map,
            "notes": card_notes,
        }
        out_prog_map = prog_map
    else:
        v_txt = (lambda v: "Set by BMS") if by_bms else (lambda v: v)
        rec_vals = {
            "work_mode": out_prio,
            "charger_priority": "OSO (Only Solar)" if is_off_grid else chg_prio,
            "bulk_chg_v": v_txt(bulk_v),
            "float_chg_v": v_txt(float_v),
            "low_dc_cutoff_v": v_txt(cutoff_v),
            "max_chg_curr_a": max_chg_a,
            "export_power_limit_w": export_limit_w,
            "equalization": f"Enabled ({eq_v} V)" if eq_enabled else "Disabled",
        }
        settings_card = {
            "brand_map": False,
            "note": (
                f"Follow the manufacturer manual for {model_name}; recommended values: "
                f"work mode {out_prio}, "
                + ("charge voltages and cutoff set by the BMS (closed-loop), "
                   if by_bms else f"bulk {bulk_v} V, float {float_v} V, low cutoff {cutoff_v} V, ")
                + f"max charge {max_chg_a} A, export limit {export_limit_w} W."
            ),
            "recommended_values": rec_vals,
        }
        out_prog_map = {}

    # Prog 12/13 battery-transfer points act whenever there is a grid (SBU and solar first). Off-grid the fields are
    # None, exactly as the card prints N/A; in LIB mode they are the SOC points below instead of voltages.
    transfer_active = not is_off_grid
    volts_shown = transfer_active and not by_bms
    return {
        "output_source_priority": out_prio,
        "charger_source_priority": chg_prio,
        "bulk_chg_v": bulk_v,
        "float_chg_v": float_v,
        "low_dc_cutoff_v": cutoff_v,
        "back_to_grid_v": back_grid_v if volts_shown else None,
        "back_to_batt_v": back_batt_v if volts_shown else None,
        "back_to_grid_soc_pct": soc_grid_pct if (transfer_active and by_bms) else None,
        "back_to_batt_soc_pct": soc_batt_pct if (transfer_active and by_bms) else None,
        "transfer_points_active": transfer_active,
        # Same points again under SUB (kept for callers that read them from here).
        "transfer_points_if_sbu": ({"back_to_grid_v": back_grid_v, "back_to_batt_v": back_batt_v}
                                   if (volts_shown and out_prio == "SUB") else None),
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

def _beyond_largest_inverter_fix(p_pv_w: float, inverter_catalog: list[dict[str, Any]], connection_phase: str,
                                 req_topo: str) -> str | None:
    """When the array is larger than the biggest same-phase inverter of the needed type accepts, say so and name the
    real options (this tool sizes one inverter; it does not design parallel units)."""
    same = [float(i["p_pv_max"]) for i in inverter_catalog
            if isinstance(i, dict) and i.get("phase") == connection_phase and _topology_fits(i, req_topo)
            and _is_finite_num(i.get("p_pv_max"))]
    if not same or p_pv_w <= max(same):
        return None
    ph = "single-phase" if connection_phase == "single_phase" else "three-phase"
    opts = []
    if connection_phase == "single_phase":
        opts.append("a 3-phase supply (larger 3-phase inverters)")
    opts.append("a smaller load" if req_topo == "on_grid" else "a smaller load or less backup")
    opts.append("two parallel-capable inverters (confirm parallel operation in that model's manual; "
                "this tool sizes a single inverter only)")
    return (f"The array ({p_pv_w / 1000.0:.2f} kWp) is larger than the biggest {ph} inverter in the catalog accepts "
            f"({max(same) / 1000.0:.2f} kWp PV input). Options: " + "; ".join(opts) + ".")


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
    k_tilt: float | None = None,
    work_mode: str = "SBU",
    use_case: str = "minimize_bill",
    export_approved: bool = False,
    approved_kw: float = 0.0,
    bms_comms: bool = False,
    h_grid: float = 6.0,
    profile: str = "home",
    lengths_m: dict[str, float] | None = None,
    ambient_c: float | None = None,
    forced_n_s: int | None = None,
    forced_n_strings: int | None = None,
    forced_n_par: int | None = None,
    forced_pv_cable_mm2: float | None = None,
    auto_fix: bool = True,
    escalation: float = 0.05,
    om_rate: float = 0.01,
    discount: float = 0.12,
    inverter_quote: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Execute Stages 1-8 with upfront completeness gating and up to 3 deterministic
    auto-remediation cycles.

    Returns:
        {"status": "ok" | "needs_input" | "hard_fail",
         "design": dict | None, "checks": list[dict], "fixes_applied": list[dict],
         "missing_inputs": list[str] (when status == "needs_input")}
    """
    if inverter_quote is not None:
        q_price = inverter_quote.get("price_pkr") if isinstance(inverter_quote, dict) else None
        if (not isinstance(inverter_quote, dict) or not str(inverter_quote.get("label") or "").strip()
                or not isinstance(q_price, (list, tuple)) or len(q_price) != 2
                or not all(_is_finite_num(x) and float(x) > 0 for x in q_price) or float(q_price[0]) > float(q_price[1])):
            raise ValueError("inverter_quote needs a label and a positive PKR price range [low, high] with low <= high.")
    # Normalize physically contradictory mode flags
    effective_grid_status = "off_grid" if system_mode == "off_grid" else grid_status
    effective_export_wanted = False if system_mode == "off_grid" else bool(export_wanted)
    # A hybrid system is solar + grid + battery by definition (the inverter selection already assumes a battery bus),
    # so "hybrid, no backup" is designed with a battery rather than failing inside the pipeline.
    effective_backup_needed = system_mode in ("off_grid", "hybrid") or (system_mode != "on_grid" and bool(backup_needed))
    # Same topology rule as select_inverter.
    if system_mode == "off_grid":
        req_topo = "off_grid"
    elif system_mode == "on_grid":
        req_topo = "on_grid"
    else:
        req_topo = "hybrid" if effective_backup_needed else "on_grid"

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
    missing_inputs += [m for m in _invalid_catalog_numbers(city, module, inverter_catalog, battery_spec, k_bif)
                       if m not in missing_inputs]
    if not (_is_finite_num(f_off) and f_off > 0.0):
        missing_inputs.append("f_off (offset factor must be a finite number > 0)")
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

    if isinstance(city, dict) and isinstance(city.get("design_notes"), (list, tuple)):
        # Site notes from the city table (e.g. coastal salt mist) travel with every result.
        required_notes.extend(str(n) for n in city["design_notes"] if isinstance(n, str) and n.strip())

    if not missing_inputs and effective_export_wanted:
        # Net billing needs an inverter that can export. Off-grid class units (no grid feed-in) are never used for it.
        topo_fit = [inv for inv in inverter_catalog if isinstance(inv, dict) and _topology_fits(inv, req_topo)]
        if topo_fit and not any(_export_capable(inv) for inv in topo_fit):
            missing_inputs.append(
                "inverter_catalog (net billing needs an export-capable inverter; the listed "
                f"{req_topo.replace('_', '-')} models cannot feed the grid: choose zero export or another inverter)")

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
    effective_approved_kw = approved_kw if effective_export_approved else 0.0  # validated (no bool) inside the try
    # Cable derating ambient: the table is rated at 45 C; a hotter site design maximum derates PVC/XLPE runs
    # (cables run in the same air). PV 90 C cable keeps its own 60 C rule inside Stage 6.
    if ambient_c is None:
        t_hot = city.get("T_amb_max")
        cable_ambient_c = max(45.0, float(t_hot)) if _is_finite_num(t_hot) else 45.0
    else:
        cable_ambient_c = ambient_c

    lengths = dict(lengths_m)  # type: ignore[arg-type]
    fixes_applied: list[dict[str, Any]] = []
    pv_floor_kw = 0.0  # array really strung in an earlier cycle; the inverter is re-selected for at least this size
    pending_reselect: tuple[Any, float] | None = None
    # Models that failed a check that depends on the inverter (string window, MPPT current, phase, ...): the next
    # cycle selects the next suitable model instead, so a larger catalog can never give a worse result.
    excluded_models: set[Any] = set()
    pending_exclusion: tuple[Any, list[str]] | None = None
    fixed_par_for: Any = None  # inverter model the battery auto-fix count was made for
    best_attempt: tuple[int, dict[str, Any]] | None = None
    battery_fixes: list[dict[str, Any]] = []  # log entries of that count

    def _bus_takes_battery(inv: dict[str, Any]) -> bool:
        if not bat_chem_norm:
            return True
        return (inv.get("topology", "hybrid") != "on_grid"
                and _battery_series_count(inv.get("v_sys"), battery_spec.get("v_nom"), bat_chem_norm) is not None
                and _is_finite_num(inv.get("max_chg_curr_a")) and inv["max_chg_curr_a"] > 0)

    def _could_serve(inv: dict[str, Any], served: dict[str, Any]) -> bool:
        """A model worth trying next: right topology and phase, exports when net billing, the battery fits its bus,
        and it carries the load and its start-up surge."""
        if not (isinstance(inv, dict) and _topology_fits(inv, req_topo) and inv.get("phase") == connection_phase
                and (not effective_export_wanted or _export_capable(inv)) and _bus_takes_battery(inv)):
            return False
        if (effective_export_wanted and _is_finite_num(sanctioned_load_kw)
                and float(inv["p_rated_kw"]) > float(sanctioned_load_kw)):
            return False  # never trade an engineering failure for a sanctioned-load blocker
        if inv.get("auto_select", True) is False:
            return False  # never auto-picked, so excluding the current model for it would pick something else
        p_ac_w = float(inv["p_rated_kw"]) * 1000.0
        return (p_ac_w >= 1.25 * float(served.get("P_peak_served", 0.0))
                and float(inv.get("p_surge_w", 2.0 * p_ac_w)) >= float(served.get("P_surge_served", 0.0)))

    cur_forced_n_s = forced_n_s
    cur_forced_n_strings = forced_n_strings
    cur_forced_n_par = forced_n_par
    cur_forced_pv_mm2 = forced_pv_cable_mm2

    # The battery is cycled daily only under SBU / off-grid (same rule as the Stage 8 card); Stage 2 and Stage 7 use it.
    bat_chem_norm = (_normalize_chemistry(battery_spec.get("chemistry"))
                     if (isinstance(battery_spec, dict) and effective_backup_needed) else "")
    cycles_daily = bool(bat_chem_norm) and battery_cycles_daily(system_mode, use_case, bat_chem_norm)
    bat_eta_rt = (float(battery_spec["eta_rt"]) if (bat_chem_norm and _is_finite_num(battery_spec.get("eta_rt")))
                  else None)
    zero_export_grid = system_mode != "off_grid" and not effective_export_wanted
    battery_shift_kwh: float | None = None  # real daily battery shift for the zero-export target, once known
    shift_pass_done = False
    # Off-grid autonomy: at least two nights; a longer request (C1.6 allows up to 72 h) adds a night per 24 h.
    n_aut_req = (max(2, math.ceil(float(h_bk) / 24.0 - 1e-9))
                 if (system_mode == "off_grid" and _is_finite_num(h_bk) and h_bk > 0) else
                 (2 if system_mode == "off_grid" else 1))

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
        if effective_export_approved and (not _is_finite_num(effective_approved_kw) or effective_approved_kw <= 0):
            raise ValueError("approved_kw must be a finite number > 0 (not true/false) when export is approved.")
        effective_approved_kw = float(effective_approved_kw)
        cycle = 0
        max_fix_cycles = 3
        while True:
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

            # Stop early if Stage 1 inputs are invalid (C1.1 load or C1.6 backup duration): one clear input error
            # instead of a cascade of downstream failures sized for an impossible load.
            if any(c["id"] in ("C1.1", "C1.6") and not c["passed"] for c in c1):
                return {
                    "status": "hard_fail",
                    "primary_blocker": None,
                    "other_issues": [],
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
                profile=profile,
                eta_rt=bat_eta_rt,
                battery_shift_kwh=battery_shift_kwh,
                battery_cycles_daily=cycles_daily,
                k_tilt=k_tilt,
            )
            all_checks.extend(c2)

            # Stage 3
            bat_v_nom = float(battery_spec["v_nom"]) if (isinstance(battery_spec, dict) and effective_backup_needed and _is_finite_num(battery_spec.get("v_nom"))) else None
            inv_res, c4 = select_inverter(
                load=load_res,
                pv=dict(pv_res, P_pv_real=max(pv_res["P_pv_real"], pv_floor_kw)),
                inverter_catalog=[i for i in inverter_catalog if i.get("model") not in excluded_models]
                or inverter_catalog,
                grid_status=effective_grid_status,
                backup_needed=effective_backup_needed,
                export_wanted=effective_export_wanted,
                connection_phase=connection_phase,
                sanctioned_load_kw=sanctioned_load_kw,
                whole_house_backup=whole_house_backup,
                system_mode=system_mode,
                battery_v_nom=bat_v_nom,
                battery_chem=bat_chem_norm or None,
            )
            all_checks.extend(c4)
            if pending_reselect is not None:
                if inv_res.get("selected_model") != pending_reselect[0]:
                    fixes_applied.append({
                        "check_id": "C3.6",
                        "action": (f"Re-selected the inverter for the array as strung ({pending_reselect[1]:.2f} kWp): "
                                   f"{pending_reselect[0]} -> {inv_res.get('selected_model')}."),
                    })
                pending_reselect = None
            if fixed_par_for is not None and inv_res.get("model", inv_res.get("selected_model")) != fixed_par_for:
                # A battery count added for another inverter (another bus) does not carry over: size it afresh, and
                # drop its log entries so the listed fixes match the final design.
                cur_forced_n_par = forced_n_par
                fixed_par_for = None
                fixes_applied[:] = [f for f in fixes_applied if not any(f is b for b in battery_fixes)]
                battery_fixes.clear()
            if pending_exclusion is not None:
                if inv_res.get("selected_model") != pending_exclusion[0]:
                    fixes_applied.append({
                        "check_id": "/".join(pending_exclusion[1]),
                        "action": (f"{pending_exclusion[0]} cannot meet {', '.join(pending_exclusion[1])} for this "
                                   f"design: re-selected the next model, {inv_res.get('selected_model')}."),
                    })
                pending_exclusion = None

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
            _replace_check(all_checks, _c2_3_check(gen_ratio, pv_res["E_yr_1"], system_mode,
                                                   zero_export=not effective_export_wanted,
                                                   e_target=pv_res["E_target"]))

            # Re-evaluate C4.3 (array DC power vs inverter P_pv_max) on N_mod_final. The "beyond the largest inverter"
            # advice quotes the array the load NEEDS (Stage 2), not a strung array that had to be trimmed.
            p_pv_final_w = pv_res["P_pv_real"] * 1000.0
            p_pv_needed_w = max(p_pv_final_w, float(pv_res["P_pv"]) * 1000.0)
            beyond_fix = _beyond_largest_inverter_fix(p_pv_needed_w, inverter_catalog, connection_phase, req_topo)
            _replace_check(all_checks, _c2_4_check(system_mode, pv_res["P_pv_real"], city, pv_res["k_soil"],
                                                   pv_res["E_target"], pv_res["P_pv"], beyond_fix))
            _replace_check(all_checks, make_check(
                "C4.3", "PV array power vs inverter P_pv_max", "hard", p_pv_final_w <= inv_res["p_pv_max"],
                p_pv_final_w, inv_res["p_pv_max"], "W",
                f"Final PV array {p_pv_final_w:.0f} W vs inverter max PV input {inv_res['p_pv_max']:.0f} W.",
                beyond_fix or "Reduce panel count or select an inverter with higher PV input capacity."
            ))
            if beyond_fix:
                for c in all_checks:
                    # C4.8 fails when the selector had to fall back to another phase because no same-phase unit fits.
                    if c["id"] in ("C3.6", "C4.8", "C2.4") and not c["passed"]:
                        c["fix"] = beyond_fix

            # Stage 5 (a battery design on an inverter whose bus the battery cannot be wired to is already a C4.5 / C4.6
            # hard failure: no bank is sized for it)
            if (system_mode == "on_grid" and not effective_backup_needed) or not _bus_takes_battery(inv_res):
                bat_res = None
            else:
                bat_res, c5 = size_battery(
                    load=load_res,
                    inverter=inv_res,
                    battery_spec=battery_spec,  # type: ignore[arg-type]
                    city=city,
                    work_mode=work_mode,
                    n_aut=n_aut_req,
                    forced_n_par=cur_forced_n_par,
                    # C5.5: off-grid must refill the battery in winter too (no grid to fall back on)
                    e_gen_day=(pv_res["P_pv_real"] * float(city["Y_winter"]) * pv_res["k_soil"]
                               if system_mode == "off_grid" else pv_res["E_yr_1"] / 365.0),
                    day_share=None if system_mode == "off_grid" else _day_share(profile),
                )
                all_checks.extend(c5)
                if zero_export_grid and cycles_daily and not shift_pass_done:
                    # Zero export: size the array once more for what this battery really shifts per day.
                    shift_pass_done = True
                    battery_shift_kwh = _usable_battery_day(bat_res, inv_res)
                    continue

            # Stage 6
            bos_res, c6 = size_cables_and_protection(
                strings=str_res,
                module=module,
                inverter=inv_res,
                battery=bat_res,
                lengths_m=lengths,
                ampacity_table=ampacity_table,
                ambient_c=cable_ambient_c,
                forced_pv_cable_mm2=cur_forced_pv_mm2,
            )
            all_checks.extend(c6)

            # Stage 7
            if inverter_quote is not None:
                # The quote names the specification and prices the compatible range; the selected model stays the
                # engineering reference for strings, cables and settings.
                inv_res = {**inv_res, "price_basis": "compatible_range", "quote_label": str(inverter_quote["label"]),
                           "quote_price_pkr": [float(inverter_quote["price_pkr"][0]),
                                               float(inverter_quote["price_pkr"][1])],
                           "quote_min_kw": (float(inverter_quote["min_kw"])
                                            if _is_finite_num(inverter_quote.get("min_kw")) else None)}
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
                e_day=load_res.get("E_day_exact", load_res["E_day"]),
                escalation=escalation,
                om_rate=om_rate,
                discount=discount,
                battery_cycles_daily=cycles_daily if bat_res is not None else True,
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
            if bat_res is not None and _is_finite_num(set_res.get("max_chg_curr_a")):
                # C5.4 against the charge current the card really programs (e.g. Prog 02 rounded down to 10 A steps)
                _replace_check(all_checks, _c5_4_check(
                    float(bat_res["I_ch_need"]), float(set_res["max_chg_curr_a"]),
                    "programmed charge current (Prog 02)" if set_res.get("settings_profile") == "voltronic_prog"
                    else "programmed charge current"))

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

            # Regulatory / contractual blockers require explicit user choice -> needs_input. They are decisions, not
            # design defects, so attempts are compared on the other hard failures: when an auto-fix left more of those
            # than an earlier attempt, the earlier attempt is returned instead.
            n_engineering = len(fail_ids - set(REGULATORY_BLOCKER_PRIORITY))
            if fail_ids.intersection({"C2.2", "C4.4", "C4.7"}) and best_attempt is not None \
                    and n_engineering > best_attempt[0]:
                break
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

            # Keep the attempt with the fewest hard failures: a fix that turns out worse is never what is returned.
            if best_attempt is None or n_engineering < best_attempt[0]:
                best_attempt = (n_engineering, {
                    "design": {"load": load_res, "pv": pv_res, "inverter": inv_res, "strings": str_res,
                               "battery": bat_res, "bos": bos_res, "financials": fin_res, "settings": set_res},
                    "checks": list(all_checks),
                    "fixes_applied": [dict(f) for f in fixes_applied],
                })

            if not auto_fix or cycle >= max_fix_cycles:
                break

            # Deterministic auto-remediation (honest logging, upward-only panel sizing, no bogus loops)
            remediated = False

            if "C3.1" in fail_ids:
                old_ns = str_res["N_s"]
                old_n_str = str_res["N_strings"]
                old_panels = str_res["N_mod_final"]
                old_kwp = str_res["P_pv_real_final"]
                target_panels = max(n_mod_before_str, old_panels)
                p_pv_max_w = float(inv_res["p_pv_max"])
                k_area_fix = float(pv_res["k_tilt"])
                # Every legal uniform layout (cold Voc and hot Vmp window, MPPT inputs) that stays within the inverter's
                # PV input and the roof: the smallest one that reaches the target, else the largest below it (trim,
                # e.g. a 1-MPPT inverter that cannot take a second string). Ties: fewer strings, then the 97 % margin.
                best = None
                for n_str_try in range(1, max(1, min(str_res["max_total_strings"], target_panels)) + 1):
                    for ns_try in range(str_res["N_s_min"], str_res["N_s_max"] + 1):
                        n_try = ns_try * n_str_try
                        if n_try * module["p_mp"] > p_pv_max_w + 1e-9:
                            continue
                        if a_roof_m2 is not None and k_area_fix * n_try * module["area_m2"] > a_roof_m2 + 1e-9:
                            continue
                        reach = (0, n_try - target_panels) if n_try >= target_panels else (1, target_panels - n_try)
                        key = (reach, n_str_try, ns_try > str_res["N_s_safe"])
                        if best is None or key < best[0]:
                            best = (key, ns_try, n_str_try)

                if best is not None and (best[1], best[2]) != (old_ns, old_n_str):
                    _, new_ns, new_n_str = best
                    new_panels = new_ns * new_n_str
                    new_kwp = round((new_panels * module["p_mp"]) / 1000.0, 3)
                    cur_forced_n_s = new_ns
                    cur_forced_n_strings = new_n_str
                    why = "" if new_panels >= target_panels else (
                        " (fewer panels: the larger layouts exceed the inverter's PV input or MPPT inputs"
                        + (" or the roof" if a_roof_m2 is not None else "") + ")")
                    fixes_applied.append({
                        "check_id": "C3.1",
                        "action": (f"Reconfigured string from {old_n_str}x{old_ns}S to {new_n_str}x{new_ns}S to clear "
                                   f"cold Voc limit{why}."),
                        "old_panels": old_panels,
                        "new_panels": new_panels,
                        "old_kwp": old_kwp,
                        "new_kwp": new_kwp,
                    })
                    remediated = True

            bat_fails = sorted(fail_ids & {"C5.1", "C5.2", "C5.6"})
            if bat_fails and bat_res is not None:
                old_par = bat_res["N_par"]
                old_units = bat_res["N_units"]
                old_kwh = bat_res["E_batt_real"]
                new_par = old_par + 1
                new_units = bat_res["N_series"] * new_par
                new_kwh = round((new_par * battery_spec["c_ah"] * bat_res["V_bank_nom"]) / 1000.0, 3)  # type: ignore[index]
                cur_forced_n_par = new_par
                fixed_par_for = inv_res.get("model", inv_res.get("selected_model"))
                battery_fixes.append({
                    "check_id": "/".join(bat_fails),
                    "action": f"Incremented parallel battery strings from {old_par}P to {new_par}P.",
                    "old_units": old_units,
                    "new_units": new_units,
                    "old_kwh": old_kwh,
                    "new_kwh": new_kwh,
                })
                fixes_applied.append(battery_fixes[-1])
                remediated = True

            c6_pv_fail = fail_ids.intersection({"C6.1", "C6.2", "C6.7"})
            if c6_pv_fail and cur_forced_pv_mm2 is not None:
                old_mm2 = bos_res["cables"]["pv"]["mm2"]
                cur_forced_pv_mm2 = None
                fixes_applied.append({
                    "check_id": "/".join(sorted(c6_pv_fail)),
                    "action": f"Released forced {old_mm2} mm2 PV cable to auto-select compliant standard gauge.",
                })
                remediated = True

            if ("C3.6" in fail_ids or "C4.3" in fail_ids) and str_res["P_pv_real_final"] > pv_floor_kw + 1e-9:
                pv_floor_kw = str_res["P_pv_real_final"]
                # Logged next cycle, and only if the selection really changes to another model.
                pending_reselect = (inv_res.get("selected_model"), pv_floor_kw)
                remediated = True

            # A hard failure that depends on the inverter (and was not fixed above): try the next suitable model.
            inv_fails = sorted(fail_ids & INVERTER_DEPENDENT_CHECKS)
            if inv_fails and not remediated:
                model = inv_res.get("model", inv_res.get("selected_model"))
                others = [i for i in inverter_catalog if isinstance(i, dict) and i.get("model") != model
                          and i.get("model") not in excluded_models and _could_serve(i, inv_res)]
                if others and model is not None:
                    excluded_models.add(model)
                    pending_exclusion = (inv_res.get("selected_model"), inv_fails)
                    max_fix_cycles += 1  # each excluded model earns one more cycle (bounded by the catalog)
                    remediated = True

            if not remediated:
                break
            cycle += 1

    except (ValueError, TypeError, ZeroDivisionError, KeyError, OverflowError) as exc:
        all_checks.append(make_check(
            "PIPELINE", "Input and execution validation", "hard", False,
            type(exc).__name__, "valid inputs", "",
            str(exc),
            "Correct the invalid input parameter and re-run the pipeline."
        ))
        return {
            "status": "hard_fail",
            "primary_blocker": None,
            "other_issues": [],
            "error": str(exc),
            "required_notes": list(required_notes),
            "design": None,
            "checks": all_checks,
            "fixes_applied": fixes_applied,
        }

    if best_attempt is not None:
        return {
            "status": "hard_fail",
            "primary_blocker": None,
            "other_issues": [],
            "required_notes": list(required_notes),
            **best_attempt[1],
        }
    return {
        "status": "hard_fail",
        "primary_blocker": None,
        "other_issues": [],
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


# A model rated above this multiple of the design's need is shown as oversized, not as a compatible alternative.
OVERSIZE_FACTOR = 2.0


def compatible_inverters(run_kwargs: dict[str, Any], catalog: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Brand-neutral view of a design: the inverter specification the load needs and every catalog model that meets it.

    Each candidate is checked with a full pipeline run on its own datasheet values (strings, MPPT window, currents,
    battery bus, cables), so a model is 'compatible' only when that design passes every hard check. The price range
    covers the compatible models that have a verified price; no model is preferred."""
    catalog = list(catalog if catalog is not None else run_kwargs.get("inverter_catalog") or [])
    base = run_design_pipeline(**run_kwargs)
    design = base.get("design") or {}
    inv = design.get("inverter") or {}
    pv = design.get("pv") or {}
    topo = inv.get("topology")
    phase = run_kwargs.get("connection_phase")
    exporting = bool(run_kwargs.get("export_wanted")) and run_kwargs.get("system_mode") != "off_grid"
    sanction = run_kwargs.get("sanctioned_load_kw")
    peak = float(inv.get("P_peak_served") or 0.0)
    spec = {
        "topology": topo,
        "phase": phase,
        "min_ac_kw": round(1.25 * peak / 1000.0, 2) if topo != "on_grid" else None,
        "min_surge_w": round(float(inv.get("P_surge_served") or 0.0), 0) if topo != "on_grid" else None,
        "pv_array_kwp": pv.get("P_pv_real"),
        "battery_bus": "48 V class" if design.get("battery") else None,
        "export": exporting,
        "max_ac_kw": float(sanction) if (exporting and _is_finite_num(sanction)) else None,
    }
    models: list[dict[str, Any]] = []
    for cand in catalog:
        if cand.get("phase") != phase or (topo and not _topology_fits(cand, topo)):
            continue
        if exporting and not _export_capable(cand):
            continue
        try:
            res = run_design_pipeline(**{**run_kwargs, "inverter_catalog": [cand]})
        except (ValueError, KeyError, TypeError) as exc:  # a catalog row the engine cannot use is reported, not hidden
            models.append({"model": cand.get("model"), "status": "error", "reason": str(exc)})
            continue
        failed = [c for c in res.get("checks", []) if c.get("severity") == "hard" and not c.get("passed")]
        fails = [c["id"] for c in failed]
        models.append({
            "model": cand.get("model"),
            "brand": cand.get("brand"),
            "p_rated_kw": cand.get("p_rated_kw"),
            "price_pkr": cand.get("price_pkr"),
            "eta_inv": cand.get("eta_inv"),
            "datasheet_url": cand.get("datasheet_url"),
            "certified": bool((cand.get("certification") or {}).get("verified")),
            "status": res.get("status"),
            "compatible": res.get("status") == "ok",
            "failed_checks": fails,
            "failed_details": [{k: c.get(k) for k in ("id", "name", "message", "value", "limit")} for c in failed],
        })
    # Right-sizing: a passing model rated above the larger of OVERSIZE_FACTOR x the need and 1.25 x the smallest
    # passing model is not a sensible alternative; it is listed as oversized and kept out of the price range.
    need_kw = spec.get("min_ac_kw") or spec.get("pv_array_kwp")
    passing_kw = [float(m["p_rated_kw"]) for m in models if m.get("compatible") and _is_finite_num(m.get("p_rated_kw"))]
    if passing_kw and _is_finite_num(need_kw) and float(need_kw) > 0:
        cap_kw = max(OVERSIZE_FACTOR * float(need_kw), 1.25 * min(passing_kw))
        for m in models:
            if m.get("compatible") and float(m.get("p_rated_kw") or 0.0) > cap_kw + 1e-9:
                m["compatible"] = False
                m["failed_checks"] = ["OVERSIZED"]
                m["failed_details"] = [{"id": "OVERSIZED", "name": "Rating far above the need",
                                        "message": f"{float(m['p_rated_kw']):g} kW is above the {cap_kw:g} kW "
                                                   "right-size limit for this design.",
                                        "value": m.get("p_rated_kw"), "limit": round(cap_kw, 2)}]
        spec["right_size_cap_kw"] = round(cap_kw, 2)
    ok_priced = [m for m in models if m.get("compatible") and isinstance(m.get("price_pkr"), (list, tuple))]
    price_range = ([min(float(m["price_pkr"][0]) for m in ok_priced), max(float(m["price_pkr"][1]) for m in ok_priced)]
                   if ok_priced else None)
    return {"spec": spec, "models": models, "compatible_count": sum(1 for m in models if m.get("compatible")),
            "price_range_pkr": price_range}


def inverter_spec_label(spec: dict[str, Any], compatible_count: int | None = None) -> str:
    """Plain specification name of the inverter a design needs, e.g. '3-phase hybrid inverter, at least 6.25 kW'."""
    phase = {"three_phase": "3-phase", "single_phase": "1-phase"}.get(str(spec.get("phase")), "")
    topo = {"hybrid": "hybrid", "on_grid": "on-grid", "off_grid": "off-grid"}.get(str(spec.get("topology")), "")
    head = " ".join(x for x in (phase, topo, "inverter") if x)
    if _is_finite_num(spec.get("min_ac_kw")):
        head += f", at least {float(spec['min_ac_kw']):g} kW"
    elif _is_finite_num(spec.get("pv_array_kwp")):
        head += f" for a {float(spec['pv_array_kwp']):g} kWp array"
    if compatible_count is not None:
        head += f", {int(compatible_count)} compatible model{'s' if int(compatible_count) != 1 else ''}"
    return head[:1].upper() + head[1:]


def inverter_quote_from_view(view: dict[str, Any]) -> dict[str, Any] | None:
    """The brand-neutral quote line for a compatible-inverter view: the specification and the price range across the
    priced compatible models. None when no compatible model has a verified price."""
    rng = view.get("price_range_pkr")
    if not (isinstance(rng, (list, tuple)) and len(rng) == 2 and all(_is_finite_num(x) and float(x) > 0 for x in rng)):
        return None
    spec = view.get("spec") or {}
    return {"label": inverter_spec_label(spec, view.get("compatible_count")),
            "price_pkr": [float(rng[0]), float(rng[1])],
            "min_kw": float(spec["min_ac_kw"]) if _is_finite_num(spec.get("min_ac_kw")) else None}


def run_brand_neutral_design(run_kwargs: dict[str, Any], catalog: list[dict[str, Any]],
                             chosen: dict[str, Any] | None = None) -> dict[str, Any]:
    """Run a design the brand-neutral way and attach the compatible-inverter view as result['inverter_choice'].

    run_kwargs: the design inputs without a user-chosen inverter (their catalog gives the engineering reference).
    chosen: the catalog model the user picked; the design then runs with that model only and prices it by its own
    price. With no model chosen the quote names the specification and prices the range across priced compatible
    models (when there is one)."""
    view = compatible_inverters(run_kwargs, catalog)
    if chosen is not None:
        res = run_design_pipeline(**{**run_kwargs, "inverter_catalog": [chosen]})
    else:
        quote = inverter_quote_from_view(view)
        res = run_design_pipeline(**run_kwargs, inverter_quote=quote) if quote else run_design_pipeline(**run_kwargs)
    if isinstance(res, dict):
        res["inverter_choice"] = {**view, "chosen_model": (chosen or {}).get("model") if chosen else None}
    return res
