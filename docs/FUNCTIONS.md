# SolarSizer-AI: Python Function Specs and Test Cases (draft, 2026-12-17)

Target: Python pure-function sizing engine (no LLM calls, no network I/O, no global state). All city data, equipment specs, ampacity tables, and prices are passed in as explicit dict/dataclass arguments from Rizwan's data tables.

# 1. Shared JSON Check Record Schema

The canonical check record returned by every validation rule across sections 1 through 8 is defined as follows:

{

"id": "C3.1",

"name": "String Voc at T_min",

"severity": "hard",

"passed": false,

"value": 513.81,

"limit": 500.0,

"unit": "V",

"message": "9 panels in series reach 513.81 V at -15 °C in Quetta, exceeding the 500 V inverter DC limit.",

"fix": "Reduce string length to 8 panels (456.72 V) or split into 2 strings of 5 panels (285.45 V each) across 2 MPPTs."

}

## Schema Field Rules

- id: string (exact check identifier from spec v0.2, e.g., "C3.1").

- name: string (concise human-readable technical label).

- severity: "hard" | "soft" | "info". Hard failure blocks quote generation until fixed; soft failure attaches an advisory warning; info logs an engineering note.
|---|passed: boolean (true if compliant, false if threshold violated).

- value: float | int | str | null (computed engineering value).

- limit: float | int | str | null (statutory or physical design threshold).

- unit: string (engineering unit string: "V", "A", "kW", "kWh", "%", "m2", "years", "C", or "").

- message: string (plain-English technical explanation intended for the end-user report or LLM explainer).

- fix: string | null (deterministic resolution recommendation or required parameter adjustment).

# 2. Pipeline Execution Order & Data Flow

The sizing engine operates as an 8-stage directed sequence. Iterative state recalculation is enforced when dependent parameters change:

- calc_load: Processes load profiles or monthly/annual bills. Outputs LoadResult (E_day, P_peak, P_surge, P_bk, E_bk, P_surge_bk) and executes checks C1.1–C1.6.

- size_pv_array: Takes LoadResult + CityData + ModuleSpec. Outputs PVArrayResult (E_target, P_pv, N_mod, P_pv_real, E_yr_1, A_need) and executes checks C2.1–C2.3.

- select_inverter: Takes LoadResult + PVArrayResult + InverterCatalog. Outputs InverterResult (selected inverter spec, phase, V_sys) and executes checks C4.1–C4.7.

- size_strings: Takes PVArrayResult + ModuleSpec + InverterResult + CityData. Outputs StringResult (N_s, N_strings, N_mod_final, P_pv_real_final, V_oc_max_str, V_mp_hot_str, V_mp_cold_str, R_dc_ac) and executes checks C3.1–C3.10.

- Coupling Constraint: If size_strings modifies N_mod_final (to satisfy string symmetry or voltage windows), the engine re-evaluates E_yr_1, A_need, and checks C3.6 and C4.3 (P_pv_real_final ≤ P_pv_max).

- size_battery: Takes LoadResult + InverterResult + BatterySpec + CityData. Outputs BatteryResult (E_batt, C_Ah, N_series, N_par, N_units, I_dis, I_ch_need, I_ch_set) and executes checks C5.1–C5.7 (bypassed if system topology is on-grid).

- size_cables_and_protection: Takes StringResult + InverterResult + BatteryResult + CableLengths + AmpacityTable. Outputs BOSResult (cable gauges, voltage drop percentages, breakers, DC fuses, SPDs, RCDs) and executes checks C6.1–C6.7.

- calc_cost_and_payback: Takes StringResult + InverterResult + BatteryResult + BOSResult + PriceTable + Tariffs. Outputs FinancialResult (C_cap_low, C_cap_high, S_1, PB_simple, PB_lifetime) and executes checks C7.1–C7.5.

- build_inverter_settings: Takes InverterResult + BatteryResult + UseCase + ExportApproved. Outputs SettingsCard (parameter matrix including Voltronic/Deye register mappings) and executes checks C8.1–C8.6.

- run_design_pipeline: Orchestrator handling stages 1–8. Executes deterministic auto-remediation (e.g., decrementing N_s, stepping up conductor gauge, incrementing parallel battery strings, up to 3 cycles). Returns:

