import { useState, type FormEvent } from 'react'
import { Link, Navigate, useSearchParams } from 'react-router-dom'
import { Brain, Loader2, Play, Stethoscope, UserRound } from 'lucide-react'
import { useAuth } from '../lib/auth'
import { safeNext } from '../lib/safeNext'

type Mode = 'login' | 'signup'
type Role = 'patient' | 'therapist'

const field =
  'w-full rounded-lg border border-white/10 bg-black/40 px-3 py-2.5 text-sm text-zinc-100 outline-none transition-colors placeholder:text-zinc-600 focus:border-white/30'

export default function Login() {
  const { user, login, loginAsGuest, signup } = useAuth()
  const [params, setParams] = useSearchParams()
  const next = safeNext(params.get('next'))
  const [mode, setMode] = useState<Mode>(params.get('mode') === 'signup' ? 'signup' : 'login')
  const [role, setRole] = useState<Role>('patient')
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  // Where to go once logged in. One redirect only: navigating here as well as redirecting below raced and could
  // leave the address bar on one page while showing another.
  const [dest, setDest] = useState<string | null>(null)

  if (user) return <Navigate to={dest ?? next} replace />

  const switchMode = (m: Mode) => {
    setMode(m)
    setError('')
    const p = new URLSearchParams(params)
    if (m === 'signup') p.set('mode', 'signup')
    else p.delete('mode')
    setParams(p, { replace: true })
  }

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    setBusy(true)
    // a new patient starts with a scan, unless they were on their way somewhere specific
    setDest(mode === 'signup' && role === 'patient' && next === '/dashboard' ? '/scan' : next)
    try {
      if (mode === 'login') await login(email.trim(), password)
      else await signup({ email: email.trim(), password, display_name: name.trim(), role })
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Something went wrong.')
      setPassword('')
    } finally {
      setBusy(false)
    }
  }

  const continueAsGuest = async () => {
    setError('')
    setBusy(true)
    setDest(next)
    try {
      await loginAsGuest()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not start the guest demo.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="flex min-h-screen flex-col items-center justify-center px-4 py-12">
      <Link to="/" className="mb-8 flex items-center gap-2" aria-label="RehabTwin home">
        <span className="flex h-7 w-7 items-center justify-center rounded-md border border-white/15 bg-white/[0.04]">
          <Brain className="h-4 w-4 text-zinc-200" aria-hidden />
        </span>
        <span className="font-display text-2xl leading-none text-zinc-100">RehabTwin</span>
      </Link>

      <div className="card w-full max-w-sm rounded-2xl p-7 shadow-[0_40px_120px_-40px_rgba(0,0,0,0.9)]">
        <h1 className="text-center text-4xl">
          {mode === 'login' ? (
            <>Welcome <span className="italic text-zinc-400">back</span></>
          ) : (
            <>Create your <span className="italic text-zinc-400">account</span></>
          )}
        </h1>
        <p className="mt-2 text-center text-sm text-zinc-500">
          {mode === 'login' ? 'Log in to continue your rehabilitation.' : 'Patients and therapists can sign up here.'}
        </p>

        {/* mode switch */}
        <div className="mt-6 grid grid-cols-2 rounded-lg border border-white/10 bg-black/30 p-1 text-sm" role="tablist">
          {(['login', 'signup'] as const).map((m) => (
            <button
              key={m}
              type="button"
              role="tab"
              aria-selected={mode === m}
              onClick={() => switchMode(m)}
              className={`rounded-md py-1.5 transition-colors ${mode === m ? 'bg-white/10 text-zinc-100' : 'text-zinc-500 hover:text-zinc-300'}`}
            >
              {m === 'login' ? 'Log in' : 'Create account'}
            </button>
          ))}
        </div>

        <form onSubmit={submit} className="mt-5 space-y-4" aria-describedby={error ? 'auth-error' : undefined}>
          {mode === 'signup' && (
            <>
              <fieldset>
                <legend className="mb-1.5 text-xs text-zinc-400">I am a</legend>
                <div className="grid grid-cols-2 gap-2">
                  {([
                    { r: 'patient', label: 'Patient', icon: UserRound },
                    { r: 'therapist', label: 'Therapist', icon: Stethoscope },
                  ] as const).map(({ r, label, icon: Icon }) => (
                    <button
                      key={r}
                      type="button"
                      onClick={() => setRole(r)}
                      aria-pressed={role === r}
                      className={`flex items-center justify-center gap-2 rounded-lg border px-3 py-2.5 text-sm transition-colors ${
                        role === r ? 'border-white/40 bg-white/[0.08] text-zinc-100' : 'border-white/10 text-zinc-400 hover:border-white/20'
                      }`}
                    >
                      <Icon className="h-4 w-4" aria-hidden /> {label}
                    </button>
                  ))}
                </div>
              </fieldset>
              <label className="block space-y-1.5">
                <span className="text-xs text-zinc-400">Full name</span>
                <input value={name} onChange={(e) => setName(e.target.value)} maxLength={120} required autoComplete="name"
                  placeholder="Asha Rao" className={field} />
              </label>
            </>
          )}
          <label className="block space-y-1.5">
            <span className="text-xs text-zinc-400">Email</span>
            <input type="email" autoComplete="username" required autoFocus value={email} maxLength={254}
              onChange={(e) => setEmail(e.target.value)} placeholder="you@example.com" className={field} />
          </label>
          <label className="block space-y-1.5">
            <span className="text-xs text-zinc-400">Password</span>
            <input type="password" required value={password} maxLength={200}
              minLength={mode === 'signup' ? 10 : undefined}
              autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={mode === 'signup' ? 'At least 10 characters' : ''} className={field} />
          </label>

          {error && (
            <p id="auth-error" role="alert" className="rounded-lg border border-red-500/25 bg-red-500/10 px-3 py-2 text-sm text-red-200">
              {error}
            </p>
          )}

          <button type="submit" disabled={busy} className="btn-primary w-full disabled:opacity-60">
            {busy && <Loader2 className="h-4 w-4 animate-spin" aria-hidden />}
            {mode === 'login' ? (busy ? 'Logging in…' : 'Log in') : busy ? 'Creating account…' : 'Create account'}
          </button>
        </form>

        {mode === 'login' && (
          <div className="mt-5">
            <div className="flex items-center gap-3 text-[11px] uppercase tracking-[0.16em] text-zinc-600">
              <span className="h-px flex-1 bg-white/10" />
              Presentation mode
              <span className="h-px flex-1 bg-white/10" />
            </div>
            <button
              type="button"
              disabled={busy}
              onClick={() => void continueAsGuest()}
              className="mt-4 flex w-full items-center justify-center gap-2 rounded-lg border border-violet-400/30 bg-violet-500/10 px-4 py-2.5 text-sm font-medium text-violet-100 transition-colors hover:bg-violet-500/20 disabled:opacity-60"
            >
              {busy ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : <Play className="h-4 w-4" aria-hidden />}
              Continue as Guest
            </button>
            <p className="mt-2 text-center text-[11px] text-zinc-600">No email or password needed. Demo patient access only.</p>
          </div>
        )}

        <p className="mt-5 text-center text-xs text-zinc-500">
          {mode === 'login' ? (
            <>New here? <button type="button" onClick={() => switchMode('signup')} className="text-zinc-300 underline-offset-2 hover:underline">Create an account</button></>
          ) : (
            <>Already have an account? <button type="button" onClick={() => switchMode('login')} className="text-zinc-300 underline-offset-2 hover:underline">Log in</button></>
          )}
        </p>
      </div>
      <p className="mt-6 max-w-sm text-center text-[11px] leading-relaxed text-zinc-600">
        Research prototype, not a medical device. Use your own or synthetic data only.
      </p>
    </main>
  )
}
