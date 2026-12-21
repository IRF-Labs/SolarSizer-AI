"""
SolarSizer: property, metamorphic, boundary and seeded-sweep tests (test_engine_properties.py)
=============================================================================================
Runs against the REAL app catalogs (app.py) plus small synthetic fixtures for exact check limits.
Plain unittest, fixed seeds, no real date/time, no network. Target runtime: a few seconds.
The design-rule classes at the end are grouped by engine stage (load, PV, strings, protection, battery, settings
card, financials, quote text, input validation).
"""

import collections
import copy
import itertools
import json
import math
import random
import unittest

from app import (
    AMPACITY_TABLE,
    BATTERY_LFP_51V,
    BATTERY_TUBULAR_12V,
    CITIES,
    DEFAULT_LENGTHS_M,
    INVERTER_CATALOG,
    PANEL_580W,
    PRICES_PKR,
)
from catalog_fixture import LEGACY_INVERTER_CATALOG
from solarsizer_engine import (
    build_inverter_settings,
    calc_cost_and_payback,
    calc_load,
    run_design_pipeline,
    select_inverter,
    size_battery,
    size_cables_and_protection,
    size_pv_array,
    size_strings,
)

PRICES_TUBULAR = dict(PRICES_PKR, battery_unit=(52000, 62000))
ALLOWED_STATUS = {"ok", "needs_input", "hard_fail"}
ALLOWED_SEVERITY = {"hard", "soft", "info"}
MODES = ("on_grid", "hybrid", "off_grid")
PHASES = ("single_phase", "three_phase")


def _check(checks, cid):
    hits = [c for c in checks if c["id"] == cid]
    if len(hits) != 1:
        raise AssertionError(f"expected exactly one {cid}, got {len(hits)}")
    return hits[0]


def _nonfinite(obj, path=""):
    if isinstance(obj, float):
        if not math.isfinite(obj):
            yield path
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield from _nonfinite(v, f"{path}.{k}")
    elif isinstance(obj, (list, tuple)):
        for i, v in enumerate(obj):
            yield from _nonfinite(v, f"{path}[{i}]")


def _kwargs(city="Lahore", mode="hybrid", phase="three_phase", chem="LFP", **over):
    bat = BATTERY_LFP_51V if chem == "LFP" else BATTERY_TUBULAR_12V
    kw = dict(
        city=CITIES[city], module=PANEL_580W, inverter_catalog=INVERTER_CATALOG, battery_spec=bat,
        ampacity_table=AMPACITY_TABLE, prices=PRICES_PKR if chem == "LFP" else PRICES_TUBULAR,
        lengths_m=DEFAULT_LENGTHS_M, t_imp=55.0, t_exp=8.13, system_mode=mode, connection_phase=phase,
        export_wanted=False, sanctioned_load_kw=None, backup_needed=(mode != "on_grid"),
    )
    kw.update(over)
    return kw


def invariant_violations(res, kw):
    """Every result, any status. Returns a list of human-readable violations."""
    v = []
    if res.get("status") not in ALLOWED_STATUS:
        v.append(f"status {res.get('status')!r}")
    for p in _nonfinite(res):
        v.append(f"non-finite {p}")
    try:
        json.dumps(res, allow_nan=False)  # every result must be plain JSON (no NaN / Infinity)
    except (ValueError, TypeError) as exc:
        v.append(f"not JSON-safe: {exc}")
    for c in res.get("checks", []):
        for k in ("id", "severity", "passed"):
            if k not in c:
                v.append(f"check missing {k}: {c}")
        if c.get("severity") not in ALLOWED_SEVERITY:
            v.append(f"bad severity {c.get('id')}={c.get('severity')}")
        if c.get("severity") == "info" and not c.get("passed"):
            v.append(f"info check failed {c.get('id')}")
        if c.get("passed") and c.get("fix") is not None:
            v.append(f"passed check carries a fix {c.get('id')}")
    ids = [c["id"] for c in res.get("checks", [])]
    dups = sorted(i for i, n in collections.Counter(ids).items() if n > 1)
    if dups:
        v.append(f"duplicate check ids {dups}")
    hard_failed = {c["id"] for c in res.get("checks", []) if c["severity"] == "hard" and not c["passed"]}
    st = res.get("status")
    if st == "ok" and hard_failed:
        v.append(f"status ok with failed hard checks {sorted(hard_failed)}")
    if st == "hard_fail" and not hard_failed:
        v.append("hard_fail without a failed hard check")
    if st == "needs_input":
        if res.get("design") is None:
            if not res.get("missing_inputs"):
                v.append("needs_input without missing_inputs")
        elif res.get("primary_blocker") not in hard_failed:
            v.append(f"primary_blocker {res.get('primary_blocker')} not a failed hard check")
    if "PIPELINE" in ids:
        v.append(f"internal exception surfaced: {res.get('error')}")

    d = res.get("design") or {}
    fin = d.get("financials")
    if fin:
        if fin["C_cap_low"] > fin["C_cap_high"]:
            v.append("CAPEX low > high")
        if not (0.0 <= fin["self_consumption_share"] <= 1.0):
            v.append(f"self-consumption share {fin['self_consumption_share']}")
        pf, pe, pl = fin["PB_flat"], fin["PB_escalated"], fin["PB_lifetime"]
        if pl is not None and pe is None:
            v.append("PB_lifetime set but PB_escalated missing")
        if pe is not None and pl is not None and math.ceil(pe - 1e-9) > pl:
            v.append(f"PB_escalated {pe} after PB_lifetime {pl}")
        # PB_lifetime is the whole year in which the (last) escalated crossing happens.
        if pe is not None and pl is not None and not (pl - 1.0 <= pe <= pl):
            v.append(f"PB_lifetime {pl} is not the year of PB_escalated {pe}")
        if pl is None and pe is not None:
            v.append("PB_escalated set but PB_lifetime missing")
    if st == "ok":
        s, inv, bat, pv = d["strings"], d["inverter"], d["battery"], d["pv"]
        v_lim = min(inv["v_dc_max"], kw["module"]["max_system_v"])
        if s["V_oc_max_str"] > v_lim + 1e-6:
            v.append(f"cold Voc {s['V_oc_max_str']} > {v_lim}")
        if s["V_mp_hot_str"] < inv["v_mppt_min"] - 1e-6:
            v.append("hot Vmp below MPPT min")
        if s["V_oc_hot_str"] < inv["v_start"] - 1e-6:
            v.append("hot Voc below start voltage")
        if s["N_strings"] > s["max_total_strings"]:
            v.append("more strings than MPPT inputs allow")
        if s["P_pv_real_final"] * 1000.0 > inv["p_pv_max"] + 1e-6:
            v.append("array above inverter P_pv_max")
        if s["N_mod_final"] != s["N_s"] * s["N_strings"] or pv["N_mod"] != s["N_mod_final"]:
            v.append("panel counts inconsistent")
        if inv["phase"] != kw["connection_phase"]:
            v.append("inverter phase != site phase")
        if kw["system_mode"] == "on_grid" and bat is not None:
            v.append("on-grid design carries a battery")
        if kw["system_mode"] != "on_grid" and bat is None:
            v.append("battery mode without battery")
        if bat is not None and bat["E_batt_real"] + 1e-9 < 0.99 * bat["E_batt"]:
            v.append("battery below required energy")
    return v


def _random_kwargs(rng):
    mode = rng.choice(MODES)
    chem = rng.choice(["LFP", "TUB"])
    kw = _kwargs(
        city=rng.choice(sorted(CITIES)), mode=mode, phase=rng.choice(PHASES), chem=chem,
        t_imp=round(rng.uniform(20.0, 90.0), 2), t_exp=round(rng.uniform(0.0, 20.0), 2),
        h_bk=rng.choice([0.5, 1.0, 2.0, 4.0, 6.0, 8.0, 12.0, 24.0] + ([48.0, 72.0] if mode == "off_grid" else [])),
        export_wanted=rng.random() < 0.5,
        backup_needed=rng.random() < 0.7,
        sanctioned_load_kw=rng.choice([3.0, 5.0, 7.0, 10.0, 12.0, 15.0, 20.0]),
        profile=rng.choice(["home", "commercial"]), whole_house_backup=rng.random() < 0.6,
        work_mode=rng.choice(["SBU", "SUB"]), use_case=rng.choice(["minimize_bill", "maximize_backup", "ups_mode"]),
        grid_status=rng.choice(["reliable", "frequent_outages"]),
    )
    if rng.random() < 0.5:
        kw["bill_kwh_month"] = round(rng.uniform(30.0, 2500.0), 1)
    else:
        kw["appliances"] = [
            {"name": f"a{i}", "wattage": rng.choice([10, 60, 100, 250, 500, 1000, 1500, 2000]),
             "qty": rng.randint(1, 4), "hours_day": rng.choice([0, 1, 3, 6, 8, 12, 24]),
             "surge_factor": rng.choice([1.0, 1.0, 2.0, 3.0, 5.0]), "is_backup": rng.random() < 0.5}
            for i in range(rng.randint(1, 6))
        ]
    if kw["export_wanted"] and rng.random() < 0.5:
        kw["export_approved"], kw["approved_kw"] = True, rng.choice([3.0, 5.0, 10.0])
    if rng.random() < 0.2:
        kw["a_roof_m2"] = rng.choice([20.0, 50.0, 100.0, 300.0])
    return kw


# Small synthetic fixtures with exact arithmetic (T_min = 25 C, so cold Voc == STC Voc).
MOD = dict(model="T1000", p_mp=1000.0, v_oc=50.0, v_mp=40.0, i_sc=16.0, i_mp=15.0, beta_voc=-0.25,
           beta_vmp=-0.30, area_m2=2.0, max_system_v=1500.0, max_fuse_a=30.0)
CITY25 = dict(name="Flat25", Y_annual=4.0, Y_winter=3.0, T_min=25.0, T_amb_max=40.0)
INV = dict(model="X10", topology="hybrid", p_rated_kw=10.0, p_surge_w=20000.0, phase="three_phase", v_sys=48.0,
           mppt_count=1, p_pv_max=20000.0, v_dc_max=500.0, v_mppt_min=120.0, v_mppt_max=480.0, v_start=150.0,
           i_sc_max=20.0, i_mppt_max=20.0, max_chg_curr_a=100.0, eta_inv=1.0)


# =============================================================================
# (1) INVARIANTS + (4) SEEDED SWEEP + (5) DETERMINISM
# =============================================================================

class TestSeededSweep(unittest.TestCase):
    SEED = 20261219
    N = 2000

    def test_sweep_no_crash_no_invariant_violation(self):
        rng = random.Random(self.SEED)
        bad, statuses = [], collections.Counter()
        for i in range(self.N):
            kw = _random_kwargs(rng)
            try:
                res = run_design_pipeline(**kw)
            except Exception as exc:  # the pipeline promises a dict, never an exception
                bad.append((i, f"raised {exc!r}"))
                continue
            statuses[res["status"]] += 1
            for msg in invariant_violations(res, kw):
                bad.append((i, msg))
        self.assertEqual(bad[:10], [], f"{len(bad)} violations")
        # The sweep must exercise every status, otherwise it proves nothing.
        self.assertTrue(all(statuses[s] >= 100 for s in ALLOWED_STATUS), statuses)

    def test_sweep_is_deterministic(self):
        def run():
            rng = random.Random(self.SEED + 1)
            return json.dumps([run_design_pipeline(**_random_kwargs(rng)) for _ in range(150)],
                              sort_keys=True, default=str)
        self.assertEqual(run(), run())

    def test_pipeline_does_not_mutate_catalogs(self):
        before = copy.deepcopy((CITIES, PANEL_580W, INVERTER_CATALOG, BATTERY_LFP_51V, BATTERY_TUBULAR_12V,
                                AMPACITY_TABLE, PRICES_PKR, DEFAULT_LENGTHS_M))
        rng = random.Random(self.SEED + 2)
        for _ in range(200):
            run_design_pipeline(**_random_kwargs(rng))
        after = (CITIES, PANEL_580W, INVERTER_CATALOG, BATTERY_LFP_51V, BATTERY_TUBULAR_12V,
                 AMPACITY_TABLE, PRICES_PKR, DEFAULT_LENGTHS_M)
        self.assertEqual(before, after)


# =============================================================================
# (2) METAMORPHIC / MONOTONIC PROPERTIES
# =============================================================================

