export {}

declare global {
  type SpeechRecognitionResult = {
    0: {
      transcript: string
    }
    isFinal: boolean
  }

  type SpeechRecognitionEvent = Event & {
    resultIndex: number
    results: ArrayLike<SpeechRecognitionResult>
  }

  type SpeechRecognitionErrorEvent = Event & {
    error: string
  }

  interface SpeechRecognition {
    lang: string
    continuous: boolean
    interimResults: boolean
    maxAlternatives: number
    start: () => void
    stop: () => void
    onstart: ((event: Event) => void) | null
    onresult: ((event: SpeechRecognitionEvent) => void) | null
    onerror: ((event: SpeechRecognitionErrorEvent) => void) | null
    onend: ((event: Event) => void) | null
  }

  interface Window {
    webkitSpeechRecognition?: new () => SpeechRecognition
    SpeechRecognition?: new () => SpeechRecognition
  }
}

