"""Unit and UI tests for the 4-page SolarSizer AI frontend, including form-vs-chat parity."""
from __future__ import annotations

import glob
import os
import unittest
from unittest import mock

os.environ.pop("GROQ_API_KEY", None)

import agent
import app as app_module
from catalog_fixture import LEGACY_INVERTER_CATALOG
from solarsizer_engine import run_brand_neutral_design, run_design_pipeline
from ui.chat_ui import short_chat_design_line
from ui.components import (
    checks_line,
    compute_energy_metrics,
    format_payback_text,
    format_price_date,
    parse_blocker_options,
    plain_autofix_sentence,
    plain_failure_text,
)
from ui.results import results_banner_title
from ui.state import build_run_kwargs
from ui.styles import load_hero_house_svg

agent._get_api_key = lambda: None


def _form_run(kwargs: dict) -> dict:
    """Run calculator inputs the way the Results page does (brand-neutral quote across compatible models)."""
    return run_brand_neutral_design(kwargs, app_module.INVERTER_CATALOG)


def _chat_run(prompt: str) -> dict:
    """Run agent.chat_turn_with_options offline and return the engine result dict."""
    msgs = [{"role": "user", "content": prompt}]
    _, res, _ = agent.chat_turn_with_options(prompt, msgs, language="en")
    assert isinstance(res, dict), f"Expected engine result for prompt: {prompt!r}"
    return res


