export type MessageRole = 'assistant' | 'user'

export interface Message {
  id: string
  role: MessageRole
  content: string
  timestamp: string
}

export interface SuggestionOption {
  label: string
  value: string
}

export interface ChatResponse {
  reply: string
  suggestions?: SuggestionOption[]
}

export interface DiagnosticsPayload {
  use_llm: boolean
  has_key: boolean
  model: string
  branches: string[]
  current_date: string
  current_datetime: string
  timezone: string
}

