"""Headless checks of the 4-page SolarSizer AI app (no browser needed):
all 5 demo presets, one-page PDFs, Seller Mode, equipment swaps, BOS tiers,
and bilingual chat flows without an AI key.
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
    "Quetta Winter Overvoltage Auto-Fix (Demo Moment)": ("ok", 0, False),
    "Lahore Home \u2014 10 kW 3-Phase Hybrid with LFP": ("ok", 1, False),
    "Quetta Shop \u2014 5 kW 3-Phase On-Grid": ("ok", 2, False),
    "Islamabad 1-Phase Export Blocker (NEPRA Cap)": ("needs_input", 3, False),
    "Quetta Home \u2014 5 kW Voltronic / Veyron (Prog Map Demo)": ("ok", 4, True),
}


def run_demo(name: str) -> AppTest:
    """Open Home, optionally switch to Installer view, open the Ready Demos dialog, and run the demo."""
    _, dlg_idx, installer_only = EXPECT[name]
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception, [e.value for e in at.exception]
    if installer_only:
        at.session_state["view_role"] = "Installer"
        at.run()
    open_btn = [b for b in at.button if b.label == "See a Demo"][0]
    open_btn.click().run()
    assert not at.exception, [e.value for e in at.exception]
    run_btn = [b for b in at.button if b.key == f"dlg_run_demo_{dlg_idx}"][0]
    run_btn.click().run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def open_assistant() -> AppTest:
    """Open Home and click 'Ask the AI assistant' to enter the AI Assistant page."""
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception, [e.value for e in at.exception]
    btn = [b for b in at.button if b.label == "Ask the AI Assistant"][0]
    btn.click().run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def pdf_pages(data: bytes) -> int:
    return len(re.findall(rb"/Type\s*/Page\b(?!s)", data))


def chat(at: AppTest, text: str) -> AppTest:
    at.chat_input[0].set_value(text).run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def main() -> None:
    from quote_pdf import build_quote_pdf, design_basis_text
    from app import run_preset

    # 1. All 5 demo presets via Home -> Results
    for name, (status, _, _) in EXPECT.items():
        at = run_demo(name)
        res = at.session_state.latest_result
        assert res["status"] == status, f"{name}: status {res['status']} != {status}"
        downloads = at.get("download_button")
        if status == "ok":
            assert len(downloads) >= 2, f"{name}: PDF download buttons missing on Results"
            assert pdf_pages(build_quote_pdf(res)) == 1, f"{name}: PDF is not exactly one page"
            assert design_basis_text(res).startswith("Designed for: "), f"{name}: design basis missing"
        else:
            assert len(downloads) == 0, f"{name}: quote PDF must be hidden when blocked"
        print("OK ", name, "->", res["status"])

    # 2. Quetta demo: before -> after auto-fix card
    at = run_demo("Quetta Winter Overvoltage Auto-Fix (Demo Moment)")
    md_all = " ".join(m.value for m in at.markdown)
    assert "9 panels" in md_all and "10 panels" in md_all, "Quetta before/after auto-fix card missing"
    assert "500 V" in md_all and "2 strings of 5" in md_all, "Quetta plain auto-fix wording missing"

    # 3. Shop preset: no battery row in Quote table
    at = run_demo("Quetta Shop \u2014 5 kW 3-Phase On-Grid")
    assert all("Battery" not in str(t.value) for t in at.table[:1]), "battery row must not appear for on-grid shop"

    # 4. Seller PDF: long names, XML chars, and Urdu-only name stay on one page
    r = run_preset("Lahore Home \u2014 10 kW 3-Phase Hybrid with LFP")
    for shop in ("A" * 60 + ' & <b>Solar</b> "Co"', "\u0646\u0648\u0631 \u0633\u0648\u0644\u0631"):
        cfg = {
            "enabled": True,
            "shop_name": shop,
            "shop_contact": "0300 " + "x" * 75,
            "prices": {
                "panel_unit": 45000,
                "inverter": 400000,
                "battery_unit": 350000,
                "structure_per_kwp": 14000,
                "bos_lump": 80000,
                "labour": 55000,
                "net_meter": 160000,
            },
        }
        assert pdf_pages(build_quote_pdf(r, seller_config=cfg)) == 1, f"seller PDF not one page for {shop[:12]!r}"
    print("OK  seller PDFs (long / special / Urdu-only shop names) are one page")

    # 5. Seller Mode through the real UI (Installer view -> shop name -> Quote heading + PDF)
    at = run_demo("Lahore Home \u2014 10 kW 3-Phase Hybrid with LFP")
    at.session_state["view_role"] = "Installer"
    at.run()
    [b for b in at.button if b.key == "shop_btn_top"][0].click().run()
    shop_inp = [t for t in at.text_input if "Shop / Company Name" in t.label][0]
    shop_inp.set_value("Noor Solar").run()
    [b for b in at.button if b.key == "shop_dlg_save"][0].click().run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state.latest_result["status"] == "ok" and len(at.get("download_button")) >= 2
    assert any("Noor Solar" in s.value for s in at.subheader), "Seller shop name missing from the quote heading"

    # 6. Equipment swap: Canadian Solar 720W + Inverex Nitrox 5kW must trip C3.4 hard fail & hide PDF
    at = run_demo("Quetta Winter Overvoltage Auto-Fix (Demo Moment)")
    panel_sb = [s for s in at.selectbox if s.label == "Solar Panel"][0]
    inv_sb = [s for s in at.selectbox if s.label == "Inverter"][0]
    panel_sb.select("Canadian Solar TOPBiHiKu7-Ntype 720W").run()
    inv_sb.select("Inverex Nitrox Hybrid 5 kW SP-5G (1-Phase, 11A/16.5A MPPT)").run()
    [b for b in at.button if b.label == "Apply Equipment & Re-Run"][0].click().run()
    res = at.session_state.latest_result
    assert res["status"] == "hard_fail" and any(c["id"] == "C3.4" and not c["passed"] for c in res["checks"]), (
        "equipment swap must trip C3.4"
    )
    assert len(at.get("download_button")) == 0, "no quote may be offered for a blocked design"

    # 7. Battery swap to Tall Tubular
    at = run_demo("Quetta Winter Overvoltage Auto-Fix (Demo Moment)")
    bat_sb = [s for s in at.selectbox if s.label == "Battery Type"][0]
    bat_sb.select(bat_sb.options[-1]).run()
    [b for b in at.button if b.label == "Apply Equipment & Re-Run"][0].click().run()
    assert at.session_state.latest_result["design"]["battery"]["chemistry"] == "LEAD_ACID", "battery swap not applied"

    # 8. BOS Quality Tiers (Economy vs Premium) change the price range
    totals = {}
    for tier in ("Economy", "Premium"):
        at = run_demo("Lahore Home \u2014 10 kW 3-Phase Hybrid with LFP")
        sl = [s for s in at.button_group if "BOS Quality Tier" in s.label][0]
        sl.set_value(tier).run()
        totals[tier] = " ".join(m.value for m in at.markdown if "Budgetary CAPEX" in m.value)
        assert f"BOS Tier: {tier}" in totals[tier], f"BOS tier {tier} not applied"
    assert totals["Economy"] != totals["Premium"], "BOS tiers must change the price range"
    print("OK  Seller Mode, equipment swaps, BOS tiers")

    # 9. Roman Urdu off-grid chat without AI key: asks once, then designs; PDF button appears
    at = open_assistant()
    chat(at, "Quetta mein ghar hai, off-grid chahiye")
    chat(at, "1 phase, 600 units")
    chat(at, "3 ghante, LFP")
    res = at.session_state.latest_result
    assert res and res["status"] == "ok", f"chat did not produce a design: {res and res['status']}"
    assert res["design"]["battery"]["N_units"] == 4, "off-grid bill-only backup must be 4 x 5.12 kWh"
    assert len(at.get("download_button")) >= 1, "chat result card PDF button missing"
    assert "Design ki bunyad" in at.session_state.messages[-1]["content"], "chat reply lacks the design basis"

    # 10. Ambiguous wording ("single storey") must be asked, never guessed
    at = open_assistant()
    chat(at, "Lahore, single storey house, hybrid, 600 units, zero export, 4 hours, LFP")
    assert at.session_state.latest_result is None, "'single storey' must not set the phase"
    print("OK  chat flows (Roman Urdu off-grid, no-guess wording)")
    print("ALL APP CHECKS PASSED")


if __name__ == "__main__":
    main()