class TestMonotonic(unittest.TestCase):

    def test_on_grid_inverter_rating_grows_with_load_at_fixed_sanction(self):
        # A larger bill never picks a smaller inverter that only takes the array at a very high DC/AC ratio.
        prev_kw = 0.0
        for m in range(1000, 3501, 250):
            k = _kwargs("Quetta", "on_grid", "three_phase", "LFP", bill_kwh_month=float(m))
            k["export_wanted"], k["sanctioned_load_kw"] = True, 20.0
            res = run_design_pipeline(**k)
            if res["status"] != "ok":
                continue
            inv = res["design"]["inverter"]
            dc_ac = res["design"]["strings"]["P_pv_real_final"] / float(inv["p_rated_kw"])
            self.assertGreaterEqual(float(inv["p_rated_kw"]), prev_kw, (m, inv.get("model")))
            self.assertLessEqual(dc_ac, 1.5 + 1e-9, (m, inv.get("model"), dc_ac))
            prev_kw = float(inv["p_rated_kw"])

    def test_more_load_never_smaller_array_or_battery(self):
        checked = 0
        for city, mode, phase, chem in itertools.product(("Quetta", "Lahore", "Karachi"), MODES, PHASES, ("LFP", "TUB")):
            prev = None
            for m in range(50, 2001, 50):
                res = run_design_pipeline(**_kwargs(city, mode, phase, chem, bill_kwh_month=float(m)))
                if res["status"] != "ok":
                    prev = None
                    continue
                d = res["design"]
                # Panel count the energy target needs (N_mod_target), not the strung count: a uniform string layout
                # may round a smaller load up further (Lahore 1-phase hybrid LFP: 950 units need 9 panels, strung
                # 5S x 2 = 10 on a 5 kW unit; 1000 units need 9, strung 9S x 1 = 9 on a 6 kW unit). How far the strung
                # count may sit from the target is covered by the string-rounding test in TestPVSizing.
                cur = (m, d["pv"]["E_target"], d["pv"]["N_mod_target"],
                       d["battery"]["E_batt_real"] if d["battery"] else 0.0)
                if prev is not None:
                    checked += 1
                    self.assertGreaterEqual(cur[1], prev[1], (city, mode, phase, chem, prev, cur))
                    self.assertGreaterEqual(cur[2], prev[2], (city, mode, phase, chem, prev, cur))
                    self.assertGreaterEqual(cur[3], prev[3], (city, mode, phase, chem, prev, cur))
                prev = cur
        self.assertGreater(checked, 300)

    def test_more_backup_hours_never_smaller_battery(self):
        checked = 0
        for city, mode, chem in itertools.product(("Quetta", "Karachi"), ("hybrid", "off_grid"), ("LFP", "TUB")):
            for m in (150.0, 400.0):
                prev = None
                for h in (0.5, 1.0, 2.0, 4.0, 6.0, 8.0, 12.0, 16.0, 24.0):
                    res = run_design_pipeline(**_kwargs(city, mode, "three_phase", chem, bill_kwh_month=m, h_bk=h))
                    if res["status"] != "ok":
                        prev = None
                        continue
                    cur = res["design"]["battery"]["E_batt_real"]
                    if prev is not None:
                        checked += 1
                        self.assertGreaterEqual(cur, prev, (city, mode, chem, m, h))
                    prev = cur
        self.assertGreater(checked, 40)

    def test_colder_site_never_allows_more_panels_per_string(self):
        for inv in INVERTER_CATALOG:
            prev_max = None
            for t_min in range(10, -31, -1):
                s, _ = size_strings({"N_mod": 12}, PANEL_580W, dict(inv), dict(CITIES["Lahore"], T_min=float(t_min)))
                if prev_max is not None:
                    self.assertLessEqual(s["N_s_max"], prev_max, (inv["model"], t_min))
                self.assertLessEqual(s["N_s_max"] * s["V_oc_max_str"] / s["N_s"], min(inv["v_dc_max"], 1500.0) + 1e-6)
                prev_max = s["N_s_max"]
        # Real catalog anchor values: Quetta (-15 C) allows one panel fewer than Karachi (+5 C) on 500 V inverters.
        quetta, _ = size_strings({"N_mod": 12}, PANEL_580W, dict(INVERTER_CATALOG[1]), CITIES["Quetta"])
        karachi, _ = size_strings({"N_mod": 12}, PANEL_580W, dict(INVERTER_CATALOG[1]), CITIES["Karachi"])
        self.assertEqual((quetta["N_s_max"], karachi["N_s_max"]), (8, 9))

    def test_higher_import_tariff_never_longer_payback(self):
        checked = 0
        for city, mode, chem in itertools.product(("Quetta", "Lahore"), MODES, ("LFP", "TUB")):
            prev = None
            for t in range(20, 121, 10):
                res = run_design_pipeline(**_kwargs(city, mode, "three_phase", chem, bill_kwh_month=500.0, t_imp=float(t)))
                if res["status"] != "ok":
                    continue
                f = res["design"]["financials"]
                if prev is not None:
                    checked += 1
                    self.assertGreaterEqual(f["S_1"], prev["S_1"])
                    self.assertGreaterEqual(f["NPV_25"], prev["NPV_25"])
                    if prev["PB_flat"] is not None:
                        self.assertIsNotNone(f["PB_flat"])
                        self.assertLessEqual(f["PB_flat"], prev["PB_flat"])
                    if prev["PB_escalated"] is not None:
                        self.assertIsNotNone(f["PB_escalated"])
                        self.assertLessEqual(f["PB_escalated"], prev["PB_escalated"])
                prev = f
        self.assertGreater(checked, 40)

    def _lahore_design(self):
        res = run_design_pipeline(**_kwargs("Lahore", "hybrid", "three_phase", "LFP", bill_kwh_month=1050.0,
                                            export_wanted=True, sanctioned_load_kw=12.0,
                                            export_approved=True, approved_kw=10.0))
        self.assertEqual(res["status"], "ok")
        return res["design"]

    def _fin(self, d, battery, export_mode, profile="home"):
        return calc_cost_and_payback(d["strings"], d["inverter"], battery, d["bos"], PRICES_PKR, 55.0, 8.13,
                                     profile=profile, export_mode=export_mode,
                                     e_yr_1=d["pv"]["E_yr_1"], e_day=d["load"]["E_day"])[0]

    def test_zero_export_never_saves_more_than_net_billing_on_same_array(self):
        d = self._lahore_design()
        for profile, bat in itertools.product(("home", "commercial"), (None, d["battery"])):
            nb = self._fin(d, bat, "net_billing", profile)
            ze = self._fin(d, bat, "zero_export", profile)
            self.assertLessEqual(ze["S_1"], nb["S_1"], (profile, bat is None))
            # Energy-side value only (add each option's own CAPEX back): zero export can never earn more.
            self.assertLessEqual(ze["NPV_25"] + (ze["C_cap_low"] + ze["C_cap_high"]) / 2,
                                 nb["NPV_25"] + (nb["C_cap_low"] + nb["C_cap_high"]) / 2 + 1.0)
            self.assertEqual(ze["self_consumption_share"], nb["self_consumption_share"])
            self.assertLess(ze["C_cap_high"], nb["C_cap_high"])  # no net-meter line

    def test_adding_a_battery_never_lowers_self_consumption(self):
        d = self._lahore_design()
        tub = dict(d["battery"], chemistry="LEAD_ACID")
        for profile, mode in itertools.product(("home", "commercial"), ("net_billing", "zero_export")):
            none = self._fin(d, None, mode, profile)["self_consumption_share"]
            for bat in (d["battery"], tub):
                self.assertGreaterEqual(self._fin(d, bat, mode, profile)["self_consumption_share"], none,
                                        (profile, mode, bat["chemistry"]))
        # Concrete anchor (energy balance, GoodWe GW8K-ET-L-G10, 15 x 580 W = 8.70 kWp, eta_inv 0.971):
        # G = 13424.4 / 365 = 36.779 kWh/day, daytime load 0.4 x 35 = 14 kWh -> 14 / 36.779 = 0.3807;
        # one LFP cycle 10.24 x 0.8 x 0.97 x 0.971 = 7.716 kWh -> 21.716 / 36.779 = 0.5904.
        self.assertEqual(d["inverter"]["selected_model"], "GoodWe GW8K-ET-L-G10")
        self.assertEqual(self._fin(d, None, "net_billing")["self_consumption_share"], 0.3807)
        self.assertEqual(self._fin(d, d["battery"], "net_billing")["self_consumption_share"], 0.5904)


# =============================================================================
# (3) BOUNDARY TESTS AT CHECK LIMITS (exactly at, just over)
# =============================================================================

class TestBoundaries(unittest.TestCase):

    def test_c1_1_appliance_limits(self):
        def ok(**a):
            app = dict(name="x", wattage=100.0, qty=1, hours_day=5.0, surge_factor=1.0)
            app.update(a)
            return _check(calc_load([app], None, None)[1], "C1.1")["passed"]
        self.assertTrue(ok(hours_day=24.0))
        self.assertFalse(ok(hours_day=24.01))
        # A 0 h entry is valid on its own, but a list whose only entry is 0 h gives E_day = 0 -> invalid.
        self.assertTrue(_check(calc_load([dict(name="x", wattage=100.0, qty=1, hours_day=0.0),
                                          dict(name="y", wattage=100.0, qty=1, hours_day=1.0)], None, None)[1],
                               "C1.1")["passed"])
        self.assertFalse(_check(calc_load([dict(name="x", wattage=100.0, qty=1, hours_day=0.0)], None, None)[1], "C1.1")["passed"])
        self.assertTrue(ok(qty=1))
        self.assertFalse(ok(qty=0.99))
        self.assertFalse(ok(wattage=0.0))
        self.assertTrue(ok(surge_factor=1.0))
        self.assertFalse(ok(surge_factor=0.99))
        self.assertFalse(ok(wattage=float("nan")))

    def test_c1_3_list_vs_bill_25_percent(self):
        bill = 300.0  # 10.0 kWh/day
        at = calc_load([dict(name="x", wattage=1250.0, qty=1, hours_day=10.0)], bill, None)[1]
        over = calc_load([dict(name="x", wattage=1251.0, qty=1, hours_day=10.0)], bill, None)[1]
        self.assertEqual(_check(at, "C1.3")["value"], 25.0)
        self.assertTrue(_check(at, "C1.3")["passed"])
        self.assertFalse(_check(over, "C1.3")["passed"])

    def test_c1_6_backup_hours_per_mode(self):
        def ok(h, mode):
            return _check(calc_load(None, 300.0, None, h_bk=h, system_mode=mode)[1], "C1.6")["passed"]
        self.assertTrue(ok(24.0, "hybrid"))
        self.assertFalse(ok(24.01, "hybrid"))
        self.assertFalse(ok(0.0, "hybrid"))
        self.assertTrue(ok(0.0, "on_grid"))
        self.assertFalse(ok(-0.01, "on_grid"))
        self.assertTrue(ok(72.0, "off_grid"))
        self.assertFalse(ok(72.01, "off_grid"))

    def test_c2_3_generation_ratio_window(self):
        def c23(e_day, f_off):
            return _check(size_pv_array({"E_day": e_day, "E_bk": 0.0}, CITY25, MOD, "on_grid", f_off=f_off,
                                        k_soil=1.0)[1], "C2.3")
        self.assertTrue(c23(5.0, 0.8)["passed"])       # 1 module * 4 kWh / 5 kWh = 0.80 exactly
        self.assertFalse(c23(5.01, 0.8)["passed"])     # 0.798
        self.assertTrue(c23(4.0 / 1.29, 1.0)["passed"])

    def test_c3_1_c3_9_cold_voc_limits(self):
        def run(ns):
            return size_strings({"N_mod": ns}, MOD, INV, CITY25, forced_n_s=ns, forced_n_strings=1)[1]
        c9 = run(9)   # 450 V: inside 97 % (485 V)
        c10 = run(10)  # 500 V: exactly the 500 V limit
        c11 = run(11)  # 550 V
        self.assertTrue(_check(c9, "C3.1")["passed"] and _check(c9, "C3.9")["passed"])
        self.assertTrue(_check(c10, "C3.1")["passed"])
        self.assertFalse(_check(c10, "C3.9")["passed"])
        self.assertEqual(_check(c10, "C3.9")["severity"], "soft")
        self.assertFalse(_check(c11, "C3.1")["passed"])
        self.assertEqual(_check(c11, "C3.1")["severity"], "hard")

    def test_c3_4_mppt_isc_and_c3_7_dc_ac(self):
        inv = dict(INV, v_dc_max=1000.0, v_mppt_max=900.0)
        at = size_strings({"N_mod": 13}, MOD, inv, CITY25, forced_n_s=13, forced_n_strings=1)[1]
        over = size_strings({"N_mod": 14}, MOD, inv, CITY25, forced_n_s=14, forced_n_strings=1)[1]
        low = size_strings({"N_mod": 9}, MOD, inv, CITY25, forced_n_s=9, forced_n_strings=1)[1]
        self.assertEqual(_check(at, "C3.4")["value"], 20.0)   # 1.25 * 16 A == 20 A limit
        self.assertTrue(_check(at, "C3.4")["passed"])
        self.assertTrue(_check(at, "C3.7")["passed"])          # 13/10 = 1.30
        self.assertFalse(_check(over, "C3.7")["passed"])       # 1.40
        self.assertTrue(_check(low, "C3.7")["passed"])         # 0.90
        hot = size_strings({"N_mod": 10}, dict(MOD, i_sc=16.01), inv, CITY25, forced_n_s=10, forced_n_strings=1)[1]
        self.assertFalse(_check(hot, "C3.4")["passed"])

    def test_c4_7_single_phase_5kw(self):
        load = {"P_peak": 1000.0, "P_surge": 1500.0, "P_bk": 400.0, "P_surge_bk": 600.0}
        pv = {"P_pv_real": 3.0}
        def ok(kw, phase="single_phase"):
            inv = dict(INV, p_rated_kw=kw, phase=phase)
            return _check(select_inverter(load, pv, [inv], "frequent_outages", True, False, phase)[1], "C4.7")["passed"]
        self.assertTrue(ok(5.0))
        self.assertFalse(ok(5.01))
        self.assertTrue(ok(5.01, "three_phase"))

    def _bat(self, p_served, spec, v_sys):
        inv = dict(INV, v_sys=v_sys, P_peak_served=p_served)
        load = {"E_day": 10.0, "E_bk": 1.0, "P_peak": p_served, "P_bk": p_served}
        return size_battery(load, inv, spec, CITY25, forced_n_par=1)

    def test_c5_1_c5_2_discharge_limits(self):
        lfp = dict(BATTERY_LFP_51V)  # 51.2 V, 100 Ah, 0.5 C, BMS 50 A; V_min = 48.0 V, eta_inv = 1.0
        r, c = self._bat(2400.0, lfp, 48.0)
        self.assertEqual(r["I_dis"], 50.0)
        self.assertTrue(_check(c, "C5.1")["passed"] and _check(c, "C5.2")["passed"])
        r, c = self._bat(2448.0, lfp, 48.0)
        self.assertEqual(r["I_dis"], 51.0)
        self.assertFalse(_check(c, "C5.1")["passed"])
        self.assertFalse(_check(c, "C5.2")["passed"])
        tub = dict(BATTERY_TUBULAR_12V, c_ah=100.0, max_c_dis=0.10)  # 12 V bank, V_min = programmed 11.5 V cutoff
        self.assertTrue(_check(self._bat(115.0, tub, 12.0)[1], "C5.1")["passed"])   # 10 A = 0.10 C
        self.assertFalse(_check(self._bat(115.5, tub, 12.0)[1], "C5.1")["passed"])

    def test_c5_3_parallel_lead_acid_and_c5_7_cold_lfp(self):
        inv = dict(INV, v_sys=12.0, P_peak_served=100.0)
        load = {"E_day": 10.0, "E_bk": 1.0, "P_peak": 100.0, "P_bk": 100.0}
        self.assertTrue(_check(size_battery(load, inv, BATTERY_TUBULAR_12V, CITY25, forced_n_par=3)[1], "C5.3")["passed"])
        self.assertFalse(_check(size_battery(load, inv, BATTERY_TUBULAR_12V, CITY25, forced_n_par=4)[1], "C5.3")["passed"])
        inv48 = dict(INV, P_peak_served=100.0)
        at5 = size_battery(load, inv48, BATTERY_LFP_51V, dict(CITY25, T_min=5.0))[1]
        above = size_battery(load, inv48, BATTERY_LFP_51V, dict(CITY25, T_min=5.01))[1]
        self.assertFalse(_check(at5, "C5.7")["passed"])
        self.assertTrue(_check(above, "C5.7")["passed"])

    def _bos(self, l_pv=20.0, v_oc_max=450.0):
        strings = {"N_p_per_mppt": 1, "k_bif": 1.0, "V_mp_stc_str": 400.0, "V_mp_hot_str": 350.0, "V_oc_max_str": v_oc_max}
        lengths = {"pv_to_inv": l_pv, "inv_to_main": 10.0}
        return size_cables_and_protection(strings, MOD, dict(INV, topology="on_grid"), None, lengths, AMPACITY_TABLE,
                                          forced_pv_cable_mm2=4.0)

    def test_c6_2_pv_voltage_drop_2_percent(self):
        # The limit applies at the hot string Vmp (350 V, the worst case):
        # dV = 2 * L * 15 A * 0.0225 / 4 mm2 ; 2 % of 350 V = 7 V -> L = 7 * 4 / (2 * 15 * 0.0225) = 41.481 m
        l_at = 7.0 * 4.0 / (2.0 * 15.0 * 0.0225)
        self.assertTrue(_check(self._bos(l_pv=l_at * (1 - 1e-9))[1], "C6.2")["passed"])
        self.assertFalse(_check(self._bos(l_pv=l_at * (1 + 1e-6))[1], "C6.2")["passed"])

    def test_c6_3_dc_rating_tiers(self):
        # standard PV DC classes 600 / 1000 / 1500 V with the SPD's U_cpv >= 1.1 x cold Voc
        for v_oc, rating, passed in ((545.45, 600, True), (545.46, 1000, True), (909.09, 1000, True),
                                     (909.1, 1500, True), (1363.63, 1500, True), (1363.64, 1500, False),
                                     (1500.0, 1500, False)):
            r, c = self._bos(v_oc_max=v_oc)
            self.assertEqual(r["protection"]["pv_isolator"]["voltage_v"], rating, v_oc)
            self.assertEqual(_check(c, "C6.3")["passed"], passed, v_oc)

    def test_c7_2_tariff_bounds(self):
        d = TestMonotonic()._lahore_design()
        def ok(t_imp, t_exp):
            return _check(calc_cost_and_payback(d["strings"], d["inverter"], d["battery"], d["bos"], PRICES_PKR,
                                                t_imp, t_exp, e_yr_1=d["pv"]["E_yr_1"], e_day=d["load"]["E_day"])[1],
                          "C7.2")["passed"]
        self.assertTrue(ok(55.0, 55.0))
        self.assertFalse(ok(55.0, 55.01))
        self.assertFalse(ok(0.0, 0.0))
        self.assertTrue(ok(55.0, 0.0))

    def test_c8_settings_pass_for_every_chemistry_and_bus(self):
        cases = [("LFP", 51.2, 48.0), ("LFP", 25.6, 24.0), ("LFP", 12.8, 12.0),
                 ("LEAD_ACID", 12.0, 48.0), ("LEAD_ACID", 12.0, 24.0), ("TUBULAR", 12.0, 12.0),
                 ("AGM", 12.0, 48.0), ("GEL", 12.0, 24.0)]
        for chem, v_nom, v_sys in cases:
            spec = dict(BATTERY_LFP_51V if chem == "LFP" else BATTERY_TUBULAR_12V, chemistry=chem, v_nom=v_nom)
            inv = dict(INV, v_sys=v_sys, P_peak_served=500.0, phase="single_phase", settings_profile="voltronic_prog")
            bat, _ = size_battery({"E_day": 10.0, "E_bk": 2.0, "P_peak": 500.0, "P_bk": 500.0}, inv, spec, CITY25)
            for mode in ("hybrid", "off_grid"):
                st, c = build_inverter_settings(inv, bat, "minimize_bill", export_approved=False, system_mode=mode)
                failed = [x["id"] for x in c if not x["passed"]]
                self.assertEqual(failed, [], (chem, v_sys, mode))
                self.assertEqual(st["voltronic_program_map"]["Prog 30 (Battery Equalization)"] == "Enabled",
                                 chem in ("LEAD_ACID", "TUBULAR"), (chem, v_sys))
            self.assertEqual(st["export_power_limit_w"], 0)


