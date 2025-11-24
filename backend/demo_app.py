import uuid
import re
import json
import logging
from typing import Dict, Any, List, Optional
from datetime import datetime

from fastapi import FastAPI, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Set up logging
import os
log_dir = os.path.dirname(os.path.abspath(__file__))
log_file = os.path.join(log_dir, 'agent.log')
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_file),
        logging.StreamHandler()  # Also print to console
    ]
)
logger = logging.getLogger(__name__)

# Use real clinic data for robustness
from data import (
    SERVICE_GROUPS as DATA_SERVICE_GROUPS,
    SERVICES as DATA_SERVICES,
    EMERGENCY_KEYWORDS as DATA_EMERGENCY_KEYWORDS,
    DOCTORS as DATA_DOCTORS,
    BRANCHES,
    BRANCH_SERVICE_DOCTORS,
    AFTERCARE_LIBRARY,
)

# LLM-powered conversation
from llm_service import get_llm_service
from knowledge_base import KNOWLEDGE_BASE, search_knowledge


# -----------------------
# Patient data loading
# -----------------------

PATIENTS: Dict[str, Dict[str, Any]] = {}


def normalize_phone(raw: str) -> str:
    """Normalize phone number to digits only."""
    return re.sub(r"\D", "", raw or "")


def load_patients():
    """Load patient data from JSON file."""
    global PATIENTS
    PATIENTS = {}
    try:
        patients_file = os.path.join(log_dir, 'patients_demo.json')
        if os.path.exists(patients_file):
            with open(patients_file, 'r', encoding='utf-8') as f:
                patients_list = json.load(f)
                for patient in patients_list:
                    phone = normalize_phone(patient.get("phone", ""))
                    if phone:
                        PATIENTS[phone] = patient
            logger.info(f"Loaded {len(PATIENTS)} patients from {patients_file}")
        else:
            logger.warning(f"Patients file not found: {patients_file}")
    except Exception as e:
        logger.error(f"Error loading patients: {e}")


def find_patient_by_phone(raw_phone: str) -> Optional[Dict[str, Any]]:
    """Find patient by phone number."""
    phone_key = normalize_phone(raw_phone)
    if not phone_key:
        return None
    return PATIENTS.get(phone_key)


# Load patients at startup
load_patients()


# -----------------------
# Simple in‑memory store
# -----------------------

Session = Dict[str, Any]
SESSIONS: Dict[str, Session] = {}


def get_session(session_id: str) -> Session:
    if session_id not in SESSIONS:
        SESSIONS[session_id] = {
            "flow": "idle",
            "booking": {
                "step": None,
                "group": None,
                "service": None,
                "doctor": None,
                "date": None,
                "time": None,
                "name": None,
                "phone": None,
            },
            "patient_status": None,
            "patient_data": None,  # Store patient record when found
        }
    return SESSIONS[session_id]


Suggestion = Dict[str, str]


def make_suggestion(label: str, value: Optional[str] = None) -> Suggestion:
    return {"label": label, "value": value or label}


def build_response(reply: str, suggestions: Optional[List[Suggestion]] = None) -> JSONResponse:
    payload: Dict[str, Any] = {"reply": reply}
    if suggestions:
        payload["suggestions"] = suggestions
    return JSONResponse(payload)


# -----------------------
# Clinic‑driven data
# -----------------------

# Use real service groups and labels
SERVICE_GROUPS: Dict[str, str] = {
    key: meta.get("label", key) for key, meta in DATA_SERVICE_GROUPS.items()
}
SERVICE_GROUP_DESCRIPTIONS: Dict[str, str] = {
    key: meta.get("description", "") for key, meta in DATA_SERVICE_GROUPS.items()
}

# Pick a small, meaningful subset of services per group for demo buttons
PRIMARY_SERVICES_BY_GROUP: Dict[str, List[str]] = {
    "naturopathic": [
        "naturopathic_initial",
        "naturopathic_follow_up",
        "naturopathic_iv_drip",
    ],
    "acupuncture_tcm": [
        "acupuncture_initial",
        "acupuncture_follow_up",
        "acupuncture_cupping",
    ],
    "osteopathic": [
        "osteopathic_initial",
        "osteopathic_follow_up",
    ],
    "massage": [
        "massage_therapeutic_60",
        "massage_therapeutic_90",
        "massage_reflexology",
        "massage_reiki",
        "massage_prenatal",
    ],
}


def build_services_by_group() -> Dict[str, Dict[str, str]]:
    by_group: Dict[str, Dict[str, str]] = {}
    for group_id, service_ids in PRIMARY_SERVICES_BY_GROUP.items():
        group_map: Dict[str, str] = {}
        for sid in service_ids:
            svc = DATA_SERVICES.get(sid)
            if not svc:
                continue
            if svc.get("group") != group_id:
                continue
            group_map[sid] = svc.get("label", sid)
        if group_map:
            by_group[group_id] = group_map
    return by_group


# SERVICES[group_id][service_id] = label
SERVICES: Dict[str, Dict[str, str]] = build_services_by_group()

# We'll use a single demo branch
BRANCH_ID = "ab_calgary"


def doctors_for_service(service_id: str) -> List[str]:
    """Return clinician display names who can provide this service."""
    doctor_ids = BRANCH_SERVICE_DOCTORS.get(BRANCH_ID, {}).get(service_id, [])
    names: List[str] = []
    for did in doctor_ids:
        prof = DATA_DOCTORS.get(did)
        if not prof:
            continue
        names.append(prof.get("name", did))
    return names


DEMO_DATES = ["2025-11-25", "2025-11-26"]
DEMO_TIMES = ["10:00", "14:00", "16:00"]


# -----------------------
# Emergency detection & NLU
# -----------------------

# Start from clinic's emergency keywords and extend with a few extra phrases
EMERGENCY_KEYWORDS = sorted(
    set(
        DATA_EMERGENCY_KEYWORDS
        + [
            "heart attack",
            "heart pain",
            "chest hurts",
            "can't breathe",
            "cannot breathe",
            "trouble breathing",
            "severe heart pain",
            "severe chest pain",
            "bleeding heavily",
            "severe bleeding",
        ]
    )
)


def is_emergency(text: str) -> bool:
    t = text.lower()
    return any(k in t for k in EMERGENCY_KEYWORDS)


def _match_service_or_group(text: str) -> Dict[str, Optional[str]]:
    """Try to match free-text to a specific service_id or group_id from clinic data."""
    t = text.lower()
    # Normalised word tokens from user text (4+ chars) to help fuzzy match
    tokens = [w for w in re.split(r"[^a-z0-9]+", t) if len(w) >= 4]

    # 1) Service ID direct match
    for sid, meta in DATA_SERVICES.items():
        if sid.lower() == t:
            return {"service_id": sid, "group_id": meta.get("group")}

    # 2) Service label fuzzy match (both directions)
    for sid, meta in DATA_SERVICES.items():
        label = meta.get("label", "").lower()
        if not label:
            continue
        # Exact substring either way
        if label in t or t in label:
            return {"service_id": sid, "group_id": meta.get("group")}
        # All user tokens appear in label (e.g. "therapeutic massage" matches "Therapeutic Massage (60 min)")
        if tokens and all(tok in label for tok in tokens):
            return {"service_id": sid, "group_id": meta.get("group")}

    # 3) Group label / name match
    for gid, meta in DATA_SERVICE_GROUPS.items():
        label = meta.get("label", "").lower()
        if gid in t or (label and label in t):
            return {"service_id": None, "group_id": gid}
    return {"service_id": None, "group_id": None}


def _looks_like_question(text: str) -> bool:
    t = text.lower()
    question_words = [
        "what is",
        "what are",
        "what does",
        "what happens",
        "how does",
        "how do",
        "tell me about",
        "tell me more",
        "describe",
        "difference between",
        "difference",
        "compare",
        "what to expect",
        "should i",
        "is it good for",
        "help with",
        "is it painful",
        "does it hurt",
        "how often",
        "how many sessions",
    ]
    return any(q in t for q in question_words) or t.endswith("?")


def simple_nlu(text: str) -> Dict[str, str]:
    """Very small heuristic NLU that also understands specific service groups and info questions."""
    t = text.lower()
    match = _match_service_or_group(text)
    service_id = match.get("service_id")
    group_id = match.get("group_id")

    # Emergency is handled separately, not here

    # Booking / appointment intent
    if any(w in t for w in ["book", "appointment", "schedule"]):
        # Map common phrases to specific groups
        if group_id:
            return {"intent": "book_group", "group": group_id}
        if "massage" in t:
            return {"intent": "book_group", "group": "massage"}
        if "acupuncture" in t or "tcm" in t or "chinese medicine" in t:
            return {"intent": "book_group", "group": "acupuncture_tcm"}
        if "osteopathic" in t or "manual therapy" in t:
            return {"intent": "book_group", "group": "osteopathic"}
        if "naturopath" in t or "naturopathic" in t:
            return {"intent": "book_group", "group": "naturopathic"}
        return {"intent": "book"}

    # Informational question about a specific service or group
    if _looks_like_question(text) and (service_id or group_id):
        out: Dict[str, str] = {"intent": "service_info"}
        if service_id:
            out["service_id"] = service_id
        if group_id:
            out["group_id"] = group_id
        return out

    # Generic services questions
    if "service" in t or "services" in t:
        return {"intent": "services"}

    # Pure symptom / concern (let main flow handle as smalltalk for now)
    return {"intent": "smalltalk"}


# -----------------------
# FastAPI app
# -----------------------

app = FastAPI(title="Nova Demo Assistant – Simplified")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://localhost:5180",
        "http://localhost:5181",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:5180",
        "http://127.0.0.1:5181",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/diag")
def diag():
    return {
        "ok": True,
        "mode": "demo",
        "flows": ["booking"],
        "emergency_keywords": EMERGENCY_KEYWORDS,
    }


@app.post("/set-patient-status")
def set_patient_status(session_id: str = Form(...), patient_status: str = Form(...)):
    s = get_session(session_id)
    logger.info(f"[SESSION {session_id[:8]}] Setting patient status: {patient_status}")
    if patient_status not in ["new", "returning"]:
        logger.warning(f"[SESSION {session_id[:8]}] Invalid patient_status: {patient_status}")
        return JSONResponse({"error": "Invalid patient_status"}, status_code=400)
    s["patient_status"] = patient_status
    logger.info(f"[SESSION {session_id[:8]}] Patient status set successfully")
    return JSONResponse({"success": True, "patient_status": patient_status})


# -----------------------
# Booking flow helpers
# -----------------------

