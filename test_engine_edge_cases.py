"""
SolarSizer: engine edge cases (test_engine_edge_cases.py)
=========================================================
Physics, standards and design-rule checks on the real app catalogs (app.py) plus small synthetic fixtures.
Every expected value is worked out by hand from the formula it guards, never copied from the code's output.
Plain unittest, no network, no real date/time.  Run: python -m unittest test_engine_edge_cases
"""

import math
import unittest

import app as A
import solarsizer_engine as E
from catalog_fixture import LEGACY_INVERTER_CATALOG


def ap(name, w, qty=1, h=4.0, sf=1.0, bk=False):
    return {"name": name, "wattage": float(w), "qty": qty, "hours_day": float(h), "surge_factor": float(sf),
            "is_backup": bk}


def run(**kw):
    base = dict(city=A.CITIES["Lahore"], module=A.PANEL_580W, inverter_catalog=A.INVERTER_CATALOG,
                battery_spec=A.BATTERY_LFP_51V, ampacity_table=A.AMPACITY_TABLE, prices=A.PRICES_PKR,
                lengths_m=A.DEFAULT_LENGTHS_M, t_imp=55.0, t_exp=8.13, system_mode="hybrid",
                export_wanted=False, connection_phase="single_phase")
    base.update(kw)
    return E.run_design_pipeline(**base)


def tub(**kw):
    kw.setdefault("battery_spec", A.BATTERY_TUBULAR_12V)
    return run(prices=A.PRICES_PKR_TUBULAR, **kw)


def chk(res_or_checks, cid):
    checks = res_or_checks["checks"] if isinstance(res_or_checks, dict) else res_or_checks
    hits = [c for c in checks if c["id"] == cid]
    if len(hits) != 1:
        raise AssertionError(f"expected one {cid}, got {len(hits)}")
    return hits[0]


REGULATORY = {"C2.2", "C4.4", "C4.7"}


def hard_fails(res):
    return {c["id"] for c in res["checks"] if c["severity"] == "hard" and not c["passed"]}


def cat(phase, *topos, catalog=None):
    return [i for i in (catalog or A.INVERTER_CATALOG) if i["phase"] == phase and i["topology"] in topos]


# =============================================================================================== load model
class TestLoadModel(unittest.TestCase):
    """F1.2: k_c is a coincidence factor across loads; the peak is never below what physically runs together."""

    def test_peak_never_below_the_largest_single_appliance(self):
        r, _ = E.calc_load([ap("2 HP bore pump", 1500, 1, 6, 5.0)], None, None, h_bk=4, system_mode="off_grid")
        self.assertEqual(r["P_peak"], 1500.0)
        self.assertEqual(r["P_bk"], 1500.0)
        self.assertEqual(r["P_surge"], 7500.0)  # 5 x 1500: the pump starts at k_start x P
        r, _ = E.calc_load([ap("2 ton inverter AC", 2200, 1, 10, 1.5), ap("LED tube", 20, 4, 12)], None, None,
                           h_bk=4, system_mode="hybrid")
        self.assertEqual(r["P_peak"], 2200.0)

    def test_peak_never_below_loads_that_run_all_day(self):
        apps = [ap("inverter AC 1.5 ton", 1500, 3, 24.0, 1.5, True)]
        r, _ = E.calc_load(apps, None, None, h_bk=4, system_mode="hybrid")
        self.assertEqual(r["P_peak"], 4500.0)  # three units on 24 h are always on together
        self.assertGreaterEqual(r["P_peak"], r["E_day"] * 1000.0 / 24.0)

    def test_peak_never_below_average_power(self):
        apps = [ap("lamp", 100, 10, 24.0), ap("heater", 2000, 1, 0.5)]  # 24 h lamps: 1000 W; 0.7 x 3000 = 2100 W
        r, _ = E.calc_load(apps, None, None, h_bk=4, system_mode="hybrid")
        self.assertGreaterEqual(r["P_peak"], r["E_day"] * 1000.0 / 24.0)
        # bill-only: an old 1 kW sanction on 900 units/month (1250 W average) cannot cap the peak below 1250 W
        r, _ = E.calc_load(None, 900.0, None, system_mode="hybrid", sanctioned_load_kw=1.0)
        self.assertAlmostEqual(r["P_peak"], 1250.0, places=2)
        r, _ = E.calc_load(None, 600.0, None, system_mode="hybrid", sanctioned_load_kw=2.0)
        self.assertAlmostEqual(r["P_peak"], 2000.0, places=2)  # the sanction still caps above the average

    def test_flagged_backup_set_is_concurrent_and_raises_the_house_peak(self):
        apps = [ap("1.5 ton inverter AC", 1500, 1, 2, 1.5, True), ap("1 ton inverter AC", 1000, 1, 2, 1.5, True),
                ap("inverter fridge", 200, 1, 24, 1.5, True), ap("LED", 10, 2, 6, 1.0, False)]
        r, _ = E.calc_load(apps, None, None, h_bk=2, system_mode="hybrid")
        self.assertEqual(r["P_bk"], 2700.0)  # F1.4: P_bk = sum of the flagged set
        self.assertEqual(r["P_peak"], 2700.0)  # 0.7 x 2720 = 1904 W is raised to the backup set
        self.assertEqual(r["P_surge_bk"], 2700.0 + 0.5 * 1500.0)
        self.assertGreaterEqual(r["P_surge"], r["P_surge_bk"])

    def test_unflagging_an_item_never_raises_backup_power(self):
        apps = [ap("Inverter AC 1.5 ton", 1500, 1, 3, 1.0, True), ap("Inverter AC 1 ton", 1000, 1, 3, 1.0, True),
                ap("Lights", 20, 10, 5, 1.0, True), ap("Night bulb", 5, 1, 8, 1.0, True)]
        everything, _ = E.calc_load(apps, None, None, h_bk=3.0, system_mode="hybrid")
        self.assertEqual(everything["P_bk"], 2705.0)  # every item flagged: a concurrent set (k_c = 1)
        for i in range(len(apps)):
            fewer = [dict(a, is_backup=(a["is_backup"] and j != i)) for j, a in enumerate(apps)]
            r, _ = E.calc_load(fewer, None, None, h_bk=3.0, system_mode="hybrid")
            self.assertLessEqual(r["P_bk"], everything["P_bk"], apps[i]["name"])
        none, _ = E.calc_load([dict(a, is_backup=False) for a in apps], None, None, h_bk=3.0, system_mode="hybrid")
        self.assertEqual(none["P_bk"], none["P_peak"])  # nothing flagged on a hybrid: whole house, house diversity
        kw = dict(inverter_catalog=cat("single_phase", "hybrid"), h_bk=3.0)
        all_flagged = tub(appliances=apps, **kw)
        bulb_off = tub(appliances=[dict(a, is_backup=a["name"] != "Night bulb") for a in apps], **kw)
        self.assertLessEqual(bulb_off["design"]["battery"]["N_units"], all_flagged["design"]["battery"]["N_units"])
        self.assertLessEqual(bulb_off["design"]["inverter"]["p_rated_kw"], all_flagged["design"]["inverter"]["p_rated_kw"])

    def test_surge_formula_with_one_or_two_compressors(self):
        r, _ = E.calc_load([ap("1.5 ton fixed-speed AC", 1800, 1, 8, 5.0)], None, None, h_bk=4,
                           system_mode="hybrid")
        self.assertAlmostEqual(r["P_surge"], 9000.0, places=2)  # k_start x P
        r, _ = E.calc_load([ap("1.5 ton fixed AC", 1800, 2, 8, 5.0)], None, None, h_bk=4, system_mode="hybrid")
        self.assertAlmostEqual(r["P_surge"], 0.7 * 3600 + 4.3 * 1800, places=2)  # one start at a time

    def test_off_grid_ignores_the_sanctioned_load(self):
        r1, _ = E.calc_load(None, 400.0, None, h_bk=8.0, system_mode="off_grid")
        r2, _ = E.calc_load(None, 400.0, None, h_bk=8.0, system_mode="off_grid", sanctioned_load_kw=1.0)
        self.assertEqual(r1, r2)
        kw = dict(bill_kwh_month=400.0, h_bk=8.0, system_mode="off_grid", city=A.CITIES["Quetta"],
                  inverter_catalog=cat("single_phase", "hybrid", "off_grid"))
        self.assertEqual(run(**kw)["design"], run(sanctioned_load_kw=1.0, **kw)["design"])

    def test_tiny_load_never_uses_the_unknown_load_share(self):
        res = run(bill_kwh_month=0.001, city=A.CITIES["Karachi"])
        fin = res["design"]["financials"]
        self.assertLessEqual(fin["S_1"], 365.0 * (0.001 / 30.0) * 55.0 + 1.0)
        self.assertGreater(fin["model_inputs"]["e_day"], 0.0)


