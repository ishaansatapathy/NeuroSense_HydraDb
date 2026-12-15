/**
 * Base URL for API calls. The default '' means same origin: Vite's dev proxy and the nginx in the Docker image both forward `/api` to FastAPI.
 * Set VITE_API_URL in `.env` for production or if the backend runs elsewhere.
 */
import type { MoveSuggestion, NextMovesRecord } from './moveSuggest'
import type { PoseLevels } from './twinCoach'
import type { PoseStreaks } from './poseLadder'
import type { HandReference } from './handReference'

const API = import.meta.env.VITE_API_URL ?? ''

function apiUrl(path: string) {
  const p = path.startsWith('/') ? path : `/${path}`
  return `${API}${p}`
}

const PATIENT_KEY = 'nh_patient_id'
export const PATIENT_ID_PATTERN = /^[A-Za-z0-9_-]{1,64}$/

/** Which patient this browser is acting as. Sent as X-Patient-Id; the server keeps each patient's data apart. */
export function getPatientId(): string {
  try {
    const v = localStorage.getItem(PATIENT_KEY)
    if (v && PATIENT_ID_PATTERN.test(v)) return v
  } catch {
    /* storage blocked */
  }
  return 'default'
}

export function clearPatientId(): void {
  try {
    localStorage.removeItem(PATIENT_KEY)
  } catch {
    /* storage blocked */
  }
}

export function setPatientId(id: string): void {
  if (!PATIENT_ID_PATTERN.test(id)) throw new Error('Patient id: 1-64 letters, digits, "_" or "-"')
  try {
    localStorage.setItem(PATIENT_KEY, id)
  } catch {
    /* storage blocked */
  }
}

/** Fired when the server says the login has ended (expired, logged out elsewhere, password changed). */
export const UNAUTHORIZED_EVENT = 'nh-unauthorized'
/** Fired when the server refuses health-data work because the patient has not consented (403 "consent_required"). */
export const CONSENT_REQUIRED_EVENT = 'nh-consent-required'

/**
 * Every API call goes through here. The login itself is an HttpOnly cookie the browser sends on its own, so no
 * token is ever readable by page scripts. X-Patient-Id picks which patient a therapist is working on; the server
 * ignores it for patient accounts and refuses patients a therapist is not assigned to.
 */
async function apiFetch(path: string, init: RequestInit = {}) {
  const headers = new Headers(init.headers)
  headers.set('X-Patient-Id', getPatientId())
  const res = await fetch(apiUrl(path), { ...init, headers, credentials: 'same-origin' })
  if (res.status === 401 && !path.startsWith('/api/auth/')) {
    window.dispatchEvent(new Event(UNAUTHORIZED_EVENT))
  }
  if (res.status === 403) {
    // read a copy, so the caller can still read the body
    res.clone().json()
      .then(j => {
        if (j?.detail === 'consent_required') window.dispatchEvent(new Event(CONSENT_REQUIRED_EVENT))
      })
      .catch(() => {})
  }
  return res
}

async function errorText(res: Response, fallback: string): Promise<string> {
  try {
    const j = await res.json()
    if (typeof j.detail === 'string') return j.detail
    if (Array.isArray(j.detail) && j.detail[0]?.msg) return String(j.detail[0].msg)
  } catch {
    /* not JSON */
  }
  if (res.status === 429) return 'Too many attempts. Please wait a few minutes and try again.'
  return fallback
}

// ---- accounts --------------------------------------------------------------------------------------
export type Role = 'admin' | 'therapist' | 'patient'

export interface User {
  id: string
  email: string
  role: Role
  display_name: string
  patient_id: string | null
}

export interface PatientRow {
  id: string
  name: string
  therapist_id: string | null
}

/** The logged-in user, or null when nobody is logged in. Throws only when the server cannot be reached. */
export async function getMe(): Promise<User | null> {
  const res = await apiFetch('/api/auth/me')
  if (res.status === 401) return null
  if (!res.ok) throw new Error(`Server error (${res.status})`)
  return (await res.json()).user
}

export async function login(email: string, password: string): Promise<User> {
  const res = await apiFetch('/api/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password }),
  })
  if (!res.ok) throw new Error(await errorText(res, 'Could not log in.'))
  return (await res.json()).user
}

/** Password-free, restricted patient session used for presentations. */
export async function loginAsGuest(): Promise<User> {
  const res = await apiFetch('/api/auth/guest', { method: 'POST' })
  if (!res.ok) throw new Error(await errorText(res, 'Could not start the guest demo.'))
  return (await res.json()).user
}

export async function signup(body: {
  email: string
  password: string
  display_name: string
  role: 'patient' | 'therapist'
}): Promise<User> {
  const res = await apiFetch('/api/auth/signup', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) throw new Error(await errorText(res, 'Could not create the account.'))
  return (await res.json()).user
}

