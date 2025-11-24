from datetime import datetime, timedelta
from typing import Dict, Any, List

# --------------------------
# Tenancy / policy constants
# --------------------------
TENANT_ID = "nova_naturopathic"
# DATE_CEILING removed - no booking date restrictions
EMERGENCY_KEYWORDS = [
    "chest pain",
    "difficulty breathing",
    "shortness of breath",
    "severe allergic reaction",
    "loss of consciousness",
    "stroke",
    "seizure",
    "uncontrolled bleeding",
]

# -------------------------------------
# Single-clinic data (Calgary, AB)
# -------------------------------------
# branch_id is key for routing/availability
BRANCHES: Dict[str, Dict[str, Any]] = {
    "ab_calgary": {
        "name": "Nova Naturopathic Integrative Clinic",
        "state": "AB",
        "city": "Calgary",
        "address": "6707 Elbow Dr SW #208, Calgary, AB T2V 0E4",
        "timezone": "America/Edmonton",
        "how_to_reach": "Located inside Britannia Crossing on Elbow Dr SW; Calgary Transit routes 3 and 20 stop steps away at 67 Ave SW. Roughly a 7-minute drive south of Chinook LRT.",
        "parking": "Complimentary surface parking is available in front of the building with overflow street parking along 67 Ave SW.",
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
        "description": "Root-cause primary care, IV nutrient therapy, regenerative injections, and in-depth functional testing reviews.",
    },
    "acupuncture_tcm": {
        "label": "Acupuncture & Traditional Chinese Medicine",
        "description": "Acupuncture, cupping, tui na, auricular protocols, herbal formulations, and TCM diet therapy.",
    },
    "osteopathic": {
        "label": "Osteopathic Manual Therapy",
        "description": "Hands-on structural assessments focused on mobility, asymmetry, and gentle corrective techniques.",
    },
    "massage": {
        "label": "Massage Therapy",
        "description": "Therapeutic massage, reflexology, reiki-infused sessions, and prenatal support.",
    },
}

SERVICES: Dict[str, Dict[str, Any]] = {
    # --- Naturopathic Medicine ---
    "naturopathic_initial": {
        "label": "Naturopathic Initial Visit (75 min)",
        "group": "naturopathic",
    },
    "naturopathic_follow_up": {
        "label": "Naturopathic Follow-Up (45 min)",
        "group": "naturopathic",
    },
    "naturopathic_iv_drip": {
        "label": "IV Nutrient Therapy",
        "group": "naturopathic",
    },
    "naturopathic_regenerative_injection": {
        "label": "Regenerative Injection Therapy",
        "group": "naturopathic",
    },
    "naturopathic_functional_review": {
        "label": "Functional Lab Testing Review",
        "group": "naturopathic",
    },
    "naturopathic_virtual": {
        "label": "Virtual Naturopathic Check-In",
        "group": "naturopathic",
    },
    "naturopathic_food_sensitivity": {
        "label": "Food Sensitivity Test Review",
        "group": "naturopathic",
    },
    "naturopathic_dutch_test": {
        "label": "DUTCH Hormone Test Review",
        "group": "naturopathic",
    },
    "naturopathic_micronutrient": {
        "label": "Cellular Micronutrient Test Review",
        "group": "naturopathic",
    },
    "naturopathic_sibo": {
        "label": "SIBO Breath Test Review",
        "group": "naturopathic",
    },
    "naturopathic_gi360": {
        "label": "GI-360 Gut Test Review",
        "group": "naturopathic",
    },
    "naturopathic_pathogen_panel": {
        "label": "Pathogen Associated Immunity Reactivity Review",
        "group": "naturopathic",
    },
    "naturopathic_cardiometabolic": {
        "label": "Cardiometabolic Profile Review",
        "group": "naturopathic",
    },
    "naturopathic_autoimmune": {
        "label": "Multiple Autoimmunity Test Review",
        "group": "naturopathic",
    },
    "naturopathic_gluten": {
        "label": "Comprehensive Gluten Test Review",
        "group": "naturopathic",
    },
    "naturopathic_mold": {
        "label": "Mold Toxin Test Review",
        "group": "naturopathic",
    },
    "naturopathic_env_toxins": {
        "label": "Environmental Toxin Test Review",
        "group": "naturopathic",
    },

    # --- Acupuncture / TCM ---
    "acupuncture_initial": {
        "label": "Acupuncture + TCM Intake (60 min)",
        "group": "acupuncture_tcm",
    },
    "acupuncture_follow_up": {
        "label": "Acupuncture Follow-Up (45 min)",
        "group": "acupuncture_tcm",
    },
    "acupuncture_auricular": {
        "label": "Auricular Acupuncture Reset",
        "group": "acupuncture_tcm",
    },
    "acupuncture_cupping": {
        "label": "Cupping Therapy Add-On",
        "group": "acupuncture_tcm",
    },
    "acupuncture_tuina": {
        "label": "Tui Na Therapeutic Massage",
        "group": "acupuncture_tcm",
    },
    "acupuncture_herbal": {
        "label": "TCM Herbal Consultation",
        "group": "acupuncture_tcm",
    },
    "acupuncture_dietary": {
        "label": "TCM Diet & Lifestyle Coaching",
        "group": "acupuncture_tcm",
    },

    # --- Osteopathic Manual Therapy ---
    "osteopathic_initial": {
        "label": "Osteopathic Manual Therapy Initial",
        "group": "osteopathic",
    },
    "osteopathic_follow_up": {
        "label": "Osteopathic Manual Therapy Follow-Up",
        "group": "osteopathic",
    },
    "osteopathic_motion_reset": {
        "label": "Motion & Alignment Reset Session",
        "group": "osteopathic",
    },

    # --- Massage Therapy ---
    "massage_therapeutic_60": {
        "label": "Therapeutic Massage (60 min)",
        "group": "massage",
    },
    "massage_therapeutic_90": {
        "label": "Therapeutic Massage (90 min)",
        "group": "massage",
    },
    "massage_reflexology": {
        "label": "Reflexology Session",
        "group": "massage",
    },
    "massage_reiki": {
        "label": "Reiki-Infused Massage",
        "group": "massage",
    },
    "massage_prenatal": {
        "label": "Prenatal / Perinatal Massage",
        "group": "massage",
    },
}

