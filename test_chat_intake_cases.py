"""
SolarSizer: chat intake cases (test_chat_intake_cases.py)
=========================================================
How customer wording (English / Roman Urdu) and the online extractor's output become engine inputs. The extractor is
stubbed (no network, no API key). Run: python -m unittest test_chat_intake_cases
"""

import unittest
from unittest import mock

import agent
import app
from catalog_fixture import LEGACY_INVERTER_CATALOG

NULLS = {k: None for k in (
    "city", "connection_phase", "system_mode", "bill_kwh_month", "bill_kwh_year", "export_wanted",
    "backup_needed", "sanctioned_load_kw", "h_bk", "a_roof_m2", "export_approved", "approved_kw",
    "grid_status", "profile", "battery_preference")}
NULLS["appliances"] = []


def chat(turns, llm=None):
    """Play user turns through handle_chat_turn; the extractor returns `llm` (all-null when not given)."""
    msgs = [{"role": "assistant", "content": "Assalam-o-Alaikum! Main SolarSizer-AI hoon."}]
    out = []
    with mock.patch.object(agent, "_extract_requirements", side_effect=lambda m: dict(llm or NULLS)):
        for t in turns:
            msgs.append({"role": "user", "content": t})
            reply, res = agent.handle_chat_turn(t, msgs)
            msgs.append({"role": "assistant", "content": reply})
            out.append((reply, res))
    return out


def rules(*turns):
    import app
    msgs = [{"role": "assistant", "content": "hi"}]
    for t in turns:
        msgs.append({"role": "user", "content": t})
    return agent._rule_extract(msgs, app.CITIES)


def item(name, w, qty=1, h=4.0, sf=1.0, bk=False):
    return {"name": name, "qty": qty, "wattage": w, "hours_day": h, "surge_factor": sf, "is_backup": bk}


class TestApplianceSurgeDefaults(unittest.TestCase):
    """Customers rarely state a start-up factor; the extractor then returns 1.0. SPEC F1.3 types decide instead."""

    def test_defaults_by_type(self):
        cases = {
            "1.5 ton AC (non-inverter)": 5.0, "fixed speed AC": 5.0, "split AC": 5.0, "window AC": 5.0,
            "1.5 ton inverter AC": 1.0, "DC inverter AC": 1.0,
            "pani ki motor 1 HP": 5.0, "water pump": 5.0, "bore pump": 5.0, "VFD pump": 1.5,
            "fridge": 3.0, "deep freezer": 3.0, "washing machine": 3.0, "inverter fridge": 1.5,
            "ceiling fan": 1.0, "LED lights": 1.0, "LED TV": 1.0, "iron": 1.0,
        }
        for name, want in cases.items():
            got = agent._merge_appliances([item(name, 500)])[0]["surge_factor"]
            self.assertEqual(got, want, name)

    def test_a_stated_factor_is_kept(self):
        self.assertEqual(agent._merge_appliances([item("split AC", 1500, sf=2.5)])[0]["surge_factor"], 2.5)
        self.assertEqual(agent._merge_appliances([{"name": "fridge", "qty": 1, "wattage": 200, "hours_day": 24,
                                                   "is_backup": True}])[0]["surge_factor"], 3.0)

    def test_compressor_start_reaches_the_engine(self):
        llm = dict(NULLS, city="Lahore", connection_phase="single_phase", system_mode="hybrid", export_wanted=False,
                   backup_needed=True, h_bk=4.0, battery_preference="lfp",
                   appliances=[item("1.5 ton AC (non-inverter)", 1800, qty=2, h=8),
                               item("pani ki motor 1 HP", 746, h=1), item("fridge", 200, h=24)])
        (reply, res), = chat(["Lahore, 1 phase, hybrid, zero export, 4 ghante backup, LFP. 2 non-inverter 1.5 ton "
                              "AC 1800 W 8 ghante, 1 HP pani ki motor 746 W 1 ghanta, fridge 200 W 24 ghante"], llm)
        self.assertIsNotNone(res, reply)
        load = res["design"]["load"]
        # F1.3: P_surge = P_peak + max_i (k_start - k_c) x P_i = P_peak + (5 - 0.7) x 1800
        self.assertAlmostEqual(load["P_surge"], load["P_peak"] + 4.3 * 1800, places=1)


def one(text, llm=None, pre=None):
    msgs = [{"role": "assistant", "content": "Assalam-o-Alaikum! Main SolarSizer-AI hoon."}] + list(pre or [])
    msgs.append({"role": "user", "content": text})
    with mock.patch.object(agent, "_extract_requirements", side_effect=lambda m: dict(llm or NULLS)):
        return agent.handle_chat_turn(text, msgs)


