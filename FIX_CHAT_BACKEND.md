# Fix SolarSizer-AI Chat Backend

## 1. Install project dependencies
```bash
python -m pip install -r requirements.txt
```

## 2. Configure Groq API key locally
Create `.streamlit/secrets.toml` in the project root (create the `.streamlit` folder if needed):
```toml
GROQ_API_KEY = "gsk_your_real_groq_api_key"
```
Get the key from https://console.groq.com/keys. Do not commit this file or share the key.

## 3. Configure Streamlit Community Cloud
Open your deployed app -> Manage app / Settings -> Secrets and add:
```toml
GROQ_API_KEY = "gsk_your_real_groq_api_key"
```
Save and reboot/redeploy the app.

## 4. Run locally
```bash
streamlit run app.py
```
Submit a short test first. Then try the longer solar intake.

## 5. Error diagnostics
If the chat cannot complete a turn, the on-screen message shows only the exception type. The details (exception type and message, with any `gsk_...` token masked) go to the app log under `solarsizer.agent` (Streamlit Cloud: Manage app -> Logs). If the AI key is missing or invalid, the chat keeps working on its built-in rule parser and logs `LLM extraction failed`.

## 6. Appliance data required by the current engine
The agent deliberately does not guess appliance wattage or backup duration. For the 3 ACs, provide each AC's actual rated input watts from its nameplate, quantity, daily hours, and whether it must run during load shedding. Also provide backup hours, battery preference (LFP or tubular), and any bill kWh if available. The phrase "1.5 ton" alone is not an exact input wattage in this app's current schema.
