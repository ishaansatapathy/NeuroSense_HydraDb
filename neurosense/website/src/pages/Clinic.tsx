import { useCallback, useEffect, useState } from 'react'
import { Navigate } from 'react-router-dom'
import { AlertTriangle, Info, Loader2, RefreshCw, TrendingDown, TrendingUp, Minus, Users, Activity, BellRing } from 'lucide-react'
import { getClinicOverview, setPatientId, type ClinicAlert, type ClinicOverview, type ClinicPatient } from '../lib/api'
import { GESTURE_LIST } from '../config/gestures'
import { useAuth } from '../lib/auth'
import { fingerName } from '../lib/coachText'
import { cleanMoves } from '../lib/moveSuggest'
import { clearScanGate, disarmSession } from '../lib/sessionGate'

const LEVEL_STYLE: Record<ClinicAlert['level'], string> = {
  alert: 'border-red-500/30 bg-red-500/10 text-red-200',
  warn: 'border-amber-500/30 bg-amber-500/10 text-amber-200',
  info: 'border-white/10 bg-white/5 text-foreground/60',
}

const ALERT_LABEL: Record<ClinicAlert['code'], string> = {
  scan_review: 'Scan needs review',
  high_strain: 'High strain',
  declining: 'Declining',
  inactive: 'Inactive',
  no_scan: 'No scan',
  no_sessions: 'No sessions',
}

function openPatient(id: string) {
  setPatientId(id)
  clearScanGate()
  disarmSession()
  window.location.assign('/dashboard')
}

function Trend({ t }: { t: ClinicPatient['trend'] }) {
  if (t === 'not_enough_data') return <span className="text-foreground/35">–</span>
  const Icon = t === 'improving' ? TrendingUp : t === 'declining' ? TrendingDown : Minus
  const color = t === 'improving' ? 'text-green-400' : t === 'declining' ? 'text-red-400' : 'text-foreground/50'
  return (
    <span className={`inline-flex items-center gap-1 ${color}`}>
      <Icon className="h-3.5 w-3.5" aria-hidden /> {t}
    </span>
  )
}

/** What the twin suggests for this patient's next session: the lagging fingers and the poses that work them. */
function NextMoves({ rec }: { rec: ClinicPatient['next_moves'] }) {
  const items = rec ? cleanMoves(rec.suggestions) : []
  if (!rec || items.length === 0) return <span className="text-foreground/35">–</span>
  return (
    <div className="space-y-1">
      {items.map((s) => (
        <p key={s.finger} className="text-xs">
          <span className="text-yellow-200/90">{fingerName('en', s.finger)}</span>
          <span className="text-foreground/60"> → {s.moves.map((g) => GESTURE_LIST.find((x) => x.id === g)?.label ?? g).join(', ')}</span>
        </p>
      ))}
      <p className="text-[11px] text-foreground/35">{new Date(rec.at).toLocaleDateString()}</p>
    </div>
  )
}

function Tile({ icon: Icon, label, value }: { icon: typeof Users; label: string; value: number }) {
  return (
    <div className="rounded-xl border border-white/10 bg-white/[0.03] p-4">
      <div className="flex items-center gap-2 text-xs text-foreground/50">
        <Icon className="h-4 w-4" aria-hidden /> {label}
      </div>
      <p className="mt-1 text-2xl font-semibold tabular-nums">{value}</p>
    </div>
  )
}