# -------------------------------------
# Aftercare / discharge instructions
# -------------------------------------
AFTERCARE_LIBRARY: Dict[str, Dict[str, Any]] = {
    "iv_nutrient_therapy": {
        "title": "IV Nutrient Therapy Aftercare",
        "applies_to": ["naturopathic_iv_drip", "naturopathic_regenerative_injection"],
        "summary": "Keep fluids up, eat a protein-rich snack, and take it easy for the rest of the day while the infusion finishes circulating.",
        "steps": [
            "Hydrate with 1–2 litres of water or herbal tea over the next 24 hours.",
            "Keep the dressing on your infusion site for at least 1 hour; avoid saunas or hot yoga the same day.",
            "Have a balanced snack (protein + complex carbs) within 60 minutes to stabilise blood sugar.",
        ],
        "red_flags": [
            "Persistent dizziness, fainting, or shortness of breath.",
            "Painful swelling, heat, or streaking at the IV site after 24 hours.",
            "Fever over 38.5°C / 101.3°F or chills.",
        ],
        "follow_up": "Mild fatigue is normal; if you feel worse the next day, email the clinic or book a quick nurse check-in.",
    },
    "acupuncture_reset": {
        "title": "Acupuncture & TCM Aftercare",
        "applies_to": ["acupuncture_initial", "acupuncture_follow_up", "acupuncture_auricular"],
        "summary": "Give your nervous system time to integrate the treatment—rest, keep warm, and avoid stimulants for the evening.",
        "steps": [
            "Sip warm water or ginger tea to support circulation.",
            "Avoid strenuous workouts, alcohol, or caffeine spikes for 12 hours.",
            "Light stretching or a short walk is encouraged if you feel sluggish.",
        ],
        "red_flags": [
            "Severe bruising larger than a loonie accompanied by burning pain.",
            "Dizziness lasting more than a few hours or new numbness in limbs.",
        ],
        "follow_up": "Schedule the next reset within 7–14 days to reinforce progress, or sooner if symptoms flare.",
    },
    "manual_therapy_reset": {
        "title": "Osteopathic Manual Therapy Aftercare",
        "applies_to": ["osteopathic_initial", "osteopathic_follow_up", "osteopathic_motion_reset"],
        "summary": "Expect lighter mobility and potentially mild soreness—support your fascia with gentle movement and hydration.",
        "steps": [
            "Walk for 10–15 minutes the same day to integrate alignment changes.",
            "Use a warm shower or light Epsom-salt soak that evening.",
            "Delay heavy lifting or high-impact workouts for at least 24 hours.",
        ],
        "red_flags": [
            "Sharp radiating pain down arms or legs.",
            "Loss of bladder or bowel control.",
            "Sudden severe headache or vision changes.",
        ],
        "follow_up": "Most patients book a follow-up within 2–3 weeks; your clinician can accelerate or extend this based on response.",
    },
    "prenatal_massage": {
        "title": "Prenatal Massage Aftercare",
        "applies_to": ["massage_prenatal", "massage_therapeutic_60"],
        "summary": "Focus on circulation support and mindful movement; mild soreness is normal for 24 hours.",
        "steps": [
            "Elevate feet for 10 minutes and hydrate with electrolytes.",
            "Gentle pelvic tilts or cat-cow stretches keep the low back loose.",
            "Avoid lying flat on your back for long periods if in 2nd/3rd trimester.",
        ],
        "red_flags": [
            "Regular uterine contractions or fluid leakage.",
            "New swelling in face/hands paired with headaches.",
        ],
        "follow_up": "Let your RMT know about any obstetric updates (e.g., placenta position, provider recommendations) before the next visit.",
    },
}