def parse_user_date(date_text: str, reference_date: Optional[str] = None) -> Optional[str]:
    """
    Parse natural language date input using LLM service.
    
    Args:
        date_text: Natural language date (e.g., "tomorrow", "25 november", "next monday")
        reference_date: Reference date in ISO format (YYYY-MM-DD). Defaults to today.
    
    Returns:
        ISO date string (YYYY-MM-DD) or None if parsing fails
    """
    try:
        llm = get_llm_service()
        parsed_date = llm.parse_natural_date(date_text, reference_date)
        return parsed_date
    except Exception as e:
        logger.error(f"Error parsing user date '{date_text}': {e}")
        return None


def start_booking(s: Session) -> JSONResponse:
    s["flow"] = "booking"
    s["booking"] = {
        "step": "select_group",
        "group": None,
        "service": None,
        "doctor": None,
        "date": None,
        "time": None,
        "name": None,
        "phone": None,
    }
    suggestions = [make_suggestion(label, key) for key, label in SERVICE_GROUPS.items()]
    reply = "Great, let's get you booked.\n\nWhich type of care are you looking for?"
    return build_response(reply, suggestions)


def handle_reschedule(s: Session, user_text: Optional[str] = None) -> JSONResponse:
    """
    Handle rescheduling with context awareness.
    
    Args:
        s: Session object
        user_text: Optional user message to extract reschedule info from
    """
    # CRITICAL: Only handle reschedule if we're NOT in active booking flow
    # If user is in active booking, modifications should be handled by modification detection
    if s.get("flow") == "booking":
        logger.warning(f"handle_reschedule called during active booking flow - this should not happen")
        # Fall through to handle as modification instead
        return handle_booking(s, user_text or "")
    
    last_booking = s.get("last_booking", {})
    last_service = last_booking.get("service")
    
    # Try to extract reschedule info from user_text if provided
    extracted_date = None
    extracted_time = None
    service_preference = "unspecified"
    
    if user_text:
        try:
            llm = get_llm_service()
            reschedule_info = llm.extract_reschedule_info(user_text, last_booking)
            
            extracted_date = reschedule_info.get("date")
            extracted_time = reschedule_info.get("time")
            service_preference = reschedule_info.get("service_preference", "unspecified")
            extracted_date_text = reschedule_info.get("extracted_date_text")
            extracted_time_text = reschedule_info.get("extracted_time_text")
            
            # If we got a date text but not a parsed date, try parsing it
            if extracted_date_text and not extracted_date:
                extracted_date = parse_user_date(extracted_date_text)
            
            # If we got a time text but not a parsed time, try extracting it
            if extracted_time_text and not extracted_time:
                try:
                    extracted_time = llm.extract_time_from_text(extracted_time_text)
                except Exception as e:
                    logger.error(f"Error extracting time from text: {e}")
            
            logger.info(f"Reschedule extraction: date={extracted_date}, time={extracted_time}, service_preference={service_preference}")
        except Exception as e:
            logger.error(f"Error extracting reschedule info: {e}")
            # Continue with fallback behavior
    
    # If they have a previous booking, offer to keep the same service
    if last_service and last_service in DATA_SERVICES:
        svc = DATA_SERVICES[last_service]
        service_label = svc.get("label", last_service)
        group_id = svc.get("group")
        
        # Get patient name and phone from patient_data if available
        patient_data = s.get("patient_data", {}) or {}
        patient_name = patient_data.get("name") or last_booking.get("name")
        patient_phone = normalize_phone(patient_data.get("phone", "") or last_booking.get("phone", ""))
        
        # Determine starting step based on extracted info
        if service_preference == "same" or (service_preference == "unspecified" and last_service):
            # User wants same service (or didn't specify), skip service selection
            if extracted_date and extracted_time:
                # Both date and time provided - skip to name collection (or confirmation if we have name/phone)
                if patient_name and patient_phone:
                    starting_step = "done"
                else:
                    starting_step = "collect_name"
            elif extracted_time:
                # Only time provided - keep existing date, skip to name collection
                if patient_name and patient_phone:
                    starting_step = "done"
                else:
                    starting_step = "collect_name"
            elif extracted_date:
                # Only date provided - skip to time selection
                starting_step = "select_time"
            elif last_booking.get("doctor"):
                # If they had a doctor preference, skip doctor selection
                starting_step = "select_date"
            else:
                starting_step = "select_doctor"
        else:
            # User wants different service, start from group selection
            starting_step = "select_group"
        
        # Use existing date if time is provided but date is not
        final_date = extracted_date if extracted_date else last_booking.get("date")
        
        # Set up booking state
        s["flow"] = "booking"
        booking_state = {
            "step": starting_step,
            "group": group_id,
            "service": last_service if service_preference != "different" else None,
            "doctor": last_booking.get("doctor") if service_preference == "same" else None,
            "date": final_date,
            "time": extracted_time if extracted_time else None,
            "name": patient_name,
            "phone": patient_phone,
        }
        s["booking"] = booking_state
        
        # Build response based on what we extracted
        if extracted_date and extracted_time and service_preference == "same":
            # Both date and time provided, same service - confirm and ask for name if needed
            hour = int(extracted_time.split(":")[0])
            if hour == 0:
                time_display = "12:00 AM"
            elif hour < 12:
                time_display = f"{hour}:00 AM"
            elif hour == 12:
                time_display = "12:00 PM"
            else:
                time_display = f"{hour-12}:00 PM"
            
            if not patient_name:
                reply = f"Perfect! I'll reschedule your {service_label} appointment to {extracted_date} at {time_display}.\n\nWhat name should I put the booking under?"
                return build_response(reply)
            elif not patient_phone:
                # Name exists but no phone - ask for phone
                reply = f"Perfect! I've rescheduled your {service_label} appointment to {extracted_date} at {time_display}.\n\nThanks, {patient_name}.\n\nWhat is the best mobile number to reach you for confirmations or updates?"
                return build_response(reply)
            else:
                # Both name and phone exist - confirm booking
                booking_state["step"] = "done"
                booking_state["name"] = patient_name
                booking_state["phone"] = patient_phone
                s["booking"] = booking_state
                
                service_label_display = SERVICES.get(group_id, {}).get(last_service, service_label) if group_id else service_label
                doctor_label = booking_state["doctor"] if booking_state["doctor"] != "any" else "first available practitioner"
                facts = (
                    f"Your appointment is confirmed.\n\n"
                    f"Service: {service_label_display}\n"
                    f"Practitioner: {doctor_label}\n"
                    f"Date: {extracted_date}\n"
                    f"Time: {time_display}\n"
                )
                suggestions = [
                    make_suggestion("Parking & directions", "parking"),
                    make_suggestion("Ask another question", "ask_question"),
                ]
                s["flow"] = "idle"
                s["last_booking"] = {
                    "service": booking_state.get("service"),
                    "group": booking_state.get("group"),
                    "doctor": booking_state.get("doctor"),
                    "date": booking_state.get("date"),
                    "time": booking_state.get("time"),
                }
                return build_response(facts, suggestions)
        elif extracted_time and service_preference == "same":
            # Only time provided, same service - use existing date
            hour = int(extracted_time.split(":")[0])
            if hour == 0:
                time_display = "12:00 AM"
            elif hour < 12:
                time_display = f"{hour}:00 AM"
            elif hour == 12:
                time_display = "12:00 PM"
            else:
                time_display = f"{hour-12}:00 PM"
            
            if not patient_name:
                reply = f"Perfect! I'll reschedule your {service_label} appointment to {time_display}.\n\nWhat name should I put the booking under?"
                return build_response(reply)
            elif not patient_phone:
                # Name exists but no phone - ask for phone
                reply = f"Perfect! I've rescheduled your {service_label} appointment to {time_display}.\n\nThanks, {patient_name}.\n\nWhat is the best mobile number to reach you for confirmations or updates?"
                return build_response(reply)
            else:
                # Both name and phone exist - confirm booking
                booking_state["step"] = "done"
                booking_state["name"] = patient_name
                booking_state["phone"] = patient_phone
                s["booking"] = booking_state
                
                service_label_display = SERVICES.get(group_id, {}).get(last_service, service_label) if group_id else service_label
                doctor_label = booking_state["doctor"] if booking_state["doctor"] != "any" else "first available practitioner"
                date_display = final_date if final_date else "same date"
                facts = (
                    f"Your appointment is confirmed.\n\n"
                    f"Service: {service_label_display}\n"
                    f"Practitioner: {doctor_label}\n"
                    f"Date: {date_display}\n"
                    f"Time: {time_display}\n"
                )
                suggestions = [
                    make_suggestion("Parking & directions", "parking"),
                    make_suggestion("Ask another question", "ask_question"),
                ]
                s["flow"] = "idle"
                s["last_booking"] = {
                    "service": booking_state.get("service"),
                    "group": booking_state.get("group"),
                    "doctor": booking_state.get("doctor"),
                    "date": booking_state.get("date"),
                    "time": booking_state.get("time"),
                }
                return build_response(facts, suggestions)
        elif extracted_date and service_preference == "same":
            # Date provided, same service - proceed to time selection
            reply = f"Perfect! I'll reschedule your {service_label} appointment to {extracted_date}.\n\nWhat time works best for you?"
            suggestions = [make_suggestion("10:00 AM", "10:00"), make_suggestion("2:00 PM", "14:00"), make_suggestion("4:00 PM", "16:00")]
            return build_response(reply, suggestions)
        elif extracted_date:
            # Date provided but service preference unclear
            reply = f"I can help you reschedule to {extracted_date}.\n\nWould you like to keep the same {service_label} service, or choose a different one?"
            suggestions = [
                make_suggestion(f"Keep {service_label}", "keep_service"),
                make_suggestion("Choose different service", "different_service")
            ]
            return build_response(reply, suggestions)
        elif service_preference == "same":
            # Same service, no date - ask for date
            reply = f"I'll help you reschedule your {service_label} appointment.\n\nWhich day works best for you?"
            suggestions = [make_suggestion("Nov 25", "2025-11-25"), make_suggestion("Nov 26", "2025-11-26")]
            return build_response(reply, suggestions)
        else:
            # Default: ask about service preference
            reply = f"I can help you reschedule your {service_label} appointment.\n\nWould you like to keep the same service, or choose a different one?"
            suggestions = [
                make_suggestion(f"Keep {service_label}", "keep_service"),
                make_suggestion("Choose different service", "different_service")
            ]
            return build_response(reply, suggestions)
    else:
        # No previous booking, just start fresh with reschedule context
        s["flow"] = "booking"
        booking_state = {
            "step": "select_group",
            "group": None,
            "service": None,
            "doctor": None,
            "date": extracted_date if extracted_date else None,
            "time": None,
            "name": None,
            "phone": None,
        }
        s["booking"] = booking_state
        
        if extracted_date:
            # Date provided but no previous booking - start booking with date pre-filled
            suggestions = [make_suggestion(label, key) for key, label in SERVICE_GROUPS.items()]
            reply = f"I can help you reschedule your appointment to {extracted_date}.\n\nWhich type of care are you looking for?"
            return build_response(reply, suggestions)
        else:
            suggestions = [make_suggestion(label, key) for key, label in SERVICE_GROUPS.items()]
            reply = "I can help you reschedule your appointment.\n\nWhich type of care are you looking for?"
            return build_response(reply, suggestions)