# =============================================================================
# DESIGN RULES ON THE REAL CATALOGS, BY STAGE
# =============================================================================

OFFGRID_APPS = [
    {"name": "LED", "wattage": 10, "qty": 10, "hours_day": 6},
    {"name": "Fan", "wattage": 80, "qty": 4, "hours_day": 12},
    {"name": "Fridge", "wattage": 150, "qty": 1, "hours_day": 24, "surge_factor": 3.0},
    {"name": "TV", "wattage": 100, "qty": 1, "hours_day": 5},
]
UNFLAGGED_APPS = [  # no is_backup flags: the chat's default when the customer does not say
    {"name": "fan", "qty": 4, "wattage": 80, "hours_day": 12, "surge_factor": 1.0},
    {"name": "lights", "qty": 10, "wattage": 15, "hours_day": 6, "surge_factor": 1.0},
    {"name": "fridge", "qty": 1, "wattage": 200, "hours_day": 24, "surge_factor": 3.0},
    {"name": "tv", "qty": 1, "wattage": 120, "hours_day": 6, "surge_factor": 1.0},
]
LOAD_Q = {"E_day": 25.0, "P_peak": 3125.0, "P_surge": 4687.5, "P_bk": 1250.0, "E_bk": 3.5, "P_surge_bk": 1875.0}
# PVGIS v5_3, optimal tilt, 14 % loss (kWh/kWp/day): worst month, annual mean, (tilt, latitude).
PVGIS_MIN_MONTH = {"Quetta": 4.61, "Lahore": 3.57, "Islamabad": 3.71, "Karachi": 3.38, "Multan": 3.93, "Peshawar": 3.82,
                   "Hyderabad": 3.67, "Faisalabad": 3.79}
PVGIS_ANNUAL = {"Quetta": 5.16, "Lahore": 4.41, "Islamabad": 4.38, "Karachi": 4.71, "Multan": 4.62, "Peshawar": 4.34,
                "Hyderabad": 4.74, "Faisalabad": 4.50}
PVGIS_TILT_LAT = {"Quetta": (31, 30.18), "Lahore": (34, 31.55), "Islamabad": (35, 33.68),
                  "Karachi": (29, 24.86), "Multan": (32, 30.2), "Peshawar": (35, 34.01),
                  "Hyderabad": (29, 25.38), "Faisalabad": (33, 31.42)}


def _run1(city, mode, chem, bill, phase="single_phase", profile="home", h_bk=8.0, export=False, catalog=None, **kw):
    topo = {"on_grid": ("on_grid",), "hybrid": ("hybrid",), "off_grid": ("hybrid", "off_grid")}[mode]
    cat = [i for i in (catalog or INVERTER_CATALOG) if i["phase"] == phase and i["topology"] in topo]
    bat = None if mode == "on_grid" else (BATTERY_LFP_51V if chem == "LFP" else BATTERY_TUBULAR_12V)
    args = dict(city=CITIES[city], module=PANEL_580W, inverter_catalog=cat, battery_spec=bat,
                ampacity_table=AMPACITY_TABLE, prices=PRICES_TUBULAR if chem == "TUB" else PRICES_PKR,
                t_imp=55.0, t_exp=8.13, lengths_m=DEFAULT_LENGTHS_M, bill_kwh_month=float(bill), h_bk=h_bk,
                system_mode=mode, connection_phase=phase, profile=profile, export_wanted=export and mode != "off_grid",
                sanctioned_load_kw=10.0, backup_needed=mode != "on_grid",
                grid_status="reliable" if mode == "on_grid" else "frequent_outages")
    args.update(kw)
    return run_design_pipeline(**args)


def _pmap(pmap, prog):
    key = next(k for k in pmap if k.startswith(f"Prog {prog:02d} "))
    return key, pmap[key]


def _num(s, unit):
    import re
    return float(re.match(r"([\d.]+)\s*" + unit, s).group(1))


class DesignRuleCase(unittest.TestCase):
    """Shared fixtures and helpers for the design-rule test classes below."""

    STR = {"N_mod_final": 10, "P_pv_real_final": 5.8}

    LFP = {"N_units": 2, "chemistry": "LFP", "E_batt_real": 10.24, "dod": 0.8, "eta_dis": 0.97}

    APPS = [{"name": "ac", "wattage": 1200, "qty": 4, "hours_day": 2},
            {"name": "fans", "wattage": 80, "qty": 6, "hours_day": 6},
            {"name": "lights", "wattage": 20, "qty": 10, "hours_day": 4}]

    def _card(self, spec, use_case, city="Quetta", inv_idx=5, **kw):
        inv = dict(INVERTER_CATALOG[inv_idx], P_peak_served=3125.0 if inv_idx == 5 else 1500.0)
        bat, _ = size_battery(LOAD_Q, inv, spec, CITIES[city])
        st, checks = build_inverter_settings(inv, bat, use_case, **kw) if kw else build_inverter_settings(inv, bat, use_case, False)
        return inv, bat, st, checks

    def _fin(self, e_yr, mode, bat, e_day=24.0, profile="home", prices=PRICES_PKR, **kw):
        return calc_cost_and_payback(self.STR, INVERTER_CATALOG[2], bat, {}, prices, t_imp=kw.pop("t_imp", 55.0),
                                     t_exp=kw.pop("t_exp", 8.13), profile=profile, export_mode=mode,
                                     e_yr_1=e_yr, e_day=e_day, **kw)

    def _strings(self, n_p, k_bif=1.0):
        return {"N_p_per_mppt": n_p, "k_bif": k_bif, "V_mp_stc_str": 400.0, "V_mp_hot_str": 350.0, "V_oc_max_str": 450.0}

    def _ok_result(self, **fin_over):
        from app import PRESET_NAMES, run_preset
        res = run_preset(PRESET_NAMES[1])
        res["design"]["financials"].update(fin_over)
        return res


