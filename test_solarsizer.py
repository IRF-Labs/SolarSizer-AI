"""
SolarSizer: Unit and Regression Test Suite (test_solarsizer.py)
===============================================================
Covers the 7 baseline fixed-fixture test cases, the 185 Ah @ C20 tubular
variant, and engine rule tests grouped by stage (load, PV, strings, inverter,
battery, protection, financials, settings card, blockers, off-grid, check IDs).
Compatible with both `pytest -v test_solarsizer.py` and `python test_solarsizer.py`.
"""

import math
import unittest

from solarsizer_engine import (
    calc_load,
    size_pv_array,
    select_inverter,
    size_strings,
    size_battery,
    size_cables_and_protection,
    calc_cost_and_payback,
    build_inverter_settings,
    run_design_pipeline,
)

# =============================================================================
# FIXED FIXTURES (Baseline 580 W TOPCon Panel, Cities, Inverters, Batteries, IEC Table)
# =============================================================================

PANEL_580W = {
    "model": "Generic 580W N-Type TOPCon",
    "p_mp": 580.0,
    "v_oc": 51.9,
    "v_mp": 43.3,
    "i_sc": 14.2,
    "i_mp": 13.4,
    "alpha_isc": 0.045,
    "beta_voc": -0.25,
    "beta_vmp": -0.29,
    "gamma_pmp": -0.30,
    "max_fuse_a": 30.0,
    "max_system_v": 1500.0,
    "area_m2": 2.58,
}

CITIES = {
    "Lahore": {"name": "Lahore", "Y_annual": 4.45, "Y_winter": 2.80, "T_min": -1.0, "T_amb_max": 47.0},
    "Quetta": {"name": "Quetta", "Y_annual": 5.35, "Y_winter": 3.95, "T_min": -15.0, "T_amb_max": 40.0},
    "Islamabad": {"name": "Islamabad", "Y_annual": 4.55, "Y_winter": 3.10, "T_min": -3.0, "T_amb_max": 46.0},
}

INVERTER_CATALOG = [
    {
        "model": "3kW 24V Hybrid (Voltronic)",
        "topology": "hybrid",
        "settings_profile": "voltronic_prog",
        "p_rated_kw": 3.0,
        "p_surge_w": 6000.0,
        "phase": "single_phase",
        "v_sys": 24.0,
        "mppt_count": 1,
        "p_pv_max": 4000.0,
        "v_dc_max": 500.0,
        "v_mppt_min": 120.0,
        "v_mppt_max": 450.0,
        "v_start": 150.0,
        "i_sc_max": 22.0,
        "i_mppt_max": 18.0,
        "max_chg_curr_a": 60.0,
        "eta_inv": 0.95,
    },
    {
        "model": "5kW 3-Phase On-Grid (Growatt/Solis)",
        "topology": "on_grid",
        "settings_profile": "generic",
        "p_rated_kw": 5.0,
        "p_surge_w": 5000.0,
        "phase": "three_phase",
        "v_sys": 0.0,
        "mppt_count": 2,
        "p_pv_max": 7500.0,
        "v_dc_max": 1100.0,
        "v_mppt_min": 160.0,
        "v_mppt_max": 950.0,
        "v_start": 180.0,
        "i_sc_max": 20.0,
        "i_mppt_max": 16.0,
        "anti_islanding": True,
        "eta_inv": 0.97,
    },
    {
        "model": "6kW 48V Hybrid (Inverex Nitrox)",
        "topology": "hybrid",
        "settings_profile": "voltronic_prog",
        "p_rated_kw": 6.0,
        "p_surge_w": 12000.0,
        "phase": "single_phase",
        "v_sys": 48.0,
        "mppt_count": 2,
        "p_pv_max": 7800.0,
        "v_dc_max": 500.0,
        "v_mppt_min": 120.0,
        "v_mppt_max": 450.0,
        "v_start": 150.0,
        "i_sc_max": 22.0,
        "i_mppt_max": 18.0,
        "max_chg_curr_a": 120.0,
        "eta_inv": 0.95,
    },
    {
        "model": "10kW 3-Phase Hybrid",
        "topology": "hybrid",
        "settings_profile": "generic",
        "p_rated_kw": 10.0,
        "p_surge_w": 20000.0,
        "phase": "three_phase",
        "v_sys": 48.0,
        "mppt_count": 2,
        "p_pv_max": 13000.0,
        "v_dc_max": 800.0,
        "v_mppt_min": 200.0,
        "v_mppt_max": 650.0,
        "v_start": 180.0,
        "i_sc_max": 25.0,
        "i_mppt_max": 20.0,
        "max_chg_curr_a": 190.0,
        "eta_inv": 0.96,
    },
]

BATTERY_LFP_51V = {
    "chemistry": "LFP",
    "v_nom": 51.2,
    "c_ah": 100.0,
    "dod": 0.80,
    "eta_dis": 0.97,
    "eta_rt": 0.92,
    "max_c_dis": 0.50,
    "max_c_ch": 0.50,
    "bms_max_dis_a": 50.0,
    "k_temp": 1.00,
}

BATTERY_TUBULAR_12V = {
    "chemistry": "lead_acid",
    "v_nom": 12.0,
    "c_ah": 200.0,
    "dod": 0.50,
    "eta_dis": 0.85,
    "eta_rt": 0.80,
    "max_c_dis": 0.20,
    "max_c_ch": 0.12,
    "bms_max_dis_a": 400.0,
    "k_temp": 0.85,
}

BATTERY_TUBULAR_185AH_C20 = {
    "chemistry": "tubular",
    "v_nom": 12.0,
    "c_ah": 185.0,
    "dod": 0.50,
    "eta_dis": 0.85,
    "eta_rt": 0.80,
    "max_c_dis": 0.20,
    "max_c_ch": 0.12,
    "k_temp": 0.85,
}

AMPACITY_TABLE = {
    1.5: {"pvc_45c": 15.4, "xlpe_45c": 20.9},
    2.5: {"pvc_45c": 21.3, "xlpe_45c": 28.7},
    4.0: {"pvc_45c": 28.4, "xlpe_45c": 39.2, "pv_60c": 44.0},
    6.0: {"pvc_45c": 36.3, "xlpe_45c": 50.5, "pv_60c": 57.0},
    10.0: {"pvc_45c": 49.8, "xlpe_45c": 69.6, "pv_60c": 78.0},
    16.0: {"pvc_45c": 67.2, "xlpe_45c": 93.1},
    25.0: {"pvc_45c": 88.5, "xlpe_45c": 120.1},
    35.0: {"pvc_45c": 109.0, "xlpe_45c": 148.8},
    50.0: {"pvc_45c": 132.7, "xlpe_45c": 181.8},
    70.0: {"pvc_45c": 168.3, "xlpe_45c": 234.0},
    95.0: {"pvc_45c": 203.8, "xlpe_45c": 285.4},
}

DEFAULT_LENGTHS_M = {"pv_to_inv": 20.0, "inv_to_batt": 2.0, "inv_to_main": 15.0}

PRICES_PKR = {
    "as_of_date": "2026-12-17",
    "panel_unit": (18500, 21000),
    "inverter": (280000, 340000),
    "battery_unit": (240000, 290000),
    "structure_per_kwp": (12000, 16000),
    "bos_lump": (65000, 95000),
    "labour": (45000, 65000),
    "net_meter": (140000, 180000),
}

LAHORE_HOME_APPLIANCES = [
    {"name": "Inverter AC 1.5T", "qty": 2, "wattage": 1200.0, "hours_day": 6.0, "is_backup": False, "surge_factor": 1.5},
    {"name": "Water Bore Pump", "qty": 1, "wattage": 750.0, "hours_day": 1.0, "is_backup": False, "surge_factor": 5.0},
    {"name": "Iron / Kitchen", "qty": 1, "wattage": 1960.0, "hours_day": 1.0, "is_backup": False, "surge_factor": 1.0},
    {"name": "LED Lights", "qty": 10, "wattage": 15.0, "hours_day": 6.0, "is_backup": True, "surge_factor": 1.0},
    {"name": "DC Ceiling Fans", "qty": 5, "wattage": 60.0, "hours_day": 10.0, "is_backup": True, "surge_factor": 1.0},
    {"name": "Refrigerator", "qty": 1, "wattage": 250.0, "hours_day": 8.0, "is_backup": True, "surge_factor": 3.0},
    {"name": "WiFi & TV", "qty": 1, "wattage": 150.0, "hours_day": 6.0, "is_backup": True, "surge_factor": 1.0},
]


def _get_check(checks, check_id):
    for c in checks:
        if c["id"] == check_id:
            return c
    raise AssertionError(f"Check {check_id} not found")


class EngineTestCase(unittest.TestCase):
    """Shared helpers for the engine test classes."""

    def assertClose(self, actual, expected, rel=0.01, abs_tol=0.0):
        self.assertTrue(
            math.isclose(actual, expected, rel_tol=rel, abs_tol=abs_tol),
            f"Expected {expected} (rel={rel}, abs={abs_tol}), got {actual}",
        )

    def _pipe(self, **kw):
        args = dict(
            city=CITIES["Quetta"], module=PANEL_580W, inverter_catalog=INVERTER_CATALOG,
            battery_spec=BATTERY_LFP_51V, ampacity_table=AMPACITY_TABLE, prices=PRICES_PKR,
            t_imp=55.0, t_exp=0.0, lengths_m=DEFAULT_LENGTHS_M,
            bill_kwh_month=600.0, system_mode="hybrid", grid_status="frequent_outages",
            backup_needed=True, export_wanted=False, connection_phase="three_phase", h_bk=4.0,
        )
        args.update(kw)
        return run_design_pipeline(**args)


