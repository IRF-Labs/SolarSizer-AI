"""Brand-neutral inverter choice: specification, every compatible catalog model, factual badges, and a quote that
prices the specification until the customer chooses a model."""
from __future__ import annotations

import os
import unittest

from streamlit.testing.v1 import AppTest

import agent
import app as app_module
from quote_pdf import build_quote_pdf
from solarsizer_engine import run_brand_neutral_design, run_design_pipeline
from test_quote_consistency import pdf_text
from ui.components import plain_model_failure
from ui.inverter_choice import badges, card_rows, filter_models, price_tiers, sort_models, spec_chips
from ui.state import build_run_kwargs

agent._get_api_key = lambda: None
APP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app.py")


def _lahore_kwargs() -> dict:
    return build_run_kwargs(city_name="Lahore", mode="hybrid", phase="three_phase", bill_month=1200.0,
                            export_wanted=True, sanctioned_load_kw=12.0, h_bk=4.0, battery_pref="lfp")


def _m(model, brand, price=None, eta=0.97, kw=10.0, ok=True, certified=True):
    return {"model": model, "brand": brand, "price_pkr": price, "eta_inv": eta, "p_rated_kw": kw, "certified": certified,
            "compatible": ok, "status": "ok" if ok else "hard_fail", "failed_checks": []}


class TestBrandNeutralQuote(unittest.TestCase):
    def test_no_model_chosen_quotes_the_compatible_range_and_the_specification(self) -> None:
        res = run_brand_neutral_design(_lahore_kwargs(), app_module.INVERTER_CATALOG)
        self.assertEqual(res["status"], "ok")
        view = res["inverter_choice"]
        priced = [m for m in view["models"] if m["compatible"] and isinstance(m["price_pkr"], list)]
        self.assertGreaterEqual(len(priced), 2)
        lo = min(m["price_pkr"][0] for m in priced)
        hi = max(m["price_pkr"][1] for m in priced)
        self.assertEqual((lo, hi), (345000.0, 525000.0))
        line = res["design"]["financials"]["capex_breakdown"]["inverter"]
        self.assertEqual((line["low"], line["high"]), (lo, hi))
        inv = res["design"]["inverter"]
        self.assertEqual(inv["price_basis"], "compatible_range")
        label = f"3-phase hybrid inverter, at least {view['spec']['min_ac_kw']:g} kW, {view['compatible_count']} compatible models"
        self.assertEqual(inv["quote_label"], label)
        self.assertEqual(line["label"], label)
        # The total moves by exactly the inverter line versus the reference model's own price.
        raw = run_design_pipeline(**_lahore_kwargs())
        raw_line = raw["design"]["financials"]["capex_breakdown"]["inverter"]
        self.assertEqual(res["design"]["financials"]["C_cap_low"] - raw["design"]["financials"]["C_cap_low"],
                         lo - raw_line["low"])
        text = pdf_text(build_quote_pdf(res))
        self.assertIn(label, text)
        self.assertIn(f"At least {view['spec']['min_ac_kw']:g} kW", text)
        self.assertIn("345,000", text)
        self.assertIn("525,000", text)
        self.assertNotIn(raw["design"]["inverter"]["selected_model"], text)

    def test_chosen_model_is_named_and_priced_by_its_own_price(self) -> None:
        chosen = next(m for m in app_module.INVERTER_CATALOG if m["model"] == "GoodWe GW10K-ET-L-G10")
        res = run_brand_neutral_design(_lahore_kwargs(), app_module.INVERTER_CATALOG, chosen=chosen)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["inverter_choice"]["chosen_model"], "GoodWe GW10K-ET-L-G10")
        line = res["design"]["financials"]["capex_breakdown"]["inverter"]
        self.assertEqual((line["low"], line["high"]), (500000.0, 500000.0))
        self.assertNotIn("quote_label", res["design"]["inverter"])
        text = pdf_text(build_quote_pdf(res))
        self.assertIn("GoodWe GW10K-ET-L-G10", text)
        self.assertIn("500,000", text)
        self.assertNotIn("compatible models", text)

    def test_inverter_quote_is_validated(self) -> None:
        for bad in ({"label": "", "price_pkr": [1, 2]}, {"label": "x", "price_pkr": [3, 2]},
                    {"label": "x", "price_pkr": [0, 2]}, {"label": "x", "price_pkr": None}):
            with self.assertRaises(ValueError):
                run_design_pipeline(**_lahore_kwargs(), inverter_quote=bad)