{"status": "ok" | "needs_input" | "hard_fail", "design": dict, "checks": list[dict], "fixes_applied": list[dict]}

# 3. Detailed Python Function Specifications (Task D)

## 3.1 Load Analysis (calc_load)

def calc_load(

appliances: list[dict] | None,

bill_kwh_month: float | None,

bill_kwh_year: float | None,

h_bk: float = 4.0,

k_c: float = 0.7,

sanctioned_load_kw: float | None = None,

system_mode: str = "hybrid",

) -> tuple[dict, list[dict]]:

...



- Inputs:

- appliances: list of dicts [{"name": str, "qty": int, "wattage": float, "hours_day": float, "is_backup": bool, "surge_factor": float}] or None.

- bill_kwh_month: float ≥ 0.0 or None.

- bill_kwh_year: float ≥ 0.0 or None.

- h_bk: float > 0.0 (backup hours required, default 4.0 h).

- k_c: float in (0.0, 1.0] (coincidence factor, default 0.7).

- sanctioned_load_kw: float > 0.0 or None.

- system_mode: "hybrid" | "on_grid" | "off_grid".

- Validation:

- Raise ValueError if all of appliances, bill_kwh_month, and bill_kwh_year are None.

- Raise ValueError if h_bk ≤ 0 or k_c ≤ 0 or k_c > 1.0.

- Outputs:

- LoadResult: {"E_day": float (kWh/day), "P_peak": float (W), "P_surge": float (W), "P_bk": float (W), "E_bk": float (kWh), "P_surge_bk": float (W)}.

- Checks: C1.1 (Minimum daily demand threshold), C1.2 (Surge capacity multiplier sanity), C1.3 (Backup duration feasibility), C1.4 (Coincidence factor bounds), C1.5 (Sanctioned load versus demand compliance), C1.6 (Billing data consistency check).

## 3.2 PV Array Sizing (size_pv_array)

def size_pv_array(

load: dict,

city: dict,

module: dict,

system_type: str,

battery_chem: str | None = None,

f_off: float = 1.0,

k_soil: float = 0.95,

a_roof_m2: float | None = None,

sanctioned_load_kw: float | None = None,

) -> tuple[dict, list[dict]]:

...



- Inputs:

- load: LoadResult dict from calc_load.

- city: dict containing {"name": str, "Y_annual": float (kWh/kWp/day), "T_min": float (°C), "T_amb_max": float (°C)}.

- module: dict containing {"p_mp": float (W), "v_oc": float (V), "v_mp": float (V), "i_sc": float (A), "i_mp": float (A), "alpha_isc": float (%/°C), "beta_voc": float (%/°C), "gamma_pmp": float (%/°C), "area_m2": float (m²)}.

- system_type: "hybrid" | "on_grid" | "off_grid".

- battery_chem: "LFP" | "lead_acid" | None.

- f_off: float in [0.5, 2.0] (generation offset factor target).

- k_soil: float in [0.8, 1.0] (soiling derate factor).

- a_roof_m2: float > 0.0 or None.

- sanctioned_load_kw: float > 0.0 or None.

- Validation:

- Raise ValueError if city["Y_annual"] ≤ 0 or module["p_mp"] ≤ 0.

- Raise ValueError if system_type == "off_grid" and battery_chem is None.

- Outputs:

- PVArrayResult: {"E_target": float (kWh/day), "P_pv": float (kWp), "N_mod": int, "P_pv_real": float (kWp), "E_yr_1": float (kWh/year), "A_need": float (m²)}.

- Checks: C2.1 (Roof area physical constraint), C2.2 (Sanctioned load compliance limit for export), C2.3 (Annual solar yield plausibility).

## 3.3 Inverter Selection (select_inverter)

def select_inverter(

load: dict,

pv: dict,

inverter_catalog: list[dict],

grid_status: str,

backup_needed: bool,

export_wanted: bool,

connection_phase: str,

sanctioned_load_kw: float | None = None,

disco_1ph_limit_kw: float = 5.0,

whole_house_backup: bool = True,

k_inv: float = 1.25,

pf: float = 0.8,

) -> tuple[dict, list[dict]]:

