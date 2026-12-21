"""SolarSizer conversational intake and verified-result presentation layer."""
from __future__ import annotations

import json
import logging
import os
import math
import re
from typing import Any

from solarsizer_engine import run_brand_neutral_design, run_design_pipeline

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
    messages = _customer_messages(messages)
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
    # A correction of the hours after a design ("sorry, I meant 6 hours", "nahi, 6 ghante") wins over the earlier text.
    latest = user_messages[-1]
    if re.match(r"\s*(?:sorry|nahi|nahin|no|actually|correction|i\s+meant|matlab|galti)\b", latest, re.I):
        for clause in re.split(r"[,;\n]|\.(?!\d)", latest):
            value = _clause_backup_hours(re.sub(r"\b(?:sorry|nahi|nahin|no|actually|correction|i|meant|matlab|"
                                                r"mera|galti|se|hui|oops)\b", " ", clause, flags=re.I))
            if value is not None:
                return value

    for text in reversed(user_messages):
        for pattern in patterns:
            match = re.search(pattern, text, re.I)
            if match and not _negative_at(text, match.start(1)):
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
        numeric_asked = [f for f in _asked_fields(previous_assistant) if f in _NUMERIC_FIELDS]
        if len(numeric_asked) <= 1 and re.search(
                r"backup.{0,50}(?:how many|hours?|kitne|ghante)|(?:how many|kitne).{0,50}backup", previous_assistant, re.I):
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


def _negative_at(text: str, idx: int) -> bool:
    """True when the number starting at idx carries a minus sign ("-500 units"), not a range dash ("300-500")."""
    j = idx - 1
    if j < 0 or text[j] != "-":
        return False
    k = j - 1
    while k >= 0 and text[k] == " ":
        k -= 1
    return k < 0 or not text[k].isdigit()


def _city_aliases(name: str) -> list[str]:
    """Names a customer may type for a city: the full name, the name before brackets, and the bracketed name
    (e.g. "Mingora (Swat)" -> Mingora, Swat; "Nawabshah (Shaheed Benazirabad)" -> Nawabshah, Shaheed Benazirabad)."""
    m = re.match(r"^\s*(.*?)\s*\((.*?)\)\s*$", name)
    return [name] + ([m.group(1), m.group(2)] if m else [])


def _city_pattern(name: str) -> str:
    return "|".join(rf"\b{re.escape(a)}\b" for a in _city_aliases(name))


def _clean_city(city_value: Any, cities: dict[str, dict[str, Any]]) -> str | None:
    if not isinstance(city_value, str):
        return None
    value = city_value.strip().casefold()
    for name in cities:
        if value in (a.casefold() for a in _city_aliases(name)):
            return name
    return None


def _default_surge(name: str) -> float:
    """Start-up surge factor by appliance type, used when the customer gave none (SPEC F1.3 reference values):
    fixed-speed / non-inverter AC, water pump or motor 5.0; fridge, freezer, washing machine 3.0 (an inverter fridge
    or a VFD pump 1.5); inverter AC, fans, lights, TV and other loads 1.0. An AC not stated as an inverter type is
    taken as fixed-speed, the safe side for the inverter's surge rating."""
    n = re.sub(r"[_\-/()]+", " ", str(name).lower())
    soft_start = re.search(r"\b(?:inverter|vfd|variable\s+speed|bldc)\b", n)
    non_inverter = re.search(r"\bnon\s*inverter\b|\bfixed\s*speed\b|\bwithout\s+inverter\b|\bbina\s+inverter\b"
                             r"|\bconventional\b|\bon\s*off\b", n)
    if re.search(r"\b(?:a\.?c|air\s*con\w*|air\s*condition\w*|split\s+unit|window\s+unit)\b", n):
        return 5.0 if (non_inverter or not soft_start) else 1.0
    if re.search(r"\b(?:fridge|refrigerator|freezer|deep\s*freezer|washer|washing|chiller|water\s+dispenser)\b", n):
        return 1.5 if (soft_start and not non_inverter) else 3.0
    if re.search(r"\b(?:pump|motor|moter|tube\s*well|tubewell|bore|borewell|submersible|compressor)\b", n):
        return 1.5 if (soft_start and not non_inverter) else 5.0
    return 1.0


def _merge_appliances(items: Any) -> list[dict[str, Any]]:
    if not isinstance(items, list):
        return []
    cleaned = []
    for item in items:
        if not isinstance(item, dict):
            continue
        try:
            if any(isinstance(item.get(k), bool) for k in ("qty", "wattage", "hours_day", "surge_factor")):
                continue  # a true/false is never a quantity, a wattage or hours
            name = str(item["name"]).strip()
            qty_f = float(item["qty"])
            if not qty_f.is_integer():
                continue
            qty = int(qty_f)
            wattage = float(item["wattage"])
            hours = float(item["hours_day"])
            raw_surge = item.get("surge_factor")
            surge = 1.0 if raw_surge is None else float(raw_surge)
            backup_flag = item.get("is_backup", False)
            is_backup = backup_flag is True or (isinstance(backup_flag, str) and backup_flag.strip().casefold()
                                                in ("true", "yes"))
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
        if not all(math.isfinite(v) for v in (wattage, hours, surge)):
            continue
        if surge == 1.0:  # the extractor leaves 1.0 when the customer gave no figure: use the appliance type
            surge = _default_surge(name)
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


def _array_hint(phase: Any, roman_urdu: bool, check_id: str = "", backup_advice: bool = True) -> str:
    """Chat-actionable advice when the array this load needs exceeds the largest listed inverter's PV input.
    "Fewer backup hours" is offered only when that can help (a battery design with more than 1 h asked)."""
    three = phase == "three_phase"
    if roman_urdu:
        what = "mahana units" + (" ya backup ke ghante" if backup_advice else "") + " kam karein"
        return f"Aap yeh badal sakte hain: {what}" + ("." if three else ", ya three-phase connection chunein.")
    what = "a lower monthly usage" + (" or fewer backup hours" if backup_advice else "")
    if check_id == "C3.8":
        return (f"What you can change here: {what}" + ("" if three else ", or a three-phase connection")
                + " (the strings this load needs do not fit the listed inverter's MPPT inputs).")
    return (f"What you can change here: {what}"
            + (" (the array this load needs is larger than the biggest listed inverter accepts)."
               if three else ", or a three-phase connection (the array this load needs is larger than the biggest "
               "listed inverter accepts)."))

_RU_MISSING_LABELS = {
    "city": "aap ka shehar", "sanctioned_load_kw": "sanctioned load (kW)",
    "battery_spec": "battery ki qism", "module": "solar panel configuration",
    "inverter_catalog": "inverter configuration", "lengths_m": "cable lengths",
}


def _check_line(check: dict[str, Any], label: str, roman_urdu: bool, phase: Any = None,
                backup_advice: bool = True) -> list[str]:
    """One check record as text; in Roman Urdu, a Roman Urdu summary plus the exact engine detail."""
    out = []
    if roman_urdu:
        hint = _RU_CHECK_HINTS.get(str(check.get("id")))
        if hint is None and str(check.get("id")) in _ARRAY_CHECKS:
            hint = ("Is load ke liye zaroori solar array inverter ki PV input had se bara hai. "
                    + _array_hint(phase, True, str(check.get("id")), backup_advice))
        out.append(f"{label} [{check.get('id')}]: {hint}" if hint else f"{label} [{check.get('id')}] {check.get('name')}.")
        out.append(f"Engineering tafseel: {check.get('message')}")
        if check.get("fix"):
            out.append(f"Tajweez (engineering): {check['fix']}")
    else:
        out.append(f"{label} [{check.get('id')}] {check.get('name')}: {check.get('message')}")
        if check.get("fix"):
            out.append(f"Recommended action: {check['fix']}")
        if str(check.get("id")) in _ARRAY_CHECKS:
            out.append(_array_hint(phase, False, str(check.get("id")), backup_advice))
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


ONGRID_OUTAGE_EN = ("During load-shedding this on-grid system switches off (anti-islanding safety): it gives no "
                    "backup power when the grid is down.")
ONGRID_OUTAGE_RU = ("Load-shedding ke dauran yeh on-grid system band ho jata hai (anti-islanding hifazat): bijli jane "
                    "par backup nahi milta.")


def _price_date(fin: dict[str, Any], roman_urdu: bool) -> str:
    d = fin.get("price_as_of")
    if not d:
        return ""
    return f" (qeematein {d} ke mutabiq)" if roman_urdu else f" (prices as of {d})"


def _customer_advisories(result: dict[str, Any]) -> list[str]:
    try:
        from quote_pdf import customer_advisories
        return customer_advisories(result)
    except Exception:
        return []


def _fmt_years(v: Any) -> str:
    try:
        return f"{float(v):.2f}"
    except (TypeError, ValueError):
        return str(v)


def _inverter_line(inv: dict[str, Any], roman_urdu: bool) -> str:
    """The chat's inverter line: the specification while no model is chosen (brand-neutral quote), else the model."""
    if inv.get("quote_label"):
        return (f"{inv['quote_label']} (Results page par model chun kar us ki apni qeemat dekhein)" if roman_urdu
                else f"{inv['quote_label']} (choose a model on the Results page to price it exactly)")
    return f"{inv['selected_model']} — {inv['p_rated_kw']} kW"


