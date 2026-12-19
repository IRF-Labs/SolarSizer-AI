"""SolarSizer conversational intake and verified-result presentation layer."""
from __future__ import annotations

import json
import logging
import os
import re
from typing import Any

from solarsizer_engine import run_design_pipeline

_LOG = logging.getLogger("solarsizer.agent")  # the API key is never logged (gsk_ tokens are masked)


DEFAULT_MODEL_NAME = "openai/gpt-oss-20b"


def _model_name() -> str:
    """Model id: GROQ_MODEL from env or Streamlit Secrets, else the default."""
    name = os.getenv("GROQ_MODEL")
    if not name:
        try:
            import streamlit as st
            name = st.secrets.get("GROQ_MODEL")
        except Exception:
            name = None
    return str(name) if name else DEFAULT_MODEL_NAME
TOOL_NAME = "extract_solar_requirements"

_TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": TOOL_NAME,
        "description": (
            "Extract only facts explicitly stated by the customer in the conversation. "
            "Do not guess or calculate. Use null for unknown scalar fields and an empty "
            "array when no appliance details were provided."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "city": {"type": ["string", "null"], "description": "City name from the supported city table."},
                "connection_phase": {"type": ["string", "null"], "enum": ["single_phase", "three_phase", None]},
                "system_mode": {"type": ["string", "null"], "enum": ["hybrid", "on_grid", "off_grid", None]},
                "bill_kwh_month": {"type": ["number", "null"]},
                "bill_kwh_year": {"type": ["number", "null"]},
                "appliances": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "name": {"type": "string"},
                            "qty": {"type": ["integer", "null"], "minimum": 1},
                            "wattage": {"type": ["number", "null"], "exclusiveMinimum": 0},
                            "hours_day": {"type": ["number", "null"], "minimum": 0, "maximum": 24},
                            "surge_factor": {"type": "number", "minimum": 1},
                            "is_backup": {"type": "boolean"}
                        },
                        "required": ["name", "qty", "wattage", "hours_day", "surge_factor", "is_backup"],
                        "additionalProperties": False
                    }
                },
                "export_wanted": {"type": ["boolean", "null"]},
                "backup_needed": {"type": ["boolean", "null"]},
                "sanctioned_load_kw": {"type": ["number", "null"]},
                "h_bk": {"type": ["number", "null"]},
                "a_roof_m2": {"type": ["number", "null"]},
                "export_approved": {"type": ["boolean", "null"]},
                "approved_kw": {"type": ["number", "null"]},
                "grid_status": {"type": ["string", "null"], "enum": ["reliable", "frequent_outages", None]},
                "profile": {"type": ["string", "null"], "enum": ["home", "commercial", None]},
                "battery_preference": {"type": ["string", "null"], "enum": ["lfp", "tubular", None]}
            },
            "required": [
                "city", "connection_phase", "system_mode", "bill_kwh_month", "bill_kwh_year",
                "appliances", "export_wanted", "backup_needed", "sanctioned_load_kw", "h_bk",
                "a_roof_m2", "export_approved", "approved_kw", "grid_status", "profile",
                "battery_preference"
            ],
            "additionalProperties": False
        }
    }
}


def _get_api_key() -> str | None:
    key = os.getenv("GROQ_API_KEY")
    if key:
        return key
    try:
        import streamlit as st
        return st.secrets.get("GROQ_API_KEY")
    except Exception:
        return None


def _extract_requirements(messages: list[dict[str, Any]]) -> dict[str, Any]:
    api_key = _get_api_key()
    if not api_key:
        raise RuntimeError("GROQ_API_KEY is not configured. Add it to Streamlit Secrets or the local environment.")

    # Include recent assistant questions so short customer replies can be
    # interpreted in context. The system prompt instructs the model to extract
    # facts only from customer/user messages, not from assistant suggestions.
    transcript = []
    for item in messages[-24:]:
        role = item.get("role")
        content = item.get("content", "")
        if role in ("user", "assistant") and isinstance(content, str) and content.strip():
            transcript.append({"role": role, "content": content})

    system_message = {
        "role": "system",
        "content": (
            "You are an information extractor for a solar design intake. Read the full conversation. "
            "Extract only customer-provided facts; do not infer missing values, estimate appliance wattage, "
            "convert a currency bill into kWh, or invent a city. Understand English and Roman Urdu. "
            "Map '1 phase/single phase' to single_phase, '3 phase/three phase' to three_phase. "
            "Map hybrid, on-grid/net-metering, and off-grid wording to the matching system_mode. "
            "A bill described as units per month is bill_kwh_month; yearly units are bill_kwh_year. "
            "Map explicit backup duration such as '4 hours of backup', 'backup for 4 hours', "
            "'4 hrs backup', or '4 ghante backup' to h_bk as a number of hours. "
            "If the latest user message is a short numeric answer to the assistant's backup-hours "
            "question, map that answer to h_bk. "
            "For appliances, include only explicitly stated quantity, wattage and daily hours. "
            "Use surge_factor=1.0 and is_backup=false only when the customer did not specify those optional "
            "attributes. If the customer says an appliance is included in backup, set is_backup=true. "
            "Do not treat a PKR bill amount as kWh. If a required fact is not stated, return null. "
            "For city, use the closest exact city name only when unambiguous."
        )
    }
    from groq import Groq  # lazy: the rule parser still works where groq is not installed

    client = Groq(api_key=api_key)
    response = client.chat.completions.create(
        model=_model_name(),
        messages=[system_message, *transcript],
        tools=[_TOOL_SCHEMA],
        tool_choice={"type": "function", "function": {"name": TOOL_NAME}},
    )
    message = response.choices[0].message
    calls = message.tool_calls or []
    for call in calls:
        if call.function.name == TOOL_NAME:
            try:
                payload = json.loads(call.function.arguments)
            except (TypeError, json.JSONDecodeError) as exc:
                raise RuntimeError("Groq returned an invalid JSON tool payload.") from exc
            if not isinstance(payload, dict):
                raise RuntimeError("Groq tool payload was not a JSON object.")
            return payload

    # Some responses may provide the structured object as message text rather
    # than a function call. Accept valid JSON only; never guess from prose.
    content = message.content
    if isinstance(content, str) and content.strip():
        candidate = content.strip()
        if candidate.startswith("```"):
            candidate = re.sub(r"^```(?:json)?\s*|\s*```$", "", candidate, flags=re.I).strip()
        try:
            payload = json.loads(candidate)
            if isinstance(payload, dict):
                return payload
        except json.JSONDecodeError:
            pass

    finish_reason = response.choices[0].finish_reason
    raise RuntimeError(
        "Groq did not return the required structured intake data "
        f"(finish_reason={finish_reason!r}, tool_calls={len(calls)})."
    )



