"""Headless check of the 4 demo presets (no browser needed).
Run:  python test_app.py   (needs: pip install streamlit)
"""
import os
from streamlit.testing.v1 import AppTest

APP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app.py")
EXPECT = {
    "Quetta Winter Overvoltage Auto-Fix (Demo Moment)": "ok",
    "Lahore Home — 10 kW 3-Phase Hybrid with LFP": "ok",
    "Quetta Shop — 5 kW 3-Phase On-Grid": "ok",
    "Islamabad 1-Phase Export Blocker (NEPRA Cap)": "needs_input",
}


def run(name):
    at = AppTest.from_file(APP, default_timeout=60).run()
    at.sidebar.selectbox[0].select(name).run()
    [b for b in at.sidebar.button if "Run Selected" in b.label][0].click().run()
    return at


def main():
    for name, status in EXPECT.items():
        at = run(name)
        assert not at.exception, f"{name}: exception {[e.value for e in at.exception]}"
        res = at.session_state.latest_result
        assert res["status"] == status, f"{name}: status {res['status']} != {status}"
        downloads = at.get("download_button")
        if status == "ok":
            assert len(downloads) == 1, f"{name}: download button missing"
        else:
            assert len(downloads) == 0, f"{name}: quote must be hidden"
        print("OK ", name, "->", res["status"])
    # Quetta demo: before -> after banner
    at = run("Quetta Winter Overvoltage Auto-Fix (Demo Moment)")
    assert any("9 → 10 panels" in i.value for i in at.info), "before/after banner missing"
    # Shop: no battery row
    at = run("Quetta Shop — 5 kW 3-Phase On-Grid")
    assert all("Battery" not in str(t.value) for t in at.table[:1]), "battery row must not appear"
    print("ALL APP CHECKS PASSED")


if __name__ == "__main__":
    main()
