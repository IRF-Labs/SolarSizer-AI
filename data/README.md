# Data tables

Reference data used by the engine. The engine never invents a number: a missing price or datasheet value makes the related check fail.

## Rules for every row
- **Source** (datasheet, manual, shop or vendor name, website) and **date** (YYYY-MM-DD) are mandatory.
- Prices in **PKR**, as **low** and **high** values (market range), with the date they were checked.
- Technical values (voltage, current, Voc, Isc, temperature coefficients, MPPT window) come from the datasheet or manual, not from memory. Mark anything unverified as `assumption`.
- One file per table, CSV or JSON, UTF-8. No keys, passwords or personal data.

## Tables
| File | Contents | Owner |
|---|---|---|
| `panels` | 580 W panels: Pmax, Voc, Vmp, Isc, Imp, tempcos, dimensions, price low/high | Rizwan |
| `inverters` | 3 kW 24 V hybrid, 6 kW 48 V hybrid, 5 kW 3-phase on-grid: limits, MPPT window, price low/high | Rizwan |
| `batteries` | 51.2 V 100 Ah LFP, 12 V 200 Ah tall tubular: voltage, capacity, DoD, charge limits, price low/high | Rashid |
| `accessories` | cables, breakers, DC fuses, SPDs, earthing: ratings, price low/high | Rashid |
| `cities` | 8 cities: PVOUT annual and worst month, T_min, T_max | Rashid / Irfan |
| `tariffs` | utility tariff and 2026 net-billing figures, with the official source | Irfan |
| `labour_structure` | structure per kWp, installation labour, net-billing meter fee | Rizwan |

Exact column names are fixed in [docs/SPEC.md](../docs/SPEC.md) and [docs/FUNCTIONS.md](../docs/FUNCTIONS.md). Ask before changing a column name.
