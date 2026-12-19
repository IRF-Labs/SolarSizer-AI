# SolarSizer-AI: One-Page Customer Quote and Settings Card Format


Blueprint for Umer (Streamlit UI) and Iqra (LLM Quote Formatter). Every number below comes strictly from the Python core engine (solarsizer_engine.py); the LLM never invents or alters a calculated value.

# Block 1: Header & System Summary Banner

- **Document Title:** SolarSizer AI — Engineering System Proposal

- **System Metadata:** City | System Type (Hybrid / On-Grid / Off-Grid) | Grid Phase (1-Phase 230 V / 3-Phase 400 V) | Price Table Reference Date

## Key Performance Indicators (Top Row Banner)

| Metric | Specification & Capacity | Unit & Sizing Details | Economic / Backup Notes |
|---|---|---|---|
| **Array Size** | X.XX kWp | N × 580 W Tier-1 Monofacial / Bifacial | Optimized DC/AC capacity |
| **Inverter** | X kW Rated Output | Hybrid / On-Grid pure sine wave | 48 V / 24 V DC bus topology |
| **Battery Bank** | XX.X kWh Rated | LFP (LiFePO4) or Tall Tubular | X h design backup load (or "None: Outage Backup Disabled" for On-Grid) |
| **Investment** | PKR X.XXM – X.XXM | Low / High turnkey estimate | X.X yrs simple payback (2026 NEPRA net-billing model) |

# Block 2: Engineering Checks & Auto-Fixes Applied (Trust Strip)

- **Engine Integrity State:** ALL HARD CHECKS PASSED (Deterministic execution guard: document rendering terminates if any hard check fails).

- **Auto-Fixes Resolved by Engine:**

- Cold-Weather String Remediation: Quetta winter overvoltage caught: 9 panels in series reach 513.8 V at -15 °C (> 500 V limit). Automatically reconfigured to 2 strings of 5 panels (285.5 V).

- Conductor Sizing: Cable cross-section automatically stepped up to maintain DC voltage drop below 1.5% at rated maximum current.

- **Soft Warnings & Safety Protocols:**

- Sub-Zero Charging: LFP sub-zero charge current restriction flagged for cold climates (Quetta / Islamabad); BMS low-temperature disconnect mandatory below 0 °C.

- Over-Clipping Alert: DC/AC oversizing ratio exceeds 1.30; summer afternoon clipping losses projected at < 1.8%.

- Earthing Standard: Dedicated earth electrode resistance must measure < 5 Ω prior to energization.

# Block 3: Technical Design Breakdown

| Sizing Domain | Engineering Parameter | Calculated Design Value | Technical Standards & Sizing Basis |
|---|---|---|---|
| **Load Profile** | Daily Energy Demand | kWh/day | Baseline monthly consumption calculation |
|  | Peak Running Power | W | Continuous concurrent operating baseline |
|  | Motor Surge Requirement | W | Inductive inductive startup multiplier |
|  | Backup Load Allocation | W for h hours | Priority sub-distribution essential circuits |
| **PV Array & Strings** | Panel Specification | 580 W Half-Cut Perc/TopCon | Certified Tier-1 mechanical and electrical spec |
|  | Total Panel Quantity | N panels | Sized to annual PVOUT target |
|  | String Architecture | N_strings × N_s per MPPT | Temperature-corrected window compliance |
|  | Lowest Temp Open-Circuit | Cold Voc at T_min | Must remain strictly below inverter Vmax |
|  | Peak Temp Operating Point | Hot Vmp at T_cell,max | Must remain comfortably above MPPT Vmin |
|  | Installation Footprint | m² | Clearance and tilt inter-row spacing included |
|  | Annual First-Year Yield | kWh/yr | Specific regional PVOUT derated projection |
| **Power Conversion** | Inverter Model & Type | X kW Model | Bidirectional hybrid topology |
|  | Array Oversizing Ratio | DC/AC Ratio | Economic yield versus clipping optimization |
|  | Storage Configuration | N_s × N_p Module Pack | System DC bus voltage compatibility |
|  | Usable Energy Capacity | kWh net | Factored against DoD (90% LFP / 60% Lead-Acid) |
|  | Discharge Rate | Peak C-rate | Within safe continuous manufacturer limits |
| **Protection & BOS** | PV String DC Cabling | mm² Solar H1Z2Z2-K | Dual insulated, UV resistant, VD ≤ 1.5% |
|  | Battery Conductor | mm² Flexible Copper | Rated to maximum inverter surge draw, VD ≤ 1% |
|  | AC System Cabling | mm² Multi-Core Cu | Sized to continuous breaker ampacity rating |
|  | DC Isolation & OCPD | gPV String Fuses & Isolator | 1000 V / 1500 V DC break rated switchgear |
|  | Surge Protection (SPD) | Type 2 DC & Type 2 AC | High-energy transient suppression |
|  | AC Breakers & Leakage | 2-Pole / 4-Pole MCB + RCD | Type B 100-300 mA on the inverter feeder (Type A only with a certified IEC 62109-2 RCMU); 30 mA Type A on socket circuits |