class TestExtractorValidation(unittest.TestCase):
    """What the customer typed wins over the online extractor; every extractor value is type-, enum- and
    range-checked; approvals and roof area count only when the customer's own text has them."""

    BASE = "Lahore, 3 phase, hybrid, 1500 units, net metering, sanctioned load 5 kW, 4 hours backup, LFP"

    def test_customer_numbers_win(self):
        _, res = one(self.BASE, llm=dict(NULLS, sanctioned_load_kw=100))
        self.assertEqual((res["status"], res["primary_blocker"]), ("needs_input", "C2.2"))
        _, res = one("Lahore, 3 phase, hybrid, 600 units, zero export, 4 hours backup, LFP",
                     llm=dict(NULLS, bill_kwh_month=6000))
        self.assertEqual(res["design"]["load"]["E_day"], 20.0)

    def test_customer_words_win_for_every_field(self):
        cases = (
            ("Quetta, 1 phase, hybrid, 600 units, zero export, 4 hours backup, LFP", "connection_phase",
             "three_phase", lambda r: r["design"]["inverter"]["phase"] == "single_phase"),
            ("Quetta, 1 phase, hybrid, 600 units, zero export, 4 hours backup, LFP", "city", "Karachi",
             lambda r: r["design_basis"]["city"] == "Quetta"),
            ("Lahore, 3 phase, hybrid, 600 units, zero export, 4 hours backup, LFP", "export_wanted", True,
             lambda r: r["design"]["financials"]["model_inputs"]["export_mode"] == "zero_export"),
            ("Quetta mein ghar hai, 3 phase, hybrid, 600 units, zero export, 4 ghante backup, LFP", "profile",
             "commercial", lambda r: r["design"]["financials"]["model_inputs"]["t_imp"] == 55.0),
            ("Lahore, 3 phase, hybrid, 600 units, zero export, 4 hours backup, tubular", "battery_preference", "lfp",
             lambda r: r["design"]["battery"]["chemistry"] != "LFP"),
        )
        for text, key, value, truthful in cases:
            with self.subTest(field=key):
                _, res = one(text, llm=dict(NULLS, sanctioned_load_kw=10, **{key: value}))
                self.assertEqual(res["status"], "ok")
                self.assertTrue(truthful(res))

    def test_invented_export_approval_is_ignored(self):
        text = "Lahore, 3 phase, hybrid, 900 units, net metering, sanctioned load 12 kW, 4 hours backup, LFP"
        _, res = one(text, llm=dict(NULLS, export_approved=True, approved_kw=50))
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["design"]["settings"]["export_power_limit_w"], 0)
        # The approved figure is used as stated (6 kW, below the 8 kW inverter's rating)...
        _, res = one(text + ", DISCO approved 6 kW export")
        self.assertEqual(res["design"]["inverter"]["p_rated_kw"], 8.0)
        self.assertEqual(res["design"]["settings"]["export_power_limit_w"], 6000)
        # ...and never above the inverter's own rating (GoodWe GW8K-ET-L-G10: 10 kW approved -> 8 kW limit).
        _, res = one(text + ", DISCO approved 10 kW export")
        self.assertEqual(res["design"]["settings"]["export_power_limit_w"], 8000)

    def test_wrong_typed_values_neither_loop_nor_crash(self):
        text = "Quetta, 1 phase, hybrid, 600 units, zero export, 4 hours backup, LFP, sanctioned load 5 kW"
        for key, value in (("bill_kwh_month", "600"), ("connection_phase", "1 phase"), ("system_mode", "Hybrid"),
                           ("battery_preference", "LFP"), ("city", "Quetta, Pakistan"), ("backup_needed", "yes"),
                           ("a_roof_m2", "about 50"), ("sanctioned_load_kw", "5 kW"), ("h_bk", [4]),
                           ("appliances", "fan"), ("bill_kwh_year", float("nan"))):
            with self.subTest(field=key):
                reply, res = one(text, llm=dict(NULLS, **{key: value}))
                self.assertIsNotNone(res, reply)
                self.assertEqual(res["status"], "ok")

    def test_booleans_are_never_numbers(self):
        reply, res = one("Lahore, 3 phase, hybrid, 600 units, zero export, LFP", llm=dict(NULLS, h_bk=True))
        self.assertIsNone(res)  # no hours given: asked, not 1 h
        self.assertIn(agent._PROMPTS_EN["h_bk"], reply)
        cleaned = agent._merge_appliances([{"name": "fan", "qty": True, "wattage": 80, "hours_day": 8},
                                           {"name": "TV", "qty": 1, "wattage": True, "hours_day": 4}])
        self.assertEqual(cleaned, [])

    def test_extractor_values_are_normalised(self):
        import app
        out = agent._clean_llm({"city": "quetta, pakistan", "connection_phase": "Three Phase", "system_mode": "On-Grid",
                                "battery_preference": "Lithium", "bill_kwh_month": "600 units",
                                "sanctioned_load_kw": -5, "h_bk": 100, "export_wanted": "yes"}, app.CITIES,
                               "three phase connection")
        self.assertEqual((out["city"], out["connection_phase"], out["system_mode"], out["battery_preference"]),
                         ("Quetta", "three_phase", "on_grid", "lfp"))
        self.assertEqual((out["bill_kwh_month"], out["sanctioned_load_kw"], out["h_bk"], out["export_wanted"]),
                         (600.0, None, None, True))
        out = agent._clean_llm({"a_roof_m2": 50, "approved_kw": 5, "export_approved": True}, app.CITIES,
                               "roof area 50 m2, approved 5 kW export")
        self.assertEqual((out["a_roof_m2"], out["approved_kw"], out["export_approved"]), (50.0, 5.0, True))
        out = agent._clean_llm({"a_roof_m2": 50, "approved_kw": 5, "export_approved": True}, app.CITIES, "my house")
        self.assertEqual((out["a_roof_m2"], out["approved_kw"], out["export_approved"]), (None, None, None))