class TestReferenceCases(EngineTestCase):
    """The 7 hand-checked reference designs and the 185 Ah C20 tubular variant (protected numbers)."""

    def test_case_1_lahore_home_6kw_hybrid_lfp(self):
        load, _ = calc_load(LAHORE_HOME_APPLIANCES, None, None, h_bk=4.0, k_c=0.7)
        self.assertClose(load["E_day"], 23.91, abs_tol=0.06)
        self.assertClose(load["P_peak"], 4172.0, rel=0.01)
        self.assertClose(load["P_surge"], 7397.0, rel=0.01)
        self.assertClose(load["P_bk"], 850.0, rel=0.01)
        self.assertClose(load["E_bk"], 3.40, rel=0.01)

        pv, _ = size_pv_array(
            load, CITIES["Lahore"], PANEL_580W, "hybrid", "LFP", f_off=1.0, k_soil=0.95, export_enabled=True
        )
        self.assertEqual(pv["N_mod"], 10)
        self.assertClose(pv["P_pv_real"], 5.80, rel=0.01)

        inv_6kw = dict(INVERTER_CATALOG[2], P_peak_served=load["P_peak"])
        strings, c3 = size_strings(pv, PANEL_580W, inv_6kw, CITIES["Lahore"])
        self.assertEqual(strings["N_strings"], 2)
        self.assertEqual(strings["N_s"], 5)
        self.assertClose(strings["V_oc_max_str"], 276.4, rel=0.01)
        self.assertClose(strings["V_mp_hot_str"], 183.8, rel=0.01)
        self.assertTrue(_get_check(c3, "C3.1")["passed"])
        self.assertTrue(_get_check(c3, "C3.2")["passed"])

        bat, c5 = size_battery(load, inv_6kw, BATTERY_LFP_51V, CITIES["Lahore"], work_mode="SBU")
        self.assertClose(bat["E_batt"], 5.77, rel=0.01)
        self.assertEqual(bat["N_units"], 2)
        self.assertClose(bat["I_dis"], 91.5, rel=0.01)
        self.assertClose(bat["C_rate_dis"], 0.457, rel=0.02)
        self.assertTrue(_get_check(c5, "C5.1")["passed"])
        self.assertFalse(_get_check(c5, "C5.7")["passed"])
        self.assertEqual(_get_check(c5, "C5.7")["severity"], "soft")

    def test_case_2_quetta_shop_5kw_3p_ongrid(self):
        res = run_design_pipeline(
            city=CITIES["Quetta"],
            module=PANEL_580W,
            inverter_catalog=INVERTER_CATALOG,
            battery_spec=None,
            ampacity_table=AMPACITY_TABLE,
            prices=PRICES_PKR,
            lengths_m=DEFAULT_LENGTHS_M,
            t_imp=60.0,
            t_exp=8.13,
            bill_kwh_year=34.32 * 365.0,
            sanctioned_load_kw=7.0,
            system_mode="on_grid",
            grid_status="reliable",
            backup_needed=False,
            export_wanted=True,
            connection_phase="three_phase",
            profile="commercial",
            export_approved=True,
            approved_kw=5.0,
        )
        self.assertEqual(res["status"], "ok")
        self.assertIsNone(res["design"]["battery"])
        self.assertEqual(res["design"]["inverter"]["p_rated_kw"], 5.0)
        self.assertEqual(res["design"]["strings"]["N_mod_final"], 12)
        self.assertClose(res["design"]["strings"]["V_oc_max_str"], 685.1, rel=0.01)
        self.assertClose(res["design"]["strings"]["V_mp_hot_str"], 451.8, rel=0.01)
        self.assertClose(res["design"]["strings"]["R_dc_ac"], 1.39, rel=0.01)
        self.assertTrue(_get_check(res["checks"], "C3.1")["passed"])
        self.assertFalse(_get_check(res["checks"], "C3.7")["passed"])
        self.assertEqual(_get_check(res["checks"], "C3.7")["severity"], "soft")
        self.assertTrue(_get_check(res["checks"], "C4.6")["passed"])

    def test_case_3_quetta_home_24v_tubular(self):
        load = {"E_day": 5.0, "P_peak": 1200.0, "P_surge": 1800.0, "P_bk": 400.0, "E_bk": 2.0, "P_surge_bk": 600.0}
        inv_3kw = dict(INVERTER_CATALOG[0], P_peak_served=400.0)
        bat, c5 = size_battery(load, inv_3kw, BATTERY_TUBULAR_12V, CITIES["Quetta"], work_mode="SUB", h_charge=5.0)
        self.assertClose(bat["E_batt"], 7.28, rel=0.01)
        self.assertClose(bat["C_Ah"], 303.5, rel=0.01)
        self.assertEqual(bat["N_series"], 2)
        self.assertEqual(bat["N_par"], 2)
        self.assertEqual(bat["N_units"], 4)
        self.assertClose(bat["I_dis"], 400.0 / (23.0 * 0.95), rel=0.001)  # at the programmed 11.5 V/block cutoff
        self.assertClose(bat["I_ch_need"], 21.93, rel=0.01)
        self.assertEqual(bat["I_ch_set"], 48.0)
        self.assertTrue(_get_check(c5, "C5.1")["passed"])

        settings, c8 = build_inverter_settings(inv_3kw, bat, use_case="maximize_backup", export_approved=False)
        self.assertEqual(settings["bulk_chg_v"], 28.8)
        self.assertEqual(settings["float_chg_v"], 27.2)
        # Tubular cutoff 11.5 V per 12 V block; Voltronic Prog 12 at least 1 V above it on 24 V (23.6 -> 24.0),
        # Prog 13 rounded up to the 0.5 V step (26.4 -> 26.5); Prog 02 is a 10 A step at or below 48 A.
        self.assertEqual(settings["low_dc_cutoff_v"], 23.0)
        # maximize_backup = SUB (solar first): Prog 12/13 still act, so they are printed with that note.
        self.assertEqual((settings["back_to_grid_v"], settings["back_to_batt_v"]), (24.0, 26.5))
        self.assertTrue(settings["transfer_points_active"])
        pm = settings["voltronic_program_map"]
        self.assertEqual(pm["Prog 12 (Back to Grid Voltage)"], "24.0 V (applies in SBU / solar-first)")
        self.assertEqual(settings["max_chg_curr_a"], 40.0)
        self.assertTrue(all(c["passed"] for c in c8 if c["severity"] == "hard"))

    def test_case_3b_quetta_home_185ah_c20_tubular(self):
        load = {"E_day": 5.0, "P_peak": 1200.0, "P_surge": 1800.0, "P_bk": 400.0, "E_bk": 2.0, "P_surge_bk": 600.0}
        inv_3kw = dict(INVERTER_CATALOG[0], P_peak_served=400.0)
        bat, c5 = size_battery(load, inv_3kw, BATTERY_TUBULAR_185AH_C20, CITIES["Quetta"], work_mode="SUB", h_charge=5.0)
        self.assertEqual(bat["N_series"], 2)
        self.assertEqual(bat["N_par"], 2)
        self.assertEqual(bat["N_units"], 4)
        self.assertClose(bat["C_Ah_real"], 370.0, rel=0.001)
        self.assertClose(bat["I_ch_set"], 44.4, rel=0.001)
        self.assertTrue(_get_check(c5, "C5.1")["passed"])

    def test_case_4_quetta_winter_overvoltage_autofix(self):
        inv_6kw = INVERTER_CATALOG[2]
        pv_9 = {"N_mod": 9, "P_pv_real": 5.22}

        str_bad, c3_bad = size_strings(pv_9, PANEL_580W, inv_6kw, CITIES["Quetta"], forced_n_s=9, forced_n_strings=1)
        self.assertClose(str_bad["V_oc_max_str"], 513.81, rel=0.005)
        self.assertFalse(_get_check(c3_bad, "C3.1")["passed"])
        self.assertEqual(_get_check(c3_bad, "C3.1")["severity"], "hard")
        self.assertFalse(_get_check(c3_bad, "C3.9")["passed"])

        res = run_design_pipeline(
            city=CITIES["Quetta"],
            module=PANEL_580W,
            inverter_catalog=[dict(INVERTER_CATALOG[2], phase="three_phase")],
            battery_spec=BATTERY_LFP_51V,
            ampacity_table=AMPACITY_TABLE,
            prices=PRICES_PKR,
            lengths_m=DEFAULT_LENGTHS_M,
            t_imp=55.0,
            t_exp=8.13,
            bill_kwh_month=750.0,
            sanctioned_load_kw=10.0,
            system_mode="hybrid",
            connection_phase="three_phase",
            export_wanted=False,
            forced_n_s=9,
            forced_n_strings=1,
            auto_fix=True,
        )
        self.assertEqual(res["status"], "ok")
        self.assertTrue(any(f["check_id"] == "C3.1" for f in res["fixes_applied"]))
        self.assertLessEqual(res["design"]["strings"]["V_oc_max_str"], 500.0)
        self.assertTrue(_get_check(res["checks"], "C3.1")["passed"])
        self.assertTrue(_get_check(res["checks"], "C3.4")["passed"])
        self.assertTrue(_get_check(res["checks"], "C3.10")["passed"])

    def test_case_5_battery_too_small_autofix(self):
        load = {"E_day": 23.95, "P_peak": 4172.0, "P_surge": 7397.0, "P_bk": 1125.0, "E_bk": 4.5, "P_surge_bk": 1500.0}
        inv_6kw = dict(INVERTER_CATALOG[2], P_peak_served=4172.0)

        bat_bad, c5_bad = size_battery(load, inv_6kw, BATTERY_LFP_51V, CITIES["Lahore"], work_mode="SBU", forced_n_par=1)
        self.assertClose(bat_bad["E_batt"], 7.63, rel=0.01)
        self.assertClose(bat_bad["I_dis"], 91.49, rel=0.01)
        self.assertClose(bat_bad["C_rate_dis"], 0.915, rel=0.01)
        self.assertFalse(_get_check(c5_bad, "C5.1")["passed"])
        self.assertFalse(_get_check(c5_bad, "C5.2")["passed"])

        bat_fixed, c5_fixed = size_battery(load, inv_6kw, BATTERY_LFP_51V, CITIES["Lahore"], work_mode="SBU", forced_n_par=2)
        self.assertClose(bat_fixed["C_rate_dis"], 0.457, rel=0.01)
        self.assertTrue(_get_check(c5_fixed, "C5.1")["passed"])
        self.assertTrue(_get_check(c5_fixed, "C5.2")["passed"])

    def test_case_6_pv_cable_voltage_drop_autofix(self):
        strings_5 = {
            "N_s": 5, "N_strings": 1, "N_p_per_mppt": 1, "N_mod_final": 5,
            "P_pv_real_final": 2.90, "V_oc_max_str": 285.45,
            "V_mp_stc_str": 216.5, "V_mp_hot_str": 188.25, "k_bif": 1.0,
        }
        inv_6kw = INVERTER_CATALOG[2]
        lengths = {"pv_to_inv": 60.0, "inv_to_batt": 2.0, "inv_to_main": 15.0}

        bos_bad, c6_bad = size_cables_and_protection(
            strings_5, PANEL_580W, inv_6kw, None, lengths, AMPACITY_TABLE, forced_pv_cable_mm2=4.0
        )
        self.assertClose(bos_bad["cables"]["pv"]["vd_pct"], 4.18, rel=0.01)
        self.assertClose(bos_bad["cables"]["pv"]["vd_hot_pct"], 4.81, rel=0.01)
        self.assertFalse(_get_check(c6_bad, "C6.2")["passed"])
        self.assertEqual(_get_check(c6_bad, "C6.2")["severity"], "hard")

        bos_ok, c6_ok = size_cables_and_protection(
            strings_5, PANEL_580W, inv_6kw, None, lengths, AMPACITY_TABLE, forced_pv_cable_mm2=None
        )
        self.assertEqual(bos_ok["cables"]["pv"]["mm2"], 10.0)
        self.assertClose(bos_ok["cables"]["pv"]["vd_pct"], 1.67, rel=0.01)
        self.assertTrue(_get_check(c6_ok, "C6.2")["passed"])

    def test_case_7_export_exceeds_sanctioned_load_and_1ph_limit(self):
        res = run_design_pipeline(
            city=CITIES["Islamabad"],
            module=PANEL_580W,
            inverter_catalog=INVERTER_CATALOG,
            battery_spec=BATTERY_LFP_51V,
            ampacity_table=AMPACITY_TABLE,
            prices=PRICES_PKR,
            lengths_m=DEFAULT_LENGTHS_M,
            t_imp=55.0,
            t_exp=8.13,
            bill_kwh_year=45.0 * 365.0,
            sanctioned_load_kw=5.0,
            system_mode="hybrid",
            grid_status="frequent_outages",
            backup_needed=True,
            export_wanted=True,
            connection_phase="single_phase",
        )
        self.assertEqual(res["status"], "needs_input")
        self.assertFalse(_get_check(res["checks"], "C2.2")["passed"])
        self.assertFalse(_get_check(res["checks"], "C4.4")["passed"])
        self.assertFalse(_get_check(res["checks"], "C4.7")["passed"])


