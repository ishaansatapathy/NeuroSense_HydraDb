/**
 * Arm exercises scored from the camera.
 *
 *  - arm_raise, shoulder_abduct, elbow_flex: from MediaPipe Pose's shoulder, elbow, wrist and hip landmarks
 *    (11-16, 23-24), read for the patient's own exercising side.
 *  - wrist_circle: from the hand landmarks over time. A circling wrist swings the hand's direction around its average,
 *    so the score is how much of a full circle that swing has covered in the last few seconds.
 *
 * Angles are measured in the image plane (y down, x stretched back by the video's aspect). A front-facing webcam sees
 * side lifts and overhead raises well; a forward raise shows up once the arm is well above shoulder height. Scores
 * ramp up with partial movement, so the coach's lower pass bars give real credit for a partial range.
 * Heuristic, tuned for a webcam: it tells "the arm went up to about shoulder height", not a goniometer reading.
 */
import type { Gesture } from '../config/gestures'
import type { Landmark } from './gestureFromLandmarks'

export type Side = 'left' | 'right'
export type PoseLandmark = Landmark & { visibility?: number }

/** MediaPipe Pose indices, named by the person's own side. */
const JOINTS: Record<Side, { shoulder: number; elbow: number; wrist: number; hip: number }> = {
  left: { shoulder: 11, elbow: 13, wrist: 15, hip: 23 },
  right: { shoulder: 12, elbow: 14, wrist: 16, hip: 24 },
}

export type ArmReading = {
  /** Upper arm against the trunk's downward line, degrees: 0 at the side, 90 at shoulder height, 180 overhead. */
  elevation: number
  /** Inner elbow angle, degrees: 180 straight, smaller as it bends. */
  elbow: number
  /** Wrist-to-shoulder distance in upper-arm lengths: about 2 with a straight arm, under 1 with the hand at the shoulder. */
  reach: number
}

type P = [number, number]
const clamp01 = (x: number) => (x < 0 ? 0 : x > 1 ? 1 : x)
const ramp = (x: number, lo: number, hi: number) => clamp01((x - lo) / (hi - lo))
const deg = (r: number) => (r * 180) / Math.PI

function angleBetween(u: P, v: P): number {
  const n = Math.hypot(u[0], u[1]) * Math.hypot(v[0], v[1])
  if (n < 1e-9) return 0
  return deg(Math.acos(Math.max(-1, Math.min(1, (u[0] * v[0] + u[1] * v[1]) / n))))
}

/** The exercising arm's angles, or null when its shoulder, elbow, wrist or hip is not clearly in view. */
export function readArm(lm: PoseLandmark[] | null | undefined, side: Side, aspect = 4 / 3, minVisibility = 0.5): ArmReading | null {
  if (!lm || lm.length < 25) return null
  const j = JOINTS[side]
  const pts = [j.shoulder, j.elbow, j.wrist, j.hip].map(i => lm[i])
  if (pts.some(p => !p || (p.visibility ?? 1) < minVisibility)) return null
  const [s, e, w, h] = pts.map(p => [p.x * aspect, p.y] as P)
  const upper: P = [e[0] - s[0], e[1] - s[1]]
  const upperLen = Math.hypot(upper[0], upper[1])
  if (upperLen < 1e-4) return null
  return {
    elevation: angleBetween([h[0] - s[0], h[1] - s[1]], upper),
    elbow: angleBetween([s[0] - e[0], s[1] - e[1]], [w[0] - e[0], w[1] - e[1]]),
    reach: Math.hypot(w[0] - s[0], w[1] - s[1]) / upperLen,
  }
}

/** 0-100 for the pose-based arm exercises; partial range earns partial credit. */
export function armMatch(g: Gesture, r: ArmReading): number {
  const straight = ramp(r.elbow, 110, 155)
  switch (g) {
    case 'arm_raise':
      return Math.round(100 * (0.75 * ramp(r.elevation, 40, 155) + 0.25 * straight))
    case 'shoulder_abduct':
      // shoulder height is the goal: within 15° of 95° is full credit, credit falls to zero 65° away
      return Math.round(100 * (0.75 * (1 - ramp(Math.abs(r.elevation - 95), 15, 65)) + 0.25 * straight))
    case 'elbow_flex':
      return Math.round(100 * ramp(1.7 - r.reach, 0, 1.0))
    default:
      return 0
  }
}

/** A short live hint for the pose-based arm exercises. */
export function armHint(g: Gesture, r: ArmReading | null): string {
  if (!r) return 'Step back so your shoulder, elbow and wrist are in view'
  const m = armMatch(g, r)
  if (m >= 72) return 'Good — hold it there'
  switch (g) {
    case 'arm_raise':
      return r.elevation < 140 ? `Arm at ${Math.round(r.elevation)}° — keep lifting overhead` : 'Straighten your elbow'
    case 'shoulder_abduct':
      return r.elevation < 80 ? `Arm at ${Math.round(r.elevation)}° — lift out to shoulder height` : 'A little lower — shoulder height'
    case 'elbow_flex':
      return 'Bend your elbow — bring your hand toward your shoulder'
    default:
      return ''
  }
}

/**
 * Wrist circles: the hand vector (wrist → middle knuckle, in palm widths) is compared with its own running average;
 * each time it swings clearly away, the direction of that swing marks one of eight sectors. Covering all eight within
 * the window is a full circle (100). Sectors expire, so stopping lets the score fall. The vector is not normalised to
 * a direction: tilting the hand toward or away from the camera shortens or lengthens it, and that is half the circle.
 */
export class WristCircleTracker {
  private mean: P | null = null
  private lastT: number | null = null
  private seen = new Map<number, number>()
  private readonly windowMs: number
  private readonly sectors: number
  private readonly minSwing: number
  private readonly tauMs: number

  constructor(windowMs = 5000, sectors = 8, minSwing = 0.15, tauMs = 1500) {
    this.windowMs = windowMs
    this.sectors = sectors
    this.minSwing = minSwing
    this.tauMs = tauMs
  }

  reset(): void {
    this.mean = null
    this.lastT = null
    this.seen.clear()
  }

  /** Feed one frame of hand landmarks (or null when no hand); returns the current 0-100 score. */
  update(t: number, hand: Landmark[] | null | undefined, aspect = 4 / 3): number {
    for (const [k, at] of this.seen) if (t - at > this.windowMs) this.seen.delete(k)
    if (hand && hand.length >= 21) {
      // palm width (index to little-finger knuckle) barely changes as the wrist bends: a stable unit
      const palm = Math.hypot((hand[5].x - hand[17].x) * aspect, hand[5].y - hand[17].y)
      if (palm > 1e-6) {
        const dir: P = [((hand[9].x - hand[0].x) * aspect) / palm, (hand[9].y - hand[0].y) / palm]
        const dt = this.lastT === null ? 0 : Math.max(0, t - this.lastT)
        this.lastT = t
        if (!this.mean) this.mean = dir
        const a = this.mean ? 1 - Math.exp(-dt / this.tauMs) : 1
        this.mean = [this.mean[0] + (dir[0] - this.mean[0]) * a, this.mean[1] + (dir[1] - this.mean[1]) * a]
        const dev: P = [dir[0] - this.mean[0], dir[1] - this.mean[1]]
        if (Math.hypot(dev[0], dev[1]) >= this.minSwing) {
          const k = Math.floor(((Math.atan2(dev[1], dev[0]) + Math.PI) / (2 * Math.PI)) * this.sectors) % this.sectors
          this.seen.set(k, t)
        }
      }
    }
    return Math.round((this.seen.size / this.sectors) * 100)
  }
}
