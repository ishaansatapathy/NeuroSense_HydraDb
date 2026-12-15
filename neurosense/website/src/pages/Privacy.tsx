/**
 * Privacy & my data: the patient's (or, for staff, the selected patient's) consent, a download of everything stored,
 * the access log, and permanent deletion behind a typed confirmation.
 */
import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Download, History, Loader2, ShieldCheck, Trash2 } from 'lucide-react'
import {
  DELETE_CONFIRMATION,
  decideConsent,
  deleteMyData,
  downloadMyData,
  getAccessLog,
  getConsent,
  getPatientId,
  type AccessLogEntry,
  type ConsentInfo,
  type DeletionResult,
} from '../lib/api'
import { useAuth } from '../lib/auth'

/** "POST /api/scan/upload" → "Scan uploaded"; anything unknown is shown as is. */
const ACTIONS: Record<string, string> = {
  'POST /api/scan/upload': 'Scan uploaded',
  'POST /api/session/start': 'Exercise session started',
  'POST /api/session/{session_id}/end': 'Exercise session finished',
  'POST /api/rehab/log': 'Session result saved',
  'PUT /api/patient/progress-state': 'Progress saved for next time',
  'PUT /api/patient/next-moves': 'Suggested moves saved',
  'PUT /api/hand/reference': 'Healthy-hand reference saved',
  'POST /api/patient': 'Profile changed',
  'POST /api/patient/consent': 'Consent changed',
  'GET /api/patient/export': 'All data downloaded',
  'GET /api/report/pdf': 'PDF report created',
  'POST /api/assistant/ask': 'Assistant question',
  'POST /api/patient/delete': 'Data deleted',
  'POST /api/auth/login': 'Login',
  'POST /api/auth/logout': 'Logout',
  'POST /api/patients/{pid}/therapist': 'Therapist assigned',
}