AFTERCARE_KEYWORDS: Dict[str, List[str]] = {
    "iv_nutrient_therapy": [
        "iv aftercare",
        "iv drip care",
        "infusion site",
        "post infusion",
        "iv therapy instructions",
    ],
    "acupuncture_reset": [
        "acupuncture aftercare",
        "cupping care",
        "tcm after",
        "needles post care",
    ],
    "manual_therapy_reset": [
        "osteopathic aftercare",
        "domp care",
        "manual therapy soreness",
        "alignment aftercare",
    ],
    "prenatal_massage": [
        "prenatal massage care",
        "pregnancy massage after",
        "rmt prenatal instructions",
    ],
}


# -------------------------------------
# Promotional & marketing metadata
# -------------------------------------
PROMOTIONAL_OFFERS: List[Dict[str, Any]] = [
    {
        "code": "NEWPATIENT25",
        "title": "New Patient Welcome – 25 CAD Credit",
        "description": "Applies to your first naturopathic intake or acupuncture reset booked before December 31.",
        "valid_from": "2025-01-01",
        "valid_to": "2025-12-31",
        "applies_to": ["naturopathic_initial", "acupuncture_initial"],
        "stackable": False,
        "disclaimer": "Credit is applied in-clinic at checkout and cannot be redeemed for supplement purchases.",
        "cta": "Mention the code when booking or add it to the notes field in the app.",
    },
    {
        "code": "IVBOOST10",
        "title": "IV Therapy Booster Pack",
        "description": "Save 10% when you pre-book any three IV Nutrient Therapy sessions within 90 days.",
        "valid_from": "2025-02-01",
        "valid_to": "2025-06-30",
        "applies_to": ["naturopathic_iv_drip"],
        "stackable": True,
        "disclaimer": "Cannot be combined with concierge memberships; packages are non-transferable.",
        "cta": "Ask the concierge to convert your single appointment into a 3-pack after your first drip.",
    },
    {
        "code": "RESETDUO15",
        "title": "Movement + Acupuncture Reset",
        "description": "Book an osteopathic follow-up and acupuncture session within the same week and get 15% off the acupuncture visit.",
        "valid_from": "2025-03-15",
        "valid_to": "2025-12-31",
        "applies_to": ["osteopathic_follow_up", "acupuncture_follow_up"],
        "stackable": False,
        "disclaimer": "Discount applies to the lower-priced service and is limited to one bundle per patient per month.",
        "cta": "Let us know you want the 'Reset Duo' bundle when coordinating the second appointment.",
    },
]

PROMOTION_KEYWORDS: Dict[str, List[str]] = {
    "NEWPATIENT25": ["new patient promo", "first visit discount", "welcome credit"],
    "IVBOOST10": ["iv promo", "drip package", "iv boost deal", "iv savings"],
    "RESETDUO15": ["bundle deal", "movement promo", "acupuncture discount", "combo offer"],
}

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
# Explicit per-branch, per-treatment doctor assignments (Nova Clinic)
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

# -------------------------------------
# Minimal "DB" for bookings
# -------------------------------------
SESSIONS: Dict[str, Dict[str, Any]] = {}
BOOKINGS: Dict[str, Dict[str, Any]] = {}  # id -> record

# --- lightweight persistence for demo ---
BOOKINGS_FILE = "bookings_demo.json"

def today() -> datetime.date:
    # Use server date; in production, convert to branch tz.
    return datetime.now().date()

def now() -> datetime:
    # Use server datetime; in production, convert to branch tz.
    return datetime.now()

# ---------------- Seed Availability ----------------
# Seed comprehensive availability for the next 30 days
def seed_availability():
    base_date = today()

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

    for i in range(30):
        target_date = base_date + timedelta(days=i)
        weekday = target_date.weekday()
        if weekday == 6:
            continue
        d = str(target_date)
        for doc_id, template in doctor_templates.items():
            slots_for_day = template.get(weekday)
            if slots_for_day:
                add_slot("ab_calgary", doc_id, d, slots_for_day.copy())

