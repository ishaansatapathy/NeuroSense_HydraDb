/**
 * Geometry behind the hand twin.
 *
 *  - fingerCurl: how bent each finger is (0 straight .. 1 fully curled), read from MediaPipe's 21 landmarks.
 *  - targetBend: the bend each pose asks for, consistent with the matcher's TARGET_BITS.
 *  - synthHand: a whole 3D hand built from five bend values. It draws the resting pose, the target "ghost",
 *    and, once the flex-sensor glove is connected, the glove's reading, since the glove reports bend directly.
 *  - toHandSpace: puts live landmarks into the same frame as synthHand (y up, wrist-to-middle-knuckle = 1),
 *    so the live hand and the ghost can be drawn on top of each other.
 *
 * Heuristic, tuned for a webcam: good enough to say "your ring finger is the one not bending", not a goniometer.
 */
import type { Gesture } from '../config/gestures'
import { ARM_EXERCISE_IDS } from '../config/gestures'
import { TARGET_BITS, type Landmark } from './gestureFromLandmarks'

export type Vec3 = [number, number, number]
export const FINGERS = ['thumb', 'index', 'middle', 'ring', 'pinky'] as const
export type Finger = (typeof FINGERS)[number]
/** Per finger, thumb to pinky: 0 = straight, 1 = fully curled. */
export type Bend = [number, number, number, number, number]

/** Landmark chain per finger, wrist outward. */
const CHAINS: number[][] = [
  [0, 1, 2, 3, 4],
  [0, 5, 6, 7, 8],
  [0, 9, 10, 11, 12],
  [0, 13, 14, 15, 16],
  [0, 17, 18, 19, 20],
]
/** Summed joint flexion (radians) of a relaxed straight finger, and of a fully curled one. */
const REST_FLEX = [0.15, 0.3, 0.2, 0.25, 0.35]
const FULL_FLEX = [2.0, 3.7, 3.9, 3.8, 3.5]