def _extract_backup_hours(messages: list[dict[str, Any]]) -> float | None:
    """Recover explicit backup duration, including short conversational answers."""
    user_messages = [
        str(item.get("content", "")).strip()
        for item in messages
        if item.get("role") == "user" and isinstance(item.get("content", ""), str)
    ]
    if not user_messages:
        return None

    # Adjacent forms only: a wide window would pick up appliance hours ("fridge 24 hours ... need backup").
    _H = r"(?:hours?|hrs?|hr|h|ghant(?:a|e|ay|y|ey|on|o)?)"
    patterns = (
        rf"\b(\d+(?:\.\d+)?)\s*{_H}\s+(?:of\s+|ka\s+|ki\s+|ke\s+)?(?:battery\s+|power\s+|ups\s+)?backup\b",
        rf"\bbackup\s*(?:should\s+be|time|duration|for|of|ke\s+liye|ka|ki|:|=|-|chahiye)?\s*(?:of\s+|about\s+|around\s+)?(\d+(?:\.\d+)?)\s*{_H}\b",
    )
    for text in reversed(user_messages):
        for pattern in patterns:
            match = re.search(pattern, text, re.I)
            if match:
                value = float(match.group(1))
                if 0 < value <= 24:
                    return value

    last_user_index = max(
        (i for i, item in enumerate(messages) if item.get("role") == "user"),
        default=-1,
    )
    if last_user_index >= 0:
        previous_assistant = next(
            (str(messages[i].get("content", ""))
             for i in range(last_user_index - 1, -1, -1)
             if messages[i].get("role") == "assistant"),
            "",
        )
        if re.search(r"backup.{0,50}(?:how many|hours?|kitne|ghante)|(?:how many|kitne).{0,50}backup", previous_assistant, re.I):
            answer = user_messages[-1]
            match = re.fullmatch(
                r"\s*(\d+(?:\.\d+)?)\s*(?:hours?|hrs?|hr|h|ghant(?:a|e|ay|y|ey|on|o)?)?\s*",
                answer, re.I,
            )
            if match:
                value = float(match.group(1))
                if 0 < value <= 24:
                    return value
    return None


def _clean_city(city_value: Any, cities: dict[str, dict[str, Any]]) -> str | None:
    if not isinstance(city_value, str):
        return None
    value = city_value.strip().casefold()
    for name in cities:
        if name.casefold() == value:
            return name
    return None


def _merge_appliances(items: Any) -> list[dict[str, Any]]:
    if not isinstance(items, list):
        return []
    cleaned = []
    for item in items:
        if not isinstance(item, dict):
            continue
        try:
            name = str(item["name"]).strip()
            qty = int(item["qty"])
            wattage = float(item["wattage"])
            hours = float(item["hours_day"])
            surge = float(item.get("surge_factor", 1.0))
            is_backup = bool(item.get("is_backup", False))
        except (KeyError, TypeError, ValueError):
            continue
        if name and qty >= 1 and wattage > 0 and 0 <= hours <= 24 and surge >= 1:
            cleaned.append({
                "name": name, "qty": qty, "wattage": wattage,
                "hours_day": hours, "surge_factor": surge, "is_backup": is_backup,
            })
    return cleaned


def _check_record(result: dict[str, Any], check_id: str) -> dict[str, Any] | None:
    return next((c for c in result.get("checks", []) if c.get("id") == check_id), None)


_RU_CHECK_HINTS = {
    "C1.6": "Backup ke ghante allowed range se bahar hain. Backup hours kam ya zyada kar ke dobara batayein.",
    "C2.1": "Chhat (roof) ki jagah is size ke panels ke liye kam hai. Roof area ya system size par nazar-e-sani karein.",
    "C2.2": "Grid ko export ke liye system aap ke sanctioned load se bara hai. Sanctioned load barhwayein ya zero-export chunein.",
    "C3.1": "Sardi mein string voltage inverter ki had se zyada ho sakta hai. Har string mein panels kam karne honge.",
    "C3.4": "Panel ka current inverter ke MPPT input ki had se zyada hai. Kam current wala panel ya bara inverter chunein.",
    "C4.1": "Inverter aap ka continuous load nahi utha sakta. Bara inverter chahiye.",
    "C4.2": "Motor/AC start hone ka surge inverter ki had se zyada hai.",
    "C4.4": "Inverter ki export rating aap ke sanctioned load se zyada hai.",
    "C4.7": "Single-phase connection par DISCO 5 kW se zyada export system allow nahi karta. Three-phase connection ya chhota system chunein.",
    "C4.8": "Inverter ka phase aap ke bijli connection se match nahi karta.",
    "C5.1": "Battery bank ka discharge current had se zyada hai. Zyada battery units chahiye.",
    "C5.2": "Battery BMS ka current limit cross ho raha hai. Zyada battery units chahiye.",
    "C7.5": "Pehle saal ki bachat musbat (positive) nahi aa rahi.",
}

_ARRAY_CHECKS = ("C3.6", "C3.8", "C4.3")


