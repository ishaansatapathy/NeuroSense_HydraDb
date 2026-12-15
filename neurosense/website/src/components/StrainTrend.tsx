import { useEffect, useState } from 'react'
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Gauge, Minus, TrendingDown, TrendingUp } from 'lucide-react'
import { getRehabProgress, type RehabProgress } from '../lib/api'

/** Strain at or above this eases the next session's difficulty (rehab_recommender.apply_frustration, clinic.HIGH_STRAIN). */
const HIGH_STRAIN_PCT = 55
// Single series, so no legend: the title names it. Light graphite, matching the monochrome design system; not a
// status colour, well above 3:1 on the dark surface.
const STRAIN_COLOR = '#e4e4e7'

interface Point {
  label: string
  when: string
  strain: number
  match: number
}

function StrainTooltip({ active, payload }: { active?: boolean; payload?: { payload: Point }[] }) {
  if (!active || !payload?.length) return null
  const p = payload[0].payload
  return (
    <div className="rounded-lg border border-white/10 bg-neutral-900/95 px-3 py-2 text-xs shadow-xl">
      <p className="mb-1 font-medium text-foreground/85">
        Session {p.label.slice(1)} · {p.when}
      </p>
      <p className="flex items-center gap-1.5 text-foreground/75">
        <span className="inline-block h-2 w-2 rounded-full" style={{ background: STRAIN_COLOR }} aria-hidden />
        Strain <span className="ml-auto pl-3 font-semibold tabular-nums text-foreground">{p.strain}%</span>
      </p>
      <p className="text-foreground/55">
        Hand-pose match <span className="float-right pl-3 tabular-nums">{p.match}%</span>
      </p>
    </div>
  )
}

const TREND_TEXT: Record<RehabProgress['trend'], string> = {
  improving: 'Match is improving',
  declining: 'Match is falling',
  stable: 'Match is steady',
  not_enough_data: 'Trend after two sessions',
}

function mean(values: number[]): number | null {
  return values.length ? Math.round(values.reduce((a, b) => a + b, 0) / values.length) : null
}

/** Strain per completed session, with the level at which the app eases difficulty, and the match trend. */
export default function StrainTrend() {
  const [progress, setProgress] = useState<RehabProgress | null>(null)

  useEffect(() => {
    let live = true
    void getRehabProgress()
      .then((p) => live && setProgress(p))
      .catch(() => undefined)
    return () => {
      live = false
    }
  }, [])

  if (!progress || progress.history.length === 0) return null

  const data: Point[] = progress.history.map((h, i) => ({
    label: `S${i + 1}`,
    when: new Date(h.started_at).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }),
    strain: Math.round(h.avg_frustration * 100),
    match: Math.round(h.avg_match_pct),
  }))
  const strains = data.map((d) => d.strain)
  const recent = mean(strains.slice(-3))
  const before = mean(strains.slice(-6, -3))
  const highCount = strains.filter((s) => s >= HIGH_STRAIN_PCT).length
  const TrendIcon = progress.trend === 'improving' ? TrendingUp : progress.trend === 'declining' ? TrendingDown : Minus

  return (
    <section className="liquid-glass rounded-2xl border border-white/6 p-6" aria-labelledby="strain-title">
      <div className="mb-1 flex flex-wrap items-center justify-between gap-2">
        <h2 id="strain-title" className="flex items-center gap-2 text-lg font-semibold">
          <Gauge className="h-5 w-5 text-foreground/60" aria-hidden /> Strain per completed session
        </h2>
        <span className="inline-flex items-center gap-1.5 rounded-full border border-white/10 bg-white/5 px-2.5 py-1 text-xs text-foreground/75">
          <TrendIcon className="h-3.5 w-3.5" aria-hidden /> {TREND_TEXT[progress.trend]}
        </span>
      </div>
      <p className="mb-4 text-sm text-foreground/55">
        {recent !== null && (
          <>
            Last {Math.min(3, strains.length)} sessions averaged <span className="font-semibold text-foreground/85">{recent}%</span> strain
            {before !== null && <> (the three before: {before}%)</>}.{' '}
          </>
        )}
        {highCount > 0
          ? `${highCount} of ${strains.length} sessions reached ${HIGH_STRAIN_PCT}% or more, where the next session gets easier.`
          : `No session reached ${HIGH_STRAIN_PCT}%, where the next session would get easier.`}
      </p>

      <ResponsiveContainer width="100%" height={240}>
        <LineChart data={data} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
          <CartesianGrid stroke="rgba(255,255,255,0.06)" vertical={false} />
          <XAxis dataKey="label" stroke="#555" tick={{ fill: '#888', fontSize: 11 }} tickLine={false} />
          <YAxis
            stroke="#555"
            tick={{ fill: '#888', fontSize: 11 }}
            tickLine={false}
            domain={[0, 100]}
            ticks={[0, 25, 50, 75, 100]}
            tickFormatter={(v: number) => `${v}%`}
            width={44}
          />
          <Tooltip content={<StrainTooltip />} cursor={{ stroke: 'rgba(255,255,255,0.25)', strokeWidth: 1 }} />
          <ReferenceLine
            y={HIGH_STRAIN_PCT}
            stroke="rgba(255,255,255,0.35)"
            strokeDasharray="5 5"
            label={{ value: `eases at ${HIGH_STRAIN_PCT}%`, position: 'insideTopRight', fill: '#9ca3af', fontSize: 11 }}
          />
          <Line
            type="monotone"
            dataKey="strain"
            name="Strain"
            stroke={STRAIN_COLOR}
            strokeWidth={2}
            dot={{ r: 4, fill: STRAIN_COLOR, stroke: '#0c0a12', strokeWidth: 2 }}
            activeDot={{ r: 6, fill: STRAIN_COLOR, stroke: '#0c0a12', strokeWidth: 2 }}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>

      <details className="mt-3 text-xs text-foreground/55">
        <summary className="cursor-pointer select-none hover:text-foreground/80">Show as a table</summary>
        <table className="mt-2 w-full text-left">
          <thead className="text-foreground/40">
            <tr>
              <th className="py-1 font-medium">Session</th>
              <th className="py-1 font-medium">When</th>
              <th className="py-1 text-right font-medium">Strain</th>
              <th className="py-1 text-right font-medium">Match</th>
            </tr>
          </thead>
          <tbody className="tabular-nums">
            {data.map((d) => (
              <tr key={d.label} className="border-t border-white/5">
                <td className="py-1">{d.label.slice(1)}</td>
                <td className="py-1">{d.when}</td>
                <td className="py-1 text-right">{d.strain}%</td>
                <td className="py-1 text-right">{d.match}%</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
      <p className="mt-2 text-[11px] text-foreground/35">
        Strain is estimated from facial effort on the webcam: a rough signal, not a medical measurement.
      </p>
    </section>
  )
}
