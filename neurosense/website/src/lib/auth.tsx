/* eslint-disable react-refresh/only-export-components -- the provider and its hook belong together */
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import {
  UNAUTHORIZED_EVENT,
  clearPatientId,
  getMe,
  getPatientId,
  listPatients,
  login as apiLogin,
  loginAsGuest as apiLoginAsGuest,
  logout as apiLogout,
  signup as apiSignup,
  setPatientId,
  type User,
} from './api'
import { clearScanGate, disarmSession } from './sessionGate'

type Status = 'loading' | 'ready' | 'offline'

interface AuthState {
  user: User | null
  status: Status
  login: (email: string, password: string) => Promise<User>
  loginAsGuest: () => Promise<User>
  signup: (body: { email: string; password: string; display_name: string; role: 'patient' | 'therapist' }) => Promise<User>
  logout: () => Promise<void>
  refresh: () => Promise<void>
}

const AuthContext = createContext<AuthState | null>(null)

/** Drops everything this browser remembered about the previous user's patient. */
function forgetPatient() {
  clearPatientId()
  clearScanGate()
  disarmSession()
}

/**
 * A therapist's stored patient must be one of their own; otherwise every page would get "403". Picks the first
 * patient they have when the stored one is not theirs. Patients and admins need nothing: the server decides for
 * patients, and admins may open any id.
 */
async function settlePatient(user: User) {
  if (user.role !== 'therapist') return
  try {
    const mine = await listPatients()
    if (mine.some((p) => p.id === getPatientId())) return
    if (mine.length) setPatientId(mine[0].id)
    else clearPatientId()
  } catch {
    /* the pages will show their own errors */
  }
}

async function whoAmI(): Promise<{ user: User | null; status: Status }> {
  try {
    const me = await getMe()
    if (me) await settlePatient(me)
    return { user: me, status: 'ready' }
  } catch {
    return { user: null, status: 'offline' }
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [status, setStatus] = useState<Status>('loading')

  const refresh = useCallback(async () => {
    const result = await whoAmI()
    setUser(result.user)
    setStatus(result.status)
  }, [])

  useEffect(() => {
    let live = true
    void whoAmI().then((result) => {
      if (!live) return
      setUser(result.user)
      setStatus(result.status)
    })
    return () => {
      live = false
    }
  }, [])

  useEffect(() => {
    const ended = () => setUser(null) // the route guard then sends the user to the login page
    window.addEventListener(UNAUTHORIZED_EVENT, ended)
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, ended)
  }, [])

  const login = useCallback(async (email: string, password: string) => {
    const me = await apiLogin(email, password)
    forgetPatient()
    await settlePatient(me)
    setUser(me)
    setStatus('ready')
    return me
  }, [])

  const loginAsGuest = useCallback(async () => {
    const me = await apiLoginAsGuest()
    forgetPatient()
    setUser(me)
    setStatus('ready')
    return me
  }, [])

  const signup = useCallback(async (body: { email: string; password: string; display_name: string; role: 'patient' | 'therapist' }) => {
    const me = await apiSignup(body)
    forgetPatient()
    await settlePatient(me)
    setUser(me)
    setStatus('ready')
    return me
  }, [])

  const logout = useCallback(async () => {
    await apiLogout()
    forgetPatient()
    setUser(null)
  }, [])

  const value = useMemo(
    () => ({ user, status, login, loginAsGuest, signup, logout, refresh }),
    [user, status, login, loginAsGuest, signup, logout, refresh],
  )
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside <AuthProvider>')
  return ctx
}

export const ROLE_LABEL: Record<User['role'], string> = { admin: 'Admin', therapist: 'Therapist', patient: 'Patient' }