def _format_result(result: dict[str, Any], roman_urdu: bool = False, backup_advice: bool | None = None) -> str:
    status = result.get("status")
    notes = result.get("required_notes") or []
    ru = roman_urdu
    basis = result.get("design_basis") or {}
    ph = basis.get("phase")
    if backup_advice is None:  # fewer backup hours can only help a battery design with more than 1 h asked
        h = basis.get("h_bk")
        backup_advice = basis.get("mode") in ("hybrid", "off_grid") and isinstance(h, (int, float)) and h > 1.0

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
            lines.extend(_check_line(primary, "Asal rukawat" if ru else "Primary blocker", ru, ph, backup_advice))
        for cid in result.get("other_issues") or []:
            check = _check_record(result, cid)
            if check:
                lines.extend(_check_line(check, "Mazeed masla" if ru else "Additional issue", ru, ph, backup_advice))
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
            lines.extend(_check_line(check, "Rukawat" if ru else "Blocked by", ru, ph, backup_advice))
        if notes:
            lines.append(("Zaroori notes: " if ru else "Required notes: ") + " ".join(str(n) for n in notes))
        return "\n\n".join(lines)

    if status != "ok":
        return ("Sizing engine ne ghair-mutawaqqa status diya. Koi quotation issue nahi hui. Dobara koshish karein."
                if ru else
                "The sizing engine returned an unexpected status. No quotation has been issued. Please try again or contact the project team.")

    design = result.get("design")
    if not isinstance(design, dict) or not all(isinstance(design.get(k), dict)
                                               for k in ("pv", "inverter", "strings", "financials")):
        return ("Sizing engine ka natija adhoora hai. Koi quotation issue nahi hui. Dobara koshish karein." if ru else
                "The sizing engine returned an incomplete result. No quotation has been issued. Please try again.")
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
            f"- Inverter: {_inverter_line(inv, True)}.",
            f"- Strings: {strings['N_strings']} string, har string mein {strings['N_s']} panels.",
            f"- Saalana andaazan paidawar: {pv['E_yr_1']:,.0f} kWh.",
            f"- Andaazan lagat (budgetary): PKR {fin['C_cap_low']:,.0f} se PKR {fin['C_cap_high']:,.0f}"
            f"{_price_date(fin, True)}.",
            f"- Pehle saal ki andaazan bachat: PKR {fin['S_1']:,.0f}.",
        ]
        if battery:
            aut = f", {int(battery['N_aut'])} raaton ke backup load ke liye" if int(battery.get("N_aut", 1)) > 1 else ""
            lines.append(f"- Battery: {battery['E_batt_real']} kWh, {battery['N_units']} unit, {_chem_label(battery['chemistry'])}{aut}.")
        else:
            lines.append("- Battery: is on-grid design mein battery shamil nahi.")
            lines.append(f"- {ONGRID_OUTAGE_RU}")
    else:
        lines = [
            "Your solar design has passed all hard engineering checks. The following figures are taken directly from the sizing engine:",
            *filter(None, [_basis_line(result, False)]),
            f"- Solar array: {strings['P_pv_real_final']} kWp ({strings['N_mod_final']} panels).",
            f"- Inverter: {_inverter_line(inv, False)}.",
            f"- String configuration: {strings['N_strings']} string(s), {strings['N_s']} panels per string.",
            f"- Expected annual generation: {pv['E_yr_1']:,.0f} kWh.",
            f"- Estimated budgetary cost: PKR {fin['C_cap_low']:,.0f} to PKR {fin['C_cap_high']:,.0f}"
            f"{_price_date(fin, False)}.",
            f"- Estimated first-year savings: PKR {fin['S_1']:,.0f}.",
        ]
        if battery:
            aut = f", sized for {battery['autonomy_label']}" if int(battery.get("N_aut", 1)) > 1 else ""
            lines.append(f"- Battery: {battery['E_batt_real']} kWh, {battery['N_units']} unit(s), {_chem_label(battery['chemistry'])}{aut}.")
        else:
            lines.append("- Battery: Not included in this on-grid design.")
            lines.append(f"- {ONGRID_OUTAGE_EN}")

    pb_flat = fin.get("PB_flat", fin.get("PB_simple"))
    pb_escalated = fin.get("PB_escalated")
    if pb_flat is not None and pb_escalated is not None:
        # Always low - high (once when equal); the escalated figure also counts O&M and battery/inverter replacements.
        lo, hi = (_fmt_years(v) for v in sorted((float(pb_flat), float(pb_escalated))))
        span_en = lo if lo == hi else f"{lo} to {hi}"
        span_ru = lo if lo == hi else f"{lo} se {hi}"
        esc = fin.get("escalation", 0.05)
        esc_pct = f"{float(esc) * 100:g}%" if isinstance(esc, (int, float)) and not isinstance(esc, bool) else "5%"
        lines.append(
            f"- Andaazan payback: {span_ru} saal (saada {_fmt_years(pb_flat)}; {esc_pct}/saal tariff izafa aur "
            f"replacements ke saath {_fmt_years(pb_escalated)})." if ru else
            f"- Indicative payback: {span_en} years (simple {_fmt_years(pb_flat)}; with a {esc_pct}/yr tariff rise and "
            f"replacements {_fmt_years(pb_escalated)})."
        )
    elif pb_flat is None and pb_escalated is not None:
        esc = fin.get("escalation", 0.05)
        esc_pct = f"{float(esc) * 100:g}%" if isinstance(esc, (int, float)) and not isinstance(esc, bool) else "5%"
        lines.append(
            f"- Andaazan payback: {_fmt_years(pb_escalated)} saal ({esc_pct}/saal tariff izafa aur replacements ke "
            "saath; saada payback 25 saal se zyada)." if ru else
            f"- Indicative payback: {_fmt_years(pb_escalated)} years with a {esc_pct}/yr tariff rise and replacements "
            "(simple payback over 25 years)."
        )
    elif pb_flat is not None:
        lines.append(
            f"- Andaazan payback: saada {_fmt_years(pb_flat)} saal; battery/inverter replacement shamil karne par "
            "25 saal mein raqam wapas nahi aati." if ru else
            f"- Indicative payback: simple {_fmt_years(pb_flat)} years; not repaid within 25 years once "
            "battery/inverter replacements are counted."
        )
    else:
        lines.append("- Andaazan payback: engine ki range mein dastiyab nahi." if ru
                     else "- Indicative payback: Not available within the engine's reported range.")
    if fin.get("tariff_note"):
        t_note = fin["tariff_note"]
        if ru:
            rate = (fin.get("model_inputs") or {}).get("t_imp")
            t_note = (f"Bachat ek hi flat rate {rate:g} PKR/unit par lagayi gayi hai (asal bill slab ke hisaab se hota hai)."
                      if isinstance(rate, (int, float)) else t_note)
        lines.append(f"- {t_note}")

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

    advisories = _customer_advisories(result)
    if advisories:
        lines.append("\nIn baaton ki tasdeeq karein (engineering mashwara):" if ru else "\nPlease check before purchase:")
        lines.extend(f"- {a}" for a in advisories)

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
    "city": "Which city is the house or shop in?",
    "connection_phase": "Is the house wiring/connection single-phase or three-phase?",
    "system_mode": "Which system: hybrid (solar + grid + battery), on-grid (no battery) or off-grid (no grid at all)?",
    "usage": "Monthly electricity units (kWh), e.g. \"600 units\". A PKR bill amount alone is not enough.",
    "appliance_details": "For each appliance: quantity, watts (W) and daily hours. I will not guess missing loads.",
    "export_wanted": "Grid export: net billing (export surplus) or zero export?",
    "sanctioned_load_kw": "Sanctioned load in kW, as printed on your bill?",
    "backup_needed": "Do you need battery backup during load-shedding? (yes / no)",
    "h_bk": "How many hours of backup do you need?",
    "battery_preference": "Battery type: lithium (LFP) or tubular lead-acid?",
    "approved_kw": "What export capacity (kW) has your DISCO formally approved?",
}
_PROMPTS_RU = {
    "city": "Ghar ya dukaan kis shehar mein hai?",
    "connection_phase": "Ghar ki wiring/connection single-phase hai ya three-phase?",
    "system_mode": "Kaunsa system: hybrid (solar + grid + battery), on-grid (battery ke baghair) ya off-grid (grid bilkul nahi)?",
    "usage": "Mahana bijli units (kWh), maslan \"600 units\". Sirf PKR bill kafi nahi.",
    "appliance_details": "Har appliance ki tadaad, watts (W) aur rozana ghante batayein. Main missing load khud andaza nahi lagaunga.",
    "export_wanted": "Grid export: net billing (extra bijli grid ko) ya zero export?",
    "sanctioned_load_kw": "Bill par sanctioned load kitna kW likha hai?",
    "backup_needed": "Load-shedding mein battery backup chahiye? (haan / nahi)",
    "h_bk": "Kitne ghante ka backup chahiye?",
    "battery_preference": "Battery: lithium (LFP) ya tubular lead-acid?",
    "approved_kw": "DISCO ne kitni kW export capacity formally approve ki hai?",
}
# The rule parser reads monthly units only; only with the online extractor does the usage question also invite an
# appliance list (quantity, watts, daily hours).
_USAGE_SMART = {
    "en": "Monthly electricity units (kWh), e.g. \"600 units\" (or appliances with quantity, watts and daily hours). "
          "A PKR bill amount alone is not enough.",
    "ru": "Mahana bijli units (kWh), maslan \"600 units\" (ya appliances: tadaad, watts aur rozana ghante). "
          "Sirf PKR bill kafi nahi.",
}
# Off-grid has no grid, so "backup" means the hours the battery alone runs the house (evening and night, no sun).
_H_BK_OFF_GRID = {
    "en": "Off-grid has no grid: how many hours of battery backup should run the house when there is no sun "
          "(evening and night)? Example: 8 hours",
    "ru": "Off-grid mein grid nahi hota: dhoop na hone par (shaam aur raat) battery backup kitne ghante ghar "
          "chalaye? Maslan: 8 ghante",
}
# Which inverter topologies can serve each system mode (a hybrid inverter can also run off-grid).
_TOPOLOGIES_FOR_MODE = {"on_grid": ("on_grid",), "hybrid": ("hybrid",), "off_grid": ("hybrid", "off_grid")}
# Tap options for the city question: the largest cities; every other supported city can be typed.
TAP_CITIES = ("Lahore", "Karachi", "Islamabad", "Quetta", "Multan", "Peshawar", "Hyderabad", "Faisalabad")