...



- Inputs:

- load: LoadResult dict.

- pv: PVArrayResult dict.

- inverter_catalog: list of inverter specification dicts.

- grid_status: "reliable" | "frequent_outages" | "off_grid".

- backup_needed: bool.

- export_wanted: bool.

- connection_phase: "single_phase" | "three_phase".

- sanctioned_load_kw: float > 0.0 or None.

- disco_1ph_limit_kw: float (DISCO maximum capacity for single phase, default 5.0 kW).

- whole_house_backup: bool.

- k_inv: float (inverter sizing factor relative to peak load, default 1.25).

- pf: float (power factor, default 0.8).

- Validation:

- Raise ValueError if inverter_catalog is empty.

- Raise ValueError if connection_phase not in ["single_phase", "three_phase"].

- Outputs:

- InverterResult: selected inverter spec dict with attached attributes {"selected_model": str, "p_rated_kw": float, "phase": str, "v_sys": float (V), "mppt_count": int, "p_pv_max": float (W), "v_dc_max": float (V), "v_mppt_min": float (V), "v_mppt_max": float (V)}.

- Checks: C4.1 (Continuous load capacity), C4.2 (Surge headroom check), C4.3 (Array power clipping ratio), C4.4 (Export threshold vs sanctioned load), C4.5 (Phase balance verification), C4.6 (Topology compatibility), C4.7 (Single-phase statutory export capacity constraint).

## 3.4 String Configuration (size_strings)

def size_strings(

pv: dict,

module: dict,

inverter: dict,

city: dict,

k_bif: float = 1.0,

forced_n_s: int | None = None,

) -> tuple[dict, list[dict]]:

...



- Inputs:

- pv: PVArrayResult dict.

- module: module specification dict.

- inverter: InverterResult dict.

- city: CityData dict.

- k_bif: float ≥ 1.0 (bifacial boost factor).

- forced_n_s: int > 0 or None (override string length).

- Validation:

- Raise ValueError if city["T_min"] ≥ city["T_amb_max"].

- Raise ValueError if inverter MPPT range parameters are inverted (v_mppt_min ≥ v_mppt_max).

- Outputs:

- StringResult: {"N_s": int, "N_strings": int, "N_mod_final": int, "P_pv_real_final": float (kWp), "V_oc_max_str": float (V), "V_mp_hot_str": float (V), "V_mp_cold_str": float (V), "R_dc_ac": float}.

- Checks: C3.1 (String Voc at T_min vs inverter/module max DC voltage), C3.2 (String Vmp at T_max vs MPPT min), C3.3 (String Vmp at cold ambient vs MPPT max), C3.4 (MPPT short-circuit current limit), C3.5 (MPPT operating current & bifacial tolerance), C3.6 (Final array DC power vs inverter P_pv_max), C3.7 (DC/AC oversizing ratio 0.9-1.3), C3.8 (String homogeneity and MPPT tracker capacity), C3.9 (Cold Voc 97% safety headroom), C3.10 (String hot Voc vs inverter startup voltage). Same ids as CHECK_IDS.txt.

## 3.5 Battery Storage Sizing (size_battery)

def size_battery(

load: dict,

inverter: dict,

battery_spec: dict,

city: dict,

work_mode: str = "SBU",

n_aut: int = 1,

k_age: float = 0.8,

h_charge: float = 5.0,

forced_n_par: int | None = None,

) -> tuple[dict, list[dict]]:

...



- Inputs:

- load: LoadResult dict.

- inverter: InverterResult dict.

- battery_spec: dict containing {"chemistry": str, "v_nom": float (V), "c_ah": float (Ah), "dod": float, "eta_rt": float, "max_c_dis": float, "max_c_ch": float, "k_temp": float}.

- city: CityData dict.

- work_mode: "SBU" | "SUB" | "SOL".

- n_aut: int ≥ 1 (days of autonomous backup).

- k_age: float in (0.0, 1.0] (end-of-life capacity retention factor).

- h_charge: float > 0.0 (available solar charging hours).

- forced_n_par: int > 0 or None.

- Validation:

- Raise ValueError if battery_spec["dod"] ≤ 0 or > 1.0.