class TestBadgesAndBands(unittest.TestCase):
    def test_badges_come_from_numbers_only(self) -> None:
        models = [_m("A1", "A", [300000, 420000], 0.970), _m("B1", "B", [310000, 330000], 0.975),
                  _m("C1", "C", None, 0.975), _m("D1", "D", [200000, 210000], 0.990, ok=False)]
        tags = badges(models)
        self.assertEqual(tags["A1"], ["Lowest Price"])  # lowest LOW price among priced compatible models
        # B1 is also the best value: 32,000 PKR per kW (mid price) vs A1's 36,000
        self.assertEqual(tags["B1"], ["Recommended: Best Value", "Highest Efficiency (97.5%)"])
        self.assertEqual(tags["C1"], ["Highest Efficiency (97.5%)"])  # a tie is shown on both
        self.assertNotIn("D1", tags)  # an incompatible model never gets a badge

    def test_no_badge_when_figures_do_not_differ(self) -> None:
        models = [_m("A1", "A", [300000, 320000], 0.97), _m("B1", "B", [300000, 350000], 0.97)]
        # same lowest price and same efficiency: no price or efficiency badge; A1's mid price per kW is lower
        self.assertEqual(badges(models), {"A1": ["Recommended: Best Value"]})
        self.assertEqual(badges([_m("A1", "A", [1, 2], 0.97)]), {})

    def test_price_bands_split_priced_models_in_thirds(self) -> None:
        models = [_m(f"M{i}", "X", [100000 * i, 100000 * i]) for i in range(1, 7)] + [_m("N", "Y", None)]
        tiers = price_tiers(models)
        self.assertEqual([tiers[f"M{i}"] for i in range(1, 7)],
                         ["Economy", "Economy", "Standard", "Standard", "Premium", "Premium"])
        self.assertNotIn("N", tiers)
        self.assertEqual([m["model"] for m in filter_models(models, "Premium", tiers)], ["M5", "M6"])
        self.assertEqual(len(filter_models(models, "All", tiers)), 7)
        self.assertEqual(sort_models(models, "Price")[-1]["model"], "N")

    def test_spec_chips_and_plain_failure(self) -> None:
        spec = {"topology": "hybrid", "phase": "three_phase", "min_ac_kw": 6.25, "min_surge_w": 7500.0,
                "pv_array_kwp": 9.86, "battery_bus": "48 V class", "export": True, "max_ac_kw": 12.0}
        self.assertEqual(spec_chips(spec), ["3-Phase Hybrid", "At Least 6.25 kW", "Surge At Least 7.5 kW",
                                            "Takes a 9.86 kWp Array", "48 V Battery Bus", "Net Billing",
                                            "Up To 12 kW Sanctioned"])
        self.assertEqual(plain_model_failure([{"id": "C6.1", "name": "x"}]),
                         "Battery cable / breaker cannot be coordinated")
        self.assertEqual(plain_model_failure([{"id": "C2.2", "limit": 12.0}, {"id": "C4.4"}]),
                         "Inverter above the 12 kW sanctioned load")


class TestCompatibleSectionInApp(unittest.TestCase):
    def _lahore_demo(self) -> AppTest:
        at = AppTest.from_file(APP, default_timeout=60).run()
        [b for b in at.button if b.label == "See a Demo"][0].click().run()
        [b for b in at.button if b.key == "dlg_run_demo_1"][0].click().run()
        self.assertFalse(at.exception, [e.value for e in at.exception])
        return at

    def test_section_lists_compatible_models_and_choice_reprices_the_quote(self) -> None:
        at = self._lahore_demo()
        md = "\n".join(m.value for m in at.markdown)
        self.assertIn("What Your System Needs", md)
        view = at.session_state["latest_result"]["inverter_choice"]
        compat = [m for m in view["models"] if m["compatible"]]
        brands = {m.get("brand") or "Generic Class" for m in compat}
        self.assertGreaterEqual(len(brands), 2)
        self.assertIn(f"{len(compat)} Compatible Models · {len(brands)} Brands", md)
        choose = [b for b in at.button if b.label == "Choose This Model"]
        certified = [m for m in compat if m.get("certified")]
        self.assertTrue(certified)
        # All models are shown: certified ones in the top section, local / not certified ones below
        self.assertEqual(len(choose), len(compat))
        self.assertIn(f"Internationally Certified ({len(certified)})", md)
        if len(compat) > len(certified):
            self.assertIn(f"Local / Not Certified ({len(compat) - len(certified)})", md)
            self.assertLess(md.index("Internationally Certified ("), md.index("Local / Not Certified ("))
        n_bad = len(view["models"]) - len(compat)
        self.assertIn(f"Not Compatible With This Design ({n_bad})", [e.label for e in at.expander])
        self.assertIn("In your quote:</b> Inverter, 3-phase hybrid", md)

        [b for b in at.button if b.key == "bn_choose_goodwe_gw10k_et_l_g10"][0].click().run()
        self.assertFalse(at.exception, [e.value for e in at.exception])
        res = at.session_state["latest_result"]
        self.assertEqual(res["design"]["inverter"]["selected_model"], "GoodWe GW10K-ET-L-G10")
        self.assertEqual(at.session_state["eq_inverter"], "GoodWe GW10K-ET-L-G10")
        text = pdf_text(build_quote_pdf(res))
        self.assertIn("GoodWe GW10K-ET-L-G10", text)
        self.assertIn("500,000", text)
        self.assertIn("Chosen for Your Quote", [b.label for b in at.button])

        [b for b in at.button if b.key == "bn_unchoose"][0].click().run()
        line = at.session_state["latest_result"]["design"]["financials"]["capex_breakdown"]["inverter"]
        self.assertEqual((line["low"], line["high"]), tuple(view["price_range_pkr"]))



