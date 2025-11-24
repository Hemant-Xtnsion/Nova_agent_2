"""
Knowledge Base for Nova Clinic
Builds searchable knowledge from clinic data for question answering.
"""

from typing import Dict, List
from datetime import datetime
from data import (
    BRANCHES,
    SERVICE_GROUPS,
    SERVICES,
    AFTERCARE_LIBRARY,
    DOCTORS,
    BRANCH_SERVICE_DOCTORS,
    PROMOTIONAL_OFFERS,
    PROMOTION_KEYWORDS,
)


def build_knowledge_base() -> Dict[str, str]:
    """Build comprehensive knowledge base from clinic data."""
    
    kb = {}
    
    # ===== CLINIC POLICIES =====
    kb["pets_policy"] = (
        "We do not allow pets in the clinic, except for registered service animals. "
        "If you have a service animal, please let us know when booking so we can accommodate you."
    )
    
    kb["cancellation_policy"] = (
        "Please provide at least 24 hours notice for cancellations or rescheduling. "
        "You can call us directly or contact us through the patient portal. "
        "Late cancellations may be subject to a fee."
    )
    
    kb["insurance_policy"] = (
        "We accept most extended health insurance plans. Direct billing is available for many providers. "
        "Please bring your insurance card to your appointment. "
        "Contact us to confirm if we can direct bill your specific plan."
    )
    
    kb["payment_methods"] = (
        "We accept cash, debit, credit cards (Visa, Mastercard, Amex), and e-transfer. "
        "Payment is due at the time of service unless you have direct billing set up."
    )
    
    kb["first_visit"] = (
        "For your first visit, please arrive 10-15 minutes early to complete intake forms. "
        "Bring your health card, insurance information, and any recent lab results or medical records. "
        "Wear comfortable clothing."
    )
    
    # ===== BRANCH INFORMATION =====
    for branch_id, branch_data in BRANCHES.items():
        branch_name = branch_data.get("name", branch_id)
        
        # Parking
        parking = branch_data.get("parking", "")
        if parking:
            kb[f"parking_{branch_id}"] = parking
            kb["parking"] = parking  # Default parking info
        
        # Address
        address = branch_data.get("address", "")
        if address:
            kb[f"address_{branch_id}"] = f"Our address is: {address}"
            kb["address"] = f"Our address is: {address}"
        
        # How to reach
        how_to_reach = branch_data.get("how_to_reach", "")
        if how_to_reach:
            kb[f"directions_{branch_id}"] = how_to_reach
            kb["directions"] = how_to_reach
        
        # Hours
        hours = branch_data.get("hours", "")
        if hours:
            kb[f"hours_{branch_id}"] = f"Our hours are: {hours}"
            kb["hours"] = f"Our hours are: {hours}"
    
    # ===== SERVICE GROUP INFORMATION =====
    for group_id, group_data in SERVICE_GROUPS.items():
        label = group_data.get("label", group_id)
        description = group_data.get("description", "")
        
        if description:
            kb[f"service_group_{group_id}"] = f"{label}: {description}"
    
    # ===== INDIVIDUAL SERVICE INFORMATION =====
    for service_id, service_data in SERVICES.items():
        label = service_data.get("label", service_id)
        description = service_data.get("description", "")
        duration = service_data.get("duration_minutes", "")
        price = service_data.get("price", "")
        
        info_parts = [label]
        if description:
            info_parts.append(description)
        if duration:
            info_parts.append(f"Duration: {duration} minutes")
        if price:
            info_parts.append(f"Price: ${price}")
        
        kb[f"service_{service_id}"] = ". ".join(info_parts)
    
    # ===== AFTERCARE INFORMATION =====
    for aftercare_id, aftercare_data in AFTERCARE_LIBRARY.items():
        title = aftercare_data.get("title", aftercare_id)
        content = aftercare_data.get("content", "")
        
        if content:
            kb[f"aftercare_{aftercare_id}"] = f"{title}: {content}"
    
    # ===== TEAM / DOCTORS INFORMATION =====
    all_doctors = []
    for doc_id, doc_data in DOCTORS.items():
        name = doc_data.get("name", doc_id)
        bio = doc_data.get("bio", "")
        role = doc_data.get("role", "")
        
        doc_info = f"{name}"
        if role:
            doc_info += f" ({role})"
        if bio:
            doc_info += f": {bio}"
            
        kb[f"doctor_{doc_id}"] = doc_info
        all_doctors.append(doc_info)
        
    # General team summary
    if all_doctors:
        kb["team_summary"] = "Our team includes:\n" + "\n".join([f"• {d}" for d in all_doctors])

    # ===== GENERAL WHAT TO BRING =====
    kb["what_to_bring_naturopathic"] = (
        "For naturopathic appointments, bring any recent lab results, test results, or medical records. "
        "If you're taking supplements or medications, bring a list or the bottles. "
        "Wear comfortable clothing."
    )
    
    kb["what_to_bring_acupuncture"] = (
        "For acupuncture appointments, wear loose, comfortable clothing that allows access to arms, legs, and back. "
        "Avoid heavy meals right before your appointment."
    )
    
    kb["what_to_bring_massage"] = (
        "For massage appointments, wear comfortable clothing. "
        "You'll be covered with sheets during the massage, so you can undress to your comfort level."
    )
    
    kb["what_to_bring_osteopathic"] = (
        "For osteopathic appointments, wear loose, comfortable clothing (yoga pants, athletic wear, or similar). "
        "The practitioner will need to assess your movement, so clothes that allow flexibility are ideal."
    )
    
    # ===== PROMOTIONAL OFFERS =====
    today = datetime.now().date()
    active_promotions = []
    
    for offer in PROMOTIONAL_OFFERS:
        valid_from = offer.get("valid_from")
        valid_to = offer.get("valid_to")
        
        # Check if promotion is currently active
        is_active = True
        if valid_from:
            try:
                from_date = datetime.strptime(valid_from, "%Y-%m-%d").date()
                if today < from_date:
                    is_active = False
            except ValueError:
                pass
        
        if valid_to:
            try:
                to_date = datetime.strptime(valid_to, "%Y-%m-%d").date()
                if today > to_date:
                    is_active = False
            except ValueError:
                pass
        
        if is_active:
            active_promotions.append(offer)
    
    # Build promotion information
    if active_promotions:
        promo_parts = []
        for offer in active_promotions:
            code = offer.get("code", "")
            title = offer.get("title", "")
            description = offer.get("description", "")
            disclaimer = offer.get("disclaimer", "")
            cta = offer.get("cta", "")
            applies_to = offer.get("applies_to", [])
            
            promo_info = f"{title}"
            if code:
                promo_info += f" (Code: {code})"
            if description:
                promo_info += f"\n{description}"
            if applies_to:
                service_names = []
                for service_id in applies_to:
                    if service_id in SERVICES:
                        service_names.append(SERVICES[service_id].get("label", service_id))
                if service_names:
                    promo_info += f"\nApplies to: {', '.join(service_names)}"
            if disclaimer:
                promo_info += f"\nNote: {disclaimer}"
            if cta:
                promo_info += f"\nHow to use: {cta}"
            
            promo_parts.append(promo_info)
        
        kb["promotions"] = "\n\n".join(promo_parts)
        kb["current_promotions"] = kb["promotions"]  # Alias for easier matching
    else:
        kb["promotions"] = "We currently don't have any active promotions, but check back soon for special offers!"
        kb["current_promotions"] = kb["promotions"]
    
    return kb


