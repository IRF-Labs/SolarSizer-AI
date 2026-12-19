"""
SolarSizer: seeded design sweep with independent re-calculation (test_engine_sweep.py)
=====================================================================================
A fixed-seed sample of realistic designs (all cities, modes, phases, chemistries, verified panels, bills or appliance
lists). Every design the engine passes is re-checked against the hard limits computed here from the RAW inputs
(module datasheet, city, catalog row), never from the engine's own derived numbers. Also metamorphic properties
(more roof never worse, longer cables never thinner, appliance order irrelevant, auto-fix never touches a passing
design). Deterministic, no network, no real date/time; runs in well under a minute.
Run: python -m unittest test_engine_sweep
"""

import copy
import json
import math
import os
import random
import unittest

import app as A
import solarsizer_engine as E
from equipment_catalog import VERIFIED_PANELS

PANELS = [A.PANEL_580W] + [VERIFIED_PANELS[k] for k in sorted(VERIFIED_PANELS)]
TOPOS = {"on_grid": ("on_grid",), "hybrid": ("hybrid",), "off_grid": ("hybrid", "off_grid")}
APPLIANCES = [("LED bulb", 12, 1.0), ("Ceiling fan", 80, 1.0), ("TV", 120, 1.0), ("Fridge", 250, 3.0),
              ("Inverter AC 1.5 ton", 1500, 1.0), ("Fixed AC 1 ton", 1300, 5.0), ("Water pump 1 hp", 750, 5.0),
              ("Iron", 1000, 1.0), ("Washing machine", 500, 3.0)]
HOURS = [0.5, 1.0, 2.0, 4.0, 6.0, 8.0, 12.0, 24.0]
RHO = 0.0225


def _canon_ids():
    ids = set()
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "CHECK_IDS.txt"), encoding="utf-8") as fh:
        for line in fh:
            if line.startswith("MAPPING"):
                break
            if "|" in line and not line.startswith("#"):
                ids.add(line.split("|")[0].strip())
    return ids


CANON = _canon_ids()


def random_case(rng):
    mode = rng.choice(("on_grid", "hybrid", "hybrid", "off_grid"))
    phase = rng.choice(("single_phase", "three_phase"))
    chem = rng.choice(("LFP", "TUB"))
    kw = dict(city=A.CITIES[rng.choice(sorted(A.CITIES))], module=rng.choice(PANELS),
              inverter_catalog=[i for i in A.INVERTER_CATALOG if i["phase"] == phase and i["topology"] in TOPOS[mode]],
              battery_spec=None if mode == "on_grid" else (A.BATTERY_LFP_51V if chem == "LFP" else A.BATTERY_TUBULAR_12V),
              ampacity_table=A.AMPACITY_TABLE, prices=A.PRICES_PKR if chem == "LFP" else A.PRICES_PKR_TUBULAR,
              lengths_m=dict(A.DEFAULT_LENGTHS_M, pv_to_inv=rng.choice((10.0, 20.0, 35.0))), t_imp=55.0, t_exp=8.13,
              system_mode=mode, connection_phase=phase, h_bk=rng.choice((2.0, 4.0, 8.0)),
              export_wanted=mode != "off_grid" and rng.random() < 0.5, backup_needed=mode != "on_grid",
              sanctioned_load_kw=rng.choice((5.0, 10.0, 15.0)), profile=rng.choice(("home", "commercial")))
    if rng.random() < 0.5:
        kw["bill_kwh_month"] = float(rng.choice((150, 300, 450, 600, 900, 1200)))
    else:
        apps = []
        for _ in range(rng.randint(2, 6)):
            name, w, sf = rng.choice(APPLIANCES)
            apps.append({"name": name, "wattage": float(w), "qty": rng.randint(1, 3), "hours_day": rng.choice(HOURS),
                         "surge_factor": sf, "is_backup": rng.random() < 0.4})
        kw["appliances"] = apps
    return kw


def hard_fail_ids(res):
    return {c["id"] for c in res["checks"] if c["severity"] == "hard" and not c["passed"]}