class TestLoadModel(DesignRuleCase):
    """Stage 1 load model on the real catalogs."""

    def test_bill_only_backup_energy_never_exceeds_daily_energy(self):
        # 90 kWh/month off-grid -> E_day 3.0 kWh but E_bk = 1500 W * 4 h * 0.7 = 4.2 kWh without the cap.
        for bill, h, mode in ((90.0, 4.0, "off_grid"), (150.0, 12.0, "hybrid"), (300.0, 24.0, "off_grid")):
            load, _ = calc_load(None, bill, None, h_bk=h, system_mode=mode)
            self.assertLessEqual(load["E_bk"], load["E_day"], (bill, h, mode, load))

    def test_off_grid_bill_backup_hours_beyond_24h_match_appliance_mode(self):
        # Appliance mode caps backup at each load's own hours (min(hours_day, h_bk)), so 24 h and 72 h give the
        # same battery; bill mode scales E_bk linearly (25.2 -> 75.6 kWh for a 10 kWh/day house) on top of n_aut=2.
        e = [run_design_pipeline(**_kwargs("Karachi", "off_grid", "three_phase", "LFP", bill_kwh_month=300.0, h_bk=h))
             ["design"]["load"]["E_bk"] for h in (24.0, 72.0)]
        self.assertEqual(e[0], e[1])

    def test_offgrid_every_appliance_is_a_battery_load(self):
        unflagged = [dict(a, is_backup=False) for a in OFFGRID_APPS]
        flagged = [dict(a, is_backup=True) for a in OFFGRID_APPS]
        r0, _ = calc_load(unflagged, None, None, h_bk=12.0, system_mode="off_grid")
        r1, _ = calc_load(flagged, None, None, h_bk=12.0, system_mode="off_grid")
        self.assertEqual(r0["E_day"], 8.54)
        self.assertEqual(r0["E_bk"], 6.74)   # 0.6 + 3.84 + 1.8 + 0.5 kWh
        self.assertEqual(r0["P_bk"], 469.0)   # whole list: 0.7 diversity x 670 W, same as P_peak
        self.assertEqual((r0["P_bk"], r0["P_surge_bk"]), (r0["P_peak"], r0["P_surge"]))
        self.assertEqual(r0, r1)
        load, _ = calc_load(UNFLAGGED_APPS, None, None, h_bk=12.0, system_mode="off_grid")
        self.assertAlmostEqual(load["E_bk"], 7.86, places=2)  # 3840 + 900 + 2400 + 720 Wh

    def test_hybrid_list_without_flags_is_whole_house_backup(self):
        load, _ = calc_load(UNFLAGGED_APPS, None, None, h_bk=6.0, system_mode="hybrid")
        self.assertAlmostEqual(load["E_bk"], 4.74, places=2)  # 1920 + 900 + 1200 + 720 Wh
        self.assertEqual(load["P_bk"], 553.0)  # whole list on backup: same diversity as P_peak, 0.7 x 790 W
        one = [dict(a, is_backup=(a["name"] == "fridge")) for a in UNFLAGGED_APPS]
        load1, _ = calc_load(one, None, None, h_bk=6.0, system_mode="hybrid")
        self.assertEqual((load1["P_bk"], load1["E_bk"]), (200.0, 1.2))  # a flagged list keeps its own subset

    def test_offgrid_pipeline_battery_is_not_one_token_module(self):
        res = run_design_pipeline(
            city=CITIES["Lahore"], module=PANEL_580W, inverter_catalog=INVERTER_CATALOG,
            battery_spec=BATTERY_LFP_51V, ampacity_table=AMPACITY_TABLE, prices=PRICES_PKR,
            lengths_m=DEFAULT_LENGTHS_M, t_imp=55.0, t_exp=8.13, appliances=UNFLAGGED_APPS,
            system_mode="off_grid", grid_status="off_grid", connection_phase="single_phase", h_bk=12.0)
        bat = res["design"]["battery"]
        self.assertGreaterEqual(bat["N_par"], 6)
        self.assertGreaterEqual(bat["E_batt"], 26.0)
        self.assertEqual(bat["N_aut"], 2)
        self.assertEqual(bat["autonomy_label"], "2 nights of backup load")
        self.assertIn("2 nights of backup load", _check(res["checks"], "C5.6")["message"])

    def test_backup_energy_never_exceeds_daily_energy(self):
        for mode, hours in (("hybrid", (4.0, 8.0, 24.0)), ("off_grid", (4.0, 8.0, 12.0, 24.0, 72.0))):
            for bill in (100.0, 150.0, 300.0, 600.0, 750.0):
                for h in hours:
                    r, _ = calc_load(None, bill, None, h_bk=h, system_mode=mode)
                    self.assertLessEqual(r["E_bk"], r["E_day"] + 1e-9, (mode, bill, h, r))
        # Concrete caps: off-grid 600 kWh/month at 24 h = the whole 20 kWh day; hybrid = 0.4 x 20 = 8 kWh.
        self.assertEqual(calc_load(None, 600.0, None, h_bk=24.0, system_mode="off_grid")[0]["E_bk"], 20.0)
        self.assertEqual(calc_load(None, 600.0, None, h_bk=24.0, system_mode="hybrid")[0]["E_bk"], 8.0)

    def test_bill_only_offgrid_battery_monotonic_and_bounded_in_h_bk(self):
        prev = 0.0
        for h in (4.0, 8.0, 12.0, 24.0, 48.0):
            load, _ = calc_load(None, 600.0, None, h_bk=h, system_mode="off_grid")
            self.assertGreaterEqual(load["E_bk"], prev)
            prev = load["E_bk"]
        self.assertEqual(prev, 20.0)

    def test_appliance_scaling_is_linear(self):
        base = [dict(a, is_backup=True) for a in OFFGRID_APPS]
        dbl = [dict(a, qty=a["qty"] * 2) for a in base]
        r1, _ = calc_load(base, None, None, h_bk=6.0)
        r2, _ = calc_load(dbl, None, None, h_bk=6.0)
        for k in ("E_day", "P_peak", "E_bk", "P_bk"):
            self.assertAlmostEqual(r2[k], 2 * r1[k], places=2, msg=k)

    def test_whole_list_backup_uses_the_same_diversity_as_the_house(self):
        load, _ = calc_load(self.APPS, None, None, h_bk=3.0, system_mode="hybrid")
        # connected 5480 W x 0.7 = 3836 W; whole list on backup -> P_bk = P_peak (was 5480 W undiversified)
        self.assertEqual((load["P_peak"], load["P_bk"]), (3836.0, 3836.0))
        self.assertEqual(load["P_surge_bk"], load["P_surge"])
        part = [dict(a, is_backup=(a["name"] != "ac")) for a in self.APPS]
        load_p, _ = calc_load(part, None, None, h_bk=3.0, system_mode="hybrid")
        self.assertEqual(load_p["P_bk"], 680.0)  # explicit partial subset: 480 + 200 W, no diversity
        res = _run1("Lahore", "hybrid", "LFP", 300, h_bk=3.0, appliances=self.APPS, bill_kwh_month=None)
        self.assertEqual(res["status"], "ok")  # was hard_fail via a 3-phase fallback
        self.assertEqual(res["design"]["inverter"]["phase"], "single_phase")
        self.assertEqual(res["design"]["inverter"]["p_rated_kw"], 5.0)

    def test_flagged_backup_set_is_concurrent_and_raises_the_peak(self):
        apps = [dict(name=f"h{i}", wattage=1000.0, qty=1, hours_day=4.0, is_backup=True) for i in range(9)]
        apps.append(dict(name="led", wattage=5.0, qty=1, hours_day=4.0, is_backup=False))
        load, _ = calc_load(apps, None, None, h_bk=4.0, system_mode="hybrid")
        self.assertEqual(load["P_bk"], 9000.0)     # a flagged backup set is concurrent (k_c = 1): 9 x 1000 W
        self.assertEqual(load["P_peak"], 9000.0)   # the house peak is raised to the backup set (0.7 x 9005 is less)
        self.assertLessEqual(load["P_surge_bk"], load["P_surge"])


class TestPVSizing(DesignRuleCase):
    """Stage 2 array sizing and its checks."""

    def test_displayed_c2_3_value_agrees_with_its_pass_fail(self):
        # Ratio 1.304 is shown as value 1.3 against limit "0.8-1.3" but marked failed.
        c = _check(size_pv_array({"E_day": 4.0 / 1.304, "E_bk": 0.0}, CITY25, MOD, "on_grid", f_off=1.0,
                                 k_soil=1.0)[1], "C2.3")
        self.assertEqual(c["value"], 1.3)
        self.assertTrue(c["passed"], "value shown inside the limit but the check failed")

    def test_offgrid_lahore_375_uses_6kw_not_inflated_array(self):
        """11-panel target must not become 2 x 9 = 18 panels on a 6.5 kWp-max inverter."""
        r = _run1("Lahore", "off_grid", "LFP", 375)
        self.assertEqual(r["status"], "ok")
        self.assertEqual(r["design"]["strings"]["N_mod_final"], 12)
        self.assertEqual(r["design"]["inverter"]["p_rated_kw"], 6.0)
        self.assertEqual([f["check_id"] for f in r["fixes_applied"]], ["C3.6"])

    def test_string_rounding_adds_less_than_one_panel_per_string(self):
        checked = 0
        for city in CITIES:
            for mode in ("hybrid", "off_grid"):
                for bill in range(150, 651, 50):
                    d = _run1(city, mode, "LFP", bill).get("design") or {}
                    if not d.get("strings"):
                        continue
                    target = d["pv"]["N_mod_target"]
                    if target >= d["strings"]["N_s_min"]:
                        checked += 1
                        self.assertLess(d["strings"]["N_mod_final"] - target, d["strings"]["N_strings"], (city, mode, bill))
        self.assertGreater(checked, 100)

    def test_offgrid_feasibility_monotonic_in_load(self):
        for city in CITIES:
            ok = [b for b in range(100, 801, 50) if _run1(city, "off_grid", "LFP", b)["status"] == "ok"]
            self.assertTrue(ok, city)
            self.assertEqual(ok, list(range(100, max(ok) + 1, 50)), city)

    def test_array_beyond_largest_single_phase_inverter_names_the_options(self):
        # Legacy catalog: its largest single-phase unit (6 kW, 7.80 kWp PV input) is smaller than this array.
        r = _run1("Quetta", "off_grid", "LFP", 700, catalog=LEGACY_INVERTER_CATALOG)
        self.assertEqual(r["status"], "hard_fail")
        fixes = [c["fix"] for c in r["checks"] if c["id"] in ("C4.3", "C3.6") and not c["passed"]]
        self.assertTrue(fixes)
        for fix in fixes:
            self.assertIn("7.80 kWp", fix)  # the 6 kW unit's PV input limit
            self.assertIn("3-phase supply", fix)
            self.assertIn("parallel", fix)

    def test_roof_area_factor_covers_row_spacing_at_yield_tilt(self):
        for city, (tilt, lat) in PVGIS_TILT_LAT.items():
            pv, _ = size_pv_array({"E_day": 20.0, "E_bk": 0.0}, CITIES[city], PANEL_580W, "on_grid")
            per_panel = pv["A_need"] / (pv["N_mod"] * PANEL_580W["area_m2"])
            b, el = math.radians(tilt), math.radians(90.0 - lat - 23.44)
            self.assertAlmostEqual(per_panel, math.cos(b) + math.sin(b) / math.tan(el), delta=0.01, msg=city)
        # A city without k_area keeps the 1.20 default.
        pv, _ = size_pv_array({"E_day": 20.0, "E_bk": 0.0}, CITY25, MOD, "on_grid")
        self.assertAlmostEqual(pv["A_need"], 1.20 * pv["N_mod"] * MOD["area_m2"], places=6)

    def test_offgrid_design_not_flagged_as_unintended_oversize(self):
        r = _run1("Quetta", "off_grid", "LFP", 300)
        self.assertEqual(r["status"], "ok")
        c23 = _check(r["checks"], "C2.3")
        self.assertEqual((c23["severity"], c23["passed"]), ("info", True))
        self.assertGreater(c23["value"], 1.3)
        self.assertEqual(_check(_run1("Quetta", "hybrid", "LFP", 300, export=True)["checks"], "C2.3")["severity"], "soft")
        # zero export is sized for the energy used on site: the ratio to the whole load is information only
        self.assertEqual(_check(_run1("Quetta", "hybrid", "LFP", 300)["checks"], "C2.3")["severity"], "info")


class TestCityData(DesignRuleCase):
    """City yields and temperatures against PVGIS."""

    def test_annual_yield_within_5pct_of_pvgis(self):
        for city, pg in PVGIS_ANNUAL.items():
            self.assertLessEqual(abs(CITIES[city]["Y_annual"] * 0.95 / pg - 1.0), 0.05, city)

    def test_offgrid_design_yield_not_above_pvgis_worst_month(self):
        for city, worst in PVGIS_MIN_MONTH.items():
            self.assertLessEqual(CITIES[city]["Y_winter"] * 0.95, worst + 0.005, city)
        self.assertEqual(CITIES["Karachi"]["Y_winter"], 3.56)
        self.assertEqual(CITIES["Quetta"]["T_amb_max"], 42.0)

    def test_quetta_tmax_42_keeps_same_string_window(self):
        q40, q42 = dict(CITIES["Quetta"], T_amb_max=40.0), CITIES["Quetta"]
        # 150 V MPPT minimum: 4 x 580 W reach 150.6 V hot Vmp at 40 C but fall just below 150 V at 42 C, so the hotter
        # (PVGIS) maximum needs one more panel per string on these models; every other window is unchanged.
        min_plus_one = {inv["model"] for inv in INVERTER_CATALOG if inv["v_mppt_min"] == 150.0}
        self.assertGreaterEqual(len(min_plus_one), 8)
        for inv in INVERTER_CATALOG:
            s40, _ = size_strings({"N_mod": 10}, PANEL_580W, inv, q40)
            s42, _ = size_strings({"N_mod": 10}, PANEL_580W, inv, q42)
            bump = 1 if inv["model"] in min_plus_one else 0
            self.assertEqual((s40["N_s_min"] + bump, s40["N_s_max"]), (s42["N_s_min"], s42["N_s_max"]), inv["model"])
            if bump:
                self.assertLess(4 * s42["V_mp_hot_str"] / s42["N_s"], inv["v_mppt_min"], inv["model"])


class TestStrings(DesignRuleCase):
    """Stage 4 string layout."""

    def test_string_fallback_never_above_the_cold_voc_limit(self):
        # Legacy catalog: its only 3-phase hybrid has an 800 V input, which is what forces the fallback.
        res = run_design_pipeline(**_kwargs("Quetta", "hybrid", "three_phase", "LFP", bill_kwh_month=2500.0,
                                            export_wanted=True, sanctioned_load_kw=20.0,
                                            inverter_catalog=LEGACY_INVERTER_CATALOG))
        s = res["design"]["strings"]
        self.assertEqual((s["N_s"], s["N_strings"]), (13, 2))  # was 15S x 2 = 856 V on an 800 V input
        self.assertTrue(_check(res["checks"], "C3.1")["passed"])
        self.assertFalse(_check(res["checks"], "C4.3")["passed"])  # the smaller array is flagged instead
        self.assertEqual(res["fixes_applied"], [])  # the only 3-phase hybrid: no re-selection to claim

    def test_beta_vmp_none_falls_back_to_gamma_pmp(self):
        mod = dict(PANEL_580W, beta_vmp=None, gamma_pmp=PANEL_580W.get("beta_vmp", PANEL_580W.get("gamma_pmp")))
        a, _ = size_strings({"N_mod": 10}, mod, INVERTER_CATALOG[1], CITIES["Lahore"])
        b, _ = size_strings({"N_mod": 10}, PANEL_580W, INVERTER_CATALOG[1], CITIES["Lahore"])
        self.assertEqual(a, b)
        self.assertEqual(run_design_pipeline(**_kwargs(bill_kwh_month=300.0, module=mod))["status"],
                         run_design_pipeline(**_kwargs(bill_kwh_month=300.0))["status"])

    def test_no_runaway_string_search(self):
        r = run_design_pipeline(**_kwargs(bill_kwh_month=300.0, k_bif=1e-9))
        self.assertEqual(r["status"], "needs_input")
        self.assertIn("k_bif (bifacial gain must be a number from 1.0 to 1.5)", r["missing_inputs"])
        r = run_design_pipeline(**_kwargs(bill_kwh_month=300.0, module=dict(PANEL_580W, i_sc=1e-9, i_mp=5e-10)))
        self.assertEqual(r["status"], "needs_input")
        self.assertTrue(any(m.startswith("module.i_sc") for m in r["missing_inputs"]))
        # Direct call with a tiny current: millions of possible parallel strings, but the search stops at the
        # panel count, so this returns at once with a real layout.
        out, _ = size_strings({"N_mod": 10}, dict(MOD, i_sc=1e-6, i_mp=5e-7), INV, CITY25)
        self.assertEqual(out["N_mod_final"], 10)

    def test_pinched_mppt_window_takes_the_closest_layout(self):
        inv = dict(INV, p_rated_kw=6.0, p_pv_max=12000.0, v_dc_max=500.0, v_mppt_min=295.0, v_mppt_max=450.0,
                   v_start=120.0, i_mppt_max=27.0, i_sc_max=30.0, mppt_count=2)
        out, checks = size_strings({"N_mod": 9}, PANEL_580W, inv, CITIES["Quetta"])
        # Only 8 in series meets both the hot-Vmp floor (295 V) and the 500 V cold-Voc limit: 9 panels cannot be
        # strung uniformly. Closest layout: 1 x 8S (one panel short), not 2 x 8S = 16 (seven extra).
        self.assertEqual((out["N_s_min"], out["N_s_max"]), (8, 8))
        self.assertEqual((out["N_s"], out["N_strings"], out["N_mod_final"]), (8, 1, 8))  # was 2 x 8S = 16
        self.assertTrue(all(_check(checks, cid)["passed"] for cid in ("C3.1", "C3.2", "C3.9")))
        out12, _ = size_strings({"N_mod": 12}, PANEL_580W, inv, CITIES["Quetta"])
        self.assertEqual(out12["N_mod_final"], 16)  # tie 8 vs 16 (4 off each): the larger meets the energy