export async function logout(): Promise<void> {
  await apiFetch('/api/auth/logout', { method: 'POST' }).catch(() => undefined)
}

export async function changePassword(currentPassword: string, newPassword: string): Promise<void> {
  const res = await apiFetch('/api/auth/change-password', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
  })
  if (!res.ok) throw new Error(await errorText(res, 'Could not change the password.'))
}

/** Patients this therapist (or admin) may open. */
export async function listPatients(): Promise<PatientRow[]> {
  const res = await apiFetch('/api/patients')
  if (!res.ok) throw new Error(await errorText(res, 'Could not load patients.'))
  return res.json()
}

export interface NewPatient {
  patient_id: string
  name?: string
  age?: number
  affected_side?: string
  login_email?: string
  login_password?: string
}

export async function createPatient(body: NewPatient): Promise<PatientRow> {
  const res = await apiFetch('/api/patients', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) throw new Error(await errorText(res, 'Could not create the patient.'))
  return (await res.json()).patient
}

export async function uploadScan(file: File) {
  const form = new FormData()
  form.append('file', file)
  const res = await apiFetch('/api/scan/upload', { method: 'POST', body: form })
  if (!res.ok) {
    const t = await res.text()
    let detail = t
    try {
      const j = JSON.parse(t)
      detail = j.detail ?? t
    } catch {
      /* use text */
    }
    throw new Error(typeof detail === 'string' ? detail : `Upload failed (${res.status})`)
  }
  return res.json()
}

/**
 * Object URL of the Grad-CAM overlay for a stroke result (revoke it when done), or null when there is none:
 * Normal results, a missing image or no loaded model. Goes through fetch because an <img> cannot send X-Patient-Id.
 */
export async function getScanHeatmap(scanId: string): Promise<string | null> {
  const res = await apiFetch(`/api/scan/${encodeURIComponent(scanId)}/heatmap`)
  if (!res.ok) return null
  return URL.createObjectURL(await res.blob())
}

// ---- assistant ---------------------------------------------------------------------------------
export interface AssistantSource {
  n: number
  doc_id: string
  chunk_id: string
  title: string
  section: string
  url: string
  attribution: string
}

export interface AssistantReply {
  answer: string
  category: 'answer' | 'emergency' | 'diagnosis' | 'medication' | 'out_of_scope'
  sources: AssistantSource[]
  used_patient_data: boolean
  disclaimer: string
}

export async function askAssistant(
  question: string,
  lang: string,
  history: { q: string; a: string }[],
): Promise<AssistantReply> {
  const res = await apiFetch('/api/assistant/ask', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question, lang, history }),
  })
  if (!res.ok) {
    const fallback = res.status === 503 ? 'The assistant is not available right now.' : `The assistant could not answer (${res.status}).`
    throw new Error(await errorText(res, fallback))
  }
  return res.json()
}

// ---- suggested moves for the next session ------------------------------------------------------------
/** The patient's suggestions, or null when there are none. Throws when the server cannot be reached. */
export async function getNextMoves(): Promise<NextMovesRecord | null> {
  const res = await apiFetch('/api/patient/next-moves')
  if (!res.ok) throw new Error(await errorText(res, 'Could not load the suggested moves.'))
  return (await res.json()).next_moves ?? null
}

/** Replace the patient's suggestions; an empty list clears them. */
export async function putNextMoves(suggestions: MoveSuggestion[]): Promise<void> {
  const res = await apiFetch('/api/patient/next-moves', {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ suggestions }),
  })
  if (!res.ok) throw new Error(await errorText(res, 'Could not save the suggested moves.'))
}

// ---- what carries into the next session ----------------------------------------------------------
export interface ProgressState {
  /** Poses still eased when the last session ended: 1 = easier form, 2 = easier and a lower bar. */
  pose_levels: PoseLevels
  /** Clean sessions in a row per pose; two step it up the progression ladder. */
  pose_streaks?: PoseStreaks
  next_difficulty: 'easy' | 'medium' | 'hard' | null
  reasons: string[]
  at?: string
}

/** The patient's carry-over, or null when nothing carries. Throws when the server cannot be reached. */
export async function getProgressState(): Promise<ProgressState | null> {
  const res = await apiFetch('/api/patient/progress-state')
  if (!res.ok) throw new Error(await errorText(res, 'Could not load the last session.'))
  return (await res.json()).progress_state ?? null
}

/** Replace the carry-over after a session; nothing eased and no difficulty clears it. */
export async function putProgressState(state: Omit<ProgressState, 'at'>): Promise<void> {
  const res = await apiFetch('/api/patient/progress-state', {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(state),
  })
  if (!res.ok) throw new Error(await errorText(res, 'Could not save this session for next time.'))
}

