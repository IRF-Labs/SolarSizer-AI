# SolarSizer-AI: Sizing Formulas, Engineering Checks and Hybrid Inverter Settings

**Status: DRAFT v0.2, to be frozen as v1.0 before the Friday 18 Dec kickoff.** Author: Engr. Irfan Ullah. Date: 2026-12-17.

Live web verification is still pending. Standards (IEC 62548, IEC 60364-5-52, Voltronic Axpert manuals) and reference Pakistan data are cited as published; any Pakistan market or regulatory figure that needs confirmation before v1.0 is marked **[ASSUMPTION - VERIFY]**.

## Open items before v1.0

1. **City yields:** spot-check the PVOUT values (Quetta ~5.35 kWh/kWp/day annual, ~3.95 winter) on globalsolaratlas.info.
2. **Design T_min / T_max per city:** confirm against PMD normals (Quetta design T_min = -15 C).
3. **DISCO single-phase limit (5 kW) and NEPRA Feb 2026 prosumer rules (export cap, net-billing rate):** confirm with the official documents.
4. **Equipment table:** real datasheets for 580 W panels, 3 inverters (3 kW 24 V hybrid, 6 kW 48 V hybrid, 5 kW 3-phase on-grid) and batteries (51.2 V 100 Ah LFP, 12 V 200 Ah tall tubular).
5. **Battery voltage / SOC settings:** check Section 8 values against the chosen battery and inverter manuals.
6. **Prices:** low and high PKR with source and date for every item (see data/README.md).

# Conventions, Units, and System Defaults

- Base Units: Power in W / kW, Energy in kWh, Voltage in V, Current in A, Temperature in °C, Length in m, Area in mm² or m², Currency in PKR.

- Grid Reference: 230 V single-phase / 400 V three-phase, 50 Hz.

- Rounding Logic: Equipment quantities (panels, batteries, parallel strings) round UP using ceil(). Maximum allowable series panels round DOWN using floor().

- Identifiers: Formulas (F1.1–F8.6) and Validation Checks (C1.1–C8.6) preserve baseline IDs; newly added items use distinct extension IDs.

# 1. Load Analysis

## Formulas

- F1.1a Daily energy from appliance list:
E_day = (1 / 1000) × sum(P_i × n_i × h_i) [kWh/day]

- F1.1b Daily energy from electricity bill:
E_day = E_bill_year / 365 (for net-billing annual energy offset) or E_bill_month / 30 (highest summer billing month for off-grid/backup sizing) [kWh/day]

- F1.2 Peak running power (appliance list mode):
P_peak = max(k_c × sum(P_i × n_i), max_i P_i, sum of the loads that run 24 h, E_day × 1000 / 24, P_bk of a flagged backup set) [W]. The coincidence factor k_c = 0.7 (whole house) diversifies ACROSS loads: the peak is never below one appliance running, the always-on loads, the average power, or a flagged backup set (k_c = 1.0 for dedicated backup sub-panels or user-specified concurrent sets, see F1.4).

- F1.2b [NEW] Fallback peak power (bill-only mode):
P_peak = max(E_day × 1000 / 24, min(P_sanctioned_W, max(1500, (E_day × 1000 / 24) × 3.0))) [W] [ASSUMPTION]. The sanctioned-load cap applies only to grid-connected sites (an off-grid site has no DISCO connection) and never takes the peak below the average power. Triggers advisory check C1.5.

- F1.3 [CORRECTED] Surge power:
P_surge = max(k_c × sum(P_i × n_i) + max_i((k_start,i - k_c) × P_i), P_peak + max_i((k_start,i - 1) × P_i)) [W], evaluated across all inductive loads (the single largest incremental start-up surge; when a floor of F1.2 raised the peak, the starting appliance is already counted at full power and adds (k_start - 1) × P_i).

- k_start reference values [ASSUMPTION]: Resistive loads = 1.0; Inverter-driven AC / BLDC refrigerator / VFD motors = 1.5; Fixed-speed refrigerator / washing machine = 3.0; Fixed-speed compressor AC / bore pumps = 5.0.
- Chat intake default when the customer gives no start-up figure: fixed-speed or non-inverter AC (an AC not stated as an inverter type), water pump or motor 5.0; fridge, freezer, washing machine 3.0 (inverter fridge or VFD pump 1.5); inverter AC (soft start), fans, lights, TV and other loads 1.0.

- F1.4 Backup load and energy:
P_bk = sum(P_j × n_j) [W] for a set the customer flagged for backup (a concurrent set, k_c = 1.0), even when every item is flagged; the house peak P_peak is raised to at least this sum. Only when nothing is flagged (off-grid, or a hybrid list with no item flagged) is the whole list on backup with P_bk = P_peak (the same diversity as the house). Unflagging an item therefore never raises P_bk.
E_bk = (1 / 1000) × sum(P_j × n_j × min(h_j, h_bk)) [kWh]
Fallback if hours per load are omitted: E_bk = P_bk × h_bk × 0.7 / 1000 [kWh] [ASSUMPTION].

## Engineering Checks (Section 1)

- C1.1 (Hard): Every load entry must fulfill P_i > 0, n_i ≥ 1, and 0 ≤ h_i ≤ 24.

- C1.2 (Hard): All loads assigned to backup must be a strict subset of the primary load list.

- C1.3 (Soft): When both appliance schedule and utility bills are provided: |E_day,list - E_day,bill| / E_day,bill ≤ 0.25.

- C1.4 (Soft): Alert if a fixed-speed compressor AC is mapped to battery backup due to high LRA surge and accelerated battery degradation.

- C1.5 [NEW] (Soft): Bill-only mode alert: Peak and surge capacities are estimated using empirical diversity factors; verify heavy continuous loads before final procurement.

- C1.6 [NEW] (Hard): Autonomy period validation: 0 ≤ h_bk ≤ 24 (hybrid configurations) or 0 ≤ h_bk ≤ 72 (off-grid standalone). Off-grid, the battery stores one day's backup energy (at most 24 h) for N_aut = max(2, ceil(h_bk / 24)) nights, and the message and quote say how many nights.

# 2. PV Array and Pakistan City Defaults (Task B)

## City Yield and Design Temperature Table