def _array_hint(phase: Any, roman_urdu: bool, check_id: str = "") -> str:
    """Chat-actionable advice when the array this load needs exceeds the largest listed inverter's PV input."""
    three = phase == "three_phase"
    if check_id == "C3.8" and not roman_urdu:
        return ("What you can change here: a lower monthly usage or fewer backup hours"
                + ("" if three else ", or a three-phase connection")
                + " (the strings this load needs do not fit the listed inverter's MPPT inputs).")
    if roman_urdu:
        return ("Aap yeh badal sakte hain: mahana units ya backup ke ghante kam karein"
                + ("." if three else ", ya three-phase connection chunein."))
    return ("What you can change here: a lower monthly usage or fewer backup hours"
            + (" (the array this load needs is larger than the biggest listed inverter accepts)."
               if three else ", or a three-phase connection (the array this load needs is larger than the biggest listed inverter accepts)."))

_RU_MISSING_LABELS = {
    "city": "aap ka shehar", "sanctioned_load_kw": "sanctioned load (kW)",
    "battery_spec": "battery ki qism", "module": "solar panel configuration",
    "inverter_catalog": "inverter configuration", "lengths_m": "cable lengths",
}


def _check_line(check: dict[str, Any], label: str, roman_urdu: bool, phase: Any = None) -> list[str]:
    """One check record as text; in Roman Urdu, a Roman Urdu summary plus the exact engine detail."""
    out = []
    if roman_urdu:
        hint = _RU_CHECK_HINTS.get(str(check.get("id")))
        if hint is None and str(check.get("id")) in _ARRAY_CHECKS:
            hint = ("Is load ke liye zaroori solar array inverter ki PV input had se bara hai. "
                    + _array_hint(phase, True, str(check.get("id"))))
        out.append(f"{label} [{check.get('id')}]: {hint}" if hint else f"{label} [{check.get('id')}] {check.get('name')}.")
        out.append(f"Engineering tafseel: {check.get('message')}")
        if check.get("fix"):
            out.append(f"Tajweez (engineering): {check['fix']}")
    else:
        out.append(f"{label} [{check.get('id')}] {check.get('name')}: {check.get('message')}")
        if check.get("fix"):
            out.append(f"Recommended action: {check['fix']}")
        if str(check.get("id")) in _ARRAY_CHECKS:
            out.append(_array_hint(phase, False, str(check.get("id"))))
    return out


def _chem_label(chem: Any) -> str:
    return "LFP (lithium)" if str(chem).upper() == "LFP" else "tubular lead-acid"


def _basis_line(result: dict[str, Any], roman_urdu: bool) -> str | None:
    """'Designed for ...' line so the customer can see what was assumed (city, mode, phase, units, backup hours)."""
    try:
        from quote_pdf import design_basis_text
        text = design_basis_text(result)
    except Exception:
        return None
    if not text:
        return None
    text = text.removeprefix("Designed for: ")
    return f"- {'Design ki bunyad' if roman_urdu else 'Designed for'}: {text}."


def _fmt_years(v: Any) -> str:
    try:
        return f"{float(v):.2f}"
    except (TypeError, ValueError):
        return str(v)


