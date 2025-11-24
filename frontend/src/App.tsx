import type { FormEvent, MouseEvent as ReactMouseEvent, TouchEvent } from 'react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import './App.css'
import { fetchChatReply, setPatientStatus } from './lib/api'
import type { SuggestionOption } from './types/chat'

type ChatRole = 'bot' | 'user'

interface WidgetMessage {
  id: string
  role: ChatRole
  content: string
  suggestions?: SuggestionOption[]
}

const BRANDMARK_URL =
  'https://res.cloudinary.com/dgdcspjw6/image/upload/v1763508317/1_5_hvbf8g.png'

const LAUNCHER_ICON_URL =
  'https://res.cloudinary.com/dgdcspjw6/image/upload/v1763508317/1_5_hvbf8g.png'

const GREETING_MESSAGE = "Hi! I'm Nova, your AI assistant. I can help you with bookings, rescheduling, or any questions you might have. Before we get started — are you a new or returning patient?"

const DEFAULT_PLACEHOLDER = ''

const INITIAL_SUGGESTIONS: SuggestionOption[] = [
  { label: 'Book an Appointment', value: 'book' },
  { label: 'Explore Services', value: 'services' },
  { label: 'Ask a Question', value: 'ask a question' },
]
const MAX_SUGGESTIONS = 3