export default function Privacy() {
  const { user, refresh } = useAuth()
  const navigate = useNavigate()
  const [info, setInfo] = useState<ConsentInfo | null>(null)
  const [log, setLog] = useState<AccessLogEntry[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [typed, setTyped] = useState('')
  const [deleted, setDeleted] = useState<DeletionResult | null>(null)
  const staff = user?.role === 'therapist' || user?.role === 'admin'
  const self = staff ? `patient "${getPatientId()}"` : 'you'

  useEffect(() => {
    getConsent().then(setInfo).catch(e => setError(e instanceof Error ? e.message : 'Could not load.'))
    getAccessLog().then(setLog).catch(() => setLog([]))
  }, [])

  const run = async (what: string, f: () => Promise<void>) => {
    setBusy(what)
    setError(null)
    try {
      await f()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Something went wrong.')
    } finally {
      setBusy(null)
    }
  }

  const setConsent = (accept: boolean) =>
    run('consent', async () => {
      if (!info) return
      await decideConsent(info.text.version, accept)
      setInfo(await getConsent())
    })

  const remove = () =>
    run('delete', async () => {
      const out = await deleteMyData(typed)
      setDeleted(out)
      setTyped('')
      if (!staff) {
        // the patient's login went with the data
        await refresh()
        navigate('/', { replace: true })
      }
    })

  return (
    <main className="mx-auto max-w-3xl space-y-6 px-4 py-10 md:px-6">
      <header>
        <h1 className="text-2xl font-semibold">Privacy &amp; my data</h1>
        <p className="text-sm text-foreground/55">
          {staff ? `Managing the data of patient "${getPatientId()}".` : 'What we keep about you, and your choices.'}
        </p>
      </header>
      {error && <p role="alert" className="rounded-lg border border-red-400/30 bg-red-500/10 p-3 text-sm text-red-200">{error}</p>}

      <section className="liquid-glass rounded-2xl p-6">
        <h2 className="mb-2 flex items-center gap-2 text-lg font-semibold">
          <ShieldCheck className="h-5 w-5 text-emerald-400" aria-hidden /> Consent
        </h2>
        {!info ? (
          <Loader2 className="h-4 w-4 animate-spin text-foreground/50" aria-label="Loading" />
        ) : info.current && info.consent ? (
          <>
            <p className="mb-3 text-sm text-foreground/70">
              Given on {new Date(info.consent.accepted_at).toLocaleString()} (version {info.consent.version},{' '}
              {info.consent.method === 'self' ? 'by the patient' : 'recorded by clinic staff'}).
            </p>
            <button
              type="button"
              disabled={busy !== null}
              onClick={() => void setConsent(false)}
              className="rounded-xl border border-amber-400/30 px-4 py-2 text-sm text-amber-200 hover:bg-amber-500/10 disabled:opacity-40"
            >
              Withdraw consent
            </button>
            <p className="mt-2 text-xs text-foreground/40">
              Withdrawing stops new scans, sessions and assistant questions. Existing records stay until you delete them.
            </p>
          </>
        ) : (
          <>
            <p className="mb-2 text-sm text-foreground/70">
              {info.consent ? 'The consent text has changed since it was last given.' : `Consent has not been given for ${self}.`}
            </p>
            <ul className="mb-3 space-y-1.5 text-sm text-foreground/65">
              {info.text.points.map(p => <li key={p}>• {p}</li>)}
            </ul>
            <button
              type="button"
              disabled={busy !== null}
              onClick={() => void setConsent(true)}
              className="rounded-xl bg-emerald-600/85 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-600 disabled:opacity-40"
            >
              {staff ? 'Record consent given in person' : 'I agree'}
            </button>
          </>
        )}
      </section>

      <section className="liquid-glass rounded-2xl p-6">
        <h2 className="mb-2 flex items-center gap-2 text-lg font-semibold">
          <Download className="h-5 w-5 text-sky-400" aria-hidden /> Download everything
        </h2>
        <p className="mb-3 text-sm text-foreground/65">
          One JSON file with the profile, consent, scan results, every session, saved progress and the access log.
        </p>
        <button
          type="button"
          disabled={busy !== null}
          onClick={() => void run('export', downloadMyData)}
          className="flex items-center gap-2 rounded-xl border border-sky-400/30 px-4 py-2 text-sm text-sky-200 hover:bg-sky-500/10 disabled:opacity-40"
        >
          {busy === 'export' && <Loader2 className="h-4 w-4 animate-spin" aria-hidden />} Download my data
        </button>
      </section>

      <section className="liquid-glass rounded-2xl p-6">
        <h2 className="mb-2 flex items-center gap-2 text-lg font-semibold">
          <History className="h-5 w-5 text-violet-300" aria-hidden /> Who changed or read these records
        </h2>
        {!log ? (
          <Loader2 className="h-4 w-4 animate-spin text-foreground/50" aria-label="Loading" />
        ) : log.length === 0 ? (
          <p className="text-sm text-foreground/50">Nothing recorded yet.</p>
        ) : (
          <div className="max-h-80 overflow-y-auto">
            <table className="w-full text-left text-sm">
              <thead className="text-xs uppercase tracking-wider text-foreground/40">
                <tr><th className="py-1 pr-3">When</th><th className="py-1 pr-3">Who</th><th className="py-1 pr-3">What</th><th className="py-1">Result</th></tr>
              </thead>
              <tbody className="text-foreground/70">
                {log.map((e, i) => (
                  <tr key={`${e.at}-${i}`} className="border-t border-white/5">
                    <td className="py-1 pr-3 whitespace-nowrap">{new Date(e.at).toLocaleString()}</td>
                    <td className="py-1 pr-3 capitalize">{e.actor_role ?? '—'}</td>
                    <td className="py-1 pr-3">{ACTIONS[e.action] ?? e.action}</td>
                    <td className="py-1">{e.status !== null && e.status < 400 ? 'done' : 'refused'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="rounded-2xl border border-red-500/25 bg-red-500/5 p-6">
        <h2 className="mb-2 flex items-center gap-2 text-lg font-semibold text-red-200">
          <Trash2 className="h-5 w-5" aria-hidden /> Delete all data
        </h2>
        {deleted ? (
          <p className="text-sm text-foreground/75">
            Deleted: {deleted.scans} scan{deleted.scans === 1 ? '' : 's'} ({deleted.image_files} image file
            {deleted.image_files === 1 ? '' : 's'}), {deleted.sessions} session{deleted.sessions === 1 ? '' : 's'},{' '}
            {deleted.rehab_logs} saved result{deleted.rehab_logs === 1 ? '' : 's'}
            {deleted.accounts ? ' and the patient login' : ''}. A note that the deletion happened stays in the audit log.
          </p>
        ) : (
          <>
            <p className="mb-3 text-sm text-foreground/70">
              Permanently removes the profile, consent, every scan and its image, every session and saved result
              {staff ? ", and the patient's login" : ', and your login'}. This cannot be undone. Download a copy first if you
              want one.
            </p>
            <label className="mb-2 block text-sm text-foreground/60" htmlFor="confirm-delete">
              Type <span className="font-mono font-semibold text-red-200">{DELETE_CONFIRMATION}</span> to confirm
            </label>
            <div className="flex flex-wrap gap-2">
              <input
                id="confirm-delete"
                value={typed}
                onChange={e => setTyped(e.target.value)}
                autoComplete="off"
                className="min-w-0 flex-1 rounded-xl border border-white/10 bg-black/30 px-3 py-2 text-sm"
              />
              <button
                type="button"
                disabled={busy !== null || typed.trim().toUpperCase() !== DELETE_CONFIRMATION}
                onClick={() => void remove()}
                className="flex items-center gap-2 rounded-xl bg-red-600/85 px-4 py-2 text-sm font-medium text-white hover:bg-red-600 disabled:opacity-40"
              >
                {busy === 'delete' && <Loader2 className="h-4 w-4 animate-spin" aria-hidden />} Delete permanently
              </button>
            </div>
          </>
        )}
      </section>
    </main>
  )
}