PANEL_700W = {"model": "700W N-Type Bifacial", "p_mp": 700.0, "v_oc": 52.0, "v_mp": 43.5, "i_sc": 17.0, "i_mp": 16.1,
              "beta_voc": -0.25, "beta_vmp": -0.29, "gamma_pmp": -0.30, "max_fuse_a": 30.0, "max_system_v": 1500.0,
              "area_m2": 3.10}
RISEN_445 = {"model": "Risen 445W", "p_mp": 445.0, "v_oc": 52.70, "v_mp": 43.90, "i_sc": 10.77, "i_mp": 10.15,
             "beta_voc": -0.29, "beta_vmp": -0.37, "gamma_pmp": -0.37, "max_fuse_a": 20.0, "max_system_v": 1500.0,
             "area_m2": round(2.178 * 0.996, 3)}
NITROX_5_SP5G = {"model": "Nitrox 5 kW SP-5G", "topology": "hybrid", "p_rated_kw": 5.0, "p_surge_w": 10000.0,
                 "phase": "single_phase", "v_sys": 48.0, "mppt_count": 2, "p_pv_max": 6500.0, "v_dc_max": 500.0,
                 "v_mppt_min": 125.0, "v_mppt_max": 425.0, "v_start": 125.0, "i_sc_max": 16.5, "i_mppt_max": 11.0,
                 "max_chg_curr_a": 120.0, "eta_inv": 0.965}
NITROX_6_27A = {"model": "Nitrox 6 kW 27 A", "topology": "hybrid", "p_rated_kw": 6.0, "p_surge_w": 12000.0,
                "phase": "single_phase", "v_sys": 48.0, "mppt_count": 2, "p_pv_max": 7800.0, "v_dc_max": 500.0,
                "v_mppt_min": 150.0, "v_mppt_max": 425.0, "v_start": 125.0, "i_sc_max": 27.0, "i_mppt_max": 18.0,
                "max_chg_curr_a": 135.0, "eta_inv": 0.965}


# =============================================================================================== PV sizing
class TestPVSizing(unittest.TestCase):
    LOAD20 = {"E_day": 20.0, "E_bk": 4.0, "P_peak": 2500.0, "P_surge": 3750.0, "P_bk": 1000.0, "P_surge_bk": 1500.0}

    def test_off_grid_winter_energy_is_a_hard_check(self):
        # Lahore off-grid, 445 W panels: 600 units, 12 h: the load needs ~9.8 kWp but no 1-phase unit of the legacy
        # catalog takes it (largest 7.80 kWp PV input)
        res = run(module=RISEN_445, system_mode="off_grid", bill_kwh_month=600.0, h_bk=12.0,
                  inverter_catalog=cat("single_phase", "hybrid", "off_grid", catalog=LEGACY_INVERTER_CATALOG))
        d = res["design"]
        c24 = chk(res, "C2.4")
        e_need = (d["load"]["E_day"] - d["load"]["E_bk"]) + d["load"]["E_bk"] / 0.92
        gen = d["strings"]["P_pv_real_final"] * 2.80 * 0.95
        self.assertAlmostEqual(c24["limit"], round(e_need, 2), places=2)
        self.assertAlmostEqual(c24["value"], round(gen, 2), places=2)
        self.assertEqual(c24["passed"], gen >= e_need)
        self.assertFalse(c24["passed"])
        self.assertNotEqual(res["status"], "ok")
        self.assertEqual(c24["severity"], "hard")
        # Positive twin: the real catalog has a 1-phase unit that takes the array (8 kW, 16 kWp PV input), so the
        # same load passes the winter check.
        res = run(module=RISEN_445, system_mode="off_grid", bill_kwh_month=600.0, h_bk=12.0,
                  inverter_catalog=cat("single_phase", "hybrid", "off_grid"))
        self.assertEqual(res["design"]["inverter"]["selected_model"], "GoodWe GW8000-ES-C10")
        self.assertTrue(chk(res, "C2.4")["passed"])
        self.assertEqual(res["status"], "ok")

    def test_winter_check_is_info_on_grid_modes(self):
        res = run(bill_kwh_month=600.0, h_bk=4.0)
        self.assertEqual(chk(res, "C2.4")["severity"], "info")

    def test_too_big_array_advice_names_the_size_the_load_needs(self):
        # Legacy catalog: no unit takes the 20.9 kWp this load needs (largest PV input 13 kWp).
        res = tub(bill_kwh_month=1360.0, h_bk=6.0, system_mode="off_grid", city=A.CITIES["Islamabad"],
                  inverter_catalog=LEGACY_INVERTER_CATALOG)
        self.assertEqual(res["status"], "hard_fail")
        need_kwp = res["design"]["pv"]["P_pv"]
        self.assertGreater(need_kwp, res["design"]["strings"]["P_pv_real_final"])
        import re
        for cid in ("C2.4", "C4.3"):
            fix = chk(res, cid)["fix"] or ""
            named = [float(x) for x in re.findall(r"array \((\d+(?:\.\d+)?) kWp\)", fix)]
            if named:
                self.assertAlmostEqual(named[0], need_kwp, delta=0.01)
        named = re.findall(r"array \((\d+(?:\.\d+)?) kWp\)", chk(res, "C2.4")["fix"] or "")
        self.assertTrue(named, chk(res, "C2.4")["fix"])

    def test_explicit_roof_factor_is_honoured(self):
        pv, _ = E.size_pv_array(self.LOAD20, A.CITIES["Lahore"], A.PANEL_580W, "hybrid", "LFP", k_tilt=1.05)
        self.assertAlmostEqual(pv["A_need"], round(1.05 * 9 * 2.58, 2))
        pv, _ = E.size_pv_array(self.LOAD20, A.CITIES["Lahore"], A.PANEL_580W, "hybrid", "LFP")
        self.assertAlmostEqual(pv["A_need"], round(1.63 * 9 * 2.58, 2))  # the city's row-spacing factor
        res = run(bill_kwh_month=600.0, h_bk=4.0, k_tilt=1.05)
        self.assertEqual(res["design"]["pv"]["k_area"], 1.05)

    def test_offset_factor_must_be_positive(self):
        with self.assertRaises(ValueError):
            E.size_pv_array(self.LOAD20, A.CITIES["Lahore"], A.PANEL_580W, "hybrid", "LFP", f_off=0.0)
        res = run(bill_kwh_month=600.0, h_bk=4.0, f_off=0.0)
        self.assertEqual(res["status"], "needs_input")
        self.assertTrue(any(m.startswith("f_off") for m in res["missing_inputs"]))


# =============================================================================================== inverter selection
class TestInverterSelection(unittest.TestCase):
    def test_a_larger_catalog_never_gives_a_worse_result(self):
        kw = dict(city=A.CITIES["Islamabad"], bill_kwh_month=300.0)
        alone = run(inverter_catalog=[NITROX_6_27A], **kw)
        both = run(inverter_catalog=[NITROX_5_SP5G, NITROX_6_27A], **kw)
        self.assertEqual(alone["status"], "ok", hard_fails(alone))
        # the 5 kW unit's 16.5 A MPPT input fails C3.4 with 14.2 A panels (1.25 x 14.2 = 17.75 A): next model
        self.assertEqual(both["status"], "ok", hard_fails(both))
        self.assertEqual(both["design"]["inverter"]["model"], NITROX_6_27A["model"])
        self.assertTrue(any("C3.4" in f["check_id"] for f in both["fixes_applied"]), both["fixes_applied"])

    def test_auto_fix_never_returns_more_hard_failures(self):
        for city in ("Quetta", "Lahore", "Karachi"):
            for bill in (300.0, 750.0, 1200.0):
                kw = dict(city=A.CITIES[city], bill_kwh_month=bill, connection_phase="three_phase",
                          sanctioned_load_kw=10.0, export_wanted=True, a_roof_m2=80.0, h_bk=4.0, t_exp=22.0,
                          forced_n_s=10)
                # regulatory blockers (C2.2 / C4.4 / C4.7) are customer decisions, not design defects
                without = len(hard_fails(run(auto_fix=False, **kw)) - REGULATORY)
                with_fix = run(auto_fix=True, **kw)
                self.assertLessEqual(len(hard_fails(with_fix) - REGULATORY), without,
                                     (city, bill, with_fix["fixes_applied"]))

    def test_a_decision_after_an_auto_fix_is_still_asked(self):
        # 1-phase net billing: the strung array outgrows the 5 kW unit; the next unit (6 kW) breaks the 5 kW
        # single-phase export limit. That is a customer decision (needs_input, C4.7), not a worse design.
        res = run(city=A.CITIES["Quetta"], bill_kwh_month=900.0, export_wanted=True, sanctioned_load_kw=5.0,
                  a_roof_m2=80.0, t_exp=22.0)
        self.assertEqual((res["status"], res["primary_blocker"]), ("needs_input", "C4.7"))

    def test_last_resort_selection_keeps_the_surge_rating(self):
        catalog = [A.INVERTER_CATALOG[1], A.INVERTER_CATALOG[4]]  # 5 kW 1-ph (10 kW surge), 10 kW 3-ph (20 kW)
        load = {"E_day": 15.0, "P_peak": 2500.0, "P_surge": 11500.0, "P_bk": 2500.0, "E_bk": 5.0,
                "P_surge_bk": 11500.0}
        inv, checks = E.select_inverter(load, {"P_pv_real": 3.48, "N_mod": 6}, catalog, "frequent_outages", True,
                                        False, "single_phase")
        self.assertEqual(inv["p_rated_kw"], 10.0)
        self.assertTrue(chk(checks, "C4.2")["passed"])
        self.assertFalse(chk(checks, "C4.8")["passed"])  # honest: no 1-phase unit can start this load

    def test_last_resort_selection_keeps_the_battery_bus(self):
        base = A.INVERTER_CATALOG[3]  # 6 kW 48 V 1-phase hybrid
        catalog = [dict(base, model="5 kW 1-ph 48 V", p_rated_kw=5.0, p_surge_w=6000.0),
                   dict(base, model="4 kW 3-ph 24 V", p_rated_kw=4.0, p_surge_w=9000.0, phase="three_phase", v_sys=24.0),
                   dict(base, model="6 kW 3-ph 48 V", p_surge_w=12000.0, phase="three_phase")]
        load = {"E_day": 15.0, "P_peak": 3000.0, "P_surge": 8000.0, "P_bk": 3000.0, "E_bk": 4.0,
                "P_surge_bk": 8000.0}
        inv, checks = E.select_inverter(load, {"P_pv_real": 3.0}, catalog, "frequent_outages", True, False,
                                        "single_phase", battery_v_nom=51.2)
        # the same-phase unit cannot start the load; the 24 V unit cannot take a 51.2 V battery
        self.assertEqual(inv["model"], "6 kW 3-ph 48 V")
        self.assertTrue(chk(checks, "C4.6")["passed"])