class TestRuleIntakeWording(unittest.TestCase):
    def test_preset_runs_are_not_customer_words(self):
        pre = [{"role": "user", "content": "Run preset: Lahore Home — 10 kW 3-Phase Hybrid with LFP"},
               {"role": "assistant", "content": "Design complete for **Lahore Home**."}]
        reply, res = one("Karachi mein ghar hai, 600 units, zero export, 4 ghante backup", pre=pre)
        self.assertIsNone(res)
        self.assertIn(agent._PROMPTS_RU["connection_phase"], reply)
        pre = [{"role": "user", "content": "anything", "source": "preset"}]
        reply, res = one("Multan, 1 phase, hybrid, 500 units, zero export, 4 hours backup, LFP",
                         pre=[{"role": "user", "content": "Run preset: Quetta Shop — 5 kW 3-Phase On-Grid"}])
        self.assertEqual(res["design"]["financials"]["model_inputs"]["t_imp"], 55.0)  # home, not the shop preset

    def test_commercial_only_from_clear_business_wording(self):
        self.assertEqual(agent._profile_from_text("LFP battery to store power for my home"), "home")
        self.assertEqual(agent._profile_from_text("I have a medical store in Quetta"), "commercial")
        self.assertEqual(agent._profile_from_text("meri dukan hai"), "commercial")
        self.assertEqual(agent._profile_from_text("home office, 500 units"), "home")
        self.assertEqual(agent._profile_from_text("my office in Lahore"), "commercial")
        _, home = one("Lahore, 3 phase, hybrid, 600 units, zero export, 4 hours backup, LFP")
        _, res = one("Lahore, 3 phase, hybrid, 600 units, zero export, 4 hours backup, LFP battery to store power "
                     "for my home")
        self.assertEqual(res["design"]["financials"]["S_1"], home["design"]["financials"]["S_1"])

    def test_no_grid_export_is_zero_export(self):
        for text in ("Lahore, hybrid, 3 phase, 600 units, no grid export, 4 hours backup, LFP",
                     "Lahore, hybrid, 3 phase, 600 units, without grid export, 4 hours backup, LFP"):
            r = rules(text)
            self.assertEqual((r["system_mode"], r["export_wanted"]), ("hybrid", False), text)
        self.assertEqual(rules("off-grid, no grid here")["system_mode"], "off_grid")

    def test_negated_city_battery_and_zero_export(self):
        for text, city in (("Lahore, not Quetta", "Lahore"), ("Lahore mein ghar hai, Quetta nahi", "Lahore"),
                           ("Quetta, not Karachi", "Quetta")):
            self.assertEqual(rules(text)["city"], city, text)
        for text, chem in (("tubular chahiye, lithium nahi", "tubular"), ("tubular, not lithium", "tubular"),
                           ("LFP, not tubular", "lfp"), ("lithium chahiye, tubular nahi", "lfp")):
            self.assertEqual(rules(text)["battery_preference"], chem, text)
        self.assertIs(rules("Quetta, 3 phase, hybrid, 600 units, not zero export, LFP")["export_wanted"], True)
        self.assertIs(rules("zero export")["export_wanted"], False)

    def test_bare_number_after_two_numeric_questions_fills_neither(self):
        out = chat(["Quetta, 1 phase, off-grid, LFP", "20"])
        self.assertIsNone(out[1][1])
        self.assertIn("could answer more than one question", out[1][0])
        out = chat(["Quetta, 1 phase, off-grid, LFP", "600 units, 4 hours"])
        self.assertIsNotNone(out[1][1])

    def test_on_grid_with_backup_hours_gets_a_notice(self):
        reply, res = one("Quetta, 3 phase, on-grid, 600 units, net metering, sanctioned load 10 kW, 4 hours backup")
        self.assertIsNone(res["design"]["battery"])
        self.assertIn("choose hybrid or off-grid if you need backup", reply)

    def test_roof_area_in_the_customer_words(self):
        self.assertEqual(rules("roof 20 m2")["a_roof_m2"], 20.0)
        self.assertEqual(rules("roof area is 35 square meters")["a_roof_m2"], 35.0)
        self.assertAlmostEqual(rules("chhat 200 sq ft")["a_roof_m2"], 18.58, places=2)
        self.assertIsNone(rules("roof 20")["a_roof_m2"])  # no unit: not guessed
        _, res = one("Quetta, 3 phase, on-grid, 1000 units, net metering, sanctioned load 10 kW, roof area 20 m2")
        self.assertIn(res["status"], ("ok", "hard_fail"))
        self.assertLessEqual(res["design"]["pv"]["A_need"], 20.0) if res["status"] == "ok" else \
            self.assertFalse(next(c for c in res["checks"] if c["id"] == "C2.1")["passed"])

    def test_no_backup_wording(self):
        for text in ("I don't need backup", "we do not need backup", "hamein backup ki zaroorat nahi",
                     "bina battery wala system chahiye", "battery ke baghair"):
            self.assertIs(rules(text)["backup_needed"], False, text)
        self.assertIs(rules("I need backup")["backup_needed"], True)
        self.assertEqual(rules("bina battery wala system chahiye")["system_mode"], "on_grid")

    def test_green_meter_is_net_billing(self):
        self.assertIs(rules("green meter lagwana hai")["export_wanted"], True)
        for text in ("green meter nahi chahiye", "I don't want a green meter", "no green meter please",
                     "we do not need a green meter"):
            self.assertIs(rules(text)["export_wanted"], False, text)

    def test_negated_or_pending_export_approval_is_never_an_approval(self):
        for text in ("I have no approval yet for 5 kW", "approval for 5 kW not yet received",
                     "applied for 5 kW approval", "5 kW approval abhi nahi mili", "10 kW approved? not yet"):
            r = rules(text)
            self.assertIs(r["export_approved"], False, text)
            self.assertIsNone(r["approved_kw"], text)
        r = rules("DISCO approved 5 kW export")
        self.assertEqual((r["export_approved"], r["approved_kw"]), (True, 5.0))
        r = rules("our net meter is approved")
        self.assertEqual((r["export_approved"], r["approved_kw"]), (True, None))  # the kW is asked
        text = ("Lahore, 3 phase, hybrid, 600 units, net metering, sanctioned load 10 kW, I have no approval yet for "
                "5 kW, 4 hours backup, LFP")
        _, res = one(text, llm=dict(NULLS, export_approved=True, approved_kw=5))
        self.assertEqual(res["design"]["settings"]["export_power_limit_w"], 0)
        reply, res = one("Lahore, 3 phase, hybrid, 600 units, net metering, sanctioned load 10 kW, our net meter is "
                         "approved, 4 hours backup, LFP")
        self.assertIsNone(res)
        self.assertIn(agent._PROMPTS_EN["approved_kw"], reply)

    def test_number_formats_and_seasons(self):
        msgs = [{"role": "assistant", "content": agent._PROMPTS_EN["usage"]}, {"role": "user", "content": "600,4"}]
        import app
        self.assertIsNone(agent._rule_extract(msgs, app.CITIES)["bill_kwh_month"])
        self.assertEqual(rules("1,200 units")["bill_kwh_month"], 1200.0)
        self.assertIsNone(rules("600,4 units")["bill_kwh_month"])
        self.assertEqual(rules("summer 900 units, winter 300 units")["bill_kwh_month"], 600.0)
        self.assertEqual(rules("garmiyon mein 800 units aur sardiyon mein 400 units")["bill_kwh_month"], 600.0)

    def test_negative_sanctioned_load_is_asked_again(self):
        self.assertIsNone(rules("Quetta, 3 phase, on-grid, net metering, sanctioned load -5 kW")["sanctioned_load_kw"])
        self.assertEqual(rules("sanctioned load 5 kW")["sanctioned_load_kw"], 5.0)

    def test_hours_correction_after_a_design(self):
        for second in ("sorry, I meant 6 hours", "nahi, 6 ghante"):
            out = chat(["Lahore, 3 phase, hybrid, 600 units, zero export, 4 hours backup, LFP", second])
            self.assertEqual(out[1][1]["design_basis"]["h_bk"], 6.0, second)

    def test_basic_mode_does_not_invite_an_appliance_list(self):
        out = chat(["Quetta, 3 phase, on-grid, net metering, sanctioned load 10 kW"])
        self.assertNotIn("appliances with quantity", out[0][0])
        with mock.patch.object(agent, "_get_api_key", return_value="key"):
            reply, _ = one("Quetta, 3 phase, on-grid, net metering, sanctioned load 10 kW")
        self.assertIn("appliances with quantity", reply)

    def test_user_prompt_is_read_when_not_in_messages(self):
        with mock.patch.object(agent, "_extract_requirements", side_effect=lambda m: dict(NULLS)):
            reply, res = agent.handle_chat_turn(
                "Quetta, 3 phase, hybrid, 600 units, 4 hours backup, zero export, lithium", [])
        self.assertIsNotNone(res, reply)
        self.assertEqual(res["status"], "ok")