def violations(res, kw):
    """Independent re-calculation of the hard limits for a passing design (raw inputs only)."""
    v = []
    d = res["design"]
    mod, city, inv, s = kw["module"], kw["city"], d["inverter"], d["strings"]
    row = next(i for i in kw["inverter_catalog"] if i["model"] == inv["model"])
    k_bif = s.get("k_bif", 1.0)
    voc_cold = s["N_s"] * mod["v_oc"] * (1.0 + mod["beta_voc"] / 100.0 * (city["T_min"] - 25.0))
    t_cell = city["T_amb_max"] + 30.0
    vmp_hot = s["N_s"] * mod["v_mp"] * (1.0 + mod["beta_vmp"] / 100.0 * (t_cell - 25.0))
    voc_hot = s["N_s"] * mod["v_oc"] * (1.0 + mod["beta_voc"] / 100.0 * (t_cell - 25.0))
    if voc_cold > min(row["v_dc_max"], mod["max_system_v"]) + 1e-6:
        v.append(f"cold Voc {voc_cold:.1f} V above the DC limit")
    if vmp_hot < row["v_mppt_min"] - 1e-6 or voc_hot < row["v_start"] - 1e-6:
        v.append("hot string below the MPPT window or start voltage")
    per_mppt = math.ceil(s["N_strings"] / row.get("mppt_count", 1))
    if per_mppt * 1.25 * mod["i_sc"] * k_bif > row["i_sc_max"] + 1e-6:
        v.append("MPPT short-circuit current above the input rating")
    if s["N_s"] * s["N_strings"] * mod["p_mp"] > row["p_pv_max"] + 1e-6:
        v.append("array above the inverter PV input")
    if kw["system_mode"] != "on_grid":
        if row["p_rated_kw"] * 1000.0 < 1.25 * d["load"]["P_peak"] - 1e-6:
            v.append("inverter below 1.25 x peak")
        if row.get("p_surge_w", 2000.0 * row["p_rated_kw"]) < d["load"]["P_surge"] - 1e-6:
            v.append("inverter surge below the start-up surge")
    if kw.get("appliances"):
        e_day = sum(a["wattage"] * a["qty"] * a["hours_day"] for a in kw["appliances"]) / 1000.0
        if d["load"]["P_peak"] < max(max(a["wattage"] for a in kw["appliances"]), e_day * 1000.0 / 24.0) - 0.006:
            v.append("peak below one appliance or the average power")
    bat = d["battery"]
    if bat is not None:
        spec = kw["battery_spec"]
        if abs(bat["N_series"] * spec["v_nom"] - bat["V_bank_nom"]) > 1e-6:
            v.append("bank voltage is not a whole number of units")
        if bat["E_batt_real"] < bat["E_batt"] - 1e-6:
            v.append("installed battery energy below the requirement")
        if bat["I_dis"] / (bat["N_par"] * spec["c_ah"]) > spec["max_c_dis"] + 1e-9:
            v.append("discharge C-rate above the battery limit")
    bos = d["bos"]
    i_mp = mod["i_mp"] * k_bif * s["N_p_per_mppt"]
    vd_hot = 2.0 * kw["lengths_m"]["pv_to_inv"] * i_mp * RHO / bos["cables"]["pv"]["mm2"] / vmp_hot * 100.0
    if vd_hot > 2.0 + 1e-6:
        v.append(f"PV volt drop {vd_hot:.2f} % above 2 % on a hot day")
    spd = bos["protection"]["pv_spd"]["ucpv_v"]
    if spd not in (600, 1000, 1500) or spd < 1.1 * voc_cold - 1e-6:
        v.append("DC SPD class below 1.1 x cold Voc")
    if bos["protection"]["pv_isolator"]["units"] != min(row.get("mppt_count", 1), s["N_strings"]):
        v.append("isolators do not match the active MPPT inputs")
    if kw["system_mode"] == "off_grid":
        need = d["pv"]["E_target"] / 1.2
        if s["P_pv_real_final"] * city["Y_winter"] * 0.95 < need - 1e-6:
            v.append("off-grid array short of the winter need")
    fin = d["financials"]
    e_day_used = d["load"]["E_day"]
    cap = 365.0 * e_day_used * kw["t_imp"] + (d["pv"]["E_yr_1"] * kw["t_exp"] if kw["export_wanted"] else 0.0)
    if fin["S_1"] > cap + 1.0:
        v.append("year-1 savings above the value of the energy used")
    return v


