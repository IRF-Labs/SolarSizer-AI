# SolarSizer-AI

Solar system sizing assistant: a deterministic sizing engine plus a Groq-hosted tool-calling agent, served through a Streamlit app.

## Layout

| File | Purpose |
|---|---|
| `solarsizer_engine.py` | Core deterministic sizing engine |
| `test_solarsizer.py` | Engine unit tests (`python -m unittest test_solarsizer`) |
| `test_agent.py` | Offline chat-intake tests, no API key needed (`python -m unittest test_agent`) |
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
python -m unittest test_solarsizer test_agent
python test_app.py
```

## API key (important)

Never commit the Groq API key. Locally put it in `.streamlit/secrets.toml` (git-ignored) as `GROQ_API_KEY = "..."`; on Streamlit Community Cloud add it under App settings -> Secrets.