Note: v0.1 cited Profile Solar figures (e.g., Quetta 6.80 kWh/kWp/day), which represent un-derated Global Tilted Irradiation (GTI). The figures below represent net specific generation PVOUT derived from Global Solar Atlas (incorporating ~14–16% baseline balance-of-system losses) paired with PMD-aligned design ambient temperatures [ASSUMPTION — VERIFY decimals before v1.0]:

| City | Opt Tilt | Y_annual PVOUT (kWh/kWp/day) | Y_winter worst month (kWh/kWp/day) | T_min design (°C) | T_amb,max design (°C) | Notes |
|---|---|---|---|---|---|---|
| Quetta | 28° | 5.35 | 3.95 | -15 | 40 | High altitude (~1,680 m); cold Voc sizing critical; PMD extreme: -18.3 °C |
| Karachi | 24° | 4.90 | 4.15 | 5 | 45 | High humidity and coastal marine salt spray; IEC 61701 salt mist required |
| Hyderabad | 24° | 5.05 | 4.10 | 3 | 47 | High ambient thermal envelope; significant hot-weather Vmp derating |
| Peshawar | 30° | 4.60 | 3.10 | -2 | 47 | Winter valley fog/radiation haze; PMD extreme: -3.9 °C |
| Multan | 28° | 4.70 | 3.05 | -1 | 49 | Extreme summer dry heat (record ~50 °C); severe high-temp Vmp contraction |
| Islamabad / Rawalpindi | 30° | 4.55 | 3.10 | -3 | 46 | Winter radiation frost and monsoon cloud cover; PMD extreme: -3.9 °C |
| Lahore | 28° | 4.45 | 2.80 | -1 | 47 | Severe late-autumn/winter particulate smog (Nov–Jan) suppresses yield |
| Faisalabad | 28° | 4.55 | 2.90 | -1 | 47 | Industrial basin haze and winter fog regime comparable to Lahore |

The values the engine uses are the city table in app.py: checked against PVGIS v5.3 (14 % loss, optimal tilt) so that Y_annual × 0.95 is within 5 % of the PVGIS annual mean and Y_winter × 0.95 does not exceed the PVGIS worst month (Karachi 3.56 and Hyderabad 3.86, monsoon months). Hyderabad 4.79 / 3.86 kWh/kWp/day, 4 / 48 °C; Faisalabad 4.55 / 3.20, 0 / 48 °C (temperatures from the engineering workbook). Karachi designs carry a required note: panels certified for salt mist (IEC 61701) and corrosion-protected structure.

## Typical 2026 Pakistan Solar Module Baselines (Task B)