def handle_booking(s: Session, text: str) -> JSONResponse:
    booking = s["booking"]
    step = booking.get("step")
    t = text.strip()
    t_lower = t.lower()

    # Handle modifications when past the original step
    # Check if user wants to change time even if we're past select_time step
    # Enhanced with LLM-powered extraction as fallback
    change_keywords = ["change", "modify", "switch", "update", "actually", "instead"]
    time_keywords = ["time", "timing", "schedule", "slot", "4:00", "4 00", "4pm", "4 pm", "10:00", "10am", "2:00", "2pm", "2 pm", "16:00", "14:00"]
    
    if any(kw in t_lower for kw in change_keywords) and any(kw in t_lower for kw in time_keywords):
        # User wants to change time - extract and set it
        # Try various time formats first
        time_set = False
        extracted_time = None
        
        # Pattern 1: "4 00pm" or "4 00 pm" or "4:00pm"
        pattern1 = re.search(r'(\d{1,2})\s*:?\s*(\d{2})?\s*(am|pm)', t_lower)
        if pattern1:
            hour = int(pattern1.group(1))
            period = pattern1.group(3)
            if "pm" in period and hour < 12:
                hour += 12
            elif "am" in period and hour == 12:
                hour = 0
            extracted_time = f"{hour:02d}:00"
            time_set = True
        
        # Pattern 2: "4pm" or "4 pm" (without minutes)
        if not time_set:
            pattern2 = re.search(r'(\d{1,2})\s*(am|pm)', t_lower)
            if pattern2:
                hour = int(pattern2.group(1))
                period = pattern2.group(2)
                if "pm" in period and hour < 12:
                    hour += 12
                elif "am" in period and hour == 12:
                    hour = 0
                extracted_time = f"{hour:02d}:00"
                time_set = True
        
        # Pattern 3: Direct matches
        if not time_set:
            if "4" in t_lower and ("pm" in t_lower or "4:00" in t_lower or "4 00" in t_lower):
                extracted_time = "16:00"
                time_set = True
            elif "2" in t_lower and ("pm" in t_lower or "2:00" in t_lower or "2 pm" in t_lower):
                extracted_time = "14:00"
                time_set = True
            elif "10" in t_lower and ("am" in t_lower or "10:00" in t_lower):
                extracted_time = "10:00"
                time_set = True
            elif "16:00" in t or "16 00" in t_lower:
                extracted_time = "16:00"
                time_set = True
            elif "14:00" in t or "14 00" in t_lower:
                extracted_time = "14:00"
                time_set = True
            elif "10:00" in t or "10 00" in t_lower:
                extracted_time = "10:00"
                time_set = True
        
        # If pattern matching failed, try LLM extraction
        if not time_set:
            try:
                llm = get_llm_service()
                extracted_time = llm.extract_time_from_text(t)
                if extracted_time:
                    time_set = True
                    logger.info(f"[BOOKING] LLM extracted time: {t} -> {extracted_time}")
            except Exception as e:
                logger.error(f"Error using LLM to extract time: {e}")
        
        # If time was set, confirm and continue from current step
        if time_set and extracted_time:
            # Preserve booking state before modification
            preserved_state = {
                "service": booking.get("service"),
                "doctor": booking.get("doctor"),
                "date": booking.get("date"),
                "name": booking.get("name"),
                "phone": booking.get("phone"),
                "step": step
            }
            logger.info(f"[BOOKING] Preserving state before time update: {preserved_state}")
            
            booking["time"] = extracted_time
            # Explicitly preserve other fields
            booking["service"] = preserved_state["service"]
            booking["doctor"] = preserved_state["doctor"]
            booking["date"] = preserved_state["date"]
            booking["name"] = preserved_state["name"]
            booking["phone"] = preserved_state["phone"]
            logger.info(f"[BOOKING] Time updated to {extracted_time} at step {step}, preserved: service={preserved_state['service']}, date={preserved_state['date']}")
            
            # Format time for display
            time_display = extracted_time
            hour = int(time_display.split(":")[0])
            if hour == 0:
                time_display = "12:00 AM"
            elif hour < 12:
                time_display = f"{hour}:00 AM"
            elif hour == 12:
                time_display = "12:00 PM"
            else:
                time_display = f"{hour-12}:00 PM"
            
            # If we're collecting name/phone, stay at that step
            if step in ["collect_name", "collect_phone"]:
                if step == "collect_name":
                    reply = f"Perfect, I've updated the time to {time_display}.\n\nWhat name should I put the booking under?"
                    return build_response(reply)
                elif step == "collect_phone":
                    name = booking.get("name", "")
                    reply = f"Perfect, I've updated the time to {time_display}.\n\nThanks, {name}.\n\nWhat is the best mobile number to reach you for confirmations or updates?"
                    return build_response(reply)
            else:
                # Time is updated, move to name collection (don't ask for time again)
                booking["step"] = "collect_name"
                reply = f"Perfect, I've updated the time to {time_display}.\n\nWhat name should I put the booking under?"
                return build_response(reply)

    # Step 1: select group
    if step == "select_group":
        # Button value or typed
        group = None
        if t in SERVICE_GROUPS:
            group = t
        else:
            for key, label in SERVICE_GROUPS.items():
                if t_lower == label.lower():
                    group = key
                    break
        if not group:
            suggestions = [make_suggestion(label, key) for key, label in SERVICE_GROUPS.items()]
            return build_response("I didn't catch that. Which type of care are you looking for?", suggestions)
        booking["group"] = group
        booking["step"] = "select_service"
        # Build service buttons
        group_services = SERVICES.get(group, {})
        suggestions = [make_suggestion(label, sid) for sid, label in group_services.items()]
        reply = f"Perfect. Here are some options under {SERVICE_GROUPS[group]}.\n\nWhich service would you like to book?"
        return build_response(reply, suggestions)

    # Step 2: select service
    if step == "select_service":
        group = booking.get("group")
        group_services = SERVICES.get(group, {})
        service = None
        # direct id
        if t in group_services:
            service = t
        else:
            for sid, label in group_services.items():
                if t_lower == label.lower():
                    service = sid
                    break
        if not service:
            suggestions = [make_suggestion(label, sid) for sid, label in group_services.items()]
            reply = f"I didn't recognize that option. Here are the options under {SERVICE_GROUPS[group]}:\n\nWhich service would you like to book?"
            return build_response(reply, suggestions)

        booking["service"] = service
        booking["step"] = "select_doctor"
        # Doctor buttons based on clinic eligibility
        doctor_names = doctors_for_service(service)
        suggestions = [make_suggestion("No preference – first available", "any")]
        for name in doctor_names:
            suggestions.append(make_suggestion(name, name))
        reply = f"Got it — {group_services[service]}.\n\nDo you have a practitioner preference?"
        return build_response(reply, suggestions)

    # Step 3: select doctor
    if step == "select_doctor":
        service_id = booking.get("service")
        doctor_names = doctors_for_service(service_id) if service_id else []
        choice = None
        if t_lower in ["any", "no preference", "first available"]:
            choice = "any"
        else:
            for name in doctor_names:
                if t_lower == name.lower():
                    choice = name
                    break
        if not choice:
            suggestions = [make_suggestion("No preference – first available", "any")]
            for name in doctor_names:
                suggestions.append(make_suggestion(name, name))
            return build_response("Please choose a practitioner from the options.", suggestions)

        booking["doctor"] = choice
        booking["step"] = "select_date"
        suggestions = [make_suggestion("Nov 25", "2025-11-25"), make_suggestion("Nov 26", "2025-11-26")]
        reply = "Great. Which day works best for you?"
        return build_response(reply, suggestions)

    # Step 4: select date
    if step == "select_date":
        parsed_date = None
        
        # First check exact matches
        if t in DEMO_DATES:
            parsed_date = t
        elif t_lower in ["nov 25", "nov 25th", "november 25", "november 25th"]:
            parsed_date = "2025-11-25"
        elif t_lower in ["nov 26", "nov 26th", "november 26", "november 26th"]:
            parsed_date = "2025-11-26"
        else:
            # Try parsing natural language date using LLM
            # Handle phrases like "actually november 25" by extracting just the date part
            date_text = t
            # Remove common prefixes like "actually", "change to", etc.
            date_text = re.sub(r'^(actually|change to|switch to|update to|modify to)\s+', '', date_text, flags=re.IGNORECASE)
            date_text = date_text.strip()
            
            try:
                parsed_date = parse_user_date(date_text)
                if parsed_date:
                    logger.info(f"[BOOKING] Parsed date: '{t}' -> '{date_text}' -> {parsed_date}")
            except Exception as e:
                logger.error(f"Error parsing date '{t}': {e}")
        
        if parsed_date:
            # Preserve booking state before date update
            preserved_state = {
                "service": booking.get("service"),
                "doctor": booking.get("doctor"),
                "time": booking.get("time"),
                "name": booking.get("name"),
                "phone": booking.get("phone")
            }
            logger.info(f"[BOOKING] Preserving state before date update: {preserved_state}")
            
            # Also check patient_data if name/phone not in booking
            patient_data = s.get("patient_data", {}) or {}
            if not preserved_state["name"]:
                preserved_state["name"] = patient_data.get("name")
            if not preserved_state["phone"]:
                preserved_state["phone"] = normalize_phone(patient_data.get("phone", ""))
            
            booking["date"] = parsed_date
            # Explicitly preserve other fields
            booking["service"] = preserved_state["service"]
            booking["doctor"] = preserved_state["doctor"]
            booking["time"] = preserved_state["time"]
            booking["name"] = preserved_state["name"]
            booking["phone"] = preserved_state["phone"]
            logger.info(f"[BOOKING] Date set to {parsed_date} at step {step}, preserved: service={preserved_state['service']}, doctor={preserved_state['doctor']}, name={preserved_state['name']}, phone={preserved_state['phone']}")
            booking["step"] = "select_time"
            suggestions = [make_suggestion("10:00 AM", "10:00"), make_suggestion("2:00 PM", "14:00"), make_suggestion("4:00 PM", "16:00")]
            reply = "And what time works best for you?"
            return build_response(reply, suggestions)
        else:
            # Date not recognized - show options
            suggestions = [make_suggestion("Nov 25", "2025-11-25"), make_suggestion("Nov 26", "2025-11-26")]
            reply = "Please choose one of these dates."
            return build_response(reply, suggestions)

    # Step 5: select time
    if step == "select_time":
        # Check if user is asking for specific time preferences (e.g., "after work", "evening")
        time_preference_keywords = ["after work", "evening", "late", "night", "after 5", "after work hours"]
        is_time_preference_request = any(keyword in t_lower for keyword in time_preference_keywords)
        
        if is_time_preference_request:
            # Show only evening/after-work time slots
            suggestions = [
                make_suggestion("4:00 PM", "16:00"),
                make_suggestion("5:00 PM", "17:00"),
                make_suggestion("6:00 PM", "18:00")
            ]
            reply = "Here are our after-work time slots. Which one works best for you?"
            return build_response(reply, suggestions)
        
        # Normal time selection logic with enhanced extraction
        time_set = False
        extracted_time = None
        
        # Try parsing various time formats including "4 00pm", "timing to 2 pm"
        time_pattern = re.search(r'(\d{1,2})\s*:?\s*(\d{2})?\s*(am|pm)', t_lower)
        if time_pattern:
            hour = int(time_pattern.group(1))
            period = time_pattern.group(3)
            if "pm" in period and hour < 12:
                hour += 12
            elif "am" in period and hour == 12:
                hour = 0
            extracted_time = f"{hour:02d}:00"
            time_set = True
        
        # Direct matches
        if not time_set:
            if t in DEMO_TIMES or t in ["10:00", "14:00", "16:00", "17:00", "18:00"]:
                extracted_time = t if ":" in t else "10:00"
                time_set = True
            elif t_lower in ["10:00 am", "10 am", "10am"]:
                extracted_time = "10:00"
                time_set = True
            elif t_lower in ["2:00 pm", "2 pm", "2pm", "14:00"]:
                extracted_time = "14:00"
                time_set = True
            elif t_lower in ["4:00 pm", "4 pm", "4pm", "16:00", "4 00pm", "4 00 pm"]:
                extracted_time = "16:00"
                time_set = True
            elif t_lower in ["5:00 pm", "5 pm", "5pm", "17:00"]:
                extracted_time = "17:00"
                time_set = True
            elif t_lower in ["6:00 pm", "6 pm", "6pm", "18:00"]:
                extracted_time = "18:00"
                time_set = True
        
        # If pattern matching failed, try LLM extraction for phrases like "change timing to 2 pm"
        if not time_set:
            try:
                llm = get_llm_service()
                extracted_time = llm.extract_time_from_text(t)
                if extracted_time:
                    time_set = True
                    logger.info(f"[BOOKING] LLM extracted time at select_time step: {t} -> {extracted_time}")
            except Exception as e:
                logger.error(f"Error using LLM to extract time: {e}")
        
        if time_set and extracted_time:
            # Preserve booking state before time update
            preserved_state = {
                "service": booking.get("service"),
                "doctor": booking.get("doctor"),
                "date": booking.get("date"),
                "name": booking.get("name"),
                "phone": booking.get("phone")
            }
            logger.info(f"[BOOKING] Preserving state before time update at select_time: {preserved_state}")
            
            booking["time"] = extracted_time
            # Explicitly preserve other fields
            booking["service"] = preserved_state["service"]
            booking["doctor"] = preserved_state["doctor"]
            booking["date"] = preserved_state["date"]
            booking["name"] = preserved_state["name"]
            booking["phone"] = preserved_state["phone"]
            logger.info(f"[BOOKING] Time set to {extracted_time} at step {step}, preserved: service={preserved_state['service']}, date={preserved_state['date']}")
            
            # Check if patient data exists and has name/phone
            patient_data = s.get("patient_data", {}) or {}
            patient_name = booking.get("name") or patient_data.get("name")
            patient_phone = booking.get("phone") or normalize_phone(patient_data.get("phone", ""))
            
            if patient_name and patient_phone:
                # Both name and phone exist - skip to confirmation
                booking["name"] = patient_name
                booking["phone"] = patient_phone
                booking["step"] = "done"
                
                # Build confirmation
                service_label = SERVICES.get(booking.get("group"), {}).get(booking.get("service"), booking.get("service", "appointment"))
                doctor_label = booking.get("doctor") if booking.get("doctor") != "any" else "first available practitioner"
                date_label = booking.get("date")
                time_label = booking.get("time")
                time_display = time_label
                if time_label:
                    try:
                        hour, minute = map(int, time_label.split(":"))
                        period = "AM"
                        if hour >= 12:
                            period = "PM"
                        if hour == 0:
                            hour = 12
                        elif hour > 12:
                            hour -= 12
                        time_display = f"{hour}:{minute:02d} {period}"
                    except Exception:
                        time_display = time_label
                facts = (
                    f"Your appointment is confirmed.\n\n"
                    f"Service: {service_label}\n"
                    f"Practitioner: {doctor_label}\n"
                    f"Date: {date_label}\n"
                    f"Time: {time_display}\n"
                )
                suggestions = [
                    make_suggestion("Parking & directions", "parking"),
                    make_suggestion("Ask another question", "ask_question"),
                ]
                s["flow"] = "idle"
                s["last_booking"] = {
                    "service": booking.get("service"),
                    "group": booking.get("group"),
                    "doctor": booking.get("doctor"),
                    "date": booking.get("date"),
                    "time": booking.get("time"),
                }
                return build_response(facts, suggestions)
            elif patient_name:
                # Name exists but no phone - ask for phone
                booking["name"] = patient_name
                booking["step"] = "collect_phone"
                reply = f"Great, I've reserved that time.\n\nThanks, {patient_name}.\n\nWhat is the best mobile number to reach you for confirmations or updates?"
                return build_response(reply)
            else:
                # No name - ask for name
                booking["step"] = "collect_name"
                reply = "Great, I've reserved that time.\n\nWhat name should I put the booking under?"
                return build_response(reply)
        else:
            suggestions = [make_suggestion("10:00 AM", "10:00"), make_suggestion("2:00 PM", "14:00"), make_suggestion("4:00 PM", "16:00")]
            return build_response("Please choose one of these times.", suggestions)

    # Step 6: collect name
    if step == "collect_name":
        # Check if name already exists from patient_data
        patient_data = s.get("patient_data", {}) or {}
        existing_name = booking.get("name") or patient_data.get("name")
        existing_phone = booking.get("phone") or normalize_phone(patient_data.get("phone", ""))
        
        # If user says they already gave their name, use existing patient data
        if existing_name and ("already" in t_lower or "gave" in t_lower or "provided" in t_lower or "told" in t_lower):
            if existing_phone:
                # Both name and phone exist - confirm booking
                booking["name"] = existing_name
                booking["phone"] = existing_phone
                booking["step"] = "done"
                
                # Build confirmation
                service_label = SERVICES.get(booking.get("group"), {}).get(booking.get("service"), booking.get("service", "appointment"))
                doctor_label = booking.get("doctor") if booking.get("doctor") != "any" else "first available practitioner"
                date_label = booking.get("date")
                time_label = booking.get("time")
                time_display = time_label
                if time_label:
                    try:
                        hour, minute = map(int, time_label.split(":"))
                        period = "AM"
                        if hour >= 12:
                            period = "PM"
                        if hour == 0:
                            hour = 12
                        elif hour > 12:
                            hour -= 12
                        time_display = f"{hour}:{minute:02d} {period}"
                    except Exception:
                        time_display = time_label
                facts = (
                    f"Your appointment is confirmed.\n\n"
                    f"Service: {service_label}\n"
                    f"Practitioner: {doctor_label}\n"
                    f"Date: {date_label}\n"
                    f"Time: {time_display}\n"
                )
                suggestions = [
                    make_suggestion("Parking & directions", "parking"),
                    make_suggestion("Ask another question", "ask_question"),
                ]
                s["flow"] = "idle"
                s["last_booking"] = {
                    "service": booking.get("service"),
                    "group": booking.get("group"),
                    "doctor": booking.get("doctor"),
                    "date": booking.get("date"),
                    "time": booking.get("time"),
                }
                return build_response(facts, suggestions)
            else:
                # Name exists but no phone - ask for phone
                booking["name"] = existing_name
                booking["step"] = "collect_phone"
                reply = f"Thanks, {existing_name}.\n\nWhat is the best mobile number to reach you for confirmations or updates?"
                return build_response(reply)
        
        # If name already exists, skip to phone collection
        if existing_name and not existing_phone:
            booking["name"] = existing_name
            booking["step"] = "collect_phone"
            reply = f"Thanks, {existing_name}.\n\nWhat is the best mobile number to reach you for confirmations or updates?"
            return build_response(reply)
        
        # If both name and phone exist, skip to confirmation
        if existing_name and existing_phone:
            booking["name"] = existing_name
            booking["phone"] = existing_phone
            booking["step"] = "done"
            
            # Build confirmation
            service_label = SERVICES.get(booking.get("group"), {}).get(booking.get("service"), booking.get("service", "appointment"))
            doctor_label = booking.get("doctor") if booking.get("doctor") != "any" else "first available practitioner"
            date_label = booking.get("date")
            time_label = booking.get("time")
            time_display = time_label
            if time_label:
                try:
                    hour, minute = map(int, time_label.split(":"))
                    period = "AM"
                    if hour >= 12:
                        period = "PM"
                    if hour == 0:
                        hour = 12
                    elif hour > 12:
                        hour -= 12
                    time_display = f"{hour}:{minute:02d} {period}"
                except Exception:
                    time_display = time_label
            facts = (
                f"Your appointment is confirmed.\n\n"
                f"Service: {service_label}\n"
                f"Practitioner: {doctor_label}\n"
                f"Date: {date_label}\n"
                f"Time: {time_display}\n"
            )
            suggestions = [
                make_suggestion("Parking & directions", "parking"),
                make_suggestion("Ask another question", "ask_question"),
            ]
            s["flow"] = "idle"
            s["last_booking"] = {
                "service": booking.get("service"),
                "group": booking.get("group"),
                "doctor": booking.get("doctor"),
                "date": booking.get("date"),
                "time": booking.get("time"),
            }
            return build_response(facts, suggestions)
        
        # Use LLM to smartly extract name and phone from the input
        try:
            llm = get_llm_service()
            extraction = llm.extract_name_and_phone(t)
            
            extracted_name = extraction.get("name")
            extracted_phone = extraction.get("phone")
            
            # If we got both name and phone in one message
            if extracted_name and extracted_phone:
                booking["name"] = extracted_name
                booking["phone"] = extracted_phone
                booking["step"] = "done"
                
                # Build confirmation
                service_label = SERVICES[booking["group"]][booking["service"]]
                doctor_label = booking["doctor"] if booking["doctor"] != "any" else "first available practitioner"
                date_label = booking["date"]
                time_label = booking["time"]
                time_display = time_label
                if time_label:
                    try:
                        hour, minute = map(int, time_label.split(":"))
                        period = "AM"
                        if hour >= 12:
                            period = "PM"
                        if hour == 0:
                            hour = 12
                        elif hour > 12:
                            hour -= 12
                        time_display = f"{hour}:{minute:02d} {period}"
                    except Exception:
                        time_display = time_label
                facts = (
                    f"Your appointment is confirmed.\n\n"
                    f"Service: {service_label}\n"
                    f"Practitioner: {doctor_label}\n"
                    f"Date: {date_label}\n"
                    f"Time: {time_display}\n"
                )
                suggestions = [
                    make_suggestion("Parking & directions", "parking"),
                    make_suggestion("Ask another question", "ask_question"),
                ]
                s["flow"] = "idle"
                s["last_booking"] = {
                    "service": booking.get("service"),
                    "group": booking.get("group"),
                    "doctor": booking.get("doctor"),
                    "date": booking.get("date"),
                    "time": booking.get("time"),
                }
                return build_response(facts, suggestions)
            
            # If we only got name
            elif extracted_name:
                booking["name"] = extracted_name
                booking["step"] = "collect_phone"
                reply = f"Thanks, {extracted_name}.\n\nWhat is the best mobile number to reach you for confirmations or updates?"
                return build_response(reply)
            
            # No valid name extracted
            else:
                return build_response("Please provide your full name for the booking.")
                
        except Exception as e:
            logger.error(f"Error extracting name/phone: {e}")
            # Fallback to simple extraction
            name = t.strip()
            if len(name) < 2:
                return build_response("Please provide your full name for the booking.")
            booking["name"] = name
            booking["step"] = "collect_phone"
            reply = f"Thanks, {name}.\n\nWhat is the best mobile number to reach you for confirmations or updates?"
            return build_response(reply)

    # Step 7: collect phone
    if step == "collect_phone":
        # Check if name is already set (shouldn't ask for it again)
        if not booking.get("name"):
            logger.error("Phone collection reached without name being set")
            booking["step"] = "collect_name"
            return build_response("Let's start with your name. What name should I put the booking under?")
        
        digits = "".join(ch for ch in t if ch.isdigit())
        if len(digits) < 10:
            return build_response("Please provide a valid 10‑digit mobile number.")
        booking["phone"] = digits
        
        # If patient status is "returning" and we haven't found patient data yet, try to look it up
        if s.get("patient_status") == "returning" and not s.get("patient_data"):
            patient_record = find_patient_by_phone(digits)
            if patient_record:
                s["patient_data"] = patient_record
                logger.info(f"[BOOKING] Found returning patient: {patient_record.get('name')}")
                # Update booking name if not already set
                if not booking.get("name"):
                    booking["name"] = patient_record.get("name")
        
        booking["step"] = "done"

        # Build simple confirmation
        service_label = SERVICES[booking["group"]][booking["service"]]
        doctor_label = booking["doctor"] if booking["doctor"] != "any" else "first available practitioner"
        date_label = booking["date"]
        time_label = booking["time"]
        time_display = time_label
        if time_label:
            try:
                hour, minute = map(int, time_label.split(":"))
                period = "AM"
                if hour >= 12:
                    period = "PM"
                if hour == 0:
                    hour = 12
                elif hour > 12:
                    hour -= 12
                time_display = f"{hour}:{minute:02d} {period}"
            except Exception:
                time_display = time_label
        facts = (
            f"Your appointment is confirmed.\n\n"
            f"Service: {service_label}\n"
            f"Practitioner: {doctor_label}\n"
            f"Date: {date_label}\n"
            f"Time: {time_display}\n"
        )
        suggestions = [
            make_suggestion("Parking & directions", "parking"),
            make_suggestion("Ask another question", "ask_question"),
        ]
        # Keep booking data in session for context-aware follow-up questions
        # Don't clear it - just mark flow as idle
        s["flow"] = "idle"
        # Store the completed booking info for context retention
        s["last_booking"] = {
            "service": booking.get("service"),
            "group": booking.get("group"),
            "doctor": booking.get("doctor"),
            "date": booking.get("date"),
            "time": booking.get("time"),
        }
        return build_response(facts, suggestions)

    # Fallback inside booking
    return build_response("Let’s continue with your booking. Please choose from the options above.")