class TestInputValidation(EngineTestCase):
    """Missing or invalid inputs give needs_input or a clean hard failure, never a crash."""

    def test_missing_beta_voc_needs_input_and_f31_fallback(self):
        mod_no_beta = dict(PANEL_580W)
        del mod_no_beta["beta_voc"]
        res = run_design_pipeline(
            city=CITIES["Quetta"], module=mod_no_beta, inverter_catalog=INVERTER_CATALOG,
            battery_spec=None, ampacity_table=AMPACITY_TABLE, prices=PRICES_PKR,
            lengths_m=DEFAULT_LENGTHS_M, t_imp=60.0, t_exp=8.13,
            bill_kwh_year=10000.0, sanctioned_load_kw=7.0, system_mode="on_grid",
            backup_needed=False, export_wanted=True, connection_phase="three_phase",
        )
        self.assertEqual(res["status"], "needs_input")
        self.assertIn("module.beta_voc", res["missing_inputs"])

        # Direct size_strings call applies Spec F3.1 1.20 * Voc fallback
        str_res, _ = size_strings({"N_mod": 5, "P_pv_real": 2.9}, mod_no_beta, INVERTER_CATALOG[2], CITIES["Quetta"], forced_n_s=5, forced_n_strings=1)
        self.assertClose(str_res["V_oc_max_str"], 5 * 1.20 * PANEL_580W["v_oc"], rel=0.001)

    def test_missing_required_inputs_return_needs_input(self):
        res = run_design_pipeline(
            city={"name": "Quetta", "Y_annual": 5.35, "T_min": -15.0, "T_amb_max": 40.0},
            module=PANEL_580W, inverter_catalog=INVERTER_CATALOG, battery_spec=BATTERY_LFP_51V,
            ampacity_table={}, prices={"panel_unit": (18000, 20000)}, lengths_m=None,
            t_imp=55.0, t_exp=8.13, bill_kwh_month=600.0, system_mode="off_grid",
            backup_needed=True, export_wanted=False, connection_phase="single_phase",
        )
        self.assertEqual(res["status"], "needs_input")
        self.assertIn("city.Y_winter", res["missing_inputs"])
        self.assertIn("ampacity_table", res["missing_inputs"])
        self.assertIn("lengths_m", res["missing_inputs"])
        self.assertIn("prices.as_of_date", res["missing_inputs"])

    def test_hybrid_without_battery_returns_needs_input(self):
        res = run_design_pipeline(
            city=CITIES["Lahore"], module=PANEL_580W, inverter_catalog=INVERTER_CATALOG,
            battery_spec=None, ampacity_table=AMPACITY_TABLE, prices=PRICES_PKR,
            lengths_m=DEFAULT_LENGTHS_M, t_imp=55.0, t_exp=8.13,
            bill_kwh_month=600.0, sanctioned_load_kw=10.0, system_mode="hybrid",
            backup_needed=True, export_wanted=False, connection_phase="three_phase",
        )
        self.assertEqual(res["status"], "needs_input")
        self.assertIn("battery_spec", res["missing_inputs"])

    def test_malformed_appliances_no_crash(self):
        bad_apps = [
            {"name": "Missing hours", "wattage": 500, "qty": 1},
            {"name": "String watts", "wattage": "1200", "qty": 1, "hours_day": 2},
            {"name": "NaN hours", "wattage": 100, "qty": 1, "hours_day": float("nan")},
        ]
        load, c1 = calc_load(bad_apps, None, None)
        self.assertFalse(_get_check(c1, "C1.1")["passed"])
        self.assertEqual(load["E_day"], 0.0)

        res = run_design_pipeline(
            city=CITIES["Lahore"], module=PANEL_580W, inverter_catalog=INVERTER_CATALOG,
            battery_spec=BATTERY_LFP_51V, ampacity_table=AMPACITY_TABLE, prices=PRICES_PKR,
            lengths_m=DEFAULT_LENGTHS_M, t_imp=55.0, t_exp=8.13,
            appliances=bad_apps, sanctioned_load_kw=10.0, system_mode="hybrid",
            export_wanted=False, connection_phase="three_phase",
        )
        self.assertEqual(res["status"], "hard_fail")

    def test_zero_and_negative_bill_hard_fail(self):
        for bad_bill in (0.0, -100.0):
            res = run_design_pipeline(
                city=CITIES["Lahore"], module=PANEL_580W, inverter_catalog=INVERTER_CATALOG,
                battery_spec=BATTERY_LFP_51V, ampacity_table=AMPACITY_TABLE, prices=PRICES_PKR,
                lengths_m=DEFAULT_LENGTHS_M, t_imp=55.0, t_exp=8.13,
                bill_kwh_month=bad_bill, sanctioned_load_kw=10.0, system_mode="hybrid",
                export_wanted=False, connection_phase="three_phase",
            )
            self.assertEqual(res["status"], "hard_fail")
            self.assertFalse(_get_check(res["checks"], "C1.1")["passed"])

    def test_pipeline_catches_forced_ns_zero_and_bad_vsys(self):
        res = run_design_pipeline(
            city=CITIES["Quetta"], module=PANEL_580W, inverter_catalog=INVERTER_CATALOG,
            battery_spec=BATTERY_LFP_51V, ampacity_table=AMPACITY_TABLE, prices=PRICES_PKR,
            lengths_m=DEFAULT_LENGTHS_M, t_imp=55.0, t_exp=8.13,
            bill_kwh_month=600.0, sanctioned_load_kw=10.0, system_mode="hybrid",
            export_wanted=False, connection_phase="three_phase", forced_n_s=0,
        )
        self.assertEqual(res["status"], "hard_fail")
        self.assertIn("error", res)

    def test_unknown_chemistry_rejected(self):
        bad_batt = dict(BATTERY_LFP_51V, chemistry="LiFePO4")
        res = run_design_pipeline(
            city=CITIES["Lahore"], module=PANEL_580W, inverter_catalog=INVERTER_CATALOG,
            battery_spec=bad_batt, ampacity_table=AMPACITY_TABLE, prices=PRICES_PKR,
            lengths_m=DEFAULT_LENGTHS_M, t_imp=55.0, t_exp=8.13,
            bill_kwh_month=600.0, sanctioned_load_kw=10.0, system_mode="hybrid",
            export_wanted=False, connection_phase="three_phase",
        )
        self.assertEqual(res["status"], "needs_input")
        self.assertTrue(any("chemistry" in m for m in res["missing_inputs"]))

    def test_ongrid_overrides_contradictory_backup_flag(self):
        """system_mode='on_grid' must stay on-grid with no battery even if default backup_needed=True."""
        res = run_design_pipeline(
            city=CITIES["Lahore"], module=PANEL_580W, inverter_catalog=INVERTER_CATALOG,
            battery_spec=None, ampacity_table=AMPACITY_TABLE, prices=PRICES_PKR,
            lengths_m=DEFAULT_LENGTHS_M, t_imp=55.0, t_exp=11.30,
            bill_kwh_month=500.0, system_mode="on_grid", connection_phase="three_phase",
            sanctioned_load_kw=10.0, export_wanted=True, backup_needed=True, h_bk=0.0,
        )
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["design"]["inverter"]["topology"], "on_grid")
        self.assertIsNone(res["design"]["battery"])

    def test_zero_panel_values_are_a_clean_input_error(self):
        bad = dict(PANEL_580W, area_m2=0.0, v_oc=0.0, i_sc=0.0)
        res = self._pipe(module=bad)
        self.assertEqual(res["status"], "needs_input")
        for k in ("area_m2", "v_oc", "i_sc"):
            self.assertIn(f"module.{k} (must be a number > 0)", res["missing_inputs"])

    def test_impossible_backup_hours_stop_at_stage_1(self):
        res = self._pipe(h_bk=1000.0)
        self.assertEqual(res["status"], "hard_fail")
        failed = [c["id"] for c in res["checks"] if not c["passed"] and c["severity"] == "hard"]
        self.assertEqual(failed, ["C1.6"])


class TestAutoFix(EngineTestCase):
    """Deterministic auto-fixes and what they may and may not change."""

    def test_cold_voc_fix_respects_the_roof_and_trims_a_one_mppt_string(self):
        # Roof fits 9 panels (27.86 m2) but NOT 10 panels (30.96 m2) after a 2x5S split: 9 panels have no legal
        # layout (1x9S breaks cold Voc, 3x3S is below the MPPT window), so the fix takes the largest legal layout
        # that fits the roof (8 panels) instead of a 10-panel array that breaks C2.1.
        res = run_design_pipeline(
            city=CITIES["Quetta"], module=PANEL_580W,
            inverter_catalog=[dict(INVERTER_CATALOG[2], phase="three_phase")],
            battery_spec=BATTERY_LFP_51V, ampacity_table=AMPACITY_TABLE, prices=PRICES_PKR,
            lengths_m=DEFAULT_LENGTHS_M, t_imp=55.0, t_exp=8.13,
            bill_kwh_month=750.0, sanctioned_load_kw=10.0, system_mode="hybrid",
            connection_phase="three_phase", export_wanted=False,
            a_roof_m2=28.0, forced_n_s=9, forced_n_strings=1, auto_fix=True,
        )
        self.assertEqual(res["status"], "ok")
        self.assertTrue(_get_check(res["checks"], "C2.1")["passed"])
        self.assertEqual(res["fixes_applied"][0]["old_panels"], 9)
        self.assertEqual(res["fixes_applied"][0]["new_panels"], 8)
        self.assertIn("roof", res["fixes_applied"][0]["action"])

        # Without a roof limit the fix goes up to the next legal layout (2x5S = 10 panels)
        res_up = run_design_pipeline(
            city=CITIES["Quetta"], module=PANEL_580W,
            inverter_catalog=[dict(INVERTER_CATALOG[2], phase="three_phase")],
            battery_spec=BATTERY_LFP_51V, ampacity_table=AMPACITY_TABLE, prices=PRICES_PKR,
            lengths_m=DEFAULT_LENGTHS_M, t_imp=55.0, t_exp=8.13,
            bill_kwh_month=750.0, sanctioned_load_kw=10.0, system_mode="hybrid",
            connection_phase="three_phase", export_wanted=False,
            forced_n_s=9, forced_n_strings=1, auto_fix=True,
        )
        self.assertEqual(res_up["design"]["strings"]["N_mod_final"], 10)

        # 1-MPPT inverter whose MPPT input takes one string only: the only legal fix is to trim the string (1x8S)
        inv_1mppt = dict(INVERTER_CATALOG[2], phase="three_phase", mppt_count=1)
        res_1m = run_design_pipeline(
            city=CITIES["Quetta"], module=PANEL_580W, inverter_catalog=[inv_1mppt],
            battery_spec=BATTERY_LFP_51V, ampacity_table=AMPACITY_TABLE, prices=PRICES_PKR,
            lengths_m=DEFAULT_LENGTHS_M, t_imp=55.0, t_exp=8.13,
            bill_kwh_month=750.0, sanctioned_load_kw=10.0, system_mode="hybrid",
            connection_phase="three_phase", export_wanted=False,
            forced_n_s=9, forced_n_strings=1, auto_fix=True,
        )
        self.assertEqual(res_1m["status"], "ok")
        self.assertEqual((res_1m["design"]["strings"]["N_strings"], res_1m["design"]["strings"]["N_s"]), (1, 8))
        self.assertTrue(_get_check(res_1m["checks"], "C3.1")["passed"])


class TestLoadModel(EngineTestCase):
    """Stage 1: daily energy, peak, surge and backup load."""

    def test_resistive_load_excluded_from_surge_increment(self):
        apps = [{"name": "Heater", "wattage": 2000.0, "qty": 1, "hours_day": 2.0, "surge_factor": 1.0}]
        load, _ = calc_load(apps, None, None, k_c=0.7)
        self.assertEqual(load["P_peak"], 2000.0)  # one heater runs at its full 2000 W (k_c only diversifies ACROSS loads)
        self.assertEqual(load["P_surge"], 2000.0)  # resistive: no start-up increment

    def test_missing_appliance_name_on_heavy_backup_no_crash(self):
        apps = [{"wattage": 1500.0, "qty": 1, "hours_day": 2.0, "is_backup": True, "surge_factor": 5.0}]
        load, c1 = calc_load(apps, None, None)
        self.assertFalse(_get_check(c1, "C1.4")["passed"])
        self.assertEqual(load["E_day"], 3.0)


class TestPVSizing(EngineTestCase):
    """Stage 2: array size and what it reports."""

    def test_pv_propagates_panel_wattage_and_model(self):
        """Stage 2 propagates actual module wattage and model name instead of hardcoding 580W."""
        panel_610 = dict(PANEL_580W, model="610W N-Type Bifacial", p_mp=610.0)
        pv, _ = size_pv_array({"E_day": 23.91, "E_bk": 4.0}, CITIES["Quetta"], panel_610, "hybrid")
        self.assertEqual(pv["panel_p_mp"], 610.0)
        self.assertEqual(pv["panel_model"], "610W N-Type Bifacial")


class TestStrings(EngineTestCase):
    """Stage 4: string layout and the MPPT window checks."""

    def test_string_optimizer_respects_vmppt_max_and_incompatible_window(self):
        # Narrow Vmppt window where N_s_min > N_s_max
        bad_inv = dict(INVERTER_CATALOG[0], v_dc_max=200.0, v_mppt_min=180.0, v_mppt_max=195.0, v_start=180.0)
        str_res, c3 = size_strings({"N_mod": 6, "P_pv_real": 3.48}, PANEL_580W, bad_inv, CITIES["Quetta"])
        self.assertGreater(str_res["N_s_min"], str_res["N_s_max"])
        self.assertFalse(_get_check(c3, "C3.2")["passed"])

    def test_c3_7_advice_matches_the_side_of_the_ratio(self):
        """A small array on a big inverter is told to add panels / pick a smaller inverter, never to remove a panel."""
        res = run_design_pipeline(
            city=CITIES["Quetta"], module=PANEL_580W, inverter_catalog=INVERTER_CATALOG,
            battery_spec=BATTERY_LFP_51V, ampacity_table=AMPACITY_TABLE, prices=PRICES_PKR,
            t_imp=55.0, t_exp=0.0, lengths_m=DEFAULT_LENGTHS_M,
            bill_kwh_year=8.0 * 365.0, system_mode="hybrid", grid_status="frequent_outages",
            backup_needed=True, export_wanted=False, connection_phase="three_phase", h_bk=4.0,
        )
        c37 = _get_check(res["checks"], "C3.7")
        self.assertLess(c37["value"], 0.9)
        self.assertFalse(c37["passed"])
        self.assertIn("add panels", c37["fix"])
        self.assertNotIn("Reduce array", c37["fix"])