# =============================================================================================== strings
class TestStrings(unittest.TestCase):
    def test_cold_voc_fix_trims_a_one_mppt_string(self):
        res = tub(city=A.CITIES["Quetta"], inverter_catalog=[A.INVERTER_CATALOG[0]], bill_kwh_month=400.0,
                  forced_n_s=9, forced_n_strings=1)
        s = res["design"]["strings"]
        self.assertTrue(chk(res, "C3.1")["passed"], res["fixes_applied"])
        # 1 MPPT taking one 580 W string; cold Voc 57.1 V/panel on 500 V -> 8S max; 4000 W PV input -> 6 panels
        self.assertEqual((s["N_strings"], s["N_s"]), (1, 6))
        self.assertLessEqual(s["P_pv_real_final"] * 1000.0, A.INVERTER_CATALOG[0]["p_pv_max"])

    def test_cold_voc_fix_never_exceeds_the_pv_input(self):
        res = run(city=A.CITIES["Quetta"], module=PANEL_700W, inverter_catalog=[A.INVERTER_CATALOG[1]],
                  bill_kwh_month=750.0, forced_n_s=9, forced_n_strings=1)
        self.assertEqual(res["status"], "ok", hard_fails(res))
        s = res["design"]["strings"]
        self.assertLessEqual(s["P_pv_real_final"] * 1000.0, 6500.0)  # 2 x 5S = 7.0 kW would exceed it
        self.assertEqual(s["N_mod_final"], 8)

    def test_cold_voc_fix_respects_the_roof(self):
        quetta = dict(city=A.CITIES["Quetta"], inverter_catalog=[A.INVERTER_CATALOG[1]], bill_kwh_month=750.0,
                      sanctioned_load_kw=5.0)
        roof = 36.7  # 9 panels need 1.56 x 9 x 2.58 = 36.2 m2; the 2 x 5S fix (10 panels) needs 40.2 m2
        res = run(a_roof_m2=roof, forced_n_s=9, forced_n_strings=1, **quetta)
        self.assertEqual(res["status"], "ok", hard_fails(res))
        self.assertLessEqual(res["design"]["pv"]["A_need"], roof)
        self.assertEqual(res["design"]["strings"]["N_mod_final"], 8)


# =============================================================================================== protection
class TestProtection(unittest.TestCase):
    STR = {"N_s": 10, "N_strings": 2, "N_p_per_mppt": 1, "V_mp_stc_str": 433.0, "V_mp_hot_str": 370.0,
           "V_oc_max_str": 570.0, "k_bif": 1.0}

    def _bos(self, **over):
        strings = dict(self.STR, **over)
        return E.size_cables_and_protection(strings, A.PANEL_580W, A.INVERTER_CATALOG[4], None, A.DEFAULT_LENGTHS_M,
                                            A.AMPACITY_TABLE)

    def test_one_isolator_and_spd_per_active_mppt(self):
        r, _ = self._bos()
        iso, spd = r["protection"]["pv_isolator"], r["protection"]["pv_spd"]
        self.assertEqual((iso["poles"], iso["units"], iso["poles_total"], spd["units"]), (2, 2, 4, 2))
        r, _ = self._bos(N_strings=1)
        self.assertEqual(r["protection"]["pv_isolator"]["poles_total"], 2)

    def test_standard_dc_classes_with_spd_headroom(self):
        for v_oc, tier in ((500.0, 600), (570.0, 1000), (909.0, 1000), (1180.0, 1500)):
            r, c = self._bos(V_oc_max_str=v_oc)
            self.assertEqual(r["protection"]["pv_spd"]["ucpv_v"], tier, v_oc)
            self.assertGreaterEqual(tier, 1.1 * v_oc)
            self.assertTrue(chk(c, "C6.3")["passed"])
        _, c = self._bos(V_oc_max_str=1400.0)  # 1.1 x 1400 = 1540 V: no standard PV class
        self.assertFalse(chk(c, "C6.3")["passed"])

    def test_cable_ambient_within_earthly_limits(self):
        for bad in (-41.0, 70.0, float("nan")):
            with self.assertRaises(ValueError):
                E.size_cables_and_protection(self.STR, A.PANEL_580W, A.INVERTER_CATALOG[4], None,
                                             A.DEFAULT_LENGTHS_M, A.AMPACITY_TABLE, ambient_c=bad)
        E.size_cables_and_protection(self.STR, A.PANEL_580W, A.INVERTER_CATALOG[4], None, A.DEFAULT_LENGTHS_M,
                                     A.AMPACITY_TABLE, ambient_c=-40.0)

    def test_no_grid_hours_means_no_grid_charging(self):
        res = run(bill_kwh_month=600.0, h_bk=4.0, h_grid=0.0, use_case="maximize_backup",
                  inverter_catalog=[A.INVERTER_CATALOG[5]], city=A.CITIES["Lahore"])
        self.assertEqual(res["design"]["settings"]["max_ac_chg_curr_a"], 0.0)
        res = run(bill_kwh_month=600.0, h_bk=4.0, h_grid=0.0, use_case="maximize_backup",
                  connection_phase="three_phase")
        self.assertEqual(res["design"]["settings"]["max_ac_chg_curr_a"], 0.0)


VOLT_24, NITROX_5, VOLT_48 = A.INVERTER_CATALOG[0], A.INVERTER_CATALOG[1], A.INVERTER_CATALOG[5]
AGM = dict(A.BATTERY_TUBULAR_12V, chemistry="AGM", max_c_ch=0.15)


def card(inv_row, spec, use_case="minimize_bill", p=2000.0, e_bk=3.0, system_mode="hybrid", **kw):
    inv = dict(inv_row, P_peak_served=p)
    load = {"E_day": 12.0, "E_bk": e_bk, "P_peak": p, "P_bk": p}
    bat, c5 = E.size_battery(load, inv, spec, A.CITIES["Karachi"])
    st, c8 = E.build_inverter_settings(inv, bat, use_case, kw.pop("export_approved", False),
                                       system_mode=system_mode, **kw)
    return bat, c5, st, c8


def pmap(st, prog):
    pm = st["voltronic_program_map"]
    return pm[next(k for k in pm if k.startswith(f"Prog {prog:02d} "))]


def volts(text):
    return float(text.split(" V")[0])