def handle_service_info(text: str) -> JSONResponse:
    """Answer informational questions about services or service groups using clinic data."""
    match = _match_service_or_group(text)
    service_id = match.get("service_id")
    group_id = match.get("group_id")

    # If we have a specific service, answer about that
    if service_id:
        svc = DATA_SERVICES.get(service_id, {})
        label = svc.get("label", service_id)
        group = svc.get("group")
        group_label = DATA_SERVICE_GROUPS.get(group, {}).get("label", "") if group else ""
        group_desc = SERVICE_GROUP_DESCRIPTIONS.get(group, "")

        parts: List[str] = [label]
        if group_label:
            parts.append(f"This is part of our {group_label} offerings at Nova Clinic.")
        if group_desc:
            parts.append("")
            parts.append(group_desc)

        # If the service itself has a description field in data.py, surface it
        service_desc = svc.get("description", "").strip()
        if service_desc:
            parts.append("")
            parts.append(service_desc)

        # Simple group-specific explanation
        if group == "massage":
            parts.append("")
            parts.append(
                "These sessions are typically used for pain relief, easing muscle tension, "
                "supporting recovery from desk work or training, and general nervous system reset."
            )
        elif group == "acupuncture_tcm":
            parts.append("")
            parts.append(
                "These visits use acupuncture and related TCM techniques to rebalance the nervous system, "
                "improve circulation, and support digestion, sleep, and mood."
            )
        elif group == "naturopathic":
            parts.append("")
            parts.append(
                "Naturopathic visits are longer consults focused on root-cause assessment, functional testing, "
                "and building a stepwise treatment plan."
            )
        elif group == "osteopathic":
            parts.append("")
            parts.append(
                "Osteopathic manual therapy is hands-on structural work to improve mobility, alignment, and pain patterns."
            )

        # Mention typical clinicians for extra context
        clinician_names = doctors_for_service(service_id)
        if clinician_names:
            parts.append("")
            parts.append("You’d typically see: " + ", ".join(clinician_names) + ".")

        parts.append("")
        parts.append("If you’d like, I can help you book this service.")
        reply = "\n".join(parts)
        suggestions = [
            make_suggestion("Book this service", "book"),
            make_suggestion("See other services", "services"),
        ]
        return build_response(reply, suggestions)

    # If only a group is known, describe the group and list key services
    if group_id:
        group_label = DATA_SERVICE_GROUPS.get(group_id, {}).get("label", group_id)
        group_desc = SERVICE_GROUP_DESCRIPTIONS.get(group_id, "")
        group_services = PRIMARY_SERVICES_BY_GROUP.get(group_id, [])

        parts = [group_label]
        if group_desc:
            parts.append("")
            parts.append(group_desc)

        if group_services:
            parts.append("")
            parts.append("Here are some of the main services in this area:")
            for sid in group_services:
                svc = DATA_SERVICES.get(sid, {})
                label = svc.get("label", sid)
                parts.append(f"• {label}")

        parts.append("")
        parts.append("I can help you book any of these, or answer more specific questions.")
        reply = "\n".join(parts)

        suggestions = [make_suggestion("Book an Appointment", "book")]
        return build_response(reply, suggestions)

    # Fallback: no clear match
    return build_response(
        "We offer naturopathic medicine, acupuncture & TCM, osteopathic manual therapy, and massage therapy.\n\n"
        "You can ask about a specific service (for example, 'What is a naturopathic initial visit?' or "
        "'What happens during therapeutic massage?')."
    )