class TestInverterSelection(EngineTestCase):
    """Stage 3: inverter choice and the C4 checks."""

    def test_c2_2_uses_inverter_ac_rating(self):
        pv, c2 = size_pv_array(
            {"E_day": 25.0, "E_bk": 0.0}, CITIES["Quetta"], PANEL_580W,
            "on_grid", sanctioned_load_kw=5.0, export_enabled=True, inverter_ac_kw=6.0,
        )
        c2_2 = _get_check(c2, "C2.2")
        self.assertFalse(c2_2["passed"])
        self.assertEqual(c2_2["value"], 6.0)

    def test_wrong_phase_inverter_hard_fails_c4_8(self):
        _, c4 = select_inverter(
            {"E_day": 30.0, "P_peak": 3000.0, "P_surge": 4500.0, "P_bk": 0.0, "E_bk": 0.0, "P_surge_bk": 0.0},
            {"P_pv_real": 5.8}, [INVERTER_CATALOG[1]], "reliable", False, True, "single_phase", sanctioned_load_kw=7.0,
        )
        self.assertFalse(_get_check(c4, "C4.8")["passed"])
        self.assertEqual(_get_check(c4, "C4.8")["severity"], "hard")

    def test_inverter_selection_respects_battery_voltage(self):
        """Small 48V LFP system must pick a 48V inverter instead of crashing on a 24V catalog unit."""
        res = run_design_pipeline(
            city=CITIES["Quetta"], module=PANEL_580W, inverter_catalog=INVERTER_CATALOG,
            battery_spec=BATTERY_LFP_51V, ampacity_table=AMPACITY_TABLE, prices=PRICES_PKR,
            lengths_m=DEFAULT_LENGTHS_M, t_imp=55.0, t_exp=11.30,
            bill_kwh_month=300.0, system_mode="off_grid", connection_phase="single_phase",
            h_bk=4.0,
        )
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["design"]["inverter"]["v_sys"], 48.0)


class TestBattery(EngineTestCase):
    """Stage 5: battery bank sizing."""

    def test_v_batt_min_ratio_for_51v_and_2v_cells(self):
        load = {"E_day": 10.0, "P_peak": 2000.0, "P_surge": 3000.0, "P_bk": 1000.0, "E_bk": 4.0, "P_surge_bk": 1500.0}
        inv_51 = dict(INVERTER_CATALOG[2], v_sys=51.2)
        bat_lfp, _ = size_battery(load, inv_51, BATTERY_LFP_51V, CITIES["Lahore"], work_mode="SUB")
        self.assertEqual(bat_lfp["V_batt_min"], 48.0)

        cell_2v = dict(BATTERY_TUBULAR_12V, v_nom=2.0, c_ah=500.0)
        bat_2v, _ = size_battery(load, INVERTER_CATALOG[2], cell_2v, CITIES["Quetta"], work_mode="SUB")
        self.assertEqual(bat_2v["N_series"], 24)
        self.assertEqual(bat_2v["V_batt_min"], 46.0)  # flooded cutoff 11.5 V per 12 V block (1.917 V per cell)

    def test_battery_result_carries_dod_and_discharge_efficiency(self):
        """The real pipeline's battery result carries dod/eta_dis, so the off-grid savings cap uses the actual spec."""
        def offgrid(spec):
            return run_design_pipeline(
                city=CITIES["Quetta"], module=PANEL_580W, inverter_catalog=INVERTER_CATALOG,
                battery_spec=spec, ampacity_table=AMPACITY_TABLE, prices=PRICES_PKR,
                t_imp=55.0, t_exp=0.0, lengths_m=DEFAULT_LENGTHS_M,
                bill_kwh_year=20.0 * 365.0, system_mode="off_grid", grid_status="no_grid",
                backup_needed=True, export_wanted=False, connection_phase="single_phase", h_bk=4.0,
            )
        res = offgrid(BATTERY_LFP_51V)
        bat = res["design"]["battery"]
        self.assertEqual(bat["dod"], BATTERY_LFP_51V["dod"])
        self.assertEqual(bat["eta_dis"], BATTERY_LFP_51V["eta_dis"])
        self.assertEqual(res["design"]["financials"]["self_consumption_share"], 1.0)
        custom = dict(BATTERY_LFP_51V, dod=0.90, eta_dis=0.95)
        bat_c = offgrid(custom)["design"]["battery"]
        self.assertEqual((bat_c["dod"], bat_c["eta_dis"]), (0.90, 0.95))


class TestProtection(EngineTestCase):
    """Stage 6: cables, breakers, fuses, SPDs and the C6 checks."""

    def test_ac_cable_real_vd_and_unforced_c6_no_bogus_fix(self):
        str_1 = {"N_s": 5, "N_strings": 1, "N_p_per_mppt": 1, "N_mod_final": 5,
                 "P_pv_real_final": 2.9, "V_oc_max_str": 285.0, "V_mp_stc_str": 216.5, "V_mp_hot_str": 188.0, "k_bif": 1.0}
        bos, c6 = size_cables_and_protection(
            str_1, PANEL_580W, INVERTER_CATALOG[0], None,
            {"pv_to_inv": 20.0, "inv_to_batt": 2.0, "inv_to_main": 1000.0}, AMPACITY_TABLE,
        )
        self.assertGreater(bos["cables"]["ac"]["vd_pct"], 3.0)
        self.assertNotEqual(bos["cables"]["ac"]["vd_pct"], 1.0)
        self.assertFalse(_get_check(c6, "C6.2")["passed"])

        # Unforced long PV cable must not emit bogus "Released forced" fix entries
        res = run_design_pipeline(
            city=CITIES["Quetta"], module=PANEL_580W, inverter_catalog=[INVERTER_CATALOG[1]],
            battery_spec=None, ampacity_table=AMPACITY_TABLE, prices=PRICES_PKR,
            lengths_m={"pv_to_inv": 2000.0, "inv_to_batt": 2.0, "inv_to_main": 15.0},
            t_imp=60.0, t_exp=8.13, bill_kwh_year=10000.0, sanctioned_load_kw=7.0,
            system_mode="on_grid", backup_needed=False, export_wanted=True, connection_phase="three_phase",
        )
        self.assertEqual(res["status"], "hard_fail")
        self.assertEqual(res["fixes_applied"], [])

    def test_breaker_coordination_in_le_iz(self):
        # 6 kW hybrid battery: I_B=164.5 A -> 200 A breaker requires >= 70 mm2 (234 A), NOT 50 mm2 (181.8 A)
        str_6 = {"N_s": 5, "N_strings": 2, "N_p_per_mppt": 1, "N_mod_final": 10,
                 "P_pv_real_final": 5.8, "V_oc_max_str": 276.4, "V_mp_stc_str": 216.5, "V_mp_hot_str": 183.8, "k_bif": 1.0}
        bat_6 = {"chemistry": "LFP", "V_bank_nom": 51.2, "V_batt_min": 48.0, "I_ch_set": 100.0, "N_units": 2}
        bos, c6 = size_cables_and_protection(str_6, PANEL_580W, INVERTER_CATALOG[2], bat_6, DEFAULT_LENGTHS_M, AMPACITY_TABLE)
        self.assertEqual(bos["protection"]["bat_breaker"]["rating_a"], 200)
        self.assertGreaterEqual(bos["cables"]["battery"]["i_z"], 200.0)
        self.assertEqual(bos["cables"]["battery"]["mm2"], 70.0)
        self.assertTrue(_get_check(c6, "C6.1")["passed"])

    def test_string_ampacity_keys_and_fail_closed(self):
        str_amp = {str(k): v for k, v in AMPACITY_TABLE.items()}
        str_1 = {"N_s": 5, "N_strings": 1, "N_p_per_mppt": 1, "N_mod_final": 5,
                 "P_pv_real_final": 2.9, "V_oc_max_str": 285.0, "V_mp_stc_str": 216.5, "V_mp_hot_str": 188.0, "k_bif": 1.0}
        bos, c6 = size_cables_and_protection(str_1, PANEL_580W, INVERTER_CATALOG[0], None, DEFAULT_LENGTHS_M, str_amp)
        self.assertTrue(_get_check(c6, "C6.1")["passed"])
        self.assertGreater(bos["cables"]["pv"]["i_z"], 0.0)

        # Missing gauge fails closed (0.0 A) instead of fabricated 44/100/36 A
        partial_amp = {1.5: {"pvc_45c": 15.4}}
        bos_bad, c6_bad = size_cables_and_protection(str_1, PANEL_580W, INVERTER_CATALOG[0], None, DEFAULT_LENGTHS_M, partial_amp, forced_pv_cable_mm2=4.0)
        self.assertEqual(bos_bad["cables"]["pv"]["i_z"], 0.0)
        self.assertFalse(_get_check(c6_bad, "C6.1")["passed"])

    def test_10kw_hybrid_breaker_above_250a(self):
        str_10 = {"N_s": 10, "N_strings": 2, "N_p_per_mppt": 1, "N_mod_final": 20, "P_pv_real_final": 11.6,
                  "V_oc_max_str": 570.9, "V_mp_stc_str": 433.0, "V_mp_hot_str": 376.5, "k_bif": 1.0}
        bat_10 = {"chemistry": "LFP", "V_bank_nom": 51.2, "V_batt_min": 48.0, "I_ch_set": 100.0, "N_units": 4}
        bos, c6 = size_cables_and_protection(str_10, PANEL_580W, INVERTER_CATALOG[3], bat_10, DEFAULT_LENGTHS_M, AMPACITY_TABLE)
        self.assertEqual(bos["protection"]["bat_breaker"]["rating_a"], 315)
        self.assertGreaterEqual(bos["protection"]["bat_breaker"]["rating_a"], bos["cables"]["battery"]["i_b"])
        # 315 A > one 95 mm2 (285.4 A): the smallest parallel pair that carries it is 2 x 70 mm2,
        # 2 x 234.0 x 0.85 = 397.8 A (IEC 60364-5-52 Table B.52.17, conductors of one circuit side by side)
        self.assertEqual((bos["cables"]["battery"]["runs"], bos["cables"]["battery"]["mm2"]), (2, 70.0))
        self.assertEqual(bos["cables"]["battery"]["i_z"], 397.8)
        self.assertTrue(_get_check(c6, "C6.1")["passed"])
        # A table that cannot carry it even with three parallel runs (largest 25 mm2: 3 x 120.1 x 0.79 = 284.6 A < 315 A)
        small = {k: v for k, v in AMPACITY_TABLE.items() if k <= 25.0}
        _, c6s = size_cables_and_protection(str_10, PANEL_580W, INVERTER_CATALOG[3], bat_10, DEFAULT_LENGTHS_M, small)
        self.assertFalse(_get_check(c6s, "C6.1")["passed"])

    def test_long_pv_and_battery_cable_no_4mm2_or_25mm2_fallback(self):
        str_10 = {"N_s": 10, "N_strings": 2, "N_p_per_mppt": 1, "N_mod_final": 20, "P_pv_real_final": 11.6,
                  "V_oc_max_str": 570.9, "V_mp_stc_str": 433.0, "V_mp_hot_str": 376.5, "k_bif": 1.0}
        bat_6 = {"chemistry": "LFP", "V_bank_nom": 51.2, "V_batt_min": 48.0, "I_ch_set": 100.0, "N_units": 2}
        bos, c6 = size_cables_and_protection(
            str_10, PANEL_580W, INVERTER_CATALOG[2], bat_6,
            {"pv_to_inv": 2000.0, "inv_to_batt": 50.0, "inv_to_main": 15.0}, AMPACITY_TABLE,
        )
        self.assertEqual(bos["cables"]["pv"]["mm2"], 95.0)
        self.assertEqual(bos["cables"]["battery"]["mm2"], 95.0)
        self.assertFalse(_get_check(c6, "C6.2")["passed"])

    def test_combined_pv_array_current_scales_with_np_and_kbif(self):
        str_2p = {"N_s": 5, "N_strings": 2, "N_p_per_mppt": 2, "N_mod_final": 10, "P_pv_real_final": 5.8,
                  "V_oc_max_str": 285.0, "V_mp_stc_str": 216.5, "V_mp_hot_str": 188.0, "k_bif": 1.1}
        bos, _ = size_cables_and_protection(str_2p, PANEL_580W, INVERTER_CATALOG[2], None, DEFAULT_LENGTHS_M, AMPACITY_TABLE)
        expected_ib = round(1.25 * PANEL_580W["i_sc"] * 1.1 * 2, 1)
        self.assertEqual(bos["cables"]["pv"]["i_b"], expected_ib)

    def test_ambient_c_derates_above_45c(self):
        str_1 = {"N_s": 5, "N_strings": 1, "N_p_per_mppt": 1, "N_mod_final": 5,
                 "P_pv_real_final": 2.9, "V_oc_max_str": 285.0, "V_mp_stc_str": 216.5, "V_mp_hot_str": 188.0, "k_bif": 1.0}
        bos_45, _ = size_cables_and_protection(str_1, PANEL_580W, INVERTER_CATALOG[0], None, DEFAULT_LENGTHS_M, AMPACITY_TABLE, ambient_c=45.0)
        bos_55, _ = size_cables_and_protection(str_1, PANEL_580W, INVERTER_CATALOG[0], None, DEFAULT_LENGTHS_M, AMPACITY_TABLE, ambient_c=55.0)
        self.assertGreater(bos_55["cables"]["ac"]["mm2"], bos_45["cables"]["ac"]["mm2"])

    def test_c6_1_message_prints_the_true_comparison(self):
        """With a table ending at 25 mm2 (not even 3 parallel runs carry 315 A), the text must say '>'."""
        small = {k: v for k, v in AMPACITY_TABLE.items() if k <= 25.0}
        c61 = _get_check(self._pipe(ampacity_table=small)["checks"], "C6.1")
        self.assertFalse(c61["passed"])
        batt = [p for p in c61["message"].split("; ") if p.startswith("Batt")][0]
        self.assertIn("I_n=315A > I_z=", batt)
        self.assertNotIn("I_n=315A <= I_z=", c61["message"])
        ok = _get_check(self._pipe()["checks"], "C6.1")  # the 95 mm2 table: 2 x 70 mm2 in parallel carries it
        self.assertTrue(ok["passed"])
        self.assertIn("Batt 2 x 70mm2 (I_B=271.3A <= I_n=315A <= I_z=397.8A)", ok["message"])

    def test_c6_2_value_is_the_worst_circuit(self):
        c62 = _get_check(self._pipe(lengths_m={"pv_to_inv": 500.0, "inv_to_batt": 50.0, "inv_to_main": 500.0})["checks"], "C6.2")
        self.assertFalse(c62["passed"])
        batt_pct = float(c62["message"].split("Batt ")[1].split("%")[0])
        self.assertEqual(c62["value"], round(batt_pct, 2))
        self.assertGreater(c62["value"], 1.0)

    def test_c6_2_fails_when_hot_pv_drop_exceeds_limit(self):
        """PV volt drop is judged at hot Vmp (lowest string voltage), not only at STC."""
        strings = {
            "N_s": 5, "N_strings": 1, "N_p_per_mppt": 1, "N_mod_final": 5,
            "P_pv_real_final": 2.9, "V_mp_stc_str": 216.5,
            "V_mp_hot_str": 188.25, "V_oc_max_str": 285.45, "k_bif": 1,
        }
        lengths = dict(DEFAULT_LENGTHS_M, pv_to_inv=70.0, inv_to_main=1.0)
        bos, checks = size_cables_and_protection(
            strings, PANEL_580W, INVERTER_CATALOG[0], None, lengths, AMPACITY_TABLE, forced_pv_cable_mm2=10.0,
        )
        self.assertAlmostEqual(bos["cables"]["pv"]["vd_pct"], 1.95, places=2)
        self.assertAlmostEqual(bos["cables"]["pv"]["vd_hot_pct"], 2.24, places=2)
        c62 = _get_check(checks, "C6.2")
        self.assertFalse(c62["passed"])
        self.assertEqual(c62["value"], 2.24)
        # Without a forced size the engine picks a cable that passes at hot Vmp too.
        bos2, checks2 = size_cables_and_protection(strings, PANEL_580W, INVERTER_CATALOG[0], None, lengths, AMPACITY_TABLE)
        self.assertLessEqual(bos2["cables"]["pv"]["vd_hot_pct"], 2.0)
        self.assertTrue(_get_check(checks2, "C6.2")["passed"])

    def test_c6_6_does_not_claim_a_site_measurement(self):
        c66 = _get_check(self._pipe()["checks"], "C6.6")
        self.assertEqual(c66["value"], "not measured")
        self.assertIn("Site check required", c66["message"])
        self.assertNotIn("verified on site", c66["message"])


