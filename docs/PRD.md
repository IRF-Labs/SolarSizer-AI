# Product Requirements Document (PRD) — SolarSizer AI

**Author:** Engr. Irfan Ullah (Team Lead & Core Engine)  
**Date:** December 17, 2026  
**Event:** PakAngels GenAI & Agentic AI Mid-Term Hackathon (Cohort 12)  
**Repository:** [IRF-Labs/SolarSizer-AI](https://github.com/IRF-Labs/SolarSizer-AI)

---

## 1. Problem Statement

Pakistani households and small businesses routinely spend **PKR 1–3 million** on rooftop solar installations based on informal installer quotes that cut corners on electrical engineering:

* **Equipment Overvoltage Failures:** Ignoring extreme regional winter lows (such as Quetta dropping to `-15 °C`) causes cold-morning open-circuit voltage ($V_{oc}$) spikes that exceed inverter maximum DC limits, permanently damaging MPPT input stages.
* **Premature Battery Degradation:** Installers frequently leave default lead-acid charging profiles active on Lithium Iron Phosphate (LFP) packs or enable equalization cycles on sealed batteries, drastically shortening battery lifespan.
* **Obsolete Economic Projections:** Quotes still pitch legacy net-metering buyback rates (~PKR 19–22/kWh) instead of **NEPRA's February 2026 Prosumer Regulations** (net billing at the national average EPP ~PKR 8.13/kWh and a strict `1.0×` sanctioned-load export cap).

---

## 2. Target Users

* **Primary Users:** Pakistani homeowners and small commercial operators evaluating a `3–15 kW` solar system who want transparent, engineering-backed sizing and realistic payback in plain English or Roman Urdu.
* **Secondary Users:** Solar field technicians and site engineers who need rapid deterministic calculation checks, string voltage verification, and a standardized hybrid inverter commissioning settings card.

---

## 3. Core Features (MVP Scope)

1. **Natural-Language Intake (English & Roman Urdu):** Conversational parser that extracts city, appliance list or monthly/annual electricity bills, backup duration, grid reliability, battery chemistry preference, sanctioned load, and local utility tariffs.
2. **Deterministic Python Core Engine (`solarsizer_engine.py`):** Pure-Python sizing pipeline with zero LLM math:
   * **Load Analysis:** Daily energy ($E_{day}$), coincident peak power ($P_{peak}$), motor start-up surge ($P_{surge}$), and backup load/energy.
   * **PV Array Sizing:** City-specific net solar yields (`PVOUT` from Global Solar Atlas) and soiling derates.
   * **String Sizing & MPPT Checks:** Temperature-corrected cold $V_{oc}$ and hot $V_{mp}$ / start-up voltage verification.
   * **Inverter Selection:** Continuous, surge, phase (`1-phase ≤ 5 kW` DISCO limit vs `3-phase`), and `1.0×` sanctioned-load compliance.
   * **Battery Storage Sizing:** Chemistry-specific DoD, round-trip efficiency, C-rate limits, and cold-climate LFP charging safety.
   * **Cables & Protection:** IEC 60364-5-52 ampacity derating, voltage drop limits (PV `≤ 2%`, Battery `≤ 1%`, AC `≤ 3%`), gPV fuses, SPDs, and RCDs.
   * **2026 Net-Billing Economics:** Turnkey Capex range, self-consumption share, O&M allowance, and simple payback.
   * **Hybrid Inverter Settings Card:** Ready-to-program voltage, current, priority, and export settings mapped to Voltronic/Axpert program numbers (`Prog 01`–`Prog 30`).
3. **Automated Engineering Guardrail Loop:** Every check returns a canonical JSON record (`hard`, `soft`, or `info`). Hard failures trigger deterministic auto-remediation (e.g., splitting strings, upsizing cables, adding parallel batteries) or halt quote generation to request user input.
4. **One-Page Proposal & Settings Card:** Renders a clean, un-hallucinated customer proposal and printable installer settings card strictly from verified Python outputs.

---

## 4. System Architecture & Guardrails

```text
┌────────────────────────────────────────────────────────┐
│             User Input (English / Roman Urdu)          │
└───────────────────────────┬────────────────────────────┘
                            │
                            ▼
┌────────────────────────────────────────────────────────┐
│                   LLM Interaction Layer                │
│    (Groq API / GPT-OSS: Entity Extraction & Chat)      │
└───────────────────────────┬────────────────────────────┘
                            │ Structured Parameters (JSON)
                            ▼
┌────────────────────────────────────────────────────────┐
│            Deterministic Python Core Engine            │
│                 (solarsizer_engine.py)                 │
│                                                        │
│  ├── 100% Deterministic Mathematical Sizing            │
│  ├── Static Lookups (PVOUT, Equipment, IEC Ampacity)   │
│  └── Hard & Soft Engineering Boundary Validations      │
└───────────────────────────┬────────────────────────────┘
                            │ Verified Sizing Model (JSON)
                            ▼
┌────────────────────────────────────────────────────────┐
│              Document & Proposal Renderer              │
│    (One-Page Proposal + Inverter Settings Card)        │
└────────────────────────────────────────────────────────┘
```

### Architectural Integrity Rules
* **Strict Separation:** The LLM handles intake, Roman Urdu comprehension, tool calling, and plain-language explanation. `solarsizer_engine.py` performs 100% of math, lookups, and safety checks with zero network I/O or LLM drift.
* **Hard-Fail Blocking:** Quote generation is strictly blocked if any check with `severity == "hard"` has `passed == False`.
* **No Invented Pricing:** Missing equipment prices or utility tariffs fail checks `C7.1` / `C7.2` rather than allowing the LLM to guess.
* **Mandatory Safety Disclosures:** Anti-islanding warnings are enforced on all on-grid quotes, and sub-zero LFP charging warnings (`C5.7`) trigger whenever `T_min ≤ 5 °C`.

---

## 5. Known Limitations & Post-Hackathon Roadmap

* **Solar Yield Granularity:** MVP uses annual and worst-month `PVOUT` rather than 8,760-hour TMY simulations.
* **Roof Geometry & Shading:** Near-field 3D shading and split-orientation multi-pitch arrays are deferred to v2.
* **Field Verification:** Inverter settings are engineering starting points and must be cross-checked against physical equipment manuals before commissioning.
* **Future Enhancements:** Live DISCO tariff slab lookup, automated single-line diagram (SVG/DXF) export, and downloadable Urdu PDF quotes.

---

## 6. Demo Flow (4–5 minutes)

1. **Problem Hook (0:00–0:40):** The real cost of un-engineered solar quotes in Pakistan (blown inverters, ruined batteries, outdated payback math).
2. **Roman Urdu Intake (0:40–1:20):** Live conversational intake for a Quetta home described in Roman Urdu.
3. **The Catch: Quetta `-15 °C` Demo Moment (1:20–2:20):** Nine `580 W` panels in series look safe at `25 °C` (`467.1 V`), but spike to `513.8 V` at `-15 °C`, breaching the `500 V` inverter limit (`C3.1` Hard Fail). SolarSizer-AI blocks the unsafe string and automatically reconfigures it into `2 strings of 5 panels` (`285.5 V` each); the array becomes 10 panels and the engine recalculates the rest.
4. **Verified Quote & Settings Card (2:20–3:20):** Walkthrough of the one-page proposal, realistic 2026 net-billing payback, and the Voltronic/Axpert settings card.
5. **Tech Stack & Architecture (3:20–4:00):** High-level diagram: Groq agent, deterministic Python engine, Streamlit app.
6. **Team, Impact & Next Steps (4:00–5:00):** Every team member and their role, scaling across Pakistan's DISCOs, installer adoption, and the v2 roadmap.

---

## 7. Scope

### In scope (hackathon MVP, v1.0)
* **Deterministic 8-stage sizing engine (`solarsizer_engine.py`):** Python engine with no LLM maths. It covers load or bill analysis, PV array sizing, string voltage and current safety checks (including cold-weather derating, for example Quetta at -15 °C), battery bank sizing (LFP and tubular), inverter matching, cable and protection sizing, PKR cost estimation, and hybrid inverter settings.
* **Bilingual tool-calling agent (`agent.py`):** Groq-powered chat (`openai/gpt-oss-120b` / `20b`) in English and Roman Urdu. It collects the city, monthly bill or appliance list, backup hours, grid status and sanctioned load, calls `run_design_pipeline()`, and explains verified results without inventing numbers.
* **Hard and soft safety guardrails:** unsafe designs (for example cold-weather Voc above the inverter limit, an undersized battery C-rate, or a sanctioned-load mismatch) block the quote until `status == "ok"`; soft issues add a warning.
* **Pakistan reference data (`data/`):** sourced datasheets and low/high PKR price tables for common 580 W panels (Jinko, Longi), three inverter types (3 kW 24 V hybrid, 6 kW 48 V hybrid, 5 kW 3-phase on-grid), LFP and tubular batteries, protection and cable items, and Global Solar Atlas yields and design temperatures for 8 cities.
* **Streamlit web app (`app.py`):** public app with a chat panel, a colour-coded safety warning strip, a one-page customer quote, and a hybrid inverter settings card.
* **Automated verification (`test_solarsizer.py`):** 7 deterministic `pytest` tests (including Quetta at -15 °C and real field cases), cross-checked by hand in Excel.

### Out of scope (post-hackathon roadmap)
* **Direct inverter configuration:** Modbus, RS485 or Wi-Fi integration to push settings straight to Inverex, Growatt or Fronus inverters.
* **Roof shading and layout:** satellite or LiDAR roof measurement and obstruction modelling.
* **Live supplier prices and ordering:** distributor price feeds and in-app hardware checkout.
* **Net-billing applications:** preparing or filing official DISCO net-billing paperwork.
* **Accounts and branding:** installer dashboards, saved client history and white-label PDF quotes.

### Key constraints and assumptions
* **No LLM arithmetic:** the model only handles intake, tool calls and explanation. All formulas, safety checks and PKR totals run in Python.
* **Budgetary prices:** prices in `data/` are low/high ranges collected in December 2026 and are estimates, not binding supplier quotes.
* **Free-tier limits:** the Groq free tier is rate limited, so the demo uses the 20b model as a fallback and a prepared sample case if the API is slow.

---

## 8. Tools and Tech Stack

| Layer | Tool | Role in SolarSizer-AI | Cost |
| :--- | :--- | :--- | :--- |
| Core engine | Python 3.11+ (`solarsizer_engine.py`) | Deterministic PV, battery, inverter, safety and PKR cost calculations | Free, open source |
| AI agent | Groq API (`openai/gpt-oss-120b` / `20b`) | English and Roman Urdu intake and structured tool calling (`agent.py`) | Free developer tier |
| Front end | Streamlit (`app.py`) | Chat, warning strip, one-page quote, inverter settings card | Free, open source |
| Hosting | Streamlit Community Cloud | Public deployment, `GROQ_API_KEY` in Secrets | Free |
| Testing | `pytest` and Excel | 7 unit tests plus independent spreadsheet verification | Free |
| Reference data | CSV (`data/`) and Global Solar Atlas | Equipment, price and city tables | Free, public data |
| Version control | Git and GitHub (`IRF-Labs/SolarSizer-AI`) | Collaboration, documentation, history | Free public repo |
| Docs and demo | Markdown, Google Slides, screen recorder | PRD, specs, slides, 4–5 minute demo video | Free |

---

## 9. Finance

All figures below are indicative estimates for planning, to be validated with installers. Dollar amounts assume about PKR 280 per USD.

### 9.1 Cost to build and run
| Item | Hackathon / pilot (up to ~500 quotes a month) | Early growth (~5,000 quotes a month) | Notes |
| :--- | :--- | :--- | :--- |
| LLM (Groq) | $0 (free tier) | about $15–35 a month | Short tool-calling prompts; all maths runs locally at no token cost |
| Hosting | $0 (Streamlit Community Cloud) | about $20–50 a month | Move to a dedicated container for higher traffic |
| Domain | $0 (default Streamlit URL) | about $15 a year | Custom domain after the hackathon |
| Data upkeep | $0 (team-collected) | minimal | Quarterly price and datasheet updates |
| **Total** | **$0 a month** | **about $35–85 a month** | LLM cost per quote is under $0.01 (about PKR 2–3) |

### 9.2 Possible business model (after the hackathon)
Solar installers and shopkeepers often size systems by hand, and sizing errors can cost them deals or damage inverters and batteries. Indicative freemium model:
* **Homeowner, free:** basic sizing and safety-checked budget quotes, to build trust and adoption.
* **Installer Pro, about PKR 3,000–5,000 a month (~$11–18):** branded PDF quotes, custom margins, full inverter settings cards, saved client history.
* **EPC / distributor, about PKR 15,000–25,000 a month (~$55–90):** team seats, own hardware catalogue, WhatsApp lead bot, API access.
* **Later:** referral fees from vetted installers and sponsored catalogue listings.

### 9.3 Break-even (illustrative)
At the early-growth stage, monthly costs are roughly PKR 10,000–24,000. About 8–10 paying Installer Pro subscribers (roughly PKR 30,000–40,000 a month) would cover that, so the product could pay for its own hosting and API costs early. These numbers are assumptions that real pilots would need to confirm.