// ---- clinic dashboard ----------------------------------------------------------------------------
export interface ClinicAlert {
  code: 'scan_review' | 'high_strain' | 'declining' | 'inactive' | 'no_scan' | 'no_sessions'
  level: 'alert' | 'warn' | 'info'
  text: string
}

export interface ClinicPatient {
  id: string
  name: string
  therapist_id: string | null
  therapist_name: string | null
  latest_scan: { scan_id: string; label: string; uploaded_at: string; needs_review: boolean; p_stroke: number | null } | null
  sessions: number
  last_session_at: string | null
  days_since_session: number | null
  recent_match_pct: number | null
  recent_peak_strain: number | null
  trend: 'improving' | 'declining' | 'stable' | 'not_enough_data'
  alerts: ClinicAlert[]
  /** Moves suggested for the next session, from the fingers that lagged in the last one. */
  next_moves: NextMovesRecord | null
}

export interface ClinicOverview {
  generated_at: string
  totals: { patients: number; active_last_7_days: number; needing_attention: number; sessions: number }
  alert_counts: Partial<Record<ClinicAlert['code'], number>>
  patients: ClinicPatient[]
  rules: { high_strain: number; inactive_days: number; recent_sessions: number }
}

export async function getClinicOverview(): Promise<ClinicOverview> {
  const res = await apiFetch('/api/clinic/overview')
  if (!res.ok) throw new Error(await errorText(res, 'Could not load the clinic overview.'))
  return res.json()
}

export async function getScans() {
  const res = await apiFetch('/api/scans')
  return res.json()
}

export async function getLatestScanAnalysis() {
  const res = await apiFetch('/api/scan/latest-analysis')
  return res.json()
}

/** The patient's healthy-hand reference, or null when none was recorded. Throws when the server cannot be reached. */
export async function getHandReference(): Promise<HandReference | null> {
  const res = await apiFetch('/api/hand/reference')
  if (!res.ok) throw new Error(await errorText(res, 'Could not load the healthy-hand reference.'))
  return (await res.json()).hand_reference ?? null
}

/** Replace the reference with this recording; no poses clears it. */
export async function putHandReference(ref: Omit<HandReference, 'at'>): Promise<HandReference | null> {
  const res = await apiFetch('/api/hand/reference', {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(ref),
  })
  if (!res.ok) throw new Error(await errorText(res, 'Could not save the healthy-hand reference.'))
  return (await res.json()).hand_reference ?? null
}

export async function startSession(config: {
  affected_hand: string
  exercises: string[]
  difficulty: string
  duration_minutes: number
}) {
  const res = await apiFetch('/api/session/start', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(config),
  })
  return res.json()
}

export async function endSession(id: string) {
  const res = await apiFetch(`/api/session/${id}/end`, { method: 'POST' })
  return res.json()
}

export async function updateSession(
  id: string,
  update: { score: number; gesture: string; match_pct: number; frustration?: number },
) {
  const res = await apiFetch(`/api/session/${id}/update`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(update),
  })
  return res.json()
}

export async function isElevenLabsAvailable(): Promise<boolean> {
  try {
    const res = await apiFetch('/api/voice/tts/available')
    if (!res.ok) return false
    const data = await res.json()
    return Boolean(data.elevenlabs)
  } catch {
    return false
  }
}

/** Returns an object URL for ElevenLabs speech, or null so the caller can fall back to browser TTS. */
export async function fetchTTS(text: string, lang: string): Promise<string | null> {
  try {
    const res = await apiFetch('/api/voice/tts', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text, lang }),
    })
    if (!res.ok) return null
    return URL.createObjectURL(await res.blob())
  } catch {
    return null
  }
}

/** Downloads this patient's PDF progress report. A plain link cannot send the X-Patient-Id header, so it goes through fetch. */
export async function downloadReport(): Promise<void> {
  const res = await apiFetch('/api/report/pdf')
  if (!res.ok) {
    throw new Error(res.status === 503 ? 'Database unavailable. Please try again shortly.' : await errorText(res, `Could not create the report (${res.status})`))
  }
  const url = URL.createObjectURL(await res.blob())
  const a = document.createElement('a')
  a.href = url
  a.download = `rehab-report-${getPatientId()}.pdf`
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 10_000)
}

export async function getSessions() {
  const res = await apiFetch('/api/sessions')
  return res.json()
}

export async function getPatient() {
  const res = await apiFetch('/api/patient')
  return res.json()
}

export async function updatePatient(profile: Record<string, unknown>) {
  const res = await apiFetch('/api/patient', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(profile),
  })
  return res.json()
}