def _format_result(result: dict[str, Any], roman_urdu: bool = False) -> str:
    status = result.get("status")
    notes = result.get("required_notes") or []
    ru = roman_urdu
    ph = (result.get("design_basis") or {}).get("phase")

    if status == "needs_input":
        missing = result.get("missing_inputs") or []
        if missing:
            if ru:
                questions = [_RU_MISSING_LABELS.get(x, x.replace("_", " ")) for x in missing]
                return "Design chalane se pehle mujhe yeh maloomat chahiye: " + ", ".join(questions) + "."
            labels = {
                "city": "your city", "sanctioned_load_kw": "your sanctioned load (kW)",
                "battery_spec": "your battery preference", "module": "solar panel configuration",
                "inverter_catalog": "inverter configuration", "lengths_m": "cable-length assumptions",
            }
            questions = [labels.get(x, x.replace("_", " ").replace(".", " — ")) for x in missing]
            return "I still need the following information before I can run the design: " + ", ".join(questions) + "."

        primary_id = result.get("primary_blocker")
        primary = _check_record(result, primary_id) if primary_id else None
        lines = ["Design rok diya gaya hai: engineering ya regulatory faisla darkar hai." if ru
                 else "The design is paused because an engineering or regulatory decision is required."]
        if primary:
            lines.extend(_check_line(primary, "Asal rukawat" if ru else "Primary blocker", ru, ph))
        for cid in result.get("other_issues") or []:
            check = _check_record(result, cid)
            if check:
                lines.extend(_check_line(check, "Mazeed masla" if ru else "Additional issue", ru, ph))
        lines.append(
            "Batayein aap asal rukawat ko kaise hal karna chahte hain; jawab milte hi main engineering checks dobara chalaunga."
            if ru else
            "Please tell me how you would like to resolve the primary blocker; I will rerun the engineering checks after your response."
        )
        return "\n\n".join(lines)

    if status == "hard_fail":
        lines = ["Engineering checks ne design block kar diya hai. Koi quotation issue nahi hui." if ru
                 else "The engineering engine has blocked this design. No quotation has been issued."]
        failures = [c for c in result.get("checks", []) if c.get("severity") == "hard" and not c.get("passed")]
        for check in failures:
            lines.extend(_check_line(check, "Rukawat" if ru else "Blocked by", ru, ph))
        if notes:
            lines.append(("Zaroori notes: " if ru else "Required notes: ") + " ".join(str(n) for n in notes))
        return "\n\n".join(lines)

    if status != "ok":
        return ("Sizing engine ne ghair-mutawaqqa status diya. Koi quotation issue nahi hui. Dobara koshish karein."
                if ru else
                "The sizing engine returned an unexpected status. No quotation has been issued. Please try again or contact the project team.")

    design = result["design"]
    pv = design["pv"]
    inv = design["inverter"]
    strings = design["strings"]
    battery = design.get("battery")
    fin = design["financials"]
    if ru:
        lines = [
            "Aap ka solar design tamam hard engineering checks pass kar gaya hai. Neeche tamam figures sizing engine se li gayi hain:",
            *filter(None, [_basis_line(result, True)]),
            f"- Solar array: {strings['P_pv_real_final']} kWp ({strings['N_mod_final']} panels).",
            f"- Inverter: {inv['selected_model']} — {inv['p_rated_kw']} kW.",
            f"- Strings: {strings['N_strings']} string, har string mein {strings['N_s']} panels.",
            f"- Saalana andaazan paidawar: {pv['E_yr_1']:,.0f} kWh.",
            f"- Andaazan lagat (budgetary): PKR {fin['C_cap_low']:,.0f} se PKR {fin['C_cap_high']:,.0f}.",
            f"- Pehle saal ki andaazan bachat: PKR {fin['S_1']:,.0f}.",
        ]
        if battery:
            lines.append(f"- Battery: {battery['E_batt_real']} kWh, {battery['N_units']} unit, {_chem_label(battery['chemistry'])}.")
        else:
            lines.append("- Battery: is on-grid design mein battery shamil nahi.")
    else:
        lines = [
            "Your solar design has passed all hard engineering checks. The following figures are taken directly from the sizing engine:",
            *filter(None, [_basis_line(result, False)]),
            f"- Solar array: {strings['P_pv_real_final']} kWp ({strings['N_mod_final']} panels).",
            f"- Inverter: {inv['selected_model']} — {inv['p_rated_kw']} kW.",
            f"- String configuration: {strings['N_strings']} string(s), {strings['N_s']} panels per string.",
            f"- Expected annual generation: {pv['E_yr_1']:,.0f} kWh.",
            f"- Estimated budgetary cost: PKR {fin['C_cap_low']:,.0f} to PKR {fin['C_cap_high']:,.0f}.",
            f"- Estimated first-year savings: PKR {fin['S_1']:,.0f}.",
        ]
        if battery:
            lines.append(f"- Battery: {battery['E_batt_real']} kWh, {battery['N_units']} unit(s), {_chem_label(battery['chemistry'])}.")
        else:
            lines.append("- Battery: Not included in this on-grid design.")

    pb_flat = fin.get("PB_flat", fin.get("PB_simple"))
    pb_escalated = fin.get("PB_escalated")
    if pb_flat is not None and pb_escalated is not None:
        # Ascending order: escalated-tariff payback is the shorter one.
        lo, hi = _fmt_years(pb_escalated), _fmt_years(pb_flat)
        lines.append(
            f"- Andaazan payback: {lo} se {hi} saal (5%/saal tariff izafa se flat tariff tak)." if ru else
            f"- Indicative payback: {lo} to {hi} years (5%/yr tariff rise to flat tariff)."
        )
    elif pb_flat is not None:
        lines.append(f"- Andaazan payback: {_fmt_years(pb_flat)} saal." if ru else f"- Indicative payback: {_fmt_years(pb_flat)} years.")
    else:
        lines.append("- Andaazan payback: engine ki range mein dastiyab nahi." if ru
                     else "- Indicative payback: Not available within the engine's reported range.")

    fixes = result.get("fixes_applied") or []
    if fixes:
        lines.append("\nAutomatic engineering corrections:" if not ru else "\nKhudkar engineering islahat:")
        for fix in fixes:
            lines.append(f"- [{fix.get('check_id')}] {fix.get('action')}")
            if "old_panels" in fix and "new_panels" in fix:
                lines.append(f"  Panels: {fix['old_panels']} → {fix['new_panels']}." if ru else f"  Panel count: {fix['old_panels']} → {fix['new_panels']}.")
            if "old_units" in fix and "new_units" in fix:
                lines.append(f"  Battery units: {fix['old_units']} → {fix['new_units']}.")
    else:
        lines.append("\nKoi automatic engineering islah darkar nahi thi." if ru else "\nNo automatic engineering corrections were required.")

    if notes:
        lines.append("\nKhareedari se pehle zaroori notes (engineering):" if ru else "\nRequired notes before purchase:")
        lines.extend(f"- {note}" for note in notes)

    return "\n".join(lines)


# =============================================================================
# Deterministic shorthand parser (fallback + loop guard for the LLM extractor)
# =============================================================================

_YES = r"(?:yes|yeah|yep|haan|han|ha|ji|jee|ji haan|zaroor|bilkul|sure|ok|okay|theek hai|y)"
_NO = r"(?:no|nope|nah|nahi|nahin|na|nai|bilkul nahi|n)"

# Question text per field (also used to detect what the previous assistant turn asked)
_PROMPTS_EN = {
    "city": "City (Lahore, Quetta, Islamabad, Karachi, Multan or Peshawar)?",
    "connection_phase": "Is the house wiring/connection single-phase or three-phase?",
    "system_mode": "Which system: hybrid (solar + grid + battery), on-grid (no battery) or off-grid (no grid at all)?",
    "usage": "Monthly electricity units (kWh), e.g. \"600 units\" (or appliances with quantity, watts and daily hours). A PKR bill amount alone is not enough.",
    "appliance_details": "For each appliance: quantity, watts (W) and daily hours. I will not guess missing loads.",
    "export_wanted": "Grid export: net billing (export surplus) or zero export?",
    "sanctioned_load_kw": "Sanctioned load in kW, as printed on your bill?",
    "backup_needed": "Do you need battery backup during load-shedding? (yes / no)",
    "h_bk": "How many hours of backup do you need?",
    "battery_preference": "Battery type: lithium (LFP) or tubular lead-acid?",
    "approved_kw": "What export capacity (kW) has your DISCO formally approved?",
}
_PROMPTS_RU = {
    "city": "Shehar (Lahore, Quetta, Islamabad, Karachi, Multan ya Peshawar)?",
    "connection_phase": "Ghar ki wiring/connection single-phase hai ya three-phase?",
    "system_mode": "Kaunsa system: hybrid (solar + grid + battery), on-grid (battery ke baghair) ya off-grid (grid bilkul nahi)?",
    "usage": "Mahana bijli units (kWh), maslan \"600 units\" (ya appliances: tadaad, watts aur rozana ghante). Sirf PKR bill kafi nahi.",
    "appliance_details": "Har appliance ki tadaad, watts (W) aur rozana ghante batayein. Main missing load khud andaza nahi lagaunga.",
    "export_wanted": "Grid export: net billing (extra bijli grid ko) ya zero export?",
    "sanctioned_load_kw": "Bill par sanctioned load kitna kW likha hai?",
    "backup_needed": "Load-shedding mein battery backup chahiye? (haan / nahi)",
    "h_bk": "Kitne ghante ka backup chahiye?",
    "battery_preference": "Battery: lithium (LFP) ya tubular lead-acid?",
    "approved_kw": "DISCO ne kitni kW export capacity formally approve ki hai?",
}
# Off-grid has no grid, so "backup" means the hours the battery alone runs the house (evening and night, no sun).
_H_BK_OFF_GRID = {
    "en": "Off-grid has no grid: how many hours of battery backup should run the house when there is no sun "
          "(evening and night)? Example: 8 hours",
    "ru": "Off-grid mein grid nahi hota: dhoop na hone par (shaam aur raat) battery backup kitne ghante ghar "
          "chalaye? Maslan: 8 ghante",
}
_ASK_ORDER = ("city", "system_mode", "connection_phase", "usage", "appliance_details", "export_wanted",
              "sanctioned_load_kw", "backup_needed", "h_bk", "battery_preference", "approved_kw")