# Block 4: Financial Estimate (2026 NEPRA Net Billing)

## Turnkey System Cost Structure

| Line Item | Description & Allocation | Low Estimate (PKR) | High Estimate (PKR) |
|---|---|---|---|
| **Photovoltaic Modules** | Tier-1 580 W High-Efficiency Monocrystalline Panels | PKR Amount | PKR Amount |
| **Power Inverter** | Hybrid / On-Grid Inverter with Integrated Dual MPPT | PKR Amount | PKR Amount |
| **Energy Storage** | Lithium Iron Phosphate (LFP) or Tubular Battery Bank | PKR Amount | PKR Amount |
| **Mounting Hardware** | Galvanized Iron (GI) P3/P4 Elevated / Flush Racking | PKR Amount | PKR Amount |
| **Balance of System (BOS)** | DC/AC Switchgear, H1Z2Z2-K Cables, SPDs, Conduit | PKR Amount | PKR Amount |
| **Engineering & Labor** | Turnkey Installation, Testing, and Commissioning | PKR Amount | PKR Amount |
| **Utility Interconnection** | DISCO Net-Billing Inspection & Bidirectional Meter | PKR Amount | PKR Amount |
| **Total System Cost** | Fully Commissioned Turnkey Project (PKR) | PKR Total Low | PKR Total High |

## Financial Performance & Payback Metrics

- **Grid Import Tariff (T_imp):** PKR / kWh

- **2026 Net-Billing Buyback (T_exp):** PKR / kWh (EPP settlement rate)

- **On-Site Consumption Share (s%):** % of generated energy consumed on-site

- **Operations & Maintenance Reserve:** Annual allowance for cleaning and routine upkeep

- **Year-1 Net Financial Savings:** PKR / year combined tariff savings

- **Simple Return on Investment:** X.X years simple payback

- **Lifecycle Payback:** Accounting for inverter service reserve and scheduled battery bank replacement

# Block 5: Hybrid Inverter Settings Card (Installer Handover)

Mandatory Directive: All settings are engineering starting points. Verify every value against your specific inverter and battery manuals before programming.

| Parameter Name | Target Value | Unit | Voltronic/Axpert Program | Source Logic & Verification Notes |
|---|---|---|---|---|
| **Output Source Priority** | SBU or SUB | Mode | Program 01 | Dictates solar-to-battery-to-utility prioritization |
| **Charger Source Priority** | CSO / SNU / OSO | Mode | Program 16 | Solar priority over expensive utility energy |
| **Battery Chemistry** | LIB / USE / FLD / AGM | Profile | Program 05 | Select LIB for BMS integration; USE for custom |
| **Bulk Charging Voltage** | Engine calculated | V | Program 26 | Set precisely to battery chemistry specifications |
| **Float Charging Voltage** | Engine calculated | V | Program 27 | Prevents continuous overcharge and thermal runaway |
| **Low-Voltage Cut-Off** | Engine calculated | V | Program 29 | Prevents cell over-discharge damage |
| **Back-to-Grid Voltage** | Engine calculated | V | Program 12 | Safe transition boundary to grid during depletion |
| **Back-to-Battery Voltage** | Engine calculated | V | Program 13 | Reconnection threshold once solar charging resumes |
| **Max Total Charge Current** | Engine calculated | A | Program 02 | Combined solar + utility charging current limit |
| **Max Grid Charge Current** | Engine calculated | A | Program 11 | Utility charging current restriction |
| **Equalization Routine** | OFF (or Scheduled) | Mode | Program 30 | OFF for LFP/AGM/GEL; monthly for flooded tubular |
| **Grid Feed-In Control** | 0 kW (Disabled) | kW | Advanced Menu | Zero-export until DISCO net meter is operational |

Safety Interlock Notice: Anti-islanding safety shuts off an on-grid inverter during grid outages. This system provides zero backup power during load shedding.