class TestProtection(DesignRuleCase):
    """Stage 6 cables, fuses and breakers."""

    def test_bifacial_gain_raises_string_fuse(self):
        mod = dict(MOD, i_sc=13.0, i_mp=12.0)
        lengths = {"pv_to_inv": 10.0, "inv_to_main": 10.0}
        inv = dict(INV, topology="on_grid")
        r1, _ = size_cables_and_protection(self._strings(3), mod, inv, None, lengths, AMPACITY_TABLE)
        r2, _ = size_cables_and_protection(self._strings(3, 1.2), mod, inv, None, lengths, AMPACITY_TABLE)
        # 2 x 1.25 x 13 = 32.5 A > 30 A module fuse -> fuse; 1.5 x 13 = 19.5 -> 20 A; bifacial 1.5 x 15.6 = 23.4 -> 25 A
        self.assertEqual((r1["protection"]["pv_fuse"]["required"], r1["protection"]["pv_fuse"]["rating_a"]), (True, 20))
        self.assertEqual((r2["protection"]["pv_fuse"]["required"], r2["protection"]["pv_fuse"]["rating_a"]), (True, 25))
        # 2 strings: 1.25 x 13 = 16.25 A (no fuse) but bifacial 1.25 x 13 x 2.0 = 32.5 A needs one
        r3, _ = size_cables_and_protection(self._strings(2, 2.0), mod, inv, None, lengths, AMPACITY_TABLE)
        self.assertTrue(r3["protection"]["pv_fuse"]["required"])

    def test_pv_cable_derated_above_60c_and_lowercase_lfp_breaker(self):
        def iz(amb):
            r, _ = size_cables_and_protection(self._strings(1), MOD, dict(INV, topology="on_grid"), None,
                                              {"pv_to_inv": 10.0, "inv_to_main": 10.0}, AMPACITY_TABLE,
                                              ambient_c=amb, forced_pv_cable_mm2=4.0)
            return r["cables"]["pv"]["i_z"]
        self.assertEqual(iz(60.0), 35.2)    # 44 A x 0.8 grouping
        self.assertEqual(iz(66.0), 31.5)    # x sqrt((90 - 66) / 30) = 0.894
        inv = dict(INV, P_peak_served=2000.0)
        bat, _ = size_battery({"E_day": 10.0, "E_bk": 2.0, "P_peak": 2000.0, "P_bk": 2000.0}, inv,
                              dict(BATTERY_LFP_51V, chemistry="lfp"), CITY25)
        r, _ = size_cables_and_protection(self._strings(1), MOD, inv, bat, DEFAULT_LENGTHS_M, AMPACITY_TABLE)
        self.assertEqual(r["protection"]["bat_breaker"]["breaking_ka"], 25)

    def test_forced_cable_released_on_c6_7(self):
        res = run_design_pipeline(**_kwargs("Lahore", "hybrid", "three_phase", "LFP", bill_kwh_month=600.0,
                                            forced_pv_cable_mm2=2.5))
        self.assertEqual(res["status"], "ok")
        fix = [f for f in res["fixes_applied"] if "Released forced" in f["action"]]
        self.assertEqual(len(fix), 1)
        self.assertIn("C6.7", fix[0]["check_id"])
        self.assertGreaterEqual(res["design"]["bos"]["cables"]["pv"]["mm2"], 4.0)

    def test_fuse_rating_zero_when_not_required_and_c6_7_true_comparison(self):
        strings = {"N_p_per_mppt": 1, "k_bif": 1.0, "V_mp_stc_str": 400.0, "V_mp_hot_str": 350.0, "V_oc_max_str": 450.0}
        r, c = size_cables_and_protection(strings, MOD, dict(INV, topology="on_grid"), None,
                                          {"pv_to_inv": 10.0, "inv_to_main": 10.0}, AMPACITY_TABLE, forced_pv_cable_mm2=2.5)
        self.assertEqual(r["protection"]["pv_fuse"], {"required": False, "rating_a": 0, "voltage_v": 600})
        self.assertFalse(_check(c, "C6.7")["passed"])
        self.assertIn("(< 4.0 mm2 minimum)", _check(c, "C6.7")["message"])
        with self.assertRaises(ValueError):
            size_cables_and_protection(strings, MOD, dict(INV, phase="split_phase"), None,
                                       {"pv_to_inv": 10.0, "inv_to_main": 10.0}, AMPACITY_TABLE)

    def test_cable_ambient_follows_city_heat(self):
        kw = _kwargs("Lahore", "hybrid", "three_phase", "LFP", bill_kwh_month=1050.0)
        hot = run_design_pipeline(**kw)["design"]["bos"]["cables"]
        base = run_design_pipeline(**dict(kw, ambient_c=45.0))["design"]["bos"]["cables"]
        # Lahore T_amb_max 47 C: PVC derated by sqrt((70 - 47) / 25) = 0.959, XLPE by sqrt((90 - 47) / 45) = 0.978.
        if hot["ac"]["mm2"] == base["ac"]["mm2"]:
            self.assertAlmostEqual(hot["ac"]["i_z"] / base["ac"]["i_z"], math.sqrt(23.0 / 25.0), places=2)
        else:
            self.assertGreater(hot["ac"]["mm2"], base["ac"]["mm2"])
        self.assertAlmostEqual(hot["battery"]["i_z"] / base["battery"]["i_z"], math.sqrt(43.0 / 45.0), places=2)
        self.assertEqual(hot["pv"]["i_z"], base["pv"]["i_z"])  # PV 90 C cable: own 60 C rule
        q = _kwargs("Quetta", "hybrid", "three_phase", "LFP", bill_kwh_month=600.0)  # 42 C -> table's 45 C basis
        self.assertEqual(run_design_pipeline(**q)["design"]["bos"], run_design_pipeline(**dict(q, ambient_c=45.0))["design"]["bos"])

    def test_fuse_ratings_and_zero_vmp(self):
        strings = {"N_p_per_mppt": 3, "k_bif": 1.2, "V_mp_stc_str": 400.0, "V_mp_hot_str": 350.0, "V_oc_max_str": 450.0}
        mod700 = dict(MOD, p_mp=700.0, i_sc=18.5, i_mp=17.2, max_fuse_a=35.0)
        r, c = size_cables_and_protection(strings, mod700, dict(INV, topology="on_grid"), None,
                                          {"pv_to_inv": 10.0, "inv_to_main": 10.0}, AMPACITY_TABLE)
        self.assertEqual(r["protection"]["pv_fuse"]["rating_a"], 35)  # 1.5 x 18.5 x 1.2 = 33.3 A -> 35 A
        self.assertTrue(_check(c, "C6.4")["passed"])
        with self.assertRaises(ValueError):
            size_cables_and_protection(dict(strings, V_mp_hot_str=0.0), mod700, dict(INV, topology="on_grid"), None,
                                       {"pv_to_inv": 10.0, "inv_to_main": 10.0}, AMPACITY_TABLE)


class TestBattery(DesignRuleCase):
    """Stage 5 battery sizing."""

    def test_battery_parallel_count_covers_discharge_current_in_one_pass(self):
        inv = dict(INVERTER_CATALOG[4], P_peak_served=7770.0)
        load = {"E_day": 62.6, "P_peak": 7770.0, "P_surge": 7770.0, "P_bk": 100.0, "E_bk": 0.4, "P_surge_bk": 100.0}
        bat, checks = size_battery(load, inv, BATTERY_TUBULAR_12V, CITIES["Lahore"])
        # 7770 / (44.0 V x 0.96) = 183.95 A; / (0.20 C x 200 Ah) = 4.6 -> 5 strings
        self.assertEqual(bat["N_par"], 5)
        self.assertTrue(_check(checks, "C5.1")["passed"])
        # LFP: the BMS term. 3125 W / (48.0 V x 0.95) = 68.53 A over a 50 A BMS per module -> 2 modules.
        inv5 = dict(INVERTER_CATALOG[5], P_peak_served=3125.0)
        lfp, c = size_battery(dict(LOAD_Q, E_bk=0.5), inv5, BATTERY_LFP_51V, CITIES["Lahore"])
        self.assertEqual(lfp["N_par"], 2)
        self.assertTrue(_check(c, "C5.2")["passed"])

    def test_sub_mode_does_not_shrink_outage_discharge_current(self):
        inv = dict(INVERTER_CATALOG[5], P_peak_served=3125.0)
        sbu, _ = size_battery(LOAD_Q, inv, BATTERY_LFP_51V, CITIES["Lahore"], work_mode="SBU")
        sub, c = size_battery(LOAD_Q, inv, BATTERY_LFP_51V, CITIES["Lahore"], work_mode="SUB")
        self.assertEqual(sub["I_dis"], sbu["I_dis"])
        self.assertEqual(sub["I_dis"], 68.53)
        self.assertNotIn("SUB", _check(c, "C5.1")["message"] + (_check(c, "C5.1")["fix"] or ""))

    def test_n_par_monotonic_in_backup_energy(self):
        inv = dict(INVERTER_CATALOG[5], P_peak_served=1000.0)
        prev = 0
        for e_bk in (0.5, 2.0, 4.0, 8.0, 16.0):
            bat, _ = size_battery(dict(LOAD_Q, E_bk=e_bk), inv, BATTERY_LFP_51V, CITIES["Karachi"])
            self.assertGreaterEqual(bat["N_par"], prev)
            prev = bat["N_par"]
        self.assertEqual(prev, 6)  # 16 / (0.8*0.95*0.97*0.8*1.0) = 27.13 kWh -> 529.9 Ah -> 6 x 100 Ah

    def test_tubular_defaults(self):
        spec = {k: v for k, v in BATTERY_TUBULAR_12V.items() if k != "max_c_ch"}
        inv = dict(INVERTER_CATALOG[1], P_peak_served=1000.0)
        bat, _ = size_battery(LOAD_Q, inv, spec, CITIES["Karachi"])
        self.assertEqual(bat["I_ch_batt_max"], round(0.10 * bat["C_Ah_real"], 2))  # default 0.10 C
        st, c8 = build_inverter_settings(inv, bat, "minimize_bill", False)
        self.assertEqual(st["low_dc_cutoff_v"], 46.0)  # 11.5 V per 12 V block on 48 V
        self.assertTrue(_check(c8, "C8.1")["passed"])

    def test_whole_house_backup_serves_the_larger_load(self):
        load = {"P_peak": 1000.0, "P_surge": 1500.0, "P_bk": 2000.0, "P_surge_bk": 3000.0}
        inv, _ = select_inverter(load, {"P_pv_real": 3.0}, [INV], "frequent_outages", True, False, "three_phase")
        self.assertEqual((inv["P_peak_served"], inv["P_surge_served"]), (2000.0, 3000.0))
        inv2, _ = select_inverter(dict(load, P_bk=500.0, P_surge_bk=600.0), {"P_pv_real": 3.0}, [INV],
                                  "frequent_outages", True, False, "three_phase")
        self.assertEqual((inv2["P_peak_served"], inv2["P_surge_served"]), (1000.0, 1500.0))

    def test_lfp_datasheet_overrides(self):
        # Datasheet: 3.55 / 3.40 V per cell, 100 A continuous BMS (1 C on 100 Ah).
        spec = dict(BATTERY_LFP_51V, v_bulk_cell=3.55, v_float_cell=3.40, bms_max_dis_a=100.0, max_c_dis=1.0)
        inv = dict(INVERTER_CATALOG[5], P_peak_served=4000.0)
        load = {"E_day": 10.0, "E_bk": 0.5, "P_peak": 4000.0, "P_bk": 4000.0}
        bat, c5 = size_battery(load, inv, spec, CITIES["Lahore"])
        # 4000 / (48.0 x 0.95) = 87.72 A: one module on a 100 A BMS (two on the generic 50 A / 0.5 C)
        self.assertEqual(bat["N_par"], 1)
        self.assertEqual(_check(c5, "C5.2")["limit"], 100.0)
        self.assertTrue(_check(c5, "C5.2")["passed"])
        st, c8 = build_inverter_settings(inv, bat, "minimize_bill", False)
        self.assertEqual((st["bulk_chg_v"], st["float_chg_v"]), (56.8, 54.4))
        self.assertTrue(_check(c8, "C8.2")["passed"])
        gen, _ = size_battery(load, inv, BATTERY_LFP_51V, CITIES["Lahore"])
        self.assertEqual(gen["N_par"], 2)
        st_g, _ = build_inverter_settings(inv, gen, "minimize_bill", False)
        self.assertEqual((st_g["bulk_chg_v"], st_g["float_chg_v"]), (56.0, 54.0))

    def test_c4_6_accepts_lfp_nominal_buses(self):
        load = {"P_peak": 1500.0, "P_bk": 1000.0, "P_surge": 2000.0, "P_surge_bk": 1500.0}
        for v in (12.8, 25.6, 51.2, 24.0):
            _, c = select_inverter(load, {"P_pv_real": 3.0}, [dict(INV, v_sys=v, phase="single_phase", p_rated_kw=3.0)],
                                   "frequent_outages", True, False, "single_phase", system_mode="hybrid")
            self.assertTrue(_check(c, "C4.6")["passed"], v)
        _, c = select_inverter(load, {"P_pv_real": 3.0}, [dict(INV, v_sys=36.0, phase="single_phase", p_rated_kw=3.0)],
                               "frequent_outages", True, False, "single_phase", system_mode="hybrid")
        self.assertFalse(_check(c, "C4.6")["passed"])


