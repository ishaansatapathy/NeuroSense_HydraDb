/**
 * Record the healthy hand, pose by pose, so the affected hand is matched against the patient's own shape.
 *
 * For each hand pose of today's plan: the target drawing is shown, a 3 s countdown lets the patient form the pose with
 * the healthy hand, then 1.6 s of camera frames are averaged (lib/handReference.summariseCapture). A recording with the
 * hand mostly out of view, or clearly not the pose, is refused with the reason; the patient can retry or skip. Nothing is
 * saved until the end, and then all recorded poses replace the old reference at once.
 */
import { useEffect, useRef, useState } from 'react'
import { Camera, Check, Loader2, RotateCcw, SkipForward, X } from 'lucide-react'
import type { Gesture } from '../config/gestures'
import { GESTURE_LIST } from '../config/gestures'
import { useHandPoseVerification } from '../hooks/useHandPoseVerification'
import { fingerCurl, type Bend } from '../lib/handModel'
import { summariseCapture, type CaptureSample, type HandReference } from '../lib/handReference'
import { putHandReference } from '../lib/api'
import TargetPose from './TargetPose'

const COUNTDOWN_MS = 3000
const RECORD_MS = 1600

type Phase = 'ready' | 'countdown' | 'recording' | 'failed' | 'saving' | 'error'

const REASONS = {
  too_short: 'The camera did not get enough frames. Try again.',
  no_hand: 'Your hand left the camera view. Keep it in the frame and try again.',
  wrong_pose: "That didn't look like this pose yet. Match the drawing and try again.",
}