class TestChatReplyText(unittest.TestCase):
    def test_design_basis_states_the_load_the_engine_sized(self):
        apps = [{"name": "AC", "qty": 2, "wattage": 1500, "hours_day": 10, "surge_factor": 1.0, "is_backup": False}]
        reply, res = one("Lahore, 3 phase, hybrid, 300 units, zero export, 4 hours backup, LFP, 2 AC 1500 W 10 hours "
                         "daily", llm=dict(NULLS, appliances=apps))
        self.assertEqual(res["design"]["load"]["E_day"], 30.0)
        self.assertIn("about 900 units/month", reply)  # the list the engine used, not the 300-unit bill

    def test_design_basis_uses_the_customers_own_bill_figure(self):
        reply, res = one("Lahore, 3 phase, hybrid, 7200 units per year, zero export, 4 hours backup, LFP")
        self.assertEqual(res["design_basis"]["units_month"], 600.0)
        self.assertIn("about 600 units/month", reply)

    def test_advisories_list_only_what_the_customer_must_act_on(self):
        reply, res = one("Lahore, 1 phase, hybrid, 800 units, zero export, 4 hours backup, LFP")
        self.assertEqual(res["status"], "ok")
        self.assertNotIn("[C2.3]", reply)
        self.assertNotIn("[C5.5]", reply)
        self.assertIn("[C1.5]", reply)

    def test_on_grid_reply_says_it_switches_off_in_outages(self):
        reply, res = one("Quetta, 3 phase, on-grid, 600 units, net metering, sanctioned load 10 kW")
        self.assertEqual(res["status"], "ok")
        self.assertIn("switches off (anti-islanding", reply)

    def test_soft_advisories_reach_the_reply(self):
        reply, res = one("Lahore, 3 phase, hybrid, 600 units, zero export, 4 hours backup, LFP")
        self.assertIn("[C1.5]", reply)  # bill-only estimate
        self.assertIn("Please check before purchase", reply)

    def test_price_date_and_assumed_backup_hours(self):
        reply, res = one("Lahore, 3 phase, hybrid, 600 units, zero export, no backup, LFP")
        self.assertIn(f"(prices as of {res['design']['financials']['price_as_of']})", reply)
        self.assertIn("backup 4 h (assumed)", reply.splitlines()[1])

    def test_no_fewer_backup_hours_advice_without_backup(self):
        # Legacy catalog: its only 3-phase on-grid unit (7.5 kWp PV input) cannot take this array. (The real catalog
        # designs it on a 10 kW unit.)
        with mock.patch.object(app, "INVERTER_CATALOG", LEGACY_INVERTER_CATALOG):
            reply, res = one("Quetta shop, 3 phase, on-grid, 1500 units, net metering, sanctioned load 20 kW")
        self.assertEqual(res["status"], "hard_fail")
        self.assertNotRegex(reply, r"backup hours|less backup")
        self.assertIn("lower monthly usage", reply)