class TestSettingsCard(DesignRuleCase):
    """Stage 8 settings card values."""

    def test_program_numbers_match_axpert_manual(self):
        _, _, st, _ = self._card(BATTERY_TUBULAR_12V, "maximize_backup", "Lahore", inv_idx=0)
        pmap = st["voltronic_program_map"]
        self.assertIn("overload", _pmap(pmap, 6)[0].lower())
        self.assertEqual(_pmap(pmap, 6)[1], "LTE (Enabled)")
        self.assertIn("temperature", _pmap(pmap, 7)[0].lower())
        self.assertEqual(_pmap(pmap, 7)[1], "TTE (Enabled)")
        self.assertEqual(_pmap(pmap, 33), ("Prog 33 (Equalization Time)", "60 min"))
        self.assertEqual(_pmap(pmap, 34), ("Prog 34 (Equalization Timeout)", "120 min"))
        self.assertEqual(_pmap(pmap, 35), ("Prog 35 (Equalization Interval)", "30 days"))
        self.assertTrue(any("MKS 1-5 kVA" in n for n in st["settings_card"]["notes"]))

    def test_currents_are_settable_steps_and_never_above_battery_limit(self):
        _, bat, st, checks = self._card(BATTERY_TUBULAR_12V, "maximize_backup")
        pmap = st["voltronic_program_map"]
        p02, p11 = _num(_pmap(pmap, 2)[1], "A"), _num(_pmap(pmap, 11)[1], "A")
        self.assertEqual((p02, p11), (40.0, 40.0))  # 0.10 C x 400 Ah = 40 A; AC limit 60 A
        self.assertEqual(p02 % 10, 0)
        self.assertLessEqual(p02, bat["I_ch_batt_max"])
        self.assertIn(p11, (2.0, 10.0, 20.0, 30.0, 40.0, 50.0, 60.0))
        self.assertEqual((st["max_chg_curr_a"], st["max_ac_chg_curr_a"]), (p02, p11))  # dict == card
        self.assertTrue(_check(checks, "C8.4")["passed"])
        # A 48.5 A battery limit (0.10 C x 2 x 242.5 Ah) is not a 10 A step: Prog 02 = 40 A, not 48.5 A.
        _, bat2, st2, _ = self._card(dict(BATTERY_TUBULAR_12V, c_ah=242.5), "maximize_backup")
        self.assertEqual(bat2["I_ch_batt_max"], 48.5)
        self.assertEqual(st2["max_chg_curr_a"], 40.0)

    def test_prog_12_13_settable_volts(self):
        # Tubular on 48 V: Prog 12 at least 2 V above the 46.0 V cutoff (47.2 -> 48 V), Prog 13 52.8 -> 53 V (up).
        # Under SUB (solar first) the transfer points still act: printed with that note.
        _, _, st, checks = self._card(BATTERY_TUBULAR_12V, "maximize_backup")
        self.assertEqual((st["back_to_grid_v"], st["back_to_batt_v"]), (48.0, 53.0))
        self.assertEqual(_pmap(st["voltronic_program_map"], 12)[1], "48.0 V (applies in SBU / solar-first)")
        self.assertEqual(_pmap(st["voltronic_program_map"], 13)[1], "53.0 V (applies in SBU / solar-first)")
        self.assertTrue(_check(checks, "C8.1")["passed"])
        # LFP minimize_bill = SBU: Prog 12 is the highest option (51 V), Prog 13 = 53 V; reserve note shown.
        _, _, st, checks = self._card(BATTERY_LFP_51V, "minimize_bill")
        self.assertEqual(st["output_source_priority"], "SBU")
        self.assertEqual(_pmap(st["voltronic_program_map"], 12)[1], "51.0 V")
        self.assertEqual(_pmap(st["voltronic_program_map"], 13)[1], "53.0 V")
        self.assertTrue(any("approximate without BMS comms" in n for n in st["settings_card"]["notes"]))
        self.assertTrue(all(c["passed"] for c in checks if c["severity"] == "hard"))

    def test_bms_mode_and_export_line(self):
        inv = dict(INVERTER_CATALOG[5], P_peak_served=3125.0)
        bat, _ = size_battery(LOAD_Q, inv, BATTERY_LFP_51V, CITIES["Lahore"])
        st, _ = build_inverter_settings(inv, bat, "minimize_bill", True, approved_kw=3.0, bms_comms=True)
        pmap = st["voltronic_program_map"]
        for prog in (26, 27, 29):
            self.assertEqual(_pmap(pmap, prog)[1], "Set by BMS")
        self.assertNotIn("Grid Export Power Limit", pmap)  # Axpert VM II / MKS II class cannot feed the grid
        self.assertEqual(st["export_power_limit_w"], 0)
        st0, _ = build_inverter_settings(inv, bat, "minimize_bill", False)
        self.assertNotIn("Grid Export Power Limit", st0["voltronic_program_map"])

    def test_lfp_settings_scale_per_cell_for_15s_and_16s(self):
        for v_nom, bulk, flt, cut in ((51.2, 56.0, 54.0, 48.0), (48.0, 52.5, 50.6, 45.0), (25.6, 28.0, 27.0, 24.0)):
            inv = dict(INVERTER_CATALOG[0 if v_nom < 30 else 5], P_peak_served=1000.0)
            bat, _ = size_battery(LOAD_Q, inv, dict(BATTERY_LFP_51V, v_nom=v_nom), CITIES["Karachi"])
            s, _ = build_inverter_settings(inv, bat, "minimize_bill", False)
            self.assertEqual((s["bulk_chg_v"], s["float_chg_v"], s["low_dc_cutoff_v"]), (bulk, flt, cut))

    def test_settings_voltage_order_invariant_all_chemistries(self):
        inv = dict(INVERTER_CATALOG[5], P_peak_served=2000.0)
        for spec in (BATTERY_LFP_51V, BATTERY_TUBULAR_12V, dict(BATTERY_TUBULAR_12V, chemistry="AGM"),
                     dict(BATTERY_TUBULAR_12V, chemistry="GEL")):
            bat, _ = size_battery(LOAD_Q, inv, spec, CITIES["Karachi"])
            for uc in ("minimize_bill", "maximize_backup"):
                s, checks = build_inverter_settings(inv, bat, uc, False)
                tp = {"back_to_grid_v": s["back_to_grid_v"], "back_to_batt_v": s["back_to_batt_v"]}
                self.assertTrue(s["transfer_points_active"])  # a grid is present: SBU and solar first both use them
                self.assertLess(s["low_dc_cutoff_v"], tp["back_to_grid_v"])
                self.assertLess(tp["back_to_grid_v"], tp["back_to_batt_v"])
                self.assertLess(s["float_chg_v"], s["bulk_chg_v"])
                self.assertTrue(all(c["passed"] for c in checks if c["severity"] == "hard"), (spec["chemistry"], uc))

    def test_catalog_10kw_row_is_a_low_voltage_battery_class(self):
        row = INVERTER_CATALOG[4]
        self.assertEqual((row["p_rated_kw"], row["phase"], row["v_sys"]), (10.0, "three_phase", 48.0))
        self.assertNotIn("GoodWe", row["model"])
        for r in INVERTER_CATALOG:
            if r.get("settings_profile") == "voltronic_prog":
                self.assertEqual(r["max_ac_chg_curr_a"], 60.0)

    def test_voltronic_ac_charge_zero_and_sub_10a_message(self):
        inv = dict(INVERTER_CATALOG[5], P_peak_served=3125.0, max_ac_chg_curr_a=0.0)
        bat, _ = size_battery(LOAD_Q, inv, BATTERY_LFP_51V, CITIES["Lahore"])
        st, _ = build_inverter_settings(inv, bat, "maximize_backup", False)
        self.assertEqual(st["max_ac_chg_curr_a"], 0.0)
        self.assertEqual(_pmap(st["voltronic_program_map"], 11)[1], "0.0 A")
        small = dict(BATTERY_TUBULAR_12V, c_ah=20.0)
        inv3 = dict(INVERTER_CATALOG[0], P_peak_served=50.0)
        bat_s, _ = size_battery({"E_day": 1.0, "E_bk": 0.1, "P_peak": 50.0, "P_bk": 50.0}, inv3, small,
                                CITIES["Quetta"], forced_n_par=1)
        _, c8 = build_inverter_settings(inv3, bat_s, "maximize_backup", False)
        c84 = _check(c8, "C8.4")
        self.assertFalse(c84["passed"])
        self.assertIn("cannot be set below 10 A", c84["fix"])
        self.assertNotIn("Lower Prog 02", c84["fix"])


