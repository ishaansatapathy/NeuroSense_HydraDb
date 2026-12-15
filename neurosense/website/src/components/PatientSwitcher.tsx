import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { Plus, UserRound } from 'lucide-react'
import { createPatient, getPatientId, listPatients, PATIENT_ID_PATTERN, setPatientId, type PatientRow } from '../lib/api'
import { useAuth } from '../lib/auth'
import { clearScanGate, disarmSession } from '../lib/sessionGate'

/**
 * Lets a therapist (or admin) choose which of their patients they are working on, and add new ones. Patients do not
 * see it: their account only ever opens their own record.
 */
export default function PatientSwitcher() {
  const { user } = useAuth()
  const [open, setOpen] = useState(false)
  const [adding, setAdding] = useState(false)
  const [patients, setPatients] = useState<PatientRow[] | null>(null)
  const [loadError, setLoadError] = useState('')
  const box = useRef<HTMLDivElement>(null)
  const current = getPatientId()
  const staff = user?.role === 'therapist' || user?.role === 'admin'

  const load = useCallback(async () => {
    setLoadError('')
    try {
      setPatients(await listPatients())
    } catch (err) {
      setLoadError(err instanceof Error ? err.message : 'Could not load patients.')
    }
  }, [])

  useEffect(() => {
    if (!open) return
    const onDown = (e: MouseEvent) => {
      if (box.current && !box.current.contains(e.target as Node)) setOpen(false)
    }
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false)
    document.addEventListener('mousedown', onDown)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onDown)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  if (!staff) return null

  const switchTo = (id: string) => {
    if (id === current) {
      setOpen(false)
      return
    }
    setPatientId(id)
    // The "scan done" gate is per browser, so a different patient must scan first.
    clearScanGate()
    disarmSession()
    window.location.assign('/dashboard')
  }

  const currentName = patients?.find((p) => p.id === current)?.name

  return (
    <div className="relative" ref={box}>
      <button
        type="button"
        onClick={() => {
          if (!open) void load()
          setOpen(!open)
          setAdding(false)
        }}
        aria-expanded={open}
        className="flex items-center gap-1.5 rounded-lg border border-white/10 bg-white/5 px-2 py-1.5 text-sm text-foreground/70 hover:text-foreground"
        title="Choose patient"
      >
        <UserRound className="h-4 w-4" aria-hidden />
        <span className="max-w-24 truncate">{currentName || current}</span>
      </button>
      {open && (
        <div className="absolute right-0 top-full z-50 mt-2 w-72 rounded-xl border border-white/10 bg-neutral-900 p-3 shadow-xl">
          {adding ? (
            <NewPatientForm
              onCancel={() => setAdding(false)}
              onCreated={(p) => switchTo(p.id)}
            />
          ) : (
            <>
              <p className="mb-2 text-xs text-foreground/55">{user?.role === 'admin' ? 'All patients' : 'Your patients'}</p>
              {loadError && <p role="alert" className="mb-2 text-xs text-red-300">{loadError}</p>}
              {patients === null && !loadError && <p className="text-xs text-foreground/45">Loading…</p>}
              {patients?.length === 0 && (
                <p className="mb-2 text-xs text-foreground/55">No patients yet. Add your first one to start.</p>
              )}
              <ul className="max-h-64 space-y-1 overflow-y-auto">
                {patients?.map((p) => (
                  <li key={p.id}>
                    <button
                      type="button"
                      onClick={() => switchTo(p.id)}
                      aria-current={p.id === current}
                      className={`w-full rounded-lg px-2 py-1.5 text-left text-sm ${
                        p.id === current ? 'bg-violet-600/25 text-foreground' : 'text-foreground/75 hover:bg-white/5'
                      }`}
                    >
                      <span className="block truncate">{p.name || p.id}</span>
                      {p.name && <span className="block truncate text-[11px] text-foreground/40">{p.id}</span>}
                    </button>
                  </li>
                ))}
              </ul>
              <button
                type="button"
                onClick={() => setAdding(true)}
                className="mt-2 flex w-full items-center justify-center gap-1.5 rounded-lg border border-white/10 py-1.5 text-sm text-foreground/75 hover:bg-white/5"
              >
                <Plus className="h-4 w-4" aria-hidden /> New patient
              </button>
            </>
          )}
        </div>
      )}
    </div>
  )
}

function NewPatientForm({
  onCreated,
  onCancel,
}: {
  onCreated: (p: PatientRow) => void
  onCancel: () => void
}) {
  const [id, setId] = useState('')
  const [name, setName] = useState('')
  const [withLogin, setWithLogin] = useState(false)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const idOk = PATIENT_ID_PATTERN.test(id)

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (!idOk) return
    setError('')
    setBusy(true)
    try {
      const created = await createPatient({
        patient_id: id,
        name: name.trim(),
        ...(withLogin ? { login_email: email.trim(), login_password: password } : {}),
      })
      onCreated(created)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not create the patient.')
    } finally {
      setBusy(false)
    }
  }

  const field = 'w-full rounded-lg border border-white/10 bg-black/30 px-2 py-1.5 text-sm outline-none focus:border-violet-400/50'
  return (
    <form onSubmit={submit} className="space-y-2">
      <p className="text-sm font-medium">New patient</p>
      <input autoFocus required placeholder="Patient id, e.g. asha-01" value={id} maxLength={64}
        onChange={(e) => setId(e.target.value.trim())} className={field} aria-label="Patient id" />
      {id && !idOk && <p className="text-xs text-red-300">Use letters, digits, _ or - only.</p>}
      <input placeholder="Name (optional)" value={name} maxLength={200} onChange={(e) => setName(e.target.value)}
        className={field} aria-label="Name" />
      <label className="flex items-center gap-2 text-xs text-foreground/70">
        <input type="checkbox" checked={withLogin} onChange={(e) => setWithLogin(e.target.checked)} />
        Give the patient their own login
      </label>
      {withLogin && (
        <>
          <input type="email" required autoComplete="off" placeholder="Patient's email" value={email} maxLength={254}
            onChange={(e) => setEmail(e.target.value)} className={field} aria-label="Patient email" />
          <input type="password" required autoComplete="new-password" placeholder="Temporary password (10+ characters)"
            minLength={10} maxLength={200} value={password} onChange={(e) => setPassword(e.target.value)} className={field}
            aria-label="Temporary password" />
          <p className="text-[11px] text-foreground/45">Share it with the patient in person; they can change it after logging in.</p>
        </>
      )}
      {error && <p role="alert" className="text-xs text-red-300">{error}</p>}
      <div className="flex gap-2">
        <button type="submit" disabled={!idOk || busy} className="btn-primary flex-1 rounded-lg py-1.5 text-sm disabled:opacity-50">
          {busy ? 'Creating…' : 'Create'}
        </button>
        <button type="button" onClick={onCancel} className="rounded-lg border border-white/10 px-3 py-1.5 text-sm text-foreground/70">
          Cancel
        </button>
      </div>
    </form>
  )
}
