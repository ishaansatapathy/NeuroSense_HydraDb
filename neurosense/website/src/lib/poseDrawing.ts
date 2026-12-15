/**
 * 2D geometry for the flat pose drawings (exercise cards and the session's target panel).
 *
 * Hands are drawn from a per-finger bend (0 straight .. 1 curled), the same numbers the 3D twin's ghost uses
 * (handModel.targetBend), so every drawing of a pose agrees with what the session scores.
 * Coordinates are in a 48 x 48 box: knuckles near y = 21, fingertips up to y = 4, wrist at y = 45.
 */
import type { Gesture } from '../config/gestures'
import type { Bend } from './handModel'

export type Pt = [number, number]

/** Knuckle position, length and splay (degrees from vertical, negative = towards the thumb) per finger. */
const FINGER_BASE: { at: Pt; len: number; splay: number }[] = [
  { at: [16.2, 22.4], len: 14, splay: -9 },
  { at: [21.6, 20.2], len: 16, splay: -2 },
  { at: [27, 20.8], len: 14.5, splay: 5 },
  { at: [32, 23.2], len: 11, splay: 13 },
]
const THUMB = { at: [14.2, 32] as Pt, len: 12, dir: -42 }
/** Palm outline: wrist, up the thumb side, across the knuckles, down the little-finger side. */
export const PALM_PATH =
  'M17.5 45 L14.5 37 C13.2 33 13.2 29 14 25 C15 21.5 19 20 21.6 20 C25 20 30 21 33.5 24.5 C35 29.5 34.5 35 32 39.5 L30.5 45'
/** Share of a finger's length per segment, base to tip. */
const SEGMENTS = [0.45, 0.3, 0.25]
/** How the total flexion splits over the three joints. A claw keeps the knuckle straight and hooks the tip. */
const FLEX_SPLIT_DEFAULT = [0.35, 0.4, 0.25]
const FLEX_SPLIT_CLAW = [0.08, 0.5, 0.42]
/** A fully curled finger turns about 250 degrees in total. */
const FULL_FLEX = (250 * Math.PI) / 180
/** Oblique projection: a finger curling towards the viewer folds down over the palm, slightly to the right. */
const FINGER_DEPTH: Pt = [0.25, 0.85]
/** The thumb folds across the palm instead. */
const THUMB_DEPTH: Pt = [0.6, 0.15]

const rad = (deg: number) => (deg * Math.PI) / 180

/** Joint positions of one finger, knuckle to tip. */
function fingerChain(at: Pt, len: number, splayDeg: number, bend: number, split: number[], depth: Pt): Pt[] {
  const up: Pt = [Math.sin(rad(splayDeg)), -Math.cos(rad(splayDeg))]
  const pts: Pt[] = [at]
  let theta = 0
  let [x, y] = at
  for (let s = 0; s < 3; s++) {
    theta += bend * FULL_FLEX * split[s]
    const l = len * SEGMENTS[s]
    x += up[0] * l * Math.cos(theta) + depth[0] * l * Math.sin(theta)
    y += up[1] * l * Math.cos(theta) + depth[1] * l * Math.sin(theta)
    pts.push([x, y])
  }
  return pts
}

/** The five finger chains, thumb first, for a pose drawn at the given bend. */
export function handChains(gesture: Gesture, bend: Bend): Pt[][] {
  const split = gesture === 'claw' ? FLEX_SPLIT_CLAW : FLEX_SPLIT_DEFAULT
  const wide = gesture === 'spread_wide' ? 1.8 : 1
  const thumb = fingerChain(THUMB.at, THUMB.len, THUMB.dir * (gesture === 'spread_wide' ? 1.3 : 1), bend[0],
    FLEX_SPLIT_DEFAULT, THUMB_DEPTH)
  return [thumb, ...FINGER_BASE.map((f, i) => fingerChain(f.at, f.len, f.splay * wide, bend[i + 1], split, FINGER_DEPTH))]
}

export const KNUCKLES: Pt[] = [THUMB.at, ...FINGER_BASE.map(f => f.at)]

/**
 * Where the demonstration starts: each finger begins on the other side of its target, so every finger visibly
 * moves (a straight target starts a little curled, a curled target starts open).
 */
export function restBend(target: Bend): Bend {
  return target.map(b => (b < 0.3 ? 0.42 : 0.06)) as Bend
}

export const fmtPts = (pts: Pt[]) => pts.map(([x, y]) => `${x.toFixed(2)},${y.toFixed(2)}`).join(' ')