class TestFinancials(DesignRuleCase):
    """Stage 7 savings, payback, NPV and IRR."""

    def test_self_use_bounded_by_daytime_load_plus_one_battery_cycle(self):
        usable = 10.24 * 0.8 * 0.97 * INVERTER_CATALOG[2]["eta_inv"]
        for e_yr in (9500.0, 13000.0, 19000.0, 40000.0):
            for mode in ("net_billing", "zero_export"):
                f = self._fin(e_yr, mode, self.LFP)[0]
                self.assertLessEqual(f["self_consumption_share"] * e_yr, 365.0 * (0.40 * 24.0 + usable) + 2.0, (e_yr, mode))
        for e_yr in (4000.0, 9500.0, 20000.0):
            f = self._fin(e_yr, "net_billing", None)[0]
            self.assertLessEqual(f["self_consumption_share"] * e_yr, 365.0 * 0.40 * 24.0 + 1.0, e_yr)

    def test_zero_export_never_beats_net_billing_any_size(self):
        for e_yr in (3000.0, 6000.0, 9500.0, 19000.0):
            for bat in (None, self.LFP):
                self.assertLessEqual(self._fin(e_yr, "zero_export", bat)[0]["S_1"],
                                     self._fin(e_yr, "net_billing", bat)[0]["S_1"])

    def test_presets_year1_savings_with_energy_balance_model(self):
        from app import PRESET_NAMES, run_preset
        # Lahore: GoodWe GW8K-ET-L-G10, 15 x 580 W in one string (the 14.3 panels the target needs); was 16 (8S x 2)
        # on the old 10 kW unit, hence the lower saving.
        exp = {PRESET_NAMES[1]: 339758.0, PRESET_NAMES[2]: 464003.0, PRESET_NAMES[3]: 547807.0}
        for name, s1 in exp.items():
            self.assertEqual(run_preset(name)["design"]["financials"]["S_1"], s1, name)

    def test_pb_escalated_includes_replacement_outlays(self):
        # Tubular bank replaced in year 4 (4 x 57,000, escalated): payback cannot come before it is paid.
        f = self._fin(9500.0, "net_billing", {"N_units": 4, "chemistry": "lead_acid"}, prices=PRICES_TUBULAR)[0]
        self.assertEqual(f["S_1"], 229467.0)
        self.assertEqual(f["PB_flat"], 4.84)        # 1,111,700 / 229,467
        self.assertEqual(f["PB_escalated"], 5.49)   # hand-computed on (savings - replacements), was 3.95 without them
        self.assertEqual(f["PB_lifetime"], 6.0)
        self.assertEqual(f["NPV_25"], 521005.0)

    def test_true_irr_and_year1_return(self):
        f = self._fin(9500.0, "net_billing", dict(self.LFP, E_batt_real=10.0))[0]
        self.assertEqual(f["S_1"], 356414.0)  # inverter efficiency 0.975 (stricter of the Solis / Huawei datasheets)
        self.assertEqual(f["YR1_RETURN_PCT"], 25.2)  # 356,414 / 1,413,700
        self.assertEqual(f["IRR"], 27.7)             # bisection on the 25-year cashflow, checked by hand
        none = self._fin(9500.0, "net_billing", None, t_imp=1.0, t_exp=0.0)[0]
        self.assertIsNone(none["IRR"])               # never pays back: no sign change

    def test_npv_shifts_exactly_with_capex_delta(self):
        kw = dict(t_imp=55.0, t_exp=8.13)
        a = self._fin(9500.0, "net_billing", None, **kw)[0]
        b = self._fin(9500.0, "net_billing", None, prices=dict(PRICES_PKR, panel_unit=(28500, 31000)), **kw)[0]
        self.assertAlmostEqual(a["NPV_25"] - b["NPV_25"], 100000.0, delta=2.0)  # O&M at the 12k floor in both

    def test_zero_export_capex_excludes_net_meter_exactly(self):
        nb = self._fin(9500.0, "net_billing", None)[0]
        ze = self._fin(9500.0, "zero_export", None)[0]
        self.assertEqual(nb["C_cap_low"] - ze["C_cap_low"], 140000)
        self.assertEqual(nb["C_cap_high"] - ze["C_cap_high"], 180000)

    def test_s1_monotonic_in_import_tariff(self):
        s = [self._fin(9500.0, "net_billing", None, t_imp=t)[0]["S_1"] for t in (40.0, 55.0, 70.0)]
        self.assertLess(s[0], s[1])
        self.assertLess(s[1], s[2])

    def test_escalation_inputs_reach_the_cashflow(self):
        flat = self._fin(9500.0, "net_billing", None, escalation=0.0)[0]
        esc = self._fin(9500.0, "net_billing", None)[0]
        self.assertEqual(flat["S_1"], esc["S_1"])
        self.assertGreater(flat["PB_escalated"], esc["PB_escalated"])
        self.assertGreater(self._fin(9500.0, "net_billing", None, discount=0.05)[0]["NPV_25"], esc["NPV_25"])
        r = run_design_pipeline(**_kwargs("Lahore", "hybrid", "three_phase", "LFP", bill_kwh_month=600.0,
                                          escalation=0.0, om_rate=0.02, discount=0.08))
        self.assertEqual({k: r["design"]["financials"][k] for k in ("escalation", "om_rate", "discount")},
                         {"escalation": 0.0, "om_rate": 0.02, "discount": 0.08})

    def test_c7_2_export_rate_only_checked_for_net_billing(self):
        def c72(mode, t_imp, t_exp):
            return _check(self._fin(9500.0, mode, None, t_imp=t_imp, t_exp=t_exp)[1], "C7.2")
        self.assertFalse(c72("net_billing", 10.0, 20.0)["passed"])
        self.assertTrue(c72("zero_export", 10.0, 20.0)["passed"])
        self.assertTrue(c72("off_grid", 10.0, 20.0)["passed"])
        self.assertEqual(c72("net_billing", 10.0, 20.0)["severity"], "hard")
        with self.assertRaises(ValueError):
            self._fin(9500.0, "net_billing", None, t_imp=-5.0, t_exp=0.0)

    def test_offgrid_reported_share_capped_by_generation(self):
        big = {"N_units": 4, "chemistry": "LFP", "E_batt_real": 40.0, "dod": 0.8, "eta_dis": 0.97}
        f = self._fin(1900.0, "off_grid", big, t_exp=0.0)[0]
        self.assertAlmostEqual(f["self_consumption_share"], 1900.0 / 8760.0, places=3)

    def test_reversed_price_pair_fails_c7_1_but_range_stays_ordered(self):
        f, c = self._fin(9500.0, "net_billing", None, prices=dict(PRICES_PKR, inverter=(340000, 280000)))
        self.assertFalse(_check(c, "C7.1")["passed"])
        self.assertLessEqual(f["C_cap_low"], f["C_cap_high"])
        self.assertEqual(f["capex_breakdown"]["inverter"]["low"], 280000)

    def test_seller_quote_payback_comes_from_the_engine(self):
        from app import PRESET_NAMES, run_preset
        from quote_pdf import compute_adjusted_capex
        d = run_preset(PRESET_NAMES[2])["design"]
        fin = d["financials"]
        same = compute_adjusted_capex(fin, design=d)
        self.assertEqual((same["S_1"], same["payback_short"]), (464003.0, "3.3 - 3.5 yrs"))
        dear = compute_adjusted_capex(fin, seller_config={"enabled": True, "prices": {"panel_unit": 30000}}, design=d)
        # Dearer panels raise CAPEX and O&M: S_1 drops (462,466) and payback lengthens, from a Stage 7 re-run.
        self.assertEqual((dear["S_1"], dear["payback_short"]), (462466.0, "3.6 - 3.9 yrs"))

    def test_tariff_note(self):
        f = self._fin(9500.0, "net_billing", None, t_imp=60.0)[0]
        self.assertEqual(f["tariff_note"], "Savings assume a flat import rate of 60 PKR/kWh (real bills are slab-based).")

    def test_lifetime_payback_ignores_an_early_crossing_undone_by_a_replacement(self):
        # 6 LFP modules: cumulative net cashflow passes CAPEX in year 7, the year-10 battery replacement pulls it
        # back under, and it passes again in year 13 (hand-computed). Payback is the lasting one.
        f, _ = calc_cost_and_payback({"N_mod_final": 10, "P_pv_real_final": 5.8}, INVERTER_CATALOG[2],
                                     {"N_units": 6, "chemistry": "LFP"}, {}, PRICES_PKR, 55.0, 8.13,
                                     export_mode="net_billing", e_yr_1=9500.0, e_day=40.0)
        self.assertEqual((f["PB_escalated"], f["PB_lifetime"]), (12.66, 13.0))
        self.assertEqual(f["PB_flat"], 7.55)

    def test_irr_only_when_unique_and_recovered(self):
        from solarsizer_engine import _irr_bisection
        self.assertEqual(_irr_bisection([-100.0, 110.0]), 10.0)
        self.assertIsNone(_irr_bisection([-100.0, 230.0, -132.0]))        # two IRRs (10 % and 20 %)
        self.assertIsNone(_irr_bisection([-1000.0, 100.0, 100.0, 100.0]))  # never recovers (was about -57 %)
        # Replacement years in between are fine when the cumulative cash crosses zero once.
        self.assertIsNotNone(_irr_bisection([-1000.0, 600.0, 600.0, -100.0, 600.0]))

    def test_finance_edges(self):
        from solarsizer_engine import _irr_bisection
        zero = {k: ((0.0, 0.0) if k != "as_of_date" else v) for k, v in PRICES_PKR.items()}
        fin, c = calc_cost_and_payback({"N_mod_final": 10, "P_pv_real_final": 5.8}, INVERTER_CATALOG[2], None, {},
                                       zero, 55.0, 8.13, e_yr_1=9500.0, e_day=24.0)
        self.assertEqual((fin["PB_flat"], fin["PB_escalated"], fin["PB_lifetime"]), (None, None, None))
        self.assertFalse(_check(c, "C7.1")["passed"])
        for esc in (500.0, 1.01, -1.0):
            with self.assertRaises(ValueError):
                calc_cost_and_payback({"N_mod_final": 10, "P_pv_real_final": 5.8}, INVERTER_CATALOG[2], None, {},
                                      PRICES_PKR, 55.0, 8.13, escalation=esc, e_yr_1=9500.0, e_day=24.0)
        self.assertEqual(_irr_bisection([-1e12, 1e12]), 0.0)


class TestQuote(DesignRuleCase):
    """Quote and chat text built from the engine result."""

    def test_payback_texts_low_high_and_not_repaid(self):
        from quote_pdf import payback_texts
        self.assertEqual(payback_texts(3.69, 3.46, "t")[0], "3.5 - 3.7 yrs")
        self.assertEqual(payback_texts(5.0, 5.6, "t")[0], "5.0 - 5.6 yrs")  # escalated longer: still low - high
        short, line = payback_texts(7.55, None, "t")
        self.assertEqual(short, "Not within 25 yrs")
        self.assertIn("simple 7.55 years; not repaid within 25 years once battery/inverter replacements", line)

    def test_chat_payback_lines(self):
        import agent
        en = agent._format_result(self._ok_result(PB_flat=5.0, PB_escalated=5.6))
        self.assertIn("Indicative payback: 5.00 to 5.60 years", en)
        en2 = agent._format_result(self._ok_result(PB_flat=7.55, PB_escalated=None))
        self.assertIn("simple 7.55 years; not repaid within 25 years once battery/inverter replacements", en2)
        ru = agent._format_result(self._ok_result(PB_flat=7.55, PB_escalated=None), roman_urdu=True)
        self.assertIn("25 saal mein raqam wapas nahi aati", ru)

    def test_quote_hides_savings_when_custom_prices_cannot_be_rerun(self):
        from quote_pdf import compute_adjusted_capex
        res = self._ok_result()
        fin = res["design"]["financials"]
        info = compute_adjusted_capex(fin, seller_config={"enabled": True, "prices": {"panel_unit": 30000}})
        self.assertIsNone(info["S_1"])
        self.assertEqual(info["payback_short"], "N/A")
        info_d = compute_adjusted_capex(fin, seller_config={"enabled": True, "prices": {"panel_unit": 30000}},
                                        design=res["design"])
        self.assertIsNotNone(info_d["S_1"])

    def test_c6_6_and_design_basis_wording(self):
        from app import PRESET_NAMES, run_preset
        from quote_pdf import design_basis_text
        shop = run_preset(PRESET_NAMES[3])
        self.assertNotIn("Battery breaker", _check(shop["checks"], "C6.6")["message"])
        self.assertIn("Battery breaker", _check(run_preset(PRESET_NAMES[1])["checks"], "C6.6")["message"])
        isb = run_preset(PRESET_NAMES[4])  # a 1-phase unit is selected now: no supply note
        self.assertEqual(isb["design"]["inverter"]["phase"], "single_phase")
        self.assertNotIn("supply (", design_basis_text(isb))
        import app
        from unittest import mock
        with mock.patch.object(app, "INVERTER_CATALOG", LEGACY_INVERTER_CATALOG):  # no 1-phase unit fits: 3-phase
            isb_legacy = run_preset(PRESET_NAMES[4])
        self.assertIn("1-phase supply (the inverter that fits is 3-phase)", design_basis_text(isb_legacy))
        self.assertIn("3-phase", design_basis_text(run_preset(PRESET_NAMES[2])))
        self.assertNotIn("supply (", design_basis_text(run_preset(PRESET_NAMES[2])))

    def test_seller_invalid_price_is_refused_with_the_line_name(self):
        from app import PRESET_NAMES, run_preset
        from quote_pdf import compute_adjusted_capex
        res = run_preset(PRESET_NAMES[2])
        # a zero or negative shop price is refused with the line's name (never a wrong total or payback)
        with self.assertRaisesRegex(ValueError, "Solar PV Modules"):
            compute_adjusted_capex(res["design"]["financials"], design=res["design"],
                                   seller_config={"enabled": True, "prices": {"panel_unit": 0, "inverter": -50000}})

    def test_quote_text_escalation_equal_values_and_structure_qty(self):
        from quote_pdf import compute_adjusted_capex, payback_texts
        self.assertIn("3%/yr tariff rise", payback_texts(4.0, 3.8, "t", 0.03)[1])
        short, line = payback_texts(3.51, 3.49, "t", 0.05)
        self.assertEqual(short, "3.5 yrs")
        self.assertIn("Indicative payback: 3.49 - 3.51 years", line)
        self.assertEqual(payback_texts(3.501, 3.499, "t")[1].split(" years")[0], "Indicative payback: 3.50")
        fin, _ = calc_cost_and_payback({"N_mod_final": 11, "P_pv_real_final": 6.435}, INVERTER_CATALOG[2], None, {},
                                       PRICES_PKR, 55.0, 8.13, e_yr_1=9000.0, e_day=24.0)
        self.assertEqual(fin["capex_breakdown"]["structure"]["qty"], 6.435)
        rows = {r["label"]: r for r in compute_adjusted_capex(fin)["rows"]}
        self.assertEqual(rows["Mounting Structure"]["qty_str"], "6.435 kWp")
        seller = compute_adjusted_capex(fin, seller_config={"enabled": True, "prices": {"structure_per_kwp": 15000}})
        srow = {r["label"]: r for r in seller["rows"]}["Mounting Structure"]
        self.assertEqual(srow["custom_total"], round(6.435 * 15000))  # 96,525 (was 96,450 on a 6.43 qty)

    def test_pdf_only_for_ok_designs(self):
        from app import PRESET_NAMES, run_preset
        from quote_pdf import build_quote_pdf
        blocked = run_preset(PRESET_NAMES[4])
        self.assertEqual(blocked["status"], "needs_input")
        for res in (blocked, {"status": "ok", "design": None}, {"status": "hard_fail"}):
            with self.assertRaises(ValueError):
                build_quote_pdf(res)
        self.assertTrue(build_quote_pdf(run_preset(PRESET_NAMES[1])).startswith(b"%PDF"))

    def test_payback_text_without_escalation_prints_no_rate(self):
        from quote_pdf import payback_texts
        line = payback_texts(3.95, 3.53, "t")[1]
        self.assertIn("with tariff rise and replacements 3.53", line)
        self.assertNotIn("%/yr", line)
        self.assertIn("10%/yr tariff rise", payback_texts(3.95, 3.53, "t", 0.10)[1])