class TestIntakeFollowUpQuestions(unittest.TestCase):
    """Follow-up questions use what the customer already said and explain what a system size in kW cannot answer."""

    TURNS = ["Mujhay bhi solar setup lagwana hai..", "Khud se koi system design kr k de do.. 7kw tk..Quetta mein",
             "Quetta, 1 phase, 7kw, battery backup 5 hours, zero export"]

    def test_battery_backup_with_an_export_choice_is_a_hybrid(self):
        reply, res = chat(["Quetta mein ghar hai", "Quetta, 1 phase, 7kw, battery backup 5 hours, zero export"])[-1]
        self.assertIsNone(res)
        self.assertNotIn(agent._PROMPTS_RU["system_mode"], reply)
        self.assertIn("hybrid", reply.lower())
        self.assertIn("600 units", reply)  # monthly units are still asked
        self.assertIn(agent._PROMPTS_RU["battery_preference"], reply)

    def test_design_it_yourself_picks_the_battery_and_asks_only_the_units(self):
        reply, res = chat(self.TURNS)[-1]
        self.assertIsNone(res)
        self.assertNotIn(agent._PROMPTS_RU["battery_preference"], reply)
        self.assertIn("LFP battery", reply)  # the choice made for the customer is stated
        self.assertIn("600 units", reply)

    def test_that_hybrid_is_designed_once_units_and_battery_are_given(self):
        reply, res = chat(self.TURNS + ["600 units, LFP"])[-1]
        self.assertIsNotNone(res, reply)
        self.assertEqual(res["status"], "ok")
        self.assertIn("hybrid", res["design"]["inverter"]["model"].lower())

    def test_system_size_in_kw_is_explained_when_units_are_missing(self):
        reply, _ = chat(self.TURNS)[-1]
        self.assertIn("7 kW", reply)
        self.assertIn("units", reply)

    def test_english_system_size_note(self):
        reply, _ = chat(["I want a 5 kW system in Lahore, 3 phase, hybrid, net billing, LFP, 4 hours backup"])[-1]
        self.assertIn("5 kW", reply)
        self.assertIn("monthly units", reply.lower())

    def test_sanctioned_load_is_not_read_as_a_system_size(self):
        reply, _ = chat(["Lahore, 3 phase, hybrid, net billing, sanctioned load 10 kW, LFP, 4 hours backup"])[-1]
        self.assertNotIn("10 kW", reply)

    def test_no_system_size_note_once_units_are_given(self):
        reply, res = chat(["Quetta, 1 phase, 7kw, 600 units, battery backup 5 hours, zero export, LFP"])[-1]
        self.assertIsNotNone(res, reply)
        self.assertNotIn("is the system size", reply)

    def test_off_grid_and_on_grid_choices_are_kept(self):
        _, res = chat(["Quetta, 1 phase, off-grid, 600 units, 8 hours backup, LFP"])[-1]
        self.assertIsNotNone(res)
        self.assertEqual(res["design"]["battery"]["chemistry"], "LFP")
        reply, _ = chat(["Lahore, 3 phase, on-grid, 600 units, zero export"])[-1]
        self.assertNotIn(agent._PROMPTS_EN["battery_preference"], reply)
        self.assertNotIn("hybrid", reply.split("\n")[0].lower())