Representative class baselines widely distributed across Pakistan [ASSUMPTION — replace with Rizwan's component table]:

| Module Class / Technology | Voc (STC) | Vmp (STC) | Isc (STC) | Imp (STC) | β_Voc (%/°C) | β_Vmp (%/°C) | Overcurrent Rating | Max System V | Dimensions / Area |
|---|---|---|---|---|---|---|---|---|---|
| 550 W Mono PERC | 49.8 V | 41.9 V | 14.0 A | 13.1 A | -0.27 | -0.34 | 25 A | 1500 V | ~2.58 m² |
| 580–585 W N-Type TOPCon | 51.9 V | 43.3 V | 14.2 A | 13.4 A | -0.25 | -0.29 | 30 A | 1500 V | ~2.58 m² |
| 610–620 W Bifacial TOPCon | 52.5 V | 44.0 V | 14.8 A | 14.0 A | -0.25 | -0.29 | 30 A | 1500 V | ~2.70 m² (k_bif = 1.10) |

## Formulas (Section 2)

- F2.1 [CORRECTED] Energy generation target E_target:

- On-grid or Hybrid with export: E_target = f_off × E_day (standard f_off = 1.0, must be > 0), evaluated against Y_annual.

- Zero export on a grid-tied system (on-grid or hybrid): surplus solar is curtailed, so the array is sized for the energy the site uses on an average day (the same balance as F7.2): E_target = f_off × max(f_day × E_day + shift / η_batt,rt, floor), evaluated against Y_annual. shift = min(one usable cycle of the installed battery E_batt,real × DoD × η_dis × η_inv, (1 − f_day) × E_day) when the battery is cycled every day (SBU or off-grid), 0 when it is kept full for outages (SUB). A battery design keeps floor = min(f_day × E_day + E_bk / η_batt,rt, (E_day − E_bk) + E_bk / η_batt,rt), so a battery emptied by an outage is recharged by the next day's sun; without a battery floor = f_day × E_day. The pipeline sizes the battery once, then re-sizes the array with that battery's real shift.

- Off-grid standalone: E_target = (E_daytime + E_night / η_batt,rt) × k_offgrid, evaluated against Y_winter, where k_offgrid = 1.20 [ASSUMPTION: daily recharge headroom; autonomy days N_aut are handled separately in F5.1].

- Round-trip battery efficiency η_batt,rt: the battery datasheet value; default 0.92 for LiFePO4, 0.80 for lead-acid.

- F2.2 Array nameplate capacity:
P_pv = E_target / (Y_city × k_soil) [kWp], with k_soil = 0.95 (soiling derate applied on GSA PVOUT to account for local particulate settlement).

- F2.2b Array sizing from raw irradiation (fallback if raw GTI is provided):
P_pv = E_target / (GTI × PR) [kWp], using Performance Ratio PR ≈ 0.77.

- F2.3 Module count and realized array capacity:
N_mod = ceil((1000 × P_pv) / P_mod)
P_pv,real = (N_mod × P_mod) / 1000 [kWp]
(Post string-configuration, N_mod is updated to N_s × N_strings).

- F2.4 Annual generation yield:
E_yr,1 = 365 × P_pv,real × Y_city × k_soil [kWh/year]
E_yr,n = E_yr,1 × (1 - d)^(n - 1), where linear annual degradation d = 0.005 (0.5%/year).

- F2.5 Array gross footprint:
A_need = k × N_mod × A_mod [m²]. k = an explicit k_tilt when given (e.g. 1.05 for flush-mounted pitched sheds); else the city's row-spacing factor k_area = cos(tilt) + sin(tilt) / tan(winter-noon sun elevation) at the yield tilt; else 1.20 [ASSUMPTION].

## Engineering Checks (Section 2)

- C2.1 (Hard, when A_roof is defined): A_need ≤ A_roof.

- C2.2 (Hard, when exporting to grid): P_inv,ac ≤ P_sanctioned (Complies with NEPRA Feb 2026 Prosumer Regulations capping export inverter AC rating at 1.0× sanctioned load [VERIFY exact gazette wording]).

- C2.3 (Soft for net billing; info off-grid and for zero export): Generation-to-load sanity boundary: 0.8 ≤ E_yr,1 / (365 × E_day) ≤ 1.3. Off-grid arrays are sized on winter yield (a surplus over the year is expected); zero-export arrays are sized for the energy used on site (F2.1), not the whole load.

- C2.4 (Hard off-grid; info otherwise): Off-grid winter energy balance: P_pv,real (as strung) × Y_winter × k_soil ≥ E_target / 1.20 (the day's need without headroom). When strings or the inverter's PV input cap the array below it, the advice names the array the load needs.

# 3. String Sizing and MPPT Checks

## Formulas

- F3.1 Sub-zero / cold-morning open-circuit voltage:
V_oc,max = V_oc × [1 + (β_Voc / 100) × (T_min - 25)] [V]
Fallback if β_Voc is unavailable: 1.20 × V_oc (per IEC 62548 conservative default).

- F3.2 Maximum modules per series string:
N_s,max = floor(min(V_dc,max, V_sys,mod) / V_oc,max)

- F3.3 Peak summer cell temperature and hot operating voltages:
T_cell,max = T_amb,max + 30 [°C]
V_mp,hot = V_mp × [1 + (β_Vmp / 100) × (T_cell,max - 25)] [V]
V_oc,hot = V_oc × [1 + (β_Voc / 100) × (T_cell,max - 25)] [V]
(If temperature coefficient β_Vmp is not given, substitute power coefficient γ_Pmax).

- F3.4 [CORRECTED] Minimum modules per series string:
N_s,min = max(ceil(V_mppt,min / V_mp,hot), ceil(V_start / V_oc,hot))
(Correction applied: Inverter wake-up V_start occurs under open-circuit status V_oc,hot prior to MPPT firing, whereas continuous low-voltage tracking depends on V_mp,hot).

- F3.5 Cold-weather Vmp tracking upper ceiling check:
V_mp,cold = V_mp × [1 + (β_Vmp / 100) × (T_min + 10 - 25)] [V]
Target condition: N_s × V_mp,cold ≤ V_mppt,max.

- F3.6 String sizing optimization:
Select the highest integer N_s within [N_s,min, N_s,max] that satisfies the cold safety margin N_s × V_oc,max ≤ 0.97 × V_dc,max while evenly partitioning N_mod across available tracking channels (adjusting N_mod upward if necessary). If N_s,min > N_s,max, module and inverter are electro-mechanically incompatible.

- F3.7 Parallel stringing per MPPT channel:
N_p,mppt = floor(I_sc,max / (1.25 × I_sc × k_bif))
N_strings = ceil(N_mod / N_s) ≤ n_mppt × N_p,mppt
where k_bif = 1.10 for bifacial modules on light reflective roofs, 1.00 for monofacial modules.

- F3.8 Array oversizing (DC/AC) ratio:
R_dc_ac = P_pv,real / P_inv,ac

## Engineering Checks (Section 3)

- C3.1 (Hard): Cold string Voc ceiling: N_s × V_oc,max ≤ min(V_dc,max, V_sys,mod).

- C3.2 (Hard): Hot operating Vmp floor: N_s × V_mp,hot ≥ V_mppt,min.

- C3.3 (Soft): Cold operating Vmp ceiling: N_s × V_mp,cold ≤ V_mppt,max.

- C3.4 (Hard): Maximum short-circuit current input: N_p × 1.25 × I_sc × k_bif ≤ I_sc,max (per MPPT).

- C3.5 (Soft): Full power tracking current limit: N_p × Imp × k_bif ≤ I_mppt,max (current above threshold is clipped).

- C3.6 (Hard): Realized DC array capacity: P_pv,real ≤ P_pv,max.

- C3.7 (Soft): DC/AC oversizing ratio sanity: 0.9 ≤ R_dc_ac ≤ 1.3.

- C3.8 (Hard): Homogeneity: Parallel strings connected to the same MPPT must have identical N_s, identical panel models, and identical azimuth/tilt.

- C3.9 [NEW] (Soft): Cold Voc 3% buffer warning: N_s × V_oc,max ≤ 0.97 × V_dc,max.

- C3.10 [NEW] (Hard): Summer inverter wake-up verification: N_s × V_oc,hot ≥ V_start.

# 4. Inverter Selection

## Formulas & Selection Criteria

- F4.1 Architecture selection logic:

- Grid-Tied (String): Grid available, zero backup required, lowest Capex. Mandatory disclaimer: Anti-islanding protection completely isolates system during utility blackouts (zero power output).

- Hybrid (Export Enabled): Grid available, backup required, sanctioned load supports net billing.

- Hybrid (Zero Export): Grid available, backup required, unapproved net billing / manual export ban (requires CT clamp).

- Off-Grid Standalone: Remote application without stable utility infrastructure.

- F4.2 [CORRECTED] Continuous AC power rating:
P_inv ≥ max(k_inv × P_peak,served, P_pv,real / 1.3) [W], with inverter safety factor k_inv = 1.25. If inverter is rated in VA, S_inv ≥ (k_inv × P_peak,served) / pf [VA] (design power factor pf = 0.8). For strictly on-grid typologies without backup loads, P_peak,served = 0 (checks C4.1 and C4.2 bypassed).

- F4.3 Surge overload capability:
S_surge,inv ≥ P_surge,served (evaluate matching units: W to W, or divide P_surge,served by 0.8 if inverter surge capacity is expressed in VA).

- F4.4 Phase topography and DISCO constraints:
Single-phase 230 V systems permitted up to the utility threshold: ≤ 5 kW across Pakistan DISCOs (LESCO, IESCO, MEPCO, QESCO, KE) [ASSUMPTION — VERIFY per local utility]. Installations > 5 kW, 3-phase services, or facilities containing 3-phase motors strictly mandate 400 V 3-phase inverters.

- F4.5 DC bus battery architecture:
P_inv ≤ 1.5 kW: 12 V bus; 1.5 kW < P_inv ≤ 4.0 kW: 24 V bus; P_inv > 4.0 kW: 48 V bus (nominal 51.2 V LFP) or high-voltage (HV) series architecture.

- F4.6 Selection order: the smallest unit of the site's phase that carries 1.25 × P_peak,served and the surge, takes the array (P_pv,max) with DC/AC ≤ 1.3 and whose bus the battery fits (F5.3); then the same without the DC/AC limit; then the other phase (C4.8 then fails) with the same load, surge and bus limits; when no unit takes the array, the unit that carries the load with the most PV input (C4.3 states the array the load needs). Net billing never selects an inverter that cannot feed the grid (Axpert VM II / MKS II class); when only such units are listed the design asks for a choice. A hard failure that depends on the chosen unit (C2.1, C2.4, C3.2, C3.4, C3.10, C4.8, C6.2) makes the pipeline try the next suitable model of the site's phase; the attempt with the fewest hard failures is the one returned.

## Engineering Checks (Section 4)

- C4.1 (Hard): Continuous power rating: P_inv ≥ 1.25 × P_peak,served (hybrid/off-grid modes).

- C4.2 (Hard): Surge overload rating: S_surge,inv ≥ P_surge,served.

- C4.3 (Hard): Realized array capacity: P_pv,real ≤ P_pv,max.

- C4.4 (Hard): Export compliance: P_inv ≤ P_sanctioned during net-billing operations.

- C4.5 (Hard): Operational fit: Inverter topology must support emergency backup whenever backup loads are defined, and feed the grid when net billing is requested.

- C4.6 (Hard): Voltage matching: the inverter bus is a 12 / 24 / 48 V battery bus and the battery fits it as a whole number of units in series (F5.3).

- C4.7 [NEW] (Hard when exporting / net billing; Soft for zero export; N/A off-grid): Utility single-phase compliance: If single-phase grid connection is selected and P_inv > disco_1ph_limit_kW (5 kW), an exporting design is rejected with instruction to cap inverter at 5 kW or request utility meter conversion to 3-phase 400 V; a zero-export design gets a warning to confirm the sanctioned load / connection with the DISCO.

# 5. Battery Sizing & Pakistan Chemistry Defaults (Task B)

## Chemistry Defaults Table

| Technology / Chemistry Class | Usable DoD | Discharge Efficiency η_dis | Round-Trip Efficiency η_rt | Aging Factor k_age | Temp Factor k_temp | Continuous Discharge Limit | Recommended Charge Limit | Nominal Cycle Life |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| LiFePO4 (LFP) (12.8V / 25.6V / 51.2V) | 0.80 (0.90 BMS) | 0.97 | 0.92 | 0.80 | 1.00 (indoor >10 °C) | 0.5C default (up to 1.0C BMS) | 0.2C to 0.5C (BMS max) | 4,000–6,000 cycles (80% DoD) |
| Tall Tubular Flooded Lead-Acid | 0.50 | 0.85 | 0.80 | 0.80 | 0.85 (indoor <10 °C) | 0.20 C10 | 0.10 to 0.15 C10 (0.10 C10 default) | 1,200–1,500 cycles (50% DoD) |
| Valve Regulated AGM / Gel | 0.50 | 0.85 | 0.80 | 0.80 | 0.85 (indoor <10 °C) | 0.20 C10 | 0.15 to 0.20 C10 (0.15 C10) | 500–800 cycles (50% DoD) |

## Formulas (Section 5)

- F5.1 Nameplate bank energy capacity:
E_batt = (E_bk × N_aut) / (DoD × η_inv × η_dis × k_age × k_temp) [kWh]
(Autonomy nights N_aut = 1 for grid-tied hybrid topologies; off-grid N_aut = max(2, ceil(h_bk / 24))).

- F5.2 Nominal capacity in Ampere-hours:
C_Ah = (1000 × E_batt) / V_bank [Ah], with V_bank = N_series × V_unit (the bank's nominal voltage).

- F5.3 Modular bank topology:
N_series = round(V_bus / V_unit), accepted when the ratio is within 0.1 of a whole number. Lead-acid: V_bus = the inverter bus (48 V bus = 4 × 12 V blocks or 24 × 2 V cells). LFP is counted per 3.2 V cell: V_bus = v_sys × 16 / 15 (a 48 V-class bus is 51.2 V nominal), so 12.8 / 25.6 / 51.2 V packs sit 4 / 2 / 1 in series on 48 V, a 15S 48.0 V pack 1 in series, and 12.8 V packs 2 in series on 24 V. A battery that fits no whole number is a C4.6 failure (no bank is sized).
N_par = max(ceil(C_Ah / C_unit), ceil(I_dis / (C-rate limit × C_unit)), ceil(I_dis / BMS limit per unit)) (one pass)
N_units = N_series × N_par

- F5.4 Peak discharge current draw:
I_dis = P_served / (V_batt,min × η_inv) [A], P_served = the load the inverter was selected to serve (SUB and SBU both put it on the battery during an outage). V_batt,min = the programmed low-DC cutoff (Prog 29): LFP 3.0 V/cell, flooded tubular 11.5 V and AGM/GEL 11.0 V per 12 V block. LFP continuous discharge: 0.5 C by default; a datasheet BMS rating lifts it to min(1.0 C, BMS A / C_unit) when the datasheet gives no C-rate.

- F5.5 [CORRECTED] Required and configured charge current:
I_ch,need = (1000 × E_bk) / (V_sys × η_inv × η_batt,rt × h_charge) [A]
(Assuming design solar window h_charge = 5 h [ASSUMPTION]; inverter setting programmed as I_ch,set = min(I_ch,batt, I_ch,inv)).

## Engineering Checks (Section 5)

- C5.1 (Hard): Kinetic discharge limit: I_dis / C_Ah_real ≤ max allowable continuous C-rate for chemistry.

- C5.2 (Hard): BMS current limit: I_dis ≤ BMS continuous discharge threshold (LFP systems).

- C5.3 (Soft): String balancing: N_par ≤ 3 for flooded lead-acid banks to prevent inter-string current circulation imbalances.

- C5.4 (Soft): Recovery speed: I_ch,need ≤ the charge current the settings card programs (e.g. Prog 02 in 10 A steps) to ensure daily recharge within the sunlight window.

- C5.5 (Soft): Daily replenishment energy: grid-tied designs use the same average-day balance as F2.1 / F7.2: E_generation − f_day × E_day ≥ E_bk / η_batt,rt. Off-grid: E_generation (winter yield) − (E_day − E_bk) ≥ E_bk / (η_inv × η_batt,rt).

- C5.6 (Hard): Cell symmetry and energy reserve: all storage blocks share manufacturer, model, Ah rating and batch, and the installed E_batt,real ≥ E_batt (unrounded).

- C5.7 [NEW] (Soft — Critical Safety): Low-temperature LFP protection: If chemistry is LFP and regional T_min ≤ 5 °C (e.g., Quetta, Islamabad, Peshawar), mandate that LFP cells must never be charged below 0 °C. Storage must be installed in a conditioned space (>5 °C) or equipped with low-temperature charge cutoff/internal heating jackets.

# 6. Cables and Protection

## Formulas & Sizing Methodology

- F6.1 [CORRECTED] Base circuit design currents (I_B):

- PV String: I_B = 1.25 × I_sc × k_bif

- Combined PV Array: I_B = 1.25 × I_sc × k_bif × N_p

- Battery to Inverter: I_B = 1.25 × max(I_dis_at_Pinv, I_ch,set), where I_dis_at_Pinv = P_inv / (V_batt,min × η_inv)

- AC Single-Phase: I_B = 1.25 × I_ac,max (per datasheet), else 1.25 × P_inv / (230 × pf_ac) (pf_ac = 1.0 on-grid, 0.8 hybrid backup)

- AC Three-Phase: I_B = 1.25 × I_ac,max (per datasheet), else 1.25 × P_inv / (√3 × 400 × pf_ac)

- F6.2 Cross-sectional area by voltage drop:

- A_DC = (2 × L × I × ρ) / ((VD / 100) × V) [mm²]

- A_AC,1ph = (2 × L × I × ρ) / ((VD / 100) × 230) [mm²]

- A_AC,3ph = (√3 × L × I × ρ) / ((VD / 100) × 400) [mm²]

- Conductor resistivity ρ = 0.0225 Ω·mm²/m (electrolytic copper at 70 °C running equilibrium).

- Design voltage drop limits: DC solar strings ≤ 2.0%, DC battery connection ≤ 1.0%, AC mains/sub-panel circuits ≤ 3.0%.

## 6.3 Conductor Ampacity Table (IEC 60364-5-52 Reference Method C)

Copper conductors, 2 loaded cores. Ambient deratings and grouping factors applied [CLOSED OPEN ITEM #6]:

| Conductor Size (mm²) | PVC 70 °C (30 °C Base) | PVC Derated (45 °C Ambient, ×0.79) | XLPE / H1Z2Z2-K (30 °C Base) | XLPE Derated (45 °C Ambient, ×0.87) | Roof Array PV Cable (60 °C Ambient, ×0.82) |
|---|---|---|---|---|---|
| 1.5 | 19.5 A | 15.4 A | 24.0 A | 20.9 A | — (min string wire: 4 mm²) |
| 2.5 | 27.0 A | 21.3 A | 33.0 A | 28.7 A | — |
| 4.0 | 36.0 A | 28.4 A | 45.0 A | 39.2 A | 44.0 A (free air / conduit) |
| 6.0 | 46.0 A | 36.3 A | 58.0 A | 50.5 A | 57.0 A |
| 10.0 | 63.0 A | 49.8 A | 80.0 A | 69.6 A | 78.0 A |
| 16.0 | 85.0 A | 67.2 A | 107.0 A | 93.1 A | — |
| 25.0 | 112.0 A | 88.5 A | 138.0 A | 120.1 A | — |
| 35.0 | 138.0 A | 109.0 A | 171.0 A | 148.8 A | — |
| 50.0 | 168.0 A | 132.7 A | 209.0 A | 181.8 A | — |
| 70.0 | 213.0 A | 168.3 A | 269.0 A | 234.0 A | — |
| 95.0 | 258.0 A | 203.8 A | 328.0 A | 285.4 A | — |

- Grouping derate factor k_group: 1.00 for isolated single circuit; 0.80 for 2 to 3 bundled circuits in shared containment.

- Effective ampacity formula: I_z = I_z,table × k_temp × k_group ≥ I_B.

- F6.4 Overcurrent string fusing (IEC 62548):
String fuses required on both positive and negative poles whenever: (N_p - 1) × 1.25 × I_sc > I_fuse,mod.
(Engineering notice: For modern 580W+ modules with Isc ≈ 14.2 A and a 30 A fuse ceiling, overcurrent protection is required whenever N_p ≥ 3).
Fuse selection: 1.5 × I_sc ≤ I_n,fuse ≤ min(2.4 × I_sc, I_fuse,mod), with voltage rating U_fuse ≥ N_s × V_oc,max using specialized gPV DC fuses.

- F6.5 Switching, isolation, and residual current protection:

- DC Disconnect: one 2-pole DC rotary isolator (or DC MCB) per active MPPT input (all live conductors of every input isolated; one 2-pole switch must not join two inputs), rated I_isolator ≥ 1.25 × I_sc × N_p and U_e ≥ N_s × V_oc,max.

- Battery Storage Circuit: High-rupture DC fuse link (NH00/gS) or DC MCCB sized for continuous I_B with minimum breaking capacity matching bank short-circuit capability (≥ 10 kA flooded, ≥ 20–25 kA LFP).

- AC Output Protection: 2-Pole (1-phase) or 4-Pole (3-phase) Type C MCB sized to conductor ampacity.

- Earth Leakage (IEC 60364-7-712): inverter AC feeder Type B RCD, 100–300 mA (a transformerless inverter can leak smooth DC fault current that blinds a Type A device; PV array leakage capacitance trips 30 mA). Type A is acceptable only if the inverter has a certified IEC 62109-2 RCMU. 30 mA Type A on socket and load circuits.

- F6.6 Surge Protection Devices (SPD):

- DC Array Side: one Type 2 DC SPD per active MPPT input with U_cpv ≥ 1.1 × N_s × V_oc,max, in a standard PV class of 600 / 1000 / 1500 V DC (located adjacent to inverter; secondary array-mounted unit required if cable run > 10 m).

- AC Grid / Backup Side: Type 2 AC SPD with U_c ≥ 275 V (single-phase) or U_c ≥ 440 V (three-phase).

## Engineering Checks (Section 6)

- C6.1 (Hard): Conductor thermal coordination: I_B ≤ I_n ≤ I_z across all operational segments.

- C6.2 (Hard): Voltage drop limits: PV DC ≤ 2.0%, Battery DC ≤ 1.0%, AC circuits ≤ 3.0%.

- C6.3 (Hard): Component DC rating: all disconnects, gPV fuses and SPDs carry explicit DC certifications in a standard class (600 / 1000 / 1500 V) at U ≥ 1.1 × N_s × V_oc,max (cold).

- C6.4 (Hard, if fusing triggered): 1.5 × I_sc ≤ I_n,fuse ≤ min(2.4 × I_sc, I_fuse,mod).

- C6.5 (Hard): DC battery conductor cross-section must be greater than or equal to the inverter manual's minimum terminal spec.

- C6.6 (Info / Site Check): Equipment grounding: Module frames, mounting racks, and surge suppressors must bond to an independent earth electrode (soil resistance verified < 5 Ω).

- C6.7 [NEW] (Hard): Dedicated solar conductor: Field PV DC wiring must use dedicated dual-insulated cross-linked copper wire ≥ 4 mm² (H1Z2Z2-K / PV1-F).

# 7. Cost, Net Billing (2026), and Payback

## Pakistan Net Billing Regulatory Context (Task B)

Under NEPRA's Prosumer Regulations (effective February 2026, replacing the 2015 net-metering framework), new distributed solar generators operate under a net-billing settlement regime. Exported kilowatt-hours are credited at the National Average Energy Purchase Price (EPP, referenced at ~PKR 8.13/kWh in early 2026 drafts) rather than the retail import rate (~PKR 19–22/kWh under prior policies). SolarSizer AI must state this distinction clearly and utilize authentic 2026 buyback tariffs [ASSUMPTION — VERIFY current NEPRA gazette notification]. Grid retail electricity import tariffs (T_imp) span ~PKR 40–65/kWh across residential slab structures (300 to 700+ units, inclusive of FC surcharges, quarterly adjustments, and taxes). System economics must evaluate user-specific tariff rates.

## Formulas

- F7.1 Capital expenditure (Capex):
C_cap = (N_mod × p_mod) + p_inv + (N_units × p_batt) + (P_pv,real × p_struct) + p_BOS + p_labour + p_meter
(Unit costs populated from localized price sheets, tagged with date and variance bounds).

- F7.2 Self-consumption by an average-day energy balance (grid modes; net billing and zero export use the same self-use):
G = E_yr,n / 365; direct = min(G, f_day × E_day) with f_day = 0.40 (home) / 0.70 (commercial);
shift = min(E_batt,real × DoD × η_dis × η_inv, (1 − f_day) × E_day, (G − direct) × η_rt) (0 without a battery);
E_self = 365 × (direct + shift); E_exp = 365 × (G − direct − shift / η_rt) for net billing, 0 for zero export (curtailed).
Reported share s = E_self / E_yr (share of generation used on site). When E_day is unknown, fixed shares apply:
home 0.40 (no storage), 0.45 (lead-acid), 0.70 (LFP); commercial 0.70 (no storage), 0.85 (storage).
Off-grid: savings energy = min(E_yr,n, 365 × min(E_day, f_day × E_day + one usable battery cycle)); reported share = that / annual load.
The battery shifts energy only when the settings card cycles it every day: SBU (LFP, minimise bill) or off-grid. Under SUB (lead-acid on a grid-tied system, LFP for maximum backup) the battery stays full for outages and shift = 0. η_rt is the battery datasheet value. This flag is part of the Stage 7 inputs, so quote re-pricing gives the same savings.

- F7.3 Annual economic savings (Year n), nominal PKR:
S_n = E_self,n × T_imp × (1 + e)^(n − 1) + E_exp,n × T_exp + S_gen − C_O&M × (1 + e)^(n − 1)
E_yr,n degrades 0.5 %/year. The export rate is regulated and kept flat. Savings assume a flat import rate (real bills are slab-based; stated as tariff_note).

- Default annual operations & maintenance cost C_O&M = max(12000, om_rate × (C_cap − net meter)) PKR/year, om_rate = 0.01.

- Grid retail tariff escalation rate e = 0.05 (5.0%/year baseline) [ASSUMPTION]; e, om_rate and the NPV discount rate (0.12) are pipeline inputs.

- S_gen represents secondary fossil fuel savings (diesel/petrol generator displacement during outages).

- F7.4 Simple payback period:
PB_flat = PB_simple = C_cap / S_1 [years] (computed only where first-year savings S_1 > 0).

- F7.5 Lifecycle payback and asset replacement:
Net cashflow CF_n = S_n − C_replacement,n × (1 + e)^(n − 1). PB_escalated = the fractional year where sum(CF_k) last
crosses C_cap (a replacement that pulls the total back under C_cap moves the payback later); PB_lifetime = that whole year.
NPV_25 = −C_cap + sum(CF_n / (1 + d)^n). IRR = the unique rate r ≥ 0 with NPV(r) = 0 for (−C_cap, CF_1..CF_25): uniqueness from one sign change of the cashflow or of the cumulative cashflow, otherwise a scan of NPV over 0–1000 %/yr; NPV(0) = 0 gives 0 %; no root or several roots give no IRR.
- Quote payback text: simple and escalated figures low–high; when the simple payback is over 25 years but the escalated one is within them, the escalated figure is shown with "simple payback over 25 years".

- Replacement schedule: Flooded tubular lead-acid batteries every 4 years; LiFePO4 modules at Years 10 and 20; hybrid inverters at Years 11 and 22; Photovoltaic modules rated for a 25-year linear performance life.

## Engineering Checks (Section 7)

- C7.1 (Hard): Component line-item validation: All unit costs must be populated with values > 0. Seller custom prices must be finite numbers above 0 (otherwise the quote names the line instead of printing a total).

- C7.2 (Hard): Tariff bounds check: T_imp > 0; for net billing also 0 ≤ T_exp ≤ T_imp (the export rate is not used otherwise).

- C7.3 (Soft): Economic viability warning: Flag system proposal if PB_simple ≥ 25 years.

- C7.4 (Info / Metadata): Equipment price baseline date must appear explicitly on generated outputs.

- C7.5 [NEW] (Hard): Net annual savings check: S_1 must be strictly greater than 0 to evaluate payback projections.

# 8. Final Hybrid Inverter Settings (Task C)

Mandatory Engineering Disclaimer: All recommended inverter and charger values represent design baselines. Installers must cross-reference settings with physical manufacturer datasheets and equipment nameplates prior to commissioning.

## 8.1 Operational Priorities & Export Configuration

| Application Use Case | Inverter Output Priority (Prog 01) | AC Charger Priority (Prog 16) | Grid Export Functionality | Operational Rationale |
|---|---|---|---|---|
| 1. Backup Priority (Weak grid, load-shedding zones, lead-acid or standby LFP) | SUB (Solar -> Utility -> Battery) [general default, check the manual] | SNU (Solar + Utility simultaneous) if outages are severe, else CSO (Solar First) [from Voltronic Axpert manual] | Disabled (0 kW cap, anti-backfeed CT enabled) pending DISCO approval [general default, check the manual] | Minimizes battery degradation; preserves 100% capacity in reserve for utility failures. |
| 2. Bill Optimization (Net billing active, daily LFP cycle regime) | SBU (Solar -> Battery -> Utility) [from Voltronic Axpert manual] | CSO (Solar First) or OSO (Only Solar if irradiance is reliable) [from Voltronic Axpert manual] | Enabled up to min(P_inv, approved net-metering capacity) post-interconnection [general default, check the manual] | Maximizes local consumption of solar and battery discharge during peak evening tariff windows. |
| 3. High Export Mode (Reliable grid, daytime energy generation focus) | SUB or Dedicated Grid-Tie Mode [from Voltronic Axpert manual] | CSO (Solar First) [from Voltronic Axpert manual] | Enabled up to min(P_inv, approved net-metering capacity) post-interconnection [general default, check the manual] | Directs excess PV energy to the public network after supplying immediate house loads. |

## 8.2 Battery Chemistry Parameter Matrices

### LiFePO4 (LFP) Parameter Settings

Applies to standard series configurations: 4S (12.8 V), 8S (25.6 V), and 16S (51.2 V):

| Parameter Function | Axpert Prog # | 12.8 V Bank (4S) | 25.6 V Bank (8S) | 51.2 V Bank (16S) | Source Reference / Engineering Notes |
|---|---|---|---|---|---|
| Bulk / Absorption Voltage | Prog 26 | 14.0 V | 28.0 V | 56.0 V | [general default, check the manual — conservative 3.50 V/cell vs PowMr 56.8–58.4 V range] |
| Floating Charge Voltage | Prog 27 | 13.5 V | 27.0 V | 54.0 V | [from PowMr LFP guide] (3.375 V/cell resting float) |
| Low-Voltage Cut-Off | Prog 29 | 12.0 V | 24.0 V | 48.0 V | [from PowMr LFP guide — 3.00 V/cell] |
| Switch Back to Grid (SBU) | Prog 12 | 12.5 V | 25.0 V | 50.0 V | [general default, check the manual] (~15–20% residual SOC); Voltronic card: highest option (51 V on 48 V) for the largest load-shedding reserve, approximate without BMS comms |
| Switch Back to Battery | Prog 13 | 13.25 V | 26.5 V | 53.0 V | [general default, check the manual] (~75–80% recovery SOC) |
| Equalization Charge | Prog 30 | Disabled | Disabled | Disabled | [general default, check the manual — NEVER equalize LFP] |
| Max Charging Current | Prog 02 | min(0.5C, BMS, Inv) | min(0.5C, BMS, Inv) | min(0.5C, BMS, Inv) | [general default, check the manual] (0.2C–0.5C recommended) |

- Closed-Loop BMS Protocol Mode (CAN / RS485 communication via Prog 05 = LIB / PYL / BMS): Overrides voltage switching with direct state-of-charge tracking: Low-Voltage Cut-Off SOC = 10–15%; Back-to-Grid SOC = 20–25%; Back-to-Battery SOC = 80% [general default, check the manual].

### Tall Tubular Flooded Lead-Acid Parameter Settings

Applies to deep-cycle tubular flooded banks (e.g., Osaka, Phoenix, Exide Pakistan):

| Parameter Function | Axpert Prog # | 12 V Bank | 24 V Bank | 48 V Bank | Source Reference / Engineering Notes |
|---|---|---|---|---|---|
| Bulk / Absorption Voltage | Prog 26 | 14.4 V | 28.8 V | 57.6 V | [from Voltronic Axpert manual (FLD preset)] (2.40 V/cell) |
| Floating Charge Voltage | Prog 27 | 13.6 V | 27.2 V | 54.4 V | [general default, check the manual] (2.26 V/cell) |
| Low-Voltage Cut-Off | Prog 29 | 11.5 V | 23.0 V | 46.0 V | [general default, check the manual — 11.5 V per 12 V block protects flooded tubular cycle life] |
| Switch Back to Grid (SBU / solar first) | Prog 12 | 11.8 V | 24.0 V | 48.0 V | [general default, check the manual] (~40–50% reserve level); at least 2 V above Prog 29 on 48 V (1 V on 24 V), so the low-battery warning does not trip first: 48 V on 48 V, 24 V on 24 V |
| Switch Back to Battery | Prog 13 | 13.2 V | 26.5 V | 53.0 V | [general default, check the manual] (Full float recharge); Voltronic card: rounded up to a settable step (53 V on 48 V) |
| Equalization Voltage | Prog 31 | 15.0 V | 30.0 V | 60.0 V | [general default, check the manual] (2.50 V/cell) |
| Equalization Time | Prog 33 | 60 min | 60 min | 60 min | [from Voltronic Axpert manual] |
| Equalization Timeout | Prog 34 | 120 min | 120 min | 120 min | [from Voltronic Axpert manual] |
| Equalization Interval | Prog 35 | 30 days | 30 days | 30 days | [from Voltronic Axpert manual] (Monthly maintenance); Axpert MKS 1-5 kVA has no Prog 30-35: equalize manually |
| Max Charging Current | Prog 02 | min(0.10 C10, Inv) | min(0.10 C10, Inv) | min(0.10 C10, Inv) | [general default, check the manual] (Range: 0.10–0.15 C10); Voltronic card: 10 A step at or below the limit |

- Unmonitored Low-Temperature Compensation (absence of external remote probe, e.g., Quetta winters): Manually offset bulk and float thresholds upward by +0.03 V per 12 V block for each °C ambient falls below 25 °C [general default, check the manual].

### Sealed Valve-Regulated Lead-Acid (AGM / Gel) Parameter Settings

| Parameter Function | Axpert Prog # | 12 V Bank (AGM / Gel) | 24 V Bank (AGM / Gel) | 48 V Bank (AGM / Gel) | Source Reference / Engineering Notes |
|---|---|---|---|---|---|
| Bulk / Absorption Voltage | Prog 26 | 14.4 V / 14.1 V | 28.8 V / 28.2 V | 57.6 V / 56.4 V | [from Voltronic Axpert manual (AGM preset) / general default] |
| Floating Charge Voltage | Prog 27 | 13.6 V / 13.7 V | 27.2 V / 27.4 V | 54.4 V / 54.8 V | [general default, check the manual] |
| Low-Voltage Cut-Off | Prog 29 | 11.0 V | 22.0 V | 44.0 V | [general default, check the manual] (Preserves 50% DoD) |
| Switch Back to Grid (SBU) | Prog 12 | 11.8 V | 23.6 V | 47.2 V | [general default, check the manual] |
| Switch Back to Battery | Prog 13 | 13.2 V | 26.4 V | 52.8 V | [general default, check the manual] |
| Equalization Mode | Prog 30 | Disabled | Disabled | Disabled | [general default, check the manual — NEVER equalize sealed AGM/Gel] |
| Max Charging Current | Prog 02 | min(0.15 C10, Inv) | min(0.15 C10, Inv) | min(0.15 C10, Inv) | [general default, check the manual] (Range: 0.15–0.20 C10) |

## 8.3 Voltronic-Based Program Number Map (Axpert / Inverex / Crown / Knox)

Table maps common parameter numbers across Voltronic-derived hybrid platforms (verify firmware menus on Solis, Deye, and Growatt):

| Program # | Function Description | Reference Settings Baseline | Source Attribution |
|---|---|---|---|
| Prog 01 | Output load supply source priority | SUB (Backup Priority) / SBU (Bill Saving) | [from Voltronic Axpert manual] |
| Prog 02 | Maximum consolidated battery charge current | Sum of utility and solar charging current limits | [from Voltronic Axpert manual] |
| Prog 03 | AC utility voltage input operating range | APL (90–280 VAC wide) / UPS (170–280 VAC narrow) | [from Voltronic Axpert manual] |
| Prog 05 | Battery chemistry selection | USE (User-Defined) / FLD / AGM / LIB / PYL | [from Voltronic Axpert manual] |
| Prog 06 | Auto-restart condition upon overload | LTE (Restart enabled) | [from Voltronic Axpert manual] |
| Prog 07 | Auto-restart condition upon over-temperature | TTE (Restart enabled) | [from Voltronic Axpert manual] |
| Prog 11 | Maximum utility (AC) grid charging current | Sized per battery chemistry recommended bounds | [from Voltronic Axpert manual] |
| Prog 12 | Inverter voltage point returning to utility grid | Chemistry-specific (SBU operational mode) | [from Voltronic Axpert manual] |
| Prog 13 | Inverter voltage point returning to battery mode | Chemistry-specific (Recharge recovery threshold) | [from Voltronic Axpert manual] |
| Prog 16 | Battery charger priority allocation | SNU (Solar + Grid) / CSO (Solar First) / OSO (Solar Only) | [from Voltronic Axpert manual] |
| Prog 26 | Bulk charge / absorption voltage threshold | Sized per battery chemistry specification matrix | [from Voltronic Axpert manual] |
| Prog 27 | Floating charge voltage threshold | Sized per battery chemistry specification matrix | [from Voltronic Axpert manual] |
| Prog 29 | Low-voltage DC load disconnect ceiling | Raised threshold to guarantee battery cycle life | [from Voltronic Axpert manual] |
| Prog 30–36 | Equalization charging controls and timing | Enabled for Tubular Flooded; Disabled for LFP & AGM | [from Voltronic Axpert manual] |

## 8.4 Engineering Checks (Section 8)

- C8.1 (Hard): Program 29 low-voltage disconnect must strictly exceed manufacturer minimum absolute discharge limit, and Prog 29 < Prog 12 < Prog 13 with a grid present.
- Settable values on the Voltronic card: Prog 12/13 ranges and steps follow the INVERTER bus (48 V model: Prog 12 44–51 V and Prog 13 48–58 V in 1 V steps; 24 V model: 0.5 V steps); LFP Prog 12 is 51 V per 16 cells scaled by the pack's cell count (15S pack: 47 V); Prog 26/27/29 in 0.1 V steps with float below bulk; Prog 02 in 10 A steps. Prog 12/13 also act under SUB (solar first) and are printed there with "applies in SBU / solar-first"; off-grid they are N/A. In LIB (BMS) mode Prog 12/13 are state-of-charge points: 25 % back to grid, 80 % back to battery.

- C8.2 (Hard): Program 26 absorption target must be configured strictly within chemistry tolerance bounds.

- C8.3 (Hard): Equalization (Program 30) must be disabled for all sealed LFP and AGM/Gel configurations.

- C8.4 (Hard): Program 02 charging ceiling must not exceed BMS or chemistry continuous charge rating.

- C8.5 (Hard; info off-grid): Grid feed-in / export controls must remain deactivated prior to completion of bidirectional DISCO meter installation. Off-grid, and on inverters that cannot feed the grid (Axpert VM II / MKS II class), the export limit is 0 W and no export line is printed.

- C8.6 (Hard): Lithium closed-loop BMS communication protocol must align with physical inverter COM bus (CAN vs RS485 pinouts).

# 9. Later (Post-Hackathon Backlog)

The following advanced engineering features are deferred for post-hackathon implementation in future versions of SolarSizer AI:

- Comprehensive 8,760-hour annual profile simulation driven by continuous NSRDB / TMY meteorological time-series datasets.

- Multi-array physical layout engine including 3D near-field shading vectors and bifacial backside ground-albedo reflection modeling.

- Dual-MPPT multi-orientation string optimizer supporting asymmetric sub-arrays and complex multi-pitch residential roofs.

- Dynamic multi-tier Pakistan utility tariff calculator featuring automatic DISCO time-of-use slab matching and seasonal fuel charge adjustment trackers.

- Automated schematic single-line diagram generator exporting CAD-ready vector files (SVG / DXF formats) with auto-calculated bills of materials.