def handle_parking_and_directions() -> JSONResponse:
    """Return parking and directions info from clinic data."""
    branch = BRANCHES.get(BRANCH_ID, {})
    name = branch.get("name", "the clinic")
    address = branch.get("address", "")
    parking = branch.get("parking", "")
    how_to_reach = branch.get("how_to_reach", "")

    parts: List[str] = [f"Parking & directions for {name}"]
    if address:
        parts.append("")
        parts.append(f"Address: {address}")
    if parking:
        parts.append("")
        parts.append(f"Parking: {parking}")
    if how_to_reach:
        parts.append("")
        parts.append(f"How to find us: {how_to_reach}")

    parts.append("")
    parts.append("If you're using a maps app, searching for 'Nova Naturopathic Integrative Clinic' in Calgary will take you to the right building.")

    reply = "\n".join(parts)
    suggestions = [
        make_suggestion("Book another appointment", "book"),
        make_suggestion("Ask another question", "ask_question"),
    ]
    return build_response(reply, suggestions)


def _is_what_to_bring_question(text: str) -> bool:
    """Detect if user is asking what to bring/prepare for appointment."""
    t = text.lower()
    bring_keywords = [
        "bring",
        "bring anything",
        "bring something",
        "what to bring",
        "what should i bring",
        "what do i bring",
        "what do i need to bring",
        "what should i bring with me",
        "prepare",
        "preparation",
        "what to prepare",
        "what should i prepare",
        "what do i need",
        "what do i need to bring",
        "anything else",
        "anything i need",
        "what else",
    ]
    return any(kw in t for kw in bring_keywords)


