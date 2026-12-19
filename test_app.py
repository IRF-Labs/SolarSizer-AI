"""Headless checks of the app (no browser needed): all 5 demo presets, one-page PDFs, the chat flow
without an AI key, and the sidebar-vs-chat warning.
Run:  python test_app.py   (needs: pip install -r requirements.txt)
"""
import os
import re
from streamlit.testing.v1 import AppTest

os.environ.pop("GROQ_API_KEY", None)  # offline: the chat must work on its rule parser alone
import agent  # noqa: E402  (also ignore any key in Streamlit Secrets so this test never calls the network)
agent._get_api_key = lambda: None

APP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app.py")
EXPECT = {
    "Quetta Winter Overvoltage Auto-Fix (Demo Moment)": "ok",
    "Quetta Home — 5 kW Voltronic / Veyron (Prog Map Demo)": "ok",
    "Lahore Home — 10 kW 3-Phase Hybrid with LFP": "ok",
    "Quetta Shop — 5 kW 3-Phase On-Grid": "ok",
    "Islamabad 1-Phase Export Blocker (NEPRA Cap)": "needs_input",
}


def run(name):
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.sidebar.selectbox[0].select(name).run()
    [b for b in at.sidebar.button if "Run Selected" in b.label][0].click().run()
    return at


def pdf_pages(data):
    return len(re.findall(rb"/Type\s*/Page\b(?!s)", data))