# =============================================================================================== battery
class TestBattery(unittest.TestCase):
    def test_lfp_blocks_in_series_on_24_and_48_v_buses(self):
        for v_nom, inv, n_ser in ((12.8, VOLT_48, 4), (25.6, VOLT_48, 2), (12.8, VOLT_24, 2), (48.0, VOLT_48, 1)):
            bat, _, _, _ = card(inv, dict(A.BATTERY_LFP_51V, v_nom=v_nom), p=1500.0)
            self.assertEqual(bat["N_series"], n_ser, v_nom)
            self.assertAlmostEqual(bat["V_bank_nom"], n_ser * v_nom)
        res = run(inverter_catalog=[VOLT_24], battery_spec=dict(A.BATTERY_LFP_51V, v_nom=12.8), bill_kwh_month=300.0)
        self.assertNotIn("PIPELINE", {c["id"] for c in res["checks"]})
        self.assertEqual(res["design"]["battery"]["V_bank_nom"], 25.6)

    def test_bus_mismatch_is_a_clean_check_failure_with_a_design(self):
        res = run(inverter_catalog=[VOLT_24], bill_kwh_month=300.0)  # 51.2 V LFP module on a 24 V bus
        self.assertEqual(res["status"], "hard_fail")
        self.assertNotIn("PIPELINE", {c["id"] for c in res["checks"]})
        c46 = chk(res, "C4.6")
        self.assertFalse(c46["passed"])
        self.assertIn("51.2 V battery cannot be wired", c46["message"])
        self.assertIsNotNone(res["design"])
        quetta = "Quetta Home — 5 kW Voltronic / Veyron (Prog Map Demo)"
        lahore = "Lahore Home — 10 kW 3-Phase Hybrid with LFP"
        for preset, inv, expect in ((quetta, VOLT_24, "C4.6"), (quetta, A.INVERTER_CATALOG[2], "C4.5"),
                                    (lahore, A.INVERTER_CATALOG[2], "C4.5")):
            r = A.run_preset(preset, inverter_override=inv)
            self.assertNotIn("PIPELINE", {c["id"] for c in r["checks"]}, (preset, inv["model"]))
            self.assertIn(expect, hard_fails(r), (preset, inv["model"]))
        # the Lahore preset exports: a non-exporting 24 V unit is refused before sizing
        r = A.run_preset(lahore, inverter_override=VOLT_24)
        self.assertEqual(r["status"], "needs_input")

    def test_discharge_current_at_the_programmed_cutoff(self):
        for inv, spec, v_cut in ((VOLT_48, A.BATTERY_TUBULAR_12V, 46.0), (VOLT_24, A.BATTERY_TUBULAR_12V, 23.0),
                                 (VOLT_48, AGM, 44.0), (VOLT_48, A.BATTERY_LFP_51V, 48.0)):
            bat, _, st, _ = card(inv, spec, use_case="maximize_backup", p=1500.0)
            self.assertEqual(bat["V_batt_min"], v_cut, spec["chemistry"])
            self.assertEqual(st["low_dc_cutoff_v"], v_cut, spec["chemistry"])
        # 3400 W served on 48 V: 3400 / (46.0 x 0.95) = 77.8 A <= 2 strings x 0.20 C x 200 Ah = 80 A
        bat, _ = E.size_battery({"E_day": 10.0, "E_bk": 0.5, "P_peak": 3400.0, "P_bk": 3400.0},
                                dict(VOLT_48, P_peak_served=3400.0), A.BATTERY_TUBULAR_12V, A.CITIES["Karachi"])
        self.assertEqual(bat["N_par"], 2)

    def test_bms_rating_lifts_the_default_lfp_c_rate(self):
        spec = {k: v for k, v in A.BATTERY_LFP_51V.items() if k != "max_c_dis"}
        spec["bms_max_dis_a"] = 100.0
        bat, c = E.size_battery({"E_day": 10.0, "E_bk": 0.5, "P_peak": 4000.0, "P_bk": 4000.0},
                                dict(VOLT_48, P_peak_served=4000.0), spec, A.CITIES["Lahore"])
        self.assertAlmostEqual(bat["I_dis"], 4000.0 / (48.0 * 0.95), places=2)  # 87.7 A on one 100 A module
        self.assertEqual(bat["N_par"], 1)
        self.assertTrue(chk(c, "C5.1")["passed"])
        spec["bms_max_dis_a"] = 30.0  # a weaker BMS does not lower the C-rate default; C5.2 governs it
        bat, c = E.size_battery({"E_day": 10.0, "E_bk": 0.5, "P_peak": 1000.0, "P_bk": 1000.0},
                                dict(VOLT_48, P_peak_served=1000.0), spec, A.CITIES["Lahore"])
        self.assertEqual(bat["N_par"], 1)

    def test_recharge_judged_on_the_programmed_charge_current(self):
        # 4 x 150 Ah tubular on the 48 V Axpert: battery allows 15 A, Prog 02 has 10 A steps -> 10 A.
        # Needed: 1950 Wh / (48 x 0.95 x 0.80 x 5 h) = 10.69 A > 10 A.
        res = tub(inverter_catalog=[VOLT_48], city=A.CITIES["Karachi"], battery_spec=dict(
            A.BATTERY_TUBULAR_12V, c_ah=150.0), appliances=[ap("lights and fans", 650, 1, 3.0, 1.0, True),
                                                           ap("other", 200, 1, 2.0)], h_bk=3.0,
                  use_case="maximize_backup", forced_n_par=1, auto_fix=False)
        d = res["design"]
        self.assertEqual(d["settings"]["max_chg_curr_a"], 10.0)
        self.assertAlmostEqual(d["battery"]["I_ch_need"], 1950.0 / (48 * 0.95 * 0.80 * 5.0), places=2)
        c54 = chk(res, "C5.4")
        self.assertFalse(c54["passed"])
        self.assertEqual(c54["limit"], 10.0)
        self.assertIn("Prog 02", c54["message"])

    def test_stage_5_recharge_check_uses_the_axpert_charge_step(self):
        inv = dict(VOLT_48, P_peak_served=1000.0)
        bat, c5 = E.size_battery({"E_day": 10.0, "E_bk": 1.95, "P_peak": 1000.0, "P_bk": 1000.0}, inv,
                                 dict(A.BATTERY_TUBULAR_12V, c_ah=150.0), A.CITIES["Karachi"])
        self.assertEqual(bat["I_ch_set"], 15.0)   # 0.10 C x 150 Ah
        self.assertEqual(chk(c5, "C5.4")["limit"], 10.0)  # what Prog 02 can be set to
        self.assertFalse(chk(c5, "C5.4")["passed"])

    def test_energy_reserve_judged_on_the_unrounded_requirement(self):
        res = tub(city=A.CITIES["Quetta"], connection_phase="three_phase", bill_kwh_month=401.0, h_bk=12.0,
                  forced_n_par=2, auto_fix=False, inverter_catalog=cat("three_phase", "hybrid"))
        c56 = chk(res, "C5.6")
        b = res["design"]["battery"]
        self.assertEqual(c56["passed"], b["E_batt_real"] >= b["E_batt"])
        self.assertFalse(c56["passed"] and c56["value"] < c56["limit"], c56["message"])

    def test_battery_fix_names_the_failed_check(self):
        kw = dict(city=A.CITIES["Karachi"], inverter_catalog=[NITROX_5], h_bk=12.0, forced_n_par=1,
                  appliances=[ap("Fans and lights", 300, 1, 12.0, 1.0, True)])
        base = run(auto_fix=False, **kw)
        self.assertEqual(hard_fails(base), {"C5.6"})
        res = run(**kw)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["fixes_applied"][0]["check_id"], "C5.6")

    def test_battery_fix_does_not_survive_a_bus_change(self):
        # forced 2 strings; the 24 V unit needs 3, then the 48 V unit is selected, where 2 strings pass
        six_48 = A.INVERTER_CATALOG[3]
        kw = dict(city=A.CITIES["Multan"], inverter_catalog=[VOLT_24, six_48], bill_kwh_month=460.0, h_bk=1.0,
                  forced_n_s=11, forced_n_par=2)
        res = tub(**kw)
        self.assertEqual(res["status"], "ok", hard_fails(res))
        self.assertEqual(res["design"]["inverter"]["model"], six_48["model"])
        self.assertEqual(res["design"]["battery"]["N_units"], 8)  # 4S2P on 48 V
        logged = [f for f in res["fixes_applied"] if f["check_id"].startswith("C5")]
        self.assertTrue(all(f["new_units"] == 8 for f in logged), logged)

    def test_datasheet_round_trip_efficiency_reaches_stages_2_and_7(self):
        spec = dict(A.BATTERY_LFP_51V, eta_rt=0.85)
        res = run(battery_spec=spec, bill_kwh_month=600.0, h_bk=4.0, connection_phase="three_phase")
        d = res["design"]
        self.assertEqual(d["battery"]["eta_rt"], 0.85)
        bat = d["battery"]
        usable = bat["E_batt_real"] * bat["dod"] * bat["eta_dis"] * d["inverter"]["eta_inv"]
        shift = min(usable, 0.60 * 20.0)
        self.assertAlmostEqual(d["pv"]["E_target"], 8.0 + shift / 0.85, places=2)

    def test_off_grid_recharge_check_uses_the_winter_yield(self):
        res = run(system_mode="off_grid", bill_kwh_month=450.0, h_bk=10.0, city=A.CITIES["Lahore"],
                  inverter_catalog=cat("single_phase", "hybrid", "off_grid"))
        d = res["design"]
        e_gen_winter = d["strings"]["P_pv_real_final"] * 2.80 * 0.95
        surplus = e_gen_winter - (d["load"]["E_day"] - d["load"]["E_bk"])
        self.assertAlmostEqual(chk(res, "C5.5")["value"], round(surplus, 2), places=2)