def handle_what_to_bring(s: Session) -> Optional[JSONResponse]:
    """Answer what to bring/prepare based on the booked service."""
    # Check both current booking and last_booking (for post-completion questions)
    booking = s.get("booking", {})
    last_booking = s.get("last_booking", {})
    service_id = booking.get("service") or last_booking.get("service")
    
    if not service_id:
        # No service booked yet - generic answer
        reply = (
            "For most appointments, you don't need to bring anything special.\n\n"
            "However, if you're coming for:\n"
            "• Naturopathic visits: Bring any recent lab results or test results you'd like reviewed.\n"
            "• Acupuncture/TCM: Wear loose, comfortable clothing.\n"
            "• Massage or Osteopathic: Also wear loose, comfortable clothing.\n\n"
            "Once you book a specific service, I can give you more tailored guidance."
        )
        suggestions = [
            make_suggestion("Book an Appointment", "book"),
            make_suggestion("Ask another question", "ask_question"),
        ]
        return build_response(reply, suggestions)
    
    # We have a booked service - provide specific guidance
    svc = DATA_SERVICES.get(service_id, {})
    service_label = svc.get("label", service_id)
    group = svc.get("group", "")
    
    parts: List[str] = [f"For your {service_label} appointment:"]
    parts.append("")
    
    # Check if there's aftercare info that might inform what to bring
    aftercare_info = None
    for aftercare_key, aftercare_data in AFTERCARE_LIBRARY.items():
        applies_to = aftercare_data.get("applies_to", [])
        if service_id in applies_to:
            aftercare_info = aftercare_data
            break
    
    # Group-specific guidance
    if group == "naturopathic":
        parts.append("• Bring any recent lab results, test results, or medical records you'd like reviewed.")
        parts.append("• If you're taking supplements or medications, bring a list or the bottles.")
        parts.append("• Wear comfortable clothing (no special prep needed).")
        if "initial" in service_id:
            parts.append("• For initial visits, you may want to bring a list of your health concerns and goals.")
    elif group == "acupuncture_tcm":
        parts.append("• Wear loose, comfortable clothing that allows access to arms, legs, and back.")
        parts.append("• Avoid heavy meals right before your appointment.")
        parts.append("• If you have any recent lab results or health records, you can bring them, but it's not required.")
    elif group == "osteopathic":
        parts.append("• Wear loose, comfortable clothing (yoga pants, athletic wear, or similar).")
        parts.append("• The practitioner will need to assess your movement, so clothes that allow flexibility are ideal.")
    elif group == "massage":
        parts.append("• Wear comfortable clothing.")
        parts.append("• You'll be covered with sheets during the massage, so you can undress to your comfort level.")
        if "prenatal" in service_id:
            parts.append("• If you have any pregnancy-related concerns or restrictions from your OB/GYN, let your RMT know.")
    
    parts.append("")
    parts.append("That's about it! We'll take care of the rest when you arrive.")
    
    reply = "\n".join(parts)
    suggestions = [
        make_suggestion("Parking & directions", "parking"),
        make_suggestion("Ask another question", "ask_question"),
    ]
    return build_response(reply, suggestions)