def chat(at, text):
    at.chat_input[0].set_value(text).run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def main():
    from quote_pdf import build_quote_pdf, design_basis_text

    for name, status in EXPECT.items():
        at = run(name)
        assert not at.exception, f"{name}: exception {[e.value for e in at.exception]}"
        res = at.session_state.latest_result
        assert res["status"] == status, f"{name}: status {res['status']} != {status}"
        downloads = at.get("download_button")
        if status == "ok":
            assert len(downloads) == 3, f"{name}: PDF button missing (chat card, panel card, full quote)"
            assert pdf_pages(build_quote_pdf(res)) == 1, f"{name}: PDF is not exactly one page"
            assert design_basis_text(res).startswith("Designed for: "), f"{name}: design basis missing"
        else:
            assert len(downloads) == 0, f"{name}: quote must be hidden"
        print("OK ", name, "->", res["status"])

    # Quetta demo: before -> after banner
    at = run("Quetta Winter Overvoltage Auto-Fix (Demo Moment)")
    assert any("9 → 10 panels" in i.value for i in at.info), "before/after banner missing"
    # Shop: no battery row
    at = run("Quetta Shop — 5 kW 3-Phase On-Grid")
    assert all("Battery" not in str(t.value) for t in at.table[:1]), "battery row must not appear"

    # Seller PDF: long names, markdown/XML characters and an Urdu-only name stay on one page.
    res = AppTest.from_file(APP, default_timeout=60).run()
    from app import run_preset
    r = run_preset("Lahore Home — 10 kW 3-Phase Hybrid with LFP")
    for shop in ("A" * 60 + " & <b>Solar</b> \"Co\"", "نور سولر"):
        cfg = {"enabled": True, "shop_name": shop, "shop_contact": "0300 " + "x" * 75,
               "prices": {"panel_unit": 45000, "inverter": 400000, "battery_unit": 350000,
                          "structure_per_kwp": 14000, "bos_lump": 80000, "labour": 55000, "net_meter": 160000}}
        assert pdf_pages(build_quote_pdf(r, seller_config=cfg)) == 1, f"seller PDF not one page for {shop[:12]!r}"
    print("OK  seller PDFs (long / special / Urdu-only shop names) are one page")

    # Must-preserve features through the real UI: Seller Mode, equipment swaps, BOS tiers.
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.sidebar.radio[0].set_value(at.sidebar.radio[0].options[1]).run()
    at.sidebar.text_input[0].set_value("Noor Solar").run()
    at.sidebar.selectbox[0].select("Lahore Home — 10 kW 3-Phase Hybrid with LFP").run()
    [b for b in at.sidebar.button if "Run Selected" in b.label][0].click().run()
    assert at.session_state.latest_result["status"] == "ok" and len(at.get("download_button")) == 3, "Seller Mode run failed"
    assert any("Noor Solar" in s.value for s in at.subheader), "Seller shop name missing from the quote heading"
    at = run("Quetta Winter Overvoltage Auto-Fix (Demo Moment)")
    at.sidebar.selectbox[1].select("Canadian Solar TOPBiHiKu7-Ntype 720W").run()
    at.sidebar.selectbox[2].select("Inverex Nitrox Hybrid 5 kW SP-5G (1-Phase, 11A/16.5A MPPT)").run()
    [b for b in at.sidebar.button if "Run Selected" in b.label][0].click().run()
    res = at.session_state.latest_result
    assert res["status"] == "hard_fail" and any(c["id"] == "C3.4" and not c["passed"] for c in res["checks"]), "equipment swap must trip C3.4"
    assert len(at.get("download_button")) == 0, "no quote may be offered for a blocked design"
    at = run("Quetta Winter Overvoltage Auto-Fix (Demo Moment)")
    at.sidebar.selectbox[3].select(at.sidebar.selectbox[3].options[-1]).run()
    [b for b in at.sidebar.button if "Run Selected" in b.label][0].click().run()
    assert at.session_state.latest_result["design"]["battery"]["chemistry"] == "LEAD_ACID", "battery swap not applied"
    totals = {}
    for tier in ("Economy", "Premium"):
        at = AppTest.from_file(APP, default_timeout=60).run()
        at.sidebar.selectbox[0].select("Lahore Home — 10 kW 3-Phase Hybrid with LFP").run()
        at.sidebar.select_slider[0].set_value(next(o for o in at.sidebar.select_slider[0].options if tier in o)).run()
        [b for b in at.sidebar.button if "Run Selected" in b.label][0].click().run()
        totals[tier] = " ".join(m.value for m in at.markdown if "Budgetary CAPEX" in m.value)
        assert f"BOS Tier: {tier}" in totals[tier], f"BOS tier {tier} not applied"
    assert totals["Economy"] != totals["Premium"], "BOS tiers must change the price range"
    print("OK  Seller Mode, equipment swaps, BOS tiers")

    # Roman Urdu off-grid chat, no AI key: asks once, then designs; the PDF button appears.
    at = AppTest.from_file(APP, default_timeout=60).run()
    chat(at, "Quetta mein ghar hai, off-grid chahiye")
    chat(at, "1 phase, 600 units")
    chat(at, "3 ghante, LFP")
    res = at.session_state.latest_result
    assert res and res["status"] == "ok", f"chat did not produce a design: {res and res['status']}"
    assert res["design"]["battery"]["N_units"] == 4, "off-grid bill-only backup must be the whole load (4 x 5.12 kWh)"
    assert len(at.get("download_button")) == 3, "chat design: PDF button missing (chat card, panel card, full quote)"
    assert "Design ki bunyad" in at.session_state.messages[-1]["content"], "chat reply lacks the design basis"
    # sidebar change after a chat design must NOT offer to replace it with a preset
    at.sidebar.selectbox[3].select(at.sidebar.selectbox[3].options[-1]).run()
    assert not any("Press Run" in w.value for w in at.warning), "chat design must not show the 'Press Run' warning"
    assert any("came from the chat" in i.value for i in at.info), "chat-design notice missing"
    # ambiguous wording must be asked, never guessed
    at = AppTest.from_file(APP, default_timeout=60).run()
    chat(at, "Lahore, single storey house, hybrid, 600 units, zero export, 4 hours, LFP")
    assert at.session_state.latest_result is None, "'single storey' must not set the phase"
    print("OK  chat flows (Roman Urdu off-grid, no-guess wording, sidebar notice)")
    print("ALL APP CHECKS PASSED")


if __name__ == "__main__":
    main()