# =============================================================================================== settings card
class TestSettingsCard(unittest.TestCase):
    def test_prog_12_13_follow_the_inverter_bus(self):
        _, _, st, c8 = card(VOLT_48, dict(A.BATTERY_LFP_51V, v_nom=48.0, c_ah=74.0))  # 15S pack on a 48 V model
        v12, v13 = volts(pmap(st, 12)), volts(pmap(st, 13))
        self.assertTrue(44.0 <= v12 <= 51.0 and v12 == int(v12), v12)
        self.assertTrue(48.0 <= v13 <= 58.0 and v13 == int(v13), v13)
        self.assertEqual(v12, 47.0)  # 51 V x 15 / 16 = 47.8 V, rounded down; 45.0 V cutoff + 2 V = 47 V
        self.assertTrue(all(c["passed"] for c in c8 if c["severity"] == "hard"))

    def test_back_to_grid_clears_the_low_battery_warning(self):
        for inv, margin in ((VOLT_48, 2.0), (VOLT_24, 1.0)):
            for spec in (A.BATTERY_TUBULAR_12V, AGM, A.BATTERY_LFP_51V if inv is VOLT_48 else
                         dict(A.BATTERY_LFP_51V, v_nom=25.6)):
                _, _, st, _ = card(inv, spec, use_case="maximize_backup", p=1500.0)
                self.assertGreaterEqual(st["back_to_grid_v"], st["low_dc_cutoff_v"] + margin, spec["chemistry"])
                self.assertGreater(st["back_to_batt_v"], st["back_to_grid_v"])
        _, _, st, _ = card(VOLT_48, A.BATTERY_TUBULAR_12V, use_case="maximize_backup")
        self.assertEqual((st["low_dc_cutoff_v"], st["back_to_grid_v"]), (46.0, 48.0))
        _, _, st, _ = card(VOLT_24, A.BATTERY_TUBULAR_12V, use_case="maximize_backup", p=1500.0)
        self.assertEqual((st["low_dc_cutoff_v"], st["back_to_grid_v"]), (23.0, 24.0))

    def test_charge_and_cutoff_voltages_in_tenth_volt_steps(self):
        for spec in (dict(A.BATTERY_LFP_51V, v_bulk_cell=3.55, v_float_cell=3.42),
                     dict(A.BATTERY_LFP_51V, v_nom=48.0, c_ah=74.0)):
            _, _, st, c8 = card(VOLT_48, spec)
            for prog in (26, 27, 29):
                v = volts(pmap(st, prog))
                self.assertAlmostEqual(v * 10.0, round(v * 10.0), places=6)
            self.assertLess(st["float_chg_v"], st["bulk_chg_v"])
            self.assertTrue(chk(c8, "C8.2")["passed"])
        _, _, st, _ = card(VOLT_48, dict(A.BATTERY_LFP_51V, v_float_cell=3.42))
        self.assertEqual(st["float_chg_v"], 54.7)  # 16 x 3.42 = 54.72 V

    def test_invalid_datasheet_float_above_bulk_still_fails(self):
        _, _, st, c8 = card(VOLT_48, dict(A.BATTERY_LFP_51V, v_bulk_cell=3.40, v_float_cell=3.50))
        self.assertFalse(chk(c8, "C8.2")["passed"])
        _, _, st, c8 = card(VOLT_48, dict(A.BATTERY_LFP_51V, v_bulk_cell=3.70))  # 59.2 V: above 58.4 V
        self.assertFalse(chk(c8, "C8.2")["passed"])

    def test_solar_first_points_also_listed_for_callers(self):
        _, _, st, _ = card(VOLT_48, A.BATTERY_TUBULAR_12V, use_case="maximize_backup")
        self.assertEqual(st["transfer_points_if_sbu"], {"back_to_grid_v": 48.0, "back_to_batt_v": 53.0})
        _, _, st, _ = card(VOLT_48, A.BATTERY_LFP_51V)
        self.assertIsNone(st["transfer_points_if_sbu"])

    def test_bms_mode_prints_state_of_charge_points(self):
        _, _, st, c8 = card(VOLT_48, A.BATTERY_LFP_51V, bms_comms=True)
        self.assertEqual(pmap(st, 5), "LIB")
        self.assertEqual(pmap(st, 12), "25 % SOC")
        self.assertEqual(pmap(st, 13), "80 % SOC")
        self.assertEqual((st["back_to_grid_soc_pct"], st["back_to_batt_soc_pct"]), (25, 80))
        self.assertIsNone(st["back_to_grid_v"])
        self.assertIn("% SOC", chk(c8, "C8.1")["message"])

    def test_solar_first_prints_the_transfer_points_with_a_note(self):
        _, _, st, _ = card(VOLT_48, A.BATTERY_TUBULAR_12V, use_case="minimize_bill")
        self.assertEqual(st["output_source_priority"], "SUB")
        self.assertEqual(pmap(st, 12), "48.0 V (applies in SBU / solar-first)")
        self.assertTrue(st["transfer_points_active"])
        _, _, st, _ = card(VOLT_48, A.BATTERY_LFP_51V, use_case="minimize_bill")
        self.assertEqual(pmap(st, 12), "51.0 V")  # SBU: no note needed

    def test_off_grid_never_exports(self):
        for inv in (VOLT_48, NITROX_5):
            _, _, st, c8 = card(inv, A.BATTERY_LFP_51V, system_mode="off_grid", export_approved=True,
                                approved_kw=5.0)
            self.assertEqual(st["export_power_limit_w"], 0, inv["model"])
            self.assertIn("export = 0 W", chk(c8, "C8.5")["message"])
            if not st["voltronic_program_map"]:
                self.assertEqual(st["settings_card"]["recommended_values"]["export_power_limit_w"], 0)

    def test_generic_card_follows_bms_and_label_keys(self):
        _, _, st, _ = card(NITROX_5, A.BATTERY_LFP_51V, bms_comms=True)
        rec = st["settings_card"]["recommended_values"]
        for key in ("bulk_chg_v", "float_chg_v", "low_dc_cutoff_v"):
            self.assertEqual(rec[key], "Set by BMS")
        from quote_pdf import GENERIC_PARAM_LABELS
        self.assertEqual(set(rec) - set(GENERIC_PARAM_LABELS), set())
        self.assertEqual(set(rec) - set(A.GENERIC_PARAM_LABELS), set())
        _, _, st, _ = card(NITROX_5, A.BATTERY_LFP_51V)
        self.assertEqual(st["settings_card"]["recommended_values"]["bulk_chg_v"], 56.0)

    def test_app_prices_any_lead_acid_as_lead_acid(self):
        for chem in ("lead_acid", "tubular", "TUBULAR", "AGM"):
            r = A.run_preset("Lahore Home — 10 kW 3-Phase Hybrid with LFP",
                             battery_override=dict(A.BATTERY_TUBULAR_12V, chemistry=chem))
            row = r["design"]["financials"]["capex_breakdown"]["battery"]
            self.assertEqual(row["low"], row["qty"] * 52000, chem)


# =============================================================================================== financials
class TestFinancials(unittest.TestCase):
    def test_irr_is_the_unique_non_negative_root(self):
        irr = E._irr_bisection
        self.assertEqual(irr([-1000.0, 1100.0]), 10.0)                    # 1100 / 1.10 = 1000
        self.assertEqual(irr([-1000.0, 600.0, 600.0]), 13.1)              # 600/1.1307 + 600/1.1307^2 = 1000
        self.assertEqual(irr([-1000.0, 500.0, 500.0]), 0.0)               # money just comes back
        self.assertIsNone(irr([-1000.0, 400.0, 400.0]))                   # never comes back: no root >= 0
        self.assertIsNone(irr([-1000.0, 3600.0, -4310.0, 1716.0]))        # roots at 10 %, 20 % and 30 %
        # a replacement pulls the cumulative cash back under zero once, yet NPV has a single root (16.9 %)
        self.assertEqual(irr([-1000.0, 600.0, 600.0, -400.0, 300.0, 300.0]), 16.9)
        # a replacement year in the middle does not hide a unique rate
        flows = [-1000.0] + [300.0] * 5 + [-200.0] + [300.0] * 5
        r = irr(flows) / 100.0
        npv = lambda rate: sum(cf / (1.0 + rate) ** t for t, cf in enumerate(flows))  # noqa: E731
        self.assertGreater(npv(r - 0.001), 0.0)
        self.assertLess(npv(r + 0.001), 0.0)

    def test_irr_reported_for_designs_whose_cashflow_dips_below_zero_in_a_replacement_year(self):
        res = run(bill_kwh_month=1050.0, h_bk=4.0, connection_phase="three_phase", export_wanted=True,
                  sanctioned_load_kw=12.0, battery_spec=A.BATTERY_TUBULAR_12V, prices=A.PRICES_PKR_TUBULAR)
        fin = res["design"]["financials"]
        self.assertIsNotNone(fin["PB_escalated"])
        self.assertIsNotNone(fin["IRR"])
        self.assertGreater(fin["IRR"], 0.0)


