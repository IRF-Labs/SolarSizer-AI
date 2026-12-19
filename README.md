# SolarSizer-AI

Solar system sizing assistant: a deterministic sizing engine plus a Groq-hosted tool-calling agent, served through a Streamlit app.

**Live app:** https://solarsizer-ai.streamlit.app

## What it does

Describe a home or shop in plain English or Roman Urdu (city, monthly units or appliances, 1-phase or 3-phase, backup hours), and SolarSizer-AI designs a complete solar system for Pakistan:

- panels, inverter, battery, string layout, cables and protection, sized for the city's sun and temperature (8 cities)
- on-grid, hybrid and off-grid; LFP and tall tubular batteries; net billing or zero export
- cost range, first-year saving and payback under 2026 net-billing tariffs
- a one-page PDF quote, plus a hybrid inverter settings card (program numbers) for the installer
- Customer mode (budget price range) and Seller mode (shop name and own prices)

## How it works

```
User (chat or form)
   -> AI agent: understands the request, asks for anything missing
   -> Sizing engine (pure Python): computes every number
   -> 53 engineering checks: a failed hard check stops the quote and says what to change,
                             a soft check adds a warning
   -> AI agent: explains the result; quote PDF + settings card
```

The AI never calculates or changes a number. Every figure in the chat and the PDF comes from the tested engine functions.

## Demo cases (sidebar presets)

| Case | Design | Year-1 saving | Payback |
|---|---|---|---|
| Quetta home, 5 kW hybrid | 5.8 kWp, 2 x LFP, zero export; winter string-voltage auto-fix and settings card | PKR 339,758 | 3.5 - 3.7 years |
| Lahore home, 10 kW 3-phase hybrid | 9.28 kWp, 2 x LFP, net billing | PKR 470,248 | 3.2 - 3.4 years |
| Quetta shop, 5 kW 3-phase on-grid | 6.96 kWp, no battery, net billing | PKR 547,807 | 1.7 years |
| Islamabad, 1-phase export | Stopped before a quote: a 1-phase connection may export up to 5 kW only | - | - |

Payback range: lower figure with a 5 % yearly tariff rise, higher figure with flat tariffs. Prices are indicative.

## Layout

| File | Purpose |
|---|---|
| `solarsizer_engine.py` | Core deterministic sizing engine |
| `test_solarsizer.py` | Engine unit tests (`python -m unittest test_solarsizer`) |
| `test_agent.py` | Offline chat-intake tests, no API key needed (`python -m unittest test_agent`) |
| `test_engine_properties.py` | Property, boundary and seeded-sweep tests on the real catalogs, grouped by engine stage |
| `test_engine_edge_cases.py` | Engine edge cases worked out by hand (load, PV, strings, inverter, battery, protection, settings, finance) |
| `test_engine_sweep.py` | Seeded design sweep re-checked against limits recomputed from the raw inputs, plus metamorphic checks |
| `test_chat_intake_cases.py` | Chat wording and online-extractor validation cases (stubbed, offline) |
| `test_quote_consistency.py` | The PDF and chat text state what the engine designed (one page, figures, notes) |
| `test_app.py` | Headless app check: 5 presets, one-page PDFs, chat flow (`python test_app.py`) |
| `quote_pdf.py` | One-page A4 PDF quotation |
| `equipment_catalog.py` | Verified Pakistan panels and inverters |
| `agent.py` | Groq-hosted tool-calling intake agent (English / Roman Urdu) |
| `app.py` | Streamlit front end |
| `data/` | JSON/CSV reference tables |
| `docs/PRD.md` | [Product Requirements Document](docs/PRD.md) |
| `docs/SPEC.md` | [Formulas, checks, inverter settings](docs/SPEC.md) (draft, frozen as v1.0 at kickoff) |
| `docs/FUNCTIONS.md` | [Function specs, JSON check record, test cases](docs/FUNCTIONS.md) |
| `docs/QUOTE_FORMAT.md` | [One-page quote and settings card layout](docs/QUOTE_FORMAT.md) |

## Run locally

```
pip install -r requirements.txt
streamlit run app.py
python -m unittest test_solarsizer test_engine_properties test_engine_edge_cases test_engine_sweep test_agent test_chat_intake_cases test_quote_consistency
python test_app.py
```

## API key (important)

Never commit the Groq API key. Locally put it in `.streamlit/secrets.toml` (git-ignored) as `GROQ_API_KEY = "..."`; on Streamlit Community Cloud add it under App settings -> Secrets.