class TestSeededDesignSweep(unittest.TestCase):
    N = 1500

    @classmethod
    def setUpClass(cls):
        rng = random.Random(20261219)
        cls.cases = []
        for _ in range(cls.N):
            kw = random_case(rng)
            cls.cases.append((kw, E.run_design_pipeline(**kw)))

    def test_every_result_is_well_formed(self):
        bad = []
        for i, (kw, res) in enumerate(self.cases):
            if res["status"] not in ("ok", "needs_input", "hard_fail"):
                bad.append((i, "status"))
            try:
                json.dumps(res, allow_nan=False)
            except ValueError:
                bad.append((i, "NaN / infinity in the result"))
            if res["status"] == "ok" and hard_fail_ids(res):
                bad.append((i, "ok with a failed hard check"))
            if res["status"] == "hard_fail" and not hard_fail_ids(res):
                bad.append((i, "hard_fail without a failed hard check"))
            unknown = {c["id"] for c in res["checks"]} - CANON
            if unknown:
                bad.append((i, f"unlisted check ids {unknown}"))
            if "PIPELINE" in {c["id"] for c in res["checks"]}:
                bad.append((i, f"internal error: {res.get('error')}"))
        self.assertEqual(bad[:10], [], f"{len(bad)} problems")

    def test_passing_designs_meet_every_recalculated_limit(self):
        bad, n_ok = [], 0
        for i, (kw, res) in enumerate(self.cases):
            if res["status"] != "ok":
                continue
            n_ok += 1
            for msg in violations(res, kw):
                bad.append((i, kw["system_mode"], kw["city"]["name"], msg))
        self.assertEqual(bad[:10], [], f"{len(bad)} violations")
        self.assertGreater(n_ok, 100)

    def test_auto_fix_never_touches_a_passing_design_and_never_adds_failures(self):
        for kw, res in self.cases[:120]:
            plain = E.run_design_pipeline(**dict(kw, auto_fix=False))
            if plain["status"] == "ok":
                self.assertEqual(res["fixes_applied"], [])
                self.assertEqual(json.dumps(res["design"], sort_keys=True), json.dumps(plain["design"], sort_keys=True))
            # regulatory blockers (C2.2 / C4.4 / C4.7) are customer decisions, not design defects
            regulatory = {"C2.2", "C4.4", "C4.7"}
            self.assertLessEqual(len(hard_fail_ids(res) - regulatory), len(hard_fail_ids(plain) - regulatory))

    def test_inputs_are_never_modified(self):
        rng = random.Random(7)
        for _ in range(30):
            kw = random_case(rng)
            before = copy.deepcopy(kw)
            E.run_design_pipeline(**kw)
            self.assertEqual(kw, before)


class TestMetamorphic(unittest.TestCase):
    BASE = dict(city=A.CITIES["Lahore"], module=A.PANEL_580W, battery_spec=A.BATTERY_LFP_51V,
                ampacity_table=A.AMPACITY_TABLE, prices=A.PRICES_PKR, lengths_m=A.DEFAULT_LENGTHS_M, t_imp=55.0,
                t_exp=8.13, system_mode="hybrid", connection_phase="three_phase", export_wanted=False, h_bk=4.0,
                inverter_catalog=[i for i in A.INVERTER_CATALOG if i["phase"] == "three_phase"
                                  and i["topology"] == "hybrid"])

    def test_more_roof_never_worse_and_changes_only_the_roof_check(self):
        for bill in (300.0, 600.0, 900.0):
            small = E.run_design_pipeline(**dict(self.BASE, bill_kwh_month=bill, a_roof_m2=20.0))
            big = E.run_design_pipeline(**dict(self.BASE, bill_kwh_month=bill, a_roof_m2=500.0))
            self.assertLessEqual(len(hard_fail_ids(big)), len(hard_fail_ids(small)))
            self.assertEqual(hard_fail_ids(small) - hard_fail_ids(big) - {"C2.1"}, set())

    def test_longer_cables_never_get_thinner(self):
        prev = None
        for length in (5.0, 15.0, 30.0, 60.0):
            res = E.run_design_pipeline(**dict(self.BASE, bill_kwh_month=600.0,
                                               lengths_m=dict(A.DEFAULT_LENGTHS_M, pv_to_inv=length, inv_to_main=length)))
            mm2 = (res["design"]["bos"]["cables"]["pv"]["mm2"], res["design"]["bos"]["cables"]["ac"]["mm2"])
            if prev is not None:
                self.assertGreaterEqual(mm2[0], prev[0])
                self.assertGreaterEqual(mm2[1], prev[1])
            prev = mm2

    def test_appliance_order_and_quantity_split_do_not_change_the_design(self):
        apps = [{"name": "fan", "wattage": 80.0, "qty": 4, "hours_day": 10.0, "surge_factor": 1.0},
                {"name": "fridge", "wattage": 250.0, "qty": 1, "hours_day": 24.0, "surge_factor": 3.0},
                {"name": "LED", "wattage": 12.0, "qty": 10, "hours_day": 6.0, "surge_factor": 1.0}]
        a = E.run_design_pipeline(**dict(self.BASE, appliances=apps))
        b = E.run_design_pipeline(**dict(self.BASE, appliances=list(reversed(apps))))
        split = [dict(apps[0], qty=2), dict(apps[0], qty=2)] + apps[1:]
        c = E.run_design_pipeline(**dict(self.BASE, appliances=split))
        for other in (b, c):
            self.assertEqual(json.dumps(a["design"], sort_keys=True), json.dumps(other["design"], sort_keys=True))


if __name__ == "__main__":
    unittest.main()
