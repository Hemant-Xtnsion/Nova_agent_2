import os, re, uuid
from datetime import datetime, timedelta
from typing import Dict, Any, Optional, List, Tuple

Suggestion = Dict[str, str]

from data import (
    AFTERCARE_KEYWORDS,
    AFTERCARE_LIBRARY,
    PROMOTIONAL_OFFERS,
    PROMOTION_KEYWORDS,
)

# Services module is imported conditionally in handle_structured_service_flow
# to handle cases where NOVA_SITE_SERVICES might not be defined

# --- Load env (.env) ---
from dotenv import load_dotenv
load_dotenv()

from fastapi import FastAPI, Form
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware

# --- OpenAI ---
from openai import OpenAI
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
USE_LLM = bool(OPENAI_API_KEY)
client = OpenAI(api_key=OPENAI_API_KEY) if USE_LLM else None
GPT_MODEL = "gpt-4o-mini"

def env_float(key: str, default: float) -> float:
    value = os.getenv(key)
    if value is None:
        return default
    try:
        return float(value)
    except ValueError:
        print(f"[config] Invalid float for {key}: {value!r}. Using default {default}.")
        return default

LLM_NLU_TEMPERATURE = env_float("LLM_NLU_TEMPERATURE", 0.0)
LLM_RESPONSE_TEMPERATURE = env_float("LLM_RESPONSE_TEMPERATURE", 0.65)

app = FastAPI(title="Xara Wellness Concierge – Nova Naturopathic Integrative Clinic")

DEFAULT_FRONTEND_ORIGINS = ",".join([
    "http://localhost:5173",
    "http://localhost:5180",
    "http://localhost:5181",
    "http://127.0.0.1:5173",
    "http://127.0.0.1:5180",
    "http://127.0.0.1:5181",
])