- Raise ValueError if inverter nominal battery voltage does not align with modular battery voltage options.

- Outputs:

- BatteryResult: {"E_batt": float (kWh), "C_Ah": float (Ah), "N_series": int, "N_par": int, "N_units": int, "I_dis": float (A), "I_ch_need": float (A), "I_ch_set": float (A)}.

- Checks: C5.1 (Maximum discharge rate C-rating compliance), C5.2 (Continuous discharge power capability), C5.3 (Charging current headroom vs solar input), C5.4 (Temperature derating check), C5.5 (Recharge time feasibility within solar window), C5.6 (Autonomy energy reserve verification), C5.7 (Cold-weather LFP charging cutoff alert).

## 3.6 Cable and Protection Sizing (size_cables_and_protection)

def size_cables_and_protection(

strings: dict,

module: dict,

inverter: dict,

battery: dict | None,

lengths_m: dict,

ampacity_table: dict,

ambient_c: float = 45.0,

k_group: float = 0.8,

forced_pv_cable_mm2: float | None = None,

) -> tuple[dict, list[dict]]:

...



- Inputs:

- strings: StringResult dict.

- module: module specification dict.

- inverter: InverterResult dict.

- battery: BatteryResult dict or None.

- lengths_m: dict {"pv_to_inv": float (m), "inv_to_batt": float (m), "inv_to_main": float (m)}.

- ampacity_table: dict mapping cross-sections in mm² to standard current carrying capacities under reference installation methods.

- ambient_c: float (design ambient air temperature, default 45.0 °C).

- k_group: float (conduit bundling derate factor).

- forced_pv_cable_mm2: float or None.

- Validation:

- Raise ValueError if conductor run lengths are negative (length < 0).

- Raise ValueError if ambient_c ≥ 70 °C.

- Outputs:

- BOSResult: {"cables": {"pv": dict, "battery": dict | None, "ac": dict}, "protection": {"pv_fuse": dict, "pv_spd": dict, "bat_breaker": dict | None, "ac_breaker": dict, "ac_rcd": dict}}.

- Checks: C6.1 (Conductor thermal coordination I_B <= I_n <= I_z, all circuits), C6.2 (Voltage drop: PV DC <= 2.0% at the worst operating point (hot Vmp), battery DC <= 1.0%, AC <= 3.0%; value = the circuit closest to/over its limit), C6.3 (DC disconnect, fuse and SPD voltage rating), C6.4 (PV string overcurrent fuse coordination), C6.5 (Battery cable minimum terminal cross-section), C6.6 (Earthing: site check required, not measured by the tool), C6.7 (Dedicated PV DC cable minimum 4 mm2). Same ids as CHECK_IDS.txt.

## 3.7 Financials and Payback (calc_cost_and_payback)

def calc_cost_and_payback(

strings: dict,

inverter: dict,

battery: dict | None,

bos: dict,

prices: dict,

t_imp: float,

t_exp: float,

profile: str = "home",

export_mode: str = "net_billing",

escalation: float = 0.08,

s_gen_yr: float = 0.0,

om_rate: float = 0.01,

) -> tuple[dict, list[dict]]:

...



- Inputs:

- strings: StringResult dict.

- inverter: InverterResult dict.

- battery: BatteryResult dict or None.

- bos: BOSResult dict.

- prices: unit equipment and material pricing schedule dict.

- t_imp: float (retail grid import tariff in PKR/kWh).

- t_exp: float (grid export credit tariff in PKR/kWh).

- profile: "home" | "commercial" | "industrial".

- export_mode: "net_billing" | "net_metering" | "zero_export".

- escalation: float (annual tariff inflation rate, default 0.08).

- s_gen_yr: float (year-1 generated energy in kWh).

- om_rate: float (annual O&M percentage of CAPEX, default 0.01).

- Validation:

- Raise ValueError if t_imp < 0 or t_exp < 0.

- Outputs:

- FinancialResult: {"C_cap_low": float (PKR), "C_cap_high": float (PKR), "S_1": float (PKR/year), "PB_simple": float (years), "PB_lifetime": float (years), "NPV_25": float (PKR), "IRR": float (%)}.

