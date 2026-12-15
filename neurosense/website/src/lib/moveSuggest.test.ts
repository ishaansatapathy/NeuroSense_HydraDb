import { describe, expect, it } from 'vitest'
import { FINGER_DRILLS, suggestMoves } from './moveSuggest'
import { GESTURE_LIST } from '../config/gestures'
import type { CoachSummary } from './twinCoach'

const summary = (trouble: number[], eased: string[] = []): CoachSummary => ({
  nudges: 0, easedPoses: eased as CoachSummary['easedPoses'], slowdowns: 0, levelUps: 0,
  fingerTroubleMs: trouble as CoachSummary['fingerTroubleMs'], attemptedPoses: [], cleanPoses: [],
})

describe('suggestMoves', () => {
  it('targets the fingers that lagged most', () => {
    const out = suggestMoves(summary([0, 0, 0, 9000, 5000]), [])
    expect(out.map(s => s.finger)).toEqual(['ring', 'pinky'])
    expect(out[0].moves).toHaveLength(2)
  })

  it('starts from the easiest drills when the coach had to ease poses', () => {
    expect(suggestMoves(summary([0, 0, 0, 9000, 0], ['fist']), [])[0].moves).toEqual(['half_fist', 'claw'])
    expect(suggestMoves(summary([0, 0, 0, 9000, 0]), [])[0].moves).toEqual(['claw', 'number_three'])
  })

  it('never repeats a pose already planned or already suggested', () => {
    const out = suggestMoves(summary([0, 0, 6000, 6000, 0]), ['peace_sign', 'number_three'])
    const all = out.flatMap(s => s.moves)
    expect(all).not.toContain('peace_sign')
    expect(new Set(all).size).toBe(all.length)
  })

  it('ignores brief trouble and fingers far behind the worst one', () => {
    expect(suggestMoves(summary([800, 0, 0, 0, 0]), [])).toEqual([])
    expect(suggestMoves(summary([0, 10000, 2000, 0, 0]), []).map(s => s.finger)).toEqual(['index'])
    expect(suggestMoves(summary([0, 0, 0, 0, 0]), [])).toEqual([])
  })

  it('only suggests poses that exist in the library', () => {
    const ids = new Set(GESTURE_LIST.map(g => g.id))
    for (const moves of Object.values(FINGER_DRILLS)) for (const m of moves) expect(ids.has(m)).toBe(true)
  })
})
