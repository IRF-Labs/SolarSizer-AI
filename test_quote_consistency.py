"""
SolarSizer: quote consistency (test_quote_consistency.py)
=========================================================
The one-page PDF and the chat reply must state what the engine designed: protection, autonomy, savings and payback
figures, prices. Run: python -m unittest test_quote_consistency
"""

import base64
import re
import unittest
import zlib

import app as A
import solarsizer_engine as E
from quote_pdf import build_quote_pdf, compute_adjusted_capex


def pdf_text(data: bytes) -> str:
    """Text drawn in a ReportLab PDF (content streams are ASCII85 + Flate; strings sit in (...) Tj operators)."""
    out = []
    for m in re.finditer(rb"stream\r?\n(.*?)endstream", data, re.S):
        raw = m.group(1).strip()
        try:
            raw = zlib.decompress(base64.a85decode(raw.removesuffix(b"~>"), adobe=False))
        except Exception:
            try:
                raw = zlib.decompress(raw)
            except zlib.error:
                continue
        out.extend(s.decode("latin-1") for s in re.findall(rb"\((.*?)(?<!\\)\)\s*Tj", raw, re.S))
    return " ".join(out).replace("\\(", "(").replace("\\)", ")")


def pages(data: bytes) -> int:
    return len(re.findall(rb"/Type\s*/Page\b(?!s)", data))


def run(**kw):
    base = dict(city=A.CITIES["Lahore"], module=A.PANEL_580W, inverter_catalog=A.INVERTER_CATALOG,
                battery_spec=A.BATTERY_LFP_51V, ampacity_table=A.AMPACITY_TABLE, prices=A.PRICES_PKR,
                lengths_m=A.DEFAULT_LENGTHS_M, t_imp=55.0, t_exp=8.13, system_mode="hybrid",
                export_wanted=False, connection_phase="single_phase")
    base.update(kw)
    return E.run_design_pipeline(**base)


class TestQuoteProtectionAndAutonomy(unittest.TestCase):
    def test_pdf_states_the_residual_current_rule(self):
        res = A.run_preset("Lahore Home — 10 kW 3-Phase Hybrid with LFP")
        data = build_quote_pdf(res)
        self.assertEqual(pages(data), 1)
        text = pdf_text(data)
        self.assertIn("Type B RCD 100-300 mA", text)
        self.assertIn("IEC 62109-2", text)
        self.assertNotIn("30mA Type A RCD", text)

    def test_pdf_states_off_grid_nights(self):
        apps = [{"name": "fan", "wattage": 80.0, "qty": 4, "hours_day": 14.0, "surge_factor": 1.0},
                {"name": "LED", "wattage": 12.0, "qty": 8, "hours_day": 8.0, "surge_factor": 1.0}]
        res = run(appliances=apps, h_bk=72.0, system_mode="off_grid", city=A.CITIES["Quetta"])
        self.assertEqual(res["status"], "ok")
        text = pdf_text(build_quote_pdf(res))
        self.assertIn("3 nights", text)


class TestQuoteFigures(unittest.TestCase):
    def test_escalated_payback_shown_when_simple_payback_is_over_25_years(self):
        from quote_pdf import payback_texts
        short, line = payback_texts(None, 24.2, "indicative", 0.05)
        self.assertEqual(short, "24.2 yrs")
        self.assertIn("24.20 years", line)
        self.assertIn("simple payback over 25 years", line)
        import agent
        fin = {"PB_flat": None, "PB_escalated": 24.2, "escalation": 0.05, "C_cap_low": 1.0, "C_cap_high": 2.0,
               "S_1": 1.0}
        res = {"status": "ok", "design": {"pv": {"E_yr_1": 1.0}, "inverter": {"selected_model": "x", "p_rated_kw": 5},
                                          "strings": {"P_pv_real_final": 1, "N_mod_final": 2, "N_strings": 1, "N_s": 2},
                                          "financials": fin, "battery": None}}
        text = agent._format_result(res)
        self.assertIn("24.20 years", text)
        self.assertIn("simple payback over 25 years", text)

    def test_pdf_prints_the_hot_day_pv_volt_drop(self):
        res = A.run_preset("Quetta Winter Overvoltage Auto-Fix (Demo Moment)")
        pv = res["design"]["bos"]["cables"]["pv"]
        self.assertGreater(pv["vd_hot_pct"], pv["vd_pct"])
        text = pdf_text(build_quote_pdf(res))
        self.assertIn(f"{pv['vd_hot_pct']}% hot", text)

    def test_seller_prices_must_be_positive_numbers(self):
        res = A.run_preset("Quetta Winter Overvoltage Auto-Fix (Demo Moment)")
        for bad in (-50000, 0, float("nan"), float("inf"), True, "19000"):
            cfg = {"enabled": True, "shop_name": "Shop", "prices": {"panel_unit": bad}}
            with self.assertRaisesRegex(ValueError, "Solar PV Modules"):
                build_quote_pdf(res, seller_config=cfg)
        cfg = {"enabled": True, "shop_name": "Shop", "prices": {"panel_unit": 19000}}
        self.assertEqual(pages(build_quote_pdf(res, seller_config=cfg)), 1)
        # a price for a line the design does not have (no net meter on a zero-export design) is not judged
        cfg = {"enabled": True, "shop_name": "Shop", "prices": {"panel_unit": 19000, "net_meter": 0}}
        self.assertEqual(pages(build_quote_pdf(res, seller_config=cfg)), 1)


