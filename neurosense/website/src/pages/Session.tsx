import { useState, useEffect, useRef, useCallback, useMemo, lazy, Suspense } from 'react'
import { useNavigate } from 'react-router-dom'
import { Hand, Play, Square, Volume2, ArrowRight, RotateCcw, Trophy, Clock, Target, Zap, Brain, Camera, Loader2 } from 'lucide-react'
import {
  startSession,
  endSession,
  voiceUrl,
  getLatestScanAnalysis,
  getNextMoves,
  putNextMoves,
  getRehabRecommendation,
  getRehabProgress,
  getProgressState,
  putProgressState,
  getHandReference,
  logRehabSession,
  updateSession,
  isElevenLabsAvailable,
  fetchTTS,
  type ProgressState,
  type RehabRecommendation,
} from '../lib/api'
import { useI18n } from '../lib/i18n'
import MedicalDisclaimer from '../components/MedicalDisclaimer'
import GestureGlyph from '../components/GestureGlyph'
import TargetPose from '../components/TargetPose'
import ReferenceCapture from '../components/ReferenceCapture'
import { useFrustrationDetection } from '../hooks/useFrustrationDetection'
import { hasCompletedScan, loadScanSnapshot, canOpenSession, disarmSession } from '../lib/sessionGate'
import {
  GESTURE_LIST,
  VOICE_KEYS,
  ARM_EXERCISE_IDS,
  type Gesture,
} from '../config/gestures'
import type { StrokeAnalysis } from '../lib/brainRules'
import {
  getExercisePlanFromScan,
  getExercisePlanFromScanSignals,
  type ScanExercisePlan,
  type ScanSignals,
} from '../lib/scanExercisePlan'
import { useHandPoseVerification } from '../hooks/useHandPoseVerification'
import TwinReadout from '../components/TwinReadout'
import type { FingerFlag } from '../components/HandTwin3D'
import {
  bendMatch, fingerCurl, fingerGaps, placeLike, REST_BEND, synthHand, targetBend, toHandSpace, type Bend, type Vec3,
} from '../lib/handModel'
import { TwinCoach, type CoachAction, type CoachSummary, type PoseLevels } from '../lib/twinCoach'
import { coachText, fingerName } from '../lib/coachText'
import { acceptServerMoves, loadNextMoves, saveNextMoves, suggestMoves, type MoveSuggestion } from '../lib/moveSuggest'
import { stepUpPlan, updateStreaks, type LadderStep } from '../lib/poseLadder'
import { capturablePoses, otherHand, referenceMatch, type HandReference } from '../lib/handReference'

// three.js is large: load the 3D twin only when a session actually starts
const HandTwin3D = lazy(() => import('../components/HandTwin3D'))
const REST_HAND = placeLike(synthHand(REST_BEND))

type SessionPhase = 'checking' | 'needs_scan' | 'analyzing' | 'setup' | 'start_analyzing' | 'active' | 'complete'
type Difficulty = 'easy' | 'medium' | 'hard'

interface SessionResult {
  total_score: number
  duration: number
  avg_match: number
  avg_frustration: number
  next_difficulty: Difficulty
  /** Why that difficulty: the same rule the next session starts from. */
  difficulty_reasons: string[]
  /** Poses still eased at the end; the next session starts them at this level. */
  carried_levels: PoseLevels
  /** Poses mastered enough that the next session swaps them for the next rung. */
  step_ups: LadderStep[]
  /** Poses practised today that were also compared with the patient's own healthy hand. */
  own_hand_poses: number
  coach: CoachSummary
  /** Moves for the fingers that lagged, carried into the next session's plan. */
  suggestions: MoveSuggestion[]
}

const DURATIONS = [3, 5, 10]

const INTERVAL_MS: Record<Difficulty, number> = {
  easy: 8000,
  medium: 5000,
  hard: 3000,
}

function CircularTimer({ remaining, total }: { remaining: number; total: number }) {
  const radius = 54
  const circumference = 2 * Math.PI * radius
  const progress = total > 0 ? remaining / total : 1
  const offset = circumference * (1 - progress)
  const minutes = Math.floor(remaining / 60)
  const seconds = remaining % 60

  return (
    <div className="relative inline-flex items-center justify-center">
      <svg width="140" height="140" className="-rotate-90">
        <circle cx="70" cy="70" r={radius} fill="none" stroke="#1e293b" strokeWidth="8" />
        <circle
          cx="70" cy="70" r={radius}
          fill="none" stroke="url(#timerGrad)" strokeWidth="8"
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={offset}
          className="transition-all duration-1000 linear"
        />
        <defs>
          <linearGradient id="timerGrad" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="#60a5fa" />
            <stop offset="100%" stopColor="#a78bfa" />
          </linearGradient>
        </defs>
      </svg>
      <span className="absolute text-2xl font-bold text-foreground tabular-nums">
        {minutes}:{seconds.toString().padStart(2, '0')}
      </span>
    </div>
  )
}