- Checks: C7.1 (CAPEX reasonableness bounds), C7.2 (Simple payback duration ≤ 7.0 years threshold), C7.3 (Export revenue proportion check), C7.4 (Tariff arbitrage margin validation), C7.5 (O&M cash reserve adequacy).

## 3.8 Inverter Configuration Builder (build_inverter_settings)

def build_inverter_settings(

inverter: dict,

battery: dict | None,

use_case: str,

export_approved: bool,

approved_kw: float = 0.0,

bms_comms: bool = False,

h_grid: float = 6.0,

e_bk_kwh: float = 0.0,

) -> tuple[dict, list[dict]]:

...



- Inputs:

- inverter: InverterResult dict.

- battery: BatteryResult dict or None.

- use_case: "minimize_bill" | "maximize_backup" | "ups_mode".

- export_approved: bool.

- approved_kw: float ≥ 0.0.

- bms_comms: bool (closed-loop CAN/RS485 active).

- h_grid: float (daily grid availability window in hours).

- e_bk_kwh: float.

- Validation:

- Raise ValueError if export_approved is True and approved_kw ≤ 0.

- Outputs:

- SettingsCard: {"output_source_priority": str, "charger_source_priority": str, "bulk_chg_v": float, "float_chg_v": float, "low_dc_cutoff_v": float, "back_to_grid_v": float, "back_to_batt_v": float, "max_chg_curr_a": int, "max_ac_chg_curr_a": int, "export_power_limit_w": int, "voltronic_program_map": dict}.

- Checks: C8.1 (Output priority operational fit), C8.2 (Charge current safety envelope vs battery max rating), C8.3 (Low DC cutoff voltage protection margin), C8.4 (Grid reconnection threshold hysteresis delta), C8.5 (Grid export power regulatory limit clamping), C8.6 (Equalization schedule enablement safety for sealed chemistry).

# 4. Test Cases (Task E — 7 Complete Unit Tests)

All unit tests employ the generic baseline 580 W panel:

- Voc = 51.9 V, Vmp = 43.3 V, Isc = 14.2 A, Imp = 13.4 A

- β_Voc = -0.25%/°C, β_Vmp = -0.29%/°C

- Max fuse rating = 30 A, Max system voltage = 1500 V, Panel area = 2.58 m²

- Tolerances: ±1% on floating-point outputs; exact match on integer counts and boolean check evaluations.

## Test Case 1: Lahore Home — 6 kW Hybrid with LFP (Baseline)

| Parameter | Specification & Input Value | Engine Calculated Output | Tolerance / Check ID | Status |
|---|---|---|---|---|
| **Location & Climate** | Lahore (Y=4.45 kWh/kWp/d, T_min=-1 °C, T_max=47 °C) | Temperature range verified | CityData check | PASS |
| **Connected Loads** | Connected 5,960 W, k_c=0.7 on 750W pump | E_day = 23.95 kWh/day | ±0.05 kWh | PASS |
| **Peak & Surge Demand** | Coincident peak analysis | P_peak = 4,172 W, P_surge = 7,397 W | ±1.0% | PASS |
| **Backup Requirement** | Dedicated backup sub-panel, 4.0 h runtime | P_bk = 850 W, E_bk = 3.40 kWh | ±1.0% | PASS |
| **PV Array Sizing** | Target offset = 1.0, k_soil = 0.95 | P_pv = 5.665 kWp → 10 panels (5.80 kWp) | 10 panels exact | PASS |
| **String Architecture** | 6 kW hybrid, 2 MPPTs (120–450 V), start 150 V | 2 strings of 5 panels (1 per MPPT) | 2 strings exact | PASS |
| **String Voc at T_min** | T_cell_cold = -1 °C (ΔT = -26 °C) | Voc_str = 5 × 55.27 V = 276.4 V | C3.1 (≤ 500 V) | PASS |
| **String Vmp at T_max** | T_cell_hot = 47 + 30 = 77 °C (ΔT = +52 °C) | Vmp_str = 5 × 36.77 V = 183.8 V | C3.2 (≥ 120 V) | PASS |
| **Battery Bank** | LFP 51.2 V, 100 Ah (DOD=0.8, η=0.95, k_age=0.8) | E_batt_req = 5.77 kWh → 2 units (10.24 kWh) | 2 units exact | PASS |
| **Discharge C-Rate** | SBU peak discharge at inverter cutoff | I_dis = 91.5 A → 0.46 C (≤ 0.50 C) | C5.1 (≤ 0.50 C) | PASS |
| **LFP Low Temp Check** | Winter ambient drops below 5 °C | T_min = -1 °C ≤ 5 °C | C5.7 (Cold LFP Warn) | SOFT WARN |
| **Hard Safety Checks** | Voltage, current, power envelope checks | All hard safety limits satisfied | C3.1–C3.6, C4.1–C4.3 | PASS |