# Cities without verified climate data in the engine, mapped to the nearest listed city with a similar
# climate (None = no listed city is a safe stand-in, e.g. very cold northern areas).
UNLISTED_CITY_HINTS: dict[str, str | None] = {
    "Rawalpindi": "Islamabad", "Pindi": "Islamabad", "Murree": "Islamabad", "Abbottabad": "Islamabad",
    "Muzaffarabad": "Islamabad", "Mirpur": "Islamabad", "Jhelum": "Islamabad", "Attock": "Islamabad",
    "Sialkot": "Lahore", "Gujranwala": "Lahore", "Gujrat": "Lahore", "Sheikhupura": "Lahore", "Kasur": "Lahore",
    "Okara": "Lahore", "Sahiwal": "Lahore", "Sargodha": "Faisalabad", "Jhang": "Faisalabad", "Chiniot": "Faisalabad",
    "Bahawalpur": "Multan", "Rahim Yar Khan": "Multan", "Dera Ghazi Khan": "Multan", "Muzaffargarh": "Multan",
    "Khanewal": "Multan", "Vehari": "Multan", "Bahawalnagar": "Multan", "Layyah": "Multan",
    "Sukkur": "Hyderabad", "Larkana": "Hyderabad", "Nawabshah": "Hyderabad", "Jacobabad": "Hyderabad",
    "Mirpurkhas": "Hyderabad", "Thatta": "Hyderabad", "Badin": "Hyderabad", "Sibi": "Hyderabad",
    "Gwadar": "Karachi", "Turbat": "Karachi", "Pasni": "Karachi", "Ormara": "Karachi",
    "Mardan": "Peshawar", "Swabi": "Peshawar", "Charsadda": "Peshawar", "Nowshera": "Peshawar", "Kohat": "Peshawar",
    "Bannu": "Peshawar", "Dera Ismail Khan": "Peshawar", "Mingora": "Peshawar", "Swat": "Peshawar",
    "Ziarat": "Quetta", "Zhob": "Quetta", "Loralai": "Quetta", "Chaman": "Quetta", "Pishin": "Quetta",
    "Kalat": "Quetta", "Mastung": "Quetta", "Khuzdar": "Quetta",
    "Gilgit": None, "Skardu": None, "Chitral": None, "Hunza": None,
}


def _unlisted_city_note(text: str, roman_urdu: bool) -> str:
    """Explain why a named city is not accepted and suggest the nearest listed one (empty if none named)."""
    import app as app_module

    found = None
    supported = {c.casefold() for c in app_module.CITIES}
    for name in sorted(UNLISTED_CITY_HINTS, key=len, reverse=True):
        if name.casefold() in supported or any(name.casefold() in c for c in supported):
            continue  # now supported with its own climate data
        if re.search(rf"\b{re.escape(name)}\b", text, re.I):
            found = name
            break
    if found is None:
        return ""
    near = UNLISTED_CITY_HINTS[found]
    if roman_urdu:
        why = (f"{found} abhi hamari verified list mein nahi hai (har shehar ke liye dhoop aur garmi/sardi ka "
               "check kiya hua data chahiye, jis par safety checks chalte hain). ")
        tip = (f"Qareebi milte julte mausam wala shehar chunein, maslan {near}; design usi shehar ke data par hoga.\n\n"
               if near else "Is ilaqe jaisa sard mausam hamari list ke kisi shehar ka nahi, is liye abhi design mumkin nahi.\n\n")
    else:
        why = (f"{found} is not in our verified city list yet (each city needs checked sun and temperature data, "
               "which the safety checks use). ")
        tip = (f"Please choose the nearest listed city with a similar climate, e.g. {near}; the design will use "
               "that city's data.\n\n" if near else
               "No listed city has a climate this cold, so we cannot design for it yet.\n\n")
    return why + tip


_ASK_ORDER = ("city", "system_mode", "connection_phase", "usage", "appliance_details", "export_wanted",
              "sanctioned_load_kw", "backup_needed", "h_bk", "battery_preference", "approved_kw")
_BOOL_FIELDS = ("backup_needed", "export_wanted")
_NUMERIC_FIELDS = ("usage", "sanctioned_load_kw", "h_bk", "approved_kw")


_PRESET_RUN_RE = re.compile(r"^\s*Run preset:\s")


def _is_preset_message(m: Any) -> bool:
    """A sidebar demo-preset run stored in the chat history (its name is not something the customer said)."""
    if not isinstance(m, dict):
        return False
    if m.get("source") == "preset":
        return True
    return m.get("role") == "user" and bool(_PRESET_RUN_RE.match(str(m.get("content", ""))))