function App() {
  const [messages, setMessages] = useState<WidgetMessage[]>([])
  const [isChatOpen, setIsChatOpen] = useState(false)
  const [inputValue, setInputValue] = useState('')
  const [sessionId, setSessionId] = useState('')
  const [isTyping, setIsTyping] = useState(false)
  const [isRecording, setIsRecording] = useState(false)
  const [speechSupported, setSpeechSupported] = useState(false)
  const [placeholder, setPlaceholder] = useState(DEFAULT_PLACEHOLDER)
  const [inputHasError, setInputHasError] = useState(false)
  const [patientFlowStep, setPatientFlowStep] = useState<'selection' | 'returningPhone' | 'complete'>('selection')
  const [patientType, setPatientType] = useState<'new' | 'returning' | null>(null)
  const [returningPhone, setReturningPhone] = useState('')
  const [returningPhoneError, setReturningPhoneError] = useState('')
  const [suggestions, setSuggestions] = useState<SuggestionOption[]>([])

  const feedRef = useRef<HTMLDivElement | null>(null)
  const inputRef = useRef<HTMLInputElement | null>(null)
  const recognitionRef = useRef<SpeechRecognition | null>(null)
  const speechTimeoutRef = useRef<number | null>(null)
  const placeholderTimeoutRef = useRef<number | null>(null)
  const hasProcessedSpeechRef = useRef(false)
  const recordingRef = useRef(false)
  const greetedRef = useRef(false)
  const sendMessageRef = useRef<(text: string) => Promise<void>>(async () => {})
  const patientGateActiveRef = useRef(patientFlowStep !== 'complete')

  useEffect(() => {
    if (typeof window === 'undefined') {
      return
    }

    // Generate a new session_id on each page load/refresh
    const newSessionId =
      typeof crypto !== 'undefined' && 'randomUUID' in crypto
        ? crypto.randomUUID()
        : Math.random().toString(36).slice(2)
    setSessionId(newSessionId)
  }, [])

  const patientGateActive = patientFlowStep !== 'complete'

  useEffect(() => {
    patientGateActiveRef.current = patientGateActive
  }, [patientGateActive])

  const setDefaultSuggestions = useCallback(() => {
    setSuggestions(INITIAL_SUGGESTIONS.slice(0, MAX_SUGGESTIONS))
  }, [])

  const applySuggestions = useCallback(
    (incoming?: SuggestionOption[]) => {
      if (patientGateActiveRef.current) {
        setSuggestions([])
        return
      }
      if (incoming && incoming.length > 0) {
        setSuggestions(incoming.slice(0, MAX_SUGGESTIONS))
        return
      }
      // Don't set default suggestions for irrelevant responses
      // Only clear suggestions if none are provided
      setSuggestions([])
    },
    [],
  )

  const appendUserMessage = useCallback((text: string) => {
    setMessages((prev) => [
      ...prev,
      {
        id: `user-${Date.now()}`,
        role: 'user',
        content: text.trim(),
      },
    ])
  }, [])

  const sendMessage = useCallback(
    async (text: string, options?: { suppressUserEcho?: boolean }) => {
      const trimmed = text.trim()
      if (!trimmed || !sessionId) {
        return
      }

      if (!options?.suppressUserEcho) {
        setMessages((prev) => [
          ...prev,
          {
            id: `user-${Date.now()}`,
            role: 'user',
            content: trimmed,
          },
        ])
      }
      setSuggestions([])
      setIsTyping(true)

      try {
        const { reply, suggestions: nextSuggestions } = await fetchChatReply(sessionId, trimmed)
        // If we have suggestions, allow empty reply (buttons will show the options)
        // Otherwise, use the reply or show error message
        const messageContent = (nextSuggestions && nextSuggestions.length > 0 && !reply.trim()) 
          ? '' 
          : (reply || 'Sorry, I did not receive a response.')
        setMessages((prev) => [
          ...prev,
          {
            id: `bot-${Date.now()}`,
            role: 'bot',
            content: messageContent,
            suggestions: nextSuggestions,
          },
        ])
        // Don't show suggestions at bottom anymore - they're inline with messages
        setSuggestions([])
      } catch (error) {
        console.error(error)
        setMessages((prev) => [
          ...prev,
          {
            id: `bot-error-${Date.now()}`,
            role: 'bot',
            content: 'Sorry, there was an error. Please try again.',
          },
        ])
        applySuggestions()
      } finally {
        setIsTyping(false)
      }
    },
    [sessionId, applySuggestions],
  )

  useEffect(() => {
    sendMessageRef.current = sendMessage
  }, [sendMessage])

  useEffect(() => {
    if (isChatOpen) {
      inputRef.current?.focus()
    }
  }, [isChatOpen])

  // Set patient status in backend when sessionId becomes available and patient type is set
  useEffect(() => {
    if (sessionId && patientType && patientFlowStep === 'complete') {
      // Only set if we haven't already set it (avoid duplicate calls)
      const setStatus = async () => {
        try {
          await setPatientStatus(sessionId, patientType)
        } catch (error) {
          console.error('Error setting patient status:', error)
        }
      }
      void setStatus()
    }
  }, [sessionId, patientType, patientFlowStep])

  useEffect(() => {
    if (!greetedRef.current && patientFlowStep === 'complete' && patientType !== 'returning') {
      setMessages((prev) => [
        ...prev,
        {
          id: 'xara-greeting',
          role: 'bot',
          content: 'Wonderful — welcome to Nova Clinic.\n\nHow can I support you today?',
          suggestions: INITIAL_SUGGESTIONS.slice(0, MAX_SUGGESTIONS),
        },
      ])
      greetedRef.current = true
    }
  }, [patientFlowStep, patientType])

  useEffect(() => {
    if (feedRef.current) {
      feedRef.current.scrollTop = feedRef.current.scrollHeight
    }
  }, [messages, isTyping])

  useEffect(() => {
    if (typeof window === 'undefined') {
      return
    }

    const SpeechRecognitionClass = window.SpeechRecognition || window.webkitSpeechRecognition

    if (!SpeechRecognitionClass) {
      setSpeechSupported(false)
      return
    }

    setSpeechSupported(true)
    const recognition = new SpeechRecognitionClass()
    recognition.continuous = false
    recognition.interimResults = true
    recognition.lang = 'en-US'
    recognition.maxAlternatives = 1

    recognition.onstart = () => {
      setIsRecording(true)
      recordingRef.current = true
      hasProcessedSpeechRef.current = false
      if (speechTimeoutRef.current) {
        window.clearTimeout(speechTimeoutRef.current)
      }
      speechTimeoutRef.current = window.setTimeout(() => {
        recognition.stop()
      }, 10000)
    }

    recognition.onresult = (event: SpeechRecognitionEvent) => {
      let finalTranscript = ''
      let interimTranscript = ''

      for (let i = event.resultIndex; i < event.results.length; i += 1) {
        const transcript = event.results[i][0].transcript
        if (event.results[i].isFinal) {
          finalTranscript += transcript
        } else {
          interimTranscript += transcript
        }
      }

      if (interimTranscript) {
        setInputValue(interimTranscript)
      }

      if (finalTranscript && !hasProcessedSpeechRef.current) {
        hasProcessedSpeechRef.current = true
        const trimmed = finalTranscript.trim()
        setInputValue(trimmed)
        window.setTimeout(() => {
          if (!recordingRef.current && trimmed) {
            sendMessageRef.current(trimmed)
            setInputValue('')
          }
        }, 1500)
      }
    }

    recognition.onerror = (event: SpeechRecognitionErrorEvent) => {
      console.error('Speech recognition error:', event.error)
      setIsRecording(false)
      recordingRef.current = false

      if (speechTimeoutRef.current) {
        window.clearTimeout(speechTimeoutRef.current)
        speechTimeoutRef.current = null
      }

      const errorMessage =
        event.error === 'no-speech'
          ? 'No speech detected. Please try again.'
          : event.error === 'not-allowed'
            ? 'Microphone access denied. Please allow microphone access.'
            : event.error === 'network'
              ? 'Network error. Please check your connection.'
              : 'Sorry, there was an error with speech recognition.'

      setPlaceholder(errorMessage)
      setInputHasError(true)
      if (placeholderTimeoutRef.current) {
        window.clearTimeout(placeholderTimeoutRef.current)
      }
      placeholderTimeoutRef.current = window.setTimeout(() => {
        setPlaceholder(DEFAULT_PLACEHOLDER)
        setInputHasError(false)
      }, 3000)
    }

    recognition.onend = () => {
      setIsRecording(false)
      recordingRef.current = false
      if (speechTimeoutRef.current) {
        window.clearTimeout(speechTimeoutRef.current)
        speechTimeoutRef.current = null
      }

      if (!hasProcessedSpeechRef.current) {
        const value = inputRef.current?.value?.trim()
        if (value) {
          hasProcessedSpeechRef.current = true
          sendMessageRef.current(value)
          setInputValue('')
        }
      }
    }

    recognitionRef.current = recognition

    return () => {
      recognition.stop()
      if (speechTimeoutRef.current) {
        window.clearTimeout(speechTimeoutRef.current)
      }
      if (placeholderTimeoutRef.current) {
        window.clearTimeout(placeholderTimeoutRef.current)
      }
    }
  }, [])

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (patientFlowStep !== 'complete' || !inputValue.trim()) {
      return
    }
    const text = inputValue
    setInputValue('')
    sendMessage(text)
  }

  const handleLauncherClick = () => {
    setIsChatOpen(true)
  }

  const handleCloseChat = () => {
    setIsChatOpen(false)
  }

  const handleRefreshSession = () => {
    // Generate a new session_id
    const newSessionId =
      typeof crypto !== 'undefined' && 'randomUUID' in crypto
        ? crypto.randomUUID()
        : Math.random().toString(36).slice(2)
    setSessionId(newSessionId)
    
    // Clear all messages
    setMessages([])
    
    // Reset patient flow state
    setPatientFlowStep('selection')
    setPatientType(null)
    setReturningPhone('')
    setReturningPhoneError('')
    
    // Reset other state
    setSuggestions([])
    setInputValue('')
    setInputHasError(false)
    setPlaceholder(DEFAULT_PLACEHOLDER)
    setIsTyping(false)
    
    // Reset refs
    greetedRef.current = false
  }

  const startRecording = (event: ReactMouseEvent<HTMLButtonElement> | TouchEvent<HTMLButtonElement>) => {
    event.preventDefault()
    if (!speechSupported || !recognitionRef.current) {
      return
    }
    hasProcessedSpeechRef.current = false
    try {
      recognitionRef.current.start()
    } catch (error) {
      console.error('Error starting speech recognition:', error)
    }
  }

  const stopRecording = (event?: ReactMouseEvent<HTMLButtonElement> | TouchEvent<HTMLButtonElement>) => {
    if (event) {
      event.preventDefault()
    }
    if (recognitionRef.current && recordingRef.current) {
      recognitionRef.current.stop()
    }
  }

  const formattedMessages = useMemo(
    () =>
      messages.map((message) => {
        const stripped = message.content.replace(/\*\*/g, '')
        return {
          ...message,
          html: stripped.replace(/\n/g, '<br>'),
          suggestions: message.suggestions,
        }
      }),
    [messages],
  )

  // Find the ID of the last bot message with suggestions
  const lastBotMessageWithSuggestionsId = useMemo(() => {
    for (let i = messages.length - 1; i >= 0; i--) {
      if (messages[i].role === 'bot' && messages[i].suggestions && messages[i].suggestions.length > 0) {
        return messages[i].id
      }
    }
    return null
  }, [messages])

  const disableSend = !sessionId || (!inputValue.trim() && !isRecording)

  // Suggestions are now inline with messages, not managed separately

  const handleNewPatientSelect = async () => {
    if (patientFlowStep === 'complete') {
      return
    }
    
    // Update UI immediately for better UX
    setPatientType('new')
    setPatientFlowStep('complete')
    setReturningPhone('')
    setReturningPhoneError('')
    
    // If sessionId is available, set patient status in backend
    if (sessionId) {
      try {
        // Set patient status directly in backend without sending message to agent
        await setPatientStatus(sessionId, 'new')
      } catch (error) {
        console.error('Error setting patient status:', error)
        // UI is already updated, so user can continue
      }
    }
    // If sessionId isn't set yet, the UI is updated and the status will be set when sessionId is available
  }

  const handleReturningSelect = () => {
    if (patientFlowStep === 'complete') {
      return
    }
    setPatientType('returning')
    setPatientFlowStep('returningPhone')
    setReturningPhoneError('')
  }

  const handleReturningSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const digits = returningPhone.replace(/\D/g, '')
    if (digits.length !== 10) {
      setReturningPhoneError('Please enter a 10-digit phone number.')
      return
    }
    if (!sessionId) {
      return
    }
    
    try {
      // Set patient status directly in backend
      await setPatientStatus(sessionId, 'returning')
      setPatientFlowStep('complete')
      setPatientType('returning')
      setReturningPhoneError('')
      // Send phone number to agent for lookup
      void sendMessage(`I'm a returning patient and my phone number is ${digits}.`, { suppressUserEcho: true })
      setReturningPhone('')
    } catch (error) {
      console.error('Error setting patient status:', error)
      // Fallback: still proceed with message
      setPatientFlowStep('complete')
      setPatientType('returning')
      setReturningPhoneError('')
      void sendMessage(`I'm a returning patient and my phone number is ${digits}.`, { suppressUserEcho: true })
      setReturningPhone('')
    }
  }

  const handleSuggestionClick = (option: SuggestionOption) => {
    if (isTyping) {
      return
    }
    // Use label for display, value for sending to backend
    const displayText = option.label.trim() || option.value.trim()
    const sendText = (option.value || option.label).trim()
    if (!sendText) {
      return
    }
    setInputValue('')
    // Display the readable label, but send the value to backend
    appendUserMessage(displayText)
    void sendMessage(sendText, { suppressUserEcho: true })
  }

  return (
    <div className="landing-shell">
      <header className="site-header">
        <div className="header-location">📍 1207 10 Ave SW, Calgary, AB T3C 0J3</div>
        <div className="header-logo">
          <svg viewBox="0 0 100 100" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
            <path
              d="M50 10 C30 10, 15 25, 15 45 C15 50, 18 55, 20 60 L20 75 C20 80, 25 85, 30 85 L35 85 C38 90, 42 92, 50 92 C58 92, 62 90, 65 85 L70 85 C75 85, 80 80, 80 75 L80 60 C82 55, 85 50, 85 45 C85 25, 70 10, 50 10 Z"
              fill="#1a365d"
            />
            <circle cx="35" cy="40" r="4" fill="#ffffff" />
            <circle cx="50" cy="45" r="4" fill="#ffffff" />
            <circle cx="65" cy="40" r="4" fill="#ffffff" />
            <path d="M30 60 Q40 65, 50 65 Q60 65, 70 60" stroke="#ffffff" strokeWidth="3" fill="none" strokeLinecap="round" />
          </svg>
          <span>Nova Naturopathic</span>
        </div>
        <div className="header-actions">
          <a href="tel:+14035561234" className="header-btn phone">
            (403) 556-1234
          </a>
          <button className="header-btn appointment" type="button" onClick={handleLauncherClick}>
            Schedule Visit
          </button>
        </div>
      </header>
      <main>
        <section className="hero-section">
          <div className="hero-content">
            <h1>Integrative naturopathic care in Northwest Calgary</h1>
            <p>
              Personalized naturopathic visits, IV therapy, acupuncture, and functional testing—delivered in a calm space
              built for unrushed care.
            </p>
            <div className="hero-cta-buttons">
              <button className="hero-btn primary" type="button" onClick={handleLauncherClick}>
                Start a conversation
              </button>
              <a href="tel:+14035561234" className="hero-btn secondary">
                Call (403) 556-1234
              </a>
            </div>
          </div>
          <div className="hero-image" role="presentation" />
        </section>

        <section className="services-section">
          <h2 className="section-title">Our Services</h2>
          <p className="section-subtitle">Comprehensive integrative care tailored to your needs</p>
          <div className="services-grid">
            <div className="service-card">
              <h3>🩺 Functional Medicine</h3>
              <p>Advanced testing and personalized treatment plans to uncover root causes and restore balance.</p>
            </div>
            <div className="service-card">
              <h3>💧 IV Nutrient Therapy</h3>
              <p>Custom IV drips to improve immune health, energy, hormonal balance, and post-workout recovery.</p>
            </div>
            <div className="service-card">
              <h3>🌿 Botanical Medicine</h3>
              <p>Evidence-backed herbal protocols that complement your current care and support long-term wellness.</p>
            </div>
            <div className="service-card">
              <h3>🧘 Acupuncture</h3>
              <p>Traditional Chinese Medicine techniques for stress relief, hormone support, and pain modulation.</p>
            </div>
            <div className="service-card">
              <h3>🧬 Hormone Optimization</h3>
              <p>Targeted plans for thyroid, adrenal, and reproductive support using integrative protocols.</p>
            </div>
            <div className="service-card">
              <h3>👶 Family Wellness</h3>
              <p>Gentle pediatric visits, prenatal support, and family-focused natural medicine.</p>
            </div>
          </div>
        </section>

        <section className="features-section">
          <h2 className="section-title">Why Nova feels different</h2>
          <p className="section-subtitle">Experience calm, data-informed care guided by a modern concierge team</p>
          <div className="features-list">
            <div className="feature-item">
              <div className="feature-icon">🤖</div>
              <div className="feature-content">
                <h4>Always-on concierge</h4>
                <p>Xara keeps track of your preferences, surfaces openings, and confirms follow-ups in seconds.</p>
              </div>
            </div>
            <div className="feature-item">
              <div className="feature-icon">📍</div>
              <div className="feature-content">
                <h4>Central location</h4>
                <p>Minutes from downtown Calgary with transit, bike, and parking access right outside the clinic.</p>
              </div>
            </div>
            <div className="feature-item">
              <div className="feature-icon">⚡</div>
              <div className="feature-content">
                <h4>Same-week visits</h4>
                <p>Consults, IV drips, and acupuncture sessions are usually available within a week.</p>
              </div>
            </div>
            <div className="feature-item">
              <div className="feature-icon">🧪</div>
              <div className="feature-content">
                <h4>Modern diagnostics</h4>
                <p>DUTCH, GI-MAP, and nutrient testing feed straight into treatment plans you can act on immediately.</p>
              </div>
            </div>
            <div className="feature-item">
              <div className="feature-icon">💬</div>
              <div className="feature-content">
                <h4>Voice & text support</h4>
                <p>Use any device to message or speak with Xara for directions, parking tips, or quick schedule tweaks.</p>
              </div>
            </div>
            <div className="feature-item">
              <div className="feature-icon">🤝</div>
              <div className="feature-content">
                <h4>Coordinated care</h4>
                <p>Your naturopathic doctor, IV nurse, and health coach collaborate behind the scenes every visit.</p>
              </div>
            </div>
          </div>
        </section>

        <section className="about-section">
          <h2 className="section-title">About Nova Naturopathic</h2>
          <p className="section-subtitle">Leading the future of integrative medicine with innovation and compassion</p>
          <div className="about-card">
            <p>
              Nova blends naturopathic principles with advanced diagnostics to build practical plans for hormones,
              digestion, and long-term energy.
            </p>
            <p>
              Every visit includes a written protocol, supplement or medication guidance, and secure portal access for
              check-ins between appointments.
            </p>
            <p>
              Ping Xara whenever you need updated labs, IV availability, or help lining up your next follow-up.
            </p>
          </div>
        </section>

        <section className="cta-section">
          <h2 className="section-title">Ready to transform your care?</h2>
          <p className="section-subtitle">Start a conversation with Xara now and access real-time availability.</p>
          <p className="cta-copy">
            Click the chat button below to get started, or ask about services, locations, and upcoming openings.
          </p>
        </section>
      </main>

      <button id="xara-launcher" type="button" title="Chat" onClick={handleLauncherClick}>
        <img src={LAUNCHER_ICON_URL} alt="Chat" />
      </button>

      <div id="xara-chat" aria-live="polite" className={isChatOpen ? 'open' : ''}>
        <div id="xara-header">
          <div id="xara-title">
            <img id="brandmark" src={BRANDMARK_URL} alt="Nova Naturopathic Leafmark" />
            Nova Wellness Concierge
          </div>
          <div style={{ display: 'flex', gap: '8px' }}>
            <button id="xara-refresh" type="button" title="Start new session" onClick={handleRefreshSession}>
              ↻
            </button>
            <button id="xara-close" type="button" title="Close" onClick={handleCloseChat}>
              ✕
            </button>
          </div>
        </div>
        <div id="xara-body">
          {patientGateActive ? (
            <div className="patient-intro-card">
              <p className="patient-intro-greeting">{GREETING_MESSAGE}</p>
              {patientFlowStep === 'selection' && (
                <>
                  <div className="patient-buttons">
                    <button type="button" className="patient-button primary" onClick={handleNewPatientSelect}>
                      New patient
                    </button>
                    <button type="button" className="patient-button" onClick={handleReturningSelect}>
                      Returning patient
                    </button>
                  </div>
                </>
              )}
              {patientFlowStep === 'returningPhone' && (
                <form className="returning-phone-form" onSubmit={handleReturningSubmit}>
                  <label htmlFor="returning-phone-input">
                    Enter the phone number on file and I'll pull up your chart.
                  </label>
                  <input
                    id="returning-phone-input"
                    type="tel"
                    value={returningPhone}
                    onChange={(event) => setReturningPhone(event.target.value)}
                    placeholder="4030001111"
                    autoComplete="tel"
                  />
                  {returningPhoneError && <span className="error-text">{returningPhoneError}</span>}
                  <div className="patient-buttons">
                    <button
                      type="button"
                      className="patient-button"
                      onClick={() => {
                        setPatientFlowStep('selection')
                        setPatientType(null)
                      }}
                    >
                      Back
                    </button>
                    <button type="submit" className="patient-button primary">
                      Start chat
                    </button>
                  </div>
                </form>
              )}
            </div>
          ) : (
            <div id="xara-feed" ref={feedRef}>
              {formattedMessages.map((message) => (
                <div key={message.id}>
                  {(message.content || (message.role === 'bot' && message.suggestions && message.suggestions.length > 0)) && (
                    <div className={`msg ${message.role}`}>
                      {message.role === 'bot' && (
                        <div className="avatar">
                          <img src={BRANDMARK_URL} alt="Agent" />
                        </div>
                      )}
                      {message.role === 'user' && message.content && (
                        <div className="bubble" dangerouslySetInnerHTML={{ __html: message.html }} />
                      )}
                      {message.role === 'bot' && message.content && (
                        <div className="bubble" dangerouslySetInnerHTML={{ __html: message.html }} />
                      )}
                      {message.role === 'user' && (
                        <div className="avatar user-avatar">
                          <svg
                            width="20"
                            height="20"
                            viewBox="0 0 24 24"
                            fill="none"
                            xmlns="http://www.w3.org/2000/svg"
                          >
                            <path
                              d="M12 12C14.7614 12 17 9.76142 17 7C17 4.23858 14.7614 2 12 2C9.23858 2 7 4.23858 7 7C7 9.76142 9.23858 12 12 12Z"
                              fill="currentColor"
                            />
                            <path
                              d="M12 14C7.58172 14 4 16.6863 4 20V22H20V20C20 16.6863 16.4183 14 12 14Z"
                              fill="currentColor"
                            />
                          </svg>
                        </div>
                      )}
                    </div>
                  )}
                  {message.role === 'bot' && message.suggestions && message.suggestions.length > 0 && (
                    <div className="suggestion-buttons">
                      {message.suggestions.map((option, index) => (
                        <button
                          type="button"
                          key={`${message.id}-${option.label}-${index}`}
                          className="suggestion-button"
                          disabled={!sessionId || isTyping || message.id !== lastBotMessageWithSuggestionsId}
                          onClick={() => handleSuggestionClick(option)}
                        >
                          {option.label}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              ))}
              {isTyping && (
                <div className="msg bot" id="typing-indicator">
                  <div className="avatar">
                    <img src={BRANDMARK_URL} alt="Agent" />
                  </div>
                  <div className="typing-dots">
                    <div className="typing-dot" />
                    <div className="typing-dot" />
                    <div className="typing-dot" />
                  </div>
                </div>
              )}
            </div>
          )}

          {!patientGateActive && (
            <form id="xara-form" onSubmit={handleSubmit}>
              {speechSupported && (
                <button
                  type="button"
                  id="mic"
                  title="Hold to speak"
                  className={isRecording ? 'recording' : ''}
                  onMouseDown={startRecording}
                  onMouseUp={stopRecording}
                  onMouseLeave={stopRecording}
                  onTouchStart={startRecording}
                  onTouchEnd={stopRecording}
                >
                  <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                    <path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z" />
                    <path d="M19 10v2a7 7 0 0 1-14 0v-2" />
                    <line x1="12" y1="19" x2="12" y2="23" />
                    <line x1="8" y1="23" x2="16" y2="23" />
                  </svg>
                </button>
              )}
              <input
                id="xara-input"
                ref={inputRef}
                className={inputHasError ? 'error' : ''}
                type="text"
                placeholder={placeholder}
                value={inputValue}
                onChange={(event) => setInputValue(event.target.value)}
                disabled={!sessionId}
              />
              <button id="xara-send" type="submit" title="Send message" disabled={disableSend} />
            </form>
          )}
        </div>
      </div>
    </div>
  )
}

export default App