def chat_options(turns, llm=None):
    """Like chat(), but returns (reply, result, tap options) for every turn."""
    msgs = [{"role": "assistant", "content": "Assalam-o-Alaikum! Main SolarSizer-AI hoon."}]
    out = []
    with mock.patch.object(agent, "_extract_requirements", side_effect=lambda m: dict(llm or NULLS)):
        for t in turns:
            msgs.append({"role": "user", "content": t})
            reply, res, opts = agent.chat_turn_with_options(t, msgs)
            msgs.append({"role": "assistant", "content": reply})
            out.append((reply, res, opts))
    return out


class TestTapOptionsAndChoicesLeftToUs(unittest.TestCase):
    """Every open question comes with tap options; a tap reads exactly like the typed answer; 'you choose' picks a
    stated safe default (never the phase); a system size in kW can be designed directly."""

    def test_first_message_offers_options_for_every_open_question(self):
        _, res, opts = chat_options(["Mujhe solar lagwana hai"])[-1]
        self.assertIsNone(res)
        self.assertEqual([g["field"] for g in opts],
                         ["city", "system_mode", "connection_phase", "usage", "export_wanted", "backup_needed"])
        city = next(g for g in opts if g["field"] == "city")
        self.assertEqual(len(city["choices"]), 8)

    def test_each_tap_answers_its_own_question(self):
        start = "Lahore mein ghar hai"
        _, _, opts = chat_options([start])[-1]
        for group in opts:
            for label, text in group["choices"]:
                if group["field"] == "connection_phase" and text not in ("1 phase", "3 phase"):
                    continue  # the phase is never guessed: "not sure" gets how-to-check help instead
                _, res, after = chat_options([start, text])[-1]
                fields = [g["field"] for g in after]
                self.assertNotIn(group["field"], fields, f"{group['field']} still asked after tapping {label!r}")

    def test_full_design_by_taps_only(self):
        taps = ["Mujhe solar lagwana hai", "Quetta", "hybrid", "1 phase", "500 units", "zero export",
                "4 ghante backup", "LFP battery"]
        reply, res, opts = chat_options(taps)[-1]
        self.assertIsNotNone(res, reply)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(opts, [])

    def test_you_choose_battery_and_export_are_stated_in_the_quote_basis(self):
        reply, res, _ = chat_options(["Lahore, 3 phase, 600 units, hybrid, 4 hours backup",
                                      "Battery: you choose", "Export: you choose"])[-1]
        self.assertIsNotNone(res, reply)
        self.assertEqual(res["design"]["battery"]["chemistry"], "LFP")
        self.assertEqual(res["design_basis"]["assumed"], ["zero export", "LFP battery"])
        from quote_pdf import design_basis_text
        self.assertIn("you asked us to choose", design_basis_text(res))
        self.assertIn("you asked us to choose", reply)

    def test_phase_not_sure_explains_how_to_check_and_never_guesses(self):
        reply, res, opts = chat_options(["Lahore, 600 units, hybrid, zero export, 4 hours backup, LFP",
                                         "Phase: not sure"])[-1]
        self.assertIsNone(res)
        self.assertIn("3 Phase", reply)
        self.assertEqual([g["field"] for g in opts], ["connection_phase"])

    def test_design_a_kw_system_gives_that_size(self):
        turns = ["Quetta, 1 phase, hybrid, zero export, 5 hours backup, LFP, 5kw system chahiye"]
        reply, res, opts = chat_options(turns)[-1]
        self.assertIsNone(res)
        usage = next(g for g in opts if g["field"] == "usage")
        label, text = usage["choices"][-1]
        self.assertEqual(text, "Design a 5 kW system")
        reply, res, _ = chat_options(turns + [text])[-1]
        self.assertIsNotNone(res, reply)
        self.assertEqual(res["status"], "ok")
        kwp = res["design"]["pv"]["P_pv_real"]
        self.assertLessEqual(kwp, 5.0)
        self.assertGreater(kwp, 5.0 - 2 * 0.58)  # within about two panels of the size asked
        self.assertIn("5 kW size asked", reply)

    def test_roman_urdu_kw_design_tap(self):
        turns = ["Mujhay bhi solar setup lagwana hai..", "Khud se koi system design kr k de do.. 7kw tk..Quetta mein",
                 "Quetta, 1 phase, 7kw, battery backup 5 hours, zero export"]
        _, _, opts = chat_options(turns)[-1]
        usage = next(g for g in opts if g["field"] == "usage")
        self.assertEqual(usage["choices"][-1][1], "Design a 7 kW system")  # options are always English
        reply, res, _ = chat_options(turns + ["Design a 7 kW system"])[-1]
        self.assertIsNotNone(res, reply)
        self.assertNotEqual(res["status"], "hard_fail", reply)  # never a blocked quote for a size we chose
        kwp = res["design"]["pv"]["P_pv_real"]
        self.assertLessEqual(kwp, 7.0)
        if kwp < 7.0 - 0.58:  # the 1-phase inverter limit: say that the full size does not fit
            self.assertIn("pura nahi ban sakta", reply)

    def test_full_kw_size_on_three_phase(self):
        turns = ["Lahore, 3 phase, hybrid, zero export, 4 hours backup, LFP", "Design a 7 kW system"]
        reply, res, _ = chat_options(turns)[-1]
        self.assertIsNotNone(res, reply)
        self.assertNotEqual(res["status"], "hard_fail", reply)
        self.assertGreater(res["design"]["pv"]["P_pv_real"], 7.0 - 2 * 0.58)
        self.assertNotIn("does not fit", reply)

    def test_doing_it_myself_is_not_a_choice_left_to_us(self):
        self.assertEqual(agent._delegated_fields(["Main khud kar lunga, Lahore 3 phase"]), set())
        self.assertEqual(agent._delegated_fields(["khud se design kar do"]),
                         {"battery_preference", "export_wanted", "system_mode", "h_bk"})
        self.assertEqual(agent._delegated_fields(["Battery: aap chun lein"]), {"battery_preference"})

    def test_taps_keep_the_customers_language(self):
        taps = ["Mujhay bhi solar setup lagwana hai..", "Quetta", "hybrid", "1 phase", "500 units", "zero export",
                "Battery: you choose"]
        replies = chat_options(taps)
        for (reply, _, opts), sent in zip(replies, taps):
            self.assertTrue(reply.startswith(("Design ke liye", "Kitne ghante", "Note:", "Battery:", "Shukriya",
                                              "Load-shedding", "Aap ne humein")), f"after {sent!r}: {reply[:60]}")
        self.assertEqual(replies[-1][2][-1]["choices"][-1][0], "You choose")  # English options, Urdu replies

    def test_type_your_own_value_gets_its_unit(self):
        self.assertEqual(agent.own_answer_text("usage", "650"), "650 units")
        self.assertEqual(agent.own_answer_text("usage", "650 units"), "650 units")
        self.assertEqual(agent.own_answer_text("h_bk", "5", roman_urdu=True), "5 ghante backup")
        self.assertEqual(agent.own_answer_text("sanctioned_load_kw", "8"), "sanctioned load 8 kW")
        self.assertEqual(agent.own_answer_text("city", "Quetta"), "Quetta")
        _, _, opts = chat_options(["Mujhe solar lagwana hai"])[-1]
        self.assertTrue(all(g["own_label"] for g in opts))
        for field, typed in (("usage", "650"), ("h_bk", "5"), ("sanctioned_load_kw", "8")):
            sent = agent.own_answer_text(field, typed)
            self.assertIn(typed, sent)
        r = rules(agent.own_answer_text("usage", "650"))
        self.assertEqual(r["bill_kwh_month"], 650.0)
        self.assertEqual(rules(agent.own_answer_text("sanctioned_load_kw", "8"))["sanctioned_load_kw"], 8.0)

    def test_no_backup_needed_means_no_backup(self):
        self.assertIs(rules("No backup needed")["backup_needed"], False)
        self.assertIs(rules("Backup needed")["backup_needed"], True)

    def test_the_quote_pdf_with_a_stated_choice_stays_one_page(self):
        from quote_pdf import build_quote_pdf
        _, res, _ = chat_options(["Lahore, 3 phase, 600 units, 4 hours backup, khud se design kar do"])[-1]
        self.assertIsNotNone(res)
        data = build_quote_pdf(res)
        import re as _re
        self.assertEqual(len(_re.findall(rb"/Type\s*/Page\b(?!s)", data)), 1)