def _customer_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The conversation without sidebar preset runs (and the app's reply to them)."""
    out: list[dict[str, Any]] = []
    skip_reply = False
    for m in messages:
        if _is_preset_message(m):
            skip_reply = m.get("role") == "user"
            continue
        if skip_reply and isinstance(m, dict) and m.get("role") == "assistant":
            skip_reply = False
            continue
        skip_reply = False
        out.append(m)
    return out


def _user_texts(messages: list[dict[str, Any]]) -> list[str]:
    return [str(m.get("content", "")) for m in _customer_messages(messages)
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
    if "usage" not in asked and (_USAGE_SMART["en"] in text or _USAGE_SMART["ru"] in text):
        asked.append("usage")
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
            before = text[max(0, m.start() - 14):m.start()]
            corrected = re.search(r"\b(?:nahi|nahin|no)[\s,]+(?:nahi|nahin|no)[\s,]*$", before, re.I)
            # A negation belongs to the same message line: "LFP" at the end of one message is not negated by a
            # later message that starts with "nahi, 6 ghante".
            if skip_negated and not corrected and (  # "nahi nahi single phase" corrects; it is not a negation
                re.match(r"[ \t]*(?:hai[ \t]*)?(?:nahi|nahin|nai|not)\b", text[m.end():m.end() + 14], re.I)
                or re.search(r"\b(?:not|no|nahi)[ \t]*$", text[max(0, m.start() - 6):m.start()], re.I)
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
    if any(_negative_at(text, m.start(1)) for m in _DURATION_RE.finditer(text)):
        return None  # "-4 hours" is not a backup duration: ask again
    rest = _DURATION_RE.sub(" ", text)
    if any(tok not in _FILLER for tok in re.findall(r"[a-z']+|\d+(?:\.\d+)?", rest)):
        return None
    v = max(float(x) for x in found[0] if x)
    return v if 0 < v <= 24 else None


_EXPORT_NO = (r"\bzero\s*-?\s*exp\w*|\bno\s*-?\s*export\b|export\s+(?:nahi|nahin|nai|na)\b"
              r"|without\s+(?:grid\s+)?export|\bnon[\s-]*export"
              r"|\b(?:don'?t|do\s+not|not|no|never|nahi|nahin)\s+(?:want\s+to\s+|wanna\s+|going\s+to\s+)?"
              r"(?:(?:ever|really|actually|even|at\s+all)\s+)?sell\w*(?:\s+\w+){0,4}"
              r"|\b(?:sell|bech|baich)\w*\s+(?:karna\s+|krna\s+)?(?:nahi|nahin|nai)\b"
              r"|\b(?:nahi|nahin|nai)\s+(?:bech|baich)\w*"
              # English refusals of export / net billing: "no net metering please", "we do not want net billing",
              # "not interested in net metering", "I never want to export", "don't want export".
              r"|\b(?:no|not|never|don'?t|do\s+not)(?:\s+\w+){0,3}?\s+(?:net\s*-?\s*(?:bill|meter)\w*|export\w*"
              r"|green\s*-?\s*meter\w*)\b"
              r"|\bgreen\s*-?\s*meter\w*\s+(?:\w+\s+){0,2}(?:nahi|nahin|nai)\b")
_EXPORT_YES = (r"\bnet\s*-?\s*(?:bill\w*|meter\w*)\b|\bgreen\s*-?\s*meter\w*\b"
               r"|(?<!zero\s)(?<!zero-)(?<!zero)(?<!no\s)(?<!non\s)(?<!non-)\bexport\s+(?:karna|chahiye|chahta|chahti|wanted|yes)\b"
               r"|\bwant\s+(?:to\s+)?export\b"
               r"|\bsell\w*\s+(?:\w+\s+){0,3}(?:to\s+|back\s+to\s+)?(?:the\s+)?grid\b"
               r"|\b(?:grid|wapda|disco|lesco|iesco|fesco|gepco|mepco|pesco|hesco|sepco|qesco|kelectric|k-electric|company)"
               r"\s+ko\s+(?:\w+\s+){0,2}(?:bech|baich|sell)\w*"
               r"|\b(?:bijli\s+)?(?:bech|baich)(?:ni|na|nay|ne)\s+(?:hai|he|hain|chahiye|chahta|chahti)\b")


def _export_hits(text: str) -> list[tuple[int, bool]]:
    """Export intent statements in order: (position, wants_export). A 'sell' inside a negated phrase
    ("don't want to sell to the grid", "grid ko sell nahi karna") counts only as no-export."""
    no = [(m.start(), m.end()) for m in re.finditer(_EXPORT_NO, text, re.I)]
    hits = []
    for a, b in no:
        # "zero export nahi (chahiye)" / "not zero export" = NOT zero export: refusing a no-export phrase means export.
        phrase = text[a:b]
        flipped = bool(re.match(r"\s*(?:nahi|nahin|nai)\b", text[b:b + 12], re.I)
                       or (re.search(r"\bzero\b", phrase, re.I)
                           and (re.match(r"(?:not|no|never)\b", phrase, re.I)
                                or re.search(r"\b(?:not|no|never)\s+$", text[max(0, a - 8):a], re.I))))
        hits.append((a, flipped))
    for m in re.finditer(_EXPORT_YES, text, re.I):
        if any(a <= m.start() < b or m.start() <= a < m.end() for a, b in no):
            continue
        tail = text[m.end():m.end() + 25]
        if re.match(r"\s*(?:karna\s+|krna\s+)?(?:nahi|nahin|nai)\b|\s*(?:\w+\s+){0,2}(?:nahi|nahin|nai)\b", tail, re.I):
            hits.append((m.start(), False))
            continue
        hits.append((m.start(), True))
    return sorted(hits)


_APPROVAL_NEGATION = (r"\b(?:no|not|never|without|pending|awaiting|await|waiting|applied|apply|applying|"
                      r"yet|nahi|nahin|nai|na|abhi)\b|n't\b")


def _approval_statement(text: str) -> float | bool | None:
    """Export approval in the customer's words: the approved kW (float); True when an approval is stated without a
    kW (the kW is then asked); False when an approval is mentioned but negated or still pending; None when approval
    is not mentioned."""
    for m in re.finditer(r"\bapprov\w*", text, re.I):
        # the sentence piece around the word (up to the next comma / full stop)
        start = max(text.rfind(",", 0, m.start()), text.rfind(".", 0, m.start()), text.rfind("\n", 0, m.start())) + 1
        ends = [i for i in (text.find(",", m.end()), text.find(".", m.end()), text.find("\n", m.end())) if i >= 0]
        piece = text[start:min(ends) if ends else len(text)]
        if re.search(_APPROVAL_NEGATION, piece, re.I):
            return False
        k = re.search(r"(?<![\d.\-])(\d+(?:\.\d+)?)\s*kw\b", piece, re.I)
        return float(k.group(1)) if k else True
    return None


def _rule_extract(messages: list[dict[str, Any]], cities: dict[str, Any]) -> dict[str, Any]:
    """Deterministic extraction of shorthand English / Roman Urdu replies. Never guesses loads."""
    texts = _user_texts(messages)
    joined = "\n".join(texts)
    out: dict[str, Any] = {}

    # City: last supported city named
    city_pats = {name: _city_pattern(name) for name in cities}
    out["city"] = _last_match(city_pats, joined, skip_negated=True)  # "Lahore, not Quetta" / "Quetta nahi"

    out["connection_phase"] = _last_match({
        "single_phase": r"\b(?:1|one|single|ek|aik)\s*-?\s*(?:phase|ph)\b",
        "three_phase": r"\b(?:3|three|teen)\s*-?\s*(?:phase|ph)\b",
    }, joined, skip_negated=True)

    out["system_mode"] = _last_match({
        # "no grid export" / "without grid export" is zero export, not a site without a grid
        "off_grid": (r"\boff\s*-?\s*grid\b|\boffgrid\b|grid\s+(?:nahi|nahin|nai)\s+hai"
                     r"|\bno\s+grid\b(?!\s*-?\s*(?:export|feed|sell))|without\s+(?:the\s+)?grid\b(?!\s*-?\s*(?:export|feed|sell))"),
        "on_grid": (r"\bon\s*-?\s*grid\b|\bongrid\b|\bgrid[\s-]*tied\b"
                    r"|\bbina\s+battery\b|\bbattery\s+ke\s+(?:baghair|bagair|baghir|beghair|begair)\b"),
        "hybrid": r"\bhybrid\b",
    }, joined, skip_negated=True)  # "hybrid, not off-grid" / "off-grid nahi chahiye" keep the other mode

    export_hits = _export_hits(joined)
    out["export_wanted"] = export_hits[-1][1] if export_hits else None
    # One message asking for both (e.g. "zero export and sell extra to grid"): ask instead of picking one.
    latest_values = {v for _, v in _export_hits(texts[-1] if texts else "")}
    out["export_conflict"] = latest_values == {True, False}
    if out.get("system_mode") == "off_grid" and True in latest_values:
        # Off-grid has no grid connection, so export / net metering cannot apply: say so, never silently drop it.
        out["export_conflict"] = True

    backup = _last_match({
        True: (r"(?<!\bno\s)\bbackup\s+(?:chahiye|chahye|chaiye|needed|required|zaroori)\b"
               r"|(?<!n't\s)(?<!dont\s)(?<!not\s)\bneed\s+(?:a\s+)?backup\b|\bwith\s+backup\b"),
        False: (r"\bno\s+backup\b|\bbackup\s+(?:nahi|nahin|nai|na)\b|\bwithout\s+backup\b|\bbackup\s+not\s+needed\b"
                r"|\b(?:don'?t|do\s+not|does\s+not|doesn'?t)\s+need\s+(?:a\s+|any\s+)?backup\b"
                r"|\bbackup\s+ki\s+(?:zaroorat|zarurat|zarorat)\s+(?:nahi|nahin|nai)\b"
                r"|\bbina\s+battery\b|\bbattery\s+ke\s+(?:baghair|bagair|baghir|beghair|begair)\b"),
    }, joined)
    out["backup_needed"] = backup

    out["battery_preference"] = _last_match({
        "lfp": r"\blfp\b|\blithium\b|\bli[\s-]*ion\b",
        "tubular": r"\btubular\b|\blead[\s-]*acid\b",
    }, joined, skip_negated=True)  # "tubular, lithium nahi" / "LFP, not tubular"

    # Units: "600 units", "600 kWh/month", "7200 units per year"
    bill_m = bill_y = None
    for text in texts:
        seasonal: list[float] = []
        # commas only as thousands separators ("1,200"); "600,4" is not 6004
        for m in re.finditer(r"(?<![\d,.])(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)\s*(?:units?|kwh|unit)\b([^\n\d]{0,25})",
                             text, re.I):
            val = float(m.group(1).replace(",", ""))
            ctx = text[max(0, m.start() - 20):m.end() + 12].lower()
            if re.search(r"\b(?:summer|winter|garmi|garmiyon|sardi|sardiyon|garmiyan|sardiyan)\b", ctx):
                seasonal.append(val)
            tail = m.group(2).lower()
            if val <= 0 or _negative_at(text, m.start(1)):
                continue  # "-500 units" is not usage: leave it unanswered so it is asked again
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
        if len(seasonal) >= 2 and bill_y is None:
            # summer and winter bills in one message: size on the average month, not on whichever came last
            bill_m = round(sum(seasonal) / len(seasonal), 1)
    out["bill_kwh_month"], out["bill_kwh_year"] = bill_m, bill_y

    # Roof area in the customer's words: "roof 20 m2", "chhat 200 sq ft", "40 square meter roof"
    roof = None
    _UNIT = r"(m2|m²|sq\.?\s*m(?:eters?|etres?)?\b|square\s*met(?:er|re)s?|sq\.?\s*f(?:ee)?t|sqft|square\s*f(?:ee|oo)t)"
    for text in texts:
        for m in re.finditer(rf"\b(?:roof|chhat|chhath|chat)\b(?:\s+(?:area|ka|ki|size|space|is|hai|of|about|around|"
                             rf"approx|takriban|area:|=|:))*\s*[:=]?\s*(\d+(?:\.\d+)?)\s*{_UNIT}"
                             rf"|(\d+(?:\.\d+)?)\s*{_UNIT}\s+(?:\w+\s+){{0,2}}(?:roof|chhat)\b", text, re.I):
            num, unit = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
            if _negative_at(text, m.start(1) if m.group(1) else m.start(3)):
                continue
            v = float(num)
            roof = round(v * 0.092903, 2) if re.search(r"f(?:ee|oo)?t", unit, re.I) else v
    out["a_roof_m2"] = roof if (roof is not None and roof > 0) else None

    # Export approval stated by the customer ("DISCO approved 5 kW export", "approved 5 kW"). A negated or pending
    # approval ("no approval yet", "approval not yet received", "applied for approval", "approval abhi nahi") is
    # never an approval: export stays at 0 W.
    approved_kw, approval_denied = None, False
    for text in texts:
        state = _approval_statement(text)
        if state is None:
            continue
        approved_kw, approval_denied = (None, True) if state is False else (state, False)
    if approved_kw is True:  # approval stated without a kW: approved, and the kW is asked
        out["export_approved"], out["approved_kw"] = True, None
    else:
        out["export_approved"] = True if approved_kw else (False if approval_denied else None)
        out["approved_kw"] = approved_kw

    sanc = None
    for text in texts:
        m = re.search(r"sanction\w*(?:\s+load)?\D{0,15}?(\d+(?:\.\d+)?)\s*kw|(\d+(?:\.\d+)?)\s*kw\s+sanction", text, re.I)
        if m:
            idx = m.start(1) if m.group(1) else m.start(2)
            if _negative_at(text, idx):
                sanc = None  # "-5 kW" is not a sanctioned load: asked again
                continue
            sanc = float(m.group(1) or m.group(2))
            # Self-correction after it ("..., nahi nahi single phase 5 kw hai"): the corrected kW wins.
            fix = re.search(r"\b(?:nahi|nahin|no)[\s,]+(?:nahi|nahin|no)\b(.*)", text[m.end():], re.I)
            if fix:
                m2 = re.search(r"(?<![\d.])(\d+(?:\.\d+)?)\s*kw\b", fix.group(1), re.I)
                if m2:
                    sanc = float(m2.group(1))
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
    if "export_wanted" in asked_bools and re.search(r"\bor\s+zero\s+export|\bya\s+zero\s+export",
                                                     _previous_assistant(messages), re.I):
        # "net billing or zero export?" is an either/or question: a bare yes/no answers neither (asked again).
        asked_bools = [f for f in asked_bools if f != "export_wanted"]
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
    out["ambiguous_number"] = False
    bare = re.fullmatch(r"\s*(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?\s*", latest)
    if bare and len([f for f in asked if f in _NUMERIC_FIELDS]) > 1:
        out["ambiguous_number"] = True  # "20" after a message asking units AND hours: ask which, fill neither
    elif "usage" in asked and bill_m is None and bill_y is None and bare:
        val = float(bare.group(1).replace(",", "") + (bare.group(2) or ""))
        if val > 0:
            out["bill_kwh_month"] = val
    return out


def _num(value: Any, lo: float, hi: float) -> float | None:
    """A finite number in (lo, hi] from the extractor: int/float, or a string that is only a number with an optional
    unit word ("600", "5 kW", "20 m2"). Booleans are never numbers."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        v = float(value)
    elif isinstance(value, str):
        m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(?:kw|kwh|units?|m2|m²|sq\s*m|h|hrs?|hours?|ghante|%)?\s*", value, re.I)
        if not m:
            return None
        v = float(m.group(1))
    else:
        return None
    return v if (math.isfinite(v) and lo < v <= hi) else None


def _flag(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        v = value.strip().casefold()
        if v in ("true", "yes", "y", "haan", "ji"):
            return True
        if v in ("false", "no", "n", "nahi", "nahin"):
            return False
    return None


def _enum(value: Any, table: dict[str, str]) -> str | None:
    if not isinstance(value, str):
        return None
    key = re.sub(r"[\s_\-]+", " ", value.strip().casefold())
    return table.get(key)


_PHASE_WORDS = {"single phase": "single_phase", "1 phase": "single_phase", "one phase": "single_phase",
                "single": "single_phase", "1ph": "single_phase", "three phase": "three_phase",
                "3 phase": "three_phase", "three": "three_phase", "3ph": "three_phase"}
_MODE_WORDS = {"hybrid": "hybrid", "on grid": "on_grid", "ongrid": "on_grid", "grid tied": "on_grid",
               "net metering": "on_grid", "off grid": "off_grid", "offgrid": "off_grid"}
_BATTERY_WORDS = {"lfp": "lfp", "lithium": "lfp", "lithium ion": "lfp", "li ion": "lfp", "lifepo4": "lfp",
                  "tubular": "tubular", "lead acid": "tubular", "tall tubular": "tubular"}


def _clean_llm(llm: Any, cities: dict[str, Any], user_text: str) -> dict[str, Any]:
    """Validate and normalise every field the online extractor returned (type, enum, case, range). Anything that is
    not a clean value becomes None. Approval of export and roof area are kept only when the customer's own text has
    them (with the same number); profile is decided from the customer's words alone."""
    raw = llm if isinstance(llm, dict) else {}
    out: dict[str, Any] = {}
    city = raw.get("city")
    if isinstance(city, str):
        hits = [name for name in cities if re.search(_city_pattern(name), city, re.I)]
        out["city"] = hits[0] if len(hits) == 1 else None
    else:
        out["city"] = None
    # The phase decides the inverter and the 1-phase export limit: kept only when the customer mentioned the phase.
    phase_words = r"\bphase\b|\bph\b|\bphases\b|\bsingle\b|\bthree\b|\bteen\b|3\s*Φ|1\s*Φ"
    out["connection_phase"] = (_enum(raw.get("connection_phase"), _PHASE_WORDS)
                               if re.search(phase_words, user_text, re.I) else None)
    out["system_mode"] = _enum(raw.get("system_mode"), _MODE_WORDS)
    out["battery_preference"] = _enum(raw.get("battery_preference"), _BATTERY_WORDS)
    out["grid_status"] = _enum(raw.get("grid_status"), {"reliable": "reliable", "frequent outages": "frequent_outages"})
    out["bill_kwh_month"] = _num(raw.get("bill_kwh_month"), 0.0, 100000.0)
    out["bill_kwh_year"] = _num(raw.get("bill_kwh_year"), 0.0, 1200000.0)
    out["sanctioned_load_kw"] = _num(raw.get("sanctioned_load_kw"), 0.0, 1000.0)
    out["h_bk"] = _num(raw.get("h_bk"), 0.0, 72.0)
    for key in ("export_wanted", "backup_needed"):
        out[key] = _flag(raw.get(key))
    out["appliances"] = raw.get("appliances") if isinstance(raw.get("appliances"), list) else []

    def _stated(value: float | None, words: str) -> float | None:
        if value is None or not re.search(words, user_text, re.I):
            return None
        shown = f"{value:g}"
        return value if re.search(rf"(?<![\d.]){re.escape(shown)}(?![\d])", user_text) else None

    out["a_roof_m2"] = _stated(_num(raw.get("a_roof_m2"), 0.0, 100000.0), r"\b(?:roof|chhat|chhath|chat)\b")
    # Approval only when the customer's own text states a (non-negated) approval with that kW.
    stated = _approval_statement(user_text)
    approved = _flag(raw.get("export_approved"))
    out["export_approved"] = approved if (approved is not True or isinstance(stated, float)) else None
    kw_llm = _num(raw.get("approved_kw"), 0.0, 1000.0)
    out["approved_kw"] = kw_llm if (isinstance(stated, float) and kw_llm == stated) else None
    return out


def _merge_extractions(llm: dict[str, Any], rules: dict[str, Any]) -> dict[str, Any]:
    """What the customer stated in their own words (the rule parser) wins; the online extractor fills only what the
    rules could not read."""
    merged = dict(llm or {})
    for key, value in rules.items():
        if value is not None:
            merged[key] = value
    return merged


def _detect_roman_urdu(messages: list[dict[str, Any]]) -> bool:
    """Roman Urdu if any of the last 3 typed user messages uses common Roman Urdu words. Tapped options ("500 units",
    "1 phase") carry no language, so they never switch the reply language."""
    taps = _tap_texts()
    users = [m for m in _customer_messages(messages)
             if m.get("role") == "user" and isinstance(m.get("content", ""), str)]
    typed = [str(m["content"]) for m in users if m.get("source") != "tap" and str(m["content"]).strip() not in taps]
    recent = " ".join(typed[-3:] or [str(m["content"]) for m in users][-3:])
    return bool(re.search(
        r"\b(hai|hain|hoon|mein|mujhe|humein|chahiye|chahye|ghar|dukan|bijli|kitne|kitna|ka|ki|ko|aur|nahin|nahi|"
        r"ghante|ghanta|haan|jee|shehar|wala|wali|karna|batayein)\b", recent, re.I))


def _ask_next(missing: list[str], data: dict[str, Any], roman_urdu: bool = False, smart: bool = True) -> str:
    """Ask every missing field in ONE short numbered message (batched intake)."""
    prompts = dict(_PROMPTS_RU if roman_urdu else _PROMPTS_EN)
    if data.get("system_mode") == "off_grid":
        prompts["h_bk"] = _H_BK_OFF_GRID["ru" if roman_urdu else "en"]
    if smart:
        prompts["usage"] = _USAGE_SMART["ru" if roman_urdu else "en"]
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
    lines = [head] + [f"{i}. {prompts[k]}" for i, k in enumerate(keys, 1)]
    return "\n".join(lines) + "\n\n" + example  # blank line: the example is not part of the last numbered item


def _max_backup_hint(result: Any, run_kwargs: dict[str, Any], mode: str | None, phase: str | None,
                     h_bk: Any, roman_urdu: bool) -> str:
    """When the array needed for the asked backup is too big for every listed inverter of this phase (C4.3 / C3.6),
    find the most whole backup hours that DO pass, and offer them (the design itself is not changed)."""
    if not isinstance(result, dict) or result.get("status") != "hard_fail" or mode == "on_grid":
        return ""
    if not isinstance(h_bk, (int, float)) or h_bk <= 1:
        return ""
    failed = {c.get("id") for c in result.get("checks", []) if c.get("severity") == "hard" and not c.get("passed")}
    if not failed & {"C4.3", "C3.6"}:
        return ""
    for h in range(int(math.ceil(h_bk)) - 1, 0, -1):
        if run_design_pipeline(**dict(run_kwargs, h_bk=float(h))).get("status") == "ok":
            ph = "1-phase" if phase == "single_phase" else "3-phase"
            if roman_urdu:
                return (f"\n\nTajweez: {ph} par hamari list ke inverter zyada se zyada {h} ghante backup utha sakte hain. "
                        f"\"{h} ghante\" likhein" + (", ya 3-phase connection ho to 3 phase batayein." if phase == "single_phase" else "."))
            return (f"\n\nSuggestion: on {ph}, the inverters we list can carry at most {h} hours of backup. "
                    f"Reply \"{h} hours\"" + (", or tell us if you have a 3-phase connection." if phase == "single_phase" else "."))
    return ""


# "You choose" / "khud se design kar do": the customer leaves a choice to us. A safe default is used and stated.
_DELEGATE_RE = re.compile(
    r"\bkhud\s+(?:se\s+)?(?:design|chun|choose|decide|faisla|select)|\bkhud\s+se\b[^.\n]{0,25}?\b(?:design|bana|kar|kr|chun)"
    r"|\b(?:aap|ap|tum)\s+(?:hi\s+|khud\s+)?(?:chun|choose|decide|select|faisla\s+kar|dekh)\w*"
    r"|\byou\s+(?:choose|decide|pick|select)\b|\byour\s+choice\b|\bapni\s+marzi\b|\bjo\s+(?:behtar|best|munasib)\b"
    r"|\bwhatever\s+is\s+best\b|\bnot\s+sure\b|\bpata\s+nahi\b|\bmaloom\s+nahi\b|\bdon'?t\s+know\b", re.I)
# Field named just before a "you choose" ("Battery: aap chun lein"); no field named = every choice field.
_DELEGATE_FIELDS = (("battery_preference", r"batter|bateri"), ("export_wanted", r"export|billing|metering"),
                    ("system_mode", r"system"), ("h_bk", r"backup|ghante|hours"), ("connection_phase", r"phase"))
_SIZE_DESIGN_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*(?:kwp|kw)\s+(?:ka\s+)?system\s+(?:hi\s+)?(?:design|bana|laga)"
    r"|design\s+(?:me\s+|us\s+)?(?:a\s+)?(\d+(?:\.\d+)?)\s*(?:kwp|kw)\s+system", re.I)


def _delegated_fields(texts: list[str]) -> set[str]:
    """Fields the customer left to us across their messages ("aap chun lein", "you choose", "khud se design kar do")."""
    fields: set[str] = set()
    for text in texts:
        for m in _DELEGATE_RE.finditer(text or ""):
            before = text[max(0, m.start() - 25):m.start()].lower()
            # the field must be named right before ("Battery: aap chun lein", "battery ka aap dekh lein")
            named = [f for f, pat in _DELEGATE_FIELDS
                     if re.search(rf"(?:{pat})\w*\s*(?:[:\-]\s*)?(?:(?:ka|ki|ke|type)\s+)?$", before)]
            if named:
                fields.add(named[-1])
            elif not re.search(r"not\s+sure|pata\s+nahi|maloom\s+nahi|don'?t\s+know", m.group(0), re.I):
                # A bare "you choose": every choice we can safely make (never the phase, which only the site knows).
                fields.update(("battery_preference", "export_wanted", "system_mode", "h_bk"))
    return fields


def _size_design_kw(texts: list[str]) -> float | None:
    """'Design a 7 kW system' / '7 kW system hi design kar dein': the latest system size the customer asked us to use."""
    found = None
    for text in texts:
        for m in _SIZE_DESIGN_RE.finditer(text or ""):
            value = float(m.group(1) or m.group(2))
            if 0.5 <= value <= 100.0:
                found = value
    return found


def _quick_replies(missing: list[str], roman_urdu: bool, cities: dict[str, Any], size_kw: str | None) -> list[dict[str, Any]]:
    """Tap options for each open question: {"field", "title", "choices": [(button label, text sent as the reply)]}.
    Every reply text is wording the parser already reads, so a tap and a typed answer give the same result.
    Options are always in English (short and clear on a button); the chat replies stay in the customer's language,
    and taps never change that language."""
    ru = False
    you = "Aap chun lein" if ru else "You choose"
    groups: dict[str, tuple[str, list[tuple[str, str]]]] = {
        "city": ("Shehar" if ru else "City", [(c, c) for c in TAP_CITIES if c in cities]),
        "system_mode": ("System" if ru else "System", [
            ("Hybrid", "hybrid"), ("On-grid", "on-grid"), ("Off-grid", "off-grid"),
            (you, "System: aap chun lein" if ru else "System: you choose")]),
        "connection_phase": ("Phase", [
            ("1-phase", "1 phase"), ("3-phase", "3 phase"),
            ("Pata nahi" if ru else "Not sure", "Phase: pata nahi" if ru else "Phase: not sure")]),
        "usage": ("Mahana units (bill par)" if ru else "Monthly units (on the bill)",
                  [(f"{u} units", f"{u} units") for u in (300, 500, 800, 1200)]),
        "export_wanted": ("Grid export", [
            ("Net billing", "net billing"), ("Zero export", "zero export"),
            (you, "Export: aap chun lein" if ru else "Export: you choose")]),
        "sanctioned_load_kw": ("Sanctioned load (bill par)" if ru else "Sanctioned load (on the bill)",
                               [(f"{k} kW", f"sanctioned load {k} kW") for k in (3, 5, 7, 10, 15)]),
        "backup_needed": ("Battery backup", [
            ("Haan" if ru else "Yes", "Haan, backup chahiye" if ru else "Yes, I need backup"),
            ("Nahi" if ru else "No", "Backup nahi chahiye" if ru else "No backup")]),
        "h_bk": ("Backup ghante" if ru else "Backup hours", [
            (f"{h} h", f"{h} ghante backup" if ru else f"{h} hours backup") for h in (2, 4, 6, 8)] + [
            (you, "Backup: aap chun lein" if ru else "Backup: you choose")]),
        "battery_preference": ("Battery", [
            ("Lithium (LFP)", "LFP battery"), ("Tubular", "tubular battery"),
            (you, "Battery: aap chun lein" if ru else "Battery: you choose")]),
    }
    out = []
    for key in _ASK_ORDER:
        if key not in missing or key not in groups:
            continue
        title, choices = groups[key]
        choices = list(choices)
        if key == "usage" and size_kw:
            choices.append((f"{size_kw} kW system hi design kar dein" if ru else f"Design a {size_kw} kW system",
                            f"{size_kw} kW system hi design kar dein" if ru else f"Design a {size_kw} kW system"))
        out.append({"field": key, "title": title, "choices": choices,
                    "own_label": "✏️ Likhein" if ru else "✏️ Other", "roman_urdu": ru,
                    "own_hint": _OWN_INPUT.get(key, ("", ""))[0]})
    return out


_OWN_INPUT = {  # "type your own" box per question: (placeholder, how a bare number is sent)
    "city": ("Quetta", "{v}"), "system_mode": ("hybrid / on-grid / off-grid", "{v}"),
    "connection_phase": ("1 phase / 3 phase", "{v}"), "usage": ("650", "{v} units"),
    "export_wanted": ("net billing / zero export", "{v}"), "sanctioned_load_kw": ("8", "sanctioned load {v} kW"),
    "backup_needed": ("haan / nahi", "{v}"), "h_bk": ("5", "{v} hours backup"),
    "battery_preference": ("LFP / tubular", "{v}"),
}


def own_answer_text(field: str, value: str, roman_urdu: bool = False) -> str:
    """What a 'type your own' entry sends: a bare number gets its unit ("650" -> "650 units"), words go as typed."""
    value = (value or "").strip()
    if not value:
        return ""
    if re.fullmatch(r"\d+(?:\.\d+)?", value) and field in _OWN_INPUT:
        fmt = _OWN_INPUT[field][1]
        if field == "h_bk" and roman_urdu:
            fmt = "{v} ghante backup"
        return fmt.format(v=value)
    return value


def _tap_texts() -> set[str]:
    """Every text a tap option can send (both languages), so the language check can ignore taps."""
    every = list(_ASK_ORDER)
    out: set[str] = set()
    for ru in (False, True):
        for group in _quick_replies(every, ru, {}, None):
            out.update(text for _, text in group["choices"])
    return out


def _units_for_size(target_kw: float, run_kwargs: dict[str, Any]) -> float:
    """Monthly units for which the engine sizes the array closest to (not above) target_kw AND the design passes every
    hard check, so a customer who only knows the system size gets a real engine design of (at most) that size. When
    the connection cannot take the full size (e.g. the 1-phase inverter limit) this is the largest design that can.
    Searched in steps of 10 units."""
    def fits(units: float) -> bool:
        kw = dict(run_kwargs, appliances=None, bill_kwh_month=units, bill_kwh_year=None)
        res = run_design_pipeline(**kw) or {}
        pv = (res.get("design") or {}).get("pv") or {}
        val = pv.get("P_pv_real")
        return (isinstance(val, (int, float)) and float(val) <= target_kw + 1e-6
                and res.get("status") != "hard_fail")

    lo, hi = 3, 800  # x 10 units: 30 .. 8,000 units/month
    if not fits(lo * 10.0):
        return lo * 10.0
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if fits(mid * 10.0):
            lo = mid
        else:
            hi = mid - 1
    return lo * 10.0


def _system_size_kw(text: str) -> str | None:
    """A system size the customer named in kW ("7kw tak", "5 kW system"), not a sanctioned load or export approval."""
    for m in re.finditer(r"(?<![\d.\-])(\d+(?:\.\d+)?)\s*(?:kwp|kw|kilo\s?watts?)\b", text or "", re.I):
        around = text[max(0, m.start() - 30):m.end() + 15].lower()
        if any(w in around for w in ("sanction", "approv", "load", "manzoor")):
            continue
        value = float(m.group(1))
        if 0 < value <= 1000:
            return f"{value:g}"
    return None


def _profile_from_text(text: str) -> str:
    """Commercial only from clear shop / business wording; "store" counts only as a noun ("my store", "general
    store"), never the verb ("a battery to store power for my home")."""
    biz = re.search(r"\b(?:shop|shops|dukan|dukaan|(?<!home\s)office|factory|workshop|business|commercial|restaurant|"
                    r"hotel|clinic|karobar|karobaar)\b", text, re.I)
    store = re.search(r"\b(?:my|our|the|a|general|medical|grocery|kiryana|karyana|retail)\s+store\b"
                      r"|\bstore\s+(?:ke|ka|ki|mein|me|hai)\b", text, re.I)
    return "commercial" if (biz or store) else "home"


def _array_failed(result: Any) -> bool:
    return isinstance(result, dict) and any(
        c.get("id") in _ARRAY_CHECKS and c.get("severity") == "hard" and not c.get("passed")
        for c in result.get("checks", []))


def handle_chat_turn(user_prompt: str, messages: list[dict[str, Any]]) -> tuple[str, dict[str, Any] | None]:
    """Handle one Streamlit chat turn and return (reply_text, pipeline_result_or_none)."""
    reply, result, _options = chat_turn_with_options(user_prompt, messages)
    return reply, result


def chat_turn_with_options(user_prompt: str, messages: list[dict[str, Any]], language: str = "auto"
                           ) -> tuple[str, dict[str, Any] | None, list[dict[str, Any]]]:
    """One chat turn: (reply_text, pipeline_result_or_none, tap options for the open questions).
    language: "auto" follows the customer's own words; "en" / "ru" (Roman Urdu) fix the reply language."""
    try:
        # Import lazily: app.py imports this module before its fixture dictionaries exist.
        import app as app_module

        # The customer's conversation only (no sidebar preset runs), ending with this turn's own text.
        messages = _customer_messages([m for m in (messages or []) if isinstance(m, dict)])
        if isinstance(user_prompt, str) and user_prompt.strip():
            last_user = next((m for m in reversed(messages) if m.get("role") == "user"), None)
            if last_user is None or str(last_user.get("content", "")) != user_prompt:
                messages = messages + [{"role": "user", "content": user_prompt}]

        roman_urdu = {"en": False, "ru": True}.get(language)
        if roman_urdu is None:
            roman_urdu = _detect_roman_urdu(messages)
        rules = _rule_extract(messages, app_module.CITIES)
        smart = bool(_get_api_key())  # basic mode (rule parser only) without the online extractor
        try:
            llm_raw = _extract_requirements(messages)
        except Exception as llm_exc:
            # Missing key / network / malformed tool output: carry on with the deterministic parser.
            _LOG.warning("LLM extraction failed (%s); using the rule parser", type(llm_exc).__name__)
            llm_raw, smart = {}, False
        all_user_text = " ".join(_user_texts(messages))
        llm = _clean_llm(llm_raw, app_module.CITIES, all_user_text)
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
            h_bk = llm.get("h_bk")
        if h_bk is None and not (extracted.get("appliances") or []):
            h_bk = rules.get("h_bk")
        battery_pref = extracted.get("battery_preference")
        notice = ""
        if rules.get("ambiguous_number"):
            notice = ("Note: yeh number kis sawal ka jawab hai? Unit ke saath likhein, maslan \"600 units\" ya "
                      "\"4 ghante\".\n\n" if roman_urdu else
                      "Note: that number could answer more than one question. Please add the unit, e.g. \"600 units\" "
                      "or \"4 hours\".\n\n")

        user_texts = _user_texts(messages)
        delegated = _delegated_fields(user_texts)
        size_target = _size_design_kw(user_texts)
        assumed: list[str] = []  # choices the customer left to us, stated in the design basis
        if phase not in ("single_phase", "three_phase") and "connection_phase" in delegated:
            notice += ("Phase check karne ka tareeqa: meter par \"3 Phase\" ya \"3Φ\" likha ho aur ghar mein 3 alag "
                       "phase wires aati hon to three-phase hai; warna aam tor par ghar single-phase hota hai.\n\n"
                       if roman_urdu else
                       "How to check the phase: if the meter says \"3 Phase\" or \"3Φ\" and three separate phase wires "
                       "come in, it is three-phase; otherwise a home is usually single-phase.\n\n")
        if mode not in ("hybrid", "on_grid", "off_grid") and "system_mode" in delegated:
            mode = "on_grid" if backup_needed is False else "hybrid"
            assumed.append(f"{mode.replace('_', '-')} system")

        # Mode-aware routing: never ask grid questions on off-grid, or battery questions on on-grid.
        if mode == "off_grid":
            export_wanted, backup_needed, sanctioned = False, True, None
        elif mode == "on_grid":
            if backup_needed is True or (isinstance(h_bk, (int, float)) and not isinstance(h_bk, bool) and h_bk > 0):
                notice += ("Note: on-grid system battery ke baghair hota hai; backup ke liye hybrid ya off-grid chunein.\n\n"
                           if roman_urdu else
                           "Note: an on-grid system has no battery; choose hybrid or off-grid if you need backup.\n\n")
            backup_needed, h_bk, battery_pref = False, 0.0, None
        elif mode == "hybrid" and backup_needed is None:
            backup_needed = True  # hybrid means solar + grid + battery
        if isinstance(h_bk, (int, float)) and h_bk > 0 and backup_needed is None:
            backup_needed = True
        if mode != "off_grid" and export_wanted not in (True, False) and "export_wanted" in delegated:
            export_wanted = False  # zero export: no net-metering paperwork
            assumed.append("zero export")
        if mode is None and backup_needed is True and export_wanted in (True, False):
            # A battery plus a grid-export choice (net billing or zero export) is only possible on a hybrid.
            mode = "hybrid"
            notice += ("Note: battery backup aur grid export ka intikhab, dono ka matlab hybrid system hai "
                       "(solar + grid + battery). Off-grid chahiye to bata dein.\n\n" if roman_urdu else
                       "Note: battery backup together with a grid export choice means a hybrid system "
                       "(solar + grid + battery). Say off-grid if there is no grid.\n\n")
        if (mode in ("hybrid", "off_grid") or backup_needed is True) and mode != "on_grid" \
                and battery_pref not in ("lfp", "tubular") and "battery_preference" in delegated:
            battery_pref = "lfp"
            assumed.append("LFP battery")
        h_bk_delegated = "h_bk" in delegated and h_bk is None

        missing: list[str] = []
        if city_name is None:
            missing.append("city")
        if mode not in ("hybrid", "on_grid", "off_grid"):
            missing.append("system_mode")
        if phase not in ("single_phase", "three_phase"):
            missing.append("connection_phase")
        if (bill_month is None and bill_year is None and raw_appliances and len(appliances) != len(raw_appliances)):
            missing.append("appliance_details")
        if (bill_month is None and bill_year is None and not appliances and size_target is None) or (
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
            if backup_needed is True and h_bk is None and not h_bk_delegated:
                missing.append("h_bk")
            if (mode in ("hybrid", "off_grid") or backup_needed is True) and battery_pref not in ("lfp", "tubular"):
                missing.append("battery_preference")

        catalog = [
            item for item in app_module.INVERTER_CATALOG
            if item.get("phase") == phase and item.get("topology", "hybrid") in _TOPOLOGIES_FOR_MODE.get(mode, ("hybrid",))
        ]
        if not catalog and phase in ("single_phase", "three_phase") and mode in ("hybrid", "on_grid", "off_grid"):
            # Say which combinations ARE available, so the customer is not left guessing.
            names = {"single_phase": "1-phase", "three_phase": "3-phase"}
            topo_names = {"on_grid": "on-grid", "off_grid": "off-grid", "hybrid": "hybrid / off-grid"}
            combos = sorted({
                f"{names.get(item.get('phase'), item.get('phase'))} "
                + topo_names.get(item.get("topology", "hybrid"), str(item.get("topology")))
                for item in app_module.INVERTER_CATALOG
            })
            listed = ", ".join(combos)
            hint_1ph = phase == "single_phase" and mode == "on_grid" and any(
                item.get("phase") == "single_phase" and item.get("topology", "hybrid") == "hybrid"
                for item in app_module.INVERTER_CATALOG)
            return notice + (f"Hamari equipment list mein is phase aur system ka inverter abhi nahi hai. Yeh dastiyab hain: {listed}."
                             + (" 1-phase ghar ke liye hybrid chunein (battery ke saath; grid bhi istemal hota hai)." if hint_1ph else "")
                             if roman_urdu else
                             f"Our equipment list has no inverter for that phase and system yet. Available: {listed}."
                             + (" For a 1-phase home, choose hybrid (with a battery; it still uses the grid)." if hint_1ph else "")), None, []
        if export_conflict and mode == "off_grid":
            notice += ("Note: off-grid system mein grid connection nahi hota, is liye net metering / export nahi ho "
                       "sakta. Design off-grid ke hisaab se hai.\n\n" if roman_urdu else
                       "Note: an off-grid system has no grid connection, so net metering / export cannot apply. "
                       "The design is off-grid.\n\n")
        if export_conflict and mode != "off_grid":
            notice += ("Note: aap ne zero export aur grid ko bijli bechna dono likha hai; dono aik saath nahi ho sakte.\n\n"
                       if roman_urdu else
                       "Note: you asked for both zero export and selling to the grid; only one can apply.\n\n")
        if missing:
            if "city" in missing:
                notice += _unlisted_city_note(all_user_text, roman_urdu)
            size_kw = _system_size_kw(all_user_text) if "usage" in missing else None
            options = _quick_replies(missing, roman_urdu, app_module.CITIES, size_kw)
            if options:  # what the chat already understood, shown above the next question
                known: list[tuple[str, str]] = []
                if city_name:
                    known.append(("City", city_name))
                if mode in ("hybrid", "on_grid", "off_grid"):
                    known.append(("System", mode.replace("_", "-") + (" (our choice)" if any(
                        a.endswith("system") for a in assumed) else "")))
                if phase in ("single_phase", "three_phase"):
                    known.append(("Phase", "1-phase" if phase == "single_phase" else "3-phase"))
                if isinstance(bill_month, (int, float)) and bill_month > 0:
                    known.append(("Monthly units", f"{bill_month:g}"))
                elif isinstance(bill_year, (int, float)) and bill_year > 0:
                    known.append(("Yearly units", f"{bill_year:g}"))
                elif appliances:
                    known.append(("Appliances", str(len(appliances))))
                if mode != "off_grid" and export_wanted in (True, False):
                    known.append(("Export", ("net billing" if export_wanted else "zero export")
                                  + (" (our choice)" if "zero export" in assumed else "")))
                if isinstance(h_bk, (int, float)) and h_bk > 0 and mode != "on_grid":
                    known.append(("Backup", f"{h_bk:g} h"))
                if battery_pref in ("lfp", "tubular") and mode != "on_grid":
                    known.append(("Battery", ("LFP" if battery_pref == "lfp" else "Tubular")
                                  + (" (our choice)" if "LFP battery" in assumed else "")))
                options[0]["known"] = known
            if assumed:
                notice += (f"Aap ne humein chunne ko kaha, is liye: {', '.join(assumed)} (badalna ho to bata dein).\n\n"
                           if roman_urdu else
                           f"You left these to us, so: {', '.join(assumed)} (tell me to change any).\n\n")
            if size_kw is not None:
                notice += (f"Note: {size_kw} kW system ka size hai. Sahi size engine aap ki mahana bijli units se "
                           "nikalta hai (bill par \"units\" likhe hote hain, maslan 600 units), taake system na chhota "
                           "ho na zaroorat se bara.\n\n" if roman_urdu else
                           f"Note: {size_kw} kW is a system size. The engine works out the right size from your monthly "
                           "units (printed on the bill, e.g. \"600 units\"), so the system is neither too small nor "
                           "oversized.\n\n")
            question = _ask_next(missing, extracted, roman_urdu, smart)
            if question.strip() == _previous_assistant(messages).strip():
                # The last reply answered none of the open questions: say so instead of looping verbatim.
                question = ("Shukriya. Is jawab se yeh sawal abhi baqi hain:\n" if roman_urdu
                            else "Thanks. That reply did not cover these yet:\n") + question
            return notice + question, None, options

        battery_spec = None
        prices = app_module.PRICES_PKR
        if mode in ("hybrid", "off_grid") or backup_needed:
            if battery_pref == "tubular":
                battery_spec = app_module.BATTERY_TUBULAR_12V
                prices = getattr(app_module, "PRICES_PKR_TUBULAR", app_module.PRICES_PKR)
            else:
                battery_spec = app_module.BATTERY_LFP_51V


        profile = _profile_from_text(all_user_text)
        grid_status = extracted.get("grid_status") or "frequent_outages"
        if mode == "off_grid":
            grid_status = "off_grid"
        # A hybrid always has a battery: with no hours given (e.g. "no backup") 4 h is assumed and said so.
        h_bk_assumed = h_bk is None and mode != "on_grid"
        h_bk_used = float(h_bk) if h_bk is not None else 4.0
        run_kwargs = dict(
            city=app_module.CITIES[city_name],
            module=app_module.PANEL_580W,
            inverter_catalog=catalog,
            battery_spec=battery_spec,
            ampacity_table=app_module.AMPACITY_TABLE,
            prices=prices,
            lengths_m=app_module.DEFAULT_LENGTHS_M,
            t_imp=60.0 if profile == "commercial" else 55.0,  # flat import rate (commercial vs home)
            t_exp=8.13,
            appliances=appliances or None,
            bill_kwh_month=bill_month,
            bill_kwh_year=bill_year,
            h_bk=h_bk_used,
            sanctioned_load_kw=float(sanctioned) if sanctioned is not None else None,
            system_mode=mode,
            grid_status=grid_status,
            backup_needed=backup_needed,
            export_wanted=export_wanted,
            connection_phase=phase,
            a_roof_m2=extracted.get("a_roof_m2"),
            export_approved=(extracted.get("export_approved") is True and extracted.get("approved_kw") is not None
                             and mode != "off_grid"),
            approved_kw=extracted.get("approved_kw") or 0.0,
            profile=profile,
            auto_fix=True,
        )
        units_from_size = None
        if size_target is not None and bill_month is None and bill_year is None and not appliances:
            # Only a system size was given: design the array the engine sizes closest to it, and say so.
            units_from_size = _units_for_size(size_target, run_kwargs)
            bill_month = units_from_size
            run_kwargs.update(appliances=None, bill_kwh_month=units_from_size)
        # Brand-neutral: the quote names the specification and prices every compatible model's range.
        pipeline_result = run_brand_neutral_design(run_kwargs, app_module.INVERTER_CATALOG)
        if isinstance(pipeline_result, dict):
            # Engine inputs of this design, so the Results page can re-run it with a model the customer chooses.
            pipeline_result["_run_kwargs"] = dict(run_kwargs)
        if units_from_size is not None and isinstance(pipeline_result, dict):
            got = ((pipeline_result.get("design") or {}).get("pv") or {}).get("P_pv_real")
            if isinstance(got, (int, float)) and got < size_target - float(app_module.PANEL_580W["p_mp"]) / 1000.0:
                notice += (f"Note: {size_target:g} kW is connection aur inverter par pura nahi ban sakta; sab checks "
                           f"pass karne wala sab se bara design {got:.2f} kWp hai.\n\n" if roman_urdu else
                           f"Note: a full {size_target:g} kW does not fit this connection and inverter; the largest "
                           f"design that passes every check is {got:.2f} kWp.\n\n")
        hint = _max_backup_hint(pipeline_result, run_kwargs, mode, phase, h_bk, roman_urdu)
        if isinstance(pipeline_result, dict):
            load = (pipeline_result.get("design") or {}).get("load") or {}
            e_day = load.get("E_day_exact", load.get("E_day"))
            # The load the engine really sized, per month: the customer's own bill figure when the engine used it
            # (a yearly bill / 12), otherwise (an appliance list) E_day x 30.
            if isinstance(e_day, (int, float)) and e_day > 0:
                if bill_year and abs(e_day - float(bill_year) / 365.0) < 1e-6:
                    units_month = round(float(bill_year) / 12.0, 1)
                elif bill_month and abs(e_day - float(bill_month) / 30.0) < 1e-6:
                    units_month = float(bill_month)
                else:
                    units_month = round(float(e_day) * 30.0, 1)
            else:
                units_month = float(bill_month) if bill_month else (float(bill_year) / 12.0 if bill_year else None)
            pipeline_result["design_basis"] = {
                "city": city_name, "mode": mode, "phase": phase,
                "units_month": units_month,
                "h_bk": h_bk_used if mode != "on_grid" else None,
            }
            if h_bk_assumed:
                pipeline_result["design_basis"]["h_bk_assumed"] = True
            if units_from_size is not None:
                pipeline_result["design_basis"]["size_kw"] = size_target
            if assumed:
                pipeline_result["design_basis"]["assumed"] = assumed
        backup_advice = mode in ("hybrid", "off_grid") and h_bk_used > 1.0 and (bool(hint) or not _array_failed(
            pipeline_result))
        return notice + _format_result(pipeline_result, roman_urdu, backup_advice) + hint, pipeline_result, []

    except Exception as exc:
        # Keep the UI responsive without exposing secrets or issuing an unverified quote.
        _LOG.error("chat turn failed: %s: %s", type(exc).__name__, re.sub(r"gsk_[A-Za-z0-9_]+", "gsk_***", str(exc))[:300])
        return (
            "I could not complete this chat turn because of a configuration or processing error. "
            "No quotation has been issued. Please check the application logs and confirm that "
            f"the required dependencies and API secret are configured. (Details: {type(exc).__name__})"
        ), None, []
