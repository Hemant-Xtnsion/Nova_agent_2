import type { ChatResponse, DiagnosticsPayload } from '../types/chat'

const DEFAULT_BASE_URL = 'http://localhost:8001'

const API_BASE_URL = (() => {
  const rawValue = import.meta.env.VITE_API_BASE_URL ?? DEFAULT_BASE_URL
  return rawValue.replace(/\/+$/, '')
})()

async function handleResponse<T>(response: Response): Promise<T> {
  if (!response.ok) {
    const text = await response.text()
    throw new Error(text || `Request failed with status ${response.status}`)
  }
  return response.json() as Promise<T>
}

export async function fetchChatReply(sessionId: string, text: string) {
  const formData = new FormData()
  formData.append('session_id', sessionId)
  formData.append('text', text)

  const response = await fetch(`${API_BASE_URL}/chat`, {
    method: 'POST',
    body: formData,
  })
  return handleResponse<ChatResponse>(response)
}

export async function fetchDiagnostics() {
  const response = await fetch(`${API_BASE_URL}/diag`)
  return handleResponse<DiagnosticsPayload>(response)
}

export async function setPatientStatus(sessionId: string, patientStatus: 'new' | 'returning') {
  const formData = new FormData()
  formData.append('session_id', sessionId)
  formData.append('patient_status', patientStatus)

  const response = await fetch(`${API_BASE_URL}/set-patient-status`, {
    method: 'POST',
    body: formData,
  })
  return handleResponse<{ success: boolean; patient_status: string }>(response)
}