# =============================================================================================== battery daily shift
class TestBatteryShift(unittest.TestCase):
    """The savings may only credit an evening battery shift when the settings card really cycles the battery every
    day (SBU / off-grid). Under SUB (utility first) the battery stays full for outages and shifts nothing."""

    def test_rule_follows_the_output_priority(self):
        self.assertTrue(E.battery_cycles_daily("hybrid", "minimize_bill", "LFP"))
        self.assertTrue(E.battery_cycles_daily("off_grid", "maximize_backup", "lead_acid"))
        self.assertFalse(E.battery_cycles_daily("hybrid", "minimize_bill", "lead_acid"))
        self.assertFalse(E.battery_cycles_daily("hybrid", "minimize_bill", "tubular"))
        self.assertFalse(E.battery_cycles_daily("hybrid", "maximize_backup", "LFP"))

    def test_grid_tied_lead_acid_savings_count_only_daytime_use(self):
        res = tub(bill_kwh_month=1050.0, h_bk=4.0, connection_phase="three_phase", export_wanted=True,
                  sanctioned_load_kw=12.0)
        self.assertEqual(res["status"], "ok", hard_fails(res))
        d = res["design"]
        self.assertEqual(d["settings"]["output_source_priority"], "SUB")
        fin = d["financials"]
        self.assertIs(fin["model_inputs"]["battery_cycles_daily"], False)
        g = d["pv"]["E_yr_1"]
        direct = min(g / 365.0, 0.40 * 35.0) * 365.0  # f_day x E_day, no battery shift
        exported = g - direct
        om = max(12000.0, 0.01 * (0.5 * (fin["C_cap_low"] + fin["C_cap_high"]) - 160000.0))
        self.assertAlmostEqual(fin["S_1"], round(direct * 55.0 + exported * 8.13 - om), delta=1.0)

    def test_lfp_minimise_bill_keeps_the_shift(self):
        res = run(bill_kwh_month=1050.0, h_bk=4.0, connection_phase="three_phase", export_wanted=True,
                  sanctioned_load_kw=12.0)
        d = res["design"]
        self.assertEqual(d["settings"]["output_source_priority"], "SBU")
        self.assertIs(d["financials"]["model_inputs"]["battery_cycles_daily"], True)
        lead = tub(bill_kwh_month=1050.0, h_bk=4.0, connection_phase="three_phase", export_wanted=True,
                   sanctioned_load_kw=12.0)
        share_lfp = d["financials"]["self_consumption_share"]
        share_lead = lead["design"]["financials"]["self_consumption_share"]
        self.assertGreater(share_lfp, share_lead)

    def test_quote_repricing_reuses_the_same_battery_rule(self):
        res = tub(bill_kwh_month=1050.0, h_bk=4.0, connection_phase="three_phase", export_wanted=True,
                  sanctioned_load_kw=12.0)
        d = res["design"]
        fin = d["financials"]
        prices = {k: (v, v) for k, v in {"panel_unit": 19750, "inverter": 310000, "battery_unit": 57000,
                                          "structure_per_kwp": 14000, "bos_lump": 80000, "labour": 55000,
                                          "net_meter": 160000}.items()}
        new_fin, _ = E.calc_cost_and_payback(d["strings"], d["inverter"], d["battery"], d["bos"],
                                             dict(prices, as_of_date="2026-12-17"), **fin["model_inputs"])
        self.assertEqual(new_fin["self_consumption_share"], fin["self_consumption_share"])

    def test_direct_call_without_cycling_equals_no_battery_self_use(self):
        res = run(bill_kwh_month=600.0, h_bk=4.0, connection_phase="three_phase", export_wanted=True,
                  sanctioned_load_kw=12.0)
        d = res["design"]
        inputs = dict(d["financials"]["model_inputs"], battery_cycles_daily=False)
        f_off, _ = E.calc_cost_and_payback(d["strings"], d["inverter"], d["battery"], d["bos"], A.PRICES_PKR,
                                           **inputs)
        f_none, _ = E.calc_cost_and_payback(d["strings"], d["inverter"], None, d["bos"], A.PRICES_PKR, **inputs)
        self.assertEqual(f_off["self_consumption_share"], f_none["self_consumption_share"])


# =============================================================================================== zero-export sizing
class TestZeroExportSizing(unittest.TestCase):
    """Zero export on a grid-tied system curtails surplus solar, so the array is sized for the energy the site uses
    on an average day: f_day x E_day direct, plus the battery's daily shift / eta_rt, never below one recharge of the
    backup energy for a battery design."""

    LOAD20 = {"E_day": 20.0, "E_bk": 4.0, "P_peak": 2500.0, "P_surge": 3750.0, "P_bk": 1000.0, "P_surge_bk": 1500.0}

    def test_on_grid_zero_export_target_is_daytime_use(self):
        pv, _ = E.size_pv_array(self.LOAD20, A.CITIES["Lahore"], A.PANEL_580W, "on_grid", None,
                                export_enabled=False)
        self.assertAlmostEqual(pv["E_target"], 0.40 * 20.0, places=3)
        pv, _ = E.size_pv_array(self.LOAD20, A.CITIES["Lahore"], A.PANEL_580W, "on_grid", None,
                                export_enabled=False, profile="commercial")
        self.assertAlmostEqual(pv["E_target"], 0.70 * 20.0, places=3)

    def test_hybrid_zero_export_target_uses_battery_shift(self):
        pv, _ = E.size_pv_array(self.LOAD20, A.CITIES["Lahore"], A.PANEL_580W, "hybrid", "LFP",
                                export_enabled=False, battery_shift_kwh=7.0)
        self.assertAlmostEqual(pv["E_target"], 8.0 + 7.0 / 0.92, places=3)
        # the shift is capped by the evening load (1 - 0.40) x 20 = 12 kWh
        pv, _ = E.size_pv_array(self.LOAD20, A.CITIES["Lahore"], A.PANEL_580W, "hybrid", "LFP",
                                export_enabled=False, battery_shift_kwh=30.0)
        self.assertAlmostEqual(pv["E_target"], 8.0 + 12.0 / 0.92, places=3)

    def test_backup_recharge_floor(self):
        # battery kept full for outages (no daily shift): the array still recharges E_bk in one day
        pv, _ = E.size_pv_array(self.LOAD20, A.CITIES["Lahore"], A.PANEL_580W, "hybrid", "lead_acid",
                                export_enabled=False, battery_cycles_daily=False)
        self.assertAlmostEqual(pv["E_target"], 8.0 + 4.0 / 0.80, places=3)
        # datasheet round-trip efficiency is used
        pv, _ = E.size_pv_array(self.LOAD20, A.CITIES["Lahore"], A.PANEL_580W, "hybrid", "lead_acid",
                                export_enabled=False, battery_cycles_daily=False, eta_rt=0.75)
        self.assertAlmostEqual(pv["E_target"], 8.0 + 4.0 / 0.75, places=3)
        # never above the whole-day energy through the battery: (E_day - E_bk) + E_bk / eta
        big = dict(self.LOAD20, E_bk=20.0)
        pv, _ = E.size_pv_array(big, A.CITIES["Lahore"], A.PANEL_580W, "hybrid", "LFP",
                                export_enabled=False, battery_shift_kwh=0.0)
        self.assertAlmostEqual(pv["E_target"], 20.0 / 0.92, places=3)

    def test_export_and_off_grid_targets_unchanged(self):
        pv, _ = E.size_pv_array(self.LOAD20, A.CITIES["Lahore"], A.PANEL_580W, "hybrid", "LFP")
        self.assertAlmostEqual(pv["E_target"], 20.0, places=3)
        pv, _ = E.size_pv_array(self.LOAD20, A.CITIES["Lahore"], A.PANEL_580W, "off_grid", "LFP")
        self.assertAlmostEqual(pv["E_target"], (16.0 + 4.0 / 0.92) * 1.2, places=3)

    def test_on_grid_zero_export_design_uses_its_generation(self):
        res = run(system_mode="on_grid", backup_needed=False, battery_spec=None, bill_kwh_month=600.0,
                  inverter_catalog=cat("single_phase", "on_grid"))
        self.assertEqual(res["status"], "ok", hard_fails(res))
        d = res["design"]
        # 600 units -> 20 kWh/day; 40 % in daylight = 8 kWh/day; Lahore 4.45 x 0.95 -> 1.89 kWp -> 4 panels
        self.assertEqual(d["pv"]["N_mod_target"], 4)
        self.assertEqual(d["strings"]["N_mod_final"], 4)
        g = d["pv"]["E_yr_1"] / 365.0  # 2.32 kWp x 4.2275 = 9.81 kWh/day: only the 4th panel's rounding is spare
        self.assertAlmostEqual(d["financials"]["self_consumption_share"], 8.0 / g, places=3)
        self.assertLess(g - 8.0, 0.58 * 4.45 * 0.95)

    def test_zero_export_checks_use_the_same_balance(self):
        # C5.5 on the daytime direct use f_day x E_day (as Stage 2 / Stage 7), C2.3 information only
        res = run(bill_kwh_month=800.0, h_bk=4.0)
        self.assertEqual(res["status"], "ok")
        d = res["design"]
        c55, c23 = chk(res, "C5.5"), chk(res, "C2.3")
        g = d["pv"]["E_yr_1"] / 365.0
        self.assertAlmostEqual(c55["value"], round(g - 0.40 * d["load"]["E_day"], 2), places=2)
        self.assertAlmostEqual(c55["limit"], round(d["load"]["E_bk"] / 0.92, 2), places=2)
        self.assertTrue(c55["passed"])
        self.assertEqual((c23["severity"], c23["passed"]), ("info", True))
        net = run(bill_kwh_month=800.0, h_bk=4.0, export_wanted=True, sanctioned_load_kw=10.0,
                  connection_phase="three_phase")
        self.assertEqual(chk(net, "C2.3")["severity"], "soft")  # net billing still judged on the whole load

    def test_hybrid_zero_export_array_matches_the_battery_it_cycles(self):
        res = run(bill_kwh_month=600.0, h_bk=4.0)
        self.assertEqual(res["status"], "ok", hard_fails(res))
        d = res["design"]
        bat = d["battery"]
        usable = bat["E_batt_real"] * bat["dod"] * bat["eta_dis"] * d["inverter"]["eta_inv"]
        shift = min(usable, 0.60 * 20.0)
        self.assertAlmostEqual(d["pv"]["E_target"], 0.40 * 20.0 + shift / 0.92, places=2)
        # Stage 7 then uses (almost) all of it: only the panel rounding is left over
        g = d["pv"]["E_yr_1"] / 365.0
        e_self = d["financials"]["self_consumption_share"] * g
        charge_loss = (e_self - 8.0) / 0.92 - (e_self - 8.0)
        self.assertLessEqual(g - e_self - charge_loss, A.PANEL_580W["p_mp"] / 1000.0 * 4.45 * 0.95 + 1e-6)