def search_knowledge(question: str, knowledge_base: Dict[str, str]) -> str:
    """
    Search knowledge base for relevant information.
    
    Args:
        question: User's question (lowercase)
        knowledge_base: The knowledge base dictionary
    
    Returns:
        Relevant knowledge snippets combined
    """
    question_lower = question.lower()
    relevant_info = []
    
    # Define keyword mappings to knowledge base keys
    keyword_mappings = {
        "parking": ["parking"],
        "park": ["parking"],
        "where to park": ["parking"],
        
        "pet": ["pets_policy"],
        "dog": ["pets_policy"],
        "cat": ["pets_policy"],
        "animal": ["pets_policy"],
        
        "cancel": ["cancellation_policy"],
        "reschedule": ["cancellation_policy"],
        
        "insurance": ["insurance_policy"],
        "coverage": ["insurance_policy"],
        "direct billing": ["insurance_policy"],
        
        "payment": ["payment_methods"],
        "pay": ["payment_methods"],
        "cost": ["payment_methods"],
        
        "address": ["address"],
        "location": ["address"],
        "where are you": ["address"],
        
        "directions": ["directions", "parking"],
        "how to get": ["directions", "parking"],
        "how do i get": ["directions", "parking"],
        
        "hours": ["hours"],
        "open": ["hours"],
        "when are you open": ["hours"],
        
        "first visit": ["first_visit"],
        "first appointment": ["first_visit"],
        "new patient": ["first_visit"],
        
        "doctor": ["team_summary"],
        "dr": ["team_summary"],
        "dr.": ["team_summary"],
        "practitioner": ["team_summary"],
        "team": ["team_summary"],
        "staff": ["team_summary"],
        "who works": ["team_summary"],
        "specialist": ["team_summary"],
        
        "bring": ["what_to_bring_naturopathic", "what_to_bring_acupuncture", 
                  "what_to_bring_massage", "what_to_bring_osteopathic"],
        "what to bring": ["what_to_bring_naturopathic", "what_to_bring_acupuncture",
                          "what_to_bring_massage", "what_to_bring_osteopathic"],
        "prepare": ["what_to_bring_naturopathic", "what_to_bring_acupuncture",
                    "what_to_bring_massage", "what_to_bring_osteopathic"],
        
        "promotion": ["promotions", "current_promotions"],
        "promo": ["promotions", "current_promotions"],
        "promotions": ["promotions", "current_promotions"],
        "discount": ["promotions", "current_promotions"],
        "discounts": ["promotions", "current_promotions"],
        "deal": ["promotions", "current_promotions"],
        "deals": ["promotions", "current_promotions"],
        "offer": ["promotions", "current_promotions"],
        "offers": ["promotions", "current_promotions"],
        "special": ["promotions", "current_promotions"],
        "specials": ["promotions", "current_promotions"],
        "savings": ["promotions", "current_promotions"],
        "sale": ["promotions", "current_promotions"],
    }
    
    # Check for keyword matches
    matched_keys = set()
    for keyword, kb_keys in keyword_mappings.items():
        if keyword in question_lower:
            matched_keys.update(kb_keys)
    
    # Check for specific promotion codes and keywords
    for code, keywords in PROMOTION_KEYWORDS.items():
        for keyword in keywords:
            if keyword in question_lower:
                matched_keys.add("promotions")
                matched_keys.add("current_promotions")
                break
    
    # Also check for promotion codes directly
    for offer in PROMOTIONAL_OFFERS:
        code = offer.get("code", "").lower()
        if code and code in question_lower:
            matched_keys.add("promotions")
            matched_keys.add("current_promotions")
            break
    
    # Also check for service group mentions
    for group_id in ["naturopathic", "acupuncture", "massage", "osteopathic", "tcm"]:
        if group_id in question_lower:
            matched_keys.add(f"service_group_{group_id}")
            if "bring" in question_lower or "prepare" in question_lower:
                matched_keys.add(f"what_to_bring_{group_id}")
                
    # Check for doctor/practitioner names dynamically
    for doc_id, doc_data in DOCTORS.items():
        # Match full name or parts of name (e.g. "Ali", "Nurani", "Marisa")
        name = doc_data.get("name", "").lower()
        # Remove "dr." and punctuation for cleaner matching
        clean_name = name.replace("dr.", "").replace(",", "").strip()
        name_parts = clean_name.split()
        
        # Check if full name or any significant part (len > 2) is in question
        if clean_name in question_lower:
            matched_keys.add(f"doctor_{doc_id}")
        else:
            for part in name_parts:
                if len(part) > 2 and part in question_lower:
                    matched_keys.add(f"doctor_{doc_id}")
    
    # Collect relevant information
    for key in matched_keys:
        if key in knowledge_base:
            relevant_info.append(knowledge_base[key])
    
    # If no specific matches, return general clinic info
    if not relevant_info:
        general_info = []
        if "address" in knowledge_base:
            general_info.append(knowledge_base["address"])
        if "hours" in knowledge_base:
            general_info.append(knowledge_base["hours"])
        return "\n\n".join(general_info) if general_info else "General clinic information available."
    
    return "\n\n".join(relevant_info)


# Build the knowledge base on module import
KNOWLEDGE_BASE = build_knowledge_base()