const clamp01 = (x: number) => (x < 0 ? 0 : x > 1 ? 1 : x)
const sub = (a: Vec3, b: Vec3): Vec3 => [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
const add = (a: Vec3, b: Vec3): Vec3 => [a[0] + b[0], a[1] + b[1], a[2] + b[2]]
const scale = (a: Vec3, s: number): Vec3 => [a[0] * s, a[1] * s, a[2] * s]
const dot = (a: Vec3, b: Vec3) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
const norm = (a: Vec3) => Math.hypot(a[0], a[1], a[2])
const unit = (a: Vec3): Vec3 => {
  const n = norm(a)
  return n > 1e-9 ? scale(a, 1 / n) : [0, 1, 0]
}
/** Angle between two directions; 0 when a chain continues straight. */
const turn = (u: Vec3, v: Vec3) => {
  const n = norm(u) * norm(v)
  return n > 1e-12 ? Math.acos(Math.max(-1, Math.min(1, dot(u, v) / n))) : 0
}

/**
 * Landmarks are normalised separately by image width (x) and height (y), so x is stretched on a wide video.
 * `aspect` (width / height) undoes that; MediaPipe's z is on roughly the x scale.
 */
export function toVec(lm: Landmark[], aspect = 4 / 3): Vec3[] {
  return lm.map(p => [p.x * aspect, p.y, (p.z ?? 0) * aspect])
}

export function fingerCurl(lm: Landmark[] | null | undefined, aspect = 4 / 3): Bend | null {
  if (!lm || lm.length < 21) return null
  const v = toVec(lm, aspect)
  return CHAINS.map((chain, f) => {
    let flex = 0
    // The thumb's base (wrist→CMC→MCP) barely flexes and reads unreliably, so the thumb uses its two outer joints.
    for (let j = f === 0 ? 2 : 1; j < chain.length - 1; j++) {
      flex += turn(sub(v[chain[j]], v[chain[j - 1]]), sub(v[chain[j + 1]], v[chain[j]]))
    }
    return clamp01((flex - REST_FLEX[f]) / (FULL_FLEX[f] - REST_FLEX[f]))
  }) as Bend
}

// ---- what each pose asks for -----------------------------------------------------------------------------
/** Poses whose fingers sit part-way, which the open/closed bits cannot express. */
const BEND_OVERRIDES: Partial<Record<Gesture, Bend>> = {
  claw: [0.45, 0.6, 0.6, 0.6, 0.6],
  half_fist: [0.35, 0.5, 0.5, 0.5, 0.5],
  pinch: [0.35, 0.55, 0.9, 0.9, 0.9],
  ok_sign: [0.35, 0.55, 0.9, 0.9, 0.9],
  pinch_wide: [0.2, 0.35, 0.9, 0.9, 0.9],
  tripod_grasp: [0.35, 0.5, 0.5, 0.9, 0.9],
  lateral_pinch: [0.3, 0.45, 0.9, 0.9, 0.9],
  relaxed_spread: [0.1, 0.15, 0.15, 0.15, 0.2],
}

export function isArmExercise(g: Gesture): boolean {
  return ARM_EXERCISE_IDS.includes(g)
}

/** Target bend for a pose, or null for arm exercises (not tracked per finger). */
export function targetBend(g: Gesture): Bend | null {
  if (isArmExercise(g)) return null
  const o = BEND_OVERRIDES[g]
  if (o) return o
  const bits = TARGET_BITS[g]
  if (!bits) return null
  return [bits.thumb ? 0.05 : 0.75, bits.index ? 0.05 : 0.9, bits.middle ? 0.05 : 0.9, bits.ring ? 0.05 : 0.9, bits.pinky ? 0.05 : 0.9]
}

/** Signed gap per finger: positive = needs to bend more, negative = needs to open more. */
export function fingerGaps(live: Bend, target: Bend): Bend {
  return live.map((b, i) => target[i] - b) as Bend
}

/** The finger furthest from its target, if any is off by at least `min`. */
export function weakestFinger(gaps: Bend, min = 0.3): { finger: Finger; gap: number } | null {
  let best = -1
  for (let i = 0; i < 5; i++) if (best < 0 || Math.abs(gaps[i]) > Math.abs(gaps[best])) best = i
  return Math.abs(gaps[best]) >= min ? { finger: FINGERS[best], gap: gaps[best] } : null
}

/**
 * Continuous match for assisted levels: partial movement earns partial credit, and each level widens the
 * tolerance. Only ever used as max(standard match, this), so assistance can never make a pose harder.
 */
export function bendMatch(live: Bend, target: Bend, level: number): number {
  const tol = 0.12 + 0.08 * level
  let s = 0
  for (let i = 0; i < 5; i++) s += clamp01(1 - Math.max(0, Math.abs(target[i] - live[i]) - tol) / 0.45)
  return Math.round((s / 5) * 100)
}

/**
 * An easier pose in the same family, used when a pose keeps failing. Undefined means there is no sensible
 * easier form (isolating single fingers, for example), and the coach eases the pass bar and pace instead.
 */
const EASIER: Partial<Record<Gesture, Gesture>> = {
  fist: 'half_fist',
  claw: 'half_fist',
  pinch: 'pinch_wide',
  ok_sign: 'pinch_wide',
  tripod_grasp: 'pinch_wide',
  lateral_pinch: 'pinch_wide',
  shaka: 'thumbs_up',
  number_four: 'number_five',
  spread_wide: 'relaxed_spread',
  stop_hand: 'relaxed_spread',
  flat_hand: 'relaxed_spread',
  open_hand: 'relaxed_spread',
}
export function easierVariant(g: Gesture): Gesture | undefined {
  return EASIER[g]
}

// ---- a 3D hand from five numbers ---------------------------------------------------------------------------
// Hand space: y up, palm facing the viewer, +z toward the viewer, wrist-to-middle-knuckle ≈ 1.
const BASE: Record<number, Vec3> = {
  0: [0, -0.6, 0],
  1: [-0.22, -0.42, 0.02],
  5: [-0.3, 0.36, 0],
  9: [-0.07, 0.42, 0],
  13: [0.15, 0.38, 0],
  17: [0.34, 0.28, 0],
}
const SEGMENTS = [
  [0.3, 0.26, 0.22],
  [0.4, 0.24, 0.2],
  [0.44, 0.28, 0.21],
  [0.41, 0.26, 0.2],
  [0.32, 0.19, 0.18],
]
/** Lean of each straight finger from vertical (radians); the thumb points out to the side. */
const TILT = [-0.95, -0.14, 0, 0.1, 0.24]
/** Joint flexion at full bend: knuckle, middle joint, end joint. */
const FLEX = [1.5, 1.75, 1.2]
const THUMB_ACROSS: Vec3 = unit([0.75, 0.2, 0.62])

export function synthHand(bend: Bend): Vec3[] {
  const pts: Vec3[] = new Array(21)
  pts[0] = BASE[0]
  // thumb: swings across the palm and toward the viewer as it bends
  {
    const b = clamp01(bend[0])
    const d0: Vec3 = [Math.sin(TILT[0]), Math.cos(TILT[0]), 0]
    let p = BASE[1]
    pts[1] = p
    for (let k = 0; k < 3; k++) {
      const w = Math.min(1, (b * (k + 1)) / 2.2)
      const dir = unit(add(scale(d0, 1 - w), scale(THUMB_ACROSS, w)))
      p = add(p, scale(dir, SEGMENTS[0][k]))
      pts[2 + k] = p
    }
  }
  // fingers: each joint rotates the segment toward the viewer, flexion adding up along the finger
  for (let f = 1; f < 5; f++) {
    const b = clamp01(bend[f])
    const mcp = 1 + 4 * (f - 1) + 4 // 5, 9, 13, 17
    const d0: Vec3 = [Math.sin(TILT[f]), Math.cos(TILT[f]), 0]
    let p = BASE[mcp]
    pts[mcp] = p
    let theta = 0
    for (let k = 0; k < 3; k++) {
      theta += FLEX[k] * b
      const dir = add(scale(d0, Math.cos(theta)), [0, 0, Math.sin(theta)])
      p = add(p, scale(dir, SEGMENTS[f][k]))
      pts[mcp + 1 + k] = p
    }
  }
  return pts
}

export const REST_BEND: Bend = [0.1, 0.15, 0.15, 0.15, 0.2]

/**
 * Live landmarks → hand space. Mirrored to match the mirrored camera view. Returns the roll of the hand
 * (so the ghost can stand at the same angle) and which side the thumb is on (so the ghost matches either
 * hand, palm or back toward the camera).
 */
export function toHandSpace(
  lm: Landmark[],
  aspect = 4 / 3,
  mirror = true,
): { points: Vec3[]; roll: number; thumbRight: boolean } {
  const v = toVec(lm, aspect).map(([x, y, z]) => [mirror ? -x : x, -y, -z] as Vec3)
  const wrist = v[0]
  const knuckle = v[9]
  const size = norm(sub(knuckle, wrist)) || 1
  const centre = scale([0, 5, 9, 13, 17].map(i => v[i]).reduce(add, [0, 0, 0] as Vec3), 1 / 5)
  const points = v.map(p => scale(sub(p, centre), 1 / size))
  const up = sub(points[9], points[0])
  const roll = Math.atan2(-up[0], up[1])
  // undo the roll to read which side the thumb sits on
  const c = Math.cos(-roll)
  const s = Math.sin(-roll)
  const thumbX = points[4][0] * c - points[4][1] * s
  const midX = points[9][0] * c - points[9][1] * s
  return { points, roll, thumbRight: thumbX > midX }
}

/**
 * Centre a synthetic hand the same way, mirror it if needed, then turn it so its wrist-to-knuckle line has the
 * live hand's roll. The synthetic hand is not perfectly upright itself, so it turns by the difference.
 */
export function placeLike(points: Vec3[], roll = 0, thumbRight = false): Vec3[] {
  const centre = scale([0, 5, 9, 13, 17].map(i => points[i]).reduce(add, [0, 0, 0] as Vec3), 1 / 5)
  const centred = points.map(p => {
    const q = sub(p, centre)
    return (thumbRight ? [-q[0], q[1], q[2]] : q) as Vec3
  })
  const up = sub(centred[9], centred[0])
  const turnBy = roll - Math.atan2(-up[0], up[1])
  const c = Math.cos(turnBy)
  const s = Math.sin(turnBy)
  return centred.map(([x, y, z]) => [x * c - y * s, x * s + y * c, z] as Vec3)
}
