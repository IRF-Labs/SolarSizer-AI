# SolarSizer-AI

Solar system sizing assistant: a deterministic sizing engine plus a Groq-hosted tool-calling agent, served through a Streamlit app.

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
