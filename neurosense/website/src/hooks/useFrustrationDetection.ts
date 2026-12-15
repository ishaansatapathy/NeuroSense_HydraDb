import { useEffect, useRef, useState, type RefObject } from 'react'

const WASM_URL = 'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.34/wasm'
const FACE_MODEL_URL =
  'https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task'

/** Facial blendshapes that rise with effortful strain / frustration, with weights summing to 1. */
const STRAIN_WEIGHTS: Record<string, number> = {
  browDownLeft: 0.15,
  browDownRight: 0.15,
  mouthFrownLeft: 0.1,
  mouthFrownRight: 0.1,
  eyeSquintLeft: 0.075,
  eyeSquintRight: 0.075,
  mouthPressLeft: 0.075,
  mouthPressRight: 0.075,
  noseSneerLeft: 0.1,
  noseSneerRight: 0.1,
}

const SAMPLE_INTERVAL_MS = 200
// Raw blendshape sums are small even when grimacing; this gain maps a clear grimace near 1.
const GAIN = 2.2

export type Mood = 'calm' | 'strained' | 'frustrated'

export interface FrustrationState {
  ready: boolean
  faceVisible: boolean
  /** Smoothed 0–1 strain score. */
  frustration: number
  mood: Mood
}

export function moodFromScore(score: number): Mood {
  if (score >= 0.55) return 'frustrated'
  if (score >= 0.3) return 'strained'
  return 'calm'
}

export function useFrustrationDetection(
  videoRef: RefObject<HTMLVideoElement | null>,
  enabled: boolean,
): FrustrationState {
  const [state, setState] = useState<FrustrationState>({
    ready: false,
    faceVisible: false,
    frustration: 0,
    mood: 'calm',
  })
  const smoothRef = useRef(0)

  useEffect(() => {
    if (!enabled) return
    let cancelled = false
    let timer: ReturnType<typeof setInterval> | null = null
    let landmarker: { detectForVideo: (v: HTMLVideoElement, t: number) => unknown; close: () => void } | null = null

    ;(async () => {
      try {
        const { FilesetResolver, FaceLandmarker } = await import('@mediapipe/tasks-vision')
        const wasm = await FilesetResolver.forVisionTasks(WASM_URL)
        const fl = await FaceLandmarker.createFromOptions(wasm, {
          baseOptions: { modelAssetPath: FACE_MODEL_URL, delegate: 'CPU' },
          runningMode: 'VIDEO',
          numFaces: 1,
          outputFaceBlendshapes: true,
        })
        if (cancelled) {
          fl.close()
          return
        }
        landmarker = fl
        setState((s) => ({ ...s, ready: true }))

        timer = setInterval(() => {
          const video = videoRef.current
          if (!video || video.readyState < 2 || !landmarker) return
          const res = fl.detectForVideo(video, performance.now())
          const shapes = res.faceBlendshapes?.[0]?.categories
          if (!shapes) {
            setState((s) => (s.faceVisible ? { ...s, faceVisible: false } : s))
            return
          }
          let raw = 0
          for (const c of shapes) {
            const w = STRAIN_WEIGHTS[c.categoryName]
            if (w) raw += w * c.score
          }
          const instant = Math.min(1, raw * GAIN)
          smoothRef.current = smoothRef.current * 0.85 + instant * 0.15
          const score = smoothRef.current
          setState({ ready: true, faceVisible: true, frustration: score, mood: moodFromScore(score) })
        }, SAMPLE_INTERVAL_MS)
      } catch {
        /* face model unavailable — session continues without mood tracking */
      }
    })()

    return () => {
      cancelled = true
      if (timer) clearInterval(timer)
      landmarker?.close()
      smoothRef.current = 0
    }
  }, [enabled, videoRef])

  return state
}