# =============================================================================================== off-grid autonomy
class TestOffGridAutonomy(unittest.TestCase):
    APPS = [ap("fan", 80, 4, 14), ap("LED", 12, 8, 8), ap("fridge", 150, 1, 24, 3.0)]

    def test_nights_follow_the_requested_hours(self):
        for h, nights in ((8, 2), (24, 2), (48, 2), (49, 3), (72, 3)):
            res = run(appliances=self.APPS, h_bk=h, system_mode="off_grid", city=A.CITIES["Quetta"])
            self.assertEqual(res["design"]["battery"]["N_aut"], nights, h)
            self.assertIn(f"{nights} nights", chk(res, "C1.6")["message"], h)

    def test_three_day_request_needs_one_and_a_half_times_the_energy(self):
        res_24h = run(appliances=self.APPS, h_bk=24, system_mode="off_grid", city=A.CITIES["Quetta"])
        res_72h = run(appliances=self.APPS, h_bk=72, system_mode="off_grid", city=A.CITIES["Quetta"])
        self.assertAlmostEqual(res_72h["design"]["battery"]["E_batt"], 1.5 * res_24h["design"]["battery"]["E_batt"],
                               places=2)
        self.assertGreater(res_72h["design"]["battery"]["E_batt_real"], res_24h["design"]["battery"]["E_batt_real"])

    def test_hybrid_stays_one_night(self):
        res = run(bill_kwh_month=600.0, h_bk=8.0)
        self.assertEqual(res["design"]["battery"]["N_aut"], 1)


# =============================================================================================== export capability
class TestExportCapability(unittest.TestCase):
    """Axpert VM II / MKS II class units charge from the grid but never feed it: never used for net billing."""

    def test_voltronic_rows_are_marked(self):
        for inv in A.INVERTER_CATALOG:
            if inv.get("settings_profile") == "voltronic_prog":
                self.assertIs(inv.get("export_capable"), False, inv["model"])

    def test_net_billing_picks_an_exporting_hybrid(self):
        res = run(bill_kwh_month=450.0, h_bk=4.0, export_wanted=True, sanctioned_load_kw=5.0,
                  inverter_catalog=cat("single_phase", "hybrid"))
        self.assertEqual(res["status"], "ok", hard_fails(res))
        self.assertIsNot(res["design"]["inverter"].get("export_capable"), False)

    def test_only_non_exporting_units_asks_for_a_choice(self):
        res = run(bill_kwh_month=450.0, h_bk=4.0, export_wanted=True, sanctioned_load_kw=5.0,
                  inverter_catalog=[A.INVERTER_CATALOG[5]])
        self.assertEqual(res["status"], "needs_input")
        self.assertTrue(any("export-capable" in m for m in res["missing_inputs"]), res["missing_inputs"])
        zero = run(bill_kwh_month=450.0, h_bk=4.0, export_wanted=False, inverter_catalog=[A.INVERTER_CATALOG[5]],
                   forced_n_s=9, forced_n_strings=1, city=A.CITIES["Lahore"])
        self.assertNotIn("export-capable", " ".join(zero.get("missing_inputs", [])))

    def test_direct_selection_flags_a_non_exporting_unit(self):
        load = {"E_day": 15.0, "E_bk": 3.0, "P_peak": 2000.0, "P_surge": 3000.0, "P_bk": 2000.0,
                "P_surge_bk": 3000.0}
        inv, checks = E.select_inverter(load, {"P_pv_real": 3.0}, [A.INVERTER_CATALOG[5]], "frequent_outages",
                                        True, True, "single_phase", sanctioned_load_kw=5.0, system_mode="hybrid")
        c4_5 = chk(checks, "C4.5")
        self.assertFalse(c4_5["passed"])
        self.assertIn("cannot export", c4_5["message"])

    def test_no_export_line_on_voltronic_card(self):
        res = run(bill_kwh_month=750.0, inverter_catalog=[A.INVERTER_CATALOG[5]], city=A.CITIES["Quetta"],
                  sanctioned_load_kw=5.0, forced_n_s=9, forced_n_strings=1)
        self.assertEqual(res["status"], "ok", hard_fails(res))
        inv = res["design"]["inverter"]
        st, _ = E.build_inverter_settings(inv, res["design"]["battery"], "minimize_bill", True, approved_kw=3.0)
        self.assertNotIn("Grid Export Power Limit", st["voltronic_program_map"])
        self.assertEqual(st["export_power_limit_w"], 0)


# =============================================================================================== residual current
class TestResidualCurrentProtection(unittest.TestCase):
    """IEC 60364-7-712: transformerless PV inverter feeder = Type B 100-300 mA (Type A only with a certified
    IEC 62109-2 RCMU); 30 mA Type A stays on socket / load circuits."""

    def test_protection_record_and_text(self):
        res = run(bill_kwh_month=1050.0, connection_phase="three_phase", export_wanted=True, sanctioned_load_kw=12.0)
        prot = res["design"]["bos"]["protection"]
        self.assertEqual(prot["ac_rcd"]["type"], "Type B")
        self.assertEqual(prot["ac_rcd"]["sensitivity_ma"], 300)
        self.assertEqual(prot["ac_rcd"]["sensitivity_range_ma"], [100, 300])
        self.assertIn("IEC 62109-2", prot["ac_rcd"]["type_a_allowed_if"])
        self.assertEqual((prot["load_rcd"]["type"], prot["load_rcd"]["sensitivity_ma"]), ("Type A", 30))
        for part in ("Type B", "100-300 mA", "IEC 62109-2", "30 mA Type A"):
            self.assertIn(part, prot["rcd_text"])