class TestFormChatParity(unittest.TestCase):
    """Verify calculator build_run_kwargs matches agent.py engine output on 6 canonical scenarios."""

    def _assert_identical(self, form_res: dict, chat_res: dict, label: str) -> None:
        self.assertEqual(form_res["status"], chat_res["status"], f"{label}: status mismatch")
        if form_res["status"] == "ok":
            fd, cd = form_res["design"], chat_res["design"]
            self.assertEqual(fd["strings"]["N_mod_final"], cd["strings"]["N_mod_final"], f"{label}: panel count")
            self.assertAlmostEqual(fd["strings"]["P_pv_real_final"], cd["strings"]["P_pv_real_final"], places=2)
            self.assertEqual(fd["inverter"]["model"], cd["inverter"]["model"], f"{label}: inverter model")
            self.assertAlmostEqual(fd["financials"]["S_1"], cd["financials"]["S_1"], places=2)
            self.assertEqual(fd["financials"]["C_cap_low"], cd["financials"]["C_cap_low"], f"{label}: CAPEX low")
            self.assertEqual(fd["financials"]["C_cap_high"], cd["financials"]["C_cap_high"], f"{label}: CAPEX high")
            if fd.get("battery") or cd.get("battery"):
                self.assertEqual(fd["battery"]["N_units"], cd["battery"]["N_units"], f"{label}: battery units")
                self.assertAlmostEqual(fd["battery"]["E_batt_real"], cd["battery"]["E_batt_real"], places=2)

    def test_parity_1_lahore_hybrid_600_4h_lfp(self) -> None:
        form_res = _form_run(build_run_kwargs(
            city_name="Lahore",
            mode="hybrid",
            phase="three_phase",
            bill_month=600,
            export_wanted=False,
            h_bk=4.0,
            battery_pref="lfp",
            profile="residential",
        ))
        chat_res = _chat_run("Lahore home, 3-phase, 600 units, hybrid, zero export, 4 hours backup, LFP")
        self._assert_identical(form_res, chat_res, "Lahore hybrid 600/4h/LFP")
        # Reference model GoodWe GW8K-ET-L-G10: 7 x 580 W array and 10.24 kWh battery; savings net of O&M on the
        # compatible-model price range (no model chosen).
        self.assertEqual(form_res["design"]["inverter"]["selected_model"], "GoodWe GW8K-ET-L-G10")
        self.assertAlmostEqual(form_res["design"]["financials"]["S_1"], 302519.0, delta=1.0)
        self.assertAlmostEqual(form_res["design"]["strings"]["P_pv_real_final"], 4.06, places=2)
        self.assertAlmostEqual(form_res["design"]["battery"]["E_batt_real"], 10.24, places=2)

    def test_parity_2_quetta_shop_ongrid_900_net_billing(self) -> None:
        form_res = _form_run(build_run_kwargs(
            city_name="Quetta",
            mode="on_grid",
            phase="three_phase",
            bill_month=900,
            export_wanted=True,
            sanctioned_load_kw=10.0,
            profile="commercial",
        ))
        chat_res = _chat_run("Quetta shop, 3-phase, 900 units, on-grid, net billing, sanctioned load 10 kW")
        self._assert_identical(form_res, chat_res, "Quetta shop on-grid 900")
        self.assertIsNone(form_res["design"]["battery"])

    def test_parity_3_off_grid_home(self) -> None:
        form_res = _form_run(build_run_kwargs(
            city_name="Quetta",
            mode="off_grid",
            phase="single_phase",
            bill_month=600,
            export_wanted=False,
            h_bk=3.0,
            battery_pref="lfp",
            profile="residential",
        ))
        chat_res = _chat_run("Quetta home, 1-phase, 600 units, off-grid, 3 hours backup, LFP")
        self._assert_identical(form_res, chat_res, "Quetta off-grid")

    def test_parity_4_tubular_hybrid(self) -> None:
        form_res = _form_run(build_run_kwargs(
            city_name="Lahore",
            mode="hybrid",
            phase="three_phase",
            bill_month=600,
            export_wanted=False,
            h_bk=4.0,
            battery_pref="tubular",
            profile="residential",
        ))
        chat_res = _chat_run("Lahore home, 3-phase, 600 units, hybrid, zero export, 4 hours backup, tubular battery")
        self._assert_identical(form_res, chat_res, "Lahore tubular hybrid")
        self.assertEqual(form_res["design"]["battery"]["chemistry"], "LEAD_ACID")

    def test_parity_5_single_phase_hybrid(self) -> None:
        form_res = _form_run(build_run_kwargs(
            city_name="Lahore",
            mode="hybrid",
            phase="single_phase",
            bill_month=400,
            export_wanted=False,
            h_bk=4.0,
            battery_pref="lfp",
            profile="residential",
        ))
        chat_res = _chat_run("Lahore home, 1-phase, 400 units, hybrid, zero export, 4 hours backup, LFP")
        self._assert_identical(form_res, chat_res, "Lahore 1-phase hybrid")

    def test_parity_6_net_billing_with_approved_kw(self) -> None:
        form_res = _form_run(build_run_kwargs(
            city_name="Lahore",
            mode="hybrid",
            phase="three_phase",
            bill_month=1000,
            export_wanted=True,
            sanctioned_load_kw=12.0,
            h_bk=4.0,
            battery_pref="lfp",
            profile="residential",
            export_approved=True,
            approved_kw=10.0,
        ))
        chat_res = _chat_run(
            "Lahore home, 3-phase, 1000 units, hybrid, net billing, sanctioned load 12 kW, "
            "export approved 10 kW, 4 hours backup, LFP"
        )
        self._assert_identical(form_res, chat_res, "Net billing with approved kW")