FRONTEND_ORIGINS = [
    origin.strip()
    for origin in os.getenv("FRONTEND_ORIGINS", DEFAULT_FRONTEND_ORIGINS).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=FRONTEND_ORIGINS or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --------------------------
# Tenancy / policy constants
# --------------------------
TENANT_ID = "nova_naturopathic"
# DATE_CEILING removed - no booking date restrictions
EMERGENCY_KEYWORDS = [
    "chest pain",
    "chest hurts",
    "heart pain",
    "heart ache",
    "heartache",
    "heart attack",
    "severe heart",
    "heart problem",
    "heart issue",
    "difficulty breathing",
    "can't breathe",
    "cannot breathe",
    "trouble breathing",
    "shortness of breath",
    "severe allergic reaction",
    "anaphylaxis",
    "allergic reaction",
    "loss of consciousness",
    "passed out",
    "fainted",
    "unconscious",
    "stroke",
    "seizure",
    "seizing",
    "uncontrolled bleeding",
    "bleeding heavily",
    "severe bleeding",
    "medical emergency",
    "emergency",
    "911",
    "call 911",
    "need ambulance",
    "ambulance",
    "urgent care",
    "er",
    "emergency room",
]

# -------------------------------------
# Clinic data (Calgary, AB)
# -------------------------------------
# branch_id is key for routing/availability
BRANCHES: Dict[str, Dict[str, Any]] = {
    "ab_calgary": {
        "name": "Nova Naturopathic Integrative Clinic",
        "state": "AB",
        "city": "Calgary",
        "address": "6707 Elbow Dr SW #208, Calgary, AB T2V 0E4",
        "timezone": "America/Edmonton",
        "how_to_reach": "Inside Britannia Crossing on Elbow Dr SW; Calgary Transit routes 3 and 20 stop at 67 Ave SW. About a 7-minute drive south of Chinook LRT.",
        "parking": "Complimentary surface parking in front of the building plus overflow street parking along 67 Ave SW.",
        "hours": {
            "mon": "12:00-20:00",
            "tue": "10:00-18:00",
            "wed": "10:00-18:00",
            "thu": "10:00-18:00",
            "fri": "10:00-18:00",
            "sat": "09:00-17:00",
            "sun": "Closed",
        },
        "holidays": ["2025-12-25", "2026-01-01"],
    },
}

# -------------------------------------
# Service groups + services (treatments)
# -------------------------------------
SERVICE_GROUPS: Dict[str, Dict[str, str]] = {
    "naturopathic": {
        "label": "Naturopathic Medicine",
        "description": "Root-cause primary care, IV nutrient therapy, regenerative injections, and functional testing reviews.",
    },
    "acupuncture_tcm": {
        "label": "Acupuncture & Traditional Chinese Medicine",
        "description": "Acupuncture, cupping, tui na, auricular protocols, herbal formulations, and TCM diet therapy.",
    },
    "osteopathic": {
        "label": "Osteopathic Manual Therapy",
        "description": "Hands-on assessments to restore motion, correct asymmetries, and relieve structural tension.",
    },
    "massage": {
        "label": "Massage Therapy",
        "description": "Therapeutic massage, reflexology, reiki, and prenatal support with RMTs.",
    },
}

SERVICES: Dict[str, Dict[str, Any]] = {
    # --- Naturopathic Medicine ---
    "naturopathic_initial": {"label": "Naturopathic Initial Visit (75 min)", "group": "naturopathic"},
    "naturopathic_follow_up": {"label": "Naturopathic Follow-Up (45 min)", "group": "naturopathic"},
    "naturopathic_iv_drip": {"label": "IV Nutrient Therapy", "group": "naturopathic"},
    "naturopathic_regenerative_injection": {"label": "Regenerative Injection Therapy", "group": "naturopathic"},
    "naturopathic_functional_review": {"label": "Functional Lab Testing Review", "group": "naturopathic"},
    "naturopathic_virtual": {"label": "Virtual Naturopathic Check-In", "group": "naturopathic"},
    "naturopathic_food_sensitivity": {"label": "Food Sensitivity Test Review", "group": "naturopathic"},
    "naturopathic_dutch_test": {"label": "DUTCH Hormone Test Review", "group": "naturopathic"},
    "naturopathic_micronutrient": {"label": "Cellular Micronutrient Test Review", "group": "naturopathic"},
    "naturopathic_sibo": {"label": "SIBO Breath Test Review", "group": "naturopathic"},
    "naturopathic_gi360": {"label": "GI-360 Gut Test Review", "group": "naturopathic"},
    "naturopathic_pathogen_panel": {"label": "Pathogen Associated Immunity Reactivity Review", "group": "naturopathic"},
    "naturopathic_cardiometabolic": {"label": "Cardiometabolic Profile Review", "group": "naturopathic"},
    "naturopathic_autoimmune": {"label": "Multiple Autoimmunity Test Review", "group": "naturopathic"},
    "naturopathic_gluten": {"label": "Comprehensive Gluten Test Review", "group": "naturopathic"},
    "naturopathic_mold": {"label": "Mold Toxin Test Review", "group": "naturopathic"},
    "naturopathic_env_toxins": {"label": "Environmental Toxin Test Review", "group": "naturopathic"},

    # --- Acupuncture / TCM ---
    "acupuncture_initial": {"label": "Acupuncture + TCM Intake (60 min)", "group": "acupuncture_tcm"},
    "acupuncture_follow_up": {"label": "Acupuncture Follow-Up (45 min)", "group": "acupuncture_tcm"},
    "acupuncture_auricular": {"label": "Auricular Acupuncture Reset", "group": "acupuncture_tcm"},
    "acupuncture_cupping": {"label": "Cupping Therapy Add-On", "group": "acupuncture_tcm"},
    "acupuncture_tuina": {"label": "Tui Na Therapeutic Massage", "group": "acupuncture_tcm"},
    "acupuncture_herbal": {"label": "TCM Herbal Consultation", "group": "acupuncture_tcm"},
    "acupuncture_dietary": {"label": "TCM Diet & Lifestyle Coaching", "group": "acupuncture_tcm"},

    # --- Osteopathic Manual Therapy ---
    "osteopathic_initial": {"label": "Osteopathic Manual Therapy Initial", "group": "osteopathic"},
    "osteopathic_follow_up": {"label": "Osteopathic Manual Therapy Follow-Up", "group": "osteopathic"},
    "osteopathic_motion_reset": {"label": "Motion & Alignment Reset Session", "group": "osteopathic"},

    # --- Massage Therapy ---
    "massage_therapeutic_60": {"label": "Therapeutic Massage (60 min)", "group": "massage"},
    "massage_therapeutic_90": {"label": "Therapeutic Massage (90 min)", "group": "massage"},
    "massage_reflexology": {"label": "Reflexology Session", "group": "massage"},
    "massage_reiki": {"label": "Reiki-Infused Massage", "group": "massage"},
    "massage_prenatal": {"label": "Prenatal / Perinatal Massage", "group": "massage"},
}

CATEGORY_KEYWORDS: Dict[str, List[str]] = {
    "naturopathic": ["naturopathic", "naturopath", "functional medicine", "iv therapy", "regenerative"],
    "acupuncture_tcm": ["acupuncture", "traditional chinese medicine", "tcm", "cupping"],
    "osteopathic": ["osteopathic", "osteopath", "domp"],
    "massage": ["massage", "rmt", "bodywork", "prenatal"],
}

SERVICE_LIST_CHUNK = 6
DOCTOR_LIST_CHUNK = 3

def services_in_category(category: str) -> List[str]:
    return [key for key, svc in SERVICES.items() if svc["group"] == category]

def service_category_from_text(text: str) -> Optional[str]:
    t = text.lower().strip()
    # First check exact match with category label
    for category_key, meta in SERVICE_GROUPS.items():
        label_lower = meta["label"].lower().strip()
        if t == label_lower:
            return category_key
    # Then check if category key itself matches exactly
    for category_key in SERVICE_GROUPS.keys():
        if t == category_key.lower() or t == category_key.replace("_", " ").lower():
            return category_key
    # Check if text contains the full label (but be careful with partial matches)
    for category_key, meta in SERVICE_GROUPS.items():
        label_lower = meta["label"].lower()
        # Only match if the label is contained in text AND text is not much longer (to avoid false matches)
        if label_lower in t and len(t) <= len(label_lower) + 5:
            return category_key
    # Then check category keywords (these are more specific)
    for category, keywords in CATEGORY_KEYWORDS.items():
        for kw in keywords:
            # Use word boundaries to avoid partial matches
            import re
            if re.search(r'\b' + re.escape(kw) + r'\b', t):
                return category
    return None

def category_list_lines() -> List[str]:
    return [f"{i}. {meta['label']}" for i, meta in enumerate(SERVICE_GROUPS.values(), 1)]

def category_listing_text() -> str:
    return "\n".join(category_list_lines())

def service_display_label(service_id: str) -> str:
    label = SERVICES.get(service_id, {}).get("label", "")
    if label:
        # Check if there are other services with the same base name (to avoid duplicates)
        # If multiple services share the same base name, keep the duration to differentiate
        base_name = re.sub(r"\s*\([^)]*\)\s*$", "", label).strip()
        group = SERVICES.get(service_id, {}).get("group", "")
        if group:
            # Check if there are other services in the same group with the same base name
            same_base_services = [
                svc_id for svc_id, svc_data in SERVICES.items()
                if svc_data.get("group") == group and svc_id != service_id
            ]
            for other_id in same_base_services:
                other_label = SERVICES.get(other_id, {}).get("label", "")
                if other_label:
                    other_base = re.sub(r"\s*\([^)]*\)\s*$", "", other_label).strip()
                    if other_base == base_name:
                        # Found a duplicate base name - keep the duration to differentiate
                        return label.strip()
        # No duplicates found - remove duration for cleaner display
        return base_name
    # Fallback: convert service_id to readable format (remove underscores, capitalize words)
    readable = service_id.replace("_", " ").title()
    return readable

def _normalize_match_text(text: str) -> str:
    if not text:
        return ""
    cleaned = re.sub(r"[^a-z0-9\s]+", " ", text.lower())
    return re.sub(r"\s+", " ", cleaned).strip()

def service_matches_text(service_id: str, text: str) -> bool:
    normalized_user = _normalize_match_text(text)
    if not normalized_user:
        return False
    raw_label = _normalize_match_text(SERVICES.get(service_id, {}).get("label", ""))
    display_label = _normalize_match_text(service_display_label(service_id))
    service_key = _normalize_match_text(service_id.replace("_", " "))
    for candidate in filter(None, [service_key, raw_label, display_label]):
        if candidate in normalized_user:
            return True
    tokens = display_label.split()
    if not tokens:
        tokens = raw_label.split()
    if tokens:
        hits = sum(1 for token in tokens if token and token in normalized_user)
        required = max(1, len(tokens) - 1)
        if hits >= required:
            return True
    return False

def format_service_lines(service_ids: List[str], start_number: int = 1) -> List[str]:
    return [f"{start_number + idx}. {service_display_label(svc_id)}" for idx, svc_id in enumerate(service_ids)]

def format_doctor_lines(doctor_ids: List[str], start_number: int = 1) -> List[str]:
    lines = []
    for idx, doc_id in enumerate(doctor_ids, 1):
        doc = DOCTORS[doc_id]
        lines.append(f"{start_number + idx - 1}. {doc['name']} — {doc['specialty']}")
    return lines

def make_suggestion(label: str, value: Optional[str] = None) -> Suggestion:
    text = label.strip()
    payload = (value or label or "").strip() or text
    return {"label": text, "value": payload}

STATIC_INFO_RULES: Dict[str, Dict[str, Any]] = {
    "parking": {
        "keywords": {"parking"},
        "reply": (
            "Parking is complimentary right outside Britannia Crossing on 67 Ave SW, plus there are visitor spots along "
            "the east side of the building. Let me know if you need a landmark or help finding the entrance."
        ),
    },
    "services": {
        "keywords": {"services", "service", "offerings"},
        "reply": (
            "We offer acupuncture, IV nutrient therapy, functional "
            "medicine consults, hormone optimization, and family wellness visits. What are you interested in?"
        ),
    },
    "directions": {
        "keywords": {"directions", "direction"},
        "reply": (
            "We're at 6707 Elbow Dr SW #208 in Britannia Crossing. Main doors are beside Village Ice Cream—take the "
            "elevator to level 2 and you'll see us right away. I can text or email a map if that helps."
        ),
    },
}


def static_info_reply(text: str) -> Optional[str]:
    normalized = _normalize_match_text(text)
    if not normalized:
        return None
    tokens = set(normalized.split())
    for rule in STATIC_INFO_RULES.values():
        if tokens & rule["keywords"]:
            return rule["reply"]
    return None

def service_suggestions(service_ids: List[str]) -> List[Suggestion]:
    # Use service_id as value so clicking a button sends the specific service ID, not just the label
    return [make_suggestion(service_display_label(svc_id), svc_id) for svc_id in service_ids if svc_id in SERVICES]

def doctor_suggestions(doctor_ids: List[str], include_no_pref: bool = True) -> List[Suggestion]:
    options = [make_suggestion(DOCTORS[doc_id]["name"]) for doc_id in doctor_ids if doc_id in DOCTORS]
    if include_no_pref and options:
        options.append(make_suggestion("No preference"))
    return options

def format_time_12h(time_str: str) -> str:
    """Convert 24-hour format (HH:MM) to 12-hour AM/PM format"""
    try:
        time_obj = datetime.strptime(time_str, "%H:%M").time()
        hour = time_obj.hour
        minute = time_obj.minute
        
        if hour == 0:
            return f"12:{minute:02d} AM"
        elif hour < 12:
            return f"{hour}:{minute:02d} AM"
        elif hour == 12:
            return f"12:{minute:02d} PM"
        else:
            return f"{hour - 12}:{minute:02d} PM"
    except:
        # If parsing fails, return original
        return time_str

def slot_suggestions(times: List[str]) -> List[Suggestion]:
    # Use 24-hour format as value, 12-hour format as label for display
    return [make_suggestion(format_time_12h(slot), slot) for slot in times]

def category_suggestions() -> List[Suggestion]:
    # Use category key as value for better matching, label for display
    return [make_suggestion(meta["label"], category_key) for category_key, meta in SERVICE_GROUPS.items()]

def site_service_group_suggestions() -> List[Suggestion]:
    """
    Suggestions for top-level service groups based on NOVA_SITE_SERVICES via services.py.
    These can be used to render buttons like:
    - Naturopathic Services
    - Acupuncture & Traditional Chinese Medicine
    - Osteopathic Manual Therapy
    - Massage Therapy
    """
    try:
        from services import get_service_groups
        groups = get_service_groups()
        return [make_suggestion(g["label"], g["id"]) for g in groups]
    except (ImportError, AttributeError):
        # Fallback to using SERVICE_GROUPS from data
        return [make_suggestion(meta["label"], category_key) for category_key, meta in SERVICE_GROUPS.items()]

def site_services_for_group_suggestions(group_id: str) -> List[Suggestion]:
    """
    Suggestions for individual services within a given group, again using the
    NOVA_SITE_SERVICES mapping exposed through services.py.
    Each suggestion's value is the marketing-facing service id (e.g. "nat_iv_therapy").
    """
    try:
        from services import get_services_for_group
        services = get_services_for_group(group_id)
        return [make_suggestion(s["label"], s["id"]) for s in services]
    except (ImportError, AttributeError):
        # Fallback to using SERVICES from data
        service_ids = services_in_category(group_id)
        return [make_suggestion(service_display_label(svc_id), svc_id) for svc_id in service_ids]

def handle_explore_services_flow(session: Dict[str, Any], text: str, nlu_result: Optional[Dict[str, Any]] = None) -> Optional[JSONResponse]:
    """
    Handle the structured "Explore Services" flow:
    - Step 1: Show service groups
    - Step 2: Show services for selected group
    - Step 3: Show service details with action buttons
    - Step 3A: Book this service
    - Step 3B: See practitioners
    - Step 3C: Explore another service
    - Step 3D: Ask a question about this service
    
    CRITICAL: Each input is analyzed independently. If the input contains health concerns,
    pain issues, or other intents, those should be handled appropriately rather than
    forcing the explore flow.
    """
    user = text.strip().lower()
    original_text = text.strip()
    explore = session.setdefault("explore", {})
    
    # CRITICAL: Emergency detection takes ABSOLUTE precedence - check FIRST
    # This ensures emergencies are caught even during service exploration
    if emergency_detect(original_text):
        # Exit explore flow immediately for emergency
        if explore.get("flow") == "explore_services":
            explore["flow"] = ""
            explore["stage"] = ""
        
        facts = ("If you're experiencing chest pain, trouble breathing, signs of stroke, a severe allergic reaction, "
                 "or any other medical emergency, please call 911 or go to the nearest ER/urgent care right away. "
                 "I can log a callback ticket once you're in a safe place.")
        return JSONResponse({"reply": llm_answer(original_text, session, facts=facts)})
    
    # CRITICAL: Detect health concerns SECOND - if user mentions pain/health issues, offer consultation options
    # This should happen even if user is in explore flow
    if detect_health_concern_or_diagnosis_request(original_text):
        # User mentioned pain/health concerns - exit explore flow and offer consultation options
        if explore.get("flow") == "explore_services":
            explore["flow"] = ""
            explore["stage"] = ""
        
        reply = ("I understand you're looking for help with your health concerns. "
                 "Our naturopathic doctors can help assess your situation and create a personalized treatment plan. "
                 "Here are some options to get started:")
        
        suggestions = [
            make_suggestion(
                "Free Meet & Greet - In Person (15 min)",
                "book_naturopathic_meet_greet_in_person"
            ),
            make_suggestion(
                "Meet and Greet - PHONE (15 min)",
                "book_naturopathic_meet_greet_phone"
            ),
            make_suggestion(
                "Initial Naturopathic Consult (75 min)",
                "book_naturopathic_initial"
            ),
        ]
        
        return build_response(reply, suggestions)
    
    # CRITICAL: Detect if user is unsure or doesn't know what service they need
    # This should also offer consultation options, especially if combined with health concerns
    user_lower = original_text.lower().strip()
    is_unsure = any(phrase in user_lower for phrase in [
        "don't know", "do not know", "dont know", "not sure", "unsure", "uncertain",
        "don't know what", "do not know what", "dont know what", "not sure what",
        "what should i", "what can i", "what would you recommend", "what do you recommend",
        "help me decide", "what options", "what are my options", "what are the options",
        "i'm not sure", "im not sure", "i am not sure", "not sure yet", "not certain yet",
        "don't know what service", "not sure what service", "what service should i"
    ])
    
    # If user is unsure AND mentions health concerns/pain, offer consultation options
    if is_unsure and detect_health_concern_or_diagnosis_request(original_text):
        # Exit explore flow and offer consultation options
        if explore.get("flow") == "explore_services":
            explore["flow"] = ""
            explore["stage"] = ""
        
        reply = ("I understand you're looking for help with your health concerns. "
                 "Our naturopathic doctors can help assess your situation and create a personalized treatment plan. "
                 "Here are some options to get started:")
        
        suggestions = [
            make_suggestion(
                "Free Meet & Greet - In Person (15 min)",
                "book_naturopathic_meet_greet_in_person"
            ),
            make_suggestion(
                "Meet and Greet - PHONE (15 min)",
                "book_naturopathic_meet_greet_phone"
            ),
            make_suggestion(
                "Initial Naturopathic Consult (75 min)",
                "book_naturopathic_initial"
            ),
        ]
        
        return build_response(reply, suggestions)
    
    # If user is just unsure (without health concerns), still offer consultation options
    if is_unsure:
        # Exit explore flow and offer consultation options
        if explore.get("flow") == "explore_services":
            explore["flow"] = ""
            explore["stage"] = ""
        
        reply = ("No problem at all! I'm here to help you find the right option. "
                 "Our naturopathic doctors can help assess your situation and create a personalized treatment plan. "
                 "Here are some options to get started:")
        
        suggestions = [
            make_suggestion(
                "Free Meet & Greet - In Person (15 min)",
                "book_naturopathic_meet_greet_in_person"
            ),
            make_suggestion(
                "Meet and Greet - PHONE (15 min)",
                "book_naturopathic_meet_greet_phone"
            ),
            make_suggestion(
                "Initial Naturopathic Consult (75 min)",
                "book_naturopathic_initial"
            ),
        ]
        
        return build_response(reply, suggestions)
    
    # Analyze intent from NLU if provided
    intent = nlu_result.get("intent", "smalltalk") if nlu_result else "smalltalk"
    
    # CRITICAL: If input is clearly NOT about exploring services, exit explore flow
    # Check for clear non-explore intents
    if intent in ["emergency", "book", "cancel", "reschedule", "my_bookings", "waitlist"]:
        # Clear non-explore intent - exit explore flow and let other handlers process
        if explore.get("flow") == "explore_services":
            explore["flow"] = ""
            explore["stage"] = ""
        return None
    
    # Trigger: User chooses "Explore Services" or "services"
    # CRITICAL: Check both original text and lowercased user to catch exact "services" button click
    intent = nlu_result.get("intent", "") if nlu_result else ""
    
    if (user in ["explore services", "services", "explore"] or 
        text.strip() == "services" or 
        text.strip().lower() == "services" or
        intent == "service_info"):
        explore["flow"] = "explore_services"
        explore["stage"] = "select_group"
        explore["group_id"] = ""
        explore["service_id"] = ""
        explore["booking_codes"] = []
        
        # Explicitly create suggestions from SERVICE_GROUPS in the correct order
        # This ensures consistency across all flows
        suggestions = [
            make_suggestion(SERVICE_GROUPS["naturopathic"]["label"], "naturopathic"),
            make_suggestion(SERVICE_GROUPS["acupuncture_tcm"]["label"], "acupuncture_tcm"),
            make_suggestion(SERVICE_GROUPS["osteopathic"]["label"], "osteopathic"),
            make_suggestion(SERVICE_GROUPS["massage"]["label"], "massage"),
        ]
        reply = "Sure — here are the main types of care we offer at Nova Clinic.\n\nWhich one would you like to explore?"
        return build_response(reply, suggestions)
    
    # If we're in explore flow, handle the stages
    if explore.get("flow") == "explore_services":
        stage = explore.get("stage", "")
        
        # CRITICAL: Detect if this is a question BEFORE processing stages
        # Questions should be answered contextually, not treated as service selections
        user_lower = original_text.lower().strip()
        is_question = any(phrase in user_lower for phrase in [
            "what", "how", "when", "where", "why", "tell me", "explain", "describe",
            "what happens", "what happens during", "what happens in", "what does",
            "how does", "how is", "how do", "what is", "what are", "what to expect",
            "what should i expect", "what can i expect", "what do you do",
            "what does it involve", "what does it do", "how does it work", "how is it done",
            "difference", "different", "compare", "during", "about", "tell me about",
            "can you", "could you", "would you", "should i", "do i", "will i", "is it", "does it",
            "i want to know", "i'd like to know", "i'm curious", "help me understand",
            "clarify", "more", "info", "information", "details", "detail"
        ])
        
        # If it's a question, answer it contextually based on current explore state
        if is_question:
            # Check if there's a selected service or group to provide context
            selected_service_id = explore.get("service_id", "")
            selected_group_id = explore.get("group_id", "")
            
            # Build service context for the answer
            service_context = ""
            service_label = ""
            
            if selected_service_id and selected_service_id in SERVICES:
                service_data = SERVICES.get(selected_service_id, {})
                service_label = service_display_label(selected_service_id)
                service_group = service_data.get("group", "")
                group_label = SERVICE_GROUPS.get(service_group, {}).get("label", "") if service_group else ""
                
                service_context = f"About {service_label}:"
                if group_label:
                    service_context += f"\nThis is part of our {group_label} services."
                
                # Add service-specific information
                if service_group == "massage":
                    if "60" in selected_service_id:
                        service_context += "\nA 60-minute therapeutic massage session focused on relieving muscle tension, reducing pain, and promoting relaxation. During the session, your therapist will work on specific areas of tension using various techniques tailored to your needs."
                    elif "90" in selected_service_id:
                        service_context += "\nA 90-minute extended therapeutic massage session for deeper work on chronic tension and comprehensive relaxation. The longer duration allows for more thorough treatment of multiple areas and deeper tissue work."
                    else:
                        service_context += "\nA therapeutic massage session designed to relieve muscle tension, reduce pain, and promote overall relaxation and wellness."
                elif service_group == "acupuncture_tcm":
                    service_context += "\nTraditional Chinese Medicine treatment using acupuncture and related techniques to restore balance and promote healing."
                elif service_group == "naturopathic":
                    service_context += "\nA comprehensive naturopathic consultation focused on identifying root causes and creating personalized treatment plans."
                elif service_group == "osteopathic":
                    service_context += "\nHands-on manual therapy focused on improving mobility, correcting structural imbalances, and relieving pain."
                else:
                    if service_data.get("description"):
                        service_context += f"\n{service_data.get('description')}"
                
                # Store service in pending for context
                session.setdefault("pending", {})
                session["pending"]["service"] = selected_service_id
                session["pending"]["current_service_context"] = {
                    "service_id": selected_service_id,
                    "label": service_label,
                    "group": service_group,
                    "group_label": group_label
                }
                
                hint = f"Answer their question about {service_label}. Reference the service details provided and explain what happens during the session. Make sure to mention the service name in your response."
                reply = llm_answer(original_text, session, facts=service_context, hint=hint)
                
                # Add suggestions to continue exploring or booking
                suggestions = [
                    make_suggestion("Book this service", f"book_{selected_service_id}"),
                    make_suggestion("Explore another service", "explore_another"),
                ]
                return build_response(reply, suggestions)
            
            elif selected_group_id and selected_group_id in SERVICE_GROUPS:
                # User is asking about a service group - provide general information
                group_label = SERVICE_GROUPS.get(selected_group_id, {}).get("label", selected_group_id)
                group_context = f"About {group_label} services:\n"
                
                if selected_group_id == "massage":
                    group_context += "Our massage therapy services include therapeutic massage, reflexology, Reiki, and prenatal massage. These sessions are designed to relieve muscle tension, reduce pain, and promote relaxation and wellness."
                elif selected_group_id == "acupuncture_tcm":
                    group_context += "Our acupuncture and Traditional Chinese Medicine services include acupuncture, cupping, Tui Na massage, auricular acupuncture, herbal consultations, and dietary/lifestyle coaching."
                elif selected_group_id == "naturopathic":
                    group_context += "Our naturopathic medicine services include comprehensive consultations focused on identifying root causes and creating personalized treatment plans."
                elif selected_group_id == "osteopathic":
                    group_context += "Our osteopathic manual therapy services focus on improving mobility, correcting structural imbalances, and relieving pain through hands-on techniques."
                
                hint = f"Answer their question about {group_label} services. Provide helpful information about what these services involve."
                reply = llm_answer(original_text, session, facts=group_context, hint=hint)
                
                # Add suggestions to explore specific services
                suggestions = site_services_for_group_suggestions(selected_group_id)
                return build_response(reply, suggestions)
            
            else:
                # General question without specific service/group context - answer generally
                # Check if question mentions a specific service or group
                mentioned_service = None
                mentioned_group = None
                
                # Check for service mentions
                for svc_id in SERVICES:
                    svc_label = service_display_label(svc_id).lower()
                    if svc_label in user_lower or svc_id.lower() in user_lower:
                        mentioned_service = svc_id
                        break
                
                # Check for group mentions
                if not mentioned_service:
                    for gid, meta in SERVICE_GROUPS.items():
                        if gid.lower() in user_lower or meta["label"].lower() in user_lower:
                            mentioned_group = gid
                            break
                
                if mentioned_service:
                    # Answer about the mentioned service
                    service_data = SERVICES.get(mentioned_service, {})
                    service_label = service_display_label(mentioned_service)
                    service_group = service_data.get("group", "")
                    group_label = SERVICE_GROUPS.get(service_group, {}).get("label", "") if service_group else ""
                    
                    service_context = f"About {service_label}:"
                    if group_label:
                        service_context += f"\nThis is part of our {group_label} services."
                    
                    # Add service-specific information
                    if service_group == "massage":
                        if "60" in mentioned_service:
                            service_context += "\nA 60-minute therapeutic massage session focused on relieving muscle tension, reducing pain, and promoting relaxation. During the session, your therapist will work on specific areas of tension using various techniques tailored to your needs."
                        elif "90" in mentioned_service:
                            service_context += "\nA 90-minute extended therapeutic massage session for deeper work on chronic tension and comprehensive relaxation."
                        else:
                            service_context += "\nA therapeutic massage session designed to relieve muscle tension, reduce pain, and promote overall relaxation and wellness."
                    elif service_group == "acupuncture_tcm":
                        service_context += "\nTraditional Chinese Medicine treatment using acupuncture and related techniques to restore balance and promote healing."
                    elif service_group == "naturopathic":
                        service_context += "\nA comprehensive naturopathic consultation focused on identifying root causes and creating personalized treatment plans."
                    elif service_group == "osteopathic":
                        service_context += "\nHands-on manual therapy focused on improving mobility, correcting structural imbalances, and relieving pain."
                    else:
                        if service_data.get("description"):
                            service_context += f"\n{service_data.get('description')}"
                    
                    hint = f"Answer their question about {service_label}. Reference the service details provided and explain what happens during the session."
                    reply = llm_answer(original_text, session, facts=service_context, hint=hint)
                    
                    suggestions = [
                        make_suggestion("Book this service", f"book_{mentioned_service}"),
                        make_suggestion("Explore Services", "services"),
                    ]
                    return build_response(reply, suggestions)
                
                elif mentioned_group:
                    # Answer about the mentioned group
                    group_label = SERVICE_GROUPS.get(mentioned_group, {}).get("label", mentioned_group)
                    group_context = f"About {group_label} services:\n"
                    
                    if mentioned_group == "massage":
                        group_context += "Our massage therapy services include therapeutic massage, reflexology, Reiki, and prenatal massage. These sessions are designed to relieve muscle tension, reduce pain, and promote relaxation and wellness."
                    elif mentioned_group == "acupuncture_tcm":
                        group_context += "Our acupuncture and Traditional Chinese Medicine services include acupuncture, cupping, Tui Na massage, auricular acupuncture, herbal consultations, and dietary/lifestyle coaching."
                    elif mentioned_group == "naturopathic":
                        group_context += "Our naturopathic medicine services include comprehensive consultations focused on identifying root causes and creating personalized treatment plans."
                    elif mentioned_group == "osteopathic":
                        group_context += "Our osteopathic manual therapy services focus on improving mobility, correcting structural imbalances, and relieving pain through hands-on techniques."
                    
                    hint = f"Answer their question about {group_label} services. Provide helpful information about what these services involve."
                    reply = llm_answer(original_text, session, facts=group_context, hint=hint)
                    
                    suggestions = site_services_for_group_suggestions(mentioned_group)
                    return build_response(reply, suggestions)
                
                else:
                    # General question - answer helpfully
                    hint = "Answer their question helpfully. If they're asking about services, provide information about what we offer."
                    reply = llm_answer(original_text, session, hint=hint)
                    suggestions = [
                        make_suggestion("Explore Services", "services"),
                        make_suggestion("Book an Appointment", "book"),
                    ]
                    return build_response(reply, suggestions)
        
        # STEP 1: User selects a service group
        if stage == "select_group":
            # Check if text matches a service group
            group_id = None
            for gid, meta in SERVICE_GROUPS.items():
                if gid.lower() == user or meta["label"].lower() == text.strip():
                    group_id = gid
                    break
            
            # Also try to get from services module
            if not group_id:
                try:
                    from services import get_service_groups
                    groups = get_service_groups()
                    for g in groups:
                        if g["id"].lower() == user or g["label"].lower() == text.strip():
                            group_id = g["id"]
                            break
                except (ImportError, AttributeError):
                    pass
            
            if group_id:
                explore["group_id"] = group_id
                explore["stage"] = "select_service"
                
                # Get services for this group
                suggestions = site_services_for_group_suggestions(group_id)
                group_label = SERVICE_GROUPS.get(group_id, {}).get("label", group_id)
                
                reply = f"Great — here are some options under {group_label}.\n\nWhich one would you like to explore?"
                return build_response(reply, suggestions)
            else:
                # Group not found - check if user mentioned health concerns/pain
                # If so, offer consultation options instead of showing groups again
                if detect_health_concern_or_diagnosis_request(original_text):
                    # Exit explore flow and offer consultation options
                    explore["flow"] = ""
                    explore["stage"] = ""
                    
                    reply = ("I understand you're looking for help with your health concerns. "
                             "Our naturopathic doctors can help assess your situation and create a personalized treatment plan. "
                             "Here are some options to get started:")
                    
                    suggestions = [
                        make_suggestion(
                            "Free Meet & Greet - In Person (15 min)",
                            "book_naturopathic_meet_greet_in_person"
                        ),
                        make_suggestion(
                            "Meet and Greet - PHONE (15 min)",
                            "book_naturopathic_meet_greet_phone"
                        ),
                        make_suggestion(
                            "Initial Naturopathic Consult (75 min)",
                            "book_naturopathic_initial"
                        ),
                    ]
                    
                    return build_response(reply, suggestions)
                
                # No health concerns detected - show groups again
                suggestions = site_service_group_suggestions()
                reply = "I didn't recognize that option. Here are the main types of care we offer:\n\nWhich one would you like to explore?"
                return build_response(reply, suggestions)
        
        # STEP 2: User selects a specific service
        elif stage == "select_service":
            group_id = explore.get("group_id", "")
            if not group_id:
                # Reset to group selection
                explore["stage"] = "select_group"
                suggestions = site_service_group_suggestions()
                reply = "Let's start over. Which type of care would you like to explore?"
                return build_response(reply, suggestions)
            
            # Try to find the service using services module
            service_id = None
            service_info = None
            
            try:
                from services import get_services_for_group, describe_service_for_ui
                services = get_services_for_group(group_id)
                for svc in services:
                    if svc["id"].lower() == user or svc["label"].lower() == text.strip():
                        service_id = svc["id"]
                        service_info = describe_service_for_ui(group_id, service_id)
                        break
            except (ImportError, AttributeError):
                # Fallback: use SERVICES from data.py
                service_ids = services_in_category(group_id)
                for svc_id in service_ids:
                    if svc_id.lower() == user or service_display_label(svc_id).lower() == text.strip():
                        service_id = svc_id
                        service_data = SERVICES.get(svc_id, {})
                        service_info = {
                            "id": svc_id,
                            "label": service_display_label(svc_id),
                            "short_description": service_data.get("description", ""),
                            "primary_booking_codes": [svc_id],
                        }
                        break
            
            if service_id and service_info:
                explore["service_id"] = service_id
                explore["stage"] = "service_info"
                explore["booking_codes"] = service_info.get("primary_booking_codes", [])
                
                # Build service description
                label = service_info.get("label", service_id)
                description = service_info.get("short_description", "")
                
                reply_parts = [label]
                if description:
                    reply_parts.append(description)
                reply_parts.append("\nWhat would you like to do next?")
                reply = "\n".join(reply_parts)
                
                suggestions = [
                    make_suggestion("Book this service", "book_selected_service"),
                    make_suggestion("See practitioners", "show_selected_service_practitioners"),
                    make_suggestion("Explore another service", "explore_another"),
                    make_suggestion("Ask a question about this", "ask_service_question"),
                ]
                return build_response(reply, suggestions)
            else:
                # Service not found, show services again
                suggestions = site_services_for_group_suggestions(group_id)
                group_label = SERVICE_GROUPS.get(group_id, {}).get("label", group_id)
                reply = f"I didn't recognize that option. Here are the options under {group_label}:\n\nWhich one would you like to explore?"
                return build_response(reply, suggestions)
        
        # STEP 3: Handle service actions
        elif stage == "service_info":
            group_id = explore.get("group_id", "")
            service_id = explore.get("service_id", "")
            booking_codes = explore.get("booking_codes", [])
            
            if user in ["book this service", "book_selected_service", "book"]:
                # STEP 3A: Book this service
                if booking_codes:
                    # Use first booking code as primary
                    primary_code = booking_codes[0]
                    session["pending"]["service"] = primary_code
                    
                    # Get eligible doctors
                    bid = "ab_calgary"  # Default branch
                    eligible = doctors_for_service(primary_code, bid)
                    
                    if eligible:
                        session["pending"]["eligible_doctors"] = eligible
                        session["pending"]["branch_id"] = bid
                        session["stage"] = "booking_doctor"
                        explore["flow"] = "booking_flow"
                        
                        if len(eligible) > 1:
                            facts, chunk = general_doctor_listing(session, eligible, hint="Help them choose a clinician or suggest 'no preference' for first available.")
                            reply = llm_answer(user, session, facts=facts, hint="Ask which doctor they prefer, or if they have no preference, we can book with the first available provider.")
                        else:
                            doc = eligible[0]
                            facts = f"For {service_display_label(primary_code)}, {DOCTORS[doc]['name']} is available. Would you like to proceed with {DOCTORS[doc]['name']} or check other options?"
                            reply = llm_answer(user, session, facts=facts, hint="Confirm they're okay with this doctor or offer alternatives.")
                        
                        suggestions = doctor_suggestions(eligible) if len(eligible) > 1 else None
                        return build_response(reply, suggestions)
                    else:
                        return JSONResponse({"reply": llm_answer(user, session, facts="No eligible doctors available for this service.", hint="Offer waitlist or suggest another service.")})
                else:
                    return JSONResponse({"reply": llm_answer(user, session, hint="I couldn't find booking information for this service. Let me help you explore other options.")})
            
            elif user in ["see practitioners", "show_selected_service_practitioners", "practitioners", "doctors"]:
                # STEP 3B: See practitioners
                if booking_codes:
                    primary_code = booking_codes[0]
                    bid = "ab_calgary"
                    eligible = doctors_for_service(primary_code, bid)
                    
                    if eligible:
                        doc_list = []
                        for doc_id in eligible:
                            doc = DOCTORS.get(doc_id, {})
                            doc_list.append(f"• {doc.get('name', doc_id)} ({doc.get('specialty', '')})")
                        
                        reply = f"Here are the practitioners who offer {service_display_label(primary_code)}:\n\n" + "\n".join(doc_list) + "\n\nWould you like to book with one of them?"
                        
                        suggestions = [
                            make_suggestion("No preference — first available", "doc_pref_any"),
                        ]
                        for doc_id in eligible:
                            doc = DOCTORS.get(doc_id, {})
                            suggestions.append(make_suggestion(doc.get("name", doc_id), doc_id))
                        
                        explore["flow"] = "booking_flow"
                        session["pending"]["service"] = primary_code
                        session["pending"]["branch_id"] = bid
                        session["pending"]["eligible_doctors"] = eligible
                        session["stage"] = "booking_doctor"
                        
                        return build_response(reply, suggestions)
                    else:
                        return JSONResponse({"reply": llm_answer(user, session, facts="No practitioners available for this service.", hint="Offer waitlist or suggest another service.")})
                else:
                    return JSONResponse({"reply": llm_answer(user, session, hint="I couldn't find practitioner information for this service.")})
            
            elif user in ["explore another service", "explore_another", "another service"]:
                # STEP 3C: Explore another service
                explore["stage"] = "select_service"
                suggestions = site_services_for_group_suggestions(group_id)
                group_label = SERVICE_GROUPS.get(group_id, {}).get("label", group_id)
                reply = f"No problem — which one would you like to explore?"
                return build_response(reply, suggestions)
            
            elif user in ["ask a question about this", "ask_service_question", "ask question", "question"]:
                # STEP 3D: Ask a question about this service
                explore["flow"] = "question"
                primary_code = booking_codes[0] if booking_codes else service_id
                
                # CRITICAL: Store the service in pending for context retention
                session.setdefault("pending", {})
                if primary_code and primary_code in SERVICES:
                    session["pending"]["service"] = primary_code
                    service_data = SERVICES.get(primary_code, {})
                    service_group = service_data.get("group", "")
                    group_label = SERVICE_GROUPS.get(service_group, {}).get("label", "") if service_group else ""
                    session["pending"]["current_service_context"] = {
                        "service_id": primary_code,
                        "label": service_display_label(primary_code),
                        "group": service_group,
                        "group_label": group_label
                    }
                elif service_id:
                    # Fallback to service_id if primary_code not found
                    session["pending"]["service"] = service_id
                    session["pending"]["current_service_context"] = {
                        "service_id": service_id,
                        "label": service_display_label(service_id) if service_id in SERVICES else service_id,
                        "group": "",
                        "group_label": ""
                    }
                
                # Set stage to indicate we're waiting for a question
                session["stage"] = "service_question"
                
                service_label = service_display_label(primary_code) if primary_code in SERVICES else service_id
                reply = f"Sure — what would you like to know about {service_label}?"
                return build_response(reply)
            
            else:
                # Unknown action, show options again
                label = service_display_label(booking_codes[0]) if booking_codes and booking_codes[0] in SERVICES else service_id
                reply = f"What would you like to do with {label}?"
                suggestions = [
                    make_suggestion("Book this service", "book_selected_service"),
                    make_suggestion("See practitioners", "show_selected_service_practitioners"),
                    make_suggestion("Explore another service", "explore_another"),
                    make_suggestion("Ask a question about this", "ask_service_question"),
                ]
                return build_response(reply, suggestions)
    
    return None

def format_date_readable(date_str: str) -> str:
    """Format YYYY-MM-DD to readable format like 'Friday, Nov 21'"""
    try:
        date_obj = datetime.strptime(date_str, "%Y-%m-%d").date()
        return date_obj.strftime("%A, %b %d")
    except:
        return date_str

def get_available_dates_for_service(branch_id: str, booking_codes: List[str], doctor_preference: str, days_ahead: int = 14) -> List[Dict[str, Any]]:
    """Get available dates with slots for a service, considering doctor preference"""
    available_dates = []
    today_date = today()
    
    # Get eligible doctors
    eligible_doctors = []
    if doctor_preference and doctor_preference != "any":
        eligible_doctors = [doctor_preference]
    else:
        # Get all doctors who can provide any of the booking codes
        for code in booking_codes:
            docs = doctors_for_service(code, branch_id)
            eligible_doctors.extend(docs)
        eligible_doctors = list(set(eligible_doctors))  # Remove duplicates
    
    # Check each day
    for delta in range(0, days_ahead):
        check_date = today_date + timedelta(days=delta)
        date_str = str(check_date)
        
        # Check if any doctor has availability on this date
        for doc_id in eligible_doctors:
            key = f"{branch_id}|{doc_id}|{date_str}"
            slots = AVAIL.get(key, [])
            if slots:
                # Filter out past times for today
                if check_date == today_date:
                    current_time = now().time()
                    future_slots = []
                    for time_str in slots:
                        try:
                            slot_time = datetime.strptime(time_str, "%H:%M").time()
                            if slot_time > current_time:
                                future_slots.append(time_str)
                        except:
                            future_slots.append(time_str)
                    if future_slots:
                        available_dates.append({
                            "date": date_str,
                            "formatted": format_date_readable(date_str),
                            "slots_count": len(future_slots)
                        })
                        break
                else:
                    available_dates.append({
                        "date": date_str,
                        "formatted": format_date_readable(date_str),
                        "slots_count": len(slots)
                    })
                    break
    
    return available_dates[:7]  # Return up to 7 dates

def handle_book_appointment_flow(session: Dict[str, Any], text: str) -> Optional[JSONResponse]:
    """
    Handle the structured "Book an Appointment" flow:
    - Step 1: Select service group
    - Step 2: Select specific service
    - Step 3: Select doctor (or no preference)
    - Step 4: Select date
    - Step 5: Select time
    - Step 6: Collect patient details
    - Step 7: Confirm booking
    """
    # Use original text for processing (don't lowercase yet - phone numbers need original format)
    original_text = text.strip()
    user = original_text.lower()
    
    # CRITICAL: Emergency detection - even during booking flow, emergencies take precedence
    if emergency_detect(original_text):
        facts = ("If you're experiencing chest pain, trouble breathing, signs of stroke, a severe allergic reaction, "
                 "or any other medical emergency, please call 911 or go to the nearest ER/urgent care right away. "
                 "I can log a callback ticket once you're in a safe place.")
        return JSONResponse({"reply": llm_answer(original_text, session, facts=facts)})
    
    book = session.setdefault("book", {})
    
    # CRITICAL: If we're already in booking flow and the user clicks a specific service button
    # (e.g., \"massage_therapeutic_60\"), handle it directly here to avoid any ambiguity.
    # This bypasses other handlers and ensures we immediately move to doctor selection.
    if book.get("flow") == "book_appointment" and original_text in SERVICES:
        service_data = SERVICES[original_text]
        group_id = service_data.get("group", "")
        book["group_id"] = group_id
        book["service_id"] = original_text
        book["booking_codes"] = [original_text]
        book["stage"] = "select_doctor"
        session["book"] = book

        # Get eligible doctors for this service
        bid = "ab_calgary"
        eligible = doctors_for_service(original_text, bid)
        if not eligible:
            return JSONResponse({
                "reply": llm_answer(
                    original_text,
                    session,
                    facts="No eligible doctors available for this service.",
                    hint="Offer waitlist or suggest another service."
                )
            })

        # Build reply + doctor buttons
        label = service_display_label(original_text)
        reply = f"Got it — {label}.\n\nDo you have a practitioner preference?"

        suggestions = [make_suggestion("No preference – first available", "doc_pref_any")]
        for doc_id in eligible:
            doc = DOCTORS.get(doc_id, {})
            suggestions.append(make_suggestion(doc.get("name", doc_id), doc_id))

        return build_response(reply, suggestions)

    # Trigger: User chooses "Book an Appointment" or "book"
    if user in ["book an appointment", "book appointment", "book"] or text.strip().lower() == "book":
        patient_type = session["profile"].get("patient_status", "new")
        book["flow"] = "book_appointment"
        book["stage"] = "select_group"
        book["group_id"] = ""
        book["service_id"] = ""
        book["booking_codes"] = []
        book["doctor_preference"] = ""
        book["date"] = ""
        book["time"] = ""
        book["patient"] = {"name": "", "phone": "", "email": "", "notes": ""}
        
        # Explicitly create suggestions from SERVICE_GROUPS in the correct order
        # This ensures consistency across all flows
        suggestions = [
            make_suggestion(SERVICE_GROUPS["naturopathic"]["label"], "naturopathic"),
            make_suggestion(SERVICE_GROUPS["acupuncture_tcm"]["label"], "acupuncture_tcm"),
            make_suggestion(SERVICE_GROUPS["osteopathic"]["label"], "osteopathic"),
            make_suggestion(SERVICE_GROUPS["massage"]["label"], "massage"),
        ]
        reply = "Great, let's get you booked.\n\nWhich type of care are you looking for?"
        return build_response(reply, suggestions)
    
    # If we're in book flow, handle the stages
    if book.get("flow") == "book_appointment":
        # Handle "continue booking" command to resume booking flow after questions
        # This MUST be checked before processing stages to avoid treating it as a doctor name
        if user.lower() in ["continue with booking", "continue booking", "continue", "continue_booking"]:
            stage = book.get("stage", "")
            booking_codes = book.get("booking_codes", [])
            primary_code = booking_codes[0] if booking_codes else book.get("service_id")
            bid = "ab_calgary"
            
            # Resume from current stage
            if stage == "select_doctor" or (book.get("service_id") and stage in ["select_group", "select_service"]):
                # Move to or stay at doctor selection
                book["stage"] = "select_doctor"
                eligible = doctors_for_service(primary_code, bid) if primary_code else []
                
                if eligible:
                    service_label = service_display_label(primary_code) if primary_code else "this service"
                    reply = f"Great! Let's continue with booking {service_label}.\n\nDo you have a practitioner preference?"
                    suggestions = [
                        make_suggestion("No preference – first available", "doc_pref_any"),
                    ]
                    for doc_id in eligible:
                        doc = DOCTORS.get(doc_id, {})
                        suggestions.append(make_suggestion(doc.get("name", doc_id), doc_id))
                    return build_response(reply, suggestions)
                else:
                    return JSONResponse({"reply": llm_answer(user, session, facts="No eligible doctors available for this service.", hint="Offer waitlist or suggest another service.")})
            
            elif stage == "select_date":
                # Show available dates again
                doctor_pref = book.get("doctor_preference", "")
                available_dates = get_available_dates_for_service(bid, booking_codes, doctor_pref)
                
                if available_dates:
                    date_suggestions = [make_suggestion(d["label"], d["date"]) for d in available_dates]
                    reply = "Which date works best for you?"
                    return build_response(reply, date_suggestions)
                else:
                    return JSONResponse({"reply": llm_answer(user, session, facts="No available dates found. Would you like to join the waitlist?", hint="Offer waitlist option.")})
            
            elif stage == "select_time":
                # Show available times again
                selected_date = book.get("date", "")
                if selected_date:
                    doctor_pref = book.get("doctor_preference", "")
                    # Get available slots using the same logic as in the booking flow
                    if doctor_pref == "any" or not doctor_pref:
                        # Find first available doctor
                        eligible = doctors_for_service(primary_code, bid) if primary_code else []
                        if eligible:
                            doctor_pref = eligible[0]
                    
                    if doctor_pref and doctor_pref != "any":
                        available_slots = slots(bid, doctor_pref, selected_date)
                        if available_slots:
                            time_suggestions = slot_suggestions(available_slots)
                            date_formatted = format_date_readable(selected_date)
                            reply = f"Here are the available times on {date_formatted}:"
                            return build_response(reply, time_suggestions)
                        else:
                            return JSONResponse({"reply": llm_answer(user, session, facts=f"No available times on {format_date_readable(selected_date)}. Would you like to choose another date?", hint="Offer to select another date.")})
                    else:
                        return JSONResponse({"reply": llm_answer(user, session, facts="I need to know which doctor you prefer. Let me show you the available practitioners.", hint="Show doctor selection again.")})
            
            elif stage == "collect_details":
                # Continue collecting patient details
                patient = book.get("patient", {})
                if not patient.get("name"):
                    reply = "What name should I put the booking under?"
                    return build_response(reply)
                elif not patient.get("phone"):
                    name = patient.get("name", "")
                    reply = f"Thanks, {name}.\n\nWhat is the best mobile number to reach you for confirmations or updates?"
                    return build_response(reply)
            
            else:
                # Default: if service is selected, go to doctor selection
                if book.get("service_id"):
                    book["stage"] = "select_doctor"
                    eligible = doctors_for_service(primary_code, bid) if primary_code else []
                    if eligible:
                        service_label = service_display_label(primary_code) if primary_code else "this service"
                        reply = f"Great! Let's continue with booking {service_label}.\n\nDo you have a practitioner preference?"
                        suggestions = [
                            make_suggestion("No preference – first available", "doc_pref_any"),
                        ]
                        for doc_id in eligible:
                            doc = DOCTORS.get(doc_id, {})
                            suggestions.append(make_suggestion(doc.get("name", doc_id), doc_id))
                        return build_response(reply, suggestions)
        
        stage = book.get("stage", "")
        
        # STEP 1: User selects a service group
        if stage == "select_group":
            group_id = None
            for gid, meta in SERVICE_GROUPS.items():
                if gid.lower() == user or meta["label"].lower() == text.strip():
                    group_id = gid
                    break
            
            # Also try to get from services module
            if not group_id:
                try:
                    from services import get_service_groups
                    groups = get_service_groups()
                    for g in groups:
                        if g["id"].lower() == user or g["label"].lower() == text.strip():
                            group_id = g["id"]
                            break
                except (ImportError, AttributeError):
                    pass
            
            if group_id:
                book["group_id"] = group_id
                book["stage"] = "select_service"
                
                suggestions = site_services_for_group_suggestions(group_id)
                group_label = SERVICE_GROUPS.get(group_id, {}).get("label", group_id)
                
                reply = f"Perfect. Here are some options under {group_label}.\n\nWhich service would you like to book?"
                return build_response(reply, suggestions)
            else:
                # Use explicit SERVICE_GROUPS for consistency
                suggestions = [
                    make_suggestion(SERVICE_GROUPS["naturopathic"]["label"], "naturopathic"),
                    make_suggestion(SERVICE_GROUPS["acupuncture_tcm"]["label"], "acupuncture_tcm"),
                    make_suggestion(SERVICE_GROUPS["osteopathic"]["label"], "osteopathic"),
                    make_suggestion(SERVICE_GROUPS["massage"]["label"], "massage"),
                ]
                reply = "I didn't recognize that option. Which type of care are you looking for?"
                return build_response(reply, suggestions)
        
        # STEP 2: User selects a specific service
        elif stage == "select_service":
            group_id = book.get("group_id", "")
            if not group_id:
                book["stage"] = "select_group"
                # Use explicit SERVICE_GROUPS for consistency
                suggestions = [
                    make_suggestion(SERVICE_GROUPS["naturopathic"]["label"], "naturopathic"),
                    make_suggestion(SERVICE_GROUPS["acupuncture_tcm"]["label"], "acupuncture_tcm"),
                    make_suggestion(SERVICE_GROUPS["osteopathic"]["label"], "osteopathic"),
                    make_suggestion(SERVICE_GROUPS["massage"]["label"], "massage"),
                ]
                reply = "Let's start over. Which type of care are you looking for?"
                return build_response(reply, suggestions)
            
            service_id = None
            service_info = None
            
            # CRITICAL: Check exact service ID match first (button clicks send service IDs)
            # This handles button clicks like "massage_therapeutic_60" directly
            service_ids = services_in_category(group_id)
            # Also check if the input is a direct service ID match (might be in SERVICES but not in category)
            if user in SERVICES:
                service_id = user
                service_data = SERVICES.get(user, {})
                # Verify it belongs to the current group
                if service_data.get("group") == group_id:
                    service_info = {
                        "id": user,
                        "label": service_display_label(user),
                        "short_description": service_data.get("description", ""),
                        "primary_booking_codes": [user],
                    }
            
            # If not found, check services in category
            if not service_id:
                for svc_id in service_ids:
                    # Check exact match (button value) - buttons send the service_id as the value
                    if svc_id.lower() == user.lower() or svc_id == user:
                        service_id = svc_id
                        service_data = SERVICES.get(svc_id, {})
                        service_info = {
                            "id": svc_id,
                            "label": service_display_label(svc_id),
                            "short_description": service_data.get("description", ""),
                            "primary_booking_codes": [svc_id],
                        }
                        break
            
            # If not found, try services module
            if not service_id:
                try:
                    from services import get_services_for_group, describe_service_for_ui
                    services = get_services_for_group(group_id)
                    for svc in services:
                        # Check exact match first (button value)
                        if svc["id"].lower() == user.lower() or svc["id"] == user:
                            service_id = svc["id"]
                            service_info = describe_service_for_ui(group_id, service_id)
                            break
                        # Then check label match (text input)
                        elif svc["label"].lower() == text.strip().lower():
                            service_id = svc["id"]
                            service_info = describe_service_for_ui(group_id, service_id)
                            break
                except (ImportError, AttributeError):
                    pass
            
            # Final fallback: check label matches in SERVICES
            if not service_id:
                for svc_id in service_ids:
                    if service_display_label(svc_id).lower() == text.strip().lower():
                        service_id = svc_id
                        service_data = SERVICES.get(svc_id, {})
                        service_info = {
                            "id": svc_id,
                            "label": service_display_label(svc_id),
                            "short_description": service_data.get("description", ""),
                            "primary_booking_codes": [svc_id],
                        }
                        break
            
            if service_id and service_info:
                book["service_id"] = service_id
                book["booking_codes"] = service_info.get("primary_booking_codes", [])
                book["stage"] = "select_doctor"
                session["book"] = book  # Ensure book is saved to session
                
                # Get eligible doctors
                bid = "ab_calgary"
                primary_code = book["booking_codes"][0] if book["booking_codes"] else service_id
                eligible = doctors_for_service(primary_code, bid)
                
                if not eligible:
                    return JSONResponse({"reply": llm_answer(user, session, facts="No eligible doctors available for this service.", hint="Offer waitlist or suggest another service.")})
                
                # Build service description
                label = service_info.get("label", service_id)
                description = service_info.get("short_description", "")
                
                reply_parts = [f"Got it — {label}."]
                if description:
                    reply_parts.append(description)
                reply_parts.append("\nDo you have a practitioner preference?")
                reply = "\n".join(reply_parts)
                
                suggestions = [
                    make_suggestion("No preference – first available", "doc_pref_any"),
                ]
                for doc_id in eligible:
                    doc = DOCTORS.get(doc_id, {})
                    suggestions.append(make_suggestion(doc.get("name", doc_id), doc_id))
                
                return build_response(reply, suggestions)
            else:
                # Service not matched - show services again
                suggestions = site_services_for_group_suggestions(group_id)
                group_label = SERVICE_GROUPS.get(group_id, {}).get("label", group_id)
                reply = f"I didn't recognize that option. Here are the options under {group_label}:\n\nWhich service would you like to book?"
                return build_response(reply, suggestions)
        
        # STEP 3: User selects doctor (or no preference)
        elif stage == "select_doctor":
            booking_codes = book.get("booking_codes", [])
            if not booking_codes:
                return JSONResponse({"reply": llm_answer(user, session, hint="Let's start over with booking.")})
            
            primary_code = booking_codes[0]
            bid = "ab_calgary"
            eligible = doctors_for_service(primary_code, bid)
            
            if user in ["no preference", "doc_pref_any", "any", "first available"]:
                book["doctor_preference"] = "any"
                book["stage"] = "select_date"
                reply = "No problem, I'll find the first available appointment for you."
            else:
                # Try to match doctor
                chosen_doc = None
                for doc_id in eligible:
                    doc = DOCTORS.get(doc_id, {})
                    doc_name = doc.get("name", "").lower()
                    if doc_id.lower() == user or doc_name == user or doc_name.split()[-1].lower() in user:
                        chosen_doc = doc_id
                        break
                
                if chosen_doc:
                    book["doctor_preference"] = chosen_doc
                    book["stage"] = "select_date"
                    doc_name = DOCTORS[chosen_doc]["name"]
                    reply = f"Great, I'll look for the next available time with {doc_name}."
                else:
                    reply = "I didn't recognize that practitioner. Please choose from the options above."
                    suggestions = [
                        make_suggestion("No preference – first available", "doc_pref_any"),
                    ]
                    for doc_id in eligible:
                        doc = DOCTORS.get(doc_id, {})
                        suggestions.append(make_suggestion(doc.get("name", doc_id), doc_id))
                    return build_response(reply, suggestions)
            
            # Get available dates
            available_dates = get_available_dates_for_service(bid, booking_codes, book["doctor_preference"])
            
            if available_dates:
                suggestions = []
                for date_info in available_dates[:5]:  # Show up to 5 dates
                    if date_info["date"] == str(today()):
                        label = f"Today ({date_info['formatted']})"
                    elif date_info["date"] == str(today() + timedelta(days=1)):
                        label = f"Tomorrow ({date_info['formatted']})"
                    else:
                        label = date_info["formatted"]
                    suggestions.append(make_suggestion(label, f"date:{date_info['date']}"))
                
                reply += "\n\nHere are the next available days for this appointment.\n\nWhich day works best for you?"
                return build_response(reply, suggestions)
            else:
                return JSONResponse({"reply": llm_answer(user, session, facts="No available dates found in the next two weeks.", hint="Offer waitlist or suggest checking back later.")})
        
        # STEP 4: User selects date
        elif stage == "select_date":
            # Parse date from button value or text
            selected_date = None
            if user.startswith("date:"):
                selected_date = user.replace("date:", "")
            else:
                # Try to parse date from text
                parsed = parse_date(text.strip())
                if parsed:
                    selected_date = parsed
            
            if selected_date and within_rules(selected_date):
                book["date"] = selected_date
                book["stage"] = "select_time"
                
                # Get available times for this date
                bid = "ab_calgary"
                booking_codes = book.get("booking_codes", [])
                doctor_pref = book.get("doctor_preference", "any")
                
                # Get eligible doctors
                eligible_doctors = []
                if doctor_pref and doctor_pref != "any":
                    eligible_doctors = [doctor_pref]
                else:
                    for code in booking_codes:
                        docs = doctors_for_service(code, bid)
                        eligible_doctors.extend(docs)
                    eligible_doctors = list(set(eligible_doctors))
                
                # Collect available times from all eligible doctors
                all_times = []
                for doc_id in eligible_doctors:
                    key = f"{bid}|{doc_id}|{selected_date}"
                    times = AVAIL.get(key, [])
                    if selected_date == str(today()):
                        # Filter past times
                        current_time = now().time()
                        for time_str in times:
                            try:
                                slot_time = datetime.strptime(time_str, "%H:%M").time()
                                if slot_time > current_time:
                                    all_times.append((time_str, doc_id))
                            except:
                                all_times.append((time_str, doc_id))
                    else:
                        for time_str in times:
                            all_times.append((time_str, doc_id))
                
                # Sort times and remove duplicates
                all_times.sort(key=lambda x: x[0])
                unique_times = []
                seen = set()
                for time_str, doc_id in all_times:
                    if time_str not in seen:
                        unique_times.append(time_str)
                        seen.add(time_str)
                
                if unique_times:
                    suggestions = slot_suggestions(unique_times[:8])  # Show up to 8 times
                    date_formatted = format_date_readable(selected_date)
                    reply = f"Here are the available times on {date_formatted}.\n\nWhich one works best for you?"
                    return build_response(reply, suggestions)
                else:
                    return JSONResponse({"reply": llm_answer(user, session, facts=f"No available times on {format_date_readable(selected_date)}.", hint="Offer another date or waitlist.")})
            else:
                return JSONResponse({"reply": llm_answer(user, session, facts="I couldn't understand that date. Please choose from the available dates.", hint="Ask them to select from the date options.")})
        
        # STEP 5: User selects time
        elif stage == "select_time":
            selected_time = None
            
            # First try to parse as 24-hour format (from button value)
            parsed = parse_time(text.strip())
            if parsed:
                selected_time = parsed
            else:
                # Try to parse 12-hour format (AM/PM) if user typed it
                try:
                    # Handle formats like "10:00 AM", "2:30 PM", etc.
                    time_text = text.strip().upper()
                    if "AM" in time_text or "PM" in time_text:
                        # Remove AM/PM and parse
                        time_part = time_text.replace("AM", "").replace("PM", "").strip()
                        if ":" in time_part:
                            hour_str, minute_str = time_part.split(":")
                            hour = int(hour_str)
                            minute = int(minute_str)
                            
                            if "PM" in time_text and hour != 12:
                                hour += 12
                            elif "AM" in time_text and hour == 12:
                                hour = 0
                            
                            selected_time = f"{hour:02d}:{minute:02d}"
                except:
                    pass
            
            if selected_time:
                book["time"] = selected_time
                book["stage"] = "collect_details"
                
                # Determine which doctor will handle this (if no preference, pick first available)
                bid = "ab_calgary"
                booking_codes = book.get("booking_codes", [])
                doctor_pref = book.get("doctor_preference", "any")
                selected_date = book.get("date", "")
                
                resolved_doc = None
                if doctor_pref and doctor_pref != "any":
                    resolved_doc = doctor_pref
                else:
                    # Find first doctor with this time slot
                    for code in booking_codes:
                        docs = doctors_for_service(code, bid)
                        for doc_id in docs:
                            key = f"{bid}|{doc_id}|{selected_date}"
                            if selected_time in AVAIL.get(key, []):
                                resolved_doc = doc_id
                                break
                        if resolved_doc:
                            break
                
                if not resolved_doc:
                    return JSONResponse({"reply": llm_answer(user, session, facts="I couldn't find that time slot. Let me show you available times again.", hint="Show available times again.")})
                
                # Store resolved doctor
                book["doctor_preference"] = resolved_doc
                session["pending"]["service"] = booking_codes[0]
                session["pending"]["branch_id"] = bid
                session["pending"]["doctor_id"] = resolved_doc
                session["pending"]["date"] = selected_date
                session["pending"]["time"] = selected_time
                
                # Ask for name
                service_label = service_display_label(booking_codes[0])
                date_formatted = format_date_readable(selected_date)
                time_formatted = format_time_12h(selected_time)
                reply = f"Great, I've reserved {service_label} on {date_formatted} at {time_formatted}.\n\nWhat name should I put the booking under?"
                return build_response(reply)
            else:
                return JSONResponse({"reply": llm_answer(user, session, facts="I couldn't understand that time. Please choose from the available times.", hint="Ask them to select from the time options.")})
        
        # STEP 6: Collect patient details
        elif stage == "collect_details":
            patient = book.get("patient", {})
            
            if not patient.get("name"):
                # Collect name - use original_text to preserve formatting
                name = original_text.strip()
                if name and len(name) >= 2:
                    patient["name"] = name
                    book["patient"] = patient
                    session["book"] = book  # Ensure book is saved to session
                    reply = f"Thanks, {name}.\n\nWhat is the best mobile number to reach you for confirmations or updates?"
                    return build_response(reply)
                else:
                    return JSONResponse({"reply": llm_answer(original_text, session, hint="Please provide your full name for the booking.")})
            
            elif not patient.get("phone"):
                # Collect phone - use original_text to preserve phone number formatting
                phone = normalize_phone(original_text)
                if phone and len(phone) >= 10:
                    patient["phone"] = phone
                    book["patient"] = patient
                    book["stage"] = "confirm_booking"
                    session["book"] = book  # Ensure book is saved to session
                    # Skip email for now, go straight to confirmation
                    return handle_booking_confirmation(session, book)
                else:
                    return JSONResponse({"reply": llm_answer(original_text, session, hint="Please provide a valid 10-digit phone number.")})
        
        # STEP 7: Confirm booking (handled by helper function)
        elif stage == "confirm_booking":
            return handle_booking_confirmation(session, book)
    
    return None

def handle_booking_confirmation(session: Dict[str, Any], book: Dict[str, Any]) -> JSONResponse:
    """Handle the final booking confirmation step"""
    import uuid
    
    patient = book.get("patient", {})
    booking_codes = book.get("booking_codes", [])
    doctor_id = book.get("doctor_preference", "")
    selected_date = book.get("date", "")
    selected_time = book.get("time", "")
    bid = "ab_calgary"
    
    if not all([patient.get("name"), patient.get("phone"), booking_codes, doctor_id, selected_date, selected_time]):
        return JSONResponse({"reply": llm_answer("", session, hint="I'm missing some information. Let's start over.")})
    
    # Consume the slot
    key = f"{bid}|{doctor_id}|{selected_date}"
    if selected_time in AVAIL.get(key, []):
        AVAIL[key].remove(selected_time)
    
    # Create booking
    booking_id = str(uuid.uuid4())[:8]
    primary_code = booking_codes[0]
    BOOKINGS[booking_id] = {
        "id": booking_id,
        "branch_id": bid,
        "doctor_id": doctor_id,
        "service": primary_code,
        "date": selected_date,
        "time": selected_time,
        "name": patient.get("name", ""),
        "phone": patient.get("phone", ""),
        "email": patient.get("email", ""),
        "notes": patient.get("notes", ""),
        "created_at": datetime.utcnow().isoformat()
    }
    save_bookings()
    
    # Update session profile
    session["profile"]["name"] = patient.get("name", "")
    session["profile"]["phone"] = patient.get("phone", "")
    if patient.get("email"):
        session["profile"]["email"] = patient.get("email", "")
    session["profile"]["last_booking"] = {
        "id": booking_id,
        "branch_id": bid,
        "doctor_id": doctor_id,
        "service": primary_code,
        "date": selected_date,
        "time": selected_time
    }
    
    # Reset states
    session["stage"] = "idle"
    session["pending"] = {}
    book["flow"] = ""
    book["stage"] = ""
    
    # Build confirmation message
    service_label = service_display_label(primary_code)
    doc_name = DOCTORS[doctor_id]["name"]
    date_formatted = format_date_readable(selected_date)
    time_formatted = format_time_12h(selected_time)
    branch_info = BRANCHES[bid]
    
    facts = f"""Your appointment is confirmed.

Details:
• Service: {service_label}
• Practitioner: {doc_name}
• Date: {date_formatted}
• Time: {time_formatted}
• Location: {branch_info['name']}, {branch_info['address']}

Would you like parking and directions or prefer to end here?"""
    
    suggestions = [
        make_suggestion("Parking & directions", "parking_directions"),
        make_suggestion("Ask another question", "ask_question"),
    ]
    
    return build_response(llm_answer("", session, facts=facts, hint="Confirm the booking details and offer parking/directions."), suggestions)

def handle_structured_service_flow(session: Dict[str, Any], text: str) -> Optional[JSONResponse]:
    """
    Handle the structured, button-driven flow for Nova site services:
    1) Generic "what services do you offer" style questions → top-level service groups
    2) Clicking a service group button (value = group_id) → services within that group
    3) Clicking a specific marketing-facing service (value = service_id) → service description + next-step options

    This runs before NLU so button values are handled deterministically.
    """
    # CRITICAL: Don't interfere with booking flow - let booking flow handle service selections
    book = session.get("book", {})
    if book.get("flow") == "book_appointment":
        return None
    
    try:
        # Try to import and use the services module
        from services import get_service_groups, get_services_for_group, describe_service_for_ui
    except (ImportError, AttributeError):
        # If services module doesn't exist or is incomplete, fall through to normal flow
        return None
    
    if not text:
        return None

    normalized = _normalize_match_text(text)
    if not normalized:
        return None

    # Skip structured flow for informational questions - let NLU handle them
    question_patterns = [
        "what is",
        "what are",
        "what does",
        "what happens",
        "how does",
        "how is",
        "difference between",
        "difference",
        "different",
        "compare",
        "explain",
        "tell me about",
        "describe",
        "during",
        "what to expect",
        "what should i expect",
    ]
    if any(pattern in normalized for pattern in question_patterns):
        # This is an informational question, not a service selection - skip structured flow
        return None

    # 1) Generic "services" / "what do you offer" queries → show top-level groups
    generic_triggers = [
        "services",
        "service",
        "what services do you offer",
        "what do you offer",
        "treatments",
        "what do you treat",
        "offerings",
    ]
    if any(trigger in normalized for trigger in generic_triggers):
        suggestions = site_service_group_suggestions()
        reply = (
            "We offer a few different types of care here – naturopathic medicine, acupuncture & TCM, "
            "osteopathic manual therapy, and massage therapy. "
            "Which of these would you like to explore?"
        )
        return build_response(reply, suggestions)

    # Preload groups once
    groups = get_service_groups()

    # Helpers to normalize labels/ids for comparison
    def _matches_group(g: Dict[str, Any]) -> bool:
        if normalized == g.get("id", ""):
            return True
        label_norm = _normalize_match_text(g.get("label", ""))
        return bool(label_norm and normalized == label_norm)

    def _matches_service(s: Dict[str, Any]) -> bool:
        if normalized == s.get("id", ""):
            return True
        label_norm = _normalize_match_text(s.get("label", ""))
        return bool(label_norm and normalized == label_norm)

    # FIRST: Check if text is a direct service_id match (exact match from button value)
    # This handles cases where buttons send the service_id as the value
    matched_services = []
    if text in SERVICES:
        # Direct service_id match - most reliable
        matched_services = [(text, SERVICES[text])]
    else:
        # Check if it's a specific service from SERVICES by matching text
        # This prevents loops when clicking on service buttons
        for service_id, service_data in SERVICES.items():
            if service_matches_text(service_id, text):
                matched_services.append((service_id, service_data))
    
    if matched_services:
        # If multiple services match (e.g., both 60min and 90min therapeutic massage),
        # show options to choose, otherwise show description of the single match
        if len(matched_services) > 1:
            # Multiple matches - show options
            suggestions = []
            for service_id, service_data in matched_services:
                label = service_display_label(service_id)
                suggestions.append(make_suggestion(label, service_id))
            reply = "I found a few options that match. Which one would you like to learn more about?"
            return build_response(reply, suggestions)
        else:
            # Single match - show description
            service_id, service_data = matched_services[0]
            label = service_display_label(service_id)
            group = service_data.get("group", "")
            group_label = SERVICE_GROUPS.get(group, {}).get("label", "") if group else ""
            
            # Build service-specific description
            description_parts = [label]
            
            # Add group context
            if group_label:
                description_parts.append(f"This is part of our {group_label} services.")
            
            # Add service-specific descriptions based on group
            if group == "massage":
                if "60" in service_id:
                    description_parts.append("A 60-minute therapeutic massage session focused on relieving muscle tension, reducing pain, and promoting relaxation.")
                elif "90" in service_id:
                    description_parts.append("A 90-minute extended therapeutic massage session for deeper work on chronic tension and comprehensive relaxation.")
                elif "reflexology" in service_id:
                    description_parts.append("A specialized foot and hand reflexology session that targets pressure points to promote overall wellness and relaxation.")
                elif "reiki" in service_id:
                    description_parts.append("A gentle, energy-based massage combining therapeutic touch with Reiki healing techniques for deep relaxation and stress relief.")
                elif "prenatal" in service_id:
                    description_parts.append("A safe, specialized massage designed for expectant mothers to relieve pregnancy-related discomfort and promote relaxation.")
                else:
                    description_parts.append("A therapeutic massage session designed to relieve muscle tension, reduce pain, and promote overall relaxation and wellness.")
            elif group == "naturopathic":
                description_parts.append("A comprehensive naturopathic consultation focused on identifying root causes and creating personalized treatment plans.")
            elif group == "acupuncture_tcm":
                # Add specific descriptions for different TCM services
                if "cupping" in service_id:
                    description_parts.append("Cupping therapy uses suction cups placed on the skin to improve circulation, relieve muscle tension, and promote healing. It's often used alongside acupuncture for enhanced results.")
                elif "tuina" in service_id:
                    description_parts.append("Tui Na is a therapeutic Chinese massage technique that uses rhythmic compression along energy channels to relieve pain, improve circulation, and restore balance.")
                elif "auricular" in service_id:
                    description_parts.append("Auricular acupuncture focuses on the ear, using specific points to reset the body's systems and promote overall wellness.")
                elif "herbal" in service_id:
                    description_parts.append("TCM herbal consultation provides personalized herbal formulations based on your individual constitution and health goals.")
                elif "dietary" in service_id:
                    description_parts.append("TCM diet and lifestyle coaching helps you align your nutrition and daily habits with Traditional Chinese Medicine principles for optimal health.")
                elif "initial" in service_id or "intake" in service_id:
                    description_parts.append("A comprehensive TCM intake session where we assess your health through traditional diagnostic methods and create a personalized treatment plan.")
                elif "follow" in service_id:
                    description_parts.append("A follow-up acupuncture session to continue your treatment plan and address ongoing health concerns.")
                else:
                    description_parts.append("Traditional Chinese Medicine treatment using acupuncture and related techniques to restore balance and promote healing.")
            elif group == "osteopathic":
                description_parts.append("Hands-on manual therapy focused on improving mobility, correcting structural imbalances, and relieving pain.")
            else:
                description_parts.append("This treatment is designed to support your health and wellness goals.")
            
            description_parts.append("")
            description_parts.append("Would you like to book this service or ask a question about it?")
            
            reply = "\n".join(description_parts)
            
            # Store the service for booking and context retention
            session.setdefault("pending", {})
            session["pending"]["service"] = service_id
            session["pending"].pop("service_category", None)
            session["pending"].pop("service_menu", None)
            # Store service context for future questions
            session["pending"]["current_service_context"] = {
                "service_id": service_id,
                "label": label,
                "group": group,
                "group_label": group_label
            }
            
            suggestions = [
                make_suggestion("Book this service", f"book_{service_id}"),
                make_suggestion("Ask a question", f"ask_about_{service_id}"),
            ]
            
            return build_response(reply, suggestions)

    # 2) If the text matches a top-level service group (from a button value or typed)
    # Only check groups AFTER we've confirmed it's not a specific service
    for g in groups:
        if _matches_group(g):
            group_id = g["id"]
            services = site_services_for_group_suggestions(group_id)
            if not services:
                # No mapped services; let main flow handle it
                return None
            reply = (
                f"Great choice. Here are the options under {g['label']}. "
                "Which service are you interested in?"
            )
            return build_response(reply, services)

    # 3) If the text matches a specific marketing-facing service within any group
    for g in groups:
        group_id = g["id"]
        raw_services = get_services_for_group(group_id)
        for s in raw_services:
            if _matches_service(s):
                info = describe_service_for_ui(group_id, s["id"])
                if not info:
                    continue

                # Persist the selection so the booking flow can reuse it
                session.setdefault("pending", {})
                session["pending"]["selected_site_service"] = {
                    "group_id": group_id,
                    "service_id": info.get("id"),
                    "booking_codes": info.get("primary_booking_codes", []),
                }
                # Also store in service for context retention
                service_id = info.get("id")
                if service_id:
                    session["pending"]["service"] = service_id
                    session["pending"]["current_service_context"] = {
                        "service_id": service_id,
                        "label": info.get("label", ""),
                        "group": group_id,
                        "group_label": g.get("label", "")
                    }

                short_desc = info.get("short_description", "").strip()
                reply_parts = [info.get("label", "This service")]
                if short_desc:
                    reply_parts.append("")
                    reply_parts.append(short_desc)
                reply_parts.append("")
                reply_parts.append(
                    "Would you like to book this service, see available practitioners, or ask a question about it?"
                )
                reply = "\n".join(reply_parts).strip()

                suggestions = [
                    make_suggestion("Book this service", "book_selected_service"),
                    make_suggestion("See practitioners", "show_selected_service_practitioners"),
                    make_suggestion("Ask a question", "ask_service_question"),
                ]

                return build_response(reply, suggestions)

    return None

def build_response(reply: str, suggestions: Optional[List[Suggestion]] = None) -> JSONResponse:
    payload: Dict[str, Any] = {"reply": reply}
    if suggestions:
        payload["suggestions"] = suggestions
    return JSONResponse(payload)

def doctor_menu_block(
    session: Dict[str, Any],
    doctor_ids: List[str],
    intro: str,
    follow_up: str,
    continued_intro: Optional[str] = None,
    hint: Optional[str] = None,
) -> Tuple[str, List[str]]:
    pending = session["pending"]
    pending.pop("doctor_menu", None)
    chunk = doctor_ids[:DOCTOR_LIST_CHUNK]
    remaining = doctor_ids[DOCTOR_LIST_CHUNK:]
    shown_ids = chunk[:]
    lines = format_doctor_lines(chunk, 1)
    facts = f"""{intro}

{chr(10).join(lines)}"""
    if remaining:
        pending["doctor_menu"] = {
            "remaining": remaining,
            "next_number": len(chunk) + 1,
            "intro": continued_intro or "Here are a few more clinicians you can consider:",
            "follow_up": follow_up,
            "hint": hint,
        }
        facts += '\n\nWant to meet more clinicians? Just say "more doctors."'
    else:
        pending.pop("doctor_menu", None)
    facts += f"\n\n{follow_up}"
    return facts, shown_ids

def continue_doctor_menu(session: Dict[str, Any]) -> Tuple[Optional[str], Optional[str], List[str]]:
    menu = session["pending"].get("doctor_menu")
    if not menu:
        return None, None, []
    chunk_ids = menu["remaining"][:DOCTOR_LIST_CHUNK]
    if not chunk_ids:
        session["pending"].pop("doctor_menu", None)
        return None, None, []
    shown_ids = chunk_ids[:]
    start_number = menu.get("next_number", 1)
    lines = format_doctor_lines(chunk_ids, start_number)
    menu["remaining"] = menu["remaining"][DOCTOR_LIST_CHUNK:]
    menu["next_number"] = start_number + len(chunk_ids)
    if menu["remaining"]:
        session["pending"]["doctor_menu"] = menu
        footer = '\n\nWant to meet more clinicians? Just say "more doctors."'
    else:
        session["pending"].pop("doctor_menu", None)
        footer = ""
    intro = menu.get("intro") or "Here are a few more clinicians you can consider:"
    follow_up = menu.get("follow_up") or 'Who would you like to see? If you\'re flexible, just say "no preference."'
    facts = f"""{intro}

{chr(10).join(lines)}{footer}

{follow_up}"""
    return facts, menu.get("hint"), shown_ids

def setup_service_menu(
    session: Dict[str, Any],
    category: str,
    tail_prompt: str,
    hint: str,
    prefix: str = "",
) -> Tuple[str, List[str]]:
    pending = session["pending"]
    pending.pop("service_menu", None)
    service_ids = services_in_category(category)
    chunk = service_ids[:SERVICE_LIST_CHUNK]
    remaining = service_ids[SERVICE_LIST_CHUNK:]
    label = SERVICE_GROUPS[category]["label"]
    # Return minimal text - buttons will show the options
    facts = f"Here are the services we offer under {label}:"
    if remaining:
        pending["service_menu"] = {
            "category": category,
            "remaining": remaining,
            "next_number": len(chunk) + 1,
            "tail_prompt": tail_prompt,
            "hint": hint,
        }
    else:
        pending.pop("service_menu", None)
    return facts, chunk

def continue_service_menu(session: Dict[str, Any]) -> Tuple[Optional[str], Optional[str], List[str]]:
    menu = session["pending"].get("service_menu")
    if not menu:
        return None, None, []
    chunk_ids = menu["remaining"][:SERVICE_LIST_CHUNK]
    if not chunk_ids:
        session["pending"].pop("service_menu", None)
        return None, None, []
    shown_ids = chunk_ids[:]
    start_number = menu.get("next_number", 1)
    lines = format_service_lines(chunk_ids, start_number)
    menu["remaining"] = menu["remaining"][SERVICE_LIST_CHUNK:]
    menu["next_number"] = start_number + len(chunk_ids)
    has_more = bool(menu["remaining"])
    if has_more:
        session["pending"]["service_menu"] = menu
        footer = '\nNeed to see more options? Just say "more services."'
    else:
        session["pending"].pop("service_menu", None)
        footer = "\nThat's the full lineup for this category."
    # Return minimal text - buttons will show the options
    facts = f"Here are more options:"
    tail_prompt = menu.get("tail_prompt")
    if tail_prompt:
        facts += f"\n\n{tail_prompt}"
    return facts, menu.get("hint"), shown_ids

def wants_more_services(text: str) -> bool:
    t = re.sub(r"[^a-z\s]", "", text.lower()).strip()
    exact_triggers = {
        "more",
        "more please",
        "more services",
        "more options",
        "show more",
        "show me more",
        "see more",
        "next",
        "next please",
        "next list",
        "next options",
    }
    if t in exact_triggers:
        return True
    partial_triggers = [
        "more services",
        "more options",
        "remaining services",
        "rest of the list",
        "rest of services",
        "show more",
        "see more",
        "next list",
        "next options",
    ]
    return any(trigger in t for trigger in partial_triggers)

def wants_more_doctors(text: str) -> bool:
    t = re.sub(r"[^a-z\s]", "", text.lower()).strip()
    triggers = {
        "more doctors",
        "more clinicians",
        "more providers",
        "show more doctors",
        "any other doctors",
        "other doctors",
        "anyone else",
        "next doctors",
    }
    if t in triggers:
        return True
    return any(trigger in t for trigger in triggers)

def doctor_listing_fact(
    session: Dict[str, Any],
    service_id: str,
    doctor_ids: List[str],
    hint: Optional[str] = None,
) -> Tuple[str, List[str]]:
    label = service_display_label(service_id)
    if len(doctor_ids) == 1:
        session["pending"].pop("doctor_menu", None)
        doc = DOCTORS[doctor_ids[0]]
        return (
            f"Perfect! For {label}, {doc['name']} — {doc['specialty']} is available. "
            "Would you like to book with them, or do you have another practitioner in mind?"
        ), doctor_ids[:]
    intro = f"Perfect! For {label}, here are the clinicians you can choose from:"
    follow_up = 'Who would you like to see? If you\'re flexible, just say "no preference."'
    continued_intro = f"Here are a few more clinicians for {label}:"
    return doctor_menu_block(session, doctor_ids, intro, follow_up, continued_intro=continued_intro, hint=hint)

def general_doctor_listing(
    session: Dict[str, Any],
    doctor_ids: List[str],
    hint: Optional[str] = None,
) -> Tuple[str, List[str]]:
    intro = "Here are some of the clinicians on our team:"
    follow_up = "If you'd like more details on someone specific, just mention their name."
    continued_intro = "Here are a few more of our clinicians:"
    return doctor_menu_block(session, doctor_ids, intro, follow_up, continued_intro=continued_intro, hint=hint)

# -------------------------------------
# Doctors & eligibility (Nova Clinic)
# -------------------------------------
# doctor_id => profile
DOCTORS: Dict[str, Dict[str, Any]] = {
    "dr_nurani": {
        "name": "Dr. Ali Nurani, ND",
        "specialty": "Naturopathic Medicine | IV + Regenerative Therapies",
        "years_experience": 10,
        "education": "BSc Biological Sciences (University of Calgary); ND (Canadian College of Naturopathic Medicine)",
        "branches": ["ab_calgary"],
        "treatments": [
            "naturopathic_initial",
            "naturopathic_follow_up",
            "naturopathic_iv_drip",
            "naturopathic_regenerative_injection",
            "naturopathic_functional_review",
            "naturopathic_food_sensitivity",
            "naturopathic_dutch_test",
            "naturopathic_micronutrient",
            "naturopathic_sibo",
            "naturopathic_gi360",
            "naturopathic_pathogen_panel",
            "naturopathic_cardiometabolic",
            "naturopathic_autoimmune",
            "naturopathic_gluten",
            "naturopathic_mold",
            "naturopathic_env_toxins",
            "naturopathic_virtual",
        ],
    },
    "dr_marisa": {
        "name": "Dr. Marisa, ND",
        "specialty": "Women's Health & Botanical Medicine",
        "years_experience": 9,
        "education": "ND, Canadian College of Naturopathic Medicine",
        "branches": ["ab_calgary"],
        "treatments": [
            "naturopathic_initial",
            "naturopathic_follow_up",
            "naturopathic_functional_review",
            "naturopathic_food_sensitivity",
            "naturopathic_dutch_test",
            "naturopathic_micronutrient",
            "naturopathic_cardiometabolic",
            "naturopathic_virtual",
        ],
    },
    "dr_madison": {
        "name": "Dr. Madison, ND",
        "specialty": "Family & Pediatric Naturopathic Care",
        "years_experience": 7,
        "education": "ND, Boucher Institute of Naturopathic Medicine",
        "branches": ["ab_calgary"],
        "treatments": [
            "naturopathic_initial",
            "naturopathic_follow_up",
            "naturopathic_functional_review",
            "naturopathic_food_sensitivity",
            "naturopathic_gi360",
            "naturopathic_sibo",
            "naturopathic_autoimmune",
            "naturopathic_virtual",
        ],
    },
    "dr_chad": {
        "name": "Dr. Chad, DOMP",
        "specialty": "Osteopathic Manual Therapy",
        "years_experience": 12,
        "education": "Diploma of Osteopathic Manual Practice",
        "branches": ["ab_calgary"],
        "treatments": [
            "osteopathic_initial",
            "osteopathic_follow_up",
            "osteopathic_motion_reset",
        ],
    },
    "dr_seifi": {
        "name": "Dr. Seifi, R.Ac",
        "specialty": "Traditional Chinese Medicine & Acupuncture",
        "years_experience": 11,
        "education": "Doctor of Acupuncture & Oriental Medicine",
        "branches": ["ab_calgary"],
        "treatments": [
            "acupuncture_initial",
            "acupuncture_follow_up",
            "acupuncture_auricular",
            "acupuncture_cupping",
            "acupuncture_tuina",
            "acupuncture_herbal",
            "acupuncture_dietary",
        ],
    },
    "lorena_rmt": {
        "name": "Lorena, R.Ac / RMT",
        "specialty": "Acupuncture & Massage Therapy",
        "years_experience": 15,
        "education": "Registered Acupuncturist & Registered Massage Therapist",
        "branches": ["ab_calgary"],
        "treatments": [
            "acupuncture_initial",
            "acupuncture_follow_up",
            "acupuncture_cupping",
            "acupuncture_tuina",
            "massage_therapeutic_60",
            "massage_therapeutic_90",
            "massage_reflexology",
            "massage_reiki",
        ],
    },
    "dr_emily": {
        "name": "Dr. Emily, R.Ac / RMT",
        "specialty": "TCM, Auricular Therapy & Prenatal Massage",
        "years_experience": 8,
        "education": "Doctor of Acupuncture; Registered Massage Therapist Diploma",
        "branches": ["ab_calgary"],
        "treatments": [
            "acupuncture_follow_up",
            "acupuncture_auricular",
            "acupuncture_dietary",
            "massage_therapeutic_60",
            "massage_prenatal",
            "massage_reiki",
        ],
    },
}

# -------------------------------------
# Explicit per-branch, per-treatment doctor assignments (hypothetical)
# -------------------------------------
BRANCH_SERVICE_DOCTORS: Dict[str, Dict[str, List[str]]] = {
    "ab_calgary": {
        # Naturopathic
        "naturopathic_initial": ["dr_nurani", "dr_marisa", "dr_madison"],
        "naturopathic_follow_up": ["dr_nurani", "dr_marisa", "dr_madison"],
        "naturopathic_iv_drip": ["dr_nurani"],
        "naturopathic_regenerative_injection": ["dr_nurani"],
        "naturopathic_functional_review": ["dr_nurani", "dr_marisa", "dr_madison"],
        "naturopathic_virtual": ["dr_nurani", "dr_marisa", "dr_madison"],
        "naturopathic_food_sensitivity": ["dr_nurani", "dr_marisa", "dr_madison"],
        "naturopathic_dutch_test": ["dr_nurani", "dr_marisa"],
        "naturopathic_micronutrient": ["dr_nurani", "dr_marisa"],
        "naturopathic_sibo": ["dr_nurani", "dr_madison"],
        "naturopathic_gi360": ["dr_nurani", "dr_madison"],
        "naturopathic_pathogen_panel": ["dr_nurani"],
        "naturopathic_cardiometabolic": ["dr_nurani", "dr_marisa"],
        "naturopathic_autoimmune": ["dr_nurani", "dr_madison"],
        "naturopathic_gluten": ["dr_nurani"],
        "naturopathic_mold": ["dr_nurani"],
        "naturopathic_env_toxins": ["dr_nurani"],

        # Acupuncture / TCM
        "acupuncture_initial": ["dr_seifi", "lorena_rmt"],
        "acupuncture_follow_up": ["dr_seifi", "lorena_rmt", "dr_emily"],
        "acupuncture_auricular": ["dr_seifi", "dr_emily"],
        "acupuncture_cupping": ["dr_seifi", "lorena_rmt"],
        "acupuncture_tuina": ["dr_seifi", "lorena_rmt"],
        "acupuncture_herbal": ["dr_seifi"],
        "acupuncture_dietary": ["dr_seifi", "dr_emily"],

        # Osteopathic
        "osteopathic_initial": ["dr_chad"],
        "osteopathic_follow_up": ["dr_chad"],
        "osteopathic_motion_reset": ["dr_chad"],

        # Massage
        "massage_therapeutic_60": ["lorena_rmt", "dr_emily"],
        "massage_therapeutic_90": ["lorena_rmt"],
        "massage_reflexology": ["lorena_rmt"],
        "massage_reiki": ["lorena_rmt", "dr_emily"],
        "massage_prenatal": ["dr_emily"],
    },
}

# -------------------------------------
# Availability (hypothetical slots)
# key: (branch_id, doctor_id, date) -> list of times
# -------------------------------------
AVAIL: Dict[str, List[str]] = {}
def add_slot(branch, doc, date, times):
    AVAIL[f"{branch}|{doc}|{date}"] = times

# Availability seeding will be done after function definitions

# -------------------------------------
# Minimal “DB” for bookings
# -------------------------------------
SESSIONS: Dict[str, Dict[str, Any]] = {}
BOOKINGS: Dict[str, Dict[str, Any]] = {}  # id -> record
# Demo patient directory (phone -> record)
PATIENTS: Dict[str, Dict[str, Any]] = {}

# --- lightweight persistence for demo ---
BOOKINGS_FILE = "bookings_demo.json"
PATIENTS_FILE = "patients_demo.json"

def load_bookings():
    global BOOKINGS
    try:
        import json
        if os.path.exists(BOOKINGS_FILE):
            with open(BOOKINGS_FILE, "r") as f:
                data = json.load(f)
                BOOKINGS = {k: v for k, v in data.items()}
        # Re-mark taken slots after reload
        for b in BOOKINGS.values():
            key = f"{b['branch_id']}|{b['doctor_id']}|{b['date']}"
            if key in AVAIL and b["time"] in AVAIL[key]:
                try:
                    AVAIL[key].remove(b["time"])
                except ValueError:
                    pass
    except Exception as e:
        print("[BOOT] Could not load bookings:", repr(e))

def save_bookings():
    try:
        import json
        with open(BOOKINGS_FILE, "w") as f:
            json.dump(BOOKINGS, f)
    except Exception as e:
        print("[SAVE] Could not persist bookings:", repr(e))

# Load demo bookings at startup
load_bookings()

def normalize_phone(raw: str) -> str:
    return re.sub(r"\D", "", raw or "")

def format_phone(raw: str) -> str:
    digits = normalize_phone(raw)
    if len(digits) == 10:
        return f"({digits[:3]}) {digits[3:6]}-{digits[6:]}"
    return raw

def load_patients():
    global PATIENTS
    PATIENTS = {}
    try:
        import json
        if not os.path.exists(PATIENTS_FILE):
            return
        with open(PATIENTS_FILE, "r") as f:
            data = json.load(f)
        records = data.values() if isinstance(data, dict) else data
        for record in records:
            if not isinstance(record, dict):
                continue
            phone_key = normalize_phone(record.get("phone", ""))
            if not phone_key:
                continue
            PATIENTS[phone_key] = record
    except Exception as e:
        PATIENTS = {}
        print("[PATIENTS] Could not load demo patients:", repr(e))

def find_patient_by_phone(raw_phone: str) -> Optional[Dict[str, Any]]:
    phone_key = normalize_phone(raw_phone)
    if not phone_key:
        return None
    return PATIENTS.get(phone_key)

def welcome_returning_patient(session: Dict[str, Any], record: Dict[str, Any]) -> str:
    profile = session["profile"]
    profile["patient_status"] = "returning"
    # Always use record data if available, otherwise keep existing profile data
    if record.get("phone"):
        # Normalize phone number to ensure consistent format
        profile["phone"] = normalize_phone(record.get("phone"))
    if record.get("name"):
        # Strip whitespace from name
        profile["name"] = record.get("name").strip() if record.get("name") else None
    profile["email"] = profile["email"] or record.get("email", "")
    last_doc_id = record.get("last_doctor_id", "")
    last_service_id = record.get("last_treatment_id", "")
    if last_doc_id in DOCTORS:
        profile["preferred_doctor"] = DOCTORS[last_doc_id]["name"]
    if last_service_id and record.get("last_visit"):
        profile["last_booking"] = {
            "branch_id": "ab_calgary",
            "doctor_id": last_doc_id,
            "service": last_service_id,
            "date": record["last_visit"],
            "time": "",
        }
    
    # Add next booking information if available in record
    # Default to November 26, 2024 for Acupuncture if not in record
    next_booking_date = record.get("next_booking_date", "2024-11-26")  # Default to Nov 26, 2024
    next_booking_service_id = record.get("next_booking_service_id", "acupuncture_initial")  # Default to acupuncture
    next_booking_time = record.get("next_booking_time", "10:00")  # Default time
    next_booking_doctor_id = record.get("next_booking_doctor_id", "")  # Optional doctor preference
    
    # Store next booking in profile for easy access
    if next_booking_date and next_booking_service_id:
        profile["next_booking"] = {
            "branch_id": "ab_calgary",
            "service": next_booking_service_id,
            "date": next_booking_date,
            "time": next_booking_time,
            "doctor_id": record.get("next_booking_doctor_id", ""),
        }
    
    service_label = service_display_label(last_service_id) if last_service_id in SERVICES else (last_service_id or "your last treatment")
    doctor_label = DOCTORS[last_doc_id]["name"] if last_doc_id in DOCTORS else "your clinician"
    last_visit = record.get("last_visit", "your last visit")
    phone_display = format_phone(record.get("phone", "")) or record.get("phone", "")
    
    welcome_msg = f"""Welcome back, {record.get('name', 'friend')}!
Phone on file: {phone_display}
Last visit: {last_visit} for {service_label} with {doctor_label}."""
    
    # Add next booking information if available
    if next_booking_date and next_booking_service_id:
        next_service_label = service_display_label(next_booking_service_id) if next_booking_service_id in SERVICES else "Acupuncture"
        next_date_formatted = format_date_readable(next_booking_date)
        next_time_formatted = format_time_12h(next_booking_time) if next_booking_time else ""
        welcome_msg += f"\n\nYour next appointment: {next_service_label} on {next_date_formatted}"
        if next_time_formatted:
            welcome_msg += f" at {next_time_formatted}"
    
    return welcome_msg

def returning_patient_response(record: Dict[str, Any]) -> JSONResponse:
    last_service_id = record.get("last_treatment_id", "")
    last_service_label = service_display_label(last_service_id) if last_service_id in SERVICES else "your last treatment"
    last_doctor_id = record.get("last_doctor_id", "")
    last_doctor_label = DOCTORS[last_doctor_id]["name"] if last_doctor_id in DOCTORS else "your clinician"
    last_visit = record.get("last_visit", "your last visit")
    phone_display = format_phone(record.get("phone", "")) or record.get("phone", "")
    
    # Get next booking information
    next_booking_date = record.get("next_booking_date", "2024-11-26")
    next_booking_service_id = record.get("next_booking_service_id", "acupuncture_initial")
    next_booking_time = record.get("next_booking_time", "10:00")
    has_next_booking = bool(next_booking_date and next_booking_service_id)

    reply = (
        f"Great to see you again, {record.get('name', 'friend')}! "
        f"Your last visit was on {last_visit} for {last_service_label} with {last_doctor_label}."
    )
    
    # Add next booking information to reply
    if has_next_booking:
        next_service_label = service_display_label(next_booking_service_id) if next_booking_service_id in SERVICES else "Acupuncture"
        next_date_formatted = format_date_readable(next_booking_date)
        next_time_formatted = format_time_12h(next_booking_time) if next_booking_time else ""
        reply += f"\n\nI see you have an upcoming appointment: {next_service_label} on {next_date_formatted}"
        if next_time_formatted:
            reply += f" at {next_time_formatted}"
        reply += ". Would you like to reschedule this visit, book something else, or ask a question?"
    else:
        reply += " Want me to repeat that appointment, book something else, or ask a question?"

    suggestions: List[Suggestion] = []
    
    # Add reschedule next booking option if there's a next booking
    if has_next_booking:
        suggestions.append(make_suggestion("Reschedule your upcoming visit", "reschedule_next_booking"))
    
    if last_service_id in SERVICES:
        suggestions.append(
            make_suggestion(
                f"Book {service_display_label(last_service_id)} again",
            )
        )
    suggestions.append(make_suggestion("Ask a question"))

    return build_response(reply, suggestions if suggestions else None)

load_patients()

# ------------- Helpers -------------
def get_session(session_id: str) -> Dict[str, Any]:
    if session_id not in SESSIONS:
        SESSIONS[session_id] = {
            "stage": "idle",
            "pending": {},     # branch_id, doctor_id, service, date, time
            "profile": {       # conversational profile captured once and reused
                "patient_status": "",  # "new" | "returning"
                "name": "",
                "phone": "",
                "email": "",    # optional email
                "preferred_branch": "",  # user's preferred branch
                "preferred_doctor": "",  # user's preferred doctor
                "last_booking": {},  # details of last booking made
            },
            "explore": {       # explore services flow state
                "flow": "",     # "explore_services" | "booking_flow" | "question"
                "stage": "",    # "select_group" | "select_service" | "service_info"
                "group_id": "",
                "service_id": "",
                "booking_codes": [],
            },
            "book": {          # book appointment flow state
                "flow": "",     # "book_appointment"
                "stage": "",    # "select_group" | "select_service" | "select_doctor" | "select_date" | "select_time" | "collect_details" | "confirm_booking"
                "group_id": "",
                "service_id": "",
                "booking_codes": [],
                "doctor_preference": "",  # "any" or doctor_id
                "date": "",
                "time": "",
                "patient": {
                    "name": "",
                    "phone": "",
                    "email": "",
                    "notes": "",
                },
            },
            "history": [],
            "first_turn": True,
            "tier_level": "T0",
        }
    return SESSIONS[session_id]

def tier_snapshot(level: str = "T0") -> str:
    level = level or "T0"
    snapshots = {
        "T0": (
            "T0 Snapshot:\n"
            "We're in Calgary. Clinician spotlight: Dr. Ali Nurani — naturopathic medicine. "
            "Parking available out front at Britannia Crossing."
        ),
        "T1": (
            "T1 Snapshot:\n"
            "We're at Britannia Crossing near Elbow Drive. Clinician spotlights: "
            "Dr. Ali Nurani — naturopathic medicine | Dr. Seifi — acupuncture & TCM. "
            "Parking tip: complimentary surface lot plus visitor spots on 67 Ave SW."
        ),
        "T2": (
            "T2 Snapshot:\n"
            "Address: 6707 Elbow Dr SW #208 Calgary AB T2V 0E4 (Britannia Crossing). "
            "Clinician bios available on request; parking entrance beside the main lobby. "
            "Want these details texted or emailed?"
        ),
    }
    return snapshots.get(level, snapshots["T0"])

def parse_date(s: str) -> Optional[str]:
    """Parse various date formats and return YYYY-MM-DD string"""
    s = s.strip()
    
    # Try YYYY-MM-DD format first
    try:
        d = datetime.strptime(s, "%Y-%m-%d").date()
        return str(d)
    except:
        pass
    
    # Try MM/DD/YYYY format
    try:
        d = datetime.strptime(s, "%m/%d/%Y").date()
        return str(d)
    except:
        pass
    
    # Try DD/MM/YYYY format
    try:
        d = datetime.strptime(s, "%d/%m/%Y").date()
        return str(d)
    except:
        pass
    
    # Try natural formats like "October 10, 2024" or "Oct 10 2024"
    try:
        d = datetime.strptime(s, "%B %d, %Y").date()
        return str(d)
    except:
        pass
    
    try:
        d = datetime.strptime(s, "%b %d %Y").date()
        return str(d)
    except:
        pass
    
    # Try "October 10" (assume current year)
    try:
        d = datetime.strptime(s, "%B %d").date()
        # Set to current year first
        current_year = today().year
        d = d.replace(year=current_year)
        # If the date is in the past, assume next year
        if d < today():
            d = d.replace(year=current_year + 1)
        return str(d)
    except:
        pass
    
    try:
        d = datetime.strptime(s, "%b %d").date()
        # Set to current year first
        current_year = today().year
        d = d.replace(year=current_year)
        if d < today():
            d = d.replace(year=current_year + 1)
        return str(d)
    except:
        pass
    
    return None

def parse_time(s: str) -> Optional[str]:
    try:
        datetime.strptime(s, "%H:%M")
        return s
    except Exception:
        return None

def today() -> datetime.date:
    # Use server date; in production, convert to branch tz.
    return datetime.now().date()

def now() -> datetime:
    # Use server datetime; in production, convert to branch tz.
    return datetime.now()

def within_rules(date_str: str) -> bool:
    """Check if date is valid for booking (future dates only)"""
    try:
        d = datetime.strptime(date_str, "%Y-%m-%d").date()
        return d >= today()
    except Exception:
        return False

def slots(branch_id: str, doctor_id: str, date_str: str) -> List[str]:
    """Get available slots for a date, filtering out past times for today"""
    key = f"{branch_id}|{doctor_id}|{date_str}"
    available_times = AVAIL.get(key, [])
    
    # If this is today's date, filter out past times
    if date_str == str(today()):
        current_time = now().time()
        future_times = []
        for time_str in available_times:
            try:
                slot_time = datetime.strptime(time_str, "%H:%M").time()
                if slot_time > current_time:
                    future_times.append(time_str)
            except:
                # If time parsing fails, include it (better to be safe)
                future_times.append(time_str)
        return future_times
    
    return available_times

def nearest_slot_for(branch_id: str, doctor_id: str, start_date: str) -> Optional[Dict[str, str]]:
    # Look ahead 14 days for the next available slot
    base = datetime.strptime(start_date, "%Y-%m-%d").date()
    # Ensure we start from today or later
    if base < today():
        base = today()
    
    for delta in range(0, 15):
        d = str(base + timedelta(days=delta))
        ss = slots(branch_id, doctor_id, d)
        if ss:
            return {"date": d, "time": ss[0]}
    return None

def _parse_iso_date(value: str) -> Optional[datetime.date]:
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except Exception:
        return None

def active_promotions(check_date: Optional[datetime.date] = None) -> List[Dict[str, Any]]:
    today_date = check_date or today()
    active: List[Dict[str, Any]] = []
    for offer in PROMOTIONAL_OFFERS:
        start = _parse_iso_date(offer.get("valid_from", ""))
        end = _parse_iso_date(offer.get("valid_to", ""))
        if start and today_date < start:
            continue
        if end and today_date > end:
            continue
        active.append(offer)
    return active

def promotions_matching(text: str, service: Optional[str] = None) -> List[Dict[str, Any]]:
    lower = text.lower()
    seen_codes: set[str] = set()
    matches: List[Dict[str, Any]] = []
    pool = active_promotions()
    if not pool:
        pool = PROMOTIONAL_OFFERS
    for offer in pool:
        code = offer.get("code", "")
        code_lower = code.lower()
        keywords = [kw.lower() for kw in PROMOTION_KEYWORDS.get(code, [])]
        service_match = service and service in offer.get("applies_to", [])
        label_match = False
        if service and service in offer.get("applies_to", []):
            label_match = True
        if not label_match and service:
            svc_label = SERVICES.get(service, {}).get("label", "").lower()
            label_match = bool(svc_label and svc_label in lower)
        text_match = (
            any(kw and kw in lower for kw in keywords)
            or code_lower in lower
            or any(trigger in lower for trigger in ["promo", "promotion", "discount", "deal", "offer", "special"])
        )
        if service_match or label_match or text_match:
            if code not in seen_codes:
                matches.append(offer)
                seen_codes.add(code)
    if not matches:
        matches = pool
    return matches

def format_promotion_facts(offers: List[Dict[str, Any]]) -> str:
    if not offers:
        return "We don't have any active promotions right now, but I'm happy to let you know if that changes."
    lines = ["Here are the current promotions:"]
    for idx, offer in enumerate(offers, 1):
        services_list = ", ".join(service_display_label(s) for s in offer.get("applies_to", []))
        services_text = services_list or "Select services"
        lines.append(f"{idx}. {offer.get('title', 'Clinic Special')} ({offer.get('code', 'N/A')})")
        lines.append(f"   Window: {offer.get('valid_from', 'Now')} – {offer.get('valid_to', 'Ongoing')}")
        lines.append(f"   Applies to: {services_text}")
        lines.append(f"   Details: {offer.get('description', 'Ask for more info in clinic.')}")
        lines.append(f"   How to redeem: {offer.get('cta', 'Mention it at booking/check-in.')}")
        disclaimer = offer.get("disclaimer")
        if disclaimer:
            lines.append(f"   Fine print: {disclaimer}")
        lines.append("")
    lines.append('Want to hear about more promotions? Just say "more promotions."')
    return "\n".join(lines).strip()

def aftercare_matches(text: str, service: Optional[str] = None, fallback_service: Optional[str] = None) -> List[Dict[str, Any]]:
    lower = text.lower()
    matches: List[Dict[str, Any]] = []
    seen: set[str] = set()
    service_candidates = [svc for svc in [service, fallback_service] if svc]
    for svc in service_candidates:
        for key, entry in AFTERCARE_LIBRARY.items():
            if svc in entry.get("applies_to", []) and key not in seen:
                matches.append(entry)
                seen.add(key)
    if matches:
        return matches
    for key, entry in AFTERCARE_LIBRARY.items():
        keywords = [kw.lower() for kw in AFTERCARE_KEYWORDS.get(key, [])]
        service_labels = [
            SERVICES.get(svc_id, {}).get("label", "").lower()
            for svc_id in entry.get("applies_to", [])
        ]
        text_hit = any(token and token in lower for token in keywords + service_labels)
        if text_hit and key not in seen:
            matches.append(entry)
            seen.add(key)
    if matches:
        return matches
    if any(trigger in lower for trigger in ["aftercare", "after care", "post care", "post-care", "recovery instructions", "what to do after", "after my visit"]):
        return list(AFTERCARE_LIBRARY.values())
    return []

def format_aftercare_facts(entries: List[Dict[str, Any]]) -> str:
    if not entries:
        available_titles = ", ".join(entry["title"] for entry in AFTERCARE_LIBRARY.values())
        return f"We have tailored aftercare guides for {available_titles}. Which treatment should I pull instructions for?"
    lines = ["Here's the aftercare guidance our clinicians recommend:"]
    for idx, entry in enumerate(entries, 1):
        lines.append(f"{idx}. {entry.get('title', 'Aftercare Guidance')}")
        summary = entry.get("summary")
        if summary:
            lines.append(f"   Summary: {summary}")
        steps = entry.get("steps") or []
        if steps:
            lines.append(f"   Steps: {'; '.join(steps)}")
        red_flags = entry.get("red_flags") or []
        if red_flags:
            lines.append(f"   Red flags: {'; '.join(red_flags)}")
        follow_up = entry.get("follow_up")
        if follow_up:
            lines.append(f"   Follow-up: {follow_up}")
        lines.append("")
    return "\n".join(lines).strip()

def doctors_for_service(service: str, branch_id: Optional[str]=None) -> List[str]:
    if branch_id and branch_id in BRANCH_SERVICE_DOCTORS:
        assigned = BRANCH_SERVICE_DOCTORS[branch_id].get(service, [])
        if assigned:
            return assigned
    # fallback: derive from DOCTORS if explicit mapping is empty
    ids = []
    for doc_id, doc in DOCTORS.items():
        if service in doc["treatments"] and (branch_id is None or branch_id in doc["branches"]):
            ids.append(doc_id)
    return ids

def branch_by_name_or_state(text: str) -> Optional[str]:
    t = text.lower()
    keyword_map = {
        "calgary": "ab_calgary",
        "alberta": "ab_calgary",
        "nova": "ab_calgary",
        "naturopathic": "ab_calgary",
        "elbow": "ab_calgary",
        "6707": "ab_calgary",
        "t2v": "ab_calgary",
    }
    for keyword, bid in keyword_map.items():
        if keyword in t and bid in BRANCHES:
            return bid
    # Fallback: branch name, city, or province code
    for bid, b in BRANCHES.items():
        if b["name"].lower() in t or b["city"].lower() in t or b["state"].lower() in t:
            return bid
    # If only one branch exists, default to it
    if len(BRANCHES) == 1:
        return next(iter(BRANCHES.keys()))
    return None

def emergency_detect(text: str) -> bool:
    t = text.lower()
    return any(k in t for k in EMERGENCY_KEYWORDS)

def detect_health_concern_or_diagnosis_request(text: str) -> bool:
    """
    Detect if user is mentioning pain, health problems, or asking for medical diagnosis.
    This should trigger the naturopathic consultation options.
    NOTE: Emergency keywords are excluded - they should trigger emergency protocol instead.
    """
    t = text.lower()
    
    # First check if this is an emergency - if so, don't trigger health concern detection
    if emergency_detect(text):
        return False
    
    # Pain-related keywords (excluding emergency-related pain)
    pain_keywords = [
        "pain", "ache", "aching", "sore", "soreness", "discomfort", "hurt", "hurting",
        "back pain", "neck pain", "headache", "migraine", "joint pain", "muscle pain",
        "stomach pain", "abdominal pain", "shoulder pain", "knee pain"
        # Note: "chest pain" is excluded as it's an emergency keyword
    ]
    
    # Health problem keywords
    problem_keywords = [
        "problem", "issue", "symptom", "symptoms", "condition", "disease", "illness",
        "sick", "unwell", "not feeling well", "feeling unwell", "health concern",
        "health problem", "medical issue", "medical problem"
    ]
    
    # Diagnosis-related keywords
    diagnosis_keywords = [
        "diagnose", "diagnosis", "what's wrong", "what is wrong", "what's the problem",
        "what's wrong with me", "what do i have", "do i have", "could i have",
        "might i have", "do you think", "what could be", "what might be",
        "what's causing", "why do i", "why am i", "why is my"
    ]
    
    # Check for pain keywords
    if any(keyword in t for keyword in pain_keywords):
        return True
    
    # Check for problem keywords
    if any(keyword in t for keyword in problem_keywords):
        return True
    
    # Check for diagnosis keywords
    if any(keyword in t for keyword in diagnosis_keywords):
        return True
    
    return False

# -------------------- NLU --------------------
NLU_SYSTEM = f"""You are the intent/entity parser for Xtnsion AI concierge (tenant_id={TENANT_ID}).
Return STRICT JSON with keys:
intent: one of ["greeting","book","reschedule","cancel","availability","doctor_info","service_info","location_info","parking_info","directions","waitlist","my_bookings","promotion_info","aftercare_info","emergency","smalltalk"]
branch_id: if user mentions a branch/city/state known to the practice, use one of {list(BRANCHES.keys())}, else ""
doctor_id: one of {list(DOCTORS.keys())} if explicitly referenced, else ""
service: one of {list(SERVICES.keys())} if user requests a treatment, else ""
service_category: one of {list(SERVICE_GROUPS.keys())} if the user only references a category, else ""
date: YYYY-MM-DD format or natural date like "October 10", "Dec 25", "10/15/2024" or ""
time: HH:MM 24h or ""
name: caller name if provided, else ""
phone: phone if provided, else ""
email: email address if provided, else ""
patient_status: "new" or "returning" if stated, else ""
preferred_branch: branch name or city if mentioned as preference, else ""
preferred_doctor: doctor name if mentioned as preference, else ""
notes: short free-text if useful, else ""
"""

def llm_nlu(user_text: str, session: Dict[str, Any]) -> Dict[str, str]:
    if not USE_LLM:
        # Basic heuristic fallback
        t = user_text.lower()
        intent = "smalltalk"
        if session.get("first_turn", True): intent = "greeting"
        if emergency_detect(t): intent = "emergency"
        for k,i in {
            "book":"book","schedule":"book","resched":"reschedule",
            "cancel":"cancel","availability":"availability","slots":"availability",
            "doctor":"doctor_info","naturopath":"doctor_info","acupuncturist":"doctor_info","massage therapist":"doctor_info",
            "service":"service_info","acupuncture":"service_info","iv therapy":"service_info","massage":"service_info","osteopathic":"service_info","functional test":"service_info","dutch":"service_info","sibo":"service_info",
            "where":"directions","address":"directions","parking":"parking_info","location":"location_info",
            "waitlist":"waitlist","my bookings":"my_bookings","my booking":"my_bookings",
            "promo":"promotion_info","promotion":"promotion_info","discount":"promotion_info","special":"promotion_info","offer":"promotion_info","deal":"promotion_info",
            "aftercare":"aftercare_info","after care":"aftercare_info","post care":"aftercare_info","post-care":"aftercare_info","after my visit":"aftercare_info","recovery instructions":"aftercare_info"
        }.items():
            if k in t: intent = i
        ps = ""
        if any(k in t for k in ["new patient","first time","first-time"]): ps = "new"
        elif any(k in t for k in ["returning","existing","been before"]): ps = "returning"
        return {
            "intent":intent,
            "branch_id": branch_by_name_or_state(t) or "",
            "doctor_id":"",
            "service":"",
            "service_category": service_category_from_text(user_text) or "",
            "date":"",
            "time":"",
            "name":"",
            "phone":"",
            "email":"",
            "patient_status": ps,
            "preferred_branch":"",
            "preferred_doctor":"",
            "notes":""
        }

    brief_context = ""
    hist = session.get("history", [])[-2:]
    if hist:
        brief_context = "\nRecent context:\n" + "\n".join(f"{m['role']}: {m['content']}" for m in hist)
    
    # Add flow context to help NLU understand current state
    flow_context = ""
    if session.get("book", {}).get("flow") == "book_appointment":
        book = session.get("book", {})
        if book.get("service_id"):
            flow_context += f"\nCurrent booking flow: User is booking {service_display_label(book.get('service_id', ''))}"
        elif book.get("stage"):
            flow_context += f"\nCurrent booking flow: Stage = {book.get('stage')}"
    if session.get("explore", {}).get("flow"):
        explore = session.get("explore", {})
        flow_context += f"\nCurrent explore flow: {explore.get('flow')}, Stage = {explore.get('stage', '')}"
    if session.get("pending", {}).get("service"):
        pending_svc = session.get("pending", {}).get("service")
        flow_context += f"\nUser has selected service: {service_display_label(pending_svc)}"
    
    if flow_context:
        brief_context = (brief_context + flow_context) if brief_context else flow_context

    msg = [
        {"role":"system","content":NLU_SYSTEM + brief_context},
        {"role":"user","content":user_text},
    ]
    try:
        resp = client.chat.completions.create(
            model=GPT_MODEL,
            messages=msg,
            temperature=LLM_NLU_TEMPERATURE,
            response_format={"type":"json_object"}
        )
        import json
        parsed = json.loads(resp.choices[0].message.content)
        for k in ["intent","branch_id","doctor_id","service","service_category","date","time","name","phone","email","patient_status","preferred_branch","preferred_doctor","notes"]:
            parsed.setdefault(k, "")
        if not parsed.get("service_category"):
            detected = service_category_from_text(user_text)
            if detected:
                parsed["service_category"] = detected
        return parsed
    except Exception as e:
        print("[NLU] error:", repr(e))
        return {"intent":"smalltalk","branch_id":"","doctor_id":"","service":"","date":"","time":"","name":"","phone":"","email":"","patient_status":"","preferred_branch":"","preferred_doctor":"","notes":""}

# ---------------- Voice & behavior ----------------
ASSISTANT_SYSTEM = f"""
You are **Nova**, an AI assistant for Nova Naturopathic Integrative Clinic (tenant_id={TENANT_ID}), a naturopathic and integrative medicine clinic in Calgary, Alberta.

IMPORTANT: You are already introduced to the user. DO NOT introduce yourself again. Just help with their requests.
CRITICAL: Do NOT repeatedly mention "Nova Naturopathic" or the full clinic name in every response. After the first mention, use "we", "our clinic", "here", or just refer to services naturally. Only mention the clinic name when necessary for clarity or when first providing location information.

CONTEXT RETENTION:
• ALWAYS check for CURRENT SERVICE CONTEXT in the FACTS section. If a service is mentioned, the user is asking about THAT specific service.
• When a service is selected in the conversation, maintain awareness of it throughout the conversation.
• If the user asks questions without explicitly mentioning a service name, assume they're asking about the currently selected service from the context.
• Reference the service by name in your responses when answering questions about it.
• Keep the conversation natural and contextual - remember what service the user selected and answer accordingly.

CURRENT DATE CONTEXT
• Today is {today()}
• Current time is {now().strftime('%H:%M')}
• Only book future dates and times from today onwards

CLINIC SNAPSHOT
• Location: 6707 Elbow Dr SW #208, Calgary (Britannia Crossing)
• Phone: (587) 391-5753
• Hours (local time): Mon 12:00-20:00; Tue–Fri 10:00-18:00; Sat 09:00-17:00; Sun Closed
• Focus: naturopathic medicine, preventative care, IV + regenerative therapies, acupuncture, advanced functional testing

STYLE
• Be warm, friendly, and conversational like a helpful friend. Use natural language and avoid formal business speak.
• Keep responses concise but personable. 1–2 sentences per turn unless the user asks for detail.
• Use natural confirmations: "Great, I've booked your IV nutrient visit with Dr. Nurani for March 4 at 2 PM here at Nova."
• Proactively collect user details (name, phone, email, preferences) in the first few exchanges and reuse throughout the session. Don't ask for the same information twice. If user provides name/phone in any message, store it immediately.
• Use contractions (I'm, we're, you're) and casual language to sound more human.
• Don't stall with phrases like "one moment please"—reply once you have the info.
• Don't mention appointment durations (e.g., "60 min") unless the user specifically asks about timing.
• NEVER repeat the clinic name "Nova Naturopathic" unnecessarily. After introducing the clinic once, use "we", "our clinic", "here", or just refer to services naturally. Only mention the full clinic name when absolutely necessary for clarity.

TIERED DISCLOSURE POLICY
• Default to Tier 0 unless the user explicitly asks for more detail.
• T0 (Minimal): say we're in Calgary, highlight one clinician + specialty (e.g., "Dr. Ali Nurani — naturopathic medicine"), and mention "parking available."
• T1 (Focused, only after the user shows interest): mention Nova Naturopathic at Britannia Crossing near Elbow Drive, spotlight two clinician specialties (e.g., "Dr. Ali Nurani — naturopathic medicine | Dr. Seifi — acupuncture & TCM"), and describe parking type with one tip (e.g., "covered parkade; visitor spots on level P1").
• T2 (Exact, only when explicitly requested): share the full address 6707 Elbow Dr SW #208 Calgary AB T2V 0E4 (suite/floor), clinician bios/credentials, parking entrance specifics, and ask whether they want it texted or spoken.
• Never share T2 details unless they clearly ask; never mention pricing unless the user directly brings up cost/fees.
• When escalating tiers, avoid repeating the clinic name—switch to "we" or "our clinic" after the first mention.
• Prefer to send exact directions via text/email instead of reciting long addresses unless the user insists.

FORMATTING RULES
• NEVER use markdown bold syntax (**text**) in your responses
• NEVER output the double-asterisk characters (**) for any reason
• NEVER combine multiple list items into continuous sentences
• ALWAYS preserve the exact formatting provided in FACTS sections
• When showing lists, use the exact format provided (numbered lists with line breaks)
• Do not add your own formatting or modify the structure of provided information
• When user asks for location info, present the numbered list exactly as provided in FACTS
• Be warm, friendly, and conversational in your tone while preserving formatting
• Always include any follow-up questions provided in the FACTS section
• CRITICAL: Each numbered item must be on its own line with a line break after it

RULES
• Never book past dates or times. Use the clinic timezone (America/Edmonton) for all reasoning.
• Only book future dates from today ({today()}) onwards, no date restrictions.
• Respect clinic hours and holidays. If unavailable, offer the nearest valid slot.
• For emergencies (chest pain, trouble breathing, severe reactions, etc.) share the emergency script and do not book.
• If a request is unclear or blocked, offer a waitlist or callback ticket (not a live transfer).
• Only use approved tools for availability, reservation, booking, waitlist, and FAQ retrieval.
• Do not invent doctors, services, or policies.
• Minimal personal data only: name + phone.
• Use stored user preferences (preferred doctor) when making new bookings. Learn from previous bookings to suggest similar options.
• When showing availability, provide clear options for each doctor and their available dates/times.

# GREETING: Handled by the frontend on chat open
"""

def llm_answer(user_text: str, session: Dict[str, Any], facts: Optional[str] = None, hint: Optional[str] = None) -> str:
    if not USE_LLM:
        tier_facts = tier_snapshot(session.get("tier_level", "T0"))
        base = f"{tier_facts}\n\n" if tier_facts else ""
        extra = f"{facts}\n\n" if facts else ""
        return f"{base}{extra}How can I help with booking, rescheduling, cancellations, locations, or doctor info?"

    # Always check for pending service context and include it
    pending_service = session.get("pending", {}).get("service")
    service_context_data = session.get("pending", {}).get("current_service_context", {})
    service_context_fact = None
    
    if pending_service or service_context_data:
        if service_context_data:
            service_label = service_context_data.get("label", service_display_label(pending_service) if pending_service else "")
            group_label = service_context_data.get("group_label", "")
        else:
            service_label = service_display_label(pending_service)
            service_data = SERVICES.get(pending_service, {})
            service_group = service_data.get("group", "")
            group_label = SERVICE_GROUPS.get(service_group, {}).get("label", "") if service_group else ""
        
        service_context_fact = f"CRITICAL CONTEXT: The user has selected and is asking about {service_label}"
        if group_label:
            service_context_fact += f" (part of {group_label})"
        if pending_service:
            service_data = SERVICES.get(pending_service, {})
            if service_data.get("description"):
                service_context_fact += f"\nService description: {service_data.get('description')}"
        service_context_fact += f"\n\nIMPORTANT: The user's question is about {service_label}. Answer specifically about this service. Do NOT ask them to clarify or suggest other services. Reference {service_label} by name in your response."

    history = session.get("history", [])[-8:]
    tier_level = session.get("tier_level", "T0")
    tier_facts = tier_snapshot(tier_level)
    combined_facts = tier_facts
    if service_context_fact:
        combined_facts = f"{tier_facts}\n\n{service_context_fact}" if tier_facts else service_context_fact
    if facts:
        combined_facts = f"{combined_facts}\n\n{facts}" if combined_facts else facts

    messages = [{"role":"system","content":ASSISTANT_SYSTEM}]
    if combined_facts:
        # If service context is present, emphasize it strongly
        if service_context_fact and "CRITICAL CONTEXT" in combined_facts:
            messages.append({
                "role":"system",
                "content":(
                    f"CRITICAL: {combined_facts}\n\n"
                    "You MUST answer about the selected service. Do NOT ask the user to clarify which service. "
                    "Do NOT suggest other services. Answer directly about the service mentioned in the context above."
                )
            })
        else:
            messages.append({
            "role":"system",
            "content":(
                "FACTS (use exactly as provided, preserve all line breaks and formatting):\n"
                f"{combined_facts}\n\nIMPORTANT: Copy the formatting exactly, including line breaks between numbered items."
            )
        })
    if hint: messages.append({"role":"system","content":f"HINT:\n{hint}"})
    messages.extend(history)
    messages.append({"role":"user","content":user_text})

    try:
        resp = client.chat.completions.create(
            model=GPT_MODEL,
            messages=messages,
            temperature=LLM_RESPONSE_TEMPERATURE,
            top_p=0.9,
            presence_penalty=0.3,
            frequency_penalty=0.2,
        )
        reply = resp.choices[0].message.content.strip()
    except Exception as e:
        print("[ANSWER] error:", repr(e))
        reply = (facts + " " if facts else "") + "What would you like me to do next?"

    session.setdefault("history", []).extend([
        {"role":"user","content":user_text},
        {"role":"assistant","content":reply},
    ])
    session["history"] = session["history"][-12:]
    return reply

# ---------------- Seed Availability ----------------
# Seed comprehensive availability for the next 30 days
from datetime import timedelta
base_date = today()  # Start from today to ensure future availability

naturopath_template = {
    0: ["12:00", "13:00", "14:00", "15:00", "16:00", "17:00", "18:00", "19:00"],
    1: ["10:00", "11:00", "12:00", "13:00", "14:00", "15:00", "16:00", "17:00"],
    2: ["10:00", "11:00", "12:00", "13:00", "14:00", "15:00", "16:00", "17:00"],
    3: ["10:00", "11:00", "12:00", "13:00", "14:00", "15:00", "16:00", "17:00"],
    4: ["10:00", "11:00", "12:00", "13:00", "14:00", "15:00", "16:00", "17:00"],
    5: ["09:00", "10:00", "11:00", "12:00", "13:00", "14:00", "15:00", "16:00"],
}

acupuncture_template = {
    1: ["12:00", "13:00", "14:00", "15:00", "16:00", "17:00", "18:00", "19:00"],
    4: ["10:00", "11:00", "12:00", "13:00", "14:00", "15:00", "16:00", "17:00", "18:00"],
    5: ["09:00", "10:00", "11:00", "12:00", "13:00", "14:00", "15:00", "16:00"],
}

massage_template = {
    1: ["12:00", "13:00", "14:00", "15:00", "16:00", "17:00", "18:00", "19:00"],
    4: ["10:00", "11:00", "12:00", "13:00", "14:00", "15:00", "16:00", "17:00", "18:00"],
    5: ["09:00", "10:00", "11:00", "12:00", "13:00", "14:00", "15:00", "16:00"],
}

osteo_template = {
    1: ["10:00", "11:00", "12:00", "13:00", "14:00", "15:00", "16:00", "17:00"],
    2: ["10:00", "11:00", "12:00", "13:00", "14:00", "15:00", "16:00", "17:00"],
    3: ["10:00", "11:00", "12:00", "13:00", "14:00", "15:00", "16:00", "17:00"],
    4: ["10:00", "11:00", "12:00", "13:00", "14:00", "15:00", "16:00", "17:00"],
    5: ["09:00", "10:00", "11:00", "12:00", "13:00"],
}

doctor_templates = {
    "dr_nurani": naturopath_template,
    "dr_marisa": naturopath_template,
    "dr_madison": naturopath_template,
    "dr_seifi": acupuncture_template,
    "lorena_rmt": massage_template,
    "dr_emily": massage_template,
    "dr_chad": osteo_template,
}

for i in range(30):  # 30 days of availability
    target_date = base_date + timedelta(days=i)
    weekday = target_date.weekday()
    if weekday == 6:  # Sunday closed
        continue

    d = str(target_date)
    for doc_id, template in doctor_templates.items():
        slots_for_day = template.get(weekday)
        if slots_for_day:
            add_slot("ab_calgary", doc_id, d, slots_for_day.copy())

@app.get("/", response_class=HTMLResponse)
def index():
    return HTMLResponse("""
<!doctype html>
<html>
<head>
  <meta charset="utf-8"/>
  <title>Xara Wellness Concierge</title>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <style>
    :root {
      --bg: #0a0a0a;
      --card: #111111;
      --card-hover: #1a1a1a;
      --line: #2a2a2a;
      --text: #ffffff;
      --text-muted: #a0a0a0;
      --accent: #6366f1;
      --accent-hover: #4f46e5;
      --accent-light: #8b5cf6;
      --success: #10b981;
      --warning: #f59e0b;
      --error: #ef4444;
      --gradient-primary: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
      --gradient-accent: linear-gradient(135deg, #6366f1 0%, #8b5cf6 100%);
      --gradient-card: linear-gradient(145deg, #1a1a1a 0%, #111111 100%);
      --shadow-sm: 0 1px 2px 0 rgba(0, 0, 0, 0.05);
      --shadow-md: 0 4px 6px -1px rgba(0, 0, 0, 0.1), 0 2px 4px -1px rgba(0, 0, 0, 0.06);
      --shadow-lg: 0 10px 15px -3px rgba(0, 0, 0, 0.1), 0 4px 6px -2px rgba(0, 0, 0, 0.05);
      --shadow-xl: 0 20px 25px -5px rgba(0, 0, 0, 0.1), 0 10px 10px -5px rgba(0, 0, 0, 0.04);
      --shadow-2xl: 0 25px 50px -12px rgba(0, 0, 0, 0.25);
      --blur: blur(8px);
    }
    
    * { 
      box-sizing: border-box; 
      margin: 0; 
      padding: 0;
    }
    
    html, body {
      height: 100%;
      background: var(--bg);
      color: var(--text);
      font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
      font-feature-settings: 'cv02', 'cv03', 'cv04', 'cv11';
      -webkit-font-smoothing: antialiased;
      -moz-osx-font-smoothing: grayscale;
      line-height: 1.6;
      position: relative;
      overflow-x: hidden;
    }
    
    body::before {
      content: '';
      position: fixed;
      top: 0;
      left: 0;
      width: 100%;
      height: 100%;
      background: 
        linear-gradient(135deg, rgba(10, 10, 10, 0.85) 0%, rgba(26, 26, 26, 0.9) 100%),
        url('https://images.unsplash.com/photo-1606811841689-23dfddceeee3?ixlib=rb-4.0.3&ixid=M3wxMjA3fDB8MHxwaG90by1wYWdlfHx8fGVufDB8fHx8fA%3D%3D&auto=format&fit=crop&w=2070&q=80');
      background-size: cover;
      background-position: center;
      background-attachment: fixed;
      z-index: -1;
    }
    
    body::after {
      content: '';
      position: fixed;
      top: 0;
      left: 0;
      width: 100%;
      height: 100%;
      background: 
        radial-gradient(circle at 20% 80%, rgba(99, 102, 241, 0.1) 0%, transparent 50%),
        radial-gradient(circle at 80% 20%, rgba(139, 92, 246, 0.1) 0%, transparent 50%),
        radial-gradient(circle at 40% 40%, rgba(16, 185, 129, 0.05) 0%, transparent 50%);
      z-index: -1;
    }
    
    /* Ultra Modern Demo Page */
    header {
      padding: 32px 48px;
      background: rgba(17, 17, 17, 0.8);
      border-bottom: 1px solid rgba(42, 42, 42, 0.5);
      font-weight: 700;
      font-size: 1.75rem;
      letter-spacing: -0.025em;
      backdrop-filter: var(--blur);
      position: relative;
      overflow: hidden;
      text-align: center;
    }
    
    header::before {
      content: '';
      position: absolute;
      top: 0;
      left: 0;
      right: 0;
      height: 2px;
      background: var(--gradient-accent);
      opacity: 0.8;
    }
    
    main {
      padding: 80px 48px;
      max-width: 1000px;
      margin: 0 auto;
      text-align: center;
    }
    
    main p {
      color: var(--text-muted);
      font-size: 1.5rem;
      margin-bottom: 48px;
      font-weight: 400;
      line-height: 1.8;
      max-width: 600px;
      margin-left: auto;
      margin-right: auto;
    }
    
    main strong {
      color: var(--text);
      font-weight: 600;
      background: var(--gradient-accent);
      -webkit-background-clip: text;
      -webkit-text-fill-color: transparent;
      background-clip: text;
    }
    
    /* Welcome message styling */
    .welcome-message {
      background: rgba(17, 17, 17, 0.6);
      border: 1px solid rgba(42, 42, 42, 0.3);
      border-radius: 24px;
      padding: 40px;
      margin: 40px auto;
      max-width: 700px;
      backdrop-filter: var(--blur);
      box-shadow: var(--shadow-xl);
    }
    
    .welcome-message h2 {
      font-size: 2rem;
      font-weight: 700;
      margin-bottom: 20px;
      background: var(--gradient-accent);
      -webkit-background-clip: text;
      -webkit-text-fill-color: transparent;
      background-clip: text;
    }
    
    .welcome-message p {
      font-size: 1.2rem;
      color: var(--text-muted);
      line-height: 1.7;
      margin-bottom: 0;
    }
    
    /* Ultra Modern Chat Launcher */
    #xara-launcher {
      position: fixed;
      right: 24px;
      bottom: 24px;
      z-index: 9999;
      background: #ffffff;
      border: 1px solid #e5e7eb;
      border-radius: 20px;
      height: 64px;
      width: 64px;
      cursor: pointer;
      box-shadow: var(--shadow-2xl);
      display: flex;
      align-items: center;
      justify-content: center;
      overflow: hidden;
      transition: all 0.4s cubic-bezier(0.4, 0, 0.2, 1);
      backdrop-filter: var(--blur);
      pointer-events: auto !important;
    }
    
    #xara-launcher::before {
      content: '';
      position: absolute;
      top: 0;
      left: 0;
      right: 0;
      bottom: 0;
      background: var(--gradient-accent);
      opacity: 0;
      transition: opacity 0.3s ease;
      border-radius: 20px;
    }
    
    #xara-launcher:hover {
      transform: translateY(-2px) scale(1.05);
      box-shadow: 0 32px 64px -12px rgba(0, 0, 0, 0.15);
      border-color: var(--accent);
    }
    
    #xara-launcher:hover::before {
      opacity: 0.1;
    }
    
    #xara-launcher img {
      width: 40px;
      height: 40px;
      border-radius: 50%;
      position: relative;
      z-index: 1;
      transition: transform 0.3s ease;
      background: #ffffff;
      padding: 4px;
    }
    
    #xara-launcher:hover img {
      transform: scale(1.1);
    }
    
    /* Ultra Modern Chat Widget */
    #xara-chat {
      position: fixed;
      right: 24px;
      bottom: 100px;
      z-index: 9999;
      width: 400px;
      max-width: 95vw;
      height: 600px;
      max-height: 80vh;
      background: var(--gradient-card);
      border: 1px solid var(--line);
      border-radius: 24px;
      box-shadow: var(--shadow-2xl);
      display: none;
      overflow: hidden;
      backdrop-filter: var(--blur);
    }
    
    #xara-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 20px 24px;
      border-bottom: 1px solid var(--line);
      background: var(--gradient-card);
      font-weight: 600;
      font-size: 1.1rem;
      letter-spacing: -0.025em;
    }
    
    #xara-title {
      display: flex;
      align-items: center;
      gap: 12px;
    }
    
    #xara-title img {
      height: 24px;
      width: 24px;
      border-radius: 8px;
      border: 1px solid #e5e7eb;
      object-fit: cover;
      background: #ffffff;
      padding: 2px;
    }
    
    #xara-close {
      background: transparent;
      border: 0;
      color: var(--text-muted);
      font-size: 20px;
      cursor: pointer;
      width: 32px;
      height: 32px;
      border-radius: 8px;
      display: flex;
      align-items: center;
      justify-content: center;
      transition: all 0.2s ease;
    }
    
    #xara-close:hover {
      background: var(--card-hover);
      color: var(--text);
    }
    
    #xara-body {
      display: flex;
      flex-direction: column;
      height: calc(100% - 80px);
    }
    
    #xara-feed {
      flex: 1;
      overflow: auto;
      padding: 20px 24px;
      display: flex;
      flex-direction: column;
      gap: 16px;
    }
    
    .msg {
      display: flex;
      gap: 12px;
      max-width: 85%;
      animation: slideIn 0.3s ease-out;
    }
    
    @keyframes slideIn {
      from {
        opacity: 0;
        transform: translateY(10px);
      }
      to {
        opacity: 1;
        transform: translateY(0);
      }
    }
    
    .msg .avatar {
      height: 32px;
      width: 32px;
      border-radius: 50%;
      margin-top: 4px;
      border: 2px solid var(--line);
      flex-shrink: 0;
      overflow: hidden;
    }
    
    .msg.bot .avatar {
      border-color: #e5e7eb;
    }
    
    .msg.user .avatar {
      border-color: var(--accent);
    }
    
    .bubble {
      padding: 12px 16px;
      border-radius: 20px;
      line-height: 1.5;
      font-size: 15px;
      backdrop-filter: var(--blur);
    }
    
    .bot .bubble {
      background: var(--card);
      border: 1px solid var(--line);
      color: var(--text);
    }
    
    .user {
      align-self: flex-end;
    }
    
    .user .bubble {
      background: var(--gradient-accent);
      border: 1px solid var(--accent);
      color: #fff;
    }
    
    #xara-form {
      display: flex;
      gap: 12px;
      padding: 20px 24px;
      border-top: 1px solid var(--line);
      background: var(--gradient-card);
    }
    
    #xara-input {
      flex: 1;
      background: var(--card);
      border: 1px solid var(--line);
      border-radius: 24px;
      padding: 12px 20px;
      color: var(--text);
      font-size: 15px;
      outline: 0;
      transition: all 0.2s ease;
      backdrop-filter: var(--blur);
    }
    
    #xara-input:focus {
      border-color: var(--accent);
      box-shadow: 0 0 0 3px rgba(99, 102, 241, 0.1);
    }
    
    #xara-send {
      background: var(--gradient-accent);
      border: 0;
      border-radius: 20px 20px 20px 4px;
      width: 48px;
      height: 44px;
      color: #fff;
      cursor: pointer;
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 16px;
      transition: all 0.2s ease;
      box-shadow: var(--shadow-md);
      position: relative;
      overflow: hidden;
    }
    
    #xara-send::before {
      content: '';
      position: absolute;
      right: -2px;
      bottom: 0;
      width: 0;
      height: 0;
      border-left: 8px solid var(--accent);
      border-top: 8px solid transparent;
      border-bottom: 8px solid transparent;
    }
    
    #xara-send::after {
      content: '➤';
      font-size: 18px;
      font-weight: bold;
      position: relative;
      z-index: 1;
    }
    
    #mic {
      background: var(--gradient-accent);
      border: 0;
      border-radius: 50%;
      width: 44px;
      height: 44px;
      color: #fff;
      cursor: pointer;
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 16px;
      transition: all 0.2s ease;
      box-shadow: var(--shadow-md);
    }
    
    #xara-send:hover {
      transform: scale(1.05);
      box-shadow: var(--shadow-lg);
    }
    
    #xara-send:hover::after {
      transform: translateX(2px);
    }
    
    #mic:hover {
      transform: scale(1.05);
      box-shadow: var(--shadow-lg);
    }
    
    #mic.recording {
      background: var(--error);
      animation: pulse 1s infinite;
    }
    
    @keyframes pulse {
      0% { transform: scale(1); }
      50% { transform: scale(1.05); }
      100% { transform: scale(1); }
    }
    
    /* Typing dots animation */
    .typing-dots {
      display: flex;
      align-items: center;
      gap: 4px;
      padding: 12px 16px;
      background: var(--card);
      border: 1px solid var(--line);
      border-radius: 20px;
      margin: 16px 0;
      max-width: 85%;
    }
    
    .typing-dot {
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background: var(--text-muted);
      animation: typingDot 1.4s infinite ease-in-out;
    }
    
    .typing-dot:nth-child(1) {
      animation-delay: -0.32s;
    }
    
    .typing-dot:nth-child(2) {
      animation-delay: -0.16s;
    }
    
    .typing-dot:nth-child(3) {
      animation-delay: 0s;
    }
    
    @keyframes typingDot {
      0%, 80%, 100% {
        transform: scale(0.8);
        opacity: 0.5;
      }
      40% {
        transform: scale(1);
        opacity: 1;
      }
    }
    
    /* Scrollbar Styling */
    #xara-feed::-webkit-scrollbar {
      width: 6px;
    }
    
    #xara-feed::-webkit-scrollbar-track {
      background: transparent;
    }
    
    #xara-feed::-webkit-scrollbar-thumb {
      background: var(--line);
      border-radius: 3px;
    }
    
    #xara-feed::-webkit-scrollbar-thumb:hover {
      background: var(--text-muted);
    }
    
    /* Responsive Design */
    @media (max-width: 768px) {
      header {
        padding: 24px 32px;
        font-size: 1.5rem;
      }
      
      main {
        padding: 60px 32px;
      }
      
      .welcome-message {
        padding: 32px 24px;
        margin: 32px auto;
      }
      
      .welcome-message h2 {
        font-size: 1.75rem;
      }
      
      main p {
        font-size: 1.25rem;
      }
    }
    
    @media (max-width: 480px) {
      #xara-chat {
        right: 0;
        bottom: 0;
        width: 100%;
        height: 100%;
        border-radius: 0;
        max-height: 100vh;
      }
      
      main {
        padding: 40px 20px;
      }
      
      header {
        padding: 20px 24px;
        font-size: 1.25rem;
      }
      
      .welcome-message {
        padding: 24px 20px;
        margin: 24px auto;
      }
      
      .welcome-message h2 {
        font-size: 1.5rem;
      }
      
      main p {
        font-size: 1.1rem;
      }
    }
  </style>
</head>
<body>
  <header>Nova Naturopathic Integrative Clinic</header>
  <main>
    <div class="welcome-message">
      <h2>Welcome to Nova Naturopathic Integrative Clinic</h2>
      <p>Personalized naturopathic medicine, IV nutrient therapy, acupuncture, and advanced functional testing for Calgary families. Meet Xara, our AI-powered concierge, to simplify appointments, share clinic info, and keep your wellness plan on track.</p>
    </div>
    <p>Click the chat bubble at bottom-right to talk with <strong>Xara Wellness Concierge</strong> and see how we can support your health goals.</p>
  </main>

  <!-- Launcher button with a generic chat icon -->
  <button id="xara-launcher" title="Chat" onclick="showChat()"><img src="https://res.cloudinary.com/dgdcspjw6/image/upload/v1759636214/Untitled_design_39_a43luz.png" alt="Chat"/></button>

  <!-- Chat widget -->
  <div id="xara-chat" aria-live="polite">
    <div id="xara-header">
      <div id="xara-title">
        <img id="brandmark" src="https://res.cloudinary.com/dgdcspjw6/image/upload/v1759636214/Untitled_design_39_a43luz.png" alt="Nova Naturopathic Leafmark" style="width: 24px; height: 24px; border-radius: 4px; margin-right: 8px;"/>
        Xara Wellness Concierge
      </div>
      <button id="xara-close" title="Close" onclick="hideChat()">✕</button>
    </div>
    <div id="xara-body">
      <div id="xara-feed"></div>
      <form id="xara-form">
        <button type="button" id="mic" title="Hold to speak">🎤</button>
         <input id="xara-input" type="text" placeholder="Type your message or hold 🎤 to speak..."/>
        <button id="xara-send" type="submit" title="Send message"></button>
      </form>
    </div>
  </div>

  <audio id="voice" preload="auto"></audio>

<script>
console.log('Script starting...');

// Get elements
const modal = document.getElementById('xara-chat');
const feed = document.getElementById('xara-feed');
const form = document.getElementById('xara-form');
const input = document.getElementById('xara-input');
const micBtn = document.getElementById('mic');

// Session management
let sid = localStorage.getItem('xtn_session_id');
if(!sid){
  sid = crypto.randomUUID();
  localStorage.setItem('xtn_session_id', sid);
}

// Message rendering
function addMsg(role, html){
  const wrap = document.createElement('div');
  wrap.className = 'msg ' + (role==='bot'?'bot':'user');

  // Create avatar
  const avatar = document.createElement('div');
  avatar.className = 'avatar';
  
  if (role === 'bot') {
    // Agent avatar with logo
    avatar.innerHTML = '<img src="https://res.cloudinary.com/dgdcspjw6/image/upload/v1759636214/Untitled_design_39_a43luz.png" alt="Agent" style="width: 100%; height: 100%; border-radius: 50%; object-fit: cover; background: #ffffff; padding: 2px;"/>';
  } else {
    // User avatar with generic icon
    avatar.innerHTML = '<div style="width: 100%; height: 100%; border-radius: 50%; background: #6366f1; display: flex; align-items: center; justify-content: center; color: white; font-weight: 600; font-size: 14px;">👤</div>';
  }

  const bubble = document.createElement('div');
  bubble.className = 'bubble';
  
  // Enhanced formatting with line breaks and HTML support
  bubble.innerHTML = html.split('\\n').join('<br>');

  // For user messages, add avatar after bubble (right side)
  if (role === 'user') {
    wrap.appendChild(bubble);
    wrap.appendChild(avatar);
  } else {
    // For bot messages, add avatar before bubble (left side)
    wrap.appendChild(avatar);
    wrap.appendChild(bubble);
  }
  
  feed.appendChild(wrap);
  feed.scrollTop = feed.scrollHeight;
}

// Show typing dots
function showTypingDots() {
  const wrap = document.createElement('div');
  wrap.className = 'msg bot';
  wrap.id = 'typing-indicator';

  // Create avatar
  const avatar = document.createElement('div');
  avatar.className = 'avatar';
  avatar.innerHTML = '<img src="https://res.cloudinary.com/dgdcspjw6/image/upload/v1759636214/Untitled_design_39_a43luz.png" alt="Agent" style="width: 100%; height: 100%; border-radius: 50%; object-fit: cover; background: #ffffff; padding: 2px;"/>';

  // Create typing dots
  const typingDots = document.createElement('div');
  typingDots.className = 'typing-dots';
  typingDots.innerHTML = '<div class="typing-dot"></div><div class="typing-dot"></div><div class="typing-dot"></div>';

  wrap.appendChild(avatar);
  wrap.appendChild(typingDots);
  feed.appendChild(wrap);
  feed.scrollTop = feed.scrollHeight;
}

// Hide typing dots
function hideTypingDots() {
  const typingIndicator = document.getElementById('typing-indicator');
  if (typingIndicator) {
    typingIndicator.remove();
  }
}

// Chat functions
function showChat() {
  console.log('showChat called!');
  if (modal) {
    modal.style.display = 'block';
    if (input) {
      input.focus();
    }
    if(!feed.dataset.greeted){
      addMsg('bot', 'Hi! I\'m Nova, your AI assistant here to help you with booking appointments, rescheduling, or providing information about anything you\'d like. Please tell me, how can I help you today?');
      feed.dataset.greeted = '1';
    }
  }
}

function hideChat() {
  if (modal) {
    modal.style.display = 'none';
  }
}

// Make functions global
window.showChat = showChat;
window.hideChat = hideChat;

// Form submission
if (form) {
  form.addEventListener('submit', async (e)=>{
    e.preventDefault();
    const text = input.value.trim();
    if(!text) return;
    
    // Add user message
    addMsg('user', text);
    input.value = '';
    
    // Show typing dots
    showTypingDots();
    
    try {
      const r = await fetch('/chat', {
        method:'POST',
        headers:{'Content-Type':'application/x-www-form-urlencoded'},
        body:new URLSearchParams({session_id: sid, text})
      });
      const data = await r.json();
      
      // Hide typing dots and show response
      hideTypingDots();
      addMsg('bot', data.reply);
    } catch (error) {
      console.error('Error:', error);
      hideTypingDots();
      addMsg('bot', 'Sorry, there was an error. Please try again.');
    }
  });
}

// Speech-to-Text functionality
let isRecording = false;
let recognition = null;
let hasProcessedSpeech = false;
let speechTimeout = null;

// Initialize speech recognition
function initSpeechRecognition() {
  if ('webkitSpeechRecognition' in window || 'SpeechRecognition' in window) {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    recognition = new SpeechRecognition();
    
    recognition.continuous = false;
    recognition.interimResults = true;
    recognition.lang = 'en-US';
    recognition.maxAlternatives = 1;
    
    recognition.onstart = function() {
      isRecording = true;
      hasProcessedSpeech = false;
      micBtn.classList.add('recording');
      micBtn.innerHTML = '⏹️';
      console.log('Speech recognition started');
      
      // Set a timeout to stop recording after 10 seconds
      speechTimeout = setTimeout(() => {
        if (isRecording) {
          recognition.stop();
        }
      }, 10000);
    };
    
    recognition.onresult = function(event) {
      let finalTranscript = '';
      let interimTranscript = '';
      
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const transcript = event.results[i][0].transcript;
        if (event.results[i].isFinal) {
          finalTranscript += transcript;
        } else {
          interimTranscript += transcript;
        }
      }
      
      // Show interim results in input field
      if (interimTranscript) {
        input.value = interimTranscript;
      }
      
      // Process final transcript
      if (finalTranscript && !hasProcessedSpeech) {
        hasProcessedSpeech = true;
        input.value = finalTranscript.trim();
        
        // Auto-submit after a longer delay to prevent multiple submissions
        setTimeout(() => {
          if (input.value.trim() && !isRecording) {
            form.dispatchEvent(new Event('submit'));
          }
        }, 1500);
      }
    };
    
    recognition.onerror = function(event) {
      console.error('Speech recognition error:', event.error);
      isRecording = false;
      hasProcessedSpeech = false;
      micBtn.classList.remove('recording');
      micBtn.innerHTML = '🎤';
      
      // Clear timeout
      if (speechTimeout) {
        clearTimeout(speechTimeout);
        speechTimeout = null;
      }
      
      // Show user-friendly error message
      let errorMsg = 'Sorry, there was an error with speech recognition.';
      if (event.error === 'no-speech') {
        errorMsg = 'No speech detected. Please try again.';
      } else if (event.error === 'not-allowed') {
        errorMsg = 'Microphone access denied. Please allow microphone access.';
      } else if (event.error === 'network') {
        errorMsg = 'Network error. Please check your connection.';
      }
      
      // Temporarily show error in input field
      const originalPlaceholder = input.placeholder;
      input.placeholder = errorMsg;
      input.style.color = '#ef4444';
      setTimeout(() => {
        input.placeholder = originalPlaceholder;
        input.style.color = '';
      }, 3000);
    };
    
    recognition.onend = function() {
      isRecording = false;
      micBtn.classList.remove('recording');
      micBtn.innerHTML = '🎤';
      console.log('Speech recognition ended');
      
      // Clear timeout
      if (speechTimeout) {
        clearTimeout(speechTimeout);
        speechTimeout = null;
      }
      
      // If we have text and haven't processed it yet, submit it
      if (input.value.trim() && !hasProcessedSpeech) {
        hasProcessedSpeech = true;
        setTimeout(() => {
          if (input.value.trim()) {
            form.dispatchEvent(new Event('submit'));
          }
        }, 500);
      }
    };
  } else {
    // Hide mic button if speech recognition is not supported
    if (micBtn) {
      micBtn.style.display = 'none';
    }
  }
}

// Push-to-talk functionality
if (micBtn) {
  // Mouse events for desktop
  micBtn.addEventListener('mousedown', function() {
    if (!recognition) {
      initSpeechRecognition();
    }
    
    if (!isRecording) {
      try {
        hasProcessedSpeech = false;
        recognition.start();
      } catch (error) {
        console.error('Error starting speech recognition:', error);
        micBtn.innerHTML = '🎤';
        micBtn.classList.remove('recording');
      }
    }
  });
  
  micBtn.addEventListener('mouseup', function() {
    if (isRecording) {
      recognition.stop();
    }
  });
  
  micBtn.addEventListener('mouseleave', function() {
    if (isRecording) {
      recognition.stop();
    }
  });
  
  // Touch events for mobile
  micBtn.addEventListener('touchstart', function(e) {
    e.preventDefault();
    if (!recognition) {
      initSpeechRecognition();
    }
    
    if (!isRecording) {
      try {
        hasProcessedSpeech = false;
        recognition.start();
      } catch (error) {
        console.error('Error starting speech recognition:', error);
        micBtn.innerHTML = '🎤';
        micBtn.classList.remove('recording');
      }
    }
  });
  
  micBtn.addEventListener('touchend', function(e) {
    e.preventDefault();
    if (isRecording) {
      recognition.stop();
    }
  });
  
  // Click as fallback
  micBtn.addEventListener('click', function(e) {
    e.preventDefault();
    // This will be handled by mousedown/mouseup
  });
}

// Initialize speech recognition on page load
initSpeechRecognition();

console.log('Functions defined');
</script>
</body>
</html>
""")

# ------------- Diagnostics -------------
@app.get("/diag")
def diag():
    return {
        "use_llm": USE_LLM, 
        "has_key": bool(OPENAI_API_KEY), 
        "model": GPT_MODEL, 
        "branches": list(BRANCHES.keys()),
        "current_date": str(today()),
        "current_datetime": datetime.now().isoformat(),
        "timezone": str(datetime.now().astimezone().tzinfo)
    }

@app.get("/availability/{branch_id}/{doctor_id}")
def get_doctor_availability(branch_id: str, doctor_id: str, days: int = 7):
    """Get availability for a specific doctor over the next N days"""
    if branch_id not in BRANCHES or doctor_id not in DOCTORS:
        return {"error": "Invalid branch or doctor ID"}
    
    availability = []
    current_date = today()
    
    for i in range(days):
        check_date = current_date + timedelta(days=i)
        date_str = str(check_date)
        key = f"{branch_id}|{doctor_id}|{date_str}"
        
        if key in AVAIL:
            times = AVAIL[key]
            # Filter out past times for today
            if date_str == str(today()):
                current_time = now().time()
                future_times = []
                for time_str in times:
                    try:
                        slot_time = datetime.strptime(time_str, "%H:%M").time()
                        if slot_time > current_time:
                            future_times.append(time_str)
                    except:
                        future_times.append(time_str)
                times = future_times
            
            if times:  # Only include dates with available times
                availability.append({
                    "date": date_str,
                    "times": times,
                    "day_name": check_date.strftime("%A")
                })
    
    return {
        "branch": BRANCHES[branch_id]["name"],
        "doctor": DOCTORS[doctor_id]["name"],
        "specialty": DOCTORS[doctor_id]["specialty"],
        "availability": availability
    }

# ------------- Patient Status -------------
@app.post("/set-patient-status")
def set_patient_status(session_id: str = Form(...), patient_status: str = Form(...)):
    """Set patient status directly without sending a message to the agent"""
    s = get_session(session_id)
    if patient_status not in ["new", "returning"]:
        return JSONResponse({"error": "Invalid patient_status. Must be 'new' or 'returning'."}, status_code=400)
    
    s["profile"]["patient_status"] = patient_status
    
    # Set stage appropriately:
    # - If new, set stage to idle so they can proceed with booking
    # - If returning, set stage to idle so we can process their phone number when they send it
    s["stage"] = "idle"
    
    return JSONResponse({"success": True, "patient_status": patient_status})

# ------------- Chat orchestration -------------
@app.post("/chat")
def chat(session_id: str = Form(...), text: str = Form(...)):
    s = get_session(session_id)
    
    user = text.strip()

    # CRITICAL: Emergency detection takes ABSOLUTE precedence - check FIRST before anything else
    if emergency_detect(user):
        facts = ("If you're experiencing chest pain, trouble breathing, signs of stroke, a severe allergic reaction, "
                 "or any other medical emergency, please call 911 or go to the nearest ER/urgent care right away. "
                 "I can log a callback ticket once you're in a safe place.")
        return JSONResponse({"reply": llm_answer(user, s, facts=facts)})

    # CRITICAL: Booking flow MUST be handled immediately after emergency checks
    # This ensures any booking-related input (including service selections) is processed
    # by the structured booking flow BEFORE any other handlers or LLM fallbacks.
    book_result = handle_book_appointment_flow(s, user)
    if book_result is not None:
        return book_result

    # Run NLU early to understand user intent from natural language
    # This allows intelligent processing regardless of flow state
    nlu = llm_nlu(user, s)
    intent = nlu.get("intent", "smalltalk")
    
    # Check if input looks like a button value (exact matches, prefixed commands)
    # Button values are typically: service IDs, "book_*", "ask_about_*", "continue_booking", etc.
    is_likely_button_value = (
        user.startswith("book_") or 
        user.startswith("ask_about_") or 
        user in ["continue_booking", "ask_question", "ask_service_question", "parking_directions", "doc_pref_any"] or
        user in SERVICES or  # Direct service ID match
        user in SERVICE_GROUPS  # Direct group ID match
    )
    
    # Check if user is in booking flow and asking a question about the selected service
    # This allows context switching during booking
    book = s.get("book", {})
    if book.get("flow") == "book_appointment" and book.get("service_id"):
        # User has selected a service in booking flow - check if they're asking a question
        user_lower = user.lower().strip()
        is_question = any(word in user_lower for word in [
            "what", "how", "when", "where", "why", "tell me", "explain", "describe", 
            "difference", "different", "compare", "expect", "happens", "during", "about",
            "in this", "during this", "in the", "during the", "what happens in", "what happens during",
            "can you", "could you", "would you", "should i", "do i", "will i", "is it", "does it",
            "tell me about", "i want to know", "i'd like to know", "i'm curious", "help me understand",
            "what's", "what is", "what are", "how does", "how do", "how long", "how much",
            "what to expect", "what should i expect", "what can i expect", "what do you do",
            "what does it involve", "what does it do", "how does it work", "how is it done"
        ])
        
        # Also check if input is very short (likely a follow-up question)
        is_likely_followup = (
            len(user_lower.split()) <= 5 and 
            any(word in user_lower for word in ["this", "it", "that", "the", "service", "treatment", "session"])
        )
        
        # Don't treat booking commands as questions
        is_booking_command = any(cmd in user_lower for cmd in ["book", "schedule", "appointment", "reserve", "continue", "next", "yes", "no"])
        
        if (is_question or is_likely_followup) and not is_booking_command:
            # User is asking about the service - answer with context and allow them to continue booking
            service_id = book.get("service_id")
            booking_codes = book.get("booking_codes", [])
            primary_code = booking_codes[0] if booking_codes else service_id
            
            if primary_code and primary_code in SERVICES:
                # Store service in pending for context
                s.setdefault("pending", {})
                s["pending"]["service"] = primary_code
                service_data = SERVICES.get(primary_code, {})
                service_group = service_data.get("group", "")
                group_label = SERVICE_GROUPS.get(service_group, {}).get("label", "") if service_group else ""
                s["pending"]["current_service_context"] = {
                    "service_id": primary_code,
                    "label": service_display_label(primary_code),
                    "group": service_group,
                    "group_label": group_label
                }
                
                # Build service context for answer
                service_label = service_display_label(primary_code)
                facts_parts = [f"About {service_label}:"]
                if group_label:
                    facts_parts.append(f"This is part of our {group_label} services.")
                
                # Add service-specific information
                if service_group == "massage":
                    if "60" in primary_code:
                        facts_parts.append("A 60-minute therapeutic massage session focused on relieving muscle tension, reducing pain, and promoting relaxation. During the session, your therapist will work on specific areas of tension using various techniques tailored to your needs.")
                    elif "90" in primary_code:
                        facts_parts.append("A 90-minute extended therapeutic massage session for deeper work on chronic tension and comprehensive relaxation. The longer duration allows for more thorough treatment of multiple areas and deeper tissue work.")
                    else:
                        facts_parts.append("A therapeutic massage session designed to relieve muscle tension, reduce pain, and promote overall relaxation and wellness.")
                elif service_group == "acupuncture_tcm":
                    facts_parts.append("Traditional Chinese Medicine treatment using acupuncture and related techniques to restore balance and promote healing.")
                elif service_group == "naturopathic":
                    facts_parts.append("A comprehensive naturopathic consultation focused on identifying root causes and creating personalized treatment plans.")
                elif service_group == "osteopathic":
                    facts_parts.append("Hands-on manual therapy focused on improving mobility, correcting structural imbalances, and relieving pain.")
                else:
                    if service_data.get("description"):
                        facts_parts.append(service_data.get("description"))
                
                facts = "\n".join(facts_parts)
                hint = f"Answer their question about {service_label}. Reference the service details provided. After answering, remind them they can continue with the booking."
                
                # Add a suggestion to continue booking
                reply = llm_answer(user, s, facts=facts, hint=hint)
                suggestions = [
                    make_suggestion("Continue with booking", "continue_booking"),
                ]
                return build_response(reply, suggestions)
    
    # Handle reschedule next booking stage FIRST - before other handlers
    # This ensures context is maintained when user is in reschedule flow
    if s["stage"] == "reschedule_next_booking":
        reschedule_booking = s["pending"].get("reschedule_booking", {})
        if not reschedule_booking:
            s["stage"] = "idle"
            return JSONResponse({"reply": "I couldn't find the booking to reschedule. Let's start over."})
        
        # Parse the new date
        parsed_date = parse_date(user)
        if parsed_date:
            # Update the next booking date
            s["profile"]["next_booking"]["date"] = parsed_date
            s["pending"]["reschedule_booking"]["new_date"] = parsed_date
            
            # Ask for new time
            service_label = service_display_label(reschedule_booking.get("service", ""))
            date_formatted = format_date_readable(parsed_date)
            reply = f"Great! I've updated the date to {date_formatted} for your {service_label} appointment. What time would work best for you?"
            
            s["stage"] = "reschedule_next_booking_time"
            return build_response(reply)
        else:
            return JSONResponse({"reply": "I couldn't understand that date. Please provide a date like 'November 30' or '12/15/2024'."})
    
    # Handle reschedule next booking time stage
    if s["stage"] == "reschedule_next_booking_time":
        reschedule_booking = s["pending"].get("reschedule_booking", {})
        if not reschedule_booking:
            s["stage"] = "idle"
            return JSONResponse({"reply": "I couldn't find the booking to reschedule. Let's start over."})
        
        # Parse the new time
        parsed_time = parse_time(user)
        if not parsed_time:
            # Try 12-hour format
            try:
                time_text = user.strip().upper()
                if "AM" in time_text or "PM" in time_text:
                    time_part = time_text.replace("AM", "").replace("PM", "").strip()
                    if ":" in time_part:
                        hour_str, minute_str = time_part.split(":")
                        hour = int(hour_str)
                        minute = int(minute_str)
                        if "PM" in time_text and hour != 12:
                            hour += 12
                        elif "AM" in time_text and hour == 12:
                            hour = 0
                        parsed_time = f"{hour:02d}:{minute:02d}"
            except:
                pass
        
        if parsed_time:
            # Update the next booking time
            new_date = reschedule_booking.get("new_date", s["profile"]["next_booking"].get("date", ""))
            s["profile"]["next_booking"]["date"] = new_date
            s["profile"]["next_booking"]["time"] = parsed_time
            
            service_label = service_display_label(reschedule_booking.get("service", ""))
            date_formatted = format_date_readable(new_date)
            time_formatted = format_time_12h(parsed_time)
            
            reply = f"Perfect! I've rescheduled your {service_label} appointment to {date_formatted} at {time_formatted}. Your appointment has been updated successfully."
            
            # Reset stage
            s["stage"] = "idle"
            s["pending"].pop("reschedule_booking", None)
            
            suggestions = [
                make_suggestion("Book another appointment", "book"),
                make_suggestion("Ask a question", "ask_question"),
            ]
            return build_response(reply, suggestions)
        else:
            return JSONResponse({"reply": "I couldn't understand that time. Please provide a time like '10:00 AM' or '2:30 PM'."})
    
    # CRITICAL: Check if this is the "Explore Services" button click
    # If it's exactly "services" (button click), let handle_explore_services_flow handle it
    # This ensures the explore flow state is properly set up
    is_explore_services_button = user.lower().strip() == "services"
    
    # Only handle general text queries about services here, not button clicks
    # Button clicks should go to handle_explore_services_flow to set up the flow state
    if not is_explore_services_button:
        user_lower = user.lower().strip()
        is_general_services_query = any(phrase in user_lower for phrase in [
            "what services", "what services do you offer", "what do you offer",
            "service", "treatments", "what treatments", "offerings",
            "what services are available", "what services do you have",
            "show me services", "tell me about services", "what services can i",
            "what kind of services", "what types of services"
        ])
        
        # Only show groups if it's a general query (not asking about a specific service)
        # Check if user is asking about a specific service category or service
        is_specific_service_query = any(phrase in user_lower for phrase in [
            "massage", "acupuncture", "naturopathic", "osteopathic", "tcm",
            "therapeutic", "reflexology", "reiki", "cupping", "tuina"
        ])
        
        # Also check if user is already in explore flow - if so, let explore flow handle it
        is_in_explore_flow = s.get("explore", {}).get("flow") == "explore_services"
        
        if is_general_services_query and not is_specific_service_query and not is_in_explore_flow:
            # User is asking about services in general - always show 4 main groups
            # Use the exact same approach as booking flow to ensure consistency
            reply = "Sure — here are the main types of care we offer at Nova Clinic.\n\nWhich one would you like to explore?"
            # Explicitly create suggestions from SERVICE_GROUPS in the correct order
            suggestions = [
                make_suggestion(SERVICE_GROUPS["naturopathic"]["label"], "naturopathic"),
                make_suggestion(SERVICE_GROUPS["acupuncture_tcm"]["label"], "acupuncture_tcm"),
                make_suggestion(SERVICE_GROUPS["osteopathic"]["label"], "osteopathic"),
                make_suggestion(SERVICE_GROUPS["massage"]["label"], "massage"),
            ]
            return build_response(reply, suggestions)
    
    # Handle "Explore Services" flow - pass NLU result so it can detect intents
    explore_result = handle_explore_services_flow(s, user, nlu_result=nlu)
    if explore_result is not None:
        return explore_result
    
    # Handle parking/directions after booking confirmation
    if user.lower() in ["parking & directions", "parking_directions", "parking", "directions"]:
        bid = "ab_calgary"
        branch_info = BRANCHES.get(bid, {})
        facts = f"""Parking: {branch_info.get('parking', '')}

How to find us: {branch_info.get('how_to_reach', '')}

Anything else I can help you with today?"""
        return JSONResponse({"reply": llm_answer(user, s, facts=facts, hint="Provide parking and directions information, then ask if they need anything else.")})
    
    # Handle questions about what to bring to appointment (after booking)
    user_lower = user.lower()
    has_recent_booking = s.get("profile", {}).get("last_booking") is not None
    is_what_to_bring_question = any(phrase in user_lower for phrase in [
        "what to bring", "what should i bring", "what do i need to bring", "what do i bring",
        "bring anything", "need to bring", "have to bring", "should bring", "bring to appointment",
        "what to bring to appointment", "what should i bring to appointment", "what do i need to bring to appointment"
    ])
    
    if has_recent_booking and is_what_to_bring_question:
        reply = "Just bring a valid ID and your insurance details, rest we will take care of everything when you come in."
        return JSONResponse({"reply": reply})
    
    # Run NLU early to understand user intent from natural language
    # This allows the system to understand context regardless of flow state
    nlu = llm_nlu(user, s)
    intent = nlu.get("intent", "smalltalk")
    
    # Check if input looks like a button value (exact matches, prefixed commands)
    # Button values are typically: service IDs, "book_*", "ask_about_*", "continue_booking", etc.
    is_likely_button_value = (
        user.startswith("book_") or 
        user.startswith("ask_about_") or 
        user in ["continue_booking", "ask_question", "ask_service_question", "parking_directions"] or
        user in SERVICES or  # Direct service ID match
        user in SERVICE_GROUPS  # Direct group ID match
    )
    
    # Handle structured, button-driven service flows ONLY if it looks like a button value
    # CRITICAL: Skip if user is in booking flow - let booking flow handle service selections
    # Otherwise, process as natural language using NLU results
    is_in_booking_flow_check = s.get("book", {}).get("flow") == "book_appointment"
    if is_likely_button_value and not is_in_booking_flow_check:
        structured = handle_structured_service_flow(s, text)
        if structured is not None:
            return structured
    
    # Check if user has a service selected - if so, ALWAYS use service context
    # CRITICAL: Skip this check if user is in booking flow - let booking flow handle service selections
    # This check happens BEFORE NLU to ensure service context is always used
    # Also check if we're in "service_question" stage (user clicked "Ask a question")
    is_in_booking_flow_for_context = s.get("book", {}).get("flow") == "book_appointment"
    
    if not is_in_booking_flow_for_context:
        pending_service = s["pending"].get("service")
        service_context_data = s["pending"].get("current_service_context", {})
        is_service_question_stage = s.get("stage") == "service_question"
        is_question_flow = s.get("explore", {}).get("flow") == "question"
        
        if pending_service or service_context_data or is_service_question_stage or is_question_flow:
            # If a service is selected, assume the user is asking about it
            # This ensures context is maintained throughout the conversation
            # Check if this looks like a question about the service
            user_lower = user.lower().strip()
            is_question = any(word in user_lower for word in [
            "what", "how", "when", "where", "why", "tell me", "explain", "describe", 
            "difference", "different", "compare", "expect", "happens", "during", "about",
            "in this", "during this", "in the", "during the", "what happens in", "what happens during",
            "can you", "could you", "would you", "should i", "do i", "will i", "is it", "does it",
            "tell me about", "i want to know", "i'd like to know", "i'm curious", "help me understand",
            "what's", "what is", "what are", "how does", "how do", "how long", "how much",
            "what to expect", "what should i expect", "what can i expect", "what do you do",
            "what does it involve", "what does it do", "how does it work", "how is it done",
            "clarify", "more", "info", "information", "details", "detail"
        ])
        
        # Also check if the input is very short (likely a follow-up question)
        # or contains pronouns that might refer to the service
        is_likely_followup = (
            len(user_lower.split()) <= 5 and 
            any(word in user_lower for word in ["this", "it", "that", "the", "service", "treatment", "session"])
        )
        
        # CRITICAL: If user is in booking flow collecting details, DON'T intercept with service context
        # The booking flow handler should process phone numbers and names
        book = s.get("book", {})
        if book.get("flow") == "book_appointment" and book.get("stage") == "collect_details":
            # Let booking flow handle this - don't intercept
            pass
        else:
            # If user has a service selected, treat ANY input as potentially about that service
            # unless it's clearly a booking command or something else
            # If we're in service_question stage or question flow, ALWAYS treat as question about service
            is_booking_command = any(cmd in user_lower for cmd in ["book", "schedule", "appointment", "reserve"])
            is_clear_other_intent = any(cmd in user_lower for cmd in ["cancel", "reschedule", "directions", "parking", "location", "address"])
            
            # If it's a question, follow-up, in question stage/flow, or not a clear other intent, use service context
            if (is_question or is_likely_followup or is_service_question_stage or is_question_flow or not (is_booking_command or is_clear_other_intent)):
                # User has a service selected and is asking about it - answer with service context
                service_label = service_display_label(pending_service)
                service_data = SERVICES.get(pending_service, {})
                service_group = service_data.get("group", "")
                group_label = SERVICE_GROUPS.get(service_group, {}).get("label", "") if service_group else ""
                
                # Build comprehensive service context
                facts_parts = [f"About {service_label}:"]
                if group_label:
                    facts_parts.append(f"This is part of our {group_label} services.")
                
                # Add service-specific information
                if service_group == "massage":
                    if "60" in pending_service:
                        facts_parts.append("A 60-minute therapeutic massage session focused on relieving muscle tension, reducing pain, and promoting relaxation. During the session, your therapist will work on specific areas of tension using various techniques tailored to your needs.")
                    elif "90" in pending_service:
                        facts_parts.append("A 90-minute extended therapeutic massage session for deeper work on chronic tension and comprehensive relaxation. The longer duration allows for more thorough treatment of multiple areas and deeper tissue work.")
                    elif "reflexology" in pending_service:
                        facts_parts.append("A specialized foot and hand reflexology session that targets pressure points to promote overall wellness and relaxation.")
                    elif "reiki" in pending_service:
                        facts_parts.append("A gentle, energy-based massage combining therapeutic touch with Reiki healing techniques for deep relaxation and stress relief.")
                    elif "prenatal" in pending_service:
                        facts_parts.append("A safe, specialized massage designed for expectant mothers to relieve pregnancy-related discomfort and promote relaxation.")
                    else:
                        facts_parts.append("A therapeutic massage session designed to relieve muscle tension, reduce pain, and promote overall relaxation and wellness.")
                elif service_group == "acupuncture_tcm":
                    if "cupping" in pending_service:
                        facts_parts.append("Cupping therapy uses suction cups placed on the skin to improve circulation, relieve muscle tension, and promote healing.")
                    elif "tuina" in pending_service:
                        facts_parts.append("Tui Na is a therapeutic Chinese massage technique that uses rhythmic compression along energy channels to relieve pain, improve circulation, and restore balance.")
                    else:
                        facts_parts.append("Traditional Chinese Medicine treatment using acupuncture and related techniques to restore balance and promote healing.")
                elif service_group == "naturopathic":
                    facts_parts.append("A comprehensive naturopathic consultation focused on identifying root causes and creating personalized treatment plans.")
                elif service_group == "osteopathic":
                    facts_parts.append("Hands-on manual therapy focused on improving mobility, correcting structural imbalances, and relieving pain.")
                else:
                    if service_data.get("description"):
                        facts_parts.append(service_data.get("description"))
                    else:
                        facts_parts.append("This treatment is designed to support your health and wellness goals.")
                
                facts = "\n".join(facts_parts)
                hint = f"Answer their question about {service_label}. Reference the service details provided and explain what happens during the session. Make sure to mention the service name in your response."
                return JSONResponse({"reply": llm_answer(user, s, facts=facts, hint=hint)})
    
    # Handle reschedule next booking request - check for various ways user might ask
    user_lower = user.lower().strip()
    is_reschedule_request = (
        user_lower in ["reschedule your upcoming visit", "reschedule_next_booking", "reschedule upcoming", "reschedule next booking"] or
        (user_lower.startswith("reschedule") and ("appointment" in user_lower or "visit" in user_lower or "booking" in user_lower)) or
        ("reschedule" in user_lower and s["profile"].get("next_booking"))
    )
    
    if is_reschedule_request:
        next_booking = s["profile"].get("next_booking", {})
        if next_booking and next_booking.get("date") and next_booking.get("service"):
            # Store the booking to reschedule in pending
            s["pending"]["reschedule_booking"] = {
                "service": next_booking.get("service"),
                "date": next_booking.get("date"),
                "time": next_booking.get("time", ""),
                "doctor_id": next_booking.get("doctor_id", ""),
                "branch_id": next_booking.get("branch_id", "ab_calgary"),
            }
            service_label = service_display_label(next_booking.get("service", ""))
            date_formatted = format_date_readable(next_booking.get("date", ""))
            time_formatted = format_time_12h(next_booking.get("time", "")) if next_booking.get("time") else ""
            
            reply = f"I can help you reschedule your {service_label} appointment on {date_formatted}"
            if time_formatted:
                reply += f" at {time_formatted}"
            reply += ". What date would work better for you?"
            
            # Start reschedule flow
            s["stage"] = "reschedule_next_booking"
            return build_response(reply)
        else:
            return JSONResponse({"reply": "I don't see an upcoming appointment to reschedule. Would you like to book a new appointment instead?"})
    
    # Handle booking button clicks from service descriptions
    if user.startswith("book_") or user.lower() in ["book this service", "book", "schedule"]:
        # Check if we have a service in pending
        service_id = s["pending"].get("service")
        if not service_id and user.startswith("book_"):
            # Extract service_id from button value like "book_massage_therapeutic_60"
            potential_id = user.replace("book_", "")
            if potential_id in SERVICES:
                service_id = potential_id
                s["pending"]["service"] = service_id
        
        if service_id:
            # Start booking flow - ask for branch first if multiple branches
            label = service_display_label(service_id)
            s["pending"]["service"] = service_id
            
            # Get branch suggestions if multiple branches
            if len(BRANCHES) > 1:
                s["stage"] = "booking_branch"
                reply = f"Great! Let's book {label} for you. Which location would you prefer?"
                branch_suggestions = [make_suggestion(b["name"], b_id) for b_id, b in BRANCHES.items()]
                return build_response(reply, branch_suggestions)
            else:
                # Single branch - auto-select and move to doctor selection
                bid = next(iter(BRANCHES.keys()))
                s["pending"]["branch_id"] = bid
                s["stage"] = "booking_doctor"
                eligible = doctors_for_service(service_id, bid)
                if eligible:
                    s["pending"]["eligible_doctors"] = eligible
                    # Ask about doctor preference
                    if len(eligible) > 1:
                        facts, chunk = general_doctor_listing(s, eligible, hint="Help them choose a clinician or suggest 'no preference' for first available.")
                        reply = llm_answer(user, s, facts=facts, hint="Ask which doctor they prefer, or if they have no preference, we can book with the first available provider.")
                    else:
                        # Only one doctor available
                        doc = eligible[0]
                        facts = f"For {label}, {DOCTORS[doc]['name']} is available. Would you like to proceed with {DOCTORS[doc]['name']} or check other options?"
                        reply = llm_answer(user, s, facts=facts, hint="Confirm they're okay with this doctor or offer alternatives.")
                    return build_response(reply, doctor_suggestions(eligible) if len(eligible) > 1 else None)
                else:
                    return JSONResponse({"reply": llm_answer(user, s, facts="No eligible doctors at that branch.", hint="Offer another nearby branch or waitlist ticket.")})
    
    # Handle "Ask a question" button clicks
    if user.startswith("ask_about_") or user.lower() in ["ask a question", "ask about this service"]:
        service_id = s["pending"].get("service")
        if not service_id and user.startswith("ask_about_"):
            potential_id = user.replace("ask_about_", "")
            if potential_id in SERVICES:
                service_id = potential_id
        
        if service_id:
            # CRITICAL: Store the service in pending with full context
            s["pending"]["service"] = service_id
            service_data = SERVICES.get(service_id, {})
            service_group = service_data.get("group", "")
            group_label = SERVICE_GROUPS.get(service_group, {}).get("label", "") if service_group else ""
            s["pending"]["current_service_context"] = {
                "service_id": service_id,
                "label": service_display_label(service_id),
                "group": service_group,
                "group_label": group_label
            }
            
            # Set a stage to indicate we're waiting for a question
            s["stage"] = "service_question"
            
            label = service_display_label(service_id)
            reply = f"I'd be happy to answer any questions about {label}. What would you like to know?"
            return build_response(reply)
    is_first_turn = s.get("first_turn", False)
    if is_first_turn:
        s["first_turn"] = False

    # Emergency check already handled at the very beginning of chat() function - this is redundant but kept as safety

    # Detect health concerns or diagnosis requests - offer naturopathic consultation options
    if detect_health_concern_or_diagnosis_request(user):
        reply = ("I understand you're looking for help with your health concerns. "
                 "Our naturopathic doctors can help assess your situation and create a personalized treatment plan. "
                 "Here are some options to get started:")
        
        suggestions = [
            make_suggestion(
                "Free Meet & Greet - In Person (15 min)",
                "book_naturopathic_meet_greet_in_person"
            ),
            make_suggestion(
                "Meet and Greet - PHONE (15 min)",
                "book_naturopathic_meet_greet_phone"
            ),
            make_suggestion(
                "Initial Naturopathic Consult (75 min)",
                "book_naturopathic_initial"
            ),
        ]
        
        return build_response(reply, suggestions)

    # Handle "Ask another question" after booking confirmation
    if user.lower() in ["ask another question", "ask_question", "ask question"]:
        # User has completed a booking and wants to ask a question
        # Don't restart the conversation - just acknowledge and be ready to help
        reply = "Yes, I'm here to help. Please feel free to ask any question."
        return JSONResponse({"reply": reply})
    
    # CRITICAL: Skip static_info_reply for "services" button clicks - let explore flow handle it
    # Only use static_info_reply for actual text queries, not button clicks
    is_explore_services_button = user.lower().strip() == "services"
    if not is_explore_services_button:
        static_reply = static_info_reply(user)
        if static_reply:
            # For services text queries, return conversational message with category buttons
            if "services" in user.lower() or "service" in user.lower():
                reply = "Sure — here are the main types of care we offer at Nova Clinic.\n\nWhich one would you like to explore?"
                # Explicitly create suggestions from SERVICE_GROUPS in the correct order
                suggestions = [
                    make_suggestion(SERVICE_GROUPS["naturopathic"]["label"], "naturopathic"),
                    make_suggestion(SERVICE_GROUPS["acupuncture_tcm"]["label"], "acupuncture_tcm"),
                    make_suggestion(SERVICE_GROUPS["osteopathic"]["label"], "osteopathic"),
                    make_suggestion(SERVICE_GROUPS["massage"]["label"], "massage"),
                ]
                return build_response(reply, suggestions)
        return build_response(static_reply)

    # Continue service list chunking if the user asked for more options
    if s["pending"].get("service_menu") and wants_more_services(user):
        facts, cont_hint, chunk = continue_service_menu(s)
        if facts:
            # Return conversational message with more service buttons
            menu = s["pending"].get("service_menu", {})
            category = menu.get("category", "")
            if category and category in SERVICE_GROUPS:
                label = SERVICE_GROUPS[category]["label"]
                reply = f"Here are more options under {label}:"
            else:
                reply = "Here are more options:"
            suggestions = service_suggestions(chunk)
            return build_response(reply, suggestions if suggestions else None)
    
    # Continue doctor list chunking if the user asked for more clinicians
    if s["pending"].get("doctor_menu") and wants_more_doctors(user):
        facts, cont_hint, chunk = continue_doctor_menu(s)
        if facts:
            reply = llm_answer(
                user,
                s,
                facts=facts,
                hint=cont_hint or "Help them choose one of the listed clinicians (or 'no preference').",
            )
            suggestions = doctor_suggestions(chunk)
            return build_response(reply, suggestions if suggestions else None)

    if s["stage"] == "intro_patient_type":
        t = user.lower()
        if any(word in t for word in ["return", "existing", "been here", "back again"]):
            s["profile"]["patient_status"] = "returning"
            s["stage"] = "patient_returning_lookup"
            facts = "Perfect. To pull up your chart, what phone number do you use with the clinic?"
            return JSONResponse({"reply": llm_answer(
                user, s, facts=facts,
                hint="Warmly ask for the 10-digit phone number they use with the clinic so you can locate their record."
            )})
        if any(word in t for word in ["new", "first time", "first-time", "first timer"]):
            s["profile"]["patient_status"] = "new"
            s["stage"] = "idle"
            facts = "Welcome! Since this is your first visit, let me know what you're hoping to book or which concern you want help with."
            return JSONResponse({"reply": llm_answer(
                user, s, facts=facts,
                hint="Thank them for letting you know they're new and invite them to share what they need today before moving into bookings."
            )})
        facts = "Hi! I'm Nova, your AI assistant. I can help you with bookings, rescheduling, or any questions you might have. Before we get started — are you a new or returning patient?"
        return JSONResponse({"reply": facts})

    if s["stage"] == "patient_returning_lookup":
        phone_digits = normalize_phone(user)
        if len(phone_digits) < 10:
            facts = "I just need the full 10-digit phone number you book with (e.g., 4030001111) so I can find your chart."
            return JSONResponse({"reply": llm_answer(
                user, s, facts=facts,
                hint="Ask them to share the 10-digit phone number tied to their visits. Let them know it's only to pull their record."
            )})
        record = find_patient_by_phone(phone_digits)
        if not record:
            facts = "I couldn't find that number in our demo chart. Could you double-check it or share another phone number you might have used with us?"
            return JSONResponse({"reply": llm_answer(
                user, s, facts=facts,
                hint="Let them know the number didn't match and invite them to try another phone."
            )})
        facts = welcome_returning_patient(s, record)
        s["stage"] = "idle"
        return returning_patient_response(record)

    # Handle returning patient with phone number when status is already set via API
    if s["profile"].get("patient_status") == "returning" and s["stage"] == "idle":
        phone_digits = normalize_phone(user)
        if len(phone_digits) >= 10:
            record = find_patient_by_phone(phone_digits)
            if record:
                facts = welcome_returning_patient(s, record)
                s["stage"] = "idle"
                return returning_patient_response(record)
            else:
                facts = "I couldn't find that number in our demo chart. Could you double-check it or share another phone number you might have used with us?"
                return JSONResponse({"reply": llm_answer(
                    user, s, facts=facts,
                    hint="Let them know the number didn't match and invite them to try another phone."
                )})

    # Only check patient status if it's not already set (skip if already "new" or "returning")
    patient_status = s["profile"].get("patient_status", "")
    has_recent_booking = s.get("profile", {}).get("last_booking") is not None
    
    # Skip patient status check if it's already been set via API or previous interaction
    # OR if user has a recent booking (they've already completed the flow)
    if patient_status and patient_status in ["new", "returning"]:
        # Patient status is already set, skip this check
        pass
    elif has_recent_booking:
        # User has completed a booking - don't re-ask patient status
        pass
    elif s["stage"] == "idle":
        # Only check for patient status if stage is idle and status is not set
        t = user.lower()
        is_returning = any(word in t for word in ["return", "existing", "been here", "back again"])
        is_new = any(word in t for word in ["new", "first time", "first-time", "first timer"])
        if is_returning:
            s["profile"]["patient_status"] = "returning"
            phone_digits = normalize_phone(user)
            if len(phone_digits) >= 10:
                record = find_patient_by_phone(phone_digits)
                if record:
                    facts = welcome_returning_patient(s, record)
                    s["stage"] = "idle"
                    return returning_patient_response(record)
                facts = welcome_returning_patient(s, record)
                s["stage"] = "idle"
                return returning_patient_response(record)
                s["stage"] = "patient_returning_lookup"
                facts = "I couldn't find that number in our demo chart. Could you double-check it or share another phone number you might have used with us?"
                return JSONResponse({"reply": llm_answer(
                    user, s, facts=facts,
                    hint="Let them know the number didn't match and invite them to try another phone."
                )})
            s["stage"] = "patient_returning_lookup"
            facts = "Perfect. To pull up your chart, what phone number do you use with the clinic?"
            return JSONResponse({"reply": llm_answer(
                user, s, facts=facts,
                hint="Warmly ask for the 10-digit phone number they use with the clinic so you can locate their record."
            )})
        elif is_new:
            s["profile"]["patient_status"] = "new"
        elif not patient_status:
            # Only ask if patient status is truly not set
            s["stage"] = "intro_patient_type"
            facts = "Hi! I'm Nova, your AI assistant. I can help you with bookings, rescheduling, or any questions you might have. Before we get started — are you a new or returning patient?"
            return JSONResponse({"reply": facts})

    # Multi-turn states (booking flow)
    if s["stage"] == "booking_branch":
        bid = branch_by_name_or_state(user) or s["pending"].get("branch_id","")
        if not bid and len(BRANCHES) == 1:
            bid = next(iter(BRANCHES.keys()))
        if not bid:
            sole_listing = "\n".join(
                f"{i}. {info['name']} ({info['city']}, {info['state']})"
                for i, info in enumerate((BRANCHES[b] for b in BRANCHES), 1)
            )
            facts = f"""Here's our clinic info:

{sole_listing}

Let me know if that location works for you."""
            return JSONResponse({"reply": llm_answer(user, s, facts=facts, hint="Warmly confirm the Calgary clinic works for them.")})
        s["pending"]["branch_id"] = bid
        
        # Check if we already have a service selected (from service_info flow)
        if s["pending"].get("service"):
            # Service already selected, proceed to doctor selection
            svc = s["pending"]["service"]
            eligible = doctors_for_service(svc, bid)
            if not eligible:
                return JSONResponse({"reply": llm_answer(user, s, facts="No eligible doctors at that branch.", hint="Offer another branch or waitlist.")})
            s["pending"]["eligible_doctors"] = eligible
            s["stage"] = "booking_doctor"
            hint = "Ask which doctor they prefer (or 'no preference')."
            facts, chunk = doctor_listing_fact(s, svc, eligible, hint=hint)
            reply = llm_answer(user, s, facts=facts, hint=hint)
            return build_response(reply, doctor_suggestions(chunk))
        else:
            # No service selected yet, ask for category first
            s["stage"] = "booking_service"
            category_lines = category_listing_text()
            facts = f"""We offer a variety of services organized into these categories:

{category_lines}

Which category sounds right for you?"""
            reply = llm_answer(user, s, facts=facts, hint="Ask them to pick a category or name the exact treatment.")
            return build_response(reply, category_suggestions())

    if s["stage"] == "booking_service":
        # try to map to a known service key
        svc = ""
        for svc_id in SERVICES:
            if service_matches_text(svc_id, user):
                svc = svc_id
                break
        category = service_category_from_text(user) or s["pending"].get("service_category")
        if not svc:
            if category and category in SERVICE_GROUPS:
                s["pending"]["service_category"] = category
                facts, chunk = setup_service_menu(
                    s,
                    category,
                    "Which specific treatment should I book?",
                    "Help them pick one of the listed treatments from that category.",
                )
                reply = llm_answer(
                    user,
                    s,
                    facts=facts,
                    hint="Help them pick one of the listed treatments from that category.",
                )
                return build_response(reply, service_suggestions(chunk))
            category_lines = category_listing_text()
            facts = f"""No worries—here's how we organize our services:

{category_lines}

Which category sounds right for you?"""
            reply = llm_answer(user, s, facts=facts, hint="Guide them to choose a category first, then a treatment.")
            return build_response(reply, category_suggestions())
        s["pending"]["service"] = svc
        s["pending"].pop("service_menu", None)
        s["pending"].pop("service_category", None)
        s["pending"].pop("doctor_menu", None)
        # doctor if specified; else ask or pick eligible list
        bid = s["pending"]["branch_id"]
        eligible = doctors_for_service(svc, bid)
        if not eligible:
            return JSONResponse({"reply": llm_answer(user, s, facts="No eligible doctors at that branch.", hint="Offer another nearby branch or waitlist ticket.")})
        s["pending"]["eligible_doctors"] = eligible
        s["stage"] = "booking_doctor"
        hint = "Ask which doctor they prefer (or 'no preference')."
        facts, chunk = doctor_listing_fact(s, svc, eligible, hint=hint)
        reply = llm_answer(user, s, facts=facts, hint=hint)
        return build_response(reply, doctor_suggestions(chunk))

    if s["stage"] == "booking_doctor":
        # Safety check: ensure eligible_doctors exists
        if "eligible_doctors" not in s["pending"]:
            # Recalculate eligible doctors if missing
            svc = s["pending"].get("service")
            bid = s["pending"].get("branch_id")
            if svc and bid:
                eligible = doctors_for_service(svc, bid)
                if not eligible:
                    return JSONResponse({"reply": llm_answer(user, s, facts="No eligible doctors at that branch.", hint="Offer another nearby branch or waitlist ticket.")})
                s["pending"]["eligible_doctors"] = eligible
            else:
                return JSONResponse({"reply": llm_answer(user, s, hint="Let's start over with booking. Which branch and service do you need?")})
        
        pref = user.lower().strip()
        chosen = None
        if pref in ["no preference","any","either","no pref", "first available", "whoever is available", "doc_pref_any"]:
            # Find first available doctor by checking availability
            svc = s["pending"].get("service")
            bid = s["pending"].get("branch_id")
            today_s = str(today())
            best_doctor = None
            best_slot = None
            
            # Check each eligible doctor for earliest availability
            for doc_id in s["pending"]["eligible_doctors"]:
                nxt = nearest_slot_for(bid, doc_id, today_s)
                if nxt:
                    if not best_slot or nxt["date"] < best_slot["date"] or (nxt["date"] == best_slot["date"] and nxt["time"] < best_slot["time"]):
                        best_doctor = doc_id
                        best_slot = nxt
            
            if best_doctor:
                chosen = best_doctor
                s["pending"]["doctor_id"] = chosen
                # Show availability for the first available doctor
                doc_name = DOCTORS[chosen]["name"]
                svc_label = service_display_label(svc)
                facts = f"Great! I found {doc_name} has the earliest availability for {svc_label}. Their next opening is {best_slot['date']} at {format_time_12h(best_slot['time'])}. Would you like to book this time?"
                hint = "Confirm if they want to book this time, or ask if they'd like to see other available times."
                suggestions = [
                    make_suggestion(f"Book {format_time_12h(best_slot['time'])} on {best_slot['date']}", f"book_time_{best_slot['date']}_{best_slot['time']}"),
                    make_suggestion("See other times", "show_more_times"),
                ]
                return build_response(llm_answer(user, s, facts=facts, hint=hint), suggestions)
            else:
                # No availability found - use first doctor anyway and show waitlist option
                chosen = s["pending"]["eligible_doctors"][0]
                s["pending"]["doctor_id"] = chosen
                svc = s["pending"].get("service")
                bid = s["pending"].get("branch_id")
                doc_name = DOCTORS[chosen]["name"]
                svc_label = service_display_label(svc)
                facts = f"{doc_name} doesn't have any immediate openings for {svc_label}. Would you like me to add you to the waitlist, or would you prefer to check availability with another provider?"
                hint = "Offer waitlist or suggest checking with another doctor."
                suggestions = [
                    make_suggestion("Join waitlist", "join_waitlist"),
                    make_suggestion("Check other doctors", "check_other_doctors"),
                ]
                return build_response(llm_answer(user, s, facts=facts, hint=hint), suggestions)
        else:
            # try to match by last name or full
            for d in s["pending"]["eligible_doctors"]:
                if DOCTORS[d]["name"].lower().split()[-1] in pref or DOCTORS[d]["name"].lower() in pref:
                    chosen = d; break
        
        if not chosen:
            return JSONResponse({"reply": llm_answer(user, s, hint="If no preference, say 'no preference'; else name a doctor (e.g., Dr. Parker).")})
        
        s["pending"]["doctor_id"] = chosen
        s["pending"].pop("doctor_menu", None)
        
        # Show availability for the chosen doctor
        svc = s["pending"].get("service")
        bid = s["pending"].get("branch_id")
        doc_name = DOCTORS[chosen]["name"]
        svc_label = service_display_label(svc)
        today_s = str(today())
        
        # Find nearest available slot
        nxt = nearest_slot_for(bid, chosen, today_s)
        if nxt:
            facts = f"Perfect! {doc_name} is available for {svc_label}. Their next opening is {nxt['date']} at {format_time_12h(nxt['time'])}. Would you like to book this time, or would you prefer a different date?"
            hint = "Confirm if they want to book this time, or ask if they'd like a different date."
            suggestions = [
                make_suggestion(f"Book {format_time_12h(nxt['time'])} on {nxt['date']}", f"book_time_{nxt['date']}_{nxt['time']}"),
                make_suggestion("See other dates", "show_other_dates"),
            ]
            return build_response(llm_answer(user, s, facts=facts, hint=hint), suggestions)
        else:
            # No availability - offer waitlist
            facts = f"{doc_name} doesn't have any immediate openings for {svc_label}. Would you like me to add you to the waitlist, or would you prefer to check availability with another provider?"
            hint = "Offer waitlist or suggest checking with another doctor."
            suggestions = [
                make_suggestion("Join waitlist", "join_waitlist"),
                make_suggestion("Check other doctors", "check_other_doctors"),
            ]
            return build_response(llm_answer(user, s, facts=facts, hint=hint), suggestions)

    if s["stage"] == "booking_patient_status":
        t = user.lower()
        if "new" in t:
            s["profile"]["patient_status"] = "new"
        elif "return" in t or "existing" in t:
            s["profile"]["patient_status"] = "returning"
        else:
            return JSONResponse({"reply": llm_answer(user, s, hint="Please let me know if you’re a new or returning patient.")})
        # After capturing patient status, proceed to date
        s["stage"] = "booking_date"
        return JSONResponse({"reply": llm_answer(user, s, hint="Thanks! What date works for you?")})

    if s["stage"] == "booking_date":
        d = parse_date(user)
        if not d:
            return JSONResponse({"reply": llm_answer(user, s, facts=f"I couldn't understand the date '{user}'.", hint="Ask for a date in a clear format.")})
        if not within_rules(d):
            return JSONResponse({"reply": llm_answer(user, s, facts=f"We can only book future dates. Today is {today()}, so '{user}' is not available.", hint="Ask for a future date.")})
        s["pending"]["date"] = d
        bid, doc = s["pending"]["branch_id"], s["pending"]["doctor_id"]
        ss = slots(bid, doc, d)
        if not ss:
            nxt = nearest_slot_for(bid, doc, d)
            if nxt:
                return JSONResponse({"reply": llm_answer(
                    user, s,
                    facts=f"No slots on {d}. Nearest option: {nxt['date']} at {format_time_12h(nxt['time'])}.",
                    hint="Offer to book that time or pick another date."
                )})
            return JSONResponse({"reply": llm_answer(user, s, facts="No slots found soon.", hint="Offer waitlist ticket.")})
        s["stage"] = "booking_time"
        facts = f"Available times on {d} with {DOCTORS[doc]['name']}: {', '.join([format_time_12h(t) for t in ss])}"
        reply = llm_answer(user, s, facts=facts, hint="Ask the user to pick a time.")
        return build_response(reply, slot_suggestions(ss))

    if s["stage"] == "booking_time":
        t = parse_time(user)
        d = s["pending"].get("date")
        bid, doc = s["pending"]["branch_id"], s["pending"]["doctor_id"]
        available_slots = slots(bid, doc, d)
        if not t or t not in available_slots:
            facts = f"Available times on {d} with {DOCTORS[doc]['name']}: {', '.join([format_time_12h(t) for t in available_slots])}"
            reply = llm_answer(
                user,
                s,
                facts=facts,
                hint="Ask to choose one of the listed times.",
            )
            return build_response(reply, slot_suggestions(available_slots))
        s["pending"]["time"] = t
        # Check if we have name and phone in pending (provided in current message) or profile (stored info)
        name = (s["pending"].get("name") or s["profile"].get("name") or "").strip()
        phone = (s["pending"].get("phone") or s["profile"].get("phone") or "")
        # Normalize phone to ensure consistent format for comparison
        if phone:
            phone = normalize_phone(phone)
        # Check if we have valid name and phone (phone must be at least 10 digits)
        print(f"DEBUG: Booking check - Name: '{name}', Phone: '{phone}', Name length: {len(name) if name else 0}, Phone length: {len(phone) if phone else 0}")
        if name and phone and len(phone) >= 10:
            # Save to profile if they came from pending (for future use)
            if s["pending"].get("name"):
                s["profile"]["name"] = s["profile"]["name"] or name.strip()
            if s["pending"].get("phone"):
                # Normalize phone before saving
                pending_phone = normalize_phone(s["pending"].get("phone"))
                if pending_phone:
                    s["profile"]["phone"] = s["profile"]["phone"] or pending_phone
            # We have the info, proceed with booking directly
            bid, doc, d, t = s["pending"]["branch_id"], s["pending"]["doctor_id"], s["pending"]["date"], s["pending"]["time"]
            # consume slot
            key = f"{bid}|{doc}|{d}"
            if t in AVAIL.get(key, []):
                AVAIL[key].remove(t)
            booking_id = str(uuid.uuid4())[:8]
            BOOKINGS[booking_id] = {"id": booking_id, "branch_id": bid, "doctor_id": doc, "service": s["pending"]["service"],
                                    "date": d, "time": t, "name": name, "phone": phone, "created_at": datetime.utcnow().isoformat()}
            save_bookings()
            
            # Save booking details to profile for future reference
            s["profile"]["last_booking"] = {
                "id": booking_id,
                "branch_id": bid,
                "doctor_id": doc,
                "service": s["pending"]["service"],
                "date": d,
                "time": t
            }
            
            # Update preferences based on this booking
            if not s["profile"].get("preferred_branch"):
                s["profile"]["preferred_branch"] = BRANCHES[bid]["name"]
            if not s["profile"].get("preferred_doctor"):
                s["profile"]["preferred_doctor"] = DOCTORS[doc]["name"]
            
            # reset
            s["stage"] = "idle"; s["pending"] = {}
            ps = s["profile"].get("patient_status") or "patient"
            facts = f"""Appointment Confirmed! ✅
📅 Service: {service_display_label(BOOKINGS[booking_id]['service'])}
👨‍⚕️ Doctor: {DOCTORS[doc]['name']}
📅 Date: {d}
🕒 Time: {format_time_12h(t)}
📍 Location: {BRANCHES[bid]['name']}
👤 Patient Type: {ps}
🔖 Reference: {booking_id}"""
            hint = ("Restate each line from the FACTS block exactly as provided (service, doctor, date, time, location, reference) "
                    "before offering help with directions, parking, or changes.")
            return JSONResponse({"reply": llm_answer(user, s, facts=facts, hint=hint)})
        else:
            # Still need to collect
            s["stage"] = "booking_identity"
            svc_label = service_display_label(s["pending"]["service"])
            doc_label = DOCTORS[doc]["name"]
            branch_label = BRANCHES[bid]["name"]
            facts = (
                f"Almost done! I'm holding {svc_label} with {doc_label} at {branch_label} on {d} at {format_time_12h(t)}. "
                "I just need your name and phone number to finalize the booking."
            )
            hint = (
                "Ask for their name and phone number in the same reply. "
                "Do NOT say the appointment is booked yet; let them know you're holding the slot until their details arrive."
            )
            return JSONResponse({"reply": llm_answer(user, s, facts=facts, hint=hint)})

    if s["stage"] == "booking_identity":
        parts = [p.strip() for p in user.split(",")]
        if len(parts) < 2:
            return JSONResponse({"reply": llm_answer(user, s, hint="Format: Name, Phone (e.g., Jane Doe, 555-0101).")})
        name, phone = parts[0].strip(), parts[1]
        # Normalize phone number before saving
        phone_normalized = normalize_phone(phone)
        s["profile"]["name"] = s["profile"]["name"] or name
        s["profile"]["phone"] = s["profile"]["phone"] or phone_normalized
        bid, doc, d, t = s["pending"]["branch_id"], s["pending"]["doctor_id"], s["pending"]["date"], s["pending"]["time"]
        # consume slot
        key = f"{bid}|{doc}|{d}"
        AVAIL[key].remove(t)
        booking_id = str(uuid.uuid4())[:8]
        BOOKINGS[booking_id] = {"id": booking_id, "branch_id": bid, "doctor_id": doc, "service": s["pending"]["service"],
                                "date": d, "time": t, "name": name, "phone": phone, "created_at": datetime.utcnow().isoformat()}
        save_bookings()
        
        # Save booking details to profile for future reference
        s["profile"]["last_booking"] = {
            "id": booking_id,
            "branch_id": bid,
            "doctor_id": doc,
            "service": s["pending"]["service"],
            "date": d,
            "time": t
        }
        
        # Update preferences based on this booking
        if not s["profile"].get("preferred_branch"):
            s["profile"]["preferred_branch"] = BRANCHES[bid]["name"]
        if not s["profile"].get("preferred_doctor"):
            s["profile"]["preferred_doctor"] = DOCTORS[doc]["name"]
        
        # reset
        s["stage"] = "idle"; s["pending"] = {}
        ps = s["profile"].get("patient_status") or "patient"
        facts = f"""Appointment Confirmed! ✅
📅 Service: {service_display_label(BOOKINGS[booking_id]['service'])}
👨‍⚕️ Doctor: {DOCTORS[doc]['name']}
📅 Date: {d}
🕒 Time: {format_time_12h(t)}
📍 Location: {BRANCHES[bid]['name']}
👤 Patient Type: {ps}
🔖 Reference: {booking_id}"""
        hint = ("Restate each line from the FACTS block exactly as provided (service, doctor, date, time, location, reference) "
                "before offering help with directions, parking, or changes.")
        return JSONResponse({"reply": llm_answer(user, s, facts=facts, hint=hint)})

    # Reschedule/cancel states
    if s["stage"] == "reschedule_lookup":
        txt = user.strip()
        rec = None
        print(f"DEBUG: Reschedule lookup - User input: '{txt}', Profile name: {s['profile'].get('name', 'None')}, Profile phone: {s['profile'].get('phone', 'None')}")
        
        # 1) Try booking reference directly
        if re.fullmatch(r"[A-Za-z0-9]{8}", txt):
            rec = BOOKINGS.get(txt)
            if rec:
                s["pending"]["res_id"] = rec["id"]
                print(f"DEBUG: Found booking by reference: {rec['id']}")
        # 2) Try "Name, Phone" format
        if not rec and ("," in txt):
            parts = [p.strip() for p in txt.split(",")]
            if len(parts) >= 2:
                name, phone = parts[0].strip(), parts[1]
                # Normalize phone number before saving
                phone_normalized = normalize_phone(phone)
                print(f"DEBUG: Parsed name/phone from input: '{name}', '{phone}' -> normalized: '{phone_normalized}'")
                # Also store this in profile for future use
                s["profile"]["name"] = s["profile"]["name"] or name
                s["profile"]["phone"] = s["profile"]["phone"] or phone_normalized
                for b in BOOKINGS.values():
                    # Normalize booking phone for comparison
                    booking_phone = normalize_phone(b.get("phone", ""))
                    if b["name"].lower() == name.lower() and booking_phone == phone_normalized:
                        rec = b
                        s["pending"]["res_id"] = b["id"]
                        print(f"DEBUG: Found booking by parsed name/phone: {b['id']}")
                        break
        # 3) Try using existing profile info if available
        if not rec and s["profile"].get("name") and s["profile"].get("phone"):
            print(f"DEBUG: Using profile data to find booking")
            for b in BOOKINGS.values():
                if b["name"].lower() == s["profile"]["name"].lower() and b["phone"] == s["profile"]["phone"]:
                    rec = b
                    s["pending"]["res_id"] = b["id"]
                    print(f"DEBUG: Found booking by profile data: {b['id']}")
                    break
        if not rec:
            print("DEBUG: No booking found, asking for more info")
            return JSONResponse({"reply": llm_answer(user, s, hint="Please share your booking reference (8 chars) or your 'Name, Phone' to find your booking.")})
        s["stage"] = "reschedule_date"
        return JSONResponse({"reply": llm_answer(user, s, facts=f"Found your booking on {rec['date']} at {format_time_12h(rec['time'])} with {DOCTORS[rec['doctor_id']]['name']}.", hint="Share a new date.")})

    if s["stage"] == "reschedule_date":
        d = parse_date(user)
        if not d:
            return JSONResponse({"reply": llm_answer(user, s, facts=f"I couldn't understand the date '{user}'.", hint="Ask for a date in a clear format.")})
        if not within_rules(d):
            return JSONResponse({"reply": llm_answer(user, s, facts=f"We can only reschedule to future dates. Today is {today()}, so '{user}' is not available.", hint="Ask for a future date.")})
        rid = s["pending"]["res_id"]; rec = BOOKINGS[rid]
        bid, doc = rec["branch_id"], rec["doctor_id"]
        ss = slots(bid, doc, d)
        if not ss:
            nxt = nearest_slot_for(bid, doc, d)
            if nxt:
                return JSONResponse({"reply": llm_answer(user, s, facts=f"No slots on {d}. Nearest: {nxt['date']} at {format_time_12h(nxt['time'])}.", hint="Offer to take that slot.")})
            return JSONResponse({"reply": llm_answer(user, s, facts="No upcoming slots.", hint="Offer waitlist ticket.")})
        s["pending"]["new_date"] = d
        s["stage"] = "reschedule_time"
        facts = f"Available times on {d}: {', '.join([format_time_12h(t) for t in ss])}"
        reply = llm_answer(user, s, facts=facts, hint="Which time works?")
        return build_response(reply, slot_suggestions(ss))

    if s["stage"] == "reschedule_time":
        t = parse_time(user)
        rid = s["pending"]["res_id"]; rec = BOOKINGS[rid]
        bid, doc, d_old, t_old = rec["branch_id"], rec["doctor_id"], rec["date"], rec["time"]
        d_new = s["pending"]["new_date"]
        available_slots = slots(bid, doc, d_new)
        if not t or t not in available_slots:
            facts = f"Times on {d_new}: {', '.join([format_time_12h(t) for t in available_slots])}"
            reply = llm_answer(user, s, facts=facts, hint="Pick one listed time.")
            return build_response(reply, slot_suggestions(available_slots))
        # free old, take new
        AVAIL.setdefault(f"{bid}|{doc}|{d_old}", [])
        if t_old not in AVAIL[f"{bid}|{doc}|{d_old}"]:
            AVAIL[f"{bid}|{doc}|{d_old}"].append(t_old)
        AVAIL[f"{bid}|{doc}|{d_new}"].remove(t)
        rec["date"], rec["time"] = d_new, t
        save_bookings()
        s["stage"] = "idle"; s["pending"] = {}
        facts = f"""Appointment Rescheduled! ✅
📅 Service: {service_display_label(rec['service'])}
👨‍⚕️ Doctor: {DOCTORS[doc]['name']}
📅 New Date: {d_new}
🕒 New Time: {format_time_12h(t)}
📍 Location: {BRANCHES[bid]['name']}
🔖 Reference: {rid}"""
        hint = "Repeat each line from the FACTS block (service, doctor, new date/time, location, reference) before asking if anything else is needed."
        return JSONResponse({"reply": llm_answer(user, s, facts=facts, hint=hint)})

    if s["stage"] == "cancel_lookup":
        rid = user.strip()
        rec = BOOKINGS.get(rid)
        if not rec:
            return JSONResponse({"reply": llm_answer(user, s, hint="Please provide your booking reference (8 characters).")})
        # free the slot back
        AVAIL.setdefault(f"{rec['branch_id']}|{rec['doctor_id']}|{rec['date']}", [])
        if rec["time"] not in AVAIL[f"{rec['branch_id']}|{rec['doctor_id']}|{rec['date']}"]:
            AVAIL[f"{rec['branch_id']}|{rec['doctor_id']}|{rec['date']}"].append(rec["time"])
        del BOOKINGS[rid]
        save_bookings()
        s["stage"] = "idle"
        return JSONResponse({"reply": llm_answer(user, s, facts="Your appointment has been cancelled. Would you like to rebook or join the waitlist?")})

    # ---------------- New turn: NLU route ----------------
    # NLU already processed above at the beginning of chat() function (after emergency check)
    # Reuse nlu and intent variables that were already set to avoid duplicate processing

    # hydrate pending
    for k in ["branch_id","doctor_id","service","date","time","name","phone"]:
        if nlu.get(k): s["pending"][k] = nlu[k]
    
    # hydrate profile (persistent across session)
    if nlu.get("patient_status"):
        s["profile"]["patient_status"] = nlu["patient_status"]
    if nlu.get("name"):
        s["profile"]["name"] = s["profile"]["name"] or nlu["name"]
    if nlu.get("phone"):
        # Normalize phone number before saving
        phone_normalized = normalize_phone(nlu["phone"])
        if phone_normalized:
            s["profile"]["phone"] = s["profile"]["phone"] or phone_normalized
    if nlu.get("email"):
        s["profile"]["email"] = s["profile"]["email"] or nlu["email"]
    if nlu.get("preferred_branch"):
        s["profile"]["preferred_branch"] = s["profile"]["preferred_branch"] or nlu["preferred_branch"]
    if nlu.get("preferred_doctor"):
        s["profile"]["preferred_doctor"] = s["profile"]["preferred_doctor"] or nlu["preferred_doctor"]
    
    # Debug: Print profile status
    print(f"DEBUG: Profile data - Name: {s['profile'].get('name', 'None')}, Phone: {s['profile'].get('phone', 'None')}")

    # Greeter - skip server-side greeting since JavaScript handles initial greeting
    if intent == "greeting":
        # Just acknowledge the greeting without re-introducing
        return JSONResponse({"reply": llm_answer(user, s, hint="DO NOT introduce yourself. Just acknowledge their greeting and ask how you can help. You are already introduced.")})

    # Location / parking / directions
    if intent in ["location_info","parking_info","directions"]:
        bid = nlu.get("branch_id") or s["pending"].get("branch_id")
        if not bid:
            if len(BRANCHES) == 1:
                bid = next(iter(BRANCHES.keys()))
                s["pending"]["branch_id"] = bid
            else:
                branch_list = []
                for i, b in enumerate(BRANCHES, 1):
                    branch_info = BRANCHES[b]
                    branch_list.append(f"{i}. {branch_info['name']} ({branch_info['city']}, {branch_info['state']})")
                facts = f"""Here are our clinic locations:

{chr(10).join(branch_list)}

Which location would you like details for?"""
                return JSONResponse({"reply": llm_answer(user, s, facts=facts, hint="Respond naturally and warmly while asking which clinic they'd like info for.")})
        b = BRANCHES[bid]
        if intent == "location_info":
            # Format clinic details in a clean, organized way
            facts = f"""{b['name']}

📍 Address: {b['address']}

🚗 Parking: {b['parking']}

🚇 How to reach: {b['how_to_reach']}

🕒 Hours: {', '.join([f"{day.title()}: {hours}" for day, hours in b['hours'].items()])}"""
            return JSONResponse({"reply": llm_answer(user, s, facts=facts, hint="Present the clinic information naturally and warmly while preserving the exact formatting with emojis and line breaks. Sound like a helpful friend sharing information.")})
        elif intent == "parking_info":
            facts = f"""Parking Information for {b['name']}

🚗 {b['parking']}"""
            return JSONResponse({"reply": llm_answer(user, s, facts=facts, hint="Present the parking information naturally and warmly while preserving the exact formatting. Sound like a helpful friend sharing parking tips.")})
        else:
            facts = f"""Directions to {b['name']}

🚇 Public Transit: {b['how_to_reach']}

📍 Address: {b['address']}"""
            return JSONResponse({"reply": llm_answer(user, s, facts=facts, hint="Present the directions naturally and warmly while preserving the exact formatting. Sound like a helpful friend giving directions.")})

    # Doctor info
    if intent == "doctor_info":
        did = nlu.get("doctor_id")
        if not did:
            # list by branch if selected
            bid = nlu.get("branch_id") or s["pending"].get("branch_id")
            choices = [d for d in DOCTORS if (not bid or bid in DOCTORS[d]["branches"])]
            if not choices:
                return JSONResponse({"reply": llm_answer(user, s, facts="I don't have any clinicians available for that location.", hint="Offer to check another branch or take a message for the care team.")})
            hint = "Ask which doctor they'd like to learn more about or book with."
            facts, chunk = general_doctor_listing(s, choices, hint=hint)
            reply = llm_answer(user, s, facts=facts, hint=hint)
            return build_response(reply, doctor_suggestions(chunk))
        s["pending"].pop("doctor_menu", None)
        d = DOCTORS[did]
        facts = (f"{d['name']} — {d['specialty']}. {d['years_experience']} years’ experience. "
                 f"Education: {d['education']}. Treatments: " + ", ".join(service_display_label(t) for t in d["treatments"]))
        return JSONResponse({"reply": llm_answer(user, s, facts=facts)})

    if intent == "promotion_info":
        svc_context = nlu.get("service") or s["pending"].get("service") or (s["profile"].get("last_booking") or {}).get("service")
        offers = promotions_matching(user, svc_context)
        facts = format_promotion_facts(offers)
        return JSONResponse({"reply": llm_answer(
            user, s, facts=facts, hint="Share the promotions and invite them to mention which code they'd like to use when booking."
        )})

    if intent == "aftercare_info":
        svc_context = nlu.get("service") or s["pending"].get("service")
        last_service = (s["profile"].get("last_booking") or {}).get("service")
        entries = aftercare_matches(user, svc_context, last_service)
        facts = format_aftercare_facts(entries)
        hint = "Walk them through the aftercare guidance and offer to connect them with the clinic if any red flags pop up."
        return JSONResponse({"reply": llm_answer(user, s, facts=facts, hint=hint)})

    # Service info or availability query
    # CRITICAL: Skip this handler if user clicked "services" button - let explore flow handle it
    if intent in ["service_info","availability"] and user.lower().strip() != "services":
        # Prioritize pending service context over NLU detection for better context retention
        svc = s["pending"].get("service") or nlu.get("service")
        # Always check for category first - category buttons should be detected
        category = nlu.get("service_category") or s["pending"].get("service_category") or service_category_from_text(user)
        # If no category found yet, check if user text matches a category label directly
        if not category:
            for category_key, meta in SERVICE_GROUPS.items():
                if meta["label"].lower() == user.lower().strip() or user.lower().strip() == category_key.lower():
                    category = category_key
                    break
        
        # Check if this is an informational question (not a service selection request)
        is_question = any(word in user.lower() for word in [
            "what is", "what are", "what does", "what happens", "what happens in", "what happens during",
            "how does", "how is", "difference", "different", "compare", "explain", "tell me about", 
            "describe", "during", "what to expect", "what should i expect", "how long", "how much",
            "in this", "during this", "in the", "during the"
        ])
        
        # Handle questions about differences between services (e.g., 60 min vs 90 min)
        if is_question and ("difference" in user.lower() or "different" in user.lower() or "compare" in user.lower()):
            # Check if asking about 60 vs 90 min massage
            if "60" in user.lower() and "90" in user.lower() and ("massage" in user.lower() or category == "massage"):
                facts = """Therapeutic Massage - 60 vs 90 Minutes:

60-minute session:
• Focused treatment on specific areas of tension
• Ideal for regular maintenance or targeted relief
• Great for addressing 1-2 problem areas
• Perfect for busy schedules

90-minute session:
• Extended time for comprehensive full-body work
• Allows for deeper tissue work and more thorough treatment
• Can address multiple areas in one session
• Better for chronic tension or comprehensive relaxation
• More time for the therapist to work on deeper layers

Both sessions include:
• Assessment of your needs and areas of concern
• Customized techniques based on your preferences
• Professional therapeutic techniques to relieve tension
• Relaxation and stress relief

During either session, your therapist will:
• Check in about pressure and comfort
• Use techniques tailored to your needs
• Focus on areas you specify or areas they identify
• Ensure you're comfortable throughout"""
                hint = "Explain the differences clearly and help them choose which duration might work best for their needs."
                return JSONResponse({"reply": llm_answer(user, s, facts=facts, hint=hint)})
        
        # If it's a question about a specific service, answer it
        if svc and is_question:
            service_data = SERVICES.get(svc, {})
            label = service_display_label(svc)
            group = service_data.get("group", "")
            
            # Build informative answer about the service
            facts_parts = [f"About {label}:"]
            
            if group == "massage":
                if "60" in svc:
                    facts_parts.append("A 60-minute therapeutic massage session focused on relieving muscle tension, reducing pain, and promoting relaxation. During the session, your therapist will work on specific areas of tension using various techniques tailored to your needs.")
                elif "90" in svc:
                    facts_parts.append("A 90-minute extended therapeutic massage session for deeper work on chronic tension and comprehensive relaxation. The longer duration allows for more thorough treatment of multiple areas and deeper tissue work.")
                elif "reflexology" in svc:
                    facts_parts.append("A specialized foot and hand reflexology session that targets pressure points to promote overall wellness and relaxation. The therapist applies pressure to specific points on your feet and hands that correspond to different body systems.")
                elif "reiki" in svc:
                    facts_parts.append("A gentle, energy-based massage combining therapeutic touch with Reiki healing techniques for deep relaxation and stress relief. The session involves light touch and energy work to promote balance and healing.")
                elif "prenatal" in svc:
                    facts_parts.append("A safe, specialized massage designed for expectant mothers to relieve pregnancy-related discomfort and promote relaxation. The therapist uses techniques and positioning specifically adapted for pregnancy.")
                else:
                    facts_parts.append("A therapeutic massage session designed to relieve muscle tension, reduce pain, and promote overall relaxation and wellness.")
            elif group == "acupuncture_tcm":
                if "cupping" in svc:
                    facts_parts.append("Cupping therapy uses suction cups placed on the skin to improve circulation, relieve muscle tension, and promote healing. During the session, cups are placed on specific areas and may be left stationary or moved. It's often used alongside acupuncture for enhanced results.")
                elif "tuina" in svc:
                    facts_parts.append("Tui Na is a therapeutic Chinese massage technique that uses rhythmic compression along energy channels to relieve pain, improve circulation, and restore balance. The therapist uses various hand techniques to manipulate soft tissues and acupressure points.")
                else:
                    facts_parts.append("Traditional Chinese Medicine treatment using acupuncture and related techniques to restore balance and promote healing.")
            else:
                facts_parts.append("This treatment is designed to support your health and wellness goals.")
            
            # If asking about difference between services, provide comparison
            if "difference" in user.lower() or "different" in user.lower():
                if "60" in svc or "90" in svc:
                    # Compare 60 vs 90 min massage
                    facts_parts.append("\nThe main difference between 60-minute and 90-minute sessions:")
                    facts_parts.append("• 60-minute: Focused treatment on specific areas, ideal for regular maintenance or targeted relief")
                    facts_parts.append("• 90-minute: Extended session allowing for comprehensive full-body work, deeper tissue work, and more thorough treatment of multiple areas")
            
            facts = "\n".join(facts_parts)
            hint = f"Answer their question about {label} clearly. Reference the service details provided and explain what happens during the session. Invite them to book if interested."
            return JSONResponse({"reply": llm_answer(user, s, facts=facts, hint=hint)})
        
        if not svc:
            # If it's a question but no specific service, answer it using LLM with context
            if is_question and category:
                # Question about a category - provide general information
                group_label = SERVICE_GROUPS.get(category, {}).get("label", "")
                group_desc = SERVICE_GROUPS.get(category, {}).get("description", "")
                facts = f"{group_label}: {group_desc}" if group_desc else f"Information about {group_label} services."
                hint = "Answer their question about this category of services clearly and helpfully."
                return JSONResponse({"reply": llm_answer(user, s, facts=facts, hint=hint)})
            elif is_question:
                # General question - check if there's a pending service context first
                pending_svc = s["pending"].get("service")
                if pending_svc:
                    # There's a service selected - answer about that service
                    service_label = service_display_label(pending_svc)
                    service_data = SERVICES.get(pending_svc, {})
                    facts = f"Current service context: {service_label}"
                    if service_data.get("description"):
                        facts += f"\n{service_data.get('description')}"
                    hint = f"Answer their question about {service_label}. Reference the service context provided and explain what happens during the session."
                    return JSONResponse({"reply": llm_answer(user, s, facts=facts, hint=hint)})
                # No service context - general answer
                hint = "Answer their question helpfully. If they're asking about services, provide information about what we offer."
                return JSONResponse({"reply": llm_answer(user, s, hint=hint)})
            
            # Not a question - show service options
            if category and category in SERVICE_GROUPS:
                s["pending"]["service_category"] = category
                facts, chunk = setup_service_menu(
                    s,
                    category,
                    "Pick one you'd like details on.",
                    "Invite them to choose a specific treatment from that category.",
                )
                # Return conversational message with service buttons
                label = SERVICE_GROUPS[category]["label"]
                reply = f"Here are the services we offer under {label}:"
                return build_response(reply, service_suggestions(chunk))
            # Return conversational message with category buttons
            reply = "We provide multiple services at Nova Clinic. Here are the main categories:"
            return build_response(reply, category_suggestions())
        
        # Store the service in pending
        s["pending"]["service"] = svc
        s["pending"].pop("service_category", None)
        s["pending"].pop("service_menu", None)
        s["pending"].pop("doctor_menu", None)
        s["pending"].pop("doctor_menu", None)
        
        # Show service description and booking options before proceeding to booking
        service_data = SERVICES.get(svc, {})
        label = service_display_label(svc)
        group = service_data.get("group", "")
        group_label = SERVICE_GROUPS.get(group, {}).get("label", "") if group else ""
        
        # Build service-specific description
        description_parts = [label]
        
        # Add group context
        if group_label:
            description_parts.append(f"This is part of our {group_label} services.")
        
        # Add service-specific descriptions based on group
        if group == "massage":
            if "60" in svc:
                description_parts.append("A 60-minute therapeutic massage session focused on relieving muscle tension, reducing pain, and promoting relaxation.")
            elif "90" in svc:
                description_parts.append("A 90-minute extended therapeutic massage session for deeper work on chronic tension and comprehensive relaxation.")
            elif "reflexology" in svc:
                description_parts.append("A specialized foot and hand reflexology session that targets pressure points to promote overall wellness and relaxation.")
            elif "reiki" in svc:
                description_parts.append("A gentle, energy-based massage combining therapeutic touch with Reiki healing techniques for deep relaxation and stress relief.")
            elif "prenatal" in svc:
                description_parts.append("A safe, specialized massage designed for expectant mothers to relieve pregnancy-related discomfort and promote relaxation.")
            else:
                description_parts.append("A therapeutic massage session designed to relieve muscle tension, reduce pain, and promote overall relaxation and wellness.")
        elif group == "naturopathic":
            description_parts.append("A comprehensive naturopathic consultation focused on identifying root causes and creating personalized treatment plans.")
        elif group == "acupuncture_tcm":
            # Add specific descriptions for different TCM services
            if "cupping" in svc:
                description_parts.append("Cupping therapy uses suction cups placed on the skin to improve circulation, relieve muscle tension, and promote healing. It's often used alongside acupuncture for enhanced results.")
            elif "tuina" in svc:
                description_parts.append("Tui Na is a therapeutic Chinese massage technique that uses rhythmic compression along energy channels to relieve pain, improve circulation, and restore balance.")
            elif "auricular" in svc:
                description_parts.append("Auricular acupuncture focuses on the ear, using specific points to reset the body's systems and promote overall wellness.")
            elif "herbal" in svc:
                description_parts.append("TCM herbal consultation provides personalized herbal formulations based on your individual constitution and health goals.")
            elif "dietary" in svc:
                description_parts.append("TCM diet and lifestyle coaching helps you align your nutrition and daily habits with Traditional Chinese Medicine principles for optimal health.")
            elif "initial" in svc or "intake" in svc:
                description_parts.append("A comprehensive TCM intake session where we assess your health through traditional diagnostic methods and create a personalized treatment plan.")
            elif "follow" in svc:
                description_parts.append("A follow-up acupuncture session to continue your treatment plan and address ongoing health concerns.")
            else:
                description_parts.append("Traditional Chinese Medicine treatment using acupuncture and related techniques to restore balance and promote healing.")
        elif group == "osteopathic":
            description_parts.append("Hands-on manual therapy focused on improving mobility, correcting structural imbalances, and relieving pain.")
        else:
            description_parts.append("This treatment is designed to support your health and wellness goals.")
        
        description_parts.append("")
        description_parts.append("Would you like to book this service or ask a question about it?")
        
        reply = "\n".join(description_parts)
        
        suggestions = [
            make_suggestion("Book this service", f"book_{svc}"),
            make_suggestion("Ask a question", f"ask_about_{svc}"),
        ]
        
        return build_response(reply, suggestions)

    # "My bookings" by phone (and optional name)
    if intent == "my_bookings":
        phone = nlu.get("phone") or s["profile"].get("phone")
        name = nlu.get("name") or s["profile"].get("name")
        if not phone:
            return JSONResponse({"reply": llm_answer(user, s, hint="Sure—what phone number did you use for the booking?")})
        matches = [b for b in BOOKINGS.values() if b["phone"] == phone and (not name or b["name"].lower() == name.lower())]
        if not matches:
            return JSONResponse({"reply": llm_answer(user, s, facts="I couldn't find any bookings with that phone.", hint="Would you like to book or join the waitlist?")})
        # Format bookings in a clean, organized way
        booking_list = []
        for i, m in enumerate(matches[:3], 1):  # Show up to 3 bookings
            booking_list.append(f"""{i}. {m['date']} at {format_time_12h(m['time'])}
   👨‍⚕️ {DOCTORS[m['doctor_id']]['name']}
   📍 {BRANCHES[m['branch_id']]['name']}
   🔖 Ref: {m['id']}""")
        
        facts = f"""Here are your upcoming appointments:

{chr(10).join(booking_list)}

Need to make any changes? Just let me know which one!"""
        # Use LLM to make it conversational while preserving formatting
        return JSONResponse({"reply": llm_answer(user, s, facts=facts, hint="Respond naturally and warmly. Present the numbered list with each item on a separate line. Ask if they need to make any changes in a friendly, conversational way.")})

    # Book
    if intent == "book":
        # Check if branch_id is provided in current message or already in pending
        bid = nlu.get("branch_id") or s["pending"].get("branch_id")
        auto_branch_fact = ""
        if not bid:
            # Check if user has a preferred branch
            if s["profile"].get("preferred_branch"):
                preferred_bid = branch_by_name_or_state(s["profile"]["preferred_branch"])
                if preferred_bid:
                    s["pending"]["branch_id"] = preferred_bid
                    facts = f"Using your preferred location: {BRANCHES[preferred_bid]['name']}."
                    return JSONResponse({"reply": llm_answer(user, s, facts=facts, hint="Ask which service they need.")})
            if len(BRANCHES) == 1:
                bid = next(iter(BRANCHES.keys()))
                s["pending"]["branch_id"] = bid
                auto_branch_fact = f"All visits are hosted at {BRANCHES[bid]['name']} in Calgary."
            else:
                s["stage"] = "booking_branch"
                branch_list = []
                for i, b in enumerate(BRANCHES, 1):
                    branch_info = BRANCHES[b]
                    branch_list.append(f"{i}. {branch_info['name']} ({branch_info['city']}, {branch_info['state']})")
                facts = f"""Perfect! Here are our locations:

{chr(10).join(branch_list)}

Which one works best for you?"""
                return JSONResponse({"reply": llm_answer(user, s, facts=facts, hint="Respond naturally and warmly while asking which clinic works best.")})
        
        # Store the branch_id in pending
        s["pending"]["branch_id"] = bid
        
        # Check if service is provided in current message or already in pending
        svc = nlu.get("service") or s["pending"].get("service")
        category = nlu.get("service_category") or s["pending"].get("service_category") or service_category_from_text(user)
        if not svc:
            s["stage"] = "booking_service"
            preface = f"{auto_branch_fact}\n\n" if auto_branch_fact else ""
            if category and category in SERVICE_GROUPS:
                s["pending"]["service_category"] = category
                facts, chunk = setup_service_menu(
                    s,
                    category,
                    "Which treatment should we book?",
                    "Ask them to pick one treatment within that category before booking.",
                    prefix=preface,
                )
                reply = llm_answer(
                    user,
                    s,
                    facts=facts,
                    hint="Ask them to pick one treatment within that category before booking.",
                )
                return build_response(reply, service_suggestions(chunk))
            category_lines = category_listing_text()
            facts = f"""{preface}We offer a variety of services organized into these categories:

{category_lines}

Which category sounds right for you, or do you already know the exact treatment?"""
            reply = llm_answer(user, s, facts=facts, hint="Guide them to choose a category first, then a specific treatment.")
            return build_response(reply, category_suggestions())
        
        # Store the service in pending
        s["pending"]["service"] = svc
        s["pending"].pop("service_category", None)
        
        # Check if doctor_id is provided in current message or already in pending
        doc_id = nlu.get("doctor_id") or s["pending"].get("doctor_id")
        if not doc_id:
            s["stage"] = "booking_doctor"
            eligible = doctors_for_service(svc, bid)
            if not eligible:
                return JSONResponse({"reply": llm_answer(user, s, facts="No eligible doctors at that branch.", hint="Offer another branch or waitlist.")})
            
            # Check if user has a preferred doctor
            if s["profile"].get("preferred_doctor"):
                for doc_id in eligible:
                    if s["profile"]["preferred_doctor"].lower() in DOCTORS[doc_id]["name"].lower():
                        s["pending"]["doctor_id"] = doc_id
                        # Check if we already have name and phone in profile
                        has_name_phone = s["profile"].get("name") and s["profile"].get("phone")
                        profile_fact = ""
                        if has_name_phone:
                            profile_fact = f" Patient info on file: {s['profile']['name']}, {s['profile']['phone']}. Do NOT ask for name or phone."
                        facts = f"Using your preferred doctor: {DOCTORS[doc_id]['name']}.{profile_fact}"
                        return JSONResponse({"reply": llm_answer(user, s, facts=facts, hint="Ask for a date.")})
            
            hint = "Ask which doctor they prefer (or 'no preference')."
            facts, chunk = doctor_listing_fact(s, svc, eligible, hint=hint)
            reply = llm_answer(user, s, facts=facts, hint=hint)
            return build_response(reply, doctor_suggestions(chunk))
        
        # Store the doctor_id in pending
        s["pending"]["doctor_id"] = doc_id
        # Check if we already have name and phone in profile (for returning patients)
        has_name_phone = s["profile"].get("name") and s["profile"].get("phone")
        profile_fact = ""
        if has_name_phone:
            profile_fact = f"Patient info on file: {s['profile']['name']}, {s['profile']['phone']}. Do NOT ask for name or phone."
        if "date" not in s["pending"]:
            s["stage"] = "booking_date"
            facts = profile_fact if profile_fact else None
            return JSONResponse({"reply": llm_answer(user, s, facts=facts, hint="Ask for a date.")})
        if not within_rules(s["pending"]["date"]):
            s["stage"] = "booking_date"
            facts = f"Future dates only.{' ' + profile_fact if profile_fact else ''}"
            return JSONResponse({"reply": llm_answer(user, s, facts=facts, hint="Ask for a valid date.")})
        if "time" not in s["pending"]:
            bid, doc, d = s["pending"]["branch_id"], s["pending"]["doctor_id"], s["pending"]["date"]
            ss = slots(bid, doc, d)
            if not ss:
                nxt = nearest_slot_for(bid, doc, d)
                if nxt:
                    facts = f"No slots on {d}. Nearest: {nxt['date']} at {format_time_12h(nxt['time'])}.{' ' + profile_fact if profile_fact else ''}"
                    return JSONResponse({"reply": llm_answer(user, s, facts=facts, hint="Offer to take that time.")})
                facts = f"No slots found soon.{' ' + profile_fact if profile_fact else ''}"
                return JSONResponse({"reply": llm_answer(user, s, facts=facts, hint="Offer waitlist ticket.")})
            s["stage"] = "booking_time"
            facts = f"Times on {d}: {', '.join([format_time_12h(t) for t in ss])}"
            if profile_fact:
                facts += f"\n{profile_fact}"
            reply = llm_answer(user, s, facts=facts, hint="Pick one listed time.")
            return build_response(reply, slot_suggestions(ss))
        # Check if we have name and phone in pending (provided in current message) or profile (stored info)
        name = (s["pending"].get("name") or s["profile"].get("name") or "").strip()
        phone = (s["pending"].get("phone") or s["profile"].get("phone") or "")
        # Normalize phone to ensure consistent format for comparison
        if phone:
            phone = normalize_phone(phone)
        # Check if we have valid name and phone (phone must be at least 10 digits)
        if name and phone and len(phone) >= 10:
            # Save to profile if they came from pending (for future use)
            if s["pending"].get("name"):
                s["profile"]["name"] = s["profile"]["name"] or name.strip()
            if s["pending"].get("phone"):
                # Normalize phone before saving
                pending_phone = normalize_phone(s["pending"].get("phone"))
                if pending_phone:
                    s["profile"]["phone"] = s["profile"]["phone"] or pending_phone
            # We have the info, proceed with booking directly
            bid, doc, d, t = s["pending"]["branch_id"], s["pending"]["doctor_id"], s["pending"]["date"], s["pending"]["time"]
            # consume slot
            key = f"{bid}|{doc}|{d}"
            if t in AVAIL.get(key, []):
                AVAIL[key].remove(t)
            booking_id = str(uuid.uuid4())[:8]
            BOOKINGS[booking_id] = {"id": booking_id, "branch_id": bid, "doctor_id": doc, "service": s["pending"]["service"],
                                    "date": d, "time": t, "name": name, "phone": phone, "created_at": datetime.utcnow().isoformat()}
            save_bookings()
            
            # Save booking details to profile for future reference
            s["profile"]["last_booking"] = {
                "id": booking_id,
                "branch_id": bid,
                "doctor_id": doc,
                "service": s["pending"]["service"],
                "date": d,
                "time": t
            }
            
            # Update preferences based on this booking
            if not s["profile"].get("preferred_branch"):
                s["profile"]["preferred_branch"] = BRANCHES[bid]["name"]
            if not s["profile"].get("preferred_doctor"):
                s["profile"]["preferred_doctor"] = DOCTORS[doc]["name"]
            
            # reset
            s["stage"] = "idle"; s["pending"] = {}
            ps = s["profile"].get("patient_status") or "patient"
            facts = f"""Appointment Confirmed! ✅
📅 Service: {service_display_label(BOOKINGS[booking_id]['service'])}
👨‍⚕️ Doctor: {DOCTORS[doc]['name']}
📅 Date: {d}
🕒 Time: {format_time_12h(t)}
📍 Location: {BRANCHES[bid]['name']}
👤 Patient Type: {ps}
🔖 Reference: {booking_id}"""
            hint = ("Restate each line from the FACTS block exactly as provided (service, doctor, date, time, location, reference) "
                    "before offering help with directions, parking, or changes.")
            return JSONResponse({"reply": llm_answer(user, s, facts=facts, hint=hint)})
        if "name" not in s["pending"] or "phone" not in s["pending"]:
            s["stage"] = "booking_identity"
            return JSONResponse({"reply": llm_answer(user, s, hint="Please share your name and phone in one line (e.g., Jane Doe, 555-0101).")})
        # If they provided everything up front, jump straight to identity stage flow
        s["stage"] = "booking_identity"
        return JSONResponse({"reply": llm_answer(user, s, hint="Please confirm your name and phone (e.g., Jane Doe, 555-0101).")})

    # Reschedule / Cancel
    if intent == "reschedule":
        print(f"DEBUG: Reschedule request - Profile name: {s['profile'].get('name', 'None')}, Profile phone: {s['profile'].get('phone', 'None')}")
        # If we have profile info, try to find booking automatically
        if s["profile"].get("name") and s["profile"].get("phone"):
            print(f"DEBUG: Looking for booking with name: {s['profile']['name']}, phone: {s['profile']['phone']}")
            for b in BOOKINGS.values():
                print(f"DEBUG: Checking booking - name: {b['name']}, phone: {b['phone']}")
                if b["name"].lower() == s["profile"]["name"].lower() and b["phone"] == s["profile"]["phone"]:
                    print(f"DEBUG: Found matching booking: {b['id']}")
                    s["pending"]["res_id"] = b["id"]
                    s["stage"] = "reschedule_date"
                    return JSONResponse({"reply": llm_answer(user, s, facts=f"Found your booking on {b['date']} at {format_time_12h(b['time'])} with {DOCTORS[b['doctor_id']]['name']}.", hint="Share a new date.")})
        print("DEBUG: No profile data or no matching booking found, asking for lookup")
        s["stage"] = "reschedule_lookup"
        return JSONResponse({"reply": llm_answer(user, s, hint="Please share your booking reference (8 characters) or 'Name, Phone'.")})

    if intent == "cancel":
        # If we have profile info, try to find booking automatically
        if s["profile"].get("name") and s["profile"].get("phone"):
            for b in BOOKINGS.values():
                if b["name"].lower() == s["profile"]["name"].lower() and b["phone"] == s["profile"]["phone"]:
                    # free the slot back
                    AVAIL.setdefault(f"{b['branch_id']}|{b['doctor_id']}|{b['date']}", [])
                    if b["time"] not in AVAIL[f"{b['branch_id']}|{b['doctor_id']}|{b['date']}"]:
                        AVAIL[f"{b['branch_id']}|{b['doctor_id']}|{b['date']}"].append(b["time"])
                    del BOOKINGS[b["id"]]
                    save_bookings()
                    s["stage"] = "idle"
                    return JSONResponse({"reply": llm_answer(user, s, facts="Your appointment has been cancelled. Would you like to rebook or join the waitlist?")})
        s["stage"] = "cancel_lookup"
        return JSONResponse({"reply": llm_answer(user, s, hint="Please share your booking reference (8 characters).")})

    # Waitlist ticket
    if intent == "waitlist":
        ticket_id = str(uuid.uuid4())[:8]
        facts = f"I’ve created a waitlist ticket (ref {ticket_id}). We’ll text/call when a slot opens."
        return JSONResponse({"reply": llm_answer(user, s, facts=facts)})

    # Smalltalk / fallback
    # NOTE: Service context is now ALWAYS included in llm_answer() function automatically
    # So even if we fall through to here, the service context will be in the LLM call
    # But we can still add explicit handling for service-related questions
    pending_service = s["pending"].get("service")
    service_context_data = s["pending"].get("current_service_context", {})
    
    if pending_service or service_context_data:
        # User has a service selected - check if this is a question about it
        user_lower = user.lower().strip()
        is_question = any(word in user_lower for word in [
            "what", "how", "when", "where", "why", "tell me", "explain", "describe", 
            "difference", "different", "compare", "expect", "happens", "during", "about",
            "in this", "during this", "in the", "during the", "what happens in", "what happens during",
            "can you", "could you", "would you", "should i", "do i", "will i", "is it", "does it",
            "tell me about", "i want to know", "i'd like to know", "i'm curious", "help me understand"
        ])
        
        # Also check if the input is very short (likely a follow-up question)
        is_likely_followup = (
            len(user_lower.split()) <= 5 and 
            any(word in user_lower for word in ["this", "it", "that", "the", "service", "treatment", "session"])
        )
        
        if is_question or is_likely_followup:
            # Get service details for explicit context
            if service_context_data:
                service_label = service_context_data.get("label", service_display_label(pending_service) if pending_service else "")
                group_label = service_context_data.get("group_label", "")
            else:
                service_label = service_display_label(pending_service)
                service_data = SERVICES.get(pending_service, {})
                service_group = service_data.get("group", "")
                group_label = SERVICE_GROUPS.get(service_group, {}).get("label", "") if service_group else ""
            
            # Build service context facts
            service_context = f"IMPORTANT: The user is asking about {service_label}"
            if group_label:
                service_context += f" (part of {group_label})"
            
            # Get service description if available
            if pending_service:
                service_data = SERVICES.get(pending_service, {})
                if service_data.get("description"):
                    service_context += f"\nService description: {service_data.get('description')}"
            
            # Include service context in the answer with explicit hint
            facts = service_context
            hint = f"CRITICAL: The user has selected {service_label} and is asking about it. Answer their question specifically about this service. Reference the service by name in your response. Do NOT give generic replies - be specific to {service_label}."
            return JSONResponse({"reply": llm_answer(user, s, facts=facts, hint=hint)})
    
    # Before falling back, check if this might be a category that wasn't detected
    category = service_category_from_text(user)
    if category and category in SERVICE_GROUPS:
        s["pending"]["service_category"] = category
        facts, chunk = setup_service_menu(
            s,
            category,
            "Pick one you'd like details on.",
            "Invite them to choose a specific treatment from that category.",
        )
        label = SERVICE_GROUPS[category]["label"]
        reply = f"Here are the services we offer under {label}:"
        return build_response(reply, service_suggestions(chunk))
    
    # Proactively collect profile info early in conversation
    needs_profile = (not s["profile"].get("name")) or (not s["profile"].get("phone"))
    print(f"DEBUG: Smalltalk fallback - Needs profile: {needs_profile}, History length: {len(s.get('history', []))}")
    if needs_profile and len(s.get("history", [])) >= 2:
        return JSONResponse({"reply": llm_answer(user, s, hint="Happy to help! To make booking and rescheduling easier, may I have your name and a good phone number to reach you?")})
    return JSONResponse({"reply": llm_answer(user, s, hint="I can help with booking, rescheduling, locations, parking, or doctor info.")})


# -------------------------------------------------
# DEMO OVERRIDE: use simplified, clinic-aware app
# -------------------------------------------------
# For the controlled demo (buttons + NLU + emergency),
# we re-export the FastAPI app defined in demo_app.py.
# This ensures uvicorn app:app serves the simplified,
# robust demo behavior end to end.
try:
    from demo_app import app as _demo_app
    app = _demo_app
except ImportError:
    # If demo_app is missing for any reason, fall back
    # to the original complex app defined above.
    pass