_BOOL_FIELDS = ("backup_needed", "export_wanted")


def _user_texts(messages: list[dict[str, Any]]) -> list[str]:
    return [str(m.get("content", "")) for m in messages
            if m.get("role") == "user" and isinstance(m.get("content", ""), str)]


def _previous_assistant(messages: list[dict[str, Any]]) -> str:
    last_user = max((i for i, m in enumerate(messages) if m.get("role") == "user"), default=-1)
    for i in range(last_user - 1, -1, -1):
        if messages[i].get("role") == "assistant":
            return str(messages[i].get("content", ""))
    return ""


def _texts_answering(messages: list[dict[str, Any]], field: str) -> list[str]:
    """User messages that directly follow an assistant message that asked `field`."""
    out: list[str] = []
    last_assistant = ""
    for m in messages:
        content = m.get("content", "")
        if not isinstance(content, str):
            continue
        if m.get("role") == "assistant":
            last_assistant = content
        elif m.get("role") == "user":
            if field in _asked_fields(last_assistant):
                out.append(content)
    return out


def _asked_fields(text: str) -> list[str]:
    """Which intake fields the given assistant message asked about (by our own prompt wording)."""
    asked = []
    for key in _ASK_ORDER:
        if _PROMPTS_EN[key] in text or _PROMPTS_RU[key] in text:
            asked.append(key)
    if "h_bk" not in asked and (_H_BK_OFF_GRID["en"] in text or _H_BK_OFF_GRID["ru"] in text):
        asked.append("h_bk")
    if not asked:  # older/LLM wording: light keyword detection
        low = text.lower()
        if re.search(r"export|net billing|zero.?export", low):
            asked.append("export_wanted")
        if re.search(r"backup", low) and not re.search(r"how many|kitne|hours|ghant", low):
            asked.append("backup_needed")
        if re.search(r"backup", low) and re.search(r"how many|kitne|hours|ghant", low):
            asked.append("h_bk")
        if re.search(r"single.?phase|three.?phase", low):
            asked.append("connection_phase")
    return asked


def _last_match(patterns: dict[Any, str], text: str, skip_negated: bool = False) -> Any:
    """Return the value whose pattern matches latest in the text (later statements win).
    With skip_negated, a match that is negated ("teen phase nahi hai", "not 3 phase") is ignored."""
    best, best_pos = None, -1
    for value, pat in patterns.items():
        for m in re.finditer(pat, text, re.I):
            if skip_negated and (
                re.match(r"\s*(?:hai\s*)?(?:nahi|nahin|nai|not)\b", text[m.end():m.end() + 14], re.I)
                or re.search(r"\b(?:not|no|nahi)\s*$", text[max(0, m.start() - 6):m.start()], re.I)
            ):
                continue
            if m.start() >= best_pos:
                best, best_pos = value, m.start()
    return best


_NUM_WORDS = {"one": 1, "ek": 1, "aik": 1, "two": 2, "do": 2, "three": 3, "teen": 3, "four": 4, "char": 4, "chaar": 4,
              "five": 5, "panch": 5, "paanch": 5, "six": 6, "chhe": 6, "chay": 6, "seven": 7, "saat": 7,
              "eight": 8, "aath": 8, "nine": 9, "nau": 9, "ten": 10, "das": 10}
_DURATION_RE = re.compile(
    r"\b(\d+(?:\.\d+)?)\+?(?:\s*(?:-|to|se)\s*(\d+(?:\.\d+)?))?\s*(?:hours?|hrs?|hr|h|ghant(?:a|e|ay|y|ey|on|o)?)\b", re.I)
_FILLER = frozenset("""mujhe mujhay mujhko chahiye chahie chahiyen chahiya about around approx approximately takriban
taqriban lagbhag roughly at least minimum kam se bas ji jee tak kafi backup ka ki ke liye raat ko i need want for of please
haan yes the a hai ho jaye jata jaata jati jaati hoti hota load shedding bijli battery power ups time duration should be is
and aur ya sirf only just total hours hour hrs hr ghante ghanta""".split())


def _clause_backup_hours(clause: str) -> float | None:
    """The backup duration in one clause if the clause is only that duration plus filler words, else None."""
    text = clause.lower()
    text = re.sub(r"\b(" + "|".join(_NUM_WORDS) + r")\b(?=\s*(?:hours?|hrs?|hr|h|ghant\w*)\b)",
                  lambda m: str(_NUM_WORDS[m.group(1)]), text)
    found = _DURATION_RE.findall(text)
    if len(found) != 1:
        return None
    rest = _DURATION_RE.sub(" ", text)
    if any(tok not in _FILLER for tok in re.findall(r"[a-z']+|\d+(?:\.\d+)?", rest)):
        return None
    v = max(float(x) for x in found[0] if x)
    return v if 0 < v <= 24 else None


