import { describe, expect, it } from 'vitest'
import { GESTURE_IDS, type Gesture } from '../config/gestures'
import { easierVariant, isArmExercise } from './handModel'
import { SESSIONS_TO_STEP_UP, STEP_UP, stepUpPlan, updateStreaks } from './poseLadder'

describe('the ladders', () => {
  it('use real hand poses and never loop', () => {
    for (const [from, to] of Object.entries(STEP_UP) as [Gesture, Gesture][]) {
      expect(GESTURE_IDS).toContain(from)
      expect(GESTURE_IDS).toContain(to)
      expect(isArmExercise(from) || isArmExercise(to)).toBe(false)
      const seen = new Set<Gesture>([from])
      let cur: Gesture | undefined = to
      while (cur) {
        expect(seen.has(cur)).toBe(false)
        seen.add(cur)
        cur = STEP_UP[cur]
      }
    }
  })

  it('agree with the coach: a step up is never what the coach eases down to', () => {
    for (const [from, to] of Object.entries(STEP_UP) as [Gesture, Gesture][]) {
      expect(easierVariant(from)).not.toBe(to)
    }
    expect(STEP_UP.half_fist).toBe('claw')
    expect(easierVariant('claw')).toBe('half_fist') // the same ladder, walked down
  })
})

describe('stepping the plan up', () => {
  const two = SESSIONS_TO_STEP_UP

  it('swaps a mastered pose for the next rung, and says so', () => {
    const out = stepUpPlan(['half_fist', 'point'], { half_fist: two })
    expect(out.plan).toEqual(['claw', 'point'])
    expect(out.steps).toEqual([{ from: 'half_fist', to: 'claw' }])
  })

  it('climbs several rungs when each is mastered, and stops at the top', () => {
    expect(stepUpPlan(['half_fist'], { half_fist: two, claw: two }).plan).toEqual(['fist'])
    expect(stepUpPlan(['fist'], { fist: 9 }).plan).toEqual(['fist'])
  })

  it('needs enough clean sessions', () => {
    expect(stepUpPlan(['half_fist'], { half_fist: two - 1 }).plan).toEqual(['half_fist'])
  })

  it('never duplicates a pose already in the plan', () => {
    const out = stepUpPlan(['half_fist', 'claw'], { half_fist: two })
    expect(out.plan).toEqual(['half_fist', 'claw'])
    expect(out.steps).toEqual([])
  })

  it('is idempotent', () => {
    const once = stepUpPlan(['pinch_wide', 'thumb_out'], { pinch_wide: two, thumb_out: two }).plan
    expect(stepUpPlan(once, { pinch_wide: two, thumb_out: two }).plan).toEqual(once)
  })
})

describe('streaks', () => {
  it('count clean sessions, reset on easing, and keep poses not practised', () => {
    let s = updateStreaks({}, { attemptedPoses: ['fist', 'pinch'], cleanPoses: ['fist'] })
    expect(s).toEqual({ fist: 1 })
    s = updateStreaks({ ...s, point: 3 }, { attemptedPoses: ['fist'], cleanPoses: ['fist'] })
    expect(s).toEqual({ fist: 2, point: 3 })
    s = updateStreaks(s, { attemptedPoses: ['fist'], cleanPoses: [] })
    expect(s).toEqual({ point: 3 })
  })
})
