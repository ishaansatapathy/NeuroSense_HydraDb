import { describe, expect, it } from 'vitest'
import { armHint, armMatch, readArm, WristCircleTracker, type PoseLandmark } from './armPose'
import type { Landmark } from './gestureFromLandmarks'

/**
 * A pose with the right arm at `elevation` degrees (0 = down at the side, 90 = out to the side, 180 = overhead) and
 * the elbow bent by `bend` degrees. Image coordinates: y down; aspect 1 so the geometry reads directly.
 */
function pose(elevation: number, bend = 0, visibility = 1): PoseLandmark[] {
  const lm: PoseLandmark[] = Array.from({ length: 33 }, () => ({ x: 0.5, y: 0.5, z: 0, visibility }))
  const rad = (d: number) => (d * Math.PI) / 180
  const L = 0.15
  const shoulder = { x: 0.4, y: 0.4 }
  const upper = { x: -Math.sin(rad(elevation)), y: Math.cos(rad(elevation)) }
  const elbow = { x: shoulder.x + L * upper.x, y: shoulder.y + L * upper.y }
  // forearm turns back toward the shoulder by `bend`
  const a = Math.atan2(upper.y, upper.x) + rad(bend)
  const wrist = { x: elbow.x + L * Math.cos(a), y: elbow.y + L * Math.sin(a) }
  lm[12] = { ...shoulder, visibility }
  lm[14] = { ...elbow, visibility }
  lm[16] = { ...wrist, visibility }
  lm[24] = { x: 0.4, y: 0.8, visibility }
  return lm
}

describe('reading the arm', () => {
  it('measures elevation, elbow angle and reach', () => {
    const side = readArm(pose(90), 'right', 1)!
    expect(side.elevation).toBeCloseTo(90, 0)
    expect(side.elbow).toBeCloseTo(180, 0)
    expect(side.reach).toBeCloseTo(2, 1)
    expect(readArm(pose(0, 150), 'right', 1)!.reach).toBeLessThan(0.6)
  })

  it('needs the joints in view', () => {
    expect(readArm(pose(90, 0, 0.2), 'right', 1)).toBeNull()
    expect(readArm(null, 'right')).toBeNull()
    expect(readArm(pose(90).slice(0, 20), 'right')).toBeNull()
  })
})

describe('scoring', () => {
  const score = (g: Parameters<typeof armMatch>[0], elevation: number, bend = 0) =>
    armMatch(g, readArm(pose(elevation, bend), 'right', 1)!)

  it('arm raise: overhead and straight passes, shoulder height does not', () => {
    expect(score('arm_raise', 170)).toBeGreaterThanOrEqual(95)
    expect(score('arm_raise', 90)).toBeLessThan(72)
    expect(score('arm_raise', 0)).toBeLessThan(30)
    expect(score('arm_raise', 170, 90)).toBeLessThan(score('arm_raise', 170)) // bent elbow costs
  })

  it('shoulder lift: shoulder height passes, too low or too high does not', () => {
    expect(score('shoulder_abduct', 95)).toBeGreaterThanOrEqual(95)
    expect(score('shoulder_abduct', 30)).toBeLessThan(72)
    expect(score('shoulder_abduct', 170)).toBeLessThan(72)
  })

  it('elbow flex: hand at the shoulder passes, a straight arm scores nothing', () => {
    expect(score('elbow_flex', 0, 150)).toBeGreaterThanOrEqual(90)
    expect(score('elbow_flex', 0, 0)).toBe(0)
    expect(score('elbow_flex', 0, 80)).toBeGreaterThan(0)
  })

  it('partial range earns partial credit', () => {
    const steps = [0, 45, 90, 135, 170].map(e => score('arm_raise', e))
    for (let i = 1; i < steps.length; i++) expect(steps[i]).toBeGreaterThanOrEqual(steps[i - 1])
  })

  it('hints say what to do next', () => {
    expect(armHint('arm_raise', null)).toMatch(/in view/)
    expect(armHint('arm_raise', readArm(pose(60), 'right', 1))).toMatch(/keep lifting/)
    expect(armHint('shoulder_abduct', readArm(pose(95), 'right', 1))).toMatch(/hold/)
  })
})

describe('wrist circles', () => {
  /** A hand whose direction swings around straight up, one full turn every `periodMs`. */
  const hand = (t: number, periodMs = 2000, swing = 0.35): Landmark[] => {
    const lm: Landmark[] = Array.from({ length: 21 }, () => ({ x: 0.5, y: 0.5 }))
    const ph = (2 * Math.PI * t) / periodMs
    lm[0] = { x: 0.5, y: 0.6 }
    lm[5] = { x: 0.47, y: 0.55 }
    lm[17] = { x: 0.53, y: 0.55 }
    lm[9] = { x: 0.5 + 0.1 * swing * Math.cos(ph), y: 0.5 + 0.1 * swing * Math.sin(ph) }
    return lm
  }
  const feed = (tr: WristCircleTracker, from: number, to: number, f: (t: number) => Landmark[] | null) => {
    let s = 0
    for (let t = from; t < to; t += 33) s = tr.update(t, f(t), 1)
    return s
  }

  it('scores a full circle after a couple of turns', () => {
    expect(feed(new WristCircleTracker(), 0, 4000, t => hand(t))).toBe(100)
  })

  it('scores nothing for a still hand or no hand', () => {
    expect(feed(new WristCircleTracker(), 0, 4000, () => hand(0, 2000, 0))).toBe(0)
    expect(feed(new WristCircleTracker(), 0, 4000, () => null)).toBe(0)
  })

  it('gives part credit for part of a circle, and lets the score fall after stopping', () => {
    const tr = new WristCircleTracker()
    const half = feed(tr, 0, 1000, t => hand(t, 4000)) // a quarter turn
    expect(half).toBeGreaterThan(0)
    expect(half).toBeLessThan(100)
    feed(tr, 1000, 4000, t => hand(t))
    expect(feed(tr, 4000, 11000, () => hand(4000, 2000, 0))).toBe(0)
  })
})
