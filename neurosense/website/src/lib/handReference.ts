/**
 * The healthy-hand reference: the project's founding idea, "your healthy hand is the best reference for your
 * affected hand". The patient makes each hand pose of the plan once with the healthy hand; the finger bend it reaches
 * becomes that patient's own target, next to the generic one.
 *
 * Bend values are mirror-free (thumb to pinky, 0 straight .. 1 curled), so a left-hand recording is directly a target
 * for the right hand and vice versa.
 */
import type { Gesture } from '../config/gestures'
import { bendMatch, isArmExercise, type Bend } from './handModel'

export type HandReference = {
  healthy_hand: 'left' | 'right'
  poses: Partial<Record<Gesture, Bend>>
  at?: string
}

/** One camera frame during a capture: the healthy hand's bend (null when no hand) and the generic pose match. */
export type CaptureSample = { bend: Bend | null; match: number }

export const CAPTURE_RULES = {
  /** Share of frames in which the hand must be visible. */
  minHandShare: 0.7,
  /** Average generic match while recording: the healthy hand should clearly be making this pose. */
  minMatch: 50,
  /** Frames needed (about 1.5 s at the camera's rate). */
  minSamples: 20,
}

export type CaptureResult = { ok: true; bend: Bend } | { ok: false; reason: 'too_short' | 'no_hand' | 'wrong_pose' }

/** Turn a recording window into a reference bend, or say why it cannot be used. */
export function summariseCapture(samples: CaptureSample[], rules = CAPTURE_RULES): CaptureResult {
  if (samples.length < rules.minSamples) return { ok: false, reason: 'too_short' }
  const seen = samples.filter((s): s is { bend: Bend; match: number } => s.bend !== null)
  if (seen.length / samples.length < rules.minHandShare) return { ok: false, reason: 'no_hand' }
  const match = seen.reduce((a, s) => a + s.match, 0) / seen.length
  if (match < rules.minMatch) return { ok: false, reason: 'wrong_pose' }
  const bend = [0, 1, 2, 3, 4].map(i => {
    const v = seen.reduce((a, s) => a + s.bend[i], 0) / seen.length
    return Math.round(Math.min(1, Math.max(0, v)) * 1000) / 1000
  }) as Bend
  return { ok: true, bend }
}

/** The hand poses of a plan that can be recorded (arm exercises are scored from the arm, not a hand shape). */
export function capturablePoses(plan: Gesture[]): Gesture[] {
  return [...new Set(plan)].filter(g => !isArmExercise(g))
}

/** How close the affected hand is to the healthy hand's own shape for this pose (0-100), or null without one. */
export function referenceMatch(live: Bend | null, ref: Bend | undefined): number | null {
  return live && ref ? bendMatch(live, ref, 0) : null
}

/** The other hand: the healthy one, when the affected one is known. */
export function otherHand(h: 'left' | 'right'): 'left' | 'right' {
  return h === 'left' ? 'right' : 'left'
}