class TestFinancials(EngineTestCase):
    """Stage 7: CAPEX, savings, payback."""

    def test_pb_lifetime_none_when_never_pays_back(self):
        str_1 = {"N_mod_final": 10, "P_pv_real_final": 5.8}
        high_prices = dict(PRICES_PKR, inverter=(5000000, 5000000))
        fin, _ = calc_cost_and_payback(
            str_1, INVERTER_CATALOG[2], None, {}, high_prices, t_imp=10.0, t_exp=5.0, e_yr_1=5000.0, e_day=15.0
        )
        self.assertIsNone(fin["PB_lifetime"])

    def test_c7_1_validates_all_bom_items_and_pb_simple_none(self):
        str_1 = {"N_mod_final": 10, "P_pv_real_final": 5.8}
        zero_bos = dict(PRICES_PKR, structure_per_kwp=(0, 0), bos_lump=(0, 0), labour=(0, 0), net_meter=(0, 0))
        _, c7 = calc_cost_and_payback(str_1, INVERTER_CATALOG[2], None, {}, zero_bos, 55.0, 8.13, e_yr_1=9000.0, e_day=20.0)
        self.assertFalse(_get_check(c7, "C7.1")["passed"])

        inverted = dict(PRICES_PKR, panel_unit=(25000, 18000))
        _, c7_inv = calc_cost_and_payback(str_1, INVERTER_CATALOG[2], None, {}, inverted, 55.0, 8.13, e_yr_1=9000.0, e_day=20.0)
        self.assertFalse(_get_check(c7_inv, "C7.1")["passed"])

        fin_neg, c7_neg = calc_cost_and_payback(str_1, INVERTER_CATALOG[2], None, {}, PRICES_PKR, 1.0, 0.5, e_yr_1=100.0, e_day=1.0)
        self.assertIsNone(fin_neg["PB_simple"])
        self.assertFalse(_get_check(c7_neg, "C7.5")["passed"])

    def test_capex_breakdown_matches_totals_and_zero_export(self):
        """Stage 7 capex_breakdown sums to C_cap_low/high and zeroes net_meter on zero_export."""
        res_exp = run_design_pipeline(
            city=CITIES["Quetta"], module=PANEL_580W, inverter_catalog=INVERTER_CATALOG,
            battery_spec=None, ampacity_table=AMPACITY_TABLE, prices=PRICES_PKR,
            t_imp=60.0, t_exp=8.13, lengths_m=DEFAULT_LENGTHS_M,
            bill_kwh_year=34.32 * 365.0, sanctioned_load_kw=7.0,
            system_mode="on_grid", grid_status="reliable",
            backup_needed=False, export_wanted=True, connection_phase="three_phase",
            profile="commercial", export_approved=True, approved_kw=5.0,
        )
        self.assertEqual(res_exp["status"], "ok")
        fin_exp = res_exp["design"]["financials"]
        bd_exp = fin_exp["capex_breakdown"]
        self.assertEqual(set(bd_exp.keys()), {"panels", "inverter", "battery", "structure", "bos", "labour", "net_meter"})
        self.assertAlmostEqual(sum(v["low"] for v in bd_exp.values()), fin_exp["C_cap_low"], delta=2.0)
        self.assertAlmostEqual(sum(v["high"] for v in bd_exp.values()), fin_exp["C_cap_high"], delta=2.0)
        self.assertEqual(bd_exp["net_meter"]["qty"], 1)
        self.assertEqual(bd_exp["battery"]["qty"], 0)

        res_ze = run_design_pipeline(
            city=CITIES["Quetta"], module=PANEL_580W, inverter_catalog=[dict(INVERTER_CATALOG[2], phase="three_phase")],
            battery_spec=BATTERY_LFP_51V, ampacity_table=AMPACITY_TABLE, prices=PRICES_PKR,
            t_imp=55.0, t_exp=8.13, lengths_m=DEFAULT_LENGTHS_M,
            bill_kwh_month=750.0, sanctioned_load_kw=10.0,
            system_mode="hybrid", connection_phase="three_phase",
            export_wanted=False, forced_n_s=9, forced_n_strings=1, auto_fix=True,
        )
        self.assertEqual(res_ze["status"], "ok")
        bd_ze = res_ze["design"]["financials"]["capex_breakdown"]
        self.assertEqual(bd_ze["net_meter"]["qty"], 0)
        self.assertEqual(bd_ze["net_meter"]["low"], 0.0)
        self.assertEqual(bd_ze["net_meter"]["high"], 0.0)

    def test_payback_indicative_range(self):
        """calc_cost_and_payback returns PB_flat > PB_escalated, PB_simple alias, PB_label='indicative', and None if >25 yrs."""
        strings = {"N_mod_final": 10, "P_pv_real_final": 5.8}
        inv = INVERTER_CATALOG[2]
        bat = {"N_units": 2, "chemistry": "LFP"}
        fin, _ = calc_cost_and_payback(
            strings, inv, bat, {}, PRICES_PKR,
            t_imp=55.0, t_exp=8.13, profile="home", export_mode="net_billing",
            e_yr_1=9500.0, e_day=24.0,
        )
        self.assertIsNotNone(fin["PB_flat"])
        self.assertIsNotNone(fin["PB_escalated"])
        self.assertEqual(fin["PB_simple"], fin["PB_flat"])
        self.assertEqual(fin["PB_label"], "indicative")
        self.assertEqual(fin["S_1_flat"], fin["S_1"])
        self.assertEqual(fin["S_1_escalated"], fin["S_1"])
        self.assertGreater(fin["PB_flat"], fin["PB_escalated"])
        # Energy-balance model: this battery has no E_batt_real, so no cycle is credited; self-use = daytime load
        # 9.6 kWh/day (3504 kWh/yr), the rest exported. Escalated payback includes O&M and replacements (none before
        # year 10). Hand-computed: S_1 = 228,930, PB_flat = 1,413,700 / 228,930 = 6.18, PB_escalated = 5.64.
        self.assertAlmostEqual(fin["PB_flat"], 6.18, delta=0.005)
        self.assertAlmostEqual(fin["PB_escalated"], 5.64, delta=0.005)

        # Positive savings but payback > 25 years -> None and distinct C7.3 message
        fin_never, checks_never = calc_cost_and_payback(
            strings, inv, bat, {}, PRICES_PKR,
            t_imp=3.0, t_exp=0.5, profile="home", export_mode="net_billing",
            e_yr_1=9500.0, e_day=24.0,
        )
        self.assertGreater(fin_never["S_1"], 0.0)
        self.assertIsNone(fin_never["PB_flat"])
        self.assertIsNone(fin_never["PB_escalated"])
        self.assertIsNone(fin_never["PB_simple"])
        c73_never = _get_check(checks_never, "C7.3")
        self.assertFalse(c73_never["passed"])
        self.assertIn("longer than 25 years", c73_never["message"])
        self.assertNotIn("<= 0", c73_never["message"])

        # Exact 25.0-year boundary consistency between PB_flat and C7.3
        fin_ze, _ = calc_cost_and_payback(
            strings, inv, bat, {}, PRICES_PKR,
            t_imp=55.0, t_exp=0.0, profile="home", export_mode="zero_export",
            e_yr_1=9500.0, e_day=24.0,
        )
        c_cap_mid = 0.5 * (fin_ze["C_cap_low"] + fin_ze["C_cap_high"])
        gross_base = fin_ze["S_1"] + 0.01 * c_cap_mid
        # (1 + 1e-6): S_1 is rounded to whole PKR in the result, so aim a hair inside the boundary (float-safe).
        t_imp_exact_25 = 55.0 * ((c_cap_mid / 25.0) + 0.01 * c_cap_mid) / gross_base * (1.0 + 1e-6)
        fin_25, checks_25 = calc_cost_and_payback(
            strings, inv, bat, {}, PRICES_PKR,
            t_imp=t_imp_exact_25, t_exp=0.0, profile="home", export_mode="zero_export",
            e_yr_1=9500.0, e_day=24.0,
        )
        self.assertEqual(fin_25["PB_flat"], 25.0)
        # Spec: flag when PB_simple >= 25 years, so exactly 25.0 is flagged.
        self.assertFalse(_get_check(checks_25, "C7.3")["passed"])
        fin_24, checks_24 = calc_cost_and_payback(
            strings, inv, bat, {}, PRICES_PKR,
            t_imp=t_imp_exact_25 * 1.01, t_exp=0.0, profile="home", export_mode="zero_export",
            e_yr_1=9500.0, e_day=24.0,
        )
        self.assertLess(fin_24["PB_flat"], 25.0)
        # Simple payback under 25 years, but with O&M and battery/inverter replacements it is never repaid:
        # PB_escalated is None and C7.3 must flag it (soft).
        self.assertIsNone(fin_24["PB_escalated"])
        c73_24 = _get_check(checks_24, "C7.3")
        self.assertFalse(c73_24["passed"])
        self.assertEqual(c73_24["severity"], "soft")
        self.assertIn("not repaid within 25 years", c73_24["message"])
        _, checks_ok = calc_cost_and_payback(
            strings, inv, bat, {}, PRICES_PKR, t_imp=55.0, t_exp=8.13, profile="home", export_mode="net_billing",
            e_yr_1=9500.0, e_day=24.0,
        )
        self.assertTrue(_get_check(checks_ok, "C7.3")["passed"])  # 6.18 / 5.64 years

    def test_savings_one_self_consumption_model(self):
        """Zero export never saves more than net billing (same house); off-grid savings are capped by what the system can serve."""
        strings = {"N_mod_final": 10, "P_pv_real_final": 5.8}
        inv = INVERTER_CATALOG[2]
        lfp = {"N_units": 2, "chemistry": "LFP", "E_batt_real": 10.0, "dod": 0.8, "eta_dis": 0.97}

        def run(mode, bat, e_day=24.0):
            fin, _ = calc_cost_and_payback(
                strings, inv, bat, {}, PRICES_PKR, t_imp=55.0, t_exp=8.13, profile="home",
                export_mode=mode, e_yr_1=9500.0, e_day=e_day,
            )
            return fin

        # Same house: zero export <= net billing, with and without a battery (concrete values, energy balance:
        # 26.03 kWh/day generated; 9.6 kWh daytime load served directly; one LFP cycle 10 x 0.8 x 0.97 x 0.95 = 7.372 kWh
        # shifted; net billing exports the rest after 7.372 / 0.92 kWh charging; zero export curtails it).
        self.assertEqual(run("net_billing", lfp)["S_1"], 353145.0)
        self.assertEqual(run("zero_export", lfp)["S_1"], 328176.0)
        self.assertEqual(run("net_billing", None)["S_1"], 229467.0)  # O&M at the 12k floor
        self.assertEqual(run("zero_export", None)["S_1"], 180720.0)
        for bat in (lfp, None):
            self.assertLessEqual(run("zero_export", bat)["S_1"], run("net_billing", bat)["S_1"])
        # Even with no export credit at all, net billing never looks worse (O&M is not charged on the net meter).
        lead = {"N_units": 4, "chemistry": "lead_acid", "E_batt_real": 9.6}
        for t_exp in (0.0, 8.13):
            fins = {m: calc_cost_and_payback(strings, inv, lead, {}, PRICES_PKR, t_imp=55.0, t_exp=t_exp,
                                             export_mode=m, e_yr_1=9500.0, e_day=24.0)[0]["S_1"]
                    for m in ("net_billing", "zero_export")}
            self.assertLessEqual(fins["zero_export"], fins["net_billing"], t_exp)

        # Off-grid: a smaller battery serves less energy, so it saves less; a big battery serves the whole load.
        small = {"N_units": 1, "chemistry": "LFP", "E_batt_real": 2.5, "dod": 0.8, "eta_dis": 0.97}
        big = {"N_units": 4, "chemistry": "LFP", "E_batt_real": 40.0, "dod": 0.8, "eta_dis": 0.97}
        s_small, s_mid, s_big = (run("off_grid", b) for b in (small, lfp, big))
        self.assertLess(s_small["S_1"], s_mid["S_1"])
        self.assertLess(s_mid["S_1"], s_big["S_1"])
        self.assertAlmostEqual(s_small["self_consumption_share"], 0.4768, places=3)
        self.assertAlmostEqual(s_big["self_consumption_share"], 1.0, places=6)
        self.assertEqual(s_mid["S_1"], 328176.0)
        # A small house uses at most its daily load: 4 kWh direct + min(7.372, 6 kWh evening) = 10 kWh/day = all of it.
        tiny = run("zero_export", lfp, e_day=10.0)
        self.assertAlmostEqual(tiny["self_consumption_share"], 3650.0 / 9500.0, places=4)
        # Off-grid with no known daily load: no cap, and the reported share is 1.0 (no grid, nothing exported).
        self.assertEqual(run("off_grid", None, e_day=0.0)["self_consumption_share"], 1.0)
        # Savings can never exceed the energy the house actually uses (2 kWh/day -> tiny savings).
        self.assertEqual(run("off_grid", lfp, e_day=2.0)["S_1"], 27613.0)


