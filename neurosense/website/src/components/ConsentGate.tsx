/**
 * Asks for consent before any health data is processed. Opens when the patient (or the patient a therapist is working
 * on) has not agreed to the consent text in force, and again whenever the server refuses work with
 * "consent_required". A patient agrees for themself; staff record consent the patient gave in person, and the record
 * says so. "Not now" closes it: nothing is processed until consent is given, and reading existing records still works.
 */
import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ShieldCheck, Loader2 } from 'lucide-react'
import { CONSENT_REQUIRED_EVENT, decideConsent, getConsent, getPatientId, type ConsentInfo } from '../lib/api'
import { useAuth } from '../lib/auth'

export default function ConsentGate() {
  const { user } = useAuth()
  const [info, setInfo] = useState<ConsentInfo | null>(null)
  const [open, setOpen] = useState(false)
  const [ticked, setTicked] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const staff = user?.role === 'therapist' || user?.role === 'admin'

  const check = useCallback(async (force = false) => {
    try {
      const i = await getConsent()
      setInfo(i)
      if (i.required && !i.current && (force || user?.role === 'patient')) setOpen(true)
    } catch {
      /* the page itself reports connection problems */
    }
  }, [user?.role])

  useEffect(() => {
    if (user) void check()
  }, [user, check])

  useEffect(() => {
    const onRefused = () => void check(true)
    window.addEventListener(CONSENT_REQUIRED_EVENT, onRefused)
    return () => window.removeEventListener(CONSENT_REQUIRED_EVENT, onRefused)
  }, [check])

  if (!open || !info) return null

  const agree = async () => {
    setBusy(true)
    setError(null)
    try {
      await decideConsent(info.text.version, true)
      setOpen(false)
      setTicked(false)
      setInfo({ ...info, current: true })
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not save your decision.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="fixed inset-0 z-[60] flex items-center justify-center bg-black/75 p-4" role="dialog" aria-modal="true" aria-labelledby="consent-title">
      <div className="w-full max-w-xl rounded-2xl border border-white/10 bg-neutral-950 p-6 shadow-2xl">
        <h2 id="consent-title" className="mb-1 flex items-center gap-2 text-lg font-semibold">
          <ShieldCheck className="h-5 w-5 text-emerald-400" aria-hidden /> {info.text.title}
        </h2>
        <p className="mb-4 text-sm text-foreground/50">
          {staff
            ? `For patient "${getPatientId()}". Record this only if the patient has read and agreed to it with you.`
            : 'Please read this before your first scan, session or question. You can change your mind at any time.'}
        </p>
        <ul className="mb-4 max-h-72 space-y-2 overflow-y-auto pr-1 text-sm text-foreground/75">
          {info.text.points.map(p => (
            <li key={p} className="flex gap-2">
              <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-emerald-400" aria-hidden />
              {p}
            </li>
          ))}
        </ul>
        <label className="mb-4 flex items-start gap-2 text-sm">
          <input type="checkbox" checked={ticked} onChange={e => setTicked(e.target.checked)} className="mt-0.5" />
          <span>
            {staff
              ? 'The patient gave this consent in person. It will be recorded under my account.'
              : 'I have read this and I agree.'}
          </span>
        </label>
        {error && <p role="alert" className="mb-3 text-sm text-red-300">{error}</p>}
        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            disabled={!ticked || busy}
            onClick={() => void agree()}
            className="flex items-center gap-2 rounded-xl bg-emerald-600/85 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-600 disabled:opacity-40"
          >
            {busy && <Loader2 className="h-4 w-4 animate-spin" aria-hidden />}
            {staff ? 'Record consent' : 'Agree'}
          </button>
          <button type="button" onClick={() => setOpen(false)} className="rounded-xl px-3 py-2 text-sm text-foreground/60 hover:bg-white/5">
            Not now
          </button>
          <Link to="/privacy" onClick={() => setOpen(false)} className="ml-auto text-xs text-foreground/45 underline-offset-2 hover:underline">
            Privacy &amp; my data
          </Link>
        </div>
        <p className="mt-3 text-[11px] text-foreground/35">Consent text version {info.text.version}</p>
      </div>
    </div>
  )
}
