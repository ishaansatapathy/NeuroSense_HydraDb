import { describe, expect, it } from 'vitest'
import type { Landmark } from './gestureFromLandmarks'
import {
  bendMatch, easierVariant, fingerCurl, fingerGaps, placeLike, REST_BEND, synthHand, targetBend, toHandSpace,
  weakestFinger, type Bend, type Vec3,
} from './handModel'

/** Hand-space points → camera-style landmarks (image y down, z toward the camera negative), aspect 1. */
const toLandmarks = (pts: Vec3[]): Landmark[] => pts.map(([x, y, z]) => ({ x: 0.5 + x * 0.2, y: 0.5 - y * 0.2, z: -z * 0.2 }))
const dist = (a: Vec3, b: Vec3) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2])

describe('synthHand', () => {
  it('builds 21 points with a wrist-to-middle-knuckle length of about 1', () => {
    const h = synthHand(REST_BEND)
    expect(h).toHaveLength(21)
    expect(h.every(p => p.every(Number.isFinite))).toBe(true)
    expect(dist(h[0], h[9])).toBeCloseTo(1, 1)
  })

  it('curling a finger brings its tip toward the palm and toward the viewer', () => {
    const open = synthHand([0, 0, 0, 0, 0])
    const fist = synthHand([1, 1, 1, 1, 1])
    for (const tip of [8, 12, 16, 20]) {
      expect(dist(fist[tip], fist[0])).toBeLessThan(dist(open[tip], open[0]))
      expect(fist[tip][2]).toBeGreaterThan(open[tip][2])
    }
  })
})

describe('fingerCurl', () => {
  it('reads a straight hand as open and a curled hand as closed', () => {
    const open = fingerCurl(toLandmarks(synthHand([0, 0, 0, 0, 0])), 1)!
    const fist = fingerCurl(toLandmarks(synthHand([1, 1, 1, 1, 1])), 1)!
    for (let f = 1; f < 5; f++) {
      expect(open[f]).toBeLessThan(0.15)
      expect(fist[f]).toBeGreaterThan(0.85)
    }
    expect(fist[0]).toBeGreaterThan(open[0])
  })

  it('tracks a part-way bend in the right order', () => {
    const quarter = fingerCurl(toLandmarks(synthHand([0, 0.25, 0.25, 0.25, 0.25])), 1)!
    const half = fingerCurl(toLandmarks(synthHand([0, 0.5, 0.5, 0.5, 0.5])), 1)!
    for (let f = 1; f < 5; f++) expect(half[f]).toBeGreaterThan(quarter[f])
  })

  it('needs a whole hand', () => {
    expect(fingerCurl(null)).toBeNull()
    expect(fingerCurl([{ x: 0, y: 0 }])).toBeNull()
  })
})

describe('targets and gaps', () => {
  it('derives targets from the matcher and skips arm exercises', () => {
    expect(targetBend('open_hand')![1]).toBeLessThan(0.1)
    expect(targetBend('fist')![1]).toBeGreaterThan(0.8)
    expect(targetBend('point')![1]).toBeLessThan(0.1)
    expect(targetBend('point')![2]).toBeGreaterThan(0.8)
    expect(targetBend('arm_raise')).toBeNull()
  })

  it('names the finger furthest off, with the direction to move', () => {
    const live: Bend = [0.7, 0.9, 0.9, 0.1, 0.9]
    const gaps = fingerGaps(live, targetBend('fist')!)
    expect(weakestFinger(gaps)).toEqual({ finger: 'ring', gap: expect.closeTo(0.8, 5) })
    expect(weakestFinger(fingerGaps([0.75, 0.9, 0.9, 0.9, 0.9], targetBend('fist')!))).toBeNull()
  })

  it('gives partial credit for partial bend, more at higher assist levels', () => {
    const target = targetBend('fist')!
    const halfway: Bend = [0.4, 0.45, 0.45, 0.45, 0.45]
    const l1 = bendMatch(halfway, target, 1)
    const l2 = bendMatch(halfway, target, 2)
    expect(l1).toBeGreaterThan(20)
    expect(l2).toBeGreaterThan(l1)
    expect(bendMatch(target, target, 1)).toBe(100)
    expect(bendMatch([0, 0, 0, 0, 0], target, 1)).toBeLessThan(10)
  })

  it('offers easier poses only where one makes sense', () => {
    expect(easierVariant('fist')).toBe('half_fist')
    expect(easierVariant('pinch')).toBe('pinch_wide')
    expect(easierVariant('point')).toBeUndefined()
  })
})

describe('hand space', () => {
  it('puts live landmarks and the synthetic hand in the same frame', () => {
    const lm = toLandmarks(synthHand(REST_BEND))
    const { points, roll, thumbRight } = toHandSpace(lm, 1, false)
    const ghost = placeLike(synthHand(REST_BEND), roll, thumbRight)
    expect(thumbRight).toBe(false)
    for (let i = 0; i < 21; i++) expect(dist(points[i], ghost[i])).toBeLessThan(0.05)
  })

  it('follows a tilted hand and a mirrored one', () => {
    const tilted = placeLike(synthHand(REST_BEND), 0.6, true)
    const lm = toLandmarks(tilted)
    const { roll, thumbRight } = toHandSpace(lm, 1, false)
    expect(roll).toBeCloseTo(0.6, 1)
    expect(thumbRight).toBe(true)
  })
})