class TestInputValidation(DesignRuleCase):
    """Invalid inputs give clean errors or needs_input."""

    def test_hybrid_without_backup_gives_a_design_not_an_internal_error(self):
        # Reachable from chat: agent.py passes backup_needed=False for "hybrid, no backup".
        for cat in (INVERTER_CATALOG,
                    [i for i in INVERTER_CATALOG if i["phase"] == "single_phase" and i.get("topology") == "hybrid"]):
            res = run_design_pipeline(**_kwargs("Lahore", "hybrid", "single_phase", "LFP", bill_kwh_month=300.0,
                                                backup_needed=False, inverter_catalog=cat))
            self.assertNotIn("PIPELINE", [c["id"] for c in res["checks"]], res.get("error"))

    def test_k_temp_none_export_limit_and_hard_fail_keys(self):
        inv = dict(INV, P_peak_served=1000.0)
        bat, _ = size_battery({"E_day": 10.0, "E_bk": 2.0, "P_peak": 1000.0, "P_bk": 1000.0}, inv,
                              dict(BATTERY_TUBULAR_12V, k_temp=None), dict(CITY25, T_min=5.0))
        bat_ref, _ = size_battery({"E_day": 10.0, "E_bk": 2.0, "P_peak": 1000.0, "P_bk": 1000.0}, inv,
                                  dict(BATTERY_TUBULAR_12V, k_temp=0.85), dict(CITY25, T_min=5.0))
        self.assertEqual(bat["E_batt"], bat_ref["E_batt"])  # None -> cold default 0.85
        st, c = build_inverter_settings(dict(INV, settings_profile="generic"), bat, "minimize_bill", False, approved_kw=-3.0)
        self.assertEqual(st["export_power_limit_w"], 0)
        self.assertEqual(_check(c, "C8.5")["limit"], 0)
        early = run_design_pipeline(**_kwargs(bill_kwh_month=-5.0))                     # C1.1 early stop
        boom = run_design_pipeline(**_kwargs(bill_kwh_month=300.0, k_c=5.0))           # exception path
        for res in (early, boom):
            self.assertEqual(res["status"], "hard_fail")
            self.assertIsNone(res["primary_blocker"])
            self.assertEqual(res["other_issues"], [])

    def test_invalid_inputs_raise_clear_errors(self):
        pv_args = ({"E_day": 10.0, "E_bk": 0.0}, CITY25, MOD, "on_grid")
        for kw in ({"k_soil": 0.0}, {"k_soil": 1.01}, {"f_off": -0.1}, {"a_roof_m2": 0.0}):
            with self.assertRaises(ValueError, msg=kw):
                size_pv_array(*pv_args, **kw)
        bad_inv = [dict(INV, v_mppt_min=0.0, v_mppt_max=480.0), dict(INV, i_sc_max=0.0), dict(INV, p_pv_max=-1.0),
                   dict(INV, mppt_count=0), dict(INV, mppt_count=1.5)]
        for inv in bad_inv:
            with self.assertRaises(ValueError):
                size_strings({"N_mod": 10}, MOD, inv, CITY25)
        for mod in (dict(MOD, beta_voc=0.25), dict(MOD, beta_vmp=0.0)):
            with self.assertRaises(ValueError):
                size_strings({"N_mod": 10}, mod, INV, CITY25)
        with self.assertRaises(ValueError):
            size_strings({"N_mod": 10}, MOD, INV, CITY25, k_bif=0.0)
        load = {"E_day": 10.0, "E_bk": 2.0, "P_peak": 1000.0, "P_bk": 1000.0}
        inv = dict(INV, P_peak_served=1000.0)
        for spec, kw in ((dict(BATTERY_LFP_51V, c_ah=0.0), {}), (dict(BATTERY_LFP_51V, eta_dis=1.2), {}),
                         (dict(BATTERY_LFP_51V, k_temp=1.5), {}), (BATTERY_LFP_51V, {"k_age": 0.0}),
                         (BATTERY_LFP_51V, {"n_aut": 0}), (BATTERY_LFP_51V, {"n_aut": 1.5})):
            with self.assertRaises(ValueError, msg=(spec, kw)):
                size_battery(load, inv, spec, CITY25, **kw)
        with self.assertRaises(ValueError):
            select_inverter({"P_peak": 1.0, "P_surge": 1.0, "P_bk": 1.0, "P_surge_bk": 1.0}, {"P_pv_real": 1.0}, [INV],
                            "reliable", True, False, "three_phase", k_inv=0.0)
        fin_args = ({"N_mod_final": 10, "P_pv_real_final": 5.8}, INVERTER_CATALOG[2], None, {}, PRICES_PKR, 55.0, 8.13)
        for kw in ({"escalation": -1.0}, {"om_rate": -0.01}):
            with self.assertRaises(ValueError):
                calc_cost_and_payback(*fin_args, **kw)
        with self.assertRaises(ValueError):
            build_inverter_settings(INV, None, "minimize_bill", True, approved_kw=float("nan"))

    def test_invalid_inputs_through_the_pipeline_are_clean_results(self):
        bad_cat = [dict(i, i_sc_max=0.0) if i["phase"] == "three_phase" else i for i in INVERTER_CATALOG]
        res = run_design_pipeline(**_kwargs(bill_kwh_month=300.0, inverter_catalog=bad_cat))
        self.assertEqual(res["status"], "needs_input")
        self.assertTrue(any("i_sc_max (must be a number > 0)" in m for m in res["missing_inputs"]))
        res = run_design_pipeline(**_kwargs(bill_kwh_month=300.0, escalation=-2.0))
        self.assertEqual(res["status"], "hard_fail")
        self.assertIn("escalation", res["error"])
        res = run_design_pipeline(**_kwargs(bill_kwh_month=300.0, escalation=1e20))  # now rejected by range
        self.assertEqual(res["status"], "hard_fail")
        self.assertIn("escalation", res["error"])
        # (1 + 1e20) ** 25 overflows a float: the pipeline returns a hard_fail result instead of raising.
        res = run_design_pipeline(**_kwargs(bill_kwh_month=300.0, discount=1e20))
        self.assertEqual(res["status"], "hard_fail")
        self.assertEqual(res["checks"][-1]["id"], "PIPELINE")
        self.assertEqual(res["checks"][-1]["value"], "OverflowError")

    def test_system_mode_wins_over_grid_status(self):
        load = {"P_peak": 1000.0, "P_surge": 1500.0, "P_bk": 400.0, "P_surge_bk": 600.0}
        hyb = dict(INV, phase="single_phase", p_rated_kw=6.0)
        _, c = select_inverter(load, {"P_pv_real": 3.0}, [hyb], "off_grid", True, False, "single_phase",
                               system_mode="hybrid")
        self.assertEqual(_check(c, "C4.7")["severity"], "soft")  # grid-tied 1-phase rule applies, not off-grid N/A
        _, c2 = select_inverter(load, {"P_pv_real": 3.0}, [hyb], "off_grid", True, False, "single_phase")
        self.assertEqual(_check(c2, "C4.7")["severity"], "info")  # no mode given: grid_status decides

    def test_pipeline_numbers_and_flags_are_validated(self):
        r = run_design_pipeline(**_kwargs(bill_kwh_month=300.0, export_wanted=True, sanctioned_load_kw=float("inf")))
        self.assertEqual(r["status"], "needs_input")
        self.assertIn("sanctioned_load_kw (must be a number > 0)", r["missing_inputs"])
        json.dumps(r, allow_nan=False)
        strings = {"N_p_per_mppt": 1, "k_bif": 1.0, "V_mp_stc_str": 400.0, "V_mp_hot_str": 350.0, "V_oc_max_str": 450.0}
        lengths = {"pv_to_inv": 10.0, "inv_to_main": 10.0}
        inv_og = dict(INV, topology="on_grid")
        for kw in ({"forced_pv_cable_mm2": 0.0}, {"forced_pv_cable_mm2": float("nan")}, {"forced_pv_cable_mm2": True},
                   {"k_group": -0.5}, {"k_group_batt": 1.5}):
            with self.assertRaises(ValueError, msg=kw):
                size_cables_and_protection(strings, MOD, inv_og, None, lengths, AMPACITY_TABLE, **kw)
        load = {"E_day": 10.0, "E_bk": 2.0, "P_peak": 1000.0, "P_bk": 1000.0}
        inv = dict(INV, P_peak_served=1000.0)
        ref, _ = size_battery(load, inv, BATTERY_LFP_51V, CITY25)
        dflt, _ = size_battery(load, inv, dict(BATTERY_LFP_51V, bms_max_dis_a=None, max_c_dis=None), CITY25)
        self.assertEqual(dflt["N_par"], ref["N_par"])
        for spec in (dict(BATTERY_LFP_51V, max_c_ch=-0.1), dict(BATTERY_LFP_51V, max_c_ch=float("nan")),
                     dict(BATTERY_LFP_51V, v_nom=12.0)):
            with self.assertRaises(ValueError):
                size_battery(load, dict(inv, v_sys=12.0) if spec["v_nom"] == 12.0 else inv, spec, CITY25)
        with self.assertRaises(ValueError):
            size_battery(load, inv, BATTERY_LFP_51V, CITY25, forced_n_par=True)
        self.assertEqual(run_design_pipeline(**_kwargs(bill_kwh_month=300.0,
                                                       battery_spec=dict(BATTERY_LFP_51V, v_nom=12.0)))["status"],
                         "needs_input")
        for h in (float("nan"), float("inf"), -1.0, 25.0, True):
            with self.assertRaises(ValueError):
                build_inverter_settings(inv, ref, "maximize_backup", False, h_grid=h)
        r = run_design_pipeline(**_kwargs(bill_kwh_month=300.0, export_wanted=True, sanctioned_load_kw=10.0,
                                          export_approved=True, approved_kw=True))
        self.assertEqual(r["status"], "hard_fail")
        self.assertIn("approved_kw", r["error"])
        with self.assertRaises(ValueError):
            size_strings({"N_mod": 10}, MOD, INV, dict(CITY25, T_amb_max=400.0))
        c11 = _check(calc_load([dict(name="x", wattage=100.0, qty=1.5, hours_day=5.0)], None, None)[1], "C1.1")
        self.assertFalse(c11["passed"])
        self.assertTrue(_check(calc_load([dict(name="x", wattage=100.0, qty=2.0, hours_day=5.0)], None, None)[1],
                               "C1.1")["passed"])

    def test_non_finite_catalog_numbers_are_needs_input(self):
        cases = ((dict(module=dict(PANEL_580W, max_fuse_a=float("nan"))), "module.max_fuse_a"),
                 (dict(inverter_catalog=[dict(i, p_surge_w=float("inf")) for i in INVERTER_CATALOG]),
                  "inverter_catalog[0].p_surge_w"),
                 (dict(battery_spec=dict(BATTERY_LFP_51V, eta_dis=float("nan"))), "battery_spec.eta_dis"),
                 (dict(city=dict(CITIES["Lahore"], T_amb_max=float("inf"))), "city.T_amb_max"),
                 (dict(module=dict(PANEL_580W, v_mp=PANEL_580W["v_oc"] + 10.0)), "module.v_mp (must be below v_oc)"))
        for over, key in cases:
            kw = _kwargs(bill_kwh_month=300.0)
            kw.update(over)
            r = run_design_pipeline(**kw)
            self.assertEqual(r["status"], "needs_input", key)
            self.assertTrue(any(m.startswith(key) for m in r["missing_inputs"]), (key, r["missing_inputs"]))
            json.dumps(r, allow_nan=False)


if __name__ == "__main__":
    unittest.main()


class TestCompatibleInverters(unittest.TestCase):

    def test_every_compatible_model_passes_its_own_full_design(self):
        import solarsizer_engine as eng
        k = _kwargs("Lahore", "hybrid", "three_phase", "LFP", bill_kwh_month=1050.0)
        view = eng.compatible_inverters(k)
        self.assertEqual(view["spec"]["phase"], "three_phase")
        self.assertEqual(view["spec"]["battery_bus"], "48 V class")
        self.assertGreaterEqual(view["compatible_count"], 2)
        brands = {m["brand"] for m in view["models"] if m.get("compatible") and m.get("brand")}
        self.assertGreaterEqual(len(brands), 2)  # more than one maker meets the same specification
        for m in view["models"]:
            if m.get("compatible"):
                one = run_design_pipeline(**{**k, "inverter_catalog": [
                    i for i in k["inverter_catalog"] if i.get("model") == m["model"]]})
                self.assertEqual(one["status"], "ok", m["model"])
                self.assertEqual(m["failed_checks"], [])
        lo, hi = view["price_range_pkr"]
        priced = [m["price_pkr"] for m in view["models"] if m.get("compatible") and m.get("price_pkr")]
        self.assertEqual((lo, hi), (min(p[0] for p in priced), max(p[1] for p in priced)))
        self.assertFalse(any(m.get("phase") == "single_phase" for m in view["models"]))


class TestLargeBatteryCables(unittest.TestCase):

    def test_twelve_to_fifteen_kw_48v_units_get_a_battery_cable_that_carries_the_breaker(self):
        k = _kwargs("Lahore", "hybrid", "three_phase", "LFP", bill_kwh_month=2000.0)
        res = run_design_pipeline(**k)
        self.assertEqual(res["status"], "ok")
        inv = res["design"]["inverter"]
        self.assertGreaterEqual(float(inv["p_rated_kw"]), 12.0)
        bc = res["design"]["bos"]["cables"]["battery"]
        brk = res["design"]["bos"]["protection"]["bat_breaker"]["rating_a"]
        self.assertGreaterEqual(bc["i_z"], brk)
        self.assertTrue([c for c in res["checks"] if c["id"] == "C6.1"][0]["passed"])


class TestMoreCitiesAndLargeSystems(unittest.TestCase):

    def test_new_cities_design_with_their_own_climate(self):
        for city in ("Rawalpindi", "Sukkur", "Murree", "Chitral", "Zhob", "Mingora (Swat)"):
            res = run_design_pipeline(**_kwargs(city, "hybrid", "single_phase", "LFP", bill_kwh_month=500.0))
            self.assertEqual(res["status"], "ok", city)
            c31 = [c for c in res["checks"] if c["id"] == "C3.1"][0]
            self.assertIn(f"{CITIES[city]['T_min']:g} C", c31["message"].replace(".0 C", " C"), city)
            self.assertTrue(c31["passed"], city)

    def test_large_daytime_system_without_battery(self):
        k = _kwargs("Karachi", "on_grid", "three_phase", "LFP", bill_kwh_month=12000.0)
        k.update(export_wanted=True, sanctioned_load_kw=80.0, profile="commercial")
        res = run_design_pipeline(**k)
        self.assertEqual(res["status"], "ok")
        inv = res["design"]["inverter"]
        self.assertGreaterEqual(float(inv["p_rated_kw"]), 35.0)
        self.assertLessEqual(float(inv["p_rated_kw"]), 80.0)
        self.assertIsNone(res["design"]["battery"])