@app.post("/chat")
def chat(session_id: str = Form(...), text: str = Form(...)):
    s = get_session(session_id)
    user_text = text.strip()
    
    logger.info(f"[SESSION {session_id[:8]}] User input: '{user_text}' | Flow: {s.get('flow')} | Booking step: {s.get('booking', {}).get('step')}")

    # Emergency always first
    if is_emergency(user_text):
        logger.warning(f"[SESSION {session_id[:8]}] EMERGENCY DETECTED: '{user_text}'")
        reply = (
            "This sounds like it could be an emergency.\n\n"
            "Please call 911 or go to your nearest emergency department or urgent care immediately. "
            "Once you're safe, I can help you with booking or follow‑up questions."
        )
        return build_response(reply)

    # ===== PATIENT LOOKUP FOR RETURNING PATIENTS =====
    # If patient status is "returning" and we don't have patient data yet, try to look it up
    patient_status = s.get("patient_status")
    if patient_status == "returning" and not s.get("patient_data"):
        # Try to extract phone number from user text
        try:
            llm = get_llm_service()
            extraction = llm.extract_name_and_phone(user_text)
            extracted_phone = extraction.get("phone")
            
            if extracted_phone:
                patient_record = find_patient_by_phone(extracted_phone)
                if patient_record:
                    s["patient_data"] = patient_record
                    logger.info(f"[SESSION {session_id[:8]}] Found patient record: {patient_record.get('name')}")
                    
                    # Store patient info in booking for later use
                    if not s["booking"].get("name"):
                        s["booking"]["name"] = patient_record.get("name")
                    if not s["booking"].get("phone"):
                        s["booking"]["phone"] = extracted_phone
                    
                    # Generate personalized greeting
                    greeting = llm.generate_returning_patient_greeting(
                        patient_record,
                        DATA_SERVICES,
                        DATA_DOCTORS
                    )
                    
                    # Build last booking info for rescheduling suggestions
                    last_service_id = patient_record.get("last_treatment_id")
                    last_doctor_id = patient_record.get("last_doctor_id")
                    last_visit = patient_record.get("last_visit")
                    
                    if last_service_id:
                        # Store last booking info for rescheduling context
                        s["last_booking"] = {
                            "service": last_service_id,
                            "group": DATA_SERVICES.get(last_service_id, {}).get("group"),
                            "doctor": DATA_DOCTORS.get(last_doctor_id, {}).get("name") if last_doctor_id else None,
                            "date": last_visit,
                            "time": None,
                        }
                        
                        # Check if last visit date has passed
                        last_visit_passed = False
                        if last_visit:
                            try:
                                visit_date = datetime.strptime(last_visit, "%Y-%m-%d").date()
                                today = datetime.now().date()
                                last_visit_passed = visit_date < today
                            except (ValueError, TypeError) as e:
                                logger.error(f"Error parsing last_visit date '{last_visit}': {e}")
                                # Default to assuming it's passed if we can't parse
                                last_visit_passed = True
                        
                        # Add appropriate suggestions based on whether visit date has passed
                        last_service_label = DATA_SERVICES.get(last_service_id, {}).get("label", "your last appointment")
                        if last_visit_passed:
                            # Visit date has passed - suggest booking follow-up appointment
                            suggestions = [
                                make_suggestion("Book follow-up", "book"),
                                make_suggestion("Ask a question", "ask_question"),
                            ]
                        else:
                            # Visit date is in the future - suggest rescheduling
                            suggestions = [
                                make_suggestion("Reschedule appointment", "reschedule"),
                                make_suggestion("Ask a question", "ask_question"),
                            ]
                    else:
                        suggestions = [
                            make_suggestion("Book an Appointment", "book"),
                            make_suggestion("Ask a question", "ask_question"),
                        ]
                    
                    return build_response(greeting, suggestions)
        except Exception as e:
            logger.error(f"[SESSION {session_id[:8]}] Error looking up patient: {e}")
            # Continue with normal flow if lookup fails

    # "Ask a question" button / intent – invite free-form question
    if user_text.lower() in ["ask_question", "ask a question", "another question", "ask another question"]:
        booking = s.get("booking", {})
        service_id = booking.get("service")
        if service_id:
            svc = DATA_SERVICES.get(service_id, {})
            label = svc.get("label", service_id)
            reply = (
                f"Of course — I'm here to help.\n\n"
                f"You can ask anything about your upcoming {label} appointment, or any other question you have."
            )
        else:
            reply = "Of course — I'm here to help.\n\nWhat would you like to know?"
        return build_response(reply)

    # Parking & directions (from confirmation button or manual ask)
    parking_triggers = [
        "parking",
        "parking & directions",
        "parking_directions",
        "directions",
        "where are you",
        "location",
        "address",
        "how do i get there",
    ]
    if user_text.lower() in parking_triggers:
        return handle_parking_and_directions()
    
    # Continue booking after answering a question
    if user_text.lower() in ["continue_booking", "continue booking"]:
        if s.get("flow") == "booking":
            # Resume booking flow from current step
            booking = s.get("booking", {})
            step = booking.get("step")
            
            if step == "select_group":
                suggestions = [make_suggestion(label, key) for key, label in SERVICE_GROUPS.items()]
                reply = "Great, let's continue.\n\nWhich type of care are you looking for?"
                return build_response(reply, suggestions)
            elif step == "select_service":
                group = booking.get("group")
                group_services = SERVICES.get(group, {})
                suggestions = [make_suggestion(label, sid) for sid, label in group_services.items()]
                reply = f"Perfect. Here are some options under {SERVICE_GROUPS[group]}.\n\nWhich service would you like to book?"
                return build_response(reply, suggestions)
            elif step == "select_doctor":
                service_id = booking.get("service")
                doctor_names = doctors_for_service(service_id) if service_id else []
                suggestions = [make_suggestion("No preference – first available", "any")]
                for name in doctor_names:
                    suggestions.append(make_suggestion(name, name))
                reply = "Do you have a practitioner preference?"
                return build_response(reply, suggestions)
            elif step == "select_date":
                suggestions = [make_suggestion("Nov 25", "2025-11-25"), make_suggestion("Nov 26", "2025-11-26")]
                reply = "Great. Which day works best for you?"
                return build_response(reply, suggestions)
            elif step == "select_time":
                suggestions = [make_suggestion("10:00 AM", "10:00"), make_suggestion("2:00 PM", "14:00"), make_suggestion("4:00 PM", "16:00")]
                reply = "And what time works best for you?"
                return build_response(reply, suggestions)
            elif step == "collect_name":
                reply = "What name should I put the booking under?"
                return build_response(reply)
            elif step == "collect_phone":
                name = booking.get("name", "")
                reply = f"Thanks, {name}.\n\nWhat is the best mobile number to reach you for confirmations or updates?"
                return build_response(reply)
            else:
                # Fallback: try handle_booking
                return handle_booking(s, "")
        else:
            # No active booking, start new one
            return start_booking(s)
    
    # Handle reschedule service choice buttons
    # Check for "keep_service" button or button label that starts with "keep"
    is_keep_service = (
        user_text.lower() == "keep_service" or 
        (user_text.lower().startswith("keep") and s.get("last_booking"))
    )
    
    if is_keep_service:
        # Check if we're in reschedule context (have last_booking)
        if s.get("last_booking"):
            # We're rescheduling - set up booking state with same service
            last_booking = s.get("last_booking", {})
            last_service = last_booking.get("service")
            
            if last_service and last_service in DATA_SERVICES:
                svc = DATA_SERVICES[last_service]
                service_label = svc.get("label", last_service)
                group_id = svc.get("group")
                
                # Get patient name and phone from patient_data if available
                patient_data = s.get("patient_data", {}) or {}
                patient_name = patient_data.get("name") or last_booking.get("name")
                patient_phone = normalize_phone(patient_data.get("phone", "") or last_booking.get("phone", ""))
                
                # Set up booking state
                s["flow"] = "booking"
                booking_state = {
                    "step": "select_doctor" if not last_booking.get("doctor") else "select_date",
                    "group": group_id,
                    "service": last_service,
                    "doctor": last_booking.get("doctor") if last_booking.get("doctor") else None,
                    "date": None,
                    "time": None,
                    "name": patient_name,
                    "phone": patient_phone,
                }
                s["booking"] = booking_state
                
                # If they had a doctor preference, skip to date selection
                if last_booking.get("doctor"):
                    reply = f"Perfect! I'll help you reschedule your {service_label} appointment.\n\nWhich day works best for you?"
                    suggestions = [make_suggestion("Nov 25", "2025-11-25"), make_suggestion("Nov 26", "2025-11-26")]
                    return build_response(reply, suggestions)
                else:
                    # Need to select doctor first
                    service_id = last_service
                    doctor_names = doctors_for_service(service_id) if service_id else []
                    suggestions = [make_suggestion("No preference – first available", "any")]
                    for name in doctor_names:
                        suggestions.append(make_suggestion(name, name))
                    reply = f"Perfect! I'll help you reschedule your {service_label} appointment.\n\nDo you have a practitioner preference?"
                    return build_response(reply, suggestions)
            else:
                # Service not found, start fresh
                return start_booking(s)
        elif s.get("flow") == "booking" and s.get("booking", {}).get("service"):
            # Already in booking flow with service selected - continue
            return handle_booking(s, "")
        else:
            # No reschedule context - start new booking
            return start_booking(s)
    
    if user_text.lower() == "different_service":
        # User wants a different service
        if s.get("last_booking"):
            # We're rescheduling - start fresh with different service
            s["last_booking"] = {}  # Clear last booking context
        return start_booking(s)
    
    # If in booking flow at select_time step, check for time preference requests
    # This prevents LLM from intercepting these as general questions
    if s.get("flow") == "booking" and s.get("booking", {}).get("step") == "select_time":
        time_preference_keywords = ["after work", "evening", "late", "night", "after 5", "timing", "time"]
        if any(keyword in user_text.lower() for keyword in time_preference_keywords):
            # Route directly to booking handler
            return handle_booking(s, user_text)

    # Navigation commands - bypass LLM to ensure correct flow
    if user_text.lower() in ["explore services", "services", "see services"]:
        suggestions = [make_suggestion(label, key) for key, label in SERVICE_GROUPS.items()]
        reply = "Here are the main types of care we offer.\n\nWhich one would you like to explore or book?"
        return build_response(reply, suggestions)

    if user_text.lower() in ["book an appointment", "book", "booking"]:
        return start_booking(s)

    # Check if user selected a service group (button click)
    # This handles "Massage Therapy", "Naturopathic Medicine", etc.
    for group_id, label in SERVICE_GROUPS.items():
        if user_text.lower() == label.lower() or user_text.lower() == group_id.lower():
            # Trigger logic to show services for this group
            s["flow"] = "booking"
            s["booking"]["step"] = "select_service"
            s["booking"]["group"] = group_id
            
            # Get services for this group
            group_services = {}
            for sid, svc in DATA_SERVICES.items():
                if svc.get("group") == group_id:
                    group_services[sid] = svc.get("label", sid)
            
            suggestions = [make_suggestion(lbl, sid) for sid, lbl in group_services.items()]
            reply = f"Perfect. Here are some options under {label}.\n\nWhich service would you like to book?"
            return build_response(reply, suggestions)

    # ===== HANDLE MODIFICATIONS DURING ACTIVE BOOKING =====
    # Use LLM to detect modifications before keyword checks
    # This must come BEFORE LLM intent classification to prevent reschedule misinterpretation
    if s.get("flow") == "booking":
        booking = s.get("booking", {})
        current_step = booking.get("step")
        
        # CRITICAL: Skip modification detection if user is making a normal selection at current step
        # Normal selections should go through the regular booking flow, not modification flow
        is_normal_selection = False
        if current_step == "select_doctor":
            # Check if this looks like a doctor name selection (not a modification request)
            # If it's just a name without modification keywords, it's a normal selection
            t_lower = user_text.lower()
            modification_keywords = ["change", "modify", "switch", "update", "actually", "instead", "different"]
            has_modification_keyword = any(kw in t_lower for kw in modification_keywords)
            if not has_modification_keyword:
                # No modification keywords - likely a normal selection
                is_normal_selection = True
        
        # Use LLM to detect if this is a modification request (only if not a normal selection)
        if not is_normal_selection:
            try:
                llm = get_llm_service()
                modification_result = llm.detect_booking_modification(user_text, booking)
                
                # CRITICAL: Additional validation - if we're at the step they're selecting for, it's likely NOT a modification
                mod_type = modification_result.get("modification_type")
                if mod_type == "doctor" and current_step == "select_doctor":
                    # User is selecting doctor at select_doctor step - this is normal, not modification
                    logger.info(f"[SESSION {session_id[:8]}] Skipping modification detection - normal selection at {current_step} step")
                    modification_result["is_modification"] = False
                elif mod_type == "service" and current_step == "select_service":
                    # User is selecting service at select_service step - this is normal, not modification
                    logger.info(f"[SESSION {session_id[:8]}] Skipping modification detection - normal selection at {current_step} step")
                    modification_result["is_modification"] = False
                elif mod_type == "date" and current_step == "select_date":
                    # User is selecting date at select_date step - this is normal, not modification
                    logger.info(f"[SESSION {session_id[:8]}] Skipping modification detection - normal selection at {current_step} step")
                    modification_result["is_modification"] = False
                elif mod_type == "time" and current_step == "select_time":
                    # User is selecting time at select_time step - this is normal, not modification
                    logger.info(f"[SESSION {session_id[:8]}] Skipping modification detection - normal selection at {current_step} step")
                    modification_result["is_modification"] = False
                
                if modification_result.get("is_modification") and modification_result.get("confidence", 0.0) > 0.6:
                    mod_type = modification_result.get("modification_type")
                    new_value = modification_result.get("new_value")
                    logger.info(f"[SESSION {session_id[:8]}] LLM detected modification: type={mod_type}, value={new_value}")
                    
                    # Handle date modification
                    if mod_type == "date" and new_value:
                        # Preserve booking state before modification
                        preserved_state = {
                        "service": booking.get("service"),
                        "doctor": booking.get("doctor"),
                        "time": booking.get("time"),
                        "name": booking.get("name"),
                        "phone": booking.get("phone"),
                            "step": current_step
                        }
                        logger.info(f"[SESSION {session_id[:8]}] Preserving booking state before date modification: {preserved_state}")
                        
                        # Parse the date using LLM
                        parsed_date = llm.parse_natural_date(new_value)
                        if parsed_date:
                            booking["date"] = parsed_date
                            # Explicitly preserve other booking fields
                            booking["service"] = preserved_state["service"]
                            booking["doctor"] = preserved_state["doctor"]
                            booking["time"] = preserved_state["time"]
                            booking["name"] = preserved_state["name"]
                            booking["phone"] = preserved_state["phone"]
                            logger.info(f"[SESSION {session_id[:8]}] Date modified to: {parsed_date}, preserved state: service={preserved_state['service']}, doctor={preserved_state['doctor']}, time={preserved_state['time']}, step={current_step}")
                            
                            # If we're past time selection, go back to time selection
                            if current_step in ["collect_name", "collect_phone"]:
                                booking["step"] = "select_time"
                                suggestions = [make_suggestion("10:00 AM", "10:00"), make_suggestion("2:00 PM", "14:00"), make_suggestion("4:00 PM", "16:00")]
                                reply = f"Got it, I've updated the date to {parsed_date}.\n\nWhat time works best for you?"
                                return build_response(reply, suggestions)
                            elif current_step == "select_time":
                                # Already at time selection, just confirm date change
                                suggestions = [make_suggestion("10:00 AM", "10:00"), make_suggestion("2:00 PM", "14:00"), make_suggestion("4:00 PM", "16:00")]
                                reply = f"Perfect, I've updated the date to {parsed_date}.\n\nWhat time works best for you?"
                                return build_response(reply, suggestions)
                            else:
                                # Continue from current step
                                return handle_booking(s, user_text)
                        else:
                            # Date parsing failed, show options
                            suggestions = [make_suggestion("Nov 25", "2025-11-25"), make_suggestion("Nov 26", "2025-11-26")]
                            reply = f"I didn't recognize that date. Please choose one of these dates:"
                            return build_response(reply, suggestions)
                    
                    # Handle time modification
                    elif mod_type == "time" and new_value:
                        # Preserve booking state before modification
                        preserved_state = {
                        "service": booking.get("service"),
                        "doctor": booking.get("doctor"),
                        "date": booking.get("date"),
                        "name": booking.get("name"),
                        "phone": booking.get("phone"),
                            "step": current_step
                        }
                        logger.info(f"[SESSION {session_id[:8]}] Preserving booking state before time modification: {preserved_state}")
                        
                        # Extract time using LLM
                        extracted_time = llm.extract_time_from_text(new_value if new_value else user_text)
                        if extracted_time:
                            booking["time"] = extracted_time
                            # Explicitly preserve other booking fields
                            booking["service"] = preserved_state["service"]
                            booking["doctor"] = preserved_state["doctor"]
                            booking["date"] = preserved_state["date"]
                            booking["name"] = preserved_state["name"]
                            booking["phone"] = preserved_state["phone"]
                            logger.info(f"[SESSION {session_id[:8]}] Time modified to: {extracted_time}, preserved state: service={preserved_state['service']}, doctor={preserved_state['doctor']}, date={preserved_state['date']}, step={current_step}")
                            
                            # Format time for display
                            hour = int(extracted_time.split(":")[0])
                            if hour == 0:
                                time_display = "12:00 AM"
                            elif hour < 12:
                                time_display = f"{hour}:00 AM"
                            elif hour == 12:
                                time_display = "12:00 PM"
                            else:
                                time_display = f"{hour-12}:00 PM"
                            
                            # Continue from current step
                            if current_step == "collect_name":
                                reply = f"Perfect, I've updated the time to {time_display}.\n\nWhat name should I put the booking under?"
                                return build_response(reply)
                            elif current_step == "collect_phone":
                                name = booking.get("name", "")
                                reply = f"Perfect, I've updated the time to {time_display}.\n\nThanks, {name}.\n\nWhat is the best mobile number to reach you for confirmations or updates?"
                                return build_response(reply)
                            else:
                                # Time is updated, move to name collection (don't ask for time again)
                                booking["step"] = "collect_name"
                                reply = f"Perfect, I've updated the time to {time_display}.\n\nWhat name should I put the booking under?"
                                return build_response(reply)
                        else:
                            # Time extraction failed, show options
                            suggestions = [make_suggestion("10:00 AM", "10:00"), make_suggestion("2:00 PM", "14:00"), make_suggestion("4:00 PM", "16:00")]
                            reply = "I didn't recognize that time. Please choose one of these times:"
                            return build_response(reply, suggestions)
                    
                    # Handle service modification
                    elif mod_type == "service":
                        logger.info(f"[SESSION {session_id[:8]}] Service modification detected")
                        # Reset to service selection
                        booking["step"] = "select_service"
                        booking["service"] = None
                        group = booking.get("group")
                        if group:
                            group_services = SERVICES.get(group, {})
                            suggestions = [make_suggestion(label, sid) for sid, label in group_services.items()]
                            reply = f"Sure, let's change the service. Here are the options under {SERVICE_GROUPS[group]}:\n\nWhich service would you like to book?"
                            return build_response(reply, suggestions)
                        else:
                            return start_booking(s)
                    
                    # Handle doctor modification
                    elif mod_type == "doctor":
                        # CRITICAL: Only treat as modification if we're NOT already at select_doctor step
                        # If we're at select_doctor step, this is a normal selection, not a modification
                        if current_step == "select_doctor":
                            # This is a normal selection, not a modification - skip modification handling
                            # and let normal booking flow handle it
                            logger.info(f"[SESSION {session_id[:8]}] Doctor selection detected at select_doctor step - skipping modification handling, treating as normal selection")
                            # Break out of modification handling - will fall through to normal booking handler
                            modification_result["is_modification"] = False
                        else:
                            # User wants to change doctor from a different step - this is a modification
                            logger.info(f"[SESSION {session_id[:8]}] Doctor modification detected from step {current_step}")
                            booking["step"] = "select_doctor"
                            booking["doctor"] = None
                            service_id = booking.get("service")
                            if service_id:
                                doctor_names = doctors_for_service(service_id)
                                suggestions = [make_suggestion("No preference – first available", "any")]
                                for name in doctor_names:
                                    suggestions.append(make_suggestion(name, name))
                                reply = "Sure, let's change the practitioner.\n\nDo you have a practitioner preference?"
                                return build_response(reply, suggestions)
                            else:
                                return handle_booking(s, user_text)
            
            except Exception as e:
                logger.error(f"[SESSION {session_id[:8]}] Error in LLM modification detection: {e}")
                # Fall through to keyword-based detection as backup
                pass
        
        # Fallback: keyword-based detection (kept as backup)
        t_lower = user_text.lower()
        change_keywords = ["change", "modify", "switch", "update", "actually", "instead"]
        time_keywords = ["time", "timing", "schedule", "slot", "4:00", "4 00", "4pm", "4 pm", "10:00", "10am", "2:00", "2pm", "2 pm"]
        date_keywords = ["date", "day", "november", "nov", "tomorrow", "monday", "tuesday"]
        
        wants_to_change_time = (
            any(kw in t_lower for kw in change_keywords) and 
            any(kw in t_lower for kw in time_keywords) and
            (current_step in ["select_time", "collect_name", "collect_phone"] or booking.get("time"))
        )
        
        wants_to_change_date = (
            any(kw in t_lower for kw in change_keywords) and 
            any(kw in t_lower for kw in date_keywords) and
            (current_step in ["select_date", "select_time", "collect_name", "collect_phone"] or booking.get("date"))
        )
        
        if wants_to_change_time:
            logger.info(f"[SESSION {session_id[:8]}] Keyword-based time change detected: '{user_text}'")
            return handle_booking(s, user_text)
        
        if wants_to_change_date:
            logger.info(f"[SESSION {session_id[:8]}] Keyword-based date change detected: '{user_text}'")
            return handle_booking(s, user_text)

    # ===== LLM-POWERED INTENT CLASSIFICATION =====
    # Get LLM service
    try:
        llm = get_llm_service()
        
        # Classify intent with full context including booking state
        intent_result = llm.classify_intent(user_text, {
            "flow": s.get("flow"),
            "booking_step": s.get("booking", {}).get("step"),
            "booking": s.get("booking", {}),  # Full booking state
            "last_booking": s.get("last_booking"),
        })
        
        llm_intent = intent_result.get("intent")
        confidence = intent_result.get("confidence", 0.0)
        
        logger.info(f"[SESSION {session_id[:8]}] LLM Intent: {llm_intent} (confidence: {confidence})")
        
        # Handle EMERGENCY detected by LLM (that hardcoded check missed)
        if llm_intent == "emergency" and confidence > 0.7:
            logger.warning(f"[SESSION {session_id[:8]}] LLM DETECTED EMERGENCY: '{user_text}'")
            emergency_reply = llm.generate_emergency_response(user_text)
            return build_response(emergency_reply)
            
        # Handle booking_modification intent (changes during active booking)
        if llm_intent == "booking_modification" and confidence > 0.6:
            # This should have been handled above, but if it slipped through, handle it here
            if s.get("flow") == "booking":
                logger.info(f"[SESSION {session_id[:8]}] LLM detected booking_modification, routing to handle_booking")
                return handle_booking(s, user_text)
        
        # Handle Reschedule - only for completed bookings (flow is idle)
        # CRITICAL: Check that we're NOT in active booking flow
        if llm_intent == "reschedule" and confidence > 0.6:
            # Only handle reschedule if we're NOT in active booking
            if s.get("flow") != "booking":
                return handle_reschedule(s, user_text)
            else:
                # User is in active booking, this is likely a modification, not reschedule
                logger.info(f"[SESSION {session_id[:8]}] Reschedule intent detected but in active booking, treating as modification")
                return handle_booking(s, user_text)
            
        # Handle Cancel
        if llm_intent == "cancel" and confidence > 0.6:
            if s.get("flow") == "booking":
                # Stop active booking process
                s["flow"] = "idle"
                s["booking"] = {}  # Clear booking data
                reply = "No problem, I've stopped the booking process. Is there anything else I can help you with?"
                suggestions = [
                    make_suggestion("Book an Appointment", "book"),
                    make_suggestion("Explore Services", "services")
                ]
                return build_response(reply, suggestions)
            elif s.get("last_booking"):
                # User wants to cancel a completed booking
                last_booking = s.get("last_booking", {})
                service_id = last_booking.get("service")
                
                # Generate context-aware cancellation response using LLM
                cancellation_response = llm.handle_cancellation(
                    user_text=user_text,
                    booking_context={
                        "service": DATA_SERVICES.get(service_id, {}).get("label", service_id) if service_id else "appointment",
                        "doctor": last_booking.get("doctor"),
                        "date": last_booking.get("date"),
                        "time": last_booking.get("time"),
                    }
                )
                
                # Clear the booking from session
                s["last_booking"] = {}
                s["flow"] = "idle"
                
                suggestions = [
                    make_suggestion("Book a new appointment", "book"),
                    make_suggestion("Explore Services", "services")
                ]
                logger.info(f"[SESSION {session_id[:8]}] Appointment cancelled")
                return build_response(cancellation_response, suggestions)
            else:
                # No booking to cancel - provide policy info
                # Fall through to question handler
                llm_intent = "question"
                user_text = "cancellation policy"
        
        # Handle questions FIRST - even during booking flow
        if llm_intent == "question" and confidence > 0.6:
            # IMPORTANT: Preserve booking state when answering questions
            # Store current booking state before answering
            current_booking = s.get("booking", {}).copy() if s.get("booking") else {}
            current_flow = s.get("flow")
            current_step = current_booking.get("step")
            
            # Search knowledge base for relevant information
            relevant_knowledge = search_knowledge(user_text, KNOWLEDGE_BASE)
            
            # Get LLM to answer the question naturally
            answer = llm.answer_question(
                question=user_text,
                knowledge_base=relevant_knowledge,
                context={
                    "last_booking": s.get("last_booking"),
                    "booking": current_booking,
                }
            )
            
            # Ensure booking state is preserved (it should be, but be explicit)
            if current_flow == "booking" and current_booking:
                s["flow"] = current_flow
                s["booking"] = current_booking
                logger.info(f"[SESSION {session_id[:8]}] Booking state preserved: step={current_step}, service={current_booking.get('service')}, date={current_booking.get('date')}")
            
            # Build context-aware suggestions
            suggestions = []
            if current_flow == "booking" and current_step:
                # User is in booking flow, offer to continue with context
                step_context = ""
                if current_step == "select_date":
                    step_context = "date selection"
                elif current_step == "select_time":
                    step_context = "time selection"
                elif current_step == "select_doctor":
                    step_context = "practitioner selection"
                elif current_step == "select_service":
                    step_context = "service selection"
                elif current_step == "collect_name":
                    step_context = "providing your details"
                elif current_step == "collect_phone":
                    step_context = "providing your phone number"
                
                if step_context:
                    # Add a note about where they are in the booking
                    answer += f"\n\n(We can continue with {step_context} whenever you're ready.)"
                
                suggestions.append(make_suggestion("Continue booking", "continue_booking"))
            else:
                # Not in booking, offer to book
                suggestions.append(make_suggestion("Book an Appointment", "book"))
            
            suggestions.append(make_suggestion("Ask another question", "ask_question"))
            
            logger.info(f"[SESSION {session_id[:8]}] Question answered via LLM, booking state preserved")
            return build_response(answer, suggestions)
        
    except Exception as e:
        logger.error(f"[SESSION {session_id[:8]}] LLM service error: {e}")
        # Fall back to original logic if LLM fails

    # "What to bring" questions - check as fallback if LLM didn't catch it
    # This should work even after booking is complete (flow == "idle" but booking has service)
    if _is_what_to_bring_question(user_text):
        result = handle_what_to_bring(s)
        if result:
            return result
    
    # Check if we're in the middle of a booking and user asks a question about
    # the currently selected service (e.g. "what happens during this session?")
    if s.get("flow") == "booking":
        booking = s.get("booking", {})
        current_service = booking.get("service")
        if current_service and _looks_like_question(user_text):
            # Build a context string that explicitly mentions the service label
            svc = DATA_SERVICES.get(current_service, {})
            label = svc.get("label", current_service)
            contextual_text = f"{label}: {user_text}"
            return handle_service_info(contextual_text)

    # NLU to decide what to do next (fallback to original logic)
    nlu = simple_nlu(user_text)
    intent = nlu.get("intent", "smalltalk")
    matched_service_id = nlu.get("service_id")
    matched_group_id = nlu.get("group_id")
    logger.info(f"[SESSION {session_id[:8]}] NLU result: intent={intent}, service_id={matched_service_id}, group_id={matched_group_id}")

    # If currently in booking flow and this looks like a generic booking turn, continue booking
    if s.get("flow") == "booking" and intent not in ["service_info"]:
        return handle_booking(s, user_text)

    # Informational questions about services / groups
    if intent == "service_info":
        return handle_service_info(user_text)

    if intent in ["book", "book_group"]:
        # If they mention a specific group, jump directly into that group's services
        group = matched_group_id or nlu.get("group")
        if group and group in SERVICES:
            s["flow"] = "booking"
            s["booking"]["step"] = "select_service"
            s["booking"]["group"] = group
            group_services = SERVICES[group]
            suggestions = [make_suggestion(label, sid) for sid, label in group_services.items()]
            reply = f"Got it — you're interested in {SERVICE_GROUPS[group]}.\n\nWhich service would you like to book?"
            return build_response(reply, suggestions)
        # Otherwise, start generic booking flow
        return start_booking(s)

    if intent == "services":
        suggestions = [make_suggestion(label, key) for key, label in SERVICE_GROUPS.items()]
        reply = "Here are the main types of care we offer.\n\nWhich one would you like to explore or book?"
        return build_response(reply, suggestions)

    # Smalltalk / generic fallback
    reply = (
        "I can help you book an appointment, explore services, or answer quick questions.\n\n"
        "Would you like to book an appointment or see our services?"
    )
    suggestions = [
        make_suggestion("Book an Appointment", "book"),
        make_suggestion("Explore Services", "services"),
    ]
    return build_response(reply, suggestions)