## Test Case 2: Quetta Shop — 5 kW Three-Phase On-Grid

| Parameter | Specification & Input Value | Engine Calculated Output | Tolerance / Check ID | Status |
|---|---|---|---|---|
| **Location & Climate** | Quetta (Y=5.35 kWh/kWp/d, T_min=-15 °C, T_max=40 °C) | Irradiance and thermal limits loaded | CityData check | PASS |
| **Shop Load Profile** | Commercial day load, E_day = 34.32 kWh/day | Sanctioned Load = 7.0 kW (3-Phase) | Input boundary | PASS |
| **Inverter Selection** | 5 kW 3P Grid-tied (V_dc_max=1100V, MPPT 160–950V) | 5 kW inverter selected, P_pv_max = 7.5 kW | C4.4 (5 kW ≤ 7 kW) | PASS |
| **PV Array Sizing** | Array sized to solar yield at k_soil = 0.95 | P_pv = 6.75 kWp → 12 panels (6.96 kWp) | 12 panels exact | PASS |
| **Cold Voc (-15 °C)** | Voc(-15 °C) = 51.9 × [1 + (-0.0025 × -40)] = 57.09 V | 12 × 57.09 V = 685.1 V | C3.1 (≤ 1067 V limit) | PASS |
| **Hot Vmp (70 °C)** | Vmp(70 °C) = 43.3 × [1 + (-0.0029 × 45)] = 37.65 V | 12 × 37.65 V = 451.8 V | C3.2 (≥ 160 V limit) | PASS |
| **DC/AC Ratio Evaluated** | 12 panels (6.96 kWp) on 5.0 kW AC rating | Ratio = 1.39 > 1.30 threshold | C3.7 (Soft Warning) | SOFT WARN |
| **DC/AC Ratio Option B** | Capped at 11 panels (6.38 kWp) to clear warning | Ratio = 1.28 ≤ 1.30 threshold | C3.7 (Within limits) | PASS |
| **Anti-Islanding Safety** | Statutory requirement on grid-tied inverters | Anti-islanding certification confirmed | C4.6 | PASS |
| **Battery Storage** | Direct grid-tied commercial topology | No battery required | C5.1–C5.7 | SKIPPED |

## Test Case 3: Quetta Home — 24 V Tubular Battery Backup

| Parameter | Specification & Input Value | Engine Calculated Output | Tolerance / Check ID | Status |
|---|---|---|---|---|
| **Location & Room Env** | Quetta indoor unheated room (T_min = -15 °C) | Temperature factor k_temp = 0.85 | Spec adjustment | PASS |
| **Backup Duty Cycle** | Essential loads P_bk = 400 W, runtime = 5.0 h | Total backup energy E_bk = 2.0 kWh | Exact input | PASS |
| **Inverter Selection** | 24 V 3 kW Hybrid (Max charger capacity = 60 A) | Operates in SUB operational mode | Topology check | PASS |
| **Storage Sizing** | 12V 200Ah Lead-Acid (DOD=0.5, η=0.85, k_age=0.8) | E_batt = 2.0 / (0.5×0.95×0.85×0.8×0.85) = 7.28 kWh | C_Ah_req = 303.5 Ah | PASS |
| **Bank Architecture** | Modular arrangement using 12 V blocks | 2S × 2P = 4 batteries (24 V, 400 Ah, 9.6 kWh) | 4 batteries exact | PASS |
| **Discharge Current** | Peak backup demand at 22.0 V cutoff | I_dis = 400 / (22.0 × 0.95) = 19.14 A | C5.1 (0.048 C ≤ 0.20 C) | PASS |
| **Charge Requirement** | Energy replacement within 5 hours | I_ch_need = 2000 / (24 × 0.95 × 0.80 × 5) = 21.93 A | Corrected F5.5 | PASS |
| **Charger Setpoint** | C10 rate limit vs inverter charger hardware | Setpoint = min(0.12 × 400 = 48 A, 60 A) → 40 A | Standard step | PASS |
| **Charging Voltages** | 24 V Flooded Lead-Acid voltage setpoints | Bulk = 28.8 V, Float = 27.2 V, Equalize = 30.0 V | Setpoint matrix | PASS |
| **Switching Thresholds** | Low DC disconnect and utility transfer points | Cutoff = 22.0 V, Back-Grid = 23.6 V, Back-Batt = 26.4 V | Voltage matrix | PASS |