class TestSettingsCard(EngineTestCase):
    """Stage 8: inverter settings card."""

    def test_charge_setpoint_no_10a_floor_and_c8_4_checks_battery(self):
        small_batt = dict(BATTERY_TUBULAR_12V, c_ah=20.0, max_c_ch=0.12)
        load = {"E_day": 1.0, "P_peak": 200.0, "P_surge": 300.0, "P_bk": 50.0, "E_bk": 0.1, "P_surge_bk": 80.0}
        inv_3kw = dict(INVERTER_CATALOG[0], P_peak_served=50.0)
        bat, _ = size_battery(load, inv_3kw, small_batt, CITIES["Quetta"], work_mode="SUB", forced_n_par=1)
        self.assertClose(bat["I_ch_set"], 2.4, rel=0.001)

        # Generic card: the exact battery limit is the recommended value.
        generic_inv = dict(inv_3kw, settings_profile="generic")
        settings, c8 = build_inverter_settings(generic_inv, bat, use_case="maximize_backup", export_approved=False)
        self.assertClose(settings["max_chg_curr_a"], 2.4, rel=0.001)
        self.assertTrue(_get_check(c8, "C8.4")["passed"])

        # Voltronic Prog 02 cannot be set below 10 A, which is above this 20 Ah battery's 2.4 A limit: C8.4 must say so.
        settings_v, c8_v = build_inverter_settings(inv_3kw, bat, use_case="maximize_backup", export_approved=False)
        self.assertEqual(settings_v["max_chg_curr_a"], 10.0)
        self.assertFalse(_get_check(c8_v, "C8.4")["passed"])

        # Tampered I_ch_set above battery limit must fail C8.4 even though < inverter 60 A
        bad_bat = dict(bat, I_ch_set=10.0)
        _, c8_bad = build_inverter_settings(generic_inv, bad_bat, use_case="maximize_backup", export_approved=False)
        self.assertFalse(_get_check(c8_bad, "C8.4")["passed"])

    def test_voltronic_program_map_includes_prog_06_07_31_33_34_35(self):
        load = {"E_day": 5.0, "P_peak": 1200.0, "P_surge": 1800.0, "P_bk": 400.0, "E_bk": 2.0, "P_surge_bk": 600.0}
        inv_3kw = dict(INVERTER_CATALOG[0], P_peak_served=400.0)
        bat, _ = size_battery(load, inv_3kw, BATTERY_TUBULAR_12V, CITIES["Quetta"], work_mode="SUB")
        settings, _ = build_inverter_settings(inv_3kw, bat, use_case="maximize_backup", export_approved=False)
        pmap = settings["voltronic_program_map"]
        for key in (
            "Prog 06 (Auto Restart on Overload)",
            "Prog 07 (Auto Restart on Over-Temperature)",
            "Prog 31 (Equalization Voltage)",
            "Prog 33 (Equalization Time)",
            "Prog 34 (Equalization Timeout)",
            "Prog 35 (Equalization Interval)",
        ):
            self.assertIn(key, pmap)
        # Axpert manuals: 06 = LTE (restart on overload), 07 = TTE (restart on over-temperature), 33/34 minutes, 35 days.
        self.assertEqual(pmap["Prog 06 (Auto Restart on Overload)"], "LTE (Enabled)")
        self.assertEqual(pmap["Prog 07 (Auto Restart on Over-Temperature)"], "TTE (Enabled)")
        self.assertEqual(pmap["Prog 33 (Equalization Time)"], "60 min")
        self.assertEqual(pmap["Prog 34 (Equalization Timeout)"], "120 min")
        self.assertEqual(pmap["Prog 35 (Equalization Interval)"], "30 days")

    def test_settings_card_voltronic_vs_generic(self):
        """Single-phase Voltronic hybrid gets Prog map; 3-phase hybrid gets generic card with no Prog keys."""
        bat_48 = {"chemistry": "LFP", "V_bank_nom": 51.2, "I_ch_set": 50.0, "I_ch_batt_max": 50.0}

        # Single-phase Voltronic hybrid
        s_1ph, _ = build_inverter_settings(
            INVERTER_CATALOG[2], bat_48, "minimize_bill", export_approved=False
        )
        self.assertEqual(s_1ph["settings_profile"], "voltronic_prog")
        self.assertTrue(s_1ph["settings_card"]["brand_map"])
        self.assertIn("Prog 01 (Output Priority)", s_1ph["voltronic_program_map"])
        self.assertIn("Prog 26 (Bulk / Absorption Voltage)", s_1ph["settings_card"]["program_map"])

        # 3-phase hybrid -> generic card, no Prog keys anywhere
        s_3ph, _ = build_inverter_settings(
            INVERTER_CATALOG[3], bat_48, "minimize_bill", export_approved=True, approved_kw=10.0
        )
        self.assertEqual(s_3ph["settings_profile"], "generic")
        self.assertFalse(s_3ph["settings_card"]["brand_map"])
        self.assertIn("Follow the manufacturer manual for 10kW 3-Phase Hybrid", s_3ph["settings_card"]["note"])
        self.assertEqual(s_3ph["voltronic_program_map"], {})
        rec = s_3ph["settings_card"]["recommended_values"]
        self.assertEqual(rec["bulk_chg_v"], 56.0)
        self.assertEqual(rec["float_chg_v"], 54.0)
        self.assertEqual(rec["low_dc_cutoff_v"], 48.0)
        self.assertEqual(rec["max_chg_curr_a"], 50.0)
        self.assertEqual(rec["work_mode"], "SBU")
        for k in list(s_3ph["settings_card"].keys()) + list(rec.keys()):
            self.assertNotIn("Prog", str(k))

    def test_settings_profile_defaults_generic_and_clean_wording(self):
        """Missing settings_profile defaults to generic; 3-phase ignores voltronic_prog; generic C8 checks omit Prog NN."""
        bat_48 = {"chemistry": "LFP", "V_bank_nom": 51.2, "I_ch_set": 50.0, "I_ch_batt_max": 50.0}

        # 1. Inverter without settings_profile -> generic card, no Prog NN in C8 checks
        inv_no_prof = dict(INVERTER_CATALOG[2])
        inv_no_prof.pop("settings_profile", None)
        s_def, checks_def = build_inverter_settings(inv_no_prof, bat_48, "minimize_bill", export_approved=False)
        self.assertEqual(s_def["settings_profile"], "generic")
        self.assertFalse(s_def["settings_card"]["brand_map"])
        self.assertEqual(s_def["voltronic_program_map"], {})
        for c in checks_def:
            for field in ("name", "message", "fix"):
                self.assertNotIn("Prog ", str(c.get(field) or ""))

        # 2. 3-phase inverter with explicit voltronic_prog -> still generic
        inv_3ph_volt = dict(INVERTER_CATALOG[3], settings_profile="voltronic_prog")
        s_3ph, checks_3ph = build_inverter_settings(inv_3ph_volt, bat_48, "minimize_bill", export_approved=True, approved_kw=10.0)
        self.assertEqual(s_3ph["settings_profile"], "generic")
        self.assertFalse(s_3ph["settings_card"]["brand_map"])
        self.assertEqual(s_3ph["voltronic_program_map"], {})
        for c in checks_3ph:
            for field in ("name", "message", "fix"):
                self.assertNotIn("Prog ", str(c.get(field) or ""))

    def test_export_wanted_false_overrides_approved_kw(self):
        """When export_wanted=False, export_approved=True and approved_kw=6.0 are ignored (export_power_limit_w == 0)."""
        res = run_design_pipeline(
            city=CITIES["Quetta"], module=PANEL_580W, inverter_catalog=[INVERTER_CATALOG[0]],
            battery_spec=BATTERY_TUBULAR_12V, ampacity_table=AMPACITY_TABLE, prices=PRICES_PKR,
            t_imp=55.0, t_exp=8.13, lengths_m=DEFAULT_LENGTHS_M,
            bill_kwh_month=300.0, sanctioned_load_kw=5.0,
            system_mode="hybrid", connection_phase="single_phase",
            export_wanted=False, export_approved=True, approved_kw=6.0, auto_fix=True,
        )
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["design"]["settings"]["export_power_limit_w"], 0)
        self.assertEqual(res["design"]["financials"]["capex_breakdown"]["net_meter"]["low"], 0.0)

    def test_lead_acid_card_uses_user_defined_battery_mode(self):
        """Custom bulk/float/cutoff (Prog 26/27/29) only take effect with Prog 05 = USE, so lead-acid cards must say USE."""
        res = self._pipe(battery_spec=BATTERY_TUBULAR_12V, bill_kwh_month=300.0, connection_phase="single_phase")
        self.assertEqual(res["status"], "ok")
        progs = res["design"]["settings"]["settings_card"]["program_map"]
        self.assertEqual(progs["Prog 05 (Battery Type)"], "USE")
        self.assertIn("Prog 26 (Bulk / Absorption Voltage)", progs)

    def test_minimize_bill_lfp_does_not_charge_from_the_grid(self):
        res = self._pipe()
        st = res["design"]["settings"]
        self.assertEqual((st["output_source_priority"], st["charger_source_priority"]), ("SBU", "OSO"))