export default function Clinic() {
  const { user } = useAuth()
  const [data, setData] = useState<ClinicOverview | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const staff = user?.role === 'admin' || user?.role === 'therapist'

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      setData(await getClinicOverview())
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not load the clinic overview.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    if (!staff) return
    let live = true
    void getClinicOverview()
      .then((d) => live && setData(d))
      .catch((err) => live && setError(err instanceof Error ? err.message : 'Could not load the clinic overview.'))
    return () => {
      live = false
    }
  }, [staff])

  if (!staff) return <Navigate to="/dashboard" replace />

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-10 md:px-8">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold">Clinic overview</h1>
          <p className="text-sm text-foreground/55">
            {user?.role === 'admin' ? 'All patients' : 'Your patients'}, with the ones needing attention first.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void load()}
          disabled={loading}
          className="flex items-center gap-1.5 rounded-lg border border-white/10 px-3 py-1.5 text-sm text-foreground/70 hover:bg-white/5 disabled:opacity-50"
        >
          <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} aria-hidden /> Refresh
        </button>
      </header>

      {error && (
        <p role="alert" className="rounded-lg border border-red-500/25 bg-red-500/10 px-3 py-2 text-sm text-red-200">
          {error}
        </p>
      )}

      {!data && !error && (
        <div className="flex justify-center py-16 text-foreground/50" role="status">
          <Loader2 className="h-6 w-6 animate-spin" aria-label="Loading" />
        </div>
      )}

      {data && (
        <>
          <section className="grid grid-cols-2 gap-3 md:grid-cols-4" aria-label="Totals">
            <Tile icon={Users} label="Patients" value={data.totals.patients} />
            <Tile icon={BellRing} label="Need attention" value={data.totals.needing_attention} />
            <Tile icon={Activity} label={`Active, last ${data.rules.inactive_days} days`} value={data.totals.active_last_7_days} />
            <Tile icon={TrendingUp} label="Completed sessions" value={data.totals.sessions} />
          </section>

          {data.patients.length === 0 ? (
            <p className="rounded-xl border border-white/10 bg-white/[0.03] p-6 text-center text-sm text-foreground/60">
              No patients yet. Add one from the patient menu in the top bar.
            </p>
          ) : (
            <section className="overflow-x-auto rounded-xl border border-white/10">
              <table className="w-full min-w-[960px] text-left text-sm">
                <thead className="bg-white/[0.03] text-xs uppercase tracking-wider text-foreground/45">
                  <tr>
                    <th className="px-4 py-3 font-medium">Patient</th>
                    <th className="px-4 py-3 font-medium">Latest scan</th>
                    <th className="px-4 py-3 font-medium">Sessions</th>
                    <th className="px-4 py-3 font-medium">Recent match</th>
                    <th className="px-4 py-3 font-medium">Trend</th>
                    <th className="px-4 py-3 font-medium">Alerts</th>
                    <th className="px-4 py-3 font-medium">Next session</th>
                    <th className="px-4 py-3" />
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/5">
                  {data.patients.map((p) => (
                    <tr key={p.id} className="align-top">
                      <td className="px-4 py-3">
                        <p className="font-medium">{p.name || p.id}</p>
                        <p className="text-xs text-foreground/40">
                          {p.id}
                          {user?.role === 'admin' && ` · ${p.therapist_name ?? 'no therapist'}`}
                        </p>
                      </td>
                      <td className="px-4 py-3">
                        {p.latest_scan ? (
                          <>
                            <p>{p.latest_scan.label}</p>
                            <p className="text-xs text-foreground/40">{new Date(p.latest_scan.uploaded_at).toLocaleDateString()}</p>
                          </>
                        ) : (
                          <span className="text-foreground/35">–</span>
                        )}
                      </td>
                      <td className="px-4 py-3 tabular-nums">
                        {p.sessions}
                        {p.days_since_session !== null && (
                          <p className="text-xs text-foreground/40">
                            last {p.days_since_session === 0 ? 'today' : `${p.days_since_session} d ago`}
                          </p>
                        )}
                      </td>
                      <td className="px-4 py-3 tabular-nums">
                        {p.recent_match_pct !== null ? `${p.recent_match_pct}%` : <span className="text-foreground/35">–</span>}
                      </td>
                      <td className="px-4 py-3">
                        <Trend t={p.trend} />
                      </td>
                      <td className="px-4 py-3">
                        {p.alerts.length === 0 ? (
                          <span className="text-xs text-green-400/80">No alerts</span>
                        ) : (
                          <ul className="flex flex-wrap gap-1.5">
                            {p.alerts.map((a) => (
                              <li
                                key={a.code}
                                title={a.text}
                                className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] ${LEVEL_STYLE[a.level]}`}
                              >
                                {a.level === 'info' ? <Info className="h-3 w-3" aria-hidden /> : <AlertTriangle className="h-3 w-3" aria-hidden />}
                                {ALERT_LABEL[a.code]}
                                <span className="sr-only">: {a.text}</span>
                              </li>
                            ))}
                          </ul>
                        )}
                      </td>
                      <td className="px-4 py-3">
                        <NextMoves rec={p.next_moves} />
                      </td>
                      <td className="px-4 py-3 text-right">
                        <button
                          type="button"
                          onClick={() => openPatient(p.id)}
                          className="rounded-lg border border-white/10 px-2.5 py-1 text-xs text-foreground/75 hover:bg-white/5"
                        >
                          Open
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          )}

          <p className="text-xs leading-relaxed text-foreground/40">
            Alerts are fixed rules, not predictions: a scan the model was less than 80% sure of; strain at or above{' '}
            {Math.round(data.rules.high_strain * 100)}% in one of the last {data.rules.recent_sessions} sessions; hand-pose match
            falling by more than 3 points over the last five sessions; no completed session for {data.rules.inactive_days} days.
            Hover an alert for details. "Next session" lists the fingers that lagged most in the patient's last session, as
            measured by the twin, with the poses added to their next plan; it is replaced after every session.
          </p>
        </>
      )}
    </main>
  )
}
