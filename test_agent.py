"""Offline tests for agent.py intake (LLM extractor stubbed; no network, no API key).
Run: python -m unittest test_agent.py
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
    """Play user turns through handle_chat_turn; LLM returns all-null (worst case) unless given."""
    msgs = [{"role": "assistant", "content": "Assalam-o-Alaikum! Main SolarSizer-AI hoon."}]
    out = []
    with mock.patch.object(agent, "_extract_requirements", side_effect=lambda m: dict(llm or NULLS)):
        for t in turns:
            msgs.append({"role": "user", "content": t})
            reply, res = agent.handle_chat_turn(t, msgs)
            msgs.append({"role": "assistant", "content": reply})
            out.append((reply, res))
    return out


class TestAgentIntake(unittest.TestCase):
    def test_offgrid_never_asks_grid_questions_roman_urdu(self):
        out = chat(["Quetta mein ghar hai, off-grid system chahiye", "1 phase, 600 units, 4 ghante backup, LFP"])
        first, _ = out[0]
        for word in ("export", "sanctioned", "net billing", "grid band"):
            self.assertNotIn(word, first.lower())
        reply, res = out[-1]
        self.assertIsNotNone(res)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["design"]["settings"]["charger_source_priority"], "OSO")
        self.assertIn("Aap ka solar design", reply)

    def test_shorthand_zero_exp_and_yes_do_not_loop(self):
        out = chat(["Lahore, 3 phase, hybrid, 800 units", "Zero exp", "Yes", "4 hours", "LFP"])
        replies = [r for r, _ in out]
        for a, b in zip(replies, replies[1:]):
            self.assertNotEqual(a, b, "agent repeated the same question verbatim")
        self.assertEqual(out[-1][1]["status"], "ok")

    def test_yes_answers_single_boolean_question(self):
        msgs = [{"role": "assistant", "content": agent._PROMPTS_EN["backup_needed"]},
                {"role": "user", "content": "Yes"}]
        self.assertTrue(agent._rule_extract(msgs, {"Lahore": {}})["backup_needed"])
        msgs = [{"role": "assistant", "content": agent._PROMPTS_RU["export_wanted"]},
                {"role": "user", "content": "nahi"}]
        self.assertFalse(agent._rule_extract(msgs, {"Lahore": {}})["export_wanted"])

    def test_missing_fields_are_batched_in_one_message(self):
        reply, res = chat(["I want solar"])[0]
        self.assertIsNone(res)
        for key in ("city", "system_mode", "connection_phase", "usage"):
            self.assertIn(agent._PROMPTS_EN[key], reply)

    def test_ongrid_skips_backup_and_battery(self):
        reply, res = chat(["Quetta shop, 3 phase, on-grid, 700 units, net metering, sanctioned load 10 kW"])[0]
        self.assertIsNotNone(res, reply)
        self.assertEqual(res["status"], "ok")
        self.assertIsNone(res["design"]["battery"])

    def test_flat_tariff_is_profile_aware_and_stated(self):
        reply, res = chat(["Quetta shop, 3 phase, on-grid, 700 units, net metering, sanctioned load 10 kW"])[0]
        self.assertEqual(res["design"]["financials"]["model_inputs"]["t_imp"], 60.0)
        self.assertIn("flat import rate of 60 PKR/kWh", reply)
        reply_h, res_h = chat(["Quetta ghar, 3 phase, on-grid, 700 units, net metering, sanctioned load 10 kW"])[0]
        self.assertEqual(res_h["design"]["financials"]["model_inputs"]["t_imp"], 55.0)
        self.assertIn("flat rate 55 PKR/unit", reply_h)

    def test_negated_mode_correction_and_either_or_answers(self):
        import app
        for text, mode in (("hybrid, not off-grid", "hybrid"), ("hybrid, off-grid nahi chahiye", "hybrid"),
                           ("on-grid, not hybrid", "on_grid"), ("off-grid", "off_grid")):
            self.assertEqual(agent._rule_extract([{"role": "user", "content": text}], app.CITIES)["system_mode"],
                             mode, text)
        r = agent._rule_extract([{"role": "user", "content":
                                  "3 phase meter hai 10 kw sanctioned load, nahi nahi single phase 5 kw hai"}], app.CITIES)
        self.assertEqual((r["connection_phase"], r["sanctioned_load_kw"]), ("single_phase", 5.0))
        r = agent._rule_extract([{"role": "user", "content": "teen phase nahi hai, single phase"}], app.CITIES)
        self.assertEqual(r["connection_phase"], "single_phase")  # a plain negation still negates
        either_or = [{"role": "user", "content": "Quetta, 3 phase, hybrid, 600 units, 4 hours backup"},
                     {"role": "assistant", "content": agent._PROMPTS_EN["export_wanted"]},
                     {"role": "user", "content": "haan"}]
        self.assertIsNone(agent._rule_extract(either_or, app.CITIES)["export_wanted"])
        yes_no = [{"role": "user", "content": "Quetta"},
                  {"role": "assistant", "content": agent._PROMPTS_EN["backup_needed"]},
                  {"role": "user", "content": "haan"}]
        self.assertTrue(agent._rule_extract(yes_no, app.CITIES)["backup_needed"])  # a real yes/no question

    def test_off_grid_with_net_metering_gets_a_note(self):
        reply, res = chat(["Quetta, off grid, 1 phase, 300 units, 6 hours backup, LFP, net metering bhi chahiye"])[0]
        self.assertIn("off-grid system mein grid connection nahi hota", reply)
        self.assertIsNotNone(res)
        self.assertEqual(agent._format_result({"status": "ok"}),
                         "The sizing engine returned an incomplete result. No quotation has been issued. Please try again.")

    def test_negative_numbers_are_asked_again(self):
        reply, res = chat(["Quetta shop, 3 phase, on-grid, -500 units, net metering, sanctioned load 10 kW"])[0]
        self.assertIsNone(res)
        self.assertIn(agent._PROMPTS_EN["usage"], reply)
        self.assertIsNone(agent._clause_backup_hours("-4 hours"))
        self.assertEqual(agent._clause_backup_hours("4-5 hours"), 5.0)  # a range is not a minus sign
        r = agent._rule_extract([{"role": "user", "content": "300-500 units"}], __import__("app").CITIES)
        self.assertEqual(r["bill_kwh_month"], 500.0)

    def test_roman_urdu_blocker_summary(self):
        reply, res = chat(["Islamabad mein ghar hai, 1 phase, hybrid, 1500 units, net metering chahiye, "
                           "sanctioned load 10 kW, 4 ghante backup, LFP"])[0]
        self.assertIsNotNone(res)
        self.assertIn(res["status"], ("needs_input", "hard_fail"))
        self.assertTrue(reply.startswith("Design rok diya gaya") or reply.startswith("Engineering checks ne"))
        self.assertIn("Engineering tafseel", reply)
        self.assertNotIn("Primary blocker", reply)
        self.assertNotIn("Recommended action", reply)

    def test_tubular_uses_tubular_prices(self):
        _, res = chat(["Quetta, 1 phase, off-grid, 300 units, 4 hours backup, tubular"])[-1]
        self.assertEqual(res["status"], "ok")
        unit = res["design"]["financials"]["capex_breakdown"]["battery"]
        self.assertLessEqual(unit.get("unit_high", unit.get("high", 0)) / max(unit.get("qty", 1), 1), 62000 * 1.01)

    def test_works_without_llm_key(self):
        msgs = [{"role": "user", "content": "Quetta, 1 phase, off-grid, 600 units, LFP"}]
        with mock.patch.object(agent, "_get_api_key", return_value=None):
            reply, res = agent.handle_chat_turn(msgs[0]["content"], msgs)
            self.assertIsNone(res)
            self.assertIn(agent._H_BK_OFF_GRID["en"], reply)  # asks the (off-grid) backup hours, never guesses
            msgs += [{"role": "assistant", "content": reply}, {"role": "user", "content": "4 hours"}]
            reply, res = agent.handle_chat_turn("4 hours", msgs)
        self.assertIsNotNone(res, reply)
        self.assertEqual(res["status"], "ok")

    def test_single_storey_is_not_single_phase(self):
        reply, res = chat(["Lahore, single storey house, hybrid, 600 units, zero export, 4 hours, LFP"])[0]
        self.assertIsNone(res)
        self.assertIn(agent._PROMPTS_EN["connection_phase"], reply)
        msgs = [{"role": "user", "content": "single storey house"}]
        self.assertIsNone(agent._rule_extract(msgs, {"Lahore": {}})["connection_phase"])
        msgs = [{"role": "assistant", "content": agent._PROMPTS_EN["connection_phase"]},
                {"role": "user", "content": "single"}]
        self.assertEqual(agent._rule_extract(msgs, {"Lahore": {}})["connection_phase"], "single_phase")

    def test_bare_hours_in_usage_phrase_is_not_backup(self):
        reply, res = chat(["Lahore, 3 phase, hybrid, 600 units, zero export, LFP, AC chalta hai 8 hours"])[0]
        self.assertIsNone(res)
        self.assertTrue(agent._PROMPTS_EN["h_bk"] in reply or agent._PROMPTS_RU["h_bk"] in reply, reply)
        msgs = [{"role": "assistant", "content": agent._PROMPTS_EN["h_bk"]}, {"role": "user", "content": "4 hours"}]
        self.assertEqual(agent._rule_extract(msgs, {"Lahore": {}})["h_bk"], 4.0)


    def test_appliance_hours_are_not_backup_hours(self):
        f = lambda t: agent._extract_backup_hours([{"role": "user", "content": t}])
        self.assertIsNone(f("Backup chahiye. Fridge 24 hours chalta hai"))
        self.assertIsNone(f("Fridge runs 24 hours, need backup for fans"))
        self.assertEqual(f("4 hours backup"), 4.0)
        self.assertEqual(f("backup for 6 hours"), 6.0)
        self.assertEqual(f("4 ghante ka backup chahiye"), 4.0)

    def test_daily_units_are_not_read_as_monthly(self):
        g = lambda t: agent._rule_extract([{"role": "user", "content": t}], {"Lahore": {}})
        self.assertEqual(g("20 units daily")["bill_kwh_month"], 600.0)
        self.assertEqual(g("roz 20 units")["bill_kwh_month"], 600.0)
        self.assertEqual(g("600 units")["bill_kwh_month"], 600.0)
        self.assertEqual(g("600 units, din mein 4 ghante AC")["bill_kwh_month"], 600.0)  # plain "din" is not a daily marker
        self.assertEqual(g("7200 units yearly")["bill_kwh_year"], 7200.0)


    def test_phase_answer_is_remembered_on_later_turns(self):
        out = chat(["Lahore, hybrid, 600 units, zero export, 4 hours backup, LFP", "single", "ab 900 units kar dein"])
        self.assertIn(agent._PROMPTS_EN["connection_phase"], out[0][0])
        self.assertEqual(out[1][1]["design"]["inverter"]["phase"], "single_phase")
        self.assertNotIn(agent._PROMPTS_EN["connection_phase"], out[2][0], "phase was asked again")

    def test_only_a_standalone_duration_counts_as_backup(self):
        asked = [{"role": "assistant", "content": "1. " + agent._PROMPTS_EN["connection_phase"] + "\n2. " + agent._PROMPTS_EN["h_bk"]}]
        g = lambda t: agent._rule_extract(asked + [{"role": "user", "content": t}], {"Lahore": {}})["h_bk"]
        self.assertIsNone(g("hybrid, 3 phase, 600 units, AC chalta hai 8 hours, LFP"))
        self.assertIsNone(g("1 phase, fan chalta hai 8 hours"))
        self.assertIsNone(g("evening 6 hours, 3 phase"))
        self.assertEqual(g("hybrid, 3 phase, 4 ghante, LFP"), 4.0)
        self.assertEqual(g("4 hours"), 4.0)

    @mock.patch.object(app, "INVERTER_CATALOG", LEGACY_INVERTER_CATALOG)  # no unit takes these arrays (C4.3)
    def test_array_hint_does_not_ask_three_phase_customers_for_three_phase(self):
        _, res = chat(["Multan mein ghar, off-grid, teen phase, 900 units, 6 ghante backup chahiye, tubular"])[-1]
        self.assertEqual(res["status"], "hard_fail")
        text = agent._format_result(res, True)
        self.assertIn("backup ke ghante kam karein", text)
        self.assertNotIn("three-phase connection chunein", text)
        res1 = chat(["Quetta, 1 phase, off-grid, 900 units, 3 hours backup, LFP"])[-1][1]
        self.assertIn("three-phase connection", agent._format_result(res1, False))

    def test_design_basis_shows_yearly_bill_per_month_as_given(self):
        reply, res = chat(["Quetta, 1 phase, off-grid, 7200 units yearly, 3 hours backup, LFP"])[-1]
        self.assertAlmostEqual(res["design"]["load"]["E_day"], 7200.0 / 365.0, places=3)  # the bill the engine used
        self.assertIn("about 600 units/month", reply)  # the customer's own figure, 7200 / 12


    def test_units_daily_marker_must_sit_next_to_the_number(self):
        g = lambda x: agent._rule_extract([{"role": "user", "content": x}], {"Lahore": {}})["bill_kwh_month"]
        for text in ("600 units, roz 8 ghante load shedding hoti hai", "600 units ka bill. Roz load shedding",
                     "600 units per month, aur har din 8 ghante bijli jati hai", "bijli roz jati, 600 units",
                     "600 units, zyada daytime use", "600 units, mera day time load zyada hai"):
            self.assertEqual(g(text), 600.0, text)
        for text in ("20 units daily", "roz 20 units", "20 units a day", "20 units per day", "rozana 20 units"):
            self.assertEqual(g(text), 600.0, text)

    def test_natural_hour_answers_and_adjacent_backup_forms(self):
        q = agent._PROMPTS_EN["h_bk"]

        def answer(text):
            m = [{"role": "assistant", "content": q}, {"role": "user", "content": text}]
            return agent._extract_backup_hours(m) or agent._rule_extract(m, {"Lahore": {}})["h_bk"]

        for text in ("4", "4 hours", "mujhe 4 ghante chahiye", "I need 4 hours", "about 4 hours", "ji 4 ghante", "4 ghanty"):
            self.assertEqual(answer(text), 4.0, text)
        self.assertEqual(answer("4-5 hours"), 5.0)  # a range: size for the larger value
        for text in ("8 hours AC chalta hai", "6 hours evening mein AC chalta hai"):
            self.assertIsNone(answer(text), text)
        first = lambda x: agent._extract_backup_hours([{"role": "user", "content": x}])
        for text in ("Quetta, off-grid, 1 phase, 600 units, 4 hours battery backup, LFP", "4 ghante ki backup chahiye",
                     "backup should be 4 hours", "4 ghanty backup", "4 hours backup"):
            self.assertEqual(first(text), 4.0, text)

    def test_phase_answers_with_punctuation_and_in_a_comma_list(self):
        def phase(text, batched=False):
            q = ("1. " + agent._PROMPTS_EN["connection_phase"] + "\n2. " + agent._PROMPTS_EN["h_bk"]) if batched \
                else agent._PROMPTS_EN["connection_phase"]
            m = [{"role": "assistant", "content": q}, {"role": "user", "content": text}]
            return agent._rule_extract(m, {"Lahore": {}})["connection_phase"]

        self.assertEqual(phase("Single."), "single_phase")
        self.assertEqual(phase("Three!"), "three_phase")
        self.assertEqual(phase("3."), "three_phase")
        self.assertEqual(phase("hybrid, single, 600 units, zero export, 4 hours, LFP", True), "single_phase")
        self.assertEqual(phase("single, 4 ghante", True), "single_phase")


    def test_ambiguous_daily_marker_asks_instead_of_guessing_units(self):
        g = lambda x: agent._rule_extract([{"role": "user", "content": x}], {"Lahore": {}})["bill_kwh_month"]
        self.assertIsNone(g("600 units roz load shedding hoti hai"))   # would be 18000 a month: ask instead
        self.assertIsNone(g("600 units roz 8 ghante bijli jati hai"))
        for text in ("roz ke 20 units", "roz ka 20 unit kharch hota hai", "daily usage 20 units", "Daily usage is 20 kWh",
                     "per day consumption 20 kwh", "20 units every day", "20 units din ka", "har roz 20 units", "20 units/day"):
            self.assertEqual(g(text), 600.0, text)

    def test_backup_hours_answer_must_be_only_the_duration_plus_filler(self):
        q = agent._PROMPTS_EN["h_bk"]

        def answer(text):
            m = [{"role": "assistant", "content": q}, {"role": "user", "content": text}]
            return agent._extract_backup_hours(m) or agent._rule_extract(m, {"Lahore": {}})["h_bk"]

        for text in ("4 ghanton ka backup chahiye", "4 ghanton", "four hours", "char ghante", "4+ hours", "4h",
                     "at least 4 hours", "kam se kam 4 ghante", "raat ko 4 ghante", "4"):
            self.assertEqual(answer(text), 4.0, text)
        self.assertEqual(answer("4.5 hrs"), 4.5)
        self.assertEqual(answer("load shedding 6 ghante hoti hai"), 6.0)
        for text in ("lights 6 hours", "10 bulb 5 ghante", "shaam ko 4 ghante", "4 hours in the evening",
                     "4 hours for fans and lights", "48 hours", "4 ya 5 hours"):
            self.assertIsNone(answer(text), text)

    def test_negated_phase_and_more_phase_answer_forms(self):
        ask = agent._PROMPTS_EN["connection_phase"]
        ph = lambda x: agent._rule_extract([{"role": "assistant", "content": ask}, {"role": "user", "content": x}],
                                           {"Lahore": {}})["connection_phase"]
        self.assertEqual(ph("teen phase nahi hai, single hai"), "single_phase")
        self.assertEqual(ph("three phase nahi, single"), "single_phase")
        self.assertIsNone(agent._rule_extract([{"role": "user", "content": "Lahore, 3 phase nahi hai"}], {"Lahore": {}})["connection_phase"])
        for text in ("single hai", "ji single", "Single wala", "Single ?", "1. Lahore\n2. hybrid\n3. single\n4. 600 units"):
            self.assertEqual(ph(text), "single_phase", text)

    def test_polite_yes_no_answers(self):
        ask = agent._PROMPTS_EN["backup_needed"]
        yn = lambda x: agent._rule_extract([{"role": "assistant", "content": ask}, {"role": "user", "content": x}],
                                           {"Lahore": {}})["backup_needed"]
        for text in ("haan ji", "ji bilkul", "yes please", "han chahiye"):
            self.assertIs(yn(text), True, text)
        for text in ("nahi ji", "no thanks", "nahi chahiye"):
            self.assertIs(yn(text), False, text)

    def test_offgrid_backup_question_says_no_sun_and_answer_is_used(self):
        for turns, marker in ((["Quetta, off-grid, 1 phase, 600 units, LFP"], "no sun"),
                              (["Quetta mein ghar hai, off-grid, 1 phase, 600 units, LFP"], "dhoop na hone par")):
            out = chat(turns + ["8"])
            asked, _ = out[0]
            self.assertIn(marker, asked)
            self.assertNotIn("load-shedding", asked.lower())
            reply, res = out[-1]
            self.assertIsNotNone(res)
            self.assertEqual(res["status"], "ok")
            self.assertIn("8 h", reply)
        # Hybrid keeps the plain load-shedding backup wording.
        asked, _ = chat(["Lahore, hybrid, 3 phase, 600 units, zero export, LFP"])[0]
        self.assertIn(agent._PROMPTS_EN["h_bk"], asked)

    def test_intake_examples_work_when_pasted_as_is(self):
        for text in ("Quetta, 3 phase, 600 units, hybrid, zero export, 4 hours backup, LFP",
                     "Quetta, 3 phase, 600 units, hybrid, zero export, 4 ghante backup, LFP",
                     "Quetta, 1 phase, 600 units, off-grid, 4 hours backup, LFP",
                     "Quetta, 1 phase, 600 units, off-grid, 4 ghante backup, LFP"):
            reply, res = chat([text])[0]
            self.assertIsNotNone(res, reply)
            self.assertEqual(res["status"], "ok", reply)

    def test_one_phase_on_grid_is_designed_with_the_one_phase_on_grid_unit(self):
        reply, res = chat(["Islamabad, 1 phase, on-grid, 500 units, zero export"])[0]
        self.assertIsNotNone(res, reply)
        self.assertEqual(res["design"]["inverter"]["phase"], "single_phase")
        self.assertEqual(res["design"]["inverter"]["topology"], "on_grid")

    def test_missing_phase_and_system_combination_lists_what_is_available(self):
        import app
        three_phase_only = [i for i in app.INVERTER_CATALOG if i["phase"] == "three_phase"]
        with mock.patch.object(app, "INVERTER_CATALOG", three_phase_only):
            reply, res = chat(["Islamabad, 1 phase, on-grid, 500 units, zero export"])[0]
        self.assertIsNone(res)
        self.assertIn("3-phase on-grid", reply)
        self.assertIn("3-phase hybrid / off-grid", reply)
        self.assertNotIn("1-phase", reply.split("Available:")[1])

    def test_zero_export_and_sell_to_grid_in_one_message_is_asked(self):
        out = chat(["Lahore, 3 phase, 600 units, hybrid, zero export and sell extra to grid, 4 hours backup, LFP",
                     "net billing, sanctioned load 10 kW"])
        first, res = out[0]
        self.assertIsNone(res)
        self.assertIn("only one can apply", first)
        self.assertIn(agent._PROMPTS_EN["export_wanted"], first)
        _, res2 = out[1]
        self.assertIsNotNone(res2)
        # "sell to grid" alone means export
        reply, res3 = chat(["Lahore, 3 phase, 600 units, hybrid, sell extra to grid, sanctioned load 10 kW, 4 hours backup, LFP"])[0]
        self.assertNotIn(agent._PROMPTS_EN["export_wanted"], reply)
        self.assertIsNotNone(res3)

    def test_export_intent_phrases(self):
        import app
        cases = {
            "Mujhe zero export chahiye": (False, False),
            "zero export chahiye": (False, False),
            "zero-export chahiye": (False, False),
            "I don't want to sell to the grid": (False, False),
            "grid ko sell nahi karna": (False, False),
            "export nahi chahiye": (False, False),
            "extra bijli grid ko sell karna chahta hoon": (True, False),
            "sell extra to grid": (True, False),
            "net billing chahiye": (True, False),
            "export chahiye": (True, False),
            "zero export and sell extra to grid": (True, True),
            "no net metering please": (False, False),
            "we do not want net billing": (False, False),
            "not interested in net metering": (False, False),
            "I never want to export": (False, False),
            "don't want export": (False, False),
            "I want net metering": (True, False),
            "zero export nahi chahiye": (True, False),
            "zero export nahi, net metering chahiye": (True, False),
            "bijli bechni hai": (True, False),
            "wapda ko sell karna hai": (True, False),
            "bijli nahi bechni": (False, False),
            "do not want to ever sell to the grid": (False, False),
            "noexport": (False, False),
        }
        for text, (wanted, conflict) in cases.items():
            r = agent._rule_extract([{"role": "user", "content": text}], app.CITIES)
            self.assertEqual((r["export_wanted"], r["export_conflict"]), (wanted, conflict), text)
        # A later answer settles an earlier conflict.
        r = agent._rule_extract([{"role": "user", "content": "zero export and sell extra to grid"},
                                 {"role": "user", "content": "zero export"}], app.CITIES)
        self.assertEqual((r["export_wanted"], r["export_conflict"]), (False, False))

    @mock.patch.object(app, "INVERTER_CATALOG", LEGACY_INVERTER_CATALOG)  # largest 1-phase PV input 7.80 kWp
    def test_too_much_backup_for_one_phase_offers_the_most_that_fits(self):
        for turns, marker, answer in ((["Quetta, off-grid, 1 phase, 602 units, LFP", "12"], "at most 11 hours", "11 hours"),
                                      (["Quetta mein ghar, off-grid, 1 phase, 602 units, LFP", "12 ghante"],
                                       "zyada se zyada 11 ghante", "11 ghante")):
            out = chat(turns + [answer])
            reply, res = out[1]
            self.assertEqual(res["status"], "hard_fail")
            self.assertIn(marker, reply)
            _, res2 = out[2]
            self.assertEqual(res2["status"], "ok")
            self.assertEqual(res2["design_basis"]["h_bk"], 11.0)

    def test_off_grid_accepts_dedicated_off_grid_inverters(self):
        import app
        only_offgrid = [dict(app.INVERTER_CATALOG[3], topology="off_grid")]
        with mock.patch.object(app, "INVERTER_CATALOG", only_offgrid):
            _, res = chat(["Quetta, off-grid, 1 phase, 600 units, 4 hours backup, LFP"])[0]
            self.assertIsNotNone(res)
            reply, res_h = chat(["Quetta, hybrid, 1 phase, 600 units, zero export, 4 hours backup, LFP"])[0]
            self.assertIsNone(res_h)
            self.assertIn("1-phase off-grid", reply)


if __name__ == "__main__":
    unittest.main(verbosity=2)
