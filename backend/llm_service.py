"""
LLM Service for Natural Conversation
Uses OpenAI GPT-4o-mini for intent classification, question answering, and entity extraction.
"""

import os
import json
import logging
from typing import Dict, Any, List, Optional
from openai import OpenAI

logger = logging.getLogger(__name__)


class LLMService:
    """Service for LLM-powered conversation understanding."""
    
    def __init__(self, api_key: Optional[str] = None):
        """Initialize OpenAI client."""
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        if not self.api_key:
            raise ValueError("OPENAI_API_KEY not found in environment")
        
        self.client = OpenAI(api_key=self.api_key)
        self.model = "gpt-4o-mini"
        logger.info(f"LLM Service initialized with model: {self.model}")
    
    def classify_intent(self, text: str, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Classify user intent with context awareness.
        
        Args:
            text: User's message
            context: Current conversation context (flow, booking step, booking state, etc.)
        
        Returns:
            {
                "intent": "question" | "booking_response" | "booking_request" | "booking_modification" | "chitchat",
                "confidence": 0.0-1.0,
                "reasoning": "explanation"
            }
        """
        flow = context.get("flow", "idle")
        booking_step = context.get("booking_step")
        booking = context.get("booking", {})
        last_booking = context.get("last_booking", {})
        
        # Build booking state summary
        booking_state_str = "None"
        if booking:
            booking_parts = []
            if booking.get("service"):
                booking_parts.append(f"Service: {booking.get('service')}")
            if booking.get("date"):
                booking_parts.append(f"Date: {booking.get('date')}")
            if booking.get("time"):
                booking_parts.append(f"Time: {booking.get('time')}")
            if booking.get("doctor"):
                booking_parts.append(f"Doctor: {booking.get('doctor')}")
            if booking_parts:
                booking_state_str = ", ".join(booking_parts)
        
        last_booking_str = "None"
        if last_booking:
            last_parts = []
            if last_booking.get("service"):
                last_parts.append(f"Service: {last_booking.get('service')}")
            if last_booking.get("date"):
                last_parts.append(f"Date: {last_booking.get('date')}")
            if last_booking.get("time"):
                last_parts.append(f"Time: {last_booking.get('time')}")
            if last_parts:
                last_booking_str = ", ".join(last_parts)
        
        system_prompt = """You are an intent classifier for Nova Clinic's booking assistant.

Your job is to determine what the user wants to do based on their message and conversation context.

CRITICAL DISTINCTIONS:
- "booking_modification": User wants to CHANGE a selection during an ACTIVE booking flow (e.g., "actually november 25 works", "change timing to 2 pm", "switch to 10am")
- "reschedule": User wants to change a COMPLETED booking (flow is "idle", not "booking")
- "booking_response": User is responding normally to a booking flow question (selecting from options)
- "booking_request": User wants to start a NEW booking (no active booking)

Intent types:
- "emergency": User describes a medical emergency (pain, bleeding, breathing issues, severe symptoms, etc.)
- "question": User is asking a question (about parking, policies, services, what to bring, etc.)
- "booking_response": User is responding to a booking flow question (selecting service, date, time, etc.) - NORMAL progression
- "booking_modification": User wants to CHANGE a selection during ACTIVE booking (e.g., "change time", "actually nov 25", "switch to 2pm")
- "booking_request": User wants to start or restart booking an appointment
- "reschedule": User wants to change a COMPLETED appointment (flow is "idle", has last_booking)
- "cancel": User wants to cancel an appointment or stop the booking process
- "chitchat": General conversation or greeting

Return ONLY a JSON object with this exact format:
{
    "intent": "emergency|question|booking_response|booking_modification|booking_request|reschedule|cancel|chitchat",
    "confidence": 0.0-1.0,
    "reasoning": "brief explanation"
}"""

        user_prompt = f"""User message: "{text}"

Current context:
- Flow: {flow}
- Booking step: {booking_step}
- Current booking state: {booking_state_str}
- Last completed booking: {last_booking_str}

Classify the intent. Pay special attention to whether this is a modification during active booking vs rescheduling a completed booking."""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                response_format={"type": "json_object"},
                temperature=0.3,
                max_tokens=150
            )
            
            result = json.loads(response.choices[0].message.content)
            logger.info(f"Intent classified: {result.get('intent')} (confidence: {result.get('confidence')})")
            return result
            
        except Exception as e:
            logger.error(f"Error classifying intent: {e}")
            # Fallback to safe default
            return {
                "intent": "chitchat",
                "confidence": 0.5,
                "reasoning": "Error in classification, defaulting to chitchat"
            }
    
    def generate_emergency_response(self, user_text: str) -> str:
        """
        Generate an empathetic emergency response.
        
        Args:
            user_text: The user's emergency message
        
        Returns:
            Empathetic advice to seek immediate care
        """
        system_prompt = """You are a helpful medical clinic assistant. The user is reporting a potential medical emergency.

Guidelines:
- Be empathetic but urgent.
- advise them to call 911 or go to the nearest emergency room immediately.
- Do NOT offer medical advice or diagnosis.
- Keep it short and clear.
- Use a calm, professional tone."""

        user_prompt = f"""User reported: "{user_text}"

Generate an emergency response."""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=0.7,
                max_tokens=150
            )
            
            return response.choices[0].message.content.strip()
            
        except Exception as e:
            logger.error(f"Error generating emergency response: {e}")
            return (
                "This sounds like a medical emergency. Please call 911 or go to your nearest "
                "emergency department immediately. We cannot provide emergency care here."
            )

    def answer_question(
        self, 
        question: str, 
        knowledge_base: str,
        context: Dict[str, Any]
    ) -> str:
        """
        Answer user questions using clinic knowledge and context.
        
        Args:
            question: User's question
            knowledge_base: Relevant clinic information
            context: Conversation context (booking info, etc.)
        
        Returns:
            Natural language answer
        """
        last_booking = context.get("last_booking", {})
        current_booking = context.get("booking", {})
        
        system_prompt = """You are Nova Clinic's professional assistant.

Guidelines:
- Answer ONLY what is asked. Do not volunteer extra information.
- Be extremely concise and professional.
- Use a human-like, direct tone.
- Do not be overly chatty or enthusiastic.
- If you don't know, simply say you don't have that information.

DO NOT make up information. Only use the provided clinic knowledge."""

        user_prompt = f"""Question: "{question}"

Clinic Information:
{knowledge_base}

Conversation Context:
- Last/Current Booking: {last_booking or current_booking}

Provide a helpful, natural answer."""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=0.7,
                max_tokens=300
            )
            
            answer = response.choices[0].message.content.strip()
            logger.info(f"Question answered: {question[:50]}...")
            return answer
            
        except Exception as e:
            logger.error(f"Error answering question: {e}")
            return (
                "I'm having trouble accessing that information right now. "
                "Please call us at the clinic or ask another question, and I'll do my best to help!"
            )
    
    def extract_booking_entities(
        self,
        text: str,
        step: str,
        available_options: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Extract booking information from natural language.
        
        Args:
            text: User's message
            step: Current booking step
            available_options: Available options for this step
        
        Returns:
            {
                "extracted_value": "...",
                "confidence": 0.0-1.0,
                "matched_option": "option_id" or None
            }
        """
        system_prompt = """You are an entity extractor for Nova Clinic's booking system.

Extract the relevant booking information from the user's message based on the current step.

Return ONLY a JSON object with this exact format:
{
    "extracted_value": "the value user mentioned or null",
    "confidence": 0.0-1.0,
    "matched_option": "matching option ID from available options or null"
}"""

        user_prompt = f"""Current booking step: {step}
User message: "{text}"

Available options:
{json.dumps(available_options, indent=2)}

Extract the booking information."""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                response_format={"type": "json_object"},
                temperature=0.2,
                max_tokens=150
            )
            
            result = json.loads(response.choices[0].message.content)
            logger.info(f"Entities extracted: {result}")
            return result
            
        except Exception as e:
            logger.error(f"Error extracting entities: {e}")
            return {
                "extracted_value": None,
                "confidence": 0.0,
                "matched_option": None
            }
    
    def generate_clarification(
        self,
        user_text: str,
        step: str,
        available_options: List[str]
    ) -> str:
        """
        Generate a natural clarification request when input is unclear.
        
        Args:
            user_text: What the user said
            step: Current booking step
            available_options: List of valid options
        
        Returns:
            Natural language clarification request
        """
        system_prompt = """You are Nova Clinic's booking assistant. Generate a friendly clarification request.

Be conversational and helpful. Acknowledge what they said if possible, then guide them to choose from the options."""

        user_prompt = f"""User said: "{user_text}"
Current step: {step}
Available options: {', '.join(available_options[:5])}

Generate a friendly clarification request."""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=0.8,
                max_tokens=100
            )
            
            return response.choices[0].message.content.strip()
            
        except Exception as e:
            logger.error(f"Error generating clarification: {e}")
            return f"I didn't quite catch that. Could you please choose from the options above?"
    
    def extract_name_and_phone(self, text: str) -> Dict[str, Optional[str]]:
        """
        Extract name and phone number from user input.
        
        Args:
            text: User's message that may contain name and/or phone
        
        Returns:
            {
                "name": "extracted name or None",
                "phone": "extracted phone digits or None"
            }
        """
        system_prompt = """You are an information extractor for Nova Clinic's booking system.

Extract the person's name and phone number from the user's message.

Rules:
- Extract the full name (first and last name if provided)
- Extract phone number as digits only (remove spaces, dashes, parentheses)
- Phone should be 10+ digits
- If name or phone is not found, return null for that field
- Be smart about parsing - users may say "my name is X" or "X my phone is Y" or just "X Y"

Return ONLY a JSON object with this exact format:
{
    "name": "Full Name or null",
    "phone": "1234567890 or null"
}"""

        user_prompt = f"""User message: "{text}"

Extract name and phone number."""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                response_format={"type": "json_object"},
                temperature=0.2,
                max_tokens=100
            )
            
            result = json.loads(response.choices[0].message.content)
            logger.info(f"Extracted name and phone: {result}")
            return result
            
        except Exception as e:
            logger.error(f"Error extracting name/phone: {e}")
            return {
                "name": None,
                "phone": None
            }
    
    def handle_cancellation(
        self,
        user_text: str,
        booking_context: Dict[str, Any]
    ) -> str:
        """
        Generate a context-aware cancellation confirmation.
        
        Args:
            user_text: User's cancellation request
            booking_context: Details about the booking being cancelled
        
        Returns:
            Natural language cancellation confirmation
        """
        system_prompt = """You are Nova Clinic's professional assistant handling appointment cancellations.

Guidelines:
- Be empathetic and understanding
- Confirm the cancellation clearly
- Mention the specific appointment details (service, date, time, practitioner if available)
- Keep it concise and professional
- Offer reassurance that they can rebook anytime
- Do NOT ask for reasons or be overly apologetic
- Use a warm but professional tone

Example good response:
"I've cancelled your Therapeutic Massage appointment with Dr. Smith on Nov 26 at 4:00 PM. If you'd like to rebook, just let me know!"
"""

        service = booking_context.get("service", "appointment")
        doctor = booking_context.get("doctor", "")
        date = booking_context.get("date", "")
        time = booking_context.get("time", "")
        
        context_parts = [f"Service: {service}"]
        if doctor and doctor != "any":
            context_parts.append(f"Practitioner: {doctor}")
        if date:
            context_parts.append(f"Date: {date}")
        if time:
            context_parts.append(f"Time: {time}")
        
        context_str = "\n".join(context_parts)

        user_prompt = f"""User said: "{user_text}"

Appointment to cancel:
{context_str}

Generate a cancellation confirmation message."""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=0.7,
                max_tokens=150
            )
            
            cancellation_msg = response.choices[0].message.content.strip()
            logger.info(f"Cancellation handled: {service} on {date}")
            return cancellation_msg
            
        except Exception as e:
            logger.error(f"Error generating cancellation response: {e}")
            # Fallback response
            parts = [f"I've cancelled your {service} appointment"]
            if date and time:
                parts.append(f"on {date} at {time}")
            elif date:
                parts.append(f"on {date}")
            parts.append(". If you'd like to rebook, just let me know!")
            return " ".join(parts)
    
    def extract_reschedule_info(
        self,
        user_text: str,
        last_booking: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Extract reschedule information from user's message.
        
        Args:
            user_text: User's reschedule request (e.g., "can you reschedule to 25 november at 4 pm")
            last_booking: Previous booking details if available
        
        Returns:
            {
                "date": "YYYY-MM-DD or None",
                "time": "HH:MM in 24-hour format or None",
                "service_preference": "same" | "different" | "unspecified",
                "extracted_date_text": "original date text from user",
                "extracted_time_text": "original time text from user",
                "confidence": 0.0-1.0
            }
        """
        system_prompt = """You are an information extractor for Nova Clinic's rescheduling system.

Extract reschedule information from the user's message:
1. Date mentioned (if any) - extract the date text as written by user
2. Time mentioned (if any) - extract the time text as written by user (e.g., "4 pm", "10am", "2:00 pm")
3. Service preference - does user want same service ("same", "keep", "same service") or different ("different", "change", "new")?

Return ONLY a JSON object with this exact format:
{
    "date": "YYYY-MM-DD in ISO format or null",
    "time": "HH:MM in 24-hour format or null",
    "service_preference": "same|different|unspecified",
    "extracted_date_text": "original date text from user message or null",
    "extracted_time_text": "original time text from user message or null",
    "confidence": 0.0-1.0
}

Important:
- If date is mentioned but you can't parse it exactly, set date to null but include extracted_date_text
- If time is mentioned, extract the time text (e.g., "4 pm", "10am") in extracted_time_text, and try to convert to HH:MM format in time field
- For service_preference, look for keywords like "same", "keep", "different", "change", "new service"
- If unclear, use "unspecified"
- Set confidence based on how clear the information is
- Examples:
  - "reschedule to 4 pm" -> time: "16:00", extracted_time_text: "4 pm"
  - "reschedule to nov 25 at 2 pm" -> date: "2025-11-25", time: "14:00", extracted_date_text: "nov 25", extracted_time_text: "2 pm"
  - "reschedule appointment to 10 am" -> time: "10:00", extracted_time_text: "10 am"
"""

        last_booking_str = "None"
        if last_booking:
            service_label = last_booking.get("service", "unknown")
            date = last_booking.get("date", "")
            time = last_booking.get("time", "")
            last_booking_str = f"Previous booking: {service_label} on {date} at {time}"

        user_prompt = f"""User message: "{user_text}"

{last_booking_str}

Extract reschedule information."""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                response_format={"type": "json_object"},
                temperature=0.2,
                max_tokens=200
            )
            
            result = json.loads(response.choices[0].message.content)
            
            # If we got extracted_time_text but not parsed time, try to extract it
            extracted_time_text = result.get("extracted_time_text")
            if extracted_time_text and not result.get("time"):
                try:
                    parsed_time = self.extract_time_from_text(extracted_time_text)
                    if parsed_time:
                        result["time"] = parsed_time
                        logger.info(f"Parsed time from extracted_time_text: {extracted_time_text} -> {parsed_time}")
                except Exception as e:
                    logger.error(f"Error parsing extracted time text: {e}")
            
            logger.info(f"Reschedule info extracted: {result}")
            return result
            
        except Exception as e:
            logger.error(f"Error extracting reschedule info: {e}")
            return {
                "date": None,
                "time": None,
                "service_preference": "unspecified",
                "extracted_date_text": None,
                "extracted_time_text": None,
                "confidence": 0.0
            }
    
    def parse_natural_date(
        self,
        date_text: str,
        reference_date: Optional[str] = None
    ) -> Optional[str]:
        """
        Parse natural language date to ISO format (YYYY-MM-DD).
        
        Args:
            date_text: Natural language date (e.g., "tomorrow", "25 november", "next monday")
            reference_date: Reference date in ISO format (YYYY-MM-DD). Defaults to today.
        
        Returns:
            ISO date string (YYYY-MM-DD) or None if parsing fails
        """
        from datetime import datetime, timedelta
        
        # Use today as reference if not provided
        if reference_date:
            try:
                ref_date = datetime.strptime(reference_date, "%Y-%m-%d")
            except ValueError:
                ref_date = datetime.now()
        else:
            ref_date = datetime.now()
        
        system_prompt = """You are a date parser for Nova Clinic's booking system.

Convert natural language dates to ISO format (YYYY-MM-DD).

Examples:
- "tomorrow" -> next day from reference date
- "next monday" -> next Monday from reference date
- "25 november" or "november 25" -> 2025-11-25 (use current year if not specified)
- "dec 1" -> 2025-12-01
- "next week" -> 7 days from reference date

Rules:
- Always return dates in the future (not in the past)
- Use the reference date as the base for relative dates
- Return ONLY a JSON object: {"date": "YYYY-MM-DD"} or {"date": null} if cannot parse
- If the date is ambiguous or unclear, return null"""

        user_prompt = f"""Date text: "{date_text}"
Reference date: {ref_date.strftime('%Y-%m-%d')} ({ref_date.strftime('%A, %B %d, %Y')})

Parse to ISO format (YYYY-MM-DD)."""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                response_format={"type": "json_object"},
                temperature=0.1,
                max_tokens=50
            )
            
            result = json.loads(response.choices[0].message.content)
            parsed_date = result.get("date")
            
            if parsed_date:
                # Validate the date is in the future
                try:
                    parsed_dt = datetime.strptime(parsed_date, "%Y-%m-%d")
                    if parsed_dt.date() < ref_date.date():
                        logger.warning(f"Parsed date {parsed_date} is in the past, returning None")
                        return None
                    # Check if date is too far in the future (more than 1 year)
                    max_future = ref_date + timedelta(days=365)
                    if parsed_dt.date() > max_future.date():
                        logger.warning(f"Parsed date {parsed_date} is too far in the future, returning None")
                        return None
                    logger.info(f"Parsed date: {date_text} -> {parsed_date}")
                    return parsed_date
                except ValueError:
                    logger.error(f"Invalid date format returned: {parsed_date}")
                    return None
            
            return None
            
        except Exception as e:
            logger.error(f"Error parsing natural date: {e}")
            return None
    
    def detect_booking_modification(
        self,
        text: str,
        booking_state: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Detect if user wants to modify booking and extract what they want to change.
        
        Args:
            text: User's message
            booking_state: Current booking state (step, service, date, time, doctor)
        
        Returns:
            {
                "is_modification": bool,
                "modification_type": "date" | "time" | "service" | "doctor" | None,
                "new_value": "extracted value or None",
                "confidence": 0.0-1.0
            }
        """
        current_step = booking_state.get("step")
        current_service = booking_state.get("service")
        current_date = booking_state.get("date")
        current_time = booking_state.get("time")
        current_doctor = booking_state.get("doctor")
        
        system_prompt = """You are a booking modification detector for Nova Clinic's booking assistant.

Detect if the user wants to modify their current booking selection and extract what they want to change.

Modification types:
- "date": User wants to change the date (e.g., "actually november 25", "change to nov 25", "nov 25 works")
- "time": User wants to change the time (e.g., "change timing to 2 pm", "switch to 10am", "2pm instead")
- "service": User wants to change the service
- "doctor": User wants to change the practitioner

Return ONLY a JSON object with this exact format:
{
    "is_modification": true or false,
    "modification_type": "date|time|service|doctor|null",
    "new_value": "extracted value (date in YYYY-MM-DD, time in HH:MM, or service/doctor name) or null",
    "confidence": 0.0-1.0
}

CRITICAL RULES:
- Only return is_modification=true if user explicitly wants to CHANGE something they ALREADY selected
- If user is at a step and selecting from options at that step, it's NOT a modification - return is_modification=false
- Examples of NOT modifications (normal selections):
  * Step is "select_doctor" and user selects a doctor name → is_modification=false (normal selection)
  * Step is "select_date" and user says "nov 25" → is_modification=false (normal selection)
  * Step is "select_time" and user says "2 pm" → is_modification=false (normal selection)
  * Step is "select_service" and user selects a service → is_modification=false (normal selection)
- Examples of modifications (changing existing selection):
  * Step is "select_time" but user already has a date and says "actually change to nov 25" → is_modification=true, type=date
  * Step is "collect_name" and user says "change timing to 2 pm" → is_modification=true, type=time
  * User has selected "Dr. Smith" and says "switch to Dr. Emily" → is_modification=true, type=doctor
- Extract the new value they want (date, time, etc.)
- For dates, extract natural language date text (e.g., "november 25", "nov 25")
- For times, extract time text (e.g., "2 pm", "10am", "14:00")"""

        booking_info = f"""Current booking:
- Step: {current_step}
- Service: {current_service or "None"}
- Date: {current_date or "None"}
- Time: {current_time or "None"}
- Doctor: {current_doctor or "None"}"""

        user_prompt = f"""User message: "{text}"

{booking_info}

Detect if this is a modification request and extract what they want to change."""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                response_format={"type": "json_object"},
                temperature=0.2,
                max_tokens=200
            )
            
            result = json.loads(response.choices[0].message.content)
            logger.info(f"Modification detected: {result}")
            return result
            
        except Exception as e:
            logger.error(f"Error detecting booking modification: {e}")
            return {
                "is_modification": False,
                "modification_type": None,
                "new_value": None,
                "confidence": 0.0
            }
    
    def extract_time_from_text(self, text: str) -> Optional[str]:
        """
        Extract time from natural language text.
        
        Args:
            text: User's message containing time (e.g., "2 pm", "change timing to 2 pm", "10am")
        
        Returns:
            Time in HH:MM format (24-hour) or None
        """
        import re
        
        system_prompt = """You are a time extractor for Nova Clinic's booking system.

Extract the time mentioned in the user's message and convert it to 24-hour format (HH:MM).

Examples:
- "2 pm" -> "14:00"
- "10am" -> "10:00"
- "4:00 pm" -> "16:00"
- "change timing to 2 pm" -> "14:00"
- "10:00" -> "10:00"

Return ONLY a JSON object:
{
    "time": "HH:MM in 24-hour format or null"
}"""

        user_prompt = f"""User message: "{text}"

Extract the time mentioned."""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                response_format={"type": "json_object"},
                temperature=0.1,
                max_tokens=50
            )
            
            result = json.loads(response.choices[0].message.content)
            extracted_time = result.get("time")
            
            if extracted_time:
                # Validate format HH:MM
                if re.match(r'^\d{1,2}:\d{2}$', extracted_time):
                    # Normalize to HH:MM
                    parts = extracted_time.split(":")
                    hour = int(parts[0])
                    minute = int(parts[1])
                    if 0 <= hour <= 23 and 0 <= minute <= 59:
                        logger.info(f"Extracted time: {text} -> {extracted_time}")
                        return f"{hour:02d}:{minute:02d}"
            
            return None
            
        except Exception as e:
            logger.error(f"Error extracting time: {e}")
            return None
    
    def generate_returning_patient_greeting(
        self,
        patient_data: Dict[str, Any],
        services: Dict[str, Dict[str, str]],
        doctors: Dict[str, Dict[str, str]]
    ) -> str:
        """
        Generate a personalized greeting for returning patients with context about their last visit.
        
        Args:
            patient_data: Patient record with name, last_treatment_id, last_doctor_id, last_visit
            services: Dictionary of service_id -> service_data
            doctors: Dictionary of doctor_id -> doctor_data
        
        Returns:
            Personalized greeting message
        """
        patient_name = patient_data.get("name", "")
        last_service_id = patient_data.get("last_treatment_id")
        last_doctor_id = patient_data.get("last_doctor_id")
        last_visit = patient_data.get("last_visit", "")
        
        # Get service and doctor labels
        last_service_label = "your last appointment"
        if last_service_id and last_service_id in services:
            last_service_label = services[last_service_id].get("label", last_service_id)
        
        last_doctor_label = None
        if last_doctor_id and last_doctor_id in doctors:
            last_doctor_label = doctors[last_doctor_id].get("name", last_doctor_id)
        
        # Check if last visit date has passed
        last_visit_passed = False
        if last_visit:
            try:
                from datetime import datetime
                visit_date = datetime.strptime(last_visit, "%Y-%m-%d").date()
                today = datetime.now().date()
                last_visit_passed = visit_date < today
            except (ValueError, TypeError):
                # Default to assuming it's passed if we can't parse
                last_visit_passed = True
        
        # Adjust system prompt based on whether visit date has passed
        if last_visit_passed:
            system_prompt = """You are Nova Clinic's friendly booking assistant greeting a returning patient.

Guidelines:
- Be warm and welcoming, but professional
- Acknowledge their previous visit naturally
- Mention their last service and practitioner if available
- Since their last visit date has already passed, suggest booking a follow-up appointment (NOT rescheduling)
- Keep it concise (2-3 sentences)
- Use their name naturally
- Don't be overly chatty or enthusiastic

Example good greeting:
"Hi [Name]! Welcome back. I see you last visited us for [Service] with [Doctor] on [Date]. Would you like to book another appointment or perhaps book a follow-up?"

If you don't have all the details, just mention what you know naturally."""
            action_suggestion = "booking a follow-up appointment"
        else:
            system_prompt = """You are Nova Clinic's friendly booking assistant greeting a returning patient.

Guidelines:
- Be warm and welcoming, but professional
- Acknowledge their previous visit naturally
- Mention their last service and practitioner if available
- Since their last visit date is in the future, suggest they might want to reschedule or book a follow-up
- Keep it concise (2-3 sentences)
- Use their name naturally
- Don't be overly chatty or enthusiastic

Example good greeting:
"Hi [Name]! Welcome back. I see you last visited us for [Service] with [Doctor] on [Date]. Would you like to book another appointment or reschedule?"

If you don't have all the details, just mention what you know naturally."""
            action_suggestion = "booking or rescheduling"

        context_parts = [f"Patient name: {patient_name}"]
        if last_service_label:
            context_parts.append(f"Last service: {last_service_label}")
        if last_doctor_label:
            context_parts.append(f"Last practitioner: {last_doctor_label}")
        if last_visit:
            context_parts.append(f"Last visit date: {last_visit}")
            context_parts.append(f"Visit date has passed: {last_visit_passed}")
        
        context_str = "\n".join(context_parts)

        user_prompt = f"""Generate a personalized greeting for this returning patient:

{context_str}

Create a warm, professional greeting that acknowledges their previous visit and offers to help with {action_suggestion}."""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                temperature=0.7,
                max_tokens=200
            )
            
            greeting = response.choices[0].message.content.strip()
            logger.info(f"Generated returning patient greeting for {patient_name}")
            return greeting
            
        except Exception as e:
            logger.error(f"Error generating returning patient greeting: {e}")
            # Fallback greeting
            fallback = f"Hi {patient_name}! Welcome back to Nova Clinic."
            if last_service_label:
                fallback += f" I see you last visited us for {last_service_label}."
            fallback += " How can I help you today?"
            return fallback


# Global instance
_llm_service: Optional[LLMService] = None


def get_llm_service() -> LLMService:
    """Get or create the global LLM service instance."""
    global _llm_service
    if _llm_service is None:
        _llm_service = LLMService()
    return _llm_service