class TestBlockersAndNotes(EngineTestCase):
    """Regulatory blockers and required notes on every result."""

    def test_islamabad_primary_blocker_and_other_issues(self):
        """Islamabad 1-phase export blocker reports primary_blocker='C4.7' and lists C4.8 in other_issues. The battery
        parallel count now covers the discharge current in one pass, so C5.1/C5.2 no longer fail on the 3-phase fallback."""
        res = run_design_pipeline(
            city=CITIES["Islamabad"], module=PANEL_580W, inverter_catalog=INVERTER_CATALOG,
            battery_spec=BATTERY_LFP_51V, ampacity_table=AMPACITY_TABLE, prices=PRICES_PKR,
            t_imp=55.0, t_exp=8.13, lengths_m=DEFAULT_LENGTHS_M,
            bill_kwh_year=45.0 * 365.0, sanctioned_load_kw=5.0,
            system_mode="hybrid", grid_status="frequent_outages",
            backup_needed=True, export_wanted=True, connection_phase="single_phase",
        )
        self.assertEqual(res["status"], "needs_input")
        self.assertEqual(res["primary_blocker"], "C4.7")
        self.assertIn("C4.8", res["other_issues"])
        for sized_id in ("C5.1", "C5.2"):
            self.assertNotIn(sized_id, res["other_issues"])
            self.assertTrue(_get_check(res["checks"], sized_id)["passed"])
        self.assertNotIn("C4.7", res["other_issues"])
        self.assertTrue(any(c["id"] == "C4.7" and not c["passed"] for c in res["checks"]))

    def test_cold_lfp_required_notes(self):
        """C5.7 stays soft; required_notes populated iff LFP and T_min <= 5 C."""
        expected_note = (
            "Required: the battery's BMS must have a low-temperature charge cutoff "
            "(no charging below 0 C), or the pack must be self-heating. "
            "Confirm this with the battery datasheet before purchase."
        )
        # 1. Quetta (T_min = -15 C) + LFP -> note present & C5.7 stays soft
        r_qta = run_design_pipeline(
            city=CITIES["Quetta"], module=PANEL_580W, inverter_catalog=[INVERTER_CATALOG[2]],
            battery_spec=BATTERY_LFP_51V, ampacity_table=AMPACITY_TABLE, prices=PRICES_PKR,
            t_imp=55.0, t_exp=8.13, lengths_m=DEFAULT_LENGTHS_M,
            bill_kwh_month=750.0, sanctioned_load_kw=10.0,
            system_mode="hybrid", connection_phase="single_phase", export_wanted=False,
        )
        c57 = _get_check(r_qta["checks"], "C5.7")
        self.assertEqual(c57["severity"], "soft")
        self.assertEqual(r_qta["required_notes"], [expected_note])

        # 2. Karachi (T_min = 5.0 C <= 5 C) + LFP -> note present
        karachi = {"name": "Karachi", "Y_annual": 4.90, "Y_winter": 4.15, "T_min": 5.0, "T_amb_max": 45.0}
        r_khi = run_design_pipeline(
            city=karachi, module=PANEL_580W, inverter_catalog=[INVERTER_CATALOG[2]],
            battery_spec=BATTERY_LFP_51V, ampacity_table=AMPACITY_TABLE, prices=PRICES_PKR,
            t_imp=55.0, t_exp=8.13, lengths_m=DEFAULT_LENGTHS_M,
            bill_kwh_month=750.0, sanctioned_load_kw=10.0,
            system_mode="hybrid", connection_phase="single_phase", export_wanted=False,
        )
        self.assertEqual(r_khi["required_notes"], [expected_note])

        # 3. Warm city (T_min = 10.0 C > 5 C) + LFP -> absent
        warm_city = {"name": "Gwadar", "Y_annual": 5.10, "Y_winter": 4.30, "T_min": 10.0, "T_amb_max": 43.0}
        r_warm = run_design_pipeline(
            city=warm_city, module=PANEL_580W, inverter_catalog=[INVERTER_CATALOG[2]],
            battery_spec=BATTERY_LFP_51V, ampacity_table=AMPACITY_TABLE, prices=PRICES_PKR,
            t_imp=55.0, t_exp=8.13, lengths_m=DEFAULT_LENGTHS_M,
            bill_kwh_month=750.0, sanctioned_load_kw=10.0,
            system_mode="hybrid", connection_phase="single_phase", export_wanted=False,
        )
        self.assertEqual(r_warm["required_notes"], [])

        # 4. Quetta (T_min = -15 C) + tubular -> absent
        r_tub = run_design_pipeline(
            city=CITIES["Quetta"], module=PANEL_580W, inverter_catalog=[INVERTER_CATALOG[0]],
            battery_spec=BATTERY_TUBULAR_12V, ampacity_table=AMPACITY_TABLE, prices=PRICES_PKR,
            t_imp=55.0, t_exp=8.13, lengths_m=DEFAULT_LENGTHS_M,
            bill_kwh_month=300.0, sanctioned_load_kw=5.0,
            system_mode="hybrid", connection_phase="single_phase", export_wanted=False,
        )
        self.assertEqual(r_tub["required_notes"], [])

    def test_c47_strict_1ph_cap_and_zero_export_le_5kw(self):
        """C4.7 blocks >5 kW on 1-phase when exporting; zero export above 5 kW is a soft DISCO warning; <=5 kW passes."""
        # 1. 1-phase 6 kW with export_wanted=True -> HARD block C4.7
        res_exp = run_design_pipeline(
            city=CITIES["Quetta"], module=PANEL_580W, inverter_catalog=[INVERTER_CATALOG[2]],
            battery_spec=BATTERY_LFP_51V, ampacity_table=AMPACITY_TABLE, prices=PRICES_PKR,
            t_imp=55.0, t_exp=8.13, lengths_m=DEFAULT_LENGTHS_M,
            bill_kwh_month=750.0, sanctioned_load_kw=10.0,
            system_mode="hybrid", connection_phase="single_phase",
            export_wanted=True, auto_fix=True,
        )
        self.assertEqual(res_exp["status"], "needs_input")
        self.assertEqual(res_exp["primary_blocker"], "C4.7")
        c47_exp = _get_check(res_exp["checks"], "C4.7")
        self.assertEqual(c47_exp["severity"], "hard")
        self.assertFalse(c47_exp["passed"])

        # 2. 1-phase 6 kW zero export -> C4.7 is a SOFT warning (confirm with the DISCO), not a block
        res_no_exp = run_design_pipeline(
            city=CITIES["Quetta"], module=PANEL_580W, inverter_catalog=[INVERTER_CATALOG[2]],
            battery_spec=BATTERY_LFP_51V, ampacity_table=AMPACITY_TABLE, prices=PRICES_PKR,
            t_imp=55.0, t_exp=8.13, lengths_m=DEFAULT_LENGTHS_M,
            bill_kwh_month=750.0, sanctioned_load_kw=None,
            system_mode="hybrid", connection_phase="single_phase",
            export_wanted=False, auto_fix=True,
        )
        self.assertEqual(res_no_exp["status"], "ok")
        c47_no_exp = _get_check(res_no_exp["checks"], "C4.7")
        self.assertEqual(c47_no_exp["severity"], "soft")
        self.assertFalse(c47_no_exp["passed"])
        self.assertIn("DISCO", c47_no_exp["fix"])

        # 3. 1-phase 3 kW zero-export -> passes with export_power_limit_w=0 and net_meter=0
        res_3kw = run_design_pipeline(
            city=CITIES["Quetta"], module=PANEL_580W, inverter_catalog=[INVERTER_CATALOG[0]],
            battery_spec=BATTERY_TUBULAR_12V, ampacity_table=AMPACITY_TABLE, prices=PRICES_PKR,
            t_imp=55.0, t_exp=8.13, lengths_m=DEFAULT_LENGTHS_M,
            bill_kwh_month=300.0, sanctioned_load_kw=5.0,
            system_mode="hybrid", connection_phase="single_phase",
            export_wanted=False, auto_fix=True,
        )
        self.assertEqual(res_3kw["status"], "ok")
        self.assertTrue(_get_check(res_3kw["checks"], "C4.7")["passed"])
        self.assertEqual(res_3kw["design"]["settings"]["export_power_limit_w"], 0)
        self.assertEqual(res_3kw["design"]["financials"]["capex_breakdown"]["net_meter"]["low"], 0.0)

        # 4. On-grid 1-phase >5 kW C4.7 message must not call it "hybrid"
        ongrid_6kw_1ph = dict(INVERTER_CATALOG[1], model="6kW 1-Phase On-Grid", p_rated_kw=6.0, phase="single_phase")
        res_og = run_design_pipeline(
            city=CITIES["Quetta"], module=PANEL_580W, inverter_catalog=[ongrid_6kw_1ph],
            battery_spec=None, ampacity_table=AMPACITY_TABLE, prices=PRICES_PKR,
            t_imp=55.0, t_exp=8.13, lengths_m=DEFAULT_LENGTHS_M,
            bill_kwh_month=750.0, sanctioned_load_kw=10.0,
            system_mode="on_grid", grid_status="reliable",
            backup_needed=False, export_wanted=True, connection_phase="single_phase",
        )
        c47_og = _get_check(res_og["checks"], "C4.7")
        self.assertFalse(c47_og["passed"])
        self.assertNotIn("hybrid", c47_og["message"].lower())

    def test_required_notes_on_all_return_paths(self):
        """required_notes is present on every return path (hard_fail, exception, needs_input)."""
        expected_note = (
            "Required: the battery's BMS must have a low-temperature charge cutoff "
            "(no charging below 0 C), or the pack must be self-heating. "
            "Confirm this with the battery datasheet before purchase."
        )
        # 1. Zero bill + LFP Quetta -> hard_fail with required_notes populated
        res_zero = run_design_pipeline(
            city=CITIES["Quetta"], module=PANEL_580W, inverter_catalog=[INVERTER_CATALOG[2]],
            battery_spec=BATTERY_LFP_51V, ampacity_table=AMPACITY_TABLE, prices=PRICES_PKR,
            t_imp=55.0, t_exp=8.13, lengths_m=DEFAULT_LENGTHS_M,
            bill_kwh_month=0.0, sanctioned_load_kw=5.0,
            system_mode="hybrid", connection_phase="single_phase", export_wanted=False,
        )
        self.assertEqual(res_zero["status"], "hard_fail")
        self.assertIn("required_notes", res_zero)
        self.assertEqual(res_zero["required_notes"], [expected_note])

        # 2. Exception path (forced_n_s=0) + LFP Quetta -> hard_fail with required_notes populated
        res_exc = run_design_pipeline(
            city=CITIES["Quetta"], module=PANEL_580W, inverter_catalog=[INVERTER_CATALOG[2]],
            battery_spec=BATTERY_LFP_51V, ampacity_table=AMPACITY_TABLE, prices=PRICES_PKR,
            t_imp=55.0, t_exp=8.13, lengths_m=DEFAULT_LENGTHS_M,
            bill_kwh_month=750.0, sanctioned_load_kw=5.0,
            system_mode="hybrid", connection_phase="single_phase",
            export_wanted=False, forced_n_s=0,
        )
        self.assertEqual(res_exc["status"], "hard_fail")
        self.assertIn("required_notes", res_exc)
        self.assertEqual(res_exc["required_notes"], [expected_note])

        # 3. Missing inputs + LFP Quetta -> needs_input with required_notes populated
        res_miss = run_design_pipeline(
            city=CITIES["Quetta"], module=None, inverter_catalog=[INVERTER_CATALOG[2]],
            battery_spec=BATTERY_LFP_51V, ampacity_table=AMPACITY_TABLE, prices=PRICES_PKR,
            t_imp=55.0, t_exp=8.13, lengths_m=DEFAULT_LENGTHS_M,
            bill_kwh_month=750.0, sanctioned_load_kw=5.0,
            system_mode="hybrid", connection_phase="single_phase", export_wanted=False,
        )
        self.assertEqual(res_miss["status"], "needs_input")
        self.assertIn("required_notes", res_miss)
        self.assertEqual(res_miss["required_notes"], [expected_note])

    def test_blocker_order_c22_beats_c44(self):
        """When C4.7 does not fire (3-phase), C2.2 outranks C4.4 as primary_blocker."""
        res = run_design_pipeline(
            city=CITIES["Islamabad"], module=PANEL_580W, inverter_catalog=[INVERTER_CATALOG[3]],
            battery_spec=BATTERY_LFP_51V, ampacity_table=AMPACITY_TABLE, prices=PRICES_PKR,
            t_imp=55.0, t_exp=8.13, lengths_m=DEFAULT_LENGTHS_M,
            bill_kwh_year=45.0 * 365.0, sanctioned_load_kw=5.0,
            system_mode="hybrid", grid_status="frequent_outages",
            backup_needed=True, export_wanted=True, connection_phase="three_phase",
        )
        self.assertEqual(res["status"], "needs_input")
        self.assertEqual(res["primary_blocker"], "C2.2")
        self.assertIn("C4.4", res["other_issues"])
        self.assertNotIn("C4.7", res["other_issues"])


