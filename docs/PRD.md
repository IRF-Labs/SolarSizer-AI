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

## 6. Three-Minute Demo Flow

1. **Problem Hook (0:00–0:30):** The real cost of un-engineered solar quotes in Pakistan (blown inverters, ruined batteries, outdated payback math).
2. **Roman Urdu Intake (0:30–1:00):** Live conversational intake for a Quetta home described in Roman Urdu.
3. **The Catch — Quetta `-15 °C` Demo Moment (1:00–1:45):** Nine `580 W` panels in series look safe at `25 °C` (`467.1 V`), but spike to `513.8 V` at `-15 °C`, breaching the `500 V` inverter limit (`C3.1` Hard Fail). SolarSizer AI blocks the unsafe string and automatically reconfigures it into `2 strings of 5 panels` (`285.5 V`).
4. **Verified Quote & Settings Card (1:45–2:30):** Walkthrough of the one-page proposal, realistic 2026 net-billing payback, and the Voltronic/Axpert settings card.
5. **Impact & Next Steps (2:30–3:00):** Scaling across Pakistan's DISCOs, installer adoption, and v2 roadmap.