def _rule_extract(messages: list[dict[str, Any]], cities: dict[str, Any]) -> dict[str, Any]:
    """Deterministic extraction of shorthand English / Roman Urdu replies. Never guesses loads."""
    texts = _user_texts(messages)
    joined = "\n".join(texts)
    out: dict[str, Any] = {}

    # City: last supported city named
    city_pats = {name: rf"\b{re.escape(name)}\b" for name in cities}
    out["city"] = _last_match(city_pats, joined)

    out["connection_phase"] = _last_match({
        "single_phase": r"\b(?:1|one|single|ek|aik)\s*-?\s*(?:phase|ph)\b",
        "three_phase": r"\b(?:3|three|teen)\s*-?\s*(?:phase|ph)\b",
    }, joined, skip_negated=True)

    out["system_mode"] = _last_match({
        "off_grid": r"\boff\s*-?\s*grid\b|\boffgrid\b|grid\s+(?:nahi|nahin|nai)\s+hai|\bno\s+grid\b|without\s+grid",
        "on_grid": r"\bon\s*-?\s*grid\b|\bongrid\b|\bgrid[\s-]*tied\b",
        "hybrid": r"\bhybrid\b",
    }, joined)

    export_pats = {
        False: r"\bzero\s*-?\s*exp\w*|\bno\s+export\b|export\s+(?:nahi|nahin|nai|na)\b|without\s+export|\bnon[\s-]*export",
        True: r"\bnet\s*-?\s*(?:bill\w*|meter\w*)\b|\bexport\s+(?:karna|chahiye|chahta|chahti|wanted|yes)\b|\bwant\s+(?:to\s+)?export\b"
              r"|\bsell\w*\s+(?:\w+\s+){0,3}(?:to\s+|back\s+to\s+)?(?:the\s+)?grid\b|\bgrid\s+ko\s+(?:\w+\s+){0,2}(?:bech|baich)\w*",
    }
    out["export_wanted"] = _last_match(export_pats, joined)
    # One message asking for both (e.g. "zero export and sell extra to grid"): ask instead of picking one.
    latest = texts[-1] if texts else ""
    out["export_conflict"] = all(re.search(pat, latest, re.I) for pat in export_pats.values())

    backup = _last_match({
        True: r"\bbackup\s+(?:chahiye|chahye|chaiye|needed|required|zaroori)\b|\bneed\s+(?:a\s+)?backup\b|\bwith\s+backup\b",
        False: r"\bno\s+backup\b|\bbackup\s+(?:nahi|nahin|nai|na)\b|\bwithout\s+backup\b|\bbackup\s+not\s+needed\b",
    }, joined)
    out["backup_needed"] = backup

    out["battery_preference"] = _last_match({
        "lfp": r"\blfp\b|\blithium\b|\bli[\s-]*ion\b",
        "tubular": r"\btubular\b|\blead[\s-]*acid\b",
    }, joined)

    # Units: "600 units", "600 kWh/month", "7200 units per year"
    bill_m = bill_y = None
    for text in texts:
        for m in re.finditer(r"(\d[\d,]*(?:\.\d+)?)\s*(?:units?|kwh|unit)\b([^\n\d]{0,25})", text, re.I):
            val = float(m.group(1).replace(",", ""))
            tail = m.group(2).lower()
            if val <= 0:
                continue
            before = text[max(0, m.start() - 26):m.start()].lower()
            monthly = re.match(r"\s*(?:per\s*month|/\s*month|monthly|mahana|mahine)", tail)
            daily = (re.match(r"\s*(?:daily|per\s*day|a\s+day|/\s*day|every\s*day|each\s+day|roz(?:ana)?|har\s+din|din\s+(?:ka|ke|ki))\b", tail)
                     or re.search(r"\b(?:roz|rozana|har\s+din|daily|per\s+day|every\s*day)(?:\s+(?:ka|ke|ki|usage|use|consumption|is|:|=))*\s*$", before))
            if re.search(r"year|annual|saal|yearly|/\s*yr", tail):
                bill_y, bill_m = val, None
            elif daily and not monthly:
                # a daily figure, stated per month in the design basis; an implausible monthly total (> 3000)
                # means the marker probably belonged to another phrase ("600 units roz load shedding"): ask instead.
                bill_m, bill_y = (round(val * 30, 1) if val * 30 <= 3000 else None), None
            else:
                bill_m, bill_y = val, None
    out["bill_kwh_month"], out["bill_kwh_year"] = bill_m, bill_y

    sanc = None
    for text in texts:
        m = re.search(r"sanction\w*(?:\s+load)?\D{0,15}?(\d+(?:\.\d+)?)\s*kw|(\d+(?:\.\d+)?)\s*kw\s+sanction", text, re.I)
        if m:
            sanc = float(m.group(1) or m.group(2))
    out["sanctioned_load_kw"] = sanc

    # A duration counts as backup hours ONLY when it answers the backup-hours question, and only when the rest of its
    # clause is plain filler ("mujhe 4 ghante chahiye", "about 4 hours", "4-5 hours" -> the larger value). Anything
    # else in the clause ("AC chalta hai 8 hours", "lights 6 hours", "shaam ko 4 ghante") is asked about, never guessed.
    hb = None
    for text in _texts_answering(messages, "h_bk"):
        for clause in re.split(r"[,;\n]|\.(?!\d)", text):
            v = _clause_backup_hours(clause)
            if v is not None:
                hb = v
    out["h_bk"] = hb

    # Bare yes / no / number answering the previous single question
    latest = texts[-1].strip().lower() if texts else ""
    asked = _asked_fields(_previous_assistant(messages))
    asked_bools = [f for f in asked if f in _BOOL_FIELDS]
    if len(asked_bools) == 1 and out.get(asked_bools[0]) is None:
        if re.fullmatch(rf"\s*{_YES}(?:\s+(?:ji|jee|please|plz|chahiye|chahiya|bilkul|zaroor|thanks))*[\s.!]*", latest):
            out[asked_bools[0]] = True
        elif re.fullmatch(rf"\s*(?:ji\s+)?{_NO}(?:\s+(?:ji|jee|thanks|thank you|chahiye|chahiya))*[\s.!]*", latest):
            out[asked_bools[0]] = False
    if out.get("connection_phase") is None:
        for answer in _texts_answering(messages, "connection_phase"):  # remembered on later turns too
            for clause in re.split(r"[,;\n]", answer):
                clause = re.sub(r"^\s*\d+[.)]\s+(?=\S)", "", clause)  # numbered reply "3. single"
                if re.fullmatch(r"\s*(?:ji\s+)?(?:1|one|single|ek|aik)(?:\s+(?:hai|wala|wali|ji))?[\s.!?]*", clause, re.I):
                    out["connection_phase"] = "single_phase"
                elif re.fullmatch(r"\s*(?:ji\s+)?(?:3|three|teen)(?:\s+(?:hai|wala|wali|ji))?[\s.!?]*", clause, re.I):
                    out["connection_phase"] = "three_phase"
    if "usage" in asked and bill_m is None and bill_y is None:
        m = re.fullmatch(r"\s*(\d[\d,]*(?:\.\d+)?)\s*", latest)
        if m and float(m.group(1).replace(",", "")) > 0:
            out["bill_kwh_month"] = float(m.group(1).replace(",", ""))
    return out