class TestOffGrid(EngineTestCase):
    """Off-grid specific rules."""

    def test_offgrid_exempt_from_c47_and_sanctioned_load(self):
        """Off-grid >5 kW single-phase must NOT trigger C4.7 DISCO limit or require sanctioned_load_kw."""
        res = run_design_pipeline(
            city=CITIES["Quetta"], module=PANEL_580W, inverter_catalog=INVERTER_CATALOG,
            battery_spec=BATTERY_LFP_51V, ampacity_table=AMPACITY_TABLE, prices=PRICES_PKR,
            lengths_m=DEFAULT_LENGTHS_M, t_imp=55.0, t_exp=11.30,
            bill_kwh_month=600.0, system_mode="off_grid", connection_phase="single_phase",
            h_bk=3.0, export_wanted=True,  # contradictory default must be overridden
        )
        self.assertEqual(res["status"], "ok")
        c47 = _get_check(res["checks"], "C4.7")
        self.assertTrue(c47["passed"])
        self.assertEqual(c47["severity"], "info")
        self.assertEqual(res["design"]["financials"]["capex_breakdown"]["net_meter"]["qty"], 0)

    def test_offgrid_stage8_uses_oso_and_no_grid_transfer(self):
        """Off-grid Stage 8 settings must use OSO charger priority, 0 A AC charge, and N/A back-to-grid."""
        res = run_design_pipeline(
            city=CITIES["Quetta"], module=PANEL_580W, inverter_catalog=INVERTER_CATALOG,
            battery_spec=BATTERY_LFP_51V, ampacity_table=AMPACITY_TABLE, prices=PRICES_PKR,
            lengths_m=DEFAULT_LENGTHS_M, t_imp=55.0, t_exp=11.30,
            bill_kwh_month=600.0, system_mode="off_grid", connection_phase="single_phase",
            h_bk=3.0,
        )
        self.assertEqual(res["status"], "ok")
        st = res["design"]["settings"]
        self.assertEqual(st["charger_source_priority"], "OSO")
        self.assertEqual(st["max_ac_chg_curr_a"], 0.0)
        self.assertIsNone(st["back_to_grid_v"])  # no grid: transfer points inactive, as the card's N/A
        self.assertEqual(st["export_power_limit_w"], 0)
        self.assertIn("N/A", st["voltronic_program_map"]["Prog 12 (Back to Grid Voltage)"])
        self.assertTrue(_get_check(res["checks"], "C8.1")["passed"])
        self.assertEqual(_get_check(res["checks"], "C8.5")["severity"], "info")

    def test_offgrid_annual_yield_uses_y_annual_not_y_winter(self):
        """Off-grid sizes P_pv on Y_winter but computes 365-day E_yr_1 using Y_annual."""
        res = run_design_pipeline(
            city=CITIES["Quetta"], module=PANEL_580W, inverter_catalog=INVERTER_CATALOG,
            battery_spec=BATTERY_LFP_51V, ampacity_table=AMPACITY_TABLE, prices=PRICES_PKR,
            lengths_m=DEFAULT_LENGTHS_M, t_imp=55.0, t_exp=11.30,
            bill_kwh_month=600.0, system_mode="off_grid", connection_phase="single_phase",
            h_bk=3.0,
        )
        self.assertEqual(res["status"], "ok")
        pv = res["design"]["pv"]
        self.assertEqual(pv["Y_city_used"], CITIES["Quetta"]["Y_winter"])
        expected_e_yr_1 = round(365.0 * pv["P_pv_real"] * CITIES["Quetta"]["Y_annual"] * pv["k_soil"], 1)
        self.assertAlmostEqual(pv["E_yr_1"], expected_e_yr_1, delta=0.2)

    def test_offgrid_bill_only_backup_is_whole_load(self):
        """Bill-only off_grid sizes backup on the whole peak (1.0); hybrid keeps the 0.4 backup fraction."""
        off, _ = calc_load(None, 600.0, None, h_bk=3.0, system_mode="off_grid")
        hyb, _ = calc_load(None, 600.0, None, h_bk=3.0, system_mode="hybrid")
        ong, _ = calc_load(None, 600.0, None, h_bk=3.0, system_mode="on_grid")
        self.assertAlmostEqual(off["P_peak"], 2500.0, places=1)
        self.assertAlmostEqual(off["P_bk"], off["P_peak"], places=2)
        self.assertAlmostEqual(off["E_bk"], 5.25, places=2)
        self.assertAlmostEqual(hyb["P_bk"], 0.4 * hyb["P_peak"], places=2)
        self.assertAlmostEqual(hyb["E_bk"], 2.1, places=2)
        self.assertEqual(ong["P_bk"], 0.0)
        # Full pipeline: off-grid Quetta 600 u/mo, 3 h LFP still completes and the bank covers E_bk
        res = run_design_pipeline(
            city=CITIES["Quetta"], module=PANEL_580W, inverter_catalog=INVERTER_CATALOG,
            battery_spec=BATTERY_LFP_51V, ampacity_table=AMPACITY_TABLE, prices=PRICES_PKR,
            lengths_m=DEFAULT_LENGTHS_M, t_imp=55.0, t_exp=11.30,
            bill_kwh_month=600.0, system_mode="off_grid", connection_phase="single_phase",
            h_bk=3.0,
        )
        self.assertEqual(res["status"], "ok")
        self.assertAlmostEqual(res["design"]["load"]["E_bk"], 5.25, places=2)
        self.assertTrue(_get_check(res["checks"], "C5.1")["passed"])
        self.assertGreaterEqual(res["design"]["battery"]["E_batt_real"], 5.25)


class TestCheckIds(EngineTestCase):
    """Check IDs agree with CHECK_IDS.txt and the spec."""

    def test_spec_check_ids_aligned(self):
        res = run_design_pipeline(
            city=CITIES["Lahore"], module=PANEL_580W,
            inverter_catalog=[dict(INVERTER_CATALOG[2], phase="three_phase")],
            battery_spec=BATTERY_LFP_51V, ampacity_table=AMPACITY_TABLE, prices=PRICES_PKR,
            lengths_m=DEFAULT_LENGTHS_M, t_imp=55.0, t_exp=8.13,
            appliances=LAHORE_HOME_APPLIANCES, sanctioned_load_kw=10.0, system_mode="hybrid",
            export_wanted=False, connection_phase="three_phase", bms_comms=True,
        )
        ids = {c["id"] for c in res["checks"]}
        for cid in ("C3.4", "C3.5", "C3.8", "C3.10", "C5.4", "C5.5", "C5.6", "C6.1", "C6.2", "C6.3", "C6.4", "C6.5", "C8.1", "C8.2", "C8.3", "C8.4", "C8.5", "C8.6"):
            self.assertIn(cid, ids)
        self.assertIn("Isc", _get_check(res["checks"], "C3.4")["message"])
        self.assertIn("startup", _get_check(res["checks"], "C3.10")["name"].lower())
        self.assertIn("equalization", _get_check(res["checks"], "C8.3")["name"].lower())
        self.assertIn("bms", _get_check(res["checks"], "C8.6")["name"].lower())

    def test_check_ids_complete_and_none_unlisted(self):
        """Every emitted check ID is in CHECK_IDS.txt and every listed ID is emitted by some scenario."""
        from pathlib import Path

        check_ids_path = Path(__file__).resolve().parent / "CHECK_IDS.txt"
        listed_ids = set()
        for raw_line in check_ids_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("MAPPING CHANGES"):
                break
            if "|" in line:
                listed_ids.add(line.split("|", 1)[0].strip())

        self.assertGreaterEqual(len(listed_ids), 50)

        emitted_ids = set()
        # Scenario 1: Hybrid LFP (covers C1.x-C8.x including battery & settings)
        r1 = run_design_pipeline(
            city=CITIES["Quetta"], module=PANEL_580W,
            inverter_catalog=[dict(INVERTER_CATALOG[2], phase="three_phase")],
            battery_spec=BATTERY_LFP_51V, ampacity_table=AMPACITY_TABLE, prices=PRICES_PKR,
            t_imp=55.0, t_exp=8.13, lengths_m=DEFAULT_LENGTHS_M,
            bill_kwh_month=750.0, sanctioned_load_kw=10.0,
            system_mode="hybrid", connection_phase="three_phase",
            export_wanted=False, forced_n_s=9, forced_n_strings=1, auto_fix=True,
        )
        emitted_ids.update(c["id"] for c in r1["checks"])

        # Scenario 2: On-grid 3-phase (covers on-grid branches of C4.6, C8.1, C8.5)
        r2 = run_design_pipeline(
            city=CITIES["Quetta"], module=PANEL_580W, inverter_catalog=INVERTER_CATALOG,
            battery_spec=None, ampacity_table=AMPACITY_TABLE, prices=PRICES_PKR,
            t_imp=60.0, t_exp=8.13, lengths_m=DEFAULT_LENGTHS_M,
            bill_kwh_year=34.32 * 365.0, sanctioned_load_kw=7.0,
            system_mode="on_grid", grid_status="reliable",
            backup_needed=False, export_wanted=True, connection_phase="three_phase",
            profile="commercial", export_approved=True, approved_kw=5.0,
        )
        emitted_ids.update(c["id"] for c in r2["checks"])

        # Scenario 3: Appliance-based hybrid (covers C1.4, C1.5, C1.6)
        r3 = run_design_pipeline(
            city=CITIES["Lahore"], module=PANEL_580W, inverter_catalog=[INVERTER_CATALOG[2]],
            battery_spec=BATTERY_LFP_51V, ampacity_table=AMPACITY_TABLE, prices=PRICES_PKR,
            t_imp=55.0, t_exp=8.13, lengths_m=DEFAULT_LENGTHS_M,
            appliances=LAHORE_HOME_APPLIANCES, bill_kwh_month=720.0, sanctioned_load_kw=7.0,
            system_mode="hybrid", connection_phase="single_phase", export_wanted=False,
        )
        emitted_ids.update(c["id"] for c in r3["checks"])

        # Scenario 4: Pipeline exception guard (covers PIPELINE)
        r4 = run_design_pipeline(
            city=CITIES["Quetta"], module=PANEL_580W, inverter_catalog=[INVERTER_CATALOG[2]],
            battery_spec=BATTERY_LFP_51V, ampacity_table=AMPACITY_TABLE, prices=PRICES_PKR,
            t_imp=55.0, t_exp=8.13, lengths_m=DEFAULT_LENGTHS_M,
            bill_kwh_month=750.0, sanctioned_load_kw=5.0,
            system_mode="hybrid", connection_phase="single_phase",
            export_wanted=False, forced_n_s=0,
        )
        emitted_ids.update(c["id"] for c in r4["checks"])

        # Assert no unlisted ID emitted and no listed ID missed
        unlisted = emitted_ids - listed_ids
        never_emitted = listed_ids - emitted_ids
        self.assertEqual(unlisted, set(), f"Engine emitted unlisted check IDs: {unlisted}")
        self.assertEqual(never_emitted, set(), f"Listed check IDs never emitted: {never_emitted}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