class TestKnownSoFar(unittest.TestCase):
    """The open-question card shows what the chat already understood, from the same values the design will use."""

    def test_known_answers_are_listed_with_their_values(self):
        _, res, opts = chat_options(["Lahore mein ghar hai, 600 units, 1 phase"])[-1]
        self.assertIsNone(res)
        known = dict(opts[0]["known"])
        self.assertEqual(known["City"], "Lahore")
        self.assertEqual(known["Monthly units"], "600")
        self.assertEqual(known["Phase"], "1-phase")
        self.assertNotIn("Battery", known)

    def test_choices_left_to_us_are_marked(self):
        _, _, opts = chat_options(["Lahore, 3 phase, 600 units, hybrid, 4 hours backup", "Battery: you choose"])[-1]
        known = dict(opts[0]["known"])
        self.assertEqual(known["Battery"], "LFP (our choice)")

    def test_nothing_known_yet(self):
        _, _, opts = chat_options(["Mujhe solar lagwana hai"])[-1]
        self.assertEqual(opts[0]["known"], [])


class TestPhaseIsNeverGuessed(unittest.TestCase):
    """The phase decides the inverter and the 1-phase export limit: an extractor value counts only when the customer
    mentioned the phase."""

    def test_extractor_phase_without_customer_words_is_dropped(self):
        llm = dict(NULLS, connection_phase="single_phase")
        reply, res = chat(["Mujhay bhi solar setup lagwana hai..", "Quetta", "hybrid"], llm=llm)[-1]
        self.assertIsNone(res)
        self.assertIn(agent._PROMPTS_RU["connection_phase"], reply)

    def test_extractor_phase_with_customer_words_is_kept(self):
        llm = dict(NULLS, connection_phase="three_phase")
        reply, _ = chat(["Quetta, three-phase connection hai, hybrid"], llm=llm)[-1]
        self.assertNotIn(agent._PROMPTS_RU["connection_phase"], reply)