def _merge_extractions(llm: dict[str, Any], rules: dict[str, Any]) -> dict[str, Any]:
    """LLM values first; deterministic values fill anything the LLM left null."""
    merged = dict(llm or {})
    for key, value in rules.items():
        if value is not None and merged.get(key) is None:
            merged[key] = value
    return merged


def _detect_roman_urdu(messages: list[dict[str, Any]]) -> bool:
    """Roman Urdu if any of the last 3 user messages uses common Roman Urdu words."""
    recent = " ".join(_user_texts(messages)[-3:])
    return bool(re.search(
        r"\b(hai|hain|hoon|mein|mujhe|humein|chahiye|chahye|ghar|dukan|bijli|kitne|kitna|ka|ki|ko|aur|nahin|nahi|"
        r"ghante|ghanta|haan|jee|shehar|wala|wali|karna|batayein)\b", recent, re.I))


def _ask_next(missing: list[str], data: dict[str, Any], roman_urdu: bool = False) -> str:
    """Ask every missing field in ONE short numbered message (batched intake)."""
    prompts = dict(_PROMPTS_RU if roman_urdu else _PROMPTS_EN)
    if data.get("system_mode") == "off_grid":
        prompts["h_bk"] = _H_BK_OFF_GRID["ru" if roman_urdu else "en"]
    keys = [k for k in _ASK_ORDER if k in missing]
    if not keys:
        return ("Yeh maloomat darkar hai: " if roman_urdu else "Please provide: ") + ", ".join(missing) + "."
    if len(keys) == 1:
        return prompts[keys[0]]
    head = ("Design ke liye bas yeh batayein (aik hi message mein, mukhtasar jawab theek hai):" if roman_urdu
            else "To run the design, please answer these in one message (short answers are fine):")
    if data.get("system_mode") == "off_grid":  # the example follows the mode already chosen
        example = ("Maslan: \"Quetta, 1 phase, 600 units, off-grid, 4 ghante backup, LFP\"" if roman_urdu
                   else "Example: \"Quetta, 1 phase, 600 units, off-grid, 4 hours backup, LFP\"")
    else:
        example = ("Maslan: \"Quetta, 3 phase, 600 units, hybrid, zero export, 4 ghante backup, LFP\"" if roman_urdu
                   else "Example: \"Quetta, 3 phase, 600 units, hybrid, zero export, 4 hours backup, LFP\"")
    lines = [head] + [f"{i}. {prompts[k]}" for i, k in enumerate(keys, 1)] + [example]
    return "\n".join(lines)


