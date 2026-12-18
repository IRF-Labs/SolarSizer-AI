"""SolarSizer conversational intake and verified-result presentation layer."""
from __future__ import annotations

import json
import os
import re
from typing import Any

from groq import Groq
from solarsizer_engine import run_design_pipeline


MODEL_NAME = "openai/gpt-oss-20b"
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
    client = Groq(api_key=api_key)
    response = client.chat.completions.create(
        model=MODEL_NAME,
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

    patterns = (
        r"\b(\d+(?:\.\d+)?)\s*(?:hours?|hrs?|hr|ghant(?:a|e|ay)?)\b.{0,45}\bbackup\b",
        r"\bbackup\b.{0,45}?\b(\d+(?:\.\d+)?)\s*(?:hours?|hrs?|hr|ghant(?:a|e|ay)?)\b",
        r"\b(\d+(?:\.\d+)?)\s*(?:hours?|hrs?|hr|ghant(?:a|e|ay)?)\s+(?:ka\s+)?backup\b",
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
                r"\s*(\d+(?:\.\d+)?)\s*(?:hours?|hrs?|hr|ghant(?:a|e|ay)?)?\s*",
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


def _format_result(result: dict[str, Any], roman_urdu: bool = False) -> str:
    status = result.get("status")
    notes = result.get("required_notes") or []

    if status == "needs_input":
        missing = result.get("missing_inputs") or []
        if missing:
            labels = {
                "city": "your city", "sanctioned_load_kw": "your sanctioned load (kW)",
                "battery_spec": "your battery preference", "module": "solar panel configuration",
                "inverter_catalog": "inverter configuration", "lengths_m": "cable-length assumptions",
            }
            questions = [labels.get(x, x.replace("_", " ").replace(".", " — ")) for x in missing]
            return "I still need the following information before I can run the design: " + ", ".join(questions) + "."

        primary_id = result.get("primary_blocker")
        primary = _check_record(result, primary_id) if primary_id else None
        lines = ["Design rok diya gaya hai: engineering ya regulatory decision darkar hai." if roman_urdu else "The design is paused because an engineering or regulatory decision is required."]
        if primary:
            lines.append(f"Primary blocker [{primary['id']}] {primary['name']}: {primary['message']}")
            if primary.get("fix"):
                lines.append(f"Recommended action: {primary['fix']}")
        for cid in result.get("other_issues") or []:
            check = _check_record(result, cid)
            if check:
                lines.append(f"Additional issue [{check['id']}] {check['name']}: {check['message']}")
        lines.append("Please tell me how you would like to resolve the primary blocker; I will rerun the engineering checks after your response.")
        return "\n\n".join(lines)

    if status == "hard_fail":
        lines = ["Engineering checks ne design block kar diya hai. Koi quotation issue nahi hui." if roman_urdu else "The engineering engine has blocked this design. No quotation has been issued."]
        failures = [c for c in result.get("checks", []) if c.get("severity") == "hard" and not c.get("passed")]
        for check in failures:
            lines.append(f"[{check.get('id')}] {check.get('name')}: {check.get('message')}")
            if check.get("fix"):
                lines.append(f"Recommended action: {check['fix']}")
        if notes:
            lines.append("Required notes: " + " ".join(str(n) for n in notes))
        return "\n\n".join(lines)

    if status != "ok":
        return "The sizing engine returned an unexpected status. No quotation has been issued. Please try again or contact the project team."

    design = result["design"]
    pv = design["pv"]
    inv = design["inverter"]
    strings = design["strings"]
    battery = design.get("battery")
    fin = design["financials"]
    lines = [
        ("Aap ka solar design tamam hard engineering checks pass kar gaya hai. Neeche tamam figures sizing engine se li gayi hain:" if roman_urdu else "Your solar design has passed all hard engineering checks. The following figures are taken directly from the sizing engine:"),
        f"- Solar array: {strings['P_pv_real_final']} kWp ({strings['N_mod_final']} panels).",
        f"- Inverter: {inv['selected_model']} — {inv['p_rated_kw']} kW.",
        f"- String configuration: {strings['N_strings']} string(s), {strings['N_s']} panels per string.",
        f"- Expected annual generation: {pv['E_yr_1']} kWh.",
        f"- Estimated budgetary cost: PKR {fin['C_cap_low']:,.0f} to PKR {fin['C_cap_high']:,.0f}.",
        f"- Estimated first-year savings: PKR {fin['S_1']:,.0f}.",
    ]
    if battery:
        lines.append(f"- Battery: {battery['E_batt_real']} kWh, {battery['N_units']} unit(s), {battery['chemistry']}.")
    else:
        lines.append("- Battery: Not included in this on-grid design.")

    pb_flat = fin.get("PB_flat", fin.get("PB_simple"))
    pb_escalated = fin.get("PB_escalated")
    if pb_flat is not None and pb_escalated is not None:
        lines.append(f"- Indicative payback: {pb_flat} to {pb_escalated} years (flat tariff to escalated tariff scenario).")
    elif pb_flat is not None:
        lines.append(f"- Indicative payback: {pb_flat} years.")
    else:
        lines.append("- Indicative payback: Not available within the engine's reported range.")

    fixes = result.get("fixes_applied") or []
    if fixes:
        lines.append("\nEngineering auto-fixes applied:")
        for fix in fixes:
            lines.append(f"- [{fix.get('check_id')}] {fix.get('action')}")
            if "old_panels" in fix and "new_panels" in fix:
                lines.append(f"  Panel count: {fix['old_panels']} → {fix['new_panels']}.")
            if "old_units" in fix and "new_units" in fix:
                lines.append(f"  Battery units: {fix['old_units']} → {fix['new_units']}.")
    else:
        lines.append("\nNo automatic engineering corrections were required.")

    if notes:
        lines.append("\nRequired notes before purchase:")
        lines.extend(f"- {note}" for note in notes)

    return "\n".join(lines)


def _ask_next(missing: list[str], data: dict[str, Any], roman_urdu: bool = False) -> str:
    if roman_urdu:
        prompts = {
            "city": "Property kis shehar mein hai? Supported cities: Lahore, Quetta, Islamabad, Karachi, Multan aur Peshawar.",
            "connection_phase": "Aap ka electricity connection single-phase hai ya three-phase?",
            "system_mode": "Aap ko hybrid (solar + grid + battery), on-grid (backup ke baghair), ya off-grid system chahiye?",
            "export_wanted": "Kya aap extra bijli grid ko export karna chahte hain (net billing), ya zero-export system chahiye?",
            "usage": "Apne monthly/annual electricity units (kWh) batayein, ya appliances ki quantity, wattage (W) aur daily usage hours share karein. Sirf PKR bill amount kafi nahi.",
            "appliance_details": "Har appliance ki quantity, wattage (W), aur daily usage hours batayein. Main missing electrical load khud estimate nahi karunga.",
            "backup_needed": "Kya grid band hone par aap ko backup chahiye?",
            "sanctioned_load_kw": "Aap ke electricity bill par sanctioned load kitna kW likha hai?",
            "h_bk": "Aap ko kitne ghante ka backup chahiye?",
            "battery_preference": "Aap lithium (LFP) battery prefer karte hain ya tubular lead-acid?",
            "approved_kw": "DISCO ne kitni kW export capacity formally approve ki hai?",
        }
        for key in ("city", "connection_phase", "system_mode", "export_wanted", "usage", "appliance_details", "backup_needed", "sanctioned_load_kw", "h_bk", "battery_preference", "approved_kw"):
            if key in missing:
                return prompts[key]
    if "city" in missing:
        return "Which city is the property in? Supported cities are Lahore, Quetta, Islamabad, Karachi, Multan and Peshawar."
    if "connection_phase" in missing:
        return "Is your electricity connection single-phase or three-phase?"
    if "system_mode" in missing:
        return "Which system do you want: hybrid (solar, grid and battery), on-grid (without backup), or off-grid?"
    if "export_wanted" in missing:
        return "Do you want to export surplus electricity to the grid (net billing), or should the system use zero export?"
    if "appliance_details" in missing:
        return "Please complete the appliance details: for each appliance, provide its quantity, wattage (W), and daily usage hours. I will not estimate missing electrical loads."
    if "usage" in missing:
        return "Please share either your monthly/annual electricity units (kWh) or your appliances with quantity, wattage and daily usage hours. A bill amount in PKR alone is not enough."
    if "backup_needed" in missing:
        return "Do you need backup during grid outages?"
    if "sanctioned_load_kw" in missing:
        return "What is your sanctioned load in kW, as printed on your electricity bill?"
    if "h_bk" in missing:
        return "How many hours of backup do you need?"
    if "approved_kw" in missing:
        return "What export capacity in kW has your electricity provider formally approved?"
    if "battery_preference" in missing:
        return "Which battery type do you prefer: lithium (LFP) or tubular lead-acid?"
    return "Please provide: " + ", ".join(missing) + "."


def handle_chat_turn(user_prompt: str, messages: list[dict[str, Any]]) -> tuple[str, dict[str, Any] | None]:
    """Handle one Streamlit chat turn and return (reply_text, pipeline_result_or_none)."""
    try:
        # Import lazily: app.py imports this module before its fixture dictionaries exist.
        import app as app_module

        extracted = _extract_requirements(messages)
        latest_user_text = " ".join(str(m.get("content", "")) for m in messages if m.get("role") == "user")
        roman_urdu = bool(re.search(r"\b(hai|hain|mein|mujhe|chahiye|ghar|dukan|bijli|kitne|ka|ki|ko|aur|nahin|nahi)\b", latest_user_text, re.I))
        city_name = _clean_city(extracted.get("city"), app_module.CITIES)
        phase = extracted.get("connection_phase")
        mode = extracted.get("system_mode")
        bill_month = extracted.get("bill_kwh_month")
        bill_year = extracted.get("bill_kwh_year")
        raw_appliances = extracted.get("appliances") or []
        appliances = _merge_appliances(raw_appliances)
        export_wanted = extracted.get("export_wanted")
        backup_needed = extracted.get("backup_needed")
        sanctioned = extracted.get("sanctioned_load_kw")
        # Deterministic parsing prevents short follow-up answers (e.g. "4 hours")
        # from being lost by LLM tool extraction.
        h_bk = _extract_backup_hours(messages)
        if h_bk is None:
            h_bk = extracted.get("h_bk")
        battery_pref = extracted.get("battery_preference")

        missing: list[str] = []
        if city_name is None:
            missing.append("city")
        if phase not in ("single_phase", "three_phase"):
            missing.append("connection_phase")
        if mode not in ("hybrid", "on_grid", "off_grid"):
            missing.append("system_mode")
        if export_wanted not in (True, False):
            missing.append("export_wanted")
        if (bill_month is None and bill_year is None and raw_appliances and len(appliances) != len(raw_appliances)):
            missing.append("appliance_details")
        if (bill_month is None and bill_year is None and not appliances) or (
            bill_month is not None and (not isinstance(bill_month, (int, float)) or bill_month <= 0)
        ) or (bill_year is not None and (not isinstance(bill_year, (int, float)) or bill_year <= 0)):
            missing.append("usage")
        if backup_needed not in (True, False):
            missing.append("backup_needed")
        if export_wanted is True and sanctioned is None:
            missing.append("sanctioned_load_kw")
        if extracted.get("export_approved") is True and extracted.get("approved_kw") is None:
            missing.append("approved_kw")
        if backup_needed is True and h_bk is None:
            missing.append("h_bk")
        if (mode in ("hybrid", "off_grid") or backup_needed is True) and battery_pref not in ("lfp", "tubular"):
            missing.append("battery_preference")

        if missing:
            return _ask_next(missing, extracted, roman_urdu), None
        if mode == "on_grid" and backup_needed is True:
            return "An on-grid system in this project is configured without battery backup. If you need backup, please choose hybrid or off-grid; otherwise confirm that backup is not required.", None

        # Keep only values explicitly extracted; use project reference fixtures for equipment and pricing.
        battery_spec = None
        if mode in ("hybrid", "off_grid") or backup_needed:
            battery_spec = (
                app_module.BATTERY_TUBULAR_12V
                if battery_pref == "tubular" else app_module.BATTERY_LFP_51V
            )

        # Filter the shared catalog by the requested phase and system topology.
        catalog = [
            item for item in app_module.INVERTER_CATALOG
            if item.get("phase") == phase and item.get("topology", "hybrid") == ("on_grid" if mode == "on_grid" else "hybrid")
        ]
        if not catalog:
            return "The current equipment catalog has no listed inverter matching that phase and system type. Please choose another phase or system type.", None

        all_user_text = " ".join(str(m.get("content", "")) for m in messages if m.get("role") == "user")
        profile = extracted.get("profile") or ("commercial" if re.search(r"\b(shop|dukan|store|business|commercial)\b", all_user_text, re.I) else "home")
        grid_status = extracted.get("grid_status") or "frequent_outages"
        pipeline_result = run_design_pipeline(
            city=app_module.CITIES[city_name],
            module=app_module.PANEL_580W,
            inverter_catalog=catalog,
            battery_spec=battery_spec,
            ampacity_table=app_module.AMPACITY_TABLE,
            prices=app_module.PRICES_PKR,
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
            export_approved=bool(extracted.get("export_approved") or False),
            approved_kw=float(extracted["approved_kw"]) if extracted.get("approved_kw") is not None else 0.0,
            profile=profile,
            auto_fix=True,
        )
        return _format_result(pipeline_result, roman_urdu), pipeline_result

    except Exception as exc:
        # Keep the UI responsive without exposing secrets or issuing an unverified quote.
        return (
            "I could not complete this chat turn because of a configuration or processing error. "
            "No quotation has been issued. Please check the application logs and confirm that "
            f"the required dependencies and API secret are configured. (Details: {type(exc).__name__})"
        ), None