SELLER_PRICES = {"panel_unit": 19000, "inverter": 300000, "battery_unit": 250000, "structure_per_kwp": 14000,
                 "bos_lump": 80000, "labour": 55000, "net_meter": 160000}


class TestQuoteContent(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.presets = {p: A.run_preset(p) for p in A.PRESET_NAMES}

    def test_on_grid_pdf_says_it_switches_off_in_outages(self):
        text = pdf_text(build_quote_pdf(self.presets["Quetta Shop — 5 kW 3-Phase On-Grid"]))
        self.assertIn("switches off during grid outages", text)
        self.assertIn("anti-islanding", text)

    def test_soft_advisories_on_the_pdf(self):
        # 1-phase zero export on a 6 kW unit: C4.7 is a soft warning to confirm with the DISCO
        res = run(bill_kwh_month=600.0, h_bk=4.0, inverter_catalog=[A.INVERTER_CATALOG[3]])
        self.assertEqual(res["status"], "ok")
        c47 = next(c for c in res["checks"] if c["id"] == "C4.7")
        self.assertEqual((c47["severity"], c47["passed"]), ("soft", False))
        text = pdf_text(build_quote_pdf(res))
        self.assertIn("PLEASE CHECK", text)
        self.assertIn("[C4.7]", text)
        self.assertIn("DISCO", text)
        self.assertIn("[C1.5]", text)
        import agent
        reply = agent._format_result(res)
        self.assertIn("[C4.7]", reply)
        self.assertIn("DISCO", reply)

    def test_settings_card_notes_and_auto_fixes_on_the_pdf(self):
        res = self.presets["Quetta Home — 5 kW Voltronic / Veyron (Prog Map Demo)"]
        text = pdf_text(build_quote_pdf(res))
        for note in res["design"]["settings"]["settings_card"]["notes"]:
            self.assertIn(note[:40], text)
        res = self.presets["Quetta Winter Overvoltage Auto-Fix (Demo Moment)"]
        text = pdf_text(build_quote_pdf(res))
        self.assertIn("Automatic engineering corrections", text)
        self.assertIn(res["fixes_applied"][0]["action"][:40], text)

    def test_pdf_advisories_skip_installer_only_warnings(self):
        import agent
        from unittest import mock
        nulls = {k: None for k in ("city", "connection_phase", "system_mode", "bill_kwh_month", "bill_kwh_year",
                                   "export_wanted", "backup_needed", "sanctioned_load_kw", "h_bk", "a_roof_m2",
                                   "export_approved", "approved_kw", "grid_status", "profile", "battery_preference")}
        nulls["appliances"] = []
        text = "Lahore, 1 phase, hybrid, 800 units, zero export, 4 hours backup, LFP"
        with mock.patch.object(agent, "_extract_requirements", side_effect=lambda m: dict(nulls)):
            _, res = agent.handle_chat_turn(text, [{"role": "user", "content": text}])
        pdf = pdf_text(build_quote_pdf(res))
        self.assertNotIn("[C2.3]", pdf)
        self.assertNotIn("[C5.5]", pdf)

    def test_app_shop_prices_cannot_be_zero(self):
        import re as _re
        with open(A.__file__, encoding="utf-8") as fh:
            src = fh.read()
        mins = [m for line in src.splitlines() if "st.number_input(" in line
                for m in _re.findall(r"min_value=(\d+)", line)]
        self.assertTrue(mins)
        self.assertNotIn("0", mins)

    def test_urdu_only_contact_leaves_no_empty_segment(self):
        urdu = "نور سولر کوئٹہ"
        cfg = {"enabled": True, "shop_name": urdu, "shop_contact": urdu, "prices": SELLER_PRICES}
        text = pdf_text(build_quote_pdf(self.presets["Lahore Home — 10 kW 3-Phase Hybrid with LFP"], seller_config=cfg))
        self.assertIn("(Powered by SolarSizer-AI) | All Hard Safety Checks Passed", text)
        self.assertNotIn("|  |", text)

    def test_assumed_backup_hours_in_the_design_basis(self):
        from quote_pdf import design_basis_text
        res = dict(self.presets["Lahore Home — 10 kW 3-Phase Hybrid with LFP"])
        res["design_basis"] = {"city": "Lahore", "mode": "hybrid", "phase": "three_phase", "h_bk": 4.0,
                               "h_bk_assumed": True}
        self.assertIn("backup 4 h (assumed)", design_basis_text(res))

    def test_every_quote_stays_on_one_page(self):
        sellers = [None] + [{"enabled": True, "shop_name": n, "shop_contact": c, "prices": SELLER_PRICES}
                            for n, c in (("W" * 60, "0300-1234567 | " + "W" * 65), ("نور سولر", "نور سولر"))]
        extra = [run(bill_kwh_month=600.0, h_bk=4.0, inverter_catalog=[A.INVERTER_CATALOG[3]], city=A.CITIES["Karachi"]),
                 run(system_mode="off_grid", bill_kwh_month=300.0, h_bk=4.0, city=A.CITIES["Quetta"],
                     battery_spec=A.BATTERY_TUBULAR_12V, prices=A.PRICES_PKR_TUBULAR,
                     inverter_catalog=[i for i in A.INVERTER_CATALOG if i["phase"] == "single_phase"
                                       and i["topology"] == "hybrid"])]
        for res in [r for r in self.presets.values() if r["status"] == "ok"] + extra:
            self.assertEqual(res["status"], "ok")
            for cfg in sellers:
                for tier in (("Economy", "Standard", "Premium") if cfg is None else ("Standard",)):
                    self.assertEqual(pages(build_quote_pdf(res, bos_tier=tier, seller_config=cfg)), 1)


class TestQuoteRepricing(unittest.TestCase):
    def test_seller_prices_reprice_with_the_battery_rule(self):
        res = run(battery_spec=A.BATTERY_TUBULAR_12V, prices=A.PRICES_PKR_TUBULAR, bill_kwh_month=1050.0,
                  connection_phase="three_phase", export_wanted=True, sanctioned_load_kw=12.0)
        fin = res["design"]["financials"]
        same = {k: 0.5 * (v[0] + v[1]) for k, v in A.PRICES_PKR_TUBULAR.items() if k != "as_of_date"}
        cfg = {"enabled": True, "prices": same}
        info = compute_adjusted_capex(fin, seller_config=cfg, design=res["design"])
        # seller prices equal to the catalog mid prices: the same savings as the engine's own run
        self.assertAlmostEqual(info["S_1"], fin["S_1"], delta=1.0)



class TestResultCardInChat(unittest.TestCase):
    """The result card in the chat states what the quote states: same figures, honest check count, clear block."""

    def test_card_figures_match_the_quote(self):
        res = A.run_preset("Lahore Home — 10 kW 3-Phase Hybrid with LFP")
        card = A.result_card_data(res)
        cap = compute_adjusted_capex(res["design"]["financials"], design=res["design"])
        self.assertEqual(card["saving"], cap["S_1"])
        self.assertEqual(card["payback"], cap["payback_short"])
        self.assertEqual(card["cost"], f"PKR {cap['total_low']:,.0f} – {cap['total_high']:,.0f}")
        self.assertIn(f"{res['design']['strings']['P_pv_real_final']:.2f} kWp", card["panels"])
        html = A.result_card_html(card)
        self.assertIn("SAVES EVERY YEAR", html)
        self.assertIn(f"PKR {cap['S_1']:,.0f}</div>", html)

    def test_card_states_advisories_honestly(self):
        res = A.run_preset("Lahore Home — 10 kW 3-Phase Hybrid with LFP")
        checks = res["checks"]
        adv = sum(1 for c in checks if c["severity"] == "soft" and not c["passed"])
        html = A.result_card_html(A.result_card_data(res))
        n_hard = sum(1 for c in checks if c["severity"] == "hard")
        self.assertIn(f"All {n_hard} hard checks passed", html)
        self.assertGreater(adv, 0)
        self.assertIn(f"{adv} advisor", html)  # an advisory is never hidden behind "all passed"

    def test_stage_chips_follow_the_real_checks(self):
        res = A.run_preset("Lahore Home — 10 kW 3-Phase Hybrid with LFP")
        stages = dict(A.check_stages(res["checks"]))
        self.assertEqual(list(stages), ["Load", "Panels", "Strings", "Inverter", "Battery", "Cables", "Cost", "Settings"])
        for key, name in A.STAGE_NAMES.items():
            soft_fail = any(c["id"].startswith(key + ".") and c["severity"] == "soft" and not c["passed"]
                            for c in res["checks"])
            self.assertEqual(stages[name], "note" if soft_fail else "ok", name)
        blocked = A.run_preset("Islamabad 1-Phase Export Blocker (NEPRA Cap)")
        self.assertIn("stop", dict(A.check_stages(blocked["checks"])).values())

    def test_auto_fix_is_shown_on_the_card(self):
        res = A.run_preset("Quetta Winter Overvoltage Auto-Fix (Demo Moment)")
        html = A.result_card_html(A.result_card_data(res))
        self.assertTrue(res["fixes_applied"])
        self.assertIn("Engine auto-fix", html)
        self.assertIn(res["fixes_applied"][0]["action"].split(" ")[0], html)

    def test_card_shows_every_note_the_pdf_shows(self):
        from quote_pdf import ONGRID_OUTAGE_NOTE, customer_advisories
        for name in ("Quetta Shop — 5 kW 3-Phase On-Grid", "Lahore Home — 10 kW 3-Phase Hybrid with LFP",
                     "Quetta Winter Overvoltage Auto-Fix (Demo Moment)"):
            res = A.run_preset(name)
            card = A.result_card_data(res)
            html = A.result_card_html(card)
            for n in res.get("required_notes") or []:
                self.assertIn(__import__("html").escape(n[:40]), html, name)
            self.assertEqual(len(card["notes"]), len(res.get("required_notes") or []) + len(customer_advisories(res))
                             + (1 if res["design"]["inverter"].get("topology") == "on_grid" else 0), name)
        shop = A.result_card_html(A.result_card_data(A.run_preset("Quetta Shop — 5 kW 3-Phase On-Grid")))
        self.assertIn("switches off during grid outages", shop)

    def test_blocked_design_card_says_why_and_has_no_price(self):
        res = A.run_preset("Islamabad 1-Phase Export Blocker (NEPRA Cap)")
        card = A.result_card_data(res)
        html = A.result_card_html(card)
        self.assertIn("DESIGN STOPPED BEFORE A QUOTE", html)
        self.assertIn("Needs a change", html)
        self.assertNotIn("SAVES EVERY YEAR", html)
        self.assertTrue(card["block_name"])

    def test_seller_card_shows_the_shop_total(self):
        res = A.run_preset("Lahore Home — 10 kW 3-Phase Hybrid with LFP")
        cfg = {"enabled": True, "shop_name": "Noor Solar", "shop_contact": "0300 1234567",
               "prices": {"panel_unit": 45000, "inverter": 400000, "battery_unit": 350000,
                          "structure_per_kwp": 14000, "bos_lump": 80000, "labour": 55000, "net_meter": 160000}}
        card = A.result_card_data(res, seller_config=cfg)
        cap = compute_adjusted_capex(res["design"]["financials"], seller_config=cfg, design=res["design"])
        self.assertTrue(card["is_seller"])
        self.assertEqual(card["cost"], f"PKR {cap['total_custom']:,.0f}")
        self.assertIn("Quote total", A.result_card_html(card))

    def test_share_link_is_text_only_and_names_the_app(self):
        res = A.run_preset("Lahore Home — 10 kW 3-Phase Hybrid with LFP")
        url = A.share_summary_url(A.result_card_data(res))
        self.assertTrue(url.startswith("https://wa.me/?text="))
        self.assertIn("solarsizer-ai.streamlit.app", url.replace("%3A", ":").replace("%2F", "/"))


    def test_every_example_button_gives_a_passing_design_with_a_sensible_payback(self):
        from unittest import mock
        import agent
        nulls = {k: None for k in ("city", "connection_phase", "system_mode", "bill_kwh_month", "bill_kwh_year",
                                   "export_wanted", "backup_needed", "sanctioned_load_kw", "h_bk", "a_roof_m2",
                                   "export_approved", "approved_kw", "grid_status", "profile", "battery_preference")}
        nulls["appliances"] = []
        for label, text in A.STARTERS:
            msgs = [{"role": "assistant", "content": "hi"}, {"role": "user", "content": text}]
            with mock.patch.object(agent, "_extract_requirements", side_effect=lambda m: dict(nulls)):
                _, res, _ = agent.chat_turn_with_options(text, msgs)
            self.assertIsNotNone(res, label)
            self.assertEqual(res["status"], "ok", label)
            pb = res["design"]["financials"]["PB_flat"]
            self.assertLess(pb, 6.0, f"{label}: a showcase example should not show a long payback ({pb} y)")


if __name__ == "__main__":
    unittest.main()
