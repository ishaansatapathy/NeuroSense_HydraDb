import { describe, expect, it } from 'vitest'
import type { Bend, Vec3 } from './handModel'
import { TwinCoach, type CoachAction } from './twinCoach'

const hand = (shift = 0): Vec3[] => Array.from({ length: 21 }, (_, i) => [i * 0.01 + shift, 0, 0] as Vec3)
const says = (actions: CoachAction[]) => actions.flatMap(a => (a.type === 'say' ? [a.say.key] : []))

/** Run samples every 100 ms from t0 for `ms`, returning every action. */
function run(coach: TwinCoach, t0: number, ms: number, sample: (t: number) => {
  handPresent?: boolean; match?: number; hand?: Vec3[] | null; gaps?: Bend | null
}): CoachAction[] {
  const out: CoachAction[] = []
  for (let t = t0; t < t0 + ms; t += 100) {
    const s = sample(t)
    out.push(...coach.tick({ t, handPresent: s.handPresent ?? true, match: s.match ?? 20, hand: s.hand ?? hand(), gaps: s.gaps ?? null }))
  }
  return out
}

/** One failed window of `pose`, with the hand present and wiggling (so no "move" nudge). */
function failWindow(coach: TwinCoach, pose: Parameters<TwinCoach['startWindow']>[0], t: number, weak?: Bend) {
  const start = coach.startWindow(pose, t)
  const live = run(coach, t, 5000, tt => ({ hand: hand(Math.sin(tt) * 0.2), match: 30, gaps: weak ?? null }))
  return { start, live, end: coach.endWindow({ t: t + 5000, scored: false }) }
}

describe('inside one window', () => {
  it('asks for the hand after 2 s without one, and does not count that as a failed attempt', () => {
    const c = new TwinCoach()
    c.startWindow('fist', 0)
    const out = run(c, 0, 5000, () => ({ handPresent: false }))
    expect(says(out)).toEqual(['showHand'])
    expect(c.endWindow({ t: 5000, scored: false })).toEqual([])
    c.startWindow('fist', 6000)
    c.endWindow({ t: 11000, scored: false })
    expect(c.level('fist')).toBe(0) // only one real failure so far
  })

  it('nudges a frozen hand to start moving', () => {
    const c = new TwinCoach()
    c.startWindow('fist', 0)
    const out = run(c, 0, 6000, () => ({ hand: hand(0), match: 20 }))
    expect(says(out)).toContain('moveSlowly')
  })

  it('does not point an easing message at the wrong pose', () => {
    const c = new TwinCoach()
    failWindow(c, 'fist', 0)
    failWindow(c, 'fist', 20000)
    expect(says(c.startWindow('pinch', 40000))).toEqual([])  // a different pose comes next: no fist message here
    c.endWindow({ t: 45000, scored: true })
    expect(says(c.startWindow('fist', 60000))).toEqual(['easierPose'])
    expect(says(c.startWindow('fist', 80000))).toEqual([])   // announced once, not every time
  })

  it('names the finger that is off when the hand is moving', () => {
    const c = new TwinCoach()
    c.startWindow('fist', 0)
    const gaps: Bend = [0, 0, 0, 0.7, 0]
    const out = run(c, 0, 3000, t => ({ hand: hand(Math.sin(t) * 0.2), match: 30, gaps }))
    expect(out.find(a => a.type === 'say')).toMatchObject({ say: { key: 'bendMore', finger: 'ring' } })
    const opening = new TwinCoach()
    opening.startWindow('open_hand', 0)
    const out2 = run(opening, 0, 3000, t => ({ hand: hand(Math.sin(t) * 0.2), match: 30, gaps: [0, -0.6, 0, 0, 0] }))
    expect(out2.find(a => a.type === 'say')).toMatchObject({ say: { key: 'openMore', finger: 'index' } })
  })

  it('stays quiet during the first 1.5 s, while matching, and while improving', () => {
    const c = new TwinCoach()
    c.startWindow('fist', 0)
    const gaps: Bend = [0, 0, 0, 0.7, 0]
    expect(run(c, 0, 1400, t => ({ hand: hand(Math.sin(t)), gaps }))).toEqual([])
    expect(run(c, 1400, 3000, t => ({ hand: hand(Math.sin(t)), match: 90, gaps }))).toEqual([])
    const climbing = new TwinCoach()
    climbing.startWindow('fist', 0)
    const out = run(climbing, 0, 4000, t => ({ hand: hand(Math.sin(t)), match: 20 + t / 100, gaps }))
    expect(says(out)).toEqual([])
  })

  it('waits out its cooldown between messages', () => {
    const c = new TwinCoach()
    c.startWindow('fist', 0)
    const out = run(c, 0, 7000, t => ({ hand: hand(Math.sin(t)), match: 30, gaps: [0, 0, 0, 0.7, 0] }))
    expect(says(out)).toHaveLength(1) // 1.5 s grace, then one message, then 6 s of silence
  })
})

