"""Unit and UI tests for the 4-page SolarSizer AI frontend, including form-vs-chat parity."""
from __future__ import annotations

import glob
import os
import unittest

os.environ.pop("GROQ_API_KEY", None)

import agent
import app as app_module
from solarsizer_engine import run_design_pipeline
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
        form_res = run_design_pipeline(**build_run_kwargs(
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
        self.assertAlmostEqual(form_res["design"]["financials"]["S_1"], 301740.0, delta=1.0)
        self.assertAlmostEqual(form_res["design"]["strings"]["P_pv_real_final"], 4.06, places=2)
        self.assertAlmostEqual(form_res["design"]["battery"]["E_batt_real"], 10.24, places=2)

    def test_parity_2_quetta_shop_ongrid_900_net_billing(self) -> None:
        form_res = run_design_pipeline(**build_run_kwargs(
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
        form_res = run_design_pipeline(**build_run_kwargs(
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
        form_res = run_design_pipeline(**build_run_kwargs(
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
        form_res = run_design_pipeline(**build_run_kwargs(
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
        form_res = run_design_pipeline(**build_run_kwargs(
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
        self.assertEqual(em_l["coverage_pct"], 78)

        quetta = app_module.run_preset("Quetta Winter Overvoltage Auto-Fix (Demo Moment)")
        em_q = compute_energy_metrics(quetta)
        self.assertEqual(em_q["coverage_pct"], 70)

    def test_results_titles_have_no_parens_or_em_dash(self) -> None:
        for preset in app_module.PRESET_NAMES:
            title = results_banner_title("preset", preset)
            self.assertNotIn("(", title, f"Internal parenthesis leaked in title: {title!r}")
            self.assertNotIn("\u2014", title, f"Internal em-dash leaked in title: {title!r}")
            self.assertTrue(title.startswith("Demo design ready: "))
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
        self.assertEqual(texts["C4.8"], "3-phase inverter on a 1-phase supply")
        self.assertEqual(texts["C4.7"], "Inverter above the 5 kW single-phase limit")
        self.assertEqual(texts["C2.2"], "Inverter above the 5 kW sanctioned load")
        self.assertEqual(texts["C4.4"], "Inverter rating above the sanctioned load")

    def test_plain_autofix_and_date_payback_formatting(self) -> None:
        quetta = app_module.run_preset("Quetta Winter Overvoltage Auto-Fix (Demo Moment)")
        sent = plain_autofix_sentence(quetta["fixes_applied"][0], quetta)
        self.assertIn("\u221215 \u00b0C", sent)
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

    def test_hero_house_svg_loaded(self) -> None:
        svg = load_hero_house_svg()
        self.assertTrue(svg.startswith("<svg"))
        self.assertIn("viewBox", svg)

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
        [b for b in at.button if b.label == "Start my design"][0].click().run()
        assert not at.exception
        [b for b in at.button if b.label == "Design my system"][0].click().run()
        assert not at.exception
        res = at.session_state.latest_result
        self.assertIsNotNone(res)
        self.assertEqual(res["status"], "ok")
        self.assertAlmostEqual(res["design"]["financials"]["S_1"], 301740.0, delta=1.0)
        md_all = " ".join(m.value for m in at.markdown)
        self.assertIn("the only 3-phase hybrid in our list", md_all)


if __name__ == "__main__":
    unittest.main()