## Test Case 4 (DEMO MOMENT): Quetta Winter Overvoltage Catch & Auto-Fix

| Parameter | Specification & Initial State | Engine Calculated Value | Check ID & Severity | Auto-Fix Remediated State | Final Status |
|---|---|---|---|---|---|
| **Location / Array** | Quetta (-15 °C), 9 × 580 W panels | Voc_stc = 9 × 51.9 = 467.1 V | Uncorrected (25 °C) | Evaluated at STC baseline | APPARENT PASS |
| **Cold Calculation** | ΔT = -15 - 25 = -40 °C | Voc(-15 °C) = 51.9 × 1.10 = 57.09 V | C3.1 (V_dc_max = 500 V) | 9 × 57.09 V = 513.81 V | **HARD FAIL** |
| **Safety Headroom** | 97% limit threshold: 485.0 V | String Voc = 513.81 V | C3.9 (Soft Headroom) | Exceeds margin by 28.81 V | **SOFT FAIL** |
| **Auto-Fix Step 1** | Calculate theoretical maximum N_s | floor(500.0 / 57.09) = 8 panels | Engineering Rule | Caps string at 8 panels | RECONFIGURED |
| **Remediation Path A** | 10 panels = 2 strings of 5 panels | Voc_cold = 5 × 57.09 = 285.45 V | C3.1 (285.45 V ≤ 500 V) | Vmp_hot = 188.25 V ≥ 120 V min | **PASS** |
| **Remediation Path B** | 8 panels = 1 string of 8 panels | Voc_cold = 8 × 57.09 = 456.72 V | C3.1 (456.72 V ≤ 485 V) | Vmp_hot = 301.20 V ≥ 120 V min | **PASS** |
| **Startup Check** | Minimum inverter startup voltage = 150 V | Hot Voc Path A = 224.2 V ≥ 150 V | C3.4 (Startup margin) | Both paths clear cold and hot | **PASS** |

## Test Case 5: Battery Too Small for Night Load (C5.1 / C5.2 / C5.5 Failure)

| Parameter | Specification & Forced State | Engine Calculated Value | Check ID & Severity | Auto-Fix Remediated State | Final Status |
|---|---|---|---|---|---|
| **System Profile** | Lahore Home, 6 kW Hybrid, SBU mode | P_peak = 4,172 W, E_bk = 4.5 kWh | Benchmark load | Sizing baseline | VERIFIED |
| **Minimum Energy** | LFP sizing: E_bk / (DOD × η_inv × η_bat × k_age) | Req: 4.5 / (0.8×0.95×0.97×0.8) = 7.63 kWh | Capacity sizing | Requires 2 modules | DEFICIT |
| **User Override** | Forced parallel strings: forced_n_par = 1 | Installed: 1 × 51.2 V 100 Ah (5.12 kWh) | Operational input | 5.12 kWh < 7.63 kWh | DEFICIT |
| **Discharge Current** | I_dis = 4,172 W / (48.0 V × 0.95) | Continuous draw = 91.49 A | Current calc | 91.49 A continuous | DEFICIT |
| **C-Rate Assessment** | 91.49 A draw on 100 Ah capacity | Effective rate = 0.915 C | C5.1 (Limit: 0.50 C) | 0.915 C > 0.50 C limit | **HARD FAIL** |
| **BMS Peak Rating** | Continuous draw vs pack rating | Pack max continuous = 50 A | C5.2 (BMS capacity) | Overloads cell rating | **HARD FAIL** |
| **Auto-Fix Applied** | Increment string count: N_par = 2 | Capacity = 200 Ah (10.24 kWh) | Pipeline engine | Rate = 91.49 / 200 = 0.457 C | **PASS** |