export default function Session() {
  const navigate = useNavigate()
  const [sessionPhase, setSessionPhase] = useState<SessionPhase>('checking')
  const [showExercisePicker, setShowExercisePicker] = useState(false)
  const [scanAnalysis, setScanAnalysis] = useState<StrokeAnalysis | null>(null)
  const [scanPlan, setScanPlan] = useState<ScanExercisePlan | null>(null)

  // Setup
  const [hand, setHand] = useState<'left' | 'right'>('right')
  // Start empty — the scan resolver populates this once it returns.
  // (Previously hardcoded to ['open_hand','fist','point'], which is why every
  // session looked identical when the API was slow or stale.)
  const [exercises, setExercises] = useState<Gesture[]>([])
  const [planLoaded, setPlanLoaded] = useState(false)
  const [userEditedExercises, setUserEditedExercises] = useState(false)
  /**
   * Moves suggested at the end of the last session, for the fingers that lagged. Starts from this browser's copy;
   * the server's record (which follows the patient across devices) replaces it as soon as it arrives.
   */
  const [carriedMoves, setCarriedMoves] = useState<MoveSuggestion[]>(() => loadNextMoves())
  const serverMovesRef = useRef<MoveSuggestion[] | null>(null)
  const [difficulty, setDifficulty] = useState<Difficulty>('medium')
  /** Carried from the last session: eased poses and the difficulty decided when it ended. Wins over a fresh guess. */
  const [carried, setCarried] = useState<ProgressState | null>(null)
  /** Poses in today's plan that replaced a mastered one (progression ladder). */
  const [ladderSteps, setLadderSteps] = useState<LadderStep[]>([])
  /** The patient's healthy hand, recorded per pose: the affected hand is matched against it too. */
  const [handRef, setHandRef] = useState<HandReference | null>(null)
  const handRefRef = useRef<HandReference | null>(null)
  const [showRefCapture, setShowRefCapture] = useState(false)
  const carriedRef = useRef<ProgressState | null>(null)
  /** Once the user picks a difficulty by hand, nothing loaded later overrides it. */
  const userPickedDifficultyRef = useRef(false)
  /** Match (0-1) of the latest sessions, oldest first, for the trend rule. */
  const recentMatchRef = useRef<number[]>([])
  /** True once the scan context below is real (a scan exists), so a recommendation can be asked for. */
  const hasRehabContextRef = useRef(false)
  const [duration, setDuration] = useState(5)
  const [loading, setLoading] = useState(false)

  // Active
  const [sessionId, setSessionId] = useState<string | null>(null)
  const [timeLeft, setTimeLeft] = useState(0)
  const [totalTime, setTotalTime] = useState(0)
  const [score, setScore] = useState(0)
  const [currentGesture, setCurrentGesture] = useState<Gesture>('open_hand')
  const [message, setMessage] = useState('')
  const gestureIndexRef = useRef(0)

  // Complete
  const [result, setResult] = useState<SessionResult | null>(null)

  const { t, gestureMsg, speechLang, lang } = useI18n()
  const [aiRec, setAiRec] = useState<RehabRecommendation | null>(null)
  const aiRecRef = useRef<RehabRecommendation | null>(null)
  useEffect(() => {
    aiRecRef.current = aiRec
  }, [aiRec])
  const [elevenLabs, setElevenLabs] = useState(false)
  /** Multiplier on the gesture interval; raised when sustained frustration is detected. */
  const [paceFactor, setPaceFactor] = useState(1)
  /** Last time the pace was eased, by the frustration rule or the coach; they never stack within 10 s. */
  const lastEaseRef = useRef(0)

  // ── Hand twin + coach ────────────────────────────────
  const coachRef = useRef(new TwinCoach())
  /** The pose from the plan, before the coach eases it. `currentGesture` is what is shown. */
  const plannedGestureRef = useRef<Gesture>('open_hand')
  /** Camera match as measured; the logged peak uses this so assistance never inflates the record. */
  const rawMatchRef = useRef(0)
  const passBarRef = useRef(72)
  const handPresentRef = useRef(false)
  const pendingCoachRef = useRef<CoachAction[]>([])
  const coachTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const [assistLevel, setAssistLevel] = useState<0 | 1 | 2>(0)
  const [passBar, setPassBar] = useState(72)
  const [videoAspect, setVideoAspect] = useState(4 / 3)
  const rehabContextRef = useRef({
    sessionNum: 1,
    strokeType: 'Normal',
    brainRegion: 'unknown',
    affectedSide: 'right',
    scanConfidence: 0.8,
    lesionCoveragePct: 0,
    zonesAffected: 0,
    avgSeverity: 0,
  })
  const samplesRef = useRef<{ gesture: Gesture; peak: number; frustration: number }[]>([])
  const windowPeakRef = useRef(0)
  const windowGestureRef = useRef<Gesture>('open_hand')

  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null)
  const gestureTimerRef = useRef<ReturnType<typeof setInterval> | null>(null)
  const scoreCheckRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const audioRef = useRef<HTMLAudioElement | null>(null)
  const videoRef = useRef<HTMLVideoElement | null>(null)
  const canvasRef = useRef<HTMLCanvasElement | null>(null)
  const mediaStreamRef = useRef<MediaStream | null>(null)

  const sessionSnapshotRef = useRef({
    sessionId: null as string | null,
    score: 0,
    timeLeft: 0,
    totalTime: 0,
    difficulty: 'medium' as Difficulty,
  })
  useEffect(() => {
    sessionSnapshotRef.current = { sessionId, score, timeLeft, totalTime, difficulty }
  }, [sessionId, score, timeLeft, totalTime, difficulty])

  // Canvas already has CSS `-scale-x-100`, so pass mirrored={false} to avoid
  // double-flipping the landmark coords (previously drew skeleton on the wrong side).
  const poseVerify = useHandPoseVerification(
    videoRef,
    canvasRef,
    currentGesture,
    sessionPhase === 'active',
    false,
    hand,
  )
  const poseMatchRef = useRef(0)

  /** Everything the twin draws, from the latest landmarks: live hand, target ghost, finger bend and flags. */
  const twin = useMemo(() => {
    // the patient's own healthy-hand shape for this pose when recorded, else the generic one
    const target = handRef?.poses[currentGesture] ?? targetBend(currentGesture)
    const lm = poseVerify.landmarks
    const liveBend = fingerCurl(lm, videoAspect)
    const gaps = liveBend && target ? fingerGaps(liveBend, target) : null
    const flags: FingerFlag[] | null = gaps ? gaps.map(g => (Math.abs(g) < 0.3 ? 'ok' : g > 0 ? 'bend' : 'open')) : null
    if (lm && lm.length >= 21) {
      const hs = toHandSpace(lm, videoAspect, true)
      return { live: hs.points, ghost: target ? placeLike(synthHand(target), hs.roll, hs.thumbRight) : null, liveBend, target, gaps, flags }
    }
    return { live: null as Vec3[] | null, ghost: target ? placeLike(synthHand(target)) : null, liveBend, target, gaps: null as Bend | null, flags: null }
  }, [poseVerify.landmarks, currentGesture, videoAspect, handRef])

  /**
   * The camera's own score: the generic pose match, or the match with the patient's healthy hand when one was recorded,
   * whichever is closer. The reference is the patient's personal target, not assistance, so it counts as unassisted.
   */
  const ownHandMatch = referenceMatch(twin.liveBend, handRef?.poses[currentGesture])
  const cameraMatch = ownHandMatch !== null ? Math.max(poseVerify.matchPct, ownHandMatch) : poseVerify.matchPct

  /** While assisted, partial bend earns credit; never lower than what the camera matcher already gives. */
  const effectiveMatch = assistLevel > 0 && twin.liveBend && twin.target
    ? Math.max(cameraMatch, bendMatch(twin.liveBend, twin.target, assistLevel))
    : cameraMatch

  const twinRef = useRef(twin)
  useEffect(() => {
    poseMatchRef.current = effectiveMatch
    rawMatchRef.current = cameraMatch
    handPresentRef.current = poseVerify.handPresent
    twinRef.current = twin
  }, [effectiveMatch, cameraMatch, poseVerify.handPresent, twin])
  useEffect(() => {
    passBarRef.current = passBar
  }, [passBar])

  const mood = useFrustrationDetection(videoRef, sessionPhase === 'active')
  const frustrationRef = useRef(0)
  useEffect(() => {
    frustrationRef.current = mood.frustration
  }, [mood.frustration])

  useEffect(() => {
    isElevenLabsAvailable().then(setElevenLabs)
  }, [])

  useEffect(() => {
    return () => {
      if (timerRef.current) clearInterval(timerRef.current)
      if (gestureTimerRef.current) clearInterval(gestureTimerRef.current)
      if (scoreCheckRef.current) clearTimeout(scoreCheckRef.current)
      if (audioRef.current) audioRef.current.pause()
      if (typeof window !== 'undefined' && window.speechSynthesis) {
        window.speechSynthesis.cancel()
      }
    }
  }, [])

  useEffect(() => {
    // Strict gate: session opens ONLY when user has scanned AND explicitly
    // clicked "Start Rehab Session" on the results page. Direct URL, navbar
    // click, or returning after a tab reopen all show the "scan first" screen.
    if (!canOpenSession()) {
      setSessionPhase('needs_scan')
      return
    }
    const toAnalyzing = window.setTimeout(() => setSessionPhase('analyzing'), 0)
    const toSetup = window.setTimeout(() => setSessionPhase('setup'), 2600)
    return () => {
      window.clearTimeout(toAnalyzing)
      window.clearTimeout(toSetup)
    }
  }, [])

  useEffect(() => {
    if (!hasCompletedScan()) return // gated screen handles this case

    getHandReference()
      .then(ref => {
        handRefRef.current = ref
        setHandRef(ref)
      })
      .catch(() => {
        /* no reference: the generic targets apply */
      })

    getProgressState()
      .then(state => {
        carriedRef.current = state
        setCarried(state)
        if (state?.next_difficulty && !userPickedDifficultyRef.current) setDifficulty(state.next_difficulty)
      })
      .catch(() => {
        /* server unreachable: start fresh */
      })

    // The server's suggestions can arrive before or after the plan; both orders end with them in the list.
    getNextMoves()
      .then(rec => {
        const fromServer = acceptServerMoves(rec)
        serverMovesRef.current = fromServer
        saveNextMoves(fromServer)
        setCarriedMoves(fromServer)
        const extra = fromServer.flatMap(c => c.moves)
        setExercises(prev => (prev.length ? [...prev, ...extra.filter(g => !prev.includes(g))] : prev))
      })
      .catch(() => {
        /* server unreachable: keep this browser's copy */
      })

    const snap = loadScanSnapshot()
    /** The plan plus last session's targeted moves, without duplicates. */
    const withCarried = (list: Gesture[]): Gesture[] => [
      ...list,
      ...(serverMovesRef.current ?? carriedMoves).flatMap(c => c.moves).filter(g => !list.includes(g)),
    ]

    const applyFromSignals = (sig: ScanSignals) => {
      const plan = getExercisePlanFromScanSignals(sig)
      setScanPlan(plan)
      // Only replace exercises if the user hasn't started curating them.
      if (plan.exercises.length) {
        setExercises(prev => (userEditedExercises && prev.length ? prev : withCarried(plan.exercises)))
      }
      setPlanLoaded(true)
    }

    getLatestScanAnalysis()
      .then(data => {
        const sa = data.stroke_analysis ?? {}
        const metrics = sa.scan_metrics ?? {}
        const zones = Array.isArray(sa.affected_zones) ? sa.affected_zones : []

        const sig: ScanSignals = {
          scanId: data.scan_id ?? snap?.ts?.toString(),
          strokeType: sa.stroke_type ?? snap?.stroke_type ?? '',
          classification: (data.classification?.prediction as string | undefined) ?? '',
          predictedClass: String(data.predicted_class ?? snap?.predicted_class ?? '').trim(),
          brainRegion: (data.brain_region?.region as string | undefined) ?? snap?.brain_region ?? '',
          affectedSide: metrics.affected_side,
          avgSeverity: typeof metrics.avg_severity === 'number' ? metrics.avg_severity : undefined,
          lesionCoveragePct: typeof metrics.lesion_coverage_pct === 'number' ? metrics.lesion_coverage_pct : undefined,
          zonesAffected: typeof metrics.zones_affected === 'number' ? metrics.zones_affected : zones.length || undefined,
          affectedZoneNames: zones.map((z: { zone?: string }) => z?.zone ?? '').filter(Boolean),
          confidence: typeof data.confidence === 'number' ? data.confidence : snap?.confidence,
        }
        applyFromSignals(sig)

        if (data.has_scan) {
          const ctx = {
            sessionNum: 1,
            strokeType: sa.stroke_type ?? data.predicted_class ?? 'Normal',
            brainRegion: (data.brain_region?.region as string | undefined) ?? 'unknown',
            affectedSide: metrics.affected_side ?? 'right',
            scanConfidence: typeof data.confidence === 'number' ? data.confidence : 0.8,
            lesionCoveragePct: metrics.lesion_coverage_pct ?? 0,
            zonesAffected: metrics.zones_affected ?? zones.length,
            avgSeverity: metrics.avg_severity ?? 0,
          }
          rehabContextRef.current = ctx
          hasRehabContextRef.current = true
          getRehabProgress()
            .then(progress => {
              const last = progress.history[progress.history.length - 1]
              ctx.sessionNum = progress.total_sessions + 1
              recentMatchRef.current = progress.history.slice(-9).map(p => p.avg_match_pct / 100)
              return getRehabRecommendation({
                stroke_type: ctx.strokeType,
                brain_region: ctx.brainRegion,
                affected_side: ctx.affectedSide,
                current_difficulty: last?.difficulty ?? 'easy',
                session_num: ctx.sessionNum,
                scan_confidence: ctx.scanConfidence,
                lesion_coverage_pct: ctx.lesionCoveragePct,
                zones_affected: ctx.zonesAffected,
                avg_severity: ctx.avgSeverity,
                avg_match_pct: last ? last.avg_match_pct / 100 : 0.3,
                avg_frustration: last?.avg_frustration ?? 0,
                session_score: last?.score ?? 0,
                scan_id: data.scan_id ?? '',
                recent_match_pcts: recentMatchRef.current,
              })
            })
            .then(rec => {
              const valid = rec.exercises.filter((g): g is Gesture =>
                GESTURE_LIST.some(x => x.id === g),
              )
              if (!valid.length) return
              setAiRec(rec)
              setExercises(prev => (userEditedExercises && prev.length ? prev : withCarried(valid)))
              // the difficulty decided when the last session ended wins: it is what the patient was told
              if (rec.recommended_difficulty in INTERVAL_MS && !carriedRef.current?.next_difficulty && !userPickedDifficultyRef.current) {
                setDifficulty(rec.recommended_difficulty as Difficulty)
              }
            })
            .catch(() => {
              /* keep the rule-based plan */
            })
        }

        if (data.has_scan && data.stroke_analysis) {
          setScanAnalysis(data.stroke_analysis)
          // Auto-suggest affected hand from the scan (opposite hemisphere rules).
          const side = String(metrics.affected_side ?? '').toLowerCase()
          if (side === 'left') setHand('right')
          else if (side === 'right') setHand('left')
        }
      })
      .catch(() => {
        if (snap) {
          applyFromSignals({
            scanId: snap.ts?.toString(),
            strokeType: snap.stroke_type ?? '',
            classification: snap.classification_prediction ?? '',
            predictedClass: snap.predicted_class ?? '',
            brainRegion: snap.brain_region,
            confidence: snap.confidence,
          })
        } else {
          // No scan + no snapshot → fall back to the legacy resolver's default
          // so the user isn't stuck with zero exercises.
          const plan = getExercisePlanFromScan('', {})
          setScanPlan(plan)
          setExercises(plan.exercises)
          setPlanLoaded(true)
        }
      })
    // `userEditedExercises` is intentionally not in deps: we only want the
    // plan fetched once per mount.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Progression ladder: once both the plan and the streaks are in, mastered poses step up a rung. Idempotent.
  useEffect(() => {
    const streaks = carried?.pose_streaks
    if (userEditedExercises || !streaks || sessionPhase === 'active' || !exercises.length) return
    const out = stepUpPlan(exercises, streaks)
    if (!out.steps.length) return
    setExercises(out.plan)
    setLadderSteps(prev => [...prev.filter(p => !out.steps.some(q => q.from === p.from)), ...out.steps])
  }, [exercises, carried, userEditedExercises, sessionPhase])

  useEffect(() => {
    if (sessionPhase !== 'active') {
      if (mediaStreamRef.current) {
        mediaStreamRef.current.getTracks().forEach(tr => tr.stop())
        mediaStreamRef.current = null
      }
      return
    }
    let cancelled = false
    ;(async () => {
      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: 'user', width: { ideal: 640 }, height: { ideal: 480 } },
          audio: false,
        })
        if (cancelled) {
          stream.getTracks().forEach(tr => tr.stop())
          return
        }
        mediaStreamRef.current = stream
        const el = videoRef.current
        if (el) {
          el.srcObject = stream
          el.play().catch(() => {})
        }
      } catch {
        /* camera unavailable */
      }
    })()
    return () => {
      cancelled = true
      if (mediaStreamRef.current) {
        mediaStreamRef.current.getTracks().forEach(tr => tr.stop())
        mediaStreamRef.current = null
      }
    }
  }, [sessionPhase])


  const toggleExercise = (ex: Gesture) => {
    setUserEditedExercises(true)
    setExercises(prev =>
      prev.includes(ex) ? prev.filter(e => e !== ex) : [...prev, ex]
    )
  }

  const speakRequestRef = useRef(0)

  const speakText = useCallback(async (text: string, fallbackKey?: string) => {
    const requestId = ++speakRequestRef.current
    const synth = typeof window !== 'undefined' ? window.speechSynthesis : null
    synth?.cancel()
    if (audioRef.current) {
      audioRef.current.pause()
      audioRef.current.currentTime = 0
    }

    if (elevenLabs) {
      const url = await fetchTTS(text, lang)
      // A newer cue may have started while this one was being synthesized.
      if (requestId !== speakRequestRef.current) {
        if (url) URL.revokeObjectURL(url)
        return
      }
      if (url) {
        const audio = new Audio(url)
        audioRef.current = audio
        audio.onended = () => URL.revokeObjectURL(url)
        audio.play().catch(() => {})
        return
      }
    }

    if (synth) {
      try {
        const u = new SpeechSynthesisUtterance(text)
        u.lang = speechLang
        const voice = synth.getVoices().find(v => v.lang.toLowerCase().startsWith(lang))
        if (voice) u.voice = voice
        u.rate = 1
        u.pitch = 1.05
        synth.speak(u)
        return
      } catch {
        // fall through to cached clip
      }
    }

    if (fallbackKey) {
      const audio = new Audio(voiceUrl(fallbackKey))
      audioRef.current = audio
      audio.play().catch(() => {})
    }
  }, [elevenLabs, lang, speechLang])

  const playVoice = useCallback((gesture: Gesture) => {
    void speakText(gestureMsg(gesture), VOICE_KEYS[gesture])
  }, [speakText, gestureMsg])

  // Hold-time scoring: user gets +1 when they sustain ≥72% match for
  // HOLD_REQUIRED_MS cumulative during the gesture window. Much more forgiving
  // than a single-moment snapshot — and the progress bar gives live feedback.
  // The pass bar (72% by default) comes from the coach: it drops for poses the patient keeps failing.
  const HOLD_REQUIRED_MS = 800
  const holdMsRef = useRef(0)
  const gestureScoredRef = useRef(false)
  const [holdProgress, setHoldProgress] = useState(0)

  const [messageTone, setMessageTone] = useState<'info' | 'success' | 'warn'>('info')
  const windowOpenRef = useRef(false)

  /** Close the current gesture window: keep its peak match locally and stream it to the server. */
  const finalizeWindow = useCallback(() => {
    if (!windowOpenRef.current) return
    windowOpenRef.current = false
    // the coach decides here whether this pose needs easing; its words wait for the next window
    pendingCoachRef.current.push(
      ...coachRef.current.endWindow({ t: performance.now(), scored: gestureScoredRef.current }),
    )
    const sample = {
      gesture: windowGestureRef.current,
      peak: windowPeakRef.current / 100,
      frustration: frustrationRef.current,
    }
    samplesRef.current.push(sample)
    const { sessionId: sid, score: sc } = sessionSnapshotRef.current
    if (sid && sid !== 'local') {
      updateSession(sid, {
        score: sc,
        gesture: sample.gesture,
        match_pct: sample.peak,
        frustration: Math.min(1, Math.max(0, sample.frustration)),
      }).catch(() => {})
    }
  }, [])

  /** Turn coach decisions into what the patient sees and hears. */
  const applyCoach = useCallback((actions: CoachAction[]) => {
    for (const a of actions) {
      if (a.type === 'say') {
        const text = coachText(lang, a.say)
        setMessage(text)
        setMessageTone(a.tone)
        if (a.speak) void speakText(text)
      } else {
        const now = performance.now()
        // the frustration rule may have just slowed things down: never stack two slow-downs inside 10 s
        if (now - lastEaseRef.current >= 10000) {
          lastEaseRef.current = now
          setPaceFactor(f => Math.min(f * a.factor, 2.25))
        }
      }
    }
  }, [lang, speakText])

  const scheduleScoreCheck = useCallback((gesture: Gesture, delayMs = 2800) => {
    if (scoreCheckRef.current) clearTimeout(scoreCheckRef.current)
    finalizeWindow()
    windowOpenRef.current = true
    windowGestureRef.current = gesture
    windowPeakRef.current = 0
    holdMsRef.current = 0
    gestureScoredRef.current = false
    setHoldProgress(0)

    // the coach's view of this window: pass bar and assist level for the planned pose
    const coach = coachRef.current
    const planned = plannedGestureRef.current
    const bar = coach.passBar(planned)
    passBarRef.current = bar
    setPassBar(bar)
    setAssistLevel(coach.level(planned))
    const now0 = performance.now()
    const slowDown = pendingCoachRef.current.filter(a => a.type === 'slowPace')
    const said = [...pendingCoachRef.current.filter(a => a.type === 'say'), ...coach.startWindow(planned, now0)]
    pendingCoachRef.current = []
    applyCoach(slowDown)
    // speech cancels speech, so coach lines wait until the pose instruction has been heard
    if (coachTimerRef.current) clearTimeout(coachTimerRef.current)
    if (said.length) coachTimerRef.current = setTimeout(() => applyCoach(said.slice(-1)), 1800)

    const lastTickRef = { t: now0 }
    const tick = () => {
      const now = performance.now()
      const dt = now - lastTickRef.t
      lastTickRef.t = now
      // logged peak: the camera's own match, never the assisted one
      windowPeakRef.current = Math.max(windowPeakRef.current, rawMatchRef.current)

      if (poseMatchRef.current >= passBarRef.current) {
        holdMsRef.current = Math.min(HOLD_REQUIRED_MS, holdMsRef.current + dt)
      } else {
        // Decay so a flash doesn't carry the whole window
        holdMsRef.current = Math.max(0, holdMsRef.current - dt * 0.5)
      }
      setHoldProgress(holdMsRef.current / HOLD_REQUIRED_MS)

      if (holdMsRef.current >= HOLD_REQUIRED_MS && !gestureScoredRef.current) {
        gestureScoredRef.current = true
        setScore(s => s + 1)
        setMessage(t('heldPlusOne'))
        setMessageTone('success')
      }
    }

    const interval = setInterval(tick, 80)
    scoreCheckRef.current = setTimeout(() => {
      clearInterval(interval)
      scoreCheckRef.current = null
      if (!gestureScoredRef.current) {
        const close = poseMatchRef.current >= passBarRef.current
        setMessage(t(close ? 'holdLonger' : 'matchPose'))
        setMessageTone(close ? 'warn' : 'info')
      }
    }, delayMs)
  }, [t, finalizeWindow, applyCoach])

  const cycleGesture = useCallback(() => {
    if (exercises.length === 0) return
    // Close the coach's view of the last window first, so an easing it decides applies to this very pose
    // when the plan repeats one pose. (Side effects stay out of state updaters: StrictMode runs those twice.)
    finalizeWindow()
    const next = (gestureIndexRef.current + 1) % exercises.length
    gestureIndexRef.current = next
    const planned = exercises[next]
    plannedGestureRef.current = planned
    const shown = coachRef.current.resolve(planned)
    setCurrentGesture(shown)
    setMessage(gestureMsg(shown))
    setMessageTone('info')
    playVoice(shown)
    scheduleScoreCheck(shown)
  }, [exercises, playVoice, scheduleScoreCheck, gestureMsg, finalizeWindow])

  const handleStart = async () => {
    if (exercises.length === 0) return
    setSessionPhase('start_analyzing')
    await new Promise(r => setTimeout(r, 1600))
    setLoading(true)
    try {
      const res = await startSession({
        affected_hand: hand,
        exercises,
        difficulty,
        duration_minutes: duration,
      })
      setSessionId(res.session_id || res.id || 'local')
    } catch {
      setSessionId('local')
    }

    const totalSec = duration * 60
    setTimeLeft(totalSec)
    setTotalTime(totalSec)
    setScore(0)
    gestureIndexRef.current = 0
    samplesRef.current = []
    windowOpenRef.current = false
    setPaceFactor(1)
    // poses still eased when the last session ended start eased: no failing twice more to get there again
    coachRef.current = new TwinCoach({}, carriedRef.current?.pose_levels ?? {})
    pendingCoachRef.current = []
    setAssistLevel(coachRef.current.level(exercises[0]))
    setPassBar(coachRef.current.passBar(exercises[0]))

    // Show the first target immediately, but DON'T speak or score until the
    // pose tracker finishes loading (see `firstGesturePrimed` effect below).
    const firstGesture = exercises[0]
    plannedGestureRef.current = firstGesture
    setCurrentGesture(coachRef.current.resolve(firstGesture))
    setMessage(t('getReady'))
    setMessageTone('info')

    setSessionPhase('active')
    setLoading(false)
  }

  // Cue the first gesture (voice + score check) only once the pose tracker
  // is actually ready. This is what was causing "voice plays while camera
  // still shows Loading…" on slow first loads.
  const firstGesturePrimed = useRef(false)
  useEffect(() => {
    if (sessionPhase !== 'active') {
      firstGesturePrimed.current = false
      return
    }
    if (firstGesturePrimed.current) return
    if (!poseVerify.ready) return
    firstGesturePrimed.current = true
    setMessage(gestureMsg(currentGesture))
    playVoice(currentGesture)
    scheduleScoreCheck(currentGesture)
  }, [sessionPhase, poseVerify.ready, currentGesture, playVoice, scheduleScoreCheck, gestureMsg])

  const handleEnd = useCallback(async () => {
    if (timerRef.current) {
      clearInterval(timerRef.current)
      timerRef.current = null
    }
    if (gestureTimerRef.current) {
      clearInterval(gestureTimerRef.current)
      gestureTimerRef.current = null
    }
    if (scoreCheckRef.current) {
      clearTimeout(scoreCheckRef.current)
      scoreCheckRef.current = null
    }
    if (audioRef.current) audioRef.current.pause()
    if (typeof window !== 'undefined' && window.speechSynthesis) {
      window.speechSynthesis.cancel()
    }
    if (coachTimerRef.current) {
      clearTimeout(coachTimerRef.current)
      coachTimerRef.current = null
    }

    finalizeWindow()
    pendingCoachRef.current = [] // the session is over: nothing left to announce
    const { sessionId: sid, score: sc, timeLeft: tl, totalTime: tt, difficulty: diff } =
      sessionSnapshotRef.current

    try {
      if (sid && sid !== 'local') {
        await endSession(sid)
      }
    } catch {
      // continue to results
    }

    const samples = samplesRef.current
    const avgMatch = samples.length ? samples.reduce((a, s) => a + s.peak, 0) / samples.length : 0
    const avgFrustration = samples.length
      ? samples.reduce((a, s) => a + s.frustration, 0) / samples.length
      : 0
    // One rule decides the next difficulty: the recommender the next session would ask anyway, given this session's
    // numbers and the trend, and the answer is stored so the next session starts from exactly what is shown here.
    // The simple rule is only the fallback when there is no scan context or the server cannot be reached.
    let nextDifficulty: Difficulty =
      avgMatch > 0.7 && avgFrustration < 0.3
        ? diff === 'easy' ? 'medium' : 'hard'
        : avgMatch < 0.4 || avgFrustration >= 0.55
          ? diff === 'hard' ? 'medium' : 'easy'
          : diff
    let difficultyReasons: string[] = [
      `This session: ${Math.round(avgMatch * 100)}% match, ${Math.round(avgFrustration * 100)}% strain (offline rule).`,
    ]
    if (samples.length && hasRehabContextRef.current) {
      const ctx = rehabContextRef.current
      try {
        const rec = await getRehabRecommendation({
          stroke_type: ctx.strokeType,
          brain_region: ctx.brainRegion,
          affected_side: ctx.affectedSide,
          current_difficulty: diff,
          session_num: ctx.sessionNum + 1,
          scan_confidence: ctx.scanConfidence,
          lesion_coverage_pct: ctx.lesionCoveragePct,
          zones_affected: ctx.zonesAffected,
          avg_severity: ctx.avgSeverity,
          avg_match_pct: avgMatch,
          avg_frustration: avgFrustration,
          session_score: sc,
          recent_match_pcts: [...recentMatchRef.current, avgMatch].slice(-10).map(v => Math.min(1, Math.max(0, v))),
        })
        if (rec.recommended_difficulty in INTERVAL_MS) {
          nextDifficulty = rec.recommended_difficulty as Difficulty
          difficultyReasons = rec.difficulty_reason ? [rec.difficulty_reason] : []
        }
      } catch {
        /* keep the offline rule */
      }
    }

    if (samples.length) {
      const ctx = rehabContextRef.current
      logRehabSession({
        patient_id: 'default',
        session_num: ctx.sessionNum,
        stroke_type: ctx.strokeType,
        brain_region: ctx.brainRegion,
        affected_side: ctx.affectedSide,
        scan_confidence: ctx.scanConfidence,
        lesion_coverage_pct: ctx.lesionCoveragePct,
        zones_affected: ctx.zonesAffected,
        avg_severity: ctx.avgSeverity,
        current_difficulty: diff,
        avg_match_pct: Number(avgMatch.toFixed(3)),
        session_score: sc,
        plan_id: aiRecRef.current?.plan_id ?? '',
        next_difficulty: nextDifficulty,
        avg_frustration: Number(avgFrustration.toFixed(3)),
      }).catch(() => {})
    }

    const coachSummary = coachRef.current.summary()
    // poses still eased carry over (including carried ones not practised today), with the difficulty decided above
    const carriedLevels = coachRef.current.poseLevels()
    const streaks = updateStreaks(carriedRef.current?.pose_streaks ?? {}, coachSummary)
    const stepUps = stepUpPlan(coachSummary.attemptedPoses, streaks).steps
    if (samples.length) {
      const next: ProgressState = {
        pose_levels: carriedLevels,
        pose_streaks: streaks,
        next_difficulty: nextDifficulty,
        reasons: difficultyReasons.map(r => r.slice(0, 240)).slice(0, 6),
      }
      carriedRef.current = next
      setCarried(next)
      setDifficulty(nextDifficulty)
      putProgressState(next).catch(() => {
        /* the next session falls back to a fresh recommendation */
      })
    }
    const suggestions = suggestMoves(coachSummary, samples.map(s => s.gesture))
    saveNextMoves(suggestions)
    putNextMoves(suggestions).catch(() => {
      /* the copy in this browser still carries them into the next session */
    })

    const elapsed = Math.max(0, tt - tl)
    // Session ended — require another Scan → Start click to re-arm.
    disarmSession()
    setResult({
      total_score: sc,
      duration: elapsed,
      avg_match: Math.round(avgMatch * 100),
      avg_frustration: Math.round(avgFrustration * 100),
      next_difficulty: nextDifficulty,
      difficulty_reasons: difficultyReasons,
      carried_levels: carriedLevels,
      step_ups: samples.length ? stepUps : [],
      own_hand_poses: new Set(samples.map(x => x.gesture).filter(g => handRefRef.current?.poses[g])).size,
      coach: coachSummary,
      suggestions,
    })
    setSessionPhase('complete')
  }, [finalizeWindow])

  // Countdown timer
  useEffect(() => {
    if (sessionPhase !== 'active') return

    timerRef.current = setInterval(() => {
      setTimeLeft(prev => {
        if (prev <= 1) {
          void handleEnd()
          return 0
        }
        return prev - 1
      })
    }, 1000)

    return () => {
      if (timerRef.current) clearInterval(timerRef.current)
    }
  }, [sessionPhase, handleEnd])

  // Gesture cycling — only after the pose tracker is actually up, so the
  // first few gestures aren't wasted while mediapipe is still downloading.
  useEffect(() => {
    if (sessionPhase !== 'active') return
    if (!poseVerify.ready) return

    gestureTimerRef.current = setInterval(cycleGesture, INTERVAL_MS[difficulty] * paceFactor)

    return () => {
      if (gestureTimerRef.current) clearInterval(gestureTimerRef.current)
    }
  }, [sessionPhase, cycleGesture, difficulty, poseVerify.ready, paceFactor])

  // Stress impairs motor learning, so sustained frustration slows the pace instead of pushing on.
  const FRUSTRATION_HOLD_MS = 4000
  const FRUSTRATION_COOLDOWN_MS = 30000
  const frustratedSinceRef = useRef<number | null>(null)
  useEffect(() => {
    if (sessionPhase !== 'active' || !mood.faceVisible) {
      frustratedSinceRef.current = null
      return
    }
    const now = performance.now()
    if (mood.mood !== 'frustrated') {
      frustratedSinceRef.current = null
      return
    }
    frustratedSinceRef.current ??= now
    if (
      now - frustratedSinceRef.current >= FRUSTRATION_HOLD_MS &&
      now - lastEaseRef.current >= FRUSTRATION_COOLDOWN_MS
    ) {
      lastEaseRef.current = now
      frustratedSinceRef.current = null
      setPaceFactor(f => Math.min(f * 1.5, 2.25))
      setMessage(t('breathe'))
      setMessageTone('warn')
      void speakText(t('breathe'))
    }
  }, [sessionPhase, mood.mood, mood.faceVisible, mood.frustration, t, speakText])

  // The coach watches every live sample: missing hand, frozen hand, the finger that is off.
  useEffect(() => {
    if (sessionPhase !== 'active' || !poseVerify.ready) return
    const id = setInterval(() => {
      const v = twinRef.current
      applyCoach(coachRef.current.tick({
        t: performance.now(),
        handPresent: handPresentRef.current,
        match: poseMatchRef.current,
        hand: v.live,
        gaps: v.gaps,
      }))
    }, 120)
    return () => clearInterval(id)
  }, [sessionPhase, poseVerify.ready, applyCoach])

  const handleReset = () => {
    // "New Session" from the complete screen: user must Scan → Start again,
    // so fall back to the gated screen rather than re-entering setup directly.
    disarmSession()
    setSessionId(null)
    setResult(null)
    setScore(0)
    setTimeLeft(0)
    setMessage('')
    setSessionPhase('needs_scan')
  }

  // ─── Gate / analyzing ─────────────────────────────
  if (sessionPhase === 'checking') {
    return (
      <div className="min-h-screen bg-background flex items-center justify-center">
        <Loader2 className="w-10 h-10 text-violet-400 animate-spin" />
      </div>
    )
  }

  if (sessionPhase === 'needs_scan') {
    return (
      <div className="min-h-screen bg-background text-foreground px-4 py-20 flex items-center justify-center relative overflow-hidden">
        <div className="ambient-glow w-[500px] h-[500px] bg-violet-600/8 -top-32 -right-32" />
        <div className="ambient-glow w-[400px] h-[400px] bg-blue-600/6 bottom-20 -left-32" style={{ animationDelay: '3s' }} />
        <div className="relative z-10 max-w-md w-full">
          <div className="liquid-glass rounded-3xl p-8 sm:p-10 border border-white/8 text-center">
            <div className="w-20 h-20 mx-auto rounded-2xl bg-gradient-to-br from-violet-500/20 to-blue-500/15 border border-violet-500/25 flex items-center justify-center mb-6 animate-float">
              <Brain className="w-10 h-10 text-violet-300" />
            </div>
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full border border-yellow-500/25 bg-yellow-500/10 text-xs text-yellow-300/90 mb-4">
              <span className="relative flex h-2 w-2">
                <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-yellow-400 opacity-75" />
                <span className="relative inline-flex rounded-full h-2 w-2 bg-yellow-500" />
              </span>
              Scan required
            </div>
            <h1 className="text-3xl font-bold mb-3" style={{ fontFamily: 'var(--font-heading)', letterSpacing: '-0.03em' }}>
              <span className="text-foreground">Go for a </span>
              <span className="text-gradient-brand">scan first</span>
            </h1>
            <p className="text-foreground/55 leading-relaxed mb-8">
              Sessions are tailored to your latest brain scan — pose selection, affected hand,
              and difficulty all come from the scan analysis.
              Upload a brain scan and we'll build your rehab plan.
            </p>
            <div className="flex flex-col sm:flex-row gap-3">
              <button
                onClick={() => navigate('/scan')}
                className="group flex-1 inline-flex items-center justify-center gap-2 px-6 py-3.5 rounded-xl font-semibold text-zinc-950 transition-all duration-300 hover:-translate-y-0.5 hover:shadow-[0_8px_30px_rgba(255,255,255,0.18)] relative overflow-hidden"
                style={{ background: '#f4f4f5' }}
              >
                <div className="absolute inset-0 bg-gradient-to-r from-white/0 via-white/20 to-white/0 -translate-x-full group-hover:translate-x-full transition-transform duration-700" />
                <Brain className="w-5 h-5" />
                Upload Brain Scan
                <ArrowRight className="w-5 h-5" />
              </button>
              <button
                onClick={() => navigate('/')}
                className="px-6 py-3.5 rounded-xl font-semibold text-foreground/60 hover:text-foreground border border-white/10 hover:border-white/25 transition-all duration-200"
              >
                Back home
              </button>
            </div>
          </div>
        </div>
      </div>
    )
  }

  if (sessionPhase === 'analyzing' || sessionPhase === 'start_analyzing') {
    const title = sessionPhase === 'analyzing' ? 'Analyzing your scan…' : 'Preparing your session…'
    const sub =
      sessionPhase === 'analyzing'
        ? 'Matching scan findings to your hand exercises'
        : 'Loading camera and session plan'
    return (
      <div className="min-h-screen bg-background text-foreground flex flex-col items-center justify-center px-6">
        <div className="relative w-24 h-24 mb-8">
          <div className="absolute inset-0 rounded-full border-2 border-violet-500/20" />
          <div className="absolute inset-0 rounded-full border-2 border-t-violet-400 border-transparent animate-spin" />
          <Brain className="absolute inset-0 m-auto w-10 h-10 text-violet-400 opacity-90" />
        </div>
        <h2 className="text-2xl font-bold text-foreground mb-2">{title}</h2>
        <p className="text-foreground/50 text-sm text-center max-w-md">{sub}</p>
        <div className="mt-8 flex gap-2">
          {[0, 1, 2].map(i => (
            <span
              key={i}
              className="w-2.5 h-2.5 rounded-full bg-violet-500/50 animate-pulse"
              style={{ animationDelay: `${i * 180}ms` }}
            />
          ))}
        </div>
      </div>
    )
  }

  // ─── Setup ─────────────────────────────────────────
  if (sessionPhase === 'setup') {
    return (
      <div className="min-h-screen bg-background text-foreground px-4 py-20 relative overflow-hidden">
        <div className="ambient-glow w-[500px] h-[500px] bg-violet-600/8 -top-32 -right-32" />
        <div className="ambient-glow w-[400px] h-[400px] bg-blue-600/6 bottom-20 -left-32" style={{ animationDelay: '3s' }} />
        <div className="relative z-10 max-w-2xl mx-auto space-y-8">
          <div className="text-center">
            <div className="inline-flex items-center gap-2 px-4 py-2 rounded-full border border-violet-500/20 bg-violet-500/5 text-sm text-violet-300/80 mb-4">
              <span className="relative flex h-2 w-2"><span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-violet-400 opacity-75" /><span className="relative inline-flex rounded-full h-2 w-2 bg-violet-500" /></span>
              Rehab Configuration
            </div>
            <h1 className="text-4xl font-bold mb-2" style={{ fontFamily: 'var(--font-heading)', letterSpacing: '-0.03em' }}>
              <span className="text-foreground">New </span><span className="text-gradient-brand">Session</span>
            </h1>
            <p className="text-foreground/40">Configure your rehabilitation — based on your latest scan</p>
          </div>

          {/* MRI → distinct pose plan (for demo / judges) */}
          {scanPlan && (
            <div className="liquid-glass rounded-2xl p-4 border border-cyan-500/25 bg-cyan-500/5">
              <div className="flex items-start gap-3">
                <div className="w-9 h-9 rounded-xl bg-cyan-500/15 border border-cyan-500/25 flex items-center justify-center shrink-0">
                  <Target className="w-5 h-5 text-cyan-400" />
                </div>
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-semibold text-cyan-200 mb-0.5">{scanPlan.label}</p>
                  <p className="text-xs text-foreground/55 leading-relaxed">{scanPlan.description}</p>
                  <p className="text-[10px] font-mono text-foreground/35 mt-2 tabular-nums">
                    Plan ID: {scanPlan.planId} · {scanPlan.exercises.length} poses
                  </p>
                </div>
              </div>
            </div>
          )}

          <MedicalDisclaimer />

          {aiRec && (
            <div className="liquid-glass rounded-2xl p-4 border border-emerald-500/25 bg-emerald-500/5">
              <p className="text-sm font-semibold text-emerald-200 mb-1">
                AI rehab model: {aiRec.plan_label} · {aiRec.recommended_difficulty} difficulty
              </p>
              <ul className="space-y-0.5">
                {aiRec.reasoning.map((r, i) => (
                  <li key={i} className="text-xs text-foreground/55 leading-relaxed">• {r}</li>
                ))}
              </ul>
            </div>
          )}

          {/* Brain Scan Recommendation Banner */}
          {scanAnalysis && scanAnalysis.stroke_type !== 'None' && (
            <div className="liquid-glass rounded-2xl p-4 border border-violet-500/20 bg-violet-500/5">
              <div className="flex items-start gap-3">
                <div className="w-9 h-9 rounded-xl bg-violet-500/15 border border-violet-500/25 flex items-center justify-center shrink-0">
                  <Brain className="w-5 h-5 text-violet-400" />
                </div>
                <div>
                  <p className="text-sm font-semibold text-violet-300 mb-0.5">
                    Brain scan detected: {scanAnalysis.stroke_type} Stroke
                  </p>
                  <p className="text-xs text-foreground/55 leading-relaxed">
                    Each scan type maps to a different pose list above — compare scans side-by-side for your demo.
                  </p>
                </div>
              </div>
            </div>
          )}

          {/* Hand Selection */}
          <div className="liquid-glass rounded-2xl p-6">
            <h2 className="text-lg font-semibold mb-4 flex items-center gap-2">
              <Hand className="w-5 h-5 text-blue-400" /> Affected Hand
            </h2>
            <div className="flex gap-3">
              {(['left', 'right'] as const).map(h => (
                <button
                  key={h}
                  onClick={() => setHand(h)}
                  className={`flex-1 py-3 rounded-xl font-medium transition-all duration-300 ${
                    hand === h
                      ? 'bg-blue-600/30 border border-blue-500/50 text-blue-300'
                      : 'bg-white/5 border border-white/10 text-foreground/40 hover:bg-white/10'
                  }`}
                >
                  <Hand className={`w-5 h-5 mx-auto mb-1 ${h === 'left' ? 'scale-x-[-1]' : ''}`} />
                  {h.charAt(0).toUpperCase() + h.slice(1)}
                </button>
              ))}
            </div>
          </div>

          {/* Healthy-hand reference: the patient's own target */}
          <div className="liquid-glass rounded-2xl p-6">
            <h2 className="text-lg font-semibold mb-2 flex items-center gap-2">
              <Hand className="w-5 h-5 text-emerald-400" /> Your healthy hand as the target
            </h2>
            {handRef ? (
              <p className="text-sm text-foreground/60 mb-3">
                Recorded {Object.keys(handRef.poses).length} pose{Object.keys(handRef.poses).length === 1 ? '' : 's'} with
                your {handRef.healthy_hand} hand
                {handRef.at ? ` on ${new Date(handRef.at).toLocaleDateString()}` : ''}. Your {otherHand(handRef.healthy_hand)}{' '}
                hand is matched against that shape as well as the standard one.
                {capturablePoses(exercises).some(g => !handRef.poses[g]) && ' Some of today\'s poses are not recorded yet.'}
              </p>
            ) : (
              <p className="text-sm text-foreground/60 mb-3">
                Make today's poses once with your {otherHand(hand)} (healthy) hand, about a minute. Your {hand} hand is then
                compared with yourself, not with a standard hand.
              </p>
            )}
            <button
              disabled={capturablePoses(exercises).length === 0}
              onClick={() => setShowRefCapture(true)}
              className="rounded-xl border border-emerald-400/30 bg-emerald-500/15 px-4 py-2 text-sm font-medium text-emerald-200 hover:bg-emerald-500/25 disabled:opacity-40"
            >
              {handRef ? 'Record again' : 'Record my healthy hand'}
            </button>
          </div>
          {showRefCapture && (
            <ReferenceCapture
              poses={capturablePoses(exercises)}
              healthyHand={otherHand(hand)}
              onCancel={() => setShowRefCapture(false)}
              onDone={ref => {
                handRefRef.current = ref
                setHandRef(ref)
                setShowRefCapture(false)
              }}
            />
          )}

          {/* Exercises — scan-first list + optional full picker */}
          <div className="liquid-glass rounded-2xl p-6">
            <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
              <h2 className="text-lg font-semibold flex items-center gap-2">
                <Target className="w-5 h-5 text-purple-400" /> Selected poses
              </h2>
              <button
                type="button"
                onClick={() => setShowExercisePicker(p => !p)}
                className="text-xs font-medium text-violet-300 hover:text-violet-200 underline-offset-2 hover:underline"
              >
                {showExercisePicker ? 'Hide library' : 'Add / change exercises'}
              </button>
            </div>
            {carried && (carried.next_difficulty || Object.keys(carried.pose_levels).length > 0 || ladderSteps.length > 0) && (
              <div className="mb-3 rounded-lg border border-sky-400/25 bg-sky-400/10 px-3 py-2 text-xs text-sky-100/90 space-y-1">
                <p className="font-semibold">Continuing from your last session</p>
                {carried.next_difficulty && (
                  <p>
                    Difficulty: <span className="capitalize">{carried.next_difficulty}</span>
                    {carried.reasons[0] ? ` — ${carried.reasons[0]}` : ''}
                  </p>
                )}
                {ladderSteps.length > 0 && !userEditedExercises && (
                  <p className="text-emerald-200/90">
                    Stepped up after two clean sessions:{' '}
                    {ladderSteps
                      .map(st => `${GESTURE_LIST.find(x => x.id === st.from)?.label ?? st.from} → ${GESTURE_LIST.find(x => x.id === st.to)?.label ?? st.to}`)
                      .join(', ')}
                  </p>
                )}
                {Object.keys(carried.pose_levels).length > 0 && (
                  <p>
                    Starting in an easier form:{' '}
                    {Object.keys(carried.pose_levels)
                      .map(g => GESTURE_LIST.find(x => x.id === g)?.label ?? g)
                      .join(', ')}
                  </p>
                )}
              </div>
            )}
            {carriedMoves.length > 0 && !userEditedExercises && (
              <p className="mb-3 rounded-lg border border-yellow-400/25 bg-yellow-400/10 px-3 py-2 text-xs text-yellow-100/90">
                Added from your last session, for the fingers that lagged:{' '}
                {carriedMoves.map(c => `${fingerName(lang, c.finger)} → ${c.moves
                  .map(g => GESTURE_LIST.find(x => x.id === g)?.label ?? g).join(', ')}`).join(' · ')}
              </p>
            )}
            <div className="flex flex-wrap gap-2 mb-4">
              {exercises.map(id => {
                const g = GESTURE_LIST.find(x => x.id === id)
                return (
                  <button
                    key={id}
                    type="button"
                    onClick={() => toggleExercise(id)}
                    className="inline-flex items-center gap-2 pl-3 pr-2 py-1.5 rounded-full bg-purple-600/20 border border-purple-500/40 text-sm text-purple-200 hover:bg-purple-600/30"
                  >
                    <GestureGlyph gesture={id} className="w-5 h-5" />
                    <span>{g?.label ?? id}</span>
                    <span className="text-foreground/40 text-lg leading-none">×</span>
                  </button>
                )
              })}
            </div>
            {showExercisePicker && (
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 max-h-[min(320px,45vh)] overflow-y-auto pr-1 pt-2 border-t border-white/10">
                {GESTURE_LIST.map(ex => (
                  <button
                    key={ex.id}
                    type="button"
                    onClick={() => toggleExercise(ex.id)}
                    className={`p-3 rounded-xl text-center transition-all duration-300 ${
                      exercises.includes(ex.id)
                        ? 'bg-purple-600/25 border border-purple-500/50 text-purple-300'
                        : 'bg-white/5 border border-white/10 text-foreground/40 hover:bg-white/10'
                    }`}
                  >
                    <GestureGlyph gesture={ex.id} className="w-8 h-8 mx-auto mb-1" />
                    <span className="text-xs">{ex.label}</span>
                  </button>
                ))}
              </div>
            )}
          </div>

          {/* Difficulty */}
          <div className="liquid-glass rounded-2xl p-6">
            <h2 className="text-lg font-semibold mb-4 flex items-center gap-2">
              <Zap className="w-5 h-5 text-yellow-400" /> Difficulty
            </h2>
            <div className="flex gap-3">
              {(['easy', 'medium', 'hard'] as const).map(d => (
                <button
                  key={d}
                  onClick={() => {
                    userPickedDifficultyRef.current = true
                    setDifficulty(d)
                  }}
                  className={`flex-1 py-3 rounded-xl font-medium capitalize transition-all duration-300 ${
                    difficulty === d
                      ? d === 'easy' ? 'bg-green-600/25 border border-green-500/50 text-green-300'
                        : d === 'medium' ? 'bg-yellow-600/25 border border-yellow-500/50 text-yellow-300'
                        : 'bg-red-600/25 border border-red-500/50 text-red-300'
                      : 'bg-white/5 border border-white/10 text-foreground/40 hover:bg-white/10'
                  }`}
                >
                  {d}
                </button>
              ))}
            </div>
          </div>

          {/* Duration */}
          <div className="liquid-glass rounded-2xl p-6 border border-white/[0.06]">
            <h2 className="text-lg font-semibold mb-4 flex items-center gap-2">
              <Clock className="w-5 h-5 text-cyan-400" /> Duration
            </h2>
            <div className="flex gap-3">
              {DURATIONS.map(d => (
                <button
                  key={d}
                  onClick={() => setDuration(d)}
                  className={`flex-1 py-3 rounded-xl font-medium transition-all duration-300 ${
                    duration === d
                      ? 'bg-cyan-600/25 border border-cyan-500/50 text-cyan-300'
                      : 'bg-white/5 border border-white/10 text-foreground/40 hover:bg-white/10'
                  }`}
                >
                  {d} min
                </button>
              ))}
            </div>
          </div>

          {/* Start Button */}
          <button
            onClick={handleStart}
            disabled={exercises.length === 0 || loading || !planLoaded}
            className="group w-full py-4 rounded-2xl font-bold text-lg transition-all duration-300 text-zinc-950 disabled:opacity-40 disabled:cursor-not-allowed flex items-center justify-center gap-3 relative overflow-hidden hover:-translate-y-0.5 hover:shadow-[0_8px_40px_rgba(255,255,255,0.18)]"
            style={{ background: '#f4f4f5' }}
          >
            <div className="absolute inset-0 bg-gradient-to-r from-white/0 via-white/20 to-white/0 -translate-x-full group-hover:translate-x-full transition-transform duration-700" />
            {loading ? (
              <div className="w-6 h-6 border-2 border-black/20 border-t-black rounded-full animate-spin" />
            ) : !planLoaded ? (
              <>
                <Loader2 className="w-5 h-5 animate-spin" /> Loading scan plan…
              </>
            ) : (
              <>
                <Play className="w-6 h-6" /> Start Session
              </>
            )}
          </button>
        </div>
      </div>
    )
  }

  // ─── Active ────────────────────────────────────────
  if (sessionPhase === 'active') {
    return (
      <div className="min-h-screen bg-background text-foreground px-4 py-12 flex flex-col items-center relative overflow-hidden">
        <div className="ambient-glow w-[500px] h-[500px] bg-purple-600/6 -top-32 -right-32" />
        <div className="ambient-glow w-[400px] h-[400px] bg-blue-600/5 bottom-20 -left-32" style={{ animationDelay: '3s' }} />
        <div className="relative z-10 max-w-5xl w-full space-y-6">
          {/* Target gesture label */}
          <div className="text-center">
            <p className="text-xs text-foreground/30 uppercase tracking-[0.2em] font-bold mb-2">Target Gesture</p>
            <h2 className="text-3xl font-bold text-gradient-brand capitalize">
              {currentGesture.replace('_', ' ')}
            </h2>
          </div>

          {/* Reference + guide vs live camera */}
          <div className="liquid-glass rounded-3xl p-4 sm:p-6 relative">
            <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
              <div className="w-48 h-48 rounded-full bg-blue-500/5 pulse-ring" />
            </div>
            <div className="relative grid grid-cols-1 lg:grid-cols-2 gap-6 items-stretch">
              <div className="space-y-2">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-violet-300/90 flex items-center gap-2">
                  <Target className="w-3.5 h-3.5" /> Target — match this
                  {handRef?.poses[currentGesture] && (
                    <span className="rounded-full border border-emerald-400/30 bg-emerald-400/10 px-2 py-0.5 text-[10px] normal-case tracking-normal text-emerald-200">
                      your healthy hand's shape
                    </span>
                  )}
                </p>
                <div className="flex items-center justify-center rounded-2xl border border-white/10 bg-black/15 px-4 py-5">
                  <TargetPose
                    gesture={currentGesture}
                    instruction={gestureMsg(currentGesture)}
                    flags={sessionPhase === 'active' ? twin.flags : null}
                    aligned={sessionPhase === 'active' && poseVerify.handPresent && effectiveMatch >= passBar}
                  />
                </div>
              </div>
              <div className="space-y-2 flex flex-col">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-cyan-300/90 flex items-center gap-2">
                  <Camera className="w-3.5 h-3.5" /> You — live camera
                </p>
                <div className="flex-1 rounded-2xl border border-white/10 bg-black/30 overflow-hidden min-h-[200px] flex flex-col relative">
                  <div className="relative flex-1 min-h-[200px] max-h-80">
                    <video
                      ref={videoRef}
                      autoPlay
                      playsInline
                      muted
                      onLoadedMetadata={e => {
                        const { videoWidth: w, videoHeight: h } = e.currentTarget
                        if (w && h) setVideoAspect(w / h)
                      }}
                      className="absolute inset-0 w-full h-full object-cover -scale-x-100"
                    />
                    <canvas
                      ref={canvasRef}
                      className="absolute inset-0 w-full h-full object-cover pointer-events-none -scale-x-100"
                      aria-hidden
                    />
                    <div className="absolute top-2 left-2 right-2 flex flex-wrap items-start justify-between gap-2 pointer-events-none">
                      <div
                        className={`rounded-lg px-2.5 py-1.5 text-[11px] font-medium backdrop-blur-sm border ${
                          poseVerify.error
                            ? 'bg-red-500/20 border-red-400/40 text-red-200'
                            : poseVerify.matchPct >= 75
                              ? 'bg-emerald-500/25 border-emerald-400/35 text-emerald-100'
                              : 'bg-black/50 border-white/15 text-foreground/90'
                        }`}
                      >
                        {poseVerify.error ? (
                          <span>Tracker: {poseVerify.error}</span>
                        ) : !poseVerify.ready ? (
                          <span>
                            {ARM_EXERCISE_IDS.includes(currentGesture)
                              ? 'Loading hand + arm trackers…'
                              : 'Loading hand tracker…'}
                          </span>
                        ) : (
                          <>
                            <span className="tabular-nums font-bold">{poseVerify.matchPct}%</span>
                            <span className="text-foreground/70"> match</span>
                            {ARM_EXERCISE_IDS.includes(currentGesture) && (
                              <span className="block text-[10px] text-cyan-300/80 mt-0.5">
                                {poseVerify.posePresent ? 'Arms tracked (cyan)' : 'Step back — show upper body'}
                              </span>
                            )}
                            {poseVerify.detected && poseVerify.detected !== currentGesture && (
                              <span className="block text-[10px] text-foreground/55 mt-0.5">
                                Camera sees: {poseVerify.detected.replace(/_/g, ' ')}
                              </span>
                            )}
                          </>
                        )}
                      </div>
                      {mood.ready && (
                        <div
                          className={`rounded-lg px-2.5 py-1.5 text-[11px] font-medium backdrop-blur-sm border ${
                            !mood.faceVisible
                              ? 'bg-black/50 border-white/15 text-foreground/60'
                              : mood.mood === 'frustrated'
                                ? 'bg-red-500/25 border-red-400/40 text-red-100'
                                : mood.mood === 'strained'
                                  ? 'bg-amber-500/25 border-amber-400/40 text-amber-100'
                                  : 'bg-emerald-500/20 border-emerald-400/35 text-emerald-100'
                          }`}
                        >
                          {t('mood')}:{' '}
                          {!mood.faceVisible
                            ? '—'
                            : t(
                                mood.mood === 'frustrated'
                                  ? 'moodFrustrated'
                                  : mood.mood === 'strained'
                                    ? 'moodStrained'
                                    : 'moodCalm',
                              )}
                        </div>
                      )}
                    </div>
                  </div>
                  <p className="text-[10px] text-center text-foreground/25 py-2 px-2 border-t border-white/5">
                    {ARM_EXERCISE_IDS.includes(currentGesture)
                      ? 'Mirror view — cyan lines: shoulders & arms; blue/pink: hand. Match the target.'
                      : 'Mirror view — skeleton overlay tracks your hand; match the target'}
                  </p>
                </div>
              </div>
            </div>

            {/* Hold-time progress — fills when matching, rewards sustained pose */}
            <div className="mt-4 px-1">
              <div className="flex items-center justify-between mb-1.5">
                <span className="text-[10px] font-semibold uppercase tracking-wider text-foreground/50">
                  Hold progress
                </span>
                <span className="text-[10px] tabular-nums text-foreground/40">
                  {Math.round(holdProgress * 100)}%
                </span>
              </div>
              <div className="h-1.5 w-full rounded-full bg-white/5 overflow-hidden">
                <div
                  className="h-full rounded-full transition-all duration-100 ease-linear"
                  style={{
                    width: `${Math.min(100, holdProgress * 100)}%`,
                    background: holdProgress >= 1
                      ? 'linear-gradient(90deg, #34d399, #10b981)'
                      : 'linear-gradient(90deg, #a1a1aa, #f4f4f5)',
                  }}
                />
              </div>
            </div>
          </div>

          {/* Digital twin: the patient's hand in 3D, the target as a dotted outline, aligned fingers in yellow */}
          {!ARM_EXERCISE_IDS.includes(currentGesture) && (
            <div className="liquid-glass rounded-3xl p-4 sm:p-6">
              <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-foreground/60">
                  Digital twin — your hand, live
                </p>
                <p className="text-[11px] text-foreground/40">
                  dotted grey: where your hand should be · yellow: finger aligned · drag to turn
                </p>
              </div>
              <div className="grid grid-cols-1 gap-5 md:grid-cols-[1.4fr_1fr]">
                <div className="relative h-72 overflow-hidden rounded-2xl border border-white/10 bg-black/25">
                  <Suspense fallback={
                    <div className="flex h-full items-center justify-center text-xs text-foreground/40">
                      <Loader2 className="mr-2 h-4 w-4 animate-spin" /> Loading 3D twin…
                    </div>
                  }>
                    <HandTwin3D live={twin.live} rest={REST_HAND} ghost={twin.ghost} flags={twin.flags} />
                  </Suspense>
                  {!poseVerify.handPresent && poseVerify.ready && (
                    <p className="pointer-events-none absolute inset-x-0 bottom-3 text-center text-xs text-foreground/55">
                      Waiting for your hand — the twin rests until it sees you
                    </p>
                  )}
                </div>
                <TwinReadout
                  live={twin.liveBend}
                  target={twin.target}
                  flags={twin.flags}
                  lang={lang}
                  level={assistLevel}
                  passBar={passBar}
                  source="camera"
                />
              </div>
            </div>
          )}

          {/* Message */}
          <div className="text-center min-h-8">
            <p className={`text-lg font-semibold transition-all duration-300 ${
              messageTone === 'success' ? 'text-green-400' : messageTone === 'warn' ? 'text-yellow-400' : 'text-blue-300'
            }`}>
              {message}
            </p>
          </div>

          {/* Timer + Score row */}
          <div className="flex items-center justify-between gap-4">
            <CircularTimer remaining={timeLeft} total={totalTime} />

            <div className="liquid-glass rounded-2xl px-6 py-4 text-center flex-1 border border-white/[0.06]">
              <p className="text-xs text-foreground/30 uppercase tracking-[0.15em] font-bold mb-1">Score</p>
              <p className="text-4xl font-bold text-gradient-brand tabular-nums">{score}</p>
            </div>
          </div>

          {/* Voice + End buttons */}
          <div className="flex gap-3">
            <button
              onClick={() => playVoice(currentGesture)}
              className="flex-1 py-3 rounded-xl liquid-glass text-blue-300 hover:bg-white/10 transition-all flex items-center justify-center gap-2 font-medium"
            >
              <Volume2 className="w-5 h-5" /> Replay Voice
            </button>
            <button
              onClick={handleEnd}
              className="flex-1 py-3 rounded-xl bg-red-600/20 border border-red-500/30 text-red-300 hover:bg-red-600/30 transition-all flex items-center justify-center gap-2 font-medium"
            >
              <Square className="w-5 h-5" /> End Session
            </button>
          </div>
        </div>
      </div>
    )
  }

  // ─── Complete ──────────────────────────────────────
  return (
    <div className="min-h-screen bg-background text-foreground px-4 py-20 flex items-center justify-center relative overflow-hidden">
      <div className="ambient-glow w-[500px] h-[500px] bg-emerald-600/8 top-[30%] left-[20%]" />
      <div className="ambient-glow w-[400px] h-[400px] bg-purple-600/6 bottom-[20%] right-[20%]" style={{ animationDelay: '3s' }} />
      <div className="relative z-10 max-w-md w-full space-y-8 text-center">
        <div>
          <div className="w-20 h-20 mx-auto rounded-full bg-gradient-to-br from-emerald-500/20 to-green-500/15 border border-emerald-500/30 flex items-center justify-center mb-5 animate-float">
            <Trophy className="w-10 h-10 text-emerald-400" />
          </div>
          <h1 className="text-3xl font-bold mb-2" style={{ fontFamily: 'var(--font-heading)', letterSpacing: '-0.03em' }}>
            <span className="text-foreground">Session </span><span className="text-gradient-brand">Complete!</span>
          </h1>
          <p className="text-foreground/40">Great work on your rehabilitation</p>
        </div>

        <div className="grid grid-cols-3 gap-4">
          <div className="liquid-glass rounded-2xl p-5 border border-white/[0.06]">
            <p className="text-xs text-foreground/30 uppercase tracking-wider font-bold mb-1">Score</p>
            <p className="text-2xl font-bold text-blue-400">{result?.total_score ?? 0}</p>
          </div>
          <div className="liquid-glass rounded-2xl p-5 border border-white/[0.06]">
            <p className="text-xs text-foreground/30 uppercase tracking-wider font-bold mb-1">Duration</p>
            <p className="text-2xl font-bold text-purple-400">
              {result ? `${Math.floor(result.duration / 60)}:${(result.duration % 60).toString().padStart(2, '0')}` : '0:00'}
            </p>
          </div>
          <div className="liquid-glass rounded-2xl p-5 border border-white/[0.06]">
            <p className="text-xs text-foreground/30 uppercase tracking-wider font-bold mb-1">Avg Match</p>
            <p className="text-2xl font-bold text-pink-400">{result?.avg_match ?? 0}%</p>
          </div>
        </div>

        {result && (
          <div className="liquid-glass rounded-2xl p-4 border border-white/6 text-sm text-foreground/60 space-y-1">
            <p>
              Average strain: <span className="font-semibold text-foreground">{result.avg_frustration}%</span>
            </p>
            <p>
              Next session difficulty: <span className="font-semibold text-foreground">{result.next_difficulty}</span>
            </p>
            {result.difficulty_reasons.map(r => (
              <p key={r} className="text-xs text-foreground/45">{r}</p>
            ))}
            {Object.keys(result.carried_levels).length > 0 && (
              <p className="text-xs text-foreground/45">
                Starting eased next time:{' '}
                {Object.keys(result.carried_levels)
                  .map(g => GESTURE_LIST.find(x => x.id === g)?.label ?? g)
                  .join(', ')}
                . Two clean holds bring each back to the full pose.
              </p>
            )}
            {result.own_hand_poses > 0 && (
              <p className="text-xs text-foreground/45">
                {result.own_hand_poses} pose{result.own_hand_poses === 1 ? ' was' : 's were'} matched against your own
                healthy hand as well as the standard shape.
              </p>
            )}
            {result.step_ups.length > 0 && (
              <p className="text-xs text-emerald-300/80">
                Stepping up next time:{' '}
                {result.step_ups
                  .map(st => `${GESTURE_LIST.find(x => x.id === st.from)?.label ?? st.from} → ${GESTURE_LIST.find(x => x.id === st.to)?.label ?? st.to}`)
                  .join(', ')}{' '}
                (clean two sessions in a row)
              </p>
            )}
            <p className="text-sm text-foreground/40">
              Coach: {result.coach.nudges} nudge{result.coach.nudges === 1 ? '' : 's'}
              {result.coach.easedPoses.length > 0 && (
                <> · eased {result.coach.easedPoses.map(g => g.replace(/_/g, ' ')).join(', ')}</>
              )}
              {result.coach.slowdowns > 0 && <> · pace slowed {result.coach.slowdowns}×</>}
              {result.coach.levelUps > 0 && <> · stepped back up {result.coach.levelUps}×</>}
              {result.coach.easedPoses.length > 0 && (
                <span className="block text-xs text-foreground/30">
                  Eased poses counted partial bend; the recorded match % is the camera's own, unassisted.
                </span>
              )}
            </p>
            {result.suggestions.length > 0 && (
              <div className="mt-2 rounded-xl border border-yellow-400/25 bg-yellow-400/5 p-3 text-left">
                <p className="text-xs font-semibold uppercase tracking-wider text-yellow-200/80">Suggested for next session</p>
                <ul className="mt-2 space-y-1 text-sm text-foreground/75">
                  {result.suggestions.map(sg => (
                    <li key={sg.finger}>
                      <span className="text-yellow-200">{fingerName(lang, sg.finger)}</span> lagged most —{' '}
                      {sg.moves.map(g => GESTURE_LIST.find(x => x.id === g)?.label ?? g).join(', ')}
                    </li>
                  ))}
                </ul>
                <p className="mt-2 text-[11px] text-foreground/40">Added to your next session's plan automatically.</p>
              </div>
            )}
          </div>
        )}

        <div className="flex gap-3">
          <a
            href="/dashboard"
            className="flex-1 py-3 rounded-xl liquid-glass text-blue-300 hover:bg-white/10 transition-all flex items-center justify-center gap-2 font-medium"
          >
            View Dashboard <ArrowRight className="w-4 h-4" />
          </a>
          <button
            onClick={handleReset}
            className="flex-1 py-3 rounded-xl bg-white/5 border border-white/10 text-foreground/50 hover:bg-white/10 transition-all flex items-center justify-center gap-2 font-medium"
          >
            <RotateCcw className="w-4 h-4" /> New Session
          </button>
        </div>
      </div>
    </div>
  )
}
