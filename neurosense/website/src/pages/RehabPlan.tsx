import { useState, useEffect, useMemo } from 'react'
import { Link } from 'react-router-dom'
import {
  Brain,
  Sparkles,
  ArrowRight,
  TrendingUp,
  TrendingDown,
  Minus,
  Flame,
  Loader2,
  AlertCircle,
  CheckCircle2,
  Gauge,
} from 'lucide-react'
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from 'recharts'
import {
  getLatestScanAnalysis,
  getRehabRecommendation,
  getRehabProgress,
  type RehabRecommendation,
  type RehabProgress,
} from '../lib/api'
import { armSession } from '../lib/sessionGate'
import { GESTURE_LIST } from '../config/gestures'
import MedicalDisclaimer from '../components/MedicalDisclaimer'
import GestureGlyph from '../components/GestureGlyph'

const GESTURE_LABEL: Record<string, string> = Object.fromEntries(
  GESTURE_LIST.map((g) => [g.id, g.label]),
)

const DIFFICULTY_COLOR: Record<string, string> = {
  easy: '#e4e4e7',
  medium: '#fb923c',
  hard: '#f472b6',
}

export default function RehabPlan() {
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [recommendation, setRecommendation] = useState<RehabRecommendation | null>(null)
  const [progress, setProgress] = useState<RehabProgress | null>(null)
  const [scanLabel, setScanLabel] = useState<string>('')

  useEffect(() => {
    let cancelled = false

    async function load() {
      setLoading(true)
      setError(null)
      try {
        const [scan, progressData] = await Promise.all([
          getLatestScanAnalysis(),
          getRehabProgress(),
        ])

        if (cancelled) return

        if (!scan.has_scan) {
          setError('No brain scan found. Upload a scan first to get an AI-driven rehab plan.')
          setLoading(false)
          return
        }

        setProgress(progressData)

        const sa = scan.stroke_analysis ?? {}
        const metrics = sa.scan_metrics ?? {}
        const lastPoint = progressData.history[progressData.history.length - 1]
        const sessionNum = progressData.total_sessions + 1
        const currentDifficulty = lastPoint?.difficulty ?? 'easy'
        const lastMatch = lastPoint ? lastPoint.avg_match_pct / 100 : 0.3

        setScanLabel(scan.classification?.prediction ?? scan.predicted_class ?? 'Unknown')

        const rec = await getRehabRecommendation({
          stroke_type: sa.stroke_type ?? scan.predicted_class ?? 'Normal',
          brain_region: scan.brain_region?.region ?? metrics.affected_side ?? 'unknown',
          affected_side: metrics.affected_side ?? 'right',
          current_difficulty: currentDifficulty,
          session_num: sessionNum,
          scan_confidence: scan.confidence ?? 0.8,
          lesion_coverage_pct: metrics.lesion_coverage_pct ?? 0,
          zones_affected: metrics.zones_affected ?? (sa.affected_zones?.length ?? 0),
          avg_severity: metrics.avg_severity ?? 0,
          avg_match_pct: lastMatch,
          avg_frustration: lastPoint?.avg_frustration ?? 0,
          session_score: lastPoint?.score ?? 0,
          scan_id: scan.scan_id ?? '',
        })

        if (!cancelled) setRecommendation(rec)
      } catch {
        if (!cancelled) setError('Could not load rehab plan. Make sure the Python API is running on port 8000.')
      } finally {
        if (!cancelled) setLoading(false)
      }
    }

    load()
    return () => {
      cancelled = true
    }
  }, [])

  const chartData = useMemo(() => {
    if (!progress) return []
    return progress.history.map((p, i) => ({
      session: `S${i + 1}`,
      match: p.avg_match_pct,
    }))
  }, [progress])

  const TrendIcon = progress?.trend === 'improving' ? TrendingUp : progress?.trend === 'declining' ? TrendingDown : Minus
  const trendColor = progress?.trend === 'improving' ? '#4ade80' : progress?.trend === 'declining' ? '#f87171' : '#a1a1aa'

  return (
    <div className="min-h-screen bg-background relative overflow-hidden">
      <div className="ambient-glow w-[600px] h-[600px] bg-emerald-600/8 -top-48 -left-48" />
      <div className="ambient-glow w-[500px] h-[500px] bg-blue-600/8 -bottom-32 -right-32" style={{ animationDelay: '3s' }} />

      <div className="relative z-10 max-w-5xl mx-auto px-4 sm:px-6 py-12 sm:py-20">
        <div className="text-center mb-12">
          <div className="inline-flex items-center gap-2 px-5 py-2 rounded-full border border-emerald-500/20 bg-emerald-500/5 text-sm text-emerald-300/80 mb-8">
            <Sparkles className="w-4 h-4 text-emerald-400" />
            AI Neuroplasticity Rehab Plan
          </div>
          <h1 className="text-4xl sm:text-5xl font-bold mb-5" style={{ fontFamily: 'var(--font-heading)', letterSpacing: '-0.03em' }}>
            <span className="text-foreground">Your </span>
            <span className="text-gradient-brand">Rehab Prescription</span>
          </h1>
          <p className="text-foreground/45 text-lg max-w-xl mx-auto leading-relaxed">
            The model maps your scan to the brain pathway it affects, then prescribes repeated
            movement to drive neuroplastic rewiring of that exact region.
          </p>
        </div>

        {loading && (
          <div className="flex flex-col items-center justify-center py-24 gap-4">
            <Loader2 className="w-8 h-8 text-foreground/30 animate-spin" />
            <p className="text-foreground/40">Analyzing scan + session history…</p>
          </div>
        )}

        {!loading && error && (
          <div className="liquid-glass rounded-3xl p-8 border border-yellow-500/15 text-center">
            <AlertCircle className="w-10 h-10 text-yellow-400 mx-auto mb-4" />
            <p className="text-foreground/70 mb-6">{error}</p>
            <Link
              to="/scan"
              className="btn-primary"
            >
              Upload Brain Scan
              <ArrowRight className="w-4 h-4" />
            </Link>
          </div>
        )}

        {!loading && !error && recommendation && (
          <div className="space-y-8">
            {/* ── Plan Header ── */}
            <div className="liquid-glass card-spotlight rounded-3xl p-6 sm:p-8 border border-white/8">
              <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 mb-6">
                <div>
                  <p className="text-foreground/40 text-xs uppercase tracking-wider mb-1">
                    Based on: {scanLabel}
                  </p>
                  <h2 className="text-2xl sm:text-3xl font-bold text-gradient-brand">
                    {recommendation.plan_label}
                  </h2>
                  <p className="text-foreground/50 text-sm mt-1">{recommendation.plan_description}</p>
                </div>
                <div className="flex items-center gap-3 shrink-0">
                  <div
                    className="px-4 py-2 rounded-xl text-sm font-semibold border"
                    style={{
                      color: DIFFICULTY_COLOR[recommendation.recommended_difficulty] ?? '#a1a1aa',
                      borderColor: `${DIFFICULTY_COLOR[recommendation.recommended_difficulty] ?? '#a1a1aa'}40`,
                      background: `${DIFFICULTY_COLOR[recommendation.recommended_difficulty] ?? '#a1a1aa'}10`,
                    }}
                  >
                    <Gauge className="w-4 h-4 inline mr-1.5 -mt-0.5" />
                    {recommendation.recommended_difficulty.toUpperCase()}
                  </div>
                  {recommendation.plan_confidence != null && (
                    <div className="px-4 py-2 rounded-xl text-sm font-semibold border border-white/10 bg-white/5 text-foreground/70">
                      {(recommendation.plan_confidence * 100).toFixed(0)}% model confidence
                    </div>
                  )}
                </div>
              </div>

              <div className="gradient-divider mb-6" />

              {/* Exercises */}
              <h3 className="text-xs font-semibold uppercase tracking-wider text-foreground/40 mb-4">
                Prescribed Exercises ({recommendation.exercises.length})
              </h3>
              <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-3 mb-6">
                {recommendation.exercises.map((ex) => (
                  <div
                    key={ex}
                    className="group flex flex-col items-center gap-1.5 p-4 rounded-xl border border-white/8 bg-white/3 hover:border-emerald-500/20 transition-colors"
                  >
                    <GestureGlyph
                      gesture={ex}
                      className="w-11 h-11 text-foreground/60 group-hover:text-emerald-300 transition-colors"
                    />
                    <span className="text-xs text-foreground/70 text-center font-medium">
                      {GESTURE_LABEL[ex] ?? ex}
                    </span>
                  </div>
                ))}
              </div>

              <Link
                to="/session"
                onClick={() => armSession()}
                className="w-full inline-flex items-center justify-center gap-2 px-6 py-3.5 rounded-xl font-semibold text-white transition-all duration-300 hover:-translate-y-0.5 hover:shadow-[0_8px_30px_rgba(16,185,129,0.3)]"
                style={{ background: 'linear-gradient(135deg, #10b981, #06b6d4)' }}
              >
                Start This Session
                <ArrowRight className="w-5 h-5" />
              </Link>
            </div>

            <MedicalDisclaimer />

            {/* ── Reasoning ── */}
            <div className="liquid-glass rounded-3xl p-6 sm:p-8 border border-white/8">
              <h3 className="text-sm font-semibold text-foreground/70 uppercase tracking-wider mb-4 flex items-center gap-2">
                <Brain className="w-4 h-4 text-emerald-400" />
                Why these exercises?
              </h3>
              <div className="space-y-3">
                {recommendation.reasoning.map((reason, i) => (
                  <div key={i} className="flex items-start gap-3">
                    <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
                    <p className="text-sm text-foreground/60 leading-relaxed">{reason}</p>
                  </div>
                ))}
              </div>
              {recommendation.model_accuracy?.plan != null && (
                <p className="text-[10px] text-foreground/25 mt-5 uppercase tracking-wider">
                  Rehab model · plan accuracy {(recommendation.model_accuracy.plan * 100).toFixed(0)}% · difficulty accuracy{' '}
                  {((recommendation.model_accuracy.difficulty ?? 0) * 100).toFixed(0)}% ·{' '}
                  {recommendation.source === 'ml_model' ? 'ML-driven' : 'rule-based fallback'}
                </p>
              )}
            </div>

            {/* ── Progress ── */}
            {progress && progress.total_sessions > 0 && (
              <div className="liquid-glass rounded-3xl p-6 sm:p-8 border border-white/8">
                <div className="flex items-center justify-between mb-6">
                  <h3 className="text-sm font-semibold text-foreground/70 uppercase tracking-wider flex items-center gap-2">
                    <Flame className="w-4 h-4 text-orange-400" />
                    Neuroplasticity Progress
                  </h3>
                  <div className="flex items-center gap-4 text-sm">
                    <span className="text-foreground/50">
                      {progress.total_sessions} session{progress.total_sessions !== 1 ? 's' : ''}
                    </span>
                    <span className="flex items-center gap-1.5" style={{ color: trendColor }}>
                      <TrendIcon className="w-4 h-4" />
                      {progress.trend === 'not_enough_data' ? 'not enough sessions yet' : progress.trend}
                    </span>
                  </div>
                </div>

                <div style={{ height: 220 }}>
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={chartData}>
                      <CartesianGrid stroke="rgba(255,255,255,0.06)" vertical={false} />
                      <XAxis dataKey="session" tick={{ fill: 'rgba(255,255,255,0.3)', fontSize: 11 }} axisLine={false} tickLine={false} />
                      <YAxis
                        domain={[0, 100]}
                        tick={{ fill: 'rgba(255,255,255,0.3)', fontSize: 11 }}
                        axisLine={false}
                        tickLine={false}
                        width={32}
                      />
                      <Tooltip
                        contentStyle={{
                          background: 'rgba(10,10,15,0.9)',
                          border: '1px solid rgba(255,255,255,0.1)',
                          borderRadius: 8,
                          fontSize: 12,
                        }}
                      />
                      <Line
                        type="monotone"
                        dataKey="match"
                        stroke="#34d399"
                        strokeWidth={2.5}
                        dot={{ r: 3, fill: '#34d399' }}
                        activeDot={{ r: 5 }}
                        isAnimationActive
                      />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
                <p className="text-xs text-foreground/30 mt-4 leading-relaxed">
                  Consistent repetition is the mechanism — each session reinforces surviving neural
                  pathways in the affected region. Expect gradual, not linear, improvement.
                </p>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