class TestReplyLanguageSwitch(unittest.TestCase):
    """The chat's language switch: Auto follows the customer's words; English / Roman Urdu fix the reply language."""

    def run_lang(self, text, language):
        msgs = [{"role": "assistant", "content": "hi"}, {"role": "user", "content": text}]
        with mock.patch.object(agent, "_extract_requirements", side_effect=lambda m: dict(NULLS)):
            return agent.chat_turn_with_options(text, msgs, language=language)

    def test_auto_follows_the_customer(self):
        self.assertTrue(self.run_lang("Quetta mein ghar hai", "auto")[0].startswith("Design ke liye"))
        self.assertTrue(self.run_lang("I have a house in Quetta", "auto")[0].startswith("To run the design"))

    def test_fixed_language_wins(self):
        self.assertTrue(self.run_lang("Quetta mein ghar hai", "en")[0].startswith("To run the design"))
        self.assertTrue(self.run_lang("I have a house in Quetta", "ru")[0].startswith("Design ke liye"))

    def test_design_reply_in_the_chosen_language(self):
        text = "Lahore, 3 phase, 600 units, hybrid, zero export, 4 hours backup, LFP"
        self.assertIn("Aap ka solar design", self.run_lang(text, "ru")[0])
        self.assertIn("Your solar design", self.run_lang(text, "en")[0])

    def test_default_is_auto(self):
        msgs = [{"role": "assistant", "content": "hi"}, {"role": "user", "content": "Quetta mein ghar hai"}]
        with mock.patch.object(agent, "_extract_requirements", side_effect=lambda m: dict(NULLS)):
            self.assertTrue(agent.chat_turn_with_options("Quetta mein ghar hai", msgs)[0].startswith("Design ke liye"))



class TestWhatIfFollowUps(unittest.TestCase):
    """What-if follow-ups sent after a passing design yield a new passing design or the expected next question."""

    BASE_DESIGN = "Lahore home, 3 phase, 600 units, hybrid, zero export, 4 hours backup, LFP"

    def _after_base(self, followup: str):
        msgs = [{"role": "assistant", "content": "hi"}, {"role": "user", "content": self.BASE_DESIGN}]
        with mock.patch.object(agent, "_extract_requirements", side_effect=lambda m: dict(NULLS)):
            reply0, res0, _ = agent.chat_turn_with_options(self.BASE_DESIGN, msgs)
            self.assertIsNotNone(res0)
            self.assertEqual(res0["status"], "ok")
            msgs.append({"role": "assistant", "content": reply0})
            msgs.append({"role": "user", "content": followup})
            reply1, res1, opts1 = agent.chat_turn_with_options(followup, msgs)
        return res0, reply1, res1, opts1

    def test_more_backup_6h_increases_battery(self):
        res0, _, res1, _ = self._after_base("6 hours backup")
        self.assertIsNotNone(res1)
        self.assertEqual(res1["status"], "ok")
        self.assertGreaterEqual(
            res1["design"]["battery"]["E_batt_real"],
            res0["design"]["battery"]["E_batt_real"],
        )

    def test_cheaper_battery_switches_to_tubular(self):
        _, _, res1, _ = self._after_base("tubular battery")
        self.assertIsNotNone(res1)
        self.assertEqual(res1["status"], "ok")
        self.assertNotEqual(str(res1["design"]["battery"]["chemistry"]).upper(), "LFP")

    def test_net_billing_asks_sanctioned_load(self):
        _, _, res1, opts1 = self._after_base("net billing")
        self.assertIsNone(res1)
        self.assertTrue(opts1)
        self.assertEqual(opts1[0]["field"], "sanctioned_load_kw")

if __name__ == "__main__":
    unittest.main()