def handle_chat_turn(user_prompt: str, messages: list[dict[str, Any]]) -> tuple[str, dict[str, Any] | None]:
    """Handle one Streamlit chat turn and return (reply_text, pipeline_result_or_none)."""
    try:
        # Import lazily: app.py imports this module before its fixture dictionaries exist.
        import app as app_module

        roman_urdu = _detect_roman_urdu(messages)
        rules = _rule_extract(messages, app_module.CITIES)
        try:
            llm = _extract_requirements(messages)
        except Exception as llm_exc:
            # Missing key / network / malformed tool output: carry on with the deterministic parser.
            _LOG.warning("LLM extraction failed (%s); using the rule parser", type(llm_exc).__name__)
            llm = {}
        extracted = _merge_extractions(llm, rules)

        city_name = _clean_city(extracted.get("city"), app_module.CITIES)
        phase = extracted.get("connection_phase")
        mode = extracted.get("system_mode")
        bill_month = extracted.get("bill_kwh_month")
        bill_year = extracted.get("bill_kwh_year")
        raw_appliances = extracted.get("appliances") or []
        appliances = _merge_appliances(raw_appliances)
        export_wanted = extracted.get("export_wanted")
        export_conflict = bool(rules.get("export_conflict"))
        if export_conflict:
            export_wanted = None  # asked again below, with a short note
        backup_needed = extracted.get("backup_needed")
        sanctioned = extracted.get("sanctioned_load_kw")
        h_bk = _extract_backup_hours(messages)
        if h_bk is None:
            h_bk = (llm or {}).get("h_bk")
        if h_bk is None and not (extracted.get("appliances") or []):
            h_bk = rules.get("h_bk")
        battery_pref = extracted.get("battery_preference")
        notice = ""

        # Mode-aware routing: never ask grid questions on off-grid, or battery questions on on-grid.
        if mode == "off_grid":
            export_wanted, backup_needed, sanctioned = False, True, None
        elif mode == "on_grid":
            if backup_needed is True:
                notice = ("Note: on-grid system battery ke baghair hota hai; backup ke liye hybrid ya off-grid chunein.\n\n"
                          if roman_urdu else
                          "Note: an on-grid system has no battery; choose hybrid or off-grid if you need backup.\n\n")
            backup_needed, h_bk, battery_pref = False, 0.0, None
        elif mode == "hybrid" and backup_needed is None:
            backup_needed = True  # hybrid means solar + grid + battery
        if isinstance(h_bk, (int, float)) and h_bk > 0 and backup_needed is None:
            backup_needed = True

        missing: list[str] = []
        if city_name is None:
            missing.append("city")
        if mode not in ("hybrid", "on_grid", "off_grid"):
            missing.append("system_mode")
        if phase not in ("single_phase", "three_phase"):
            missing.append("connection_phase")
        if (bill_month is None and bill_year is None and raw_appliances and len(appliances) != len(raw_appliances)):
            missing.append("appliance_details")
        if (bill_month is None and bill_year is None and not appliances) or (
            bill_month is not None and (not isinstance(bill_month, (int, float)) or bill_month <= 0)
        ) or (bill_year is not None and (not isinstance(bill_year, (int, float)) or bill_year <= 0)):
            missing.append("usage")
        if mode != "off_grid":
            if export_wanted not in (True, False):
                missing.append("export_wanted")
            if export_wanted is True and sanctioned is None:
                missing.append("sanctioned_load_kw")
            if extracted.get("export_approved") is True and extracted.get("approved_kw") is None:
                missing.append("approved_kw")
        if mode != "on_grid":
            if backup_needed not in (True, False):
                missing.append("backup_needed")
            if backup_needed is True and h_bk is None:
                missing.append("h_bk")
            if (mode in ("hybrid", "off_grid") or backup_needed is True) and battery_pref not in ("lfp", "tubular"):
                missing.append("battery_preference")

        catalog = [
            item for item in app_module.INVERTER_CATALOG
            if item.get("phase") == phase and item.get("topology", "hybrid") == ("on_grid" if mode == "on_grid" else "hybrid")
        ]
        if not catalog and phase in ("single_phase", "three_phase") and mode in ("hybrid", "on_grid", "off_grid"):
            # Say which combinations ARE available, so the customer is not left guessing.
            names = {"single_phase": "1-phase", "three_phase": "3-phase"}
            combos = sorted({
                f"{names.get(item.get('phase'), item.get('phase'))} "
                + ("on-grid" if item.get("topology", "hybrid") == "on_grid" else "hybrid / off-grid")
                for item in app_module.INVERTER_CATALOG
            })
            listed = ", ".join(combos)
            hint_1ph = phase == "single_phase" and mode == "on_grid"
            return notice + (f"Hamari equipment list mein is phase aur system ka inverter abhi nahi hai. Yeh dastiyab hain: {listed}."
                             + (" 1-phase ghar ke liye hybrid chunein (battery ke saath; grid bhi istemal hota hai)." if hint_1ph else "")
                             if roman_urdu else
                             f"Our equipment list has no inverter for that phase and system yet. Available: {listed}."
                             + (" For a 1-phase home, choose hybrid (with a battery; it still uses the grid)." if hint_1ph else "")), None
        if export_conflict and mode != "off_grid":
            notice += ("Note: aap ne zero export aur grid ko bijli bechna dono likha hai; dono aik saath nahi ho sakte.\n\n"
                       if roman_urdu else
                       "Note: you asked for both zero export and selling to the grid; only one can apply.\n\n")
        if missing:
            question = _ask_next(missing, extracted, roman_urdu)
            if question.strip() == _previous_assistant(messages).strip():
                # The last reply answered none of the open questions: say so instead of looping verbatim.
                question = ("Shukriya. Is jawab se yeh sawal abhi baqi hain:\n" if roman_urdu
                            else "Thanks. That reply did not cover these yet:\n") + question
            return notice + question, None

        battery_spec = None
        prices = app_module.PRICES_PKR
        if mode in ("hybrid", "off_grid") or backup_needed:
            if battery_pref == "tubular":
                battery_spec = app_module.BATTERY_TUBULAR_12V
                prices = getattr(app_module, "PRICES_PKR_TUBULAR", app_module.PRICES_PKR)
            else:
                battery_spec = app_module.BATTERY_LFP_51V


        all_user_text = " ".join(_user_texts(messages))
        profile = extracted.get("profile") or ("commercial" if re.search(r"\b(shop|dukan|store|business|commercial)\b", all_user_text, re.I) else "home")
        grid_status = extracted.get("grid_status") or "frequent_outages"
        if mode == "off_grid":
            grid_status = "off_grid"
        pipeline_result = run_design_pipeline(
            city=app_module.CITIES[city_name],
            module=app_module.PANEL_580W,
            inverter_catalog=catalog,
            battery_spec=battery_spec,
            ampacity_table=app_module.AMPACITY_TABLE,
            prices=prices,
            lengths_m=app_module.DEFAULT_LENGTHS_M,
            t_imp=55.0,
            t_exp=8.13,
            appliances=appliances or None,
            bill_kwh_month=bill_month,
            bill_kwh_year=bill_year,
            h_bk=float(h_bk) if h_bk is not None else 4.0,
            sanctioned_load_kw=float(sanctioned) if sanctioned is not None else None,
            system_mode=mode,
            grid_status=grid_status,
            backup_needed=backup_needed,
            export_wanted=export_wanted,
            connection_phase=phase,
            a_roof_m2=float(extracted["a_roof_m2"]) if extracted.get("a_roof_m2") is not None else None,
            export_approved=bool(extracted.get("export_approved") or False) and mode != "off_grid",
            approved_kw=float(extracted["approved_kw"]) if extracted.get("approved_kw") is not None else 0.0,
            profile=profile,
            auto_fix=True,
        )
        if isinstance(pipeline_result, dict):
            pipeline_result["design_basis"] = {
                "city": city_name, "mode": mode, "phase": phase,
                "units_month": (float(bill_month) if bill_month else (float(bill_year) / 12.0 if bill_year else None)),
                "h_bk": float(h_bk) if (h_bk is not None and mode != "on_grid") else None,
            }
        return notice + _format_result(pipeline_result, roman_urdu), pipeline_result

    except Exception as exc:
        # Keep the UI responsive without exposing secrets or issuing an unverified quote.
        _LOG.error("chat turn failed: %s: %s", type(exc).__name__, re.sub(r"gsk_[A-Za-z0-9_]+", "gsk_***", str(exc))[:300])
        return (
            "I could not complete this chat turn because of a configuration or processing error. "
            "No quotation has been issued. Please check the application logs and confirm that "
            f"the required dependencies and API secret are configured. (Details: {type(exc).__name__})"
        ), None