# =============================================================================================== catalog and cities
class TestCatalogAndCities(unittest.TestCase):
    def test_one_phase_on_grid_inverter_from_a_datasheet(self):
        rows = [i for i in cat("single_phase", "on_grid") if "SUN2000-5KTL-L1" in i["model"]]
        self.assertEqual(len(rows), 1)
        inv = rows[0]
        # Huawei SUN2000-5KTL-L1 datasheet values
        self.assertEqual((inv["p_rated_kw"], inv["v_dc_max"], inv["v_mppt_min"], inv["v_mppt_max"]),
                         (5.0, 600.0, 90.0, 560.0))
        self.assertEqual((inv["v_start"], inv["i_sc_max"], inv["i_mppt_max"], inv["p_pv_max"], inv["mppt_count"]),
                         (100.0, 18.0, 12.5, 7500.0, 2))
        self.assertTrue(inv["anti_islanding"])

    def test_sungrow_models_carry_official_datasheet_values(self):
        by = {i["model"]: i for i in A.INVERTER_CATALOG if i.get("brand") == "Sungrow"}
        self.assertEqual(len(by), 17)
        # SG10RT (V17): 160-1000 V MPPT, 1100 V max, smaller MPPT 12.5 A / 16 A short-circuit, 15 kWp recommended
        sg = by["Sungrow SG10RT"]
        self.assertEqual((sg["phase"], sg["p_rated_kw"], sg["v_dc_max"], sg["v_mppt_min"], sg["v_mppt_max"]),
                         ("three_phase", 10.0, 1100.0, 160.0, 1000.0))
        self.assertEqual((sg["i_mppt_max"], sg["i_sc_max"], sg["p_pv_max"], sg["mppt_count"]), (12.5, 16.0, 15000.0, 2))
        # SH10RS: short-circuit 20 A per MPPT (V3), the stricter of the two published revisions
        self.assertEqual((by["Sungrow SH10RS"]["i_sc_max"], by["Sungrow SH10RS"]["mppt_count"]), (20.0, 4))
        # SH5.0RS (V18): recommended max PV 7.5 kWp
        self.assertEqual(by["Sungrow SH5.0RS"]["p_pv_max"], 7500.0)
        for name, inv in by.items():
            self.assertTrue(inv["anti_islanding"], name)
            self.assertRegex(inv["anti_islanding_evidence"], r"62116|4777\.2|NRS 097", name)
            self.assertIn("sungrowpower.com", inv["datasheet_url"], name)
            self.assertTrue(inv["pk_availability_url"], name)
            if name.startswith("Sungrow MG"):  # MG-RL: 48 V-class hybrids, battery 40-60 V
                self.assertEqual((inv["topology"], inv["v_sys"], inv["v_batt_range"]), ("hybrid", 48.0, [40.0, 60.0]), name)
                continue
            self.assertEqual(inv["topology"], "on_grid", name)
            if name.startswith("Sungrow SH"):  # high-voltage battery hybrids: grid-tied without a battery
                self.assertIn("without a battery", inv["usage_note"], name)
            self.assertEqual(inv["auto_select"], bool(inv.get("price_pkr")), name)

    def test_sungrow_48v_hybrid_designs_with_a_51_2v_battery(self):
        mg = [i for i in A.INVERTER_CATALOG if i["model"] == "Sungrow MG6RL"]
        self.assertEqual((mg[0]["max_chg_curr_a"], mg[0]["i_sc_max"], mg[0]["p_pv_max"], mg[0]["p_surge_w"]),
                         (135.0, 25.0, 12000.0, 12000.0))
        res = run(bill_kwh_month=450.0, h_bk=4.0, inverter_catalog=mg)
        self.assertEqual(res["status"], "ok", hard_fails(res))
        self.assertEqual(res["design"]["inverter"]["model"], "Sungrow MG6RL")

    def test_sungrow_three_phase_on_grid_designs(self):
        kw = dict(system_mode="on_grid", backup_needed=False, battery_spec=None, bill_kwh_month=1000.0,
                  export_wanted=True, sanctioned_load_kw=10.0, connection_phase="three_phase", city=A.CITIES["Lahore"])
        pick = lambda m: [i for i in A.INVERTER_CATALOG if i["model"] == m]
        ok = run(inverter_catalog=pick("Sungrow SH10RT-20"), **kw)
        self.assertEqual(ok["status"], "ok", hard_fails(ok))
        self.assertTrue(chk(ok, "C4.6")["passed"])
        self.assertTrue(chk(ok, "C3.4")["passed"])  # 1.25 x 14.2 A = 17.75 A <= 18 A
        # SG10RT (V17) takes 16 A short-circuit on its single-string input: 17.75 A does not fit
        sg = run(inverter_catalog=pick("Sungrow SG10RT"), **kw)
        self.assertEqual(hard_fails(sg), {"C3.4"})

    def test_one_phase_on_grid_net_billing_designs(self):
        res = run(system_mode="on_grid", backup_needed=False, battery_spec=None, bill_kwh_month=500.0,
                  export_wanted=True, sanctioned_load_kw=5.0, inverter_catalog=cat("single_phase", "on_grid"),
                  city=A.CITIES["Islamabad"])
        self.assertEqual(res["status"], "ok", hard_fails(res))
        self.assertTrue(chk(res, "C3.4")["passed"])  # 1.25 x 14.2 A = 17.75 A <= 18 A

    def test_hyderabad_and_faisalabad(self):
        h, f = A.CITIES["Hyderabad"], A.CITIES["Faisalabad"]
        # workbook v3 sheet 3 design temperatures
        self.assertEqual((h["T_min"], h["T_amb_max"]), (4.0, 48.0))
        self.assertEqual((f["T_min"], f["T_amb_max"]), (0.0, 48.0))
        # PVGIS v5.3 (14 % loss, optimal tilt): annual 4.74 / 4.50, worst month 3.67 (Aug) / 3.79 (Jul)
        for city, annual, worst in ((h, 4.74, 3.67), (f, 4.50, 3.79)):
            self.assertLessEqual(abs(city["Y_annual"] * 0.95 / annual - 1.0), 0.05, city["name"])
            self.assertLessEqual(city["Y_winter"] * 0.95, worst + 1e-9, city["name"])
        # winter-noon row spacing at the PVGIS tilt: cos(t) + sin(t) / tan(90 - lat - 23.44)
        for city, lat, tilt in ((h, 25.38, 29.0), (f, 31.42, 33.0)):
            t, el = math.radians(tilt), math.radians(90.0 - lat - 23.44)
            self.assertAlmostEqual(city["k_area"], math.cos(t) + math.sin(t) / math.tan(el), delta=0.01)
        for name in ("Hyderabad", "Faisalabad"):
            res = run(bill_kwh_month=450.0, h_bk=4.0, city=A.CITIES[name])
            self.assertEqual(res["status"], "ok", (name, hard_fails(res)))

    def test_karachi_designs_carry_the_salt_mist_note(self):
        res = run(bill_kwh_month=450.0, h_bk=4.0, city=A.CITIES["Karachi"])
        self.assertTrue(any("IEC 61701" in n for n in res["required_notes"]), res["required_notes"])
        lahore = run(bill_kwh_month=450.0, h_bk=4.0)
        self.assertFalse(any("61701" in n for n in lahore["required_notes"]))
        miss = run(bill_kwh_month=450.0, h_bk=4.0, city=A.CITIES["Karachi"], prices={})
        self.assertEqual(miss["status"], "needs_input")
        self.assertTrue(any("IEC 61701" in n for n in miss["required_notes"]))


# =============================================================================================== check list
class TestCheckList(unittest.TestCase):
    """CHECK_IDS.txt documents every check the engine emits, with every severity it can carry."""

    def test_documented_severities_cover_what_the_engine_emits(self):
        import collections
        import itertools
        import os
        allowed = {"HARD": {"hard"}, "SOFT": {"soft"}, "INFO": {"info"}, "HARD/INFO": {"hard", "info"},
                   "SOFT/INFO": {"soft", "info"}, "HARD/SOFT/INFO": {"hard", "soft", "info"}}
        canon = {}
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "CHECK_IDS.txt"), encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("MAPPING"):
                    break
                if "|" in line and not line.startswith("#"):
                    parts = [x.strip() for x in line.split("|")]
                    canon[parts[0]] = parts[2]
        seen = collections.defaultdict(set)
        topo = {"on_grid": ("on_grid",), "hybrid": ("hybrid",), "off_grid": ("hybrid", "off_grid")}
        for city, mode, phase, chem, bill, export in itertools.product(
                ("Quetta", "Karachi"), ("on_grid", "hybrid", "off_grid"), ("single_phase", "three_phase"),
                ("LFP", "TUB"), (150.0, 900.0), (False, True)):
            bat = None if mode == "on_grid" else (A.BATTERY_LFP_51V if chem == "LFP" else A.BATTERY_TUBULAR_12V)
            res = run(city=A.CITIES[city], system_mode=mode, connection_phase=phase, battery_spec=bat,
                      prices=A.PRICES_PKR if chem == "LFP" else A.PRICES_PKR_TUBULAR, bill_kwh_month=bill, h_bk=6.0,
                      export_wanted=export and mode != "off_grid", sanctioned_load_kw=10.0,
                      backup_needed=mode != "on_grid", export_approved=export, approved_kw=5.0,
                      inverter_catalog=cat(phase, *topo[mode]))
            for c in res["checks"]:
                seen[c["id"]].add(c["severity"])
        drift = {cid: sorted(sev) for cid, sev in seen.items() if not sev <= allowed.get(canon.get(cid, ""), set())}
        self.assertEqual(drift, {})
        self.assertGreaterEqual(len(seen), 50)


if __name__ == "__main__":
    unittest.main()
