# SolarSizer-AI

Solar system sizing assistant: a deterministic sizing engine plus a Groq (GPT-OSS) tool-calling agent, served through a Streamlit app.

## Layout

| File | Purpose |
|---|---|
| `solarsizer_engine.py` | Core deterministic sizing engine |
| `test_solarsizer.py` | Unit tests (`pytest`) |
| `agent.py` | Groq / GPT-OSS tool-calling agent |
| `app.py` | Streamlit front end |
| `data/` | JSON/CSV reference tables |
| `docs/PRD.md` | [Product Requirements Document](docs/PRD.md) |

## Run locally

```
pip install -r requirements.txt
streamlit run app.py
pytest
```

## API key (important)

Never commit the Groq API key. Locally put it in `.streamlit/secrets.toml` (git-ignored) as `GROQ_API_KEY = "..."`; on Streamlit Community Cloud add it under App settings -> Secrets.