class TestCardRows(unittest.TestCase):
    def test_rows_fill_the_width_and_never_leave_a_lone_card(self):
        cases = {0: [], 1: [1], 2: [2], 3: [3], 4: [2, 2], 5: [3, 2], 6: [3, 3], 7: [3, 2, 2], 9: [3, 3, 3], 10: [3, 3, 2, 2]}
        for n, rows in cases.items():
            self.assertEqual(card_rows(n), rows, n)
        for n in range(2, 40):
            rows = card_rows(n)
            self.assertEqual(sum(rows), n)
            self.assertTrue(all(r in (2, 3) for r in rows), (n, rows))

if __name__ == "__main__":
    unittest.main()


class TestInstallerPricesDecidePayback(unittest.TestCase):

    def test_shop_inverter_price_changes_the_payback(self):
        import app as app_module
        from quote_pdf import compute_adjusted_capex

        res = app_module.run_preset("Lahore Home — 10 kW 3-Phase Hybrid with LFP")
        d = res["design"]
        base = {"enabled": True, "shop_name": "Test Shop", "shop_contact": "", "prices": {
            "panel_unit": 19750, "battery_unit": 265000, "structure_per_kwp": 14000,
            "bos_lump": 80000, "labour": 55000, "net_meter": 160000}}
        cheap = compute_adjusted_capex(d["financials"], seller_config={**base, "prices": {**base["prices"], "inverter": 200000}},
                                       design=d)
        dear = compute_adjusted_capex(d["financials"], seller_config={**base, "prices": {**base["prices"], "inverter": 600000}},
                                      design=d)
        self.assertLess(cheap["total_custom"], dear["total_custom"])
        self.assertNotEqual(cheap["payback_line"], dear["payback_line"])


class TestRightSizedAlternatives(unittest.TestCase):

    def test_far_larger_units_are_listed_as_oversized_not_compatible(self):
        import solarsizer_engine as eng

        view = eng.compatible_inverters(build_run_kwargs(
            city_name="Lahore", mode="hybrid", phase="three_phase", bill_month=600.0,
            export_wanted=False, sanctioned_load_kw=None, h_bk=4.0, battery_pref="lfp"))
        cap = view["spec"]["right_size_cap_kw"]
        smallest = min(float(m["p_rated_kw"]) for m in view["models"]
                       if m.get("compatible") or m["failed_checks"] == ["OVERSIZED"])
        self.assertEqual(cap, round(max(1.5 * view["spec"]["min_ac_kw"], 1.25 * smallest), 2))
        for m in view["models"]:
            if m["compatible"]:
                self.assertLessEqual(float(m["p_rated_kw"]), cap)
            if m["failed_checks"] == ["OVERSIZED"]:
                self.assertGreater(float(m["p_rated_kw"]), cap)
                self.assertIn("Oversized for this design", plain_model_failure(m["failed_details"]))
        self.assertTrue(any(m["failed_checks"] == ["OVERSIZED"] for m in view["models"]))