describe('across repeats of a pose', () => {
  it('opens the next attempt with the finger that held it back', () => {
    const c = new TwinCoach()
    failWindow(c, 'fist', 0, [0, 0, 0, 0.7, 0])
    const { start } = failWindow(c, 'fist', 20000)
    expect(start).toMatchObject([{ type: 'say', say: { key: 'focusOn', finger: 'ring' } }])
  })

  it('eases step by step: easier pose, then lower bar and slower pace', () => {
    const c = new TwinCoach()
    expect(c.passBar('fist')).toBe(72)
    failWindow(c, 'fist', 0)
    const second = failWindow(c, 'fist', 20000)
    expect(second.end).toEqual([]) // decided now, announced when the fist comes up again
    expect(c.level('fist')).toBe(1)
    expect(c.resolve('fist')).toBe('half_fist')
    expect(c.passBar('fist')).toBe(62)

    const third = failWindow(c, 'fist', 40000)
    expect(says(third.start)).toEqual(['easierPose'])
    expect(third.end).toContainEqual({ type: 'slowPace', factor: 1.25 })
    expect(says(third.end)).toEqual(['slower']) // pace is global, so this one is said at once
    expect(c.level('fist')).toBe(2)
    expect(c.passBar('fist')).toBe(54)

    failWindow(c, 'fist', 60000)
    const fifth = failWindow(c, 'fist', 80000)
    expect(fifth.end).toContainEqual({ type: 'slowPace', factor: 1.25 }) // keeps easing, every second failure
    expect(c.level('fist')).toBe(2)
  })

  it('says "partial movement counts" when a pose has no easier form', () => {
    const c = new TwinCoach()
    failWindow(c, 'point', 0)
    failWindow(c, 'point', 20000)
    expect(says(c.startWindow('point', 40000))).toEqual(['assistOn'])
    expect(c.resolve('point')).toBe('point')
  })

  it('steps back up after two successes, all the way to the full pose', () => {
    const c = new TwinCoach()
    for (let i = 0; i < 3; i++) failWindow(c, 'fist', i * 20000)
    expect(c.level('fist')).toBe(2)
    const win = (t: number) => {
      const start = c.startWindow('fist', t)
      return { start, end: c.endWindow({ t: t + 5000, scored: true }) }
    }
    win(100000)
    expect(win(120000).end).toEqual([])
    expect(c.level('fist')).toBe(1)
    expect(says(win(140000).start)).toEqual(['levelUp'])
    win(160000)
    expect(c.level('fist')).toBe(0)
    expect(c.resolve('fist')).toBe('fist')
    expect(c.summary()).toMatchObject({ easedPoses: ['fist'], levelUps: 2 })
  })

  it('a success clears the failure count', () => {
    const c = new TwinCoach()
    failWindow(c, 'fist', 0)
    c.startWindow('fist', 20000)
    c.endWindow({ t: 25000, scored: true })
    failWindow(c, 'fist', 40000)
    expect(c.level('fist')).toBe(0)
  })

  it('keeps each pose separate', () => {
    const c = new TwinCoach()
    failWindow(c, 'fist', 0)
    failWindow(c, 'fist', 20000)
    expect(c.level('fist')).toBe(1)
    expect(c.level('pinch')).toBe(0)
  })

  it('eases arm exercises by pass bar and pace, without live nudges', () => {
    const c = new TwinCoach()
    const first = failWindow(c, 'arm_raise', 0, [0, 0, 0, 0.9, 0])
    expect([...first.start, ...first.live, ...first.end]).toEqual([]) // no finger hints for an arm
    failWindow(c, 'arm_raise', 20000)
    expect(c.level('arm_raise')).toBe(1)
    expect(c.resolve('arm_raise')).toBe('arm_raise') // no easier form: the bar drops instead
    expect(c.passBar('arm_raise')).toBe(62)
    expect(says(c.startWindow('arm_raise', 40000))).toEqual(['assistOn'])
    const third = c.endWindow({ t: 45000, scored: false })
    expect(third).toContainEqual({ type: 'slowPace', factor: 1.25 })
  })

  it('does not count an arm attempt made out of view', () => {
    const c = new TwinCoach()
    for (const t of [0, 20000]) {
      c.startWindow('arm_raise', t)
      run(c, t, 5000, () => ({ handPresent: false }))
      c.endWindow({ t: t + 5000, scored: false })
    }
    expect(c.level('arm_raise')).toBe(0)
  })
})

