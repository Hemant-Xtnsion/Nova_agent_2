# Button Functionality Flow

## Overview
Buttons in this chatbot are called **"suggestions"** and flow from backend → frontend → backend.

## 1. Backend: Creating Buttons

**Location:** `backend/demo_app.py`

### Core Functions:
- **`make_suggestion(label, value)`** (line 67-68)
  - Creates a button object: `{"label": "Display Text", "value": "backend_value"}`
  - Example: `make_suggestion("Book an Appointment", "book")`
    - Shows: "Book an Appointment" to user
    - Sends: "book" to backend when clicked

- **`build_response(reply, suggestions)`** (line 71-75)
  - Packages reply + buttons into JSON response
  - Returns: `{"reply": "...", "suggestions": [...]}`

### Where Buttons Are Created:

1. **Booking Flow Start** (line 343):
   ```python
   suggestions = [make_suggestion(label, key) for key, label in SERVICE_GROUPS.items()]
   # Creates: "Naturopathic Medicine", "Acupuncture & TCM", etc.
   ```

2. **Service Selection** (line 372):
   ```python
   suggestions = [make_suggestion(label, sid) for sid, label in group_services.items()]
   # Creates: "Therapeutic Massage (60 min)", "Therapeutic Massage (90 min)", etc.
   ```

3. **Doctor Selection** (line 398):
   ```python
   suggestions = [make_suggestion("No preference – first available", "any")]
   for name in doctor_names:
       suggestions.append(make_suggestion(name, name))
   ```

4. **Date/Time Selection** (lines 424, 441):
   ```python
   suggestions = [make_suggestion("Nov 25", "2025-11-25"), ...]
   ```

5. **Post-Booking Actions** (line 493):
   ```python
   suggestions = [
       make_suggestion("Parking & directions", "parking"),
       make_suggestion("Ask another question", "ask_question"),
   ]
   ```

## 2. Frontend: Displaying Buttons

**Location:** `frontend/src/App.tsx`

### Button Rendering (lines 759-773):
```tsx
{message.role === 'bot' && message.suggestions && message.suggestions.length > 0 && (
  <div className="suggestion-buttons">
    {message.suggestions.map((option, index) => (
      <button
        type="button"
        className="suggestion-button"
        onClick={() => handleSuggestionClick(option)}
      >
        {option.label}  {/* Shows the label to user */}
      </button>
    ))}
  </div>
)}
```

### Button Click Handler (lines 484-498):
```tsx
const handleSuggestionClick = (option: SuggestionOption) => {
  const displayText = option.label.trim() || option.value.trim()  // What user sees
  const sendText = (option.value || option.label).trim()          // What gets sent
  
  appendUserMessage(displayText)  // Show label in chat
  void sendMessage(sendText, { suppressUserEcho: true })  // Send value to backend
}
```

**Key Point:** Frontend displays `label` but sends `value` to backend.

## 3. Backend: Processing Button Clicks

**Location:** `backend/demo_app.py` - `/chat` endpoint (line 757+)

When a button is clicked:
1. Frontend sends the `value` (e.g., `"book"`, `"massage"`, `"massage_therapeutic_60"`)
2. Backend receives it in `/chat` endpoint as `text` parameter
3. Backend routes based on:
   - Current flow state (`s["flow"]`)
   - Button value matching (e.g., `if user_text == "book"`)
   - NLU analysis (`simple_nlu(user_text)`)

### Example Flow:
```
User clicks "Book an Appointment" button
  ↓
Frontend sends: "book"
  ↓
Backend: `if user_text == "book"` → calls `start_booking()`
  ↓
Backend returns: New reply + service group buttons
  ↓
Frontend displays: New message + buttons
```

## 4. Button Types in This System

### Navigation Buttons:
- `"book"` → Start booking flow
- `"services"` → Show service groups
- `"ask_question"` → Invite free-form question

### Booking Flow Buttons:
- Service groups: `"naturopathic"`, `"massage"`, `"acupuncture_tcm"`, `"osteopathic"`
- Service IDs: `"massage_therapeutic_60"`, `"naturopathic_initial"`, etc.
- Doctor names: `"Dr. Ali Nurani, ND"`, `"Lorena, R.Ac / RMT"`, etc.
- Dates: `"2025-11-25"`, `"2025-11-26"`
- Times: `"10:00"`, `"14:00"`, `"16:00"`

### Action Buttons:
- `"parking"` → Show parking/directions
- `"any"` → No doctor preference

## 5. Adding New Buttons

To add a new button:

1. **In Backend** (`demo_app.py`):
   ```python
   suggestions = [
       make_suggestion("Your Button Label", "button_value"),
       # ... other buttons
   ]
   return build_response("Your reply text", suggestions)
   ```

2. **Handle the button value** in `/chat` endpoint:
   ```python
   if user_text == "button_value":
       # Handle the button click
       return build_response("Response", new_suggestions)
   ```

3. **Frontend automatically displays** any buttons in the `suggestions` array from the backend response.

## 6. Button Styling

**Location:** `frontend/src/App.css`

- `.suggestion-buttons` (line 636) - Container for buttons
- `.suggestion-button` (line 645) - Individual button styling
- `.suggestion-button:hover` (line 659) - Hover effects

## Summary

**Backend creates buttons** → **Frontend displays them** → **User clicks** → **Frontend sends value** → **Backend processes** → **Backend returns new buttons**

The button system is **state-driven**: each backend response can include new buttons that guide the user through the conversation flow.