## Test Case 6: PV Cable Run Fails Voltage Drop (C6.2 Failure & Auto-Fix)

| Parameter | Specification & Initial Sizing | Engine Calculated Value | Check ID & Severity | Auto-Fix Remediated State | Final Status |
|---|---|---|---|---|---|
| **Circuit Geometry** | 1 string of 5 panels (580 W), Imp = 13.4 A | Route distance L = 60 m (one-way) | Installation param | Total loop length = 120 m | VERIFIED |
| **Array Operating V** | STC Vmp = 216.5 V; Hot Vmp = 188.25 V | Resistivity ρ = 0.0225 Ω·mm²/m | Material constant | Copper conductor @ 75 °C | VERIFIED |
| **Initial Conductor** | User forced selection: forced_cable = 4.0 mm² | Loop R = 2 × 60 × 0.0225 / 4.0 = 0.675 Ω | Circuit analysis | ΔV = 13.4 × 0.675 = 9.045 V | CALCULATED |
| **Voltage Drop (STC)** | ΔV% = (9.045 / 216.5) × 100 | Measured: 4.18% drop | C6.2 (Limit: 2.0%) | 4.18% > 2.0% limit | **HARD FAIL** |
| **Voltage Drop (Hot)** | Hot conditions evaluate at Vmp = 188.25 V | Measured: 4.81% drop | C6.2 (Worst case) | Extreme thermal drop | **HARD FAIL** |
| **Conductor Sizing** | A_min = (2 × L × Imp × ρ) / (0.02 × Vmp_stc) | A_min = 36.18 / 4.33 = 8.36 mm² | Engineering math | Selects standard gauge | RECALCULATED |
| **Auto-Fix Applied** | Step up to standard size: **10 mm²** | Loop R = 120 × 0.0225 / 10 = 0.270 Ω | C6.2 (Post-fix) | ΔV% = 1.67% ≤ 2.0% | **PASS** |

## Test Case 7: Export System Exceeds Sanctioned Load & Single-Phase Limit (C2.2 / C4.4 / C4.7 Failure)

| Parameter | Specification & Input State | Engine Evaluated Condition | Check ID & Severity | Regulatory Resolution Options | Final Pipeline Action |
|---|---|---|---|---|---|
| **Utility Interconnect** | Islamabad residence, Single-Phase meter | Sanctioned capacity = 5.0 kW | Utility contract | Interconnect profile loaded | PASS |
| **Demand Profile** | High consumption: E_day = 45.0 kWh/day | Sized Array = 10.0 kW Hybrid System | Sizing engine | Mismatch with service limits | ALERT |
| **Sanctioned Limit** | 10 kW system exceeds sanctioned load | Value: 10.0 kW, Limit: 5.0 kW | C2.2 (Sanctioned Load) | Array generation exceeds contract | **HARD FAIL** |
| **Inverter Export** | 10 kW continuous injection requested | Value: 10.0 kW, Limit: 5.0 kW | C4.4 (Inverter Export) | Export breaches contractual ceiling | **HARD FAIL** |
| **Statutory Phase** | Single-phase DISCO threshold = 5.0 kW | Value: 10.0 kW, Limit: 5.0 kW | C4.7 (Single-Phase Cap) | Single-phase export prohibited > 5 kW | **HARD FAIL** |
| **Pipeline State** | Automated pipeline termination | status: "needs_input" | System exception | Awaiting client reconfiguration | HALTED |
| **Resolution A** | Hardware export clamp | Cap export inverter output at 5.0 kW | Option A | Install 5 kW system with net-billing | PASS |
| **Resolution B** | Zero-export configuration | Switch mode to hybrid zero-export | Option B | 10 kW system active, grid export = 0 W | PASS |
| **Resolution C** | Metering upgrade application | Utility upgrade to 3-Phase ≥ 10 kW | Option C | Extension of sanctioned load verified | PASS |