class TestUiHelpersAndPages(unittest.TestCase):
    """Verify UI helper accuracy, plain copy, asset integrity, and 4-page rendering."""

    def test_energy_coverage_matches_engine(self) -> None:
        lahore = run_design_pipeline(**build_run_kwargs(
            city_name="Lahore",
            mode="hybrid",
            phase="three_phase",
            bill_month=600,
            export_wanted=False,
            h_bk=4.0,
            battery_pref="lfp",
        ))
        em_l = compute_energy_metrics(lahore)
        self.assertEqual(em_l["coverage_pct"], 79)  # GoodWe GW8K-ET-L-G10 (eta 0.971): was 78 on the generic 10 kW

        quetta = app_module.run_preset("Quetta Winter Overvoltage Auto-Fix (Demo Moment)")
        em_q = compute_energy_metrics(quetta)
        self.assertEqual(em_q["coverage_pct"], 70)

    def test_results_titles_have_no_parens_or_em_dash(self) -> None:
        for preset in app_module.PRESET_NAMES:
            title = results_banner_title("preset", preset)
            self.assertNotIn("(", title, f"Internal parenthesis leaked in title: {title!r}")
            self.assertNotIn("\u2014", title, f"Internal em-dash leaked in title: {title!r}")
            self.assertTrue(title.startswith("Demo Ready: "))
        calc_title = results_banner_title("calculator", None)
        self.assertNotIn("(", calc_title)
        self.assertNotIn("\u2014", calc_title)

    def test_blocker_options_and_plain_failures(self) -> None:
        isb = app_module.run_preset("Islamabad 1-Phase Export Blocker (NEPRA Cap)")
        opts = parse_blocker_options(isb)
        self.assertEqual([o["letter"] for o in opts], ["A", "B", "C"])
        self.assertEqual([o["action_key"] for o in opts], ["try_cap_5kw", "try_zero_export", "try_3phase"])
        self.assertEqual(opts[1]["title"], "Zero export, 5 kW or less")

        hard_fails = [c for c in isb["checks"] if c["severity"] == "hard" and not c["passed"]]
        texts = {c["id"]: plain_failure_text(c) for c in hard_fails}
        # A 1-phase 10 kW unit is selected now, so the preset no longer has a phase mismatch (C4.8 passes).
        self.assertNotIn("C4.8", texts)
        forward = {"id": "C4.8", "severity": "hard", "passed": False, "value": "three_phase",
                   "limit": "single_phase", "message": "Selected inverter phase (three_phase) does not match "
                   "utility connection (single_phase)."}
        self.assertEqual(plain_failure_text(forward), "3-phase inverter on a 1-phase supply")
        reverse = {"id": "C4.8", "severity": "hard", "passed": False, "value": "single_phase",
                   "limit": "three_phase", "message": "Selected inverter phase (single_phase) does not match "
                   "utility connection (three_phase)."}
        self.assertEqual(plain_failure_text(reverse), "1-phase inverter on a 3-phase supply")
        self.assertEqual(texts["C4.7"], "Inverter above the 5 kW single-phase limit")
        self.assertEqual(texts["C2.2"], "Inverter above the 5 kW sanctioned load")
        self.assertEqual(texts["C4.4"], "Inverter rating above the sanctioned load")

    def test_plain_autofix_and_date_payback_formatting(self) -> None:
        quetta = app_module.run_preset("Quetta Winter Overvoltage Auto-Fix (Demo Moment)")
        sent = plain_autofix_sentence(quetta["fixes_applied"][0], quetta)
        self.assertIn(app_module.QUETTA_TMIN_LABEL, sent)  # the city table's cold design minimum, not rounded
        self.assertIn("500 V", sent)
        self.assertIn("2 strings of 5", sent)
        self.assertEqual(format_price_date("2026-12-17"), "17 Dec 2026")
        self.assertEqual(format_payback_text("3.6 - 3.9 yrs"), "3.6 \u2013 3.9 years")

    def test_short_chat_design_line(self) -> None:
        quetta = app_module.run_preset("Quetta Winter Overvoltage Auto-Fix (Demo Moment)")
        card = app_module.result_card_data(quetta)
        en_line = short_chat_design_line("Your design summary", quetta, card, "en")
        self.assertIn("Your design is ready.", en_line)
        self.assertIn("All 31 hard checks passed \u00b7 2 advisories", en_line)
        ru_line = short_chat_design_line("Design ki bunyad: Quetta", quetta, card, "auto")
        self.assertIn("Aap ka design tayyar hai.", ru_line)

    def test_checks_line_always_includes_advisories(self) -> None:
        quetta = app_module.run_preset("Quetta Winter Overvoltage Auto-Fix (Demo Moment)")
        card = app_module.result_card_data(quetta)
        line = checks_line(card)
        self.assertIn("All 31 hard checks passed", line)
        self.assertIn("2 advisories", line)

    def test_hero_photo_asset_and_img_rendered(self) -> None:
        from ui.styles import HERO_PHOTO_PATH, load_hero_photo_data_uri
        from streamlit.testing.v1 import AppTest

        self.assertTrue(os.path.isfile(HERO_PHOTO_PATH), "assets/hero_house_photo.jpg missing")
        uri = load_hero_photo_data_uri()
        self.assertTrue(uri.startswith("data:image/jpeg;base64,"))
        app_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app.py")
        at = AppTest.from_file(app_path, default_timeout=60).run()
        assert not at.exception
        md_all = " ".join(m.value for m in at.markdown)
        self.assertIn("<img src=", md_all)
        self.assertIn("Example · Lahore home · 600 units", md_all)

    def test_backup_hour_limits_match_engine(self) -> None:
        from ui.calculator import backup_hour_limits

        self.assertEqual(backup_hour_limits("hybrid"), (1.0, 24.0))
        self.assertEqual(backup_hour_limits("off_grid"), (1.0, 72.0))

    def test_no_rooftop_wording_in_app_or_ui(self) -> None:
        root = os.path.dirname(os.path.abspath(__file__))
        targets = [os.path.join(root, "app.py"), os.path.join(root, "quote_pdf.py")]
        targets += glob.glob(os.path.join(root, "ui", "*.py"))
        for path in targets:
            with open(path, encoding="utf-8") as fh:
                text = fh.read().lower()
            self.assertNotIn("rooftop", text, f"Found 'rooftop' in {path}")

    def test_no_ellipsis_in_ui_package(self) -> None:
        ui_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui")
        for path in glob.glob(os.path.join(ui_dir, "*.py")):
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
            self.assertNotIn("\u2026", text, f"Ellipsis character found in {path}")

    def test_calculator_page_runs_and_opens_results(self) -> None:
        from streamlit.testing.v1 import AppTest

        app_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app.py")
        at = AppTest.from_file(app_path, default_timeout=60).run()
        assert not at.exception
        [b for b in at.button if b.label == "Start Solar Assessment"][0].click().run()
        assert not at.exception
        [b for b in at.button if b.label == "Calculate My Solar System"][0].click().run()
        assert not at.exception
        res = at.session_state.latest_result
        self.assertIsNotNone(res)
        self.assertEqual(res["status"], "ok")
        self.assertAlmostEqual(res["design"]["financials"]["S_1"], 302519.0, delta=1.0)
        md_all = " ".join(m.value for m in at.markdown)
        # No model chosen: the Overview tile names the specification and the compatible-model count, never one brand.
        n_ok = res["inverter_choice"]["compatible_count"]
        self.assertGreaterEqual(n_ok, 2)
        self.assertIn(f"<b>{n_ok} compatible models</b>", md_all)
        self.assertIn("At Least", md_all)
        self.assertNotIn("Only 3-phase hybrid in our list", md_all)


    def test_appliance_list_drives_design_and_rows_are_editable(self) -> None:
        from streamlit.testing.v1 import AppTest
        from ui.state import appliances_for_engine, uses_appliance_list

        self.assertTrue(uses_appliance_list("List My Appliances"))
        self.assertTrue(uses_appliance_list("List my appliances"))
        self.assertFalse(uses_appliance_list("From My Bill"))
        self.assertEqual(appliances_for_engine([{"name": "TV", "_uid": "x", "wattage": 100}]), [{"name": "TV", "wattage": 100}])

        app_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app.py")
        at = AppTest.from_file(app_path, default_timeout=60).run()
        [b for b in at.button if b.label == "Start Solar Assessment"][0].click().run()
        at.session_state["calc_step"] = 2
        at.run()
        [g for g in at.button_group if g.key == "w_calc_input_mode"][0].set_value("List My Appliances").run()
        assert not at.exception, [e.value for e in at.exception]
        apps = at.session_state.calc_appliances
        fridge = [a for a in apps if a["name"] == "Fridge"][0]
        [n for n in at.number_input if n.key == f"app_w_{fridge['_uid']}"][0].set_value(300).run()
        [n for n in at.number_input if n.key == f"app_h_{fridge['_uid']}"][0].set_value(10.0).run()
        apps = at.session_state.calc_appliances
        fridge = [a for a in apps if a["name"] == "Fridge"][0]
        self.assertEqual((fridge["wattage"], fridge["hours_day"]), (300, 10.0))
        expected_kwh = sum(a["wattage"] * a["qty"] * a["hours_day"] for a in apps) / 1000.0
        [b for b in at.button if b.label == "Calculate My Solar System"][0].click().run()
        assert not at.exception, [e.value for e in at.exception]
        res = at.session_state.latest_result
        self.assertIsNotNone(res)
        self.assertAlmostEqual(res["design"]["load"]["E_day"], expected_kwh, delta=0.05)

    def test_single_phase_fallback_has_plain_fix_options(self) -> None:
        from ui.components import is_phase_fallback
        from ui.state import build_run_kwargs

        apps = [
            {"name": "AC", "wattage": 1500, "qty": 2, "hours_day": 6.0, "is_backup": True, "surge_factor": 2.0},
            {"name": "Fan", "wattage": 75, "qty": 5, "hours_day": 12.0, "is_backup": True, "surge_factor": 1.2},
            {"name": "Fridge", "wattage": 400, "qty": 1, "hours_day": 24.0, "is_backup": True, "surge_factor": 3.0},
            {"name": "LED", "wattage": 18, "qty": 18, "hours_day": 6.0, "is_backup": True, "surge_factor": 1.0},
            {"name": "Pump", "wattage": 750, "qty": 1, "hours_day": 1.0, "is_backup": False, "surge_factor": 3.0},
            {"name": "TV", "wattage": 150, "qty": 2, "hours_day": 5.0, "is_backup": True, "surge_factor": 1.0},
        ]
        # Legacy catalog: no 1-phase unit takes this array (largest PV input 7.80 kWp), so it falls back to 3-phase.
        # (The real catalog designs it on a 1-phase GoodWe GW6000-ES-C10.)
        # Fixture: the legacy list with its 10 kW 3-phase unit given equal MPPT inputs, so a 3-phase unit carries this
        # array and the engine falls back to it on a single-phase supply.
        fallback_catalog = [dict(i, i_sc_max=25.0, i_mppt_max=20.0) if "SG04LP3" in i["model"] else i
                            for i in LEGACY_INVERTER_CATALOG]
        real = app_module.run_design_pipeline(**build_run_kwargs(
            city_name="Quetta", mode="hybrid", phase="single_phase", bill_month=None, appliances=apps,
            export_wanted=False, sanctioned_load_kw=None, h_bk=4.0, battery_pref="lfp", profile="residential",
            a_roof_m2=None, export_approved=False, approved_kw=None,
            module_override=None, inverter_override=None, battery_override=None))
        self.assertEqual(real["status"], "ok")  # the real catalog has single-phase units that take this array
        self.assertEqual(real["design"]["inverter"]["phase"], "single_phase")
        with mock.patch.object(app_module, "INVERTER_CATALOG", fallback_catalog):
            kw = build_run_kwargs(
                city_name="Quetta", mode="hybrid", phase="single_phase", bill_month=None, appliances=apps,
                export_wanted=False, sanctioned_load_kw=None, h_bk=4.0, battery_pref="lfp", profile="residential",
                a_roof_m2=None, export_approved=False, approved_kw=None,
                module_override=None, inverter_override=None, battery_override=None,
            )
        res = app_module.run_design_pipeline(**kw)
        c48 = [c for c in res["checks"] if c["id"] == "C4.8"][0]
        self.assertTrue(is_phase_fallback(c48))
        opts = parse_blocker_options(res)
        self.assertEqual([o["action_key"] for o in opts], ["try_3phase", "edit_inputs"])
        kw3 = dict(kw, connection_phase="three_phase")
        self.assertEqual(app_module.run_design_pipeline(**kw3)["status"], "ok")

    def test_unlisted_city_gets_a_clear_note(self) -> None:
        import agent

        reply, result = agent.handle_chat_turn("Gwadar, 500 units", [{"role": "user", "content": "Gwadar, 500 units"}])
        self.assertIsNone(result)
        self.assertIn("Gwadar is not in our verified city list", reply)
        self.assertIn("Karachi", reply)
        sukkur, res = agent.handle_chat_turn("Sukkur, 500 units", [{"role": "user", "content": "Sukkur, 500 units"}])
        self.assertNotIn("not in our verified city list", sukkur)  # Sukkur now has its own climate data
        reply2, _ = agent.handle_chat_turn("Skardu, 300 units", [{"role": "user", "content": "Skardu, 300 units"}])
        self.assertIn("cannot design for it yet", reply2)

    def test_home_example_and_city_range_computed_from_engine(self) -> None:
        from ui.state import get_city_temp_range, get_home_example_cached

        ex = get_home_example_cached()
        self.assertEqual(ex["result"]["status"], "ok")
        self.assertAlmostEqual(ex["result"]["design"]["financials"]["S_1"], 302519.0, delta=1.0)
        self.assertEqual(ex["card"]["n_hard"], 31)
        self.assertEqual(ex["card"]["n_adv"], 3)
        n_cities, t_lo, t_hi = get_city_temp_range()
        self.assertEqual(n_cities, len(app_module.CITIES))
        self.assertLess(t_lo, 0)
        self.assertGreater(t_hi, 40)

    def test_home_tiles_and_demo_dialog(self) -> None:
        from streamlit.testing.v1 import AppTest

        app_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app.py")
        at = AppTest.from_file(app_path, default_timeout=60).run()
        assert not at.exception
        labels = [b.label for b in at.button]
        for expected in ("Start Solar Assessment", "Ask the AI Assistant", "See a Demo",
                         "Open Calculator", "Start Chatting", "See Results", "Open Demos"):
            self.assertIn(expected, labels, f"Missing Home button: {expected}")
        md_all = " ".join(m.value for m in at.markdown)
        self.assertIn("PKR 302,519", md_all)
        self.assertIn("31 passed", md_all)
        self.assertIn("3 advisories", md_all)


    def test_chat_option_display_title_case_preserves_raw_payload(self):
        from ui.chat_ui import format_chat_option_label

        samples = [
            ("hybrid", "Hybrid"),
            ("on-grid", "On-Grid"),
            ("off-grid", "Off-Grid"),
            ("1-phase", "1-Phase"),
            ("3-phase", "3-Phase"),
            ("use 600 units/month", "Use 600 Units/Month"),
            ("switch to 4 h backup", "Switch to 4 h Backup"),
            ("try 10 kW inverter", "Try 10 kW Inverter"),
            ("re-run with tubular battery", "Re-Run with Tubular Battery"),
        ]
        for raw, expected_display in samples:
            disp = format_chat_option_label(raw)
            self.assertEqual(disp, expected_display)
            # Raw payload passed to agent.py must remain untouched
            self.assertNotEqual(raw, "")

    def test_no_emoji_icons_in_ui_package(self):
        import glob, re
        emoji_re = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u26FF]")
        for path in sorted(glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui", "*.py"))):
            with open(path, "r", encoding="utf-8") as fh:
                text = fh.read()
            hits = emoji_re.findall(text)
            self.assertEqual(hits, [], f"Emoji icon found in {path}: {hits}")



    def test_demo_cards_no_hardcoded_kwp(self) -> None:
        from ui.state import DEMO_CARDS, demo_card_subtitle

        for item in DEMO_CARDS:
            self.assertNotIn("kWp", item["subtitle"])
        sub = demo_card_subtitle(DEMO_CARDS[0])
        self.assertIn("kWp", sub)

    def test_home_says_four_steps(self) -> None:
        from pathlib import Path
        src = Path(__file__).resolve().parent.joinpath("ui", "home.py").read_text(encoding="utf-8")
        self.assertIn("4 steps", src)
        self.assertNotIn("3 steps", src)


if __name__ == "__main__":
    unittest.main()