describe('session summary', () => {
  it('totals the time each finger was the one furthest off', () => {
    const c = new TwinCoach()
    failWindow(c, 'fist', 0, [0, 0, 0, 0.7, 0])
    failWindow(c, 'pinch', 20000, [0, 0, 0, 0.6, 0.3])
    const trouble = c.summary().fingerTroubleMs
    expect(trouble[3]).toBeGreaterThan(8000)
    expect(trouble[0] + trouble[1] + trouble[2] + trouble[4]).toBe(0)
  })

  it('does not count windows where the hand was missing', () => {
    const c = new TwinCoach()
    c.startWindow('fist', 0)
    run(c, 0, 5000, () => ({ handPresent: false, gaps: [0, 0, 0, 0.9, 0] }))
    c.endWindow({ t: 5000, scored: false })
    expect(c.summary().fingerTroubleMs).toEqual([0, 0, 0, 0, 0])
  })
})

describe('carrying levels between sessions', () => {
  it('starts a pose at the level it ended last time, with its easier form and lower bar', () => {
    const c = new TwinCoach({}, { fist: 2, pinch: 1 })
    expect(c.level('fist')).toBe(2)
    expect(c.resolve('fist')).toBe('half_fist')
    expect(c.passBar('fist')).toBe(54)
    expect(c.passBar('pinch')).toBe(62)
    expect(c.level('point')).toBe(0)
  })

  it('still steps a carried pose back up after two successes', () => {
    const c = new TwinCoach({}, { fist: 1 })
    for (const t of [0, 20000]) {
      c.startWindow('fist', t)
      c.endWindow({ t: t + 5000, scored: true })
    }
    expect(c.level('fist')).toBe(0)
    expect(c.poseLevels()).toEqual({}) // back at full level: nothing left to carry
  })

  it('reports only the poses still eased, and round-trips through a new coach', () => {
    const c = new TwinCoach()
    failWindow(c, 'fist', 0)
    failWindow(c, 'fist', 20000)
    c.startWindow('pinch', 40000)
    c.endWindow({ t: 45000, scored: true })
    expect(c.poseLevels()).toEqual({ fist: 1 })
    expect(new TwinCoach({}, c.poseLevels()).level('fist')).toBe(1)
  })

  it('carries arm exercises too, and ignores levels that do not exist', () => {
    const c = new TwinCoach({}, { arm_raise: 2, fist: 3 as never, pinch: 0 as never })
    expect(c.level('arm_raise')).toBe(2)
    expect(c.passBar('arm_raise')).toBe(54)
    expect(c.level('fist')).toBe(0)
    expect(c.level('pinch')).toBe(0)
  })
})

describe('what the progression ladder counts', () => {
  it('a pose held at full level and never eased is clean; an eased one is only attempted', () => {
    const c = new TwinCoach()
    c.startWindow('point', 0)
    c.endWindow({ t: 5000, scored: true })
    failWindow(c, 'fist', 10000)
    failWindow(c, 'fist', 30000)
    c.startWindow('fist', 50000) // eased now, then held
    c.endWindow({ t: 55000, scored: true })
    const s = c.summary()
    expect(s.attemptedPoses.sort()).toEqual(['fist', 'point'])
    expect(s.cleanPoses).toEqual(['point'])
  })

  it('a pose that started eased is not clean, even after stepping back up', () => {
    const c = new TwinCoach({}, { fist: 1 })
    for (const t of [0, 10000, 20000]) {
      c.startWindow('fist', t)
      c.endWindow({ t: t + 5000, scored: true })
    }
    expect(c.level('fist')).toBe(0)
    expect(c.summary().cleanPoses).toEqual([])
  })

  it('out-of-view windows are not attempts', () => {
    const c = new TwinCoach()
    c.startWindow('fist', 0)
    run(c, 0, 5000, () => ({ handPresent: false }))
    c.endWindow({ t: 5000, scored: false })
    expect(c.summary().attemptedPoses).toEqual([])
  })
})