class TestBestValue(unittest.TestCase):

    def test_best_value_is_lowest_price_per_kw_and_never_the_dearer_equal_rating(self):
        from ui.inverter_choice import best_value_model

        ms = [_m("A 8", "A", [374000, 390000], eta=0.971, kw=8.0), _m("B 10", "B", [345000, 419000], eta=0.97, kw=10.0),
              _m("C 8", "C", [515000, 525000], eta=0.976, kw=8.0), _m("D 10", "D", None, kw=10.0)]
        self.assertEqual(best_value_model(ms), "B 10")  # 38,200 PKR/kW vs 47,750 and 65,000
        b = badges(ms)
        self.assertIn("Recommended: Best Value", b["B 10"])
        self.assertNotIn("Recommended: Best Value", b.get("C 8", []))
        self.assertEqual(sort_models(ms, "Best Value")[0]["model"], "B 10")
        # price per kW is weighed by efficiency: 380,000 / 0.965 beats 390,000 / 0.975 (39,378 vs 40,000 per kW)
        close = [_m("E", "E", [380000, 380000], eta=0.965, kw=10.0), _m("F", "F", [390000, 390000], eta=0.975, kw=10.0)]
        self.assertEqual(best_value_model(close), "E")
        self.assertEqual(sort_models(close, "Best Value")[0]["model"], best_value_model(close))
        # below the 96 % quality bar a cheaper model is listed but never recommended
        bar = [_m("G", "G", [125000, 145000], eta=0.95, kw=6.2), _m("H", "H", [185000, 209000], eta=0.961, kw=6.0),
               _m("I", "I", [177500, 215000], eta=0.962, kw=6.0)]
        self.assertEqual(best_value_model(bar), "I")
        # without independent certification evidence a model is never recommended
        uncert = [_m("J", "J", [100000, 100000], eta=0.98, kw=10.0, certified=False), _m("K", "K", [300000, 300000], eta=0.97, kw=10.0)]
        self.assertEqual(best_value_model(uncert), None)  # only one certified priced model: nothing to compare
        self.assertEqual(best_value_model(uncert + [_m("L", "L", [350000, 350000], eta=0.97, kw=10.0)]), "K")

    def test_recommendation_goes_only_to_certified_models(self):
        import solarsizer_engine as eng
        from ui.inverter_choice import best_value_model

        view = eng.compatible_inverters(_lahore_kwargs())
        bv = best_value_model(view["models"])
        self.assertIsNotNone(bv)
        chosen = [m for m in view["models"] if m["model"] == bv][0]
        self.assertTrue(chosen["certified"])
        self.assertGreaterEqual(float(chosen["eta_inv"]), 0.96)
        for m in view["models"]:
            if m["compatible"] and not m["certified"]:
                self.assertNotEqual(m["model"], bv)


class TestValueOrder(unittest.TestCase):

    def test_best_value_order_quality_for_price_row_by_row(self):
        ms = [_m("Cheap low eff", "A", [125000, 145000], eta=0.95, kw=6.2, certified=False),
              _m("Good value", "B", [177500, 215000], eta=0.962, kw=6.0, certified=False),
              _m("Dear", "C", [244000, 251000], eta=0.976, kw=6.6, certified=False),
              _m("Certified", "D", [185000, 209000], eta=0.961, kw=6.0, certified=True),
              _m("No price", "E", None, eta=0.97, kw=6.0, certified=False)]
        order = [m["model"] for m in sort_models(ms, "Best Value")]
        self.assertEqual(order, ["Certified", "Good value", "Dear", "Cheap low eff", "No price"])


class TestCertificationCategories(unittest.TestCase):

    def test_certified_and_local_models_are_kept_apart(self):
        from ui.inverter_choice import by_certification

        ms = [_m("Cert A", "A", [300000, 320000], certified=True), _m("Local B", "B", [150000, 160000], certified=False),
              _m("Cert C", "C", None, certified=True)]
        self.assertEqual([m["model"] for m in by_certification(ms, "Internationally Certified")], ["Cert A", "Cert C"])
        self.assertEqual([m["model"] for m in by_certification(ms, "Local / Not Certified")], ["Local B"])
        self.assertEqual(len(by_certification(ms, "All")), 3)


class TestCertifiedFirst(unittest.TestCase):

    def test_certified_models_always_rank_ahead_of_uncertified(self):
        ms = [_m("Local cheap", "L", [100000, 100000], eta=0.98, kw=10.0, certified=False),
              _m("Cert dear", "C", [500000, 500000], eta=0.95, kw=10.0, certified=True)]
        self.assertEqual([m["model"] for m in sort_models(ms, "Best Value")], ["Cert dear", "Local cheap"])
