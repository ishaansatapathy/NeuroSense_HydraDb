import { describe, expect, it } from 'vitest'
import type { Bend } from './handModel'
import { capturablePoses, otherHand, referenceMatch, summariseCapture, type CaptureSample } from './handReference'

const FIST: Bend = [0.7, 0.9, 0.9, 0.85, 0.8]
const frames = (n: number, f: (i: number) => CaptureSample) => Array.from({ length: n }, (_, i) => f(i))

describe('recording the healthy hand', () => {
  it('averages a steady, correct pose into a reference', () => {
    const out = summariseCapture(frames(30, i => ({ bend: FIST.map(v => v + (i % 2 ? 0.02 : -0.02)) as Bend, match: 90 })))
    expect(out.ok).toBe(true)
    if (out.ok) out.bend.forEach((v, i) => expect(v).toBeCloseTo(FIST[i], 3))
  })

  it('rejects a recording that is too short, mostly handless, or the wrong pose', () => {
    expect(summariseCapture(frames(5, () => ({ bend: FIST, match: 90 })))).toEqual({ ok: false, reason: 'too_short' })
    expect(summariseCapture(frames(30, i => ({ bend: i < 10 ? FIST : null, match: 90 })))).toEqual({ ok: false, reason: 'no_hand' })
    expect(summariseCapture(frames(30, () => ({ bend: FIST, match: 20 })))).toEqual({ ok: false, reason: 'wrong_pose' })
  })

  it('ignores handless frames in the average', () => {
    const out = summariseCapture(frames(30, i => ({ bend: i < 3 ? null : FIST, match: i < 3 ? 0 : 80 })))
    expect(out.ok && out.bend).toEqual(FIST)
  })

  it('keeps values in range', () => {
    const out = summariseCapture(frames(30, () => ({ bend: [1.2, -0.1, 0.5, 0.5, 0.5] as Bend, match: 80 })))
    expect(out.ok && out.bend).toEqual([1, 0, 0.5, 0.5, 0.5])
  })
})

describe('using it', () => {
  it('records hand poses only, once each', () => {
    expect(capturablePoses(['fist', 'arm_raise', 'fist', 'pinch'])).toEqual(['fist', 'pinch'])
  })

  it('scores the affected hand against the healthy hand', () => {
    expect(referenceMatch(FIST, FIST)).toBe(100)
    expect(referenceMatch([0, 0, 0, 0, 0], FIST)).toBeLessThan(20)
    expect(referenceMatch(null, FIST)).toBeNull()
    expect(referenceMatch(FIST, undefined)).toBeNull()
  })

  it('knows the other hand', () => {
    expect(otherHand('left')).toBe('right')
    expect(otherHand('right')).toBe('left')
  })
})