export default function ReferenceCapture({ poses, healthyHand, onDone, onCancel }: {
  poses: Gesture[]
  healthyHand: 'left' | 'right'
  onDone: (ref: HandReference | null) => void
  onCancel: () => void
}) {
  const videoRef = useRef<HTMLVideoElement | null>(null)
  const canvasRef = useRef<HTMLCanvasElement | null>(null)
  const [aspect, setAspect] = useState(4 / 3)
  const [idx, setIdx] = useState(0)
  const [phase, setPhase] = useState<Phase>('ready')
  const [failReason, setFailReason] = useState('')
  const [countdown, setCountdown] = useState(3)
  const [recorded, setRecorded] = useState<Partial<Record<Gesture, Bend>>>({})
  const samplesRef = useRef<CaptureSample[]>([])
  const pose = poses[Math.min(idx, poses.length - 1)]
  const label = (g: Gesture) => GESTURE_LIST.find(x => x.id === g)?.label ?? g

  // own camera, for as long as the panel is open
  useEffect(() => {
    let stream: MediaStream | null = null
    let cancelled = false
    navigator.mediaDevices
      ?.getUserMedia({ video: { facingMode: 'user', width: { ideal: 640 }, height: { ideal: 480 } }, audio: false })
      .then(s => {
        if (cancelled) return s.getTracks().forEach(t => t.stop())
        stream = s
        if (videoRef.current) {
          videoRef.current.srcObject = s
          videoRef.current.play().catch(() => {})
        }
      })
      .catch(() => setPhase('error'))
    return () => {
      cancelled = true
      stream?.getTracks().forEach(t => t.stop())
    }
  }, [])

  const verify = useHandPoseVerification(videoRef, canvasRef, pose, idx < poses.length, false, healthyHand)

  // collect frames while recording
  useEffect(() => {
    if (phase !== 'recording') return
    samplesRef.current.push({ bend: fingerCurl(verify.landmarks, aspect), match: verify.handPresent ? verify.matchPct : 0 })
  }, [phase, verify.landmarks, verify.matchPct, verify.handPresent, aspect])

  // countdown → record → judge
  useEffect(() => {
    if (phase === 'countdown') {
      const tick = setInterval(() => setCountdown(c => Math.max(1, c - 1)), 1000)
      const go = setTimeout(() => {
        samplesRef.current = []
        setPhase('recording')
      }, COUNTDOWN_MS)
      return () => {
        clearInterval(tick)
        clearTimeout(go)
      }
    }
    if (phase === 'recording') {
      const stop = setTimeout(() => {
        const out = summariseCapture(samplesRef.current)
        if (out.ok) {
          setRecorded(r => ({ ...r, [pose]: out.bend }))
          setIdx(i => i + 1)
          setPhase('ready')
        } else {
          setFailReason(REASONS[out.reason])
          setPhase('failed')
        }
      }, RECORD_MS)
      return () => clearTimeout(stop)
    }
  }, [phase, pose])

  const finished = idx >= poses.length
  const save = async () => {
    setPhase('saving')
    try {
      onDone(await putHandReference({ healthy_hand: healthyHand, poses: recorded }))
    } catch {
      setFailReason('Could not save. Check the connection and try again.')
      setPhase('failed')
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4" role="dialog" aria-modal="true" aria-label="Record your healthy hand">
      <div className="liquid-glass w-full max-w-3xl rounded-2xl border border-white/10 bg-background/95 p-5">
        <div className="mb-4 flex items-start justify-between gap-4">
          <div>
            <h2 className="text-lg font-semibold">Record your healthy hand</h2>
            <p className="text-sm text-foreground/50">
              Use your <span className="font-semibold text-foreground/80">{healthyHand}</span> hand. Its shape becomes the
              target for your other hand: you are compared with yourself.
            </p>
          </div>
          <button onClick={onCancel} className="rounded-lg p-1.5 text-foreground/50 hover:bg-white/10" aria-label="Close">
            <X className="h-5 w-5" />
          </button>
        </div>

        {phase === 'error' ? (
          <p className="rounded-lg border border-red-400/30 bg-red-500/10 p-3 text-sm text-red-200">
            The camera is not available. Allow camera access and open this again.
          </p>
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            <div className="relative aspect-[4/3] overflow-hidden rounded-xl bg-black">
              <video
                ref={videoRef}
                autoPlay
                playsInline
                muted
                onLoadedMetadata={e => {
                  const { videoWidth: w, videoHeight: h } = e.currentTarget
                  if (w && h) setAspect(w / h)
                }}
                className="absolute inset-0 h-full w-full object-cover -scale-x-100"
              />
              <canvas ref={canvasRef} className="pointer-events-none absolute inset-0 h-full w-full object-cover -scale-x-100" aria-hidden />
              {phase === 'countdown' && (
                <div className="absolute inset-0 flex items-center justify-center text-6xl font-bold text-white/90">{countdown}</div>
              )}
              {phase === 'recording' && (
                <div className="absolute left-2 top-2 flex items-center gap-1.5 rounded-full bg-red-600/80 px-2 py-0.5 text-xs font-semibold text-white">
                  <span className="h-2 w-2 animate-pulse rounded-full bg-white" /> Recording — hold still
                </div>
              )}
              {!verify.ready && (
                <div className="absolute inset-0 flex items-center justify-center gap-2 text-sm text-white/70">
                  <Loader2 className="h-4 w-4 animate-spin" /> Loading hand tracking…
                </div>
              )}
            </div>

            <div className="flex flex-col">
              {!finished ? (
                <>
                  <p className="text-xs uppercase tracking-wider text-foreground/40">
                    Pose {idx + 1} of {poses.length}
                  </p>
                  <p className="mb-2 text-xl font-semibold">{label(pose)}</p>
                  <div className="mb-3 flex-1">
                    <TargetPose gesture={pose} instruction={`Make this pose with your ${healthyHand} hand`} />
                  </div>
                  {phase === 'failed' && <p className="mb-3 text-sm text-amber-200">{failReason}</p>}
                  <div className="flex gap-2">
                    <button
                      disabled={!verify.ready || phase === 'countdown' || phase === 'recording'}
                      onClick={() => {
                        setCountdown(3)
                        setPhase('countdown')
                      }}
                      className="flex flex-1 items-center justify-center gap-2 rounded-xl bg-violet-600/80 px-4 py-2.5 font-medium text-white hover:bg-violet-600 disabled:opacity-40"
                    >
                      {phase === 'failed' ? <RotateCcw className="h-4 w-4" /> : <Camera className="h-4 w-4" />}
                      {phase === 'failed' ? 'Try again' : 'Record'}
                    </button>
                    <button
                      disabled={phase === 'countdown' || phase === 'recording'}
                      onClick={() => {
                        setIdx(i => i + 1)
                        setPhase('ready')
                      }}
                      className="flex items-center gap-1.5 rounded-xl border border-white/10 px-3 py-2.5 text-sm text-foreground/60 hover:bg-white/5 disabled:opacity-40"
                    >
                      <SkipForward className="h-4 w-4" /> Skip
                    </button>
                  </div>
                </>
              ) : (
                <div className="flex flex-1 flex-col justify-between">
                  <div>
                    <p className="mb-2 text-xl font-semibold">
                      {Object.keys(recorded).length} of {poses.length} poses recorded
                    </p>
                    <ul className="space-y-1 text-sm text-foreground/70">
                      {poses.map(g => (
                        <li key={g} className="flex items-center gap-2">
                          {recorded[g] ? <Check className="h-4 w-4 text-emerald-400" /> : <X className="h-4 w-4 text-foreground/30" />}
                          {label(g)}
                        </li>
                      ))}
                    </ul>
                    {phase === 'failed' && <p className="mt-3 text-sm text-amber-200">{failReason}</p>}
                  </div>
                  <button
                    disabled={phase === 'saving' || Object.keys(recorded).length === 0}
                    onClick={save}
                    className="mt-4 flex items-center justify-center gap-2 rounded-xl bg-emerald-600/80 px-4 py-2.5 font-medium text-white hover:bg-emerald-600 disabled:opacity-40"
                  >
                    {phase === 'saving' ? <Loader2 className="h-4 w-4 animate-spin" /> : <Check className="h-4 w-4" />}
                    Save as my reference
                  </button>
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
