"""
SolarSizer-AI — Verified Pakistan Equipment Catalog (equipment_catalog.py)
==========================================================================
Schema-verified panel and inverter dictionaries ready for direct use with
`solarsizer_engine.run_design_pipeline()`.

Sources:
- Manufacturer datasheets (Jinko Tiger Neo 580W, LONGi Hi-MO X6 580W,
  Inverex Nitrox 6 kW updated 18A/27A rev, Growatt MOD 5000TL3-X).
- Field nameplate photos (Canadian Solar TOPBiHiKu7-Ntype 720W,
  Risen RSM156-6-445M 445W, Inverex NITROX HYBRID 5 KW SP-5G).

All temperature coefficients are in %/C as required by solarsizer_engine.py.
"""

from __future__ import annotations

VERIFIED_PANELS = {
    "jinko_580_tiger_neo": {
        "model": "Jinko Tiger Neo N-Type 580W (JKM580N-72HL4-BDV)",
        "p_mp": 580.0,
        "v_oc": 51.47,
        "v_mp": 42.59,
        "i_sc": 14.37,
        "i_mp": 13.62,
        "alpha_isc": 0.045,
        "beta_voc": -0.25,
        "beta_vmp": -0.29,
        "gamma_pmp": -0.29,
        "max_fuse_a": 30.0,
        "max_system_v": 1500.0,
        "area_m2": round(2.278 * 1.134, 3),
        "bifacial": True,
        "source": "Jinko JKM580N-72HL4-BDV datasheet",
    },
    "longi_580_himo_x6": {
        "model": "LONGi Hi-MO X6 Explorer 580W (LR5-72HTH-580M)",
        "p_mp": 580.0,
        "v_oc": 52.21,
        "v_mp": 44.06,
        "i_sc": 14.20,
        "i_mp": 13.17,
        "alpha_isc": 0.050,
        "beta_voc": -0.23,
        "beta_vmp": -0.29,
        "gamma_pmp": -0.29,
        "max_fuse_a": 30.0,
        "max_system_v": 1500.0,
        "area_m2": round(2.278 * 1.134, 3),
        "bifacial": False,
        "source": "LONGi LR5-72HTH-580M datasheet",
    },
    "canadian_720_topbihiku7": {
        "model": "Canadian Solar TOPBiHiKu7-Ntype 720W",
        "p_mp": 720.0,
        "v_oc": 48.07,
        "v_mp": 40.08,
        "i_sc": 18.69,
        "i_mp": 17.67,
        "alpha_isc": 0.045,
        "beta_voc": -0.25,
        "beta_vmp": -0.29,
        "gamma_pmp": -0.29,
        "max_fuse_a": 35.0,
        "max_system_v": 1500.0,
        "area_m2": round(2.384 * 1.303, 3),
        "bifacial": True,
        "source": "Field nameplate photo (TOPBiHiKu7-Ntype 720W; standard N-type temp coeffs)",
    },
    "risen_445_rsm156": {
        "model": "Risen Energy RSM156-6-445M (445W Mono)",
        "p_mp": 445.0,
        "v_oc": 52.70,
        "v_mp": 43.90,
        "i_sc": 10.77,
        "i_mp": 10.15,
        "alpha_isc": 0.050,
        "beta_voc": -0.29,
        "beta_vmp": -0.37,
        "gamma_pmp": -0.37,
        "max_fuse_a": 20.0,
        "max_system_v": 1500.0,
        "area_m2": round(2.178 * 0.996, 3),
        "bifacial": False,
        "source": "Field nameplate photo (Risen RSM156-6-445M; standard PERC temp coeffs)",
    },
}

VERIFIED_INVERTERS = {
    "inverex_nitrox_5kw_sp5g": {
        "model": "Inverex Nitrox Hybrid 5 kW SP-5G (1-Phase, 11A/16.5A MPPT)",
        "topology": "hybrid",
        "settings_profile": "generic",
        "p_rated_kw": 5.0,
        "p_surge_w": 10000.0,
        "phase": "single_phase",
        "v_sys": 48.0,
        "mppt_count": 2,
        "p_pv_max": 6500.0,
        "v_dc_max": 500.0,
        "v_mppt_min": 125.0,
        "v_mppt_max": 425.0,
        "v_start": 125.0,
        "i_sc_max": 16.5,
        "i_mppt_max": 11.0,
        "max_chg_curr_a": 120.0,
        "eta_inv": 0.965,
        "source": "Field nameplate photo (NITROX HYBRID 5 KW SP-5G)",
    },
    "inverex_nitrox_6kw_sp": {
        "model": "Inverex Nitrox 6 kW 48V Hybrid (1-Phase, Updated 18A/27A)",
        "topology": "hybrid",
        "settings_profile": "generic",
        "p_rated_kw": 6.0,
        "p_surge_w": 12000.0,
        "phase": "single_phase",
        "v_sys": 48.0,
        "mppt_count": 2,
        "p_pv_max": 7800.0,
        "v_dc_max": 500.0,
        "v_mppt_min": 150.0,
        "v_mppt_max": 425.0,
        "v_start": 125.0,
        "i_sc_max": 27.0,
        "i_mppt_max": 18.0,
        "max_chg_curr_a": 135.0,
        "eta_inv": 0.965,
        "source": "Inverex Nitrox 6 kW datasheet (updated 18A/27A revision)",
    },
    "growatt_mod_5000tl3_x": {
        "model": "Growatt MOD 5000TL3-X (5 kW 3-Phase On-Grid)",
        "topology": "on_grid",
        "settings_profile": "generic",
        "p_rated_kw": 5.0,
        "p_surge_w": 5500.0,
        "phase": "three_phase",
        "v_sys": 0.0,
        "mppt_count": 2,
        "p_pv_max": 7500.0,
        "v_dc_max": 1100.0,
        "v_mppt_min": 140.0,
        "v_mppt_max": 1000.0,
        "v_start": 180.0,
        "i_sc_max": 16.0,
        "i_mppt_max": 13.0,
        "anti_islanding": True,
        "eta_inv": 0.975,
        "source": "Growatt MOD 5000TL3-X datasheet",
    },
}


def _load_pk_inverters() -> list:
    """Inverters sold in Pakistan with official-datasheet specs and verified prices (data/inverters_pk.json)."""
    import json
    import os

    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "inverters_pk.json")
    try:
        with open(path, encoding="utf-8") as fh:
            return list(json.load(fh).get("inverters", []))
    except (OSError, ValueError):
        return []


PK_INVERTERS = _load_pk_inverters()


def _load_pk_inverters_as_of() -> str | None:
    """Date of the Pakistan market prices in data/inverters_pk.json (ISO date), or None."""
    import json
    import os

    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "inverters_pk.json")
    try:
        with open(path, encoding="utf-8") as fh:
            v = json.load(fh).get("as_of")
    except (OSError, ValueError):
        return None
    return str(v) if v else None


PK_INVERTERS_AS_OF = _load_pk_inverters_as_of()