export async function generateVoices() {
  const res = await apiFetch('/api/voice/generate', { method: 'POST' })
  return res.json()
}

export async function getVoiceStatus() {
  const res = await apiFetch('/api/voice/status')
  return res.json()
}

export function voiceUrl(key: string) {
  return apiUrl(`/api/voice/play/${key}`)
}

export interface RehabRecommendRequest {
  stroke_type: string
  brain_region: string
  affected_side: string
  current_difficulty: string
  session_num: number
  scan_confidence: number
  lesion_coverage_pct: number
  zones_affected: number
  avg_severity: number
  avg_match_pct: number
  /** 0-1 strain from the last session; the server eases or holds difficulty when it is high. */
  avg_frustration?: number
  session_score: number
  scan_id?: string
  /** Match 0-1 of the latest sessions, oldest first: three steady highs step up, three falls in a row hold. */
  recent_match_pcts?: number[]
}

export interface RehabRecommendation {
  source: 'ml_model' | 'rule_based_fallback'
  plan_id: string
  plan_label: string
  plan_description: string
  plan_confidence: number | null
  recommended_difficulty: string
  exercises: string[]
  reasoning: string[]
  /** The reasoning line about difficulty on its own, for showing next to the level. */
  difficulty_reason?: string
  model_accuracy: { plan: number | null; difficulty: number | null } | null
}

export async function getRehabRecommendation(
  req: Partial<RehabRecommendRequest>,
): Promise<RehabRecommendation> {
  const res = await apiFetch('/api/rehab/recommend', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(req),
  })
  return res.json()
}

export async function logRehabSession(entry: Record<string, unknown>) {
  const res = await apiFetch('/api/rehab/log', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(entry),
  })
  return res.json()
}

export interface RehabProgressPoint {
  session_id: string
  started_at: string
  avg_match_pct: number
  /** 0-1 */
  avg_frustration: number
  score: number
  exercises_completed: number
  difficulty: string
}

export interface RehabProgress {
  total_sessions: number
  streak_sessions: number
  /** 'not_enough_data' until there are two completed sessions */
  trend: 'improving' | 'declining' | 'stable' | 'not_enough_data'
  history: RehabProgressPoint[]
}

export async function getRehabProgress(): Promise<RehabProgress> {
  const res = await apiFetch('/api/rehab/progress')
  return res.json()
}


// ---- consent, data export, deletion, access log ---------------------------------------------------------------------
export interface ConsentRecord {
  version: string
  accepted_at: string
  recorded_by: string
  recorder_role: Role
  method: 'self' | 'recorded_by_staff'
}

export interface ConsentInfo {
  text: { version: string; title: string; points: string[] }
  consent: ConsentRecord | null
  /** The patient agreed to the version in force now. */
  current: boolean
  /** The server enforces consent (it does unless switched off for local experiments). */
  required: boolean
}

export async function getConsent(): Promise<ConsentInfo> {
  const res = await apiFetch('/api/patient/consent')
  if (!res.ok) throw new Error(await errorText(res, 'Could not load the consent status.'))
  return res.json()
}

/** Agree to the version shown, or withdraw (accept = false). */
export async function decideConsent(version: string, accept: boolean): Promise<void> {
  const res = await apiFetch('/api/patient/consent', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ version, accept }),
  })
  if (!res.ok) throw new Error(await errorText(res, 'Could not save your decision.'))
}

/** Downloads everything stored about this patient as one JSON file. */
export async function downloadMyData(): Promise<void> {
  const res = await apiFetch('/api/patient/export')
  if (!res.ok) throw new Error(await errorText(res, 'Could not prepare your data.'))
  const url = URL.createObjectURL(await res.blob())
  const a = document.createElement('a')
  a.href = url
  a.download = `neurosense-${getPatientId()}-data.json`
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 10_000)
}

export const DELETE_CONFIRMATION = 'DELETE MY DATA'

export interface DeletionResult {
  scans: number
  sessions: number
  rehab_logs: number
  accounts: number
  image_files: number
}

/** Permanently deletes everything stored about this patient. `confirm` must be the typed confirmation. */
export async function deleteMyData(confirm: string): Promise<DeletionResult> {
  const res = await apiFetch('/api/patient/delete', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ confirm }),
  })
  if (!res.ok) throw new Error(await errorText(res, 'Could not delete the data.'))
  return (await res.json()).deleted
}

export interface AccessLogEntry {
  at: string
  actor_role: Role | null
  action: string
  status: number | null
}

export async function getAccessLog(): Promise<AccessLogEntry[]> {
  const res = await apiFetch('/api/patient/access-log')
  if (!res.ok) throw new Error(await errorText(res, 'Could not load the access log.'))
  return (await res.json()).entries
}
